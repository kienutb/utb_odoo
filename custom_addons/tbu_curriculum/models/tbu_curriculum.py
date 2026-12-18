import re
from collections import defaultdict, deque

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare


ACADEMIC_OFFICE = 'tbu_base.group_tbu_academic_office'
AUDIT_FIELDS = ('approved_by_id', 'approved_at', 'archived_by_id', 'archived_at')


class TbuCurriculum(models.Model):
    _name = 'tbu.curriculum'
    _inherit = 'tbu.catalog.entry'
    _description = 'Chương trình đào tạo'
    _order = 'cohort_id desc, major_id asc, version desc, id desc'

    major_id = fields.Many2one('tbu.major', string='Ngành', required=True, index=True, ondelete='restrict')
    cohort_id = fields.Many2one('tbu.cohort', string='Khóa', required=True, index=True, ondelete='restrict')
    faculty_id = fields.Many2one(related='major_id.faculty_id', store=True, readonly=True, index=True, ondelete='restrict')
    version = fields.Integer('Phiên bản', required=True, default=1)
    total_required_credits = fields.Float('Tổng tín chỉ yêu cầu', required=True, digits=(6, 2), default=0.0)
    effective_semester_id = fields.Many2one(
        'tbu.semester', string='Học kỳ bắt đầu áp dụng', index=True, ondelete='restrict',
    )
    state = fields.Selection([
        ('draft', 'Nháp'), ('approved', 'Đã phê duyệt'), ('archived', 'Đã lưu trữ'),
    ], 'Trạng thái', required=True, index=True, default='draft', copy=False, readonly=True)
    approved_by_id = fields.Many2one('res.users', string='Người phê duyệt', ondelete='restrict', readonly=True, copy=False)
    approved_at = fields.Datetime('Thời điểm phê duyệt', readonly=True, copy=False)
    archived_by_id = fields.Many2one('res.users', string='Người lưu trữ', ondelete='restrict', readonly=True, copy=False)
    archived_at = fields.Datetime('Thời điểm lưu trữ', readonly=True, copy=False)
    note = fields.Text('Ghi chú')
    group_ids = fields.One2many('tbu.curriculum.group', 'curriculum_id', string='Khối kiến thức', copy=False)
    line_ids = fields.One2many('tbu.curriculum.line', 'curriculum_id', string='Chi tiết học phần', copy=False)
    total_available_credits = fields.Float(
        'Tổng tín chỉ khả dụng', compute='_compute_credit_totals', store=True, digits=(6, 2),
    )
    total_mandatory_credits = fields.Float(
        'Tổng tín chỉ bắt buộc', compute='_compute_credit_totals', store=True, digits=(6, 2),
    )
    total_group_min_credits = fields.Float(
        'Tổng tín chỉ tối thiểu của các khối gốc', compute='_compute_credit_totals', store=True, digits=(6, 2),
    )

    _major_cohort_version_uniq = models.Constraint(
        'UNIQUE (major_id, cohort_id, version)',
        'Phiên bản Chương trình đào tạo cho Ngành và Khóa này đã tồn tại.',
    )
    _major_cohort_approved_uniq = models.UniqueIndex(
        "(major_id, cohort_id) WHERE state = 'approved'",
        'Mỗi Ngành và Khóa chỉ được phép có tối đa một Chương trình đào tạo đã phê duyệt.',
    )
    _version_positive = models.Constraint(
        'CHECK (version >= 1)', 'Số phiên bản Chương trình đào tạo phải lớn hơn hoặc bằng 1.',
    )
    _total_required_credits_non_negative = models.Constraint(
        'CHECK (total_required_credits >= 0)', 'Tổng số tín chỉ yêu cầu không được âm.',
    )
    _lookup_idx = models.Index('(major_id, cohort_id, state, active)')

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in {
            'faculty_id', 'total_available_credits', 'total_mandatory_credits', 'total_group_min_credits',
        }:
            return False
        return super()._has_field_access(field, operation)

    @api.depends('line_ids.credits_snapshot', 'line_ids.is_mandatory', 'group_ids.parent_id', 'group_ids.min_credits')
    def _compute_credit_totals(self):
        for curriculum in self:
            curriculum.total_available_credits = sum(curriculum.line_ids.mapped('credits_snapshot'))
            curriculum.total_mandatory_credits = sum(
                curriculum.line_ids.filtered('is_mandatory').mapped('credits_snapshot'),
            )
            curriculum.total_group_min_credits = sum(
                curriculum.group_ids.filtered(lambda group: not group.parent_id).mapped('min_credits'),
            )

    def _check_draft(self):
        self.check_access('read')
        for curriculum in self:
            if curriculum.state == 'archived':
                raise UserError(_('Chương trình đào tạo đã lưu trữ và bất biến, không thể chỉnh sửa.'))
            if curriculum.state == 'approved':
                raise UserError(_('Chương trình đào tạo đã phê duyệt là bất biến. Hãy tạo phiên bản mới để điều chỉnh.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft' or any(vals.get(field) for field in AUDIT_FIELDS):
                raise UserError(_('Chương trình đào tạo mới phải bắt đầu ở trạng thái Nháp.'))
        initial_values = dict.fromkeys(AUDIT_FIELDS, False) | {'state': 'draft'}
        return super().create([vals | initial_values for vals in vals_list])

    def write(self, vals):
        self.check_access('write')
        self._check_draft()
        if vals.get('state', 'draft') != 'draft' or set(AUDIT_FIELDS).intersection(vals):
            raise UserError(_('Hãy dùng các thao tác phê duyệt và lưu trữ phiên bản để đổi trạng thái.'))
        return super().write(vals)

    def _validate_approval_credits(self):
        for curriculum in self:
            required = curriculum.total_required_credits
            if float_compare(required, 0, precision_digits=2) <= 0:
                raise ValidationError(_('Chương trình đào tạo phải yêu cầu số tín chỉ lớn hơn 0.'))
            if not curriculum.line_ids:
                raise ValidationError(_('Chương trình đào tạo phải có ít nhất một học phần.'))
            if float_compare(curriculum.total_available_credits, required, precision_digits=2) < 0:
                raise ValidationError(_('Tổng tín chỉ khả dụng nhỏ hơn số tín chỉ yêu cầu.'))
            if float_compare(curriculum.total_mandatory_credits, required, precision_digits=2) > 0:
                raise ValidationError(_('Tổng tín chỉ bắt buộc vượt số tín chỉ yêu cầu.'))
            if float_compare(curriculum.total_group_min_credits, required, precision_digits=2) > 0:
                raise ValidationError(_('Tổng tín chỉ tối thiểu của các khối gốc vượt số tín chỉ yêu cầu.'))
            for group in curriculum.group_ids:
                if float_compare(group.available_credits, group.min_credits, precision_digits=2) < 0:
                    raise ValidationError(_('Khối %s có số tín chỉ khả dụng thấp hơn yêu cầu.', group.code))

    @api.constrains('state', 'total_required_credits', 'group_ids', 'line_ids')
    def _check_approved_credits(self):
        self.filtered(lambda curriculum: curriculum.state == 'approved')._validate_approval_credits()

    def _check_workflow_access(self, operation):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(ACADEMIC_OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được quản lý phiên bản Chương trình đào tạo.'))

    def _version_domain(self):
        self.ensure_one()
        return [('major_id', '=', self.major_id.id), ('cohort_id', '=', self.cohort_id.id)]

    def action_approve(self):
        self._check_workflow_access('write')
        with self.env.cr.savepoint():
            for curriculum in self:
                curriculum.lock_for_update(allow_referencing=True)
                curriculum._check_draft()
                if not curriculum.active:
                    raise UserError(_('Hãy kích hoạt Chương trình đào tạo trước khi phê duyệt.'))
                if self.with_context(active_test=False).search_count([
                    *curriculum._version_domain(), ('state', '=', 'approved'),
                ], limit=1):
                    raise ValidationError(_('Ngành và Khóa này đã có Chương trình đào tạo được phê duyệt.'))
                curriculum._validate_approval_credits()
                # Call the parent ORM only from the authorized transition. RPC context cannot bypass write().
                super(TbuCurriculum, curriculum).write({
                    'state': 'approved', 'approved_by_id': self.env.uid, 'approved_at': fields.Datetime.now(),
                })
                curriculum.flush_recordset(['state'])
        return True

    def action_archive_version(self):
        self._check_workflow_access('write')
        self.lock_for_update(allow_referencing=True)
        if any(curriculum.state != 'approved' for curriculum in self):
            raise UserError(_('Chỉ có thể lưu trữ phiên bản Chương trình đào tạo đã duyệt.'))
        super().write({
            'state': 'archived', 'archived_by_id': self.env.uid, 'archived_at': fields.Datetime.now(),
        })
        return True

    def action_create_new_version(self):
        self.ensure_one()
        self._check_workflow_access('read')
        self.browse().check_access('create')
        if self.state not in ('approved', 'archived'):
            raise UserError(_('Chỉ tạo phiên bản mới từ Chương trình đào tạo đã duyệt hoặc đã lưu trữ.'))
        with self.env.cr.savepoint():
            all_versions = self.with_context(active_test=False)
            previous = all_versions.search(self._version_domain(), order='version desc', limit=1)
            version = previous.version + 1
            stem = re.sub(r'-V[0-9]+$', '', self.code, flags=re.IGNORECASE)
            code = f'{stem}-V{version}'
            suffix = 1
            while all_versions.search_count([('code', '=ilike', code.replace('_', r'\_'))], limit=1):
                code = f'{stem}-V{version}-{suffix}'
                suffix += 1
            new = self.copy({'code': code, 'name': self.name, 'version': version, 'active': True})
            groups_by_parent = defaultdict(list)
            for group in self.group_ids:
                groups_by_parent[group.parent_id.id].append(group)
            new_groups = {False: False}
            queue = deque(groups_by_parent[False])
            while queue:
                group = queue.popleft()
                new_groups[group.id] = group.copy({
                    'curriculum_id': new.id,
                    'parent_id': new_groups[group.parent_id.id],
                }).id
                queue.extend(groups_by_parent[group.id])
            self.env['tbu.curriculum.line'].create([
                vals
                for line in self.line_ids
                for vals in line.copy_data({'curriculum_id': new.id, 'group_id': new_groups[line.group_id.id]})
            ])
        return {
            'type': 'ir.actions.act_window',
            'name': _('Phiên bản Chương trình đào tạo mới'),
            'res_model': self._name,
            'res_id': new.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        self._check_draft()

    def unlink(self):
        self.check_access('unlink')
        self._check_draft()
        with self.env.cr.savepoint():
            self.line_ids.unlink()
            groups = self.group_ids
            while groups:
                leaves = groups - groups.parent_id
                if not leaves:
                    raise UserError(_('Không thể xóa cây khối kiến thức có vòng lặp.'))
                groups -= leaves
                leaves.unlink()
            return super().unlink()

    @api.model
    def get_approved_curriculum(self, major_id, cohort_id):
        return self.search([
            ('major_id', '=', major_id), ('cohort_id', '=', cohort_id),
            ('state', '=', 'approved'), ('active', '=', True),
        ], limit=1)

    def get_curriculum_structure(self):
        self.ensure_one()
        self.check_access('read')
        structure = self.read([
            'code', 'name', 'major_id', 'cohort_id', 'version', 'state', 'total_required_credits',
        ], load=None)[0]
        structure['groups'] = self.group_ids.read([
            'code', 'name', 'parent_id', 'group_type', 'min_credits', 'available_credits',
        ], load=None)
        lines = self.line_ids
        courses = {course.id: course for course in lines.course_id}
        structure['lines'] = lines.read([
            'course_id', 'group_id', 'recommended_semester', 'is_mandatory', 'credits_snapshot',
        ], load=None)
        for line in structure['lines']:
            course = courses[line['course_id']]
            line.update(course_code=course.code, course_name=course.name)
        return structure

    def contains_course(self, course_id, include_equivalents=True, target_date=None):
        self.ensure_one()
        self.check_access('read')
        candidate = self.env['tbu.course'].browse(course_id)
        candidate.check_access('read')
        lines = self.line_ids
        matching_line = lines.filtered(lambda line: line.course_id == candidate)[:1]
        is_equivalence = False
        if not matching_line and candidate and include_equivalents:
            for line in lines:
                if candidate in line.course_id.get_equivalent_courses(target_date):
                    matching_line = line
                    is_equivalence = True
                    break
        return {
            'matched': bool(matching_line),
            'line_id': matching_line.id or False,
            'matched_course_id': matching_line.course_id.id or False,
            'credits_snapshot': matching_line.credits_snapshot if matching_line else 0.0,
            'is_equivalence': is_equivalence,
        }
