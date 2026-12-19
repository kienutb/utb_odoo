from collections import Counter

from psycopg2 import DataError, IntegrityError

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_template_download_action,
    build_xlsx_template,
    extract_binary_bytes,
    lookup_by_code,
    parse_date,
    parse_int,
    parse_tabular_file,
)

from .resources import OFFICE, WEEKDAYS

SCHEMAS = {
    'tbu.class.section': {
        'label': 'Lớp học phần',
        'required': ('code', 'name', 'semester_code', 'course_code', 'max_capacity'),
        'optional': ('lecturer_code', 'note'),
        'sample_rows': [
            ('INT101_01', 'Lập trình Python - Nhóm 01', 'HK1_2025', 'INT101', 60, 'GV001', 'Lớp lý thuyết'),
        ],
    },
    'tbu.class.schedule': {
        'label': 'Lịch học / Thời khóa biểu',
        'required': (
            'section_code', 'semester_code', 'day_of_week',
            'start_slot_code', 'end_slot_code', 'room_code',
            'start_date', 'end_date',
        ),
        'optional': ('lecturer_code', 'note'),
        'sample_rows': [
            ('INT101_01', 'HK1_2025', '1', 'T1', 'T3', 'P101', '2025-09-08', '2025-12-20', 'GV001', ''),
        ],
    },
}

VALID_DAYS = {code for code, _label in WEEKDAYS}


