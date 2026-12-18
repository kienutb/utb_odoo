import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from psycopg2.errors import DeadlockDetected, SerializationFailure

from odoo import SUPERUSER_ID, api, fields, sql_db
from odoo.exceptions import UserError, ValidationError
from odoo.orm.environments import Transaction
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


_logger = logging.getLogger(__name__)


@tagged('post_install', '-at_install')
class TestEnrollmentConcurrency(TransactionCase):

    @mute_logger('odoo.sql_db')
    def test_11_multi_connection_concurrency(self):
        """TC-ENR-11: Scenarios A (last seat), B (over-credit & time conflict), C (idempotency & anti-deadlock)."""
        dbname = self.env.cr.dbname
        self.assertTrue(dbname.startswith('tbu_test_'), 'Concurrency test requires a dedicated tbu_test_* DB')
        connection = sql_db.db_connect(dbname)
        prefix = f'ENR-CC-{uuid.uuid4().hex[:8]}'

        def make_env(cr, uid=SUPERUSER_ID):
            # The test loader holds Registry._lock; reuse self.registry with a fresh Transaction.
            transaction = Transaction(self.registry)
            transaction._check_signaling(cr)
            cr.transaction = transaction
            return api.Environment(cr, uid, {})

        def commit_detached(cr):
            cr.flush()
            transaction = cr.transaction
            cr.transaction = None
            try:
                cr.commit()
            finally:
                transaction.clear()
                transaction._free_resources()

        ids_map = {}

        try:
            with connection.cursor() as cr:
                env = make_env(cr)
                office = new_test_user(
                    env(context={'no_reset_password': True, 'mail_create_nosubscribe': True, 'mail_notrack': True}),
                    login=f'{prefix.lower()}_office',
                    groups='tbu_base.group_tbu_academic_office',
                )
                school = env(user=office)

                faculty = school['tbu.faculty'].create({'code': f'{prefix}-F', 'name': f'Khoa {prefix}'})
                dept = school['tbu.department'].create({
                    'code': f'{prefix}-D', 'name': f'Bộ môn {prefix}', 'faculty_id': faculty.id,
                })
                major = school['tbu.major'].create({
                    'code': f'{prefix}-M', 'name': f'Ngành {prefix}', 'faculty_id': faculty.id, 'department_id': dept.id,
                })
                cohort = school['tbu.cohort'].create({
                    'code': f'{prefix}-K', 'name': f'Khóa {prefix}', 'admission_year': 2026,
                })
                admin_class = school['tbu.admin.class'].create({
                    'code': f'{prefix}-C', 'name': f'Lớp {prefix}', 'major_id': major.id, 'cohort_id': cohort.id,
                })
                year = school['tbu.academic.year'].create({
                    'code': f'{prefix}-Y', 'name': 'Năm học Concurrency',
                    'start_date': '2092-01-01', 'end_date': '2092-12-31',
                })
                year.action_open()

                sem_1 = school['tbu.semester'].create({
                    'code': f'{prefix}-HK1', 'name': 'HK1 CC', 'academic_year_id': year.id,
                    'sequence': 1, 'start_date': '2092-01-01', 'end_date': '2092-06-30',
                })
                sem_2 = school['tbu.semester'].create({
                    'code': f'{prefix}-HK2', 'name': 'HK2 CC', 'academic_year_id': year.id,
                    'sequence': 2, 'start_date': '2092-07-01', 'end_date': '2092-12-31',
                })
                sem_1.action_open()
                sem_2.action_open()

                room_1, room_2 = school['tbu.room'].create([
                    {'code': f'{prefix}-R1', 'name': 'Phòng CC 1', 'capacity': 60},
                    {'code': f'{prefix}-R2', 'name': 'Phòng CC 2', 'capacity': 60},
                ])
                latest_slot = env['tbu.time.slot'].sudo().with_context(active_test=False).search(
                    [], order='period_number desc', limit=1,
                )
                slot_base = max(20921, (latest_slot.period_number if latest_slot else 0) + 1)
                slot_1, slot_2 = school['tbu.time.slot'].create([
                    {
                        'code': f'{prefix}-S1', 'name': 'Tiết 1 CC', 'period_number': slot_base,
                        'session': 'morning', 'start_time': '07:00', 'end_time': '07:50',
                    },
                    {
                        'code': f'{prefix}-S2', 'name': 'Tiết 2 CC', 'period_number': slot_base + 1,
                        'session': 'morning', 'start_time': '07:50', 'end_time': '08:40',
                    },
                ])

                course_1, course_2, course_3 = school['tbu.course'].create([
                    {'code': f'{prefix}-HP1', 'name': 'HP 1 CC', 'credits': 3.0, 'faculty_id': faculty.id},
                    {'code': f'{prefix}-HP2', 'name': 'HP 2 CC', 'credits': 3.0, 'faculty_id': faculty.id},
                    {'code': f'{prefix}-HP3', 'name': 'HP 3 CC', 'credits': 3.0, 'faculty_id': faculty.id},
                ])

                now = fields.Datetime.now()
                period_1 = school['tbu.enrollment.period'].create({
                    'code': f'{prefix}-P1',
                    'name': 'Đợt CC 1 (max 3 TC)',
                    'semester_id': sem_1.id,
                    'start_datetime': now - timedelta(days=1),
                    'end_datetime': now + timedelta(days=7),
                    'min_credits': 0.0,
                    'max_credits': 3.0,
                    'enforce_prerequisites': False,
                    'allow_retake': True,
                    'allow_cross_curriculum': True,
                })
                period_2 = school['tbu.enrollment.period'].create({
                    'code': f'{prefix}-P2',
                    'name': 'Đợt CC 2 (max 6 TC)',
                    'semester_id': sem_2.id,
                    'start_datetime': now - timedelta(days=1),
                    'end_datetime': now + timedelta(days=7),
                    'min_credits': 0.0,
                    'max_credits': 6.0,
                    'enforce_prerequisites': False,
                    'allow_retake': True,
                    'allow_cross_curriculum': True,
                })
                period_1.action_open()
                period_2.action_open()

                # 10 students for Scenario A + 5 extra students for Scenarios B & C
                students = school['tbu.student'].create([
                    {
                        'student_code': f'{prefix}-SV{idx:02d}',
                        'name': f'SV CC {idx:02d}',
                        'cohort_id': cohort.id,
                        'major_id': major.id,
                        'admin_class_id': admin_class.id,
                        'school_email': f'{prefix.lower()}-sv{idx}@sv.tbu.edu.vn',
                    }
                    for idx in range(15)
                ])

                def mk_sec(code, sem, course, cap, day, slot, room, start_d, end_d):
                    sec = school['tbu.class.section'].create({
                        'code': code,
                        'name': f'Lớp {code}',
                        'semester_id': sem.id,
                        'course_id': course.id,
                        'max_capacity': cap,
                    })
                    school['tbu.class.schedule'].create({
                        'section_id': sec.id,
                        'room_id': room.id,
                        'day_of_week': day,
                        'start_slot_id': slot.id,
                        'end_slot_id': slot.id,
                        'start_date': start_d,
                        'end_date': end_d,
                    })
                    sec.action_open()
                    return sec

                # Scenario A section (1 seat)
                sec_last = mk_sec(
                    f'{prefix}-LAST', sem_1, course_1, 1, '1', slot_1, room_1, '2092-01-15', '2092-05-15',
                )
                # Scenario B1 sections (period_1 max_credits=3.0, different times)
                sec_b1_a = mk_sec(
                    f'{prefix}-B1A', sem_1, course_1, 10, '2', slot_1, room_1, '2092-01-15', '2092-05-15',
                )
                sec_b1_b = mk_sec(
                    f'{prefix}-B1B', sem_1, course_2, 10, '3', slot_1, room_1, '2092-01-15', '2092-05-15',
                )
                # Scenario B2 sections (period_2 max_credits=6.0, SAME time -> schedule conflict!)
                sec_b2_a = mk_sec(
                    f'{prefix}-B2A', sem_2, course_1, 10, '1', slot_1, room_1, '2092-07-15', '2092-11-15',
                )
                sec_b2_b = mk_sec(
                    f'{prefix}-B2B', sem_2, course_2, 10, '1', slot_1, room_2, '2092-07-15', '2092-11-15',
                )
                # Scenario C1 section (idempotency)
                sec_c1 = mk_sec(
                    f'{prefix}-C1', sem_1, course_3, 10, '4', slot_1, room_1, '2092-01-15', '2092-05-15',
                )
                # Scenario C2 sections (cross-swap anti-deadlock)
                sec_swap_a = mk_sec(
                    f'{prefix}-SWA', sem_2, course_1, 2, '2', slot_2, room_1, '2092-07-15', '2092-11-15',
                )
                sec_swap_b = mk_sec(
                    f'{prefix}-SWB', sem_2, course_3, 2, '3', slot_2, room_2, '2092-07-15', '2092-11-15',
                )

                sv_swap_1 = students[13]
                sv_swap_2 = students[14]
                enr_swap_1 = school['tbu.enrollment'].register_enrollment(sv_swap_1, sec_swap_a, period=period_2)
                enr_swap_2 = school['tbu.enrollment'].register_enrollment(sv_swap_2, sec_swap_b, period=period_2)

                all_sections = sec_last | sec_b1_a | sec_b1_b | sec_b2_a | sec_b2_b | sec_c1 | sec_swap_a | sec_swap_b
                ids_map = {
                    'office_id': office.id,
                    'student_ids': students.ids,
                    'section_ids': all_sections.ids,
                    'schedule_ids': all_sections.schedule_ids.ids,
                    'period_ids': (period_1 | period_2).ids,
                    'semester_ids': (sem_1 | sem_2).ids,
                    'year_ids': year.ids,
                    'room_ids': (room_1 | room_2).ids,
                    'slot_ids': (slot_1 | slot_2).ids,
                    'course_ids': (course_1 | course_2 | course_3).ids,
                    'admin_class_ids': admin_class.ids,
                    'major_ids': major.ids,
                    'cohort_ids': cohort.ids,
                    'dept_ids': dept.ids,
                    'faculty_ids': faculty.ids,
                    'user_ids': office.ids,
                }
                sec_last_id = sec_last.id
                sec_b1_a_id, sec_b1_b_id = sec_b1_a.id, sec_b1_b.id
                sec_b2_a_id, sec_b2_b_id = sec_b2_a.id, sec_b2_b.id
                sec_c1_id = sec_c1.id
                sec_swap_a_id, sec_swap_b_id = sec_swap_a.id, sec_swap_b.id
                period_1_id, period_2_id = period_1.id, period_2.id
                enr_swap_1_id, enr_swap_2_id = enr_swap_1.id, enr_swap_2.id
                office_id = office.id
                student_ids = students.ids
                commit_detached(cr)

            def run_concurrent(tasks, max_retries=5):
                gate = Barrier(len(tasks), timeout=20)

                def worker(fn):
                    for attempt in range(max_retries):
                        try:
                            with connection.cursor() as cr:
                                cr.execute("SET LOCAL lock_timeout = '10s'")
                                cr.execute('SELECT txid_current_snapshot()')
                                if attempt == 0:
                                    gate.wait()
                                env = make_env(cr, office_id)
                                result = fn(env)
                                commit_detached(cr)
                                return ('committed', result)
                        except SerializationFailure:
                            if attempt + 1 >= max_retries:
                                return ('serialization', None)
                        except DeadlockDetected:
                            return ('deadlock', None)
                        except (ValidationError, UserError) as exc:
                            return ('validation', str(exc))
                    return ('serialization', None)

                with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
                    futures = [pool.submit(worker, fn) for fn in tasks]
                    return [fut.result(timeout=45) for fut in futures]

            # Scenario A: 10 students compete for 1 remaining seat
            res_a = run_concurrent([
                lambda env, sid=student_ids[i]: env['tbu.enrollment'].register_enrollment(
                    sid, sec_last_id, period=period_1_id,
                ).id
                for i in range(10)
            ])
            outcomes_a = [status for status, _ in res_a]
            _logger.info('TC-ENR-11 Scenario A outcomes=%s', outcomes_a)
            self.assertEqual(outcomes_a.count('committed'), 1)
            self.assertNotIn('deadlock', outcomes_a)
            self.assertTrue(set(outcomes_a) <= {'committed', 'validation', 'serialization'})

            with connection.cursor() as cr:
                env = make_env(cr)
                sec_a_rec = env['tbu.class.section'].browse(sec_last_id)
                self.assertEqual(sec_a_rec.enrolled_count, 1)
                self.assertEqual(sec_a_rec.max_capacity, 1)
                self.assertEqual(
                    env['tbu.enrollment'].search_count([('section_id', '=', sec_last_id), ('state', '=', 'enrolled')]),
                    1,
                )

            # Scenario B1: 1 student with max_credits=3 shoots 2 parallel 3-credit requests
            sv_b1_id = student_ids[10]
            res_b1 = run_concurrent([
                lambda env, sec_id=sec_b1_a_id: env['tbu.enrollment'].register_enrollment(
                    sv_b1_id, sec_id, period=period_1_id,
                ).id,
                lambda env, sec_id=sec_b1_b_id: env['tbu.enrollment'].register_enrollment(
                    sv_b1_id, sec_id, period=period_1_id,
                ).id,
            ])
            outcomes_b1 = [status for status, _ in res_b1]
            _logger.info('TC-ENR-11 Scenario B1 (credits) outcomes=%s', outcomes_b1)
            self.assertEqual(outcomes_b1.count('committed'), 1)
            self.assertNotIn('deadlock', outcomes_b1)

            with connection.cursor() as cr:
                env = make_env(cr)
                b1_enrs = env['tbu.enrollment'].search([
                    ('student_id', '=', sv_b1_id), ('period_id', '=', period_1_id), ('state', '=', 'enrolled'),
                ])
                self.assertEqual(len(b1_enrs), 1)
                self.assertLessEqual(sum(b1_enrs.mapped('credits_snapshot')), 3.0)

            # Scenario B2: 1 student shoots 2 parallel conflicting-time requests
            sv_b2_id = student_ids[11]
            res_b2 = run_concurrent([
                lambda env, sec_id=sec_b2_a_id: env['tbu.enrollment'].register_enrollment(
                    sv_b2_id, sec_id, period=period_2_id,
                ).id,
                lambda env, sec_id=sec_b2_b_id: env['tbu.enrollment'].register_enrollment(
                    sv_b2_id, sec_id, period=period_2_id,
                ).id,
            ])
            outcomes_b2 = [status for status, _ in res_b2]
            _logger.info('TC-ENR-11 Scenario B2 (schedule conflict) outcomes=%s', outcomes_b2)
            self.assertEqual(outcomes_b2.count('committed'), 1)
            self.assertNotIn('deadlock', outcomes_b2)

            with connection.cursor() as cr:
                env = make_env(cr)
                b2_enrs = env['tbu.enrollment'].search([
                    ('student_id', '=', sv_b2_id), ('period_id', '=', period_2_id), ('state', '=', 'enrolled'),
                ])
                self.assertEqual(len(b2_enrs), 1)
                self.assertFalse(env['tbu.class.section'].find_schedule_conflicts(b2_enrs.mapped('section_id')))

            # Scenario C1: Duplicate idempotency_key sent concurrently creates exactly 1 row
            sv_c1_id = student_ids[12]
            res_c1 = run_concurrent([
                lambda env: env['tbu.enrollment'].register_enrollment(
                    sv_c1_id, sec_c1_id, period=period_1_id, idempotency_key='CC-IDEMP-01',
                ).id
                for _ in range(4)
            ])
            outcomes_c1 = [status for status, _ in res_c1]
            returned_ids_c1 = {val for status, val in res_c1 if status == 'committed'}
            _logger.info('TC-ENR-11 Scenario C1 (idempotency) outcomes=%s ids=%s', outcomes_c1, returned_ids_c1)
            self.assertTrue(all(s == 'committed' for s in outcomes_c1), res_c1)
            self.assertEqual(len(returned_ids_c1), 1)

            with connection.cursor() as cr:
                env = make_env(cr)
                self.assertEqual(env['tbu.class.section'].browse(sec_c1_id).enrolled_count, 1)
                self.assertEqual(
                    env['tbu.enrollment'].search_count([('student_id', '=', sv_c1_id), ('section_id', '=', sec_c1_id)]),
                    1,
                )

            # Scenario C2: Simultaneous cross-swap (A->B) and (B->A) -> 0 deadlock
            res_c2 = run_concurrent([
                lambda env: env['tbu.enrollment'].swap_section(enr_swap_1_id, sec_swap_b_id).id,
                lambda env: env['tbu.enrollment'].swap_section(enr_swap_2_id, sec_swap_a_id).id,
            ])
            outcomes_c2 = [status for status, _ in res_c2]
            _logger.info('TC-ENR-11 Scenario C2 (cross-swap) outcomes=%s', outcomes_c2)
            self.assertNotIn('deadlock', outcomes_c2)
            self.assertEqual(outcomes_c2, ['committed', 'committed'])

            with connection.cursor() as cr:
                env = make_env(cr)
                self.assertEqual(env['tbu.class.section'].browse(sec_swap_a_id).enrolled_count, 1)
                self.assertEqual(env['tbu.class.section'].browse(sec_swap_b_id).enrolled_count, 1)
                self.assertEqual(env['tbu.enrollment'].browse(enr_swap_1_id).state, 'dropped')
                self.assertEqual(env['tbu.enrollment'].browse(enr_swap_2_id).state, 'dropped')

        finally:
            if ids_map:
                with connection.cursor() as cr:
                    cr.execute(
                        'DELETE FROM tbu_enrollment WHERE period_id = ANY(%s) OR section_id = ANY(%s)',
                        [ids_map['period_ids'], ids_map['section_ids']],
                    )
                    cr.execute(
                        "UPDATE tbu_class_section SET state = 'draft', enrolled_count = 0 WHERE id = ANY(%s)",
                        [ids_map['section_ids']],
                    )
                    cr.execute(
                        "UPDATE tbu_enrollment_period SET state = 'draft' WHERE id = ANY(%s)",
                        [ids_map['period_ids']],
                    )
                    cr.execute(
                        "UPDATE tbu_semester SET state = 'draft' WHERE id = ANY(%s)",
                        [ids_map['semester_ids']],
                    )
                    cr.execute(
                        "UPDATE tbu_academic_year SET state = 'draft' WHERE id = ANY(%s)",
                        [ids_map['year_ids']],
                    )
                    env = make_env(cr)
                    for model, key in (
                        ('tbu.class.schedule', 'schedule_ids'),
                        ('tbu.class.section', 'section_ids'),
                        ('tbu.enrollment.period', 'period_ids'),
                        ('tbu.student', 'student_ids'),
                        ('tbu.admin.class', 'admin_class_ids'),
                        ('tbu.major', 'major_ids'),
                        ('tbu.cohort', 'cohort_ids'),
                        ('tbu.department', 'dept_ids'),
                        ('tbu.course', 'course_ids'),
                        ('tbu.faculty', 'faculty_ids'),
                        ('tbu.time.slot', 'slot_ids'),
                        ('tbu.room', 'room_ids'),
                        ('tbu.semester', 'semester_ids'),
                        ('tbu.academic.year', 'year_ids'),
                        ('res.users', 'user_ids'),
                    ):
                        env[model].with_context(active_test=False).browse(ids_map[key]).exists().unlink()
                    commit_detached(cr)
