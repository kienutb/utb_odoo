from odoo.addons.mail.tests.common import MockEmail
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import PeopleCase


@tagged('post_install', '-at_install')
class TestPeopleWizard(PeopleCase, MockEmail):

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_05_wizard_sandbox_provision(self):
        """TC-PPL-05: Sandbox portal provisioning for student & lecturer with zero SMTP emails."""
        student = self.create_student(
            'SV-WIZ-01',
            name='Lê Thị Sandbox',
            school_email='sv.wiz01@sv.tbu.edu.vn',
            personal_email='private.sv.wiz01@gmail.com',
            personal_phone='0909998887',
            national_id='079205001234',
        )
        student_no_school_email = self.create_student(
            'SV-WIZ-02',
            school_email=False,
            personal_email='private.sv.wiz02@gmail.com',
        )

        # default_get must never pull personal_email.
        WizModel = self.env['tbu.portal.account.wizard'].with_user(self.office)
        defaults_no_email = WizModel.with_context(
            active_model='tbu.student', active_id=student_no_school_email.id,
        ).default_get(['target_type', 'student_id', 'login', 'portal_email'])
        self.assertEqual(defaults_no_email['target_type'], 'student')
        self.assertEqual(defaults_no_email['student_id'], student_no_school_email.id)
        self.assertEqual(defaults_no_email['login'], 'sv-wiz-02')
        self.assertFalse(defaults_no_email.get('portal_email'))

        wizard_sv = WizModel.with_context(
            active_model='tbu.student', active_id=student.id,
        ).create({'initial_password': 'TempSandboxPassword!2026'})
        self.assertTrue(wizard_sv.sandbox_mode)
        self.assertEqual(wizard_sv.login, 'sv.wiz01@sv.tbu.edu.vn')
        self.assertEqual(wizard_sv.portal_email, 'sv.wiz01@sv.tbu.edu.vn')

        MailMail = self.env['mail.mail'].sudo()
        initial_mail_count = MailMail.search_count([])

        with self.mock_mail_gateway():
            wizard_sv.action_provision_portal_account()
            self.assertEqual(self._mails, [])
            self.assertEqual(len(self._new_mails), 0)
            self.assertEqual(self.send_email_mocked.call_count, 0)
            self.assertEqual(self.mail_mail_create_mocked.call_count, 0)
            self.assertEqual(self.mail_mail_private_send_mocked.call_count, 0)

        self.assertEqual(MailMail.search_count([]), initial_mail_count)
        self.assertEqual(wizard_sv.state, 'done')
        self.assertFalse(wizard_sv.initial_password)
        sv_user = student.user_id
        self.assertTrue(sv_user)
        self.assertEqual(wizard_sv.created_user_id, sv_user)
        self.assertTrue(sv_user.share)
        self.assertTrue(sv_user._is_portal())
        self.assertTrue(sv_user.has_group('tbu_base.group_tbu_student'))
        self.assertFalse(sv_user.has_group('tbu_base.group_tbu_lecturer'))
        self.assertEqual(sv_user.partner_id, student.partner_id)
        self.assertEqual(student.partner_id.email, 'sv.wiz01@sv.tbu.edu.vn')
        for empty_field in ('phone', 'street', 'vat', 'comment'):
            self.assertFalse(student.partner_id[empty_field])
        self.assertEqual(sv_user.with_user(sv_user)._get_tbu_student(), student)
        self.assertEqual(sv_user.with_user(sv_user).tbu_student_id, student)

        # Cannot re-run same wizard or re-provision student who already has user_id.
        with self.assertRaises(UserError):
            wizard_sv.action_provision_portal_account()
        wizard_sv_dup = WizModel.create({
            'target_type': 'student',
            'student_id': student.id,
            'login': 'sv.wiz01.dup',
            'portal_email': 'sv.wiz01.dup@sv.tbu.edu.vn',
        })
        with self.assertRaises(UserError):
            wizard_sv_dup.action_provision_portal_account()

        # Cannot provision for archived student.
        student_no_school_email.write({'active': False})
        wizard_arch = WizModel.create({
            'target_type': 'student',
            'student_id': student_no_school_email.id,
            'login': 'sv.wiz02',
            'portal_email': 'sv.wiz02@sv.tbu.edu.vn',
        })
        with self.assertRaises(UserError):
            wizard_arch.action_provision_portal_account()

        # Provision Portal user for a lecturer who already has an Internal HR employee link.
        hr_emp = self.create_employee('GV HR Internal', user_id=self.leader.id)
        lecturer = self.create_lecturer(
            'GV-WIZ-01',
            name='PGS. Phạm Văn C',
            employee_id=hr_emp.id,
            work_email='gv.wiz01@tbu.edu.vn',
            personal_email='private.gv.wiz01@gmail.com',
        )
        wizard_gv = WizModel.with_context(
            active_model='tbu.lecturer', active_id=lecturer.id,
        ).create({})
        self.assertEqual(wizard_gv.target_type, 'lecturer')
        self.assertEqual(wizard_gv.login, 'gv.wiz01@tbu.edu.vn')
        self.assertEqual(wizard_gv.portal_email, 'gv.wiz01@tbu.edu.vn')

        with self.mock_mail_gateway():
            wizard_gv.action_provision_portal_account()
            self.assertEqual(self._mails, [])
            self.assertEqual(len(self._new_mails), 0)
            self.assertEqual(self.send_email_mocked.call_count, 0)
            self.assertEqual(self.mail_mail_create_mocked.call_count, 0)

        self.assertEqual(MailMail.search_count([]), initial_mail_count)
        gv_user = lecturer.user_id
        self.assertTrue(gv_user)
        self.assertTrue(gv_user.share)
        self.assertTrue(gv_user.has_group('tbu_base.group_tbu_lecturer'))
        self.assertFalse(gv_user.has_group('tbu_base.group_tbu_student'))
        self.assertEqual(hr_emp.user_id, self.leader)
        self.assertNotEqual(gv_user, hr_emp.user_id)
        self.assertNotEqual(gv_user.partner_id, hr_emp.user_id.partner_id)
        if hr_emp.work_contact_id:
            self.assertNotEqual(gv_user.partner_id, hr_emp.work_contact_id)
        self.assertEqual(gv_user.with_user(gv_user)._get_tbu_lecturer(), lecturer)
        self.assertEqual(gv_user.with_user(gv_user).tbu_lecturer_id, lecturer)

        # Cannot re-provision lecturer who already has user_id.
        wizard_gv_dup = WizModel.create({
            'target_type': 'lecturer',
            'lecturer_id': lecturer.id,
            'login': 'gv.wiz01.dup',
            'portal_email': 'gv.wiz01.dup@tbu.edu.vn',
        })
        with self.assertRaises(UserError):
            wizard_gv_dup.action_provision_portal_account()

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_06_wizard_anti_overwrite_and_access(self):
        """TC-PPL-06: Wizard blocks overwriting Internal users and enforces ACL/owner restrictions."""
        student = self.create_student('SV-WIZ-06', school_email='sv.wiz06@sv.tbu.edu.vn')
        lecturer = self.create_lecturer('GV-WIZ-06', work_email='gv.wiz06@tbu.edu.vn')

        WizOffice = self.env['tbu.portal.account.wizard'].with_user(self.office)

        # Collision with Internal user (login, case-insensitive login, or email) -> UserError.
        for bad_login, bad_email in (
            (self.leader.login, 'nonexistent.portal@sv.tbu.edu.vn'),
            (self.leader.login.upper(), 'nonexistent2.portal@sv.tbu.edu.vn'),
            ('new.portal.login', self.admin.email),
        ):
            wiz_collision = WizOffice.create({
                'target_type': 'student',
                'student_id': student.id,
                'login': bad_login,
                'portal_email': bad_email,
            })
            with self.assertRaises(UserError):
                wiz_collision.action_provision_portal_account()
            self.assertFalse(self.leader.share)
            self.assertFalse(self.admin.share)
            self.assertFalse(student.user_id)

        # Collision with existing Portal user login/email -> UserError.
        existing_portal = self.new_role_user('student', '_existing_wiz06')
        wiz_portal_dup = WizOffice.create({
            'target_type': 'lecturer',
            'lecturer_id': lecturer.id,
            'login': existing_portal.login,
            'portal_email': 'unique.gv06@tbu.edu.vn',
        })
        with self.assertRaises(UserError):
            wiz_portal_dup.action_provision_portal_account()

        # Legitimate wizard created by self.office (kept in draft to test unauthorized access).
        draft_wiz = WizOffice.create({
            'target_type': 'student',
            'student_id': student.id,
            'login': 'sv.wiz06',
            'portal_email': 'sv.wiz06@sv.tbu.edu.vn',
        })

        # Owner restriction: another academic_office user or sys_admin cannot read/write/unlink/run it.
        for other_user in (self.second_office, self.admin):
            with self.assertRaises(AccessError):
                draft_wiz.with_user(other_user).read(['login'])
            with self.assertRaises(AccessError):
                draft_wiz.with_user(other_user).write({'login': 'hijacked'})
            with self.assertRaises(AccessError):
                draft_wiz.with_user(other_user).unlink()
            with self.assertRaises(AccessError):
                draft_wiz.with_user(other_user).action_provision_portal_account()

        # sys_admin has read-only on tbu.student so target.check_access('write') blocks provisioning.
        wiz_sys_admin = self.env['tbu.portal.account.wizard'].with_user(self.admin).create({
            'target_type': 'student',
            'student_id': student.id,
            'login': 'sv.wiz06.sys',
            'portal_email': 'sv.wiz06.sys@sv.tbu.edu.vn',
        })
        with self.assertRaises(AccessError):
            wiz_sys_admin.action_provision_portal_account()

        # Denied roles cannot create, read, or execute the wizard.
        student_portal = self.new_role_user('student', '_wiz06_caller')
        lecturer_portal = self.new_role_user('lecturer', '_wiz06_caller')
        denied_users = (
            self.leader,
            self.accountant,
            student_portal,
            lecturer_portal,
            self.plain_internal,
            self.plain_portal,
        )
        for denied_user in denied_users:
            with self.subTest(role=denied_user.login):
                WizDenied = self.env['tbu.portal.account.wizard'].with_user(denied_user)
                with self.assertRaises(AccessError):
                    WizDenied.create({
                        'target_type': 'student',
                        'student_id': student.id,
                        'login': 'denied.login',
                        'portal_email': 'denied@sv.tbu.edu.vn',
                    })
                with self.assertRaises(AccessError):
                    draft_wiz.with_user(denied_user).read(['login'])
                with self.assertRaises(AccessError):
                    draft_wiz.with_user(denied_user).action_provision_portal_account()
