from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL, float_compare

from odoo.addons.tbu_scheduling.models.resources import WEEKDAYS

from .enrollment_lock import (
    ACADEMIC_FINANCE,
    ACADEMIC_INTERNAL,
    OFFICE,
    OFFICE_ADMIN,
    SECTION_READ_GROUPS,
    STUDENT_READ_GROUPS,
    lock_enrollment_resources,
)


ENROLLMENT_STATES = [
    ('enrolled', 'Đã đăng ký'),
    ('dropped', 'Đã rút'),
    ('cancelled', 'Đã hủy'),
]
ENROLLMENT_TYPES = [
    ('normal', 'Đăng ký lần đầu'),
    ('retake', 'Học lại'),
    ('improvement', 'Học cải thiện'),
    ('override', 'Đặc cách / Phòng Đào tạo'),
]
ENROLLMENT_TYPE_LABELS = dict(ENROLLMENT_TYPES)

SAFE_LABEL_FIELDS = frozenset({
    'student_code',
    'student_name',
    'section_code',
    'section_name',
    'course_code',
    'course_name',
    'semester_code',
    'semester_name',
    'lecturer_name',
    'schedule_summary',
})
PROTECTED_WRITE_FIELDS = SAFE_LABEL_FIELDS | frozenset({
    'semester_id',
    'course_id',
    'faculty_id',
    'credits_snapshot',
    'state',
    'enrollment_type',
    'idempotency_key',
    'enrolled_at',
    'enrolled_by_id',
    'dropped_at',
    'dropped_by_id',
    'drop_reason',
    'cancelled_at',
    'cancelled_by_id',
    'cancel_reason',
})
CREATE_BLOCKED_FIELDS = PROTECTED_WRITE_FIELDS - frozenset({'state', 'enrollment_type', 'idempotency_key'})


