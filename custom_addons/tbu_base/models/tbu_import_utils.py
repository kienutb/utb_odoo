import base64
import csv
from datetime import date, datetime
import io
import math

from odoo.exceptions import ValidationError
from odoo.tools.binary import BinaryBytes

BOOLEAN_VALUES = {
    '1': True,
    'true': True,
    'yes': True,
    'có': True,
    'co': True,
    'x': True,
    '0': False,
    'false': False,
    'no': False,
    'không': False,
    'khong': False,
}

_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def _safe_xlsx_text(value):
    """Chống Excel formula injection cho chuỗi văn bản khi xuất tệp XLSX."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _escape_ilike(value):
    """Escape ký tự đại diện SQL ILIKE (\\, %, _)."""
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def _normalize_cell(value):
    """Chuẩn hóa giá trị ô từ CSV/XLSX về chuỗi đã loại bỏ khoảng trắng thừa."""
    if value is None:
        return ''
    if isinstance(value, bool):
        return '1' if value else '0'
    if isinstance(value, datetime):
        return value.date().strftime('%Y-%m-%d')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return str(value).strip()
    return str(value).strip()


def _is_xlsx(file_bytes, filename=''):
    if filename and filename.lower().endswith('.xlsx'):
        return True
    return bool(file_bytes and file_bytes[:4] == b'PK\x03\x04')


def _trim_trailing_empty(cells, min_len=0):
    end = len(cells)
    while end > min_len and cells[end - 1] == '':
        end -= 1
    return cells[:end]


def extract_binary_bytes(binary_value):
    """Trích xuất bytes từ trường Binary tương thích Odoo 20 và base64 cũ."""
    if not binary_value:
        return b''
    if hasattr(binary_value, 'content'):
        content = binary_value.content
        if not content:
            return b''
        if isinstance(content, (bytes, bytearray, memoryview)):
            return bytes(content)
        if isinstance(content, str):
            return base64.b64decode(content)
        raise ValidationError('Định dạng dữ liệu nhị phân (Binary.content) không hợp lệ.')
    if isinstance(binary_value, (bytes, str)):
        try:
            return base64.b64decode(binary_value)
        except Exception as err:
            raise ValidationError(f'Không thể giải mã dữ liệu base64 của tệp tải lên: {err}') from err
    raise ValidationError('Định dạng dữ liệu nhị phân không được hỗ trợ.')


def _read_xlsx_rows(file_bytes):
    try:
        import openpyxl
    except ImportError as err:
        raise ValidationError('Thiếu thư viện openpyxl để đọc tệp Excel (.xlsx).') from err

    try:
        workbook = openpyxl.load_workbook(
            io.BytesIO(file_bytes),
            read_only=True,
            data_only=True,
        )
    except Exception as err:
        raise ValidationError(f'Không thể mở tệp Excel (.xlsx): {err}') from err

    try:
        if not workbook.worksheets:
            raise ValidationError('Tệp Excel (.xlsx) không có sheet nào.')
        sheet = workbook.worksheets[0]
        raw_rows = []
        for row_number, values in enumerate(sheet.iter_rows(values_only=True), start=1):
            cells = [_normalize_cell(v) for v in values]
            raw_rows.append((row_number, cells))
        return raw_rows
    except ValidationError:
        raise
    except Exception as err:
        raise ValidationError(f'Lỗi đọc nội dung tệp Excel (.xlsx): {err}') from err
    finally:
        workbook.close()


def _read_csv_rows(file_bytes, delimiter=','):
    if b'\x00' in file_bytes:
        raise ValidationError('Tệp CSV chứa ký tự NULL (\\x00) không hợp lệ.')
    try:
        text = file_bytes.decode('utf-8-sig')
    except UnicodeDecodeError as err:
        raise ValidationError('Tệp CSV phải được mã hóa chuẩn UTF-8 (hoặc UTF-8 BOM).') from err

    if not text.strip():
        raise ValidationError('Tệp CSV đang rỗng.')

    raw_rows = []
    try:
        reader = csv.reader(io.StringIO(text, newline=''), delimiter=delimiter, strict=True)
        for row_number, values in enumerate(reader, start=1):
            cells = [v.strip() for v in values]
            raw_rows.append((row_number, cells))
    except csv.Error as err:
        raise ValidationError(f'Lỗi cú pháp tệp CSV: {err}') from err
    return raw_rows


def parse_tabular_file(
    file_bytes,
    filename='',
    delimiter=',',
    required=(),
    optional=(),
    allow_extra=False,
):
    """Đọc tệp CSV (UTF-8) hoặc Excel (.xlsx) và kiểm tra cấu trúc bảng.

    Trả về tuple ``(header, rows)``, trong đó mỗi phần tử của ``rows`` là
    ``(row_number, dict_row, exact_len_ok)``.
    """
    if not file_bytes:
        raise ValidationError('Tệp tải lên đang rỗng.')

    if _is_xlsx(file_bytes, filename):
        raw_rows = _read_xlsx_rows(file_bytes)
    else:
        raw_rows = _read_csv_rows(file_bytes, delimiter=delimiter)

    header = None
    header_index = None
    for idx, (_row_number, cells) in enumerate(raw_rows):
        if any(cell != '' for cell in cells):
            header = _trim_trailing_empty(cells)
            header_index = idx
            break

    if not header:
        raise ValidationError('Tệp không có dòng tiêu đề.')

    if any(col == '' for col in header):
        raise ValidationError('Dòng tiêu đề chứa tên cột rỗng.')

    seen = set()
    duplicates = []
    for col in header:
        if col in seen and col not in duplicates:
            duplicates.append(col)
        seen.add(col)
    if duplicates:
        raise ValidationError(
            f"Dòng tiêu đề chứa cột bị trùng lặp: {', '.join(duplicates)}."
        )

    missing = [col for col in required if col not in seen]
    if missing:
        raise ValidationError(
            f"Tệp thiếu các cột bắt buộc: {', '.join(missing)}."
        )

    if not allow_extra and (required or optional):
        allowed = set(required) | set(optional)
        extras = [col for col in header if col not in allowed]
        if extras:
            raise ValidationError(
                f"Tệp chứa các cột không được phép: {', '.join(extras)}."
            )

    header_len = len(header)
    rows = []
    for row_number, cells in raw_rows[header_index + 1:]:
        if all(cell == '' for cell in cells):
            continue
        effective_cells = _trim_trailing_empty(cells, min_len=header_len) if len(cells) > header_len else cells
        exact_len_ok = len(effective_cells) == header_len
        dict_row = {
            col: (effective_cells[i] if i < len(effective_cells) else '')
            for i, col in enumerate(header)
        }
        rows.append((row_number, dict_row, exact_len_ok))

    if not rows:
        raise ValidationError('Tệp không có dòng dữ liệu nào.')

    return header, rows


def build_xlsx_template(headers, sample_rows=(), sheet_name='Template'):
    """Tạo tệp mẫu Excel (.xlsx) với header đậm nền #D9E1F2 và chống formula injection."""
    try:
        import xlsxwriter
    except ImportError as err:
        raise ValidationError('Thiếu thư viện xlsxwriter để tạo tệp Excel (.xlsx).') from err

    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(
        output,
        {
            'in_memory': True,
            'strings_to_formulas': False,
            'strings_to_urls': False,
        },
    )
    worksheet = workbook.add_worksheet((sheet_name or 'Template')[:31])

    header_format = workbook.add_format({
        'bold': True,
        'bg_color': '#D9E1F2',
        'border': 1,
        'valign': 'vcenter',
    })
    text_format = workbook.add_format({'num_format': '@'})

    col_widths = [max(len(str(h)), 10) for h in headers]

    for col_idx, header in enumerate(headers):
        safe_header = _safe_xlsx_text(str(header))
        worksheet.write_string(0, col_idx, safe_header, header_format)

    for row_idx, row in enumerate(sample_rows, start=1):
        for col_idx, value in enumerate(row):
            if value is None:
                continue
            if isinstance(value, bool):
                text = '1' if value else '0'
                worksheet.write_string(row_idx, col_idx, text, text_format)
            elif isinstance(value, (int, float)):
                worksheet.write_number(row_idx, col_idx, value)
                text = str(value)
            elif isinstance(value, (datetime, date)):
                text = value.strftime('%Y-%m-%d')
                worksheet.write_string(row_idx, col_idx, text, text_format)
            else:
                text = _safe_xlsx_text(str(value))
                worksheet.write_string(row_idx, col_idx, text, text_format)
            if col_idx < len(col_widths):
                col_widths[col_idx] = max(col_widths[col_idx], len(text))

    for col_idx, width in enumerate(col_widths):
        worksheet.set_column(col_idx, col_idx, min(width + 4, 50))

    workbook.close()
    return output.getvalue()


