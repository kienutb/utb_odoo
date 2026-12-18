from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TbuSemester(models.Model):
    _name = 'tbu.semester'
    _inherit = 'tbu.catalog.academic.period'
    _description = 'Học kỳ'
    _order = 'academic_year_id desc, sequence asc, id asc'
    _closed_fields = frozenset({
        'code', 'start_date', 'end_date', 'state', 'is_current', 'academic_year_id', 'sequence', 'semester_type',
    })

    academic_year_id = fields.Many2one(
        'tbu.academic.year', string='Năm học', required=True, index=True, ondelete='restrict',
    )
    sequence = fields.Integer('Thứ tự', required=True, default=1)
    semester_type = fields.Selection([
        ('regular', 'Học kỳ chính'), ('summer', 'Học kỳ hè'), ('extra', 'Học kỳ phụ'),
    ], 'Loại học kỳ', required=True, index=True, default='regular')

    _year_sequence_uniq = models.Constraint(
        'UNIQUE (academic_year_id, sequence)', 'Thứ tự học kỳ phải là duy nhất trong cùng một năm học.',
    )
    _sequence_positive = models.Constraint(
        'CHECK (sequence >= 1)', 'Thứ tự học kỳ phải lớn hơn hoặc bằng 1.',
    )
    _date_range_check = models.Constraint(
        'CHECK (end_date > start_date)', 'Ngày kết thúc học kỳ phải lớn hơn ngày bắt đầu.',
    )
    _year_date_idx = models.Index('(academic_year_id, active, start_date, end_date)')

    @api.constrains('academic_year_id', 'start_date', 'end_date', 'active')
    def _check_semester_dates(self):
        for semester in self:
            year = semester.academic_year_id
            if semester.start_date < year.start_date or semester.end_date > year.end_date:
                raise ValidationError(_('Khoảng thời gian học kỳ phải nằm trong năm học chủ quản.'))
            semester._check_dates(
                [('academic_year_id', '=', year.id)],
                _('Khoảng thời gian của học kỳ bị chồng lấn với một học kỳ khác trong cùng năm học.'),
            )

    @api.constrains('state', 'academic_year_id', 'is_current')
    def _check_parent_state(self):
        for semester in self:
            if semester.state == 'open' and semester.academic_year_id.state != 'open':
                raise ValidationError(_('Chỉ có thể mở hoặc đặt hiện hành học kỳ khi năm học đang mở.'))