class TbuEnrollment(models.Model):
    _name = 'tbu.enrollment'
    _description = 'Đăng ký học phần'
    _rec_name = 'display_name'
    _rec_names_search = [
        'student_code',
        'student_name',
        'section_code',
        'course_code',
        'course_name',
        'semester_code',
    ]
    _order = 'semester_id desc, student_code asc, course_code asc, id desc'

    student_id = fields.Many2one(
        'tbu.student',
        string='Sinh viên',
        required=True,
        index=True,
        ondelete='restrict',
        groups=STUDENT_READ_GROUPS,
    )
    section_id = fields.Many2one(
        'tbu.class.section',
        string='Lớp học phần',
        required=True,
        index=True,
        ondelete='restrict',
        groups=SECTION_READ_GROUPS,
    )
    period_id = fields.Many2one(
        'tbu.enrollment.period',
        string='Đợt đăng ký',
        required=True,
        index=True,
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
    )
    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ',
        related='section_id.semester_id',
        store=True,
        readonly=True,
        index=True,
        ondelete='restrict',
        groups=ACADEMIC_FINANCE,
    )
    course_id = fields.Many2one(
        'tbu.course',
        string='Học phần',
        related='section_id.course_id',
        store=True,
        readonly=True,
        index=True,
        ondelete='restrict',
        groups=OFFICE_ADMIN,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty',
        string='Khoa quản lý SV',
        related='student_id.faculty_id',
        store=True,
        readonly=True,
        index=True,
        ondelete='restrict',
        groups=ACADEMIC_FINANCE,
    )
    credits_snapshot = fields.Float(
        'Tín chỉ ghi nhận',
        required=True,
        digits=(5, 2),
        readonly=True,
        copy=False,
    )
    state = fields.Selection(
        ENROLLMENT_STATES,
        string='Trạng thái',
        required=True,
        index=True,
        default='enrolled',
        readonly=True,
        copy=False,
    )
    enrollment_type = fields.Selection(
        ENROLLMENT_TYPES,
        string='Loại đăng ký',
        required=True,
        index=True,
        default='normal',
        readonly=True,
    )
    idempotency_key = fields.Char(
        'Khóa chống trùng lặp',
        index=True,
        trim=True,
        default=False,
        copy=False,
        groups=ACADEMIC_INTERNAL,
    )
    enrolled_at = fields.Datetime(
        'Thời điểm đăng ký',
        required=True,
        default=fields.Datetime.now,
        readonly=True,
        copy=False,
    )
    enrolled_by_id = fields.Many2one(
        'res.users',
        string='Người đăng ký',
        ondelete='restrict',
        default=False,
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
    )
    dropped_at = fields.Datetime(
        'Thời điểm rút',
        default=False,
        readonly=True,
        copy=False,
    )
    dropped_by_id = fields.Many2one(
        'res.users',
        string='Người rút',
        ondelete='restrict',
        default=False,
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
    )
    drop_reason = fields.Char(
        'Lý do rút',
        default=False,
        trim=True,
        readonly=True,
        copy=False,
    )
    cancelled_at = fields.Datetime(
        'Thời điểm hủy',
        default=False,
        readonly=True,
        copy=False,
    )
    cancelled_by_id = fields.Many2one(
        'res.users',
        string='Người hủy',
        ondelete='restrict',
        default=False,
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
    )
    cancel_reason = fields.Char(
        'Lý do hủy',
        default=False,
        trim=True,
        readonly=True,
        copy=False,
    )

    student_code = fields.Char(
        'Mã sinh viên',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        index=True,
        readonly=True,
    )
    student_name = fields.Char(
        'Họ tên sinh viên',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    section_code = fields.Char(
        'Mã lớp học phần',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        index=True,
        readonly=True,
    )
    section_name = fields.Char(
        'Tên lớp học phần',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    course_code = fields.Char(
        'Mã học phần',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        index=True,
        readonly=True,
    )
    course_name = fields.Char(
        'Tên học phần',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    semester_code = fields.Char(
        'Mã học kỳ',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        index=True,
        readonly=True,
    )
    semester_name = fields.Char(
        'Tên học kỳ',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    lecturer_name = fields.Char(
        'Giảng viên phụ trách',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    schedule_summary = fields.Char(
        'Tóm tắt lịch học',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )

    _student_section_enrolled_uniq = models.UniqueIndex(
        "(student_id, section_id) WHERE state = 'enrolled'",
        'Sinh viên đã đăng ký vào lớp học phần này.',
    )
    _student_semester_course_enrolled_uniq = models.UniqueIndex(
        "(student_id, semester_id, course_id) WHERE state = 'enrolled'",
        'Sinh viên đã đăng ký một lớp khác của cùng học phần trong học kỳ này.',
    )
    _student_semester_idempotency_uniq = models.UniqueIndex(
        "(student_id, semester_id, idempotency_key) WHERE idempotency_key IS NOT NULL AND idempotency_key <> ''",
        'Yêu cầu đăng ký trùng mã idempotency_key trong học kỳ này.',
    )
    _credits_snapshot_positive_check = models.Constraint(
        'CHECK (credits_snapshot > 0)',
        'Số tín chỉ ghi nhận khi đăng ký phải lớn hơn 0.',
    )
    _student_semester_state_idx = models.Index('(student_id, semester_id, state)')
    _section_state_idx = models.Index('(section_id, state)')
    _faculty_state_idx = models.Index('(faculty_id, semester_id, state)')

    def _has_field_access(self, field, operation):
        if operation == 'write' and not self.env.su and field.name in PROTECTED_WRITE_FIELDS:
            return False
        return super()._has_field_access(field, operation)

    def _order_to_sql(self, table, order, reverse=False):
        if (order or self._order) == self._order and not self._has_field_access(self._fields['semester_id'], 'read'):
            order = 'semester_code desc, student_code asc, course_code asc, id desc'
        return super()._order_to_sql(table, order, reverse)

    @api.depends('student_code', 'section_code', 'semester_code')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f'[{rec.student_code or ""}] {rec.section_code or ""} ({rec.semester_code or ""})'

    @api.model
    def _format_section_schedule_summary(self, section_sudo):
        days = dict(WEEKDAYS)
        schedules = section_sudo.schedule_ids.sorted(
            key=lambda s: (
                s.day_of_week or '',
                s.start_minute or 0,
                s.start_date or fields.Date.context_today(self),
                s.id,
            )
        )
        parts = []
        for sched in schedules:
            day_label = days.get(sched.day_of_week, '')
            start_slot = sched.start_slot_id
            end_slot = sched.end_slot_id
            slot_label = (
                f'Tiết {start_slot.period_number}–{end_slot.period_number} '
                f'({start_slot.start_time}–{end_slot.end_time})'
                if start_slot and end_slot
                else (sched.slot_label or '')
            )
            room_code = sched.room_id.code or sched.room_code or ''
            parts.append(f'{day_label} ({slot_label}, {room_code})')
        return '; '.join(parts) if parts else False

    @api.depends(
        'student_id.student_code',
        'student_id.name',
        'section_id.code',
        'section_id.name',
        'section_id.course_id.code',
        'section_id.course_id.name',
        'section_id.semester_id.code',
        'section_id.semester_id.name',
        'section_id.lecturer_id.name',
        'section_id.schedule_ids.day_of_week',
        'section_id.schedule_ids.start_minute',
        'section_id.schedule_ids.start_date',
        'section_id.schedule_ids.start_slot_id.period_number',
        'section_id.schedule_ids.end_slot_id.period_number',
        'section_id.schedule_ids.start_slot_id.start_time',
        'section_id.schedule_ids.end_slot_id.end_time',
        'section_id.schedule_ids.slot_label',
        'section_id.schedule_ids.room_id.code',
        'section_id.schedule_ids.room_code',
    )
    def _compute_safe_labels(self):
        for rec in self:
            student = rec.student_id
            section = rec.section_id
            course = section.course_id
            semester = section.semester_id
            rec.student_code = student.student_code or False
            rec.student_name = student.name or False
            rec.section_code = section.code or False
            rec.section_name = section.name or False
            rec.course_code = course.code or False
            rec.course_name = course.name or False
            rec.semester_code = semester.code or False
            rec.semester_name = semester.name or False
            rec.lecturer_name = section.lecturer_id.name or False
            rec.schedule_summary = self._format_section_schedule_summary(section)

    @api.constrains('idempotency_key')
    def _check_idempotency_key(self):
        for rec in self:
            self._validate_idempotency_key(rec.idempotency_key)

    @api.model
    def _validate_idempotency_key(self, idempotency_key):
        if idempotency_key in (False, None, ''):
            return False
        if not isinstance(idempotency_key, str):
            raise ValidationError(_('Mã idempotency_key không hợp lệ.'))
        key = idempotency_key.strip()
        if not key:
            return False
        if len(key) > 128 or any(not ch.isprintable() for ch in key):
            raise ValidationError(_('Mã idempotency_key dài tối đa 128 ký tự và không chứa ký tự điều khiển.'))
        return key

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        created = []
        for vals in vals_list:
            for fname in vals:
                if fname in CREATE_BLOCKED_FIELDS and fname in self._fields:
                    self.check_field_access(self._fields[fname], 'write')
            if vals.get('state') not in (None, False, 'enrolled'):
                raise UserError(_('Bản ghi đăng ký mới phải ở trạng thái Đã đăng ký.'))
            rec = self._execute_register(
                student=vals.get('student_id'),
                section=vals.get('section_id'),
                period=vals.get('period_id'),
                idempotency_key=vals.get('idempotency_key'),
                allow_override=(vals.get('enrollment_type') == 'override'),
            )
            created.append(rec.id)
        return self.browse(created)

    def write(self, vals):
        self.check_access('write')
        raise UserError(_(
            'Không thể sửa trực tiếp bản ghi đăng ký. Hãy dùng thao tác Rút học phần, Đổi lớp hoặc Hủy.'
        ))

    @api.ondelete(at_uninstall=False)
    def _unlink_forbidden(self):
        raise UserError(_(
            'Không thể xóa bản ghi đăng ký học phần để bảo toàn lịch sử học vụ và đối soát học phí.'
        ))

    # ------------------------------------------------------------------
    # Authorization & Lookup Helpers
    # ------------------------------------------------------------------

    @api.model
    def _resolve_single_record(self, model_name, value, error_msg):
        if isinstance(value, models.BaseModel):
            if value._name != model_name or len(value) != 1:
                raise ValidationError(error_msg)
            return self.env[model_name].browse(value.id)
        if isinstance(value, bool) or value is None or value == '':
            raise ValidationError(error_msg)
        try:
            rec_id = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(error_msg) from exc
        if rec_id <= 0:
            raise ValidationError(error_msg)
        return self.env[model_name].browse(rec_id)

    @api.model
    def _find_readable_record(self, record):
        return record.with_context(active_test=False).search([('id', '=', record.id)], limit=1)

    @api.model
    def _authorize_student_mutation(self, student, allow_override=False, override_msg=None):
        is_su = self.env.su
        is_office = not is_su and self.env.user.has_group(OFFICE)
        if is_su or is_office:
            return True
        if not self.env.user.has_group('tbu_base.group_tbu_student'):
            raise AccessError(_('Bạn không có quyền thực hiện thao tác đăng ký học phần.'))
        if allow_override:
            raise AccessError(override_msg or _('Chỉ Phòng Đào tạo mới được phép thực hiện thao tác đặc cách.'))
        if student != self.env.user.with_env(self.env)._get_tbu_student():
            raise AccessError(_('Sinh viên chỉ được phép thao tác đăng ký học phần cho chính mình.'))
        return False

    @api.model
    def _resolve_period_for_registration(self, student_sudo, semester_sudo, now):
        PeriodSudo = self.env['tbu.enrollment.period'].sudo()
        candidates = PeriodSudo.search([
            ('semester_id', '=', semester_sudo.id),
            ('state', '=', 'open'),
            ('active', '=', True),
            ('start_datetime', '<=', now),
            ('end_datetime', '>=', now),
        ], order='start_datetime desc, id desc')
        for period in candidates:
            if not period.cohort_ids or student_sudo.cohort_id in period.cohort_ids:
                return period
        raise ValidationError(_(
            'Hiện không có đợt đăng ký tín chỉ nào đang mở phù hợp với học kỳ và khóa của sinh viên.'
        ))

    @api.model
    def _check_course_eligibility(
        self,
        student,
        student_sudo,
        course_sudo,
        semester_sudo,
        period_sudo,
        active_enrollments,
        allow_override=False,
    ):
        """Kiểm tra điều kiện quy chế & CTĐT cho một học phần và trả về `enrollment_type`."""
        AcademicRecord = self.env['tbu.academic.record']
        passed_courses = AcademicRecord.get_student_passed_course_ids(
            student, include_equivalents=True, target_date=semester_sudo.start_date,
        )
        official_course_rec = AcademicRecord.search([
            ('student_id', '=', student_sudo.id),
            ('state', '=', 'official'),
            ('course_id', '=', course_sudo.id),
        ], limit=1)
        has_passed = course_sudo in passed_courses
        has_studied = has_passed or bool(official_course_rec)

        if has_studied and not period_sudo.allow_retake and not allow_override:
            raise ValidationError(_('Đợt đăng ký hiện tại không cho phép đăng ký học lại hoặc học cải thiện.'))

        if period_sudo.enforce_prerequisites and not allow_override:
            prereq_res = AcademicRecord.check_student_prerequisites(student, course_sudo.id, semester_sudo.id)
            if prereq_res['missing_prerequisites']:
                codes = ', '.join(r['required_course_code'] for r in prereq_res['missing_prerequisites'])
                raise ValidationError(_('Chưa đạt học phần tiên quyết: %s.', codes))
            if prereq_res['missing_previous']:
                codes = ', '.join(r['required_course_code'] for r in prereq_res['missing_previous'])
                raise ValidationError(_('Chưa hoàn thành học phần học trước: %s.', codes))
            if prereq_res['missing_corequisites']:
                enrolled_course_ids = set(active_enrollments.mapped('course_id').ids)
                for rule in prereq_res['missing_corequisites']:
                    accepted = {rule['required_course_id'], *(rule.get('equivalent_course_ids') or [])}
                    if not (enrolled_course_ids & accepted):
                        raise ValidationError(_(
                            'Thiếu học phần song hành trong cùng học kỳ: %s.',
                            rule['required_course_code'],
                        ))

        if not period_sudo.allow_cross_curriculum and not allow_override:
            curriculum = self.env['tbu.curriculum'].sudo().get_approved_curriculum(
                student_sudo.major_id.id, student_sudo.cohort_id.id,
            )
            if not curriculum:
                raise ValidationError(_(
                    'Chưa có Chương trình đào tạo được phê duyệt cho ngành và khóa của sinh viên.'
                ))
            match = curriculum.contains_course(
                course_sudo.id, include_equivalents=True, target_date=semester_sudo.start_date,
            )
            if not match.get('matched'):
                raise ValidationError(_(
                    'Học phần %s không thuộc Chương trình đào tạo đã phê duyệt của sinh viên.',
                    course_sudo.code,
                ))

        if allow_override:
            return 'override'
        if has_passed:
            return 'improvement'
        if has_studied:
            return 'retake'
        return 'normal'

    @api.model
    def _check_drop_preconditions(
        self,
        student,
        student_sudo,
        target_sudo,
        period_sudo,
        active_enrollments,
        now,
        ignore_min_credits=False,
        replacement_course_id=None,
    ):
        """Kiểm tra điều kiện rút/đổi một bản ghi đang `enrolled`."""
        if target_sudo.state != 'enrolled':
            raise UserError(_('Chỉ có thể rút học phần đang ở trạng thái Đã đăng ký.'))
        if not student_sudo.active or student_sudo.academic_status != 'studying':
            raise ValidationError(_('Sinh viên không ở trạng thái đang học.'))

        if not period_sudo.active or period_sudo.state != 'open':
            raise ValidationError(_('Đợt đăng ký của học phần này không còn ở trạng thái Đang mở.'))
        drop_deadline = period_sudo.allow_drop_until or period_sudo.end_datetime
        if not (period_sudo.start_datetime <= now <= drop_deadline):
            raise ValidationError(_('Đã hết thời hạn rút hoặc đổi học phần của đợt đăng ký.'))

        old_section = target_sudo.section_id
        if not old_section.active or old_section.state != 'open':
            raise ValidationError(_('Lớp học phần không còn ở trạng thái mở để rút.'))

        other_enrollments = active_enrollments - target_sudo
        if not ignore_min_credits and replacement_course_id is None:
            current_credits = sum(active_enrollments.mapped('credits_snapshot'))
            new_total = current_credits - target_sudo.credits_snapshot
            if (
                float_compare(period_sudo.min_credits, 0.0, precision_digits=2) > 0
                and float_compare(current_credits, period_sudo.min_credits, precision_digits=2) >= 0
                and float_compare(new_total, period_sudo.min_credits, precision_digits=2) < 0
            ):
                raise ValidationError(_(
                    'Không thể rút học phần vì tổng tín chỉ còn lại (%(total).2f) nhỏ hơn mức tối thiểu (%(min_c).2f).',
                    total=new_total,
                    min_c=period_sudo.min_credits,
                ))

        if (
            period_sudo.enforce_prerequisites
            and not ignore_min_credits
            and replacement_course_id != target_sudo.course_id.id
            and other_enrollments
        ):
            remaining_course_ids = set(other_enrollments.mapped('course_id').ids)
            if replacement_course_id:
                remaining_course_ids.add(replacement_course_id)
            AcademicRecord = self.env['tbu.academic.record']
            for other_enr in other_enrollments:
                prereq_res = AcademicRecord.check_student_prerequisites(
                    student, other_enr.course_id.id, target_sudo.semester_id.id,
                )
                for rule in prereq_res['missing_corequisites']:
                    accepted = {rule['required_course_id'], *(rule.get('equivalent_course_ids') or [])}
                    if target_sudo.course_id.id in accepted and not ((remaining_course_ids - {other_enr.course_id.id}) & accepted):
                        raise ValidationError(_(
                            'Không thể rút học phần %(dropped)s vì đang là môn song hành bắt buộc của %(dep)s.',
                            dropped=target_sudo.course_code,
                            dep=other_enr.course_code,
                        ))

    @api.model
    def _execute_register(
        self,
        student,
        section,
        period=None,
        idempotency_key=None,
        allow_override=False,
        drop_target=None,
    ):
        """Thực thi khóa giao dịch, kiểm tra đầy đủ điều kiện và tạo `tbu.enrollment`."""
        student = self._resolve_single_record('tbu.student', student, _('Sinh viên không hợp lệ.'))
        section = self._resolve_single_record('tbu.class.section', section, _('Lớp học phần không hợp lệ.'))
        self._authorize_student_mutation(
            student,
            allow_override=allow_override,
            override_msg=_('Chỉ Phòng Đào tạo mới được phép truyền allow_override=True.'),
        )
        if not self._find_readable_record(student):
            raise ValidationError(_('Hồ sơ sinh viên không tồn tại.'))
        key = self._validate_idempotency_key(idempotency_key)

        explicit_period = self.env['tbu.enrollment.period']
        if period not in (None, False, ''):
            explicit_period = self._resolve_single_record(
                'tbu.enrollment.period', period, _('Đợt đăng ký tín chỉ không hợp lệ.'),
            )

        section_visible = self._find_readable_record(section)
        period_visible = not explicit_period or self._find_readable_record(explicit_period)
        if not section_visible or not period_visible:
            if key:
                # A caller can replay their own registration after its section or period closes.
                existing = self.sudo().search([
                    ('student_id', '=', student.id),
                    ('section_id', '=', section.id),
                    ('idempotency_key', '=', key),
                ], limit=1)
                if existing and (not explicit_period or existing.period_id.id == explicit_period.id):
                    return existing.with_env(self.env)
            if not section_visible:
                raise ValidationError(_('Lớp học phần không hợp lệ.'))
            raise ValidationError(_('Đợt đăng ký tín chỉ không hợp lệ.'))

        EnrollmentSudo = self.sudo()
        student_sudo = student.sudo()
        section_sudo = section.sudo()
        drop_sudo = drop_target.sudo() if drop_target is not None else EnrollmentSudo.browse()
        now = fields.Datetime.now()
        if explicit_period:
            period_sudo = explicit_period.sudo()
        elif drop_sudo:
            period_sudo = drop_sudo.period_id
        else:
            period_sudo = self._resolve_period_for_registration(student_sudo, section_sudo.semester_id, now)
        lock_sections = drop_sudo.section_id | section_sudo

        with lock_enrollment_resources(self.env, student_sudo, lock_sections) as deltas:
            if key:
                existing = EnrollmentSudo.search([
                    ('student_id', '=', student_sudo.id),
                    ('semester_id', '=', section_sudo.semester_id.id),
                    ('idempotency_key', '=', key),
                ], limit=1)
                if existing:
                    return existing.with_env(self.env)

            if not student_sudo.active or student_sudo.academic_status != 'studying':
                raise ValidationError(_('Chỉ sinh viên đang ở trạng thái Đang học và hoạt động mới được đăng ký tín chỉ.'))

            if not period_sudo.active or period_sudo.state != 'open':
                raise ValidationError(_('Đợt đăng ký tín chỉ không ở trạng thái Đang mở.'))
            if not (period_sudo.start_datetime <= now <= period_sudo.end_datetime):
                raise ValidationError(_('Hiện không nằm trong khung thời gian đăng ký của đợt.'))
            if period_sudo.cohort_ids and student_sudo.cohort_id not in period_sudo.cohort_ids:
                raise ValidationError(_('Khóa tuyển sinh của sinh viên không thuộc phạm vi đợt đăng ký này.'))

            if not section_sudo.active or section_sudo.state != 'open':
                raise ValidationError(_('Lớp học phần không ở trạng thái Mở đăng ký.'))
            if section_sudo.semester_id != period_sudo.semester_id:
                raise ValidationError(_('Lớp học phần không thuộc học kỳ của đợt đăng ký.'))
            if not section_sudo.course_id.active:
                raise ValidationError(_('Học phần của lớp không còn hoạt động.'))
            if section_sudo.enrolled_count >= section_sudo.max_capacity:
                raise ValidationError(_('Lớp học phần đã đủ sĩ số.'))

            semester_sudo = section_sudo.semester_id
            course_sudo = section_sudo.course_id
            active_enrollments = EnrollmentSudo.search([
                ('student_id', '=', student_sudo.id),
                ('semester_id', '=', semester_sudo.id),
                ('state', '=', 'enrolled'),
            ])

            if drop_sudo:
                if drop_sudo.student_id != student_sudo:
                    raise AccessError(_('Bản ghi đăng ký cũ không thuộc sinh viên được chọn.'))
                if drop_sudo.section_id == section_sudo:
                    raise ValidationError(_('Lớp học phần mới phải khác lớp học phần hiện tại.'))
                self._check_drop_preconditions(
                    student=student,
                    student_sudo=student_sudo,
                    target_sudo=drop_sudo,
                    period_sudo=period_sudo,
                    active_enrollments=active_enrollments,
                    now=now,
                    ignore_min_credits=allow_override,
                    replacement_course_id=course_sudo.id,
                )
                remaining_enrollments = active_enrollments - drop_sudo
            else:
                remaining_enrollments = active_enrollments

            if remaining_enrollments.filtered(lambda e: e.section_id == section_sudo):
                raise ValidationError(_('Sinh viên đã đăng ký vào lớp học phần này.'))
            if remaining_enrollments.filtered(lambda e: e.course_id == course_sudo):
                raise ValidationError(_('Sinh viên đã đăng ký một lớp khác của cùng học phần trong học kỳ này.'))

            enrollment_type = self._check_course_eligibility(
                student=student,
                student_sudo=student_sudo,
                course_sudo=course_sudo,
                semester_sudo=semester_sudo,
                period_sudo=period_sudo,
                active_enrollments=remaining_enrollments,
                allow_override=allow_override,
            )

            new_credits = course_sudo.credits
            if float_compare(new_credits, 0.0, precision_digits=2) <= 0:
                raise ValidationError(_('Số tín chỉ ghi nhận khi đăng ký phải lớn hơn 0.'))

            remaining_credits = sum(remaining_enrollments.mapped('credits_snapshot'))
            new_total_credits = remaining_credits + new_credits
            if not allow_override and float_compare(new_total_credits, period_sudo.max_credits, precision_digits=2) > 0:
                raise ValidationError(_(
                    'Tổng số tín chỉ đăng ký (%(total).2f) vượt quá giới hạn tối đa của đợt (%(limit).2f).',
                    total=new_total_credits,
                    limit=period_sudo.max_credits,
                ))
            if (
                drop_sudo
                and not allow_override
                and float_compare(period_sudo.min_credits, 0.0, precision_digits=2) > 0
                and float_compare(sum(active_enrollments.mapped('credits_snapshot')), period_sudo.min_credits, precision_digits=2) >= 0
                and float_compare(new_total_credits, period_sudo.min_credits, precision_digits=2) < 0
            ):
                raise ValidationError(_(
                    'Tổng số tín chỉ sau khi đổi lớp (%(total).2f) nhỏ hơn mức tối thiểu (%(min_c).2f).',
                    total=new_total_credits,
                    min_c=period_sudo.min_credits,
                ))

            existing_sections = remaining_enrollments.mapped('section_id')
            if not allow_override and existing_sections:
                conflicts = section_sudo.check_sections_time_conflict(existing_sections)
                if conflicts:
                    conflict = conflicts[0]
                    other_id = (
                        conflict['section_b_id']
                        if conflict['section_a_id'] == section_sudo.id
                        else conflict['section_a_id']
                    )
                    other_sec = EnrollmentSudo.env['tbu.class.section'].browse(other_id)
                    day_label = dict(WEEKDAYS).get(conflict['day_of_week'], conflict['day_of_week'])
                    raise ValidationError(_(
                        'Trùng thời khóa biểu với lớp %(other)s vào %(day)s.',
                        other=other_sec.code,
                        day=day_label,
                    ))

            if drop_sudo:
                old_section_id = drop_sudo.section_id.id
                super(TbuEnrollment, drop_sudo).write({
                    'state': 'dropped',
                    'dropped_at': now,
                    'dropped_by_id': self.env.uid,
                    'drop_reason': _('Đổi sang lớp %s', section_sudo.code),
                })
                # Flush state='dropped' before inserting new enrollment so partial unique
                # index (student_id, semester_id, course_id) WHERE state = 'enrolled' is released.
                drop_sudo.flush_recordset(['state'])
                deltas[old_section_id] = deltas.get(old_section_id, 0) - 1

            create_vals = {
                'student_id': student_sudo.id,
                'section_id': section_sudo.id,
                'period_id': period_sudo.id,
                'credits_snapshot': new_credits,
                'state': 'enrolled',
                'enrollment_type': enrollment_type,
                'idempotency_key': key,
                'enrolled_at': now,
                'enrolled_by_id': self.env.uid,
            }
            new_rec = super(TbuEnrollment, self.sudo()).create([create_vals])
            deltas[section_sudo.id] = deltas.get(section_sudo.id, 0) + 1

        return new_rec.with_env(self.env)

    # ------------------------------------------------------------------
    # Public Mutation APIs
    # ------------------------------------------------------------------

    @api.model
    def register_enrollment(self, student, section, period=None, idempotency_key=None, allow_override=False):
        return self._execute_register(
            student=student,
            section=section,
            period=period,
            idempotency_key=idempotency_key,
            allow_override=bool(allow_override),
        )

    def drop_enrollment(self, enrollment=None, reason='', ignore_min_credits=False):
        target = enrollment if enrollment is not None else self
        target = self._resolve_single_record('tbu.enrollment', target, _('Bản ghi đăng ký không hợp lệ.'))

        is_su = self.env.su
        is_office = not is_su and self.env.user.has_group(OFFICE)
        if not (is_su or is_office):
            if not self.env.user.has_group('tbu_base.group_tbu_student'):
                raise AccessError(_('Bạn không có quyền rút học phần.'))
            if ignore_min_credits:
                raise AccessError(_('Chỉ Phòng Đào tạo mới được bỏ qua kiểm tra tín chỉ tối thiểu khi rút học phần.'))
        if not self._find_readable_record(target):
            if is_su or is_office:
                raise ValidationError(_('Bản ghi đăng ký không hợp lệ.'))
            raise AccessError(_('Sinh viên chỉ được rút học phần của chính mình.'))
        if not (is_su or is_office):
            self._authorize_student_mutation(target.student_id)

        target_sudo = target.sudo()
        student_sudo = target_sudo.student_id
        section_sudo = target_sudo.section_id
        student = target.student_id if not is_su and not is_office else student_sudo
        now = fields.Datetime.now()

        with lock_enrollment_resources(self.env, student_sudo, section_sudo) as deltas:
            active_enrollments = self.env['tbu.enrollment'].sudo().search([
                ('student_id', '=', student_sudo.id),
                ('semester_id', '=', target_sudo.semester_id.id),
                ('state', '=', 'enrolled'),
            ])
            self._check_drop_preconditions(
                student=student,
                student_sudo=student_sudo,
                target_sudo=target_sudo,
                period_sudo=target_sudo.period_id,
                active_enrollments=active_enrollments,
                now=now,
                ignore_min_credits=bool(ignore_min_credits),
            )
            super(TbuEnrollment, target_sudo).write({
                'state': 'dropped',
                'dropped_at': now,
                'dropped_by_id': self.env.uid,
                'drop_reason': (reason or '').strip() or False,
            })
            deltas[section_sudo.id] = -1
        return True

    def action_drop(self):
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo mới được thực hiện thao tác này từ giao diện quản trị.'))
        for rec in self:
            rec.drop_enrollment(reason=_('Phòng Đào tạo rút học phần'), ignore_min_credits=True)
        return True

    @api.model
    def swap_section(self, old_enrollment, new_section, idempotency_key=None):
        old_enr = self._resolve_single_record('tbu.enrollment', old_enrollment, _('Bản ghi đăng ký cũ không hợp lệ.'))
        is_staff = self.env.su or self.env.user.has_group(OFFICE)
        if not is_staff and not self.env.user.has_group('tbu_base.group_tbu_student'):
            raise AccessError(_('Bạn không có quyền đổi lớp học phần.'))
        if not self._find_readable_record(old_enr):
            if is_staff:
                raise ValidationError(_('Bản ghi đăng ký cũ không hợp lệ.'))
            raise AccessError(_('Sinh viên chỉ được đổi lớp học phần của chính mình.'))

        return self._execute_register(
            student=old_enr.student_id,
            section=new_section,
            idempotency_key=idempotency_key,
            allow_override=False,
            drop_target=old_enr,
        )

    def action_cancel(self, reason=''):
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được phép hủy bản ghi đăng ký học phần.'))
        self.check_access('write')
        clean_reason = (reason or '').strip()
        if not clean_reason:
            raise ValidationError(_('Vui lòng nhập lý do hủy bản ghi đăng ký.'))
        now = fields.Datetime.now()
        for rec_sudo in self.sudo().sorted(key=lambda r: (r.student_id.id, r.section_id.id, r.id)):
            with lock_enrollment_resources(self.env, rec_sudo.student_id, rec_sudo.section_id) as deltas:
                if rec_sudo.state != 'enrolled':
                    raise UserError(_('Chỉ có thể hủy bản ghi đăng ký đang ở trạng thái Đã đăng ký.'))
                super(TbuEnrollment, rec_sudo).write({
                    'state': 'cancelled',
                    'cancelled_at': now,
                    'cancelled_by_id': self.env.uid,
                    'cancel_reason': clean_reason,
                })
                deltas[rec_sudo.section_id.id] = -1
        return True

    def action_cancel_from_ui(self):
        return self.action_cancel(reason=_('Phòng Đào tạo hủy bản ghi đăng ký'))

    # ------------------------------------------------------------------
    # Public Read & Portal Helpers
    # ------------------------------------------------------------------

    def _read_enrollment_keys(self):
        self.check_access('read')
        if not self:
            return {}
        self.flush_recordset(['student_id', 'section_id', 'semester_id', 'course_id'])
        return {
            eid: (student_id, section_id, semester_id, course_id)
            for eid, student_id, section_id, semester_id, course_id in self.env.execute_query(SQL(
                'SELECT id, student_id, section_id, semester_id, course_id FROM tbu_enrollment WHERE id IN %s',
                tuple(self.ids),
            ))
        }

    @api.model
    def get_student_enrollments(self, student, semester=None, states=('enrolled',)):
        self.check_access('read')
        student = self._resolve_single_record('tbu.student', student, _('Sinh viên không hợp lệ.'))
        if not self._find_readable_record(student):
            raise AccessError(_('Chỉ được xem danh sách đăng ký của chính mình.'))
        if not self.env.su and self.env.user.has_group('tbu_base.group_tbu_student'):
            if student != self.env.user.with_env(self.env)._get_tbu_student():
                raise AccessError(_('Chỉ được xem danh sách đăng ký của chính mình.'))

        domain = [('student_id', '=', student.id)]
        if states:
            domain.append(('state', 'in', list(states)))
        records = self.search(domain)
        if semester:
            sem_id = semester.id if isinstance(semester, models.BaseModel) else int(semester)
            keys = records._read_enrollment_keys()
            records = records.filtered(lambda r: keys[r.id][2] == sem_id)
        return records

    @api.model
    def get_student_schedule_entries(self, student, semester=None):
        enrollments = self.get_student_enrollments(student, semester=semester, states=('enrolled',))
        if not enrollments:
            return []
        keys = enrollments._read_enrollment_keys()
        enr_by_section = {keys[enr.id][1]: enr for enr in enrollments}
        section_ids = list(enr_by_section.keys())

        schedules = self.env['tbu.class.schedule'].sudo().search([
            ('section_id', 'in', section_ids),
            ('section_state', 'in', ('open', 'locked', 'closed')),
            ('section_id.active', '=', True),
        ])
        schedules = schedules.sorted(
            key=lambda s: (s.day_of_week or '', s.start_minute or 0, s.start_date or fields.Date.context_today(self), s.id)
        )
        days = dict(WEEKDAYS)
        entries = []
        for sched in schedules:
            enr = enr_by_section.get(sched.section_id.id)
            if not enr:
                continue
            entries.append({
                'enrollment_id': enr.id,
                'section_code': enr.section_code,
                'section_name': enr.section_name,
                'course_code': enr.course_code,
                'course_name': enr.course_name,
                'semester_code': enr.semester_code,
                'semester_name': enr.semester_name,
                'day_of_week': sched.day_of_week,
                'day_label': days.get(sched.day_of_week, ''),
                'slot_label': sched.slot_label,
                'start_minute': sched.start_minute,
                'end_minute': sched.end_minute,
                'start_date': sched.start_date,
                'end_date': sched.end_date,
                'room_code': sched.room_code,
                'room_name': sched.room_name,
                'lecturer_name': sched.lecturer_name,
                'section_state': sched.section_state,
            })
        return entries

    @api.model
    def get_student_portal_enrollment_context(self, student):
        """Tổng hợp dữ liệu an toàn cho màn hình Đăng ký tín chỉ Portal Sinh viên."""
        self.check_access('read')
        student = self._resolve_single_record('tbu.student', student, _('Sinh viên không hợp lệ.'))
        if not self._find_readable_record(student):
            raise AccessError(_('Chỉ được xem cổng đăng ký của chính mình.'))
        if not self.env.su and self.env.user.has_group('tbu_base.group_tbu_student'):
            if student != self.env.user.with_env(self.env)._get_tbu_student():
                raise AccessError(_('Chỉ được xem cổng đăng ký của chính mình.'))

        student_sudo = student.sudo()
        now = fields.Datetime.now()
        periods = self.env['tbu.enrollment.period'].sudo().search([
            ('state', '=', 'open'),
            ('active', '=', True),
        ], order='start_datetime desc, id desc')
        matched_periods = [
            p for p in periods
            if not p.cohort_ids or student_sudo.cohort_id in p.cohort_ids
        ]
        selected_period = next(
            (
                p for p in matched_periods
                if p.start_datetime <= now <= (p.allow_drop_until or p.end_datetime)
                or p.start_datetime <= now <= p.end_datetime
            ),
            matched_periods[0] if matched_periods else None,
        )

        if not selected_period:
            enrolled_records = self.get_student_enrollments(student, states=('enrolled',))
            return {
                'period': None,
                'enrolled_items': [],
                'open_sections': [],
                'current_credits': sum(enrolled_records.mapped('credits_snapshot')),
                'min_credits': 0.0,
                'max_credits': 0.0,
            }

        semester_sudo = selected_period.semester_id
        effective_drop_until = selected_period.effective_drop_until()
        can_register_window = bool(selected_period.start_datetime <= now <= selected_period.end_datetime)
        can_drop_window = bool(selected_period.start_datetime <= now <= effective_drop_until)

        enrolled_records = self.get_student_enrollments(student, semester=semester_sudo, states=('enrolled',))
        enrolled_sudo = enrolled_records.sudo()
        enrolled_sections = enrolled_sudo.mapped('section_id')
        enrolled_section_ids = set(enrolled_sections.ids)
        enrolled_course_ids = set(enrolled_sudo.mapped('course_id').ids)
        current_credits = sum(enrolled_records.mapped('credits_snapshot'))

        AcademicRecord = self.env['tbu.academic.record']
        passed_courses = AcademicRecord.get_student_passed_course_ids(
            student, include_equivalents=True, target_date=semester_sudo.start_date,
        )
        official_course_ids = set(
            AcademicRecord.search([
                ('student_id', '=', student_sudo.id),
                ('state', '=', 'official'),
            ]).mapped('course_id').ids
        )
        curriculum = (
            self.env['tbu.curriculum'].sudo().get_approved_curriculum(
                student_sudo.major_id.id, student_sudo.cohort_id.id,
            )
            if not selected_period.allow_cross_curriculum
            else self.env['tbu.curriculum'].sudo()
        )

        open_section_recs = self.env['tbu.class.section'].sudo().search([
            ('semester_id', '=', semester_sudo.id),
            ('state', '=', 'open'),
            ('active', '=', True),
        ], order='course_code asc, code asc, id asc')

        course_eval_cache = {}
        open_sections_data = []
        for sec in open_section_recs:
            course = sec.course_id
            if course.id not in course_eval_cache:
                has_passed = course in passed_courses
                has_studied = has_passed or (course.id in official_course_ids)
                if has_passed:
                    enr_type = 'improvement'
                elif has_studied:
                    enr_type = 'retake'
                else:
                    enr_type = 'normal'

                prereq_info = None
                if selected_period.enforce_prerequisites:
                    prereq_info = AcademicRecord.check_student_prerequisites(student, course.id, semester_sudo.id)

                in_curriculum = True
                if not selected_period.allow_cross_curriculum:
                    in_curriculum = bool(
                        curriculum and curriculum.contains_course(
                            course.id, include_equivalents=True, target_date=semester_sudo.start_date,
                        ).get('matched')
                    )

                course_eval_cache[course.id] = {
                    'enr_type': enr_type,
                    'has_studied': has_studied,
                    'prereq_info': prereq_info,
                    'in_curriculum': in_curriculum,
                }

            cinfo = course_eval_cache[course.id]
            eligible = False
            status_code = 'eligible'
            status_message = _('Đủ điều kiện đăng ký')

            if sec.id in enrolled_section_ids:
                status_code = 'already_enrolled'
                status_message = _('Đã đăng ký lớp này')
            elif course.id in enrolled_course_ids:
                status_code = 'same_course_enrolled'
                status_message = _('Đã đăng ký lớp khác của học phần này')
            elif not can_register_window:
                status_code = 'closed_window'
                status_message = _('Ngoài thời gian đăng ký mới')
            elif student_sudo.academic_status != 'studying' or not student_sudo.active:
                status_code = 'student_inactive'
                status_message = _('Sinh viên không ở trạng thái đang học')
            elif sec.enrolled_count >= sec.max_capacity:
                status_code = 'full'
                status_message = _('Lớp học phần đã đủ sĩ số')
            elif not cinfo['in_curriculum']:
                status_code = 'outside_curriculum'
                status_message = _('Ngoài Chương trình đào tạo')
            elif cinfo['has_studied'] and not selected_period.allow_retake:
                status_code = 'retake_disallowed'
                status_message = _('Đợt không cho phép học lại / cải thiện')
            elif cinfo['prereq_info'] and cinfo['prereq_info']['missing_prerequisites']:
                codes = ', '.join(r['required_course_code'] for r in cinfo['prereq_info']['missing_prerequisites'])
                status_code = 'missing_prereq'
                status_message = _('Thiếu tiên quyết: %s', codes)
            elif cinfo['prereq_info'] and cinfo['prereq_info']['missing_previous']:
                codes = ', '.join(r['required_course_code'] for r in cinfo['prereq_info']['missing_previous'])
                status_code = 'missing_previous'
                status_message = _('Thiếu học trước: %s', codes)
            elif cinfo['prereq_info'] and cinfo['prereq_info']['missing_corequisites']:
                missing_co = []
                for rule in cinfo['prereq_info']['missing_corequisites']:
                    accepted = {rule['required_course_id'], *(rule.get('equivalent_course_ids') or [])}
                    if not (enrolled_course_ids & accepted):
                        missing_co.append(rule['required_course_code'])
                if missing_co:
                    status_code = 'missing_coreq'
                    status_message = _('Thiếu song hành: %s', ', '.join(missing_co))
            if status_code == 'eligible' and float_compare(
                current_credits + course.credits, selected_period.max_credits, precision_digits=2,
            ) > 0:
                status_code = 'max_credits'
                status_message = _('Vượt quá tối đa %.2f tín chỉ', selected_period.max_credits)
            if status_code == 'eligible' and enrolled_sections:
                conflicts = sec.check_sections_time_conflict(enrolled_sections)
                if conflicts:
                    other_ids = {
                        c['section_b_id'] if c['section_a_id'] == sec.id else c['section_a_id']
                        for c in conflicts
                    }
                    other_codes = ', '.join(
                        self.env['tbu.class.section'].sudo().browse(list(other_ids)).mapped('code')
                    )
                    status_code = 'time_conflict'
                    status_message = _('Trùng lịch học với %s', other_codes)

            if status_code == 'eligible':
                eligible = True

            open_sections_data.append({
                'section_id': sec.id,
                'course_id': course.id,
                'code': sec.code,
                'name': sec.name,
                'course_code': sec.course_code,
                'course_name': sec.course_name,
                'credits': course.credits,
                'lecturer_name': sec.lecturer_name or '',
                'schedule_summary': self._format_section_schedule_summary(sec) or '',
                'enrolled_count': sec.enrolled_count,
                'max_capacity': sec.max_capacity,
                'remaining_seats': max(0, sec.max_capacity - sec.enrolled_count),
                'eligible': eligible,
                'status_code': status_code,
                'status_message': status_message,
                'enrollment_type': cinfo['enr_type'],
                'enrollment_type_label': ENROLLMENT_TYPE_LABELS.get(cinfo['enr_type'], ''),
            })

        enrolled_items = []
        for enr, enr_sudo in zip(enrolled_records, enrolled_sudo):
            sec = enr_sudo.section_id
            can_drop = True
            drop_blocked_reason = ''
            try:
                self._check_drop_preconditions(
                    student=student,
                    student_sudo=student_sudo,
                    target_sudo=enr_sudo,
                    period_sudo=selected_period,
                    active_enrollments=enrolled_sudo,
                    now=now,
                )
            except (UserError, ValidationError) as exc:
                can_drop = False
                drop_blocked_reason = str(exc)

            swap_options = []
            if can_drop_window and can_register_window and sec.state == 'open' and sec.active:
                other_sections = enrolled_sections - sec
                for cand in open_section_recs:
                    if cand.id == sec.id or cand.id in enrolled_section_ids or cand.enrolled_count >= cand.max_capacity:
                        continue
                    same_course = cand.course_id.id == enr_sudo.course_id.id
                    if not same_course:
                        if cand.course_id.id in enrolled_course_ids:
                            continue
                        cinfo = course_eval_cache.get(cand.course_id.id)
                        if not cinfo or not cinfo['in_curriculum'] or (cinfo['has_studied'] and not selected_period.allow_retake):
                            continue
                        if cinfo['prereq_info'] and (
                            cinfo['prereq_info']['missing_prerequisites'] or cinfo['prereq_info']['missing_previous']
                        ):
                            continue
                    swap_total = current_credits - enr_sudo.credits_snapshot + cand.course_id.credits
                    if float_compare(swap_total, selected_period.max_credits, precision_digits=2) > 0:
                        continue
                    if other_sections and cand.check_sections_time_conflict(other_sections):
                        continue
                    swap_options.append({
                        'section_id': cand.id,
                        'code': cand.code,
                        'name': cand.name,
                        'course_code': cand.course_code,
                        'schedule_summary': self._format_section_schedule_summary(cand) or '',
                        'remaining_seats': max(0, cand.max_capacity - cand.enrolled_count),
                        'same_course': same_course,
                    })

            enrolled_items.append({
                'enrollment_id': enr.id,
                'section_code': enr.section_code,
                'section_name': enr.section_name,
                'course_code': enr.course_code,
                'course_name': enr.course_name,
                'credits_snapshot': enr.credits_snapshot,
                'enrollment_type': enr.enrollment_type,
                'enrollment_type_label': ENROLLMENT_TYPE_LABELS.get(enr.enrollment_type, ''),
                'lecturer_name': enr.lecturer_name or '',
                'schedule_summary': enr.schedule_summary or '',
                'enrolled_at': enr.enrolled_at,
                'section_state': sec.state,
                'can_drop': can_drop,
                'drop_blocked_reason': drop_blocked_reason,
                'swap_options': swap_options,
            })

        return {
            'period': {
                'id': selected_period.id,
                'code': selected_period.code,
                'name': selected_period.name,
                'semester_code': selected_period.semester_code,
                'semester_name': selected_period.semester_name,
                'cohort_names': selected_period.cohort_names,
                'start_datetime': selected_period.start_datetime,
                'end_datetime': selected_period.end_datetime,
                'allow_drop_until': selected_period.allow_drop_until,
                'effective_drop_until': effective_drop_until,
                'min_credits': selected_period.min_credits,
                'max_credits': selected_period.max_credits,
                'enforce_prerequisites': selected_period.enforce_prerequisites,
                'allow_retake': selected_period.allow_retake,
                'allow_cross_curriculum': selected_period.allow_cross_curriculum,
                'can_register': can_register_window,
                'can_drop': can_drop_window,
            },
            'enrolled_items': enrolled_items,
            'open_sections': open_sections_data,
            'current_credits': current_credits,
            'min_credits': selected_period.min_credits,
            'max_credits': selected_period.max_credits,
        }
