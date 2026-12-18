from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TbuDepartment(models.Model):
    _name = 'tbu.department'
    _inherit = 'tbu.catalog.entry'
    _description = 'Bộ môn'
    _order = 'faculty_id asc, code asc, id asc'

    faculty_id = fields.Many2one('tbu.faculty', string='Khoa', required=True, index=True, ondelete='restrict')
    description = fields.Text('Mô tả')

    @api.constrains('faculty_id')
    def _check_referenced_majors_faculty(self):
        majors = self.env['tbu.major'].with_context(active_test=False)
        for department in self:
            if majors.search_count([
                ('department_id', '=', department.id),
                ('faculty_id', '!=', department.faculty_id.id),
            ], limit=1):
                raise ValidationError(_('Khoa của Bộ môn phải khớp Khoa của các Ngành đang tham chiếu.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_referenced_by_major(self):
        if self.env['tbu.major'].with_context(active_test=False).search_count(
            [('department_id', 'in', self.ids)], limit=1,
        ):
            raise UserError(_('Bộ môn còn Ngành đào tạo tham chiếu. Hãy lưu trữ thay vì xóa.'))
