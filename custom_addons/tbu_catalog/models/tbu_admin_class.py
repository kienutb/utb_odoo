from odoo import fields, models


class TbuAdminClass(models.Model):
    _name = 'tbu.admin.class'
    _inherit = 'tbu.catalog.entry'
    _description = 'Lớp hành chính'
    _order = 'cohort_id desc, code asc, id asc'

    cohort_id = fields.Many2one(
        'tbu.cohort', string='Khóa tuyển sinh', required=True, index=True, ondelete='restrict',
    )
    major_id = fields.Many2one('tbu.major', string='Ngành đào tạo', required=True, index=True, ondelete='restrict')
    faculty_id = fields.Many2one(related='major_id.faculty_id', store=True, readonly=True, index=True, ondelete='restrict')
    expected_size = fields.Integer('Sĩ số dự kiến', default=0)
    note = fields.Text('Ghi chú')

    _expected_size_non_negative = models.Constraint(
        'CHECK (expected_size >= 0)', 'Sĩ số dự kiến không được âm.',
    )

    def _has_field_access(self, field, operation):
        if field.name == 'faculty_id' and operation == 'write':
            return False
        return super()._has_field_access(field, operation)
