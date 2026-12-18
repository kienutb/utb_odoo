from pathlib import Path

from lxml import etree
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import SchedulingCase


@tagged('post_install', '-at_install')
class TestScheduling(SchedulingCase):

    @mute_logger('odoo.sql_db')
    def test_01_section_crud_and_codes(self):
        """TC-SCH-01: section keys and protected enrollment counter."""
        section = self.make_section('IT101-01')
        self.assertEqual(section.faculty_id, self.faculty)
        with self.assertRaises(IntegrityError):
            self.make_section('it101-01')
        self.make_section('it101-01', semester_id=self.other_semester.id)
        for code, vals, exception in [
            ('IT 01', {}, ValidationError), ('ZERO', {'max_capacity': 0}, IntegrityError),
            ('NEG', {'enrolled_count': -1}, UserError),
        ]:
            with self.subTest(code=code), self.assertRaises(exception):
                self.make_section(code, **vals)
        with self.assertRaises(AccessError):
            section.enrolled_count = 1
        section.name = 'Tên mới'
        self.assertEqual(section.display_name, '[IT101-01] Tên mới')
        self.assertTrue(section.unlink())

    def test_02_schedule_ranges_and_capacity(self):
        """TC-SCH-02: date and slot order and configurable capacity."""
        section = self.make_section('A')
        for vals in [
            {'end_date': '2040-01-10'}, {'end_date': '2040-07-01'},
            {'start_slot_id': self.later_slot.id}, {'room_id': self.small_room.id},
        ]:
            with self.subTest(vals=vals), self.assertRaises(ValidationError):
                self.make_schedule(section, **vals)
        param = self.env['tbu.system.parameter'].create({
            'code': 'tbu.scheduling.enforce_room_capacity', 'name': 'Sức chứa phòng',
            'value_type': 'bool', 'value_raw': 'false',
        })
        param.action_activate()
        schedule = self.make_schedule(section, room_id=self.small_room.id)
        schedule.note = 'Ghi chú mới'
        self.assertEqual(schedule.note, 'Ghi chú mới')
        self.assertTrue(schedule.unlink())

    def test_03_room_conflicts(self):
        """TC-SCH-03: room conflict, adjacent time, separated dates and cancellation."""
        a, b = self.make_section('A'), self.make_section('B')
        self.make_schedule(a)
        with self.assertRaisesRegex(ValidationError, 'Trùng lịch phòng'):
            self.make_schedule(b)
        self.make_schedule(b, start_slot_id=self.later_slot.id, end_slot_id=self.later_slot.id)
        self.make_schedule(b, start_date='2040-05-16', end_date='2040-06-30')
        a.action_open()
        a.action_cancel()
        self.make_schedule(b)

    def test_04_lecturer_conflicts(self):
        """TC-SCH-04: inherited, explicit and reassigned lecturer collisions."""
        a = self.make_section('A', lecturer_id=self.lecturer.id)
        b = self.make_section('B', lecturer_id=self.lecturer.id)
        self.make_schedule(a)
        with self.assertRaisesRegex(ValidationError, 'Trùng lịch giảng dạy'):
            self.make_schedule(b, room_id=self.other_room.id)
        b.lecturer_id = False
        with self.assertRaisesRegex(ValidationError, 'Trùng lịch giảng dạy'):
            self.make_schedule(b, room_id=self.other_room.id, lecturer_id=self.lecturer.id)
        self.make_schedule(b, room_id=self.other_room.id)
        with self.assertRaisesRegex(ValidationError, 'Trùng lịch giảng dạy'):
            b.lecturer_id = self.lecturer
        self.assertFalse(b.lecturer_id)

    def test_05_workflow(self):
        """TC-SCH-05: transitions, audit, immutability and deletion."""
        section = self.make_section('A')
        draft_semester = self.make_section('D', semester_id=self.other_semester.id)
        with self.assertRaises(UserError):
            draft_semester.action_open()
        schedule = self.make_schedule(section)
        section.action_open()
        self.assertEqual(section.opened_by_id, self.office)
        section.with_user(self.env.uid).enrolled_count = 1
        with self.assertRaises(UserError):
            section.action_cancel()
        section.action_lock()
        with self.assertRaises(UserError):
            schedule.unlink()
        section.action_close()
        for operation in (lambda: section.write({'name': 'X'}), section.unlink, schedule.unlink,
                          lambda: schedule.write({'note': 'X'}), lambda: self.make_schedule(section)):
            with self.assertRaises(UserError):
                operation()
        another = self.make_section('B')
        another.action_open()
        another.action_cancel()
        self.assertEqual(another.state, 'cancelled')
        with self.assertRaises(UserError):
            another.unlink()
        self.assertTrue(draft_semester.unlink())

    def test_06_public_apis(self):
        """TC-SCH-06: time conflict results, seat availability and scoped lookup."""
        a, b, c, hidden = (
            self.make_section('A'), self.make_section('B'), self.make_section('C'),
            self.make_section('H', course_id=self.other_course.id),
        )
        sched_a = self.make_schedule(a)
        sched_b = self.make_schedule(b, room_id=self.other_room.id, start_date='2040-02-01')
        self.make_schedule(c, start_slot_id=self.later_slot.id, end_slot_id=self.later_slot.id)
        for section in (a, b, c, hidden):
            section.action_open()
        for user in (self.office, self.leader, self.student):
            with self.subTest(user=user.login):
                scoped = a.with_user(user)
                self.assertTrue(scoped.has_available_seat())
                result = scoped.check_sections_time_conflict(b.with_user(user))
                self.assertEqual([(item['schedule_a_id'], item['schedule_b_id']) for item in result],
                                 [(sched_a.id, sched_b.id)])
                self.assertFalse(scoped.check_sections_time_conflict(c.with_user(user)))
                self.assertEqual(scoped.find_schedule_conflicts((a | b | c).ids), result)
                found = scoped.get_open_sections_for_semester(self.semester.id)
                self.assertEqual(set(found.ids), set((a | b | c | hidden).ids if user != self.leader else (a | b | c).ids))
                self.assertEqual(set(scoped.get_open_sections_for_semester(self.semester.id, self.course.id).ids),
                                 set((a | b | c).ids))
        with self.assertRaises(AccessError):
            a.with_user(self.accountant).has_available_seat()

    def test_07_safe_labels_and_fk_access(self):
        """TC-SCH-07: scalar labels remain useful without relational disclosure."""
        section = self.make_section('A', lecturer_id=self.lecturer.id)
        schedule = self.make_schedule(section)
        section.action_open()
        for user in (self.teacher, self.student):
            with self.subTest(user=user.login):
                scoped = section.with_user(user)
                self.assertEqual(scoped.read([
                    'course_code', 'course_name', 'course_credits', 'semester_name', 'faculty_name', 'lecturer_name',
                ])[0]['lecturer_name'], self.lecturer.name)
                self.assertIn(self.room.code, scoped.schedule_summary)
                labels = schedule.with_user(user).read(['room_code', 'room_name', 'slot_label'])[0]
                self.assertEqual(labels['room_code'], self.room.code)
                self.assertIn(self.slot.start_time, labels['slot_label'])
                for record in (self.room, self.slot, self.semester, self.course, self.other_lecturer):
                    with self.assertRaises(AccessError):
                        record.with_user(user).read(['name'])
                with self.assertRaises(AccessError):
                    schedule.with_user(user).search([('room_id', '=', self.room.id)])
                with self.assertRaises(AccessError):
                    schedule.with_user(user).read(['room_id'])

    def test_08_role_matrix(self):
        """TC-SCH-08: all eight accounts and both scheduling scopes."""
        a = self.make_section('A', lecturer_id=self.lecturer.id)
        b = self.make_section('B', course_id=self.other_course.id, lecturer_id=self.other_lecturer.id)
        c = self.make_section('C', course_id=self.other_course.id)
        draft = self.make_section('D', lecturer_id=self.lecturer.id)
        sched_a = self.make_schedule(a)
        sched_b = self.make_schedule(b, day_of_week='2')
        sched_c = self.make_schedule(c, day_of_week='3', lecturer_id=self.lecturer.id)
        sched_draft = self.make_schedule(draft, day_of_week='4')
        for section in (a, b, c):
            section.action_open()
        for own, other, assigned, unpublished in ((a, b, c, draft), (sched_a, sched_b, sched_c, sched_draft)):
            own.check_access('write')
            for user in (self.office, self.admin, self.leader, self.teacher, self.student):
                self.assertTrue(own.with_user(user).read(['display_name']))
            for user in (self.admin, self.leader, self.teacher, self.student):
                with self.assertRaises(AccessError):
                    own.with_user(user).check_access('write')
            for user in (self.leader, self.teacher):
                with self.assertRaises(AccessError):
                    other.with_user(user).read(['display_name'])
            self.assertTrue(assigned.with_user(self.teacher).read(['display_name']))
            for user in (self.teacher, self.student):
                with self.assertRaises(AccessError):
                    unpublished.with_user(user).read(['display_name'])
            for user in (self.accountant, self.internal, self.portal):
                with self.assertRaises(AccessError):
                    own.with_user(user).read(['display_name'])
        a.action_lock()
        for record in (a, sched_a):
            self.assertTrue(record.with_user(self.teacher).read(['display_name']))
            with self.assertRaises(AccessError):
                record.with_user(self.student).read(['display_name'])
        a.action_close()
        self.assertTrue(sched_a.with_user(self.teacher).read(['display_name']))
        c.action_cancel()
        with self.assertRaises(AccessError):
            sched_c.with_user(self.teacher).read(['display_name'])

    def test_10_views_and_menu(self):
        """TC-SCH-10: validated view architecture and visible menu."""
        paths = (Path(__file__).resolve().parents[1] / 'views').glob('*.xml')
        for path in paths:
            root = etree.parse(path)
            self.assertFalse(root.xpath('//tree | //*[@attrs or @states]'), path.name)
        for model, prefix in ((self.sections, 'section'), (self.schedules, 'schedule')):
            views = [(self.env.ref(f'tbu_scheduling.tbu_class_{prefix}_view_{kind}').id, kind)
                     for kind in ('list', 'form', 'search')]
            for user in (self.office, self.admin, self.leader):
                self.assertEqual(set(model.with_user(user).get_views(views)['views']), {'list', 'form', 'search'})
        menu = self.env.ref('tbu_scheduling.menu_tbu_scheduling_root')
        self.assertEqual(menu.sequence, 60)
        self.assertIn(menu.id, menu.with_user(self.office)._visible_menu_ids())
        self.assertNotIn(menu.id, menu.with_user(self.accountant)._visible_menu_ids())
