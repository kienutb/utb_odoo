from collections import defaultdict
from decimal import Decimal

from odoo import _, api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .finance_math import compute_tuition_amounts, quantize_money
from .tbu_tuition_charge import CHARGE_WORKFLOW
from .tbu_tuition_fee_schedule import CODE_PATTERN, FINANCE_ACCOUNTANT


BATCH_WORKFLOW = object()
BATCH_STATES = [
    ('draft', 'Nháp'),
    ('generated', 'Đã sinh công nợ & hóa đơn'),
    ('done', 'Đã chốt đợt'),
]
BATCH_PROTECTED_FIELDS = frozenset({
    'state',
    'generated_at',
    'generated_by_id',
})
BATCH_NON_DRAFT_LOCKED_FIELDS = frozenset({
    'semester_id',
    'company_id',
    'journal_id',
})
BATCH_DONE_LOCKED_FIELDS = BATCH_NON_DRAFT_LOCKED_FIELDS | frozenset({
    'code',
    'name',
    'income_account_id',
    'invoice_date',
    'due_date',
})


class TbuTuitionBillingBatch(models.Model):
    _name = 'tbu.tuition.billing.batch'
    _description = 'Đợt tính học phí & Sinh hóa đơn hàng loạt'
    _rec_name = 'name'
    _rec_names_search = ['code', 'name']
    _order = 'invoice_date desc, id desc'

    code = fields.Char('Mã đợt tính học phí', required=True, index=True, trim=True)
    name = fields.Char('Tên đợt tính học phí', required=True, index=True, trim=True)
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
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ',
        required=True,
        ondelete='restrict',
        index=True,
    )
    journal_id = fields.Many2one(
        'account.journal',
        string='Sổ nhật ký bán hàng',
        required=True,
        domain="[('type', '=', 'sale'), ('company_id', '=', company_id)]",
        ondelete='restrict',
    )
    income_account_id = fields.Many2one(
        'account.account',
        string='Tài khoản doanh thu',
        default=False,
        domain="[('account_type', 'in', ('income', 'income_other')), ('company_ids', 'in', [company_id])]",
        ondelete='restrict',
    )
    invoice_date = fields.Date(
        'Ngày lập hóa đơn',
        required=True,
        default=fields.Date.context_today,
        index=True,
    )
    due_date = fields.Date(
        'Hạn thanh toán',
        required=True,
        default=fields.Date.context_today,
    )
    state = fields.Selection(
        BATCH_STATES,
        string='Trạng thái',
        required=True,
        default='draft',
        readonly=True,
        copy=False,
        index=True,
    )
    charge_ids = fields.One2many(
        'tbu.tuition.charge',
        'billing_batch_id',
        string='Công nợ học phí',
        readonly=True,
    )
    invoice_ids = fields.One2many(
        'account.move',
        'tbu_billing_batch_id',
        string='Hóa đơn & Phiếu ghi có',
        readonly=True,
    )
    charge_count = fields.Integer(
        'Số công nợ',
        compute='_compute_counts',
        store=False,
    )
    invoice_count = fields.Integer(
        'Số hóa đơn',
        compute='_compute_counts',
        store=False,
    )
    credit_note_count = fields.Integer(
        'Số phiếu ghi có',
        compute='_compute_counts',
        store=False,
    )
    total_gross_amount = fields.Monetary(
        'Tổng học phí gốc',
        compute='_compute_totals',
        currency_field='currency_id',
        store=True,
    )
    total_discount_amount = fields.Monetary(
        'Tổng miễn giảm',
        compute='_compute_totals',
        currency_field='currency_id',
        store=True,
    )
    total_net_amount = fields.Monetary(
        'Tổng công nợ ròng',
        compute='_compute_totals',
        currency_field='currency_id',
        store=True,
    )
    generated_at = fields.Datetime(
        'Thời điểm sinh công nợ',
        default=False,
        readonly=True,
        copy=False,
    )
    generated_by_id = fields.Many2one(
        'res.users',
        string='Người sinh công nợ',
        default=False,
        readonly=True,
        copy=False,
        ondelete='restrict',
    )
    note = fields.Text('Ghi chú', default=False)

    _code_lower_uniq = models.UniqueIndex(
        '(LOWER(code))',
        'Mã đợt tính học phí đã tồn tại.',
    )
    _due_date_valid = models.Constraint(
        'CHECK (due_date >= invoice_date)',
        'Hạn thanh toán phải lớn hơn hoặc bằng ngày lập hóa đơn.',
    )

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f'[{rec.code}] {rec.name}'

    @api.depends(
        'charge_ids',
        'invoice_ids',
        'invoice_ids.move_type',
        'invoice_ids.state',
    )
    def _compute_counts(self):
        for batch in self:
            batch.charge_count = len(batch.charge_ids)
            batch.invoice_count = len(batch.invoice_ids.filtered(
                lambda m: m.move_type == 'out_invoice' and m.state != 'cancel'
            ))
            batch.credit_note_count = len(batch.invoice_ids.filtered(
                lambda m: m.move_type == 'out_refund' and m.state != 'cancel'
            ))

    @api.depends(
        'charge_ids',
        'charge_ids.charge_type',
        'charge_ids.state',
        'charge_ids.gross_amount',
        'charge_ids.discount_amount',
        'charge_ids.signed_net_amount',
        'currency_id',
    )
    def _compute_totals(self):
        for batch in self:
            charges = batch.charge_ids
            active_tuition = charges.filtered(
                lambda c: c.charge_type == 'tuition' and c.state != 'cancelled'
            )
            dp = batch.currency_id.decimal_places if batch.currency_id else 0
            gross_dec = sum((Decimal(str(c.gross_amount)) for c in active_tuition), Decimal('0'))
            disc_dec = sum((Decimal(str(c.discount_amount)) for c in active_tuition), Decimal('0'))
            net_dec = sum((Decimal(str(c.signed_net_amount)) for c in charges), Decimal('0'))

            batch.total_gross_amount = float(quantize_money(gross_dec, dp))
            batch.total_discount_amount = float(quantize_money(disc_dec, dp))
            batch.total_net_amount = float(quantize_money(net_dec, dp))

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in BATCH_PROTECTED_FIELDS:
            if self.env.context.get('_finance_batch_workflow') is not BATCH_WORKFLOW and not self.env.su:
                return False
        return super()._has_field_access(field, operation)

    @api.constrains('code')
    def _check_code_format(self):
        for rec in self:
            code = (rec.code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_(
                    'Mã đợt tính học phí chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'
                ))

    @api.constrains('semester_id')
    def _check_semester_state(self):
        for rec in self:
            if rec.semester_id.state not in ('open', 'closed'):
                raise ValidationError(_('Chỉ có thể lập đợt tính học phí cho học kỳ đang mở hoặc đã đóng.'))

    @api.constrains('journal_id', 'company_id')
    def _check_journal_company(self):
        for rec in self:
            if rec.journal_id.type != 'sale':
                raise ValidationError(_('Sổ nhật ký của đợt tính học phí phải là loại Bán hàng (sale).'))
            if rec.journal_id.company_id != rec.company_id:
                raise ValidationError(_('Sổ nhật ký phải thuộc cùng công ty với đợt tính học phí.'))

    @api.constrains('income_account_id', 'company_id')
    def _check_income_account(self):
        for rec in self:
            if rec.income_account_id:
                if rec.income_account_id.account_type not in ('income', 'income_other'):
                    raise ValidationError(_('Tài khoản doanh thu phải thuộc nhóm Doanh thu (income).'))
                if rec.company_id not in rec.income_account_id.company_ids:
                    raise ValidationError(_('Tài khoản doanh thu phải thuộc công ty của đợt tính học phí.'))

    @api.constrains('invoice_date', 'due_date')
    def _check_dates(self):
        for rec in self:
            if rec.due_date < rec.invoice_date:
                raise ValidationError(_('Hạn thanh toán phải lớn hơn hoặc bằng ngày lập hóa đơn.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        is_workflow = self.env.context.get('_finance_batch_workflow') is BATCH_WORKFLOW
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            if not is_workflow:
                if item.get('state', 'draft') != 'draft':
                    raise UserError(_('Đợt tính học phí mới phải ở trạng thái Nháp.'))
                item['state'] = 'draft'
                item.pop('generated_at', None)
                item.pop('generated_by_id', None)
            prepared.append(item)
        records = super(
            TbuTuitionBillingBatch,
            self.with_context(_finance_batch_workflow=BATCH_WORKFLOW),
        ).create(prepared)
        return records.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_finance_batch_workflow') is BATCH_WORKFLOW
        if not is_workflow:
            if vals.keys() & BATCH_PROTECTED_FIELDS:
                raise UserError(_('Không thể sửa trực tiếp trạng thái hoặc nhật ký sinh công nợ của đợt.'))
            for rec in self:
                if rec.state == 'done' and (vals.keys() & BATCH_DONE_LOCKED_FIELDS):
                    raise UserError(_('Đợt tính học phí đã chốt, không thể chỉnh sửa thông số đợt.'))
                if rec.state != 'draft' and (vals.keys() & BATCH_NON_DRAFT_LOCKED_FIELDS):
                    raise UserError(_('Không thể đổi học kỳ, công ty hoặc sổ nhật ký sau khi đợt đã sinh công nợ.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unused_draft(self):
        for rec in self:
            if rec.state != 'draft' or rec.charge_ids or rec.invoice_ids:
                raise UserError(_('Chỉ có thể xóa đợt tính học phí ở trạng thái Nháp và chưa phát sinh chứng từ.'))

    def _check_accountant_access(self, operation='write'):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(FINANCE_ACCOUNTANT):
            raise AccessError(_('Chỉ Kế toán mới được phép chạy hoặc chốt đợt tính học phí.'))

    def _check_receivable_account_configured(self, enrollments):
        company = self.company_id
        has_company_receivable = bool(
            company.partner_id.property_account_receivable_id
            or self.env['account.account'].search_count([
                ('account_type', '=', 'asset_receivable'),
                ('active', '=', True),
                ('company_ids', 'in', [company.id]),
            ], limit=1)
        )
        if has_company_receivable:
            return
        if not enrollments or any(not enr.student_id.partner_id.property_account_receivable_id for enr in enrollments):
            raise ValidationError(_(
                'Chưa cấu hình tài khoản Công nợ phải thu (asset_receivable) cho công ty %s.',
                company.name,
            ))

    @staticmethod
    def _format_tuition_line_name(charge):
        dp = charge.currency_id.decimal_places if charge.currency_id else 0
        base = (
            f'[{charge.course_code or ""} / {charge.section_code or ""}] '
            f'{charge.course_name or ""} — '
            f'{charge.credits_snapshot:.2f} TC x {charge.unit_price:,.{dp}f} x {charge.multiplier:.2f}'
        )
        if charge.discount_amount:
            base += f' (Miễn giảm: {charge.discount_amount:,.{dp}f})'
        return f'{base} [{charge.charge_key}]'

    @staticmethod
    def _format_drop_line_name(drop_charge):
        dp = drop_charge.currency_id.decimal_places if drop_charge.currency_id else 0
        return (
            f'Hoàn/Điều chỉnh rút học phần [{drop_charge.course_code or ""} / {drop_charge.section_code or ""}] '
            f'{drop_charge.course_name or ""} — {drop_charge.net_amount:,.{dp}f} [{drop_charge.charge_key}]'
        )

    def _resolve_journal_and_income_account(self, charge):
        journal = charge.fee_schedule_id.journal_id or self.journal_id
        if journal.type != 'sale' or journal.company_id != self.company_id:
            raise ValidationError(_(
                'Sổ nhật ký áp dụng cho biểu giá "%s" phải là sổ Bán hàng thuộc công ty %s.',
                charge.fee_schedule_id.code,
                self.company_id.name,
            ))
        income_account = (
            charge.fee_schedule_id.income_account_id
            or self.income_account_id
            or journal.default_account_id
        )
        if not income_account:
            raise ValidationError(_(
                'Chưa cấu hình tài khoản doanh thu học phí trên Biểu giá, Đợt tính học phí hoặc Sổ nhật ký.'
            ))
        return journal, income_account

    def action_generate_charges_and_invoices(self):
        self.ensure_one()
        self._check_accountant_access('write')
        if self.state == 'done':
            raise UserError(_('Đợt tính học phí đã chốt, không thể sinh hoặc đồng bộ lại công nợ.'))

        semester = self.semester_id
        company = self.company_id
        if semester.state not in ('open', 'closed'):
            raise ValidationError(_('Chỉ có thể tính học phí cho học kỳ đang mở hoặc đã đóng.'))

        Enrollment = self.env['tbu.enrollment']
        Charge = self.env['tbu.tuition.charge']
        FeeSchedule = self.env['tbu.tuition.fee.schedule']
        Exemption = self.env['tbu.tuition.exemption']
        AccountMove = self.env['account.move']

        enrollments = Enrollment.search([
            ('semester_id', '=', semester.id),
            ('state', 'in', ('enrolled', 'dropped')),
        ], order='student_id asc, id asc')

        self._check_receivable_account_configured(enrollments)

        enrolled_list = enrollments.filtered(lambda e: e.state == 'enrolled')
        dropped_list = enrollments.filtered(lambda e: e.state == 'dropped')

        check_date = semester.start_date or self.invoice_date or fields.Date.context_today(self)

        # Bước A: Sinh tbu.tuition.charge cho các lượt đăng ký đang enrolled (idempotent theo charge_key)
        for enr in enrolled_list:
            student = enr.student_id
            if not student.partner_id:
                raise ValidationError(_(
                    'Sinh viên %s chưa có đối tác liên kết (partner_id).',
                    student.student_code or student.name,
                ))
            reg_key = f'TUIT-S{semester.id}-ST{student.id}-E{enr.id}-REG'
            if Charge.search_count([('charge_key', '=', reg_key)], limit=1):
                continue

            schedule = FeeSchedule.resolve_fee_schedule(student, semester, target_date=check_date)
            multiplier = schedule.get_multiplier_for_enrollment_type(enr.enrollment_type)
            currency = schedule.currency_id
            dp = currency.decimal_places

            gross_vals = compute_tuition_amounts(
                enr.credits_snapshot,
                schedule.unit_price_per_credit,
                multiplier,
                dp,
            )
            exemption, amounts = Exemption.resolve_exemption_and_discount(
                student,
                semester,
                company,
                currency,
                gross_vals['gross_amount'],
                check_date=check_date,
            )

            Charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).create({
                'charge_key': reg_key,
                'charge_type': 'tuition',
                'company_id': company.id,
                'currency_id': currency.id,
                'student_id': student.id,
                'semester_id': semester.id,
                'enrollment_id': enr.id,
                'fee_schedule_id': schedule.id,
                'exemption_id': exemption.id if exemption else False,
                'billing_batch_id': self.id,
                'origin_charge_id': False,
                'enrollment_type_snapshot': enr.enrollment_type,
                'credits_snapshot': enr.credits_snapshot,
                'unit_price': schedule.unit_price_per_credit,
                'multiplier': multiplier,
                'gross_amount': amounts['gross_amount'],
                'discount_amount': amounts['discount_amount'],
                'net_amount': amounts['net_amount'],
                'state': 'draft',
            })

        # Bước B: Gom & sinh/cập nhật hóa đơn nháp out_invoice cho các tuition charge ở trạng thái draft
        draft_charges = Charge.search([
            ('semester_id', '=', semester.id),
            ('company_id', '=', company.id),
            ('charge_type', '=', 'tuition'),
            ('state', '=', 'draft'),
            ('invoice_id', '=', False),
        ], order='student_id asc, id asc')

        grouped = defaultdict(list)
        for charge in draft_charges:
            if charge.enrollment_id.state == 'dropped':
                continue
            student = charge.student_id
            if not student.partner_id:
                raise ValidationError(_(
                    'Sinh viên %s chưa có đối tác liên kết (partner_id).',
                    student.student_code or student.name,
                ))
            journal, income_account = self._resolve_journal_and_income_account(charge)
            group_key = (student.id, semester.id, charge.currency_id.id, journal.id)
            grouped[group_key].append((charge, journal, income_account))

        for (student_id, _sem_id, currency_id, journal_id), items in grouped.items():
            first_charge, journal, _acc = items[0]
            student = first_charge.student_id
            move = AccountMove.search([
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'draft'),
                ('company_id', '=', company.id),
                ('partner_id', '=', student.partner_id.id),
                ('tbu_student_id', '=', student_id),
                ('tbu_semester_id', '=', semester.id),
                ('journal_id', '=', journal_id),
                ('currency_id', '=', currency_id),
            ], order='id asc', limit=1)
            if not move:
                move = AccountMove.create({
                    'move_type': 'out_invoice',
                    'company_id': company.id,
                    'partner_id': student.partner_id.id,
                    'journal_id': journal.id,
                    'currency_id': currency_id,
                    'invoice_date': self.invoice_date,
                    'invoice_date_due': self.due_date,
                    'tbu_student_id': student.id,
                    'tbu_semester_id': semester.id,
                    'tbu_billing_batch_id': self.id,
                    'invoice_origin': self.code,
                })

            for charge, _journal, income_account in items:
                before_ids = set(move.invoice_line_ids.ids)
                move.write({
                    'invoice_line_ids': [Command.create({
                        'name': self._format_tuition_line_name(charge),
                        'quantity': 1.0,
                        'price_unit': charge.net_amount,
                        'account_id': income_account.id,
                        'tax_ids': [Command.clear()],
                    })],
                })
                new_line = move.invoice_line_ids.filtered(lambda l: l.id not in before_ids)[:1]
                charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).write({
                    'invoice_id': move.id,
                    'invoice_line_id': new_line.id if new_line else False,
                    'state': 'invoiced',
                })

        # Bước C: Xử lý rút / đổi lớp cho các đăng ký đã dropped
        for enr in dropped_list:
            reg_key = f'TUIT-S{semester.id}-ST{enr.student_id.id}-E{enr.id}-REG'
            reg_charge = Charge.search([('charge_key', '=', reg_key)], limit=1)
            if not reg_charge or reg_charge.state in ('cancelled', 'adjusted'):
                continue

            if reg_charge.state == 'draft':
                reg_charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).write({
                    'state': 'cancelled',
                })
                continue

            inv = reg_charge.invoice_id
            if not inv or inv.state == 'cancel':
                reg_charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).write({
                    'state': 'cancelled',
                })
                continue

            if inv.state == 'draft':
                line = reg_charge.invoice_line_id
                reg_charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).write({
                    'invoice_line_id': False,
                    'invoice_id': False,
                    'state': 'cancelled',
                })
                if line and line.exists():
                    inv.write({'invoice_line_ids': [Command.unlink(line.id)]})
                if not inv.invoice_line_ids:
                    inv.button_cancel()
                continue

            if inv.state == 'posted':
                drop_key = f'TUIT-S{semester.id}-ST{enr.student_id.id}-E{enr.id}-DROP'
                drop_charge = Charge.search([('charge_key', '=', drop_key)], limit=1)
                if not drop_charge:
                    drop_charge = Charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).create({
                        'charge_key': drop_key,
                        'charge_type': 'drop_adjustment',
                        'company_id': reg_charge.company_id.id,
                        'currency_id': reg_charge.currency_id.id,
                        'student_id': reg_charge.student_id.id,
                        'semester_id': reg_charge.semester_id.id,
                        'enrollment_id': reg_charge.enrollment_id.id,
                        'fee_schedule_id': reg_charge.fee_schedule_id.id,
                        'exemption_id': reg_charge.exemption_id.id if reg_charge.exemption_id else False,
                        'billing_batch_id': self.id,
                        'origin_charge_id': reg_charge.id,
                        'enrollment_type_snapshot': reg_charge.enrollment_type_snapshot,
                        'credits_snapshot': reg_charge.credits_snapshot,
                        'unit_price': reg_charge.unit_price,
                        'multiplier': reg_charge.multiplier,
                        'gross_amount': reg_charge.gross_amount,
                        'discount_amount': reg_charge.discount_amount,
                        'net_amount': reg_charge.net_amount,
                        'state': 'draft',
                    })

                if not drop_charge.invoice_id:
                    origin_income_account = (
                        reg_charge.invoice_line_id.account_id
                        or reg_charge.fee_schedule_id.income_account_id
                        or self.income_account_id
                        or inv.journal_id.default_account_id
                    )
                    if not origin_income_account:
                        raise ValidationError(_(
                            'Chưa xác định được tài khoản doanh thu để lập phiếu ghi có điều chỉnh.'
                        ))
                    student = reg_charge.student_id
                    refund_move = AccountMove.search([
                        ('move_type', '=', 'out_refund'),
                        ('state', '=', 'draft'),
                        ('company_id', '=', company.id),
                        ('partner_id', '=', student.partner_id.id),
                        ('tbu_student_id', '=', student.id),
                        ('tbu_semester_id', '=', semester.id),
                        ('journal_id', '=', inv.journal_id.id),
                        ('currency_id', '=', inv.currency_id.id),
                        ('reversed_entry_id', '=', inv.id),
                    ], order='id asc', limit=1)
                    if not refund_move:
                        refund_move = AccountMove.create({
                            'move_type': 'out_refund',
                            'company_id': company.id,
                            'partner_id': student.partner_id.id,
                            'journal_id': inv.journal_id.id,
                            'currency_id': inv.currency_id.id,
                            'reversed_entry_id': inv.id,
                            'invoice_date': self.invoice_date,
                            'invoice_date_due': self.due_date,
                            'tbu_student_id': student.id,
                            'tbu_semester_id': semester.id,
                            'tbu_billing_batch_id': self.id,
                            'ref': f'Điều chỉnh rút học phần - {inv.name}',
                            'invoice_origin': inv.name,
                        })

                    before_ids = set(refund_move.invoice_line_ids.ids)
                    refund_move.write({
                        'invoice_line_ids': [Command.create({
                            'name': self._format_drop_line_name(drop_charge),
                            'quantity': 1.0,
                            'price_unit': drop_charge.net_amount,
                            'account_id': origin_income_account.id,
                            'tax_ids': [Command.clear()],
                        })],
                    })
                    refund_line = refund_move.invoice_line_ids.filtered(lambda l: l.id not in before_ids)[:1]
                    drop_charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).write({
                        'invoice_id': refund_move.id,
                        'invoice_line_id': refund_line.id if refund_line else False,
                        'state': 'invoiced',
                    })

                reg_charge.with_context(_finance_charge_workflow=CHARGE_WORKFLOW).write({
                    'state': 'adjusted',
                })

        self.with_context(_finance_batch_workflow=BATCH_WORKFLOW).write({
            'state': 'generated',
            'generated_at': fields.Datetime.now(),
            'generated_by_id': self.env.user.id,
        })
        return True

    def action_done(self):
        self._check_accountant_access('write')
        if any(rec.state != 'generated' for rec in self):
            raise UserError(_('Chỉ có thể chốt đợt tính học phí ở trạng thái Đã sinh công nợ & hóa đơn.'))
        self.with_context(_finance_batch_workflow=BATCH_WORKFLOW).write({'state': 'done'})
        return True

    def action_view_charges(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Công nợ học phí'),
            'res_model': 'tbu.tuition.charge',
            'view_mode': 'list,form',
            'domain': [('billing_batch_id', '=', self.id)],
            'context': {'create': False},
        }

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Hóa đơn học phí'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('tbu_billing_batch_id', '=', self.id), ('move_type', '=', 'out_invoice')],
            'context': {'default_move_type': 'out_invoice', 'create': False},
        }

    def action_view_credit_notes(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Phiếu ghi có điều chỉnh'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('tbu_billing_batch_id', '=', self.id), ('move_type', '=', 'out_refund')],
            'context': {'default_move_type': 'out_refund', 'create': False},
        }
