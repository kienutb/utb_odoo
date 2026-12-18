from datetime import timedelta
from decimal import Decimal

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.tbu_finance.models.finance_math import (
    compute_tuition_amounts,
    quantize_money,
)

from .common import FinanceCase


@tagged('post_install', '-at_install')
class TestTbuFinanceScheduleExemption(FinanceCase):

    prefix = 'FIN-SCH'
    year = 2055

    def test_01_fee_schedule_versioning_and_specificity_resolution(self):
        """TC-FIN-01: Biểu giá phiên bản hóa & ưu tiên độ khớp resolve_fee_schedule."""
        # Ngành phụ khác hệ/trình độ để kiểm thử fallback Mặc định (400,000)
        major_other = self.school['tbu.major'].create({
            'code': f'{self.prefix}-MO',
            'name': 'Thạc sĩ Vừa làm vừa học',
            'faculty_id': self.faculty_b.id,
            'department_id': self.dept_b.id,
            'degree_level': 'master',
            'training_type': 'in_service',
        })
        cohort_other = self.school['tbu.cohort'].create({
            'code': f'{self.prefix}-K99',
            'name': 'Khóa K99',
            'admission_year': 2030,
        })

        sv_k20_cntt = self.student_a  # cohort_k20, major_a (bachelor, regular)
        sv_k21_cntt = self.make_extra_student(
            f'{self.prefix}-K21-CNTT', major=self.major_a, cohort=self.cohort_k21,
        )
        sv_k20_kt = self.make_extra_student(
            f'{self.prefix}-K20-KT', major=self.major_b, cohort=self.cohort_k20,
        )
        sv_k21_kt = self.student_b  # cohort_k21, major_b (bachelor, regular)
        sv_other = self.make_extra_student(
            f'{self.prefix}-OTHER', major=major_other, cohort=cohort_other,
        )

        # Trước khi có biểu giá active -> ValidationError (0 hard-code)
        with self.assertRaises(ValidationError):
            self.schedules_model.resolve_fee_schedule(sv_k20_cntt, self.semester)

        eff_from = self.semester.start_date
        # Tạo 5 biểu giá active cùng ngày hiệu lực
        sched_default = self.make_fee_schedule(
            code=f'{self.prefix}-DEF',
            unit_price_per_credit=400000.0,
            effective_from_date=eff_from,
        )
        sched_regular = self.make_fee_schedule(
            code=f'{self.prefix}-REG',
            unit_price_per_credit=420000.0,
            effective_from_date=eff_from,
            degree_level='bachelor',
            training_type='regular',
        )
        sched_k20 = self.make_fee_schedule(
            code=f'{self.prefix}-K20',
            unit_price_per_credit=450000.0,
            effective_from_date=eff_from,
            cohort_ids=[Command.set([self.cohort_k20.id])],
        )
        sched_cntt = self.make_fee_schedule(
            code=f'{self.prefix}-CNTT',
            unit_price_per_credit=500000.0,
            effective_from_date=eff_from,
            major_ids=[Command.set([self.major_a.id])],
        )
        sched_k20_cntt = self.make_fee_schedule(
            code=f'{self.prefix}-K20-CNTT',
            unit_price_per_credit=550000.0,
            effective_from_date=eff_from,
            cohort_ids=[Command.set([self.cohort_k20.id])],
            major_ids=[Command.set([self.major_a.id])],
        )

        # Biểu giá nháp, lưu trữ, hết hạn hoặc khác học kỳ không bao giờ được chọn
        self.make_fee_schedule(
            code=f'{self.prefix}-DRAFT',
            activate=False,
            unit_price_per_credit=999000.0,
            effective_from_date=eff_from,
            cohort_ids=[Command.set([self.cohort_k20.id])],
            major_ids=[Command.set([self.major_a.id])],
            semester_id=self.semester.id,
        )
        sched_arch = self.make_fee_schedule(
            code=f'{self.prefix}-ARCH',
            unit_price_per_credit=888000.0,
            effective_from_date=eff_from,
            cohort_ids=[Command.set([self.cohort_k20.id])],
            major_ids=[Command.set([self.major_a.id])],
            semester_id=self.semester.id,
        )
        sched_arch.action_archive_schedule()
        sched_exp = self.make_fee_schedule(
            code=f'{self.prefix}-EXP',
            unit_price_per_credit=777000.0,
            effective_from_date=eff_from - timedelta(days=60),
            effective_to_date=eff_from - timedelta(days=10),
            cohort_ids=[Command.set([self.cohort_k20.id])],
            major_ids=[Command.set([self.major_a.id])],
        )
        self.make_fee_schedule(
            code=f'{self.prefix}-OTHER-SEM',
            unit_price_per_credit=666000.0,
            effective_from_date=eff_from,
            semester_id=self.past_semester.id,
            cohort_ids=[Command.set([self.cohort_k20.id])],
            major_ids=[Command.set([self.major_a.id])],
        )

        self.assertEqual(
            self.schedules_model.resolve_fee_schedule(sv_k20_cntt, self.semester),
            sched_k20_cntt,
        )
        self.assertEqual(
            self.schedules_model.resolve_fee_schedule(sv_k21_cntt, self.semester),
            sched_cntt,
        )
        self.assertEqual(
            self.schedules_model.resolve_fee_schedule(sv_k20_kt, self.semester),
            sched_k20,
        )
        self.assertEqual(
            self.schedules_model.resolve_fee_schedule(sv_k21_kt, self.semester),
            sched_regular,
        )
        self.assertEqual(
            self.schedules_model.resolve_fee_schedule(sv_other, self.semester),
            sched_default,
        )

        # Kiểm tra ranh giới hiệu lực: đúng ngày cuối của biểu giá cũ khớp sched_exp;
        # khoảng trống trước ngày hiệu lực chính thức (eff_from - 1 ngày) không có biểu giá khớp -> ValidationError
        self.assertEqual(
            self.schedules_model.resolve_fee_schedule(
                sv_k20_cntt,
                self.semester,
                target_date=eff_from - timedelta(days=10),
            ),
            sched_exp,
        )
        with self.assertRaises(ValidationError):
            self.schedules_model.resolve_fee_schedule(
                sv_k20_cntt,
                self.semester,
                target_date=eff_from - timedelta(days=1),
            )

        # Nếu có biểu giá mới hơn cùng độ khớp -> ưu tiên ngày hiệu lực mới hơn
        sched_k20_cntt_v2 = self.make_fee_schedule(
            code=f'{self.prefix}-K20-CNTT-V2',
            unit_price_per_credit=600000.0,
            effective_from_date=eff_from + timedelta(days=5),
            cohort_ids=[Command.set([self.cohort_k20.id])],
            major_ids=[Command.set([self.major_a.id])],
        )
        self.assertEqual(
            self.schedules_model.resolve_fee_schedule(
                sv_k20_cntt,
                self.semester,
                target_date=eff_from + timedelta(days=10),
            ),
            sched_k20_cntt_v2,
        )

    @mute_logger('odoo.sql_db')
    def test_02_db_constraints_and_immutability(self):
        """TC-FIN-02: UniqueIndex, CHECK constraints & bất biến Biểu giá / Miễn giảm / Đợt tính."""
        # 1. UniqueIndex không phân biệt hoa/thường
        sched = self.make_fee_schedule(code=f'{self.prefix}-FEE-01', activate=False)
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.make_fee_schedule(code=f'{self.prefix.lower()}-fee-01', activate=False)

        ex = self.make_exemption(self.student_a, code=f'{self.prefix}-EX-01', approve=False)
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.make_exemption(self.student_a, code=f'{self.prefix.lower()}-ex-01', approve=False)

        self.make_billing_batch(code=f'{self.prefix}-BILL-01')
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.make_billing_batch(code=f'{self.prefix.lower()}-bill-01')

        # 2. Định dạng code và CHECK constraints của Fee Schedule
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.make_fee_schedule(code='INVALID CODE!', activate=False)

        for bad_vals in (
            {'unit_price_per_credit': 0.0},
            {'unit_price_per_credit': -100000.0},
            {'retake_multiplier': 0.0},
            {'improvement_multiplier': -1.0},
            {'effective_to_date': self.semester.start_date - timedelta(days=1)},
        ):
            with self.subTest(bad_schedule=bad_vals):
                with self.assertRaises((ValidationError, IntegrityError)), self.env.cr.savepoint():
                    self.make_fee_schedule(activate=False, **bad_vals)

        # 3. CHECK constraints của Exemption
        for bad_ex in (
            {'discount_type': 'percent', 'discount_percent': 0.0},
            {'discount_type': 'percent', 'discount_percent': -5.0},
            {'discount_type': 'percent', 'discount_percent': 101.0},
            {'discount_type': 'percent', 'discount_percent': 50.0, 'max_discount_amount': -1.0},
            {'discount_type': 'fixed_amount', 'discount_amount': 0.0},
            {'discount_type': 'fixed_amount', 'discount_amount': -50000.0},
            {'effective_to_date': self.semester.start_date - timedelta(days=1)},
        ):
            with self.subTest(bad_exemption=bad_ex):
                with self.assertRaises((ValidationError, IntegrityError)), self.env.cr.savepoint():
                    self.make_exemption(self.student_a, approve=False, **bad_ex)

        # 4. Bất biến Biểu giá sau khi kích hoạt / lưu trữ
        with self.assertRaises(UserError):
            self.make_fee_schedule(code=f'{self.prefix}-BADSTATE', activate=False, state='active')
        with self.assertRaises(UserError):
            sched.write({'state': 'active'})

        sched.action_activate()
        self.assertEqual(sched.state, 'active')
        for field_vals in (
            {'unit_price_per_credit': 700000.0},
            {'retake_multiplier': 2.0},
            {'improvement_multiplier': 2.0},
            {'effective_from_date': self.semester.start_date + timedelta(days=1)},
            {'cohort_ids': [Command.set([self.cohort_k20.id])]},
            {'major_ids': [Command.set([self.major_a.id])]},
        ):
            with self.assertRaises(UserError):
                sched.write(field_vals)
        with self.assertRaises(UserError):
            sched.unlink()

        sched.action_archive_schedule()
        self.assertEqual(sched.state, 'archived')
        with self.assertRaises(UserError):
            sched.action_activate()
        with self.assertRaises(UserError):
            sched.unlink()

        # Biểu giá nháp chưa dùng -> xóa bình thường
        sched_draft = self.make_fee_schedule(code=f'{self.prefix}-DEL', activate=False)
        self.assertTrue(sched_draft.unlink())

        # 5. Bất biến Miễn giảm sau khi duyệt & chặn hủy nếu đã áp vào công nợ
        with self.assertRaises(UserError):
            self.make_exemption(self.student_a, code=f'{self.prefix}-EX-BAD', approve=False, state='approved')
        with self.assertRaises(UserError):
            ex.write({'state': 'approved'})

        ex.action_approve()
        self.assertEqual(ex.state, 'approved')
        self.assertEqual(ex.approved_by_id, self.accountant)
        self.assertTrue(ex.approved_at)
        for field_vals in (
            {'discount_percent': 80.0},
            {'discount_amount': 100000.0},
            {'max_discount_amount': 100000.0},
            {'student_id': self.student_b.id},
        ):
            with self.assertRaises(UserError):
                ex.write(field_vals)
        with self.assertRaises(UserError):
            ex.unlink()

        # Nếu miễn giảm chưa gán công nợ -> được hủy
        ex_unused = self.make_exemption(self.student_b, code=f'{self.prefix}-EX-UNUSED', approve=True)
        ex_unused.action_cancel()
        self.assertEqual(ex_unused.state, 'cancelled')
        with self.assertRaises(UserError):
            ex_unused.action_cancel()

        # Gắn ex vào một công nợ đã lập hóa đơn -> cấm hủy ex
        sec_use = self.make_section(f'{self.prefix}-SEC-EX')
        self.enroll_student(self.student_a, sec_use)
        sched_for_use = self.make_fee_schedule(code=f'{self.prefix}-FEE-EX', unit_price_per_credit=500000.0)
        batch = self.make_billing_batch(code=f'{self.prefix}-BILL-EX')
        batch.action_generate_charges_and_invoices()
        charge_ex = self.charges_model.search([
            ('student_id', '=', self.student_a.id),
            ('fee_schedule_id', '=', sched_for_use.id),
        ], limit=1)
        self.assertEqual(charge_ex.exemption_id, ex)
        self.assertEqual(charge_ex.state, 'invoiced')
        with self.assertRaises(UserError):
            ex.action_cancel()

    def test_03_decimal_rounding_multipliers_and_exemption_caps(self):
        """TC-FIN-03 (Toán học Decimal): VND/USD, ROUND_HALF_UP, học lại/cải thiện, percent+cap & fixed_amount."""
        # A. Kiểm thử hàm thuần Decimal (ROUND_HALF_UP) trên VND (0 decimals) & USD (2 decimals)
        self.assertEqual(quantize_money(Decimal('0.5'), 0), Decimal('1'))
        self.assertEqual(quantize_money(Decimal('958332.375'), 0), Decimal('958332'))
        self.assertEqual(quantize_money(Decimal('958332.5'), 0), Decimal('958333'))
        self.assertEqual(quantize_money(Decimal('375.185'), 2), Decimal('375.19'))

        # (a) Bình thường: 3.0 * 500,000 * 1.0 = 1,500,000 (VND)
        res_norm = compute_tuition_amounts(3.0, 500000.0, 1.0, 0)
        self.assertEqual(res_norm, {'gross_amount': 1500000.0, 'discount_amount': 0.0, 'net_amount': 1500000.0})

        # (b) Học lại: 3.0 * 500,000 * 1.25 = 1,875,000 (VND) & 3.0 * 100.05 * 1.25 = 375.1875 -> 375.19 (USD)
        res_retake_vnd = compute_tuition_amounts(3.0, 500000.0, 1.25, 0)
        self.assertEqual(res_retake_vnd['net_amount'], 1875000.0)
        res_retake_usd = compute_tuition_amounts(3.0, 100.05, 1.25, 2)
        self.assertEqual(res_retake_usd['net_amount'], 375.19)

        # (c) Học cải thiện: 2.5 * 333,333 * 1.15 = 958,332.375 -> 958,332 (VND)
        res_imp_vnd = compute_tuition_amounts(2.5, 333333.0, 1.15, 0)
        self.assertEqual(res_imp_vnd['net_amount'], 958332.0)
        res_imp_usd = compute_tuition_amounts(2.5, 100.01, 1.15, 2)
        self.assertEqual(res_imp_usd['net_amount'], 287.53)

        # (d) Miễn giảm 33.33% có trần max_discount_amount trên VND & USD
        res_pct_vnd = compute_tuition_amounts(
            3.0, 500000.0, 1.0, 0,
            discount_type='percent', discount_percent=33.33, max_discount_amount=400000.0,
        )
        self.assertEqual(res_pct_vnd, {'gross_amount': 1500000.0, 'discount_amount': 400000.0, 'net_amount': 1100000.0})
        res_pct_usd = compute_tuition_amounts(
            3.0, 125.55, 1.0, 2,
            discount_type='percent', discount_percent=33.33, max_discount_amount=100.00,
        )
        self.assertEqual(res_pct_usd, {'gross_amount': 376.65, 'discount_amount': 100.0, 'net_amount': 276.65})

        # B. Kiểm thử end-to-end qua ORM resolve_exemption_and_discount (trừ dần qua nhiều môn + không cộng dồn)
        # (e) SV A có fixed_amount = 500,000 qua 2 môn (300,000 và 1,000,000) -> 300,000 (net 0) & 200,000 (net 800,000)
        sv_fixed = self.make_extra_student(f'{self.prefix}-SV-FIX', major=self.major_a, cohort=self.cohort_k20)
        c_small = self.make_course(f'{self.prefix}-SMALL', credits=1.0)
        c_big = self.make_course(f'{self.prefix}-BIG', credits=2.0)
        c_extra = self.make_course(f'{self.prefix}-EXTRA', credits=3.0)
        sec_small = self.make_section(f'{self.prefix}-SEC-S', course=c_small)
        sec_big = self.make_section(f'{self.prefix}-SEC-B', course=c_big)
        sec_extra = self.make_section(f'{self.prefix}-SEC-E', course=c_extra)
        self.enroll_student(sv_fixed, sec_small, allow_override=True)
        self.enroll_student(sv_fixed, sec_big, allow_override=True)
        self.enroll_student(sv_fixed, sec_extra, allow_override=True)

        # Tạo thêm 1 chính sách yếu hơn (10%, gross 300k -> 30k) và 1 chính sách cố định 500k -> chỉ chọn 1 chính sách tốt nhất
        self.make_exemption(
            sv_fixed, code=f'{self.prefix}-WEAK',
            discount_type='percent', discount_percent=10.0,
        )
        ex_fixed = self.make_exemption(
            sv_fixed, code=f'{self.prefix}-FIX500',
            discount_type='fixed_amount', discount_amount=500000.0,
        )
        self.make_fee_schedule(
            code=f'{self.prefix}-FEE-VND',
            currency_id=self.vnd.id,
            unit_price_per_credit=500000.0,
            cohort_ids=[Command.set([self.cohort_k20.id])],
        )
        # Đặt c_small = 0.6 TC? Không: dùng unit_price 500,000 với 1 TC là 500,000; để có đúng 300,000 & 1,000,000:
        # Tạo course_300k (1.0 TC, unit_price=300,000) và course_1m (3.33 TC? Không: dùng unit_price=100,000 với 3 TC = 300k và 10 TC = 1M!)
        c_300k = self.make_course(f'{self.prefix}-C300', credits=3.0)
        c_1m = self.make_course(f'{self.prefix}-C1M', credits=10.0)
        sv_exact = self.make_extra_student(f'{self.prefix}-SV-EXACT', major=self.major_b, cohort=self.cohort_k21)
        sec_300 = self.make_section(f'{self.prefix}-S300', course=c_300k)
        sec_1m = self.make_section(f'{self.prefix}-S1M', course=c_1m)
        self.enroll_student(sv_exact, sec_300, allow_override=True)
        self.enroll_student(sv_exact, sec_1m, allow_override=True)
        ex_exact = self.make_exemption(
            sv_exact, code=f'{self.prefix}-FIX500-EXACT',
            currency_id=self.vnd.id,
            discount_type='fixed_amount', discount_amount=500000.0,
        )
        self.make_fee_schedule(
            code=f'{self.prefix}-FEE-100K',
            currency_id=self.vnd.id,
            unit_price_per_credit=100000.0,
            cohort_ids=[Command.set([self.cohort_k21.id])],
        )

        # Kiểm tra cả USD schedule cho sv_usd
        sv_usd = self.make_extra_student(f'{self.prefix}-SV-USD', major=self.major_b, cohort=self.cohort_k20)
        c_usd = self.make_course(f'{self.prefix}-CUSD', credits=3.0)
        sec_usd = self.make_section(f'{self.prefix}-SUSD', course=c_usd)
        self.enroll_student(sv_usd, sec_usd, allow_override=True)
        self.make_fee_schedule(
            code=f'{self.prefix}-FEE-USD',
            currency_id=self.usd.id,
            unit_price_per_credit=125.55,
            cohort_ids=[Command.set([self.cohort_k20.id])],
            major_ids=[Command.set([self.major_b.id])],
        )
        ex_usd = self.make_exemption(
            sv_usd, code=f'{self.prefix}-EX-USD',
            currency_id=self.usd.id,
            discount_type='percent', discount_percent=33.33, max_discount_amount=100.00,
        )

        batch = self.make_billing_batch(code=f'{self.prefix}-BILL-03')
        batch.action_generate_charges_and_invoices()

        charges_exact = self.charges_model.search(
            [('student_id', '=', sv_exact.id)], order='id asc',
        )
        self.assertEqual(len(charges_exact), 2)
        self.assertEqual(charges_exact[0].gross_amount, 300000.0)
        self.assertEqual(charges_exact[0].discount_amount, 300000.0)
        self.assertEqual(charges_exact[0].net_amount, 0.0)
        self.assertEqual(charges_exact[0].exemption_id, ex_exact)

        self.assertEqual(charges_exact[1].gross_amount, 1000000.0)
        self.assertEqual(charges_exact[1].discount_amount, 200000.0)
        self.assertEqual(charges_exact[1].net_amount, 800000.0)
        self.assertEqual(charges_exact[1].exemption_id, ex_exact)
        self.assertEqual(sum(charges_exact.mapped('discount_amount')), 500000.0)

        # Kiểm tra không cộng dồn và hết hạn mức ở môn thứ 3 cho sv_fixed
        charges_fixed = self.charges_model.search(
            [('student_id', '=', sv_fixed.id)], order='id asc',
        )
        self.assertEqual(charges_fixed[0].exemption_id, ex_fixed)
        self.assertEqual(charges_fixed[0].discount_amount, 500000.0)
        # Môn thứ 2 hết hạn mức fixed_amount (500k) -> chuyển sang weak 10% (100k) thay vì cộng dồn
        self.assertEqual(charges_fixed[1].discount_amount, 100000.0)

        # Kiểm tra USD charge khớp 2 chữ số thập phân
        charge_usd = self.charges_model.search([('student_id', '=', sv_usd.id)], limit=1)
        self.assertEqual(charge_usd.currency_id, self.usd)
        self.assertEqual(charge_usd.exemption_id, ex_usd)
        self.assertEqual(charge_usd.gross_amount, 376.65)
        self.assertEqual(charge_usd.discount_amount, 100.0)
        self.assertEqual(charge_usd.net_amount, 276.65)
        self.assertEqual(charge_usd.invoice_id.currency_id, self.usd)
        self.assertAlmostEqual(charge_usd.invoice_id.amount_total, 276.65, places=2)
