from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CatalogCase


@tagged('post_install', '-at_install')
class TestCatalogImport(CatalogCase):

    def test_07_dry_run_and_row_reports(self):
        """TC-CAT-07: Valid dry runs, lookup by exact FK code, BOM, delimiter and row errors."""
        self.create_entry('tbu.faculty', 'FAC_A')
        for model, content, count in [
            ('tbu.faculty', '\ufeffcode;name\nNEW_A;Khoa mới\nNEW_B;Khoa B\n', 2),
            ('tbu.department', 'code;name;faculty_code\nNEW_A;Bộ môn;fac_a\n', 1),
        ]:
            target = self.catalog[model]
            before = target.search_count([])
            wizard = self.create_wizard(content, target_model=model, delimiter=';')
            action = wizard.action_run_import()
            self.assertEqual(action['res_id'], wizard.id)
            self.assertEqual((wizard.total_rows, wizard.valid_rows, wizard.created_count, wizard.error_count),
                             (count, count, 0, 0))
            self.assertEqual(wizard.line_ids.mapped('row_number'), list(range(2, count + 2)))
            self.assertEqual(set(wizard.line_ids.mapped('action_taken')), {'create'})
            self.assertEqual(target.search_count([]), before)

        wizard.write({'csv_file': self.encode_csv(
            'code;name;faculty_code\nGOOD;Bộ môn;FAC_A\nBAD;Thiếu FK;FACXA\ngood;Trùng;FAC_A\n',
        )})
        wizard.action_run_import()
        self.assertEqual((wizard.valid_rows, wizard.error_count, len(wizard.line_ids)), (1, 2, 3))
        errors = wizard.line_ids.filtered(lambda line: line.status == 'error')
        self.assertEqual(errors.mapped('row_number'), [3, 4])
        self.assertIn('FACXA', errors[0].message)
        self.assertIn('trùng', errors[1].message)
        self.assertFalse(self.catalog['tbu.department'].search([('code', '=', 'GOOD')]))
        wizard.csv_file = self.encode_csv('code;name\nBAD;Thiếu header\n')
        with self.assertRaises(ValidationError):
            wizard.action_run_import()

    @mute_logger('odoo.sql_db')
    def test_08_real_import_atomic_and_update(self):
        """TC-CAT-08: Failed writes roll back as a batch; successful writes and updates persist."""
        target = self.catalog['tbu.room']
        wizard = self.create_wizard(
            'code,name,capacity\nR_1,Phòng một,40\nR_2,Phòng lỗi,0\nR_3,Phòng ba,50\n',
            target_model='tbu.room', dry_run=False,
        )
        wizard.action_run_import()
        self.assertEqual((wizard.valid_rows, wizard.error_count, wizard.created_count), (2, 1, 0))
        self.assertEqual(wizard.line_ids.filtered(lambda line: line.status == 'error').row_number, 3)
        self.assertFalse(target.search([('code', 'in', ['R_1', 'R_2', 'R_3'])]))

        wizard.csv_file = self.encode_csv('code,name,capacity\nR_1,Phòng một,40\nR_2,Phòng hai,50\n')
        wizard.action_run_import()
        self.assertEqual((wizard.created_count, wizard.error_count, len(wizard.line_ids)), (2, 0, 2))
        self.assertEqual(target.search_count([('code', 'in', ['R_1', 'R_2'])]), 2)
        original = target.search([('code', '=', 'R_1')])
        original.active = False
        wizard.write({'update_existing': True, 'csv_file': self.encode_csv(
            'code,name,capacity\nr_1,Đã sửa,75\nR_3,Sai,0\n',
        )})
        wizard.action_run_import()
        self.assertEqual((wizard.updated_count, wizard.error_count, original.capacity), (0, 1, 40))
        wizard.csv_file = self.encode_csv('code,name,capacity\nr_1,Đã sửa,75\n')
        wizard.action_run_import()
        self.assertEqual((wizard.updated_count, wizard.created_count, wizard.error_count), (1, 0, 0))
        self.assertEqual((original.code, original.name, original.capacity), ('R_1', 'Đã sửa', 75))
        self.assertEqual(target.with_context(active_test=False).search([('code', '=ilike', r'R\_1')]), original)
