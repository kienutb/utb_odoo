from decimal import Decimal

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .finance_math import compute_discount_from_gross, quantize_money
from .tbu_tuition_fee_schedule import CODE_PATTERN, FINANCE_ACCOUNTANT


EXEMPTION_WORKFLOW = object()
EXEMPTION_STATES = [
    ('draft', 'Nháp'),
    ('approved', 'Đã duyệt'),
    ('cancelled', 'Đã hủy'),
]
DISCOUNT_TYPES = [
    ('percent', 'Theo tỷ lệ (%)'),
    ('fixed_amount', 'Số tiền cố định'),
]
EXEMPTION_PROTECTED_FIELDS = frozenset({
    'state',
    'approved_by_id',
    'approved_at',
})
EXEMPTION_IMMUTABLE_FIELDS = frozenset({
    'code',
    'company_id',
    'currency_id',
    'student_id',
    'semester_id',
    'effective_from_date',
    'effective_to_date',
    'discount_type',
    'discount_percent',
    'discount_amount',
    'max_discount_amount',
})


class TbuTuitionExemption(models.Model):
    _name = 'tbu.tuition.exemption'
    _description = 'Chính sách miễn giảm học phí'
    _rec_name = 'name'
    _rec_names_search = ['code', 'name', 'student_code', 'student_name']
    _order = 'effective_from_date desc, code asc, id desc'

    code = fields.Char('Mã hồ sơ miễn giảm', required=True, index=True, trim=True)
    name = fields.Char('Tên chính sách miễn giảm', required=True, index=True, trim=True)
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        required=True,
        default=lambda self: self.env.company,
        ondelete='restrict',
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Tiền tệ',
        required=True,
        default=lambda self: self.env.company.currency_id,
        ondelete='restrict',
    )
    student_id = fields.Many2one(
        'tbu.student',
        string='Sinh viên',
        required=True,
        ondelete='restrict',
        index=True,
    )
    student_code = fields.Char(
        'Mã sinh viên',
        related='student_id.student_code',
        store=True,
        readonly=True,
        index=True,
        compute_sudo=True,
    )
    student_name = fields.Char(
        'Họ tên sinh viên',
        related='student_id.name',
        store=True,
        readonly=True,
        compute_sudo=True,
    )
    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ áp dụng',
        default=False,
        ondelete='restrict',
        index=True,
    )
    effective_from_date = fields.Date('Hiệu lực từ ngày', required=True, index=True)
    effective_to_date = fields.Date('Hiệu lực đến ngày', default=False, index=True)
    discount_type = fields.Selection(
        DISCOUNT_TYPES,
        string='Loại miễn giảm',
        required=True,
        default='percent',
        index=True,
    )
    discount_percent = fields.Float('Tỷ lệ giảm (%)', default=0.0, digits=(6, 2))
    discount_amount = fields.Monetary(
        'Số tiền giảm cố định',
        default=0.0,
        currency_field='currency_id',
    )
    max_discount_amount = fields.Monetary(
        'Trần giảm tối đa / học kỳ',
        default=0.0,
        currency_field='currency_id',
    )
    reason = fields.Text('Lý do / Số quyết định', required=True)
    state = fields.Selection(
        EXEMPTION_STATES,
        string='Trạng thái',
        required=True,
        default='draft',
        readonly=True,
        copy=False,
        index=True,
    )
    approved_by_id = fields.Many2one(
        'res.users',
        string='Người duyệt',
        default=False,
        readonly=True,
        copy=False,
        ondelete='restrict',
    )
    approved_at = fields.Datetime(
        'Thời điểm duyệt',
        default=False,
        readonly=True,
        copy=False,
    )
    active = fields.Boolean('Đang sử dụng', default=True, index=True)
    charge_count = fields.Integer(
        'Số công nợ áp dụng',
        compute='_compute_charge_count',
        store=False,
    )

    _code_lower_uniq = models.UniqueIndex(
        '(LOWER(code))',
        'Mã hồ sơ miễn giảm đã tồn tại.',
    )
    _effective_dates_valid = models.Constraint(
        'CHECK (effective_to_date IS NULL OR effective_to_date >= effective_from_date)',
        'Ngày kết thúc hiệu lực miễn giảm phải >= ngày bắt đầu.',
    )
    _percent_range_check = models.Constraint(
        "CHECK (discount_type <> 'percent' OR (discount_percent > 0 AND discount_percent <= 100))",
        'Tỷ lệ miễn giảm phải trong khoảng (0, 100].',
    )
    _fixed_amount_check = models.Constraint(
        "CHECK (discount_type <> 'fixed_amount' OR discount_amount > 0)",
        'Số tiền miễn giảm cố định phải lớn hơn 0.',
    )
    _max_discount_non_negative = models.Constraint(
        'CHECK (max_discount_amount IS NULL OR max_discount_amount >= 0)',
        'Trần miễn giảm tối đa không được âm.',
    )
    _student_state_idx = models.Index(
        '(student_id, state, active, effective_from_date)',
    )

    @api.depends('code', 'name', 'student_code')
    def _compute_display_name(self):
        for rec in self:
            prefix = f'[{rec.code}] '
            student_part = f' - {rec.student_code}' if rec.student_code else ''
            rec.display_name = f'{prefix}{rec.name}{student_part}'

    def _compute_charge_count(self):
        Charge = self.env['tbu.tuition.charge']
        counts = {
            exemption.id: count
            for exemption, count in Charge._read_group(
                [('exemption_id', 'in', self.ids)],
                groupby=['exemption_id'],
                aggregates=['__count'],
            )
        }
        for rec in self:
            rec.charge_count = counts.get(rec.id, 0)

    @api.onchange('company_id')
    def _onchange_company_id(self):
        for rec in self:
            if rec.company_id:
                rec.currency_id = rec.company_id.currency_id

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in EXEMPTION_PROTECTED_FIELDS:
            if self.env.context.get('_finance_exemption_workflow') is not EXEMPTION_WORKFLOW and not self.env.su:
                return False
        return super()._has_field_access(field, operation)

    @api.constrains('code')
    def _check_code_format(self):
        for rec in self:
            code = (rec.code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_(
                    'Mã miễn giảm chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'
                ))

    @api.constrains('effective_from_date', 'effective_to_date')
    def _check_effective_dates(self):
        for rec in self:
            if rec.effective_to_date and rec.effective_to_date < rec.effective_from_date:
                raise ValidationError(_('Ngày kết thúc hiệu lực miễn giảm phải >= ngày bắt đầu.'))

    @api.constrains('discount_type', 'discount_percent', 'discount_amount', 'max_discount_amount')
    def _check_discount_values(self):
        for rec in self:
            if rec.discount_type == 'percent':
                if rec.discount_percent <= 0 or rec.discount_percent > 100:
                    raise ValidationError(_('Tỷ lệ miễn giảm phải trong khoảng (0, 100].'))
                if rec.max_discount_amount and rec.max_discount_amount < 0:
                    raise ValidationError(_('Trần miễn giảm tối đa không được âm.'))
            elif rec.discount_type == 'fixed_amount':
                if rec.discount_amount <= 0:
                    raise ValidationError(_('Số tiền miễn giảm cố định phải lớn hơn 0.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        is_workflow = self.env.context.get('_finance_exemption_workflow') is EXEMPTION_WORKFLOW
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            if not is_workflow:
                if item.get('state', 'draft') != 'draft':
                    raise UserError(_('Hồ sơ miễn giảm mới phải ở trạng thái Nháp.'))
                item['state'] = 'draft'
                item.pop('approved_by_id', None)
                item.pop('approved_at', None)
            if not item.get('company_id'):
                item['company_id'] = self.env.company.id
            if not item.get('currency_id'):
                company = self.env['res.company'].browse(item['company_id'])
                item['currency_id'] = company.currency_id.id
            prepared.append(item)
        records = super(
            TbuTuitionExemption,
            self.with_context(_finance_exemption_workflow=EXEMPTION_WORKFLOW),
        ).create(prepared)
        return records.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_finance_exemption_workflow') is EXEMPTION_WORKFLOW
        if not is_workflow:
            if vals.keys() & EXEMPTION_PROTECTED_FIELDS:
                raise UserError(_('Hãy dùng nút Duyệt hoặc Hủy để thay đổi trạng thái miễn giảm.'))
            if vals.keys() & EXEMPTION_IMMUTABLE_FIELDS:
                for rec in self:
                    if rec.state != 'draft':
                        raise UserError(_(
                            'Không thể chỉnh sửa thông số cốt lõi của hồ sơ miễn giảm "%s" sau khi đã duyệt/hủy.',
                            rec.code,
                        ))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unused_draft(self):
        Charge = self.env['tbu.tuition.charge']
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Chỉ có thể xóa hồ sơ miễn giảm ở trạng thái Nháp.'))
            if Charge.search_count([('exemption_id', '=', rec.id)], limit=1):
                raise UserError(_('Không thể xóa hồ sơ miễn giảm đã được tham chiếu trên công nợ học phí.'))

    def _check_accountant_access(self, operation='write'):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(FINANCE_ACCOUNTANT):
            raise AccessError(_('Chỉ Kế toán mới được phép duyệt hoặc hủy hồ sơ miễn giảm.'))

    def action_approve(self):
        self._check_accountant_access('write')
        if any(rec.state != 'draft' for rec in self):
            raise UserError(_('Chỉ có thể duyệt hồ sơ miễn giảm đang ở trạng thái Nháp.'))
        self.with_context(_finance_exemption_workflow=EXEMPTION_WORKFLOW).write({
            'state': 'approved',
            'approved_by_id': self.env.user.id,
            'approved_at': fields.Datetime.now(),
        })
        return True

    def action_cancel(self):
        self._check_accountant_access('write')
        if any(rec.state == 'cancelled' for rec in self):
            raise UserError(_('Hồ sơ miễn giảm đã ở trạng thái Đã hủy.'))
        Charge = self.env['tbu.tuition.charge']
        for rec in self:
            if rec.state == 'approved':
                in_use = Charge.search_count([
                    ('exemption_id', '=', rec.id),
                    '|',
                    ('state', 'in', ('invoiced', 'adjusted')),
                    ('invoice_state', '=', 'posted'),
                ], limit=1)
                if in_use:
                    raise UserError(_(
                        'Không thể hủy hồ sơ miễn giảm "%s" vì đã áp dụng vào công nợ/hóa đơn.',
                        rec.code,
                    ))
        self.with_context(_finance_exemption_workflow=EXEMPTION_WORKFLOW).write({
            'state': 'cancelled',
        })
        return True

    def action_view_charges(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Công nợ áp dụng miễn giảm'),
            'res_model': 'tbu.tuition.charge',
            'view_mode': 'list,form',
            'domain': [('exemption_id', '=', self.id)],
            'context': {'create': False},
        }

    @api.model
    def resolve_exemption_and_discount(self, student, semester, company, currency, gross_amount, check_date=None):
        """Chọn 1 chính sách miễn giảm đã duyệt có lợi nhất cho sinh viên (không cộng dồn)."""
        dp = currency.decimal_places if currency else 0
        gross_dec = quantize_money(Decimal(str(gross_amount or 0)), dp)
        if not student or not semester or not company or not currency or gross_dec <= Decimal('0'):
            return self.browse(), {
                'gross_amount': float(gross_dec),
                'discount_amount': 0.0,
                'net_amount': float(gross_dec),
            }

        target_date = check_date or semester.start_date or fields.Date.context_today(self)
        candidates = self.search([
            ('state', '=', 'approved'),
            ('active', '=', True),
            ('student_id', '=', student.id),
            ('company_id', '=', company.id),
            ('currency_id', '=', currency.id),
            ('effective_from_date', '<=', target_date),
            '|', ('effective_to_date', '=', False), ('effective_to_date', '>=', target_date),
            '|', ('semester_id', '=', False), ('semester_id', '=', semester.id),
        ])

        if not candidates:
            return self.browse(), {
                'gross_amount': float(gross_dec),
                'discount_amount': 0.0,
                'net_amount': float(gross_dec),
            }

        Charge = self.env['tbu.tuition.charge']
        best_choice = None
        for ex in candidates:
            used_dec = Decimal('0')
            if ex.discount_type == 'fixed_amount' or (ex.discount_type == 'percent' and ex.max_discount_amount > 0):
                used_charges = Charge.search([
                    ('student_id', '=', student.id),
                    ('semester_id', '=', semester.id),
                    ('exemption_id', '=', ex.id),
                    ('charge_type', '=', 'tuition'),
                    ('state', 'in', ('draft', 'invoiced')),
                ])
                used_dec = sum((Decimal(str(c.discount_amount)) for c in used_charges), Decimal('0'))

            amounts = compute_discount_from_gross(
                gross_dec,
                dp,
                discount_type=ex.discount_type,
                discount_percent=ex.discount_percent,
                discount_amount=ex.discount_amount,
                max_discount_amount=ex.max_discount_amount,
                already_used_discount=used_dec,
            )
            disc_dec = Decimal(str(amounts['discount_amount']))
            rank_key = (
                disc_dec,
                1 if ex.semester_id else 0,
                ex.effective_from_date,
                ex.id,
            )
            if best_choice is None or rank_key > best_choice[0]:
                best_choice = (rank_key, ex, amounts)

        if best_choice is None or best_choice[0][0] <= Decimal('0'):
            return self.browse(), {
                'gross_amount': float(gross_dec),
                'discount_amount': 0.0,
                'net_amount': float(gross_dec),
            }

        return best_choice[1], best_choice[2]
