import base64

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_xlsx_template,
    extract_binary_bytes,
)

from .common import CurriculumCase


@tagged('post_install', '-at_install')
class TestCurriculumImportWizard(CurriculumCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.leader = cls.make_user('faculty_leader')
        cls.accountant = cls.make_user('accountant')
        cls.plain_internal = cls.make_user('base.group_user')
        cls.plain_portal = cls.make_user('base.group_portal')
        cls.draft_curriculum = cls.make_curriculum(code='CUR-IMP-V1', state='draft')
        cls.draft_group = cls.make_group(cls.draft_curriculum, code='CSN')

    def _make_wizard(self, user=None, **vals):
        return self.env['tbu.curriculum.import.wizard'].with_user(user or self.office).create(vals)

    @staticmethod
    def _b64(raw_bytes):
        return base64.b64encode(raw_bytes).decode('ascii')

    def test_01_template_download_csv_and_xlsx(self):
        """Download CSV & XLSX templates for course, prerequisite, and curriculum line."""
        for target_model, prefix, required_col in [
            ('tbu.course', 'mau_import_hoc_phan', 'code'),
            ('tbu.course.prerequisite', 'mau_import_dieu_kien_hp', 'course_code'),
            ('tbu.curriculum.line', 'mau_import_ctdt_chi_tiet', 'curriculum_code'),
        ]:
            wizard = self._make_wizard(target_model=target_model)
            act_csv = wizard.action_download_template_csv()
            self.assertEqual(act_csv['type'], 'ir.actions.act_url')
            self.assertEqual(wizard.template_filename, f'{prefix}.csv')
            csv_text = extract_binary_bytes(wizard.template_file).decode('utf-8-sig')
            self.assertIn(required_col, csv_text.splitlines()[0])

            act_xlsx = wizard.action_download_template_xlsx()
            self.assertEqual(act_xlsx['type'], 'ir.actions.act_url')
            self.assertEqual(wizard.template_filename, f'{prefix}.xlsx')
            self.assertTrue(extract_binary_bytes(wizard.template_file).startswith(b'PK\x03\x04'))

    @mute_logger('odoo.sql_db')
    def test_02_course_csv_xlsx_dry_run_real_and_update(self):
        """CSV dry-run, error row, real import, update_existing, and XLSX round-trip for tbu.course."""
        headers = ('code', 'name', 'credits', 'faculty_code', 'theory_hours', 'practice_hours', 'is_shared')
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[
                ('CUR-IMP-101', 'Lập trình Cơ sở', 3, self.faculty.code, 30, 30, '0'),
                ('CUR-IMP-BAD', 'Sai khoa', 2, 'NO_SUCH_FAC', 30, 0, '0'),
            ],
        )
        Course = self.training['tbu.course']
        wizard = self._make_wizard(
            target_model='tbu.course',
            upload_file=self._b64(csv_bytes),
            filename='courses.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.total_rows, wizard.valid_rows, wizard.created_count, wizard.error_count), (2, 1, 0, 1))
        self.assertFalse(Course.search([('code', '=', 'CUR-IMP-101')]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 1))
        course = Course.search([('code', '=', 'CUR-IMP-101')])
        self.assertEqual(len(course), 1)
        self.assertEqual(course.credits, 3.0)

        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[
                ('CUR-IMP-101', 'Lập trình Cơ sở (Cập nhật)', 4, self.faculty.code, 45, 15, '1'),
                ('CUR-IMP-102', 'Cấu trúc Dữ liệu', 3, self.faculty.code, 30, 30, '0'),
            ],
            sheet_name='HocPhan',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'courses.xlsx',
            'update_existing': True,
        })
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.updated_count, wizard.error_count), (1, 1, 0))
        self.assertEqual(course.name, 'Lập trình Cơ sở (Cập nhật)')
        self.assertEqual(course.credits, 4.0)
        self.assertTrue(course.is_shared)
        self.assertTrue(Course.search([('code', '=', 'CUR-IMP-102')]))

    def test_03_prerequisite_csv_and_xlsx_import(self):
        """CSV dry-run/real and XLSX update for tbu.course.prerequisite."""
        headers = ('course_code', 'required_course_code', 'relation_type', 'min_grade_note')
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[(self.course_b.code, self.course_a.code, 'prerequisite', 'D')],
        )
        Prereq = self.training['tbu.course.prerequisite']
        wizard = self._make_wizard(
            target_model='tbu.course.prerequisite',
            upload_file=self._b64(csv_bytes),
            filename='prereq.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.valid_rows, wizard.created_count, wizard.error_count), (1, 0, 0))
        self.assertFalse(Prereq.search([
            ('course_id', '=', self.course_b.id),
            ('required_course_id', '=', self.course_a.id),
        ]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        rule = Prereq.search([
            ('course_id', '=', self.course_b.id),
            ('required_course_id', '=', self.course_a.id),
        ])
        self.assertEqual(len(rule), 1)
        self.assertEqual(rule.relation_type, 'prerequisite')

        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[(self.course_b.code, self.course_a.code, 'previous', 'C')],
            sheet_name='DieuKienHP',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'prereq.xlsx',
            'update_existing': True,
        })
        wizard.action_process()
        self.assertEqual((wizard.updated_count, wizard.error_count), (1, 0))
        self.assertEqual(rule.relation_type, 'previous')
        self.assertEqual(rule.min_grade_note, 'C')

    def test_04_curriculum_line_draft_csv_and_xlsx_import(self):
        """CSV dry-run/real and XLSX round-trip for draft tbu.curriculum.line."""
        headers = (
            'curriculum_code', 'group_code', 'course_code',
            'recommended_semester', 'is_mandatory', 'credits_snapshot', 'sequence', 'note',
        )
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[(
                self.draft_curriculum.code, self.draft_group.code, self.course_a.code,
                1, '1', 3, 10, 'Bắt buộc HK1',
            )],
        )
        Line = self.training['tbu.curriculum.line']
        wizard = self._make_wizard(
            target_model='tbu.curriculum.line',
            upload_file=self._b64(csv_bytes),
            filename='curr_lines.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.valid_rows, wizard.created_count, wizard.error_count), (1, 0, 0))
        self.assertFalse(Line.search([('curriculum_id', '=', self.draft_curriculum.id)]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        line_a = Line.search([
            ('curriculum_id', '=', self.draft_curriculum.id),
            ('course_id', '=', self.course_a.id),
        ])
        self.assertEqual(len(line_a), 1)
        self.assertEqual(line_a.recommended_semester, 1)

        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[(
                self.draft_curriculum.code, self.draft_group.code, self.course_b.code,
                2, '0', 2, 20, 'Tự chọn HK2',
            )],
            sheet_name='CTDT_ChiTiet',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'curr_lines.xlsx',
        })
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        line_b = Line.search([
            ('curriculum_id', '=', self.draft_curriculum.id),
            ('course_id', '=', self.course_b.id),
        ])
        self.assertEqual(len(line_b), 1)
        self.assertFalse(line_b.is_mandatory)

    def test_05_security_non_office_blocked(self):
        """Non-office roles are denied access to tbu.curriculum.import.wizard."""
        for user in (self.leader, self.accountant, self.plain_internal, self.plain_portal):
            with self.assertRaises(AccessError):
                self._make_wizard(user=user, target_model='tbu.course')
