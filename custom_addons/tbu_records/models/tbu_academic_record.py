import logging
import math

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL, float_compare


_logger = logging.getLogger(__name__)
OFFICE = 'tbu_base.group_tbu_academic_office'
INTERNAL = ','.join(('tbu_base.group_tbu_sys_admin', OFFICE, 'tbu_base.group_tbu_faculty_leader'))
SOURCES = [
    ('historical_import', 'Import dữ liệu lịch sử'),
    ('recognized_transfer', 'Công nhận / Chuyển đổi điểm'),
    ('grading_publish', 'Công bố từ Khảo thí'),
    ('adjustment', 'Điều chỉnh / Phúc khảo'),
]
ATTEMPT_KEY = ('student_id', 'course_id', 'semester_id', 'attempt_number')
AUDIT_FIELDS = (
    'supersedes_id', 'superseded_by_id', 'published_by_id', 'published_at',
    'cancelled_by_id', 'cancelled_at', 'cancel_reason',
)
DISPLAY_FIELDS = {
    'student_code': 'student_id.student_code',
    'student_name': 'student_id.name',
    'course_code': 'course_id.code',
    'course_name': 'course_id.name',
    'semester_code': 'semester_id.code',
    'semester_name': 'semester_id.name',
    'faculty_name': 'student_id.faculty_id.name',
    'semester_start_date': 'semester_id.start_date',
}


class OptionalScore(fields.Float):
    """Keep an unreported score distinct from the numeric score zero."""

    def convert_to_column(self, value, record, values=None, validate=True):
        if value is None or value is False:
            return None
        return super().convert_to_column(value, record, values, validate)

    def convert_to_cache(self, value, records, validate=True):
        if value is None or value is False:
            return None
        return super().convert_to_cache(value, records, validate)

    def convert_to_record(self, value, record):
        return False if value is None else value


