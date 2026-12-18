"""Load test & concurrency audit for TBU-UIS P07b (tbu_enrollment) on PostgreSQL.

Usage:
    D:\\coding\\Odoo_20\\python\\python.exe D:\\coding\\Odoo_20\\tests\\load\\load_test_enrollment.py --db tbu_test_load --cleanup
"""

import argparse
import logging
import math
import os
import re
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier

from psycopg2.errors import DeadlockDetected, SerializationFailure


DB_SAFETY_PATTERN = re.compile(r'^tbu_test_.+$')
REPO_ROOT = Path(__file__).resolve().parents[2]
ODOO_SERVER_DIR = REPO_ROOT / 'server'
CORE_ADDONS_DIR = ODOO_SERVER_DIR / 'odoo' / 'addons'
CUSTOM_ADDONS_DIR = REPO_ROOT / 'custom_addons'

if str(ODOO_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(ODOO_SERVER_DIR))

import odoo  # noqa: E402
from odoo import SUPERUSER_ID, api, fields  # noqa: E402
from odoo.exceptions import UserError, ValidationError  # noqa: E402
from odoo.modules.registry import Registry  # noqa: E402
from odoo.tools import config  # noqa: E402


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
)
_logger = logging.getLogger('tbu.load_test_enrollment')


def parse_args():
    parser = argparse.ArgumentParser(description='Load test TBU-UIS Enrollment (Gate R1)')
    parser.add_argument(
        '--config',
        default=str(REPO_ROOT / 'config' / 'odoo_test.conf'),
        help='Đường dẫn file cấu hình Odoo test',
    )
    parser.add_argument(
        '--db',
        default='tbu_test_load',
        help='Tên DB kiểm thử (BẮT BUỘC khớp ^tbu_test_.+)',
    )
    parser.add_argument('--students', type=int, default=60, help='Số sinh viên mô phỏng')
    parser.add_argument('--sections', type=int, default=12, help='Số lớp học phần mở đăng ký')
    parser.add_argument('--capacity', type=int, default=15, help='Sĩ số tối đa mỗi lớp thông thường')
    parser.add_argument('--workers', type=int, default=24, help='Số luồng đồng thời tối đa')
    parser.add_argument('--rounds', type=int, default=3, help='Số vòng bắn tải đồng thời')
    parser.add_argument('--cleanup', action='store_true', help='Dọn dữ liệu benchmark sau khi hậu kiểm')
    return parser.parse_args()


def percentile(sorted_values, pct):
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[low]
    weight = rank - low
    return sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight


