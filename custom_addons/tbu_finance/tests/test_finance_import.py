import base64

from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_xlsx_template,
    extract_binary_bytes,
)

from .common import FinanceCase


@tagged('post_install', '-at_install')
class TestFinanceImportWizard(FinanceCase):

    prefix = 'FIN-IMP'
    year = 2059

    def _make_wizard(self, user=None, **vals):
        return self.env['tbu.finance.import.wizard'].with_user(user or self.accountant).create(vals)

    @staticmethod
    def _b64(raw_bytes):
        return base64.b64encode(raw_bytes).decode('ascii')

    def test_01_template_download_csv_and_xlsx(self):
        """Download CSV & XLSX templates for fee schedule and tuition exemption."""
        for target_model, suffix, required_col in [
            ('tbu.tuition.fee.schedule', 'tuition_fee_schedule', 'unit_price_per_credit'),
            ('tbu.tuition.exemption', 'tuition_exemption', 'discount_type'),
        ]:
            wizard = self._make_wizard(target_model=target_model)
            act_csv = wizard.action_download_template_csv()
            self.assertEqual(act_csv['type'], 'ir.actions.act_url')
            self.assertEqual(wizard.template_filename, f'template_{suffix}.csv')
            csv_text = extract_binary_bytes(wizard.template_file).decode('utf-8-sig')
            self.assertIn(required_col, csv_text.splitlines()[0])

            act_xlsx = wizard.action_download_template_xlsx()
            self.assertEqual(act_xlsx['type'], 'ir.actions.act_url')
            self.assertEqual(wizard.template_filename, f'template_{suffix}.xlsx')
            self.assertTrue(extract_binary_bytes(wizard.template_file).startswith(b'PK\x03\x04'))

    def test_02_fee_schedule_csv_xlsx_dry_run_real_and_update(self):
        """Dry-run, real import (CSV), and update_existing (XLSX) for tbu.tuition.fee.schedule."""
        headers = (
            'code', 'name', 'effective_from_date', 'unit_price_per_credit',
            'semester_code', 'degree_level', 'training_type',
            'retake_multiplier', 'improvement_multiplier', 'note',
        )
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[(
                'FIN-IMP-BG01', 'Biểu giá import 01', '2059-01-01', 480000,
                self.semester.code, 'bachelor', 'regular', 1.2, 1.1, 'QĐ import',
            )],
        )
        wizard = self._make_wizard(
            target_model='tbu.tuition.fee.schedule',
            upload_file=self._b64(csv_bytes),
            filename='fee_schedules.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.total_rows, wizard.valid_rows, wizard.created_count, wizard.error_count), (1, 1, 0, 0))
        self.assertFalse(self.schedules_model.search([('code', '=', 'FIN-IMP-BG01')]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        sched = self.schedules_model.search([('code', '=', 'FIN-IMP-BG01')])
        self.assertEqual(len(sched), 1)
        self.assertEqual(sched.unit_price_per_credit, 480000.0)

        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[
                ('FIN-IMP-BG01', 'Biểu giá import 01 (Sửa)', '2059-01-01', 520000,
                 self.semester.code, 'bachelor', 'regular', 1.25, 1.15, 'QĐ sửa'),
                ('FIN-IMP-BG02', 'Biểu giá import 02', '2059-01-01', 460000,
                 self.semester.code, 'bachelor', 'regular', 1.0, 1.0, 'QĐ mới'),
            ],
            sheet_name='tuition_fee_schedule',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'fee_schedules.xlsx',
            'update_existing': True,
        })
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.updated_count, wizard.error_count), (1, 1, 0))
        self.assertEqual(sched.unit_price_per_credit, 520000.0)
        self.assertTrue(self.schedules_model.search([('code', '=', 'FIN-IMP-BG02')]))

    def test_03_exemption_csv_xlsx_dry_run_and_real(self):
        """Dry-run, real import (CSV), and update_existing (XLSX) for tbu.tuition.exemption."""
        headers = (
            'code', 'name', 'student_code', 'effective_from_date', 'discount_type', 'reason',
            'semester_code', 'effective_to_date', 'discount_percent',
            'discount_amount', 'max_discount_amount',
        )
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[(
                'FIN-IMP-EX01', 'Miễn giảm SV A', self.student_a.student_code, '2059-01-01',
                'percent', 'QĐ-IMP-01', self.semester.code, '', 50, 0, 5000000,
            )],
        )
        wizard = self._make_wizard(
            target_model='tbu.tuition.exemption',
            upload_file=self._b64(csv_bytes),
            filename='exemptions.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.valid_rows, wizard.created_count, wizard.error_count), (1, 0, 0))
        self.assertFalse(self.exemptions_model.search([('code', '=', 'FIN-IMP-EX01')]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        ex = self.exemptions_model.search([('code', '=', 'FIN-IMP-EX01')])
        self.assertEqual(len(ex), 1)
        self.assertEqual(ex.discount_percent, 50.0)

        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[(
                'FIN-IMP-EX01', 'Miễn giảm SV A (Cập nhật)', self.student_a.student_code, '2059-01-01',
                'percent', 'QĐ-IMP-02', self.semester.code, '', 70, 0, 6000000,
            )],
            sheet_name='tuition_exemption',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'exemptions.xlsx',
            'update_existing': True,
        })
        wizard.action_process()
        self.assertEqual((wizard.updated_count, wizard.error_count), (1, 0))
        self.assertEqual(ex.discount_percent, 70.0)

    def test_04_security_non_accountant_blocked(self):
        """Non-accountant roles are blocked from tbu.finance.import.wizard."""
        for user in (self.office, self.leader, self.internal, self.portal):
            with self.assertRaises(AccessError):
                self._make_wizard(user=user, target_model='tbu.tuition.fee.schedule')