class TbuAcademicRecord(models.Model):
    _name = 'tbu.academic.record'
    _description = 'Kết quả học tập chính thức'
    _rec_name = 'display_name'
    _rec_names_search = ['student_code', 'student_name', 'course_code', 'course_name', 'semester_code', 'external_ref']
    _order = 'student_id asc, semester_id desc, course_id asc, attempt_number desc, revision desc, id desc'

    student_id = fields.Many2one('tbu.student', string='Sinh viên', required=True, index=True, ondelete='restrict')
    course_id = fields.Many2one('tbu.course', string='Học phần', required=True, index=True, ondelete='restrict')
    semester_id = fields.Many2one('tbu.semester', string='Học kỳ', required=True, index=True, ondelete='restrict')
    faculty_id = fields.Many2one(
        related='student_id.faculty_id', store=True, index=True, readonly=True, ondelete='restrict', groups=INTERNAL,
    )
    attempt_number = fields.Integer('Lần học', required=True, index=True, default=1)
    revision = fields.Integer('Phiên bản', required=True, default=1, copy=False)
    source_type = fields.Selection(SOURCES, 'Nguồn', required=True, default='historical_import', index=True)
    state = fields.Selection([
        ('draft', 'Nháp'), ('official', 'Chính thức'), ('superseded', 'Đã thay thế'), ('cancelled', 'Đã hủy'),
    ], 'Trạng thái', required=True, default='draft', readonly=True, copy=False, index=True)
    credits_snapshot = fields.Float('Tín chỉ ghi nhận', required=True, digits=(5, 2), default=0)
    score_10 = OptionalScore('Điểm hệ 10', digits=(4, 2), default=False)
    letter_grade = fields.Char('Điểm chữ', trim=True)
    score_4 = OptionalScore('Điểm hệ 4', digits=(4, 2), default=False)
    is_passed = fields.Boolean('Đạt', required=True, index=True, default=False)
    external_ref = fields.Char('Mã tham chiếu', index=True, trim=True, copy=False, groups=INTERNAL)
    note = fields.Text('Ghi chú')
    supersedes_id = fields.Many2one(
        'tbu.academic.record', string='Thay thế', index=True, ondelete='restrict', readonly=True, copy=False, groups=INTERNAL,
    )
    superseded_by_id = fields.Many2one(
        'tbu.academic.record', string='Bản thay thế', index=True, ondelete='restrict', readonly=True, copy=False, groups=INTERNAL,
    )
    published_by_id = fields.Many2one(
        'res.users', string='Người công bố', ondelete='restrict', readonly=True, copy=False, groups=INTERNAL,
    )
    published_at = fields.Datetime('Ngày công bố', readonly=True, copy=False, groups=INTERNAL)
    cancelled_by_id = fields.Many2one(
        'res.users', string='Người hủy', ondelete='restrict', readonly=True, copy=False, groups=INTERNAL,
    )
    cancelled_at = fields.Datetime('Ngày hủy', readonly=True, copy=False, groups=INTERNAL)
    cancel_reason = fields.Char('Lý do hủy', readonly=True, copy=False, groups=INTERNAL)
    student_code = fields.Char('Mã sinh viên', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    student_name = fields.Char('Tên sinh viên', compute='_compute_safe_labels', compute_sudo=True, store=True)
    course_code = fields.Char('Mã học phần', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    course_name = fields.Char('Tên học phần', compute='_compute_safe_labels', compute_sudo=True, store=True)
    semester_code = fields.Char('Mã học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    semester_name = fields.Char('Tên học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True)
    faculty_name = fields.Char('Tên khoa', compute='_compute_safe_labels', compute_sudo=True, store=True)
    semester_start_date = fields.Date('Ngày bắt đầu học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True)

    _record_revision_uniq = models.Constraint(
        'UNIQUE (student_id, course_id, semester_id, attempt_number, revision)', 'Phiên bản kết quả học tập đã tồn tại.',
    )
    _single_official_per_attempt_uniq = models.UniqueIndex(
        "(student_id, course_id, semester_id, attempt_number) WHERE state = 'official'",
        'Mỗi lần học chỉ được có một bản ghi chính thức.',
    )
    _external_ref_uniq = models.UniqueIndex(
        "(external_ref) WHERE external_ref IS NOT NULL AND TRIM(external_ref) <> ''", 'Mã tham chiếu đã tồn tại.',
    )
    _attempt_positive_check = models.Constraint('CHECK (attempt_number >= 1)', 'Lần học phải lớn hơn hoặc bằng 1.')
    _revision_positive_check = models.Constraint('CHECK (revision >= 1)', 'Phiên bản phải lớn hơn hoặc bằng 1.')
    _credits_snapshot_positive_check = models.Constraint(
        'CHECK (credits_snapshot > 0)', 'Tín chỉ ghi nhận phải lớn hơn 0.',
    )
    _score_10_range_check = models.Constraint(
        'CHECK (score_10 IS NULL OR (score_10 >= 0 AND score_10 <= 10))', 'Điểm hệ 10 nằm ngoài khoảng 0–10.',
    )
    _score_4_range_check = models.Constraint(
        'CHECK (score_4 IS NULL OR (score_4 >= 0 AND score_4 <= 4))', 'Điểm hệ 4 nằm ngoài khoảng 0–4.',
    )
    _official_passed_lookup_idx = models.Index('(student_id, state, is_passed, course_id)')
    _faculty_state_lookup_idx = models.Index('(faculty_id, state, semester_id)')

    @api.depends(*DISPLAY_FIELDS.values())
    def _compute_safe_labels(self):
        for record in self:
            for field, path in DISPLAY_FIELDS.items():
                values = record.mapped(path)
                record[field] = values[0] if values else False

    @api.depends('student_code', 'course_code', 'semester_code', 'attempt_number', 'revision')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f'{record.student_code} / {record.course_code} / {record.semester_code} ({record.attempt_number}.{record.revision})'

    def _has_field_access(self, field, operation):
        if operation == 'write' and (field.name == 'faculty_id' or field.name in DISPLAY_FIELDS):
            return False
        return super()._has_field_access(field, operation)

    @api.model
    def _validate_number_input(self, vals):
        for field, max_value in [('score_10', 10), ('score_4', 4), ('credits_snapshot', None)]:
            value = vals.get(field)
            if value is None or value is False:
                continue
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError) as error:
                raise ValidationError(_('Giá trị số không hợp lệ.')) from error
            if not math.isfinite(number) or (
                max_value is not None and (float_compare(number, 0, precision_digits=2) < 0
                                           or float_compare(number, max_value, precision_digits=2) > 0)
            ):
                raise ValidationError(_('Giá trị số ngoài phạm vi cho phép.'))

    @api.constrains('score_10', 'score_4', 'credits_snapshot', 'attempt_number', 'revision')
    def _check_numeric_bounds(self):
        for record in self:
            record._validate_number_input({
                'score_10': record.score_10, 'score_4': record.score_4, 'credits_snapshot': record.credits_snapshot,
            })
            if min(record.attempt_number, record.revision) < 1 or float_compare(record.credits_snapshot, 0, precision_digits=2) <= 0:
                raise ValidationError(_('Lần học, phiên bản và tín chỉ ghi nhận phải lớn hơn 0.'))

    @api.constrains('letter_grade')
    def _check_letter_grade(self):
        for grade in self.mapped('letter_grade'):
            if grade and (len(grade) > 10 or any(not character.isprintable() for character in grade)):
                raise ValidationError(_('Điểm chữ dài tối đa 10 ký tự và không chứa ký tự điều khiển.'))

    @api.constrains('supersedes_id', 'superseded_by_id', 'state', *ATTEMPT_KEY)
    def _check_supersede_consistency(self):
        for record in self:
            for other in record.supersedes_id | record.superseded_by_id:
                if other == record or any(record[field] != other[field] for field in ATTEMPT_KEY):
                    raise ValidationError(_('Bản ghi thay thế phải cùng sinh viên, học phần, học kỳ và lần học.'))

    @api.model
    def _prepare_record(self, vals):
        vals = dict(vals)
        self._validate_number_input(vals)
        if vals.get('credits_snapshot') is None and vals.get('course_id'):
            vals['credits_snapshot'] = self.env['tbu.course'].browse(vals['course_id']).credits
        if vals.get('external_ref'):
            vals['external_ref'] = vals['external_ref'].strip()
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        prepared = []
        defaults = self.default_get(['course_id'])
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft':
                raise UserError(_('Kết quả học tập mới phải ở trạng thái Nháp.'))
            prepared.append(self._prepare_record(defaults | vals | dict.fromkeys(AUDIT_FIELDS, False) | {'state': 'draft'}))
        return super().create(prepared)

    def write(self, vals):
        self.check_access('write')
        if any(record.state != 'draft' for record in self):
            raise UserError(_('Bản ghi kết quả ngoài trạng thái Nháp là bất biến.'))
        if 'state' in vals or set(AUDIT_FIELDS).intersection(vals):
            raise UserError(_('Chỉ các thao tác công bố và hủy mới thay đổi trạng thái hoặc nhật ký.'))
        self._validate_number_input(vals)
        if vals.get('external_ref'):
            vals = vals | {'external_ref': vals['external_ref'].strip()}
        return super().write(vals)

    @api.onchange('course_id')
    def _onchange_course(self):
        if self.state == 'draft' and self.course_id:
            self.credits_snapshot = self.course_id.credits

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unreferenced_draft(self):
        if any(record.state != 'draft' for record in self):
            raise UserError(_('Chỉ có thể xóa bản ghi kết quả học tập ở trạng thái Nháp.'))
        if self.search_count(['|', ('supersedes_id', 'in', self.ids), ('superseded_by_id', 'in', self.ids)], limit=1):
            raise UserError(_('Không thể xóa bản ghi đang được tham chiếu.'))

    def _check_office(self, operation):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được thực hiện thao tác này.'))

    @api.model
    def _lock_student_history(self, students):
        if not students:
            return
        students.check_access('write')
        students.sorted('id').lock_for_update(allow_referencing=True)
        # Advance the row version without changing student data. At REPEATABLE READ
        # a transaction with older history must retry, even for different semesters.
        self.env.cr.execute(SQL(
            "UPDATE %s SET write_date = write_date WHERE id IN %s",
            SQL.identifier(students._table), tuple(students.ids),
        ))

    def _attempt_domain(self):
        self.ensure_one()
        return [(field, '=', self[field].id if field.endswith('_id') else self[field]) for field in ATTEMPT_KEY]

    def _supersede(self):
        super(TbuAcademicRecord, self).write({'state': 'superseded'})
        self.flush_recordset(['state'])

    def action_publish(self):
        self._check_office('write')
        with self.env.cr.savepoint():
            self._lock_student_history(self.student_id)
            for record in self:
                if record.state != 'draft':
                    raise UserError(_('Chỉ có thể công bố bản ghi Nháp.'))
                old = self.search([*record._attempt_domain(), ('state', '=', 'official')], limit=1)
                if old and (
                    (record.supersedes_id != old and (record.supersedes_id or record.source_type != 'adjustment'))
                    or record.revision <= old.revision
                ):
                    raise ValidationError(_('Đã có bản chính thức cho lần học này. Hãy tạo bản điều chỉnh mới.'))
                if old:
                    old._supersede()
                super(TbuAcademicRecord, record).write({
                    'state': 'official', 'published_by_id': self.env.uid, 'published_at': fields.Datetime.now(),
                    'supersedes_id': old.id or record.supersedes_id.id,
                })
                if old:
                    super(TbuAcademicRecord, old).write({'superseded_by_id': record.id})
                _logger.info('Academic record %s published by user %s', record.id, self.env.uid)
        return True

    def action_create_adjustment(self):
        self.ensure_one()
        self._check_office('write')
        self.browse().check_access('create')
        self._lock_student_history(self.student_id)
        if self.state != 'official':
            raise UserError(_('Chỉ có thể điều chỉnh bản ghi chính thức.'))
        latest = self.search(self._attempt_domain(), order='revision desc', limit=1)
        vals = self.copy_data({'revision': latest.revision + 1, 'source_type': 'adjustment'})[0]
        record = super().create(vals | {'state': 'draft', 'supersedes_id': self.id})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': record.id,
                'view_mode': 'form', 'target': 'current'}

    def action_cancel(self, reason=''):
        self._check_office('write')
        self._lock_student_history(self.student_id)
        reason = (reason or '').strip()
        for record in self:
            if record.state not in ('draft', 'official'):
                raise UserError(_('Chỉ có thể hủy bản ghi Nháp hoặc Chính thức.'))
            if record.state == 'official' and not reason:
                raise ValidationError(_('Vui lòng nhập lý do hủy bản ghi Chính thức.'))
        result = super().write({
            'state': 'cancelled', 'cancelled_by_id': self.env.uid,
            'cancelled_at': fields.Datetime.now(), 'cancel_reason': reason,
        })
        _logger.info('Academic records %s cancelled by user %s', self.ids, self.env.uid)
        return result

    def action_cancel_draft(self):
        self._check_office('write')
        if any(record.state != 'draft' for record in self):
            raise UserError(_('Chỉ có thể hủy bản ghi nháp bằng thao tác này.'))
        return self.action_cancel()

    @api.model
    def publish_official_record(self, vals):
        self._check_office('create')
        self._check_office('write')
        if not {'student_id', 'course_id', 'semester_id', 'is_passed'} <= vals.keys():
            raise ValidationError(_('Thiếu sinh viên, học phần, học kỳ hoặc kết quả Đạt.'))
        vals = self._prepare_record(vals)
        with self.env.cr.savepoint():
            student = self.env['tbu.student'].browse(vals['student_id'])
            self._lock_student_history(student)
            if vals.get('external_ref') and self.search_count([('external_ref', '=', vals['external_ref'])], limit=1):
                raise ValidationError(_('Mã tham chiếu đã tồn tại.'))
            base = [(field, '=', vals[field]) for field in ATTEMPT_KEY[:2]]
            if 'attempt_number' not in vals:
                history = self.search([*base, ('state', 'in', ['official', 'superseded'])])
                same_semester = history.filtered(
                    lambda record: record.state == 'official' and record.semester_id.id == vals['semester_id'],
                )
                vals['attempt_number'] = max(same_semester.mapped('attempt_number')) if same_semester else (
                    max(history.mapped('attempt_number'), default=0) + 1
                )
            siblings = self.search([(field, '=', vals[field]) for field in ATTEMPT_KEY])
            old = siblings.filtered(lambda record: record.state == 'official')
            if old:
                old._supersede()
            new = super().create(
                {'source_type': 'grading_publish'} | vals | dict.fromkeys(AUDIT_FIELDS, False) | {
                    'state': 'official', 'revision': max(siblings.mapped('revision'), default=0) + 1,
                    'supersedes_id': old.id, 'published_by_id': self.env.uid, 'published_at': fields.Datetime.now(),
                },
            )
            if old:
                super(TbuAcademicRecord, old).write({'superseded_by_id': new.id})
            _logger.info('Academic record %s published by user %s', new.id, self.env.uid)
            return new

    @api.model
    def _record_arg(self, model, value):
        if isinstance(value, models.BaseModel):
            value.ensure_one()
            if value._name != model:
                raise ValidationError(_('Kiểu bản ghi không hợp lệ.'))
            value = value.id
        result = self.env[model].browse(value)
        result.ensure_one()
        return result

    @api.model
    def _check_student(self, student):
        self.check_access('read')
        student = self._record_arg('tbu.student', student)
        student.check_access('read')
        is_portal = not self.env.su and self.env.user.has_group('tbu_base.group_tbu_student')
        if is_portal and student.user_id != self.env.user:
            raise AccessError(_('Chỉ được kiểm tra kết quả học tập của chính mình.'))
        return student, is_portal

    @api.model
    def check_student_prerequisites(self, student, course, target_semester=None):
        student, portal = self._check_student(student)
        course = self._record_arg('tbu.course', course)
        semester = self._record_arg('tbu.semester', target_semester) if target_semester else self.env['tbu.semester']
        # Portal cannot read curriculum/catalog models. After ownership is verified, only
        # static rules, course metadata and the semester date are read with elevation.
        if portal:
            course = course.sudo().exists()
            semester = semester.sudo().exists()
            if not course or not course.active or (target_semester and not semester):
                raise ValidationError(_('Học phần hoặc học kỳ không hợp lệ.'))
        else:
            course.check_access('read')
            semester.check_access('read')
        check_date = semester.start_date if semester else fields.Date.context_today(self)
        official = self.search([('student_id', '=', student.id), ('state', '=', 'official')])
        prior = official.filtered(lambda record: record.semester_start_date < check_date
                                  and record.semester_id.id != semester.id) if semester else official
        up_to = prior | official.filtered(lambda record: record.semester_id.id == semester.id) if semester else official
        details = course.get_course_conditions()
        params = self.env['tbu.system.parameter']
        if portal:
            # Only the configured require_passed flag is used; parameter values never leave this method.
            params = params.sudo()
        for kind, rules in details.items():
            for rule in rules:
                required = course.browse(rule['required_course_id'])
                equivalents = required.get_equivalent_courses(check_date)
                accepted = {required.id, *equivalents.ids}
                require_passed = kind == 'prerequisite'
                if kind == 'previous' and rule['rule_param_code']:
                    config = params.get_param_value(rule['rule_param_code'], target_date=check_date)
                    require_passed = isinstance(config, dict) and config.get('require_passed') is True
                candidates = up_to if kind == 'corequisite' else prior
                matched = candidates.filtered(
                    lambda record: record.course_id.id in accepted and (not require_passed or record.is_passed),
                )[:1]
                rule.pop('min_grade_note', None)
                rule.pop('rule_param_code', None)
                rule.update(
                    equivalent_course_ids=equivalents.ids, satisfied=bool(matched),
                    matched_record_id=matched.id, matched_course_id=matched.course_id.id,
                    is_equivalence=bool(matched and matched.course_id.id != required.id),
                )
        missing = {kind: [rule for rule in rules if not rule['satisfied']] for kind, rules in details.items()}
        return {
            'eligible': not any(missing.values()),
            'is_eligible_without_corequisite': not (missing['prerequisite'] or missing['previous']),
            'student_id': student.id, 'course_id': course.id, 'target_semester_id': semester.id,
            'details': details, 'missing_prerequisites': missing['prerequisite'],
            'missing_previous': missing['previous'], 'missing_corequisites': missing['corequisite'],
        }

    @api.model
    def get_student_passed_course_ids(self, student, include_equivalents=False, target_date=None):
        student, portal = self._check_student(student)
        passed = self.search([('student_id', '=', student.id), ('state', '=', 'official'), ('is_passed', '=', True)]).course_id
        if not include_equivalents:
            return passed
        date = fields.Date.to_date(target_date) if target_date else fields.Date.context_today(self)
        rules = self.env['tbu.course.equivalence']
        courses = self.env['tbu.course']
        if portal:
            # After the caller's results are selected by the original ACL, read only catalog equivalences.
            rules = rules.sudo()
            courses = courses.sudo()
        rules = rules.search([
            ('active', '=', True),
            '|', ('effective_from', '=', False), ('effective_from', '<=', date),
            '|', ('effective_to', '=', False), ('effective_to', '>=', date),
            '|', ('equivalent_course_id', 'in', passed.ids),
            '&', ('bidirectional', '=', True), ('course_id', 'in', passed.ids),
        ])
        substituted = rules.filtered(lambda rule: rule.equivalent_course_id.id in passed.ids).course_id
        substituted |= rules.filtered(lambda rule: rule.bidirectional and rule.course_id.id in passed.ids).equivalent_course_id
        return self.env['tbu.course'].browse(courses.search([
            ('active', '=', True), ('id', 'in', [*passed.ids, *substituted.ids]),
        ]).ids)
