from odoo.tests import tagged

from .common import FinanceCase


@tagged('post_install', '-at_install')
class TestTbuFinanceDropSwapAdjustment(FinanceCase):

    prefix = 'FIN-ADJ'
    year = 2057

    def setUp(self):
        super().setUp()
        self.make_fee_schedule(
            code=f'{self.prefix}-FEE-{self._testMethodName[-6:]}',
            currency_id=self.vnd.id,
            unit_price_per_credit=500000.0,
        )

    def test_05_drop_course_when_invoice_draft_and_last_course_cancel(self):
        """TC-FIN-05: Rút học phần khi hóa đơn đang draft -> gỡ dòng; rút môn cuối -> hủy hóa đơn nháp."""
        c1 = self.make_course(f'{self.prefix}-D1', credits=3.0)
        c2 = self.make_course(f'{self.prefix}-D2', credits=2.0)
        sec1 = self.make_section(f'{self.prefix}-S1', course=c1)
        sec2 = self.make_section(f'{self.prefix}-S2', course=c2)
        enr1 = self.enroll_student(self.student_a, sec1)
        enr2 = self.enroll_student(self.student_a, sec2)

        batch = self.make_billing_batch(code=f'{self.prefix}-B05')
        batch.action_generate_charges_and_invoices()

        charge1 = self.charges_model.search([('enrollment_id', '=', enr1.id)], limit=1)
        charge2 = self.charges_model.search([('enrollment_id', '=', enr2.id)], limit=1)
        inv = charge1.invoice_id
        self.assertEqual(inv.state, 'draft')
        self.assertEqual(inv.amount_total, 2500000.0)
        self.assertEqual(len(inv.invoice_line_ids), 2)

        # SV rút M2 khi hóa đơn đang draft
        enr2.with_user(self.office).drop_enrollment(reason='Rút M2 trước khi xuất hóa đơn', ignore_min_credits=True)
        batch.action_generate_charges_and_invoices()

        self.assertEqual(charge2.state, 'cancelled')
        self.assertFalse(charge2.invoice_id)
        self.assertFalse(charge2.invoice_line_id)
        self.assertEqual(charge2.signed_net_amount, 0.0)
        self.assertEqual(inv.state, 'draft')
        self.assertEqual(len(inv.invoice_line_ids), 1)
        self.assertEqual(inv.amount_total, 1500000.0)
        self.assertFalse(
            self.fin['account.move'].search([
                ('tbu_student_id', '=', self.student_a.id),
                ('move_type', '=', 'out_refund'),
            ])
        )

        # SV rút tiếp M1 (môn cuối cùng) -> hóa đơn nháp rỗng chuyển sang cancel
        enr1.with_user(self.office).drop_enrollment(reason='Rút hết môn', ignore_min_credits=True)
        batch.action_generate_charges_and_invoices()

        self.assertEqual(charge1.state, 'cancelled')
        self.assertFalse(charge1.invoice_id)
        self.assertEqual(inv.state, 'cancel')
        self.assertEqual(len(inv.invoice_line_ids), 0)
        self.assertEqual(batch.total_net_amount, 0.0)

        # Chạy lại lần nữa -> idempotent 100%, không tạo bản ghi mới
        batch.action_generate_charges_and_invoices()
        self.assertEqual(
            self.charges_model.search_count([('student_id', '=', self.student_a.id)]),
            2,
        )
        self.assertEqual(
            self.fin['account.move'].search_count([('tbu_student_id', '=', self.student_a.id)]),
            1,
        )

    def test_06_drop_course_when_invoice_posted_creates_credit_note(self):
        """TC-FIN-06: Rút học phần khi hóa đơn đã posted -> bất biến hóa đơn gốc + sinh out_refund idempotent."""
        c1 = self.make_course(f'{self.prefix}-P1', credits=3.0)
        c2 = self.make_course(f'{self.prefix}-P2', credits=2.0)
        sec1 = self.make_section(f'{self.prefix}-SP1', course=c1)
        sec2 = self.make_section(f'{self.prefix}-SP2', course=c2)
        enr1 = self.enroll_student(self.student_a, sec1)
        enr2 = self.enroll_student(self.student_a, sec2)

        batch = self.make_billing_batch(code=f'{self.prefix}-B06')
        batch.action_generate_charges_and_invoices()

        charge1 = self.charges_model.search([('enrollment_id', '=', enr1.id)], limit=1)
        charge2 = self.charges_model.search([('enrollment_id', '=', enr2.id)], limit=1)
        inv = charge1.invoice_id
        inv.action_post()

        self.assertEqual(inv.state, 'posted')
        self.assertEqual(inv.amount_total, 2500000.0)
        self.assertEqual(charge1.invoice_state, 'posted')
        self.assertEqual(charge1.invoice_number, inv.name)

        # SV rút M2 sau khi hóa đơn đã vào sổ
        enr2.with_user(self.office).drop_enrollment(reason='Rút M2 sau khi đã vào sổ', ignore_min_credits=True)
        batch.action_generate_charges_and_invoices()

        # 1. Hóa đơn gốc giữ nguyên bất biến
        self.assertEqual(inv.state, 'posted')
        self.assertEqual(inv.amount_total, 2500000.0)
        self.assertEqual(len(inv.invoice_line_ids), 2)

        # 2. Charge gốc M2 chuyển adjusted
        self.assertEqual(charge2.state, 'adjusted')

        # 3. Sinh đúng 1 drop_adjustment (-1,000,000)
        drop_key = f'TUIT-S{self.semester.id}-ST{self.student_a.id}-E{enr2.id}-DROP'
        drop_charges = self.charges_model.search([('charge_key', '=', drop_key)])
        self.assertEqual(len(drop_charges), 1)
        drop_charge = drop_charges[0]
        self.assertEqual(drop_charge.charge_type, 'drop_adjustment')
        self.assertEqual(drop_charge.origin_charge_id, charge2)
        self.assertEqual(drop_charge.net_amount, 1000000.0)
        self.assertEqual(drop_charge.signed_net_amount, -1000000.0)
        self.assertEqual(drop_charge.state, 'invoiced')

        # 4. Sinh đúng 1 phiếu ghi có nháp out_refund gắn reversed_entry_id=inv
        refunds = self.fin['account.move'].search([
            ('tbu_student_id', '=', self.student_a.id),
            ('move_type', '=', 'out_refund'),
        ])
        self.assertEqual(len(refunds), 1)
        refund = refunds[0]
        self.assertEqual(refund.state, 'draft')
        self.assertEqual(refund.reversed_entry_id, inv)
        self.assertEqual(refund.amount_total, 1000000.0)
        self.assertEqual(drop_charge.invoice_id, refund)

        # Chạy lại batch lần 2 & 3 -> 0 sinh trùng drop_charge hay out_refund
        batch.action_generate_charges_and_invoices()
        batch.action_generate_charges_and_invoices()
        self.assertEqual(
            self.charges_model.search_count([('charge_key', '=', drop_key)]),
            1,
        )
        self.assertEqual(
            self.fin['account.move'].search_count([
                ('tbu_student_id', '=', self.student_a.id),
                ('move_type', '=', 'out_refund'),
            ]),
            1,
        )
        self.assertEqual(len(refund.invoice_line_ids), 1)

        # Kế toán vào sổ phiếu ghi có -> drop_charge.invoice_state == 'posted'
        refund.action_post()
        self.assertEqual(drop_charge.invoice_state, 'posted')
        self.assertEqual(drop_charge.invoice_number, refund.name)
        self.assertEqual(batch.total_net_amount, 1500000.0)

    def test_07_swap_section_at_draft_and_posted(self):
        """TC-FIN-07: Đổi lớp (swap_section) ở cả trạng thái hóa đơn draft lẫn posted."""
        # Phần A: Đổi lớp khi hóa đơn đang draft (M1 3 TC -> M2 4 TC)
        c1 = self.make_course(f'{self.prefix}-SW1', credits=3.0)
        c2 = self.make_course(f'{self.prefix}-SW2', credits=4.0)
        sec1 = self.make_section(f'{self.prefix}-SSW1', course=c1)
        sec2 = self.make_section(f'{self.prefix}-SSW2', course=c2)

        enr_draft = self.enroll_student(self.student_a, sec1)
        batch_a = self.make_billing_batch(code=f'{self.prefix}-B07A')
        batch_a.action_generate_charges_and_invoices()

        charge_old_draft = self.charges_model.search([('enrollment_id', '=', enr_draft.id)], limit=1)
        inv_draft = charge_old_draft.invoice_id
        self.assertEqual(inv_draft.amount_total, 1500000.0)

        enr_new_draft = self.school['tbu.enrollment'].swap_section(enr_draft, sec2)
        self.assertEqual(enr_draft.state, 'dropped')
        self.assertEqual(enr_new_draft.state, 'enrolled')

        batch_a.action_generate_charges_and_invoices()
        charge_new_draft = self.charges_model.search([('enrollment_id', '=', enr_new_draft.id)], limit=1)
        self.assertEqual(charge_old_draft.state, 'cancelled')
        self.assertEqual(charge_new_draft.state, 'invoiced')
        self.assertEqual(inv_draft.state, 'draft')
        self.assertEqual(len(inv_draft.invoice_line_ids), 1)
        self.assertEqual(inv_draft.amount_total, 2000000.0)
        self.assertFalse(
            self.fin['account.move'].search([
                ('tbu_student_id', '=', self.student_a.id),
                ('move_type', '=', 'out_refund'),
            ])
        )

        # Phần B: Đổi lớp khi hóa đơn gốc đã posted (SV B: M1 3 TC -> M3 4 TC)
        c3 = self.make_course(f'{self.prefix}-SW3', credits=3.0)
        c4 = self.make_course(f'{self.prefix}-SW4', credits=4.0)
        sec3 = self.make_section(f'{self.prefix}-SSW3', course=c3)
        sec4 = self.make_section(f'{self.prefix}-SSW4', course=c4)

        enr_b_old = self.enroll_student(self.student_b, sec3)
        batch_b = self.make_billing_batch(code=f'{self.prefix}-B07B')
        batch_b.action_generate_charges_and_invoices()

        charge_b_old = self.charges_model.search([('enrollment_id', '=', enr_b_old.id)], limit=1)
        inv_b_posted = charge_b_old.invoice_id
        inv_b_posted.action_post()
        self.assertEqual(inv_b_posted.amount_total, 1500000.0)

        enr_b_new = self.school['tbu.enrollment'].swap_section(enr_b_old, sec4)
        self.assertEqual(enr_b_old.state, 'dropped')
        self.assertEqual(enr_b_new.state, 'enrolled')

        batch_b.action_generate_charges_and_invoices()

        charge_b_new = self.charges_model.search([
            ('enrollment_id', '=', enr_b_new.id),
            ('charge_type', '=', 'tuition'),
        ], limit=1)
        charge_b_drop = self.charges_model.search([
            ('enrollment_id', '=', enr_b_old.id),
            ('charge_type', '=', 'drop_adjustment'),
        ], limit=1)

        self.assertTrue(charge_b_new)
        self.assertTrue(charge_b_drop)
        self.assertEqual(charge_b_old.state, 'adjusted')
        self.assertEqual(charge_b_drop.origin_charge_id, charge_b_old)
        self.assertEqual(charge_b_drop.net_amount, 1500000.0)
        self.assertEqual(charge_b_drop.signed_net_amount, -1500000.0)
        self.assertEqual(charge_b_drop.invoice_id.move_type, 'out_refund')
        self.assertEqual(charge_b_drop.invoice_id.reversed_entry_id, inv_b_posted)
        self.assertEqual(charge_b_drop.invoice_id.amount_total, 1500000.0)

        self.assertEqual(charge_b_new.net_amount, 2000000.0)
        self.assertEqual(charge_b_new.signed_net_amount, 2000000.0)
        self.assertEqual(charge_b_new.invoice_id.move_type, 'out_invoice')
        self.assertNotEqual(charge_b_new.invoice_id, inv_b_posted)
        self.assertEqual(charge_b_new.invoice_id.amount_total, 2000000.0)

        all_b_charges = self.charges_model.search([('student_id', '=', self.student_b.id)])
        self.assertEqual(sum(all_b_charges.mapped('signed_net_amount')), 2000000.0)
