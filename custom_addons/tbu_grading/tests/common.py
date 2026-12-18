from datetime import timedelta
from types import SimpleNamespace

from odoo import Command, fields
from odoo.tests import TransactionCase, new_test_user


DEFAULT_PASSWORD = 'tbu-grading-test'


def _next_slot_period_base(env, preferred_base):
    latest = env['tbu.time.slot'].sudo().with_context(active_test=False).search(
        [], order='period_number desc', limit=1,
    )
    existing_max = latest.period_number if latest else 0
    return max(preferred_base, existing_max + 1)


def build_qc_strict_vals(code='QC-STRICT', name='Quy chế Điểm liệt CK (Test)'):
    """Trả về dict tạo quy chế biến thể có điểm liệt cuối kỳ min_final_score=3.0."""
    return {
        'code': code,
        'name': name,
        'effective_from_date': '2021-01-01',
        'score_rounding_decimals': 1,
        'gpa_rounding_decimals': 2,
        'rounding_mode': 'half_up',
        'min_final_score': 3.0,
        'final_fail_behavior': 'keep_weighted',
        'absent_behavior': 'zero_final',
        'banned_behavior': 'force_zero_total',
        'retake_rule': 'highest',
        'exempt_letter_grade': 'M',
        'component_ids': [
            Command.create({'sequence': 10, 'code': 'CC', 'name': 'Chuyên cần', 'weight': 10.0, 'is_final_exam': False}),
            Command.create({'sequence': 20, 'code': 'GK', 'name': 'Giữa kỳ', 'weight': 30.0, 'is_final_exam': False}),
            Command.create({'sequence': 30, 'code': 'CK', 'name': 'Thi cuối kỳ', 'weight': 60.0, 'is_final_exam': True}),
        ],
        'scale_line_ids': [
            Command.create({'sequence': 10, 'min_score_10': 8.5, 'max_score_10': 10.0, 'letter_grade': 'A', 'score_4': 4.0, 'is_passed': True}),
            Command.create({'sequence': 20, 'min_score_10': 8.0, 'max_score_10': 8.4, 'letter_grade': 'B+', 'score_4': 3.5, 'is_passed': True}),
            Command.create({'sequence': 30, 'min_score_10': 7.0, 'max_score_10': 7.9, 'letter_grade': 'B', 'score_4': 3.0, 'is_passed': True}),
            Command.create({'sequence': 40, 'min_score_10': 6.5, 'max_score_10': 6.9, 'letter_grade': 'C+', 'score_4': 2.5, 'is_passed': True}),
            Command.create({'sequence': 50, 'min_score_10': 5.5, 'max_score_10': 6.4, 'letter_grade': 'C', 'score_4': 2.0, 'is_passed': True}),
            Command.create({'sequence': 60, 'min_score_10': 5.0, 'max_score_10': 5.4, 'letter_grade': 'D+', 'score_4': 1.5, 'is_passed': True}),
            Command.create({'sequence': 70, 'min_score_10': 4.0, 'max_score_10': 4.9, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True}),
            Command.create({'sequence': 80, 'min_score_10': 0.0, 'max_score_10': 3.9, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False}),
        ],
        'classification_line_ids': [
            Command.create({'sequence': 10, 'code': 'XS', 'name': 'Xuất sắc', 'min_gpa': 3.60, 'max_gpa': 4.00}),
            Command.create({'sequence': 20, 'code': 'G', 'name': 'Giỏi', 'min_gpa': 3.20, 'max_gpa': 3.59}),
            Command.create({'sequence': 30, 'code': 'K', 'name': 'Khá', 'min_gpa': 2.50, 'max_gpa': 3.19}),
            Command.create({'sequence': 40, 'code': 'TB', 'name': 'Trung bình', 'min_gpa': 2.00, 'max_gpa': 2.49}),
            Command.create({'sequence': 50, 'code': 'Y', 'name': 'Yếu', 'min_gpa': 1.00, 'max_gpa': 1.99}),
            Command.create({'sequence': 60, 'code': 'KEM', 'name': 'Kém', 'min_gpa': 0.00, 'max_gpa': 0.99}),
        ],
    }


