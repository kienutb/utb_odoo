from datetime import timedelta
from urllib.parse import urlsplit

from lxml import html

from odoo import fields
from odoo.tests import HttpCase, tagged

from .common import DEFAULT_PASSWORD, create_enrollment_fixtures


@tagged('post_install', '-at_install')
class TestEnrollmentPortal(HttpCase):
    password = DEFAULT_PASSWORD

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        fx = create_enrollment_fixtures(cls.env, prefix='ENR-PRT', year=2060, password=cls.password)
        for key, value in vars(fx).items():
            setattr(cls, key, value)

        now = fields.Datetime.now()
        school = cls.env(user=cls.office)
        cls.period = school['tbu.enrollment.period'].create({
            'code': 'DKTC-PRT-01',
            'name': 'Đợt ĐKTC Portal Test',
            'semester_id': cls.semester.id,
            'start_datetime': now - timedelta(days=1),
            'end_datetime': now + timedelta(days=7),
            'min_credits': 0.0,
            'max_credits': 24.0,
            'enforce_prerequisites': False,
            'allow_retake': True,
            'allow_cross_curriculum': True,
        })
        cls.period.action_open()

        cls.sec_a1 = cls._make_section(
            school, 'PRT-SEC-A1', cls.course_normal, cls.lecturer_a, day='1', slot=cls.slot_1, room=cls.room_1,
        )
        cls.sec_a2 = cls._make_section(
            school, 'PRT-SEC-A2', cls.course_normal, cls.lecturer_a, day='2', slot=cls.slot_2, room=cls.room_1,
        )
        cls.sec_lock = cls._make_section(
            school, 'PRT-SEC-LOCK', cls.course_normal_2, cls.lecturer_a, day='3', slot=cls.slot_3, room=cls.room_1,
        )
        cls.sec_b = cls._make_section(
            school, 'PRT-SEC-B', cls.course_outside, cls.lecturer_b, day='4', slot=cls.slot_1, room=cls.room_2,
        )
        cls.sec_draft = cls._make_section(
            school, 'PRT-SEC-DRAFT', cls.course_base, cls.lecturer_a, day='5', slot=cls.slot_1, room=cls.room_1, open_sec=False,
        )
        cls.sec_cancelled = cls._make_section(
            school, 'PRT-SEC-CNC', cls.course_prev, cls.lecturer_a, day='6', slot=cls.slot_1, room=cls.room_1,
        )
        cls.sec_cancelled.action_cancel()

        # Enroll Student B in sec_b for IDOR and Lecturer B tests
        cls.enr_b = school['tbu.enrollment'].register_enrollment(cls.student_b, cls.sec_b, period=cls.period)

    @classmethod
    def _make_section(cls, school, code, course, lecturer, day, slot, room, open_sec=True):
        section = school['tbu.class.section'].create({
            'code': code,
            'name': f'Lớp {code}',
            'semester_id': cls.semester.id,
            'course_id': course.id,
            'max_capacity': 40,
            'lecturer_id': lecturer.id,
        })
        school['tbu.class.schedule'].create({
            'section_id': section.id,
            'room_id': room.id,
            'day_of_week': day,
            'start_slot_id': slot.id,
            'end_slot_id': slot.id,
            'start_date': f'{cls.year}-05-05',
            'end_date': f'{cls.year}-08-15',
        })
        if open_sec:
            section.action_open()
        return section

    def _login(self, user):
        self.authenticate(user.login, self.password)

    def _get(self, path, expected_status):
        response = self.url_open(path, allow_redirects=False)
        self.assertEqual(response.status_code, expected_status, path)
        return response

    def _extract_csrf_token(self, html_text):
        doc = html.fromstring(html_text)
        tokens = doc.xpath("//input[@name='csrf_token']/@value")
        self.assertTrue(tokens, 'Không tìm thấy csrf_token trong form Portal')
        return tokens[0]

    def test_09_student_portal_e2e_csrf_and_idor(self):
        """TC-ENR-09: Student portal E2E register/swap/drop/schedule, CSRF & anti-IDOR."""
        self._login(self.student_user_a)

        # Dashboard XPath hooks
        dash = self._get('/my/tbu/student', 200)
        dash_doc = html.fromstring(dash.text)
        sidebar_hrefs = dash_doc.xpath("//*[@id='tbu_portal_student_sidebar_links']//a/@href")
        card_hrefs = dash_doc.xpath("//*[@id='tbu_portal_student_cards']//a/@href")
        self.assertIn('/my/tbu/student/enrollment', sidebar_hrefs)
        self.assertIn('/my/tbu/student/schedule', sidebar_hrefs)
        self.assertIn('/my/tbu/student/enrollment', card_hrefs)
        self.assertIn('/my/tbu/student/schedule', card_hrefs)

        # GET enrollment page (and verify forged ?student_id=B is ignored)
        page = self._get(f'/my/tbu/student/enrollment?student_id={self.student_b.id}', 200)
        self.assertIn(self.period.code, page.text)
        self.assertIn(self.sec_a1.code, page.text)
        self.assertIn(self.student_a.student_code, page.text)
        self.assertNotIn(self.student_b.student_code, page.text)
        self.assertNotIn(self.student_b.name, page.text)
        csrf_token = self._extract_csrf_token(page.text)

        # Missing CSRF token on POST -> 400
        no_csrf = self.url_open(
            '/my/tbu/student/enrollment/register',
            method='POST',
            data={'section_id': str(self.sec_a1.id)},
            allow_redirects=False,
        )
        self.assertEqual(no_csrf.status_code, 400)

        # POST register with CSRF & forged student_id=B -> registers Student A (303)
        reg_resp = self.url_open(
            '/my/tbu/student/enrollment/register',
            method='POST',
            data={
                'csrf_token': csrf_token,
                'section_id': str(self.sec_a1.id),
                'period_id': str(self.period.id),
                'student_id': str(self.student_b.id),
                'idempotency_key': 'PRT-REG-A1',
            },
            allow_redirects=False,
        )
        self.assertEqual(reg_resp.status_code, 303)
        self.assertEqual(urlsplit(reg_resp.headers['Location']).path, '/my/tbu/student/enrollment')

        self.env.invalidate_all()
        Enrollment = self.env['tbu.enrollment'].with_user(self.office)
        enr_a1 = Enrollment.search([
            ('student_id', '=', self.student_a.id),
            ('section_id', '=', self.sec_a1.id),
            ('state', '=', 'enrolled'),
        ], limit=1)
        self.assertTrue(enr_a1)
        self.assertFalse(Enrollment.search([
            ('student_id', '=', self.student_b.id),
            ('section_id', '=', self.sec_a1.id),
            ('state', '=', 'enrolled'),
        ]))

        # POST swap sec_a1 -> sec_a2
        page_after_reg = self._get('/my/tbu/student/enrollment', 200)
        csrf_token = self._extract_csrf_token(page_after_reg.text)
        swap_resp = self.url_open(
            '/my/tbu/student/enrollment/swap',
            method='POST',
            data={
                'csrf_token': csrf_token,
                'old_enrollment_id': str(enr_a1.id),
                'new_section_id': str(self.sec_a2.id),
                'idempotency_key': 'PRT-SWAP-A2',
            },
            allow_redirects=False,
        )
        self.assertEqual(swap_resp.status_code, 303)
        self.env.invalidate_all()
        self.assertEqual(enr_a1.state, 'dropped')
        enr_a2 = Enrollment.search([
            ('student_id', '=', self.student_a.id),
            ('section_id', '=', self.sec_a2.id),
            ('state', '=', 'enrolled'),
        ], limit=1)
        self.assertTrue(enr_a2)

        # POST drop enr_a2
        page_after_swap = self._get('/my/tbu/student/enrollment', 200)
        csrf_token = self._extract_csrf_token(page_after_swap.text)
        drop_resp = self.url_open(
            '/my/tbu/student/enrollment/drop',
            method='POST',
            data={
                'csrf_token': csrf_token,
                'enrollment_id': str(enr_a2.id),
                'reason': 'Rút qua Portal',
            },
            allow_redirects=False,
        )
        self.assertEqual(drop_resp.status_code, 303)
        self.env.invalidate_all()
        self.assertEqual(enr_a2.state, 'dropped')

        # Enroll in sec_lock, lock it from office, verify /my/tbu/student/schedule still shows it
        reg_lock = self.url_open(
            '/my/tbu/student/enrollment/register',
            method='POST',
            data={
                'csrf_token': csrf_token,
                'section_id': str(self.sec_lock.id),
                'idempotency_key': 'PRT-REG-LOCK',
            },
            allow_redirects=False,
        )
        self.assertEqual(reg_lock.status_code, 303)
        self.env.invalidate_all()
        self.sec_lock.with_user(self.office).action_lock()
        self.env.flush_all()

        sched_page = self._get('/my/tbu/student/schedule', 200)
        self.assertIn(self.sec_lock.code, sched_page.text)
        self.assertIn(self.room_1.code, sched_page.text)

        # IDOR: Student A tries to drop/swap Student B's enrollment -> 403
        for route, payload in [
            ('/my/tbu/student/enrollment/drop', {'csrf_token': csrf_token, 'enrollment_id': str(self.enr_b.id)}),
            ('/my/tbu/student/enrollment/drop', {'csrf_token': csrf_token, 'section_id': str(self.sec_b.id)}),
            ('/my/tbu/student/enrollment/swap', {
                'csrf_token': csrf_token,
                'old_enrollment_id': str(self.enr_b.id),
                'new_section_id': str(self.sec_a1.id),
            }),
        ]:
            resp = self.url_open(route, method='POST', data=payload, allow_redirects=False)
            self.assertEqual(resp.status_code, 403, route)

    def test_10_lecturer_portal_schedule_students_and_idor(self):
        """TC-ENR-10: Lecturer portal schedule & student roster (0 PII) + anti-IDOR + role isolation."""
        # Enroll Student A into sec_a1 (assigned to lecturer_a)
        enr_a = self.env['tbu.enrollment'].with_user(self.office).register_enrollment(
            self.student_a, self.sec_a1, period=self.period, idempotency_key='PRT-LEC-A1',
        )
        self.env.flush_all()
        self.assertTrue(enr_a)

        self._login(self.lecturer_user_a)
        lec_dash = self._get('/my/tbu/lecturer', 200)
        lec_doc = html.fromstring(lec_dash.text)
        lec_sidebar = lec_doc.xpath("//*[@id='tbu_portal_lecturer_sidebar_links']//a/@href")
        lec_cards = lec_doc.xpath("//*[@id='tbu_portal_lecturer_cards']//a/@href")
        self.assertIn('/my/tbu/lecturer/schedule', lec_sidebar)
        self.assertIn('/my/tbu/lecturer/schedule', lec_cards)

        # Lecturer A sees own open/locked/closed sections only
        lec_sched = self._get('/my/tbu/lecturer/schedule', 200)
        self.assertIn(self.sec_a1.code, lec_sched.text)
        self.assertNotIn(self.sec_b.code, lec_sched.text)
        self.assertNotIn(self.sec_draft.code, lec_sched.text)
        self.assertNotIn(self.sec_cancelled.code, lec_sched.text)

        # Lecturer A sees enrolled student roster without PII
        roster = self._get(f'/my/tbu/lecturer/sections/{self.sec_a1.id}/students', 200)
        self.assertIn(self.student_a.student_code, roster.text)
        self.assertIn(self.student_a.name, roster.text)
        self.assertNotIn(self.student_a.national_id, roster.text)
        self.assertNotIn(self.student_a.personal_phone, roster.text)
        self.assertNotIn(self.student_a.personal_email, roster.text)

        # IDOR: Lecturer A accessing Lecturer B's section, draft, cancelled, or nonexistent ID -> 403
        for forbidden_sec_id in (self.sec_b.id, self.sec_draft.id, self.sec_cancelled.id, 999999):
            self._get(f'/my/tbu/lecturer/sections/{forbidden_sec_id}/students', 403)

        # Cross-role & plain user isolation
        for user in (self.student_user_a, self.portal, self.internal, self.office):
            self._login(user)
            self._get('/my/tbu/lecturer/schedule', 403)
            self._get(f'/my/tbu/lecturer/sections/{self.sec_a1.id}/students', 403)
            if user != self.student_user_a:
                self._get('/my/tbu/student/enrollment', 403)
                self._get('/my/tbu/student/schedule', 403)

        self._login(self.lecturer_user_a)
        self._get('/my/tbu/student/enrollment', 403)
        self._get('/my/tbu/student/schedule', 403)

        # Anonymous user redirected to /web/login (303)
        self.authenticate(None, None)
        for path in (
            '/my/tbu/student/enrollment',
            '/my/tbu/student/schedule',
            '/my/tbu/lecturer/schedule',
            f'/my/tbu/lecturer/sections/{self.sec_a1.id}/students',
        ):
            resp = self._get(path, 303)
            self.assertEqual(urlsplit(resp.headers['Location']).path, '/web/login')
