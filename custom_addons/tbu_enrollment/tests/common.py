from datetime import timedelta
from types import SimpleNamespace

from odoo import Command, fields
from odoo.tests import TransactionCase, new_test_user


DEFAULT_PASSWORD = 'tbu-enrollment-test'


def _next_slot_period_base(env, preferred_base):
    latest = env['tbu.time.slot'].sudo().with_context(active_test=False).search(
        [], order='period_number desc', limit=1,
    )
    existing_max = latest.period_number if latest else 0
    return max(preferred_base, existing_max + 1)


def create_enrollment_fixtures(
    env,
    prefix='ENR',
    year=2050,
    with_curriculum=True,
    with_portal_users=True,
    password=DEFAULT_PASSWORD,
):
    """Tạo bộ dữ liệu chuẩn độc lập cho các bài kiểm thử tbu_enrollment."""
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
    internal = _mk_user('internal', 'base.group_user')
    portal = _mk_user('portal', 'base.group_portal')

    if with_portal_users:
        lecturer_user_a = _mk_user('lecturer_a', 'tbu_base.group_tbu_lecturer')
        lecturer_user_b = _mk_user('lecturer_b', 'tbu_base.group_tbu_lecturer')
        student_user_a = _mk_user('student_a', 'tbu_base.group_tbu_student')
        student_user_b = _mk_user('student_b', 'tbu_base.group_tbu_student')
    else:
        lecturer_user_a = lecturer_user_b = student_user_a = student_user_b = env['res.users']

    school = env(user=office)
    faculty_a = school['tbu.faculty'].create({'code': f'{prefix}-FA', 'name': f'Khoa A ({prefix})'})
    faculty_b = school['tbu.faculty'].create({'code': f'{prefix}-FB', 'name': f'Khoa B ({prefix})'})
    leader.with_user(admin).write({'tbu_faculty_ids': [Command.set(faculty_a.ids)]})

    dept_a = school['tbu.department'].create({
        'code': f'{prefix}-DA', 'name': f'Bộ môn A ({prefix})', 'faculty_id': faculty_a.id,
    })
    dept_b = school['tbu.department'].create({
        'code': f'{prefix}-DB', 'name': f'Bộ môn B ({prefix})', 'faculty_id': faculty_b.id,
    })
    major_a = school['tbu.major'].create({
        'code': f'{prefix}-MA', 'name': f'Ngành A ({prefix})', 'faculty_id': faculty_a.id, 'department_id': dept_a.id,
    })
    major_b = school['tbu.major'].create({
        'code': f'{prefix}-MB', 'name': f'Ngành B ({prefix})', 'faculty_id': faculty_b.id, 'department_id': dept_b.id,
    })
    cohort_k20 = school['tbu.cohort'].create({
        'code': f'{prefix}-K20', 'name': f'Khóa K20 ({prefix})', 'admission_year': 2025,
    })
    cohort_k21 = school['tbu.cohort'].create({
        'code': f'{prefix}-K21', 'name': f'Khóa K21 ({prefix})', 'admission_year': 2026,
    })
    admin_class_a = school['tbu.admin.class'].create({
        'code': f'{prefix}-CA', 'name': f'Lớp A ({prefix})', 'major_id': major_a.id, 'cohort_id': cohort_k20.id,
    })
    admin_class_b = school['tbu.admin.class'].create({
        'code': f'{prefix}-CB', 'name': f'Lớp B ({prefix})', 'major_id': major_b.id, 'cohort_id': cohort_k21.id,
    })

    academic_year = school['tbu.academic.year'].create({
        'code': f'{prefix}-Y{year}',
        'name': f'Năm học {year}',
        'start_date': f'{year}-01-01',
        'end_date': f'{year}-12-31',
    })
    academic_year.action_open()

    past_semester = school['tbu.semester'].create({
        'code': f'{prefix}-HK0',
        'name': f'Học kỳ trước ({prefix})',
        'academic_year_id': academic_year.id,
        'sequence': 1,
        'start_date': f'{year}-01-01',
        'end_date': f'{year}-04-30',
    })
    past_semester.action_open()
    past_semester.action_close()

    semester = school['tbu.semester'].create({
        'code': f'{prefix}-HK1',
        'name': f'Học kỳ 1 ({prefix})',
        'academic_year_id': academic_year.id,
        'sequence': 2,
        'start_date': f'{year}-05-01',
        'end_date': f'{year}-08-31',
    })
    semester.action_open()

    draft_semester = school['tbu.semester'].create({
        'code': f'{prefix}-HK2',
        'name': f'Học kỳ 2 ({prefix})',
        'academic_year_id': academic_year.id,
        'sequence': 3,
        'start_date': f'{year}-09-01',
        'end_date': f'{year}-12-31',
    })

    room_1, room_2 = school['tbu.room'].create([
        {'code': f'{prefix}-R1', 'name': f'Phòng 1 ({prefix})', 'capacity': 60},
        {'code': f'{prefix}-R2', 'name': f'Phòng 2 ({prefix})', 'capacity': 60},
    ])

    slot_base = _next_slot_period_base(env, year * 10 + 1)
    slot_1, slot_2, slot_3 = school['tbu.time.slot'].create([
        {
            'code': f'{prefix}-S1',
            'name': 'Tiết 1',
            'period_number': slot_base,
            'session': 'morning',
            'start_time': '07:00',
            'end_time': '07:50',
        },
        {
            'code': f'{prefix}-S2',
            'name': 'Tiết 2',
            'period_number': slot_base + 1,
            'session': 'morning',
            'start_time': '07:50',
            'end_time': '08:40',
        },
        {
            'code': f'{prefix}-S3',
            'name': 'Tiết 3',
            'period_number': slot_base + 2,
            'session': 'morning',
            'start_time': '09:00',
            'end_time': '09:50',
        },
    ])

    course_normal = school['tbu.course'].create({
        'code': f'{prefix}-NORM1', 'name': 'Học phần Chuẩn 1', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_normal_2 = school['tbu.course'].create({
        'code': f'{prefix}-NORM2', 'name': 'Học phần Chuẩn 2', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_base = school['tbu.course'].create({
        'code': f'{prefix}-BASE', 'name': 'Học phần Cơ sở (Tiên quyết)', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_prev = school['tbu.course'].create({
        'code': f'{prefix}-PREV', 'name': 'Học phần Nền (Học trước)', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_coreq = school['tbu.course'].create({
        'code': f'{prefix}-COREQ', 'name': 'Học phần Song hành', 'credits': 2.0, 'faculty_id': faculty_a.id,
    })
    course_prereq_target = school['tbu.course'].create({
        'code': f'{prefix}-ADV1', 'name': 'Học phần Cần Tiên quyết', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_prev_target = school['tbu.course'].create({
        'code': f'{prefix}-ADV2', 'name': 'Học phần Cần Học trước', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_coreq_target = school['tbu.course'].create({
        'code': f'{prefix}-ADV3', 'name': 'Học phần Cần Song hành', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_equiv_src = school['tbu.course'].create({
        'code': f'{prefix}-EQSRC', 'name': 'Học phần Gốc Tương đương', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_equiv_alt = school['tbu.course'].create({
        'code': f'{prefix}-EQALT', 'name': 'Học phần Thay thế Tương đương', 'credits': 3.0, 'faculty_id': faculty_a.id,
    })
    course_shared = school['tbu.course'].create({
        'code': f'{prefix}-SHARED',
        'name': 'Học phần Dùng chung Khoa B',
        'credits': 2.0,
        'faculty_id': faculty_b.id,
        'is_shared': True,
    })
    course_outside = school['tbu.course'].create({
        'code': f'{prefix}-OUT', 'name': 'Học phần Ngoài CTĐT', 'credits': 3.0, 'faculty_id': faculty_b.id,
    })

    curriculum_a = school['tbu.curriculum']
    curriculum_b = school['tbu.curriculum']
    if with_curriculum:
        school['tbu.course.prerequisite'].create([
            {'course_id': course_prereq_target.id, 'required_course_id': course_base.id, 'relation_type': 'prerequisite'},
            {'course_id': course_prev_target.id, 'required_course_id': course_prev.id, 'relation_type': 'previous'},
            {'course_id': course_coreq_target.id, 'required_course_id': course_coreq.id, 'relation_type': 'corequisite'},
        ])
        school['tbu.course.equivalence'].create({
            'course_id': course_equiv_src.id,
            'equivalent_course_id': course_equiv_alt.id,
            'bidirectional': True,
        })

        curriculum_a = school['tbu.curriculum'].create({
            'code': f'{prefix}-CUR-A',
            'name': f'CTĐT Ngành A K20 ({prefix})',
            'major_id': major_a.id,
            'cohort_id': cohort_k20.id,
            'total_required_credits': 3.0,
        })
        group_a = school['tbu.curriculum.group'].create({
            'curriculum_id': curriculum_a.id,
            'code': 'CORE',
            'name': 'Khối kiến thức chung',
            'group_type': 'elective',
            'min_credits': 0.0,
        })
        for idx, course in enumerate([
            course_normal, course_normal_2, course_base, course_prev, course_coreq,
            course_prereq_target, course_prev_target, course_coreq_target,
            course_equiv_src, course_shared,
        ], start=1):
            school['tbu.curriculum.line'].create({
                'curriculum_id': curriculum_a.id,
                'group_id': group_a.id,
                'course_id': course.id,
                'is_mandatory': False,
                'credits_snapshot': course.credits,
                'sequence': idx * 10,
            })
        curriculum_a.action_approve()

        curriculum_b = school['tbu.curriculum'].create({
            'code': f'{prefix}-CUR-B',
            'name': f'CTĐT Ngành B K21 ({prefix})',
            'major_id': major_b.id,
            'cohort_id': cohort_k21.id,
            'total_required_credits': 3.0,
        })
        group_b = school['tbu.curriculum.group'].create({
            'curriculum_id': curriculum_b.id,
            'code': 'CORE',
            'name': 'Khối kiến thức chung',
            'group_type': 'elective',
            'min_credits': 0.0,
        })
        for idx, course in enumerate([course_normal, course_outside, course_shared], start=1):
            school['tbu.curriculum.line'].create({
                'curriculum_id': curriculum_b.id,
                'group_id': group_b.id,
                'course_id': course.id,
                'is_mandatory': False,
                'credits_snapshot': course.credits,
                'sequence': idx * 10,
            })
        curriculum_b.action_approve()

    lecturer_a_vals = {
        'lecturer_code': f'{prefix}-GV-A',
        'name': f'Giảng viên A ({prefix})',
        'faculty_id': faculty_a.id,
        'department_id': dept_a.id,
        'degree': 'doctor',
        'lecturer_type': 'full_time',
        'work_email': f'{prefix.lower()}-gva@tbu.edu.vn',
    }
    lecturer_b_vals = {
        'lecturer_code': f'{prefix}-GV-B',
        'name': f'Giảng viên B ({prefix})',
        'faculty_id': faculty_b.id,
        'department_id': dept_b.id,
        'degree': 'master',
        'lecturer_type': 'full_time',
        'work_email': f'{prefix.lower()}-gvb@tbu.edu.vn',
    }
    if with_portal_users:
        lecturer_a_vals['user_id'] = lecturer_user_a.id
        lecturer_b_vals['user_id'] = lecturer_user_b.id
    lecturer_a, lecturer_b = school['tbu.lecturer'].create([lecturer_a_vals, lecturer_b_vals])

    student_a_vals = {
        'student_code': f'{prefix}-SV-A',
        'name': f'Sinh viên A ({prefix})',
        'cohort_id': cohort_k20.id,
        'major_id': major_a.id,
        'admin_class_id': admin_class_a.id,
        'school_email': f'{prefix.lower()}-sva@sv.tbu.edu.vn',
        'national_id': '012345678901' if with_portal_users else False,
        'personal_phone': '0988777666' if with_portal_users else False,
        'personal_email': f'{prefix.lower()}-sva-private@gmail.com' if with_portal_users else False,
    }
    student_b_vals = {
        'student_code': f'{prefix}-SV-B',
        'name': f'Sinh viên B ({prefix})',
        'cohort_id': cohort_k21.id,
        'major_id': major_b.id,
        'admin_class_id': admin_class_b.id,
        'school_email': f'{prefix.lower()}-svb@sv.tbu.edu.vn',
    }
    if with_portal_users:
        student_a_vals.update({'user_id': student_user_a.id, 'partner_id': student_user_a.partner_id.id})
        student_b_vals.update({'user_id': student_user_b.id, 'partner_id': student_user_b.partner_id.id})
    student_a, student_b = school['tbu.student'].create([student_a_vals, student_b_vals])

    return SimpleNamespace(
        prefix=prefix,
        year=year,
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
        cohort_k20=cohort_k20,
        cohort_k21=cohort_k21,
        admin_class_a=admin_class_a,
        admin_class_b=admin_class_b,
        academic_year=academic_year,
        past_semester=past_semester,
        semester=semester,
        draft_semester=draft_semester,
        room_1=room_1,
        room_2=room_2,
        slot_1=slot_1,
        slot_2=slot_2,
        slot_3=slot_3,
        course_normal=course_normal,
        course_normal_2=course_normal_2,
        course_base=course_base,
        course_prev=course_prev,
        course_coreq=course_coreq,
        course_prereq_target=course_prereq_target,
        course_prev_target=course_prev_target,
        course_coreq_target=course_coreq_target,
        course_equiv_src=course_equiv_src,
        course_equiv_alt=course_equiv_alt,
        course_shared=course_shared,
        course_outside=course_outside,
        curriculum_a=curriculum_a,
        curriculum_b=curriculum_b,
        lecturer_a=lecturer_a,
        lecturer_b=lecturer_b,
        student_a=student_a,
        student_b=student_b,
    )


class EnrollmentCase(TransactionCase):
    """Lớp nền cung cấp fixture chuẩn cho toàn bộ suite tbu_enrollment."""

    prefix = 'ENR-QA'
    year = 2050

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        fx = create_enrollment_fixtures(cls.env, prefix=cls.prefix, year=cls.year)
        for key, value in vars(fx).items():
            setattr(cls, key, value)
        cls.school = cls.env(user=cls.office)
        cls.periods = cls.school['tbu.enrollment.period']
        cls.enrollments = cls.school['tbu.enrollment']
        cls.sections = cls.school['tbu.class.section']
        cls.schedules = cls.school['tbu.class.schedule']

    def make_period(self, code, open_period=True, **vals):
        now = fields.Datetime.now()
        defaults = {
            'code': code,
            'name': f'Đợt đăng ký {code}',
            'semester_id': self.semester.id,
            'start_datetime': now - timedelta(days=1),
            'end_datetime': now + timedelta(days=7),
            'min_credits': 0.0,
            'max_credits': 24.0,
            'enforce_prerequisites': True,
            'allow_retake': True,
            'allow_cross_curriculum': False,
        }
        defaults.update(vals)
        period = self.periods.create(defaults)
        if open_period:
            period.action_open()
        return period

    def make_section(self, code, open_section=True, schedule_vals=None, **vals):
        defaults = {
            'code': code,
            'name': f'Lớp {code}',
            'semester_id': self.semester.id,
            'course_id': self.course_normal.id,
            'max_capacity': 40,
            'lecturer_id': self.lecturer_a.id,
        }
        defaults.update(vals)
        section = self.sections.create(defaults)
        if schedule_vals:
            self.make_schedule(section, **schedule_vals)
        if open_section:
            section.action_open()
        return section

    def make_schedule(self, section, **vals):
        defaults = {
            'section_id': section.id,
            'room_id': self.room_1.id,
            'day_of_week': '1',
            'start_slot_id': self.slot_1.id,
            'end_slot_id': self.slot_1.id,
            'start_date': f'{self.year}-05-05',
            'end_date': f'{self.year}-08-15',
        }
        defaults.update(vals)
        return self.schedules.create(defaults)

    def publish_record(self, student, course, is_passed=True, semester=None, **vals):
        sem = semester or self.past_semester
        rec_vals = {
            'student_id': student.id,
            'course_id': course.id,
            'semester_id': sem.id,
            'credits_snapshot': course.credits,
            'is_passed': is_passed,
            'score_10': 8.0 if is_passed else 3.0,
            'score_4': 3.5 if is_passed else 0.0,
            'letter_grade': 'A' if is_passed else 'F',
        }
        rec_vals.update(vals)
        record = self.school['tbu.academic.record'].create(rec_vals)
        record.action_publish()
        return record

    def make_extra_student(self, code, major=None, cohort=None, admin_class=None, with_user=False):
        target_major = major or self.major_a
        target_cohort = cohort or self.cohort_k20
        target_class = admin_class or (self.admin_class_a if target_major == self.major_a and target_cohort == self.cohort_k20 else False)
        vals = {
            'student_code': code,
            'name': f'Sinh viên {code}',
            'major_id': target_major.id,
            'cohort_id': target_cohort.id,
            'admin_class_id': target_class.id if target_class else False,
            'school_email': f'{code.lower()}@sv.tbu.edu.vn',
        }
        if with_user:
            user = new_test_user(
                self.env,
                login=f'usr_{code.lower()}',
                password=self.password,
                groups='tbu_base.group_tbu_student',
                context={'no_reset_password': True, 'mail_create_nosubscribe': True, 'mail_notrack': True},
            )
            vals.update({'user_id': user.id, 'partner_id': user.partner_id.id})
        return self.school['tbu.student'].create(vals)
