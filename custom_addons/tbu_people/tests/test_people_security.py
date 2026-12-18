from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import PeopleCase


@tagged('post_install', '-at_install')
class TestPeopleSecurity(PeopleCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sv_user_a = cls.new_role_user('student', '_sec_a')
        cls.sv_user_b = cls.new_role_user('student', '_sec_b')
        cls.gv_user_a = cls.new_role_user('lecturer', '_sec_a')
        cls.gv_user_b = cls.new_role_user('lecturer', '_sec_b')

        cls.student_a = cls.create_student(
            'SV-SEC-A',
            name='Sinh viên Khoa A',
            cohort_id=cls.cohort_a.id,
            major_id=cls.major_a.id,
            admin_class_id=cls.class_a.id,
            partner_id=cls.sv_user_a.partner_id.id,
            user_id=cls.sv_user_a.id,
            admission_date='2025-09-01',
            school_email='sv.seca@sv.tbu.edu.vn',
            national_id='001205000111',
            national_id_issue_date='2021-06-01',
            national_id_issue_place='Cục CSQLHC',
            date_of_birth='2007-01-15',
            gender='male',
            place_of_birth='Hà Nội',
            ethnicity='Kinh',
            personal_phone='0901111222',
            personal_email='private.sva@gmail.com',
            permanent_address='Số 10 Đường A, Hà Nội',
            current_address='KTX Nhà A',
            guardian_name='Phụ huynh SV A',
            guardian_phone='0981111222',
            note='Ghi chú nội bộ SV A',
        )
        cls.student_b = cls.create_student(
            'SV-SEC-B',
            name='Sinh viên Khoa B',
            cohort_id=cls.cohort_b.id,
            major_id=cls.major_b.id,
            admin_class_id=cls.class_b.id,
            partner_id=cls.sv_user_b.partner_id.id,
            user_id=cls.sv_user_b.id,
            school_email='sv.secb@sv.tbu.edu.vn',
            national_id='001205000222',
            date_of_birth='2007-02-20',
            personal_phone='0902222333',
            personal_email='private.svb@gmail.com',
            permanent_address='Số 20 Đường B, Hải Phòng',
        )

        cls.emp_a = cls.create_employee('HR GV A', user_id=cls.leader.id)
        cls.lecturer_a = cls.create_lecturer(
            'GV-SEC-A',
            name='Giảng viên Khoa A',
            faculty_id=cls.faculty_a.id,
            department_id=cls.dept_a.id,
            employee_id=cls.emp_a.id,
            user_id=cls.gv_user_a.id,
            work_email='gv.seca@tbu.edu.vn',
            work_phone='0243000111',
            office_room='P301',
            national_id='001082000111',
            date_of_birth='1982-05-10',
            gender='female',
            personal_phone='0913333444',
            personal_email='private.gva@gmail.com',
            address='Số 30 Đường GV A',
            note='Ghi chú nội bộ GV A',
        )
        cls.lecturer_b = cls.create_lecturer(
            'GV-SEC-B',
            name='Giảng viên Khoa B',
            faculty_id=cls.faculty_b.id,
            department_id=cls.dept_b.id,
            user_id=cls.gv_user_b.id,
            work_email='gv.secb@tbu.edu.vn',
            national_id='001082000222',
            date_of_birth='1983-06-15',
            personal_phone='0914444555',
            personal_email='private.gvb@gmail.com',
            address='Số 40 Đường GV B',
        )

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_07_pii_field_protection_and_no_partner_leak(self):
        """TC-PPL-07: PII field ACL blocks non-authorized roles on read/search/group and never leaks to partner/user."""
        student_pii_fields = (
            'national_id', 'national_id_issue_date', 'national_id_issue_place',
            'date_of_birth', 'gender', 'place_of_birth', 'ethnicity',
            'personal_phone', 'personal_email', 'permanent_address', 'current_address',
            'guardian_name', 'guardian_phone', 'note',
        )
        for user in (self.accountant, self.leader, self.admin):
            candidate = self.student_a.with_user(user)
            Model = self.env['tbu.student'].with_user(user)
            for field_name in student_pii_fields:
                with self.subTest(model='tbu.student', user=user.login, field=field_name):
                    with self.assertRaises(AccessError):
                        candidate.read([field_name])
            with self.assertRaises(AccessError):
                Model.search([('national_id', '=', '001205000111')])
            with self.assertRaises(AccessError):
                Model.search([('personal_phone', '=', '0901111222')])
            with self.assertRaises(AccessError):
                Model.search([('date_of_birth', '=', '2007-01-15')])
            with self.assertRaises(AccessError):
                Model.read_group([], groupby=['national_id'])

        lecturer_pii_fields = (
            'national_id', 'date_of_birth', 'gender',
            'personal_phone', 'personal_email', 'address', 'note',
        )
        for user in (self.leader, self.admin):
            candidate = self.lecturer_a.with_user(user)
            Model = self.env['tbu.lecturer'].with_user(user)
            for field_name in lecturer_pii_fields:
                with self.subTest(model='tbu.lecturer', user=user.login, field=field_name):
                    with self.assertRaises(AccessError):
                        candidate.read([field_name])
            with self.assertRaises(AccessError):
                Model.search([('national_id', '=', '001082000111')])
            with self.assertRaises(AccessError):
                Model.read_group([], groupby=['national_id'])

        # Verify no PII leaked onto res.partner or res.users readable by Internal roles.
        partner_data = self.student_a.partner_id.with_user(self.accountant).read(
            ['name', 'ref', 'email', 'phone', 'street', 'vat', 'comment'],
        )[0]
        serialized_partner = ' '.join(str(v or '') for v in partner_data.values())
        for secret in (
            '001205000111', '0901111222', 'private.sva@gmail.com',
            'Số 10 Đường A', 'Phụ huynh SV A', '0981111222',
        ):
            self.assertNotIn(secret, serialized_partner)

        user_data = self.student_a.user_id.with_user(self.leader).read(['name', 'login', 'email', 'phone'])[0]
        serialized_user = ' '.join(str(v or '') for v in user_data.values())
        for secret in ('001205000111', '0901111222', 'private.sva@gmail.com', 'Số 10 Đường A'):
            self.assertNotIn(secret, serialized_user)

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_08_access_matrix_8_roles(self):
        """TC-PPL-08: 8-role access matrix, horizontal faculty isolation, accountant lecturer block, and HR boundary."""
        # 1. Academic office: full CRUD on student/lecturer + PII; minimal read-only on hr.employee.
        self.assertEqual(self.student_a.with_user(self.office).read(['national_id'])[0]['national_id'], '001205000111')
        self.assertEqual(self.lecturer_a.with_user(self.office).read(['national_id'])[0]['national_id'], '001082000111')
        emp_office = self.emp_a.with_user(self.office)
        self.assertEqual(emp_office.read(['name', 'work_email', 'work_phone'])[0]['name'], 'HR GV A')
        for hr_sensitive in (
            'birthday', 'private_phone', 'private_email', 'bank_account_ids',
            'place_of_birth', 'emergency_contact', 'emergency_phone',
        ):
            with self.assertRaises(AccessError):
                emp_office.read([hr_sensitive])
        with self.assertRaises(AccessError):
            emp_office.write({'name': 'Tampered'})
        with self.assertRaises(AccessError):
            self.env['hr.employee'].with_user(self.office).create({'name': 'Denied Emp'})
        with self.assertRaises(AccessError):
            emp_office.unlink()

        # 2. Sys admin: read-only across faculties, no PII, no write/create/unlink.
        self.assertEqual(self.student_b.with_user(self.admin).read(['student_code'])[0]['student_code'], 'SV-SEC-B')
        self.assertEqual(
            self.lecturer_b.with_user(self.admin).read(['lecturer_code', 'employee_id'])[0]['lecturer_code'],
            'GV-SEC-B',
        )
        for record in (self.student_a, self.lecturer_a):
            with self.assertRaises(AccessError):
                record.with_user(self.admin).write({'name': 'Denied'})
            with self.assertRaises(AccessError):
                record.with_user(self.admin).unlink()
            with self.assertRaises(AccessError):
                record.with_user(self.admin).check_access('create')

        # 3. Faculty leader: own faculty read (no PII, no employee_id), other faculty AccessError, no HR.
        self.assertEqual(self.student_a.with_user(self.leader).read(['student_code', 'admin_class_id'])[0]['student_code'], 'SV-SEC-A')
        self.assertEqual(self.lecturer_a.with_user(self.leader).read(['lecturer_code', 'department_id'])[0]['lecturer_code'], 'GV-SEC-A')
        self.assertEqual(self.class_a.with_user(self.leader).read(['advisor_id', 'student_count'])[0]['student_count'], 1)
        with self.assertRaises(AccessError):
            self.lecturer_a.with_user(self.leader).read(['employee_id'])
        with self.assertRaises(AccessError):
            self.student_b.with_user(self.leader).read(['student_code'])
        with self.assertRaises(AccessError):
            self.lecturer_b.with_user(self.leader).read(['lecturer_code'])
        self.assertFalse(self.env['tbu.student'].with_user(self.leader).search([('id', '=', self.student_b.id)]))
        self.assertFalse(self.env['tbu.lecturer'].with_user(self.leader).search([('id', '=', self.lecturer_b.id)]))
        with self.assertRaises(AccessError):
            self.emp_a.with_user(self.leader).check_access('read')
        with self.assertRaises(AccessError):
            self.emp_a.with_user(self.leader).read(['birthday'])
        for record in (self.student_a, self.lecturer_a):
            for op in ('create', 'write', 'unlink'):
                with self.assertRaises(AccessError):
                    record.with_user(self.leader).check_access(op)

        # 4. Accountant: minimal student billing fields only; blocked from admin_class_id/PII and ALL of tbu.lecturer.
        acc_sv_fields = ['student_code', 'name', 'cohort_id', 'major_id', 'faculty_id', 'partner_id', 'academic_status', 'active']
        self.assertEqual(self.student_a.with_user(self.accountant).read(acc_sv_fields)[0]['student_code'], 'SV-SEC-A')
        for blocked_sv_field in ('admin_class_id', 'admin_class_name', 'school_email', 'admission_date', 'national_id'):
            with self.assertRaises(AccessError):
                self.student_a.with_user(self.accountant).read([blocked_sv_field])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                self.student_a.with_user(self.accountant).check_access(op)
        with self.assertRaises(AccessError):
            self.lecturer_a.with_user(self.accountant).read(['lecturer_code'])
        with self.assertRaises(AccessError):
            self.env['tbu.lecturer'].with_user(self.accountant).search([])
        with self.assertRaises(AccessError):
            self.emp_a.with_user(self.accountant).check_access('read')
        with self.assertRaises(AccessError):
            self.emp_a.with_user(self.accountant).read(['birthday'])
        with self.assertRaises(AccessError):
            self.class_a.with_user(self.accountant).read(['name'])

        # 5-8. Portal & plain base users: default-deny on unauthorized models.
        for user in (self.plain_internal, self.plain_portal):
            for record in (self.student_a, self.lecturer_a, self.emp_a):
                with self.subTest(role=user.login, model=record._name):
                    if record._name == 'hr.employee' and user == self.plain_internal:
                        with self.assertRaises(AccessError):
                            record.with_user(user).read(['birthday'])
                    else:
                        with self.assertRaises(AccessError):
                            record.with_user(user).read(['display_name'])
                    for op in ('read', 'create', 'write', 'unlink'):
                        with self.assertRaises(AccessError):
                            record.with_user(user).check_access(op)

        for portal_user in (self.sv_user_a, self.gv_user_a):
            with self.assertRaises(AccessError):
                self.emp_a.with_user(portal_user).read(['name'])
            with self.assertRaises(AccessError):
                self.class_a.with_user(portal_user).read(['name'])

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_09_portal_isolation_and_res_users_hardening(self):
        """TC-PPL-09: Portal self-isolation (SV & GV) and prevention of res.users self-escalation."""
        # Student A reads own safe labels + own PII, but not catalog M2O / note / Student B / Lecturer.
        sv_a_env = self.student_a.with_user(self.sv_user_a)
        own_data = sv_a_env.read([
            'student_code', 'name', 'cohort_name', 'major_name', 'faculty_name', 'admin_class_name',
            'school_email', 'admission_date', 'national_id', 'date_of_birth', 'personal_phone',
            'personal_email', 'permanent_address', 'guardian_name',
        ])[0]
        self.assertEqual(own_data['student_code'], 'SV-SEC-A')
        self.assertEqual(own_data['cohort_name'], self.cohort_a.name)
        self.assertEqual(own_data['major_name'], self.major_a.name)
        self.assertEqual(own_data['faculty_name'], self.faculty_a.name)
        self.assertEqual(own_data['admin_class_name'], self.class_a.name)
        self.assertEqual(own_data['national_id'], '001205000111')

        for forbidden_sv_field in ('cohort_id', 'major_id', 'faculty_id', 'admin_class_id', 'note'):
            with self.assertRaises(AccessError):
                sv_a_env.read([forbidden_sv_field])
        with self.assertRaises(AccessError):
            self.student_b.with_user(self.sv_user_a).read(['student_code'])
        self.assertEqual(self.env['tbu.student'].with_user(self.sv_user_a).search([]), self.student_a)
        self.assertFalse(
            self.env['tbu.student'].with_user(self.sv_user_a).search([('id', '=', self.student_b.id)]),
        )
        with self.assertRaises(AccessError):
            sv_a_env.write({'name': 'Self Edit'})
        with self.assertRaises(AccessError):
            sv_a_env.unlink()
        with self.assertRaises(AccessError):
            self.env['tbu.student'].with_user(self.sv_user_a).create({
                'student_code': 'SV-FORGED', 'name': 'Forged',
                'cohort_id': self.cohort_a.id, 'major_id': self.major_a.id,
            })
        with self.assertRaises(AccessError):
            self.lecturer_a.with_user(self.sv_user_a).read(['lecturer_code'])
        with self.assertRaises(AccessError):
            self.env['tbu.lecturer'].with_user(self.sv_user_a).search([])

        # Lecturer A reads own safe labels + own PII, but not catalog M2O / employee_id / note / Lecturer B / Student.
        gv_a_env = self.lecturer_a.with_user(self.gv_user_a)
        gv_own_data = gv_a_env.read([
            'lecturer_code', 'name', 'faculty_name', 'department_name',
            'work_email', 'work_phone', 'office_room',
            'national_id', 'date_of_birth', 'personal_phone', 'personal_email', 'address',
        ])[0]
        self.assertEqual(gv_own_data['lecturer_code'], 'GV-SEC-A')
        self.assertEqual(gv_own_data['faculty_name'], self.faculty_a.name)
        self.assertEqual(gv_own_data['department_name'], self.dept_a.name)
        self.assertEqual(gv_own_data['national_id'], '001082000111')

        for forbidden_gv_field in ('faculty_id', 'department_id', 'employee_id', 'note'):
            with self.assertRaises(AccessError):
                gv_a_env.read([forbidden_gv_field])
        with self.assertRaises(AccessError):
            self.lecturer_b.with_user(self.gv_user_a).read(['lecturer_code'])
        self.assertEqual(self.env['tbu.lecturer'].with_user(self.gv_user_a).search([]), self.lecturer_a)
        with self.assertRaises(AccessError):
            gv_a_env.write({'name': 'Self Edit GV'})
        with self.assertRaises(AccessError):
            gv_a_env.unlink()
        with self.assertRaises(AccessError):
            self.student_a.with_user(self.gv_user_a).read(['student_code'])
        with self.assertRaises(AccessError):
            self.env['tbu.student'].with_user(self.gv_user_a).search([])

        # res.users helper and self-modification hardening.
        self.assertEqual(self.sv_user_a.with_user(self.sv_user_a)._get_tbu_student(), self.student_a)
        self.assertFalse(self.sv_user_a.with_user(self.sv_user_a)._get_tbu_lecturer())
        self.assertEqual(self.gv_user_a.with_user(self.gv_user_a)._get_tbu_lecturer(), self.lecturer_a)
        self.assertFalse(self.gv_user_a.with_user(self.gv_user_a)._get_tbu_student())

        office_group = self.env.ref('tbu_base.group_tbu_academic_office')
        with self.assertRaises(AccessError):
            self.sv_user_a.with_user(self.sv_user_a).write({'tbu_student_ids': [Command.link(self.student_b.id)]})
        with self.assertRaises(AccessError):
            self.sv_user_a.with_user(self.sv_user_a).write({'group_ids': [Command.link(office_group.id)]})
        with self.assertRaises(AccessError):
            self.sv_user_a.with_user(self.sv_user_a).read(['tbu_lecturer_ids'])

        with self.assertRaises(AccessError):
            self.gv_user_a.with_user(self.gv_user_a).write({'tbu_lecturer_ids': [Command.link(self.lecturer_b.id)]})
        with self.assertRaises(AccessError):
            self.gv_user_a.with_user(self.gv_user_a).write({'group_ids': [Command.link(office_group.id)]})
        with self.assertRaises(AccessError):
            self.gv_user_a.with_user(self.gv_user_a).read(['tbu_student_ids'])

        with self.assertRaises(AccessError):
            self.leader.with_user(self.leader).write({'tbu_lecturer_ids': [Command.link(self.lecturer_a.id)]})
        with self.assertRaises(AccessError):
            self.leader.with_user(self.leader).write({'group_ids': [Command.link(office_group.id)]})
        with self.assertRaises(AccessError):
            self.leader.with_user(self.leader).read(['tbu_student_ids'])

    def test_10_odoo20_views_and_role_get_views(self):
        """TC-PPL-10: Odoo 20 XML view compliance (<list>, no attrs/states) and role-scoped get_views()."""
        view_data = self.env['ir.model.data'].sudo().search([
            ('module', '=', 'tbu_people'),
            ('model', '=', 'ir.ui.view'),
        ])
        self.assertTrue(view_data, 'Module tbu_people must define and register XML views.')

        views = self.env['ir.ui.view'].sudo().browse(view_data.mapped('res_id'))
        for view in views:
            with self.subTest(view=view.xml_id or view.name):
                self._assert_clean_odoo20_arch(view.arch_db)

        for role in (self.office, self.admin, self.leader, self.accountant):
            with self.subTest(model='tbu.student', role=role.login):
                data = self.env['tbu.student'].with_user(role).get_views(
                    [(False, 'list'), (False, 'form'), (False, 'search')],
                )
                for kind in ('list', 'form', 'search'):
                    self._assert_clean_odoo20_arch(data['views'][kind]['arch'])
                fields_meta = data['models']['tbu.student']['fields']
                if role == self.office:
                    self.assertIn('national_id', fields_meta)
                else:
                    self.assertNotIn('national_id', fields_meta)
                    self.assertNotIn('personal_phone', fields_meta)
                if role == self.accountant:
                    self.assertNotIn('admin_class_id', fields_meta)

        for role in (self.office, self.admin, self.leader):
            with self.subTest(model='tbu.lecturer', role=role.login):
                data = self.env['tbu.lecturer'].with_user(role).get_views(
                    [(False, 'list'), (False, 'form'), (False, 'search')],
                )
                for kind in ('list', 'form', 'search'):
                    self._assert_clean_odoo20_arch(data['views'][kind]['arch'])
                fields_meta = data['models']['tbu.lecturer']['fields']
                if role == self.office:
                    self.assertIn('national_id', fields_meta)
                    self.assertIn('employee_id', fields_meta)
                else:
                    self.assertNotIn('national_id', fields_meta)
                if role == self.leader:
                    self.assertNotIn('employee_id', fields_meta)

        for role in (self.office, self.admin, self.leader):
            with self.subTest(model='tbu.admin.class', role=role.login):
                data = self.env['tbu.admin.class'].with_user(role).get_views(
                    [(False, 'list'), (False, 'form'), (False, 'search')],
                )
                for kind in ('list', 'form', 'search'):
                    self._assert_clean_odoo20_arch(data['views'][kind]['arch'])
                self.assertIn('advisor_id', data['models']['tbu.admin.class']['fields'])
                self.assertIn('student_count', data['models']['tbu.admin.class']['fields'])

        for role in (self.office, self.admin):
            with self.subTest(model='tbu.portal.account.wizard', role=role.login):
                data = self.env['tbu.portal.account.wizard'].with_user(role).get_views([(False, 'form')])
                self._assert_clean_odoo20_arch(data['views']['form']['arch'])

        users_view_id = self.env.ref('base.view_users_form').id
        users_data = self.env['res.users'].with_user(self.admin).get_views([(users_view_id, 'form')])
        self._assert_clean_odoo20_arch(users_data['views']['form']['arch'])

    def _assert_clean_odoo20_arch(self, xml_str):
        arch = etree.fromstring(xml_str)
        self.assertFalse(
            arch.xpath('descendant-or-self::*[self::tree or @attrs or @states]'),
            'XML view must comply with Odoo 20 syntax (no <tree>, @attrs, or @states).',
        )
