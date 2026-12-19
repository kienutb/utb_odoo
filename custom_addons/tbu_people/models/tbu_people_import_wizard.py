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
    parse_tabular_file,
)


ACADEMIC_OFFICE = 'tbu_base.group_tbu_academic_office'

PEOPLE_IMPORT_SCHEMAS = {
    'tbu.student': {
        'label': 'Hồ sơ Sinh viên',
        'filename_prefix': 'mau_import_sinh_vien',
        'sheet_name': 'SinhVien',
        'required': ('student_code', 'name', 'cohort_code', 'major_code'),
        'optional': (
            'admin_class_code',
            'gender',
            'date_of_birth',
            'email',
            'phone',
            'admission_date',
            'address',
            'academic_status',
        ),
        'sample_rows': [
            (
                'SV2026001',
                'Nguyễn Văn An',
                'K2026',
                'CNTT',
                'CNTT-K2026-01',
                'male',
                '2008-05-15',
                'sv2026001@tbu.edu.vn',
                '0901234567',
                '2026-09-05',
                'TP. Thái Bình',
                'studying',
            ),
        ],
    },
    'tbu.lecturer': {
        'label': 'Hồ sơ Giảng viên',
        'filename_prefix': 'mau_import_giang_vien',
        'sheet_name': 'GiangVien',
        'required': ('lecturer_code', 'name', 'faculty_code'),
        'optional': (
            'department_code',
            'academic_title',
            'degree',
            'lecturer_type',
            'email',
            'phone',
            'employment_status',
        ),
        'sample_rows': [
            (
                'GV001',
                'TS. Trần Thị Bình',
                'CNTT',
                'KHMT',
                'none',
                'doctor',
                'full_time',
                'binh.tt@tbu.edu.vn',
                '0912345678',
                'active',
            ),
        ],
    },
}


