from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
import math
import re

from odoo import _, api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL

from odoo.addons.tbu_records.models.tbu_academic_record import OptionalScore

from .tbu_grading_extensions import (
    ACADEMIC_INTERNAL,
    LECTURER_AND_OFFICE,
    OFFICE,
    OFFICE_ADMIN,
    SECTION_ACCESS_GROUPS,
)


CODE_PATTERN = re.compile(r'^[A-Za-z0-9_.-]+$')
SHEET_WORKFLOW = object()

SHEET_STATES = [
    ('draft', 'Nháp'),
    ('submitted', 'Đã nộp'),
    ('approved', 'Đã duyệt'),
    ('published', 'Đã công bố'),
]
SHEET_TYPES = [
    ('regular', 'Chính thức'),
    ('adjustment', 'Đính chính'),
]
SHEET_PROTECTED_FIELDS = frozenset({
    'code', 'sheet_type', 'revision', 'supersedes_sheet_id', 'state',
    'return_reason', 'submitted_by_id', 'submitted_at',
    'approved_by_id', 'approved_at', 'published_by_id', 'published_at',
    'returned_by_id', 'returned_at',
    'semester_id', 'course_id', 'faculty_id', 'lecturer_id',
    'line_count', 'passed_count',
    'section_code', 'section_name', 'course_code', 'course_name',
    'semester_code', 'semester_name', 'faculty_name', 'lecturer_name', 'course_credits',
})
LINE_COMPUTED_AND_PROTECTED_FIELDS = frozenset({
    'sheet_state', 'section_id', 'semester_id', 'course_id', 'faculty_id', 'lecturer_id',
    'credits_snapshot', 'component_summary', 'raw_score_10', 'score_10', 'letter_grade',
    'score_4', 'is_passed', 'is_failed_by_final', 'academic_record_id', 'publish_revision',
    'student_code', 'student_name', 'section_code', 'course_code', 'course_name',
    'semester_code', 'semester_name',
})
LINE_OFFICE_ONLY_FIELDS = frozenset({
    'sheet_id', 'enrollment_id', 'student_id', 'is_exempt', 'exclude_from_gpa',
})


def _dec(value):
    return Decimal(str(round(float(value), 6)))


def _format_score_token(value):
    if value is False or value is None:
        return '-'
    rounded_1 = round(value, 1)
    if abs(value - rounded_1) < 1e-6:
        return f'{rounded_1:.1f}'
    return f'{round(value, 2):.2f}'


