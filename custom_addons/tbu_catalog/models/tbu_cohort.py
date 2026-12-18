from odoo import _, api, fields, models
from odoo.exceptions import UserError


class TbuCohort(models.Model):
    _name = 'tbu.cohort'
    _inherit = 'tbu.catalog.entry'
    _description = 'Khóa tuyển sinh'
    _order = 'admission_year desc, code asc, id asc'

    admission_year = fields.Integer('Năm nhập học', required=True, index=True)
    expected_graduation_year = fields.Integer('Năm tốt nghiệp dự kiến')
    note = fields.Text('Ghi chú')
    admin_class_ids = fields.One2many('tbu.admin.class', 'cohort_id', string='Lớp hành chính')

    _admission_year_range = models.Constraint(
        'CHECK (admission_year >= 1950 AND admission_year <= 2100)',
        'Năm nhập học phải nằm trong khoảng 1950–2100.',
    )
    # The ORM stores an empty Integer as zero.
    _graduation_year_check = models.Constraint(
        'CHECK (NULLIF(expected_graduation_year, 0) IS NULL OR expected_graduation_year >= admission_year)',
        'Năm tốt nghiệp dự kiến phải lớn hơn hoặc bằng năm nhập học.',
    )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_referenced_by_class(self):
        if self.with_context(active_test=False).admin_class_ids:
            raise UserError(_('Khóa tuyển sinh còn Lớp hành chính tham chiếu. Hãy lưu trữ thay vì xóa.'))
