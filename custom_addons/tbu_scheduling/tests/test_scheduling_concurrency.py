import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from psycopg2.errors import SerializationFailure

from odoo import SUPERUSER_ID, api, sql_db
from odoo.exceptions import ValidationError
from odoo.orm.environments import Transaction
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

from .common import create_fixtures


_logger = logging.getLogger(__name__)


@tagged('post_install', '-at_install')
class TestSchedulingConcurrency(TransactionCase):

    @mute_logger('odoo.sql_db')
    def test_09_independent_transactions(self):
        """TC-SCH-09: fresh RR snapshots, persistent winners and ordered cross-resource locks."""
        dbname = self.env.cr.dbname
        self.assertTrue(dbname.startswith('tbu_test_'), 'Concurrency test requires a dedicated test DB')
        connection = sql_db.db_connect(dbname)
        prefix = f'SCH-RR-{uuid.uuid4().hex[:8]}'
        cleanup = []
        def make_env(cr, uid=SUPERUSER_ID):
            # The loader holds the registry lookup lock while running this suite.
            # Reuse that registry with a fresh Transaction and initialized caches.
            transaction = Transaction(self.registry)
            transaction._check_signaling(cr)
            cr.transaction = transaction
            return api.Environment(cr, uid, {})

        try:
            with connection.cursor() as cr:
                env = make_env(cr)
                user = new_test_user(env(context={'no_reset_password': True}), login=prefix,
                                     groups='tbu_base.group_tbu_academic_office')
                faculty, other, course, other_course, year, semesters, rooms, slots = create_fixtures(env, prefix, 2090)
                lecturer = env['tbu.lecturer'].create({
                    'lecturer_code': prefix, 'name': 'Giảng viên RR', 'faculty_id': faculty.id,
                })
                section_model = env['tbu.class.section'].with_user(user)
                sections = section_model.create([
                    {'code': f'{prefix}-{i}', 'name': f'Lớp RR {i}', 'course_id': course.id,
                     'semester_id': semesters[0].id}
                    for i in range(6)
                ])
                cleanup = [
                    (sections._name, sections.ids), (lecturer._name, lecturer.ids),
                    (slots._name, slots.ids), (rooms._name, rooms.ids), (semesters._name, semesters.ids),
                    (year._name, year.ids), (course._name, (course | other_course).ids),
                    (faculty._name, (faculty | other).ids), (user._name, user.ids),
                ]
                user_id, section_ids, room_ids, slot_id, lecturer_id = user.id, sections.ids, rooms.ids, slots[0].id, lecturer.id
                cr.commit()

            def slot(section_id, room_id, weekday, teacher=False):
                return {
                    'section_id': section_id, 'room_id': room_id, 'day_of_week': weekday, 'lecturer_id': teacher,
                    'start_slot_id': slot_id, 'end_slot_id': slot_id,
                    'start_date': '2090-01-15', 'end_date': '2090-04-15',
                }

            def compete(batches, retry=False):
                gate = Barrier(len(batches), timeout=15)

                def schedule(values):
                    for attempt in range(2 if retry else 1):
                        try:
                            with connection.cursor() as cr:
                                cr.execute("SET LOCAL lock_timeout = '10s'")
                                cr.execute('SELECT txid_current_snapshot()')
                                if not attempt:
                                    gate.wait()
                                env = make_env(cr, user_id)
                                env['tbu.class.schedule'].create(values)
                                cr.flush()
                                # Worker threads cannot call Transaction.reset() -> Registry(dbname)
                                # while the test loader thread holds Registry._lock across the suite.
                                transaction = cr.transaction
                                cr.transaction = None
                                try:
                                    cr.commit()
                                finally:
                                    transaction.clear()
                                    transaction._free_resources()
                                return 'committed'
                        except SerializationFailure:
                            if not retry or attempt:
                                return 'serialization'
                        except ValidationError:
                            return 'validation'
                    raise AssertionError('No scheduling outcome')

                with ThreadPoolExecutor(max_workers=len(batches)) as pool:
                    jobs = [pool.submit(schedule, batch) for batch in batches]
                    return [job.result(timeout=35) for job in jobs]

            def records_for(ids):
                with connection.cursor() as cr:
                    env = make_env(cr)
                    return env['tbu.class.schedule'].search_count([('section_id', 'in', ids)])

            for name, weekday, indexes, candidate_rooms, teacher in (
                ('room', '1', (0, 1), (room_ids[0], room_ids[0]), False),
                ('lecturer', '2', (2, 3), (room_ids[0], room_ids[1]), lecturer_id),
            ):
                ids = [section_ids[index] for index in indexes]
                outcomes = compete([[slot(section, room, weekday, teacher)]
                                    for section, room in zip(ids, candidate_rooms)])
                count = records_for(ids)
                _logger.info('TC-SCH-09 %s outcomes=%s persistent=%s', name, outcomes, count)
                self.assertEqual(outcomes.count('committed'), 1)
                self.assertTrue(set(outcomes) <= {'committed', 'serialization', 'validation'})
                self.assertEqual(count, 1)

            a, b = section_ids[-2:]
            crossed = compete([
                [slot(a, room_ids[0], '3'), slot(a, room_ids[1], '4', lecturer_id)],
                [slot(b, room_ids[1], '5', lecturer_id), slot(b, room_ids[0], '6')],
            ], retry=True)
            count = records_for([a, b])
            _logger.info('TC-SCH-09 crossed outcomes=%s persistent=%s', crossed, count)
            self.assertEqual(crossed, ['committed', 'committed'])
            self.assertEqual(count, 4)
        finally:
            if cleanup:
                with connection.cursor() as cr:
                    env = make_env(cr)
                    for model, ids in cleanup:
                        env[model].browse(ids).exists().unlink()
                    cr.commit()
