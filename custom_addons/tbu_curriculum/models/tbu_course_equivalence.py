from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.orm.domains import Domain


class TbuCourseEquivalence(models.Model):
    _name = 'tbu.course.equivalence'
    _description = 'Học phần tương đương / thay thế'
    _rec_name = 'display_name'
    _order = 'course_id asc, equivalent_course_id asc, id asc'

    course_id = fields.Many2one('tbu.course', string='Học phần gốc', required=True, index=True, ondelete='restrict')
    equivalent_course_id = fields.Many2one(
        'tbu.course', string='Học phần thay thế', required=True, index=True, ondelete='restrict',
        domain="[('id', '!=', course_id)]",
    )
    bidirectional = fields.Boolean('Hai chiều', default=True)
    effective_from = fields.Date('Từ ngày', index=True)
    effective_to = fields.Date('Đến ngày', index=True)
    note = fields.Char('Ghi chú', trim=True)
    active = fields.Boolean('Hiệu lực', default=True, index=True)

    _self_equivalence_check = models.Constraint(
        'CHECK (course_id <> equivalent_course_id)', 'Không thể khai báo học phần tương đương với chính nó.',
    )
    _effective_date_check = models.Constraint(
        'CHECK (effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from)',
        'Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu hiệu lực.',
    )
    _directed_pair_active_uniq = models.UniqueIndex(
        '(course_id, equivalent_course_id) WHERE active IS TRUE',
        'Cặp học phần tương đương đang áp dụng này đã tồn tại.',
    )

    @api.depends('course_id.code', 'equivalent_course_id.code', 'bidirectional')
    def _compute_display_name(self):
        for rule in self:
            arrow = '<->' if rule.bidirectional else '<-'
            rule.display_name = f'[{rule.course_id.code or ""}] {arrow} [{rule.equivalent_course_id.code or ""}]'

    @api.constrains('course_id', 'equivalent_course_id', 'bidirectional', 'effective_from', 'effective_to', 'active')
    def _check_reverse_overlap(self):
        for rule in self.filtered('active'):
            reverse = Domain([
                ('course_id', '=', rule.equivalent_course_id.id),
                ('equivalent_course_id', '=', rule.course_id.id),
                ('id', '!=', rule.id),
                ('active', '=', True),
            ])
            if not rule.bidirectional:
                reverse &= Domain('bidirectional', '=', True)
            if rule.effective_to:
                reverse &= Domain('effective_from', '=', False) | Domain('effective_from', '<=', rule.effective_to)
            if rule.effective_from:
                reverse &= Domain('effective_to', '=', False) | Domain('effective_to', '>=', rule.effective_from)
            if self.search_count(reverse, limit=1):
                raise ValidationError(_(
                    'Đã tồn tại khai báo tương đương hai chiều hoặc chồng lấn hiệu lực cho cặp học phần này.',
                ))
