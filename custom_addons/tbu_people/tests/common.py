from odoo import Command
from odoo.tests import TransactionCase, new_test_user


class PeopleCase(TransactionCase):
    """Base test fixture for tbu_people test suites."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.office = cls.new_role_user('academic_office')
        cls.second_office = cls.new_role_user('academic_office', '_two')
        cls.admin = cls.new_role_user('sys_admin')
        cls.leader = cls.new_role_user('faculty_leader')
        cls.accountant = cls.new_role_user('accountant')
        cls.plain_internal = cls.new_role_user('base.group_user')
        cls.plain_portal = cls.new_role_user('base.group_portal')

        cls.people_env = cls.env(user=cls.office)
        cls.faculty_a, cls.dept_a, cls.major_a, cls.cohort_a, cls.class_a = cls.create_organization('A')
        cls.faculty_b, cls.dept_b, cls.major_b, cls.cohort_b, cls.class_b = cls.create_organization('B')
        cls.leader.with_user(cls.admin).write({'tbu_faculty_ids': [Command.set(cls.faculty_a.ids)]})

    @classmethod
    def new_role_user(cls, role, suffix='', **kwargs):
        group = role if '.' in role else f'tbu_base.group_tbu_{role}'
        safe_role = role.replace('.', '_')
        login = kwargs.pop('login', f'ppl_{safe_role}{suffix}')
        email = kwargs.pop('email', f'{login}@tbu.test.local')
        return new_test_user(
            cls.env,
            login=login,
            email=email,
            groups=group,
            context={
                'no_reset_password': True,
                'mail_create_nosubscribe': True,
                'mail_notrack': True,
            },
            **kwargs,
        )

    @classmethod
    def create_catalog_entry(cls, model, code, **values):
        return cls.people_env[model].create({'code': code, 'name': code, **values})

    @classmethod
    def create_organization(cls, suffix='A'):
        faculty = cls.create_catalog_entry('tbu.faculty', f'PPL-FAC-{suffix}')
        department = cls.create_catalog_entry('tbu.department', f'PPL-DEP-{suffix}', faculty_id=faculty.id)
        major = cls.create_catalog_entry(
            'tbu.major', f'PPL-MAJ-{suffix}', faculty_id=faculty.id, department_id=department.id,
        )
        cohort = cls.create_catalog_entry('tbu.cohort', f'PPL-COH-{suffix}', admission_year=2025)
        admin_class = cls.create_catalog_entry(
            'tbu.admin.class', f'PPL-CLS-{suffix}', major_id=major.id, cohort_id=cohort.id,
        )
        return faculty, department, major, cohort, admin_class

    @classmethod
    def create_student(cls, code, user=None, **values):
        defaults = {
            'student_code': code,
            'name': f'Sinh viên {code}',
            'cohort_id': cls.cohort_a.id,
            'major_id': cls.major_a.id,
            'admin_class_id': cls.class_a.id,
            'school_email': f'{code.lower()}@sv.tbu.edu.vn',
        }
        defaults.update(values)
        return cls.env['tbu.student'].with_user(user or cls.office).create(defaults)

    @classmethod
    def create_lecturer(cls, code, user=None, **values):
        defaults = {
            'lecturer_code': code,
            'name': f'Giảng viên {code}',
            'faculty_id': cls.faculty_a.id,
            'department_id': cls.dept_a.id,
            'degree': 'master',
            'lecturer_type': 'full_time',
            'work_email': f'{code.lower()}@tbu.edu.vn',
        }
        defaults.update(values)
        return cls.env['tbu.lecturer'].with_user(user or cls.office).create(defaults)

    @classmethod
    def create_employee(cls, name, **values):
        defaults = {
            'name': name,
            'work_email': f"{name.lower().replace(' ', '.')}@hr.tbu.edu.vn",
            'work_phone': '0243123456',
            'birthday': '1985-04-15',
            'private_phone': '0911222333',
            'private_email': 'private.hr@gmail.com',
        }
        defaults.update(values)
        return cls.env['hr.employee'].create(defaults)
