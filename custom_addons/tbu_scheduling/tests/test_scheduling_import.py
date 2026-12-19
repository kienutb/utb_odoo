import base64

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.tbu_base.models.tbu_import_utils import (
    build_csv_template,
    build_xlsx_template,
    extract_binary_bytes,
)

from .common import SchedulingCase


@tagged('post_install', '-at_install')
class TestSchedulingImportWizard(SchedulingCase):

    def _make_wizard(self, user=None, **vals):
        return self.env['tbu.scheduling.import.wizard'].with_user(user or self.office).create(vals)

    @staticmethod
    def _b64(raw_bytes):
        return base64.b64encode(raw_bytes).decode('ascii')

    def test_01_template_download_csv_and_xlsx(self):
        """Download CSV & XLSX templates for class section and class schedule."""
        for target_model, suffix, required_col in [
            ('tbu.class.section', 'class_section', 'code'),
            ('tbu.class.schedule', 'class_schedule', 'section_code'),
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

    def test_02_section_csv_xlsx_dry_run_real_and_update(self):
        """Dry-run, real import, update_existing, and XLSX round-trip for tbu.class.section."""
        headers = ('code', 'name', 'semester_code', 'course_code', 'max_capacity', 'lecturer_code', 'note')
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[
                ('SCH-IMP-01', 'Lớp Import 01', self.semester.code, self.course.code, 50, self.lecturer.lecturer_code, 'Nhóm 1'),
            ],
        )
        wizard = self._make_wizard(
            target_model='tbu.class.section',
            upload_file=self._b64(csv_bytes),
            filename='sections.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.total_rows, wizard.valid_rows, wizard.created_count, wizard.error_count), (1, 1, 0, 0))
        self.assertFalse(self.sections.search([('code', '=', 'SCH-IMP-01')]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        sec1 = self.sections.search([('code', '=', 'SCH-IMP-01')])
        self.assertEqual(len(sec1), 1)
        self.assertEqual(sec1.max_capacity, 50)

        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[
                ('SCH-IMP-01', 'Lớp Import 01 (Sửa)', self.semester.code, self.course.code, 60, self.lecturer.lecturer_code, 'Đã sửa'),
                ('SCH-IMP-02', 'Lớp Import 02', self.semester.code, self.course.code, 45, self.lecturer.lecturer_code, 'Mới'),
            ],
            sheet_name='class_section',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'sections.xlsx',
            'update_existing': True,
        })
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.updated_count, wizard.error_count), (1, 1, 0))
        self.assertEqual(sec1.name, 'Lớp Import 01 (Sửa)')
        self.assertEqual(sec1.max_capacity, 60)
        self.assertTrue(self.sections.search([('code', '=', 'SCH-IMP-02')]))

    def test_03_schedule_csv_xlsx_dry_run_and_real(self):
        """Dry-run, real import (CSV), and XLSX update for tbu.class.schedule."""
        sec = self.make_section('SCH-IMP-S1')
        headers = (
            'section_code', 'semester_code', 'day_of_week',
            'start_slot_code', 'end_slot_code', 'room_code',
            'start_date', 'end_date', 'lecturer_code', 'note',
        )
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[(
                sec.code, self.semester.code, '2',
                self.slot.code, self.slot.code, self.room.code,
                '2040-01-15', '2040-05-15', self.lecturer.lecturer_code, 'Lịch sáng',
            )],
        )
        wizard = self._make_wizard(
            target_model='tbu.class.schedule',
            upload_file=self._b64(csv_bytes),
            filename='schedules.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.valid_rows, wizard.created_count, wizard.error_count), (1, 0, 0))
        self.assertFalse(self.schedules.search([('section_id', '=', sec.id)]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.created_count, wizard.error_count), (1, 0))
        sched = self.schedules.search([('section_id', '=', sec.id)])
        self.assertEqual(len(sched), 1)
        self.assertEqual(sched.room_id, self.room)

        xlsx_bytes = build_xlsx_template(
            headers,
            sample_rows=[(
                sec.code, self.semester.code, '2',
                self.slot.code, self.slot.code, self.other_room.code,
                '2040-01-15', '2040-05-15', self.lecturer.lecturer_code, 'Đổi phòng',
            )],
            sheet_name='class_schedule',
        )
        wizard.write({
            'upload_file': self._b64(xlsx_bytes),
            'filename': 'schedules.xlsx',
            'update_existing': True,
        })
        wizard.action_process()
        self.assertEqual((wizard.updated_count, wizard.error_count), (1, 0))
        self.assertEqual(sched.room_id, self.other_room)

    @mute_logger('odoo.sql_db')
    def test_04_schedule_room_conflict_in_file_rolls_back(self):
        """Two rows colliding on same room/day/slot/date in one file fail preview and roll back real import."""
        sec_a = self.make_section('SCH-CONF-A')
        sec_b = self.make_section('SCH-CONF-B')
        headers = (
            'section_code', 'semester_code', 'day_of_week',
            'start_slot_code', 'end_slot_code', 'room_code',
            'start_date', 'end_date', 'lecturer_code', 'note',
        )
        csv_bytes = build_csv_template(
            headers,
            sample_rows=[
                (sec_a.code, self.semester.code, '3', self.slot.code, self.slot.code,
                 self.room.code, '2040-02-01', '2040-05-01', self.lecturer.lecturer_code, ''),
                (sec_b.code, self.semester.code, '3', self.slot.code, self.slot.code,
                 self.room.code, '2040-02-01', '2040-05-01', self.other_lecturer.lecturer_code, ''),
            ],
        )
        wizard = self._make_wizard(
            target_model='tbu.class.schedule',
            upload_file=self._b64(csv_bytes),
            filename='conflict.csv',
            dry_run=True,
        )
        wizard.action_process()
        self.assertEqual((wizard.valid_rows, wizard.error_count, wizard.created_count), (1, 1, 0))
        self.assertFalse(self.schedules.search([('section_id', 'in', [sec_a.id, sec_b.id])]))

        wizard.write({'dry_run': False})
        wizard.action_process()
        self.assertEqual((wizard.valid_rows, wizard.error_count, wizard.created_count), (1, 1, 0))
        self.assertFalse(self.schedules.search([('section_id', 'in', [sec_a.id, sec_b.id])]))

    def test_05_security_non_office_blocked(self):
        """Non-office roles cannot create or use tbu.scheduling.import.wizard."""
        for user in (self.leader, self.accountant, self.teacher, self.student, self.internal, self.portal):
            with self.assertRaises(AccessError):
                self._make_wizard(user=user, target_model='tbu.class.section')
