from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TbuMajor(models.Model):
    _name = 'tbu.major'
    _inherit = 'tbu.catalog.entry'
    _description = 'Ngành đào tạo'

    faculty_id = fields.Many2one('tbu.faculty', string='Khoa', required=True, index=True, ondelete='restrict')
    department_id = fields.Many2one(
        'tbu.department', string='Bộ môn', index=True, ondelete='restrict',
        domain="[('faculty_id', '=', faculty_id)]",
        groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader',
    )
    degree_level = fields.Selection([
        ('bachelor', 'Đại học'), ('engineer', 'Kỹ sư'), ('master', 'Thạc sĩ'),
        ('doctor', 'Tiến sĩ'), ('college', 'Cao đẳng'),
    ], 'Trình độ đào tạo', required=True, default='bachelor', index=True)
    training_type = fields.Selection([
        ('regular', 'Chính quy'), ('in_service', 'Vừa làm vừa học'),
        ('bridging', 'Liên thông'), ('second_degree', 'Văn bằng 2'),
    ], 'Hình thức đào tạo', required=True, default='regular', index=True)
    standard_duration_years = fields.Float('Thời gian đào tạo (năm)', default=0.0, digits=(4, 1))
    description = fields.Text('Ghi chú')
    admin_class_ids = fields.One2many('tbu.admin.class', 'major_id', string='Lớp hành chính')

    _duration_non_negative = models.Constraint(
        'CHECK (standard_duration_years IS NULL OR standard_duration_years >= 0)',
        'Thời gian đào tạo chuẩn không được âm.',
    )

    @api.constrains('faculty_id', 'department_id')
    def _check_department_faculty(self):
        for major in self:
            if major.department_id and major.department_id.faculty_id != major.faculty_id:
                raise ValidationError(_('Bộ môn của Ngành phải trực thuộc cùng Khoa.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_referenced_by_class(self):
        if self.with_context(active_test=False).admin_class_ids:
            raise UserError(_('Ngành còn Lớp hành chính tham chiếu. Hãy lưu trữ thay vì xóa.'))