def setup_fixtures(registry, prefix, num_students, num_sections, capacity):
    with registry.cursor() as cr:
        env = api.Environment(cr, SUPERUSER_ID, {})
        user_ctx = {'no_reset_password': True, 'mail_create_nosubscribe': True, 'mail_notrack': True}

        office = env['res.users'].with_context(**user_ctx).create({
            'name': f'Office Load {prefix}',
            'login': f'{prefix.lower()}_office',
            'email': f'{prefix.lower()}_office@tbu.test.local',
            'group_ids': [(6, 0, [env.ref('tbu_base.group_tbu_academic_office').id])],
        })

        student_group_id = env.ref('tbu_base.group_tbu_student').id
        student_users = env['res.users'].with_context(**user_ctx).create([
            {
                'name': f'Student Load {prefix} {idx:03d}',
                'login': f'{prefix.lower()}_sv_{idx:03d}',
                'email': f'{prefix.lower()}_sv_{idx:03d}@sv.tbu.test.local',
                'group_ids': [(6, 0, [student_group_id])],
            }
            for idx in range(num_students)
        ])

        school = env(user=office)
        faculty = school['tbu.faculty'].create({'code': f'{prefix}-F', 'name': f'Khoa Load {prefix}'})
        dept = school['tbu.department'].create({
            'code': f'{prefix}-D', 'name': f'Bộ môn Load {prefix}', 'faculty_id': faculty.id,
        })
        major = school['tbu.major'].create({
            'code': f'{prefix}-M', 'name': f'Ngành Load {prefix}', 'faculty_id': faculty.id, 'department_id': dept.id,
        })
        cohort = school['tbu.cohort'].create({
            'code': f'{prefix}-K', 'name': f'Khóa Load {prefix}', 'admission_year': 2026,
        })
        admin_class = school['tbu.admin.class'].create({
            'code': f'{prefix}-C', 'name': f'Lớp Load {prefix}', 'major_id': major.id, 'cohort_id': cohort.id,
        })

        latest_year = env['tbu.academic.year'].sudo().with_context(active_test=False).search(
            [], order='end_date desc', limit=1,
        )
        load_year = max(2095, (latest_year.end_date.year + 1) if latest_year and latest_year.end_date else 2095)

        year = school['tbu.academic.year'].create({
            'code': f'{prefix}-Y',
            'name': f'Năm học Load {prefix}',
            'start_date': f'{load_year}-01-01',
            'end_date': f'{load_year}-12-31',
        })
        year.action_open()

        semester = school['tbu.semester'].create({
            'code': f'{prefix}-HK1',
            'name': f'Học kỳ Load {prefix}',
            'academic_year_id': year.id,
            'sequence': 1,
            'start_date': f'{load_year}-01-01',
            'end_date': f'{load_year}-06-30',
        })
        semester.action_open()

        rooms = school['tbu.room'].create([
            {'code': f'{prefix}-R{i}', 'name': f'Phòng Load {i}', 'capacity': max(capacity + 10, 60)}
            for i in range(max(num_sections, 4))
        ])

        existing_slots = school['tbu.time.slot'].search([('active', '=', True)], order='start_minute asc, id asc')
        if len(existing_slots) >= 4:
            slots = existing_slots[:4]
            created_slot_ids = []
        else:
            latest_slot = env['tbu.time.slot'].sudo().with_context(active_test=False).search(
                [], order='period_number desc', limit=1,
            )
            slot_base = max(20951, (latest_slot.period_number if latest_slot else 0) + 1)
            max_end = max(existing_slots.mapped('end_minute'), default=419)
            base_min = max(420, max_end + 1)
            slots = school['tbu.time.slot'].create([
                {
                    'code': f'{prefix}-S{i}',
                    'name': f'Tiết Load {i}',
                    'period_number': slot_base + i,
                    'session': 'morning' if (base_min + i * 10) < 720 else 'afternoon',
                    'start_time': f'{(base_min + i * 10) // 60:02d}:{(base_min + i * 10) % 60:02d}',
                    'end_time': f'{(base_min + i * 10 + 9) // 60:02d}:{(base_min + i * 10 + 9) % 60:02d}',
                }
                for i in range(4)
            ])
            created_slot_ids = slots.ids

        # Create courses (3.0 credits each; max_credits = 12.0 -> max 4 courses per student)
        num_courses = max(num_sections, 6)
        courses = school['tbu.course'].create([
            {
                'code': f'{prefix}-HP{i:02d}',
                'name': f'Học phần Load {i:02d}',
                'credits': 3.0,
                'faculty_id': faculty.id,
            }
            for i in range(num_courses)
        ])

        now = fields.Datetime.now()
        period = school['tbu.enrollment.period'].create({
            'code': f'{prefix}-P1',
            'name': f'Đợt Load Test {prefix}',
            'semester_id': semester.id,
            'start_datetime': now - timedelta(days=1),
            'end_datetime': now + timedelta(days=7),
            'min_credits': 0.0,
            'max_credits': 12.0,
            'enforce_prerequisites': False,
            'allow_retake': True,
            'allow_cross_curriculum': True,
        })
        period.action_open()

        students = school['tbu.student'].create([
            {
                'student_code': f'{prefix}-SV{idx:03d}',
                'name': f'Sinh viên Load {idx:03d}',
                'cohort_id': cohort.id,
                'major_id': major.id,
                'admin_class_id': admin_class.id,
                'user_id': student_users[idx].id,
                'partner_id': student_users[idx].partner_id.id,
                'school_email': f'{prefix.lower()}-sv{idx:03d}@sv.tbu.edu.vn',
            }
            for idx in range(num_students)
        ])

        # Create sections:
        # - section[0]: small capacity (1 seat) for high-contention last-seat race
        # - section[1], section[2]: SAME day/slot to provoke time-conflict races
        # - remaining sections: distributed across weekdays/slots
        sections = school['tbu.class.section']
        for i in range(num_sections):
            if i == 0:
                sec_cap = 1
                day = '1'
                slot = slots[0]
            elif i in (1, 2):
                sec_cap = capacity
                day = '2'
                slot = slots[0]
            else:
                sec_cap = capacity
                day = str((i % 6) + 1)
                slot = slots[i % len(slots)]

            sec = school['tbu.class.section'].create({
                'code': f'{prefix}-SEC{i:02d}',
                'name': f'Lớp Load {i:02d}',
                'semester_id': semester.id,
                'course_id': courses[i].id,
                'max_capacity': sec_cap,
            })
            school['tbu.class.schedule'].create({
                'section_id': sec.id,
                'room_id': rooms[i % len(rooms)].id,
                'day_of_week': day,
                'start_slot_id': slot.id,
                'end_slot_id': slot.id,
                'start_date': f'{load_year}-01-15',
                'end_date': f'{load_year}-05-15',
            })
            sec.action_open()
            sections |= sec

        # Two dedicated swap sections with capacity >= 2 for cross-swap (A->B) & (B->A)
        swap_sec_a = school['tbu.class.section'].create({
            'code': f'{prefix}-SWA',
            'name': 'Lớp Swap A',
            'semester_id': semester.id,
            'course_id': courses[num_sections - 2].id if num_sections >= 2 else courses[0].id,
            'max_capacity': max(capacity, 4),
        })
        school['tbu.class.schedule'].create({
            'section_id': swap_sec_a.id,
            'room_id': rooms[0].id,
            'day_of_week': '6',
            'start_slot_id': slots[2].id,
            'end_slot_id': slots[2].id,
            'start_date': f'{load_year}-01-15',
            'end_date': f'{load_year}-05-15',
        })
        swap_sec_a.action_open()

        swap_sec_b = school['tbu.class.section'].create({
            'code': f'{prefix}-SWB',
            'name': 'Lớp Swap B',
            'semester_id': semester.id,
            'course_id': courses[num_sections - 1].id,
            'max_capacity': max(capacity, 4),
        })
        school['tbu.class.schedule'].create({
            'section_id': swap_sec_b.id,
            'room_id': rooms[1].id,
            'day_of_week': '6',
            'start_slot_id': slots[3].id,
            'end_slot_id': slots[3].id,
            'start_date': f'{load_year}-01-15',
            'end_date': f'{load_year}-05-15',
        })
        swap_sec_b.action_open()
        all_sections = sections | swap_sec_a | swap_sec_b

        cr.commit()
        return {
            'office_id': office.id,
            'period_id': period.id,
            'semester_id': semester.id,
            'year_id': year.id,
            'faculty_id': faculty.id,
            'dept_id': dept.id,
            'major_id': major.id,
            'cohort_id': cohort.id,
            'admin_class_id': admin_class.id,
            'room_ids': rooms.ids,
            'slot_ids': created_slot_ids,
            'course_ids': courses.ids,
            'student_pairs': list(zip(students.ids, student_users.ids)),
            'section_ids': sections.ids,
            'all_section_ids': all_sections.ids,
            'schedule_ids': all_sections.schedule_ids.ids,
            'swap_sec_a_id': swap_sec_a.id,
            'swap_sec_b_id': swap_sec_b.id,
            'user_ids': [office.id, *student_users.ids],
        }


