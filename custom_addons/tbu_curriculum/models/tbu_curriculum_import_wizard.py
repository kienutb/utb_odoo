from psycopg2 import DataError, IntegrityError

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_template_download_action,
    build_xlsx_template,
    extract_binary_bytes,
    lookup_by_code,
    parse_bool,
    parse_float,
    parse_int,
    parse_tabular_file,
)


ACADEMIC_OFFICE = 'tbu_base.group_tbu_academic_office'

CURRICULUM_IMPORT_SCHEMAS = {
    'tbu.course': {
        'label': 'Học phần',
        'filename_prefix': 'mau_import_hoc_phan',
        'sheet_name': 'HocPhan',
        'required': ('code', 'name', 'credits', 'faculty_code'),
        'optional': (
            'english_name',
            'department_code',
            'theory_hours',
            'practice_hours',
            'lab_hours',
            'is_shared',
            'description',
        ),
        'sample_rows': [
            (
                'CS101',
                'Nhập môn Lập trình',
                3,
                'CNTT',
                'Introduction to Programming',
                'KHMT',
                30,
                30,
                0,
                '0',
                'Học phần cơ sở ngành CNTT',
            ),
        ],
    },
    'tbu.course.prerequisite': {
        'label': 'Điều kiện học phần',
        'filename_prefix': 'mau_import_dieu_kien_hp',
        'sheet_name': 'DieuKienHP',
        'required': ('course_code', 'required_course_code', 'relation_type'),
        'optional': ('min_grade_note', 'rule_param_code'),
        'sample_rows': [
            ('CS102', 'CS101', 'prerequisite', 'D', ''),
        ],
    },
    'tbu.curriculum.line': {
        'label': 'Chi tiết Chương trình đào tạo (Nháp)',
        'filename_prefix': 'mau_import_ctdt_chi_tiet',
        'sheet_name': 'CTDT_ChiTiet',
        'required': ('curriculum_code', 'group_code', 'course_code'),
        'optional': ('recommended_semester', 'is_mandatory', 'credits_snapshot', 'sequence', 'note'),
        'sample_rows': [
            ('CTDT-CNTT-K2026', 'CSN', 'CS101', 1, '1', 3, 10, ''),
        ],
    },
}