class TbuPeopleImportWizard(models.TransientModel):
    _name = 'tbu.people.import.wizard'
    _description = 'Wizard Import Hồ sơ Sinh viên / Giảng viên (CSV/XLSX)'

    target_model = fields.Selection([
        ('tbu.student', 'Hồ sơ Sinh viên'),
        ('tbu.lecturer', 'Hồ sơ Giảng viên'),
    ], string='Đối tượng import', required=True, default='tbu.student')
    template_file = fields.Binary('Tệp mẫu', attachment=False, readonly=True)
    template_filename = fields.Char('Tên tệp mẫu', readonly=True)
    upload_file = fields.Binary('Tệp CSV / Excel (.xlsx)', attachment=False)
    filename = fields.Char('Tên tệp')
    delimiter = fields.Selection([
        (',', 'Dấu phẩy (,)'),
        (';', 'Dấu chấm phẩy (;)'),
    ], string='Dấu phân cách', required=True, default=',')
    dry_run = fields.Boolean('Chạy thử (Dry-run)', default=True)
    update_existing = fields.Boolean('Cập nhật bản ghi đã có', default=False)
    state = fields.Selection([
        ('draft', 'Sẵn sàng'),
        ('done', 'Hoàn tất'),
    ], string='Trạng thái', required=True, default='draft', readonly=True)
    total_rows = fields.Integer('Tổng số dòng', readonly=True)
    valid_rows = fields.Integer('Dòng hợp lệ', readonly=True)
    created_count = fields.Integer('Đã tạo', readonly=True)
    updated_count = fields.Integer('Đã cập nhật', readonly=True)
    error_count = fields.Integer('Dòng lỗi', readonly=True)
    summary_message = fields.Text('Kết quả', readonly=True)
    line_ids = fields.One2many(
        'tbu.people.import.line', 'wizard_id', string='Chi tiết từng dòng', readonly=True,
    )

    def _check_import_access(self, check_target=False):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(ACADEMIC_OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được phép import hồ sơ sinh viên/giảng viên.'))
        if check_target:
            target = self.env[self.target_model]
            target.check_access('create')
            if self.update_existing:
                target.check_access('write')

    def _reopen_action(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Hồ sơ Sinh viên / Giảng viên'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_download_template_xlsx(self):
        self.ensure_one()
        self._check_import_access(check_target=False)
        schema = PEOPLE_IMPORT_SCHEMAS[self.target_model]
        headers = (*schema['required'], *schema['optional'])
        content = build_xlsx_template(
            headers=headers,
            sample_rows=schema['sample_rows'],
            sheet_name=schema['sheet_name'],
        )
        filename = f"{schema['filename_prefix']}.xlsx"
        return build_template_download_action(self, filename, content)

    def action_download_template_csv(self):
        self.ensure_one()
        self._check_import_access(check_target=False)
        schema = PEOPLE_IMPORT_SCHEMAS[self.target_model]
        headers = (*schema['required'], *schema['optional'])
        content = build_csv_template(
            headers=headers,
            sample_rows=schema['sample_rows'],
            delimiter=self.delimiter,
        )
        filename = f"{schema['filename_prefix']}.csv"
        return build_template_download_action(self, filename, content)

    def action_reset(self):
        self.ensure_one()
        self._check_import_access(check_target=False)
        self.line_ids.unlink()
        self.write({
            'state': 'draft',
            'total_rows': 0,
            'valid_rows': 0,
            'created_count': 0,
            'updated_count': 0,
            'error_count': 0,
            'summary_message': False,
        })
        return self._reopen_action()

    def _validate_selection(self, model_env, field_name, value, column_label):
        selection = model_env._fields[field_name]._description_selection(self.env)
        valid_keys = {key for key, _label in selection}
        if value not in valid_keys:
            allowed = ', '.join(sorted(valid_keys))
            raise ValidationError(
                _("Giá trị '%(value)s' không hợp lệ cho cột '%(col)s'. Hợp lệ: %(allowed)s.",
                  value=value, col=column_label, allowed=allowed)
            )
        return value

    def _lookup_required(self, model_name, field_name, code, column_label, domain=None):
        record = lookup_by_code(self.env, model_name, field_name, code, active_test=False, domain=domain)[:1]
        if not record:
            raise ValidationError(
                _("Không tìm thấy bản ghi '%(code)s' cho cột '%(col)s'.", code=code, col=column_label)
            )
        return record

    def _prepare_student_vals(self, row):
        target = self.env['tbu.student']
        cohort = self._lookup_required('tbu.cohort', 'code', row['cohort_code'], 'cohort_code')
        major = self._lookup_required('tbu.major', 'code', row['major_code'], 'major_code')
        vals = {
            'student_code': row['student_code'],
            'name': row['name'],
            'cohort_id': cohort.id,
            'major_id': major.id,
        }
        if row.get('admin_class_code'):
            admin_class = self._lookup_required(
                'tbu.admin.class', 'code', row['admin_class_code'], 'admin_class_code',
            )
            vals['admin_class_id'] = admin_class.id
        if row.get('gender'):
            vals['gender'] = self._validate_selection(target, 'gender', row['gender'], 'gender')
        if row.get('date_of_birth'):
            vals['date_of_birth'] = parse_date(row['date_of_birth'], 'date_of_birth')
        if row.get('email'):
            vals['school_email'] = row['email']
        if row.get('phone'):
            vals['personal_phone'] = row['phone']
        if row.get('admission_date'):
            vals['admission_date'] = parse_date(row['admission_date'], 'admission_date')
        if row.get('address'):
            vals['current_address'] = row['address']
        if row.get('academic_status'):
            vals['academic_status'] = self._validate_selection(
                target, 'academic_status', row['academic_status'], 'academic_status',
            )
        return vals

    def _prepare_lecturer_vals(self, row):
        target = self.env['tbu.lecturer']
        faculty = self._lookup_required('tbu.faculty', 'code', row['faculty_code'], 'faculty_code')
        vals = {
            'lecturer_code': row['lecturer_code'],
            'name': row['name'],
            'faculty_id': faculty.id,
        }
        if row.get('department_code'):
            department = self._lookup_required(
                'tbu.department', 'code', row['department_code'], 'department_code',
            )
            vals['department_id'] = department.id
        if row.get('academic_title'):
            vals['academic_title'] = self._validate_selection(
                target, 'academic_title', row['academic_title'], 'academic_title',
            )
        if row.get('degree'):
            vals['degree'] = self._validate_selection(target, 'degree', row['degree'], 'degree')
        if row.get('lecturer_type'):
            vals['lecturer_type'] = self._validate_selection(
                target, 'lecturer_type', row['lecturer_type'], 'lecturer_type',
            )
        if row.get('email'):
            vals['work_email'] = row['email']
        if row.get('phone'):
            vals['work_phone'] = row['phone']
        if row.get('employment_status'):
            vals['employment_status'] = self._validate_selection(
                target, 'employment_status', row['employment_status'], 'employment_status',
            )
        return vals

    def _process_single_row(self, row, required, exact_len_ok, seen_keys):
        if not exact_len_ok:
            raise ValidationError(_('Số cột trên dòng không khớp với dòng tiêu đề.'))
        missing = [col for col in required if not row.get(col)]
        if missing:
            raise ValidationError(_('Thiếu dữ liệu bắt buộc: %s', ', '.join(missing)))

        if self.target_model == 'tbu.student':
            code = row['student_code']
            key_lower = code.lower()
            if key_lower in seen_keys:
                raise ValidationError(_('Mã sinh viên %s bị trùng lặp trong tệp.', code))
            seen_keys.add(key_lower)
            vals = self._prepare_student_vals(row)
            existing = lookup_by_code(
                self.env, 'tbu.student', 'student_code', code, active_test=False,
            )[:1]
            target = self.env['tbu.student']
            code_field = 'student_code'
        else:
            code = row['lecturer_code']
            key_lower = code.lower()
            if key_lower in seen_keys:
                raise ValidationError(_('Mã giảng viên %s bị trùng lặp trong tệp.', code))
            seen_keys.add(key_lower)
            vals = self._prepare_lecturer_vals(row)
            existing = lookup_by_code(
                self.env, 'tbu.lecturer', 'lecturer_code', code, active_test=False,
            )[:1]
            target = self.env['tbu.lecturer']
            code_field = 'lecturer_code'

        if existing:
            if not self.update_existing:
                raise ValidationError(_('Mã %s đã tồn tại. Bật "Cập nhật bản ghi đã có" để sửa.', code))
            vals.pop(code_field, None)
            existing.write(vals)
            return code, 'updated', _('Đã cập nhật bản ghi %s.', code)
        target.create(vals)
        return code, 'created', _('Đã tạo mới bản ghi %s.', code)

    def action_process(self):
        self.ensure_one()
        self._check_import_access(check_target=True)
        if not self.upload_file:
            raise ValidationError(_('Vui lòng tải lên tệp CSV hoặc Excel (.xlsx) trước khi xử lý.'))

        schema = PEOPLE_IMPORT_SCHEMAS[self.target_model]
        file_bytes = extract_binary_bytes(self.upload_file)
        _header, rows = parse_tabular_file(
            file_bytes=file_bytes,
            filename=self.filename or '',
            delimiter=self.delimiter,
            required=schema['required'],
            optional=schema['optional'],
            allow_extra=False,
        )

        target = self.env[self.target_model]
        code_col = 'student_code' if self.target_model == 'tbu.student' else 'lecturer_code'
        seen_keys = set()
        line_vals = []
        valid_count = 0
        created_count = 0
        updated_count = 0
        error_count = 0

        for row_number, row, exact_len_ok in rows:
            record_key = (row.get(code_col) or '').strip()
            try:
                with self.env.cr.savepoint() as sp:
                    record_key, outcome, msg = self._process_single_row(
                        row, schema['required'], exact_len_ok, seen_keys,
                    )
                    self.env.flush_all()
                    if self.dry_run:
                        sp.close(rollback=True)
            except (IntegrityError, DataError) as err:
                error_count += 1
                msg = target._sql_error_to_message(err) if isinstance(err, IntegrityError) else str(err)
                line_vals.append({
                    'wizard_id': self.id,
                    'row_number': row_number,
                    'record_key': record_key,
                    'status': 'error',
                    'message': msg,
                })
            except (ValidationError, UserError) as err:
                error_count += 1
                line_vals.append({
                    'wizard_id': self.id,
                    'row_number': row_number,
                    'record_key': record_key,
                    'status': 'error',
                    'message': str(err),
                })
            else:
                valid_count += 1
                if self.dry_run:
                    status = 'valid'
                    action_label = _('sẽ tạo mới') if outcome == 'created' else _('sẽ cập nhật')
                    msg = _('Dòng hợp lệ (%s).', action_label)
                else:
                    status = outcome
                    if outcome == 'created':
                        created_count += 1
                    else:
                        updated_count += 1
                line_vals.append({
                    'wizard_id': self.id,
                    'row_number': row_number,
                    'record_key': record_key,
                    'status': status,
                    'message': msg,
                })

        self.line_ids.unlink()
        self.env['tbu.people.import.line'].create(line_vals)

        if self.dry_run:
            summary = _(
                'Chạy thử hoàn tất: %(total)s dòng (%(valid)s hợp lệ, %(err)s lỗi). Dữ liệu chưa được lưu.',
                total=len(rows), valid=valid_count, err=error_count,
            )
        else:
            summary = _(
                'Import hoàn tất: %(total)s dòng (%(created)s tạo mới, %(updated)s cập nhật, %(err)s lỗi).',
                total=len(rows), created=created_count, updated=updated_count, err=error_count,
            )

        self.write({
            'state': 'done',
            'total_rows': len(rows),
            'valid_rows': valid_count,
            'created_count': created_count,
            'updated_count': updated_count,
            'error_count': error_count,
            'summary_message': summary,
        })
        return self._reopen_action()


class TbuPeopleImportLine(models.TransientModel):
    _name = 'tbu.people.import.line'
    _description = 'Dòng kết quả Import Hồ sơ Sinh viên / Giảng viên'
    _order = 'row_number asc, id asc'

    wizard_id = fields.Many2one(
        'tbu.people.import.wizard', string='Phiên import', required=True, index=True, ondelete='cascade',
    )
    row_number = fields.Integer('Dòng', required=True)
    record_key = fields.Char('Khóa bản ghi')
    status = fields.Selection([
        ('valid', 'Hợp lệ'),
        ('created', 'Đã tạo'),
        ('updated', 'Đã cập nhật'),
        ('error', 'Lỗi'),
    ], string='Trạng thái', required=True)
    message = fields.Text('Thông báo')