def build_csv_template(headers, sample_rows=(), delimiter=','):
    """Tạo tệp mẫu CSV mã hóa UTF-8 BOM (utf-8-sig)."""
    output = io.StringIO(newline='')
    writer = csv.writer(output, delimiter=delimiter)
    writer.writerow(headers)
    for row in sample_rows:
        writer.writerow(row)
    return output.getvalue().encode('utf-8-sig')


def build_template_download_action(wizard, filename, content_bytes):
    """Ghi tệp mẫu vào wizard và trả về action tải xuống trực tiếp."""
    binary_value = (
        BinaryBytes(content_bytes, filename=filename)
        if isinstance(content_bytes, (bytes, bytearray))
        else content_bytes
    )
    wizard.write({
        'template_file': binary_value,
        'template_filename': filename,
    })
    return {
        'type': 'ir.actions.act_url',
        'url': (
            f'/web/content/?model={wizard._name}&id={wizard.id}'
            '&field=template_file&filename_field=template_filename&download=true'
        ),
        'target': 'self',
    }


def lookup_by_code(env, model_name, field_name, code, active_test=False, domain=None):
    """Tra cứu bản ghi theo mã (khớp chính xác không phân biệt hoa thường, an toàn ILIKE)."""
    normalized = (code or '').strip()
    if not normalized:
        return env[model_name].browse()

    escaped = _escape_ilike(normalized)
    search_domain = list(domain or []) + [(field_name, '=ilike', escaped)]
    records = env[model_name].with_context(active_test=active_test).search(search_domain)
    target = normalized.lower()
    return records.filtered(lambda rec: (rec[field_name] or '').strip().lower() == target)