def build_qc_alt_vals(code='QC-ALT', name='Quy chế Biến thể 20/30/50 (Test)', cohort_ids=None, effective_from_date='2026-01-01'):
    """Trả về dict tạo quy chế biến thể 20/30/50, có A+ >= 9.0 và retake_rule='latest'."""
    vals = {
        'code': code,
        'name': name,
        'effective_from_date': effective_from_date,
        'score_rounding_decimals': 1,
        'gpa_rounding_decimals': 2,
        'rounding_mode': 'half_up',
        'min_final_score': False,
        'final_fail_behavior': 'keep_weighted',
        'absent_behavior': 'zero_final',
        'banned_behavior': 'force_zero_total',
        'retake_rule': 'latest',
        'exempt_letter_grade': 'M',
        'component_ids': [
            Command.create({'sequence': 10, 'code': 'CC', 'name': 'Chuyên cần', 'weight': 20.0, 'is_final_exam': False}),
            Command.create({'sequence': 20, 'code': 'GK', 'name': 'Giữa kỳ', 'weight': 30.0, 'is_final_exam': False}),
            Command.create({'sequence': 30, 'code': 'CK', 'name': 'Thi cuối kỳ', 'weight': 50.0, 'is_final_exam': True}),
        ],
        'scale_line_ids': [
            Command.create({'sequence': 5, 'min_score_10': 9.0, 'max_score_10': 10.0, 'letter_grade': 'A+', 'score_4': 4.0, 'is_passed': True}),
            Command.create({'sequence': 10, 'min_score_10': 8.5, 'max_score_10': 8.9, 'letter_grade': 'A', 'score_4': 4.0, 'is_passed': True}),
            Command.create({'sequence': 20, 'min_score_10': 8.0, 'max_score_10': 8.4, 'letter_grade': 'B+', 'score_4': 3.5, 'is_passed': True}),
            Command.create({'sequence': 30, 'min_score_10': 7.0, 'max_score_10': 7.9, 'letter_grade': 'B', 'score_4': 3.0, 'is_passed': True}),
            Command.create({'sequence': 40, 'min_score_10': 6.5, 'max_score_10': 6.9, 'letter_grade': 'C+', 'score_4': 2.5, 'is_passed': True}),
            Command.create({'sequence': 50, 'min_score_10': 5.5, 'max_score_10': 6.4, 'letter_grade': 'C', 'score_4': 2.0, 'is_passed': True}),
            Command.create({'sequence': 60, 'min_score_10': 5.0, 'max_score_10': 5.4, 'letter_grade': 'D+', 'score_4': 1.5, 'is_passed': True}),
            Command.create({'sequence': 70, 'min_score_10': 4.0, 'max_score_10': 4.9, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True}),
            Command.create({'sequence': 80, 'min_score_10': 0.0, 'max_score_10': 3.9, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False}),
        ],
        'classification_line_ids': [
            Command.create({'sequence': 10, 'code': 'XS', 'name': 'Xuất sắc', 'min_gpa': 3.60, 'max_gpa': 4.00}),
            Command.create({'sequence': 20, 'code': 'G', 'name': 'Giỏi', 'min_gpa': 3.20, 'max_gpa': 3.59}),
            Command.create({'sequence': 30, 'code': 'K', 'name': 'Khá', 'min_gpa': 2.50, 'max_gpa': 3.19}),
            Command.create({'sequence': 40, 'code': 'TB', 'name': 'Trung bình', 'min_gpa': 2.00, 'max_gpa': 2.49}),
            Command.create({'sequence': 50, 'code': 'Y', 'name': 'Yếu', 'min_gpa': 1.00, 'max_gpa': 1.99}),
            Command.create({'sequence': 60, 'code': 'KEM', 'name': 'Kém', 'min_gpa': 0.00, 'max_gpa': 0.99}),
        ],
    }
    if cohort_ids:
        vals['cohort_ids'] = [Command.set(cohort_ids)]
    return vals


