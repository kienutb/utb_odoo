from collections import Counter

from psycopg2 import DataError, IntegrityError

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_template_download_action,
    build_xlsx_template,
    extract_binary_bytes,
    lookup_by_code,
    parse_date,
    parse_float,
    parse_tabular_file,
)

from .tbu_tuition_exemption import DISCOUNT_TYPES
from .tbu_tuition_fee_schedule import DEGREE_LEVELS, FINANCE_ACCOUNTANT, TRAINING_TYPES

SCHEMAS = {
    'tbu.tuition.fee.schedule': {
        'label': 'Biểu giá tín chỉ',
        'required': ('code', 'name', 'effective_from_date', 'unit_price_per_credit'),
        'optional': (
            'effective_to_date', 'semester_code', 'degree_level', 'training_type',
            'retake_multiplier', 'improvement_multiplier', 'note',
        ),
        'sample_rows': [
            (
                'BG_2025_CQ', 'Biểu giá chính quy 2025', '2025-09-01', 450000,
                '', 'HK1_2025', 'bachelor', 'regular', 1.0, 1.0, 'QĐ-123/TBU',
            ),
        ],
    },
    'tbu.tuition.exemption': {
        'label': 'Chính sách miễn giảm học phí',
        'required': ('code', 'name', 'student_code', 'effective_from_date', 'discount_type', 'reason'),
        'optional': (
            'semester_code', 'effective_to_date', 'discount_percent',
            'discount_amount', 'max_discount_amount',
        ),
        'sample_rows': [
            (
                'MG_2025_001', 'Miễn giảm con thương binh', 'SV001', '2025-09-01',
                'percent', 'QĐ-45/TBU', 'HK1_2025', '', 50, 0, 5000000,
            ),
        ],
    },
}

VALID_DEGREE_LEVELS = {k for k, _v in DEGREE_LEVELS}
VALID_TRAINING_TYPES = {k for k, _v in TRAINING_TYPES}
VALID_DISCOUNT_TYPES = {k for k, _v in DISCOUNT_TYPES}


