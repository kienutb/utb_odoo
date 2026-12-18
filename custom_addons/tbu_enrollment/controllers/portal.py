import uuid

from werkzeug.exceptions import BadRequest, Forbidden

from odoo import _, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

from odoo.addons.tbu_portal.controllers.portal import TbuPortalController
from odoo.addons.tbu_scheduling.models.resources import WEEKDAYS

from ..models.tbu_enrollment import ENROLLMENT_TYPE_LABELS


class TbuEnrollmentPortalController(TbuPortalController):

    @staticmethod
    def _parse_positive_int(raw_value):
        if raw_value in (None, False, ''):
            return None
        try:
            parsed = int(str(raw_value).strip())
        except (TypeError, ValueError):
            return None
        return parsed if parsed > 0 else None

    def _prepare_tbu_student_portal_values(
        self, student, page_name='tbu_student_dashboard', active_nav='overview', **kw,
    ):
        values = super()._prepare_tbu_student_portal_values(
            student, page_name=page_name, active_nav=active_nav, **kw,
        )
        enrollments = request.env['tbu.enrollment'].get_student_enrollments(
            student, states=('enrolled',),
        )
        values.update(
            enrolled_section_count=len(enrollments),
            enrolled_total_credits=sum(enrollments.mapped('credits_snapshot')),
        )
        return values

    def _prepare_tbu_lecturer_portal_values(
        self, lecturer, page_name='tbu_lecturer_dashboard', active_nav='overview', **kw,
    ):
        values = super()._prepare_tbu_lecturer_portal_values(
            lecturer, page_name=page_name, active_nav=active_nav, **kw,
        )
        section_count = request.env['tbu.class.section'].search_count([
            ('state', 'in', ('open', 'locked', 'closed')),
        ])
        values.update(lecturer_section_count=section_count)
        return values

    @http.route(
        '/my/tbu/student/enrollment',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_student_enrollment(self, **kw):
        student = self._require_tbu_student()
        ctx = request.env['tbu.enrollment'].get_student_portal_enrollment_context(student)
        values = self._prepare_tbu_student_portal_values(
            student, page_name='tbu_student_enrollment', active_nav='enrollment',
        )
        values.update(ctx)
        values.update(
            idempotency_token=uuid.uuid4().hex,
            notice=kw.get('notice') or '',
            error_message=kw.get('error') or '',
        )
        return request.render('tbu_enrollment.portal_tbu_student_enrollment', values)

    @http.route(
        '/my/tbu/student/enrollment/register',
        type='http',
        auth='user',
        methods=['POST'],
        website=True,
        csrf=True,
    )
    def tbu_student_enrollment_register(self, **kw):
        student = self._require_tbu_student()
        section_id = self._parse_positive_int(kw.get('section_id'))
        if not section_id:
            return request.redirect_query(
                '/my/tbu/student/enrollment',
                {'error': _('Mã lớp học phần không hợp lệ.')},
                code=303,
            )

        raw_period = kw.get('period_id')
        period_id = None
        if raw_period not in (None, False, ''):
            period_id = self._parse_positive_int(raw_period)
            if not period_id:
                return request.redirect_query(
                    '/my/tbu/student/enrollment',
                    {'error': _('Mã đợt đăng ký không hợp lệ.')},
                    code=303,
                )

        idempotency_key = kw.get('idempotency_key') or None
        try:
            enrollment = request.env['tbu.enrollment'].register_enrollment(
                student,
                section_id,
                period=period_id,
                idempotency_key=idempotency_key,
            )
        except AccessError as exc:
            raise Forbidden() from exc
        except (ValidationError, UserError) as exc:
            return request.redirect_query(
                '/my/tbu/student/enrollment',
                {'error': str(exc)},
                code=303,
            )

        return request.redirect_query(
            '/my/tbu/student/enrollment',
            {'notice': _('Đăng ký thành công lớp %s.', enrollment.section_code)},
            code=303,
        )

    @http.route(
        '/my/tbu/student/enrollment/drop',
        type='http',
        auth='user',
        methods=['POST'],
        website=True,
        csrf=True,
    )
    def tbu_student_enrollment_drop(self, **kw):
        student = self._require_tbu_student()
        Enrollment = request.env['tbu.enrollment']

        enrollment = Enrollment
        if kw.get('enrollment_id') not in (None, False, ''):
            enrollment_id = self._parse_positive_int(kw.get('enrollment_id'))
            if not enrollment_id:
                raise BadRequest()
            enrollment = Enrollment.search([('id', '=', enrollment_id)], limit=1)
            if not enrollment or enrollment.student_id != student:
                raise Forbidden()
        elif kw.get('section_id') not in (None, False, ''):
            section_id = self._parse_positive_int(kw.get('section_id'))
            if not section_id:
                raise BadRequest()
            student_enrollments = Enrollment.get_student_enrollments(student, states=('enrolled',))
            keys = student_enrollments._read_enrollment_keys()
            enrollment = student_enrollments.filtered(lambda rec: keys[rec.id][1] == section_id)[:1]
            if not enrollment:
                raise Forbidden()
        else:
            raise BadRequest()

        section_code = enrollment.section_code
        try:
            enrollment.drop_enrollment(reason=kw.get('reason') or '')
        except AccessError as exc:
            raise Forbidden() from exc
        except (ValidationError, UserError) as exc:
            return request.redirect_query(
                '/my/tbu/student/enrollment',
                {'error': str(exc)},
                code=303,
            )

        return request.redirect_query(
            '/my/tbu/student/enrollment',
            {'notice': _('Đã rút học phần %s.', section_code)},
            code=303,
        )

    @http.route(
        '/my/tbu/student/enrollment/swap',
        type='http',
        auth='user',
        methods=['POST'],
        website=True,
        csrf=True,
    )
    def tbu_student_enrollment_swap(self, **kw):
        student = self._require_tbu_student()
        old_enrollment_id = self._parse_positive_int(kw.get('old_enrollment_id'))
        if not old_enrollment_id:
            raise BadRequest()

        Enrollment = request.env['tbu.enrollment']
        old_enrollment = Enrollment.search([('id', '=', old_enrollment_id)], limit=1)
        if not old_enrollment or old_enrollment.student_id != student:
            raise Forbidden()

        new_section_id = self._parse_positive_int(kw.get('new_section_id'))
        if not new_section_id:
            return request.redirect_query(
                '/my/tbu/student/enrollment',
                {'error': _('Vui lòng chọn lớp học phần mới hợp lệ.')},
                code=303,
            )

        try:
            new_enrollment = Enrollment.swap_section(
                old_enrollment,
                new_section_id,
                idempotency_key=kw.get('idempotency_key') or None,
            )
        except AccessError as exc:
            raise Forbidden() from exc
        except (ValidationError, UserError) as exc:
            return request.redirect_query(
                '/my/tbu/student/enrollment',
                {'error': str(exc)},
                code=303,
            )

        return request.redirect_query(
            '/my/tbu/student/enrollment',
            {'notice': _('Đã đổi sang lớp %s.', new_enrollment.section_code)},
            code=303,
        )

    @http.route(
        '/my/tbu/student/schedule',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_student_schedule(self, **kw):
        student = self._require_tbu_student()
        Enrollment = request.env['tbu.enrollment']
        entries = Enrollment.get_student_schedule_entries(student)
        enrollments = Enrollment.get_student_enrollments(student, states=('enrolled',))
        schedule_by_day = [
            {
                'day_of_week': day_key,
                'day_label': day_label,
                'entries': [entry for entry in entries if entry['day_of_week'] == day_key],
            }
            for day_key, day_label in WEEKDAYS
        ]
        values = self._prepare_tbu_student_portal_values(
            student, page_name='tbu_student_schedule', active_nav='schedule',
        )
        values.update(
            schedule_entries=entries,
            schedule_by_day=schedule_by_day,
            enrolled_records=enrollments,
        )
        return request.render('tbu_enrollment.portal_tbu_student_schedule', values)

    @http.route(
        '/my/tbu/lecturer/schedule',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_lecturer_schedule(self, **kw):
        lecturer = self._require_tbu_lecturer()
        sections = request.env['tbu.class.section'].search(
            [('state', 'in', ('open', 'locked', 'closed'))],
            order='semester_code desc, course_code asc, code asc, id asc',
        )
        schedules = request.env['tbu.class.schedule'].search(
            [('section_state', 'in', ('open', 'locked', 'closed'))],
            order='day_of_week asc, start_minute asc, start_date asc, id asc',
        )
        values = self._prepare_tbu_lecturer_portal_values(
            lecturer, page_name='tbu_lecturer_schedule', active_nav='schedule',
        )
        values.update(
            sections=sections,
            schedules=schedules,
            weekday_labels=dict(WEEKDAYS),
        )
        return request.render('tbu_enrollment.portal_tbu_lecturer_schedule', values)

    @http.route(
        '/my/tbu/lecturer/sections/<int:section_id>/students',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_lecturer_section_students(self, section_id, **kw):
        lecturer = self._require_tbu_lecturer()
        section = request.env['tbu.class.section'].search(
            [('id', '=', section_id), ('state', 'in', ('open', 'locked', 'closed'))],
            limit=1,
        )
        if not section:
            raise Forbidden()
        enrollments = request.env['tbu.enrollment'].search(
            [('section_id', '=', section.id), ('state', '=', 'enrolled')],
            order='student_code asc, id asc',
        )
        values = self._prepare_tbu_lecturer_portal_values(
            lecturer, page_name='tbu_lecturer_section_students', active_nav='schedule',
        )
        values.update(
            section=section,
            enrollments=enrollments,
            enrollment_type_labels=ENROLLMENT_TYPE_LABELS,
        )
        return request.render('tbu_enrollment.portal_tbu_lecturer_section_students', values)
