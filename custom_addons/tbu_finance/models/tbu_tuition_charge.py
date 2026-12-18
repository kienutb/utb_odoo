from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .tbu_tuition_fee_schedule import FINANCE_ADMIN, FINANCE_STUDENT


CHARGE_WORKFLOW = object()
CHARGE_TYPES = [
    ('tuition', 'Học phí đăng ký'),
    ('drop_adjustment', 'Điều chỉnh rút/đổi lớp'),
]
CHARGE_STATES = [
    ('draft', 'Nháp'),
    ('invoiced', 'Đã lập hóa đơn'),
    ('adjusted', 'Đã điều chỉnh'),
    ('cancelled', 'Đã hủy'),
]
ENROLLMENT_TYPE_SNAPSHOTS = [
    ('normal', 'Đăng ký lần đầu'),
    ('retake', 'Học lại'),
    ('improvement', 'Học cải thiện'),
    ('override', 'Đặc cách / Phòng Đào tạo'),
]
SAFE_LABEL_FIELDS = frozenset({
    'student_code',
    'student_name',
    'semester_code',
    'semester_name',
    'course_code',
    'course_name',
    'section_code',
    'fee_schedule_code',
    'exemption_code',
    'invoice_number',
})
CHARGE_PROTECTED_FIELDS = SAFE_LABEL_FIELDS | frozenset({
    'charge_key',
    'charge_type',
    'company_id',
    'currency_id',
    'student_id',
    'semester_id',
    'enrollment_id',
    'fee_schedule_id',
    'exemption_id',
    'billing_batch_id',
    'origin_charge_id',
    'enrollment_type_snapshot',
    'credits_snapshot',
    'unit_price',
    'multiplier',
    'gross_amount',
    'discount_amount',
    'net_amount',
    'signed_net_amount',
    'invoice_id',
    'invoice_line_id',
    'invoice_state',
    'payment_state',
    'state',
})


