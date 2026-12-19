import base64

from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_xlsx_template,
    extract_binary_bytes,
)

from .common import GradingCase


@tagged('post_install', '-at_install')
class TestGradeImportWizard(GradingCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sheet = cls.sheets.create({
            'section_id': cls.sec_a.id,
            'policy_id': cls.policy_qc_2021.id,
        })
        cls.sheet.action_load_students()

    def _make_wizard(self, user=None, sheet=None, **vals):
        return self.env['tbu.grade.import.wizard'].with_user(user or self.office).create({
            'sheet_id': (sheet or self.sheet).id,
            **vals,
        })

    @staticmethod
    def _b64(raw_bytes):
        return base64.b64encode(raw_bytes).decode('ascii')

    def _component_codes(self):
        return self.sheet.component_ids.sorted(key=lambda c: (c.sequence, c.id)).mapped('code')

    def _student_score_map(self, student):
        line = self.sheet.line_ids.filtered(lambda l: l.student_id == student)[:1]
        return {cs.component_code: cs.score for cs in line.component_score_ids}

    def test_01_dynamic_template_download_csv_and_xlsx(self):
        """CSV & XLSX templates dynamically include all component codes of sheet_id."""
        comp_codes = self._component_codes()
        self.assertTrue(comp_codes)
        wizard = self._make_wizard()

        act_csv = wizard.action_download_template_csv()
        self.assertEqual(act_csv['type'], 'ir.actions.act_url')
        csv_text = extract_binary_bytes(wizard.template_file).decode('utf-8-sig')
        header_line = csv_text.splitlines()[0]
        self.assertIn('student_code', header_line)
        for code in comp_codes:
            self.assertIn(code, header_line)
        self.assertIn('is_absent_final', header_line)
        self.assertIn('is_banned', header_line)
        self.assertIn(self.student_a.student_code, csv_text)

        act_xlsx = wizard.action_download_template_xlsx()
        self.assertEqual(act_xlsx['type'], 'ir.actions.act_url')
        self.assertTrue(extract_binary_bytes(wizard.template_file).startswith(b'PK\x03\x04'))

    def test_02_import_csv_xlsx_office_and_assigned_lecturer(self):
        """Dry-run leaves scores untouched; office (CSV) and assigned lecturer (XLSX) update scores."""
        comp_codes = self._component_codes()
        headers = ['student_code'] + comp_codes + ['is_absent_final', 'is_banned', 'note']
        row_office = [self.student_a.student_code] + [7.5 for _ in comp_codes] + ['0', '0', 'Nhập bởi PĐT']
        csv_bytes = build_csv_template(headers, sample_rows=[row_office])

        wizard = self._make_wizard(
            user=self.office,
            upload_file=self._b64(csv_bytes),
            filename='grades.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.total_rows, wizard.valid_rows, wizard.updated_count, wizard.error_count), (1, 1, 0, 0))
        scores_after_dry = self._student_score_map(self.student_a)
        for code in comp_codes:
            self.assertFalse(scores_after_dry[code])

        # Real import as academic office (CSV)
        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.updated_count, wizard.error_count), (1, 0))
        scores_after_office = self._student_score_map(self.student_a)
        for code in comp_codes:
            self.assertAlmostEqual(scores_after_office[code], 7.5)

        # Real import as assigned lecturer on draft sheet (XLSX)
        row_lec = [self.student_a.student_code] + [8.5 for _ in comp_codes] + ['0', '0', 'Nhập bởi GV']
        xlsx_bytes = build_xlsx_template(headers, sample_rows=[row_lec], sheet_name='BangDiem')
        lec_wizard = self._make_wizard(
            user=self.lecturer_user_a,
            upload_file=self._b64(xlsx_bytes),
            filename='grades.xlsx',
            dry_run=False,
        )
        lec_wizard.action_process()
        self.assertEqual((lec_wizard.updated_count, lec_wizard.error_count), (1, 0))
        scores_after_lec = self._student_score_map(self.student_a)
        for code in comp_codes:
            self.assertAlmostEqual(scores_after_lec[code], 8.5)

        lec_wizard.action_reset()
        self.assertEqual(lec_wizard.state, 'draft')
        self.assertFalse(lec_wizard.line_ids)

    def test_03_reject_score_out_of_range_and_rollback(self):
        """Scores outside 0..10 produce error lines and roll back all updates."""
        comp_codes = self._component_codes()
        headers = ['student_code'] + comp_codes + ['is_absent_final', 'is_banned', 'note']
        for bad_score in (-0.5, 10.5):
            row = [self.student_a.student_code] + [bad_score for _ in comp_codes] + ['0', '0', '']
            csv_bytes = build_csv_template(headers, sample_rows=[row])
            wizard = self._make_wizard(
                user=self.office,
                upload_file=self._b64(csv_bytes),
                filename='bad_score.csv',
                dry_run=False,
            )
            wizard.action_process()
            self.assertEqual((wizard.error_count, wizard.updated_count), (1, 0))
            self.assertIn('0 đến 10', wizard.line_ids[0].message)
            scores = self._student_score_map(self.student_a)
            for code in comp_codes:
                self.assertFalse(scores[code])

    def test_04_security_block_student_accountant_and_other_lecturer(self):
        """Student and accountant are denied; unassigned lecturer cannot import into another's sheet."""
        for user in (self.student_user_a, self.accountant):
            with self.assertRaises(AccessError):
                self._make_wizard(user=user).action_download_template_csv()

        other_lec_wizard = self._make_wizard(user=self.lecturer_user_b)
        with self.assertRaises(AccessError):
            other_lec_wizard.action_download_template_csv()
