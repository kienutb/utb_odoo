from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import EnrollmentCase


@tagged('post_install', '-at_install')
class TestEnrollmentSecurity(EnrollmentCase):

    prefix = 'ENR-SEC'
    year = 2055

    def test_07_safe_labels_schedule_entries_and_foundation_isolation(self):
        """TC-ENR-07: Safe Labels & get_student_schedule_entries keep foundation ACLs intact."""
        period = self.make_period('DKTC-SEC-07', allow_cross_curriculum=True)
        sec_open = self.make_section(
            'SEC07-OPEN',
            course_id=self.course_normal.id,
            schedule_vals={'day_of_week': '1', 'start_slot_id': self.slot_1.id, 'end_slot_id': self.slot_1.id},
        )
        sec_locked = self.make_section(
            'SEC07-LOCK',
            course_id=self.course_normal_2.id,
            schedule_vals={'day_of_week': '2', 'start_slot_id': self.slot_2.id, 'end_slot_id': self.slot_2.id},
        )
        sec_closed = self.make_section(
            'SEC07-CLOSE',
            course_id=self.course_shared.id,
            lecturer_id=self.lecturer_b.id,
            schedule_vals={
                'room_id': self.room_2.id,
                'day_of_week': '3',
                'start_slot_id': self.slot_3.id,
                'end_slot_id': self.slot_3.id,
            },
        )

        enr_open = self.enrollments.register_enrollment(self.student_a, sec_open, period=period)
        enr_locked = self.enrollments.register_enrollment(self.student_a, sec_locked, period=period)
        enr_closed = self.enrollments.register_enrollment(self.student_a, sec_closed, period=period)

        sec_locked.action_lock()
        sec_closed.action_lock()
        sec_closed.action_close()

        EnrollmentAsStudent = self.env['tbu.enrollment'].with_user(self.student_user_a)
        entries = EnrollmentAsStudent.get_student_schedule_entries(self.student_a, semester=self.semester)
        self.assertEqual([e['section_state'] for e in entries], ['open', 'locked', 'closed'])
        self.assertEqual([e['section_code'] for e in entries], ['SEC07-OPEN', 'SEC07-LOCK', 'SEC07-CLOSE'])
        for entry in entries:
            self.assertTrue(entry['room_code'])
            self.assertTrue(entry['slot_label'])
            self.assertTrue(entry['course_name'])
            self.assertTrue(entry['lecturer_name'])

        # Student reads own enrollment Safe Labels & search with default _order without AccessError
        found = EnrollmentAsStudent.search([('student_id', '=', self.student_a.id)])
        self.assertEqual(set(found.ids), {enr_open.id, enr_locked.id, enr_closed.id})
        labels = enr_closed.with_user(self.student_user_a).read([
            'student_code', 'student_name', 'section_code', 'section_name',
            'course_code', 'course_name', 'semester_code', 'semester_name',
            'lecturer_name', 'schedule_summary', 'credits_snapshot', 'state', 'enrollment_type',
        ])[0]
        self.assertEqual(labels['section_code'], 'SEC07-CLOSE')
        self.assertEqual(labels['lecturer_name'], self.lecturer_b.name)
        self.assertIn(self.room_2.code, labels['schedule_summary'])

        # Protected relational/internal fields on tbu.enrollment remain denied to student
        for protected_field in ('section_id', 'course_id', 'semester_id', 'period_id', 'faculty_id', 'idempotency_key'):
            with self.subTest(field=protected_field), self.assertRaises(AccessError):
                enr_open.with_user(self.student_user_a).read([protected_field])

        # Foundation module isolation remains untouched (TC-CAT-09 / TC-CUR-09 / TC-PEO-09 / TC-SCH-08)
        for blocked_rec in (
            sec_locked,
            sec_closed,
            sec_locked.schedule_ids,
            sec_closed.schedule_ids,
            self.course_normal,
            self.semester,
            self.room_1,
            self.curriculum_a,
            self.lecturer_a,
        ):
            with self.subTest(model=blocked_rec._name), self.assertRaises(AccessError):
                blocked_rec.with_user(self.student_user_a).read(['display_name'])

    def test_08_role_matrix_8_profiles_and_idor(self):
        """TC-ENR-08: 8-profile .with_user() matrix on period & enrollment + API anti-IDOR."""
        period_open = self.make_period('DKTC-SEC-OPEN', allow_cross_curriculum=True)
        period_draft = self.make_period('DKTC-SEC-DRAFT', open_period=False)
        period_draft_sem = self.make_period(
            'DKTC-SEC-DSEM', open_period=False, semester_id=self.draft_semester.id,
        )

        sec_a_open = self.make_section(
            'SEC08-A1', course_id=self.course_normal.id, lecturer_id=self.lecturer_a.id,
            schedule_vals={'day_of_week': '1'},
        )
        sec_a_shared = self.make_section(
            'SEC08-ASH', course_id=self.course_shared.id, lecturer_id=self.lecturer_a.id,
            schedule_vals={'day_of_week': '2', 'room_id': self.room_2.id},
        )
        sec_a_sched_lec = self.make_section(
            'SEC08-ASCH', course_id=self.course_base.id, lecturer_id=False,
            schedule_vals={'day_of_week': '3', 'lecturer_id': self.lecturer_a.id},
        )
        sec_a_drop = self.make_section(
            'SEC08-ADRP', course_id=self.course_prev.id, lecturer_id=self.lecturer_a.id,
            schedule_vals={'day_of_week': '4'},
        )
        sec_a_cancel = self.make_section(
            'SEC08-ACNC', course_id=self.course_coreq.id, lecturer_id=self.lecturer_a.id,
            schedule_vals={'day_of_week': '5'},
        )
        sec_b_open = self.make_section(
            'SEC08-B1', course_id=self.course_outside.id, lecturer_id=self.lecturer_b.id,
            schedule_vals={'day_of_week': '6'},
        )

        enr_a_main = self.enrollments.register_enrollment(self.student_a, sec_a_open, period=period_open)
        enr_a_shared = self.enrollments.register_enrollment(self.student_a, sec_a_shared, period=period_open)
        enr_a_sched_lec = self.enrollments.register_enrollment(self.student_a, sec_a_sched_lec, period=period_open)
        enr_a_drop = self.enrollments.register_enrollment(self.student_a, sec_a_drop, period=period_open)
        enr_a_drop.drop_enrollment(reason='Rút để kiểm thử phân quyền')
        enr_a_cancel = self.enrollments.register_enrollment(self.student_a, sec_a_cancel, period=period_open)
        enr_a_cancel.action_cancel(reason='Hủy để kiểm thử phân quyền')
        enr_b_main = self.enrollments.register_enrollment(self.student_b, sec_b_open, period=period_open)

        # 1. Academic Office: full CRUD on both models
        period_open.with_user(self.office).check_access('write')
        enr_a_main.with_user(self.office).check_access('write')

        # 2. Sys Admin: read-only on all records, no c/u/d
        for rec in (period_open, period_draft, period_draft_sem, enr_a_main, enr_a_cancel, enr_b_main):
            self.assertTrue(rec.with_user(self.admin).read(['display_name']))
            for op in ('create', 'write', 'unlink'):
                with self.assertRaises(AccessError):
                    rec.with_user(self.admin).check_access(op)

        # 3. Faculty Leader (faculty_a):
        #    - period: reads periods of open/closed semesters, blocked on draft semester
        #    - enrollment: reads students of faculty_a (even for faculty_b is_shared course!), blocked on faculty_b student
        self.assertTrue(period_open.with_user(self.leader).read(['display_name']))
        self.assertTrue(period_draft.with_user(self.leader).read(['display_name']))
        with self.assertRaises(AccessError):
            period_draft_sem.with_user(self.leader).read(['display_name'])
        for rec in (enr_a_main, enr_a_shared, enr_a_drop, enr_a_cancel):
            data = rec.with_user(self.leader).read(['student_code', 'section_code', 'course_code', 'schedule_summary'])[0]
            self.assertEqual(data['student_code'], self.student_a.student_code)
        with self.assertRaises(AccessError):
            enr_b_main.with_user(self.leader).read(['display_name'])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                period_open.with_user(self.leader).check_access(op)
            with self.assertRaises(AccessError):
                enr_a_main.with_user(self.leader).check_access(op)

        # 4. Accountant: 0 access on period; read enrolled/dropped on enrollment, blocked on cancelled
        for op in ('read', 'create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                period_open.with_user(self.accountant).check_access(op)
        for rec in (enr_a_main, enr_a_drop, enr_b_main):
            self.assertTrue(rec.with_user(self.accountant).read(['student_code', 'credits_snapshot', 'state']))
        with self.assertRaises(AccessError):
            enr_a_cancel.with_user(self.accountant).read(['display_name'])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                enr_a_main.with_user(self.accountant).check_access(op)

        # 5. Lecturer A: 0 access on period; read enrolled on assigned open/locked/closed sections only, no student_id
        for op in ('read', 'create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                period_open.with_user(self.lecturer_user_a).check_access(op)
        for rec in (enr_a_main, enr_a_shared, enr_a_sched_lec):
            data = rec.with_user(self.lecturer_user_a).read(['student_code', 'student_name', 'enrollment_type'])[0]
            self.assertEqual(data['student_code'], self.student_a.student_code)
            with self.assertRaises(AccessError):
                rec.with_user(self.lecturer_user_a).read(['student_id'])
        # Still readable when section is locked or closed
        sec_a_sched_lec.action_lock()
        self.assertTrue(enr_a_sched_lec.with_user(self.lecturer_user_a).read(['student_code']))
        sec_a_sched_lec.action_close()
        self.assertTrue(enr_a_sched_lec.with_user(self.lecturer_user_a).read(['student_code']))
        # Blocked on dropped, cancelled, and other lecturer's sections
        for denied_rec in (enr_a_drop, enr_a_cancel, enr_b_main):
            with self.assertRaises(AccessError):
                denied_rec.with_user(self.lecturer_user_a).read(['display_name'])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                enr_a_main.with_user(self.lecturer_user_a).check_access(op)

        # 6. Student A: reads open active period & own enrollments only; 0 direct ORM c/u/d; API anti-IDOR
        self.assertTrue(period_open.with_user(self.student_user_a).read(['display_name']))
        with self.assertRaises(AccessError):
            period_draft.with_user(self.student_user_a).read(['display_name'])
        for rec in (enr_a_main, enr_a_drop, enr_a_cancel):
            self.assertTrue(rec.with_user(self.student_user_a).read(['section_code', 'state']))
        with self.assertRaises(AccessError):
            enr_b_main.with_user(self.student_user_a).read(['display_name'])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                enr_a_main.with_user(self.student_user_a).check_access(op)

        StuEnr = self.env['tbu.enrollment'].with_user(self.student_user_a)
        with self.assertRaises(AccessError):
            StuEnr.register_enrollment(self.student_b, sec_a_drop, period=period_open)
        with self.assertRaises(AccessError):
            StuEnr.register_enrollment(self.student_a, sec_a_drop, period=period_open, allow_override=True)
        with self.assertRaises(AccessError):
            StuEnr.drop_enrollment(enr_b_main)
        with self.assertRaises(AccessError):
            StuEnr.drop_enrollment(enr_a_main, ignore_min_credits=True)
        with self.assertRaises(AccessError):
            StuEnr.swap_section(enr_b_main, sec_a_drop)
        with self.assertRaises(AccessError):
            StuEnr.get_student_enrollments(self.student_b)
        with self.assertRaises(AccessError):
            StuEnr.get_student_schedule_entries(self.student_b)
        with self.assertRaises(AccessError):
            StuEnr.get_student_portal_enrollment_context(self.student_b)

        missing_enrollment = max(enr_a_main.id, enr_b_main.id) + 1000000
        with self.assertRaises(AccessError) as hidden:
            StuEnr.drop_enrollment(enr_b_main.id)
        with self.assertRaises(AccessError) as absent:
            StuEnr.drop_enrollment(missing_enrollment)
        self.assertEqual(str(hidden.exception), str(absent.exception))

        # 7 & 8. Plain Internal & Plain Portal: 0 access on models and APIs
        for user in (self.internal, self.portal):
            for rec in (period_open, enr_a_main):
                for op in ('read', 'create', 'write', 'unlink'):
                    with self.subTest(user=user.login, model=rec._name, op=op), self.assertRaises(AccessError):
                        rec.with_user(user).check_access(op)
            UsrEnr = self.env['tbu.enrollment'].with_user(user)
            for fn in (
                lambda: UsrEnr.register_enrollment(self.student_a, sec_a_drop, period=period_open),
                lambda: UsrEnr.drop_enrollment(enr_a_main),
                lambda: UsrEnr.swap_section(enr_a_main, sec_a_drop),
                lambda: UsrEnr.get_student_enrollments(self.student_a),
                lambda: UsrEnr.get_student_schedule_entries(self.student_a),
            ):
                with self.assertRaises(AccessError):
                    fn()
