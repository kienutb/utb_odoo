from base64 import b64encode

from lxml import etree
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestAcademicRecords(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        roles = ('academic_office', 'sys_admin', 'faculty_leader', 'student', 'lecturer', 'accountant',
                 'base.group_user', 'base.group_portal')
        cls.users = {
            role: new_test_user(cls.env, login='rec_' + role.replace('.', '_'),
                                groups=role if '.' in role else 'tbu_base.group_tbu_' + role)
            for role in roles
        }
        cls.office = cls.users['academic_office']
        cls.school = cls.env(user=cls.office)
        cls.records = cls.school['tbu.academic.record']

        def entry(model, code, **values):
            return cls.school[model].create({'code': code, 'name': code, **values})

        faculty_a = entry('tbu.faculty', 'REC-A')
        faculty_b = entry('tbu.faculty', 'REC-B')
        cls.users['faculty_leader'].with_user(cls.users['sys_admin']).write({
            'tbu_faculty_ids': [Command.set(faculty_a.ids)],
        })
        cohort = entry('tbu.cohort', 'REC-K', admission_year=2026)
        major_a = entry('tbu.major', 'REC-MA', faculty_id=faculty_a.id)
        major_b = entry('tbu.major', 'REC-MB', faculty_id=faculty_b.id)
        cls.student, cls.other_student = cls.school['tbu.student'].create([
            {'student_code': 'REC_SV', 'name': 'Sinh viên A', 'cohort_id': cohort.id, 'major_id': major_a.id,
             'user_id': cls.users['student'].id, 'partner_id': cls.users['student'].partner_id.id},
            {'student_code': 'RECXSV', 'name': 'Sinh viên B', 'cohort_id': cohort.id, 'major_id': major_b.id},
        ])
        year = entry('tbu.academic.year', 'REC-Y', start_date='2026-01-01', end_date='2026-12-31')
        year.action_open()
        semesters = []
        for seq, (start, end) in enumerate([
            ('2026-01-01', '2026-03-31'), ('2026-04-01', '2026-06-30'), ('2026-07-01', '2026-12-31'),
        ], start=1):
            semester = entry('tbu.semester', f'REC-SEM{seq}', academic_year_id=year.id, sequence=seq,
                             start_date=start, end_date=end)
            semesters.append(semester)
        cls.semester, cls.next_semester, cls.later_semester = semesters
        cls.semester.action_open()
        cls.semester.action_close()
        cls.courses = [
            entry('tbu.course', f'REC-HP{index}', faculty_id=faculty_a.id, credits=3)
            for index in range(6)
        ]
        cls.course = cls.courses[0]

    def vals(self, **values):
        return {'student_id': self.student.id, 'course_id': self.course.id, 'semester_id': self.semester.id,
                'is_passed': True, **values}

    def wizard(self, csv, **values):
        return self.school['tbu.record.import.wizard'].create({
            'csv_file': b64encode(csv.encode('utf-8')).decode('ascii'), **values,
        })

    def csv_row(self, course, score='0', student='rec_sv'):
        return f'{student},{course.code},{self.semester.code},yes,{score}\n'

    @mute_logger('odoo.sql_db')
    def test_01_db_constraints(self):
        record = self.records.create(self.vals(score_10=0, score_4=3.25, is_passed=False, letter_grade='Miễn',
                                               external_ref=' REF-1 '))
        self.assertEqual((record.score_10, record.score_4, record.is_passed, record.letter_grade),
                         (0.0, 3.25, False, 'Miễn'))
        missing_score = self.records.create(self.vals(revision=2, score_10=False))
        self.assertIs(missing_score.score_10, False)
        self.assertEqual(record.external_ref, 'REF-1')
        for vals in (
            {'attempt_number': 0}, {'revision': 0}, {'credits_snapshot': -1}, {'credits_snapshot': 0},
            {'score_10': -1}, {'score_10': 11}, {'score_4': -1}, {'score_4': 5}, {'score_10': float('nan')},
            {'revision': 3, 'external_ref': 'REF-1'}, {},
        ):
            with self.subTest(vals=vals), self.assertRaises((IntegrityError, ValidationError)):
                self.records.create(self.vals(**vals))
        record.action_publish()
        with self.assertRaises(IntegrityError):
            self.env.cr.execute('UPDATE tbu_academic_record SET state = %s WHERE id = %s',
                                ('official', missing_score.id))

    def test_02_immutability_and_cancellation(self):
        with self.assertRaises(UserError):
            self.records.create(self.vals(state='official'))
        draft = self.records.create(self.vals(published_by_id=self.office.id))
        self.assertFalse(draft.published_by_id)
        with self.assertRaises(UserError):
            draft.state = 'official'
        draft.action_publish()
        self.assertEqual(draft.published_by_id, self.office)
        self.assertTrue(draft.published_at)
        for values in ({'score_10': 8}, {'course_id': self.courses[1].id}, {'state': 'draft'},
                       {'credits_snapshot': 42}):
            with self.assertRaises(UserError):
                draft.write(values)
        with self.assertRaises(UserError):
            draft.unlink()
        with self.assertRaises(ValidationError):
            draft.action_cancel('  ')
        draft.action_cancel('Quyết định hủy')
        self.assertEqual((draft.state, draft.cancelled_by_id, draft.cancel_reason),
                         ('cancelled', self.office, 'Quyết định hủy'))
        self.assertTrue(draft.cancelled_at)
        with self.assertRaises(UserError):
            draft.unlink()
        with self.assertRaises(UserError):
            draft.write({'note': 'Thay đổi'})

    def test_03_credits_snapshot(self):
        record = self.records.publish_official_record(self.vals())
        self.course.credits = 4
        self.assertEqual(record.credits_snapshot, 3)

    def test_04_revision_and_attempt(self):
        first = self.records.publish_official_record(self.vals(score_10=5))
        second = self.records.publish_official_record(self.vals(score_10=7))
        self.assertEqual((first.state, first.revision, first.superseded_by_id), ('superseded', 1, second))
        self.assertEqual((second.state, second.attempt_number, second.revision, second.supersedes_id),
                         ('official', 1, 2, first))
        with self.assertRaises(UserError):
            first.unlink()
        with self.assertRaises(UserError):
            first.write({'note': 'Thay đổi'})
        repeat = self.records.publish_official_record(self.vals(semester_id=self.next_semester.id))
        self.assertEqual((repeat.attempt_number, repeat.revision, second.state), (2, 1, 'official'))
        draft = self.records.browse(second.action_create_adjustment()['res_id'])
        self.assertEqual((draft.attempt_number, draft.revision, draft.supersedes_id), (1, 3, second))
        draft.score_10 = 9
        draft.action_publish()
        self.assertEqual(second.superseded_by_id, draft)
        with self.assertRaises(AccessError):
            self.records.with_user(self.users['sys_admin']).publish_official_record(self.vals())

    def test_05_csv_dry_run(self):
        self.student.academic_status = 'graduated'
        header = '\ufeffstudent_code,course_code,semester_code,is_passed,score_10\n'
        wizard = self.wizard(header + self.csv_row(self.course))
        wizard.action_run_import()
        self.assertEqual((wizard.valid_rows, wizard.error_count, wizard.created_count), (1, 0, 0))
        self.assertEqual(wizard.line_ids.mapped('student_code'), ['rec_sv'])
        self.assertEqual(wizard.line_ids.mapped('action_taken'), ['publish'])
        self.assertFalse(self.records.search([('student_id', '=', self.student.id)]))

    @mute_logger('odoo.sql_db')
    def test_06_csv_atomic_rollback(self):
        header = 'student_code,course_code,semester_code,is_passed,score_10\n'
        valid = self.csv_row(self.course) + self.csv_row(self.courses[1], '8')
        wizard = self.wizard(header + valid + self.csv_row(self.courses[2], '11'), dry_run=False)
        wizard.action_run_import()
        self.assertEqual((wizard.total_rows, wizard.error_count, wizard.created_count), (3, 1, 0))
        self.assertEqual(wizard.line_ids.mapped('status'), ['ok', 'ok', 'error'])
        self.assertFalse(self.records.search([('student_id', '=', self.student.id)]))
        clean = self.wizard(header + valid, dry_run=False)
        clean.action_run_import()
        self.assertEqual(clean.created_count, 2)
        conflicts = self.wizard(header + valid, dry_run=False)
        conflicts.action_run_import()
        self.assertEqual((conflicts.created_count, conflicts.error_count), (0, 2))
        official = self.records.search([('student_id', '=', self.student.id)])
        self.assertEqual(set(official.mapped('state')), {'official'})
        self.assertEqual(set(official.student_id.ids), {self.student.id})

    def make_rules(self):
        target, prereq, previous, coreq, replacement, other = self.courses
        self.school['tbu.course.prerequisite'].create([
            {'course_id': target.id, 'required_course_id': required.id, 'relation_type': kind}
            for required, kind in [(prereq, 'prerequisite'), (previous, 'previous'), (coreq, 'corequisite')]
        ])
        self.school['tbu.course.equivalence'].create([
            {'course_id': prereq.id, 'equivalent_course_id': replacement.id, 'bidirectional': False,
             'effective_from': '2026-04-01', 'effective_to': '2026-06-30'},
            {'course_id': other.id, 'equivalent_course_id': replacement.id, 'bidirectional': True},
        ])
        return target, prereq, previous, coreq, replacement, other

    def test_07_prerequisites_and_equivalence(self):
        target, prereq, previous, coreq, replacement, other = self.make_rules()
        self.records.publish_official_record(self.vals(course_id=replacement.id))
        self.records.publish_official_record(self.vals(course_id=previous.id, is_passed=False))
        self.records.publish_official_record(self.vals(course_id=coreq.id, semester_id=self.later_semester.id))
        self.records.publish_official_record(self.vals(course_id=prereq.id, is_passed=False))
        result = self.records.check_student_prerequisites(self.student, target, self.next_semester)
        self.assertTrue(result['is_eligible_without_corequisite'])
        self.assertFalse(result['eligible'])
        self.assertTrue(result['details']['prerequisite'][0]['is_equivalence'])
        self.assertEqual(result['missing_corequisites'][0]['required_course_id'], coreq.id)
        self.assertTrue(self.records.check_student_prerequisites(self.student, target, self.later_semester)
                        ['missing_prerequisites'])
        passed = self.records.get_student_passed_course_ids(self.student, True, '2026-04-01')
        self.assertEqual(set(passed.ids), {prereq.id, replacement.id, other.id, coreq.id})

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_08_portal_read_labels_and_api(self):
        target, prereq, _previous, _coreq, replacement, _other = self.make_rules()
        record = self.records.publish_official_record(self.vals(course_id=replacement.id))
        user = self.users['student']
        student_records = self.records.with_user(user)
        result = student_records.check_student_prerequisites(self.student.id, target.id, self.next_semester.id)
        self.assertTrue(result['details']['prerequisite'][0]['satisfied'])
        passed = student_records.get_student_passed_course_ids(self.student.id, True, '2026-04-01')
        self.assertEqual(passed.env.user, user)
        self.assertFalse(passed.env.su)
        self.assertIn(prereq.id, passed.ids)
        for method in ('check_student_prerequisites', 'get_student_passed_course_ids'):
            with self.assertRaises(AccessError):
                args = [self.other_student.id, target.id] if method == 'check_student_prerequisites' else [self.other_student.id]
                getattr(student_records, method)(*args)
        fields = ['student_code', 'student_name', 'course_code', 'course_name', 'semester_code', 'semester_name']
        self.assertEqual(record.with_user(user).read(fields)[0]['student_code'], self.student.student_code)
        for forbidden in (self.semester, self.course, self.student.faculty_id):
            with self.assertRaises(AccessError):
                forbidden.with_user(user).read(['display_name'])
        with self.assertRaises(AccessError):
            record.with_user(user).read(['external_ref'])

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_09_access_profiles(self):
        official = self.records.publish_official_record(self.vals())
        other = self.records.publish_official_record(self.vals(student_id=self.other_student.id))
        draft = self.records.create(self.vals(revision=2))
        cancelled = self.records.create(self.vals(revision=3))
        cancelled.action_cancel()
        superseded = official
        official = self.records.publish_official_record(self.vals())
        for role in ('faculty_leader', 'student'):
            user = self.users[role]
            self.assertTrue(official.with_user(user).read(['student_code']))
            for blocked in other | draft | cancelled | superseded:
                with self.assertRaises(AccessError):
                    blocked.with_user(user).read(['student_code'])
        admin = self.users['sys_admin']
        self.assertTrue(other.with_user(admin).read(['student_code']))
        for role in ('sys_admin', 'faculty_leader', 'student', 'lecturer', 'accountant',
                     'base.group_user', 'base.group_portal'):
            user = self.users[role]
            for operation in ('create', 'write', 'unlink'):
                with self.assertRaises(AccessError):
                    self.records.with_user(user).check_access(operation)
            with self.assertRaises(AccessError):
                self.school['tbu.record.import.wizard'].with_user(user).search([])
            if role not in ('sys_admin', 'faculty_leader', 'student'):
                with self.assertRaises(AccessError):
                    self.records.with_user(user).search([])
        wizard = self.wizard('student_code,course_code,semester_code,is_passed,score_10\n' + self.csv_row(self.course))
        other_office = new_test_user(self.env, login='rec_second_office', groups='tbu_base.group_tbu_academic_office')
        with self.assertRaises(AccessError):
            wizard.with_user(other_office).read(['state'])

    def test_10_views_and_menu(self):
        for model_name, prefix, types in (
            ('tbu.academic.record', 'tbu_academic_record', ['list', 'form', 'search']),
            ('tbu.record.import.wizard', 'tbu_record_import_wizard', ['form']),
        ):
            views = [(self.env.ref(f'tbu_records.view_{prefix}_{kind}').id, kind) for kind in types]
            result = self.school[model_name].get_views(views)
            for kind in types:
                arch = etree.fromstring(result['views'][kind]['arch'])
                self.assertFalse(arch.xpath('descendant-or-self::*[self::tree or @attrs or @states]'))
        menu = self.env.ref('tbu_records.menu_tbu_records_root')
        self.assertEqual(menu.sequence, 50)
        self.assertIn(menu.id, menu.with_user(self.office)._visible_menu_ids())
        self.assertNotIn(menu.id, menu.with_user(self.users['accountant'])._visible_menu_ids())
