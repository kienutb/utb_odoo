import csv
from datetime import date, timedelta
from pathlib import Path

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import SchedulingCase


EXPECTED_GRID_KEYS = {
    'semesters',
    'selected_semester_id',
    'selected_semester',
    'rooms',
    'lecturers',
    'faculties',
    'slots',
    'weekdays',
    'view_mode',
    'week_start',
    'week_end',
    'can_auto_schedule',
    'entries',
    'groups',
}


@tagged('post_install', '-at_install')
class TestAutoScheduleAndGrid(SchedulingCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.office_other = new_test_user(
            cls.env, login='sch_qa_office_2', groups='tbu_base.group_tbu_academic_office',
        )
        cls.room_25, cls.room_45, cls.room_80, cls.room_120 = cls.env['tbu.room'].create([
            {'code': 'SCH-AG-R25', 'name': 'Phòng 25', 'capacity': 25},
            {'code': 'SCH-AG-R45', 'name': 'Phòng 45', 'capacity': 45},
            {'code': 'SCH-AG-R80', 'name': 'Phòng 80', 'capacity': 80},
            {'code': 'SCH-AG-R120', 'name': 'Phòng 120', 'capacity': 120},
        ])
        cls.slot_3, cls.slot_4, cls.slot_pm_1, cls.slot_pm_gap = cls.env['tbu.time.slot'].create([
            {
                'code': 'SCH-AG-S3', 'name': 'Tiết 3', 'period_number': 20403,
                'session': 'morning', 'start_time': '02:40', 'end_time': '03:30',
            },
            {
                'code': 'SCH-AG-S4', 'name': 'Tiết 4', 'period_number': 20404,
                'session': 'morning', 'start_time': '03:30', 'end_time': '04:20',
            },
            {
                'code': 'SCH-AG-PM1', 'name': 'Tiết chiều 1', 'period_number': 20405,
                'session': 'afternoon', 'start_time': '13:00', 'end_time': '13:50',
            },
            {
                'code': 'SCH-AG-PMG', 'name': 'Tiết chiều cách quãng', 'period_number': 20407,
                'session': 'afternoon', 'start_time': '14:40', 'end_time': '15:30',
            },
        ])
        cls.wizards = cls.env['tbu.auto.schedule.wizard'].with_user(cls.office)
        cls.wizard_lines = cls.env['tbu.auto.schedule.wizard.line'].with_user(cls.office)

    def make_wizard(self, **vals):
        defaults = {
            'semester_id': self.semester.id,
            'sessions_per_week': 1,
            'slots_per_session': 2,
            'weekday_scope': 'mon_fri',
            'only_unscheduled': True,
            'replace_draft_schedules': False,
        }
        return self.wizards.create(defaults | vals)

    def test_11a_wizard_validation_and_slot_blocks(self):
        """TC-SCH-11(a): input bounds and consecutive same-session slot blocks."""
        for bad_vals in (
            {'sessions_per_week': 0},
            {'sessions_per_week': -1},
            {'sessions_per_week': 7},
            {'slots_per_session': 0},
            {'slots_per_session': -2},
            {'slots_per_session': 7},
        ):
            with self.subTest(bad_vals=bad_vals), self.assertRaises(ValidationError):
                self.make_wizard(**bad_vals)

        wizard = self.make_wizard(slots_per_session=2)
        blocks = [(start.id, end.id) for start, end, _s_min, _e_min in wizard._build_slot_blocks()]
        self.assertIn((self.slot.id, self.later_slot.id), blocks)
        self.assertIn((self.later_slot.id, self.slot_3.id), blocks)
        self.assertIn((self.slot_3.id, self.slot_4.id), blocks)
        # Must NOT bridge different sessions (morning 20404 -> afternoon 20405).
        self.assertNotIn((self.slot_4.id, self.slot_pm_1.id), blocks)
        # Must NOT bridge period gap (20405 -> 20407).
        self.assertNotIn((self.slot_pm_1.id, self.slot_pm_gap.id), blocks)

        # No 6 consecutive periods in any session -> unscheduled with Vietnamese reason.
        sec = self.make_section('AG-NO6', max_capacity=30, lecturer_id=self.lecturer.id)
        wiz_6 = self.make_wizard(
            section_ids=[Command.set([sec.id])],
            room_ids=[Command.set([self.room_45.id])],
            slots_per_session=6,
        )
        wiz_6.action_preview()
        self.assertEqual(wiz_6.state, 'preview')
        self.assertEqual(wiz_6.scheduled_count, 0)
        self.assertEqual(wiz_6.unscheduled_count, 1)
        self.assertEqual(wiz_6.line_ids.status, 'unscheduled')
        self.assertIn('6 tiết liên tiếp', wiz_6.line_ids.reason)

    def test_11b_wizard_preview_mcf_best_fit_balancing_and_no_db_write(self):
        """TC-SCH-11(b): preview leaves DB untouched, applies Best-Fit, MCF, zero conflicts and day balancing."""
        sec_20 = self.make_section('AG-20', max_capacity=20, lecturer_id=self.lecturer.id)
        sec_40 = self.make_section('AG-40', max_capacity=40, lecturer_id=self.lecturer.id)
        sec_70 = self.make_section('AG-70', max_capacity=70, lecturer_id=self.lecturer.id)
        sec_no_lec = self.make_section('AG-NL', max_capacity=15, lecturer_id=False)
        sections = sec_20 | sec_40 | sec_70 | sec_no_lec
        schedule_count_before = self.schedules.search_count([('semester_id', '=', self.semester.id)])

        wizard = self.make_wizard(
            section_ids=[Command.set(sections.ids)],
            room_ids=[Command.set([self.room_120.id, self.room_80.id, self.room_45.id, self.room_25.id])],
            sessions_per_week=1,
            slots_per_session=2,
            weekday_scope='mon_fri',
        )
        action = wizard.action_preview()
        self.assertEqual(action['res_model'], 'tbu.auto.schedule.wizard')
        self.assertEqual(action['res_id'], wizard.id)
        self.assertEqual(wizard.state, 'preview')
        self.assertTrue(wizard.summary_note)
        # Preview MUST NOT create real tbu.class.schedule records.
        self.assertEqual(
            self.schedules.search_count([('semester_id', '=', self.semester.id)]),
            schedule_count_before,
        )
        self.assertEqual(wizard.scheduled_count, 4)
        self.assertEqual(wizard.unscheduled_count, 0)

        by_section = {line.section_id.id: line for line in wizard.line_ids}
        # Best-Fit room selection (smallest room >= max_capacity).
        self.assertEqual(by_section[sec_20.id].room_id, self.room_25)
        self.assertEqual(by_section[sec_40.id].room_id, self.room_45)
        self.assertEqual(by_section[sec_70.id].room_id, self.room_80)
        self.assertEqual(by_section[sec_no_lec.id].room_id, self.room_25)

        # Weekday balancing: 3 sections sharing the same lecturer spread across 3 distinct days.
        lecturer_days = [by_section[sec.id].day_of_week for sec in (sec_20, sec_40, sec_70)]
        self.assertEqual(len(set(lecturer_days)), 3)

        # Zero room/lecturer time overlaps among proposed lines.
        lines = list(wizard.line_ids)
        for idx, line_a in enumerate(lines):
            for line_b in lines[idx + 1:]:
                if line_a.day_of_week != line_b.day_of_week:
                    continue
                time_overlap = (
                    line_a.start_slot_id.start_minute < line_b.end_slot_id.end_minute
                    and line_b.start_slot_id.start_minute < line_a.end_slot_id.end_minute
                )
                if time_overlap:
                    self.assertNotEqual(line_a.room_id, line_b.room_id)
                    if line_a.section_id.lecturer_id and line_b.section_id.lecturer_id:
                        self.assertNotEqual(line_a.section_id.lecturer_id, line_b.section_id.lecturer_id)

        # MCF ordering: section with lecturer (even if smaller capacity) is placed before unassigned section.
        sec_small_lec = self.make_section('AG-MCF-L', max_capacity=15, lecturer_id=self.lecturer.id)
        sec_large_nolec = self.make_section('AG-MCF-N', max_capacity=40, lecturer_id=False)
        wiz_mcf = self.make_wizard(
            section_ids=[Command.set([sec_large_nolec.id, sec_small_lec.id])],
            room_ids=[Command.set([self.room_45.id])],
            sessions_per_week=1,
            slots_per_session=2,
            weekday_scope='mon_fri',
        )
        wiz_mcf.action_preview()
        mcf_by_sec = {line.section_id.id: line for line in wiz_mcf.line_ids}
        # First placed section gets Monday ('1'), second gets Tuesday ('2').
        self.assertEqual(mcf_by_sec[sec_small_lec.id].day_of_week, '1')
        self.assertEqual(mcf_by_sec[sec_large_nolec.id].day_of_week, '2')

        # Back to config clears lines and resets state.
        wizard.action_back_to_config()
        self.assertEqual(wizard.state, 'config')
        self.assertFalse(wizard.line_ids)
        self.assertFalse(wizard.summary_note)

    def test_11c_wizard_unscheduled_reasons_and_capacity_param(self):
        """TC-SCH-11(c): capacity enforcement, parameter toggle and slot/lecturer/room exhaustion."""
        sec_huge = self.make_section('AG-HUGE', max_capacity=200, lecturer_id=self.lecturer.id)
        wiz_cap = self.make_wizard(
            section_ids=[Command.set([sec_huge.id])],
            room_ids=[Command.set([self.room_25.id, self.room_45.id])],
        )
        wiz_cap.action_preview()
        self.assertEqual(wiz_cap.scheduled_count, 0)
        self.assertEqual(wiz_cap.unscheduled_count, 1)
        self.assertEqual(wiz_cap.line_ids.status, 'unscheduled')
        self.assertIn('sức chứa', wiz_cap.line_ids.reason)

        # Disable capacity enforcement via tbu.system.parameter -> smallest room selected.
        param = self.env['tbu.system.parameter'].create({
            'code': 'tbu.scheduling.enforce_room_capacity', 'name': 'Kiểm tra sức chứa phòng',
            'value_type': 'bool', 'value_raw': 'false',
        })
        param.action_activate()
        wiz_cap.action_preview()
        self.assertEqual(wiz_cap.scheduled_count, 1)
        self.assertEqual(wiz_cap.unscheduled_count, 0)
        self.assertEqual(wiz_cap.line_ids.room_id, self.room_25)

        # Restrict active slots to exactly 1 block of 2 consecutive periods per day (mon_fri = 5 blocks total).
        other_slots = self.env['tbu.time.slot'].search([
            ('active', '=', True),
            ('id', 'not in', [self.slot.id, self.later_slot.id]),
        ])
        other_slots.write({'active': False})

        # Lecturer exhaustion: 6 sections, 1 lecturer, 5 available weekday blocks.
        lec_sections = self.sections.browse([
            self.make_section(f'AG-LE-{i}', max_capacity=20, lecturer_id=self.lecturer.id).id
            for i in range(1, 7)
        ])
        wiz_lec_full = self.make_wizard(
            section_ids=[Command.set(lec_sections.ids)],
            room_ids=[Command.set([self.room_25.id, self.room_45.id])],
            sessions_per_week=1,
            slots_per_session=2,
            weekday_scope='mon_fri',
        )
        wiz_lec_full.action_preview()
        self.assertEqual(wiz_lec_full.scheduled_count, 5)
        self.assertEqual(wiz_lec_full.unscheduled_count, 1)
        unsched_lec = wiz_lec_full.line_ids.filtered(lambda l: l.status == 'unscheduled')
        self.assertTrue(unsched_lec.reason)
        self.assertIn('Giảng viên', unsched_lec.reason)

        # Room exhaustion: 6 unassigned sections, 1 room, 5 available weekday blocks.
        room_sections = self.sections.browse([
            self.make_section(f'AG-RE-{i}', max_capacity=20, lecturer_id=False).id
            for i in range(1, 7)
        ])
        wiz_room_full = self.make_wizard(
            section_ids=[Command.set(room_sections.ids)],
            room_ids=[Command.set([self.room_25.id])],
            sessions_per_week=1,
            slots_per_session=2,
            weekday_scope='mon_fri',
        )
        wiz_room_full.action_preview()
        self.assertEqual(wiz_room_full.scheduled_count, 5)
        self.assertEqual(wiz_room_full.unscheduled_count, 1)
        unsched_room = wiz_room_full.line_ids.filtered(lambda l: l.status == 'unscheduled')
        self.assertTrue(unsched_room.reason)
        self.assertIn('phòng', unsched_room.reason)

    def test_11d_wizard_apply_and_replace_draft_preserves_open_locked(self):
        """TC-SCH-11(d): action_apply creates ORM schedules and replace_draft preserves open/locked."""
        draft_sec = self.make_section('AG-DRAFT', max_capacity=30, lecturer_id=self.lecturer.id)
        open_sec = self.make_section('AG-OPEN', max_capacity=30, lecturer_id=self.other_lecturer.id)
        locked_sec = self.make_section('AG-LOCKED', max_capacity=30, lecturer_id=False)

        old_draft_sched = self.make_schedule(
            draft_sec, room_id=self.room_80.id, day_of_week='1',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
        )
        open_sched = self.make_schedule(
            open_sec, room_id=self.room_80.id, day_of_week='2',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
        )
        locked_sched = self.make_schedule(
            locked_sec, room_id=self.room_80.id, day_of_week='3',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
        )
        open_sec.action_open()
        locked_sec.action_open()
        locked_sec.action_lock()

        wiz = self.make_wizard(
            section_ids=[Command.set([draft_sec.id, open_sec.id])],
            room_ids=[Command.set([self.room_80.id, self.room_120.id])],
            sessions_per_week=1,
            slots_per_session=2,
            weekday_scope='mon_fri',
            only_unscheduled=False,
            replace_draft_schedules=True,
        )
        wiz.action_preview()
        self.assertEqual(wiz.state, 'preview')
        self.assertEqual(wiz.scheduled_count, 2)
        # During preview, old draft, open and locked schedules are all untouched.
        self.assertTrue(old_draft_sched.exists())
        self.assertTrue(open_sched.exists())
        self.assertTrue(locked_sched.exists())

        result = wiz.action_apply()
        self.assertEqual(wiz.state, 'done')
        self.assertEqual(result['type'], 'ir.actions.client')
        self.assertEqual(result['tag'], 'display_notification')
        next_action = result['params']['next']
        self.assertEqual(next_action['type'], 'ir.actions.client')
        self.assertEqual(next_action['tag'], 'tbu_scheduling.timetable_grid')
        self.assertEqual(next_action['params']['semester_id'], self.semester.id)

        # Old draft schedule replaced; open and locked schedules 100% preserved.
        self.assertFalse(old_draft_sched.exists())
        self.assertTrue(open_sched.exists())
        self.assertTrue(locked_sched.exists())
        new_draft_scheds = self.schedules.search([('section_id', '=', draft_sec.id)])
        self.assertEqual(len(new_draft_scheds), 1)
        self.assertEqual(new_draft_scheds.create_uid, self.office)
        # Open section keeps its original schedule plus the newly created one.
        open_scheds = self.schedules.search([('section_id', '=', open_sec.id)])
        self.assertEqual(len(open_scheds), 2)
        self.assertIn(open_sched, open_scheds)
        # Locked section untouched.
        self.assertEqual(self.schedules.search([('section_id', '=', locked_sec.id)]), locked_sched)

        # Empty section_ids with replace_draft_schedules=True also protects locked & open schedules.
        wiz_all = self.make_wizard(
            room_ids=[Command.set([self.room_80.id, self.room_120.id])],
            sessions_per_week=1,
            slots_per_session=2,
            weekday_scope='mon_fri',
            only_unscheduled=True,
            replace_draft_schedules=True,
        )
        wiz_all.action_preview()
        wiz_all.action_apply()
        self.assertTrue(open_sched.exists())
        self.assertTrue(locked_sched.exists())

    def test_11e_wizard_security_and_owner_only_access(self):
        """TC-SCH-11(e): 4 owner-only ir.access rules and strict isolation across 8 roles + 2 office users."""
        csv_path = Path(__file__).resolve().parents[1] / 'security' / 'ir.access.csv'
        with csv_path.open(encoding='utf-8', newline='') as handle:
            rows = {row['id']: row for row in csv.DictReader(handle)}

        expected_rules = {
            'access_tbu_auto_schedule_wizard_academic_office': (
                'tbu.auto.schedule.wizard', 'tbu_base.group_tbu_academic_office', 'crud', '',
            ),
            'access_tbu_auto_schedule_wizard_owner_restriction': (
                'tbu.auto.schedule.wizard', '', 'crud', "[('create_uid', '=', user.id)]",
            ),
            'access_tbu_auto_schedule_wizard_line_academic_office': (
                'tbu.auto.schedule.wizard.line', 'tbu_base.group_tbu_academic_office', 'crud', '',
            ),
            'access_tbu_auto_schedule_wizard_line_owner_restriction': (
                'tbu.auto.schedule.wizard.line', '', 'crud', "[('create_uid', '=', user.id)]",
            ),
        }
        for xml_id, (model_name, group_xmlid, op, domain) in expected_rules.items():
            self.assertIn(xml_id, rows)
            row = rows[xml_id]
            self.assertEqual(row['model_id'], model_name)
            self.assertEqual(row['group_id/id'], group_xmlid)
            self.assertEqual(row['operation'], op)
            self.assertEqual(row['domain'], domain)
            record = self.env.ref(f'tbu_scheduling.{xml_id}')
            self.assertEqual(record.model_id.model, model_name)
            self.assertEqual(record.operation, op)
            self.assertEqual(record.domain or '', domain)
            if group_xmlid:
                self.assertEqual(record.group_id, self.env.ref(group_xmlid))
            else:
                self.assertFalse(record.group_id)

        # Two distinct academic office users: owner-only isolation.
        sec = self.make_section('AG-SEC-WIZ', max_capacity=30, lecturer_id=self.lecturer.id)
        wiz = self.make_wizard(
            section_ids=[Command.set([sec.id])],
            room_ids=[Command.set([self.room_45.id])],
        )
        wiz.action_preview()
        line = wiz.line_ids[:1]
        self.assertTrue(line)

        self.assertFalse(
            self.env['tbu.auto.schedule.wizard'].with_user(self.office_other).search([('id', '=', wiz.id)]),
        )
        self.assertFalse(
            self.env['tbu.auto.schedule.wizard.line'].with_user(self.office_other).search([('id', '=', line.id)]),
        )
        for operation in (
            lambda: wiz.with_user(self.office_other).read(['state']),
            lambda: wiz.with_user(self.office_other).write({'sessions_per_week': 2}),
            lambda: wiz.with_user(self.office_other).action_preview(),
            lambda: wiz.with_user(self.office_other).action_apply(),
            lambda: wiz.with_user(self.office_other).unlink(),
            lambda: line.with_user(self.office_other).read(['status']),
            lambda: line.with_user(self.office_other).unlink(),
        ):
            with self.assertRaises(AccessError):
                operation()

        # Second office user CAN still create and preview their own wizard.
        other_wiz = self.env['tbu.auto.schedule.wizard'].with_user(self.office_other).create({
            'semester_id': self.semester.id,
            'section_ids': [Command.set([sec.id])],
            'room_ids': [Command.set([self.room_45.id])],
            'slots_per_session': 2,
        })
        other_wiz.action_preview()
        self.assertEqual(other_wiz.state, 'preview')
        self.assertFalse(self.wizards.search([('id', '=', other_wiz.id)]))

        # All 7 non-office roles are denied on both wizard and line.
        non_office_users = (
            self.admin, self.leader, self.accountant, self.teacher, self.student, self.internal, self.portal,
        )
        for user in non_office_users:
            with self.subTest(user=user.login):
                for operation in (
                    lambda u=user: self.env['tbu.auto.schedule.wizard'].with_user(u).create({
                        'semester_id': self.semester.id,
                    }),
                    lambda u=user: wiz.with_user(u).read(['state']),
                    lambda u=user: wiz.with_user(u).action_preview(),
                    lambda u=user: wiz.with_user(u).action_apply(),
                    lambda u=user: line.with_user(u).read(['status']),
                ):
                    with self.assertRaises(AccessError):
                        operation()

    def test_12a_grid_data_structure_modes_and_filters(self):
        """TC-SCH-12(a): 14 keys across 3 view modes, week_date, room/lecturer/faculty filters."""
        sec_fac_early = self.make_section('GR-F1', course_id=self.course.id, lecturer_id=self.lecturer.id)
        sec_fac_late = self.make_section('GR-F2', course_id=self.course.id, lecturer_id=self.other_lecturer.id)
        sec_other = self.make_section('GR-O1', course_id=self.other_course.id, lecturer_id=self.other_lecturer.id)
        sec_cancelled = self.make_section('GR-CX', course_id=self.course.id, lecturer_id=self.lecturer.id)
        sec_other_sem = self.make_section(
            'GR-SEM2', semester_id=self.other_semester.id, course_id=self.course.id, lecturer_id=self.lecturer.id,
        )

        sched_early = self.make_schedule(
            sec_fac_early, room_id=self.room_45.id, day_of_week='1',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
            start_date='2040-01-15', end_date='2040-02-28',
        )
        sched_late = self.make_schedule(
            sec_fac_late, room_id=self.room_80.id, day_of_week='3',
            start_slot_id=self.slot_3.id, end_slot_id=self.slot_4.id,
            start_date='2040-03-01', end_date='2040-05-15',
        )
        sched_other = self.make_schedule(
            sec_other, room_id=self.room_45.id, day_of_week='2',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
            start_date='2040-01-15', end_date='2040-05-15',
        )
        sched_cancelled = self.make_schedule(
            sec_cancelled, room_id=self.room_120.id, day_of_week='4',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
            start_date='2040-01-15', end_date='2040-05-15',
        )
        sec_cancelled.action_cancel()
        sched_other_sem = self.make_schedule(
            sec_other_sem, room_id=self.room_45.id, day_of_week='1',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
            start_date='2040-07-15', end_date='2040-11-15',
        )

        # Verify all 3 view modes return all 14 required keys and correct grouping.
        for mode in ('week', 'room', 'lecturer'):
            with self.subTest(view_mode=mode):
                data = self.schedules.get_timetable_grid_data(
                    semester_id=self.semester.id, view_mode=mode,
                )
                self.assertEqual(set(data.keys()), EXPECTED_GRID_KEYS)
                self.assertEqual(data['view_mode'], mode)
                self.assertEqual(data['selected_semester_id'], self.semester.id)
                self.assertTrue(data['can_auto_schedule'])
                entry_ids = {e['id'] for e in data['entries']}
                self.assertEqual(entry_ids, {sched_early.id, sched_late.id, sched_other.id})
                self.assertNotIn(sched_cancelled.id, entry_ids)
                self.assertNotIn(sched_other_sem.id, entry_ids)
                if mode == 'week':
                    self.assertEqual(data['groups'], [])
                elif mode == 'room':
                    group_map = {g['id']: {e['id'] for e in g['entries']} for g in data['groups']}
                    self.assertEqual(group_map[self.room_45.id], {sched_early.id, sched_other.id})
                    self.assertEqual(group_map[self.room_80.id], {sched_late.id})
                elif mode == 'lecturer':
                    group_map = {g['id']: {e['id'] for e in g['entries']} for g in data['groups']}
                    self.assertEqual(group_map[self.lecturer.id], {sched_early.id})
                    self.assertEqual(group_map[self.other_lecturer.id], {sched_late.id, sched_other.id})

        # Invalid view_mode safely falls back to 'week'.
        fallback = self.schedules.get_timetable_grid_data(semester_id=self.semester.id, view_mode='unknown')
        self.assertEqual(fallback['view_mode'], 'week')

        # week_date filtering (inside early range, inside late range, outside all ranges).
        early_anchor = date(2040, 2, 1)
        expected_early_start = (early_anchor - timedelta(days=early_anchor.weekday())).isoformat()
        expected_early_end = (early_anchor - timedelta(days=early_anchor.weekday()) + timedelta(days=6)).isoformat()
        data_early = self.schedules.get_timetable_grid_data(
            semester_id=self.semester.id, week_date='2040-02-01',
        )
        self.assertEqual(data_early['week_start'], expected_early_start)
        self.assertEqual(data_early['week_end'], expected_early_end)
        self.assertEqual({e['id'] for e in data_early['entries']}, {sched_early.id, sched_other.id})

        data_late = self.schedules.get_timetable_grid_data(
            semester_id=self.semester.id, week_date='2040-04-10',
        )
        self.assertEqual({e['id'] for e in data_late['entries']}, {sched_late.id, sched_other.id})

        data_empty = self.schedules.get_timetable_grid_data(
            semester_id=self.semester.id, week_date='2040-06-20',
        )
        self.assertEqual(data_empty['entries'], [])

        # Filter by room_id, lecturer_id, faculty_id.
        data_room = self.schedules.get_timetable_grid_data(
            semester_id=self.semester.id, room_id=self.room_80.id,
        )
        self.assertEqual({e['id'] for e in data_room['entries']}, {sched_late.id})

        data_lec = self.schedules.get_timetable_grid_data(
            semester_id=self.semester.id, lecturer_id=self.lecturer.id,
        )
        self.assertEqual({e['id'] for e in data_lec['entries']}, {sched_early.id})

        data_fac = self.schedules.get_timetable_grid_data(
            semester_id=self.semester.id, faculty_id=self.other_faculty.id,
        )
        self.assertEqual({e['id'] for e in data_fac['entries']}, {sched_other.id})

    def test_12c_grid_week_respects_occurrence_dates(self):
        """TC-SCH-12(c): include only weekdays within each schedule's effective dates."""
        week_start = date(2040, 2, 6)
        friday = week_start + timedelta(days=4)
        previous_sunday = week_start - timedelta(days=1)
        next_monday = week_start + timedelta(days=7)

        starts_friday = self.make_schedule(
            self.make_section('GR-START-FRI'), day_of_week='1',
            start_date=friday, end_date=next_monday,
        )
        ends_friday = self.make_schedule(
            self.make_section('GR-END-FRI'), day_of_week='7',
            start_date=previous_sunday, end_date=friday,
        )

        for week_date, expected_ids in (
            (previous_sunday, {ends_friday.id}),
            (week_start, set()),
            (next_monday, {starts_friday.id}),
        ):
            with self.subTest(week_date=week_date):
                data = self.schedules.get_timetable_grid_data(
                    semester_id=self.semester.id, week_date=week_date,
                )
                self.assertEqual({entry['id'] for entry in data['entries']}, expected_ids)

    def test_12b_grid_data_8_profiles_and_safe_labels(self):
        """TC-SCH-12(b): full 8-profile RBAC and Safe-Label fallback for faculty_leader."""
        # Section in leader's faculty taught by a lecturer from OTHER faculty.
        sec_fac = self.make_section('GR8-F', course_id=self.course.id, lecturer_id=self.other_lecturer.id)
        sec_other = self.make_section('GR8-O', course_id=self.other_course.id, lecturer_id=self.other_lecturer.id)
        sched_fac = self.make_schedule(
            sec_fac, room_id=self.room_45.id, day_of_week='1',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
            start_date='2040-01-15', end_date='2040-05-15',
        )
        sched_other = self.make_schedule(
            sec_other, room_id=self.room_80.id, day_of_week='2',
            start_slot_id=self.slot.id, end_slot_id=self.later_slot.id,
            start_date='2040-01-15', end_date='2040-05-15',
        )
        sec_fac.action_open()
        sec_other.action_open()

        # Archive the room & start slot after creation so leader cannot read them directly either.
        self.room_45.write({'active': False})
        self.slot.write({'active': False})

        # Confirm leader truly lacks direct access to other_lecturer, archived room/slot, and schedule M2O fields.
        with self.assertRaises(AccessError):
            self.other_lecturer.with_user(self.leader).read(['name'])
        with self.assertRaises(AccessError):
            self.room_45.with_user(self.leader).read(['name'])
        with self.assertRaises(AccessError):
            self.slot.with_user(self.leader).read(['name'])
        with self.assertRaises(AccessError):
            sched_fac.with_user(self.leader).read(['room_id'])

        # 1. office: full scope + can_auto_schedule=True.
        office_data = self.env['tbu.class.schedule'].with_user(self.office).get_timetable_grid_data(
            semester_id=self.semester.id, view_mode='room',
        )
        self.assertTrue(office_data['can_auto_schedule'])
        self.assertEqual({e['id'] for e in office_data['entries']}, {sched_fac.id, sched_other.id})
        self.assertTrue(all(e['room_id'] for e in office_data['entries']))

        # 2. admin / sys_admin: full scope + can_auto_schedule=False.
        admin_data = self.env['tbu.class.schedule'].with_user(self.admin).get_timetable_grid_data(
            semester_id=self.semester.id, view_mode='lecturer',
        )
        self.assertFalse(admin_data['can_auto_schedule'])
        self.assertEqual({e['id'] for e in admin_data['entries']}, {sched_fac.id, sched_other.id})

        # 3. leader: faculty-scoped, can_auto_schedule=False, NO AccessError via Safe Labels.
        leader_data = self.env['tbu.class.schedule'].with_user(self.leader).get_timetable_grid_data(
            semester_id=self.semester.id, view_mode='room',
        )
        self.assertEqual(set(leader_data.keys()), EXPECTED_GRID_KEYS)
        self.assertFalse(leader_data['can_auto_schedule'])
        self.assertEqual({e['id'] for e in leader_data['entries']}, {sched_fac.id})
        entry = leader_data['entries'][0]
        self.assertFalse(entry['room_id'])
        self.assertFalse(entry['lecturer_id'])
        self.assertFalse(entry['start_slot_id'])
        self.assertEqual(entry['room_code'], self.room_45.code)
        self.assertEqual(entry['room_key'], f'room:{self.room_45.code}')
        self.assertEqual(entry['lecturer_name'], self.other_lecturer.name)
        self.assertEqual(entry['lecturer_key'], f'lecturer:{self.other_lecturer.name}')
        # Filter options inferred cleanly from Safe Labels.
        self.assertEqual([r['key'] for r in leader_data['rooms']], [f'room:{self.room_45.code}'])
        self.assertEqual([l['key'] for l in leader_data['lecturers']], [f'lecturer:{self.other_lecturer.name}'])
        self.assertTrue(leader_data['slots'])
        # Safe-Label filters work without AccessError.
        leader_filtered = self.env['tbu.class.schedule'].with_user(self.leader).get_timetable_grid_data(
            semester_id=self.semester.id,
            room_id=f'room:{self.room_45.code}',
            lecturer_id=f'lecturer:{self.other_lecturer.name}',
        )
        self.assertEqual({e['id'] for e in leader_filtered['entries']}, {sched_fac.id})
        # Draft semester is not visible to leader.
        self.assertNotIn(self.other_semester.id, [s['id'] for s in leader_data['semesters']])

        # 4-8. accountant, internal, portal, lecturer, student: AccessError.
        for user in (self.accountant, self.internal, self.portal, self.teacher, self.student):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.env['tbu.class.schedule'].with_user(user).get_timetable_grid_data(
                    semester_id=self.semester.id,
                )