class TbuGradeSheet(models.Model):
    _name = 'tbu.grade.sheet'
    _description = 'Phiếu điểm lớp học phần'
    _rec_name = 'display_name'
    _rec_names_search = ['code', 'section_code', 'course_code', 'course_name', 'semester_code']
    _order = 'semester_code desc, course_code asc, section_code asc, revision desc, id desc'

    code = fields.Char(
        'Mã phiếu điểm', required=True, index=True, default='NEW', copy=False, readonly=True,
    )
    section_id = fields.Many2one(
        'tbu.class.section',
        string='Lớp học phần',
        required=True,
        index=True,
        ondelete='restrict',
        groups=SECTION_ACCESS_GROUPS,
        domain="[('state', 'in', ('open', 'locked', 'closed'))]",
    )
    policy_id = fields.Many2one(
        'tbu.grading.policy',
        string='Quy chế chấm điểm',
        required=True,
        index=True,
        ondelete='restrict',
        domain="[('state', '=', 'active')]",
    )
    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ',
        related='section_id.semester_id',
        store=True,
        readonly=True,
        index=True,
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
    )
    course_id = fields.Many2one(
        'tbu.course',
        string='Học phần',
        related='section_id.course_id',
        store=True,
        readonly=True,
        index=True,
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty',
        string='Khoa phụ trách',
        related='section_id.faculty_id',
        store=True,
        readonly=True,
        index=True,
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
    )
    lecturer_id = fields.Many2one(
        'tbu.lecturer',
        string='Giảng viên phụ trách',
        related='section_id.lecturer_id',
        store=True,
        readonly=True,
        index=True,
        ondelete='restrict',
        groups=LECTURER_AND_OFFICE,
    )
    sheet_type = fields.Selection(
        SHEET_TYPES,
        string='Loại phiếu',
        required=True,
        index=True,
        default='regular',
        readonly=True,
        copy=False,
    )
    revision = fields.Integer(
        'Phiên bản',
        required=True,
        default=1,
        readonly=True,
        copy=False,
    )
    supersedes_sheet_id = fields.Many2one(
        'tbu.grade.sheet',
        string='Thay thế phiếu điểm',
        index=True,
        ondelete='restrict',
        default=False,
        readonly=True,
        copy=False,
        groups=ACADEMIC_INTERNAL,
    )
    state = fields.Selection(
        SHEET_STATES,
        string='Trạng thái',
        required=True,
        index=True,
        default='draft',
        readonly=True,
        copy=False,
    )
    component_ids = fields.One2many(
        'tbu.grade.sheet.component', 'sheet_id', string='Thành phần điểm',
    )
    line_ids = fields.One2many(
        'tbu.grade.line', 'sheet_id', string='Danh sách điểm sinh viên',
    )
    line_count = fields.Integer(
        'Sĩ số phiếu', compute='_compute_line_stats', store=True,
    )
    passed_count = fields.Integer(
        'Số SV đạt', compute='_compute_line_stats', store=True,
    )
    return_reason = fields.Char(
        'Lý do trả về Nháp', default=False, readonly=True, copy=False,
    )
    submitted_by_id = fields.Many2one(
        'res.users', string='Người nộp', ondelete='restrict', default=False, readonly=True, copy=False,
    )
    submitted_at = fields.Datetime(
        'Thời điểm nộp', default=False, readonly=True, copy=False,
    )
    approved_by_id = fields.Many2one(
        'res.users', string='Người duyệt', ondelete='restrict', default=False,
        readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    approved_at = fields.Datetime(
        'Thời điểm duyệt', default=False, readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    published_by_id = fields.Many2one(
        'res.users', string='Người công bố', ondelete='restrict', default=False,
        readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    published_at = fields.Datetime(
        'Thời điểm công bố', default=False, readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    returned_by_id = fields.Many2one(
        'res.users', string='Người trả về Nháp', ondelete='restrict', default=False,
        readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    returned_at = fields.Datetime(
        'Thời điểm trả về Nháp', default=False, readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )

    section_code = fields.Char(
        'Mã lớp', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    section_name = fields.Char(
        'Tên lớp', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    course_code = fields.Char(
        'Mã học phần', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    course_name = fields.Char(
        'Tên học phần', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    semester_code = fields.Char(
        'Mã học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    semester_name = fields.Char(
        'Tên học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    faculty_name = fields.Char(
        'Khoa phụ trách', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    lecturer_name = fields.Char(
        'Giảng viên', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    course_credits = fields.Float(
        'Số tín chỉ', digits=(5, 2), compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )

    _code_lower_uniq = models.UniqueIndex(
        '(LOWER(code))',
        'Mã phiếu điểm đã tồn tại.',
    )
    _section_revision_uniq = models.Constraint(
        'UNIQUE (section_id, revision)',
        'Phiên bản phiếu điểm của lớp học phần đã tồn tại.',
    )
    _section_active_sheet_uniq = models.UniqueIndex(
        "(section_id) WHERE state IN ('draft', 'submitted', 'approved')",
        'Lớp học phần đang có một phiếu điểm chưa công bố.',
    )
    _revision_positive_check = models.Constraint(
        'CHECK (revision >= 1)',
        'Phiên bản phiếu điểm phải lớn hơn hoặc bằng 1.',
    )
    _faculty_state_idx = models.Index('(faculty_id, state, semester_id)')
    _lecturer_state_idx = models.Index('(lecturer_id, state)')

    @api.depends('code', 'section_code', 'revision')
    def _compute_display_name(self):
        for sheet in self:
            sheet.display_name = f'[{sheet.code}] {sheet.section_code or ""} (v{sheet.revision})'

    @api.depends(
        'section_id.code',
        'section_id.name',
        'section_id.course_id.code',
        'section_id.course_id.name',
        'section_id.course_id.credits',
        'section_id.semester_id.code',
        'section_id.semester_id.name',
        'section_id.faculty_id.name',
        'section_id.lecturer_id.name',
    )
    def _compute_safe_labels(self):
        for sheet in self:
            section = sheet.section_id
            course = section.course_id
            semester = section.semester_id
            sheet.section_code = section.code or False
            sheet.section_name = section.name or False
            sheet.course_code = course.code or False
            sheet.course_name = course.name or False
            sheet.course_credits = course.credits or 0.0
            sheet.semester_code = semester.code or False
            sheet.semester_name = semester.name or False
            sheet.faculty_name = section.faculty_id.name or False
            sheet.lecturer_name = section.lecturer_id.name or False

    @api.depends('line_ids', 'line_ids.is_passed')
    def _compute_line_stats(self):
        for sheet in self:
            sheet.line_count = len(sheet.line_ids)
            sheet.passed_count = len(sheet.line_ids.filtered('is_passed'))

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in SHEET_PROTECTED_FIELDS:
            if self.env.context.get('_grading_sheet_workflow') is not SHEET_WORKFLOW and not self.env.su:
                return False
        return super()._has_field_access(field, operation)

    @api.constrains('section_id')
    def _check_section_state(self):
        for sheet in self:
            if sheet.state == 'draft' and sheet.section_id.state not in ('open', 'locked', 'closed'):
                raise ValidationError(_('Chỉ có thể lập phiếu điểm cho lớp học phần đã mở, đã chốt hoặc đã đóng.'))

    @api.constrains('policy_id')
    def _check_policy_state(self):
        for sheet in self:
            if sheet.state == 'draft' and sheet.policy_id.state != 'active':
                raise ValidationError(_('Quy chế áp dụng cho phiếu điểm mới phải đang có hiệu lực.'))

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        if 'policy_id' in fields_list and not defaults.get('policy_id'):
            section_id = defaults.get('section_id') or self.env.context.get('default_section_id')
            semester = None
            if section_id:
                section = self.env['tbu.class.section'].browse(section_id)
                if section.exists():
                    semester = section.semester_id
            try:
                defaults['policy_id'] = self.env['tbu.grading.policy'].resolve_policy(semester=semester).id
            except ValidationError:
                pass
        return defaults

    @api.onchange('section_id')
    def _onchange_section_id(self):
        if self.section_id and self.state == 'draft':
            try:
                self.policy_id = self.env['tbu.grading.policy'].resolve_policy(
                    semester=self.section_id.semester_id,
                )
            except ValidationError:
                pass

    def _write_workflow_values(self, vals):
        super(TbuGradeSheet, self.with_context(_grading_sheet_workflow=SHEET_WORKFLOW)).write(vals)

    @api.model
    def _build_component_commands_from_policy(self, policy):
        return [
            Command.create({
                'policy_component_id': comp.id,
                'sequence': comp.sequence,
                'code': comp.code,
                'name': comp.name,
                'weight': comp.weight,
                'is_final_exam': comp.is_final_exam,
            })
            for comp in policy.component_ids.sorted(key=lambda c: (c.sequence, c.id))
        ]

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        Policy = self.env['tbu.grading.policy']
        Section = self.env['tbu.class.section']
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            if not is_workflow:
                if item.get('state', 'draft') != 'draft':
                    raise UserError(_('Phiếu điểm mới phải ở trạng thái Nháp.'))
                if item.get('sheet_type', 'regular') != 'regular':
                    raise UserError(_('Dùng thao tác Tạo phiếu đính chính để tạo phiếu adjustment.'))
                item['state'] = 'draft'
                item['sheet_type'] = 'regular'
                item['revision'] = 1
                item.pop('supersedes_sheet_id', None)
                for f_audit in (
                    'submitted_by_id', 'submitted_at', 'approved_by_id', 'approved_at',
                    'published_by_id', 'published_at', 'returned_by_id', 'returned_at', 'return_reason',
                ):
                    item.pop(f_audit, None)

            section = Section.browse(item['section_id']) if item.get('section_id') else Section
            if not section.exists():
                raise ValidationError(_('Lớp học phần không hợp lệ.'))
            if not item.get('policy_id'):
                item['policy_id'] = Policy.resolve_policy(semester=section.semester_id).id
            policy = Policy.browse(item['policy_id'])
            if not item.get('code') or item.get('code') == 'NEW':
                item['code'] = f'PD-{section.code}-R{item.get("revision", 1)}'
            if not item.get('component_ids') and policy.component_ids:
                item['component_ids'] = self._build_component_commands_from_policy(policy)
            prepared.append(item)
        records = super(
            TbuGradeSheet, self.with_context(_grading_sheet_workflow=SHEET_WORKFLOW),
        ).create(prepared)
        return records.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        if not is_workflow:
            if any(field in vals for field in SHEET_PROTECTED_FIELDS):
                raise UserError(_('Không được chỉnh sửa trực tiếp trạng thái, phiên bản hoặc nhật ký phiếu điểm.'))
            if any(sheet.state != 'draft' for sheet in self):
                raise UserError(_('Chỉ có thể chỉnh sửa phiếu điểm khi đang ở trạng thái Nháp.'))
            if not self.env.su and not self.env.user.has_group(OFFICE):
                if vals.keys() & {'section_id', 'policy_id', 'component_ids'}:
                    raise AccessError(_('Giảng viên không được phép thay đổi lớp, quy chế hoặc cấu trúc thành phần điểm.'))
        result = super().write(vals)
        if not is_workflow and 'policy_id' in vals:
            for sheet in self:
                if not sheet.component_ids and sheet.policy_id.component_ids:
                    sheet.with_context(_grading_sheet_workflow=SHEET_WORKFLOW).write({
                        'component_ids': self._build_component_commands_from_policy(sheet.policy_id),
                    })
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(sheet.state != 'draft' for sheet in self):
            raise UserError(_('Chỉ được xóa phiếu điểm khi đang ở trạng thái Nháp.'))

    def _check_office(self, operation):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được thực hiện thao tác này.'))

    def _check_submit_authorized(self):
        self.check_access('write')
        if self.env.su or self.env.user.has_group(OFFICE):
            return
        if not self.env.user.has_group('tbu_base.group_tbu_lecturer'):
            raise AccessError(_('Bạn không có quyền nộp phiếu điểm.'))
        for sheet in self:
            if sheet.lecturer_id.user_id != self.env.user:
                raise AccessError(_('Giảng viên chỉ được nộp phiếu điểm của lớp mình phụ trách.'))

    def action_load_students(self):
        self._check_office('write')
        Enrollment = self.env['tbu.enrollment']
        GradeLine = self.env['tbu.grade.line']
        for sheet in self:
            if sheet.state != 'draft':
                raise UserError(_('Chỉ có thể nạp danh sách sinh viên khi phiếu điểm đang ở trạng thái Nháp.'))
            if not sheet.component_ids and sheet.policy_id.component_ids:
                sheet.with_context(_grading_sheet_workflow=SHEET_WORKFLOW).write({
                    'component_ids': self._build_component_commands_from_policy(sheet.policy_id),
                })
            existing_student_ids = set(sheet.line_ids.mapped('student_id').ids)
            enrollments = Enrollment.search([
                ('section_id', '=', sheet.section_id.id),
                ('state', '=', 'enrolled'),
            ], order='student_code asc, id asc')
            excluded_ids = set(sheet.policy_id.excluded_course_ids.ids)
            comps = sheet.component_ids.sorted(key=lambda c: (c.sequence, c.id))
            vals_list = []
            for enr in enrollments:
                if enr.student_id.id in existing_student_ids:
                    continue
                is_excluded = bool(enr.course_id.exclude_from_gpa or enr.course_id.id in excluded_ids)
                vals_list.append({
                    'sheet_id': sheet.id,
                    'enrollment_id': enr.id,
                    'student_id': enr.student_id.id,
                    'credits_snapshot': enr.credits_snapshot,
                    'exclude_from_gpa': is_excluded,
                    'component_score_ids': [
                        Command.create({'sheet_component_id': comp.id, 'score': False})
                        for comp in comps
                    ],
                })
            if vals_list:
                GradeLine.with_context(_grading_sheet_workflow=SHEET_WORKFLOW).create(vals_list)
        return True

    def _validate_sheet_ready_for_submission(self):
        self.ensure_one()
        if not self.line_ids:
            raise ValidationError(_('Phiếu điểm chưa có dòng điểm sinh viên nào.'))
        if not self.component_ids:
            raise ValidationError(_('Phiếu điểm chưa có cấu trúc thành phần điểm.'))
        total_weight = sum((_dec(c.weight) for c in self.component_ids), Decimal('0'))
        if total_weight != Decimal('100'):
            raise ValidationError(_(
                'Tổng trọng số thành phần điểm trên phiếu phải bằng 100%% (hiện tại: %s%%).',
                total_weight,
            ))
        policy = self.policy_id
        comps = self.component_ids.sorted(key=lambda c: (c.sequence, c.id))
        for line in self.line_ids:
            if line.is_exempt:
                continue
            if line.is_banned and policy.banned_behavior == 'force_zero_total':
                continue
            if line.is_absent and policy.absent_behavior == 'force_zero_total':
                continue
            score_map = {cs.sheet_component_id.id: cs.score for cs in line.component_score_ids}
            for comp in comps:
                auto_zero_final = comp.is_final_exam and (
                    (line.is_absent and policy.absent_behavior == 'zero_final')
                    or (line.is_banned and policy.banned_behavior == 'zero_final')
                )
                if auto_zero_final:
                    continue
                val = score_map.get(comp.id, False)
                if val is False or val is None:
                    raise ValidationError(_(
                        'Sinh viên %(student)s còn thiếu điểm thành phần %(comp)s.',
                        student=line.student_code or line.student_name or line.id,
                        comp=comp.code,
                    ))

    def action_submit(self):
        self._check_submit_authorized()
        now = fields.Datetime.now()
        for sheet in self:
            if sheet.state != 'draft':
                raise UserError(_('Chỉ có thể nộp phiếu điểm đang ở trạng thái Nháp.'))
            sheet._validate_sheet_ready_for_submission()
            sheet._write_workflow_values({
                'state': 'submitted',
                'submitted_by_id': self.env.uid,
                'submitted_at': now,
                'return_reason': False,
            })
        return True

    def action_approve(self):
        self._check_office('write')
        now = fields.Datetime.now()
        for sheet in self:
            if sheet.state != 'submitted':
                raise UserError(_('Chỉ có thể duyệt phiếu điểm đang ở trạng thái Đã nộp.'))
            sheet._validate_sheet_ready_for_submission()
            sheet._write_workflow_values({
                'state': 'approved',
                'approved_by_id': self.env.uid,
                'approved_at': now,
            })
        return True

    def action_return_to_draft(self, reason=''):
        self._check_office('write')
        clean_reason = (reason or '').strip()
        if not clean_reason:
            raise ValidationError(_('Vui lòng nhập lý do trả phiếu điểm về Nháp.'))
        now = fields.Datetime.now()
        for sheet in self:
            if sheet.state not in ('submitted', 'approved'):
                raise UserError(_('Chỉ có thể trả về Nháp phiếu điểm ở trạng thái Đã nộp hoặc Đã duyệt.'))
            sheet._write_workflow_values({
                'state': 'draft',
                'return_reason': clean_reason,
                'returned_by_id': self.env.uid,
                'returned_at': now,
            })
        return True

    def action_publish(self):
        self._check_office('write')
        for sheet in self:
            if sheet.state != 'approved':
                raise UserError(_('Chỉ có thể công bố chính thức phiếu điểm đang ở trạng thái Đã duyệt.'))
            sheet._validate_sheet_ready_for_submission()

        AcademicRecord = self.env['tbu.academic.record']
        Summary = self.env['tbu.student.term.summary']
        student_table = self.env['tbu.student']._table
        now = fields.Datetime.now()

        with self.env.cr.savepoint():
            all_student_ids = sorted(set(self.mapped('line_ids.student_id').ids))
            if all_student_ids:
                self.env.cr.execute(SQL(
                    'SELECT id FROM %s WHERE id IN %s ORDER BY id ASC FOR UPDATE',
                    SQL.identifier(student_table),
                    tuple(all_student_ids),
                ))

            for sheet in self:
                sheet.line_ids.flush_recordset([
                    'component_summary', 'raw_score_10', 'score_10', 'letter_grade',
                    'score_4', 'is_passed', 'is_failed_by_final',
                ])
                prev_map = {}
                if sheet.sheet_type == 'adjustment' and sheet.supersedes_sheet_id:
                    for pl in sheet.supersedes_sheet_id.line_ids:
                        if pl.academic_record_id:
                            prev_map[pl.student_id.id] = pl.academic_record_id

                for line in sheet.line_ids.sorted('id'):
                    vals = {
                        'student_id': line.student_id.id,
                        'course_id': sheet.course_id.id,
                        'semester_id': sheet.semester_id.id,
                        'source_type': 'adjustment' if sheet.sheet_type == 'adjustment' else 'grading_publish',
                        'credits_snapshot': line.credits_snapshot,
                        'score_10': line.score_10,
                        'letter_grade': line.letter_grade,
                        'score_4': line.score_4,
                        'is_passed': line.is_passed,
                        'exclude_from_gpa': line.exclude_from_gpa,
                        'is_exempt': line.is_exempt,
                        'grade_line_id': line.id,
                        'external_ref': f'GRD-{sheet.section_id.id}-R{sheet.revision}-S{line.student_id.id}',
                        'note': line.note or False,
                    }
                    prev_rec = prev_map.get(line.student_id.id)
                    if prev_rec and prev_rec.state == 'official':
                        vals['attempt_number'] = prev_rec.attempt_number
                    rec = AcademicRecord.publish_official_record(vals)
                    line.with_context(_grading_sheet_workflow=SHEET_WORKFLOW).write({
                        'academic_record_id': rec.id,
                        'publish_revision': rec.revision,
                    })

                sheet._write_workflow_values({
                    'state': 'published',
                    'published_by_id': self.env.uid,
                    'published_at': now,
                })
                Summary.recompute_for_students(
                    sheet.line_ids.mapped('student_id'),
                    from_semester=sheet.semester_id,
                )
        return True

    def action_create_adjustment_sheet(self):
        self.ensure_one()
        self._check_office('write')
        self.browse().check_access('create')
        if self.state != 'published':
            raise UserError(_('Chỉ có thể tạo phiếu đính chính từ phiếu điểm đã công bố.'))
        if self.search_count([
            ('section_id', '=', self.section_id.id),
            ('state', 'in', ('draft', 'submitted', 'approved')),
        ], limit=1):
            raise UserError(_('Lớp học phần đang có một phiếu điểm chưa công bố.'))

        latest_rev = max(
            self.search([('section_id', '=', self.section_id.id)]).mapped('revision'),
            default=self.revision,
        )
        new_rev = latest_rev + 1

        comp_commands = [
            Command.create({
                'policy_component_id': comp.policy_component_id.id,
                'sequence': comp.sequence,
                'code': comp.code,
                'name': comp.name,
                'weight': comp.weight,
                'is_final_exam': comp.is_final_exam,
            })
            for comp in self.component_ids.sorted(key=lambda c: (c.sequence, c.id))
        ]
        new_sheet = super(
            TbuGradeSheet, self.with_context(_grading_sheet_workflow=SHEET_WORKFLOW),
        ).create([{
            'code': f'PD-{self.section_code}-R{new_rev}',
            'section_id': self.section_id.id,
            'policy_id': self.policy_id.id,
            'sheet_type': 'adjustment',
            'revision': new_rev,
            'supersedes_sheet_id': self.id,
            'state': 'draft',
            'component_ids': comp_commands,
        }])

        new_comp_by_key = {
            (c.code, c.sequence): c.id
            for c in new_sheet.component_ids
        }
        line_vals = []
        for line in self.line_ids.sorted('id'):
            score_cmds = []
            for cs in line.component_score_ids:
                new_comp_id = new_comp_by_key.get((cs.sheet_component_id.code, cs.sheet_component_id.sequence))
                if new_comp_id:
                    score_cmds.append(Command.create({
                        'sheet_component_id': new_comp_id,
                        'score': cs.score,
                    }))
            line_vals.append({
                'sheet_id': new_sheet.id,
                'enrollment_id': line.enrollment_id.id,
                'student_id': line.student_id.id,
                'credits_snapshot': line.credits_snapshot,
                'is_absent': line.is_absent,
                'is_banned': line.is_banned,
                'is_exempt': line.is_exempt,
                'exclude_from_gpa': line.exclude_from_gpa,
                'note': line.note,
                'component_score_ids': score_cmds,
            })
        if line_vals:
            self.env['tbu.grade.line'].with_context(_grading_sheet_workflow=SHEET_WORKFLOW).create(line_vals)

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': new_sheet.id,
            'view_mode': 'form',
            'target': 'current',
        }


class TbuGradeSheetComponent(models.Model):
    _name = 'tbu.grade.sheet.component'
    _description = 'Thành phần điểm trên phiếu'
    _order = 'sequence asc, id asc'

    sheet_id = fields.Many2one(
        'tbu.grade.sheet', string='Phiếu điểm', required=True, index=True, ondelete='cascade',
    )
    policy_component_id = fields.Many2one(
        'tbu.grading.component', string='Thành phần quy chế nguồn', ondelete='set null', default=False,
    )
    sequence = fields.Integer('Thứ tự', required=True, default=10)
    code = fields.Char('Mã thành phần', required=True, trim=True)
    name = fields.Char('Tên thành phần', required=True, trim=True)
    weight = fields.Float('Trọng số (%)', digits=(5, 2), required=True)
    is_final_exam = fields.Boolean('Là điểm thi cuối kỳ', default=False)

    _sheet_code_lower_uniq = models.UniqueIndex(
        '(sheet_id, LOWER(code))',
        'Mã thành phần điểm trên phiếu đã tồn tại.',
    )
    _weight_range_check = models.Constraint(
        'CHECK (weight > 0 AND weight <= 100)',
        'Trọng số thành phần điểm phải trong khoảng (0, 100].',
    )

    @api.constrains('code', 'weight')
    def _check_component(self):
        for comp in self:
            code = (comp.code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_('Mã thành phần điểm chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))
            if not math.isfinite(comp.weight) or comp.weight <= 0 or comp.weight > 100:
                raise ValidationError(_('Trọng số thành phần điểm phải trong khoảng (0, 100].'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        Sheet = self.env['tbu.grade.sheet']
        for vals in vals_list:
            sheet = Sheet.browse(vals.get('sheet_id')) if vals.get('sheet_id') else Sheet
            if sheet and not is_workflow:
                if sheet.state != 'draft':
                    raise UserError(_('Chỉ có thể thêm thành phần điểm khi phiếu ở trạng thái Nháp.'))
                if not sheet.policy_id.allow_section_component_override:
                    raise UserError(_('Quy chế hiện tại không cho phép chỉnh sửa thành phần điểm trên phiếu.'))
        comps = super().create(vals_list)
        if not is_workflow:
            CompScore = self.env['tbu.grade.component.score'].with_context(_grading_sheet_workflow=SHEET_WORKFLOW)
            for comp in comps:
                missing_lines = comp.sheet_id.line_ids.filtered(
                    lambda line: comp.id not in line.component_score_ids.mapped('sheet_component_id').ids
                )
                if missing_lines:
                    CompScore.create([
                        {'grade_line_id': line.id, 'sheet_component_id': comp.id, 'score': False}
                        for line in missing_lines
                    ])
        return comps

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        if not is_workflow:
            for comp in self:
                if comp.sheet_id.state != 'draft':
                    raise UserError(_('Chỉ có thể sửa thành phần điểm khi phiếu ở trạng thái Nháp.'))
                if not comp.sheet_id.policy_id.allow_section_component_override:
                    raise UserError(_('Quy chế hiện tại không cho phép chỉnh sửa thành phần điểm trên phiếu.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft_override(self):
        if any(comp.sheet_id.state != 'draft' for comp in self):
            raise UserError(_('Chỉ có thể xóa thành phần điểm khi phiếu ở trạng thái Nháp.'))


class TbuGradeLine(models.Model):
    _name = 'tbu.grade.line'
    _description = 'Dòng điểm tổng hợp sinh viên'
    _rec_name = 'display_name'
    _order = 'student_code asc, id asc'

    sheet_id = fields.Many2one(
        'tbu.grade.sheet', string='Phiếu điểm', required=True, index=True, ondelete='cascade',
    )
    sheet_state = fields.Selection(
        related='sheet_id.state', string='Trạng thái phiếu', store=True, readonly=True, index=True,
    )
    section_id = fields.Many2one(
        'tbu.class.section', related='sheet_id.section_id', string='Lớp học phần',
        store=True, readonly=True, index=True, ondelete='restrict', groups=SECTION_ACCESS_GROUPS,
    )
    semester_id = fields.Many2one(
        'tbu.semester', related='sheet_id.semester_id', string='Học kỳ',
        store=True, readonly=True, index=True, ondelete='restrict', groups=ACADEMIC_INTERNAL,
    )
    course_id = fields.Many2one(
        'tbu.course', related='sheet_id.course_id', string='Học phần',
        store=True, readonly=True, index=True, ondelete='restrict', groups=ACADEMIC_INTERNAL,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty', related='sheet_id.faculty_id', string='Khoa phụ trách',
        store=True, readonly=True, index=True, ondelete='restrict', groups=ACADEMIC_INTERNAL,
    )
    lecturer_id = fields.Many2one(
        'tbu.lecturer', related='sheet_id.lecturer_id', string='Giảng viên',
        store=True, readonly=True, index=True, ondelete='restrict', groups=LECTURER_AND_OFFICE,
    )
    enrollment_id = fields.Many2one(
        'tbu.enrollment', string='Đăng ký tín chỉ', index=True, ondelete='restrict',
        default=False, groups=OFFICE_ADMIN,
    )
    student_id = fields.Many2one(
        'tbu.student', string='Sinh viên', required=True, index=True, ondelete='restrict',
        groups=OFFICE_ADMIN,
    )
    credits_snapshot = fields.Float(
        'Số tín chỉ', required=True, digits=(5, 2), readonly=True,
    )
    is_absent = fields.Boolean('Vắng thi CK', required=True, default=False)
    is_banned = fields.Boolean('Cấm thi', required=True, default=False)
    is_exempt = fields.Boolean('Miễn / Chuyển đổi', required=True, default=False)
    exclude_from_gpa = fields.Boolean('Không tính GPA/CPA', required=True, default=False)
    component_score_ids = fields.One2many(
        'tbu.grade.component.score', 'grade_line_id', string='Điểm thành phần',
    )
    component_summary = fields.Char(
        'Điểm thành phần', compute='_compute_scores', compute_sudo=True, store=True,
    )
    raw_score_10 = OptionalScore(
        'Điểm 10 gốc', digits=(8, 4), default=False,
        compute='_compute_scores', compute_sudo=True, store=True,
    )
    score_10 = OptionalScore(
        'Điểm hệ 10', digits=(4, 2), default=False,
        compute='_compute_scores', compute_sudo=True, store=True,
    )
    letter_grade = fields.Char(
        'Điểm chữ', default=False,
        compute='_compute_scores', compute_sudo=True, store=True,
    )
    score_4 = OptionalScore(
        'Điểm hệ 4', digits=(4, 2), default=False,
        compute='_compute_scores', compute_sudo=True, store=True,
    )
    is_passed = fields.Boolean(
        'Đạt', required=True, index=True, default=False,
        compute='_compute_scores', compute_sudo=True, store=True,
    )
    is_failed_by_final = fields.Boolean(
        'Trượt điểm liệt CK', required=True, default=False,
        compute='_compute_scores', compute_sudo=True, store=True,
    )
    academic_record_id = fields.Many2one(
        'tbu.academic.record', string='Bản ghi chính thức', index=True, ondelete='restrict',
        default=False, readonly=True, copy=False, groups=OFFICE_ADMIN,
    )
    publish_revision = fields.Integer(
        'Phiên bản công bố', default=0, readonly=True, copy=False,
    )
    note = fields.Char('Ghi chú', default=False, trim=True)

    student_code = fields.Char(
        'Mã sinh viên', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    student_name = fields.Char(
        'Họ tên sinh viên', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    section_code = fields.Char(
        'Mã lớp', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    course_code = fields.Char(
        'Mã học phần', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    course_name = fields.Char(
        'Tên học phần', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )
    semester_code = fields.Char(
        'Mã học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, index=True, readonly=True,
    )
    semester_name = fields.Char(
        'Tên học kỳ', compute='_compute_safe_labels', compute_sudo=True, store=True, readonly=True,
    )

    _sheet_student_uniq = models.Constraint(
        'UNIQUE (sheet_id, student_id)',
        'Mỗi sinh viên chỉ xuất hiện tối đa một dòng trên cùng phiếu điểm.',
    )
    _credits_positive_check = models.Constraint(
        'CHECK (credits_snapshot > 0)',
        'Số tín chỉ ghi nhận phải lớn hơn 0.',
    )
    _scores_bounds_check = models.Constraint(
        'CHECK ((score_10 IS NULL OR (score_10 >= 0 AND score_10 <= 10)) '
        'AND (score_4 IS NULL OR (score_4 >= 0 AND score_4 <= 4)))',
        'Điểm tổng kết nằm ngoài biên hợp lệ.',
    )

    @api.depends('student_code', 'course_code')
    def _compute_display_name(self):
        for line in self:
            line.display_name = f'[{line.student_code or ""}] {line.course_code or ""}'

    @api.depends(
        'student_id.student_code',
        'student_id.name',
        'sheet_id.section_code',
        'sheet_id.course_code',
        'sheet_id.course_name',
        'sheet_id.semester_code',
        'sheet_id.semester_name',
    )
    def _compute_safe_labels(self):
        for line in self:
            student = line.student_id
            sheet = line.sheet_id
            line.student_code = student.student_code or False
            line.student_name = student.name or False
            line.section_code = sheet.section_code or False
            line.course_code = sheet.course_code or False
            line.course_name = sheet.course_name or False
            line.semester_code = sheet.semester_code or False
            line.semester_name = sheet.semester_name or False

    def _has_field_access(self, field, operation):
        if operation == 'write' and not self.env.su:
            if field.name in LINE_COMPUTED_AND_PROTECTED_FIELDS:
                if self.env.context.get('_grading_sheet_workflow') is not SHEET_WORKFLOW:
                    return False
            if field.name in LINE_OFFICE_ONLY_FIELDS and not self.env.user.has_group(OFFICE):
                return False
        return super()._has_field_access(field, operation)

    @staticmethod
    def _lookup_scale_line(policy, rounded_dec):
        for scale in policy.scale_line_ids:
            if _dec(scale.min_score_10) <= rounded_dec <= _dec(scale.max_score_10):
                return scale
        return policy.scale_line_ids[:0]

    @api.depends(
        'is_absent',
        'is_banned',
        'is_exempt',
        'component_score_ids.score',
        'component_score_ids.sheet_component_id',
        'sheet_id.component_ids.code',
        'sheet_id.component_ids.weight',
        'sheet_id.component_ids.is_final_exam',
        'sheet_id.component_ids.sequence',
        'sheet_id.policy_id',
        'sheet_id.policy_id.score_rounding_decimals',
        'sheet_id.policy_id.rounding_mode',
        'sheet_id.policy_id.min_final_score',
        'sheet_id.policy_id.final_fail_behavior',
        'sheet_id.policy_id.absent_behavior',
        'sheet_id.policy_id.banned_behavior',
        'sheet_id.policy_id.exempt_letter_grade',
        'sheet_id.policy_id.scale_line_ids.min_score_10',
        'sheet_id.policy_id.scale_line_ids.max_score_10',
        'sheet_id.policy_id.scale_line_ids.letter_grade',
        'sheet_id.policy_id.scale_line_ids.score_4',
        'sheet_id.policy_id.scale_line_ids.is_passed',
    )
    def _compute_scores(self):
        for line in self:
            sheet = line.sheet_id
            policy = sheet.policy_id
            comps = sheet.component_ids.sorted(key=lambda c: (c.sequence, c.id))
            score_by_comp = {cs.sheet_component_id.id: cs.score for cs in line.component_score_ids}

            line.component_summary = ' | '.join(
                f'{comp.code}: {_format_score_token(score_by_comp.get(comp.id, False))}'
                for comp in comps
            ) if comps else False

            if not policy:
                line.raw_score_10 = False
                line.score_10 = False
                line.letter_grade = False
                line.score_4 = False
                line.is_passed = False
                line.is_failed_by_final = False
                continue

            if line.is_exempt:
                line.raw_score_10 = False
                line.score_10 = False
                line.letter_grade = (policy.exempt_letter_grade or 'M').strip() or 'M'
                line.score_4 = False
                line.is_passed = True
                line.is_failed_by_final = False
                continue

            if (line.is_banned and policy.banned_behavior == 'force_zero_total') or (
                line.is_absent and policy.absent_behavior == 'force_zero_total'
            ):
                scale = line._lookup_scale_line(policy, Decimal('0'))
                line.raw_score_10 = 0.0
                line.score_10 = 0.0
                line.letter_grade = scale.letter_grade if scale else 'F'
                line.score_4 = scale.score_4 if scale else 0.0
                line.is_passed = bool(scale.is_passed) if scale else False
                line.is_failed_by_final = False
                continue

            if not comps:
                line.raw_score_10 = False
                line.score_10 = False
                line.letter_grade = False
                line.score_4 = False
                line.is_passed = False
                line.is_failed_by_final = False
                continue

            items = []
            missing_score = False
            for comp in comps:
                auto_zero_final = comp.is_final_exam and (
                    (line.is_absent and policy.absent_behavior == 'zero_final')
                    or (line.is_banned and policy.banned_behavior == 'zero_final')
                )
                if auto_zero_final:
                    eff_dec = Decimal('0')
                else:
                    raw_val = score_by_comp.get(comp.id, False)
                    if raw_val is False or raw_val is None:
                        missing_score = True
                        break
                    eff_dec = _dec(raw_val)
                items.append((comp, eff_dec))

            if missing_score:
                line.raw_score_10 = False
                line.score_10 = False
                line.letter_grade = False
                line.score_4 = False
                line.is_passed = False
                line.is_failed_by_final = False
                continue

            raw_dec = sum(
                (eff_dec * _dec(comp.weight) / Decimal('100') for comp, eff_dec in items),
                Decimal('0'),
            )
            rmode = ROUND_HALF_UP if policy.rounding_mode == 'half_up' else ROUND_HALF_EVEN
            q_score = Decimal('10') ** (-policy.score_rounding_decimals)
            rounded_dec = raw_dec.quantize(q_score, rounding=rmode)

            failed_by_final = False
            if policy.min_final_score is not False and policy.min_final_score is not None:
                min_final_dec = _dec(policy.min_final_score)
                for comp, eff_dec in items:
                    if comp.is_final_exam and eff_dec < min_final_dec:
                        failed_by_final = True
                        break

            line.raw_score_10 = float(raw_dec.quantize(Decimal('0.0001'), rounding=rmode))
            line.is_failed_by_final = failed_by_final

            if failed_by_final:
                if policy.final_fail_behavior == 'force_zero':
                    zero_scale = line._lookup_scale_line(policy, Decimal('0'))
                    line.score_10 = 0.0
                    line.letter_grade = zero_scale.letter_grade if zero_scale else 'F'
                    line.score_4 = zero_scale.score_4 if zero_scale else 0.0
                    line.is_passed = False
                else:
                    fail_scale = policy.scale_line_ids.filtered(
                        lambda s: not s.is_passed
                    ).sorted(key=lambda s: (s.min_score_10, s.id))[:1]
                    line.score_10 = float(rounded_dec)
                    line.letter_grade = fail_scale.letter_grade if fail_scale else 'F'
                    line.score_4 = fail_scale.score_4 if fail_scale else 0.0
                    line.is_passed = False
            else:
                scale = line._lookup_scale_line(policy, rounded_dec)
                line.score_10 = float(rounded_dec)
                line.letter_grade = scale.letter_grade if scale else False
                line.score_4 = scale.score_4 if scale else False
                line.is_passed = bool(scale.is_passed) if scale else False

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        Sheet = self.env['tbu.grade.sheet']
        Course = self.env['tbu.course']
        Enrollment = self.env['tbu.enrollment']
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            sheet = Sheet.browse(item['sheet_id']) if item.get('sheet_id') else Sheet
            if not is_workflow:
                if sheet and sheet.state != 'draft':
                    raise UserError(_('Chỉ có thể thêm dòng điểm khi phiếu ở trạng thái Nháp.'))
                forbidden_fields = set(item.keys()) & (LINE_COMPUTED_AND_PROTECTED_FIELDS - {'credits_snapshot'})
                if forbidden_fields:
                    raise UserError(_('Không được gán trực tiếp các trường tính toán hoặc khóa hệ thống khi tạo dòng điểm.'))
            if item.get('credits_snapshot') is None or item.get('credits_snapshot') is False:
                if item.get('enrollment_id'):
                    item['credits_snapshot'] = Enrollment.browse(item['enrollment_id']).credits_snapshot
                elif sheet and sheet.course_id:
                    item['credits_snapshot'] = sheet.course_id.credits
            if 'exclude_from_gpa' not in item and sheet and sheet.course_id:
                item['exclude_from_gpa'] = bool(
                    sheet.course_id.exclude_from_gpa
                    or sheet.course_id in sheet.policy_id.excluded_course_ids
                )
            elif 'exclude_from_gpa' not in item and item.get('course_id'):
                item['exclude_from_gpa'] = bool(Course.browse(item['course_id']).exclude_from_gpa)
            if not is_workflow:
                item.pop('academic_record_id', None)
                item.pop('publish_revision', None)
            prepared.append(item)

        lines = super(
            TbuGradeLine, self.with_context(_grading_sheet_workflow=SHEET_WORKFLOW),
        ).create(prepared)
        if not is_workflow:
            CompScore = self.env['tbu.grade.component.score'].with_context(_grading_sheet_workflow=SHEET_WORKFLOW)
            for line in lines:
                existing_comp_ids = set(line.component_score_ids.mapped('sheet_component_id').ids)
                missing_comps = line.sheet_id.component_ids.filtered(lambda c: c.id not in existing_comp_ids)
                if missing_comps:
                    CompScore.create([
                        {'grade_line_id': line.id, 'sheet_component_id': comp.id, 'score': False}
                        for comp in missing_comps
                    ])
        return lines.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        if not is_workflow:
            if any(field in vals for field in LINE_COMPUTED_AND_PROTECTED_FIELDS):
                raise UserError(_('Không được sửa trực tiếp điểm tổng kết, tín chỉ hoặc liên kết hồ sơ chính thức.'))
            if any(line.sheet_id.state != 'draft' for line in self):
                raise UserError(_('Chỉ có thể chỉnh sửa điểm khi phiếu điểm đang ở trạng thái Nháp.'))
            if not self.env.su and not self.env.user.has_group(OFFICE):
                if vals.keys() & LINE_OFFICE_ONLY_FIELDS:
                    raise AccessError(_('Giảng viên không được phép sửa thông tin miễn môn, không tính GPA hoặc danh tính sinh viên.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(line.sheet_id.state != 'draft' for line in self):
            raise UserError(_('Chỉ có thể xóa dòng điểm khi phiếu điểm đang ở trạng thái Nháp.'))


class TbuGradeComponentScore(models.Model):
    _name = 'tbu.grade.component.score'
    _description = 'Điểm thành phần sinh viên'
    _order = 'sequence asc, id asc'

    grade_line_id = fields.Many2one(
        'tbu.grade.line', string='Dòng điểm', required=True, index=True, ondelete='cascade',
    )
    sheet_id = fields.Many2one(
        'tbu.grade.sheet', related='grade_line_id.sheet_id', string='Phiếu điểm',
        store=True, index=True, readonly=True, ondelete='cascade',
    )
    sheet_component_id = fields.Many2one(
        'tbu.grade.sheet.component', string='Thành phần điểm', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer(
        related='sheet_component_id.sequence', string='Thứ tự', store=True, readonly=True,
    )
    component_code = fields.Char(
        related='sheet_component_id.code', string='Mã thành phần', store=True, readonly=True,
    )
    component_name = fields.Char(
        related='sheet_component_id.name', string='Tên thành phần', store=True, readonly=True,
    )
    weight = fields.Float(
        related='sheet_component_id.weight', string='Trọng số (%)', store=True, readonly=True,
    )
    is_final_exam = fields.Boolean(
        related='sheet_component_id.is_final_exam', string='Điểm thi CK', store=True, readonly=True,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty', related='grade_line_id.faculty_id', string='Khoa phụ trách',
        store=True, index=True, readonly=True, ondelete='restrict', groups=ACADEMIC_INTERNAL,
    )
    lecturer_id = fields.Many2one(
        'tbu.lecturer', related='grade_line_id.lecturer_id', string='Giảng viên',
        store=True, index=True, readonly=True, ondelete='restrict', groups=LECTURER_AND_OFFICE,
    )
    sheet_state = fields.Selection(
        related='grade_line_id.sheet_state', string='Trạng thái phiếu',
        store=True, index=True, readonly=True,
    )
    score = OptionalScore('Điểm', digits=(4, 2), default=False)

    _line_component_uniq = models.Constraint(
        'UNIQUE (grade_line_id, sheet_component_id)',
        'Mỗi thành phần điểm của sinh viên chỉ được lưu một giá trị.',
    )
    _score_bounds_check = models.Constraint(
        'CHECK (score IS NULL OR (score >= 0 AND score <= 10))',
        'Điểm thành phần phải nằm trong khoảng 0 đến 10.',
    )

    @api.constrains('score')
    def _check_score_bounds(self):
        for rec in self:
            if rec.score is not False and rec.score is not None:
                val = float(rec.score)
                if not math.isfinite(val) or val < 0.0 or val > 10.0:
                    raise ValidationError(_('Điểm thành phần phải là số hữu hạn trong khoảng 0 đến 10.'))

    @api.constrains('grade_line_id', 'sheet_component_id')
    def _check_same_sheet(self):
        for rec in self:
            if rec.grade_line_id.sheet_id != rec.sheet_component_id.sheet_id:
                raise ValidationError(_('Thành phần điểm phải thuộc cùng phiếu điểm với dòng sinh viên.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        GradeLine = self.env['tbu.grade.line']
        if not is_workflow:
            for vals in vals_list:
                line = GradeLine.browse(vals['grade_line_id']) if vals.get('grade_line_id') else GradeLine
                if line and line.sheet_id.state != 'draft':
                    raise UserError(_('Chỉ có thể nhập điểm thành phần khi phiếu điểm ở trạng thái Nháp.'))
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_grading_sheet_workflow') is SHEET_WORKFLOW
        if not is_workflow:
            if any(rec.sheet_state != 'draft' for rec in self):
                raise UserError(_('Chỉ có thể sửa điểm thành phần khi phiếu điểm ở trạng thái Nháp.'))
            if not self.env.su and not self.env.user.has_group(OFFICE):
                if vals.keys() - {'score'}:
                    raise AccessError(_('Giảng viên chỉ được phép cập nhật giá trị điểm thành phần.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(rec.sheet_state != 'draft' for rec in self):
            raise UserError(_('Chỉ có thể xóa điểm thành phần khi phiếu điểm ở trạng thái Nháp.'))
