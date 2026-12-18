from base64 import b64encode

from odoo.tests import TransactionCase, new_test_user


class CatalogCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.office = cls.new_role_user('academic_office')
        cls.catalog = cls.env(user=cls.office)

    @classmethod
    def new_role_user(cls, role, suffix=''):
        group = role if '.' in role else f'tbu_base.group_tbu_{role}'
        return new_test_user(cls.env, login=f'cat_{role}{suffix}', groups=group)

    @classmethod
    def create_entry(cls, model, code, **values):
        return cls.catalog[model].create({'code': code, 'name': code, **values})

    @classmethod
    def create_organization(cls, suffix='A'):
        faculty = cls.create_entry('tbu.faculty', f'FAC-{suffix}')
        department = cls.create_entry('tbu.department', f'DEP-{suffix}', faculty_id=faculty.id)
        major = cls.create_entry(
            'tbu.major', f'MAJ-{suffix}', faculty_id=faculty.id, department_id=department.id,
        )
        cohort = cls.create_entry('tbu.cohort', f'COH-{suffix}', admission_year=2026)
        admin_class = cls.create_entry('tbu.admin.class', f'CLS-{suffix}', major_id=major.id, cohort_id=cohort.id)
        return faculty, department, major, cohort, admin_class

    @classmethod
    def create_year(cls, year=2026, **values):
        return cls.create_entry('tbu.academic.year', f'YEAR-{year}', **({
            'start_date': f'{year}-09-01', 'end_date': f'{year + 1}-08-31',
        } | values))

    @classmethod
    def create_semester(cls, year, **values):
        return cls.create_entry('tbu.semester', f'SEM-{year.code}', **({
            'academic_year_id': year.id, 'start_date': year.start_date, 'end_date': year.end_date,
        } | values))

    @classmethod
    def create_wizard(cls, content, user=None, **values):
        return cls.env['tbu.catalog.import.wizard'].with_user(user or cls.office).create({
            'csv_file': cls.encode_csv(content), **values,
        })

    @staticmethod
    def encode_csv(content):
        return b64encode(content.encode('utf-8')).decode('ascii')
