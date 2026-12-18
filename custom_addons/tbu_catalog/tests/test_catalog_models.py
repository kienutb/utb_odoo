from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CatalogCase


@tagged('post_install', '-at_install')
class TestCatalogModels(CatalogCase):

    @mute_logger('odoo.sql_db')
    def test_01_catalog_crud_codes(self):
        """TC-CAT-01: All nine models implement CRUD, code format and case-insensitive uniqueness."""
        year = self.create_year()
        entries = (*self.create_organization(), year, self.create_semester(year),
                   self.create_entry('tbu.room', 'ROOM-A'), self.create_entry('tbu.time.slot', 'SLOT-A'))
        for entry in entries:
            with self.subTest(model=entry._name):
                entry.write({'name': 'Tên mới'})
                self.assertEqual(entry.read(['name'])[0]['name'], 'Tên mới')
                self.assertEqual(entry.display_name, f'[{entry.code}] Tên mới')
                self.assertIn(entry.id, [record_id for record_id, _ in entry.name_search(entry.code)])
                # Copies of inactive calendars and time slots avoid unrelated overlap checks.
                vals = {'code': entry.code.lower(), 'active': False}
                if entry._name == 'tbu.semester':
                    vals['sequence'] = 2
                with self.assertRaises((IntegrityError, ValidationError)):
                    entry.copy(vals)
                    self.env.flush_all()
                for code in ('bad code', 'bad@code', 'mã'):
                    with self.assertRaises(ValidationError):
                        entry.copy(dict(vals, code=code))
        for entry in reversed(entries):
            entry.unlink()
            self.assertFalse(entry.exists())

    @mute_logger('odoo.sql_db')
    def test_02_organization_constraints(self):
        """TC-CAT-02: Faculty consistency, stored related faculty, and numeric bounds."""
        faculty, department, major, cohort, admin_class = self.create_organization()
        other = self.create_entry('tbu.faculty', 'OTHER')
        with self.assertRaises(ValidationError):
            self.create_entry('tbu.major', 'INVALID', faculty_id=other.id, department_id=department.id)
        with self.assertRaises(ValidationError):
            department.faculty_id = other
        self.assertTrue(admin_class._fields['faculty_id'].store)
        self.assertEqual(admin_class.faculty_id, faculty)
        with self.assertRaises(AccessError):
            admin_class.write({'faculty_id': other.id})
        major.write({'faculty_id': other.id, 'department_id': False})
        admin_class.flush_recordset(['faculty_id'])
        admin_class.invalidate_recordset(['faculty_id'])
        self.assertEqual(admin_class.faculty_id, other)
        for model, values in [
            (cohort, {'admission_year': 1949}),
            (cohort, {'admission_year': 2101}),
            (cohort, {'expected_graduation_year': 2025}),
            (admin_class, {'expected_size': -1}),
            (major, {'standard_duration_years': -1}),
        ]:
            with self.assertRaises((IntegrityError, ValidationError)):
                model.write(values)
                self.env.flush_all()
        cohort.expected_graduation_year = 2026
        cohort.expected_graduation_year = False
        self.assertFalse(cohort.expected_graduation_year)

    @mute_logger('odoo.sql_db')
    def test_03_academic_dates(self):
        """TC-CAT-03: Date ordering, parent bounds, overlaps, and the semester sequence."""
        with self.assertRaises((IntegrityError, ValidationError)):
            self.create_year(end_date='2026-09-01')
        year = self.create_year()
        with self.assertRaises(ValidationError):
            self.create_year(2027, start_date='2027-08-31')
        archived = self.create_year(2027, start_date='2027-08-31', active=False)
        with self.assertRaises(ValidationError):
            archived.active = True
        with self.assertRaises(ValidationError):
            self.create_semester(year, start_date='2026-08-31')
        with self.assertRaises((IntegrityError, ValidationError)):
            self.create_semester(year, end_date=year.start_date)
        first = self.create_semester(year, end_date='2027-01-31')
        with self.assertRaises(ValidationError):
            self.create_entry('tbu.semester', 'OVERLAP', academic_year_id=year.id, sequence=2,
                              start_date='2027-01-31', end_date='2027-06-01')
        with self.assertRaises((IntegrityError, ValidationError)):
            self.create_entry('tbu.semester', 'REPEAT-SEQUENCE', academic_year_id=year.id, sequence=1,
                              start_date='2027-02-01', end_date='2027-06-01')
        first.active = False
        with self.assertRaises(ValidationError):
            year.start_date = '2026-09-02'

    @mute_logger('odoo.sql_db')
    def test_04_period_lifecycle(self):
        """TC-CAT-04: Legal transitions, closing guards, and current flags."""
        first, second = self.create_year(), self.create_year(2027)
        sem1, sem2 = self.create_semester(first), self.create_semester(second)
        with self.assertRaises(ValidationError):
            sem1.action_open()
        with self.assertRaises(UserError):
            first.write({'is_current': True})
        with self.assertRaises(UserError):
            self.create_year(2028, state='open')
        first.action_open()
        second.action_open()
        with self.assertRaises(UserError):
            first.action_close()
        sem1.action_open()
        sem2.action_open()
        with self.assertRaises(UserError):
            first.action_close()
        with self.assertRaises(UserError):
            first.unlink()
        with self.assertRaises(UserError):
            sem1.unlink()
        for old, new in ((first, second), (sem1, sem2)):
            old.action_set_current()
            self.assertTrue(old.is_current)
            old.active = False
            with self.assertRaises((IntegrityError, ValidationError)):
                new.is_current = True
                self.env.flush_all()
            new.action_set_current()
            self.assertFalse(old.is_current)
            self.assertTrue(new.is_current)
            self.assertEqual(new.with_context(active_test=False).search([('is_current', '=', True)]), new)
        sem2.action_close()
        second.action_close()
        for record in (sem2, second):
            self.assertFalse(record.is_current)
            with self.assertRaises(UserError):
                record.action_open()
            with self.assertRaises(UserError):
                record.unlink()
            with self.assertRaises(UserError):
                record.code = 'REWRITE-CLOSED'

    @mute_logger('odoo.sql_db')
    def test_05_rooms_and_slots(self):
        """TC-CAT-05: Capacity, slot boundaries, valid times and archive/reactivation."""
        with self.assertRaises((IntegrityError, ValidationError)):
            self.create_entry('tbu.room', 'SMALL', capacity=0)
        first = self.create_entry('tbu.time.slot', 'FIRST')
        second = self.create_entry(
            'tbu.time.slot', 'SECOND', period_number=2, start_time='07:50', end_time='08:40',
        )
        self.assertEqual((first.end_minute, second.start_minute, second.duration_minutes), (470, 470, 50))
        with self.assertRaises(AccessError):
            second.write({'start_minute': 0})
        with self.assertRaises(ValidationError):
            self.create_entry('tbu.time.slot', 'OVERLAP', period_number=3, start_time='07:30', end_time='08:20')
        with self.assertRaises((IntegrityError, ValidationError)):
            self.create_entry('tbu.time.slot', 'REPEAT', period_number=2, start_time='09:00', end_time='10:00')
        for start, end in [('7:00', '08:00'), ('07:00xxx', '08:00'), ('24:00', '24:00'), ('07:00', '07:00')]:
            with self.assertRaises((IntegrityError, ValidationError)):
                self.create_entry('tbu.time.slot', 'INVALID', period_number=3, start_time=start, end_time=end)
        late = self.create_entry('tbu.time.slot', 'LATE', period_number=3, start_time='23:59', end_time='24:00')
        self.assertEqual(late.duration_minutes, 1)
        first.active = False
        self.create_entry('tbu.time.slot', 'REUSED', period_number=1)
        with self.assertRaises((IntegrityError, ValidationError)):
            first.active = True
            self.env.flush_all()

    def test_06_delete_and_archive(self):
        """TC-CAT-06: Linked and archived dependents prevent deletion."""
        *parents, admin_class = self.create_organization()
        year = self.create_year()
        semester = self.create_semester(year)
        admin_class.active = False
        semester.active = False
        for record in (*parents, year):
            with self.assertRaises(UserError):
                record.unlink()
            record.active = False
            self.assertFalse(record.active)