def parse_bool(raw, field_label):
    """Chuyển đổi chuỗi sang bool theo BOOLEAN_VALUES."""
    value = _normalize_cell(raw).lower()
    if value not in BOOLEAN_VALUES:
        raise ValidationError(
            f"Trường '{field_label}' có giá trị boolean không hợp lệ: '{raw}'. "
            "Giá trị hợp lệ: 1/0, true/false, yes/no, có/không, x."
        )
    return BOOLEAN_VALUES[value]


def parse_int(raw, field_label):
    """Chuyển đổi chuỗi sang số nguyên int."""
    text = _normalize_cell(raw)
    if text == '':
        raise ValidationError(f"Trường '{field_label}' không được để trống.")
    try:
        return int(text)
    except ValueError as err:
        raise ValidationError(
            f"Trường '{field_label}' phải là số nguyên, nhận được: '{raw}'."
        ) from err


def parse_float(raw, field_label):
    """Chuyển đổi chuỗi sang số thực float."""
    text = _normalize_cell(raw)
    if text == '':
        raise ValidationError(f"Trường '{field_label}' không được để trống.")
    try:
        value = float(text)
    except ValueError as err:
        raise ValidationError(
            f"Trường '{field_label}' phải là số thực, nhận được: '{raw}'."
        ) from err
    if not math.isfinite(value):
        raise ValidationError(
            f"Trường '{field_label}' phải là số thực hữu hạn, nhận được: '{raw}'."
        )
    return value


def parse_date(raw, field_label):
    """Chuyển đổi chuỗi sang đối tượng datetime.date (hỗ trợ YYYY-MM-DD và DD/MM/YYYY)."""
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = _normalize_cell(raw)
    if text == '':
        raise ValidationError(f"Trường '{field_label}' không được để trống.")
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValidationError(
        f"Trường '{field_label}' phải có định dạng ngày YYYY-MM-DD hoặc DD/MM/YYYY, "
        f"nhận được: '{raw}'."
    )
