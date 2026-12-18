import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


CODE_PATTERN = re.compile(r'^[A-Za-z0-9_.-]+$')
FINANCE_ACCOUNTANT = 'tbu_base.group_tbu_accountant'
FINANCE_ADMIN = 'tbu_base.group_tbu_accountant,tbu_base.group_tbu_sys_admin'
FINANCE_STUDENT = 'tbu_base.group_tbu_accountant,tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_student'

SCHEDULE_WORKFLOW = object()
SCHEDULE_STATES = [
    ('draft', 'Nháp'),
    ('active', 'Đang hiệu lực'),
    ('archived', 'Đã lưu trữ'),
]
DEGREE_LEVELS = [
    ('bachelor', 'Đại học'),
    ('engineer', 'Kỹ sư'),
    ('master', 'Thạc sĩ'),
    ('doctor', 'Tiến sĩ'),
    ('college', 'Cao đẳng'),
]
TRAINING_TYPES = [
    ('regular', 'Chính quy'),
    ('in_service', 'Vừa làm vừa học'),
    ('bridging', 'Liên thông'),
    ('second_degree', 'Văn bằng 2'),
]
SCHEDULE_IMMUTABLE_FIELDS = frozenset({
    'code',
    'company_id',
    'currency_id',
    'unit_price_per_credit',
    'retake_multiplier',
    'improvement_multiplier',
    'effective_from_date',
    'semester_id',
    'cohort_ids',
    'major_ids',
    'degree_level',
    'training_type',
})


