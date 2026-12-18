import csv
import io
import json
import math
import re
from collections import Counter
from datetime import date

from psycopg2 import IntegrityError

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .academic_period import ACADEMIC_OFFICE
from .catalog_entry import CODE_PATTERN


# code and name are required for every target.
CSV_SCHEMAS = {
    'tbu.faculty': ('Khoa', '', 'short_name email phone office_location description'),
    'tbu.department': ('Bộ môn', 'faculty_code', 'description'),
    'tbu.major': (
        'Ngành đào tạo', 'faculty_code',
        'department_code degree_level training_type standard_duration_years description',
    ),
    'tbu.cohort': ('Khóa tuyển sinh', 'admission_year', 'expected_graduation_year note'),
    'tbu.admin.class': ('Lớp hành chính', 'cohort_code major_code', 'expected_size note'),
    'tbu.academic.year': ('Năm học', 'start_date end_date', ''),
    'tbu.semester': ('Học kỳ', 'academic_year_code sequence start_date end_date', 'semester_type'),
    'tbu.room': ('Phòng học', 'capacity', 'building floor room_type equipment_note'),
    'tbu.time.slot': ('Khung tiết học', 'period_number start_time end_time', 'session'),
}
FK_FIELDS = {
    'faculty_code': 'faculty_id',
    'department_code': 'department_id',
    'cohort_code': 'cohort_id',
    'major_code': 'major_id',
    'academic_year_code': 'academic_year_id',
}
BOOLEAN_VALUES = {'1': True, 'true': True, 'yes': True, '0': False, 'false': False, 'no': False}


