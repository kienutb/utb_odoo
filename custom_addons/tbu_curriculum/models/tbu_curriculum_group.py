from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.tbu_catalog.models.catalog_entry import CODE_PATTERN


class TbuCurriculumGroup(models.Model):
    _name = 'tbu.curriculum.group'
    _description = 'Khối kiến thức trong Chương trình đào tạo'
    _parent_name = 'parent_id'
    _order = 'curriculum_id asc, sequence asc, id asc'

    curriculum_id = fields.Many2one(
        'tbu.curriculum', string='Chương trình đào tạo', required=True, index=True, ondelete='cascade',
    )
    parent_id = fields.Many2one(
        'tbu.curriculum.group', string='Khối cha', index=True, ondelete='restrict',
        domain="[('curriculum_id', '=', curriculum_id), ('id', '!=', id)]",
    )
    child_ids = fields.One2many('tbu.curriculum.group', 'parent_id', string='Khối con')
    faculty_id = fields.Many2one(
        related='curriculum_id.faculty_id', store=True, readonly=True, index=True, ondelete='restrict',
    )
    parent_state = fields.Selection(related='curriculum_id.state')
    code = fields.Char('Mã khối', required=True, index=True, trim=True)
    name = fields.Char('Tên khối', required=True, trim=True)
    group_type = fields.Selection([
        ('mandatory', 'Bắt buộc'), ('elective', 'Tự chọn'),
    ], 'Loại khối', required=True, default='mandatory', index=True)
    min_credits = fields.Float('Tín chỉ tối thiểu', required=True, digits=(6, 2), default=0.0)
    sequence = fields.Integer('Thứ tự', required=True, default=10)
    line_ids = fields.One2many('tbu.curriculum.line', 'group_id', string='Học phần')
    available_credits = fields.Float(
        'Tín chỉ khả dụng', compute='_compute_group_credits', store=True, recursive=True, digits=(6, 2),
    )
    mandatory_credits = fields.Float(
        'Tín chỉ bắt buộc', compute='_compute_group_credits', store=True, recursive=True, digits=(6, 2),
    )

    _curriculum_code_lower_uniq = models.UniqueIndex(
        '(curriculum_id, LOWER(code))', 'Mã khối kiến thức đã tồn tại trong Chương trình đào tạo này.',
    )
    _min_credits_non_negative = models.Constraint(
        'CHECK (min_credits >= 0)', 'Số tín chỉ tối thiểu của khối kiến thức không được âm.',
    )
    _sequence_non_negative = models.Constraint('CHECK (sequence >= 0)', 'Thứ tự khối kiến thức không được âm.')

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in {'faculty_id', 'available_credits', 'mandatory_credits'}:
            return False
        return super()._has_field_access(field, operation)

    @api.depends('line_ids.credits_snapshot', 'line_ids.is_mandatory',
                 'child_ids.available_credits', 'child_ids.mandatory_credits')
    def _compute_group_credits(self):
        for group in self:
            group.available_credits = (
                sum(group.line_ids.mapped('credits_snapshot')) + sum(group.child_ids.mapped('available_credits'))
            )
            group.mandatory_credits = (
                sum(group.line_ids.filtered('is_mandatory').mapped('credits_snapshot'))
                + sum(group.child_ids.mapped('mandatory_credits'))
            )

    @api.constrains('code')
    def _check_code(self):
        if any(not CODE_PATTERN.fullmatch(group.code or '') for group in self):
            raise ValidationError(_('Mã khối chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))

    @api.constrains('parent_id', 'curriculum_id')
    def _check_group_structure(self):
        for group in self:
            if group.parent_id and group.parent_id.curriculum_id != group.curriculum_id:
                raise ValidationError(_('Khối cha phải thuộc cùng Chương trình đào tạo.'))
        if self._has_cycle():
            raise ValidationError(_('Cây khối kiến thức có vòng lặp.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        defaults = self.default_get(['curriculum_id', 'parent_id'])
        curricula = self.env['tbu.curriculum']
        for vals in vals_list:
            values = defaults | vals
            curricula |= curricula.browse(values.get('curriculum_id'))
            curricula |= self.browse(values.get('parent_id')).curriculum_id
        curricula._check_draft()
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        curricula = self.curriculum_id
        if 'curriculum_id' in vals:
            target = curricula.browse(vals['curriculum_id'])
            curricula |= target
            for group in self:
                if group.curriculum_id != target and (group.child_ids or group.line_ids):
                    raise UserError(_('Không thể chuyển khối đang có khối con hoặc học phần sang chương trình khác.'))
        if 'parent_id' in vals:
            curricula |= self.browse(vals['parent_id']).curriculum_id
        curricula._check_draft()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_empty_draft(self):
        self.curriculum_id._check_draft()
        if self.child_ids or self.line_ids:
            raise UserError(_('Hãy xóa các khối con và học phần trực thuộc trước khi xóa khối kiến thức.'))