class TbuTuitionFeeSchedule(models.Model):
    _name = 'tbu.tuition.fee.schedule'
    _description = 'Biểu giá tín chỉ phiên bản hóa'
    _rec_name = 'name'
    _rec_names_search = ['code', 'name']
    _order = 'effective_from_date desc, code asc, id desc'

    code = fields.Char('Mã biểu giá', required=True, index=True, trim=True)
    name = fields.Char('Tên biểu giá', required=True, index=True, trim=True)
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
    effective_from_date = fields.Date('Hiệu lực từ ngày', required=True, index=True)
    effective_to_date = fields.Date('Hiệu lực đến ngày', default=False, index=True)
    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ áp dụng',
        default=False,
        ondelete='restrict',
        index=True,
    )
    cohort_ids = fields.Many2many(
        'tbu.cohort',
        relation='tbu_fee_schedule_cohort_rel',
        column1='schedule_id',
        column2='cohort_id',
        string='Khóa tuyển sinh',
    )
    major_ids = fields.Many2many(
        'tbu.major',
        relation='tbu_fee_schedule_major_rel',
        column1='schedule_id',
        column2='major_id',
        string='Ngành đào tạo',
    )
    degree_level = fields.Selection(
        DEGREE_LEVELS,
        string='Trình độ đào tạo',
        default=False,
        index=True,
    )
    training_type = fields.Selection(
        TRAINING_TYPES,
        string='Hình thức đào tạo',
        default=False,
        index=True,
    )
    unit_price_per_credit = fields.Monetary(
        'Đơn giá / tín chỉ',
        required=True,
        currency_field='currency_id',
    )
    retake_multiplier = fields.Float(
        'Hệ số học lại',
        required=True,
        default=1.0,
        digits=(6, 4),
    )
    improvement_multiplier = fields.Float(
        'Hệ số học cải thiện',
        required=True,
        default=1.0,
        digits=(6, 4),
    )
    journal_id = fields.Many2one(
        'account.journal',
        string='Sổ nhật ký doanh thu',
        default=False,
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
    state = fields.Selection(
        SCHEDULE_STATES,
        string='Trạng thái',
        required=True,
        default='draft',
        readonly=True,
        copy=False,
        index=True,
    )
    active = fields.Boolean('Đang sử dụng', default=True, index=True)
    note = fields.Text('Ghi chú / Căn cứ ban hành', default=False)
    charge_count = fields.Integer(
        'Số công nợ áp dụng',
        compute='_compute_charge_count',
        store=False,
    )

    _code_lower_uniq = models.UniqueIndex(
        '(LOWER(code))',
        'Mã biểu giá học phí đã tồn tại.',
    )
    _unit_price_positive = models.Constraint(
        'CHECK (unit_price_per_credit > 0)',
        'Đơn giá tín chỉ phải lớn hơn 0.',
    )
    _multipliers_positive = models.Constraint(
        'CHECK (retake_multiplier > 0 AND improvement_multiplier > 0)',
        'Hệ số học lại và học cải thiện phải lớn hơn 0.',
    )
    _effective_dates_valid = models.Constraint(
        'CHECK (effective_to_date IS NULL OR effective_to_date >= effective_from_date)',
        'Ngày kết thúc hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.',
    )
    _lookup_state_dates_idx = models.Index(
        '(company_id, state, active, effective_from_date, effective_to_date)',
    )

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f'[{rec.code}] {rec.name}'

    def _compute_charge_count(self):
        Charge = self.env['tbu.tuition.charge']
        counts = {
            schedule.id: count
            for schedule, count in Charge._read_group(
                [('fee_schedule_id', 'in', self.ids)],
                groupby=['fee_schedule_id'],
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
                if rec.journal_id and rec.journal_id.company_id != rec.company_id:
                    rec.journal_id = False
                if rec.income_account_id and rec.company_id not in rec.income_account_id.company_ids:
                    rec.income_account_id = False

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name == 'state':
            if self.env.context.get('_finance_schedule_workflow') is not SCHEDULE_WORKFLOW and not self.env.su:
                return False
        return super()._has_field_access(field, operation)

    @api.constrains('code')
    def _check_code_format(self):
        for rec in self:
            code = (rec.code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_(
                    'Mã biểu giá chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'
                ))

    @api.constrains('unit_price_per_credit', 'retake_multiplier', 'improvement_multiplier')
    def _check_positive_rates(self):
        for rec in self:
            if rec.unit_price_per_credit <= 0:
                raise ValidationError(_('Đơn giá tín chỉ phải lớn hơn 0.'))
            if rec.retake_multiplier <= 0 or rec.improvement_multiplier <= 0:
                raise ValidationError(_('Hệ số học lại và học cải thiện phải lớn hơn 0.'))

    @api.constrains('effective_from_date', 'effective_to_date')
    def _check_effective_dates(self):
        for rec in self:
            if rec.effective_to_date and rec.effective_to_date < rec.effective_from_date:
                raise ValidationError(_(
                    'Ngày kết thúc hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.'
                ))

    @api.constrains('journal_id', 'company_id')
    def _check_journal_company(self):
        for rec in self:
            if rec.journal_id:
                if rec.journal_id.type != 'sale':
                    raise ValidationError(_('Sổ nhật ký trên biểu giá phải là loại Bán hàng (sale).'))
                if rec.journal_id.company_id != rec.company_id:
                    raise ValidationError(_('Sổ nhật ký phải thuộc cùng công ty với biểu giá.'))

    @api.constrains('income_account_id', 'company_id')
    def _check_income_account(self):
        for rec in self:
            if rec.income_account_id:
                if rec.income_account_id.account_type not in ('income', 'income_other'):
                    raise ValidationError(_('Tài khoản doanh thu phải thuộc nhóm Doanh thu (income).'))
                if rec.company_id not in rec.income_account_id.company_ids:
                    raise ValidationError(_('Tài khoản doanh thu phải thuộc công ty của biểu giá.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        is_workflow = self.env.context.get('_finance_schedule_workflow') is SCHEDULE_WORKFLOW
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            if not is_workflow:
                if item.get('state', 'draft') != 'draft':
                    raise UserError(_('Biểu giá học phí mới phải ở trạng thái Nháp.'))
                item['state'] = 'draft'
            if not item.get('company_id'):
                item['company_id'] = self.env.company.id
            if not item.get('currency_id'):
                company = self.env['res.company'].browse(item['company_id'])
                item['currency_id'] = company.currency_id.id
            prepared.append(item)
        records = super(
            TbuTuitionFeeSchedule,
            self.with_context(_finance_schedule_workflow=SCHEDULE_WORKFLOW),
        ).create(prepared)
        return records.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_finance_schedule_workflow') is SCHEDULE_WORKFLOW
        if not is_workflow:
            if 'state' in vals:
                raise UserError(_('Hãy dùng nút Kích hoạt hoặc Lưu trữ để chuyển trạng thái biểu giá.'))
            if vals.keys() & SCHEDULE_IMMUTABLE_FIELDS:
                for rec in self:
                    if rec.state != 'draft':
                        raise UserError(_(
                            'Không thể chỉnh sửa đơn giá, hệ số hoặc phạm vi áp dụng của biểu giá "%s" '
                            'khi đã kích hoạt/lưu trữ. Hãy tạo phiên bản biểu giá mới.',
                            rec.code,
                        ))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unused_draft(self):
        Charge = self.env['tbu.tuition.charge']
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Chỉ có thể xóa biểu giá học phí ở trạng thái Nháp.'))
            if Charge.search_count([('fee_schedule_id', '=', rec.id)], limit=1):
                raise UserError(_('Không thể xóa biểu giá đã có công nợ học phí tham chiếu.'))

    def _check_accountant_access(self, operation='write'):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(FINANCE_ACCOUNTANT):
            raise AccessError(_('Chỉ Kế toán mới được phép quản lý vòng đời biểu giá học phí.'))

    def action_activate(self):
        self._check_accountant_access('write')
        if any(rec.state != 'draft' for rec in self):
            raise UserError(_('Chỉ có thể kích hoạt biểu giá đang ở trạng thái Nháp.'))
        self.with_context(_finance_schedule_workflow=SCHEDULE_WORKFLOW).write({'state': 'active'})
        return True

    def action_archive_schedule(self):
        self._check_accountant_access('write')
        if any(rec.state != 'active' for rec in self):
            raise UserError(_('Chỉ có thể lưu trữ biểu giá đang ở trạng thái Đang hiệu lực.'))
        self.with_context(_finance_schedule_workflow=SCHEDULE_WORKFLOW).write({'state': 'archived'})
        return True

    def action_view_charges(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Công nợ áp dụng biểu giá'),
            'res_model': 'tbu.tuition.charge',
            'view_mode': 'list,form',
            'domain': [('fee_schedule_id', '=', self.id)],
            'context': {'create': False},
        }

    def get_multiplier_for_enrollment_type(self, enrollment_type):
        self.ensure_one()
        if enrollment_type == 'retake':
            return self.retake_multiplier
        if enrollment_type == 'improvement':
            return self.improvement_multiplier
        return 1.0

    @api.model
    def resolve_fee_schedule(self, student, semester, target_date=None):
        """Tìm biểu giá đang hiệu lực có điểm đặc thù cao nhất cho sinh viên và học kỳ."""
        if not student or not semester:
            raise ValidationError(_('Thiếu thông tin sinh viên hoặc học kỳ để xác định biểu giá học phí.'))

        check_date = target_date or semester.start_date or fields.Date.context_today(self)
        candidates = self.search([
            ('state', '=', 'active'),
            ('active', '=', True),
            ('company_id', '=', self.env.company.id),
            ('effective_from_date', '<=', check_date),
            '|', ('effective_to_date', '=', False), ('effective_to_date', '>=', check_date),
        ])

        student_cohort = student.cohort_id
        student_major = student.major_id
        student_degree = student_major.degree_level if student_major else False
        student_training = student_major.training_type if student_major else False

        matched = []
        for schedule in candidates:
            if schedule.semester_id and schedule.semester_id != semester:
                continue
            if schedule.cohort_ids and (not student_cohort or student_cohort not in schedule.cohort_ids):
                continue
            if schedule.major_ids and (not student_major or student_major not in schedule.major_ids):
                continue
            if schedule.degree_level and student_degree != schedule.degree_level:
                continue
            if schedule.training_type and student_training != schedule.training_type:
                continue

            score = (
                (16 if schedule.major_ids else 0)
                + (8 if schedule.cohort_ids else 0)
                + (4 if schedule.training_type else 0)
                + (2 if schedule.degree_level else 0)
                + (1 if schedule.semester_id else 0)
            )
            matched.append(((score, schedule.effective_from_date, schedule.id), schedule))

        if not matched:
            raise ValidationError(_(
                'Không tìm thấy biểu giá học phí đang hiệu lực phù hợp cho sinh viên %(student)s '
                'trong học kỳ %(semester)s.',
                student=student.student_code or student.name,
                semester=semester.code or semester.name,
            ))

        matched.sort(key=lambda item: item[0], reverse=True)
        return matched[0][1]
