import math
import re

from werkzeug.exceptions import Forbidden, NotFound

from odoo import _, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

from odoo.addons.tbu_portal.controllers.portal import TbuPortalController

from ..models.tbu_grade_sheet import SHEET_STATES, SHEET_TYPES
from ..models.tbu_student_term_summary import WARNING_LEVEL_LABELS


SCORE_FIELD_RE = re.compile(r'^score_(\d+)_(\d+)$')
LINE_FLAG_RE = re.compile(r'^(is_absent|is_banned|note|line_present)_(\d+)$')


class TbuGradingPortalController(TbuPortalController):

    @staticmethod
    def _parse_checkbox(raw_value):
        return str(raw_value or '').strip().lower() in ('1', 'true', 'on', 'yes')

    @staticmethod
    def _parse_score_input(raw_value):
        if raw_value is None or raw_value is False:
            return False
        text = str(raw_value).strip()
        if text == '':
            return False
        try:
            number = float(text.replace(',', '.'))
        except (TypeError, ValueError) as exc:
            raise ValidationError(_('Giá trị điểm không hợp lệ: %s', text)) from exc
        if not math.isfinite(number) or number < 0.0 or number > 10.0:
            raise ValidationError(_('Điểm thành phần phải nằm trong khoảng 0.0 đến 10.0.'))
        return number

    def _prepare_tbu_student_portal_values(
        self, student, page_name='tbu_student_dashboard', active_nav='overview', **kw,
    ):
        values = super()._prepare_tbu_student_portal_values(
            student, page_name=page_name, active_nav=active_nav, **kw,
        )
        official_grade_count = request.env['tbu.academic.record'].search_count([
            ('student_id', '=', student.id),
            ('state', '=', 'official'),
        ])
        latest_summary = request.env['tbu.student.term.summary'].search(
            [('student_id', '=', student.id)],
            order='semester_start_date desc, id desc',
            limit=1,
        )
        values.update(
            official_grade_count=official_grade_count,
            latest_cpa=latest_summary.cpa if latest_summary else 0.0,
            latest_warning_level=latest_summary.warning_level if latest_summary else 'none',
            latest_warning_label=WARNING_LEVEL_LABELS.get(
                latest_summary.warning_level if latest_summary else 'none', 'Bình thường',
            ),
        )
        return values

    def _prepare_tbu_lecturer_portal_values(
        self, lecturer, page_name='tbu_lecturer_dashboard', active_nav='overview', **kw,
    ):
        values = super()._prepare_tbu_lecturer_portal_values(
            lecturer, page_name=page_name, active_nav=active_nav, **kw,
        )
        sheet_count = request.env['tbu.grade.sheet'].search_count([])
        draft_sheet_count = request.env['tbu.grade.sheet'].search_count([('state', '=', 'draft')])
        values.update(
            lecturer_grade_sheet_count=sheet_count,
            lecturer_draft_sheet_count=draft_sheet_count,
        )
        return values

    @http.route(
        '/my/tbu/student/grades',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_student_grades(self, **kw):
        student = self._require_tbu_student()
        transcript_data = request.env['tbu.student.term.summary'].build_student_transcript_data(student)
        selected_semester_code = (kw.get('semester_code') or '').strip()
        records = transcript_data['records']
        if selected_semester_code:
            records = [r for r in records if r['semester_code'] == selected_semester_code]

        semester_options = []
        seen_sem = set()
        for r in transcript_data['records']:
            code = r['semester_code']
            if code and code not in seen_sem:
                seen_sem.add(code)
                semester_options.append({'code': code, 'name': r['semester_name']})

        values = self._prepare_tbu_student_portal_values(
            student, page_name='tbu_student_grades', active_nav='grades',
        )
        values.update(
            transcript_data=transcript_data,
            grade_records=records,
            term_summaries=transcript_data['summaries'],
            latest_summary=transcript_data['latest_summary'],
            semester_options=semester_options,
            selected_semester_code=selected_semester_code,
            warning_level_labels=WARNING_LEVEL_LABELS,
        )
        return request.render('tbu_grading.portal_tbu_student_grades', values)

    @http.route(
        '/my/tbu/student/transcript/pdf',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_student_transcript_pdf(self, **kw):
        student = self._require_tbu_student()
        pdf_bytes = request.env['tbu.student.term.summary'].export_student_transcript_pdf(student)
        filename = f'transcript_{student.student_code}.pdf'
        return request.make_response(
            pdf_bytes,
            headers=[
                ('Content-Type', 'application/pdf'),
                ('Content-Disposition', f'attachment; filename="{filename}"'),
                ('Content-Length', str(len(pdf_bytes))),
            ],
        )

    @http.route(
        '/my/tbu/student/transcript/xlsx',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_student_transcript_xlsx(self, **kw):
        student = self._require_tbu_student()
        xlsx_bytes = request.env['tbu.student.term.summary'].export_student_transcript_xlsx(student)
        filename = f'transcript_{student.student_code}.xlsx'
        return request.make_response(
            xlsx_bytes,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'attachment; filename="{filename}"'),
                ('Content-Length', str(len(xlsx_bytes))),
            ],
        )

    @http.route(
        '/my/tbu/lecturer/grades',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_lecturer_grades(self, **kw):
        lecturer = self._require_tbu_lecturer()
        sheets = request.env['tbu.grade.sheet'].search(
            [],
            order='semester_code desc, course_code asc, section_code asc, revision desc, id desc',
        )
        values = self._prepare_tbu_lecturer_portal_values(
            lecturer, page_name='tbu_lecturer_grades', active_nav='grades',
        )
        values.update(
            sheets=sheets,
            sheet_state_labels=dict(SHEET_STATES),
            sheet_type_labels=dict(SHEET_TYPES),
        )
        return request.render('tbu_grading.portal_tbu_lecturer_grades', values)

    @http.route(
        '/my/tbu/lecturer/grades/<int:sheet_id>',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_lecturer_grade_sheet(self, sheet_id, **kw):
        lecturer = self._require_tbu_lecturer()
        sheet = request.env['tbu.grade.sheet'].search([('id', '=', sheet_id)], limit=1)
        if not sheet:
            raise Forbidden()

        components = sheet.component_ids.sorted(key=lambda c: (c.sequence, c.id))
        lines = sheet.line_ids.sorted(key=lambda l: (l.student_code or '', l.id))
        score_map = {}
        for line in lines:
            for cs in line.component_score_ids:
                score_map[(line.id, cs.sheet_component_id.id)] = cs

        values = self._prepare_tbu_lecturer_portal_values(
            lecturer, page_name='tbu_lecturer_grade_sheet', active_nav='grades',
        )
        values.update(
            sheet=sheet,
            components=components,
            lines=lines,
            score_map=score_map,
            can_edit=(sheet.state == 'draft'),
            sheet_state_labels=dict(SHEET_STATES),
            sheet_type_labels=dict(SHEET_TYPES),
            notice=kw.get('notice') or '',
            error_message=kw.get('error') or '',
        )
        return request.render('tbu_grading.portal_tbu_lecturer_grade_sheet', values)

    @http.route(
        '/my/tbu/lecturer/grades/<int:sheet_id>/save',
        type='http',
        auth='user',
        methods=['POST'],
        website=True,
        csrf=True,
    )
    def tbu_lecturer_grade_sheet_save(self, sheet_id, **kw):
        self._require_tbu_lecturer()
        sheet = request.env['tbu.grade.sheet'].search([('id', '=', sheet_id)], limit=1)
        if not sheet or sheet.state != 'draft':
            raise Forbidden()

        valid_line_ids = set(sheet.line_ids.ids)
        valid_comp_ids = set(sheet.component_ids.ids)
        line_by_id = {line.id: line for line in sheet.line_ids}
        score_by_pair = {
            (cs.grade_line_id.id, cs.sheet_component_id.id): cs
            for line in sheet.line_ids
            for cs in line.component_score_ids
        }

        score_updates = {}
        line_updates = {}

        try:
            for key, raw_val in kw.items():
                m_score = SCORE_FIELD_RE.match(key)
                if m_score:
                    line_id = int(m_score.group(1))
                    comp_id = int(m_score.group(2))
                    if line_id not in valid_line_ids or comp_id not in valid_comp_ids:
                        raise Forbidden()
                    score_updates[(line_id, comp_id)] = self._parse_score_input(raw_val)
                    continue

                m_flag = LINE_FLAG_RE.match(key)
                if m_flag:
                    fname = m_flag.group(1)
                    line_id = int(m_flag.group(2))
                    if line_id not in valid_line_ids:
                        raise Forbidden()
                    bucket = line_updates.setdefault(line_id, {})
                    if fname == 'line_present':
                        bucket.setdefault('is_absent', False)
                        bucket.setdefault('is_banned', False)
                    elif fname in ('is_absent', 'is_banned'):
                        bucket[fname] = self._parse_checkbox(raw_val)
                    elif fname == 'note':
                        bucket['note'] = (str(raw_val).strip() if raw_val else False)

            for (line_id, comp_id), parsed_score in score_updates.items():
                comp_score = score_by_pair.get((line_id, comp_id))
                if not comp_score:
                    raise Forbidden()
                comp_score.write({'score': parsed_score})

            for line_id, vals in line_updates.items():
                if vals:
                    line_by_id[line_id].write(vals)
        except AccessError as exc:
            raise Forbidden() from exc
        except (ValidationError, UserError) as exc:
            return request.redirect_query(
                f'/my/tbu/lecturer/grades/{sheet.id}',
                {'error': str(exc)},
                code=303,
            )

        return request.redirect_query(
            f'/my/tbu/lecturer/grades/{sheet.id}',
            {'notice': _('Đã lưu điểm nháp cho phiếu %s.', sheet.code)},
            code=303,
        )

    @http.route(
        '/my/tbu/lecturer/grades/<int:sheet_id>/submit',
        type='http',
        auth='user',
        methods=['POST'],
        website=True,
        csrf=True,
    )
    def tbu_lecturer_grade_sheet_submit(self, sheet_id, **kw):
        self._require_tbu_lecturer()
        sheet = request.env['tbu.grade.sheet'].search([('id', '=', sheet_id)], limit=1)
        if not sheet or sheet.state != 'draft':
            raise Forbidden()

        try:
            sheet.action_submit()
        except AccessError as exc:
            raise Forbidden() from exc
        except (ValidationError, UserError) as exc:
            return request.redirect_query(
                f'/my/tbu/lecturer/grades/{sheet.id}',
                {'error': str(exc)},
                code=303,
            )

        return request.redirect_query(
            f'/my/tbu/lecturer/grades/{sheet.id}',
            {'notice': _('Đã nộp phiếu điểm %s về Phòng Đào tạo.', sheet.code)},
            code=303,
        )

    @http.route(
        '/tbu/grading/student/<int:student_id>/transcript/<any(pdf,xlsx):fmt>',
        type='http',
        auth='user',
        methods=['GET'],
        readonly=True,
    )
    def tbu_backend_student_transcript(self, student_id, fmt, **kw):
        user = request.env.user
        if user._is_public() or user.share:
            raise Forbidden()

        student = request.env['tbu.student'].browse(student_id)
        try:
            student.check_access('read')
            if not student.exists():
                raise NotFound()
            Summary = request.env['tbu.student.term.summary']
            if fmt == 'pdf':
                payload = Summary.export_student_transcript_pdf(student)
                content_type = 'application/pdf'
            else:
                payload = Summary.export_student_transcript_xlsx(student)
                content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        except AccessError as exc:
            raise Forbidden() from exc

        filename = f'transcript_{student.student_code}.{fmt}'
        return request.make_response(
            payload,
            headers=[
                ('Content-Type', content_type),
                ('Content-Disposition', f'attachment; filename="{filename}"'),
                ('Content-Length', str(len(payload))),
            ],
        )