class TbuSchedulingImportWizard(models.TransientModel):
    _name = 'tbu.scheduling.import.wizard'
    _description = 'Import Lớp học phần & Thời khóa biểu (CSV/XLSX)'

    target_model = fields.Selection(
        [(key, cfg['label']) for key, cfg in SCHEMAS.items()],
        string='Đối tượng import',
        required=True,
        default='tbu.class.section',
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
        'tbu.scheduling.import.line', 'wizard_id', string='Chi tiết dòng', readonly=True,
    )

    def _check_office_access(self):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được phép import lớp học phần và lịch học.'))

    def _reopen_wizard(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Lớp học phần / Thời khóa biểu'),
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
        self._check_office_access()
        headers, sample_rows, suffix = self._get_template_spec()
        content = build_xlsx_template(headers, sample_rows=sample_rows, sheet_name=suffix)
        return build_template_download_action(self, f'template_{suffix}.xlsx', content)

    def action_download_template_csv(self):
        self.ensure_one()
        self._check_office_access()
        headers, sample_rows, suffix = self._get_template_spec()
        content = build_csv_template(headers, sample_rows=sample_rows, delimiter=self.delimiter)
        return build_template_download_action(self, f'template_{suffix}.csv', content)

    def action_reset(self):
        self.ensure_one()
        self._check_office_access()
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

    def _lookup_one(self, model_name, field_name, code, label, active_test=False, domain=None):
        matches = lookup_by_code(
            self.env, model_name, field_name, code, active_test=active_test, domain=domain,
        )
        if not matches:
            raise ValidationError(_('Không tìm thấy %(label)s với mã "%(code)s".', label=label, code=code))
        if len(matches) > 1:
            raise ValidationError(_('Mã "%(code)s" của %(label)s bị trùng lặp.', code=code, label=label))
        return matches[0]

    def _import_section_row(self, row, required, seen_keys):
        for col in required:
            if not row.get(col):
                raise ValidationError(_('Thiếu giá trị bắt buộc ở cột "%s".', col))
        code = row['code'].strip()
        semester_code = row['semester_code'].strip()
        key = (semester_code.lower(), code.lower())
        if key in seen_keys:
            raise ValidationError(
                _('Lớp "%(code)s" trong học kỳ "%(sem)s" bị trùng trong tệp.', code=code, sem=semester_code),
            )
        seen_keys.add(key)

        semester = self._lookup_one('tbu.semester', 'code', semester_code, _('Học kỳ'))
        course = self._lookup_one('tbu.course', 'code', row['course_code'], _('Học phần'))
        max_capacity = parse_int(row['max_capacity'], 'max_capacity')
        if max_capacity <= 0:
            raise ValidationError(_('Sĩ số tối đa (max_capacity) phải lớn hơn 0.'))

        vals = {
            'code': code,
            'name': row['name'].strip(),
            'semester_id': semester.id,
            'course_id': course.id,
            'max_capacity': max_capacity,
        }
        if 'lecturer_code' in row:
            lec_code = row['lecturer_code'].strip()
            vals['lecturer_id'] = (
                self._lookup_one('tbu.lecturer', 'lecturer_code', lec_code, _('Giảng viên')).id
                if lec_code else False
            )
        if 'note' in row:
            vals['note'] = row['note'].strip() or False

        Section = self.env['tbu.class.section']
        existing = lookup_by_code(
            self.env, 'tbu.class.section', 'code', code,
            active_test=False, domain=[('semester_id', '=', semester.id)],
        )[:1]
        record_key = f'{semester.code}:{code}'
        with self.env.cr.savepoint():
            if existing:
                if not self.update_existing:
                    raise ValidationError(_(
                        'Lớp "%(code)s" đã tồn tại trong học kỳ "%(sem)s". '
                        'Bật tùy chọn "Cập nhật bản ghi đã có" để sửa.',
                        code=code, sem=semester.code,
                    ))
                update_vals = {k: v for k, v in vals.items() if k not in ('code', 'semester_id')}
                existing.write(update_vals)
                action = 'updated'
            else:
                Section.create(vals)
                action = 'created'
            self.env.flush_all()
        return record_key, action

    def _import_schedule_row(self, row, required, seen_keys):
        for col in required:
            if not row.get(col):
                raise ValidationError(_('Thiếu giá trị bắt buộc ở cột "%s".', col))
        semester_code = row['semester_code'].strip()
        section_code = row['section_code'].strip()
        day_of_week = row['day_of_week'].strip()
        if day_of_week not in VALID_DAYS:
            raise ValidationError(_('Giá trị day_of_week phải từ 1 (Thứ 2) đến 7 (Chủ nhật).'))

        semester = self._lookup_one('tbu.semester', 'code', semester_code, _('Học kỳ'))
        section = self._lookup_one(
            'tbu.class.section', 'code', section_code, _('Lớp học phần'),
            active_test=False, domain=[('semester_id', '=', semester.id)],
        )
        start_slot = self._lookup_one('tbu.time.slot', 'code', row['start_slot_code'], _('Tiết bắt đầu'))
        end_slot = self._lookup_one('tbu.time.slot', 'code', row['end_slot_code'], _('Tiết kết thúc'))
        room = self._lookup_one('tbu.room', 'code', row['room_code'], _('Phòng học'))
        start_date = parse_date(row['start_date'], 'start_date')
        end_date = parse_date(row['end_date'], 'end_date')

        key = (
            semester.code.lower(), section.code.lower(), day_of_week,
            start_slot.code.lower(), end_slot.code.lower(), start_date, end_date,
        )
        if key in seen_keys:
            raise ValidationError(_('Buổi học bị trùng lặp trong cùng tệp import.'))
        seen_keys.add(key)

        vals = {
            'section_id': section.id,
            'day_of_week': day_of_week,
            'start_slot_id': start_slot.id,
            'end_slot_id': end_slot.id,
            'room_id': room.id,
            'start_date': start_date,
            'end_date': end_date,
        }
        if 'lecturer_code' in row:
            lec_code = row['lecturer_code'].strip()
            vals['lecturer_id'] = (
                self._lookup_one('tbu.lecturer', 'lecturer_code', lec_code, _('Giảng viên')).id
                if lec_code else False
            )
        if 'note' in row:
            vals['note'] = row['note'].strip() or False

        Schedule = self.env['tbu.class.schedule']
        record_key = f'{semester.code}:{section.code}:T{day_of_week}:{start_slot.code}-{end_slot.code}'
        with self.env.cr.savepoint():
            existing = Schedule.browse()
            if self.update_existing:
                existing = Schedule.search([
                    ('section_id', '=', section.id),
                    ('day_of_week', '=', day_of_week),
                    ('start_slot_id', '=', start_slot.id),
                    ('end_slot_id', '=', end_slot.id),
                    ('start_date', '=', start_date),
                    ('end_date', '=', end_date),
                ], limit=1)
            if existing:
                update_vals = {
                    k: v for k, v in vals.items()
                    if k in ('room_id', 'lecturer_id', 'note')
                }
                existing.write(update_vals)
                action = 'updated'
            else:
                Schedule.create(vals)
                action = 'created'
            self.env.flush_all()
        return record_key, action

    def action_process(self):
        self.ensure_one()
        self._check_office_access()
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
        seen_keys = set()

        with self.env.cr.savepoint() as batch_sp:
            for row_number, row, exact_len_ok in rows:
                default_key = (
                    f"{row.get('semester_code', '').strip()}:{row.get('code', '').strip()}"
                    if self.target_model == 'tbu.class.section'
                    else f"{row.get('semester_code', '').strip()}:{row.get('section_code', '').strip()}"
                )
                try:
                    if not exact_len_ok:
                        raise ValidationError(_('Số cột trên dòng không khớp với dòng tiêu đề.'))
                    if self.target_model == 'tbu.class.section':
                        record_key, action = self._import_section_row(row, required, seen_keys)
                    else:
                        record_key, action = self._import_schedule_row(row, required, seen_keys)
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
        self.env['tbu.scheduling.import.line'].create(line_vals)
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


class TbuSchedulingImportLine(models.TransientModel):
    _name = 'tbu.scheduling.import.line'
    _description = 'Chi tiết dòng Import Lớp học phần / Lịch học'
    _order = 'row_number asc, id asc'

    wizard_id = fields.Many2one(
        'tbu.scheduling.import.wizard',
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
