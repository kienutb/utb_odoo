from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class TbuCurriculumLine(models.Model):
    _name = 'tbu.curriculum.line'
    _description = 'Chi tiết học phần trong Chương trình đào tạo'
    _rec_name = 'display_name'
    _order = 'curriculum_id asc, recommended_semester asc, sequence asc, id asc'

    curriculum_id = fields.Many2one(
        'tbu.curriculum', string='Chương trình đào tạo', required=True, index=True, ondelete='cascade',
    )
    group_id = fields.Many2one(
        'tbu.curriculum.group', string='Khối kiến thức', required=True, index=True, ondelete='restrict',
        domain="[('curriculum_id', '=', curriculum_id)]",
    )
    course_id = fields.Many2one('tbu.course', string='Học phần', required=True, index=True, ondelete='restrict')
    faculty_id = fields.Many2one(
        related='curriculum_id.faculty_id', store=True, readonly=True, index=True, ondelete='restrict',
    )
    parent_state = fields.Selection(related='curriculum_id.state')
    recommended_semester = fields.Integer('Học kỳ khuyến nghị', required=True, default=1, index=True)
    is_mandatory = fields.Boolean('Bắt buộc', default=True, index=True)
    credits_snapshot = fields.Float('Tín chỉ theo chương trình', required=True, default=0.0, digits=(5, 2))
    course_credits = fields.Float(related='course_id.credits', string='Tín chỉ danh mục', readonly=True, digits=(5, 2))
    sequence = fields.Integer('Thứ tự', required=True, default=10)
    note = fields.Char('Ghi chú', trim=True)

    _curriculum_course_uniq = models.Constraint(
        'UNIQUE (curriculum_id, course_id)', 'Mỗi học phần chỉ được xuất hiện một lần trong cùng một Chương trình đào tạo.',
    )
    _credits_snapshot_positive = models.Constraint(
        'CHECK (credits_snapshot > 0)', 'Số tín chỉ học phần trong Chương trình đào tạo phải lớn hơn 0.',
    )
    _recommended_semester_positive = models.Constraint(
        'CHECK (recommended_semester >= 1)', 'Học kỳ khuyến nghị phải lớn hơn hoặc bằng 1.',
    )
    _sequence_non_negative = models.Constraint('CHECK (sequence >= 0)', 'Thứ tự hiển thị không được âm.')

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name == 'faculty_id':
            return False
        return super()._has_field_access(field, operation)

    @api.depends('course_id.code', 'course_id.name')
    def _compute_display_name(self):
        for line in self:
            line.display_name = line.course_id.display_name or ''

    @api.constrains('curriculum_id', 'group_id')
    def _check_group_curriculum(self):
        for line in self:
            if line.group_id.curriculum_id != line.curriculum_id:
                raise ValidationError(_('Khối kiến thức của học phần phải thuộc cùng Chương trình đào tạo.'))

    @api.onchange('course_id')
    def _onchange_course_id(self):
        if self.course_id and self.curriculum_id.state == 'draft':
            self.credits_snapshot = self.course_id.credits

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        defaults = self.default_get(['curriculum_id', 'group_id', 'course_id', 'credits_snapshot'])
        curricula = self.env['tbu.curriculum']
        groups = self.env['tbu.curriculum.group']
        courses = self.env['tbu.course']
        values_list = [defaults | vals for vals in vals_list]
        for vals in values_list:
            curricula |= curricula.browse(vals.get('curriculum_id'))
            curricula |= groups.browse(vals.get('group_id')).curriculum_id
        curricula._check_draft()
        for vals in values_list:
            if vals.get('course_id') and float_compare(vals.get('credits_snapshot') or 0, 0, precision_digits=2) <= 0:
                vals['credits_snapshot'] = courses.browse(vals['course_id']).credits
        return super().create(values_list)

    def write(self, vals):
        self.check_access('write')
        curricula = self.curriculum_id | self.env['tbu.curriculum'].browse(vals.get('curriculum_id'))
        curricula |= self.env['tbu.curriculum.group'].browse(vals.get('group_id')).curriculum_id
        curricula._check_draft()
        if vals.get('course_id') and 'credits_snapshot' not in vals:
            course = self.env['tbu.course'].browse(vals['course_id'])
            changed = self.filtered(lambda line: line.course_id != course)
            if changed:
                super(TbuCurriculumLine, changed).write(vals | {'credits_snapshot': course.credits})
            return super(TbuCurriculumLine, self - changed).write(vals)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        self.curriculum_id._check_draft()
