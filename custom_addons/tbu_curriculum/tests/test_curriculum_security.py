from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CurriculumCase


@tagged('post_install', '-at_install')
class TestCurriculumSecurity(CurriculumCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.make_user('sys_admin')
        cls.leader = cls.make_user('faculty_leader')
        cls.accountant = cls.make_user('accountant')
        cls.leader.with_user(cls.admin).write({'tbu_faculty_ids': [Command.set(cls.faculty.ids)]})
        cls.blocked = [cls.accountant] + [
            cls.make_user(role) for role in ('lecturer', 'student', 'base.group_user', 'base.group_portal')
        ]
        cls.shared = cls.make_course('SHARED', faculty_id=cls.foreign_faculty.id, is_shared=True)
        cls.adopted = cls.make_course('ADOPTED', faculty_id=cls.foreign_faculty.id)
        cls.hidden = cls.make_course('HIDDEN', faculty_id=cls.foreign_faculty.id)
        cls.curriculum = cls.make_curriculum()
        cls.root = cls.make_group(cls.curriculum, min_credits=3)
        cls.line = cls.make_line(cls.curriculum, cls.root, cls.course_a)
        cls.make_line(cls.curriculum, cls.root, cls.adopted, is_mandatory=False)
        cls.curriculum.action_approve()
        cls.foreign_curriculum = cls.make_curriculum('FOREIGN', major_id=cls.foreign_major.id)
        cls.foreign_group = cls.make_group(cls.foreign_curriculum)
        cls.foreign_line = cls.make_line(cls.foreign_curriculum, cls.foreign_group, cls.hidden)
        cls.foreign_curriculum.action_approve()
        cls.public_rule = cls.make_rule(cls.course_a, cls.course_b, rule_param_code='tbu.rules.minimum')
        cls.make_rule(cls.course_b, cls.course_c, relation_type='previous')
        cls.hidden_rule = cls.make_rule(cls.course_c, cls.hidden)
        cls.public_equivalence = cls.make_equivalence(
            cls.course_a, cls.shared, bidirectional=False, effective_from='2026-09-01',
        )
        cls.hidden_equivalence = cls.make_equivalence(cls.course_a, cls.hidden)
        cls.owned_records = (
            cls.course_a, cls.public_rule, cls.public_equivalence, cls.curriculum, cls.root, cls.line,
        )
        cls.hidden_records = (
            cls.hidden, cls.hidden_rule, cls.hidden_equivalence,
            cls.foreign_curriculum, cls.foreign_group, cls.foreign_line,
        )

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_08_read_apis(self):
        """TC-CUR-08: Six public APIs respect the caller and effective substitution direction."""
        for user in (self.office, self.leader):
            with self.subTest(role=user.login):
                model = self.training['tbu.curriculum'].with_user(user)
                curriculum = model.get_approved_curriculum(self.major.id, self.cohort.id)
                self.assertEqual(curriculum, self.curriculum)
                structure = curriculum.get_curriculum_structure()
                self.assertEqual((structure['major_id'], structure['cohort_id']), (self.major.id, self.cohort.id))
                self.assertEqual(structure['groups'][0]['id'], self.root.id)
                self.assertEqual({entry['course_code'] for entry in structure['lines']}, {'CUR-A', 'ADOPTED'})
                self.assertEqual(structure['lines'][0]['course_name'], self.course_a.name)
                direct = curriculum.contains_course(self.course_a.id)
                self.assertEqual(direct, {
                    'matched': True, 'line_id': self.line.id, 'matched_course_id': self.course_a.id,
                    'credits_snapshot': 3, 'is_equivalence': False,
                })
                substitution = curriculum.contains_course(self.shared.id, target_date='2026-09-01')
                self.assertEqual(substitution, direct | {'is_equivalence': True})
                self.assertFalse(curriculum.contains_course(self.shared.id, target_date='2026-08-31')['matched'])
                self.assertFalse(curriculum.contains_course(self.shared.id, include_equivalents=False)['matched'])

                course = self.course_a.with_user(user)
                conditions = course.get_course_conditions()
                self.assertEqual(set(conditions), {'prerequisite', 'previous', 'corequisite'})
                self.assertEqual(conditions['prerequisite'][0]['rule_param_code'], 'tbu.rules.minimum')
                self.assertEqual(conditions['prerequisite'][0]['required_course_code'], self.course_b.code)
                self.assertFalse(course.get_course_conditions(['previous'])['prerequisite'])
                equivalents = course.get_equivalent_courses('2026-09-01')
                closure = course.get_prerequisite_closure()
                self.assertIn(self.shared, equivalents)
                self.assertIn(self.course_b, closure)
                self.assertIn(self.course_c, closure)
                self.assertEqual(self.hidden in closure, user == self.office)
                self.assertEqual(self.hidden in equivalents, user == self.office)
                foreign = model.get_approved_curriculum(self.foreign_major.id, self.cohort.id)
                self.assertEqual(bool(foreign), user == self.office)

        with self.assertRaises(AccessError):
            self.foreign_curriculum.with_user(self.leader).get_curriculum_structure()
        with self.assertRaises(AccessError):
            self.curriculum.with_user(self.leader).contains_course(self.hidden.id)
        with self.assertRaises(AccessError):
            self.hidden.with_user(self.leader).get_course_conditions()
        with self.assertRaises(AccessError):
            self.hidden.with_user(self.leader).get_equivalent_courses()
        with self.assertRaises(AccessError):
            self.hidden.with_user(self.leader).get_prerequisite_closure()
        with self.assertRaises(AccessError):
            self.curriculum.with_user(self.accountant).get_approved_curriculum(self.major.id, self.cohort.id)

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_09_roles_and_faculty_isolation(self):
        """TC-CUR-09: Eight profiles, all six models, and each course visibility branch."""
        for owned, hidden in zip(self.owned_records, self.hidden_records):
            with self.subTest(model=owned._name):
                for operation in ('create', 'read', 'write', 'unlink'):
                    owned.check_access(operation)
                self.assertTrue(owned.with_user(self.leader).read(['display_name']))
                self.assertTrue(hidden.with_user(self.admin).read(['display_name']))
                with self.assertRaises(AccessError):
                    hidden.with_user(self.leader).read(['display_name'])
                self.assertFalse(hidden.with_user(self.leader).search([('id', '=', hidden.id)]))
                for user in (self.leader, self.admin):
                    record = owned.with_user(user)
                    with self.assertRaises(AccessError):
                        record.browse().create({})
                    with self.assertRaises(AccessError):
                        record.write({'display_name': 'Forbidden'})
                    with self.assertRaises(AccessError):
                        record.unlink()
                for user in self.blocked:
                    record = owned.with_user(user)
                    with self.assertRaises(AccessError):
                        record.read(['display_name'])
                    for operation in ('create', 'write', 'unlink'):
                        with self.assertRaises(AccessError):
                            record.check_access(operation)

        for course in (self.shared, self.adopted):
            self.assertEqual(course.with_user(self.leader).read(['code'])[0]['code'], course.code)
        for user in (self.admin, self.leader, self.accountant):
            with self.assertRaises(AccessError):
                self.curriculum.with_user(user).action_archive_version()
            with self.assertRaises(AccessError):
                self.curriculum.with_user(user).action_create_new_version()

    def test_10_views_and_menu(self):
        """TC-CUR-10: All views load in Odoo 20 and the menu follows role groups."""
        for record in self.owned_records:
            prefix = record._name.replace('.', '_')
            types = ['list', 'form']
            if record._name not in ('tbu.curriculum.group', 'tbu.curriculum.line'):
                types.append('search')
            views = [(self.env.ref(f'tbu_curriculum.view_{prefix}_{kind}').id, kind) for kind in types]
            result = record.with_user(self.office).get_views(views)
            for view_id, kind in views:
                for xml in (self.env['ir.ui.view'].browse(view_id).arch_db, result['views'][kind]['arch']):
                    self.assertFalse(etree.fromstring(xml).xpath('descendant-or-self::*[self::tree or @attrs or @states]'))

        menu = self.env.ref('tbu_curriculum.menu_tbu_curriculum_root')
        self.assertEqual(menu.sequence, 30)
        self.assertEqual(menu.parent_id, self.env.ref('tbu_base.menu_tbu_root'))
        for user in (self.office, self.admin, self.leader):
            self.assertIn(menu.id, menu.with_user(user)._visible_menu_ids())
        for user in self.blocked:
            with self.subTest(role=user.login):
                visible_menus = menu.with_user(user)
                if user.share:
                    with self.assertRaises(AccessError):
                        visible_menus._visible_menu_ids()
                else:
                    self.assertNotIn(menu.id, visible_menus._visible_menu_ids())
