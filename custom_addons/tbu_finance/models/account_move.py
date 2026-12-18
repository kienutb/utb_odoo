from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .tbu_tuition_fee_schedule import FINANCE_ADMIN, FINANCE_STUDENT


class AccountMove(models.Model):
    _inherit = 'account.move'

    tbu_student_id = fields.Many2one(
        'tbu.student',
        string='Sinh viên TBU',
        default=False,
        copy=False,
        readonly=True,
        ondelete='restrict',
        index='btree_not_null',
        groups=FINANCE_STUDENT,
    )
    tbu_semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ TBU',
        default=False,
        copy=False,
        readonly=True,
        ondelete='restrict',
        index='btree_not_null',
        groups=FINANCE_ADMIN,
    )
    tbu_billing_batch_id = fields.Many2one(
        'tbu.tuition.billing.batch',
        string='Đợt tính học phí',
        default=False,
        copy=False,
        readonly=True,
        ondelete='restrict',
        index='btree_not_null',
        groups=FINANCE_ADMIN,
    )
    tbu_charge_ids = fields.One2many(
        'tbu.tuition.charge',
        'invoice_id',
        string='Chi tiết công nợ học phí',
        readonly=True,
        groups=FINANCE_STUDENT,
    )
    tbu_semester_code = fields.Char(
        'Mã học kỳ TBU',
        compute='_compute_tbu_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
        index='btree_not_null',
    )
    tbu_semester_name = fields.Char(
        'Tên học kỳ TBU',
        compute='_compute_tbu_safe_labels',
        compute_sudo=True,
        store=True,
        readonly=True,
    )

    @api.depends('tbu_semester_id.code', 'tbu_semester_id.name')
    def _compute_tbu_safe_labels(self):
        for move in self:
            sem = move.tbu_semester_id
            move.tbu_semester_code = sem.code or False
            move.tbu_semester_name = sem.name or False

    @api.constrains('tbu_student_id', 'partner_id')
    def _check_tbu_student_partner_consistency(self):
        for move in self:
            if move.tbu_student_id and move.partner_id != move.tbu_student_id.partner_id:
                raise ValidationError(_(
                    'Đối tác trên hóa đơn (%(partner)s) phải khớp với đối tác của sinh viên (%(student)s).',
                    partner=move.partner_id.display_name or '',
                    student=move.tbu_student_id.student_code or move.tbu_student_id.name,
                ))
