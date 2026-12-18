from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CatalogCase


@tagged('post_install', '-at_install')
class TestCatalogSecurity(CatalogCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.new_role_user('sys_admin')
        cls.leader = cls.new_role_user('faculty_leader')
        cls.accountant = cls.new_role_user('accountant')
        cls.second_office = cls.new_role_user('academic_office', '_two')
        cls.blocked = [
            cls.new_role_user(role)
            for role in ('lecturer', 'student', 'base.group_user', 'base.group_portal')
        ]
        cls.own_faculty, department, major, cohort, admin_class = cls.create_organization()
        cls.other_faculty, other_department, other_major, other_cohort, other_class = cls.create_organization('B')
        cls.leader.with_user(cls.admin).tbu_faculty_ids = [Command.set(cls.own_faculty.ids)]

        year = cls.create_year()
        semester = cls.create_semester(year)
        year.action_open()
        semester.action_open()
        draft_year = cls.create_year(2027)
        draft_semester = cls.create_semester(draft_year)
        room = cls.create_entry('tbu.room', 'ROOM-A')
        slot = cls.create_entry('tbu.time.slot', 'SLOT-A')
        archived_room = cls.create_entry('tbu.room', 'ROOM-B', active=False)
        archived_slot = cls.create_entry('tbu.time.slot', 'SLOT-B', active=False)
        cls.other_faculty.active = False
        other_major.active = False
        other_cohort.active = False
        cls.catalog_records = [
            cls.own_faculty, department, major, cohort, admin_class, year, semester, room, slot,
        ]
        cls.restricted_records = [
            cls.other_faculty, other_department, other_major, other_cohort, other_class,
            draft_year, draft_semester, archived_room, archived_slot,
        ]
        cls.accountant_models = {'tbu.faculty', 'tbu.major', 'tbu.cohort', 'tbu.academic.year', 'tbu.semester'}

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_09_access_matrix(self):
        """TC-CAT-09: Eight role profiles and both wizard owner restrictions."""
        wizard = self.create_wizard('code,name\nCSV,Khoa CSV\n')
        wizard.action_run_import()
        line = wizard.line_ids
        wizard_states = (wizard, line)

        for record in self.catalog_records:
            for operation in ('create', 'read', 'write', 'unlink'):
                record.check_access(operation)
            for user in (self.admin, self.leader, self.accountant):
                candidate = record.with_user(user)
                with self.subTest(model=record._name, role=user.login):
                    if user != self.accountant or record._name in self.accountant_models:
                        self.assertEqual(candidate.read(['code'])[0]['code'], record.code)
                    else:
                        with self.assertRaises(AccessError):
                            candidate.read(['code'])
                    with self.assertRaises(AccessError):
                        candidate.browse().create({'code': 'FORBIDDEN', 'name': 'Forbidden'})
                    with self.assertRaises(AccessError):
                        candidate.write({'name': 'Forbidden'})
                    with self.assertRaises(AccessError):
                        candidate.unlink()

        for record in self.restricted_records:
            self.assertEqual(record.with_user(self.admin).read(['code'])[0]['code'], record.code)
            with self.assertRaises(AccessError):
                record.with_user(self.leader).read(['code'])
            self.assertFalse(record.with_user(self.leader).with_context(active_test=False).search(
                [('id', '=', record.id)],
            ))
            with self.assertRaises(AccessError):
                record.with_user(self.accountant).read(['code'])

        major = self.own_faculty.major_ids.with_user(self.accountant)
        with self.assertRaises(AccessError):
            major.read(['department_id'])

        for record in wizard_states:
            for operation in ('create', 'read', 'write', 'unlink'):
                record.check_access(operation)
            for user in (self.admin, self.leader, self.accountant, self.second_office):
                with self.assertRaises(AccessError):
                    record.with_user(user).read(['display_name'])
            for operation in ('write', 'unlink'):
                with self.assertRaises(AccessError):
                    record.with_user(self.second_office).check_access(operation)
        foreign_line = self.catalog['tbu.catalog.import.line'].with_user(self.second_office)
        with self.assertRaises(AccessError):
            foreign_line.create({'wizard_id': wizard.id, 'row_number': 2, 'status': 'ok'})
        for user in (self.admin, self.leader, self.accountant, self.second_office):
            with self.assertRaises(AccessError):
                wizard.with_user(user).action_run_import()

        for user in self.blocked:
            for record in (*self.catalog_records, *wizard_states):
                with self.subTest(model=record._name, role=user.login):
                    candidate = record.with_user(user)
                    with self.assertRaises(AccessError):
                        candidate.read(['display_name'])
                    for operation in ('create', 'write', 'unlink'):
                        with self.assertRaises(AccessError):
                            candidate.check_access(operation)

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_10_faculty_assignment_and_views(self):
        """TC-CAT-10: Denied self-assignment, immediate cache refresh, and valid Odoo 20 views."""
        with self.assertRaises(AccessError):
            self.leader.with_user(self.leader).write({'tbu_faculty_ids': [Command.set(self.other_faculty.ids)]})
        with self.assertRaises(AccessError):
            self.other_faculty.write({'leader_user_ids': [Command.link(self.leader.id)]})

        faculties = self.catalog['tbu.faculty'].with_user(self.leader).with_context(active_test=False)
        scope = [('id', 'in', (self.own_faculty | self.other_faculty).ids)]
        self.assertEqual(faculties.search(scope), self.own_faculty)
        self.leader.with_user(self.admin).write({'tbu_faculty_ids': [Command.set(self.other_faculty.ids)]})
        self.assertEqual(faculties.search(scope), self.other_faculty)
        with self.assertRaises(AccessError):
            self.own_faculty.with_user(self.leader).read(['code'])
        self.assertEqual(self.other_faculty.with_user(self.leader).read(['code'])[0]['code'], self.other_faculty.code)

        views = [
            (record._name, record._name.replace('.', '_'), ('list', 'form', 'search'), self.office)
            for record in self.catalog_records
        ]
        views.append(('tbu.catalog.import.wizard', 'tbu_catalog_import_wizard', ('form',), self.office))
        for model, prefix, types, user in views:
            ids = [(self.env.ref(f'tbu_catalog.view_{prefix}_{kind}').id, kind) for kind in types]
            self._assert_view_arch(model, ids, user)
        self._assert_view_arch('res.users', [(self.env.ref('base.view_users_form').id, 'form')], self.admin)
        form = self.admin.with_user(self.admin).get_view(self.env.ref('base.view_users_form').id, 'form')
        self.assertIn('tbu_faculty_ids', form['arch'])

    def _assert_view_arch(self, model, ids, user):
        data = self.env[model].with_user(user).get_views(ids)
        for view_id, kind in ids:
            for xml in (self.env['ir.ui.view'].browse(view_id).arch_db, data['views'][kind]['arch']):
                arch = etree.fromstring(xml)
                self.assertFalse(arch.xpath('descendant-or-self::*[self::tree or @attrs or @states]'))
