from datetime import date

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestTbuSystemParameter(TransactionCase):
    """Kiểm thử ràng buộc DB/ORM, tra cứu theo ngày hiệu lực, state machine và view/menu (TC-BASE-03..06)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_sys_admin = new_test_user(
            cls.env, login='tbu_qa_param_admin', groups='tbu_base.group_tbu_sys_admin'
        )
        cls.Param = cls.env['tbu.system.parameter'].with_user(cls.user_sys_admin)

    def _create_param(self, **overrides):
        vals = {
            'name': 'QA Parameter',
            'code': 'tbu.qa.sample',
            'category': 'general',
            'value_type': 'char',
            'value_raw': 'hello',
            'version': 1,
            'effective_from': '2026-01-01',
        }
        vals.update(overrides)
        return self.Param.create(vals)

    def test_01_db_and_orm_constraints(self):
        """TC-BASE-03: DB constraints (IntegrityError) and @api.constrains (ValidationError)."""
        base_rec = self._create_param(
            code='tbu.qa.constraint_test',
            version=1,
            effective_from='2026-01-01',
            effective_to='2026-12-31',
        )

        # DB UNIQUE (code, version)
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            with self.cr.savepoint():
                self._create_param(code='tbu.qa.constraint_test', version=1)

        # DB CHECK (version >= 1)
        for bad_version in (0, -1):
            with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
                with self.cr.savepoint():
                    self._create_param(code='tbu.qa.bad_ver', version=bad_version)

        # DB CHECK (effective_to IS NULL OR effective_to >= effective_from)
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            with self.cr.savepoint():
                self._create_param(
                    code='tbu.qa.bad_dates',
                    effective_from='2026-06-01',
                    effective_to='2026-05-31',
                )

        # DB Partial UniqueIndex: _active_open_end_uniq on (code) WHERE state = 'active' AND effective_to IS NULL
        self.env.cr.execute(
            """
            SELECT indexname, indexdef
            FROM pg_indexes
            WHERE tablename = 'tbu_system_parameter'
              AND indexname LIKE '%active_open_end_uniq%'
            """
        )
        idx_rows = self.env.cr.fetchall()
        self.assertTrue(idx_rows, 'Partial unique index _active_open_end_uniq must exist in PostgreSQL.')

        open_rec = self._create_param(
            code='tbu.qa.open_end_db',
            version=1,
            effective_from='2026-01-01',
            effective_to=False,
        )
        open_rec.action_activate()
        self.env.flush_all()

        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            with self.cr.savepoint():
                self.env.cr.execute(
                    """
                    INSERT INTO tbu_system_parameter
                        (name, code, category, value_type, value_raw, version, effective_from, effective_to, state)
                    VALUES
                        ('Dup Open', 'tbu.qa.open_end_db', 'general', 'char', 'x', 2, '2026-06-01', NULL, 'active')
                    """
                )

        # @api.constrains('code') format validation
        for bad_code in ('TBU.Upper', 'tbu.with space', '1tbu.digit_start', 'tbu-hyphen', 'tbu.special$'):
            with self.assertRaises(ValidationError):
                with self.cr.savepoint():
                    self._create_param(code=bad_code)

        # @api.constrains('value_type', 'value_raw') validation
        invalid_values_by_type = [
            ('int', 'abc'),
            ('int', '12.5'),
            ('int', ''),
            ('float', 'not_a_float'),
            ('float', 'NaN'),
            ('float', 'inf'),
            ('float', '-Infinity'),
            ('bool', 'yes'),
            ('bool', '2'),
            ('bool', ''),
            ('date', '2026/01/01'),
            ('date', '2026-13-01'),
            ('date', '2026-02-30'),
            ('date', 'not-a-date'),
            ('json', '{invalid_json'),
            ('json', ''),
        ]
        for idx, (vtype, vraw) in enumerate(invalid_values_by_type, start=1):
            with self.assertRaises(ValidationError, msg=f'Expected ValidationError for {vtype}={vraw!r}'):
                with self.cr.savepoint():
                    self._create_param(
                        code=f'tbu.qa.invalid_val_{idx}',
                        value_type=vtype,
                        value_raw=vraw,
                    )

        # Valid values for every supported value_type
        valid_cases = [
            ('char', '', ''),
            ('char', 'Asia/Ho_Chi_Minh', 'Asia/Ho_Chi_Minh'),
            ('int', ' -42 ', -42),
            ('float', '3.1415', 3.1415),
            ('bool', 'true', True),
            ('bool', '1', True),
            ('bool', 'FALSE', False),
            ('bool', '0', False),
            ('date', '2026-09-05', date(2026, 9, 5)),
            ('json', '{"items": [1, 2], "ok": true}', {'items': [1, 2], 'ok': True}),
        ]
        for idx, (vtype, vraw, expected) in enumerate(valid_cases, start=1):
            rec = self._create_param(
                code=f'tbu.qa.valid_val_{idx}',
                value_type=vtype,
                value_raw=vraw,
            )
            self.assertEqual(rec.get_typed_value(), expected)

        self.assertTrue(base_rec.exists())

    def test_02_overlap_prevention_and_date_lookup(self):
        """TC-BASE-04: Active date overlap detection & get_param_record/get_param_value lookup."""
        code = 'tbu.qa.overlap_lookup'

        # 1) Open-ended active record blocks activating another open-ended or future overlapping record
        open_v1 = self._create_param(
            code=code,
            version=1,
            value_type='int',
            value_raw='10',
            effective_from='2026-01-01',
            effective_to=False,
        )
        open_v1.action_activate()

        open_v2 = self._create_param(
            code=code,
            version=2,
            value_type='int',
            value_raw='20',
            effective_from='2026-06-01',
            effective_to=False,
        )
        with self.assertRaises((ValidationError, IntegrityError)), mute_logger('odoo.sql_db'):
            with self.cr.savepoint():
                open_v2.action_activate()

        bounded_overlap = self._create_param(
            code=code,
            version=3,
            value_type='int',
            value_raw='30',
            effective_from='2026-03-01',
            effective_to='2026-04-01',
        )
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                bounded_overlap.action_activate()

        # Archive open_v1 so we can test bounded sequential versions cleanly
        open_v1.action_archive()

        # Archived records must NOT block activating a new draft with overlapping dates
        seq_code = 'tbu.qa.seq_lookup'
        arch_v0 = self._create_param(
            code=seq_code,
            version=1,
            value_type='int',
            value_raw='5',
            effective_from='2025-01-01',
            effective_to='2025-12-31',
        )
        arch_v0.action_activate()
        arch_v0.action_archive()

        # Sequential active versions: v2 (2025-01-01..2025-12-31), v3 (2026-01-01..False)
        v2 = self._create_param(
            code=seq_code,
            version=2,
            value_type='int',
            value_raw='100',
            effective_from='2025-01-01',
            effective_to='2025-12-31',
        )
        v2.action_activate()

        # Boundary single-day overlap (2025-12-31) must be rejected
        bad_boundary = self._create_param(
            code=seq_code,
            version=3,
            value_type='int',
            value_raw='999',
            effective_from='2025-12-31',
            effective_to='2026-12-31',
        )
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                bad_boundary.action_activate()
        bad_boundary.unlink()

        v3 = self._create_param(
            code=seq_code,
            version=3,
            value_type='int',
            value_raw='200',
            effective_from='2026-01-01',
            effective_to=False,
        )
        v3.action_activate()

        # Extending active v2's effective_to into v3's range must fail
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                v2.write({'effective_to': '2026-01-01'})

        # Lookup by target_date & default fallback
        self.assertEqual(
            self.Param.get_param_value(seq_code, target_date='2024-12-31', default=-1),
            -1,
        )
        self.assertEqual(
            self.Param.get_param_value(seq_code, target_date='2025-01-01', default=-1),
            100,
        )
        self.assertEqual(
            self.Param.get_param_value(seq_code, target_date='2025-12-31', default=-1),
            100,
        )
        self.assertEqual(
            self.Param.get_param_value(seq_code, target_date='2026-01-01', default=-1),
            200,
        )
        self.assertEqual(
            self.Param.get_param_value(seq_code, target_date=date(2030, 5, 1), default=-1),
            200,
        )
        self.assertEqual(self.Param.get_param_record(seq_code, target_date='2025-06-15'), v2)
        self.assertEqual(self.Param.get_param_record(seq_code, target_date='2026-06-15'), v3)
        self.assertFalse(self.Param.get_param_record(''))
        self.assertEqual(
            self.Param.get_param_value('tbu.qa.does_not_exist', default='fallback'),
            'fallback',
        )

        # Verify display_value truncation (> 120 chars) and is_current computation
        long_raw = 'A' * 150
        today = fields.Date.context_today(self.Param)
        long_rec = self._create_param(
            code='tbu.qa.long_display',
            value_type='char',
            value_raw=long_raw,
            effective_from=today,
        )
        self.assertEqual(len(long_rec.display_value), 120)
        self.assertTrue(long_rec.display_value.endswith('...'))
        self.assertFalse(long_rec.is_current)
        long_rec.action_activate()
        self.assertTrue(long_rec.is_current)

    def test_03_state_machine_immutability_and_versioning(self):
        """TC-BASE-05: State machine, audit fields, immutability on active/archived, action_create_new_version."""
        rec_v1 = self._create_param(
            code='tbu.qa.lifecycle',
            version=1,
            value_type='float',
            value_raw='1.5',
            effective_from='2026-01-01',
        )
        self.assertEqual(rec_v1.state, 'draft')

        # Draft cannot jump directly via write() or create new version before activation
        with self.assertRaises(UserError):
            rec_v1.write({'state': 'active'})
        with self.assertRaises(UserError):
            rec_v1.write({'state': 'archived'})
        with self.assertRaises(UserError):
            rec_v1.action_archive()
        with self.assertRaises(UserError):
            rec_v1.action_create_new_version()

        # Draft -> Active via action_activate()
        rec_v1.action_activate()
        self.assertEqual(rec_v1.state, 'active')
        self.assertEqual(rec_v1.activated_by_id, self.user_sys_admin)
        self.assertTrue(rec_v1.activated_at)
        self.assertFalse(rec_v1.archived_by_id)
        self.assertFalse(rec_v1.archived_at)

        with self.assertRaises(UserError):
            rec_v1.action_activate()

        # Active immutability: forbid unlink, structural edits, and reverse transition
        with self.assertRaises(UserError):
            rec_v1.unlink()
        for bad_vals in (
            {'code': 'tbu.qa.lifecycle_renamed'},
            {'version': 99},
            {'value_type': 'char'},
            {'value_raw': '2.5'},
            {'effective_from': '2026-02-01'},
            {'name': 'Renamed Active'},
            {'category': 'finance'},
            {'state': 'draft'},
        ):
            with self.assertRaises(UserError):
                rec_v1.write(bad_vals)

        # Active allows closing effective_to, updating description and change_reason
        rec_v1.write({
            'effective_to': '2026-06-30',
            'description': 'Closed mid-year',
            'change_reason': 'Superseded by v2',
        })
        self.assertEqual(str(rec_v1.effective_to), '2026-06-30')

        # Create v2 from active v1
        action = rec_v1.action_create_new_version()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'tbu.system.parameter')
        rec_v2 = self.Param.browse(action['res_id'])
        self.assertEqual(rec_v2.state, 'draft')
        self.assertEqual(rec_v2.version, 2)
        self.assertEqual(rec_v2.code, rec_v1.code)
        self.assertFalse(rec_v2.activated_by_id)
        self.assertFalse(rec_v2.activated_at)
        self.assertFalse(rec_v2.archived_by_id)
        self.assertFalse(rec_v2.archived_at)

        # Active -> Archived via action_archive()
        rec_v1.action_archive()
        self.assertEqual(rec_v1.state, 'archived')
        self.assertEqual(rec_v1.archived_by_id, self.user_sys_admin)
        self.assertTrue(rec_v1.archived_at)

        with self.assertRaises(UserError):
            rec_v1.action_archive()

        # Archived is completely immutable (no write, no unlink)
        with self.assertRaises(UserError):
            rec_v1.unlink()
        for bad_vals in (
            {'description': 'Edit archived'},
            {'change_reason': 'Edit archived'},
            {'effective_to': '2026-07-31'},
            {'state': 'active'},
            {'state': 'draft'},
        ):
            with self.assertRaises(UserError):
                rec_v1.write(bad_vals)

        # Creating a new version from archived v1 when v2 exists must set version = max + 1 = 3
        action_v3 = rec_v1.action_create_new_version()
        rec_v3 = self.Param.browse(action_v3['res_id'])
        self.assertEqual(rec_v3.state, 'draft')
        self.assertEqual(rec_v3.version, 3)

        # copy() / copy_data() must also increment version and stay draft
        rec_v4 = rec_v3.copy({'effective_from': '2026-07-01', 'effective_to': False})
        self.assertEqual(rec_v4.state, 'draft')
        self.assertEqual(rec_v4.version, 4)

        # Draft records can be freely edited and deleted
        rec_v4.write({'value_raw': '9.9'})
        v4_id = rec_v4.id
        rec_v4.unlink()
        self.assertFalse(self.Param.search([('id', '=', v4_id)]))

    def test_04_views_menus_and_seed_data(self):
        """TC-BASE-06: Odoo 20 XML views (no <tree>/attrs/states), menus, Form/get_views, and seed data."""
        view_list = self.env.ref('tbu_base.tbu_system_parameter_view_list')
        view_form = self.env.ref('tbu_base.tbu_system_parameter_view_form')
        view_search = self.env.ref('tbu_base.tbu_system_parameter_view_search')
        action = self.env.ref('tbu_base.action_tbu_system_parameter')

        self.assertEqual(view_list.type, 'list')
        self.assertEqual(view_form.type, 'form')
        self.assertEqual(view_search.type, 'search')
        self.assertEqual(action.res_model, 'tbu.system.parameter')
        self.assertEqual(action.view_mode, 'list,form')

        all_views = self.env['ir.ui.view'].search([('model', '=', 'tbu.system.parameter')])
        self.assertTrue(all_views)
        for view in all_views:
            arch = view.arch_db or ''
            self.assertNotIn('<tree', arch)
            self.assertNotIn('</tree>', arch)
            self.assertNotIn('attrs=', arch)
            self.assertNotIn('states=', arch)

        views_payload = self.Param.get_views([
            (view_list.id, 'list'),
            (view_form.id, 'form'),
            (view_search.id, 'search'),
        ])
        self.assertIn('list', views_payload['views'])
        self.assertIn('form', views_payload['views'])
        self.assertIn('search', views_payload['views'])
        self.assertNotIn('<tree', views_payload['views']['list']['arch'])
        self.assertNotIn('attrs=', views_payload['views']['form']['arch'])
        self.assertNotIn('states=', views_payload['views']['form']['arch'])

        # Render Form in draft and active states
        with Form(self.Param, view='tbu_base.tbu_system_parameter_view_form') as param_form:
            param_form.name = 'Form Created Param'
            param_form.code = 'tbu.qa.form_created'
            param_form.category = 'general'
            param_form.value_type = 'int'
            param_form.value_raw = '77'
            param_form.effective_from = '2026-01-01'
            param_form.description = 'Created via Form'
            created = param_form.save()

        self.assertEqual(created.state, 'draft')
        self.assertEqual(created.version, 1)
        self.assertEqual(created.get_typed_value(), 77)

        created.action_activate()
        with Form(created, view='tbu_base.tbu_system_parameter_view_form') as active_form:
            active_form.effective_to = '2026-12-31'
            active_form.change_reason = 'Updated via active Form'
            active_form.save()
        self.assertEqual(str(created.effective_to), '2026-12-31')

        # Menus hierarchy
        menu_root = self.env.ref('tbu_base.menu_tbu_root')
        menu_config = self.env.ref('tbu_base.menu_tbu_config')
        menu_param = self.env.ref('tbu_base.menu_tbu_system_parameter')
        self.assertTrue(menu_root.exists())
        self.assertEqual(menu_config.parent_id, menu_root)
        self.assertEqual(menu_param.parent_id, menu_config)
        self.assertEqual(menu_param.action, action)

        # Seed data verification
        tz_param = self.env.ref('tbu_base.param_tbu_system_timezone')
        maint_param = self.env.ref('tbu_base.param_tbu_portal_maintenance_mode')
        self.assertEqual(tz_param.code, 'tbu.system.timezone')
        self.assertEqual(tz_param.state, 'active')
        self.assertEqual(maint_param.code, 'tbu.portal.maintenance_mode')
        self.assertEqual(maint_param.state, 'active')
        self.assertEqual(
            self.Param.get_param_value('tbu.system.timezone', target_date='2026-06-01'),
            'Asia/Ho_Chi_Minh',
        )
        self.assertIs(
            self.Param.get_param_value('tbu.portal.maintenance_mode', target_date='2026-06-01'),
            False,
        )