def execute_task(registry, user_id, action_fn, barrier=None, max_retries=5):
    t0 = time.perf_counter()
    retries = 0
    for attempt in range(max_retries):
        try:
            with registry.cursor() as cr:
                cr.execute("SET LOCAL lock_timeout = '10s'")
                if attempt == 0 and barrier is not None:
                    barrier.wait()
                env = api.Environment(cr, user_id, {})
                result = action_fn(env)
                cr.commit()
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return ('committed', retries, elapsed_ms, result)
        except SerializationFailure:
            retries += 1
            if attempt + 1 >= max_retries:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return ('serialization_exhausted', retries, elapsed_ms, None)
        except DeadlockDetected:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return ('deadlock', retries, elapsed_ms, None)
        except (ValidationError, UserError) as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return ('business_rejected', retries, elapsed_ms, str(exc))
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return ('unexpected_error', retries, elapsed_ms, repr(exc))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return ('serialization_exhausted', retries, elapsed_ms, None)


def build_wave_tasks(fixture, round_idx):
    tasks = []
    pairs = fixture['student_pairs']
    sections = fixture['section_ids']
    period_id = fixture['period_id']

    # 1. Last-seat race on sections[0] (max_capacity=1) across first min(20, len) students
    contenders = pairs[:min(20, len(pairs))]
    for sid, uid in contenders:
        tasks.append((
            uid,
            lambda env, s=sid, sec=sections[0]: env['tbu.enrollment'].register_enrollment(s, sec, period=period_id).id,
        ))

    # 2. Over-credit & time-conflict burst per student
    for idx, (sid, uid) in enumerate(pairs):
        # Each student targets conflicting sections[1]/sections[2] + multiple other sections
        target_secs = [
            sections[1 if (idx % 2 == 0) else 2],
            sections[2 if (idx % 2 == 0) else 1],
        ]
        for offset in range(1, min(6, len(sections))):
            sec_id = sections[(idx + offset) % len(sections)]
            if sec_id not in target_secs:
                target_secs.append(sec_id)
        for sec_id in target_secs[:4]:
            tasks.append((
                uid,
                lambda env, s=sid, sec=sec_id: env['tbu.enrollment'].register_enrollment(s, sec, period=period_id).id,
            ))

    # 3. Duplicate idempotency_key storm (4 concurrent identical calls on 2 students)
    if len(sections) >= 4:
        for sid, uid in pairs[:2]:
            key = f'LOAD-IDEMP-R{round_idx}-{sid}'
            target_sec = sections[3]
            for _ in range(4):
                tasks.append((
                    uid,
                    lambda env, s=sid, sec=target_sec, k=key: env['tbu.enrollment'].register_enrollment(
                        s, sec, period=period_id, idempotency_key=k,
                    ).id,
                ))

    return tasks