class TbuCurriculumImportWizard(models.TransientModel):
    _name = 'tbu.curriculum.import.wizard'
    _description = 'Wizard Import Học phần / Điều kiện HP / Chi tiết CTĐT (CSV/XLSX)'

    target_model = fields.Selection([
        ('tbu.course', 'Học phần'),
        ('tbu.course.prerequisite', 'Điều kiện học phần'),
        ('tbu.curriculum.line', 'Chi tiết Chương trình đào tạo (Nháp)'),
    ], string='Đối tượng import', required=True, default='tbu.course')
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
        'tbu.curriculum.import.line', 'wizard_id', string='Chi tiết từng dòng', readonly=True,
    )

    def _check_import_access(self, check_target=False):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(ACADEMIC_OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được phép import học phần và chương trình đào tạo.'))
        if check_target:
            target = self.env[self.target_model]
            target.check_access('create')
            if self.update_existing:
                target.check_access('write')

    def _reopen_action(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Học phần / CTĐT'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_download_template_xlsx(self):
        self.ensure_one()
        self._check_import_access(check_target=False)
        schema = CURRICULUM_IMPORT_SCHEMAS[self.target_model]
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
        schema = CURRICULUM_IMPORT_SCHEMAS[self.target_model]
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

    def _row_key(self, row):
        if self.target_model == 'tbu.course':
            return (row.get('code') or '').strip()
        if self.target_model == 'tbu.course.prerequisite':
            left = (row.get('course_code') or '').strip()
            right = (row.get('required_course_code') or '').strip()
            return f'{left} <- {right}' if (left or right) else ''
        curr = (row.get('curriculum_code') or '').strip()
        course = (row.get('course_code') or '').strip()
        return f'{curr}:{course}' if (curr or course) else ''

    def _process_course_row(self, row, seen_keys):
        code = row['code']
        key_lower = code.lower()
        if key_lower in seen_keys:
            raise ValidationError(_('Mã học phần %s bị trùng lặp trong tệp.', code))
        seen_keys.add(key_lower)

        faculty = self._lookup_required('tbu.faculty', 'code', row['faculty_code'], 'faculty_code')
        vals = {
            'code': code,
            'name': row['name'],
            'credits': parse_float(row['credits'], 'credits'),
            'faculty_id': faculty.id,
        }
        if row.get('english_name'):
            vals['english_name'] = row['english_name']
        if row.get('department_code'):
            dept = self._lookup_required('tbu.department', 'code', row['department_code'], 'department_code')
            vals['department_id'] = dept.id
        for int_col in ('theory_hours', 'practice_hours', 'lab_hours'):
            if row.get(int_col):
                vals[int_col] = parse_int(row[int_col], int_col)
        if row.get('is_shared'):
            vals['is_shared'] = parse_bool(row['is_shared'], 'is_shared')
        if row.get('description'):
            vals['description'] = row['description']

        target = self.env['tbu.course']
        existing = lookup_by_code(self.env, 'tbu.course', 'code', code, active_test=False)[:1]
        if existing:
            if not self.update_existing:
                raise ValidationError(_('Mã học phần %s đã tồn tại. Bật "Cập nhật bản ghi đã có" để sửa.', code))
            vals.pop('code', None)
            existing.write(vals)
            return code, 'updated', _('Đã cập nhật học phần %s.', code)
        target.create(vals)
        return code, 'created', _('Đã tạo mới học phần %s.', code)

    def _process_prerequisite_row(self, row, seen_keys):
        course_code = row['course_code']
        required_code = row['required_course_code']
        pair_key = (course_code.lower(), required_code.lower())
        if pair_key in seen_keys:
            raise ValidationError(
                _('Cặp điều kiện học phần (%s <- %s) bị trùng lặp trong tệp.', course_code, required_code)
            )
        seen_keys.add(pair_key)

        course = self._lookup_required('tbu.course', 'code', course_code, 'course_code')
        required_course = self._lookup_required('tbu.course', 'code', required_code, 'required_course_code')
        target = self.env['tbu.course.prerequisite']
        vals = {
            'course_id': course.id,
            'required_course_id': required_course.id,
            'relation_type': self._validate_selection(
                target, 'relation_type', row['relation_type'], 'relation_type',
            ),
        }
        if row.get('min_grade_note'):
            vals['min_grade_note'] = row['min_grade_note']
        if row.get('rule_param_code'):
            vals['rule_param_code'] = row['rule_param_code']

        record_key = f'{course.code} <- {required_course.code}'
        existing = target.search([
            ('course_id', '=', course.id),
            ('required_course_id', '=', required_course.id),
            ('active', '=', True),
        ], limit=1)
        if existing:
            if not self.update_existing:
                raise ValidationError(
                    _('Điều kiện %s đã tồn tại. Bật "Cập nhật bản ghi đã có" để sửa.', record_key)
                )
            vals.pop('course_id', None)
            vals.pop('required_course_id', None)
            existing.write(vals)
            return record_key, 'updated', _('Đã cập nhật điều kiện %s.', record_key)
        target.create(vals)
        return record_key, 'created', _('Đã tạo mới điều kiện %s.', record_key)

    def _process_curriculum_line_row(self, row, seen_keys):
        curriculum_code = row['curriculum_code']
        group_code = row['group_code']
        course_code = row['course_code']
        pair_key = (curriculum_code.lower(), course_code.lower())
        if pair_key in seen_keys:
            raise ValidationError(
                _('Học phần %s bị trùng lặp trong cùng Chương trình đào tạo %s.', course_code, curriculum_code)
            )
        seen_keys.add(pair_key)

        curriculum = self._lookup_required('tbu.curriculum', 'code', curriculum_code, 'curriculum_code')
        group = self._lookup_required(
            'tbu.curriculum.group',
            'code',
            group_code,
            'group_code',
            domain=[('curriculum_id', '=', curriculum.id)],
        )
        course = self._lookup_required('tbu.course', 'code', course_code, 'course_code')

        vals = {
            'curriculum_id': curriculum.id,
            'group_id': group.id,
            'course_id': course.id,
        }
        if row.get('recommended_semester'):
            vals['recommended_semester'] = parse_int(row['recommended_semester'], 'recommended_semester')
        if row.get('is_mandatory'):
            vals['is_mandatory'] = parse_bool(row['is_mandatory'], 'is_mandatory')
        if row.get('credits_snapshot'):
            vals['credits_snapshot'] = parse_float(row['credits_snapshot'], 'credits_snapshot')
        if row.get('sequence'):
            vals['sequence'] = parse_int(row['sequence'], 'sequence')
        if row.get('note'):
            vals['note'] = row['note']

        record_key = f'{curriculum.code}:{course.code}'
        target = self.env['tbu.curriculum.line']
        existing = target.search([
            ('curriculum_id', '=', curriculum.id),
            ('course_id', '=', course.id),
        ], limit=1)
        if existing:
            if not self.update_existing:
                raise ValidationError(
                    _('Dòng CTĐT %s đã tồn tại. Bật "Cập nhật bản ghi đã có" để sửa.', record_key)
                )
            vals.pop('curriculum_id', None)
            vals.pop('course_id', None)
            existing.write(vals)
            return record_key, 'updated', _('Đã cập nhật dòng CTĐT %s.', record_key)
        target.create(vals)
        return record_key, 'created', _('Đã tạo mới dòng CTĐT %s.', record_key)

    def _process_single_row(self, row, required, exact_len_ok, seen_keys):
        if not exact_len_ok:
            raise ValidationError(_('Số cột trên dòng không khớp với dòng tiêu đề.'))
        missing = [col for col in required if not row.get(col)]
        if missing:
            raise ValidationError(_('Thiếu dữ liệu bắt buộc: %s', ', '.join(missing)))

        if self.target_model == 'tbu.course':
            return self._process_course_row(row, seen_keys)
        if self.target_model == 'tbu.course.prerequisite':
            return self._process_prerequisite_row(row, seen_keys)
        return self._process_curriculum_line_row(row, seen_keys)

    def action_process(self):
        self.ensure_one()
        self._check_import_access(check_target=True)
        if not self.upload_file:
            raise ValidationError(_('Vui lòng tải lên tệp CSV hoặc Excel (.xlsx) trước khi xử lý.'))

        schema = CURRICULUM_IMPORT_SCHEMAS[self.target_model]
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
        seen_keys = set()
        line_vals = []
        valid_count = 0
        created_count = 0
        updated_count = 0
        error_count = 0

        for row_number, row, exact_len_ok in rows:
            record_key = self._row_key(row)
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
        self.env['tbu.curriculum.import.line'].create(line_vals)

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


class TbuCurriculumImportLine(models.TransientModel):
    _name = 'tbu.curriculum.import.line'
    _description = 'Dòng kết quả Import Học phần / CTĐT'
    _order = 'row_number asc, id asc'

    wizard_id = fields.Many2one(
        'tbu.curriculum.import.wizard', string='Phiên import', required=True, index=True, ondelete='cascade',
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
