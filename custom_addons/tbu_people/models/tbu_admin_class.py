from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


CLASS_PEOPLE_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader'
)


class TbuAdminClass(models.Model):
    _inherit = 'tbu.admin.class'

    advisor_id = fields.Many2one(
        'tbu.lecturer', string='Cố vấn học tập', index=True, ondelete='restrict',
        domain="[('faculty_id', '=', faculty_id), ('active', '=', True)]",
        groups=CLASS_PEOPLE_GROUPS,
    )
    student_ids = fields.One2many(
        'tbu.student', 'admin_class_id', string='Danh sách sinh viên',
        groups=CLASS_PEOPLE_GROUPS,
    )
    student_count = fields.Integer(
        'Sĩ số hiện tại', compute='_compute_student_count', store=False,
        groups=CLASS_PEOPLE_GROUPS,
    )

    @api.depends('student_ids')
    def _compute_student_count(self):
        counts = {}
        if self.ids:
            grouped = self.env['tbu.student']._read_group(
                [('admin_class_id', 'in', self.ids), ('active', '=', True)],
                groupby=['admin_class_id'],
                aggregates=['__count'],
            )
            counts = {admin_class.id: count for admin_class, count in grouped}
        for admin_class in self:
            admin_class.student_count = counts.get(admin_class.id, 0)

    @api.constrains('advisor_id', 'faculty_id')
    def _check_advisor_faculty(self):
        for admin_class in self:
            if admin_class.advisor_id:
                if not admin_class.advisor_id.active:
                    raise ValidationError(_('Cố vấn học tập phải đang hoạt động.'))
                if admin_class.advisor_id.faculty_id != admin_class.faculty_id:
                    raise ValidationError(_('Cố vấn học tập phải trực thuộc cùng Khoa với Lớp hành chính.'))
