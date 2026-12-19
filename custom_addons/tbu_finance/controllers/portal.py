from decimal import Decimal

from werkzeug.exceptions import Forbidden

from odoo import http
from odoo.http import request

from odoo.addons.tbu_portal.controllers.portal import TbuPortalController

from ..models.finance_math import quantize_money
from ..models.tbu_tuition_charge import CHARGE_TYPES


PAYMENT_STATE_LABELS = {
    'not_paid': 'Chưa thanh toán',
    'in_payment': 'Đang xử lý thanh toán',
    'paid': 'Đã thanh toán',
    'partial': 'Thanh toán một phần',
    'reversed': 'Đã đảo / ghi có',
    'blocked': 'Tạm khóa thanh toán',
    'invoicing_legacy': 'Chứng từ cũ',
}
CHARGE_TYPE_LABELS = dict(CHARGE_TYPES)


class TbuFinancePortalController(TbuPortalController):

    @staticmethod
    def _compute_move_summary(moves, currency):
        dp = currency.decimal_places if currency else 0
        billed_dec = Decimal('0')
        credit_dec = Decimal('0')
        due_invoice_dec = Decimal('0')
        due_credit_dec = Decimal('0')
        for move in moves:
            total_dec = Decimal(str(move.amount_total or 0.0))
            residual_dec = Decimal(str(move.amount_residual or 0.0))
            if move.move_type == 'out_invoice':
                billed_dec += total_dec
                due_invoice_dec += residual_dec
            elif move.move_type == 'out_refund':
                credit_dec += total_dec
                due_credit_dec += residual_dec

        net_dec = quantize_money(billed_dec - credit_dec, dp)
        due_dec = quantize_money(due_invoice_dec - due_credit_dec, dp)
        paid_dec = quantize_money(net_dec - due_dec, dp)
        return {
            'billed': float(quantize_money(billed_dec, dp)),
            'credit': float(quantize_money(credit_dec, dp)),
            'net': float(net_dec),
            'due': float(due_dec),
            'paid': float(paid_dec),
        }

    def _compute_currency_summaries(self, moves, fallback_currency):
        by_currency = moves.grouped('currency_id') or {fallback_currency: moves}
        return {
            currency: self._compute_move_summary(currency_moves, currency)
            for currency, currency_moves in by_currency.items()
        }

    def _prepare_tbu_student_portal_values(
        self, student, page_name='tbu_student_dashboard', active_nav='overview', **kw,
    ):
        values = super()._prepare_tbu_student_portal_values(
            student, page_name=page_name, active_nav=active_nav, **kw,
        )
        posted_moves = request.env['account.move'].search([
            ('tbu_student_id', '=', student.id),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('state', '=', 'posted'),
        ])
        values.update(
            finance_invoice_count=len(posted_moves),
            finance_summaries=self._compute_currency_summaries(
                posted_moves, request.env.company.currency_id,
            ),
        )
        return values

    @http.route(
        '/my/tbu/student/finance',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_student_finance(self, **kw):
        student = self._require_tbu_student()
        selected_semester_code = (kw.get('semester_code') or '').strip()

        all_posted_moves = request.env['account.move'].search([
            ('tbu_student_id', '=', student.id),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('state', '=', 'posted'),
        ], order='invoice_date desc, id desc')

        semester_options = []
        seen_sem = set()
        for move in all_posted_moves:
            code = move.tbu_semester_code
            if code and code not in seen_sem:
                seen_sem.add(code)
                semester_options.append({
                    'code': code,
                    'name': move.tbu_semester_name or code,
                })

        if selected_semester_code:
            moves = all_posted_moves.filtered(lambda m: m.tbu_semester_code == selected_semester_code)
            charge_domain = [
                ('student_id', '=', student.id),
                ('invoice_state', '=', 'posted'),
                ('semester_code', '=', selected_semester_code),
            ]
        else:
            moves = all_posted_moves
            charge_domain = [
                ('student_id', '=', student.id),
                ('invoice_state', '=', 'posted'),
            ]

        charges = request.env['tbu.tuition.charge'].search(
            charge_domain,
            order='semester_code desc, id asc',
        )

        fallback_currency = all_posted_moves[:1].currency_id or request.env.company.currency_id

        values = self._prepare_tbu_student_portal_values(
            student,
            page_name='tbu_student_finance',
            active_nav='finance',
        )
        values.update(
            moves=moves,
            charges=charges,
            semester_options=semester_options,
            selected_semester_code=selected_semester_code,
            payment_state_labels=PAYMENT_STATE_LABELS,
            charge_type_labels=CHARGE_TYPE_LABELS,
            finance_filtered_count=len(moves),
            finance_filtered_summaries=self._compute_currency_summaries(moves, fallback_currency),
        )
        return request.render('tbu_finance.portal_tbu_student_finance', values)

    @http.route(
        '/my/tbu/student/finance/invoice/<int:move_id>',
        type='http',
        auth='user',
        methods=['GET'],
        website=True,
        readonly=True,
    )
    def tbu_student_finance_invoice_detail(self, move_id, **kw):
        student = self._require_tbu_student()
        move = request.env['account.move'].search([
            ('id', '=', move_id),
            ('tbu_student_id', '=', student.id),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('state', '=', 'posted'),
        ], limit=1)
        if not move:
            raise Forbidden()

        charges = request.env['tbu.tuition.charge'].search([
            ('invoice_id', '=', move.id),
            ('student_id', '=', student.id),
            ('invoice_state', '=', 'posted'),
        ], order='id asc')

        values = self._prepare_tbu_student_portal_values(
            student,
            page_name='tbu_student_finance_invoice',
            active_nav='finance',
        )
        values.update(
            move=move,
            invoice_lines=move.invoice_line_ids,
            charges=charges,
            payment_state_labels=PAYMENT_STATE_LABELS,
            charge_type_labels=CHARGE_TYPE_LABELS,
        )
        return request.render('tbu_finance.portal_tbu_student_finance_invoice_detail', values)
