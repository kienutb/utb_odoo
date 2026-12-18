from decimal import Decimal
import math
import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.tbu_records.models.tbu_academic_record import OptionalScore

from .tbu_grading_extensions import ACADEMIC_INTERNAL, OFFICE


CODE_PATTERN = re.compile(r'^[A-Za-z0-9_.-]+$')
POLICY_WORKFLOW = object()
ACTIVE_ALLOWED_WRITE_FIELDS = frozenset({'effective_to_date', 'note', 'cohort_ids'})
POLICY_AUDIT_FIELDS = frozenset({
    'state', 'activated_by_id', 'activated_at', 'archived_by_id', 'archived_at',
})


def _to_decimal(value):
    return Decimal(str(round(float(value), 6)))


class TbuGradingPolicy(models.Model):
    _name = 'tbu.grading.policy'
    _description = 'Phiên bản Quy chế Chấm điểm'
    _rec_name = 'display_name'
    _rec_names_search = ['code', 'name']
    _order = 'effective_from_date desc, id desc'

    code = fields.Char('Mã quy chế', required=True, index=True, trim=True)
    name = fields.Char('Tên quy chế', required=True, index=True, trim=True)
    cohort_ids = fields.Many2many(
        'tbu.cohort',
        relation='tbu_grading_policy_cohort_rel',
        column1='policy_id',
        column2='cohort_id',
        string='Khóa áp dụng',
        groups=ACADEMIC_INTERNAL,
    )
    effective_from_semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ bắt đầu hiệu lực',
        index=True,
        ondelete='restrict',
        default=False,
        groups=ACADEMIC_INTERNAL,
    )
    effective_from_date = fields.Date(
        'Ngày bắt đầu hiệu lực',
        required=True,
        index=True,
        default=fields.Date.context_today,
    )
    effective_to_date = fields.Date(
        'Ngày hết hiệu lực',
        index=True,
        default=False,
    )
    score_rounding_decimals = fields.Integer(
        'Làm tròn điểm học phần (chữ số)',
        required=True,
        default=1,
    )
    gpa_rounding_decimals = fields.Integer(
        'Làm tròn GPA/CPA (chữ số)',
        required=True,
        default=2,
    )
    rounding_mode = fields.Selection([
        ('half_up', 'Làm tròn nửa lên (ROUND_HALF_UP)'),
        ('half_even', 'Làm tròn ngân hàng (ROUND_HALF_EVEN)'),
    ], string='Phương thức làm tròn', required=True, default='half_up')
    min_final_score = OptionalScore(
        'Ngưỡng điểm liệt cuối kỳ',
        digits=(4, 2),
        default=False,
    )
    final_fail_behavior = fields.Selection([
        ('keep_weighted', 'Giữ điểm hệ 10, ép F/0.0/Không đạt'),
        ('force_zero', 'Ép điểm hệ 10 về 0.0'),
    ], string='Xử lý điểm liệt cuối kỳ', required=True, default='keep_weighted')
    absent_behavior = fields.Selection([
        ('zero_final', 'Tính điểm thi cuối kỳ = 0.0'),
        ('force_zero_total', 'Ép điểm tổng kết = 0.0'),
    ], string='Xử lý vắng thi cuối kỳ', required=True, default='zero_final')
    banned_behavior = fields.Selection([
        ('force_zero_total', 'Cưỡng bức điểm tổng kết = 0.0'),
        ('zero_final', 'Tính điểm thi cuối kỳ = 0.0'),
    ], string='Xử lý cấm thi', required=True, default='force_zero_total')
    retake_rule = fields.Selection([
        ('highest', 'Lấy điểm cao nhất'),
        ('latest', 'Lấy điểm lần học cuối cùng'),
    ], string='Quy tắc học lại / cải thiện', required=True, default='highest')
    exempt_letter_grade = fields.Char(
        'Điểm chữ môn miễn',
        trim=True,
        default='M',
    )
    allow_section_component_override = fields.Boolean(
        'Cho phép chỉnh thành phần trên phiếu điểm',
        required=True,
        default=True,
    )
    count_excluded_in_earned_credits = fields.Boolean(
        'Cộng môn ngoài GPA vào TC tích lũy',
        required=True,
        default=False,
    )
    apply_warning_on_non_regular_terms = fields.Boolean(
        'Xét cảnh báo ở học kỳ hè/phụ',
        required=True,
        default=False,
    )
    excluded_course_ids = fields.Many2many(
        'tbu.course',
        relation='tbu_grading_policy_excluded_course_rel',
        column1='policy_id',
        column2='course_id',
        string='Học phần không tính GPA/CPA',
        groups=ACADEMIC_INTERNAL,
    )
    component_ids = fields.One2many(
        'tbu.grading.component', 'policy_id', string='Thành phần điểm mặc định', copy=True,
    )
    scale_line_ids = fields.One2many(
        'tbu.grading.scale.line', 'policy_id', string='Thang quy đổi điểm', copy=True,
    )
    classification_line_ids = fields.One2many(
        'tbu.grading.classification.line', 'policy_id', string='Ngưỡng xếp loại học lực', copy=True,
    )
    warning_rule_ids = fields.One2many(
        'tbu.grading.warning.rule', 'policy_id', string='Quy tắc cảnh báo học vụ', copy=True,
    )
    state = fields.Selection([
        ('draft', 'Nháp'),
        ('active', 'Đang hiệu lực'),
        ('archived', 'Đã lưu trữ'),
    ], string='Trạng thái', required=True, index=True, default='draft', readonly=True, copy=False)
    active = fields.Boolean('Hoạt động', index=True, default=True)
    activated_by_id = fields.Many2one(
        'res.users', string='Người kích hoạt', ondelete='restrict', default=False,
        readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    activated_at = fields.Datetime(
        'Thời điểm kích hoạt', default=False, readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    archived_by_id = fields.Many2one(
        'res.users', string='Người lưu trữ', ondelete='restrict', default=False,
        readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    archived_at = fields.Datetime(
        'Thời điểm lưu trữ', default=False, readonly=True, copy=False, groups=ACADEMIC_INTERNAL,
    )
    note = fields.Text('Ghi chú', default=False)

    _code_lower_uniq = models.UniqueIndex(
        '(LOWER(code))',
        'Mã quy chế chấm điểm đã tồn tại (không phân biệt chữ hoa/thường).',
    )
    _rounding_bounds_check = models.Constraint(
        'CHECK (score_rounding_decimals >= 0 AND score_rounding_decimals <= 4 '
        'AND gpa_rounding_decimals >= 0 AND gpa_rounding_decimals <= 4)',
        'Số chữ số thập phân làm tròn phải từ 0 đến 4.',
    )
    _effective_dates_check = models.Constraint(
        'CHECK (effective_to_date IS NULL OR effective_to_date >= effective_from_date)',
        'Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.',
    )
    _min_final_score_check = models.Constraint(
        'CHECK (min_final_score IS NULL OR (min_final_score >= 0 AND min_final_score <= 10))',
        'Điểm liệt cuối kỳ phải nằm trong khoảng 0–10.',
    )

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for policy in self:
            policy.display_name = f'[{policy.code}] {policy.name}' if policy.code else (policy.name or '')

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name in POLICY_AUDIT_FIELDS:
            if self.env.context.get('_grading_policy_workflow') is not POLICY_WORKFLOW and not self.env.su:
                return False
        return super()._has_field_access(field, operation)

    @api.onchange('effective_from_semester_id')
    def _onchange_effective_from_semester_id(self):
        if self.effective_from_semester_id and self.effective_from_semester_id.start_date:
            self.effective_from_date = self.effective_from_semester_id.start_date

    @api.constrains('code')
    def _check_code(self):
        for policy in self:
            code = (policy.code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_('Mã quy chế chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))

    @api.constrains(
        'score_rounding_decimals', 'gpa_rounding_decimals', 'min_final_score',
        'effective_from_date', 'effective_to_date', 'exempt_letter_grade',
    )
    def _check_policy_bounds(self):
        for policy in self:
            if not (0 <= policy.score_rounding_decimals <= 4) or not (0 <= policy.gpa_rounding_decimals <= 4):
                raise ValidationError(_('Số chữ số thập phân làm tròn phải từ 0 đến 4.'))
            if policy.effective_to_date and policy.effective_from_date and policy.effective_to_date < policy.effective_from_date:
                raise ValidationError(_('Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.'))
            if policy.min_final_score is not False and policy.min_final_score is not None:
                val = float(policy.min_final_score)
                if not math.isfinite(val) or val < 0.0 or val > 10.0:
                    raise ValidationError(_('Điểm liệt cuối kỳ phải nằm trong khoảng 0–10.'))
            if policy.exempt_letter_grade and len(policy.exempt_letter_grade.strip()) > 10:
                raise ValidationError(_('Điểm chữ môn miễn dài tối đa 10 ký tự.'))

    def _check_office(self, operation):
        self.check_access(operation)
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được phép thực hiện thao tác này trên Quy chế chấm điểm.'))

    def _write_workflow_values(self, vals):
        super(TbuGradingPolicy, self.with_context(_grading_policy_workflow=POLICY_WORKFLOW)).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            if item.get('state', 'draft') != 'draft':
                raise UserError(_('Phiên bản quy chế mới phải được tạo ở trạng thái Nháp.'))
            for audit_field in POLICY_AUDIT_FIELDS:
                item.pop(audit_field, None)
            item['state'] = 'draft'
            if item.get('code'):
                item['code'] = item['code'].strip()
            if item.get('effective_from_semester_id') and not item.get('effective_from_date'):
                sem = self.env['tbu.semester'].browse(item['effective_from_semester_id'])
                if sem.exists() and sem.start_date:
                    item['effective_from_date'] = sem.start_date
            prepared.append(item)
        records = super(
            TbuGradingPolicy, self.with_context(_grading_policy_workflow=POLICY_WORKFLOW),
        ).create(prepared)
        return records.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        is_workflow = self.env.context.get('_grading_policy_workflow') is POLICY_WORKFLOW
        if not is_workflow:
            if any(field in vals for field in POLICY_AUDIT_FIELDS):
                raise UserError(_('Chỉ các thao tác kích hoạt hoặc lưu trữ mới được thay đổi trạng thái quy chế.'))
            for policy in self:
                if policy.state == 'archived':
                    raise UserError(_('Quy chế đã lưu trữ là bất biến và không thể chỉnh sửa.'))
                if policy.state == 'active':
                    disallowed = set(vals.keys()) - ACTIVE_ALLOWED_WRITE_FIELDS
                    if disallowed:
                        raise UserError(_(
                            'Quy chế đang hiệu lực chỉ được phép cập nhật ngày hết hiệu lực, khóa áp dụng hoặc ghi chú. '
                            'Hãy tạo phiên bản mới để thay đổi quy tắc tính điểm.'
                        ))
        if vals.get('code'):
            vals = dict(vals, code=vals['code'].strip())
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(policy.state != 'draft' for policy in self):
            raise UserError(_('Chỉ được xóa phiên bản quy chế ở trạng thái Nháp.'))

    def _validate_activation_integrity(self):
        self.ensure_one()
        if not self.component_ids:
            raise ValidationError(_('Quy chế phải có ít nhất một thành phần điểm.'))
        total_weight = sum((_to_decimal(comp.weight) for comp in self.component_ids), Decimal('0'))
        if total_weight != Decimal('100'):
            raise ValidationError(_(
                'Tổng trọng số các thành phần điểm phải bằng đúng 100%% (hiện tại: %s%%).',
                total_weight,
            ))

        if not self.scale_line_ids:
            raise ValidationError(_('Quy chế phải có bảng thang quy đổi điểm Hệ 10 -> Chữ -> Hệ 4.'))
        sorted_scales = sorted(
            self.scale_line_ids,
            key=lambda line: (_to_decimal(line.min_score_10), _to_decimal(line.max_score_10), line.id),
        )
        max_score_gap = Decimal('10') ** (-self.score_rounding_decimals)
        if _to_decimal(sorted_scales[0].min_score_10) != Decimal('0'):
            raise ValidationError(_('Thang quy đổi điểm phải bắt đầu từ 0.0.'))
        if _to_decimal(sorted_scales[-1].max_score_10) != Decimal('10'):
            raise ValidationError(_('Thang quy đổi điểm phải kết thúc ở 10.0.'))
        for prev_line, curr_line in zip(sorted_scales, sorted_scales[1:]):
            prev_max = _to_decimal(prev_line.max_score_10)
            curr_min = _to_decimal(curr_line.min_score_10)
            if curr_min <= prev_max:
                raise ValidationError(_('Các bậc thang quy đổi điểm không được chồng lấn lên nhau.'))
            if curr_min - prev_max > max_score_gap:
                raise ValidationError(_(
                    'Thang quy đổi điểm có khoảng hở vượt quá bước làm tròn (%s).',
                    max_score_gap,
                ))

        if not self.classification_line_ids:
            raise ValidationError(_('Quy chế phải có bảng ngưỡng xếp loại học lực GPA/CPA.'))
        sorted_classes = sorted(
            self.classification_line_ids,
            key=lambda line: (_to_decimal(line.min_gpa), _to_decimal(line.max_gpa), line.id),
        )
        max_gpa_gap = Decimal('10') ** (-self.gpa_rounding_decimals)
        if _to_decimal(sorted_classes[0].min_gpa) != Decimal('0'):
            raise ValidationError(_('Bảng xếp loại học lực phải bắt đầu từ 0.00.'))
        if _to_decimal(sorted_classes[-1].max_gpa) != Decimal('4'):
            raise ValidationError(_('Bảng xếp loại học lực phải kết thúc ở 4.00.'))
        for prev_line, curr_line in zip(sorted_classes, sorted_classes[1:]):
            prev_max = _to_decimal(prev_line.max_gpa)
            curr_min = _to_decimal(curr_line.min_gpa)
            if curr_min <= prev_max:
                raise ValidationError(_('Các bậc xếp loại học lực không được chồng lấn lên nhau.'))
            if curr_min - prev_max > max_gpa_gap:
                raise ValidationError(_(
                    'Bảng xếp loại học lực có khoảng hở vượt quá bước làm tròn (%s).',
                    max_gpa_gap,
                ))

    def action_activate(self):
        self._check_office('write')
        now = fields.Datetime.now()
        for policy in self:
            if policy.state != 'draft':
                raise UserError(_('Chỉ có thể kích hoạt phiên bản quy chế ở trạng thái Nháp.'))
            policy._validate_activation_integrity()
            policy._write_workflow_values({
                'state': 'active',
                'activated_by_id': self.env.uid,
                'activated_at': now,
            })
        return True

    def action_archive(self):
        self._check_office('write')
        now = fields.Datetime.now()
        for policy in self:
            if policy.state != 'active':
                raise UserError(_('Chỉ có thể lưu trữ phiên bản quy chế đang hiệu lực.'))
            policy._write_workflow_values({
                'state': 'archived',
                'archived_by_id': self.env.uid,
                'archived_at': now,
            })
        return True

    def _generate_next_version_code(self):
        self.ensure_one()
        PolicySudo = self.env(su=True)['tbu.grading.policy']
        base_code = re.sub(r'-V\d+$', '', (self.code or 'QC').strip())
        seq = 2
        while True:
            candidate = f'{base_code}-V{seq}'
            if not PolicySudo.search_count([('code', '=ilike', candidate)], limit=1):
                return candidate
            seq += 1

    def copy_data(self, default=None):
        default = dict(default or {})
        vals_list = super().copy_data(default)
        for policy, vals in zip(self, vals_list):
            if not default.get('code'):
                vals['code'] = policy._generate_next_version_code()
            vals['state'] = 'draft'
        return vals_list

    def action_create_new_version(self):
        self.ensure_one()
        self._check_office('write')
        self.browse().check_access('create')
        if self.state == 'draft':
            raise UserError(_('Phiên bản hiện tại đang ở trạng thái Nháp.'))
        new_policy = self.copy({
            'code': self._generate_next_version_code(),
            'active': True,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': new_policy.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.model
    def _resolve_optional_arg(self, model_name, value, error_msg):
        if value in (None, False, ''):
            return self.env[model_name]
        if isinstance(value, models.BaseModel):
            if value._name != model_name or len(value) != 1:
                raise ValidationError(error_msg)
            return value
        try:
            rec_id = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(error_msg) from exc
        if rec_id <= 0:
            raise ValidationError(error_msg)
        rec = self.env[model_name].browse(rec_id)
        if not rec.sudo().exists():
            raise ValidationError(error_msg)
        return rec

    @api.model
    def resolve_policy(self, student=None, semester=None, target_date=None):
        self.check_access('read')
        student_rec = self._resolve_optional_arg('tbu.student', student, _('Sinh viên không hợp lệ.'))
        semester_rec = self._resolve_optional_arg('tbu.semester', semester, _('Học kỳ không hợp lệ.'))

        cohort_id = False
        if student_rec:
            if not self.env.su:
                student_rec.check_access('read')
            student_sudo = student_rec.sudo().exists()
            if not student_sudo:
                raise ValidationError(_('Sinh viên không tồn tại.'))
            cohort_id = student_sudo.cohort_id.id

        semester_start = False
        if semester_rec:
            semester_sudo = semester_rec.sudo().exists()
            if not semester_sudo:
                raise ValidationError(_('Học kỳ không tồn tại.'))
            semester_start = semester_sudo.start_date

        if target_date:
            check_date = fields.Date.to_date(target_date)
        elif semester_start:
            check_date = semester_start
        else:
            check_date = fields.Date.context_today(self)

        PolicySudo = self.env(su=True)['tbu.grading.policy']
        candidates = PolicySudo.search([
            ('state', '=', 'active'),
            ('active', '=', True),
            ('effective_from_date', '<=', check_date),
            '|', ('effective_to_date', '=', False), ('effective_to_date', '>=', check_date),
        ], order='effective_from_date desc, id desc')
        candidates = candidates.filtered(
            lambda p: not p.effective_from_semester_id or p.effective_from_semester_id.start_date <= check_date
        )

        if cohort_id:
            cohort_matched = candidates.filtered(lambda p: cohort_id in p.cohort_ids.ids)
            if cohort_matched:
                return cohort_matched[0].with_env(self.env)

        default_matched = candidates.filtered(lambda p: not p.cohort_ids)
        if default_matched:
            return default_matched[0].with_env(self.env)

        raise ValidationError(_('Không tìm thấy phiên bản quy chế chấm điểm đang hiệu lực phù hợp.'))


class TbuGradingPolicyLineMixin(models.AbstractModel):
    _name = 'tbu.grading.policy.line.mixin'
    _description = 'Mixin kiểm soát chỉnh sửa dòng cấu hình quy chế'

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        Policy = self.env['tbu.grading.policy']
        for vals in vals_list:
            policy_id = vals.get('policy_id')
            if policy_id and Policy.browse(policy_id).state != 'draft':
                raise UserError(_('Chỉ có thể thêm cấu hình khi quy chế ở trạng thái Nháp.'))
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        if any(rec.policy_id.state != 'draft' for rec in self):
            raise UserError(_('Chỉ có thể chỉnh sửa cấu hình khi quy chế ở trạng thái Nháp.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft_policy(self):
        if any(rec.policy_id.state != 'draft' for rec in self):
            raise UserError(_('Chỉ có thể xóa dòng cấu hình khi quy chế ở trạng thái Nháp.'))


class TbuGradingComponent(models.Model):
    _name = 'tbu.grading.component'
    _inherit = ['tbu.grading.policy.line.mixin']
    _description = 'Thành phần điểm mặc định theo quy chế'
    _order = 'sequence asc, id asc'

    policy_id = fields.Many2one(
        'tbu.grading.policy', string='Quy chế', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer('Thứ tự', required=True, default=10)
    code = fields.Char('Mã thành phần', required=True, trim=True)
    name = fields.Char('Tên thành phần', required=True, trim=True)
    weight = fields.Float('Trọng số (%)', digits=(5, 2), required=True)
    is_final_exam = fields.Boolean('Là điểm thi cuối kỳ', default=False)

    _policy_code_lower_uniq = models.UniqueIndex(
        '(policy_id, LOWER(code))',
        'Mã thành phần điểm đã tồn tại trong quy chế này.',
    )
    _weight_range_check = models.Constraint(
        'CHECK (weight > 0 AND weight <= 100)',
        'Trọng số thành phần điểm phải lớn hơn 0 và không quá 100%.',
    )

    @api.constrains('code', 'weight')
    def _check_component(self):
        for comp in self:
            code = (comp.code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_('Mã thành phần điểm chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))
            if not math.isfinite(comp.weight) or comp.weight <= 0 or comp.weight > 100:
                raise ValidationError(_('Trọng số thành phần điểm phải lớn hơn 0 và không quá 100%.'))


class TbuGradingScaleLine(models.Model):
    _name = 'tbu.grading.scale.line'
    _inherit = ['tbu.grading.policy.line.mixin']
    _description = 'Thang quy đổi điểm Hệ 10 -> Chữ -> Hệ 4'
    _order = 'min_score_10 desc, id asc'

    policy_id = fields.Many2one(
        'tbu.grading.policy', string='Quy chế', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer('Thứ tự', required=True, default=10)
    min_score_10 = fields.Float('Từ điểm (hệ 10)', digits=(4, 2), required=True)
    max_score_10 = fields.Float('Đến điểm (hệ 10)', digits=(4, 2), required=True)
    letter_grade = fields.Char('Điểm chữ', required=True, trim=True)
    score_4 = fields.Float('Điểm hệ 4', digits=(4, 2), required=True)
    is_passed = fields.Boolean('Đạt học phần', required=True, default=True)

    _score_10_bounds_check = models.Constraint(
        'CHECK (min_score_10 >= 0 AND max_score_10 <= 10 AND max_score_10 >= min_score_10)',
        'Khoảng điểm hệ 10 không hợp lệ.',
    )
    _score_4_bounds_check = models.Constraint(
        'CHECK (score_4 >= 0 AND score_4 <= 4)',
        'Điểm hệ 4 phải nằm trong khoảng 0–4.',
    )

    @api.constrains('min_score_10', 'max_score_10', 'score_4', 'letter_grade')
    def _check_scale_line(self):
        for line in self:
            if not (0 <= line.min_score_10 <= line.max_score_10 <= 10):
                raise ValidationError(_('Khoảng điểm hệ 10 phải nằm trong [0.0, 10.0].'))
            if not (0 <= line.score_4 <= 4):
                raise ValidationError(_('Điểm hệ 4 phải nằm trong khoảng [0.0, 4.0].'))
            grade = (line.letter_grade or '').strip()
            if not grade or len(grade) > 10:
                raise ValidationError(_('Điểm chữ phải có từ 1 đến 10 ký tự.'))


class TbuGradingClassificationLine(models.Model):
    _name = 'tbu.grading.classification.line'
    _inherit = ['tbu.grading.policy.line.mixin']
    _description = 'Ngưỡng xếp loại học lực theo GPA/CPA'
    _order = 'min_gpa desc, id asc'

    policy_id = fields.Many2one(
        'tbu.grading.policy', string='Quy chế', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer('Thứ tự', required=True, default=10)
    code = fields.Char('Mã xếp loại', required=True, trim=True)
    name = fields.Char('Tên xếp loại', required=True, trim=True)
    min_gpa = fields.Float('Từ GPA/CPA', digits=(4, 2), required=True)
    max_gpa = fields.Float('Đến GPA/CPA', digits=(4, 2), required=True)

    _gpa_bounds_check = models.Constraint(
        'CHECK (min_gpa >= 0 AND max_gpa <= 4 AND max_gpa >= min_gpa)',
        'Khoảng điểm xếp loại GPA/CPA không hợp lệ.',
    )

    @api.constrains('min_gpa', 'max_gpa')
    def _check_gpa_bounds(self):
        for line in self:
            if not (0 <= line.min_gpa <= line.max_gpa <= 4):
                raise ValidationError(_('Khoảng GPA/CPA phải nằm trong [0.00, 4.00].'))


class TbuGradingWarningRule(models.Model):
    _name = 'tbu.grading.warning.rule'
    _inherit = ['tbu.grading.policy.line.mixin']
    _description = 'Quy tắc cảnh báo học vụ'
    _order = 'sequence asc, id asc'

    policy_id = fields.Many2one(
        'tbu.grading.policy', string='Quy chế', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer('Thứ tự', required=True, default=10)
    name = fields.Char('Tên quy tắc', required=True, trim=True)
    rule_type = fields.Selection([
        ('failed_credits_term', 'Tín chỉ không đạt trong kỳ'),
        ('semester_gpa_first_term', 'GPA học kỳ đầu năm 1'),
        ('semester_gpa', 'GPA học kỳ (từ kỳ 2 trở đi)'),
        ('cpa_year', 'CPA tích lũy theo năm học'),
        ('consecutive_warnings', 'Số học kỳ cảnh báo liên tiếp'),
    ], string='Loại tiêu chí', required=True)
    year_of_study = fields.Integer('Năm học thứ (0 = mọi năm)', required=True, default=0)
    operator = fields.Selection([
        ('lt', 'Nhỏ hơn (<)'),
        ('le', 'Nhỏ hơn hoặc bằng (<=)'),
        ('gt', 'Lớn hơn (>)'),
        ('ge', 'Lớn hơn hoặc bằng (>=)'),
    ], string='Toán tử so sánh', required=True, default='lt')
    threshold_value = fields.Float('Ngưỡng giá trị', digits=(6, 2), required=True)
    warning_level = fields.Selection([
        ('warning_1', 'Cảnh báo mức 1'),
        ('warning_2', 'Cảnh báo mức 2'),
        ('expulsion_review', 'Xem xét buộc thôi học'),
    ], string='Mức cảnh báo', required=True, default='warning_1')
    active = fields.Boolean('Hoạt động', default=True)

    _year_non_negative_check = models.Constraint(
        'CHECK (year_of_study >= 0)',
        'Năm học áp dụng phải lớn hơn hoặc bằng 0.',
    )

    @api.constrains('year_of_study', 'threshold_value')
    def _check_warning_rule(self):
        for rule in self:
            if rule.year_of_study < 0:
                raise ValidationError(_('Năm học áp dụng phải lớn hơn hoặc bằng 0.'))
            if not math.isfinite(rule.threshold_value):
                raise ValidationError(_('Giá trị ngưỡng cảnh báo không hợp lệ.'))