def create_grading_fixtures(
    env,
    prefix='GRD',
    year=2021,
    year_k26=2026,
    password=DEFAULT_PASSWORD,
):
    """Tạo bộ dữ liệu chuẩn độc lập cho các bài kiểm thử tbu_grading."""
    user_ctx = {'no_reset_password': True, 'mail_create_nosubscribe': True, 'mail_notrack': True}

    def _mk_user(suffix, group):
        return new_test_user(
            env,
            login=f'{prefix.lower()}_{suffix}',
            password=password,
            groups=group,
            context=user_ctx,
        )

    office = _mk_user('office', 'tbu_base.group_tbu_academic_office')
    admin = _mk_user('admin', 'tbu_base.group_tbu_sys_admin')
    leader = _mk_user('leader', 'tbu_base.group_tbu_faculty_leader')
    accountant = _mk_user('accountant', 'tbu_base.group_tbu_accountant')
    lecturer_user_a = _mk_user('lecturer_a', 'tbu_base.group_tbu_lecturer')
    lecturer_user_b = _mk_user('lecturer_b', 'tbu_base.group_tbu_lecturer')
    student_user_a = _mk_user('student_a', 'tbu_base.group_tbu_student')
    student_user_b = _mk_user('student_b', 'tbu_base.group_tbu_student')
    internal = _mk_user('internal', 'base.group_user')
    portal = _mk_user('portal', 'base.group_portal')

    school = env(user=office)
    faculty_a = school['tbu.faculty'].create({'code': f'{prefix}-FA', 'name': f'Khoa Công nghệ ({prefix})'})
    faculty_b = school['tbu.faculty'].create({'code': f'{prefix}-FB', 'name': f'Khoa Kinh tế ({prefix})'})
    leader.with_user(admin).write({'tbu_faculty_ids': [Command.set(faculty_a.ids)]})

    dept_a = school['tbu.department'].create({
        'code': f'{prefix}-DA', 'name': f'Bộ môn A ({prefix})', 'faculty_id': faculty_a.id,
    })
    dept_b = school['tbu.department'].create({
        'code': f'{prefix}-DB', 'name': f'Bộ môn B ({prefix})', 'faculty_id': faculty_b.id,
    })
    major_a = school['tbu.major'].create({
        'code': f'{prefix}-MA', 'name': f'Ngành CNTT ({prefix})', 'faculty_id': faculty_a.id, 'department_id': dept_a.id,
    })
    major_b = school['tbu.major'].create({
        'code': f'{prefix}-MB', 'name': f'Ngành QTKD ({prefix})', 'faculty_id': faculty_b.id, 'department_id': dept_b.id,
    })

    cohort_k21 = school['tbu.cohort'].create({
        'code': f'{prefix}-K21', 'name': f'Khóa K21 ({prefix})', 'admission_year': 2021,
    })
    cohort_k26 = school['tbu.cohort'].create({
        'code': f'{prefix}-K26', 'name': f'Khóa K26 ({prefix})', 'admission_year': 2026,
    })

    admin_class_a = school['tbu.admin.class'].create({
        'code': f'{prefix}-CA', 'name': f'Lớp K21-A ({prefix})', 'major_id': major_a.id, 'cohort_id': cohort_k21.id,
    })
    admin_class_b = school['tbu.admin.class'].create({
        'code': f'{prefix}-CB', 'name': f'Lớp K21-B ({prefix})', 'major_id': major_b.id, 'cohort_id': cohort_k21.id,
    })
    admin_class_k26 = school['tbu.admin.class'].create({
        'code': f'{prefix}-CK26', 'name': f'Lớp K26-A ({prefix})', 'major_id': major_a.id, 'cohort_id': cohort_k26.id,
    })

    academic_year = school['tbu.academic.year'].create({
        'code': f'{prefix}-Y{year}',
        'name': f'Năm học {year}-{year + 1}',
        'start_date': f'{year}-01-01',
        'end_date': f'{year}-12-31',
    })
    academic_year.action_open()

    sem1 = school['tbu.semester'].create({
        'code': f'{prefix}-HK1',
        'name': f'Học kỳ 1 ({prefix})',
        'academic_year_id': academic_year.id,
        'sequence': 1,
        'semester_type': 'regular',
        'start_date': f'{year}-01-01',
        'end_date': f'{year}-04-30',
    })
    sem1.action_open()

    sem2 = school['tbu.semester'].create({
        'code': f'{prefix}-HK2',
        'name': f'Học kỳ 2 ({prefix})',
        'academic_year_id': academic_year.id,
        'sequence': 2,
        'semester_type': 'regular',
        'start_date': f'{year}-05-01',
        'end_date': f'{year}-08-31',
    })
    sem2.action_open()

    sem_summer = school['tbu.semester'].create({
        'code': f'{prefix}-HKH',
        'name': f'Học kỳ Hè ({prefix})',
        'academic_year_id': academic_year.id,
        'sequence': 3,
        'semester_type': 'summer',
        'start_date': f'{year}-09-01',
        'end_date': f'{year}-12-31',
    })
    sem_summer.action_open()

    academic_year_k26 = school['tbu.academic.year'].create({
        'code': f'{prefix}-Y{year_k26}',
        'name': f'Năm học {year_k26}-{year_k26 + 1}',
        'start_date': f'{year_k26}-01-01',
        'end_date': f'{year_k26}-12-31',
    })
    academic_year_k26.action_open()

    sem_k26 = school['tbu.semester'].create({
        'code': f'{prefix}-K26-HK1',
        'name': f'Học kỳ 1 K26 ({prefix})',
        'academic_year_id': academic_year_k26.id,
        'sequence': 1,
        'semester_type': 'regular',
        'start_date': f'{year_k26}-01-01',
        'end_date': f'{year_k26}-05-31',
    })
    sem_k26.action_open()

    room_1, room_2 = school['tbu.room'].create([
        {'code': f'{prefix}-R1', 'name': f'Phòng 1 ({prefix})', 'capacity': 80},
        {'code': f'{prefix}-R2', 'name': f'Phòng 2 ({prefix})', 'capacity': 80},
    ])

    slot_base = _next_slot_period_base(env, year * 10 + 1)
    slot_1, slot_2, slot_3, slot_4, slot_5, slot_6 = school['tbu.time.slot'].create([
        {
            'code': f'{prefix}-S1', 'name': 'Tiết 1', 'period_number': slot_base,
            'session': 'morning', 'start_time': '07:00', 'end_time': '07:50',
        },
        {
            'code': f'{prefix}-S2', 'name': 'Tiết 2', 'period_number': slot_base + 1,
            'session': 'morning', 'start_time': '07:50', 'end_time': '08:40',
        },
        {
            'code': f'{prefix}-S3', 'name': 'Tiết 3', 'period_number': slot_base + 2,
            'session': 'morning', 'start_time': '09:00', 'end_time': '09:50',
        },
        {
            'code': f'{prefix}-S4', 'name': 'Tiết 4', 'period_number': slot_base + 3,
            'session': 'morning', 'start_time': '10:00', 'end_time': '10:50',
        },
        {
            'code': f'{prefix}-S5', 'name': 'Tiết 5', 'period_number': slot_base + 4,
            'session': 'morning', 'start_time': '11:00', 'end_time': '11:50',
        },
        {
            'code': f'{prefix}-S6', 'name': 'Tiết 6', 'period_number': slot_base + 5,
            'session': 'afternoon', 'start_time': '13:00', 'end_time': '13:50',
        },
    ])

    course_3a = school['tbu.course'].create({
        'code': f'{prefix}-C3A', 'name': 'Lập trình Cơ bản', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_3b = school['tbu.course'].create({
        'code': f'{prefix}-C3B', 'name': 'Cấu trúc Dữ liệu', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_4 = school['tbu.course'].create({
        'code': f'{prefix}-C4', 'name': 'Cơ sở Dữ liệu', 'credits': 4.0, 'faculty_id': faculty_a.id,
    })
    course_2 = school['tbu.course'].create({
        'code': f'{prefix}-C2', 'name': 'Kỹ năng Nghề nghiệp', 'credits': 2.0, 'faculty_id': faculty_a.id,
    })
    course_gdtc = school['tbu.course'].create({
        'code': f'{prefix}-GDTC', 'name': 'Giáo dục Thể chất 1', 'credits': 2.0,
        'faculty_id': faculty_a.id, 'exclude_from_gpa': True,
    })
    course_shared = school['tbu.course'].create({
        'code': f'{prefix}-SHARED', 'name': 'Tiếng Anh Học phần Chung', 'credits': 3.0,
        'faculty_id': faculty_a.id, 'is_shared': True,
    })
    course_fb = school['tbu.course'].create({
        'code': f'{prefix}-CFB', 'name': 'Kinh tế Vi mô', 'credits': 3.0, 'faculty_id': faculty_b.id,
    })

    lecturer_a, lecturer_b = school['tbu.lecturer'].create([
        {
            'lecturer_code': f'{prefix}-GV-A',
            'name': f'Giảng viên A ({prefix})',
            'faculty_id': faculty_a.id,
            'department_id': dept_a.id,
            'degree': 'doctor',
            'lecturer_type': 'full_time',
            'work_email': f'{prefix.lower()}-gva@tbu.edu.vn',
            'user_id': lecturer_user_a.id,
        },
        {
            'lecturer_code': f'{prefix}-GV-B',
            'name': f'Giảng viên B ({prefix})',
            'faculty_id': faculty_b.id,
            'department_id': dept_b.id,
            'degree': 'master',
            'lecturer_type': 'full_time',
            'work_email': f'{prefix.lower()}-gvb@tbu.edu.vn',
            'user_id': lecturer_user_b.id,
        },
    ])

    student_a, student_b, student_k26 = school['tbu.student'].create([
        {
            'student_code': f'{prefix}-SV-A',
            'name': f'Nguyễn Văn An ({prefix})',
            'cohort_id': cohort_k21.id,
            'major_id': major_a.id,
            'admin_class_id': admin_class_a.id,
            'school_email': f'{prefix.lower()}-sva@sv.tbu.edu.vn',
            'user_id': student_user_a.id,
            'partner_id': student_user_a.partner_id.id,
        },
        {
            'student_code': f'{prefix}-SV-B',
            'name': f'Trần Thị Bình ({prefix})',
            'cohort_id': cohort_k21.id,
            'major_id': major_b.id,
            'admin_class_id': admin_class_b.id,
            'school_email': f'{prefix.lower()}-svb@sv.tbu.edu.vn',
            'user_id': student_user_b.id,
            'partner_id': student_user_b.partner_id.id,
        },
        {
            'student_code': f'{prefix}-SV-K26',
            'name': f'Lê Minh Khôi ({prefix})',
            'cohort_id': cohort_k26.id,
            'major_id': major_a.id,
            'admin_class_id': admin_class_k26.id,
            'school_email': f'{prefix.lower()}-svk26@sv.tbu.edu.vn',
        },
    ])

    now = fields.Datetime.now()

    def _mk_period(p_code, semester):
        p = school['tbu.enrollment.period'].create({
            'code': p_code,
            'name': f'Đợt ĐKTC {p_code}',
            'semester_id': semester.id,
            'start_datetime': now - timedelta(days=2),
            'end_datetime': now + timedelta(days=14),
            'min_credits': 0.0,
            'max_credits': 100.0,
            'enforce_prerequisites': False,
            'allow_retake': True,
            'allow_cross_curriculum': True,
        })
        p.action_open()
        return p

    period_sem1 = _mk_period(f'{prefix}-PER-1', sem1)
    period_sem2 = _mk_period(f'{prefix}-PER-2', sem2)
    period_sem_summer = _mk_period(f'{prefix}-PER-H', sem_summer)
    period_sem_k26 = _mk_period(f'{prefix}-PER-K26', sem_k26)

    def _mk_section(code, course, semester, lecturer, day='1', slot=None, room=None, open_section=True):
        sec = school['tbu.class.section'].create({
            'code': code,
            'name': f'Lớp {code}',
            'semester_id': semester.id,
            'course_id': course.id,
            'max_capacity': 60,
            'lecturer_id': lecturer.id,
        })
        school['tbu.class.schedule'].create({
            'section_id': sec.id,
            'room_id': (room or room_1).id,
            'day_of_week': day,
            'start_slot_id': (slot or slot_1).id,
            'end_slot_id': (slot or slot_1).id,
            'start_date': semester.start_date,
            'end_date': semester.end_date,
        })
        if open_section:
            sec.action_open()
        return sec

    sec_a = _mk_section(f'{prefix}-SEC-A', course_3a, sem1, lecturer_a, day='1', slot=slot_1, room=room_1)
    sec_shared = _mk_section(f'{prefix}-SEC-SH', course_shared, sem1, lecturer_a, day='2', slot=slot_2, room=room_1)
    sec_b = _mk_section(f'{prefix}-SEC-B', course_fb, sem1, lecturer_b, day='3', slot=slot_1, room=room_2)
    sec_k26 = _mk_section(f'{prefix}-SEC-K26', course_3a, sem_k26, lecturer_a, day='4', slot=slot_1, room=room_1)

    enr_a = school['tbu.enrollment'].register_enrollment(student_a, sec_a, period=period_sem1, idempotency_key=f'{prefix}-EA')
    enr_a_shared = school['tbu.enrollment'].register_enrollment(student_a, sec_shared, period=period_sem1, idempotency_key=f'{prefix}-EASH')
    enr_b_shared = school['tbu.enrollment'].register_enrollment(student_b, sec_shared, period=period_sem1, idempotency_key=f'{prefix}-EBSH')
    enr_b = school['tbu.enrollment'].register_enrollment(student_b, sec_b, period=period_sem1, idempotency_key=f'{prefix}-EB')
    enr_k26 = school['tbu.enrollment'].register_enrollment(student_k26, sec_k26, period=period_sem_k26, idempotency_key=f'{prefix}-EK26')

    policy_qc_2021 = env.ref('tbu_grading.policy_qc_2021')

    return SimpleNamespace(
        prefix=prefix,
        year=year,
        year_k26=year_k26,
        password=password,
        office=office,
        admin=admin,
        leader=leader,
        accountant=accountant,
        lecturer_user_a=lecturer_user_a,
        lecturer_user_b=lecturer_user_b,
        student_user_a=student_user_a,
        student_user_b=student_user_b,
        internal=internal,
        portal=portal,
        faculty_a=faculty_a,
        faculty_b=faculty_b,
        dept_a=dept_a,
        dept_b=dept_b,
        major_a=major_a,
        major_b=major_b,
        cohort_k21=cohort_k21,
        cohort_k26=cohort_k26,
        admin_class_a=admin_class_a,
        admin_class_b=admin_class_b,
        admin_class_k26=admin_class_k26,
        academic_year=academic_year,
        academic_year_k26=academic_year_k26,
        sem1=sem1,
        sem2=sem2,
        sem_summer=sem_summer,
        sem_k26=sem_k26,
        room_1=room_1,
        room_2=room_2,
        slot_1=slot_1,
        slot_2=slot_2,
        slot_3=slot_3,
        slot_4=slot_4,
        slot_5=slot_5,
        slot_6=slot_6,
        course_3a=course_3a,
        course_3b=course_3b,
        course_4=course_4,
        course_2=course_2,
        course_gdtc=course_gdtc,
        course_shared=course_shared,
        course_fb=course_fb,
        lecturer_a=lecturer_a,
        lecturer_b=lecturer_b,
        student_a=student_a,
        student_b=student_b,
        student_k26=student_k26,
        period_sem1=period_sem1,
        period_sem2=period_sem2,
        period_sem_summer=period_sem_summer,
        period_sem_k26=period_sem_k26,
        sec_a=sec_a,
        sec_shared=sec_shared,
        sec_b=sec_b,
        sec_k26=sec_k26,
        enr_a=enr_a,
        enr_a_shared=enr_a_shared,
        enr_b_shared=enr_b_shared,
        enr_b=enr_b,
        enr_k26=enr_k26,
        policy_qc_2021=policy_qc_2021,
    )


class GradingCase(TransactionCase):
    """Lớp nền cung cấp fixture & helper chuẩn cho toàn bộ suite tbu_grading."""

    prefix = 'GRD-QA'
    year = 2021
    year_k26 = 2026

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        fx = create_grading_fixtures(
            cls.env,
            prefix=cls.prefix,
            year=cls.year,
            year_k26=cls.year_k26,
        )
        for key, value in vars(fx).items():
            setattr(cls, key, value)
        cls.school = cls.env(user=cls.office)
        cls.policies = cls.school['tbu.grading.policy']
        cls.sheets = cls.school['tbu.grade.sheet']
        cls.lines = cls.school['tbu.grade.line']
        cls.summaries = cls.school['tbu.student.term.summary']
        cls._section_seq = 0

    def create_qc_strict(self, code='QC-STRICT', activate=True):
        policy = self.policies.create(build_qc_strict_vals(code=code))
        if activate:
            policy.action_activate()
        return policy

    def create_qc_alt(self, code='QC-ALT', cohort_ids=None, effective_from_date='2026-01-01', activate=True):
        if cohort_ids is None:
            cohort_ids = self.cohort_k26.ids
        policy = self.policies.create(build_qc_alt_vals(
            code=code,
            cohort_ids=cohort_ids,
            effective_from_date=effective_from_date,
        ))
        if activate:
            policy.action_activate()
        return policy

    def make_course(self, code, credits=3.0, faculty=None, exclude_from_gpa=False, is_shared=False):
        return self.school['tbu.course'].create({
            'code': code,
            'name': f'Học phần {code}',
            'credits': credits,
            'faculty_id': (faculty or self.faculty_a).id,
            'exclude_from_gpa': exclude_from_gpa,
            'is_shared': is_shared,
        })

    def make_section(self, code, course=None, semester=None, lecturer=None, day=None, slot=None, room=None, open_section=True):
        self.__class__._section_seq += 1
        seq = self.__class__._section_seq
        sem = semester or self.sem1
        days = ('1', '2', '3', '4', '5', '6', '7')
        # Chỉ dùng slot_3..slot_6 để tách biệt hoàn toàn với sec_a (slot_1) và sec_shared (slot_2),
        # kết hợp ngày đơn duy nhất trong học kỳ để không bao giờ trùng lịch giữa các section.
        slots = (self.slot_3, self.slot_4, self.slot_5, self.slot_6)
        rooms = (self.room_1, self.room_2)
        span_days = max(1, (sem.end_date - sem.start_date).days + 1)
        sched_date = sem.start_date + timedelta(days=(seq - 1) % span_days)
        chosen_slot = slot or slots[((seq - 1) // len(days)) % len(slots)]
        sec = self.school['tbu.class.section'].create({
            'code': code,
            'name': f'Lớp {code}',
            'semester_id': sem.id,
            'course_id': (course or self.course_3a).id,
            'max_capacity': 60,
            'lecturer_id': (lecturer or self.lecturer_a).id,
        })
        self.school['tbu.class.schedule'].create({
            'section_id': sec.id,
            'room_id': (room or rooms[seq % len(rooms)]).id,
            'day_of_week': day or days[(seq - 1) % len(days)],
            'start_slot_id': chosen_slot.id,
            'end_slot_id': chosen_slot.id,
            'start_date': sched_date,
            'end_date': sched_date,
        })
        if open_section:
            sec.action_open()
        return sec

    def get_period_for_semester(self, semester):
        if semester == self.sem1:
            return self.period_sem1
        if semester == self.sem2:
            return self.period_sem2
        if semester == self.sem_summer:
            return self.period_sem_summer
        if semester == self.sem_k26:
            return self.period_sem_k26
        existing = self.school['tbu.enrollment.period'].search([('semester_id', '=', semester.id)], limit=1)
        if existing:
            return existing
        now = fields.Datetime.now()
        p = self.school['tbu.enrollment.period'].create({
            'code': f'{self.prefix}-P-{semester.code}',
            'name': f'Đợt ĐKTC {semester.code}',
            'semester_id': semester.id,
            'start_datetime': now - timedelta(days=2),
            'end_datetime': now + timedelta(days=14),
            'min_credits': 0.0,
            'max_credits': 100.0,
            'enforce_prerequisites': False,
            'allow_retake': True,
            'allow_cross_curriculum': True,
        })
        p.action_open()
        return p

    def enroll_student(self, student, section):
        period = self.get_period_for_semester(section.semester_id)
        return self.school['tbu.enrollment'].register_enrollment(student, section, period=period)

    def make_sheet(self, section, policy=None, load_students=True):
        vals = {'section_id': section.id}
        if policy:
            vals['policy_id'] = policy.id
        sheet = self.sheets.create(vals)
        if load_students:
            sheet.action_load_students()
        return sheet

    def set_line_scores(
        self,
        line,
        scores_by_code=None,
        is_absent=None,
        is_banned=None,
        is_exempt=None,
        exclude_from_gpa=None,
        note=None,
        user=None,
    ):
        env_user = self.env(user=user) if user else self.school
        line_u = line.with_env(env_user)
        line_vals = {}
        if is_absent is not None:
            line_vals['is_absent'] = is_absent
        if is_banned is not None:
            line_vals['is_banned'] = is_banned
        if is_exempt is not None:
            line_vals['is_exempt'] = is_exempt
        if exclude_from_gpa is not None:
            line_vals['exclude_from_gpa'] = exclude_from_gpa
        if note is not None:
            line_vals['note'] = note
        if line_vals:
            line_u.write(line_vals)

        if scores_by_code:
            for cs in line_u.component_score_ids:
                if cs.component_code in scores_by_code:
                    cs.write({'score': scores_by_code[cs.component_code]})
        return line

    def publish_sheet(self, sheet):
        sheet_u = sheet.with_user(self.office)
        sheet_u.action_submit()
        sheet_u.action_approve()
        sheet_u.action_publish()
        return sheet

    def make_extra_student(self, code, major=None, cohort=None, admin_class=None):
        target_major = major or self.major_a
        target_cohort = cohort or self.cohort_k21
        if admin_class is not None:
            target_class = admin_class
        elif target_major == self.major_a and target_cohort == self.cohort_k21:
            target_class = self.admin_class_a
        elif target_major == self.major_a and target_cohort == self.cohort_k26:
            target_class = self.admin_class_k26
        else:
            target_class = False
        return self.school['tbu.student'].create({
            'student_code': code,
            'name': f'Sinh viên {code}',
            'major_id': target_major.id,
            'cohort_id': target_cohort.id,
            'admin_class_id': target_class.id if target_class else False,
            'school_email': f'{code.lower()}@sv.tbu.edu.vn',
        })
