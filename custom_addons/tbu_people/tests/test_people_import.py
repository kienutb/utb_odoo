import base64
from datetime import date

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_xlsx_template,
    extract_binary_bytes,
)

from .common import PeopleCase


@tagged('post_install', '-at_install')
class TestPeopleImportWizard(PeopleCase):

    def _make_wizard(self, user=None, **vals):
        return self.env['tbu.people.import.wizard'].with_user(user or self.office).create(vals)

    @staticmethod
    def _b64(raw_bytes):
        return base64.b64encode(raw_bytes).decode('ascii')

    def test_01_template_download_csv_and_xlsx(self):
        """Download CSV & XLSX templates for both tbu.student and tbu.lecturer."""
        for target_model, expected_prefix, required_col in [
            ('tbu.student', 'mau_import_sinh_vien', 'student_code'),
            ('tbu.lecturer', 'mau_import_giang_vien', 'lecturer_code'),
        ]:
            wizard = self._make_wizard(target_model=target_model)

            act_csv = wizard.action_download_template_csv()
            self.assertEqual(act_csv['type'], 'ir.actions.act_url')
            self.assertEqual(wizard.template_filename, f'{expected_prefix}.csv')
            csv_bytes = extract_binary_bytes(wizard.template_file)
            csv_text = csv_bytes.decode('utf-8-sig')
            self.assertIn(required_col, csv_text.splitlines()[0])

            act_xlsx = wizard.action_download_template_xlsx()
            self.assertEqual(act_xlsx['type'], 'ir.actions.act_url')
            self.assertEqual(wizard.template_filename, f'{expected_prefix}.xlsx')
            xlsx_bytes = extract_binary_bytes(wizard.template_file)
            self.assertTrue(xlsx_bytes.startswith(b'PK\x03\x04'))

    @mute_logger('odoo.sql_db')
    def test_02_student_csv_dry_run_real_import_update_and_errors(self):
        """Dry-run leaves DB untouched; real import creates, reports errors, and updates existing."""
        headers = (
            'student_code', 'name', 'cohort_code', 'major_code',
            'admin_class_code', 'gender', 'date_of_birth', 'email',
        )
        rows = [
            ('PPL-IMP-SV1', 'Nguyễn Văn Một', self.cohort_a.code, self.major_a.code,
             self.class_a.code, 'male', '2007-04-12', 'sv1.imp@tbu.edu.vn'),
            ('PPL-IMP-BAD', 'Thiếu Khóa', 'NO_SUCH_COHORT', self.major_a.code,
             '', 'female', '2007-05-20', 'bad.imp@tbu.edu.vn'),
            ('PPL-IMP-SV1', 'Trùng trong tệp', self.cohort_a.code, self.major_a.code,
             self.class_a.code, 'male', '2007-04-12', 'dup.imp@tbu.edu.vn'),
        ]
        csv_bytes = build_csv_template(headers, sample_rows=rows)
        Student = self.env['tbu.student'].with_user(self.office)
        before_count = Student.search_count([])

        wizard = self._make_wizard(
            target_model='tbu.student',
            upload_file=self._b64(csv_bytes),
            filename='students.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual(wizard.state, 'done')
        self.assertEqual(
            (wizard.total_rows, wizard.valid_rows, wizard.created_count, wizard.updated_count, wizard.error_count),
            (3, 1, 0, 0, 2),
        )
        self.assertEqual(Student.search_count([]), before_count)
        self.assertFalse(Student.search([('student_code', '=', 'PPL-IMP-SV1')]))
        self.assertEqual(wizard.line_ids.filtered(lambda l: l.status == 'error').mapped('row_number'), [3, 4])

        # Real import: valid row is saved, error rows are recorded (per-row savepoint).
        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 2))
        student = Student.search([('student_code', '=', 'PPL-IMP-SV1')])
        self.assertEqual(len(student), 1)
        self.assertEqual(student.name, 'Nguyễn Văn Một')
        self.assertEqual(student.date_of_birth, date(2007, 4, 12))
        self.assertEqual(student.school_email, 'sv1.imp@tbu.edu.vn')

        # Re-import same code without update_existing -> error
        dup_csv = build_csv_template(
            headers,
            sample_rows=[(
                'PPL-IMP-SV1', 'Nguyễn Văn Đổi Tên', self.cohort_a.code, self.major_a.code,
                self.class_a.code, 'male', '2007-04-12', 'sv1.new@tbu.edu.vn',
            )],
        )
        wizard.write({'upload_file': self._b64(dup_csv), 'update_existing': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.updated_count, wizard.error_count), (0, 0, 1))
        self.assertEqual(student.name, 'Nguyễn Văn Một')

        # Re-import with update_existing=True -> updated
        wizard.write({'update_existing': True})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.updated_count, wizard.error_count), (0, 1, 0))
        self.assertEqual(student.name, 'Nguyễn Văn Đổi Tên')
        self.assertEqual(student.school_email, 'sv1.new@tbu.edu.vn')

        wizard.action_reset()
        self.assertEqual(wizard.state, 'draft')
        self.assertFalse(wizard.line_ids)

    def test_03_student_xlsx_roundtrip(self):
        """XLSX round-trip creates tbu.student with expected values."""
        headers = (
            'student_code', 'name', 'cohort_code', 'major_code',
            'admin_class_code', 'gender', 'date_of_birth', 'email',
            'phone', 'admission_date', 'address', 'academic_status',
        )
        sample_rows = [
            ('PPL-XLSX-SV1', 'Trần Thị Excel', self.cohort_a.code, self.major_a.code,
             self.class_a.code, 'female', '2008-01-10', 'xlsx.sv1@tbu.edu.vn',
             '0909000111', '2026-09-01', 'Thái Bình', 'studying'),
        ]
        xlsx_bytes = build_xlsx_template(headers, sample_rows=sample_rows, sheet_name='SinhVien')
        wizard = self._make_wizard(
            target_model='tbu.student',
            upload_file=self._b64(xlsx_bytes),
            filename='students.xlsx',
            dry_run=False,
        )
        wizard.action_process()
        self.assertEqual((wizard.total_rows, wizard.created_count, wizard.error_count), (1, 1, 0))
        student = self.env['tbu.student'].with_user(self.office).search([('student_code', '=', 'PPL-XLSX-SV1')])
        self.assertEqual(len(student), 1)
        self.assertEqual(student.name, 'Trần Thị Excel')
        self.assertEqual(student.cohort_id, self.cohort_a)
        self.assertEqual(student.major_id, self.major_a)
        self.assertEqual(student.admin_class_id, self.class_a)
        self.assertEqual(student.date_of_birth, date(2008, 1, 10))
        self.assertEqual(student.school_email, 'xlsx.sv1@tbu.edu.vn')

    def test_04_lecturer_csv_and_xlsx_import(self):
        """CSV dry-run/real/update and XLSX round-trip for tbu.lecturer."""
        headers = (
            'lecturer_code', 'name', 'faculty_code', 'department_code',
            'academic_title', 'degree', 'lecturer_type', 'email', 'phone', 'employment_status',
        )
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[(
                'PPL-IMP-GV1', 'TS. Lê Minh A', self.faculty_a.code, self.dept_a.code,
                'none', 'doctor', 'full_time', 'gv1.imp@tbu.edu.vn', '0911111222', 'active',
            )],
        )
        Lecturer = self.env['tbu.lecturer'].with_user(self.office)
        wizard = self._make_wizard(
            target_model='tbu.lecturer',
            upload_file=self._b64(csv_bytes),
            filename='lecturers.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.valid_rows, wizard.created_count, wizard.error_count), (1, 0, 0))
        self.assertFalse(Lecturer.search([('lecturer_code', '=', 'PPL-IMP-GV1')]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        lec = Lecturer.search([('lecturer_code', '=', 'PPL-IMP-GV1')])
        self.assertEqual(lec.name, 'TS. Lê Minh A')
        self.assertEqual(lec.faculty_id, self.faculty_a)

        # XLSX update existing
        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[(
                'PPL-IMP-GV1', 'PGS.TS. Lê Minh A', self.faculty_a.code, self.dept_a.code,
                'assoc_prof', 'doctor', 'full_time', 'gv1.upd@tbu.edu.vn', '0911111333', 'active',
            )],
            sheet_name='GiangVien',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'lecturers.xlsx',
            'update_existing': True,
        })
        wizard.action_process()
        self.assertEqual((wizard.updated_count, wizard.error_count), (1, 0))
        self.assertEqual(lec.name, 'PGS.TS. Lê Minh A')
        self.assertEqual(lec.work_email, 'gv1.upd@tbu.edu.vn')

    def test_05_security_non_office_and_owner_only(self):
        """Non-office roles are blocked; another office user cannot access owner's wizard."""
        for user in (self.leader, self.accountant, self.plain_internal, self.plain_portal):
            with self.assertRaises(AccessError):
                self._make_wizard(user=user, target_model='tbu.student')

        owner_wizard = self._make_wizard(user=self.office, target_model='tbu.student')
        with self.assertRaises(AccessError):
            owner_wizard.with_user(self.second_office).read(['target_model'])
        with self.assertRaises(AccessError):
            owner_wizard.with_user(self.second_office).action_download_template_csv()
        with self.assertRaises(AccessError):
            owner_wizard.with_user(self.second_office).action_process()
