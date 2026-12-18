from urllib.parse import urlsplit

from odoo.tests import HttpCase, new_test_user, tagged


@tagged('-at_install', 'post_install')
class TestTbuPortal(HttpCase):
    password = 'tbu-portal-test'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.plain = cls._create_user('plain', 'base.group_portal')
        cls.office = cls._create_user('office', 'tbu_base.group_tbu_academic_office')
        cls.student_user_a = cls._create_user('student_a', 'tbu_base.group_tbu_student')
        cls.student_user_b = cls._create_user('student_b', 'tbu_base.group_tbu_student')
        cls.archived_student_user = cls._create_user('student_archived', 'tbu_base.group_tbu_student')
        cls.lecturer_user_a = cls._create_user('lecturer_a', 'tbu_base.group_tbu_lecturer')
        cls.lecturer_user_b = cls._create_user('lecturer_b', 'tbu_base.group_tbu_lecturer')
        cls.orphan = cls._create_user('orphan', 'tbu_base.group_tbu_student')

        env = cls.env(user=cls.office)
        faculty = env['tbu.faculty'].create({'code': 'PRT-FAC', 'name': 'Khoa Portal Test'})
        department = env['tbu.department'].create({
            'code': 'PRT-DEP', 'name': 'Bộ môn Portal Test', 'faculty_id': faculty.id,
        })
        major = env['tbu.major'].create({'code': 'PRT-MAJ', 'name': 'Ngành Portal Test', 'faculty_id': faculty.id})
        cohort = env['tbu.cohort'].create({'code': 'PRT-COH', 'name': 'Khóa Portal Test', 'admission_year': 2026})
        admin_class = env['tbu.admin.class'].create({
            'code': 'PRT-CLS', 'name': 'Lớp Portal Test', 'cohort_id': cohort.id, 'major_id': major.id,
        })
        cls.student_a, cls.student_b, cls.archived_student = env['tbu.student'].create([
            {
                'student_code': f'PRT-ST-{suffix}',
                'name': f'Hồ sơ Sinh viên Portal {suffix}',
                'user_id': user.id,
                'partner_id': user.partner_id.id,
                'major_id': major.id,
                'cohort_id': cohort.id,
                'admin_class_id': admin_class.id,
                'school_email': f'portal-st-{suffix.lower()}@sv.tbu.edu.vn',
                'national_id': national_id,
                'active': suffix != 'ARCHIVED',
            }
            for suffix, user, national_id in [
                ('A', cls.student_user_a, '012345678901'),
                ('B', cls.student_user_b, False),
                ('ARCHIVED', cls.archived_student_user, False),
            ]
        ])
        cls.lecturer_a, cls.lecturer_b = env['tbu.lecturer'].create([
            {
                'lecturer_code': f'PRT-LC-{suffix}',
                'name': f'Hồ sơ Giảng viên Portal {suffix}',
                'user_id': user.id,
                'faculty_id': faculty.id,
                'department_id': department.id,
                'work_email': f'portal-lc-{suffix.lower()}@tbu.edu.vn',
                'degree': 'master',
                'lecturer_type': 'full_time',
                'office_room': f'P.01-{suffix}',
            }
            for suffix, user in [('A', cls.lecturer_user_a), ('B', cls.lecturer_user_b)]
        ])
        cls.org_names = [faculty.name, major.name, cohort.name, admin_class.name]
        cls.lecturer_org_names = [faculty.name, department.name]

    @classmethod
    def _create_user(cls, suffix, group):
        return new_test_user(
            cls.env,
            login=f'tbu_portal_{suffix}',
            password=cls.password,
            groups=group,
            context={'no_reset_password': True, 'mail_create_nosubscribe': True},
        )

    def _login(self, user):
        self.authenticate(user.login, self.password)

    def _get(self, path, status):
        response = self.url_open(path, allow_redirects=False)
        self.assertEqual(response.status_code, status, path)
        return response

    def _assert_role_home(self, role):
        other_role = 'lecturer' if role == 'student' else 'student'
        response = self._get('/my/home', 200)
        self.assertIn(f'id="tbu_portal_home_card_{role}"', response.text)
        self.assertNotIn(f'id="tbu_portal_home_card_{other_role}"', response.text)
        redirect = self._get('/my/tbu', 303)
        self.assertEqual(urlsplit(redirect.headers['Location']).path, f'/my/tbu/{role}')

    def test_01_anonymous_login_redirect(self):
        """TC-PRT-01"""
        self.authenticate(None, None)
        for path in ('/my/tbu', '/my/tbu/student', '/my/tbu/student/1', '/my/tbu/lecturer', '/my/tbu/lecturer/1'):
            response = self._get(path, 303)
            self.assertEqual(urlsplit(response.headers['Location']).path, '/web/login')

    def test_02_roles_without_tbu_portal_access(self):
        """TC-PRT-02"""
        for user in (self.plain, self.office):
            with self.subTest(login=user.login):
                self._login(user)
                for path in ('/my/tbu', '/my/tbu/student', '/my/tbu/student/1',
                             '/my/tbu/lecturer', '/my/tbu/lecturer/1'):
                    self._get(path, 403)
                response = self._get('/my/home', 200)
                self.assertNotIn('tbu_portal_home_card_student', response.text)
                self.assertNotIn('tbu_portal_home_card_lecturer', response.text)

    def test_03_student_dashboard_safe_fields(self):
        """TC-PRT-03"""
        self._login(self.student_user_a)
        self._assert_role_home('student')
        for path in ('/my/tbu/student', f'/my/tbu/student/{self.student_a.id}'):
            body = self._get(path, 200).text
            for value in [self.student_a.student_code, self.student_a.name, self.student_a.school_email,
                          *self.org_names, '********8901']:
                self.assertIn(value, body)
            self.assertNotIn(self.student_a.national_id, body)

    def test_04_student_record_scope(self):
        """TC-PRT-04"""
        self._login(self.student_user_a)
        base = '/my/tbu/student'
        denied = self._get(f'{base}/{self.student_b.id}?student_id={self.student_a.id}', 403)
        own = self._get(f'{base}?student_id={self.student_b.id}&user_id={self.student_user_b.id}', 200)
        for response in (denied, own):
            self.assertNotIn(self.student_b.student_code, response.text)
            self.assertNotIn(self.student_b.name, response.text)
        self.assertIn(self.student_a.student_code, own.text)
        self.assertIn(self.student_a.name, own.text)
        self._get(f'{base}/999999', 403)
        self._get(f'{base}/-1', 403)
        self._get(f'{base}/not-an-id', 404)

    def test_05_lecturer_dashboard_safe_fields(self):
        """TC-PRT-05"""
        self._login(self.lecturer_user_a)
        self._assert_role_home('lecturer')
        for path in ('/my/tbu/lecturer', f'/my/tbu/lecturer/{self.lecturer_a.id}'):
            body = self._get(path, 200).text
            for value in [self.lecturer_a.lecturer_code, self.lecturer_a.name, self.lecturer_a.work_email,
                          self.lecturer_a.office_room, *self.lecturer_org_names]:
                self.assertIn(value, body)

    def test_06_lecturer_record_scope_and_role_isolation(self):
        """TC-PRT-06"""
        self._login(self.lecturer_user_a)
        base = '/my/tbu/lecturer'
        denied = self._get(f'{base}/{self.lecturer_b.id}?lecturer_id={self.lecturer_a.id}', 403)
        own = self._get(f'{base}?lecturer_id={self.lecturer_b.id}', 200)
        for response in (denied, own):
            self.assertNotIn(self.lecturer_b.lecturer_code, response.text)
            self.assertNotIn(self.lecturer_b.name, response.text)
        self.assertIn(self.lecturer_a.lecturer_code, own.text)
        self._get('/my/tbu/student', 403)
        self._get(f'/my/tbu/student/{self.student_a.id}', 403)
        self._login(self.student_user_a)
        self._get(base, 403)
        self._get(f'{base}/{self.lecturer_a.id}', 403)

    def test_07_absent_or_archived_profile(self):
        """TC-PRT-07"""
        for user in (self.orphan, self.archived_student_user):
            self._login(user)
            for path in ('/my/tbu', '/my/tbu/student', f'/my/tbu/student/{self.archived_student.id}'):
                self._get(path, 403)

    def test_08_read_only_methods_csrf_and_extension_hooks(self):
        """TC-PRT-08"""
        self._login(self.student_user_a)
        response = self.url_open('/my/tbu/student', method='POST', data={}, allow_redirects=False)
        self.assertIn(response.status_code, (400, 405))
        response = self.url_open('/my/security', method='POST', data={}, allow_redirects=False)
        self.assertEqual(response.status_code, 400)
        student_page = self._get('/my/tbu/student', 200)
        self._login(self.lecturer_user_a)
        lecturer_page = self._get('/my/tbu/lecturer', 200)
        for role, response in [('student', student_page), ('lecturer', lecturer_page)]:
            for hook in ('tbu_portal_sidebar_links', f'tbu_portal_{role}_sidebar_links', f'tbu_portal_{role}_cards'):
                self.assertIn(f'id="{hook}"', response.text)
