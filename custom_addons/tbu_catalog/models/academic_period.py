from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


ACADEMIC_OFFICE = 'tbu_base.group_tbu_academic_office'


class AcademicPeriod(models.AbstractModel):
    _name = 'tbu.catalog.academic.period'
    _inherit = 'tbu.catalog.entry'
    _description = 'Kỳ đào tạo'

    start_date = fields.Date('Ngày bắt đầu', required=True)
    end_date = fields.Date('Ngày kết thúc', required=True)
    state = fields.Selection([
        ('draft', 'Nháp'), ('open', 'Đang mở'), ('closed', 'Đã đóng'),
    ], 'Trạng thái', required=True, default='draft', index=True, copy=False)
    is_current = fields.Boolean('Hiện hành', default=False, index=True, copy=False)

    _current_single_uniq = models.UniqueIndex(
        '(is_current) WHERE is_current IS TRUE', 'Chỉ được phép có duy nhất một kỳ đào tạo hiện hành.',
    )
    _current_requires_open = models.Constraint(
        "CHECK (NOT is_current OR state = 'open')",
        'Chỉ kỳ đào tạo đang mở mới có thể đặt làm hiện hành.',
    )

    _closed_fields = frozenset({'code', 'start_date', 'end_date', 'state', 'is_current'})

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft' or vals.get('is_current'):
                raise UserError(_('Kỳ đào tạo mới phải ở trạng thái Nháp và chưa hiện hành.'))
        # Force the initial values even when caller context supplies other defaults.
        return super().create([dict(vals, state='draft', is_current=False) for vals in vals_list])

    def _check_lifecycle_access(self):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(ACADEMIC_OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được quản lý vòng đời kỳ đào tạo.'))

    def write(self, vals):
        self.check_access('write')
        if {'state', 'is_current'} & vals.keys():
            self._check_lifecycle_access()
        for period in self:
            if period.state == 'closed' and self._closed_fields & vals.keys():
                raise UserError(_('Không thể sửa cấu trúc hoặc trạng thái của kỳ đào tạo đã đóng.'))
            new_state = vals.get('state', period.state)
            if new_state != period.state:
                if (period.state, new_state) == ('draft', 'open') and vals.get('active', period.active):
                    pass
                elif (period.state, new_state) == ('open', 'closed'):
                    period._check_can_close()
                else:
                    raise UserError(_('Chuyển trạng thái không hợp lệ. Chỉ mở kỳ nháp đang sử dụng và đóng kỳ đang mở.'))
            if vals.get('is_current') and (new_state != 'open' or not vals.get('active', period.active)):
                raise UserError(_('Chỉ kỳ đào tạo đang mở và đang sử dụng mới có thể đặt làm hiện hành.'))
        if vals.get('state') == 'closed':
            vals = dict(vals, is_current=False)
        return super().write(vals)

    def _check_can_close(self):
        """Validate dependencies before closing the period."""

    def action_open(self):
        self._check_lifecycle_access()
        if any(period.state != 'draft' for period in self):
            raise UserError(_('Chỉ có thể mở kỳ đào tạo ở trạng thái Nháp.'))
        return self.write({'state': 'open'})

    def action_close(self):
        self._check_lifecycle_access()
        if any(period.state != 'open' for period in self):
            raise UserError(_('Chỉ có thể đóng kỳ đào tạo đang mở.'))
        return self.write({'state': 'closed'})

    def action_set_current(self):
        self.ensure_one()
        self._check_lifecycle_access()
        if self.state != 'open' or not self.active:
            raise UserError(_('Chỉ kỳ đào tạo đang mở và đang sử dụng mới có thể đặt làm hiện hành.'))
        with self.env.cr.savepoint():
            previous = self.with_context(active_test=False).search([
                ('id', '!=', self.id), ('is_current', '=', True),
            ])
            previous.write({'is_current': False})
            previous.flush_recordset(['is_current'])
            self.write({'is_current': True})
        return True

    def _check_dates(self, overlap_domain, overlap_message):
        self.ensure_one()
        if self.end_date <= self.start_date:
            raise ValidationError(_('Ngày kết thúc phải lớn hơn ngày bắt đầu.'))
        if self.active and self.search_count([
            ('id', '!=', self.id), ('active', '=', True),
            ('start_date', '<=', self.end_date), ('end_date', '>=', self.start_date),
            *overlap_domain,
        ], limit=1):
            raise ValidationError(overlap_message)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(period.state != 'draft' for period in self):
            raise UserError(_('Chỉ có thể xóa kỳ đào tạo ở trạng thái Nháp.'))
