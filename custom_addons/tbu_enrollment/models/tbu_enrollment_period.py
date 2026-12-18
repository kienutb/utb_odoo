import math
import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare

from .enrollment_lock import ACADEMIC_INTERNAL, OFFICE


CODE_PATTERN = re.compile(r'^[A-Za-z0-9_.-]+$')
PERIOD_AUDIT_FIELDS = frozenset({
    'opened_by_id', 'opened_at',
    'closed_by_id', 'closed_at',
    'cancelled_by_id', 'cancelled_at',
})
PERIOD_LABEL_FIELDS = frozenset({'semester_code', 'semester_name', 'cohort_names'})
PERIOD_WORKFLOW_WRITE = object()


class TbuEnrollmentPeriod(models.Model):
    _name = 'tbu.enrollment.period'
    _description = 'Đợt đăng ký tín chỉ'
    _rec_name = 'display_name'
    _rec_names_search = ['code', 'name', 'semester_code', 'semester_name']
    _order = 'start_datetime desc, id desc'
    _log_access = True

    code = fields.Char('Mã đợt đăng ký', required=True, index=True, trim=True)
    name = fields.Char('Tên đợt đăng ký', required=True, index=True, trim=True)
    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ',
        required=True,
        index=True,
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
        domain="[('active', '=', True)]",
    )
    cohort_ids = fields.Many2many(
        'tbu.cohort',
        relation='tbu_enrollment_period_cohort_rel',
        column1='period_id',
        column2='cohort_id',
        string='Khóa áp dụng',
        groups=ACADEMIC_INTERNAL,
        domain="[('active', '=', True)]",
    )
    start_datetime = fields.Datetime('Thời điểm bắt đầu', required=True, index=True)
    end_datetime = fields.Datetime('Thời điểm kết thúc', required=True, index=True)
    allow_drop_until = fields.Datetime('Hạn rút học phần', default=False)
    min_credits = fields.Float(
        'Tín chỉ tối thiểu',
        required=True,
        digits=(5, 2),
        default=lambda self: self._default_min_credits(),
    )
    max_credits = fields.Float(
        'Tín chỉ tối đa',
        required=True,
        digits=(5, 2),
        default=lambda self: self._default_max_credits(),
    )
    enforce_prerequisites = fields.Boolean(
        'Kiểm tra tiên quyết / học trước / song hành',
        required=True,
        default=True,
    )
    allow_retake = fields.Boolean(
        'Cho phép học lại / cải thiện',
        required=True,
        default=True,
    )
    allow_cross_curriculum = fields.Boolean(
        'Cho phép đăng ký ngoài CTĐT',
        required=True,
        default=False,
    )
    state = fields.Selection(
        [
            ('draft', 'Nháp'),
            ('open', 'Đang mở'),
            ('closed', 'Đã đóng'),
            ('cancelled', 'Đã hủy'),
        ],
        string='Trạng thái',
        required=True,
        index=True,
        default='draft',
        readonly=True,
        copy=False,
    )
    active = fields.Boolean('Hoạt động', default=True, index=True)
    note = fields.Text('Ghi chú nội bộ', default=False, groups=ACADEMIC_INTERNAL)

    semester_code = fields.Char(
        'Mã học kỳ',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        index=True,
        readonly=True,
    )
    semester_name = fields.Char(
        'Tên học kỳ',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    cohort_names = fields.Char(
        'Khóa áp dụng',
        compute='_compute_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )
    enrollment_count = fields.Integer(
        'Số lượt đăng ký',
        compute='_compute_enrollment_count',
        store=False,
        groups=ACADEMIC_INTERNAL,
    )

    opened_by_id = fields.Many2one(
        'res.users',
        string='Người mở đợt',
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
        default=False,
    )
    opened_at = fields.Datetime(
        'Thời điểm mở đợt',
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
        default=False,
    )
    closed_by_id = fields.Many2one(
        'res.users',
        string='Người đóng đợt',
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
        default=False,
    )
    closed_at = fields.Datetime(
        'Thời điểm đóng đợt',
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
        default=False,
    )
    cancelled_by_id = fields.Many2one(
        'res.users',
        string='Người hủy đợt',
        ondelete='restrict',
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
        default=False,
    )
    cancelled_at = fields.Datetime(
        'Thời điểm hủy đợt',
        groups=ACADEMIC_INTERNAL,
        readonly=True,
        copy=False,
        default=False,
    )

    _code_lower_uniq = models.UniqueIndex(
        '(LOWER(code))',
        'Mã đợt đăng ký tín chỉ đã tồn tại (không phân biệt chữ hoa/thường).',
    )
    _datetime_range_check = models.Constraint(
        'CHECK (end_datetime > start_datetime)',
        'Thời điểm kết thúc đợt đăng ký phải lớn hơn thời điểm bắt đầu.',
    )
    _drop_until_check = models.Constraint(
        'CHECK (allow_drop_until IS NULL OR allow_drop_until >= start_datetime)',
        'Hạn rút học phần phải lớn hơn hoặc bằng thời điểm bắt đầu đợt đăng ký.',
    )
    _credits_bounds_check = models.Constraint(
        'CHECK (min_credits >= 0 AND max_credits > 0 AND max_credits >= min_credits)',
        'Hạn mức tín chỉ của đợt đăng ký không hợp lệ.',
    )
    _semester_state_idx = models.Index('(semester_id, state, active)')

    @api.model
    def _default_min_credits(self):
        value = self.env['tbu.system.parameter'].sudo().get_param_value(
            'tbu.enrollment.default_min_credits', default=0.0,
        )
        return float(value) if value is not None else 0.0

    @api.model
    def _default_max_credits(self):
        value = self.env['tbu.system.parameter'].sudo().get_param_value(
            'tbu.enrollment.default_max_credits', default=24.0,
        )
        return float(value) if value is not None else 24.0

    def _has_field_access(self, field, operation):
        if (
            field.name in PERIOD_AUDIT_FIELDS
            and self.env.context.get('_tbu_enrollment_period_workflow') is PERIOD_WORKFLOW_WRITE
        ):
            return super()._has_field_access(field, operation)
        if operation == 'write' and not self.env.su and field.name in (PERIOD_LABEL_FIELDS | PERIOD_AUDIT_FIELDS):
            return False
        return super()._has_field_access(field, operation)

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for period in self:
            period.display_name = f'[{period.code}] {period.name}'

    @api.depends('semester_id.code', 'semester_id.name', 'cohort_ids.name', 'cohort_ids.code')
    def _compute_safe_labels(self):
        for period in self:
            period.semester_code = period.semester_id.code or False
            period.semester_name = period.semester_id.name or False
            cohorts = period.cohort_ids.sorted('code')
            period.cohort_names = ', '.join(cohorts.mapped('name')) if cohorts else 'Tất cả khóa'

    def _compute_enrollment_count(self):
        if not self.ids:
            for period in self:
                period.enrollment_count = 0
            return
        grouped = self.env['tbu.enrollment']._read_group(
            [('period_id', 'in', self.ids), ('state', '=', 'enrolled')],
            groupby=['period_id'],
            aggregates=['__count'],
        )
        counts = {period.id: count for period, count in grouped}
        for period in self:
            period.enrollment_count = counts.get(period.id, 0)

    @api.constrains('code')
    def _check_code(self):
        for period in self:
            code = (period.code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_(
                    'Mã đợt đăng ký chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'
                ))

    @api.constrains('start_datetime', 'end_datetime', 'allow_drop_until', 'min_credits', 'max_credits')
    def _check_bounds(self):
        for period in self:
            if period.start_datetime and period.end_datetime and period.end_datetime <= period.start_datetime:
                raise ValidationError(_('Thời điểm kết thúc đợt đăng ký phải lớn hơn thời điểm bắt đầu.'))
            if period.allow_drop_until and period.start_datetime and period.allow_drop_until < period.start_datetime:
                raise ValidationError(_('Hạn rút học phần phải lớn hơn hoặc bằng thời điểm bắt đầu đợt đăng ký.'))
            if not math.isfinite(period.min_credits) or not math.isfinite(period.max_credits):
                raise ValidationError(_('Hạn mức tín chỉ của đợt đăng ký không hợp lệ.'))
            if (
                float_compare(period.min_credits, 0.0, precision_digits=2) < 0
                or float_compare(period.max_credits, 0.0, precision_digits=2) <= 0
                or float_compare(period.max_credits, period.min_credits, precision_digits=2) < 0
            ):
                raise ValidationError(_('Hạn mức tín chỉ của đợt đăng ký không hợp lệ.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            if item.get('state', 'draft') != 'draft' or any(item.get(f) for f in PERIOD_AUDIT_FIELDS):
                raise UserError(_('Đợt đăng ký mới phải bắt đầu ở trạng thái Nháp.'))
            for audit_field in PERIOD_AUDIT_FIELDS:
                item.pop(audit_field, None)
            if item.get('code'):
                item['code'] = item['code'].strip()
            item['state'] = 'draft'
            prepared.append(item)
        context = {
            k: v for k, v in self.env.context.items()
            if k not in {'default_state', *{f'default_{f}' for f in PERIOD_AUDIT_FIELDS}}
        }
        return super(TbuEnrollmentPeriod, self.with_context(context)).create(prepared).with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        if self.env.context.get('_tbu_enrollment_period_workflow') is PERIOD_WORKFLOW_WRITE:
            return super().write(vals)
        if 'state' in vals or set(PERIOD_AUDIT_FIELDS).intersection(vals):
            raise UserError(_('Hãy dùng các thao tác Mở, Đóng hoặc Hủy đợt đăng ký để thay đổi trạng thái.'))
        for period in self:
            if period.state in ('closed', 'cancelled'):
                raise UserError(_('Không thể chỉnh sửa đợt đăng ký đã đóng hoặc đã hủy.'))
            if period.state == 'open' and (
                'semester_id' in vals or 'code' in vals or vals.get('active') is False
            ):
                if self.env['tbu.enrollment'].sudo().search_count([('period_id', '=', period.id)], limit=1):
                    raise UserError(_(
                        'Không thể đổi mã, học kỳ hoặc lưu trữ đợt đăng ký đang mở đã có sinh viên đăng ký.'
                    ))
        if vals.get('code'):
            vals = dict(vals, code=vals['code'].strip())
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unreferenced_draft(self):
        EnrollmentSudo = self.env['tbu.enrollment'].sudo()
        for period in self:
            if period.state != 'draft':
                raise UserError(_('Chỉ có thể xóa đợt đăng ký ở trạng thái Nháp.'))
            if EnrollmentSudo.search_count([('period_id', '=', period.id)], limit=1):
                raise UserError(_('Không thể xóa đợt đăng ký đã có bản ghi đăng ký tham chiếu.'))

    def _check_office_workflow(self):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được quản lý vòng đời đợt đăng ký tín chỉ.'))

    def action_open(self):
        self._check_office_workflow()
        for period in self:
            if period.state != 'draft':
                raise UserError(_('Chỉ có thể mở đợt đăng ký đang ở trạng thái Nháp.'))
            if not period.active:
                raise UserError(_('Chỉ có thể mở đợt đăng ký đang hoạt động.'))
            if period.semester_id.state != 'open' or not period.semester_id.active:
                raise ValidationError(_('Chỉ có thể mở đợt đăng ký khi học kỳ đang ở trạng thái Mở và hoạt động.'))
            if any(not cohort.active for cohort in period.cohort_ids):
                raise ValidationError(_('Tất cả các khóa áp dụng trong đợt đăng ký phải đang hoạt động.'))
        self.with_context(_tbu_enrollment_period_workflow=PERIOD_WORKFLOW_WRITE).write({
            'state': 'open',
            'opened_by_id': self.env.uid,
            'opened_at': fields.Datetime.now(),
        })
        return True

    def action_close(self):
        self._check_office_workflow()
        for period in self:
            if period.state != 'open':
                raise UserError(_('Chỉ có thể đóng đợt đăng ký đang ở trạng thái Đang mở.'))
        self.with_context(_tbu_enrollment_period_workflow=PERIOD_WORKFLOW_WRITE).write({
            'state': 'closed',
            'closed_by_id': self.env.uid,
            'closed_at': fields.Datetime.now(),
        })
        return True

    def action_cancel(self):
        self._check_office_workflow()
        EnrollmentSudo = self.env['tbu.enrollment'].sudo()
        for period in self:
            if period.state not in ('draft', 'open'):
                raise UserError(_('Chỉ có thể hủy đợt đăng ký ở trạng thái Nháp hoặc Đang mở.'))
            if EnrollmentSudo.search_count([('period_id', '=', period.id), ('state', '=', 'enrolled')], limit=1):
                raise UserError(_('Không thể hủy đợt đăng ký đã có sinh viên đang đăng ký.'))
        self.with_context(_tbu_enrollment_period_workflow=PERIOD_WORKFLOW_WRITE).write({
            'state': 'cancelled',
            'cancelled_by_id': self.env.uid,
            'cancelled_at': fields.Datetime.now(),
        })
        return True

    def effective_drop_until(self):
        self.ensure_one()
        return self.allow_drop_until or self.end_datetime
