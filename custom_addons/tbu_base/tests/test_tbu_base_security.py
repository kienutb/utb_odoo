from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestTbuBaseSecurity(TransactionCase):
    """Kiểm thử ma trận phân quyền 6 nhóm TBU-UIS, disjoint_ids và Default-Deny (TC-BASE-01, TC-BASE-02)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category = cls.env.ref('tbu_base.module_category_tbu_uis')

        cls.priv_sys_admin = cls.env.ref('tbu_base.res_groups_privilege_tbu_sys_admin')
        cls.priv_academic_office = cls.env.ref('tbu_base.res_groups_privilege_tbu_academic_office')
        cls.priv_faculty_leader = cls.env.ref('tbu_base.res_groups_privilege_tbu_faculty_leader')
        cls.priv_accountant = cls.env.ref('tbu_base.res_groups_privilege_tbu_accountant')
        cls.priv_lecturer = cls.env.ref('tbu_base.res_groups_privilege_tbu_lecturer')
        cls.priv_student = cls.env.ref('tbu_base.res_groups_privilege_tbu_student')

        cls.group_sys_admin = cls.env.ref('tbu_base.group_tbu_sys_admin')
        cls.group_academic_office = cls.env.ref('tbu_base.group_tbu_academic_office')
        cls.group_faculty_leader = cls.env.ref('tbu_base.group_tbu_faculty_leader')
        cls.group_accountant = cls.env.ref('tbu_base.group_tbu_accountant')
        cls.group_lecturer = cls.env.ref('tbu_base.group_tbu_lecturer')
        cls.group_student = cls.env.ref('tbu_base.group_tbu_student')

        # 8 users covering all 6 TBU roles + plain internal + plain portal
        cls.user_sys_admin = new_test_user(
            cls.env, login='tbu_qa_sys_admin', groups='tbu_base.group_tbu_sys_admin'
        )
        cls.user_academic_office = new_test_user(
            cls.env, login='tbu_qa_academic_office', groups='tbu_base.group_tbu_academic_office'
        )
        cls.user_faculty_leader = new_test_user(
            cls.env, login='tbu_qa_faculty_leader', groups='tbu_base.group_tbu_faculty_leader'
        )
        cls.user_accountant = new_test_user(
            cls.env, login='tbu_qa_accountant', groups='tbu_base.group_tbu_accountant'
        )
        cls.user_lecturer = new_test_user(
            cls.env, login='tbu_qa_lecturer', groups='tbu_base.group_tbu_lecturer'
        )
        cls.user_student = new_test_user(
            cls.env, login='tbu_qa_student', groups='tbu_base.group_tbu_student'
        )
        cls.user_base_internal = new_test_user(
            cls.env, login='tbu_qa_base_internal', groups='base.group_user'
        )
        cls.user_base_portal = new_test_user(
            cls.env, login='tbu_qa_base_portal', groups='base.group_portal'
        )

        # Sample parameter records across all 3 lifecycle states
        Param = cls.env['tbu.system.parameter'].with_user(cls.user_sys_admin)
        cls.param_draft = Param.create({
            'name': 'QA Draft Parameter',
            'code': 'tbu.qa.sec_draft',
            'category': 'general',
            'value_type': 'char',
            'value_raw': 'draft_val',
            'effective_from': '2026-01-01',
        })
        cls.param_active = Param.create({
            'name': 'QA Active Parameter',
            'code': 'tbu.qa.sec_active',
            'category': 'academic',
            'value_type': 'int',
            'value_raw': '42',
            'effective_from': '2026-01-01',
        })
        cls.param_active.action_activate()

        cls.param_archived = Param.create({
            'name': 'QA Archived Parameter',
            'code': 'tbu.qa.sec_archived',
            'category': 'finance',
            'value_type': 'char',
            'value_raw': 'old_val',
            'effective_from': '2025-01-01',
            'effective_to': '2025-12-31',
        })
        cls.param_archived.action_activate()
        cls.param_archived.action_archive()

    def test_01_security_structure_and_disjoint_groups(self):
        """TC-BASE-01: Category, 6 privileges, 6 groups with privilege_id, and Internal/Portal disjoint_ids."""
        self.assertEqual(self.category.name, 'TBU-UIS')
        self.assertEqual(self.category.sequence, 15)

        privilege_specs = [
            (self.priv_sys_admin, 'Quản trị kỹ thuật', 10),
            (self.priv_academic_office, 'Phòng Đào tạo', 20),
            (self.priv_faculty_leader, 'Lãnh đạo Khoa', 30),
            (self.priv_accountant, 'Kế toán', 40),
            (self.priv_lecturer, 'Giảng viên', 50),
            (self.priv_student, 'Sinh viên', 60),
        ]
        for priv, expected_name, expected_seq in privilege_specs:
            self.assertTrue(priv.exists())
            self.assertEqual(priv.category_id, self.category)
            self.assertEqual(priv.name, expected_name)
            self.assertEqual(priv.sequence, expected_seq)

        group_system = self.env.ref('base.group_system')
        group_user = self.env.ref('base.group_user')
        group_portal = self.env.ref('base.group_portal')

        group_specs = [
            (self.group_sys_admin, 'Admin kỹ thuật', self.priv_sys_admin, group_system),
            (self.group_academic_office, 'Phòng Đào tạo', self.priv_academic_office, group_user),
            (self.group_faculty_leader, 'Lãnh đạo Khoa', self.priv_faculty_leader, group_user),
            (self.group_accountant, 'Kế toán', self.priv_accountant, group_user),
            (self.group_lecturer, 'Giảng viên', self.priv_lecturer, group_portal),
            (self.group_student, 'Sinh viên', self.priv_student, group_portal),
        ]
        for group, expected_name, expected_priv, expected_implied in group_specs:
            self.assertTrue(group.exists())
            self.assertEqual(group.name, expected_name)
            self.assertEqual(group.privilege_id, expected_priv)
            self.assertIn(expected_implied, group.implied_ids)

        # Default admin/root membership on sys_admin (user_root has active=False)
        sys_admin_users = self.group_sys_admin.with_context(active_test=False).user_ids
        self.assertIn(self.env.ref('base.user_root'), sys_admin_users)
        self.assertIn(self.env.ref('base.user_admin'), sys_admin_users)

        # Internal vs Portal share flag verification
        for internal_user in (
            self.user_sys_admin,
            self.user_academic_office,
            self.user_faculty_leader,
            self.user_accountant,
        ):
            self.assertFalse(internal_user.share)
        for portal_user in (self.user_lecturer, self.user_student):
            self.assertTrue(portal_user.share)

        # Disjoint check: combining Internal (academic_office) + Portal (student / lecturer) must fail
        for portal_group in (self.group_student, self.group_lecturer):
            with self.assertRaises(ValidationError):
                with self.cr.savepoint():
                    self.env['res.users'].create({
                        'name': 'Disjoint Conflict User',
                        'login': f'tbu_qa_disjoint_{portal_group.id}',
                        'email': f'disjoint_{portal_group.id}@example.com',
                        'group_ids': [
                            Command.link(self.group_academic_office.id),
                            Command.link(portal_group.id),
                        ],
                    })

            with self.assertRaises(ValidationError):
                with self.cr.savepoint():
                    self.user_academic_office.write({
                        'group_ids': [Command.link(portal_group.id)],
                    })

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_02_default_deny_blocked_groups(self):
        """TC-BASE-02a: base.group_user, base.group_portal, lecturer, student are denied all C/R/U/D."""
        blocked_users = (
            self.user_base_internal,
            self.user_base_portal,
            self.user_lecturer,
            self.user_student,
        )
        for user in blocked_users:
            Param = self.env['tbu.system.parameter'].with_user(user)

            with self.assertRaises(AccessError):
                Param.search([])

            with self.assertRaises(AccessError):
                self.param_active.with_user(user).read(['code', 'value_raw'])

            with self.assertRaises(AccessError):
                self.param_draft.with_user(user).read(['code', 'value_raw'])

            with self.assertRaises(AccessError):
                Param.get_param_record('tbu.qa.sec_active', target_date='2026-02-01')

            with self.assertRaises(AccessError):
                Param.get_param_value('tbu.qa.sec_active', target_date='2026-02-01')

            with self.assertRaises(AccessError):
                Param.create({
                    'name': 'Unauthorized',
                    'code': f'tbu.qa.unauth_{user.id}',
                    'value_type': 'char',
                    'value_raw': 'x',
                })

            with self.assertRaises(AccessError):
                self.param_draft.with_user(user).write({'description': 'hack'})

            with self.assertRaises(AccessError):
                self.param_active.with_user(user).write({'description': 'hack'})

            with self.assertRaises(AccessError):
                self.param_draft.with_user(user).unlink()

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_03_internal_read_only_groups(self):
        """TC-BASE-02b: academic_office, faculty_leader, accountant can only read active records."""
        read_only_users = (
            self.user_academic_office,
            self.user_faculty_leader,
            self.user_accountant,
        )
        for user in read_only_users:
            Param = self.env['tbu.system.parameter'].with_user(user)

            found = Param.search([])
            self.assertIn(self.param_active, found)
            self.assertNotIn(self.param_draft, found)
            self.assertNotIn(self.param_archived, found)

            data = self.param_active.with_user(user).read(['code', 'value_raw'])
            self.assertEqual(data[0]['code'], 'tbu.qa.sec_active')
            self.assertEqual(
                Param.get_param_value('tbu.qa.sec_active', target_date='2026-02-01'),
                42,
            )

            # Domain restriction hides draft and archived on direct read
            with self.assertRaises(AccessError):
                self.param_draft.with_user(user).read(['code'])

            with self.assertRaises(AccessError):
                self.param_archived.with_user(user).read(['code'])

            # No C/U/D or lifecycle action permissions
            with self.assertRaises(AccessError):
                Param.create({
                    'name': 'Forbidden Create',
                    'code': f'tbu.qa.ro_create_{user.id}',
                    'value_type': 'char',
                    'value_raw': 'no',
                })

            with self.assertRaises(AccessError):
                self.param_active.with_user(user).write({'description': 'forbidden'})

            with self.assertRaises(AccessError):
                self.param_draft.with_user(user).write({'description': 'forbidden'})

            with self.assertRaises(AccessError):
                self.param_draft.with_user(user).unlink()

            with self.assertRaises(AccessError):
                self.param_draft.with_user(user).action_activate()

            with self.assertRaises(AccessError):
                self.param_active.with_user(user).action_archive()

            with self.assertRaises(AccessError):
                self.param_active.with_user(user).action_create_new_version()

    def test_04_sys_admin_full_crud(self):
        """TC-BASE-02c: group_tbu_sys_admin has full C/R/U/D subject to ORM lifecycle rules."""
        Param = self.env['tbu.system.parameter'].with_user(self.user_sys_admin)

        all_seen = Param.search([])
        self.assertIn(self.param_draft, all_seen)
        self.assertIn(self.param_active, all_seen)
        self.assertIn(self.param_archived, all_seen)

        rec = Param.create({
            'name': 'SysAdmin Managed Param',
            'code': 'tbu.qa.sysadmin_crud',
            'category': 'general',
            'value_type': 'int',
            'value_raw': '100',
            'effective_from': '2026-01-01',
        })
        rec.write({'value_raw': '200', 'description': 'Updated in draft'})
        self.assertEqual(rec.value_raw, '200')

        rec.action_activate()
        self.assertEqual(rec.state, 'active')

        rec.write({'effective_to': '2026-12-31', 'change_reason': 'Year end close'})
        self.assertEqual(str(rec.effective_to), '2026-12-31')

        rec.action_archive()
        self.assertEqual(rec.state, 'archived')

        deletable_draft = Param.create({
            'name': 'Deletable Draft',
            'code': 'tbu.qa.sysadmin_delete',
            'value_type': 'char',
            'value_raw': 'tmp',
        })
        deletable_id = deletable_draft.id
        deletable_draft.unlink()
        self.assertFalse(Param.search([('id', '=', deletable_id)]))
