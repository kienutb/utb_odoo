from datetime import timedelta

from psycopg2 import IntegrityError

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import FinanceCase


@tagged('post_install', '-at_install')
class TestTbuFinanceBillingIdempotency(FinanceCase):

    prefix = 'FIN-BIL'
    year = 2056

    def test_03_invoice_amount_matches_decimal_sum_across_enrollment_types(self):
        """TC-FIN-03 (Hóa đơn): Khớp 100% account.move.amount_total == sum(charge.net_amount) cho normal/retake/improvement."""
        c_norm = self.make_course(f'{self.prefix}-NORM', credits=3.0)
        c_retake = self.make_course(f'{self.prefix}-RET', credits=3.0)
        c_improv = self.make_course(f'{self.prefix}-IMP', credits=2.5)

        # Tạo kết quả học vụ quá khứ để enrollment tự xác định đúng retake & improvement
        self.publish_record(self.student_a, c_retake, is_passed=False, semester=self.past_semester)
        self.publish_record(self.student_a, c_improv, is_passed=True, semester=self.past_semester)

        sec_norm = self.make_section(f'{self.prefix}-SN', course=c_norm)
        sec_ret = self.make_section(f'{self.prefix}-SR', course=c_retake)
        sec_imp = self.make_section(f'{self.prefix}-SI', course=c_improv)

        enr_norm = self.enroll_student(self.student_a, sec_norm, allow_override=False)
        enr_ret = self.enroll_student(self.student_a, sec_ret, allow_override=False)
        enr_imp = self.enroll_student(self.student_a, sec_imp, allow_override=False)

        self.assertEqual(enr_norm.enrollment_type, 'normal')
        self.assertEqual(enr_ret.enrollment_type, 'retake')
        self.assertEqual(enr_imp.enrollment_type, 'improvement')

        # Đơn giá lẻ 333,333 VND để kiểm chứng làm tròn ROUND_HALF_UP & không lệch trên hóa đơn
        self.make_fee_schedule(
            code=f'{self.prefix}-FEE-333',
            currency_id=self.vnd.id,
            unit_price_per_credit=333333.0,
            retake_multiplier=1.25,
            improvement_multiplier=1.15,
        )
        # Miễn giảm 33.33% trần 500,000 VND
        self.make_exemption(
            self.student_a,
            code=f'{self.prefix}-EX-PCT',
            currency_id=self.vnd.id,
            discount_type='percent',
            discount_percent=33.33,
            max_discount_amount=500000.0,
        )

        batch = self.make_billing_batch(code=f'{self.prefix}-B-03')
        batch.action_generate_charges_and_invoices()

        charges = self.charges_model.search([
            ('student_id', '=', self.student_a.id),
            ('semester_id', '=', self.semester.id),
        ], order='id asc')
        self.assertEqual(len(charges), 3)

        # Kiểm tra từng dòng tính bằng Decimal:
        # 1. Normal: 3.0 * 333,333 * 1.0 = 999,999; 33.33% -> 333,300; net = 666,699
        self.assertEqual(charges[0].gross_amount, 999999.0)
        self.assertEqual(charges[0].discount_amount, 333300.0)
        self.assertEqual(charges[0].net_amount, 666699.0)

        # 2. Retake: 3.0 * 333,333 * 1.25 = 1,249,998.75 -> 1,249,999; trần còn 500,000 - 333,300 = 166,700 -> net = 1,083,299
        self.assertEqual(charges[1].gross_amount, 1249999.0)
        self.assertEqual(charges[1].discount_amount, 166700.0)
        self.assertEqual(charges[1].net_amount, 1083299.0)

        # 3. Improvement: 2.5 * 333,333 * 1.15 = 958,332.375 -> 958,332; trần còn 0 -> discount = 0, net = 958,332
        self.assertEqual(charges[2].gross_amount, 958332.0)
        self.assertEqual(charges[2].discount_amount, 0.0)
        self.assertEqual(charges[2].net_amount, 958332.0)
        self.assertFalse(charges[2].exemption_id)

        invoices = charges.mapped('invoice_id')
        self.assertEqual(len(invoices), 1)
        inv = invoices[0]
        self.assertEqual(inv.move_type, 'out_invoice')
        self.assertEqual(inv.state, 'draft')
        self.assertEqual(len(inv.invoice_line_ids), 3)
        for line, charge in zip(inv.invoice_line_ids.sorted('id'), charges):
            self.assertEqual(line.quantity, 1.0)
            self.assertEqual(line.price_unit, charge.net_amount)
            self.assertFalse(line.tax_ids)

        expected_sum = sum(charges.mapped('net_amount'))
        self.assertEqual(inv.amount_total, expected_sum)
        self.assertEqual(batch.total_gross_amount, sum(charges.mapped('gross_amount')))
        self.assertEqual(batch.total_discount_amount, 500000.0)
        self.assertEqual(batch.total_net_amount, expected_sum)

    @mute_logger('odoo.sql_db')
    def test_04_billing_idempotency_unique_charge_key_and_batch_lifecycle(self):
        """TC-FIN-04: Sinh hóa đơn hàng loạt, idempotency 100% qua nhiều lần/nhiều đợt & UniqueIndex charge_key."""
        c1 = self.make_course(f'{self.prefix}-M1', credits=3.0)
        c2 = self.make_course(f'{self.prefix}-M2', credits=2.0)
        sec1 = self.make_section(f'{self.prefix}-S1', course=c1)
        sec2 = self.make_section(f'{self.prefix}-S2', course=c2)
        enr1 = self.enroll_student(self.student_a, sec1)
        enr2 = self.enroll_student(self.student_a, sec2)

        sched = self.make_fee_schedule(
            code=f'{self.prefix}-FEE',
            currency_id=self.vnd.id,
            unit_price_per_credit=500000.0,
        )

        # Cấm lập batch cho học kỳ Nháp hoặc hạn thanh toán < ngày lập
        with self.assertRaises(ValidationError):
            self.make_billing_batch(code=f'{self.prefix}-BAD-SEM', semester=self.draft_semester)
        with self.assertRaises((ValidationError, IntegrityError)), self.env.cr.savepoint():
            self.make_billing_batch(
                code=f'{self.prefix}-BAD-DATE',
                invoice_date=self.semester.start_date,
                due_date=self.semester.start_date - timedelta(days=1),
            )

        batch_1 = self.make_billing_batch(code=f'{self.prefix}-B1')
        batch_1.action_generate_charges_and_invoices()

        self.assertEqual(batch_1.state, 'generated')
        self.assertEqual(batch_1.generated_by_id, self.accountant)
        self.assertTrue(batch_1.generated_at)

        charges = self.charges_model.search([('semester_id', '=', self.semester.id)], order='id asc')
        self.assertEqual(len(charges), 2)
        expected_key_1 = f'TUIT-S{self.semester.id}-ST{self.student_a.id}-E{enr1.id}-REG'
        expected_key_2 = f'TUIT-S{self.semester.id}-ST{self.student_a.id}-E{enr2.id}-REG'
        self.assertEqual(set(charges.mapped('charge_key')), {expected_key_1, expected_key_2})

        moves = self.fin['account.move'].search([('tbu_semester_id', '=', self.semester.id)])
        self.assertEqual(len(moves), 1)
        inv = moves[0]
        self.assertEqual(inv.state, 'draft')
        self.assertEqual(inv.move_type, 'out_invoice')
        self.assertEqual(len(inv.invoice_line_ids), 2)
        self.assertEqual(inv.amount_total, 2500000.0)
        line_ids_before = set(inv.invoice_line_ids.ids)

        # Chạy lặp lại lần 2 và lần 3 trên batch_1
        batch_1.action_generate_charges_and_invoices()
        batch_1.action_generate_charges_and_invoices()

        # Tạo batch_2 cho cùng semester_id và chạy tiếp
        batch_2 = self.make_billing_batch(code=f'{self.prefix}-B2')
        batch_2.action_generate_charges_and_invoices()

        charges_after = self.charges_model.search([('semester_id', '=', self.semester.id)])
        moves_after = self.fin['account.move'].search([('tbu_semester_id', '=', self.semester.id)])
        self.assertEqual(charges_after.ids, charges.ids)
        self.assertEqual(moves_after.ids, moves.ids)
        self.assertEqual(set(inv.invoice_line_ids.ids), line_ids_before)
        self.assertEqual(inv.amount_total, 2500000.0)

        # Kiểm chứng DB UniqueIndex chặn tạo tay charge_key trùng
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.charges_model.create({
                'charge_key': expected_key_1,
                'charge_type': 'tuition',
                'company_id': self.company.id,
                'currency_id': self.vnd.id,
                'student_id': self.student_a.id,
                'semester_id': self.semester.id,
                'enrollment_id': enr1.id,
                'fee_schedule_id': sched.id,
                'enrollment_type_snapshot': 'normal',
                'credits_snapshot': 3.0,
                'unit_price': 500000.0,
                'multiplier': 1.0,
                'gross_amount': 1500000.0,
                'discount_amount': 0.0,
                'net_amount': 1500000.0,
                'state': 'draft',
            })

        # Bất biến batch sau khi generated & done
        with self.assertRaises(UserError):
            batch_1.write({'semester_id': self.past_semester.id})
        with self.assertRaises(UserError):
            batch_1.write({'journal_id': self.sale_journal.id})
        with self.assertRaises(UserError):
            batch_1.write({'state': 'done'})
        with self.assertRaises(UserError):
            batch_1.unlink()

        batch_1.action_done()
        self.assertEqual(batch_1.state, 'done')
        with self.assertRaises(UserError):
            batch_1.action_generate_charges_and_invoices()
        with self.assertRaises(UserError):
            batch_1.write({'name': 'Sửa sau khi chốt'})
        with self.assertRaises(UserError):
            batch_1.unlink()

        # Không cho sửa trực tiếp tbu.tuition.charge hoặc xóa charge đã invoiced
        with self.assertRaises(UserError):
            charges[0].write({'net_amount': 0.0})
        with self.assertRaises(UserError):
            charges[0].unlink()
