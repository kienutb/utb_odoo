from datetime import timedelta
from pathlib import Path

from lxml import etree
from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import EnrollmentCase


@tagged('post_install', '-at_install')
class TestEnrollment(EnrollmentCase):

    @mute_logger('odoo.sql_db')
    def test_01_crud_db_constraints_and_field_protection(self):
        """TC-ENR-01: CRUD, seed parameters, DB constraints & protected fields."""
        # Seed parameters exist and drive default_get()
        param_min = self.env['tbu.system.parameter'].search([
            ('code', '=', 'tbu.enrollment.default_min_credits'), ('state', '=', 'active'),
        ], limit=1)
        param_max = self.env['tbu.system.parameter'].search([
            ('code', '=', 'tbu.enrollment.default_max_credits'), ('state', '=', 'active'),
        ], limit=1)
        param_override = self.env['tbu.system.parameter'].search([
            ('code', '=', 'tbu.enrollment.allow_overload_override'), ('state', '=', 'active'),
        ], limit=1)
        self.assertTrue(param_min and param_max and param_override)
        defaults = self.periods.default_get(['min_credits', 'max_credits'])
        self.assertEqual(defaults['min_credits'], float(param_min.value_raw))
        self.assertEqual(defaults['max_credits'], float(param_max.value_raw))

        # Period CRUD + LOWER(code) unique index
        period = self.make_period('DKTC-01', open_period=False)
        self.assertEqual(period.state, 'draft')
        self.assertEqual(period.display_name, '[DKTC-01] Đợt đăng ký DKTC-01')
        self.assertEqual(period.semester_code, self.semester.code)
        self.assertEqual(period.cohort_names, 'Tất cả khóa')

        with self.assertRaises(IntegrityError):
            self.make_period('dktc-01', open_period=False)

        # ORM ValidationError on code regex & DB CheckViolation (IntegrityError) on period bounds
        now = fields.Datetime.now()
        with self.assertRaises(ValidationError):
            self.make_period('BAD CODE', open_period=False)

        for bad_vals in [
            {'end_datetime': now - timedelta(days=2)},
            {'allow_drop_until': now - timedelta(days=3)},
            {'min_credits': -1.0},
            {'max_credits': 0.0},
            {'min_credits': 15.0, 'max_credits': 10.0},
        ]:
            with self.subTest(bad_vals=bad_vals), self.assertRaises(IntegrityError):
                self.make_period('DKTC-BAD', open_period=False, **bad_vals)

        # DB CHECK constraints on tbu_enrollment_period
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                'UPDATE tbu_enrollment_period SET end_datetime = start_datetime WHERE id = %s',
                [period.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                'UPDATE tbu_enrollment_period SET allow_drop_until = start_datetime - INTERVAL \'1 hour\' WHERE id = %s',
                [period.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                'UPDATE tbu_enrollment_period SET min_credits = 12, max_credits = 6 WHERE id = %s',
                [period.id],
            )

        # Protected fields on student, section, period and enrollment
        section = self.make_section('ENR01-SEC1')
        with self.assertRaises(AccessError):
            self.student_a.with_user(self.office).enrollment_lock_version = 9
        with self.assertRaises(AccessError):
            section.with_user(self.office).enrollment_lock_version = 9
        for fname, val in [
            ('semester_code', 'FAKE'),
            ('cohort_names', 'FAKE'),
        ]:
            with self.subTest(period_field=fname), self.assertRaises(AccessError):
                period.with_user(self.office).write({fname: val})
        with self.assertRaises(UserError):
            period.with_user(self.office).write({'opened_by_id': self.office.id})
        self.assertFalse(period.with_user(self.office)._has_field_access(period._fields['opened_by_id'], 'write'))

        period.action_open()
        enr = self.enrollments.register_enrollment(
            self.student_a, section, period=period, idempotency_key='KEY-01',
        )
        for fname, val in [
            ('student_code', 'FAKE'),
            ('section_code', 'FAKE'),
            ('course_code', 'FAKE'),
            ('schedule_summary', 'FAKE'),
            ('credits_snapshot', 9.0),
            ('state', 'dropped'),
            ('enrollment_type', 'override'),
            ('idempotency_key', 'OTHER-KEY'),
            ('semester_id', self.draft_semester.id),
            ('course_id', self.course_normal_2.id),
            ('faculty_id', self.faculty_b.id),
            ('enrolled_by_id', self.admin.id),
        ]:
            with self.subTest(enr_field=fname):
                with self.assertRaises(UserError):
                    enr.with_user(self.office).write({fname: val})
                with self.assertRaises(AccessError):
                    enr.with_user(self.office).check_field_access(enr._fields[fname], 'write')

        # DB Partial Unique Indexes & CHECK constraint on tbu_enrollment
        section_2 = self.make_section('ENR01-SEC2', course_id=self.course_normal.id)
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_enrollment
                    (student_id, section_id, period_id, semester_id, course_id, faculty_id,
                     credits_snapshot, state, enrollment_type, enrolled_at)
                VALUES (%s, %s, %s, %s, %s, %s, 3.0, 'enrolled', 'normal', NOW())
                """,
                [self.student_a.id, section.id, period.id, self.semester.id,
                 self.course_normal.id, self.faculty_a.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_enrollment
                    (student_id, section_id, period_id, semester_id, course_id, faculty_id,
                     credits_snapshot, state, enrollment_type, enrolled_at)
                VALUES (%s, %s, %s, %s, %s, %s, 3.0, 'enrolled', 'normal', NOW())
                """,
                [self.student_a.id, section_2.id, period.id, self.semester.id,
                 self.course_normal.id, self.faculty_a.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_enrollment
                    (student_id, section_id, period_id, semester_id, course_id, faculty_id,
                     credits_snapshot, state, enrollment_type, idempotency_key, enrolled_at)
                VALUES (%s, %s, %s, %s, %s, %s, 3.0, 'dropped', 'normal', 'KEY-01', NOW())
                """,
                [self.student_a.id, section_2.id, period.id, self.semester.id,
                 self.course_normal_2.id, self.faculty_a.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_enrollment
                    (student_id, section_id, period_id, semester_id, course_id, faculty_id,
                     credits_snapshot, state, enrollment_type, enrolled_at)
                VALUES (%s, %s, %s, %s, %s, %s, 0.0, 'dropped', 'normal', NOW())
                """,
                [self.student_a.id, section_2.id, period.id, self.semester.id,
                 self.course_normal_2.id, self.faculty_a.id],
            )

    def test_02_state_machine_and_immutability(self):
        """TC-ENR-02: period & enrollment lifecycle, audit, write/unlink immutability."""
        # Period cannot start non-draft or with audit fields
        with self.assertRaises(UserError):
            self.periods.create({
                'code': 'DKTC-02-BAD',
                'name': 'Bad state',
                'semester_id': self.semester.id,
                'start_datetime': fields.Datetime.now(),
                'end_datetime': fields.Datetime.now() + timedelta(days=1),
                'state': 'open',
            })

        # Cannot open on draft semester or inactive period
        p_draft_sem = self.make_period('DKTC-02-DSEM', open_period=False, semester_id=self.draft_semester.id)
        with self.assertRaises(ValidationError):
            p_draft_sem.action_open()

        p_inactive = self.make_period('DKTC-02-INACT', open_period=False, active=False)
        with self.assertRaises(UserError):
            p_inactive.action_open()
        self.assertTrue(p_inactive.unlink())

        # Full lifecycle: draft -> open -> closed / cancelled
        p1 = self.make_period('DKTC-02-P1', open_period=False)
        with self.assertRaises(UserError):
            p1.write({'state': 'open'})
        p1.action_open()
        self.assertEqual(p1.state, 'open')
        self.assertEqual(p1.opened_by_id, self.office)
        self.assertTrue(p1.opened_at)

        section = self.make_section('ENR02-SEC1')
        enr = self.enrollments.register_enrollment(self.student_a, section, period=p1)
        self.assertEqual(enr.enrolled_by_id, self.office)

        # Cannot cancel/unlink/modify protected fields of open period with enrollments
        with self.assertRaises(UserError):
            p1.action_cancel()
        with self.assertRaises(UserError):
            p1.write({'code': 'DKTC-02-NEW'})
        with self.assertRaises(UserError):
            p1.write({'active': False})
        with self.assertRaises(UserError):
            p1.unlink()

        p1.action_close()
        self.assertEqual(p1.state, 'closed')
        self.assertEqual(p1.closed_by_id, self.office)
        self.assertTrue(p1.closed_at)
        for op in (
            lambda: p1.write({'name': 'Changed'}),
            lambda: p1.action_open(),
            lambda: p1.action_cancel(),
            p1.unlink,
        ):
            with self.assertRaises(UserError):
                op()

        p2 = self.make_period('DKTC-02-P2', open_period=True)
        p2.action_cancel()
        self.assertEqual(p2.state, 'cancelled')
        self.assertEqual(p2.cancelled_by_id, self.office)
        self.assertTrue(p2.cancelled_at)
        with self.assertRaises(UserError):
            p2.write({'name': 'After cancel'})

        # Enrollment write() / unlink() immutability across states
        with self.assertRaises(UserError):
            enr.write({'drop_reason': 'Bypass'})
        with self.assertRaises(UserError):
            enr.unlink()

        # Cancel requires reason, updates state and decrements enrolled_count
        with self.assertRaises(ValidationError):
            enr.action_cancel(reason='   ')
        enr.action_cancel(reason='Hủy theo quyết định học vụ')
        self.assertEqual(enr.state, 'cancelled')
        self.assertEqual(enr.cancelled_by_id, self.office)
        self.assertEqual(enr.cancel_reason, 'Hủy theo quyết định học vụ')
        self.assertEqual(section.enrolled_count, 0)
        with self.assertRaises(UserError):
            enr.unlink()
        with self.assertRaises(UserError):
            enr.action_cancel(reason='Twice')

        # Enrollment create() cannot bypass with invalid state
        with self.assertRaises(UserError):
            self.enrollments.create({
                'student_id': self.student_a.id,
                'section_id': section.id,
                'period_id': p1.id,
                'state': 'dropped',
            })

    def test_03_period_student_section_and_credits_snapshot(self):
        """TC-ENR-03: period window/cohort, student status, section state/capacity, credits_snapshot immutability."""
        now = fields.Datetime.now()
        p_draft = self.make_period('DKTC-03-DRAFT', open_period=False)
        p_future = self.make_period(
            'DKTC-03-FUT',
            start_datetime=now + timedelta(days=1),
            end_datetime=now + timedelta(days=5),
        )
        p_past = self.make_period(
            'DKTC-03-PAST',
            start_datetime=now - timedelta(days=5),
            end_datetime=now - timedelta(days=1),
        )
        p_k21 = self.make_period('DKTC-03-K21', cohort_ids=[(6, 0, self.cohort_k21.ids)])
        p_open = self.make_period(
            'DKTC-03-OPEN',
            cohort_ids=[(6, 0, self.cohort_k20.ids)],
            end_datetime=now + timedelta(days=2),
            allow_drop_until=now + timedelta(days=5),
        )

        sec_open = self.make_section('ENR03-S1', max_capacity=1)
        sec_draft = self.make_section('ENR03-SDRAFT', open_section=False)
        sec_locked = self.make_section('ENR03-SLOCK')
        sec_locked.action_lock()
        sec_other_sem = self.make_section('ENR03-SOSEM', open_section=False, semester_id=self.draft_semester.id)

        # Period state/window/cohort rejections
        for bad_period in (p_draft, p_future, p_past, p_k21):
            with self.subTest(period=bad_period.code), self.assertRaises(ValidationError):
                self.enrollments.register_enrollment(self.student_a, sec_open, period=bad_period)

        # Section state/semester rejections
        for bad_sec in (sec_draft, sec_locked, sec_other_sem):
            with self.subTest(section=bad_sec.code), self.assertRaises(ValidationError):
                self.enrollments.register_enrollment(self.student_a, bad_sec, period=p_open)

        # Student non-studying statuses rejected
        reserved_sv = self.make_extra_student('ENR03-RES')
        reserved_sv.action_reserve()
        suspended_sv = self.make_extra_student('ENR03-SUS')
        suspended_sv.action_suspend()
        grad_sv = self.make_extra_student('ENR03-GRAD')
        grad_sv.action_graduate()
        dropped_sv = self.make_extra_student('ENR03-DROP')
        dropped_sv.action_drop_out()
        archived_sv = self.make_extra_student('ENR03-ARCH')
        archived_sv.active = False

        for bad_sv in (reserved_sv, suspended_sv, grad_sv, dropped_sv, archived_sv):
            with self.subTest(student=bad_sv.student_code), self.assertRaises(ValidationError):
                self.enrollments.register_enrollment(bad_sv, sec_open, period=p_open)

        # Successful registration + capacity enforcement + credits_snapshot immutability
        enr = self.enrollments.register_enrollment(self.student_a, sec_open, period=p_open)
        self.assertEqual(enr.credits_snapshot, 3.0)
        self.assertEqual(sec_open.enrolled_count, 1)

        other_sv = self.make_extra_student('ENR03-SV2')
        with self.assertRaises(ValidationError):
            self.enrollments.register_enrollment(other_sv, sec_open, period=p_open)

        # Changing course credits later does NOT mutate existing credits_snapshot
        self.course_normal.write({'credits': 4.0})
        enr.invalidate_recordset(['credits_snapshot'])
        self.assertEqual(enr.credits_snapshot, 3.0)

        # Drop & re-register same section/course allowed; dropped record stays immutable
        enr.drop_enrollment(reason='Đổi ý')
        self.assertEqual(enr.state, 'dropped')
        self.assertEqual(enr.drop_reason, 'Đổi ý')
        self.assertEqual(sec_open.enrolled_count, 0)
        with self.assertRaises(UserError):
            enr.unlink()

        enr_re = self.enrollments.register_enrollment(self.student_a, sec_open, period=p_open)
        self.assertEqual(enr_re.state, 'enrolled')
        self.assertEqual(enr_re.credits_snapshot, 4.0)
        self.assertEqual(sec_open.enrolled_count, 1)

        # Drop allowed after end_datetime when allow_drop_until > now, blocked when past allow_drop_until
        p_open.write({
            'start_datetime': now - timedelta(days=5),
            'end_datetime': now - timedelta(days=1),
            'allow_drop_until': now + timedelta(days=2),
        })
        enr_re.drop_enrollment(reason='Trong hạn rút')
        self.assertEqual(enr_re.state, 'dropped')

        # Past drop deadline blocks drop
        p_open.write({
            'end_datetime': now + timedelta(days=1),
            'allow_drop_until': now + timedelta(days=1),
        })
        enr_late = self.enrollments.register_enrollment(self.student_a, sec_open, period=p_open)
        p_open.write({
            'start_datetime': now - timedelta(days=5),
            'end_datetime': now - timedelta(days=2),
            'allow_drop_until': now - timedelta(days=1),
        })
        with self.assertRaises(ValidationError):
            enr_late.drop_enrollment(reason='Quá hạn')

    def test_04_credit_limits_schedule_conflict_and_curriculum(self):
        """TC-ENR-04: min/max credits, schedule conflicts (incl. locked & adjacent), cross-curriculum."""
        period = self.make_period(
            'DKTC-04-P1',
            min_credits=3.0,
            max_credits=5.0,
            allow_cross_curriculum=False,
        )
        # Normal 1 (3 cr) at Mon slot_1 (07:00-07:50)
        sec_n1 = self.make_section(
            'ENR04-N1',
            course_id=self.course_normal.id,
            schedule_vals={'day_of_week': '1', 'start_slot_id': self.slot_1.id, 'end_slot_id': self.slot_1.id},
        )
        # Shared (2 cr, in curriculum) at Mon slot_1 (conflict) vs Mon slot_2 (adjacent 07:50-08:40)
        sec_shared_conflict = self.make_section(
            'ENR04-SH-C',
            course_id=self.course_shared.id,
            lecturer_id=self.lecturer_b.id,
            schedule_vals={
                'room_id': self.room_2.id,
                'day_of_week': '1',
                'start_slot_id': self.slot_1.id,
                'end_slot_id': self.slot_1.id,
            },
        )
        sec_shared_adj = self.make_section(
            'ENR04-SH-ADJ',
            course_id=self.course_shared.id,
            lecturer_id=self.lecturer_b.id,
            schedule_vals={
                'room_id': self.room_2.id,
                'day_of_week': '1',
                'start_slot_id': self.slot_2.id,
                'end_slot_id': self.slot_2.id,
            },
        )
        # Normal 2 (3 cr) at Tue slot_3 -> exceeds max_credits (3 + 3 = 6 > 5)
        sec_n2 = self.make_section(
            'ENR04-N2',
            course_id=self.course_normal_2.id,
            schedule_vals={'day_of_week': '2', 'start_slot_id': self.slot_3.id, 'end_slot_id': self.slot_3.id},
        )
        # Outside curriculum (3 cr) at Wed slot_3
        sec_out = self.make_section(
            'ENR04-OUT',
            course_id=self.course_outside.id,
            lecturer_id=self.lecturer_b.id,
            schedule_vals={'day_of_week': '3', 'start_slot_id': self.slot_3.id, 'end_slot_id': self.slot_3.id},
        )

        # Cross curriculum blocked when allow_cross_curriculum=False
        with self.assertRaisesRegex(ValidationError, 'Chương trình đào tạo'):
            self.enrollments.register_enrollment(self.student_a, sec_out, period=period)

        # Enroll sec_n1 (3 cr) and lock it -> conflict check must still protect locked section!
        enr_n1 = self.enrollments.register_enrollment(self.student_a, sec_n1, period=period)
        sec_n1.action_lock()

        with self.assertRaisesRegex(ValidationError, 'Trùng thời khóa biểu'):
            self.enrollments.register_enrollment(self.student_a, sec_shared_conflict, period=period)

        # Boundary-touching slot (07:00-07:50 vs 07:50-08:40) is allowed!
        enr_shared = self.enrollments.register_enrollment(self.student_a, sec_shared_adj, period=period)
        self.assertEqual(enr_shared.credits_snapshot, 2.0)

        # Exceeding max_credits (5.0) blocked
        with self.assertRaisesRegex(ValidationError, 'tối đa'):
            self.enrollments.register_enrollment(self.student_a, sec_n2, period=period)

        # Dropping sec_shared_adj brings total to 3.0 (>= min_credits=3.0) -> allowed
        enr_shared.drop_enrollment(reason='Giữ 3 tín chỉ')

        # Re-open sec_n1 for drop check: dropping sec_n1 brings total to 0.0 (< min_credits=3.0) -> blocked for student
        sec_n1_open = self.make_section(
            'ENR04-N1B',
            course_id=self.course_normal_2.id,
            schedule_vals={'day_of_week': '4', 'start_slot_id': self.slot_3.id, 'end_slot_id': self.slot_3.id},
        )
        # Drop enr_n1 failed because total would become 0 < 3.0 (also sec_n1 is locked, test with open section on new student)
        sv2 = self.make_extra_student('ENR04-SV2')
        enr_sv2 = self.enrollments.register_enrollment(sv2, sec_n1_open, period=period)
        with self.assertRaisesRegex(ValidationError, 'tối thiểu'):
            enr_sv2.drop_enrollment(reason='Thử tụt dưới min')
        # Office can ignore_min_credits=True
        enr_sv2.drop_enrollment(reason='Phòng ĐT rút', ignore_min_credits=True)
        self.assertEqual(enr_sv2.state, 'dropped')

        # Allow cross curriculum -> sec_out succeeds
        p_cross = self.make_period('DKTC-04-CROSS', allow_cross_curriculum=True, max_credits=24.0)
        enr_out = self.enrollments.register_enrollment(sv2, sec_out, period=p_cross)
        self.assertEqual(enr_out.state, 'enrolled')

    def test_05_prerequisites_equivalences_and_retake_improvement(self):
        """TC-ENR-05: prerequisite, previous, corequisite, equivalence, normal/retake/improvement."""
        period = self.make_period('DKTC-05-P1', enforce_prerequisites=True, allow_retake=True)

        sec_prereq_target = self.make_section('ENR05-PRQ', course_id=self.course_prereq_target.id)
        sec_prev_target = self.make_section(
            'ENR05-PRV',
            course_id=self.course_prev_target.id,
            schedule_vals={'day_of_week': '2'},
        )
        sec_coreq = self.make_section(
            'ENR05-CO',
            course_id=self.course_coreq.id,
            schedule_vals={'day_of_week': '3'},
        )
        sec_coreq_target = self.make_section(
            'ENR05-COT',
            course_id=self.course_coreq_target.id,
            schedule_vals={'day_of_week': '4'},
        )
        sec_equiv_src = self.make_section(
            'ENR05-EQ',
            course_id=self.course_equiv_src.id,
            schedule_vals={'day_of_week': '5'},
        )
        sec_normal = self.make_section(
            'ENR05-NORM',
            course_id=self.course_normal.id,
            schedule_vals={'day_of_week': '6'},
        )

        # 1. Prerequisite requires is_passed=True
        with self.assertRaisesRegex(ValidationError, 'tiên quyết'):
            self.enrollments.register_enrollment(self.student_a, sec_prereq_target, period=period)
        # Failed attempt does NOT satisfy prerequisite
        self.publish_record(self.student_a, self.course_base, is_passed=False, attempt_number=1)
        with self.assertRaisesRegex(ValidationError, 'tiên quyết'):
            self.enrollments.register_enrollment(self.student_a, sec_prereq_target, period=period)
        # Passed attempt satisfies prerequisite
        self.publish_record(self.student_a, self.course_base, is_passed=True, attempt_number=2)
        enr_prq = self.enrollments.register_enrollment(self.student_a, sec_prereq_target, period=period)
        self.assertEqual(enr_prq.enrollment_type, 'normal')

        # 2. Previous requires prior official record (even failed when no rule_param_code requires passed)
        with self.assertRaisesRegex(ValidationError, 'học trước'):
            self.enrollments.register_enrollment(self.student_a, sec_prev_target, period=period)
        self.publish_record(self.student_a, self.course_prev, is_passed=False, attempt_number=1)
        enr_prv = self.enrollments.register_enrollment(self.student_a, sec_prev_target, period=period)
        self.assertEqual(enr_prv.enrollment_type, 'normal')

        # 3. Corequisite requires same-semester enrollment & blocks dropping the corequisite while dependent stays enrolled
        with self.assertRaisesRegex(ValidationError, 'song hành'):
            self.enrollments.register_enrollment(self.student_a, sec_coreq_target, period=period)
        enr_co = self.enrollments.register_enrollment(self.student_a, sec_coreq, period=period)
        enr_cot = self.enrollments.register_enrollment(self.student_a, sec_coreq_target, period=period)
        with self.assertRaisesRegex(ValidationError, 'song hành'):
            enr_co.drop_enrollment(reason='Thử rút song hành')
        # Dropping dependent first, then corequisite succeeds
        enr_cot.drop_enrollment(reason='Rút môn phụ thuộc trước')
        enr_co.drop_enrollment(reason='Giờ rút song hành được')

        # 4. Retake vs Improvement & allow_retake=False
        # course_base is passed -> improvement; course_prev is failed -> retake
        sec_base = self.make_section('ENR05-BASE', course_id=self.course_base.id, schedule_vals={'day_of_week': '1', 'start_slot_id': self.slot_3.id, 'end_slot_id': self.slot_3.id})
        sec_prev = self.make_section('ENR05-PREV', course_id=self.course_prev.id, schedule_vals={'day_of_week': '2', 'start_slot_id': self.slot_3.id, 'end_slot_id': self.slot_3.id})

        enr_imp = self.enrollments.register_enrollment(self.student_a, sec_base, period=period)
        self.assertEqual(enr_imp.enrollment_type, 'improvement')
        enr_ret = self.enrollments.register_enrollment(self.student_a, sec_prev, period=period)
        self.assertEqual(enr_ret.enrollment_type, 'retake')

        # Equivalence: student passed course_equiv_alt -> enrolling course_equiv_src classifies as improvement
        # and is blocked when allow_retake=False
        sv2 = self.make_extra_student('ENR05-SV2')
        self.publish_record(sv2, self.course_equiv_alt, is_passed=True)
        enr_eq = self.enrollments.register_enrollment(sv2, sec_equiv_src, period=period)
        self.assertEqual(enr_eq.enrollment_type, 'improvement')

        p_no_retake = self.make_period('DKTC-05-NORET', allow_retake=False)
        sv3 = self.make_extra_student('ENR05-SV3')
        self.publish_record(sv3, self.course_normal, is_passed=False)
        with self.assertRaisesRegex(ValidationError, 'học lại'):
            self.enrollments.register_enrollment(sv3, sec_normal, period=p_no_retake)

    def test_06_swap_section_idempotency_and_override(self):
        """TC-ENR-06: swap_section (same & different course), idempotency_key & allow_override."""
        period = self.make_period('DKTC-06-P1', min_credits=3.0, max_credits=3.0, enforce_prerequisites=True)

        sec_a1 = self.make_section(
            'ENR06-A1', course_id=self.course_normal.id, max_capacity=2,
            schedule_vals={'day_of_week': '1', 'start_slot_id': self.slot_1.id, 'end_slot_id': self.slot_1.id},
        )
        sec_a2 = self.make_section(
            'ENR06-A2', course_id=self.course_normal.id, max_capacity=2,
            schedule_vals={'day_of_week': '2', 'start_slot_id': self.slot_1.id, 'end_slot_id': self.slot_1.id},
        )
        sec_b1 = self.make_section(
            'ENR06-B1', course_id=self.course_normal_2.id, max_capacity=2,
            schedule_vals={'day_of_week': '3', 'start_slot_id': self.slot_1.id, 'end_slot_id': self.slot_1.id},
        )
        sec_prq = self.make_section(
            'ENR06-PRQ', course_id=self.course_prereq_target.id, max_capacity=1,
            schedule_vals={'day_of_week': '4', 'start_slot_id': self.slot_1.id, 'end_slot_id': self.slot_1.id},
        )

        # Idempotency key: duplicate key returns same record, no double count
        enr1 = self.enrollments.register_enrollment(
            self.student_a, sec_a1, period=period, idempotency_key='IDEMP-REG-1',
        )
        enr1_dup = self.enrollments.register_enrollment(
            self.student_a, sec_a1, period=period, idempotency_key='IDEMP-REG-1',
        )
        self.assertEqual(enr1, enr1_dup)
        self.assertEqual(sec_a1.enrolled_count, 1)

        # Invalid idempotency_key
        with self.assertRaises(ValidationError):
            self.enrollments.register_enrollment(self.student_a, sec_b1, period=period, idempotency_key='x' * 129)
        with self.assertRaises(ValidationError):
            self.enrollments.register_enrollment(self.student_a, sec_b1, period=period, idempotency_key='bad\nkey')

        # Swap same course: sec_a1 -> sec_a2
        enr2 = self.enrollments.swap_section(enr1, sec_a2, idempotency_key='IDEMP-SWAP-1')
        self.assertEqual(enr1.state, 'dropped')
        self.assertEqual(enr2.state, 'enrolled')
        self.assertEqual(enr2.section_code, 'ENR06-A2')
        self.assertEqual(sec_a1.enrolled_count, 0)
        self.assertEqual(sec_a2.enrolled_count, 1)

        # Repeating swap with same idempotency_key returns enr2
        enr2_dup = self.enrollments.swap_section(enr1, sec_a2, idempotency_key='IDEMP-SWAP-1')
        self.assertEqual(enr2, enr2_dup)
        self.assertEqual(sec_a2.enrolled_count, 1)

        # Swap different course within max_credits=3.0 & min_credits=3.0: sec_a2 -> sec_b1
        enr3 = self.enrollments.swap_section(enr2, sec_b1)
        self.assertEqual(enr2.state, 'dropped')
        self.assertEqual(enr3.state, 'enrolled')
        self.assertEqual(sec_a2.enrolled_count, 0)
        self.assertEqual(sec_b1.enrolled_count, 1)

        # allow_override=True bypasses max_credits & prerequisite, but NOT capacity or same-course duplicate
        with self.assertRaises(AccessError):
            self.env['tbu.enrollment'].with_user(self.student_user_a).register_enrollment(
                self.student_a, sec_prq, period=period, allow_override=True,
            )

        enr_ovr = self.enrollments.register_enrollment(
            self.student_a, sec_prq, period=period, allow_override=True,
        )
        self.assertEqual(enr_ovr.enrollment_type, 'override')
        self.assertEqual(sec_prq.enrolled_count, 1)

        # Full capacity CANNOT be overridden
        sv2 = self.make_extra_student('ENR06-SV2')
        with self.assertRaisesRegex(ValidationError, 'đủ sĩ số'):
            self.enrollments.register_enrollment(sv2, sec_prq, period=period, allow_override=True)

        # Same course in same semester CANNOT be overridden
        sec_b2 = self.make_section('ENR06-B2', course_id=self.course_normal_2.id)
        with self.assertRaisesRegex(ValidationError, 'cùng học phần'):
            self.enrollments.register_enrollment(self.student_a, sec_b2, period=period, allow_override=True)

    def test_12_views_and_menus(self):
        """TC-ENR-12: Odoo 20 XML view syntax, get_views() for internal/accountant & menu visibility."""
        view_dir = Path(__file__).resolve().parents[1] / 'views'
        paths = list(view_dir.glob('*.xml'))
        self.assertTrue(paths, 'Phải có các file XML view/template trong custom_addons/tbu_enrollment/views/')
        for path in paths:
            root = etree.parse(path)
            self.assertFalse(root.xpath('//tree | //*[@attrs or @states]'), path.name)

        period_views = [
            (self.env.ref(f'tbu_enrollment.tbu_enrollment_period_view_{kind}').id, kind)
            for kind in ('list', 'form', 'search')
        ]
        for user in (self.office, self.admin, self.leader):
            with self.subTest(model='tbu.enrollment.period', user=user.login):
                result = self.env['tbu.enrollment.period'].with_user(user).get_views(period_views)
                self.assertEqual(set(result['views']), {'list', 'form', 'search'})

        enrollment_views = [
            (self.env.ref(f'tbu_enrollment.tbu_enrollment_view_{kind}').id, kind)
            for kind in ('list', 'form', 'search')
        ]
        for user in (self.office, self.admin, self.leader, self.accountant):
            with self.subTest(model='tbu.enrollment', user=user.login):
                result = self.env['tbu.enrollment'].with_user(user).get_views(enrollment_views)
                self.assertEqual(set(result['views']), {'list', 'form', 'search'})

        menu_root = self.env.ref('tbu_enrollment.menu_tbu_enrollment_root')
        menu_period = self.env.ref('tbu_enrollment.menu_tbu_enrollment_period')
        menu_enr = self.env.ref('tbu_enrollment.menu_tbu_enrollment')
        self.assertEqual(menu_root.sequence, 70)

        for user in (self.office, self.admin, self.leader, self.accountant):
            visible = menu_root.with_user(user)._visible_menu_ids()
            self.assertIn(menu_root.id, visible)
            self.assertIn(menu_enr.id, visible)
            if user == self.accountant:
                self.assertNotIn(menu_period.id, visible)
            else:
                self.assertIn(menu_period.id, visible)

        menu_groups = set(menu_root.sudo().group_ids.ids)
        self.assertFalse(set(self.internal.sudo().all_group_ids.ids) & menu_groups)
        self.assertNotIn(menu_root.id, menu_root.with_user(self.internal)._visible_menu_ids())
        for user in (self.portal, self.student_user_a, self.lecturer_user_a):
            self.assertFalse(set(user.sudo().all_group_ids.ids) & menu_groups)
            with self.assertRaises(AccessError):
                menu_root.with_user(user)._visible_menu_ids()
