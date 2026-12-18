from odoo import Command
from odoo.tests import TransactionCase, new_test_user


def create_fixtures(env, prefix, year):
    faculty = env['tbu.faculty'].create({'code': f'{prefix}-FAC', 'name': 'Khoa thử'})
    other_faculty = env['tbu.faculty'].create({'code': f'{prefix}-OTHER', 'name': 'Khoa khác'})
    course = env['tbu.course'].create({
        'code': f'{prefix}-COURSE', 'name': 'Học phần thử', 'credits': 3, 'faculty_id': faculty.id,
    })
    other_course = env['tbu.course'].create({
        'code': f'{prefix}-COURSE-B', 'name': 'Học phần khác', 'credits': 2, 'faculty_id': other_faculty.id,
    })
    academic_year = env['tbu.academic.year'].create({
        'code': prefix, 'name': 'Năm học thử', 'start_date': f'{year}-01-01', 'end_date': f'{year}-12-31',
    })
    semesters = env['tbu.semester'].create([
        {'code': f'{prefix}-HK1', 'name': 'Học kỳ 1', 'academic_year_id': academic_year.id,
         'sequence': 1, 'start_date': f'{year}-01-01', 'end_date': f'{year}-06-30'},
        {'code': f'{prefix}-HK2', 'name': 'Học kỳ 2', 'academic_year_id': academic_year.id,
         'sequence': 2, 'start_date': f'{year}-07-01', 'end_date': f'{year}-12-31'},
    ])
    rooms = env['tbu.room'].create([
        {'code': f'{prefix}-R{number}', 'name': f'Phòng {number}', 'capacity': capacity}
        for number, capacity in [(1, 60), (2, 60), (3, 10)]
    ])
    slots = env['tbu.time.slot'].create([
        {'code': f'{prefix}-S{number}', 'name': f'Tiết {number}', 'period_number': year * 10 + number,
         'start_time': start, 'end_time': end}
        for number, (start, end) in enumerate([('01:00', '01:50'), ('01:50', '02:40')], 1)
    ])
    return faculty, other_faculty, course, other_course, academic_year, semesters, rooms, slots


class SchedulingCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.faculty, cls.other_faculty, cls.course, cls.other_course, cls.academic_year,
         cls.semesters, cls.rooms, cls.slots) = create_fixtures(cls.env, 'SCH-QA', 2040)
        cls.semester, cls.other_semester = cls.semesters
        cls.room, cls.other_room, cls.small_room = cls.rooms
        cls.slot, cls.later_slot = cls.slots
        cls.academic_year.action_open()
        cls.semester.action_open()
        cls.office, cls.admin, cls.leader, cls.accountant, cls.teacher, cls.student, cls.internal, cls.portal = [
            new_test_user(cls.env, login=f'sch_qa_{group}', groups=group)
            for group in ['tbu_base.group_tbu_academic_office', 'tbu_base.group_tbu_sys_admin',
                          'tbu_base.group_tbu_faculty_leader', 'tbu_base.group_tbu_accountant',
                          'tbu_base.group_tbu_lecturer', 'tbu_base.group_tbu_student',
                          'base.group_user', 'base.group_portal']
        ]
        cls.leader.write({'tbu_faculty_ids': [Command.set(cls.faculty.ids)]})
        cls.lecturer = cls.env['tbu.lecturer'].create({
            'lecturer_code': 'SCH-QA-L', 'name': 'Giảng viên thử', 'faculty_id': cls.faculty.id,
            'user_id': cls.teacher.id,
        })
        cls.other_lecturer = cls.env['tbu.lecturer'].create({
            'lecturer_code': 'SCH-QA-LB', 'name': 'Giảng viên khác', 'faculty_id': cls.other_faculty.id,
        })
        cls.sections = cls.env['tbu.class.section'].with_user(cls.office)
        cls.schedules = cls.env['tbu.class.schedule'].with_user(cls.office)

    def make_section(self, code, **vals):
        return self.sections.create({
            'code': code, 'name': code, 'semester_id': self.semester.id, 'course_id': self.course.id, **vals,
        })

    def schedule_vals(self, section, **vals):
        return {
            'section_id': section.id, 'room_id': self.room.id,
            'start_slot_id': self.slot.id, 'end_slot_id': self.slot.id,
            'start_date': '2040-01-15', 'end_date': '2040-05-15', **vals,
        }

    def make_schedule(self, section, **vals):
        return self.schedules.create(self.schedule_vals(section, **vals))
