import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


CODE_PATTERN = re.compile(r'[A-Za-z0-9_.-]+')


class CatalogEntry(models.AbstractModel):
    _name = 'tbu.catalog.entry'
    _description = 'Danh mục đào tạo'
    _rec_name = 'name'
    _rec_names_search = ['code', 'name']
    _order = 'code asc, id asc'

    code = fields.Char('Mã', required=True, index=True, trim=True)
    name = fields.Char('Tên', required=True, trim=True)
    active = fields.Boolean('Đang sử dụng', default=True, index=True)

    _code_lower_uniq = models.UniqueIndex(
        '(LOWER(code))', 'Mã đã tồn tại (không phân biệt chữ hoa/thường).',
    )

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f'[{record.code}] {record.name}'

    @api.constrains('code')
    def _check_code_format(self):
        for record in self:
            if not CODE_PATTERN.fullmatch(record.code or ''):
                raise ValidationError(_('Mã chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))
