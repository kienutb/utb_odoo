import csv
import io
import json

from psycopg2 import DataError, IntegrityError

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .tbu_academic_record import OFFICE, SOURCES


REQUIRED = {'student_code', 'course_code', 'semester_code', 'is_passed'}
OPTIONAL = {'attempt_number', 'revision', 'source_type', 'score_10', 'letter_grade',
            'score_4', 'credits_snapshot', 'external_ref', 'note'}
LOOKUPS = {
    'student_code': ('tbu.student', 'student_code', 'student_id'),
    'course_code': ('tbu.course', 'code', 'course_id'),
    'semester_code': ('tbu.semester', 'code', 'semester_id'),
}
BOOLEAN_VALUES = {'1': True, 'true': True, 'yes': True, '0': False, 'false': False, 'no': False}


class TbuRecordImportWizard(models.TransientModel):
    _name = 'tbu.record.import.wizard'
    _description = 'Import kết quả học tập từ CSV'

    csv_file = fields.Binary('Tệp CSV', required=True, attachment=False)
    filename = fields.Char('Tên tệp')
    delimiter = fields.Selection([(',', 'Dấu phẩy (,)'), (';', 'Dấu chấm phẩy (;)')],
                                 'Dấu phân cách', required=True, default=',')
    dry_run = fields.Boolean('Chạy thử', default=True)
    publish_immediately = fields.Boolean('Công bố ngay', default=True)
    default_source_type = fields.Selection(SOURCES[:2], 'Nguồn mặc định', required=True, default='historical_import')
    state = fields.Selection([('draft', 'Sẵn sàng'), ('done', 'Đã kiểm tra / Import')],
                             'Trạng thái', required=True, default='draft', readonly=True)
    total_rows = fields.Integer('Tổng số dòng', readonly=True)
    valid_rows = fields.Integer('Dòng hợp lệ', readonly=True)
    created_count = fields.Integer('Đã tạo', readonly=True)
    error_count = fields.Integer('Dòng lỗi', readonly=True)
    summary_message = fields.Text('Kết quả', readonly=True)
    line_ids = fields.One2many('tbu.record.import.line', 'wizard_id', string='Đối soát', readonly=True)

    def _read_csv(self):
        try:
            content = self.csv_file.content.decode('utf-8-sig')
        except UnicodeDecodeError as error:
            raise ValidationError(_('Tệp CSV phải dùng mã hóa UTF-8.')) from error
        if not content.strip() or '\x00' in content:
            raise ValidationError(_('Tệp CSV rỗng hoặc không hợp lệ.'))
        reader = csv.reader(io.StringIO(content, newline=''), delimiter=self.delimiter, strict=True)
        try:
            header = [column.strip() for column in next(reader)]
            if REQUIRED - set(header):
                raise ValidationError(_('Thiếu cột bắt buộc: %s', ', '.join(sorted(REQUIRED - set(header)))))
            if set(header) - REQUIRED - OPTIONAL or len(header) != len(set(header)):
                raise ValidationError(_('Tệp CSV có cột trùng hoặc cột không được hỗ trợ.'))
            rows = []
            while True:
                number = reader.line_num + 1
                raw = next(reader, None)
                if raw is None:
                    break
                if raw:
                    rows.append((number, dict(zip(header, raw)), len(raw) == len(header)))
        except csv.Error as error:
            raise ValidationError(_('Sai cú pháp CSV gần dòng %s.', reader.line_num)) from error
        if not rows:
            raise ValidationError(_('Tệp CSV không có dòng dữ liệu.'))
        return rows

    def _parse_row(self, row):
        vals = {}
        for column in REQUIRED:
            if not row.get(column):
                raise ValidationError(_('Thiếu dữ liệu: %s', column))
        for column, (model, field, key) in LOOKUPS.items():
            code = row[column]
            # ILIKE treats underscores as wildcards. The final comparison also requires an exact code.
            escaped = code.replace('\\', '\\\\').replace('%', r'\%').replace('_', r'\_')
            matches = self.env[model].with_context(active_test=False).search([(field, '=ilike', escaped)])
            found = matches.filtered(lambda record: record[field].lower() == code.lower())[:1]
            if not found:
                raise ValidationError(_('Không tìm thấy %(column)s có mã %(code)s.', column=column, code=code))
            vals[key] = found.id
        try:
            vals['is_passed'] = BOOLEAN_VALUES[row['is_passed'].lower()]
        except KeyError as error:
            raise ValidationError(_('Cột is_passed phải là true/false, yes/no hoặc 1/0.')) from error
        for column in ('attempt_number', 'revision', 'score_10', 'score_4', 'credits_snapshot'):
            if row.get(column):
                try:
                    vals[column] = int(row[column]) if column in ('attempt_number', 'revision') else float(row[column])
                except ValueError as error:
                    raise ValidationError(_('Giá trị số không hợp lệ ở cột %s.', column)) from error
        vals['source_type'] = row.get('source_type') or self.default_source_type
        if vals['source_type'] not in dict(SOURCES):
            raise ValidationError(_('Nguồn kết quả không hợp lệ.'))
        for column in ('letter_grade', 'external_ref', 'note'):
            if row.get(column):
                vals[column] = row[column]
        return vals

    def action_run_import(self):
        self.ensure_one()
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được nhập kết quả học tập.'))
        target = self.env['tbu.academic.record'].with_context({})
        target.check_access('create')
        rows = self._read_csv()
        self.lock_for_update(allow_referencing=True)
        lines = []
        errors = 0
        seen = set()
        with self.env.cr.savepoint():
            with self.env.cr.savepoint() as batch:
                for number, raw, valid_width in rows:
                    row = {column: value.strip() for column, value in raw.items()}
                    line = {
                        'wizard_id': self.id, 'row_number': number,
                        **{key: row.get(key) for key in LOOKUPS},
                        'raw_payload': json.dumps(raw, ensure_ascii=False)[:500],
                    }
                    try:
                        if not valid_width:
                            raise ValidationError(_('Số cột trên dòng khác tiêu đề CSV.'))
                        vals = self._parse_row(row)
                        vals.setdefault('attempt_number', 1)
                        vals.setdefault('revision', 1)
                        key = tuple(vals[field] for field in ('student_id', 'course_id', 'semester_id', 'attempt_number'))
                        line.update(attempt_number=vals['attempt_number'], revision=vals['revision'])
                        if (*key, vals['revision']) in seen:
                            raise ValidationError(_('Trùng lần học và phiên bản trong tệp CSV.'))
                        seen.add((*key, vals['revision']))
                        with self.env.cr.savepoint():
                            record = target.create(vals)
                            if self.publish_immediately:
                                if target.search_count([*record._attempt_domain(), ('state', '=', 'official')], limit=1):
                                    raise ValidationError(_('Đã có bản ghi chính thức cho lần học này.'))
                                record.action_publish()
                            self.env.flush_all()
                    except (IntegrityError, DataError) as error:
                        errors += 1
                        line.update(status='error', message=target._sql_error_to_message(error))
                    except (ValidationError, UserError) as error:
                        errors += 1
                        line.update(status='error', message=str(error))
                    else:
                        line.update(status='ok', action_taken='publish' if self.publish_immediately else 'create',
                                    message=_('Dòng hợp lệ.'))
                    lines.append(line)
                rollback = self.dry_run or bool(errors)
                batch.close(rollback=rollback)
            self.line_ids.unlink()
            self.env['tbu.record.import.line'].create(lines)
            self.write({
                'state': 'done', 'total_rows': len(lines), 'valid_rows': len(lines) - errors,
                'created_count': 0 if rollback else len(lines), 'error_count': errors,
                'summary_message': (_('Có dòng lỗi. Toàn bộ thay đổi đã được hoàn tác.') if errors
                                    else _('Chạy thử thành công.') if self.dry_run else _('Đã nhập kết quả học tập.')),
            })
        return {'type': 'ir.actions.act_window', 'name': _('Import kết quả học tập'),
                'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new'}


class TbuRecordImportLine(models.TransientModel):
    _name = 'tbu.record.import.line'
    _description = 'Đối soát import kết quả học tập'
    _order = 'row_number asc, id asc'

    wizard_id = fields.Many2one('tbu.record.import.wizard', string='Phiên import',
                                required=True, index=True, ondelete='cascade')
    row_number = fields.Integer('Dòng', required=True)
    student_code = fields.Char('Mã sinh viên')
    course_code = fields.Char('Mã học phần')
    semester_code = fields.Char('Mã học kỳ')
    attempt_number = fields.Integer('Lần học')
    revision = fields.Integer('Phiên bản')
    status = fields.Selection([('ok', 'Hợp lệ'), ('error', 'Lỗi')], 'Trạng thái', required=True)
    action_taken = fields.Selection([('create', 'Tạo Nháp'), ('publish', 'Tạo và công bố'), ('none', 'Bỏ qua')],
                                    'Thao tác', default='none')
    message = fields.Text('Thông báo')
    raw_payload = fields.Text('Dữ liệu đầu vào')