def run_cross_swap_wave(registry, fixture, workers):
    pairs = fixture['student_pairs']
    if len(pairs) < 2:
        return []
    sv_a_id, uid_a = pairs[-2]
    sv_b_id, uid_b = pairs[-1]
    sec_a = fixture['swap_sec_a_id']
    sec_b = fixture['swap_sec_b_id']
    period_id = fixture['period_id']

    # Prepare clean pre-enrollments (drop any previous swap_sec enrollments of these 2 students first)
    with registry.cursor() as cr:
        env = api.Environment(cr, fixture['office_id'], {})
        Enrollment = env['tbu.enrollment']
        existing = Enrollment.search([
            ('student_id', 'in', [sv_a_id, sv_b_id]),
            ('state', '=', 'enrolled'),
        ])
        for enr in existing:
            enr.drop_enrollment(reason='Prepare swap wave', ignore_min_credits=True)
        enr_a = Enrollment.register_enrollment(sv_a_id, sec_a, period=period_id)
        enr_b = Enrollment.register_enrollment(sv_b_id, sec_b, period=period_id)
        enr_a_id, enr_b_id = enr_a.id, enr_b.id
        cr.commit()

    swap_tasks = [
        (uid_a, lambda env: env['tbu.enrollment'].swap_section(enr_a_id, sec_b).id),
        (uid_b, lambda env: env['tbu.enrollment'].swap_section(enr_b_id, sec_a).id),
    ]
    barrier = Barrier(len(swap_tasks), timeout=20)
    with ThreadPoolExecutor(max_workers=min(workers, len(swap_tasks))) as pool:
        futs = [pool.submit(execute_task, registry, uid, fn, barrier) for uid, fn in swap_tasks]
        return [f.result(timeout=60) for f in futs]


