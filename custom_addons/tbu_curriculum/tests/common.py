from odoo.tests import TransactionCase, new_test_user


class CurriculumCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.office = cls.make_user('academic_office')
        cls.training = cls.env(user=cls.office)
        cls.faculty = cls.training['tbu.faculty'].create({'code': 'CUR-F-A', 'name': 'Khoa A'})
        cls.foreign_faculty = cls.training['tbu.faculty'].create({'code': 'CUR-F-B', 'name': 'Khoa B'})
        cls.major = cls.training['tbu.major'].create({
            'code': 'CUR-M-A', 'name': 'Ngành A', 'faculty_id': cls.faculty.id,
        })
        cls.foreign_major = cls.training['tbu.major'].create({
            'code': 'CUR-M-B', 'name': 'Ngành B', 'faculty_id': cls.foreign_faculty.id,
        })
        cls.cohort = cls.training['tbu.cohort'].create({
            'code': 'CUR-K', 'name': 'Khóa', 'admission_year': 2026,
        })
        cls.course_a = cls.make_course('CUR-A')
        cls.course_b = cls.make_course('CUR-B', credits=2)
        cls.course_c = cls.make_course('CUR-C', credits=1)

    @classmethod
    def make_user(cls, role):
        group = role if '.' in role else f'tbu_base.group_tbu_{role}'
        return new_test_user(cls.env, login=f'qa_curriculum_{role}', groups=group)

    @classmethod
    def make_course(cls, code, **extra):
        return cls.training['tbu.course'].create({
            'code': code, 'name': code, 'faculty_id': cls.faculty.id, 'credits': 3, **extra,
        })

    @classmethod
    def make_rule(cls, target, required, **extra):
        return cls.training['tbu.course.prerequisite'].create({
            'course_id': target.id, 'required_course_id': required.id, **extra,
        })

    @classmethod
    def make_equivalence(cls, original, replacement, **extra):
        return cls.training['tbu.course.equivalence'].create({
            'course_id': original.id, 'equivalent_course_id': replacement.id, **extra,
        })

    @classmethod
    def make_curriculum(cls, code='CUR-V1', **extra):
        return cls.training['tbu.curriculum'].create({
            'code': code, 'name': 'Khung CTĐT', 'major_id': cls.major.id, 'cohort_id': cls.cohort.id,
            'total_required_credits': 3, **extra,
        })

    @classmethod
    def make_group(cls, curriculum, code='CORE', **extra):
        return cls.training['tbu.curriculum.group'].create({
            'curriculum_id': curriculum.id, 'code': code, 'name': code, **extra,
        })

    @classmethod
    def make_line(cls, curriculum, group, course, **extra):
        return cls.training['tbu.curriculum.line'].create({
            'curriculum_id': curriculum.id, 'group_id': group.id, 'course_id': course.id, **extra,
        })
