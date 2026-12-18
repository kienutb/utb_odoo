from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from io import BytesIO
import os
import unicodedata
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .tbu_grading_extensions import ACADEMIC_INTERNAL, OFFICE, STUDENT_READ_GROUPS


WARNING_LEVELS = [
    ('none', 'Bình thường'),
    ('warning_1', 'Cảnh báo mức 1'),
    ('warning_2', 'Cảnh báo mức 2'),
    ('expulsion_review', 'Xem xét buộc thôi học'),
]
WARNING_LEVEL_LABELS = dict(WARNING_LEVELS)
WARNING_RANK = {
    'none': 0,
    'warning_1': 1,
    'warning_2': 2,
    'expulsion_review': 3,
}

_FONT_CANDIDATES = [
    (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\arialbd.ttf', 'TBUArial', 'TBUArialBold'),
    (r'C:\Windows\Fonts\tahoma.ttf', r'C:\Windows\Fonts\tahomabd.ttf', 'TBUTahoma', 'TBUTahomaBold'),
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 'TBUDejaVu', 'TBUDejaVuBold'),
]


def _dec(value):
    return Decimal(str(round(float(value), 6)))


def _safe_xlsx_text(value):
    text = '' if value is False or value is None else str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


def _compare_metric(metric, operator, threshold):
    if operator == 'lt':
        return metric < threshold
    if operator == 'le':
        return metric <= threshold
    if operator == 'gt':
        return metric > threshold
    if operator == 'ge':
        return metric >= threshold
    return False


def _ascii_fallback(text):
    if not text:
        return ''
    normalized = unicodedata.normalize('NFKD', str(text))
    return normalized.replace('Đ', 'D').replace('đ', 'd').encode('ascii', 'ignore').decode('ascii')


def _resolve_pdf_fonts():
    registered = set(pdfmetrics.getRegisteredFontNames())
    for regular_path, bold_path, regular_name, bold_name in _FONT_CANDIDATES:
        if os.path.exists(regular_path):
            if regular_name not in registered:
                pdfmetrics.registerFont(TTFont(regular_name, regular_path))
            if os.path.exists(bold_path):
                if bold_name not in registered:
                    pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                return regular_name, bold_name, True
            return regular_name, regular_name, True
    return 'Helvetica', 'Helvetica-Bold', False