def audit_invariants(registry, fixture, deadlocks, unexpected_errors):
    with registry.cursor() as cr:
        env = api.Environment(cr, SUPERUSER_ID, {})
        all_sec_ids = fixture['all_section_ids']
        student_ids = [sid for sid, _ in fixture['student_pairs']]
        period = env['tbu.enrollment.period'].browse(fixture['period_id'])

        # 1. Zero oversell & exact enrolled_count consistency
        cr.execute(
            """
            SELECT s.id, s.code, s.enrolled_count, s.max_capacity,
                   COUNT(e.id) FILTER (WHERE e.state = 'enrolled') AS actual_enrolled
              FROM tbu_class_section s
              LEFT JOIN tbu_enrollment e ON e.section_id = s.id
             WHERE s.id = ANY(%s)
             GROUP BY s.id, s.code, s.enrolled_count, s.max_capacity
            """,
            [all_sec_ids],
        )
        oversell_violations = []
        for sec_id, code, enrolled_count, max_cap, actual in cr.fetchall():
            if enrolled_count > max_cap or enrolled_count != actual:
                oversell_violations.append((sec_id, code, enrolled_count, max_cap, actual))

        # 2. Zero over-credit
        cr.execute(
            """
            SELECT student_id, COALESCE(SUM(credits_snapshot), 0)
              FROM tbu_enrollment
             WHERE student_id = ANY(%s)
               AND period_id = %s
               AND state = 'enrolled'
             GROUP BY student_id
            HAVING COALESCE(SUM(credits_snapshot), 0) > %s + 0.0001
            """,
            [student_ids, period.id, period.max_credits],
        )
        over_credit_violations = cr.fetchall()

        # 3. Zero duplicate enrollments (section, course, idempotency_key)
        cr.execute(
            """
            SELECT student_id, section_id, COUNT(*)
              FROM tbu_enrollment
             WHERE student_id = ANY(%s) AND state = 'enrolled'
             GROUP BY student_id, section_id
            HAVING COUNT(*) > 1
            """,
            [student_ids],
        )
        dup_section = cr.fetchall()

        cr.execute(
            """
            SELECT student_id, semester_id, course_id, COUNT(*)
              FROM tbu_enrollment
             WHERE student_id = ANY(%s) AND state = 'enrolled'
             GROUP BY student_id, semester_id, course_id
            HAVING COUNT(*) > 1
            """,
            [student_ids],
        )
        dup_course = cr.fetchall()

        cr.execute(
            """
            SELECT student_id, semester_id, idempotency_key, COUNT(*)
              FROM tbu_enrollment
             WHERE student_id = ANY(%s)
               AND idempotency_key IS NOT NULL
               AND idempotency_key <> ''
             GROUP BY student_id, semester_id, idempotency_key
            HAVING COUNT(*) > 1
            """,
            [student_ids],
        )
        dup_idemp = cr.fetchall()

        # 4. Zero schedule conflicts per student
        schedule_conflicts = []
        Enrollment = env['tbu.enrollment']
        Section = env['tbu.class.section']
        for sid in student_ids:
            enrolled_secs = Enrollment.search([
                ('student_id', '=', sid),
                ('semester_id', '=', fixture['semester_id']),
                ('state', '=', 'enrolled'),
            ]).mapped('section_id')
            if len(enrolled_secs) > 1:
                conflicts = Section.find_schedule_conflicts(enrolled_secs)
                if conflicts:
                    schedule_conflicts.append((sid, conflicts))

        return {
            'oversell_violations': oversell_violations,
            'over_credit_violations': over_credit_violations,
            'dup_enrollments': dup_section + dup_course + dup_idemp,
            'schedule_conflicts': schedule_conflicts,
            'deadlocks': deadlocks,
            'unexpected_errors': unexpected_errors,
        }


