from datetime import timedelta

from lxml import html

from odoo import Command, fields
from odoo.tests import HttpCase, tagged

from .common import DEFAULT_PASSWORD, create_finance_fixtures


@tagged('post_install', '-at_install')
class TestTbuFinancePortal(HttpCase):
    password = DEFAULT_PASSWORD

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        fx = create_finance_fixtures(
            cls.env,
            prefix='FIN-PRT',
            year=2059,
            password=cls.password,
        )
        for key, value in vars(fx).items():
            setattr(cls, key, value)

        school = cls.env(user=cls.office)
        fin = cls.env(user=cls.accountant)

        # Tạo học phần cho hóa đơn posted chính (HK1: 3 TC x 500,000 = 1,500,000)
        # và học phần có rút lớp ở HK0 (1 TC x 300,000 = 300,000 -> out_refund 300,000)
        cls.course_posted = school['tbu.course'].create({
            'code': 'FINPRT-POSTED',
            'name': 'Học phần Đã Phát hành Hóa đơn',
            'credits': 3.0,
            'faculty_id': cls.faculty_a.id,
        })
        cls.course_refund = school['tbu.course'].create({
            'code': 'FINPRT-REFUND',
            'name': 'Học phần Ghi có Điều chỉnh',
            'credits': 1.0,
            'faculty_id': cls.faculty_a.id,
        })
        cls.course_b = school['tbu.course'].create({
            'code': 'FINPRT-SVB',
            'name': 'Học phần SV B',
            'credits': 2.0,
            'faculty_id': cls.faculty_b.id,
        })

        def _mk_sec(code, course, semester, day, slot):
            sec = school['tbu.class.section'].create({
                'code': code,
                'name': f'Lớp {code}',
                'semester_id': semester.id,
                'course_id': course.id,
                'max_capacity': 40,
                'lecturer_id': cls.lecturer_a.id,
            })
            school['tbu.class.schedule'].create({
                'section_id': sec.id,
                'room_id': cls.room_1.id,
                'day_of_week': day,
                'start_slot_id': slot.id,
                'end_slot_id': slot.id,
                'start_date': semester.start_date,
                'end_date': semester.end_date,
            })
            sec.action_open()
            return sec

        sec_posted = _mk_sec('FINPRT-SEC-1', cls.course_posted, cls.semester, '1', cls.slot_1)
        sec_b = _mk_sec('FINPRT-SEC-B', cls.course_b, cls.semester, '2', cls.slot_2)

        # Mở học kỳ thứ 2 (từ draft_semester) để tạo enrollment thật cho luồng out_refund
        cls.credit_semester = cls.draft_semester
        cls.credit_semester.with_user(cls.office).action_open()
        now = fields.Datetime.now()
        period_credit = school['tbu.enrollment.period'].create({
            'code': 'FINPRT-PER-0',
            'name': 'Đợt ĐKTC HK2 Portal',
            'semester_id': cls.credit_semester.id,
            'start_datetime': now - timedelta(days=2),
            'end_datetime': now + timedelta(days=7),
            'min_credits': 0.0,
            'max_credits': 100.0,
            'enforce_prerequisites': False,
            'allow_retake': True,
            'allow_cross_curriculum': True,
        })
        period_credit.action_open()
        sec_refund = _mk_sec('FINPRT-SEC-0', cls.course_refund, cls.credit_semester, '3', cls.slot_3)

        enr_posted = school['tbu.enrollment'].register_enrollment(cls.student_a, sec_posted, period=cls.period)
        enr_b = school['tbu.enrollment'].register_enrollment(
            cls.student_b, sec_b, period=cls.period, allow_override=True,
        )
        enr_refund = school['tbu.enrollment'].register_enrollment(
            cls.student_a, sec_refund, period=period_credit, allow_override=True,
        )

        # Biểu giá HK1 (500,000/TC) và HK2 (300,000/TC)
        sched_hk1 = fin['tbu.tuition.fee.schedule'].create({
            'code': 'FINPRT-FEE-HK1',
            'name': 'Biểu giá Portal HK1',
            'company_id': cls.company.id,
            'currency_id': cls.vnd.id,
            'effective_from_date': cls.semester.start_date,
            'semester_id': cls.semester.id,
            'unit_price_per_credit': 500000.0,
            'journal_id': cls.sale_journal.id,
            'income_account_id': cls.income_account.id,
        })
        sched_hk1.action_activate()

        sched_hk2 = fin['tbu.tuition.fee.schedule'].create({
            'code': 'FINPRT-FEE-HK2',
            'name': 'Biểu giá Portal HK2',
            'company_id': cls.company.id,
            'currency_id': cls.vnd.id,
            'effective_from_date': cls.credit_semester.start_date,
            'semester_id': cls.credit_semester.id,
            'unit_price_per_credit': 300000.0,
            'journal_id': cls.sale_journal.id,
            'income_account_id': cls.income_account.id,
        })
        sched_hk2.action_activate()

        # 1. Sinh và post hóa đơn HK1 cho SV A (1,500,000) & SV B (1,000,000)
        batch_hk1 = fin['tbu.tuition.billing.batch'].create({
            'code': 'FINPRT-BILL-HK1',
            'name': 'Đợt Portal HK1',
            'company_id': cls.company.id,
            'semester_id': cls.semester.id,
            'journal_id': cls.sale_journal.id,
            'income_account_id': cls.income_account.id,
            'invoice_date': cls.semester.start_date,
            'due_date': cls.semester.start_date + timedelta(days=30),
        })
        batch_hk1.action_generate_charges_and_invoices()

        charge_a_posted = fin['tbu.tuition.charge'].search([('enrollment_id', '=', enr_posted.id)], limit=1)
        charge_b_posted = fin['tbu.tuition.charge'].search([('enrollment_id', '=', enr_b.id)], limit=1)
        cls.inv_a_posted = charge_a_posted.invoice_id
        cls.inv_b_posted = charge_b_posted.invoice_id
        cls.inv_a_posted.action_post()
        cls.inv_b_posted.action_post()

        # Thanh toán 1 phần 500,000 cho inv_a_posted bằng account.payment.register dưới quyền user_accountant
        fin['account.payment.register'].with_context(
            active_model='account.move',
            active_ids=cls.inv_a_posted.ids,
        ).create({
            'journal_id': cls.cash_journal.id,
            'amount': 500000.0,
            'payment_date': cls.inv_a_posted.invoice_date,
        }).action_create_payments()

        # 2. Sinh hóa đơn HK2 (300,000) -> post -> rút môn -> sinh phiếu ghi có posted (300,000)
        batch_hk2 = fin['tbu.tuition.billing.batch'].create({
            'code': 'FINPRT-BILL-HK2',
            'name': 'Đợt Portal HK2',
            'company_id': cls.company.id,
            'semester_id': cls.credit_semester.id,
            'journal_id': cls.sale_journal.id,
            'income_account_id': cls.income_account.id,
            'invoice_date': cls.credit_semester.start_date,
            'due_date': cls.credit_semester.start_date + timedelta(days=15),
        })
        batch_hk2.action_generate_charges_and_invoices()
        charge_hk2 = fin['tbu.tuition.charge'].search([('enrollment_id', '=', enr_refund.id)], limit=1)
        inv_hk2 = charge_hk2.invoice_id
        inv_hk2.action_post()

        enr_refund.with_user(cls.office).drop_enrollment(reason='Rút học phần tạo ghi có', ignore_min_credits=True)
        batch_hk2.action_generate_charges_and_invoices()
        drop_charge_hk2 = fin['tbu.tuition.charge'].search([
            ('enrollment_id', '=', enr_refund.id),
            ('charge_type', '=', 'drop_adjustment'),
        ], limit=1)
        cls.refund_a_posted = drop_charge_hk2.invoice_id
        cls.refund_a_posted.action_post()

        # 3. Tạo 1 hóa đơn draft (999,000) và 1 hóa đơn cancel (888,000) của SV A (phải bị ẩn tuyệt đối)
        cls.inv_a_draft = fin['account.move'].create({
            'move_type': 'out_invoice',
            'company_id': cls.company.id,
            'partner_id': cls.student_a.partner_id.id,
            'journal_id': cls.sale_journal.id,
            'currency_id': cls.vnd.id,
            'tbu_student_id': cls.student_a.id,
            'tbu_semester_id': cls.semester.id,
            'tbu_billing_batch_id': batch_hk1.id,
            'ref': 'HIDDEN-DRAFT-REF-999',
            'invoice_line_ids': [Command.create({
                'name': 'FINPRT-HIDDEN-DRAFT — 999,000',
                'quantity': 1.0,
                'price_unit': 999000.0,
                'account_id': cls.income_account.id,
                'tax_ids': [Command.clear()],
            })],
        })
        cls.inv_a_cancel = fin['account.move'].create({
            'move_type': 'out_invoice',
            'company_id': cls.company.id,
            'partner_id': cls.student_a.partner_id.id,
            'journal_id': cls.sale_journal.id,
            'currency_id': cls.vnd.id,
            'tbu_student_id': cls.student_a.id,
            'tbu_semester_id': cls.semester.id,
            'tbu_billing_batch_id': batch_hk1.id,
            'ref': 'HIDDEN-CANCEL-REF-888',
            'invoice_line_ids': [Command.create({
                'name': 'FINPRT-HIDDEN-CANCEL — 888,000',
                'quantity': 1.0,
                'price_unit': 888000.0,
                'account_id': cls.income_account.id,
                'tax_ids': [Command.clear()],
            })],
        })
        cls.inv_a_cancel.button_cancel()
        cls.env.flush_all()

    def _login(self, user):
        self.authenticate(user.login, self.password)

    def _get(self, path, expected_status):
        response = self.url_open(path, allow_redirects=False)
        self.assertEqual(response.status_code, expected_status, path)
        return response

    def test_10_student_portal_finance_and_hide_draft_cancel(self):
        """TC-FIN-10: Portal công nợ SV (/my/tbu/student, /finance, /finance/invoice/<id>) & ẩn draft/cancel."""
        self.assertEqual(self.inv_a_posted.amount_total, 1500000.0)
        self.assertEqual(self.inv_a_posted.amount_residual, 1000000.0)
        self.assertEqual(self.inv_a_posted.payment_state, 'partial')
        self.assertEqual(self.refund_a_posted.state, 'posted')
        self.assertEqual(self.refund_a_posted.amount_total, 300000.0)

        self._login(self.student_user_a)

        # 1. Dashboard /my/tbu/student: kiểm tra XPath hooks & không lộ draft/cancel
        dash = self._get('/my/tbu/student', 200)
        dash_doc = html.fromstring(dash.text)
        sidebar_hrefs = dash_doc.xpath("//*[@id='tbu_portal_student_sidebar_links']//a/@href")
        card_hrefs = dash_doc.xpath("//*[@id='tbu_portal_student_cards']//a/@href")
        self.assertIn('/my/tbu/student/finance', sidebar_hrefs)
        self.assertIn('/my/tbu/student/finance', card_hrefs)
        self.assertNotIn('999,000', dash.text)
        self.assertNotIn('888,000', dash.text)

        # 2. Trang tổng hợp /my/tbu/student/finance (kể cả truyền ?student_id=<SV B> vẫn chỉ trả SV A)
        fin_page = self._get(f'/my/tbu/student/finance?student_id={self.student_b.id}', 200)
        self.assertIn(self.student_a.student_code, fin_page.text)
        self.assertIn(self.inv_a_posted.name, fin_page.text)
        self.assertIn(self.refund_a_posted.name, fin_page.text)
        self.assertIn(self.course_posted.code, fin_page.text)
        self.assertIn(self.course_refund.code, fin_page.text)
        self.assertIn(f'/my/tbu/student/finance/invoice/{self.inv_a_posted.id}', fin_page.text)
        self.assertIn(f'/my/tbu/student/finance/invoice/{self.refund_a_posted.id}', fin_page.text)

        # Tuyệt đối không rò rỉ hóa đơn draft/cancel hoặc dữ liệu SV B
        for secret in (
            'FINPRT-HIDDEN-DRAFT',
            'FINPRT-HIDDEN-CANCEL',
            '999,000',
            '888,000',
            self.inv_b_posted.name,
            self.student_b.student_code,
            self.student_b.name,
            self.course_b.code,
        ):
            self.assertNotIn(secret, fin_page.text)

        # Lọc theo semester_code HK1 -> chỉ hiện inv_a_posted, ẩn refund_a_posted (HK2)
        filtered = self._get(f'/my/tbu/student/finance?semester_code={self.semester.code}', 200)
        self.assertIn(self.inv_a_posted.name, filtered.text)
        self.assertNotIn(self.refund_a_posted.name, filtered.text)

        # 3. Trang chi tiết hóa đơn posted & phiếu ghi có posted
        inv_detail = self._get(f'/my/tbu/student/finance/invoice/{self.inv_a_posted.id}', 200)
        self.assertIn(self.inv_a_posted.name, inv_detail.text)
        self.assertIn(self.course_posted.code, inv_detail.text)
        self.assertIn(self.semester.name, inv_detail.text)
        self.assertIn('1,500,000', inv_detail.text)
        self.assertIn('500,000', inv_detail.text)
        self.assertIn('1,000,000', inv_detail.text)

        refund_detail = self._get(f'/my/tbu/student/finance/invoice/{self.refund_a_posted.id}', 200)
        self.assertIn(self.refund_a_posted.name, refund_detail.text)
        self.assertIn(self.course_refund.code, refund_detail.text)
        self.assertIn(self.credit_semester.name, refund_detail.text)
        self.assertIn('300,000', refund_detail.text)

    def test_11_portal_anti_idor_roles_and_anonymous(self):
        """TC-FIN-11: Portal chống IDOR (403), chặn draft/cancel/999999 (403), sai vai trò (403) & chưa đăng nhập (302/303)."""
        # (a, b, c) SV A truy cập hóa đơn SV B, draft/cancel của SV A hoặc ID không tồn tại -> 403
        self._login(self.student_user_a)
        for denied_id in (
            self.inv_b_posted.id,
            self.inv_a_draft.id,
            self.inv_a_cancel.id,
            999999,
        ):
            self._get(f'/my/tbu/student/finance/invoice/{denied_id}', 403)

        # (d) Giảng viên, Phòng Đào tạo, Kế toán, Lãnh đạo Khoa, Sys Admin, Internal, Portal thường -> 403
        for wrong_user in (
            self.lecturer_user_a,
            self.office,
            self.accountant,
            self.leader,
            self.admin,
            self.internal,
            self.portal,
        ):
            self._login(wrong_user)
            self._get('/my/tbu/student/finance', 403)
            self._get(f'/my/tbu/student/finance/invoice/{self.inv_a_posted.id}', 403)

        # (e) Chưa đăng nhập -> redirect login (302/303)
        self.authenticate(None, None)
        for path in (
            '/my/tbu/student/finance',
            f'/my/tbu/student/finance/invoice/{self.inv_a_posted.id}',
        ):
            resp = self.url_open(path, allow_redirects=False)
            self.assertIn(resp.status_code, (302, 303), path)
            self.assertIn('/web/login', resp.headers.get('Location', ''), path)

    def test_12_portal_summarizes_each_invoice_currency_separately(self):
        foreign_invoice = self.env(user=self.accountant)['account.move'].create({
            'move_type': 'out_invoice',
            'company_id': self.company.id,
            'partner_id': self.student_a.partner_id.id,
            'journal_id': self.sale_journal.id,
            'currency_id': self.usd.id,
            'invoice_date': self.credit_semester.start_date,
            'tbu_student_id': self.student_a.id,
            'tbu_semester_id': self.credit_semester.id,
            'invoice_line_ids': [Command.create({
                'name': 'FINPRT-USD',
                'quantity': 1.0,
                'price_unit': 127.45,
                'account_id': self.income_account.id,
                'tax_ids': [Command.clear()],
            })],
        })
        foreign_invoice.action_post()

        def amounts(root, currency):
            return root.xpath(
                './/*[@data-currency=$currency]//span[@class="oe_currency_value"]/text()',
                currency=currency,
            )

        self._login(self.student_user_a)
        dashboard = html.fromstring(self._get('/my/tbu/student', 200).text)
        card = dashboard.get_element_by_id('tbu_portal_student_card_finance')
        self.assertEqual(amounts(card, 'USD'), ['127.45', '127.45'])
        self.assertEqual(amounts(card, 'VND'), ['1,000,000', '1,500,000'])

        finance = html.fromstring(self._get('/my/tbu/student/finance', 200).text)
        self.assertEqual(amounts(finance, 'USD'), ['127.45', '0.00', '0.00', '127.45'])
        self.assertEqual(amounts(finance, 'VND'), ['1,800,000', '300,000', '500,000', '1,000,000'])

        path = f'/my/tbu/student/finance?semester_code={self.semester.code}'
        filtered = html.fromstring(self._get(path, 200).text)
        self.assertEqual(amounts(filtered, 'USD'), [])
        self.assertEqual(amounts(filtered, 'VND'), ['1,500,000', '0', '500,000', '1,000,000'])
