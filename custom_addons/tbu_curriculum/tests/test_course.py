from psycopg2 import IntegrityError

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CurriculumCase


@tagged('post_install', '-at_install')
class TestCourse(CurriculumCase):

    @mute_logger('odoo.sql_db')
    def test_01_course_crud_and_constraints(self):
        """TC-CUR-01: Course identifiers, hours, credits and departmental integrity."""
        course = self.make_course('IT101', english_name='Programming', theory_hours=25, practice_hours=14, lab_hours=6)
        self.assertEqual(course.display_name, '[IT101] IT101')
        self.assertTrue(course._fields['total_hours'].store)
        self.assertEqual(course.total_hours, 45)
        course.practice_hours = 15
        course.flush_recordset(['total_hours'])
        course.invalidate_recordset(['total_hours'])
        self.assertEqual(course.total_hours, 46)
        self.assertIn(course.id, dict(course.browse().name_search('Programming')))
        for code, extra, exception in [
            ('it101', {}, IntegrityError),
            ('BAD CODE', {}, ValidationError),
            ('NO-CREDITS', {'credits': 0}, IntegrityError),
            ('NEGATIVE', {'credits': -1}, IntegrityError),
            ('NO-LABS', {'lab_hours': -1}, IntegrityError),
        ]:
            with self.subTest(code=code), self.assertRaises(exception):
                self.make_course(code, **extra)
        department = self.training['tbu.department'].create({
            'code': 'CUR-D-B', 'name': 'Bộ môn B', 'faculty_id': self.foreign_faculty.id,
        })
        with self.assertRaises(ValidationError):
            course.department_id = department
        course.unlink()
        self.assertFalse(course.exists())

    @mute_logger('odoo.sql_db')
    def test_02_dependency_graph(self):
        """TC-CUR-02: Self references, exact pairs, cyclic batches and reciprocal corequisites."""
        a, b, c = self.course_a, self.course_b, self.course_c
        with self.assertRaises((IntegrityError, ValidationError)):
            self.make_rule(a, a)
        first = self.make_rule(a, b)
        with self.assertRaises(IntegrityError):
            self.make_rule(a, b, relation_type='corequisite')
        with self.assertRaisesRegex(ValidationError, f'{b.code}.*{a.code}.*{b.code}'):
            self.make_rule(b, a, relation_type='previous')
        second = self.make_rule(b, c, relation_type='previous')
        with self.assertRaisesRegex(ValidationError, f'{c.code}.*{a.code}.*{b.code}.*{c.code}'):
            self.make_rule(c, a)
        second.unlink()
        with self.assertRaises(ValidationError):
            self.training['tbu.course.prerequisite'].create([
                {'course_id': b.id, 'required_course_id': c.id, 'relation_type': 'previous'},
                {'course_id': c.id, 'required_course_id': a.id},
            ])
        self.assertEqual(a.get_prerequisite_closure(), b)
        first.active = False
        self.training['tbu.course.prerequisite'].flush_model(['active'])
        co_a = self.make_rule(a, b, relation_type='corequisite')
        co_b = self.make_rule(b, a, relation_type='corequisite')
        self.assertFalse(a.get_prerequisite_closure())
        self.assertEqual(a.get_prerequisite_closure(['corequisite']), b)
        co_a.relation_type = 'prerequisite'
        with self.assertRaises(ValidationError):
            co_b.relation_type = 'previous'

    @mute_logger('odoo.sql_db')
    def test_03_equivalence_dates_and_direction(self):
        """TC-CUR-03: Inclusive dates, effective overlap, and one-way substitution."""
        a, b, c = self.course_a, self.course_b, self.course_c
        with self.assertRaises(IntegrityError):
            self.make_equivalence(a, a)
        with self.assertRaises(IntegrityError):
            self.make_equivalence(a, b, effective_from='2027-02-01', effective_to='2027-01-31')
        rule = self.make_equivalence(a, b, effective_from='2027-01-01', effective_to='2027-01-31')
        with self.assertRaises(IntegrityError):
            self.make_equivalence(a, b, effective_from='2027-02-01')
        with self.assertRaises(ValidationError):
            self.make_equivalence(b, a, bidirectional=False, effective_from='2027-01-31')
        self.make_equivalence(b, a, bidirectional=False, effective_from='2027-02-01')
        self.make_equivalence(a, c, bidirectional=False)
        self.assertEqual(a.get_equivalent_courses('2027-01-01'), b | c)
        self.assertEqual(b.get_equivalent_courses('2027-01-31'), a)
        self.assertEqual(b.get_equivalent_courses('2027-02-01'), a)
        self.assertEqual(a.get_equivalent_courses('2027-02-01'), c)
        self.assertFalse(c.get_equivalent_courses('2027-01-01'))
        rule.active = False
        c.active = False
        self.assertFalse(a.get_equivalent_courses('2027-01-01'))
