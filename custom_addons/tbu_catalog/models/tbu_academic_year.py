from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class TbuAcademicYear(models.Model):
    _name = 'tbu.academic.year'
    _inherit = 'tbu.catalog.academic.period'
    _description = 'Năm học'
    _order = 'start_date desc, code desc, id desc'

    start_date = fields.Date(index=True)
    end_date = fields.Date(index=True)
    semester_ids = fields.One2many('tbu.semester', 'academic_year_id', string='Học kỳ')

    _date_range_check = models.Constraint(
        'CHECK (end_date > start_date)', 'Ngày kết thúc năm học phải lớn hơn ngày bắt đầu.',
    )
    _date_lookup_idx = models.Index('(active, start_date, end_date)')

    @api.constrains('start_date', 'end_date', 'active')
    def _check_year_dates(self):
        for year in self:
            year._check_dates([], _('Khoảng thời gian của năm học bị chồng lấn với năm học khác.'))
            for semester in year.with_context(active_test=False).semester_ids:
                if semester.start_date < year.start_date or semester.end_date > year.end_date:
                    raise ValidationError(_('Khoảng thời gian năm học phải bao trọn các học kỳ trực thuộc.'))

    def _check_can_close(self):
        if any(semester.state != 'closed' for semester in self.with_context(active_test=False).semester_ids):
            raise UserError(_('Cần đóng tất cả học kỳ trước khi đóng năm học.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_with_semesters(self):
        if self.with_context(active_test=False).semester_ids:
            raise UserError(_('Năm học còn học kỳ trực thuộc. Hãy lưu trữ thay vì xóa.'))
