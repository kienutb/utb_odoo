import json
import logging
import math
import re

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

_CODE_RE = re.compile(r'^[a-z][a-z0-9_.]*$')
_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

_ACTIVE_UPDATABLE_FIELDS = frozenset({'effective_to', 'description', 'change_reason'})
_ACTIVE_ARCHIVE_FIELDS = frozenset({'state', 'archived_by_id', 'archived_at'})


class TbuSystemParameter(models.Model):
    """Tham số cấu hình hệ thống TBU-UIS có phiên bản hóa theo ngày hiệu lực."""

    _name = 'tbu.system.parameter'
    _description = 'Tham số cấu hình hệ thống TBU-UIS'
    _rec_name = 'name'
    _order = 'code asc, effective_from desc, version desc, id desc'

    name = fields.Char(
        string='Tên tham số',
        required=True,
        trim=True,
    )
    code = fields.Char(
        string='Mã tham số',
        required=True,
        index=True,
        trim=True,
    )
    category = fields.Selection(
        selection=[
            ('general', 'Hệ thống chung'),
            ('academic', 'Đào tạo & Quy chế'),
            ('enrollment', 'Đăng ký tín chỉ'),
            ('grading', 'Khảo thí & Điểm'),
            ('finance', 'Học phí & Tài chính'),
            ('security', 'Bảo mật & Phiên'),
        ],
        string='Nhóm cấu hình',
        required=True,
        index=True,
        default='general',
    )
    value_type = fields.Selection(
        selection=[
            ('char', 'Chuỗi ký tự'),
            ('int', 'Số nguyên'),
            ('float', 'Số thực'),
            ('bool', 'Đúng/Sai (Boolean)'),
            ('date', 'Ngày (YYYY-MM-DD)'),
            ('json', 'JSON'),
        ],
        string='Kiểu dữ liệu',
        required=True,
        default='char',
    )
    value_raw = fields.Text(
        string='Giá trị thô',
        required=True,
        default='',
    )
    display_value = fields.Char(
        string='Giá trị hiển thị',
        compute='_compute_display_value',
        store=True,
    )
    version = fields.Integer(
        string='Phiên bản',
        required=True,
        default=1,
    )
    effective_from = fields.Date(
        string='Hiệu lực từ',
        required=True,
        index=True,
        default=fields.Date.context_today,
    )
    effective_to = fields.Date(
        string='Hiệu lực đến',
        index=True,
        default=False,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Nháp'),
            ('active', 'Đang hiệu lực'),
            ('archived', 'Đã lưu trữ'),
        ],
        string='Trạng thái',
        required=True,
        index=True,
        default='draft',
        copy=False,
    )
    is_current = fields.Boolean(
        string='Đang áp dụng hiện tại',
        compute='_compute_is_current',
        store=False,
    )
    description = fields.Text(string='Mô tả')
    change_reason = fields.Char(string='Lý do thay đổi')
    activated_by_id = fields.Many2one(
        comodel_name='res.users',
        string='Người kích hoạt',
        ondelete='restrict',
        default=False,
        readonly=True,
        copy=False,
    )
    activated_at = fields.Datetime(
        string='Thời điểm kích hoạt',
        default=False,
        readonly=True,
        copy=False,
    )
    archived_by_id = fields.Many2one(
        comodel_name='res.users',
        string='Người lưu trữ',
        ondelete='restrict',
        default=False,
        readonly=True,
        copy=False,
    )
    archived_at = fields.Datetime(
        string='Thời điểm lưu trữ',
        default=False,
        readonly=True,
        copy=False,
    )

    _code_version_uniq = models.Constraint(
        'UNIQUE (code, version)',
        'Mã tham số và số phiên bản phải là duy nhất.',
    )
    _version_positive_check = models.Constraint(
        'CHECK (version >= 1)',
        'Số phiên bản phải lớn hơn hoặc bằng 1.',
    )
    _effective_date_range_check = models.Constraint(
        'CHECK (effective_to IS NULL OR effective_to >= effective_from)',
        'Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu hiệu lực.',
    )
    _active_open_end_uniq = models.UniqueIndex(
        "(code) WHERE state = 'active' AND effective_to IS NULL",
        'Mỗi mã tham số chỉ được có một phiên bản đang hiệu lực chưa ấn định ngày kết thúc.',
    )
    _lookup_idx = models.Index('(code, state, effective_from, effective_to)')

    @api.depends('value_raw')
    def _compute_display_value(self):
        for rec in self:
            raw = rec.value_raw or ''
            if len(raw) > 120:
                rec.display_value = f'{raw[:117]}...'
            else:
                rec.display_value = raw

    @api.depends('state', 'effective_from', 'effective_to')
    def _compute_is_current(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.is_current = bool(
                rec.state == 'active'
                and rec.effective_from
                and rec.effective_from <= today
                and (not rec.effective_to or rec.effective_to >= today)
            )

    @api.model
    def _parse_typed_value(self, value_type, value_raw):
        """Parse raw string value according to declared value_type."""
        if value_type == 'char':
            return '' if value_raw in (False, None) else str(value_raw)

        raw = '' if value_raw in (False, None) else str(value_raw)
        stripped = raw.strip()

        if value_type == 'int':
            return int(stripped)
        if value_type == 'float':
            val = float(stripped)
            if math.isnan(val) or math.isinf(val):
                raise ValueError('Float value cannot be NaN or Inf.')
            return val
        if value_type == 'bool':
            lowered = stripped.lower()
            if lowered in ('true', '1'):
                return True
            if lowered in ('false', '0'):
                return False
            raise ValueError('Invalid boolean literal.')
        if value_type == 'date':
            if not _DATE_RE.fullmatch(stripped):
                raise ValueError('Date must match YYYY-MM-DD.')
            return fields.Date.from_string(stripped)
        if value_type == 'json':
            return json.loads(raw)

        raise ValueError(f'Unsupported value_type: {value_type}')

    @api.constrains('code')
    def _check_code_format(self):
        for rec in self:
            if not rec.code or not _CODE_RE.fullmatch(rec.code):
                raise ValidationError(self.env._(
                    "Mã tham số '%(code)s' không hợp lệ. Chỉ chấp nhận chữ thường, chữ số, dấu chấm (.) và gạch dưới (_), bắt đầu bằng chữ cái.",
                    code=rec.code or '',
                ))

    @api.constrains('value_type', 'value_raw')
    def _check_value_raw_by_type(self):
        for rec in self:
            try:
                self._parse_typed_value(rec.value_type, rec.value_raw)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                raise ValidationError(self.env._(
                    "Giá trị thô của tham số '%(code)s' không hợp lệ với kiểu '%(value_type)s': %(error)s",
                    code=rec.code or '',
                    value_type=rec.value_type,
                    error=str(exc),
                )) from exc

    @api.constrains('code', 'state', 'effective_from', 'effective_to')
    def _check_active_date_overlap(self):
        for rec in self:
            if rec.effective_to and rec.effective_from and rec.effective_to < rec.effective_from:
                raise ValidationError(self.env._(
                    'Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu hiệu lực.'
                ))
            if rec.state != 'active':
                continue
            domain = [
                ('id', '!=', rec.id),
                ('code', '=', rec.code),
                ('state', '=', 'active'),
                '|',
                ('effective_to', '=', False),
                ('effective_to', '>=', rec.effective_from),
            ]
            if rec.effective_to:
                domain.append(('effective_from', '<=', rec.effective_to))
            if self.search(domain, limit=1):
                raise ValidationError(self.env._(
                    'Khoảng ngày hiệu lực bị chồng lấn với một phiên bản đang hiệu lực khác của cùng mã tham số.'
                ))

    def write(self, vals):
        if not vals:
            return super().write(vals)

        changed_fields = set(vals.keys())
        allow_activate = self.env.context.get('_tbu_allow_activate')
        allow_archive = self.env.context.get('_tbu_allow_archive')

        for rec in self:
            if rec.state == 'archived':
                raise UserError(self.env._(
                    "Phiên bản tham số '%(code)s' (v%(version)s) đã lưu trữ và bất biến, không thể chỉnh sửa.",
                    code=rec.code,
                    version=rec.version,
                ))

            if rec.state == 'active':
                if 'state' in vals and vals['state'] != 'archived':
                    raise UserError(self.env._(
                        "Không thể chuyển ngược phiên bản '%(code)s' (v%(version)s) từ Đang hiệu lực về trạng thái khác.",
                        code=rec.code,
                        version=rec.version,
                    ))

                allowed_fields = set(_ACTIVE_UPDATABLE_FIELDS)
                if vals.get('state') == 'archived':
                    if allow_archive:
                        allowed_fields |= _ACTIVE_ARCHIVE_FIELDS
                    else:
                        allowed_fields.add('state')

                disallowed = changed_fields - allowed_fields
                if disallowed:
                    raise UserError(self.env._(
                        "Không thể sửa trực tiếp các trường %(fields)s trên phiên bản đang hiệu lực. Hãy tạo phiên bản mới hoặc lưu trữ bản hiện tại.",
                        fields=', '.join(sorted(disallowed)),
                    ))

            elif rec.state == 'draft' and 'state' in vals:
                target_state = vals['state']
                if target_state == 'archived':
                    raise UserError(self.env._(
                        'Chỉ có thể lưu trữ phiên bản tham số đang ở trạng thái hiệu lực.'
                    ))
                if target_state == 'active' and not allow_activate:
                    raise UserError(self.env._(
                        'Vui lòng sử dụng action_activate() để kích hoạt phiên bản tham số.'
                    ))

        # Populate archive audit fields if archived directly via write({'state': 'archived'})
        if vals.get('state') == 'archived' and not allow_archive:
            vals = dict(vals)
            vals.setdefault('archived_by_id', self.env.user.id)
            vals.setdefault('archived_at', fields.Datetime.now())

        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(self.env._(
                    "Không thể xóa tham số '%(code)s' (v%(version)s) ở trạng thái '%(state)s'. Chỉ được xóa bản Nháp.",
                    code=rec.code,
                    version=rec.version,
                    state=rec.state,
                ))
        return super().unlink()

    def copy_data(self, default=None):
        default_dict = dict(default or {})
        default_dict['state'] = 'draft'
        for audit_field in ('activated_by_id', 'activated_at', 'archived_by_id', 'archived_at'):
            default_dict[audit_field] = False

        vals_list = super().copy_data(default_dict)

        if 'version' not in (default or {}):
            codes = {
                vals.get('code') or rec.code
                for rec, vals in zip(self, vals_list)
                if vals is not None
            }
            max_version_by_code = {}
            for code in codes:
                latest = self.search([('code', '=', code)], order='version desc', limit=1)
                max_version_by_code[code] = latest.version if latest else 0

            for rec, vals in zip(self, vals_list):
                if vals is None:
                    continue
                code = vals.get('code') or rec.code
                next_version = max_version_by_code.get(code, 0) + 1
                max_version_by_code[code] = next_version
                vals['version'] = next_version

        return vals_list

    def action_activate(self):
        """Chuyển phiên bản tham số từ draft sang active và ghi nhật ký."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(self.env._(
                    "Chỉ có thể kích hoạt phiên bản tham số '%(code)s' (v%(version)s) khi đang ở trạng thái Nháp.",
                    code=rec.code,
                    version=rec.version,
                ))
        now = fields.Datetime.now()
        self.with_context(_tbu_allow_activate=True).write({
            'state': 'active',
            'activated_by_id': self.env.user.id,
            'activated_at': now,
        })
        for rec in self:
            _logger.info(
                'TBU-UIS parameter activated: code=%s version=%s id=%s by_user_id=%s login=%s',
                rec.code,
                rec.version,
                rec.id,
                self.env.user.id,
                self.env.user.login,
            )
        return True

    def action_archive(self):
        """Chuyển phiên bản tham số từ active sang archived (bất biến) và ghi nhật ký."""
        for rec in self:
            if rec.state != 'active':
                raise UserError(self.env._(
                    "Chỉ có thể lưu trữ phiên bản tham số '%(code)s' (v%(version)s) khi đang ở trạng thái Đang hiệu lực.",
                    code=rec.code,
                    version=rec.version,
                ))
        now = fields.Datetime.now()
        self.with_context(_tbu_allow_archive=True).write({
            'state': 'archived',
            'archived_by_id': self.env.user.id,
            'archived_at': now,
        })
        for rec in self:
            _logger.info(
                'TBU-UIS parameter archived: code=%s version=%s id=%s by_user_id=%s login=%s',
                rec.code,
                rec.version,
                rec.id,
                self.env.user.id,
                self.env.user.login,
            )
        return True

    def action_create_new_version(self):
        """Tạo một phiên bản Nháp mới (version = max + 1) từ phiên bản active hoặc archived."""
        self.ensure_one()
        if self.state not in ('active', 'archived'):
            raise UserError(self.env._(
                'Chỉ có thể tạo phiên bản mới từ phiên bản đang hiệu lực hoặc đã lưu trữ.'
            ))
        new_rec = self.copy()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Phiên bản tham số mới'),
            'res_model': self._name,
            'res_id': new_rec.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def get_typed_value(self):
        """Trả về giá trị đã ép kiểu của bản ghi tham số hiện tại."""
        self.ensure_one()
        return self._parse_typed_value(self.value_type, self.value_raw)

    @api.model
    def get_param_record(self, code, target_date=None):
        """Tìm bản ghi tham số đang hiệu lực tại ngày target_date theo quyền người gọi."""
        if not code:
            return self.browse()
        resolved_date = (
            fields.Date.to_date(target_date)
            if target_date
            else fields.Date.context_today(self)
        )
        domain = [
            ('code', '=', code),
            ('state', '=', 'active'),
            ('effective_from', '<=', resolved_date),
            '|',
            ('effective_to', '=', False),
            ('effective_to', '>=', resolved_date),
        ]
        return self.search(domain, order='effective_from desc, version desc, id desc', limit=1)

    @api.model
    def get_param_value(self, code, target_date=None, default=None):
        """Lấy giá trị Python đã ép kiểu của tham số hiệu lực tại target_date."""
        record = self.get_param_record(code, target_date=target_date)
        if not record:
            return default
        return self._parse_typed_value(record.value_type, record.value_raw)
