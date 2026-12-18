import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


HHMM_PATTERN = re.compile(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]')


class TbuTimeSlot(models.Model):
    _name = 'tbu.time.slot'
    _inherit = 'tbu.catalog.entry'
    _description = 'Khung tiết học'
    _order = 'period_number asc, start_minute asc, id asc'

    period_number = fields.Integer('Số thứ tự tiết', required=True, default=1, index=True)
    session = fields.Selection([
        ('morning', 'Sáng'), ('afternoon', 'Chiều'), ('evening', 'Tối'),
    ], 'Buổi học', required=True, default='morning', index=True)
    start_time = fields.Char('Giờ bắt đầu', required=True, default='07:00', size=5)
    end_time = fields.Char('Giờ kết thúc', required=True, default='07:50', size=5)
    start_minute = fields.Integer('Phút bắt đầu', compute='_compute_minutes', store=True, index=True)
    end_minute = fields.Integer('Phút kết thúc', compute='_compute_minutes', store=True, index=True)
    duration_minutes = fields.Integer('Thời lượng (phút)', compute='_compute_minutes', store=True)

    _period_active_uniq = models.UniqueIndex(
        '(period_number) WHERE active IS TRUE',
        'Số thứ tự tiết học đã tồn tại trong các khung tiết đang hoạt động.',
    )
    _period_positive = models.Constraint(
        'CHECK (period_number >= 1)', 'Số thứ tự tiết học phải lớn hơn hoặc bằng 1.',
    )
    _minute_range_check = models.Constraint(
        'CHECK (start_minute >= 0 AND end_minute <= 1440 AND end_minute > start_minute)',
        'Khung giờ tiết học không hợp lệ (giờ kết thúc phải lớn hơn giờ bắt đầu trong phạm vi 00:00–24:00).',
    )

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in {'start_minute', 'end_minute', 'duration_minutes'}:
            return False
        return super()._has_field_access(field, operation)

    @api.model
    def _parse_hhmm(self, value, allow_24=False):
        if allow_24 and value == '24:00':
            return 1440
        if not isinstance(value, str) or not HHMM_PATTERN.fullmatch(value):
            raise ValidationError(_('Giờ phải có định dạng HH:MM. Chỉ giờ kết thúc có thể là 24:00.'))
        hours, minutes = map(int, value.split(':'))
        return hours * 60 + minutes

    @api.model
    def _check_time_input(self, vals):
        # Validate before fields.Char(size=5) can truncate an invalid value.
        for field, allow_24 in [('start_time', False), ('end_time', True)]:
            if field in vals:
                self._parse_hhmm(vals[field], allow_24=allow_24)

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        defaults = self.default_get(['start_time', 'end_time'])
        for vals in vals_list:
            self._check_time_input(defaults | vals)
        self.flush_model(['active', 'period_number'])
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        self._check_time_input(vals)
        return super().write(vals)

    @api.depends('start_time', 'end_time')
    def _compute_minutes(self):
        for slot in self:
            start = self._parse_hhmm(slot.start_time) if slot.start_time else 0
            end = self._parse_hhmm(slot.end_time, allow_24=True) if slot.end_time else 0
            slot.start_minute = start
            slot.end_minute = end
            slot.duration_minutes = end - start

    @api.constrains('start_time', 'end_time', 'active', 'period_number')
    def _check_slot_range(self):
        for slot in self:
            start = self._parse_hhmm(slot.start_time)
            end = self._parse_hhmm(slot.end_time, allow_24=True)
            if end <= start:
                raise ValidationError(_('Giờ kết thúc phải lớn hơn giờ bắt đầu.'))
            if slot.active and self.search_count([
                ('id', '!=', slot.id), ('active', '=', True),
                ('start_minute', '<', end), ('end_minute', '>', start),
            ], limit=1):
                raise ValidationError(_('Khung giờ tiết học bị chồng lấn với một khung tiết đang hoạt động khác.'))
