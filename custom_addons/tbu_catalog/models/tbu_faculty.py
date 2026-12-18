from odoo import _, api, fields, models
from odoo.exceptions import UserError


class TbuFaculty(models.Model):
    _name = 'tbu.faculty'
    _inherit = 'tbu.catalog.entry'
    _description = 'Khoa'

    short_name = fields.Char('Tên viết tắt')
    email = fields.Char('Email')
    phone = fields.Char('Điện thoại')
    office_location = fields.Char('Văn phòng')
    description = fields.Text('Ghi chú')
    department_ids = fields.One2many('tbu.department', 'faculty_id', string='Bộ môn')
    major_ids = fields.One2many('tbu.major', 'faculty_id', string='Ngành đào tạo')
    admin_class_ids = fields.One2many('tbu.admin.class', 'faculty_id', string='Lớp hành chính')
    leader_user_ids = fields.Many2many(
        'res.users', 'tbu_faculty_res_users_rel', 'faculty_id', 'user_id',
        string='Lãnh đạo Khoa phụ trách', readonly=True, copy=False,
    )

    def _has_field_access(self, field, operation):
        # Faculty scope is assigned on res.users, which invalidates the access cache.
        if field.name == 'leader_user_ids' and operation == 'write' and not self.env.su:
            return False
        return super()._has_field_access(field, operation)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_linked(self):
        for faculty in self.with_context(active_test=False):
            if faculty.department_ids or faculty.major_ids or faculty.admin_class_ids or faculty.leader_user_ids:
                raise UserError(_('Khoa còn dữ liệu hoặc lãnh đạo phụ trách. Hãy lưu trữ thay vì xóa.'))