def cleanup_fixtures(registry, fixture):
    with registry.cursor() as cr:
        student_ids = [sid for sid, _ in fixture['student_pairs']]
        cr.execute(
            'DELETE FROM tbu_enrollment WHERE period_id = %s OR section_id = ANY(%s)',
            [fixture['period_id'], fixture['all_section_ids']],
        )
        cr.execute(
            'UPDATE tbu_student SET user_id = NULL WHERE id = ANY(%s)',
            [student_ids],
        )
        cr.execute(
            "UPDATE tbu_class_section SET state = 'draft', enrolled_count = 0 WHERE id = ANY(%s)",
            [fixture['all_section_ids']],
        )
        cr.execute(
            "UPDATE tbu_enrollment_period SET state = 'draft' WHERE id = %s",
            [fixture['period_id']],
        )
        cr.execute(
            "UPDATE tbu_semester SET state = 'draft' WHERE id = %s",
            [fixture['semester_id']],
        )
        cr.execute(
            "UPDATE tbu_academic_year SET state = 'draft' WHERE id = %s",
            [fixture['year_id']],
        )
        env = api.Environment(cr, SUPERUSER_ID, {})
        cleanup_steps = [
            ('tbu.class.schedule', fixture['schedule_ids']),
            ('tbu.class.section', fixture['all_section_ids']),
            ('tbu.enrollment.period', [fixture['period_id']]),
            ('tbu.student', student_ids),
            ('tbu.admin.class', [fixture['admin_class_id']]),
            ('tbu.major', [fixture['major_id']]),
            ('tbu.cohort', [fixture['cohort_id']]),
            ('tbu.department', [fixture['dept_id']]),
            ('tbu.course', fixture['course_ids']),
            ('tbu.faculty', [fixture['faculty_id']]),
            ('tbu.time.slot', fixture['slot_ids']),
            ('tbu.room', fixture['room_ids']),
            ('tbu.semester', [fixture['semester_id']]),
            ('tbu.academic.year', [fixture['year_id']]),
            ('res.users', fixture['user_ids']),
        ]
        for model, ids in cleanup_steps:
            if ids:
                env[model].with_context(active_test=False).browse(ids).exists().unlink()
        cr.commit()