class TbuCatalogImportWizard(models.TransientModel):
    _name = 'tbu.catalog.import.wizard'
    _description = 'Wizard Import Danh mục từ CSV'

    target_model = fields.Selection(
        [(model, schema[0]) for model, schema in CSV_SCHEMAS.items()],
        'Danh mục', required=True, default='tbu.faculty',
    )
    csv_file = fields.Binary('Tệp CSV', required=True, attachment=False)
    filename = fields.Char('Tên tệp')
    delimiter = fields.Selection([
        (',', 'Dấu phẩy (,)'), (';', 'Dấu chấm phẩy (;)'),
    ], 'Dấu phân cách', required=True, default=',')
    dry_run = fields.Boolean('Chạy thử', default=True)
    update_existing = fields.Boolean('Cập nhật bản ghi đã có', default=False)
    state = fields.Selection([
        ('draft', 'Sẵn sàng'), ('done', 'Đã kiểm tra / Import'),
    ], 'Trạng thái', required=True, default='draft')
    total_rows = fields.Integer('Tổng số dòng', readonly=True)
    valid_rows = fields.Integer('Dòng hợp lệ', readonly=True)
    created_count = fields.Integer('Đã tạo', readonly=True)
    updated_count = fields.Integer('Đã cập nhật', readonly=True)
    error_count = fields.Integer('Dòng lỗi', readonly=True)
    summary_message = fields.Text('Kết quả', readonly=True)
    line_ids = fields.One2many('tbu.catalog.import.line', 'wizard_id', string='Chi tiết', readonly=True)

    def _read_csv(self):
        model_label, extra_required, extra_optional = CSV_SCHEMAS[self.target_model]
        required = {'code', 'name', *extra_required.split()}
        allowed = required | {'active', *extra_optional.split()}
        try:
            content = self.csv_file.content.decode('utf-8-sig')
        except UnicodeDecodeError as error:
            raise ValidationError(_('Tệp CSV phải dùng mã hóa UTF-8.')) from error
        if not content.strip() or '\x00' in content:
            raise ValidationError(_('Tệp CSV rỗng hoặc chứa ký tự không hợp lệ.'))

        reader = csv.reader(io.StringIO(content, newline=''), delimiter=self.delimiter, strict=True)
        try:
            header = [name.strip() for name in next(reader)]
            missing = required - set(header)
            unknown = set(header) - allowed
            if missing:
                raise ValidationError(_('Thiếu cột CSV bắt buộc cho %(model)s: %(columns)s.',
                                        model=model_label, columns=', '.join(sorted(missing))))
            if unknown or len(set(header)) != len(header):
                raise ValidationError(_('Header CSV có cột không được hỗ trợ, cột rỗng hoặc cột trùng.'))
            rows = []
            while True:
                row_number = reader.line_num + 1
                row = next(reader, None)
                if row is None:
                    break
                if row:
                    rows.append((row_number, dict(zip(header, row)), len(row) == len(header)))
        except csv.Error as error:
            raise ValidationError(_('Tệp CSV sai cú pháp gần dòng %s.', reader.line_num)) from error
        if not rows:
            raise ValidationError(_('Tệp CSV không có dòng dữ liệu.'))
        return required, rows

    @api.model
    def _find_code(self, model, code):
        # An underscore in a catalog code is literal, while ILIKE treats it as a wildcard.
        candidates = model.with_context(active_test=False).search([
            ('code', '=ilike', code.replace('_', r'\_')),
        ])
        return candidates.filtered(lambda record: record.code.lower() == code.lower())[:1]

    def _convert_value(self, target, column, value):
        field_name = FK_FIELDS.get(column, column)
        field = target._fields[field_name]
        if not value:
            return False
        if column in FK_FIELDS:
            if not CODE_PATTERN.fullmatch(value):
                raise ValidationError(_('Mã tham chiếu không hợp lệ ở cột %s.', column))
            record = self._find_code(self.env[field.comodel_name], value)
            if not record:
                raise ValidationError(_('Không tìm thấy mã tham chiếu %(code)s ở cột %(column)s.',
                                        code=value, column=column))
            return record.id
        if field.type == 'selection':
            if value not in dict(field.selection):
                raise ValidationError(_('Giá trị lựa chọn không hợp lệ ở cột %s.', column))
        elif field.type == 'integer':
            if not re.fullmatch(r'[+-]?[0-9]{1,10}', value) or not -(2**31) <= int(value) < 2**31:
                raise ValidationError(_('Cột %s phải là số nguyên hợp lệ.', column))
            return int(value)
        elif field.type == 'float':
            try:
                number = float(value)
                if math.isfinite(number):
                    return number
            except ValueError:
                pass
            raise ValidationError(_('Cột %s phải là số hữu hạn.', column))
        elif field.type == 'boolean':
            if value.lower() not in BOOLEAN_VALUES:
                raise ValidationError(_('Cột %s nhận true/false, yes/no hoặc 1/0.', column))
            return BOOLEAN_VALUES[value.lower()]
        elif field.type == 'date':
            try:
                if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
                    return date.fromisoformat(value)
            except ValueError:
                pass
            raise ValidationError(_('Cột %s phải là ngày hợp lệ có định dạng YYYY-MM-DD.', column))
        return value

    def _import_row(self, target, required, row, correct_width, seen_codes):
        if not correct_width:
            raise ValidationError(_('Số cột trên dòng khác với header CSV.'))
        row = {column: value.strip() for column, value in row.items()}
        missing = {column for column in required if not row[column]}
        if missing:
            raise ValidationError(_('Thiếu dữ liệu bắt buộc: %s', ', '.join(sorted(missing))))
        code = row['code']
        if not CODE_PATTERN.fullmatch(code):
            raise ValidationError(_('Mã chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))
        if code.lower() in seen_codes:
            raise ValidationError(_('Mã %s bị trùng trong cùng tệp CSV.', code))
        seen_codes.add(code.lower())
        vals = {
            FK_FIELDS.get(column, column): self._convert_value(target, column, value)
            for column, value in row.items()
        }
        with self.env.cr.savepoint():
            record = self._find_code(target, code)
            if record:
                if not self.update_existing:
                    raise ValidationError(_('Mã %s đã tồn tại. Bật cập nhật để sửa bản ghi.', code))
                vals.pop('code')
                record.write(vals)
                action = 'update'
            else:
                target.create(vals)
                action = 'create'
            self.env.flush_all()
        return action

    def action_run_import(self):
        self.ensure_one()
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(ACADEMIC_OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được import danh mục.'))
        target = self.env[self.target_model].with_context({})
        target.check_access('create')
        if self.update_existing:
            target.check_access('write')
        required, rows = self._read_csv()
        self.lock_for_update(allow_referencing=True)
        counts = Counter()
        lines = []
        seen_codes = set()
        with self.env.cr.savepoint():
            with self.env.cr.savepoint() as import_batch:
                for number, row, correct_width in rows:
                    line = {
                        'wizard_id': self.id,
                        'row_number': number,
                        'record_code': row.get('code', '').strip(),
                        'raw_payload': json.dumps(row, ensure_ascii=False)[:500],
                    }
                    try:
                        action = self._import_row(target, required, row, correct_width, seen_codes)
                    except IntegrityError as error:
                        line.update(status='error', message=target._sql_error_to_message(error))
                        counts['error'] += 1
                    except (ValidationError, UserError) as error:
                        line.update(status='error', message=str(error))
                        counts['error'] += 1
                    else:
                        line.update(status='ok', action_taken=action, message=_('Dòng hợp lệ.'))
                        counts[action] += 1
                    lines.append(line)
                rolled_back = self.dry_run or bool(counts['error'])
                import_batch.close(rollback=rolled_back)

            if counts['error']:
                summary = _('Có dòng lỗi. Toàn bộ thay đổi danh mục đã được hoàn tác.')
            elif self.dry_run:
                summary = _('Chạy thử thành công. Dữ liệu danh mục chưa được lưu.')
            else:
                summary = _('Đã import danh mục thành công.')
            self.line_ids.unlink()
            self.env['tbu.catalog.import.line'].create(lines)
            self.write({
                'state': 'done',
                'total_rows': len(rows),
                'valid_rows': len(rows) - counts['error'],
                'created_count': 0 if rolled_back else counts['create'],
                'updated_count': 0 if rolled_back else counts['update'],
                'error_count': counts['error'],
                'summary_message': summary,
            })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import CSV Danh mục'),
            'res_model': self._name,
            'res_id': self.id,
            'views': [(self.env.ref('tbu_catalog.view_tbu_catalog_import_wizard_form').id, 'form')],
            'target': 'new',
        }


class TbuCatalogImportLine(models.TransientModel):
    _name = 'tbu.catalog.import.line'
    _description = 'Dòng kết quả Import CSV'
    _order = 'row_number asc, id asc'

    wizard_id = fields.Many2one(
        'tbu.catalog.import.wizard', string='Phiên import', required=True, index=True, ondelete='cascade',
    )
    row_number = fields.Integer('Dòng', required=True)
    record_code = fields.Char('Mã')
    status = fields.Selection([
        ('ok', 'Hợp lệ / Thành công'), ('error', 'Lỗi'),
    ], 'Trạng thái', required=True)
    action_taken = fields.Selection([
        ('create', 'Tạo mới'), ('update', 'Cập nhật'), ('none', 'Bỏ qua / Lỗi'),
    ], 'Thao tác', default='none')
    message = fields.Text('Thông báo')
    raw_payload = fields.Text('Dữ liệu đầu vào')