class TbuFinanceImportWizard(models.TransientModel):
    _name = 'tbu.finance.import.wizard'
    _description = 'Import Biểu giá tín chỉ & Miễn giảm học phí (CSV/XLSX)'

    target_model = fields.Selection(
        [(key, cfg['label']) for key, cfg in SCHEMAS.items()],
        string='Đối tượng import',
        required=True,
        default='tbu.tuition.fee.schedule',
    )
    update_existing = fields.Boolean('Cập nhật bản ghi đã có', default=False)
    template_file = fields.Binary('Tệp mẫu', attachment=False, readonly=True)
    template_filename = fields.Char('Tên tệp mẫu', readonly=True)
    upload_file = fields.Binary('Tệp CSV / Excel (.xlsx)', attachment=False)
    filename = fields.Char('Tên tệp tải lên')
    delimiter = fields.Selection(
        [(',', 'Dấu phẩy (,)'), (';', 'Dấu chấm phẩy (;)')],
        string='Dấu phân cách CSV',
        required=True,
        default=',',
    )
    dry_run = fields.Boolean('Chạy thử (Dry-run)', default=True)
    state = fields.Selection(
        [('draft', 'Sẵn sàng'), ('done', 'Hoàn tất')],
        string='Trạng thái',
        required=True,
        default='draft',
        readonly=True,
    )
    total_rows = fields.Integer('Tổng số dòng', readonly=True)
    valid_rows = fields.Integer('Dòng hợp lệ', readonly=True)
    created_count = fields.Integer('Đã tạo', readonly=True)
    updated_count = fields.Integer('Đã cập nhật', readonly=True)
    error_count = fields.Integer('Dòng lỗi', readonly=True)
    summary_message = fields.Text('Tóm tắt kết quả', readonly=True)
    line_ids = fields.One2many(
        'tbu.finance.import.line', 'wizard_id', string='Chi tiết dòng', readonly=True,
    )

    def _check_accountant_access(self):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(FINANCE_ACCOUNTANT):
            raise AccessError(_('Chỉ Kế toán được phép import biểu giá và chính sách miễn giảm học phí.'))

    def _reopen_wizard(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Biểu giá / Miễn giảm Học phí'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _get_template_spec(self):
        cfg = SCHEMAS[self.target_model]
        headers = list(cfg['required']) + list(cfg['optional'])
        suffix = self.target_model.replace('tbu.', '').replace('.', '_')
        return headers, cfg['sample_rows'], suffix

    def action_download_template_xlsx(self):
        self.ensure_one()
        self._check_accountant_access()
        headers, sample_rows, suffix = self._get_template_spec()
        content = build_xlsx_template(headers, sample_rows=sample_rows, sheet_name=suffix)
        return build_template_download_action(self, f'template_{suffix}.xlsx', content)

    def action_download_template_csv(self):
        self.ensure_one()
        self._check_accountant_access()
        headers, sample_rows, suffix = self._get_template_spec()
        content = build_csv_template(headers, sample_rows=sample_rows, delimiter=self.delimiter)
        return build_template_download_action(self, f'template_{suffix}.csv', content)

    def action_reset(self):
        self.ensure_one()
        self._check_accountant_access()
        self.line_ids.unlink()
        self.write({
            'upload_file': False,
            'filename': False,
            'state': 'draft',
            'total_rows': 0,
            'valid_rows': 0,
            'created_count': 0,
            'updated_count': 0,
            'error_count': 0,
            'summary_message': False,
        })
        return self._reopen_wizard()

    def _lookup_one(self, model_name, field_name, code, label, active_test=False):
        matches = lookup_by_code(self.env, model_name, field_name, code, active_test=active_test)
        if not matches:
            raise ValidationError(_('Không tìm thấy %(label)s với mã "%(code)s".', label=label, code=code))
        if len(matches) > 1:
            raise ValidationError(_('Mã "%(code)s" của %(label)s bị trùng lặp.', code=code, label=label))
        return matches[0]

    def _import_fee_schedule_row(self, row, required, seen_codes):
        for col in required:
            if not row.get(col):
                raise ValidationError(_('Thiếu giá trị bắt buộc ở cột "%s".', col))
        code = row['code'].strip()
        if code.lower() in seen_codes:
            raise ValidationError(_('Mã biểu giá "%s" bị trùng trong tệp.', code))
        seen_codes.add(code.lower())

        unit_price = parse_float(row['unit_price_per_credit'], 'unit_price_per_credit')
        if unit_price <= 0:
            raise ValidationError(_('Đơn giá tín chỉ (unit_price_per_credit) phải lớn hơn 0.'))

        vals = {
            'code': code,
            'name': row['name'].strip(),
            'effective_from_date': parse_date(row['effective_from_date'], 'effective_from_date'),
            'unit_price_per_credit': unit_price,
        }
        if 'effective_to_date' in row:
            vals['effective_to_date'] = (
                parse_date(row['effective_to_date'], 'effective_to_date')
                if row['effective_to_date'] else False
            )
        if 'semester_code' in row:
            sem_code = row['semester_code'].strip()
            vals['semester_id'] = (
                self._lookup_one('tbu.semester', 'code', sem_code, _('Học kỳ')).id
                if sem_code else False
            )
        if 'degree_level' in row:
            deg = row['degree_level'].strip()
            if deg and deg not in VALID_DEGREE_LEVELS:
                raise ValidationError(_(
                    'Giá trị degree_level "%(val)s" không hợp lệ. Hợp lệ: %(opts)s.',
                    val=deg, opts=', '.join(sorted(VALID_DEGREE_LEVELS)),
                ))
            vals['degree_level'] = deg or False
        if 'training_type' in row:
            tt = row['training_type'].strip()
            if tt and tt not in VALID_TRAINING_TYPES:
                raise ValidationError(_(
                    'Giá trị training_type "%(val)s" không hợp lệ. Hợp lệ: %(opts)s.',
                    val=tt, opts=', '.join(sorted(VALID_TRAINING_TYPES)),
                ))
            vals['training_type'] = tt or False
        if 'retake_multiplier' in row and row['retake_multiplier'] != '':
            mult = parse_float(row['retake_multiplier'], 'retake_multiplier')
            if mult <= 0:
                raise ValidationError(_('Hệ số học lại (retake_multiplier) phải lớn hơn 0.'))
            vals['retake_multiplier'] = mult
        if 'improvement_multiplier' in row and row['improvement_multiplier'] != '':
            mult = parse_float(row['improvement_multiplier'], 'improvement_multiplier')
            if mult <= 0:
                raise ValidationError(_('Hệ số học cải thiện (improvement_multiplier) phải lớn hơn 0.'))
            vals['improvement_multiplier'] = mult
        if 'note' in row:
            vals['note'] = row['note'].strip() or False

        Schedule = self.env['tbu.tuition.fee.schedule']
        existing = lookup_by_code(self.env, 'tbu.tuition.fee.schedule', 'code', code, active_test=False)[:1]
        with self.env.cr.savepoint():
            if existing:
                if not self.update_existing:
                    raise ValidationError(_(
                        'Mã biểu giá "%s" đã tồn tại. Bật "Cập nhật bản ghi đã có" để sửa.', code,
                    ))
                update_vals = {k: v for k, v in vals.items() if k != 'code'}
                existing.write(update_vals)
                action = 'updated'
            else:
                Schedule.create(vals)
                action = 'created'
            self.env.flush_all()
        return code, action

    def _import_exemption_row(self, row, required, seen_codes):
        for col in required:
            if not row.get(col):
                raise ValidationError(_('Thiếu giá trị bắt buộc ở cột "%s".', col))
        code = row['code'].strip()
        if code.lower() in seen_codes:
            raise ValidationError(_('Mã hồ sơ miễn giảm "%s" bị trùng trong tệp.', code))
        seen_codes.add(code.lower())

        student = self._lookup_one('tbu.student', 'student_code', row['student_code'], _('Sinh viên'))
        discount_type = row['discount_type'].strip()
        if discount_type not in VALID_DISCOUNT_TYPES:
            raise ValidationError(_(
                'Giá trị discount_type "%(val)s" không hợp lệ. Hợp lệ: %(opts)s.',
                val=discount_type, opts=', '.join(sorted(VALID_DISCOUNT_TYPES)),
            ))

        vals = {
            'code': code,
            'name': row['name'].strip(),
            'student_id': student.id,
            'effective_from_date': parse_date(row['effective_from_date'], 'effective_from_date'),
            'discount_type': discount_type,
            'reason': row['reason'].strip(),
        }
        if 'semester_code' in row:
            sem_code = row['semester_code'].strip()
            vals['semester_id'] = (
                self._lookup_one('tbu.semester', 'code', sem_code, _('Học kỳ')).id
                if sem_code else False
            )
        if 'effective_to_date' in row:
            vals['effective_to_date'] = (
                parse_date(row['effective_to_date'], 'effective_to_date')
                if row['effective_to_date'] else False
            )
        if 'discount_percent' in row and row['discount_percent'] != '':
            vals['discount_percent'] = parse_float(row['discount_percent'], 'discount_percent')
        if 'discount_amount' in row and row['discount_amount'] != '':
            vals['discount_amount'] = parse_float(row['discount_amount'], 'discount_amount')
        if 'max_discount_amount' in row and row['max_discount_amount'] != '':
            vals['max_discount_amount'] = parse_float(row['max_discount_amount'], 'max_discount_amount')

        Exemption = self.env['tbu.tuition.exemption']
        existing = lookup_by_code(self.env, 'tbu.tuition.exemption', 'code', code, active_test=False)[:1]
        with self.env.cr.savepoint():
            if existing:
                if not self.update_existing:
                    raise ValidationError(_(
                        'Mã miễn giảm "%s" đã tồn tại. Bật "Cập nhật bản ghi đã có" để sửa.', code,
                    ))
                update_vals = {k: v for k, v in vals.items() if k != 'code'}
                existing.write(update_vals)
                action = 'updated'
            else:
                Exemption.create(vals)
                action = 'created'
            self.env.flush_all()
        return code, action

    def action_process(self):
        self.ensure_one()
        self._check_accountant_access()
        file_bytes = extract_binary_bytes(self.upload_file)
        if not file_bytes:
            raise ValidationError(_('Vui lòng tải lên tệp CSV hoặc Excel (.xlsx) trước khi xử lý.'))

        cfg = SCHEMAS[self.target_model]
        required = cfg['required']
        optional = cfg['optional']

        target_env = self.env[self.target_model]
        target_env.check_access('create')
        if self.update_existing:
            target_env.check_access('write')

        _header, rows = parse_tabular_file(
            file_bytes,
            filename=self.filename or '',
            delimiter=self.delimiter,
            required=required,
            optional=optional,
            allow_extra=False,
        )

        counts = Counter()
        line_vals = []
        seen_codes = set()

        with self.env.cr.savepoint() as batch_sp:
            for row_number, row, exact_len_ok in rows:
                default_key = (row.get('code') or '').strip()
                try:
                    if not exact_len_ok:
                        raise ValidationError(_('Số cột trên dòng không khớp với dòng tiêu đề.'))
                    if self.target_model == 'tbu.tuition.fee.schedule':
                        record_key, action = self._import_fee_schedule_row(row, required, seen_codes)
                    else:
                        record_key, action = self._import_exemption_row(row, required, seen_codes)
                except (IntegrityError, DataError) as err:
                    msg = target_env._sql_error_to_message(err) if hasattr(target_env, '_sql_error_to_message') else str(err)
                    line_vals.append({
                        'wizard_id': self.id,
                        'row_number': row_number,
                        'record_key': default_key,
                        'status': 'error',
                        'message': msg,
                    })
                    counts['error'] += 1
                except (ValidationError, UserError, AccessError) as err:
                    line_vals.append({
                        'wizard_id': self.id,
                        'row_number': row_number,
                        'record_key': default_key,
                        'status': 'error',
                        'message': str(err),
                    })
                    counts['error'] += 1
                else:
                    line_vals.append({
                        'wizard_id': self.id,
                        'row_number': row_number,
                        'record_key': record_key,
                        'status': 'valid' if self.dry_run else action,
                        'message': _('Hợp lệ (chưa ghi dữ liệu).') if self.dry_run else (
                            _('Đã tạo mới.') if action == 'created' else _('Đã cập nhật.')
                        ),
                    })
                    counts[action] += 1

            rolled_back = self.dry_run or bool(counts['error'])
            batch_sp.close(rollback=rolled_back)

        if rolled_back and not self.dry_run:
            for item in line_vals:
                if item['status'] in ('created', 'updated'):
                    item['status'] = 'valid'
                    item['message'] = _('Hợp lệ (đã hoàn tác do có dòng lỗi khác).')

        if counts['error']:
            summary = _(
                'Phát hiện %(err)d dòng lỗi trên %(total)d dòng. Toàn bộ thay đổi đã được hoàn tác.',
                err=counts['error'], total=len(rows),
            )
        elif self.dry_run:
            summary = _(
                'Chạy thử thành công: %(valid)d/%(total)d dòng hợp lệ (chưa ghi dữ liệu).',
                valid=len(rows), total=len(rows),
            )
        else:
            summary = _(
                'Import thành công: tạo mới %(created)d, cập nhật %(updated)d dòng.',
                created=counts['created'], updated=counts['updated'],
            )

        self.line_ids.unlink()
        self.env['tbu.finance.import.line'].create(line_vals)
        self.write({
            'state': 'done',
            'total_rows': len(rows),
            'valid_rows': len(rows) - counts['error'],
            'created_count': 0 if rolled_back else counts['created'],
            'updated_count': 0 if rolled_back else counts['updated'],
            'error_count': counts['error'],
            'summary_message': summary,
        })
        return self._reopen_wizard()


class TbuFinanceImportLine(models.TransientModel):
    _name = 'tbu.finance.import.line'
    _description = 'Chi tiết dòng Import Biểu giá / Miễn giảm Học phí'
    _order = 'row_number asc, id asc'

    wizard_id = fields.Many2one(
        'tbu.finance.import.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade',
        index=True,
    )
    row_number = fields.Integer('Dòng', readonly=True)
    record_key = fields.Char('Khóa bản ghi', readonly=True)
    status = fields.Selection(
        [
            ('valid', 'Hợp lệ'),
            ('created', 'Đã tạo'),
            ('updated', 'Đã cập nhật'),
            ('error', 'Lỗi'),
        ],
        string='Trạng thái',
        readonly=True,
    )
    message = fields.Text('Thông báo', readonly=True)