class TbuStudentTermSummary(models.Model):
    _name = 'tbu.student.term.summary'
    _description = 'Tổng kết học kỳ và cảnh báo học vụ sinh viên'
    _rec_name = 'display_name'
    _order = 'semester_start_date desc, student_code asc, id desc'

    student_id = fields.Many2one(
        'tbu.student', string='Sinh viên', required=True, index=True,
        ondelete='restrict', groups=STUDENT_READ_GROUPS,
    )
    semester_id = fields.Many2one(
        'tbu.semester', string='Học kỳ', required=True, index=True,
        ondelete='restrict', groups=ACADEMIC_INTERNAL,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty', related='student_id.faculty_id', string='Khoa quản lý',
        store=True, readonly=True, index=True, ondelete='restrict', groups=ACADEMIC_INTERNAL,
    )
    policy_id = fields.Many2one(
        'tbu.grading.policy', string='Quy chế áp dụng', required=True, index=True,
        ondelete='restrict', groups=ACADEMIC_INTERNAL,
    )
    year_of_study = fields.Integer('Năm học thứ', required=True, default=1, readonly=True)
    attempted_credits = fields.Float('TC học trong kỳ', digits=(6, 2), required=True, default=0.0, readonly=True)
    earned_credits = fields.Float('TC đạt trong kỳ', digits=(6, 2), required=True, default=0.0, readonly=True)
    non_gpa_earned_credits = fields.Float('TC đạt ngoài GPA', digits=(6, 2), required=True, default=0.0, readonly=True)
    gpa_credits = fields.Float('TC tính GPA kỳ', digits=(6, 2), required=True, default=0.0, readonly=True)
    failed_credits = fields.Float('TC không đạt trong kỳ', digits=(6, 2), required=True, default=0.0, readonly=True)
    semester_gpa = fields.Float('GPA học kỳ', digits=(4, 2), required=True, default=0.0, readonly=True)
    semester_rank = fields.Char('Xếp loại học kỳ', default=False, readonly=True)

    cumulative_earned_credits = fields.Float('TC tích lũy', digits=(6, 2), required=True, default=0.0, readonly=True)
    cumulative_gpa_credits = fields.Float('TC tính CPA', digits=(6, 2), required=True, default=0.0, readonly=True)
    cumulative_non_gpa_earned_credits = fields.Float(
        'TC tích lũy ngoài GPA', digits=(6, 2), required=True, default=0.0, readonly=True,
    )
    cpa = fields.Float('CPA tích lũy', digits=(4, 2), required=True, default=0.0, readonly=True)
    academic_rank = fields.Char('Xếp loại tích lũy', default=False, readonly=True)

    warning_level = fields.Selection(
        WARNING_LEVELS, string='Cảnh báo học vụ', required=True, index=True, default='none', readonly=True,
    )
    warning_reasons = fields.Text('Lý do cảnh báo', default=False, readonly=True)
    consecutive_warning_count = fields.Integer('Số kỳ cảnh báo liên tiếp', required=True, default=0, readonly=True)
    computed_at = fields.Datetime('Thời điểm tổng hợp', default=False, readonly=True)
    computed_by_id = fields.Many2one(
        'res.users', string='Người tổng hợp', ondelete='restrict', default=False,
        readonly=True, groups=ACADEMIC_INTERNAL,
    )

    student_code = fields.Char(
        'Mã sinh viên', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    student_name = fields.Char(
        'Họ tên sinh viên', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    semester_code = fields.Char(
        'Mã học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    semester_name = fields.Char(
        'Tên học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    semester_start_date = fields.Date(
        'Ngày bắt đầu học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    semester_type = fields.Char(
        'Loại học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    faculty_name = fields.Char(
        'Khoa', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    cohort_name = fields.Char(
        'Khóa', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    major_name = fields.Char(
        'Ngành', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    policy_code = fields.Char(
        'Mã quy chế', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    policy_name = fields.Char(
        'Tên quy chế', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )

    _student_semester_uniq = models.Constraint(
        'UNIQUE (student_id, semester_id)',
        'Mỗi sinh viên chỉ có một bản tổng kết cho mỗi học kỳ.',
    )
    _faculty_semester_idx = models.Index('(faculty_id, semester_id, warning_level)')

    @api.depends('student_code', 'semester_code')
    def _compute_display_name(self):
        for summary in self:
            summary.display_name = f'[{summary.student_code or ""}] {summary.semester_code or ""}'

    @api.depends(
        'student_id.student_code',
        'student_id.name',
        'student_id.faculty_id.name',
        'student_id.cohort_id.name',
        'student_id.major_id.name',
        'semester_id.code',
        'semester_id.name',
        'semester_id.start_date',
        'semester_id.semester_type',
        'policy_id.code',
        'policy_id.name',
    )
    def _compute_safe_labels(self):
        for summary in self:
            student = summary.student_id
            semester = summary.semester_id
            policy = summary.policy_id
            summary.student_code = student.student_code or False
            summary.student_name = student.name or False
            summary.faculty_name = student.faculty_id.name or False
            summary.cohort_name = student.cohort_id.name or False
            summary.major_name = student.major_id.name or False
            summary.semester_code = semester.code or False
            summary.semester_name = semester.name or False
            summary.semester_start_date = semester.start_date or False
            summary.semester_type = semester.semester_type or False
            summary.policy_code = policy.code or False
            summary.policy_name = policy.name or False

    def _check_office(self, operation):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được thực hiện tổng hợp kết quả học tập.'))

    @staticmethod
    def _lookup_classification(policy, gpa_dec):
        for line in policy.classification_line_ids:
            if _dec(line.min_gpa) <= gpa_dec <= _dec(line.max_gpa):
                return line.name
        return False

    @staticmethod
    def _is_record_excluded(rec, policy):
        return bool(
            rec.exclude_from_gpa
            or rec.course_id.exclude_from_gpa
            or rec.course_id in policy.excluded_course_ids
        )

    @staticmethod
    def _is_record_exempt(rec):
        return bool(rec.is_exempt or (rec.score_10 is False and rec.score_4 is False and rec.is_passed))

    @staticmethod
    def _semester_sort_key(sem):
        return (sem.start_date or date.min, sem.sequence, sem.id)

    @api.model
    def recompute_for_students(self, students, from_semester=None):
        self._check_office('write')
        if not students:
            return self.browse()
        if isinstance(students, (list, tuple, set)):
            students = self.env['tbu.student'].browse(list(students))
        if from_semester and not isinstance(from_semester, models.BaseModel):
            from_semester = self.env['tbu.semester'].browse(int(from_semester))

        AcademicRecord = self.env['tbu.academic.record']
        Policy = self.env['tbu.grading.policy']
        AcademicRecord.check_access('read')

        result_summaries = self.browse()
        now = fields.Datetime.now()
        from_key = self._semester_sort_key(from_semester) if from_semester else None

        for student in students.sorted('id'):
            official_records = AcademicRecord.search([
                ('student_id', '=', student.id),
                ('state', '=', 'official'),
            ])
            existing_summaries = self.search([('student_id', '=', student.id)])
            existing_by_sem = {s.semester_id.id: s for s in existing_summaries}

            all_semesters = official_records.mapped('semester_id') | existing_summaries.mapped('semester_id')
            if not all_semesters:
                continue

            ordered_semesters = sorted(all_semesters, key=self._semester_sort_key)
            if from_key is not None:
                target_semesters = [
                    sem for sem in ordered_semesters if self._semester_sort_key(sem) >= from_key
                ]
            else:
                target_semesters = ordered_semesters

            if not target_semesters:
                continue

            first_target_key = self._semester_sort_key(target_semesters[0])
            prior_regular_summaries = [
                s for s in existing_summaries
                if s.semester_id.semester_type == 'regular'
                and self._semester_sort_key(s.semester_id) < first_target_key
            ]
            prior_regular_summaries.sort(key=lambda s: self._semester_sort_key(s.semester_id))
            prev_regular_consecutive = (
                prior_regular_summaries[-1].consecutive_warning_count if prior_regular_summaries else 0
            )

            for sem in target_semesters:
                sem_key = self._semester_sort_key(sem)
                existing_summary = existing_by_sem.get(sem.id)
                term_records = official_records.filtered(lambda r: r.semester_id == sem)
                if not term_records:
                    if existing_summary:
                        existing_summary.unlink()
                    continue

                policy = Policy.resolve_policy(student=student, semester=sem)
                rmode = ROUND_HALF_UP if policy.rounding_mode == 'half_up' else ROUND_HALF_EVEN
                gpa_q = Decimal('10') ** (-policy.gpa_rounding_decimals)

                sem_year = (
                    sem.academic_year_id.start_date.year
                    if sem.academic_year_id and sem.academic_year_id.start_date
                    else sem.start_date.year
                )
                cohort_year = student.cohort_id.admission_year if student.cohort_id else sem_year
                year_of_study = max(1, sem_year - cohort_year + 1)

                # Term metrics
                attempted_credits = Decimal('0')
                earned_credits = Decimal('0')
                non_gpa_earned_credits = Decimal('0')
                term_gpa_credits = Decimal('0')
                failed_credits = Decimal('0')
                term_points = Decimal('0')

                for rec in term_records:
                    credits_dec = _dec(rec.credits_snapshot)
                    if self._is_record_excluded(rec, policy):
                        if rec.is_passed:
                            non_gpa_earned_credits += credits_dec
                            if policy.count_excluded_in_earned_credits:
                                earned_credits += credits_dec
                        continue
                    if self._is_record_exempt(rec):
                        if rec.is_passed:
                            earned_credits += credits_dec
                        continue

                    attempted_credits += credits_dec
                    if rec.is_passed:
                        earned_credits += credits_dec
                    else:
                        failed_credits += credits_dec
                    if rec.score_4 is not False and rec.score_4 is not None:
                        term_gpa_credits += credits_dec
                        term_points += credits_dec * _dec(rec.score_4)

                semester_gpa_dec = (
                    (term_points / term_gpa_credits).quantize(gpa_q, rounding=rmode)
                    if term_gpa_credits > 0
                    else Decimal('0')
                )
                semester_rank = (
                    self._lookup_classification(policy, semester_gpa_dec) if term_gpa_credits > 0 else False
                )

                # Cumulative metrics up to sem
                up_to_records = official_records.filtered(
                    lambda r: self._semester_sort_key(r.semester_id) <= sem_key
                )
                records_by_course = {}
                for rec in up_to_records:
                    records_by_course.setdefault(rec.course_id.id, []).append(rec)

                cum_earned = Decimal('0')
                cum_gpa_credits = Decimal('0')
                cum_non_gpa_earned = Decimal('0')
                cum_points = Decimal('0')

                for course_recs in records_by_course.values():
                    if all(self._is_record_excluded(r, policy) for r in course_recs):
                        passed_recs = [r for r in course_recs if r.is_passed]
                        if passed_recs:
                            cr_dec = _dec(passed_recs[-1].credits_snapshot)
                            cum_non_gpa_earned += cr_dec
                            if policy.count_excluded_in_earned_credits:
                                cum_earned += cr_dec
                        continue

                    if all(self._is_record_exempt(r) for r in course_recs):
                        passed_recs = [r for r in course_recs if r.is_passed]
                        if passed_recs:
                            cum_earned += _dec(passed_recs[-1].credits_snapshot)
                        continue

                    graded_recs = [
                        r for r in course_recs
                        if not self._is_record_excluded(r, policy) and not self._is_record_exempt(r)
                    ]
                    if not graded_recs:
                        continue

                    if policy.retake_rule == 'latest':
                        chosen = max(
                            graded_recs,
                            key=lambda r: (self._semester_sort_key(r.semester_id), r.attempt_number, r.id),
                        )
                    else:
                        chosen = max(
                            graded_recs,
                            key=lambda r: (
                                r.score_4 if (r.score_4 is not False and r.score_4 is not None) else -1.0,
                                r.score_10 if (r.score_10 is not False and r.score_10 is not None) else -1.0,
                                self._semester_sort_key(r.semester_id),
                                r.attempt_number,
                                r.id,
                            ),
                        )

                    chosen_credits = _dec(chosen.credits_snapshot)
                    if chosen.is_passed:
                        cum_earned += chosen_credits
                    if chosen.score_4 is not False and chosen.score_4 is not None:
                        cum_gpa_credits += chosen_credits
                        cum_points += chosen_credits * _dec(chosen.score_4)

                cpa_dec = (
                    (cum_points / cum_gpa_credits).quantize(gpa_q, rounding=rmode)
                    if cum_gpa_credits > 0
                    else Decimal('0')
                )
                academic_rank = (
                    self._lookup_classification(policy, cpa_dec) if cum_gpa_credits > 0 else False
                )

                # Academic warning evaluation
                warning_level = 'none'
                warning_reasons = False
                consecutive_count = 0
                should_eval_warning = (
                    sem.semester_type == 'regular' or policy.apply_warning_on_non_regular_terms
                )
                if should_eval_warning:
                    is_first_term = (
                        year_of_study == 1 and sem.sequence == 1 and sem.semester_type == 'regular'
                    )
                    triggered_reasons = []
                    max_level = 'none'

                    active_rules = policy.warning_rule_ids.filtered(lambda r: r.active)
                    for rule in active_rules.filtered(lambda r: r.rule_type != 'consecutive_warnings'):
                        if rule.year_of_study not in (0, year_of_study):
                            continue
                        threshold = _dec(rule.threshold_value)
                        applicable = False
                        metric = Decimal('0')
                        if rule.rule_type == 'failed_credits_term':
                            applicable = True
                            metric = failed_credits
                        elif rule.rule_type == 'semester_gpa_first_term':
                            if is_first_term and term_gpa_credits > 0:
                                applicable = True
                                metric = semester_gpa_dec
                        elif rule.rule_type == 'semester_gpa':
                            if (not is_first_term) and term_gpa_credits > 0:
                                applicable = True
                                metric = semester_gpa_dec
                        elif rule.rule_type == 'cpa_year':
                            if cum_gpa_credits > 0:
                                applicable = True
                                metric = cpa_dec

                        if applicable and _compare_metric(metric, rule.operator, threshold):
                            triggered_reasons.append(rule.name)
                            if WARNING_RANK[rule.warning_level] > WARNING_RANK[max_level]:
                                max_level = rule.warning_level

                    if triggered_reasons:
                        consecutive_count = prev_regular_consecutive + 1
                        consec_dec = Decimal(consecutive_count)
                        for rule in active_rules.filtered(lambda r: r.rule_type == 'consecutive_warnings'):
                            if rule.year_of_study not in (0, year_of_study):
                                continue
                            if _compare_metric(consec_dec, rule.operator, _dec(rule.threshold_value)):
                                triggered_reasons.append(rule.name)
                                if WARNING_RANK[rule.warning_level] > WARNING_RANK[max_level]:
                                    max_level = rule.warning_level
                        warning_level = max_level
                        warning_reasons = '\n'.join(triggered_reasons)
                    else:
                        consecutive_count = 0
                        warning_level = 'none'
                        warning_reasons = False

                    if sem.semester_type == 'regular':
                        prev_regular_consecutive = consecutive_count

                vals = {
                    'policy_id': policy.id,
                    'year_of_study': year_of_study,
                    'attempted_credits': float(attempted_credits),
                    'earned_credits': float(earned_credits),
                    'non_gpa_earned_credits': float(non_gpa_earned_credits),
                    'gpa_credits': float(term_gpa_credits),
                    'failed_credits': float(failed_credits),
                    'semester_gpa': float(semester_gpa_dec),
                    'semester_rank': semester_rank,
                    'cumulative_earned_credits': float(cum_earned),
                    'cumulative_gpa_credits': float(cum_gpa_credits),
                    'cumulative_non_gpa_earned_credits': float(cum_non_gpa_earned),
                    'cpa': float(cpa_dec),
                    'academic_rank': academic_rank,
                    'warning_level': warning_level,
                    'warning_reasons': warning_reasons,
                    'consecutive_warning_count': consecutive_count,
                    'computed_at': now,
                    'computed_by_id': self.env.uid,
                }
                if existing_summary:
                    existing_summary.write(vals)
                    result_summaries |= existing_summary
                else:
                    created = self.create([vals | {'student_id': student.id, 'semester_id': sem.id}])
                    existing_by_sem[sem.id] = created
                    result_summaries |= created

        return result_summaries

    @api.model
    def recompute_for_semester(self, semester):
        self._check_office('write')
        if not isinstance(semester, models.BaseModel):
            semester = self.env['tbu.semester'].browse(int(semester))
        semester.ensure_one()
        records = self.env['tbu.academic.record'].search([
            ('semester_id', '=', semester.id),
            ('state', '=', 'official'),
        ])
        summaries = self.search([('semester_id', '=', semester.id)])
        students = records.mapped('student_id') | summaries.mapped('student_id')
        return self.recompute_for_students(students, from_semester=semester)

    def action_recompute(self):
        self._check_office('write')
        for summary in self:
            self.recompute_for_students(summary.student_id, from_semester=summary.semester_id)
        return True

    @api.model
    def build_student_transcript_data(self, student):
        AcademicRecord = self.env['tbu.academic.record']
        AcademicRecord.check_access('read')
        self.check_access('read')
        student = AcademicRecord._record_arg('tbu.student', student)
        student.check_access('read')

        if not self.env.su and self.env.user.has_group('tbu_base.group_tbu_student'):
            if student.user_id != self.env.user:
                raise AccessError(_('Chỉ được xem bảng điểm của chính mình.'))

        records = AcademicRecord.search(
            [('student_id', '=', student.id), ('state', '=', 'official')],
            order='semester_start_date asc, course_code asc, attempt_number asc, id asc',
        )
        summaries = self.search(
            [('student_id', '=', student.id)],
            order='semester_start_date asc, id asc',
        )

        record_items = []
        for rec in records:
            record_items.append({
                'id': rec.id,
                'semester_code': rec.semester_code or '',
                'semester_name': rec.semester_name or '',
                'semester_start_date': rec.semester_start_date,
                'course_code': rec.course_code or '',
                'course_name': rec.course_name or '',
                'credits_snapshot': rec.credits_snapshot,
                'attempt_number': rec.attempt_number,
                'revision': rec.revision,
                'score_10': rec.score_10,
                'letter_grade': rec.letter_grade or '',
                'score_4': rec.score_4,
                'is_passed': rec.is_passed,
                'is_exempt': rec.is_exempt,
                'exclude_from_gpa': rec.exclude_from_gpa,
            })

        summary_items = []
        for s in summaries:
            summary_items.append({
                'id': s.id,
                'semester_code': s.semester_code or '',
                'semester_name': s.semester_name or '',
                'semester_start_date': s.semester_start_date,
                'semester_type': s.semester_type or '',
                'year_of_study': s.year_of_study,
                'attempted_credits': s.attempted_credits,
                'earned_credits': s.earned_credits,
                'non_gpa_earned_credits': s.non_gpa_earned_credits,
                'gpa_credits': s.gpa_credits,
                'failed_credits': s.failed_credits,
                'semester_gpa': s.semester_gpa,
                'semester_rank': s.semester_rank or '',
                'cumulative_earned_credits': s.cumulative_earned_credits,
                'cumulative_gpa_credits': s.cumulative_gpa_credits,
                'cumulative_non_gpa_earned_credits': s.cumulative_non_gpa_earned_credits,
                'cpa': s.cpa,
                'academic_rank': s.academic_rank or '',
                'warning_level': s.warning_level,
                'warning_level_label': WARNING_LEVEL_LABELS.get(s.warning_level, ''),
                'warning_reasons': s.warning_reasons or '',
                'consecutive_warning_count': s.consecutive_warning_count,
                'policy_code': s.policy_code or '',
            })

        return {
            'student': {
                'id': student.id,
                'student_code': student.student_code or '',
                'name': student.name or '',
                'cohort_name': student.cohort_name or '',
                'major_name': student.major_name or '',
                'faculty_name': student.faculty_name or '',
            },
            'records': record_items,
            'summaries': summary_items,
            'latest_summary': summary_items[-1] if summary_items else None,
        }

    @api.model
    def export_student_transcript_pdf(self, student):
        data = self.build_student_transcript_data(student)
        font_reg, font_bold, supports_unicode = _resolve_pdf_fonts()

        def txt(val):
            raw = '' if val is False or val is None else str(val)
            return raw if supports_unicode else _ascii_fallback(raw)

        buf = BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=landscape(A4),
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=14 * mm,
            bottomMargin=14 * mm,
            title=txt(f"Bang diem - {data['student']['student_code']}"),
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'TBUTitle', parent=styles['Title'], fontName=font_bold, fontSize=15, leading=20, alignment=1,
        )
        section_style = ParagraphStyle(
            'TBUSection', parent=styles['Heading2'], fontName=font_bold, fontSize=11, leading=15, spaceBefore=8, spaceAfter=4,
        )
        normal_style = ParagraphStyle(
            'TBUNormal', parent=styles['Normal'], fontName=font_reg, fontSize=9, leading=12,
        )

        st = data['student']
        story = [
            Paragraph(txt('BẢNG ĐIỂM HỌC TẬP CHÍNH THỨC (TBU-UIS)'), title_style),
            Spacer(1, 4 * mm),
            Paragraph(
                f"<b>{txt('Mã SV:')}</b> {xml_escape(txt(st['student_code']))} &nbsp;&nbsp; "
                f"<b>{txt('Họ và tên:')}</b> {xml_escape(txt(st['name']))} &nbsp;&nbsp; "
                f"<b>{txt('Khóa:')}</b> {xml_escape(txt(st['cohort_name']))} &nbsp;&nbsp; "
                f"<b>{txt('Ngành:')}</b> {xml_escape(txt(st['major_name']))} &nbsp;&nbsp; "
                f"<b>{txt('Khoa:')}</b> {xml_escape(txt(st['faculty_name']))}",
                normal_style,
            ),
            Spacer(1, 4 * mm),
            Paragraph(txt('1. Kết quả học tập các học phần chính thức'), section_style),
        ]

        grade_rows = [[
            txt('Học kỳ'), txt('Mã HP'), txt('Tên học phần'), txt('TC'),
            txt('Lần'), txt('Điểm 10'), txt('Chữ'), txt('Điểm 4'), txt('Kết quả'),
        ]]
        for r in data['records']:
            s10 = '-' if r['score_10'] is False or r['score_10'] is None else f"{r['score_10']:.1f}"
            s4 = '-' if r['score_4'] is False or r['score_4'] is None else f"{r['score_4']:.1f}"
            res_label = 'Đạt' if r['is_passed'] else 'Không đạt'
            if r['is_exempt']:
                res_label = 'Miễn/Đạt'
            grade_rows.append([
                txt(r['semester_code']),
                txt(r['course_code']),
                Paragraph(xml_escape(txt(r['course_name'])), normal_style),
                f"{r['credits_snapshot']:g}",
                str(r['attempt_number']),
                s10,
                txt(r['letter_grade'] or '-'),
                s4,
                txt(res_label),
            ])
        if len(grade_rows) == 1:
            grade_rows.append([txt('Chưa có kết quả chính thức'), '', '', '', '', '', '', '', ''])

        grade_table = Table(
            grade_rows,
            colWidths=[26 * mm, 24 * mm, 82 * mm, 16 * mm, 14 * mm, 22 * mm, 18 * mm, 22 * mm, 32 * mm],
            repeatRows=1,
        )
        grade_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), font_bold),
            ('FONTNAME', (0, 1), (-1, -1), font_reg),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E8EEF5')),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#B0BEC5')),
            ('ALIGN', (3, 0), (7, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        story.append(grade_table)
        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph(txt('2. Tổng kết GPA / CPA và Cảnh báo học vụ theo học kỳ'), section_style))

        sum_rows = [[
            txt('Học kỳ'), txt('TC đạt'), txt('TC tính GPA'), txt('GPA kỳ'),
            txt('Xếp loại kỳ'), txt('TC tích lũy'), txt('CPA'), txt('Xếp loại TL'), txt('Cảnh báo'),
        ]]
        for s in data['summaries']:
            sum_rows.append([
                txt(s['semester_code']),
                f"{s['earned_credits']:g}",
                f"{s['gpa_credits']:g}",
                f"{s['semester_gpa']:.2f}",
                txt(s['semester_rank'] or '-'),
                f"{s['cumulative_earned_credits']:g}",
                f"{s['cpa']:.2f}",
                txt(s['academic_rank'] or '-'),
                txt(s['warning_level_label']),
            ])
        if len(sum_rows) == 1:
            sum_rows.append([txt('Chưa có tổng kết học kỳ'), '', '', '', '', '', '', '', ''])

        sum_table = Table(
            sum_rows,
            colWidths=[28 * mm, 20 * mm, 24 * mm, 22 * mm, 36 * mm, 26 * mm, 22 * mm, 36 * mm, 42 * mm],
            repeatRows=1,
        )
        sum_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), font_bold),
            ('FONTNAME', (0, 1), (-1, -1), font_reg),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E8EEF5')),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#B0BEC5')),
            ('ALIGN', (1, 0), (3, -1), 'CENTER'),
            ('ALIGN', (5, 0), (6, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        story.append(sum_table)

        doc.build(story)
        return buf.getvalue()

    @api.model
    def export_student_transcript_xlsx(self, student):
        data = self.build_student_transcript_data(student)
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output, {
            'in_memory': True,
            'strings_to_formulas': False,
            'strings_to_urls': False,
        })

        title_fmt = workbook.add_format({'bold': True, 'font_size': 13})
        bold_fmt = workbook.add_format({'bold': True})
        header_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#D9E1F2', 'border': 1, 'align': 'center', 'valign': 'vcenter',
        })
        cell_fmt = workbook.add_format({'border': 1, 'valign': 'vcenter'})
        num_1_fmt = workbook.add_format({'border': 1, 'num_format': '0.0', 'align': 'right'})
        num_2_fmt = workbook.add_format({'border': 1, 'num_format': '0.00', 'align': 'right'})
        int_fmt = workbook.add_format({'border': 1, 'align': 'center'})

        st = data['student']

        # Sheet 1: BangDiem
        ws1 = workbook.add_worksheet('BangDiem')
        ws1.write(0, 0, 'BẢNG ĐIỂM HỌC TẬP CHÍNH THỨC (TBU-UIS)', title_fmt)
        ws1.write(2, 0, 'Mã sinh viên:', bold_fmt)
        ws1.write_string(2, 1, _safe_xlsx_text(st['student_code']))
        ws1.write(2, 2, 'Họ và tên:', bold_fmt)
        ws1.write_string(2, 3, _safe_xlsx_text(st['name']))
        ws1.write(3, 0, 'Khóa:', bold_fmt)
        ws1.write_string(3, 1, _safe_xlsx_text(st['cohort_name']))
        ws1.write(3, 2, 'Ngành / Khoa:', bold_fmt)
        ws1.write_string(3, 3, _safe_xlsx_text(f"{st['major_name']} - {st['faculty_name']}"))

        headers1 = [
            'Học kỳ', 'Mã học phần', 'Tên học phần', 'Tín chỉ', 'Lần học',
            'Phiên bản', 'Điểm hệ 10', 'Điểm chữ', 'Điểm hệ 4', 'Kết quả', 'Miễn', 'Ngoài GPA',
        ]
        for col, h in enumerate(headers1):
            ws1.write(5, col, h, header_fmt)

        for idx, rec in enumerate(data['records'], start=6):
            ws1.write_string(idx, 0, _safe_xlsx_text(rec['semester_code']), cell_fmt)
            ws1.write_string(idx, 1, _safe_xlsx_text(rec['course_code']), cell_fmt)
            ws1.write_string(idx, 2, _safe_xlsx_text(rec['course_name']), cell_fmt)
            ws1.write(idx, 3, rec['credits_snapshot'], num_1_fmt)
            ws1.write(idx, 4, rec['attempt_number'], int_fmt)
            ws1.write(idx, 5, rec['revision'], int_fmt)
            if rec['score_10'] is False or rec['score_10'] is None:
                ws1.write(idx, 6, '', cell_fmt)
            else:
                ws1.write(idx, 6, rec['score_10'], num_1_fmt)
            ws1.write_string(idx, 7, _safe_xlsx_text(rec['letter_grade'] or ''), int_fmt)
            if rec['score_4'] is False or rec['score_4'] is None:
                ws1.write(idx, 8, '', cell_fmt)
            else:
                ws1.write(idx, 8, rec['score_4'], num_1_fmt)
            ws1.write(idx, 9, 'Đạt' if rec['is_passed'] else 'Không đạt', cell_fmt)
            ws1.write(idx, 10, 'Có' if rec['is_exempt'] else 'Không', int_fmt)
            ws1.write(idx, 11, 'Có' if rec['exclude_from_gpa'] else 'Không', int_fmt)

        ws1.set_column(0, 1, 14)
        ws1.set_column(2, 2, 34)
        ws1.set_column(3, 11, 13)

        # Sheet 2: TongKetHocKy
        ws2 = workbook.add_worksheet('TongKetHocKy')
        ws2.write(0, 0, 'TỔNG KẾT HỌC KỲ & CẢNH BÁO HỌC VỤ', title_fmt)
        headers2 = [
            'Học kỳ', 'Năm thứ', 'TC học', 'TC đạt', 'TC ngoài GPA', 'TC tính GPA',
            'TC không đạt', 'GPA học kỳ', 'Xếp loại kỳ', 'TC tích lũy', 'TC tính CPA',
            'CPA', 'Xếp loại tích lũy', 'Cảnh báo học vụ', 'Số kỳ CB liên tiếp',
        ]
        for col, h in enumerate(headers2):
            ws2.write(2, col, h, header_fmt)

        for idx, s in enumerate(data['summaries'], start=3):
            ws2.write_string(idx, 0, _safe_xlsx_text(s['semester_code']), cell_fmt)
            ws2.write(idx, 1, s['year_of_study'], int_fmt)
            ws2.write(idx, 2, s['attempted_credits'], num_1_fmt)
            ws2.write(idx, 3, s['earned_credits'], num_1_fmt)
            ws2.write(idx, 4, s['non_gpa_earned_credits'], num_1_fmt)
            ws2.write(idx, 5, s['gpa_credits'], num_1_fmt)
            ws2.write(idx, 6, s['failed_credits'], num_1_fmt)
            ws2.write(idx, 7, s['semester_gpa'], num_2_fmt)
            ws2.write_string(idx, 8, _safe_xlsx_text(s['semester_rank']), cell_fmt)
            ws2.write(idx, 9, s['cumulative_earned_credits'], num_1_fmt)
            ws2.write(idx, 10, s['cumulative_gpa_credits'], num_1_fmt)
            ws2.write(idx, 11, s['cpa'], num_2_fmt)
            ws2.write_string(idx, 12, _safe_xlsx_text(s['academic_rank']), cell_fmt)
            ws2.write_string(idx, 13, _safe_xlsx_text(s['warning_level_label']), cell_fmt)
            ws2.write(idx, 14, s['consecutive_warning_count'], int_fmt)

        ws2.set_column(0, 0, 14)
        ws2.set_column(1, 14, 15)

        workbook.close()
        return output.getvalue()