def main():
    args = parse_args()
    if not DB_SAFETY_PATTERN.fullmatch(args.db or ''):
        print(
            f"[BLOCKED] Tên DB '{args.db}' KHÔNG hợp lệ! Bắt buộc phải khớp '^tbu_test_.+' (ví dụ: tbu_test_load).",
            file=sys.stderr,
        )
        sys.exit(1)

    if not os.path.isfile(args.config):
        print(f"[ERROR] Không tìm thấy file cấu hình: {args.config}", file=sys.stderr)
        sys.exit(1)

    addons_path = f'{CORE_ADDONS_DIR},{CUSTOM_ADDONS_DIR}'
    config.parse_config(['-c', args.config, '--addons-path', addons_path, '-d', args.db], setup_logging=False)
    registry = Registry(args.db)

    prefix = f'LOAD-{uuid.uuid4().hex[:6].upper()}'
    _logger.info(
        'Khởi tạo fixture %s trên DB %s (students=%d, sections=%d, capacity=%d, workers=%d, rounds=%d)',
        prefix, args.db, args.students, args.sections, args.capacity, args.workers, args.rounds,
    )
    fixture = setup_fixtures(registry, prefix, args.students, args.sections, args.capacity)

    all_results = []
    t_start = time.perf_counter()
    try:
        for round_idx in range(1, args.rounds + 1):
            tasks = build_wave_tasks(fixture, round_idx)
            batch_size = min(args.workers, len(tasks))
            with ThreadPoolExecutor(max_workers=batch_size) as pool:
                for offset in range(0, len(tasks), batch_size):
                    chunk = tasks[offset:offset + batch_size]
                    barrier = Barrier(len(chunk), timeout=20)
                    futs = [
                        pool.submit(execute_task, registry, uid, fn, barrier)
                        for uid, fn in chunk
                    ]
                    all_results.extend(f.result(timeout=60) for f in futs)

            swap_results = run_cross_swap_wave(registry, fixture, args.workers)
            all_results.extend(swap_results)

        total_elapsed = max(time.perf_counter() - t_start, 1e-6)
        latencies = sorted(item[2] for item in all_results)
        committed_success = sum(1 for item in all_results if item[0] == 'committed')
        business_rejected = sum(1 for item in all_results if item[0] == 'business_rejected')
        serialization_retries = sum(item[1] for item in all_results)
        serialization_exhausted = sum(1 for item in all_results if item[0] == 'serialization_exhausted')
        deadlocks = sum(1 for item in all_results if item[0] == 'deadlock')
        unexpected_errors = [item[3] for item in all_results if item[0] == 'unexpected_error']

        audit = audit_invariants(registry, fixture, deadlocks, len(unexpected_errors))

        print('\n=== TBU-UIS ENROLLMENT LOAD TEST REPORT (GATE R1) ===')
        print(f'db                     : {args.db}')
        print(f'run_prefix             : {prefix}')
        print(f'total_requests         : {len(all_results)}')
        print(f'committed_success      : {committed_success}')
        print(f'business_rejected      : {business_rejected}')
        print(f'serialization_retries  : {serialization_retries}')
        print(f'serialization_exhausted: {serialization_exhausted}')
        print(f'deadlocks              : {deadlocks}')
        print(f'unexpected_errors      : {len(unexpected_errors)}')
        print(f'elapsed_seconds        : {total_elapsed:.3f}')
        print(f'throughput_rps         : {len(all_results) / total_elapsed:.2f}')
        print(f'latency_p50_ms         : {percentile(latencies, 50):.2f}')
        print(f'latency_p95_ms         : {percentile(latencies, 95):.2f}')
        print(f'latency_max_ms         : {max(latencies) if latencies else 0.0:.2f}')
        print('--- INVARIANT AUDIT ---')
        print(f"oversell_violations    : {len(audit['oversell_violations'])}")
        print(f"over_credit_violations : {len(audit['over_credit_violations'])}")
        print(f"dup_enrollments        : {len(audit['dup_enrollments'])}")
        print(f"schedule_conflicts     : {len(audit['schedule_conflicts'])}")
        print(f"deadlocks              : {audit['deadlocks']}")

        if unexpected_errors:
            print('--- UNEXPECTED ERRORS (SAMPLE) ---')
            for err in unexpected_errors[:5]:
                print(err)

        passed = (
            not audit['oversell_violations']
            and not audit['over_credit_violations']
            and not audit['dup_enrollments']
            and not audit['schedule_conflicts']
            and audit['deadlocks'] == 0
            and audit['unexpected_errors'] == 0
        )
        print(f"GATE_R1_LOAD_AUDIT     : {'PASS' if passed else 'FAIL'}")
        if not passed:
            sys.exit(2)
    finally:
        if args.cleanup:
            _logger.info('Đang dọn dữ liệu benchmark %s...', prefix)
            cleanup_fixtures(registry, fixture)


if __name__ == '__main__':
    main()
