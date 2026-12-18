from io import BytesIO
from urllib.parse import urlsplit

from lxml import html
from openpyxl import load_workbook

from odoo.tests import HttpCase, tagged

from .common import DEFAULT_PASSWORD, create_grading_fixtures


@tagged('post_install', '-at_install')
class TestGradingPortal(HttpCase):
    password = DEFAULT_PASSWORD

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        fx = create_grading_fixtures(
            cls.env,
            prefix='GRD-PRT',
            year=2041,
            year_k26=2046,
            password=cls.password,
        )
        for key, value in vars(fx).items():
            setattr(cls, key, value)

        school = cls.env(user=cls.office)
        cls.course_pub = school['tbu.course'].create({
            'code': 'PRT-PUB',
            'name': 'Môn Đã Công Bố',
            'credits': 3.0,
            'faculty_id': cls.faculty_a.id,
        })
        cls.course_draft = school['tbu.course'].create({
            'code': 'PRT-DRF',
            'name': 'Môn Phiếu Nháp',
            'credits': 3.0,
            'faculty_id': cls.faculty_a.id,
        })

        def _mk_sec(code, course, lecturer, day, slot):
            sec = school['tbu.class.section'].create({
                'code': code,
                'name': f'Lớp {code}',
                'semester_id': cls.sem1.id,
                'course_id': course.id,
                'max_capacity': 60,
                'lecturer_id': lecturer.id,
            })
            school['tbu.class.schedule'].create({
                'section_id': sec.id,
                'room_id': cls.room_1.id,
                'day_of_week': day,
                'start_slot_id': slot.id,
                'end_slot_id': slot.id,
                'start_date': cls.sem1.start_date,
                'end_date': cls.sem1.end_date,
            })
            sec.action_open()
            return sec

        cls.sec_pub = _mk_sec('PRT-SEC-PUB', cls.course_pub, cls.lecturer_a, '5', cls.slot_2)
        cls.sec_draft_only = _mk_sec('PRT-SEC-DRF', cls.course_draft, cls.lecturer_a, '6', cls.slot_3)

        school['tbu.enrollment'].register_enrollment(cls.student_a, cls.sec_pub, period=cls.period_sem1)
        school['tbu.enrollment'].register_enrollment(cls.student_a, cls.sec_draft_only, period=cls.period_sem1)

        # Công bố phiếu điểm sec_pub cho SV A
        cls.sheet_pub = school['tbu.grade.sheet'].create({'section_id': cls.sec_pub.id})
        cls.sheet_pub.action_load_students()
        for cs in cls.sheet_pub.line_ids.component_score_ids:
            cs.write({'score': 8.5})
        cls.sheet_pub.action_submit()
        cls.sheet_pub.action_approve()
        cls.sheet_pub.action_publish()

        # Phiếu điểm nháp trên sec_draft_only (chưa công bố — không được lộ cho SV A)
        cls.sheet_draft_only = school['tbu.grade.sheet'].create({'section_id': cls.sec_draft_only.id})
        cls.sheet_draft_only.action_load_students()
        for cs in cls.sheet_draft_only.line_ids.component_score_ids:
            cs.write({'score': 5.0})

        # Phiếu điểm nháp cho GV A (sec_a) và GV B (sec_b) để test Portal GV & IDOR
        cls.sheet_a = school['tbu.grade.sheet'].create({'section_id': cls.sec_a.id})
        cls.sheet_a.action_load_students()
        cls.sheet_b = school['tbu.grade.sheet'].create({'section_id': cls.sec_b.id})
        cls.sheet_b.action_load_students()
        cls.env.flush_all()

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

    def test_11_student_portal_grades_export_and_anti_idor(self):
        """TC-GRD-11 (Student): /my/tbu/student/grades, PDF/XLSX export, ẩn điểm nháp & chống IDOR."""
        self._login(self.student_user_a)

        # Kiểm tra hook sidebar & dashboard card
        dash = self._get('/my/tbu/student', 200)
        dash_doc = html.fromstring(dash.text)
        sidebar_hrefs = dash_doc.xpath("//*[@id='tbu_portal_student_sidebar_links']//a/@href")
        card_hrefs = dash_doc.xpath("//*[@id='tbu_portal_student_cards']//a/@href")
        self.assertIn('/my/tbu/student/grades', sidebar_hrefs)
        self.assertIn('/my/tbu/student/grades', card_hrefs)

        # Xem bảng điểm (kể cả truyền ?student_id=<SV B> vẫn chỉ trả dữ liệu SV A & ẩn điểm nháp ORACLE-24)
        grades_page = self._get(f'/my/tbu/student/grades?student_id={self.student_b.id}', 200)
        self.assertIn(self.student_a.student_code, grades_page.text)
        self.assertIn(self.course_pub.code, grades_page.text)
        self.assertNotIn(self.course_draft.code, grades_page.text)
        self.assertNotIn(self.student_b.student_code, grades_page.text)
        self.assertNotIn(self.student_b.name, grades_page.text)

        # Tải bảng điểm PDF (bỏ qua ?student_id=<SV B>)
        pdf_resp = self._get(f'/my/tbu/student/transcript/pdf?student_id={self.student_b.id}', 200)
        self.assertTrue(pdf_resp.headers.get('Content-Type', '').startswith('application/pdf'))
        self.assertIn(self.student_a.student_code, pdf_resp.headers.get('Content-Disposition', ''))
        self.assertNotIn(self.student_b.student_code, pdf_resp.headers.get('Content-Disposition', ''))
        self.assertTrue(pdf_resp.content.startswith(b'%PDF-'))
        self.assertGreater(len(pdf_resp.content), 1000)

        # Tải bảng điểm XLSX (đọc lại bằng openpyxl, chỉ có điểm official)
        xlsx_resp = self._get(f'/my/tbu/student/transcript/xlsx?student_id={self.student_b.id}', 200)
        wb = load_workbook(BytesIO(xlsx_resp.content), data_only=True)
        self.assertEqual(wb.sheetnames, ['BangDiem', 'TongKetHocKy'])
        grade_values = [
            cell.value
            for row in wb['BangDiem'].iter_rows()
            for cell in row
            if cell.value is not None
        ]
        self.assertIn(self.student_a.student_code, grade_values)
        self.assertIn(self.course_pub.code, grade_values)
        self.assertNotIn(self.course_draft.code, grade_values)
        self.assertNotIn(self.student_b.student_code, grade_values)

        # SV A không thể truy cập route Backend hoặc Portal GV
        self._get(f'/tbu/grading/student/{self.student_b.id}/transcript/pdf', 403)
        self._get(f'/tbu/grading/student/{self.student_a.id}/transcript/pdf', 403)
        self._get('/my/tbu/lecturer/grades', 403)
        self._get(f'/my/tbu/lecturer/grades/{self.sheet_a.id}', 403)

    def test_12_lecturer_portal_save_submit_csrf_and_idor(self):
        """TC-GRD-11 (Lecturer & Roles): /my/tbu/lecturer/grades, POST save/submit, CSRF, IDOR & Anonymous."""
        self._login(self.lecturer_user_a)

        # Dashboard hooks GV
        lec_dash = self._get('/my/tbu/lecturer', 200)
        lec_doc = html.fromstring(lec_dash.text)
        lec_sidebar = lec_doc.xpath("//*[@id='tbu_portal_lecturer_sidebar_links']//a/@href")
        lec_cards = lec_doc.xpath("//*[@id='tbu_portal_lecturer_cards']//a/@href")
        self.assertIn('/my/tbu/lecturer/grades', lec_sidebar)
        self.assertIn('/my/tbu/lecturer/grades', lec_cards)

        # GV A chỉ thấy phiếu của mình, không thấy sheet_b của GV B
        list_resp = self._get('/my/tbu/lecturer/grades', 200)
        self.assertIn(self.sheet_a.code, list_resp.text)
        self.assertNotIn(self.sheet_b.code, list_resp.text)

        # Chi tiết phiếu điểm sheet_a
        detail_resp = self._get(f'/my/tbu/lecturer/grades/{self.sheet_a.id}', 200)
        self.assertIn(self.sheet_a.code, detail_resp.text)
        self.assertIn(self.student_a.student_code, detail_resp.text)
        csrf_token = self._extract_csrf_token(detail_resp.text)

        line_a = self.sheet_a.line_ids.filtered(lambda l: l.student_id == self.student_a)
        comp_by_code = {c.code: c.id for c in self.sheet_a.component_ids}

        # Thiếu CSRF token -> 400
        no_csrf_save = self.url_open(
            f'/my/tbu/lecturer/grades/{self.sheet_a.id}/save',
            method='POST',
            data={f'score_{line_a.id}_{comp_by_code["CC"]}': '8.0'},
            allow_redirects=False,
        )
        self.assertEqual(no_csrf_save.status_code, 400)

        no_csrf_submit = self.url_open(
            f'/my/tbu/lecturer/grades/{self.sheet_a.id}/submit',
            method='POST',
            data={},
            allow_redirects=False,
        )
        self.assertEqual(no_csrf_submit.status_code, 400)

        # IDOR qua form payload: nhét line_id thuộc sheet_b -> 403
        line_b = self.sheet_b.line_ids[0]
        idor_payload = self.url_open(
            f'/my/tbu/lecturer/grades/{self.sheet_a.id}/save',
            method='POST',
            data={
                'csrf_token': csrf_token,
                f'score_{line_b.id}_{comp_by_code["CC"]}': '9.0',
            },
            allow_redirects=False,
        )
        self.assertEqual(idor_payload.status_code, 403)

        # POST /save hợp lệ với CSRF -> 303 & tính đúng điểm
        save_resp = self.url_open(
            f'/my/tbu/lecturer/grades/{self.sheet_a.id}/save',
            method='POST',
            data={
                'csrf_token': csrf_token,
                f'score_{line_a.id}_{comp_by_code["CC"]}': '8.0',
                f'score_{line_a.id}_{comp_by_code["GK"]}': '7.5',
                f'score_{line_a.id}_{comp_by_code["CK"]}': '8.5',
                f'note_{line_a.id}': 'Nhập qua Portal',
            },
            allow_redirects=False,
        )
        self.assertEqual(save_resp.status_code, 303)
        self.assertEqual(urlsplit(save_resp.headers['Location']).path, f'/my/tbu/lecturer/grades/{self.sheet_a.id}')
        self.env.invalidate_all()
        self.assertAlmostEqual(line_a.score_10, 8.2, places=2)
        self.assertEqual(line_a.letter_grade, 'B+')

        # POST /submit hợp lệ với CSRF -> 303 & state='submitted'
        submit_resp = self.url_open(
            f'/my/tbu/lecturer/grades/{self.sheet_a.id}/submit',
            method='POST',
            data={'csrf_token': csrf_token},
            allow_redirects=False,
        )
        self.assertEqual(submit_resp.status_code, 303)
        self.env.invalidate_all()
        self.assertEqual(self.sheet_a.state, 'submitted')

        # Sau khi đã submitted -> POST /save bị từ chối 403
        post_after_submit = self.url_open(
            f'/my/tbu/lecturer/grades/{self.sheet_a.id}/save',
            method='POST',
            data={
                'csrf_token': csrf_token,
                f'score_{line_a.id}_{comp_by_code["CK"]}': '10.0',
            },
            allow_redirects=False,
        )
        self.assertEqual(post_after_submit.status_code, 403)

        # IDOR: GV A truy cập phiếu GV B hoặc ID không tồn tại -> 403
        for bad_id in (self.sheet_b.id, 999999):
            self._get(f'/my/tbu/lecturer/grades/{bad_id}', 403)
            resp_s = self.url_open(
                f'/my/tbu/lecturer/grades/{bad_id}/save',
                method='POST',
                data={'csrf_token': csrf_token},
                allow_redirects=False,
            )
            self.assertEqual(resp_s.status_code, 403)
            resp_sub = self.url_open(
                f'/my/tbu/lecturer/grades/{bad_id}/submit',
                method='POST',
                data={'csrf_token': csrf_token},
                allow_redirects=False,
            )
            self.assertEqual(resp_sub.status_code, 403)

        # Cô lập chéo vai trò trên các route Portal
        for user in (self.accountant, self.internal, self.portal, self.office):
            self._login(user)
            self._get('/my/tbu/student/grades', 403)
            self._get('/my/tbu/student/transcript/pdf', 403)
            self._get('/my/tbu/student/transcript/xlsx', 403)
            self._get('/my/tbu/lecturer/grades', 403)
            self._get(f'/my/tbu/lecturer/grades/{self.sheet_b.id}', 403)

        self._login(self.lecturer_user_a)
        self._get('/my/tbu/student/grades', 403)
        self._get('/my/tbu/student/transcript/pdf', 403)
        self._get('/my/tbu/student/transcript/xlsx', 403)

        # Route Backend /tbu/grading/student/<id>/transcript/<fmt>
        self._login(self.office)
        be_pdf = self._get(f'/tbu/grading/student/{self.student_a.id}/transcript/pdf', 200)
        self.assertTrue(be_pdf.content.startswith(b'%PDF-'))

        self._login(self.leader)
        self._get(f'/tbu/grading/student/{self.student_a.id}/transcript/xlsx', 200)
        self._get(f'/tbu/grading/student/{self.student_b.id}/transcript/pdf', 403)

        for user in (self.lecturer_user_a, self.accountant, self.internal, self.portal):
            self._login(user)
            self._get(f'/tbu/grading/student/{self.student_a.id}/transcript/pdf', 403)

        # Anonymous bị redirect về /web/login (303)
        self.authenticate(None, None)
        for path in (
            '/my/tbu/student/grades',
            '/my/tbu/student/transcript/pdf',
            '/my/tbu/student/transcript/xlsx',
            '/my/tbu/lecturer/grades',
            f'/my/tbu/lecturer/grades/{self.sheet_a.id}',
        ):
            resp = self._get(path, 303)
            self.assertEqual(urlsplit(resp.headers['Location']).path, '/web/login')