class TbuTuitionCharge(models.Model):
    _name = 'tbu.tuition.charge'
    _description = 'Công nợ học phí theo đăng ký / điều chỉnh'
    _rec_name = 'charge_key'
    _rec_names_search = [
        'charge_key',
        'student_code',
        'student_name',
        'course_code',
        'course_name',
        'semester_code',
        'invoice_number',
    ]
    _order = 'semester_code desc, student_code asc, id asc'

    charge_key = fields.Char(
        'Khóa công nợ',
        required=True,
        readonly=True,
        copy=False,
        trim=True,
    )
    charge_type = fields.Selection(
        CHARGE_TYPES,
        string='Loại công nợ',
        required=True,
        default='tuition',
        readonly=True,
        copy=False,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        required=True,
        default=lambda self: self.env.company,
        readonly=True,
        ondelete='restrict',
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Tiền tệ',
        required=True,
        readonly=True,
        ondelete='restrict',
    )
    student_id = fields.Many2one(
        'tbu.student',
        string='Sinh viên',
        required=True,
        readonly=True,
        ondelete='restrict',
        index=True,
        groups=FINANCE_STUDENT,
    )
    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ',
        required=True,
        readonly=True,
        ondelete='restrict',
        index=True,
        groups=FINANCE_ADMIN,
    )
    enrollment_id = fields.Many2one(
        'tbu.enrollment',
        string='Đăng ký học phần',
        required=True,
        readonly=True,
        ondelete='restrict',
        index=True,
        groups=FINANCE_STUDENT,
    )
    fee_schedule_id = fields.Many2one(
        'tbu.tuition.fee.schedule',
        string='Biểu giá áp dụng',
        required=True,
        readonly=True,
        ondelete='restrict',
        index=True,
        groups=FINANCE_ADMIN,
    )
    exemption_id = fields.Many2one(
        'tbu.tuition.exemption',
        string='Miễn giảm áp dụng',
        default=False,
        readonly=True,
        ondelete='restrict',
        index=True,
        groups=FINANCE_ADMIN,
    )
    billing_batch_id = fields.Many2one(
        'tbu.tuition.billing.batch',
        string='Đợt tính học phí',
        default=False,
        readonly=True,
        ondelete='restrict',
        index=True,
        groups=FINANCE_ADMIN,
    )
    origin_charge_id = fields.Many2one(
        'tbu.tuition.charge',
        string='Công nợ gốc',
        default=False,
        readonly=True,
        ondelete='restrict',
        index=True,
        groups=FINANCE_STUDENT,
    )
    enrollment_type_snapshot = fields.Selection(
        ENROLLMENT_TYPE_SNAPSHOTS,
        string='Loại đăng ký',
        required=True,
        readonly=True,
    )
    credits_snapshot = fields.Float(
        'Số tín chỉ',
        required=True,
        digits=(5, 2),
        readonly=True,
    )
    unit_price = fields.Monetary(
        'Đơn giá tín chỉ',
        required=True,
        currency_field='currency_id',
        readonly=True,
    )
    multiplier = fields.Float(
        'Hệ số',
        required=True,
        default=1.0,
        digits=(6, 4),
        readonly=True,
    )
    gross_amount = fields.Monetary(
        'Học phí gốc',
        required=True,
        currency_field='currency_id',
        readonly=True,
    )
    discount_amount = fields.Monetary(
        'Miễn giảm',
        required=True,
        default=0.0,
        currency_field='currency_id',
        readonly=True,
    )
    net_amount = fields.Monetary(
        'Thực thu / Thực hoàn',
        required=True,
        currency_field='currency_id',
        readonly=True,
    )
    signed_net_amount = fields.Monetary(
        'Giá trị ròng có dấu',
        compute='_compute_signed_net_amount',
        store=True,
        currency_field='currency_id',
        readonly=True,
    )
    invoice_id = fields.Many2one(
        'account.move',
        string='Hóa đơn / Phiếu ghi có',
        default=False,
        readonly=True,
        copy=False,
        ondelete='restrict',
        index=True,
        groups=FINANCE_STUDENT,
    )
    invoice_line_id = fields.Many2one(
        'account.move.line',
        string='Dòng hóa đơn',
        default=False,
        readonly=True,
        copy=False,
        ondelete='set null',
        index=True,
        groups=FINANCE_STUDENT,
    )
    invoice_state = fields.Selection(
        string='Trạng thái hóa đơn',
        related='invoice_id.state',
        store=True,
        readonly=True,
        compute_sudo=True,
        index=True,
    )
    payment_state = fields.Selection(
        string='Trạng thái thanh toán',
        related='invoice_id.payment_state',
        store=True,
        readonly=True,
        compute_sudo=True,
        index=True,
    )
    state = fields.Selection(
        CHARGE_STATES,
        string='Trạng thái',
        required=True,
        default='draft',
        readonly=True,
        copy=False,
        index=True,
    )

    # Safe Portal Labels
    student_code = fields.Char(
        'Mã sinh viên',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
        index=True,
    )
    student_name = fields.Char(
        'Họ tên sinh viên',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    semester_code = fields.Char(
        'Mã học kỳ',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
        index=True,
    )
    semester_name = fields.Char(
        'Tên học kỳ',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    course_code = fields.Char(
        'Mã học phần',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
        index=True,
    )
    course_name = fields.Char(
        'Tên học phần',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    section_code = fields.Char(
        'Mã lớp học phần',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
        index=True,
    )
    fee_schedule_code = fields.Char(
        'Mã biểu giá',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    exemption_code = fields.Char(
        'Mã miễn giảm',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    invoice_number = fields.Char(
        'Số chứng từ',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
        index=True,
    )

    _charge_key_uniq = models.UniqueIndex(
        '(charge_key)',
        'Khóa công nợ (charge_key) đã tồn tại — chống sinh trùng học phí.',
    )
    _amounts_valid = models.Constraint(
        'CHECK (credits_snapshot > 0 AND unit_price > 0 AND multiplier > 0 '
        'AND gross_amount >= 0 AND discount_amount >= 0 AND net_amount >= 0 '
        'AND discount_amount <= gross_amount)',
        'Thông số số lượng, đơn giá, miễn giảm và thành tiền không hợp lệ.',
    )
    _drop_origin_consistency = models.Constraint(
        "CHECK ((charge_type = 'drop_adjustment' AND origin_charge_id IS NOT NULL) "
        "OR (charge_type = 'tuition' AND origin_charge_id IS NULL))",
        'Bản ghi điều chỉnh rút lớp bắt buộc gắn với bản ghi công nợ gốc.',
    )
    _student_semester_state_idx = models.Index(
        '(student_id, semester_id, state, invoice_state)',
    )
    _enrollment_type_idx = models.Index(
        '(enrollment_id, charge_type)',
    )

    @api.depends('charge_type', 'state', 'net_amount')
    def _compute_signed_net_amount(self):
        for rec in self:
            if rec.state == 'cancelled':
                rec.signed_net_amount = 0.0
            elif rec.charge_type == 'drop_adjustment':
                rec.signed_net_amount = -rec.net_amount
            else:
                rec.signed_net_amount = rec.net_amount

    @api.depends(
        'student_id.student_code',
        'student_id.name',
        'semester_id.code',
        'semester_id.name',
        'enrollment_id.course_code',
        'enrollment_id.course_name',
        'enrollment_id.section_code',
        'fee_schedule_id.code',
        'exemption_id.code',
        'invoice_id.name',
        'invoice_id.state',
    )
    def _compute_safe_labels(self):
        for rec in self:
            rec.student_code = rec.student_id.student_code or False
            rec.student_name = rec.student_id.name or False
            rec.semester_code = rec.semester_id.code or False
            rec.semester_name = rec.semester_id.name or False
            rec.course_code = rec.enrollment_id.course_code or False
            rec.course_name = rec.enrollment_id.course_name or False
            rec.section_code = rec.enrollment_id.section_code or False
            rec.fee_schedule_code = rec.fee_schedule_id.code or False
            rec.exemption_code = rec.exemption_id.code or False
            inv = rec.invoice_id
            rec.invoice_number = inv.name if (inv and inv.name and inv.name != '/') else False

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in CHARGE_PROTECTED_FIELDS:
            if self.env.context.get('_finance_charge_workflow') is not CHARGE_WORKFLOW and not self.env.su:
                return False
        return super()._has_field_access(field, operation)

    @api.constrains('charge_type', 'origin_charge_id')
    def _check_origin_charge_consistency(self):
        for rec in self:
            if rec.charge_type == 'drop_adjustment' and not rec.origin_charge_id:
                raise ValidationError(_('Bản ghi điều chỉnh rút lớp bắt buộc gắn với bản ghi công nợ gốc.'))
            if rec.charge_type == 'tuition' and rec.origin_charge_id:
                raise ValidationError(_('Bản ghi công nợ học phí gốc không được gắn công nợ gốc khác.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        records = super(
            TbuTuitionCharge,
            self.with_context(_finance_charge_workflow=CHARGE_WORKFLOW),
        ).create(vals_list)
        return records.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_finance_charge_workflow') is CHARGE_WORKFLOW
        if not is_workflow and (vals.keys() & CHARGE_PROTECTED_FIELDS):
            raise UserError(_(
                'Không thể sửa trực tiếp công nợ học phí. Hãy dùng Đợt tính học phí để đồng bộ.'
            ))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unlinked_draft(self):
        for rec in self:
            if rec.state != 'draft' or rec.invoice_id:
                raise UserError(_('Chỉ có thể xóa công nợ ở trạng thái Nháp và chưa gắn hóa đơn.'))

    def action_open_invoice(self):
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(_('Bản ghi công nợ này chưa được gắn hóa đơn hoặc phiếu ghi có.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Chứng từ kế toán'),
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
            'target': 'current',
        }
