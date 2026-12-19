from collections import Counter

from psycopg2 import DataError, IntegrityError

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_template_download_action,
    build_xlsx_template,
    extract_binary_bytes,
    parse_bool,
    parse_float,
    parse_tabular_file,
)

FIXED_REQUIRED = ('student_code',)
FIXED_OPTIONAL = ('is_absent_final', 'is_banned', 'note')


class TbuGradeImportWizard(models.TransientModel):
    _name = 'tbu.grade.import.wizard'
    _description = 'Import bảng điểm thành phần (CSV/XLSX)'

    sheet_id = fields.Many2one(
        'tbu.grade.sheet',
        string='Phiếu điểm nháp',
        required=True,
        domain="[('state', '=', 'draft')]",
    )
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
        'tbu.grade.import.line', 'wizard_id', string='Chi tiết dòng', readonly=True,
    )

    def _check_sheet_editable(self):
        self.check_access('write')
        if not self.sheet_id:
            raise ValidationError(_('Vui lòng chọn phiếu điểm nháp cần nhập điểm.'))
        self.sheet_id.check_access('write')
        if self.sheet_id.state != 'draft':
            raise UserError(_('Chỉ có thể import điểm cho phiếu điểm đang ở trạng thái Nháp.'))

    def _reopen_wizard(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Điểm từ CSV / Excel'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _get_template_spec(self):
        sheet = self.sheet_id
        comps = sheet.component_ids.sorted(key=lambda c: (c.sequence, c.id)) if sheet else ()
        comp_codes = [comp.code for comp in comps]
        headers = list(FIXED_REQUIRED) + comp_codes + list(FIXED_OPTIONAL)
        sample_rows = []
        if sheet and sheet.line_ids:
            for line in sheet.line_ids.sorted(key=lambda l: (l.student_code or '', l.id)):
                score_map = {
                    cs.sheet_component_id.id: ('' if cs.score is False or cs.score is None else cs.score)
                    for cs in line.component_score_ids
                }
                row = [line.student_code or '']
                row.extend(score_map.get(comp.id, '') for comp in comps)
                row.extend([
                    '1' if line.is_absent else '0',
                    '1' if line.is_banned else '0',
                    line.note or '',
                ])
                sample_rows.append(tuple(row))
        else:
            sample = ['SV001'] + ['8.0' for _ in comp_codes] + ['0', '0', '']
            sample_rows.append(tuple(sample))
        suffix = (sheet.code if sheet else 'grade_sheet').replace(' ', '_')
        return headers, sample_rows, f'template_{suffix}'

    def action_download_template_xlsx(self):
        self.ensure_one()
        self._check_sheet_editable()
        headers, sample_rows, name = self._get_template_spec()
        content = build_xlsx_template(headers, sample_rows=sample_rows, sheet_name='BangDiem')
        return build_template_download_action(self, f'{name}.xlsx', content)

    def action_download_template_csv(self):
        self.ensure_one()
        self._check_sheet_editable()
        headers, sample_rows, name = self._get_template_spec()
        content = build_csv_template(headers, sample_rows=sample_rows, delimiter=self.delimiter)
        return build_template_download_action(self, f'{name}.csv', content)

    def action_reset(self):
        self.ensure_one()
        self.check_access('write')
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

    def action_process(self):
        self.ensure_one()
        self._check_sheet_editable()
        file_bytes = extract_binary_bytes(self.upload_file)
        if not file_bytes:
            raise ValidationError(_('Vui lòng tải lên tệp CSV hoặc Excel (.xlsx) trước khi xử lý.'))

        header, rows = parse_tabular_file(
            file_bytes,
            filename=self.filename or '',
            delimiter=self.delimiter,
            required=FIXED_REQUIRED,
            optional=FIXED_OPTIONAL,
            allow_extra=True,
        )

        sheet = self.sheet_id
        comp_by_code = {comp.code.strip().lower(): comp for comp in sheet.component_ids}
        fixed_cols = set(FIXED_REQUIRED) | set(FIXED_OPTIONAL)
        dynamic_cols = [col for col in header if col not in fixed_cols]
        unknown_cols = [col for col in dynamic_cols if col.strip().lower() not in comp_by_code]
        if unknown_cols:
            raise ValidationError(_(
                'Tệp chứa cột không khớp thành phần điểm nào của phiếu %(sheet)s: %(cols)s.',
                sheet=sheet.code,
                cols=', '.join(unknown_cols),
            ))

        line_by_student = {
            (line.student_code or '').strip().lower(): line
            for line in sheet.line_ids
            if line.student_code
        }
        CompScore = self.env['tbu.grade.component.score']

        counts = Counter()
        line_vals = []
        seen_students = set()

        with self.env.cr.savepoint() as batch_sp:
            for row_number, row, exact_len_ok in rows:
                student_code = (row.get('student_code') or '').strip()
                try:
                    if not exact_len_ok:
                        raise ValidationError(_('Số cột trên dòng không khớp với dòng tiêu đề.'))
                    if not student_code:
                        raise ValidationError(_('Thiếu mã sinh viên (student_code).'))
                    student_key = student_code.lower()
                    if student_key in seen_students:
                        raise ValidationError(_('Mã sinh viên "%s" bị trùng trong tệp.', student_code))
                    seen_students.add(student_key)

                    grade_line = line_by_student.get(student_key)
                    if not grade_line:
                        raise ValidationError(_(
                            'Không tìm thấy sinh viên "%(sv)s" trên phiếu điểm "%(sheet)s".',
                            sv=student_code, sheet=sheet.code,
                        ))

                    line_updates = {}
                    if 'is_absent_final' in row and row['is_absent_final'] != '':
                        line_updates['is_absent'] = parse_bool(row['is_absent_final'], 'is_absent_final')
                    if 'is_banned' in row and row['is_banned'] != '':
                        line_updates['is_banned'] = parse_bool(row['is_banned'], 'is_banned')
                    if 'note' in row:
                        line_updates['note'] = row['note'].strip() or False

                    comp_updates = []
                    for col in dynamic_cols:
                        raw_score = (row.get(col) or '').strip()
                        comp = comp_by_code[col.strip().lower()]
                        if raw_score == '':
                            comp_updates.append((comp, False))
                        else:
                            score_val = parse_float(raw_score, col)
                            if score_val < 0.0 or score_val > 10.0:
                                raise ValidationError(_(
                                    'Điểm cột "%(col)s" của sinh viên "%(sv)s" phải nằm trong khoảng 0 đến 10.',
                                    col=col, sv=student_code,
                                ))
                            comp_updates.append((comp, score_val))

                    with self.env.cr.savepoint():
                        if line_updates:
                            grade_line.write(line_updates)
                        existing_scores = {
                            cs.sheet_component_id.id: cs
                            for cs in grade_line.component_score_ids
                        }
                        for comp, score_val in comp_updates:
                            cs = existing_scores.get(comp.id)
                            if cs:
                                cs.write({'score': score_val})
                            else:
                                CompScore.create({
                                    'grade_line_id': grade_line.id,
                                    'sheet_component_id': comp.id,
                                    'score': score_val,
                                })
                        self.env.flush_all()
                except (IntegrityError, DataError) as err:
                    line_vals.append({
                        'wizard_id': self.id,
                        'row_number': row_number,
                        'record_key': student_code,
                        'status': 'error',
                        'message': str(err),
                    })
                    counts['error'] += 1
                except (ValidationError, UserError, AccessError) as err:
                    line_vals.append({
                        'wizard_id': self.id,
                        'row_number': row_number,
                        'record_key': student_code,
                        'status': 'error',
                        'message': str(err),
                    })
                    counts['error'] += 1
                else:
                    line_vals.append({
                        'wizard_id': self.id,
                        'row_number': row_number,
                        'record_key': student_code,
                        'status': 'valid' if self.dry_run else 'updated',
                        'message': _('Hợp lệ (chưa ghi điểm).') if self.dry_run else _('Đã cập nhật điểm.'),
                    })
                    counts['updated'] += 1

            rolled_back = self.dry_run or bool(counts['error'])
            batch_sp.close(rollback=rolled_back)

        if rolled_back and not self.dry_run:
            for item in line_vals:
                if item['status'] == 'updated':
                    item['status'] = 'valid'
                    item['message'] = _('Hợp lệ (đã hoàn tác do có dòng lỗi khác).')

        if counts['error']:
            summary = _(
                'Phát hiện %(err)d dòng lỗi trên %(total)d dòng. Toàn bộ thay đổi đã được hoàn tác.',
                err=counts['error'], total=len(rows),
            )
        elif self.dry_run:
            summary = _(
                'Chạy thử thành công: %(valid)d/%(total)d dòng hợp lệ (chưa ghi điểm).',
                valid=len(rows), total=len(rows),
            )
        else:
            summary = _(
                'Import điểm thành công cho %(updated)d sinh viên.',
                updated=counts['updated'],
            )

        self.line_ids.unlink()
        self.env['tbu.grade.import.line'].create(line_vals)
        self.write({
            'state': 'done',
            'total_rows': len(rows),
            'valid_rows': len(rows) - counts['error'],
            'created_count': 0,
            'updated_count': 0 if rolled_back else counts['updated'],
            'error_count': counts['error'],
            'summary_message': summary,
        })
        return self._reopen_wizard()


class TbuGradeImportLine(models.TransientModel):
    _name = 'tbu.grade.import.line'
    _description = 'Chi tiết dòng Import Bảng điểm'
    _order = 'row_number asc, id asc'

    wizard_id = fields.Many2one(
        'tbu.grade.import.wizard',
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
