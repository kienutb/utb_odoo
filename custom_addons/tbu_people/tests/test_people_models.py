from datetime import timedelta

from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import PeopleCase


@tagged('post_install', '-at_install')
class TestPeopleModels(PeopleCase):

    @mute_logger('odoo.sql_db')
    def test_01_crud_uniqueness_and_partner(self):
        """TC-PPL-01: CRUD SV/GV, unique codes/CCCD, format & date validations, minimal res.partner."""
        student = self.create_student(
            'SV-001',
            name='Nguyễn Văn A',
            national_id='012345678901',
            date_of_birth='2005-05-10',
            admission_date='2023-09-05',
            gender='male',
            personal_phone='0901234567',
            personal_email='sv001.private@gmail.com',
            permanent_address='Số 1 Đường Thường Trú, Hà Nội',
            current_address='KTX Khu A',
            guardian_name='Nguyễn Văn Phụ Huynh',
            guardian_phone='0987654321',
        )
        self.assertEqual(student.display_name, '[SV-001] Nguyễn Văn A')
        self.assertIn(student.id, [rec_id for rec_id, _ in student.name_search('SV-001')])

        partner = student.partner_id
        self.assertTrue(partner)
        self.assertFalse(partner.is_company)
        self.assertEqual(partner.name, 'Nguyễn Văn A')
        self.assertEqual(partner.ref, 'SV-001')
        self.assertTrue(partner.active)
        for empty_field in ('email', 'phone', 'street', 'city', 'vat', 'comment'):
            self.assertFalse(partner[empty_field])

        student.write({'name': 'Nguyễn Văn A Mới', 'student_code': 'SV-001A', 'active': False})
        self.assertEqual(partner.name, 'Nguyễn Văn A Mới')
        self.assertEqual(partner.ref, 'SV-001A')
        self.assertFalse(partner.active)
        self.assertFalse(partner.email)
        self.assertFalse(partner.phone)
        self.assertFalse(partner.street)
        with self.assertRaises(ValidationError):
            student.write({'partner_id': False})

        lecturer = self.create_lecturer(
            'GV-001',
            name='TS. Trần Thị B',
            national_id='123456789',
            date_of_birth='1982-03-20',
            academic_title='assoc_prof',
            degree='doctor',
            personal_phone='0912345678',
            personal_email='gv001.private@gmail.com',
            address='Số 9 Đường Giảng Viên, Hà Nội',
        )
        self.assertEqual(lecturer.display_name, '[GV-001] TS. Trần Thị B')
        self.assertIn(lecturer.id, [rec_id for rec_id, _ in lecturer.name_search('GV-001')])

        # Case-insensitive unique student_code / lecturer_code.
        with self.assertRaises(IntegrityError):
            self.create_student('sv-001a')
            self.env.flush_all()
        with self.assertRaises(IntegrityError):
            self.create_lecturer('gv-001')
            self.env.flush_all()

        # Non-empty national_id uniqueness (trimmed), while empty/False national_id allows multiple rows.
        with self.assertRaises(IntegrityError):
            self.create_student('SV-002', national_id=' 012345678901 ')
            self.env.flush_all()
        with self.assertRaises(IntegrityError):
            self.create_lecturer('GV-002', national_id=' 123456789 ')
            self.env.flush_all()
        s_empty_1 = self.create_student('SV-EMPTY-1', national_id=False)
        s_empty_2 = self.create_student('SV-EMPTY-2', national_id='   ')
        l_empty_1 = self.create_lecturer('GV-EMPTY-1', national_id=False)
        l_empty_2 = self.create_lecturer('GV-EMPTY-2', national_id='')
        self.assertTrue((s_empty_1 | s_empty_2).exists())
        self.assertTrue((l_empty_1 | l_empty_2).exists())

        # Code regex validation.
        for bad_code in ('SV 01', 'SV@01', 'SV_VIỆT', '   '):
            with self.assertRaises(ValidationError):
                self.create_student(bad_code)
            with self.assertRaises(ValidationError):
                self.create_lecturer(bad_code)

        # National ID regex validation (must be 9 or 12 digits).
        for bad_nid in ('12345678', '1234567890', '0123456789012', '01234567890A'):
            with self.assertRaises(ValidationError):
                self.create_student('SV-BAD-NID', national_id=bad_nid)
            with self.assertRaises(ValidationError):
                self.create_lecturer('GV-BAD-NID', national_id=bad_nid)

        # Date of birth & admission_date validation.
        today = fields.Date.context_today(student)
        for bad_dob in ('1899-12-31', today, today + timedelta(days=1)):
            with self.assertRaises(ValidationError):
                self.create_student('SV-BAD-DOB', date_of_birth=bad_dob)
            with self.assertRaises(ValidationError):
                self.create_lecturer('GV-BAD-DOB', date_of_birth=bad_dob)
        with self.assertRaises(ValidationError):
            self.create_student('SV-BAD-ADM', date_of_birth='2005-05-10', admission_date='2005-05-10')
        with self.assertRaises(ValidationError):
            self.create_student('SV-BAD-ADM2', date_of_birth='2005-05-10', admission_date='2005-05-09')

    def test_archive_student_with_active_portal_user(self):
        user = self.new_role_user('student', '_archive')
        student = self.create_student(
            'SV-ARCHIVE', partner_id=user.partner_id.id, user_id=user.id,
        )
        portal_user = user.with_user(user)

        self.assertEqual(portal_user._get_tbu_student().id, student.id)
        student.write({'active': False})
        self.assertFalse(student.active)
        self.assertTrue(user.active)
        self.assertTrue(user.partner_id.active)
        self.assertFalse(portal_user._get_tbu_student())

        student.write({'active': True})
        self.assertEqual(portal_user._get_tbu_student().id, student.id)

    def test_02_org_consistency_and_admin_class(self):
        """TC-PPL-02: Faculty/department/major/cohort/class consistency & tbu.admin.class extension."""
        # Student class mismatch on major or cohort -> ValidationError.
        class_same_cohort_other_major = self.create_catalog_entry(
            'tbu.admin.class', 'PPL-CLS-MISMATCH-MAJ', major_id=self.major_b.id, cohort_id=self.cohort_a.id,
        )
        class_other_cohort_same_major = self.create_catalog_entry(
            'tbu.admin.class', 'PPL-CLS-MISMATCH-COH', major_id=self.major_a.id, cohort_id=self.cohort_b.id,
        )
        with self.assertRaises(ValidationError):
            self.create_student('SV-MIS-MAJ', admin_class_id=class_same_cohort_other_major.id)
        with self.assertRaises(ValidationError):
            self.create_student('SV-MIS-COH', admin_class_id=class_other_cohort_same_major.id)

        student = self.create_student('SV-ORG-01')
        self.assertEqual(student.faculty_id, self.faculty_a)
        with self.assertRaises(AccessError):
            student.write({'faculty_id': self.faculty_b.id})

        student.write({'admin_class_id': False, 'major_id': self.major_b.id})
        self.assertEqual(student.faculty_id, self.faculty_b)

        # Lecturer department must match faculty_id.
        with self.assertRaises(ValidationError):
            self.create_lecturer('GV-MIS-DEPT', faculty_id=self.faculty_a.id, department_id=self.dept_b.id)

        # tbu.admin.class advisor_id must be active and in the same faculty.
        lecturer_a = self.create_lecturer('GV-ADV-A', faculty_id=self.faculty_a.id, department_id=self.dept_a.id)
        lecturer_b = self.create_lecturer('GV-ADV-B', faculty_id=self.faculty_b.id, department_id=self.dept_b.id)
        lecturer_inactive = self.create_lecturer(
            'GV-ADV-INACT', faculty_id=self.faculty_a.id, department_id=self.dept_a.id, active=False,
        )
        with self.assertRaises(ValidationError):
            self.class_a.write({'advisor_id': lecturer_b.id})
        with self.assertRaises(ValidationError):
            self.class_a.write({'advisor_id': lecturer_inactive.id})
        self.class_a.write({'advisor_id': lecturer_a.id})
        self.assertEqual(self.class_a.advisor_id, lecturer_a)

        # student_ids and student_count (active students only).
        s1 = self.create_student('SV-CNT-1')
        s2 = self.create_student('SV-CNT-2')
        s_arch = self.create_student('SV-CNT-3', active=False)
        self.class_a.invalidate_recordset(['student_ids', 'student_count'])
        self.assertIn(s1, self.class_a.student_ids)
        self.assertIn(s2, self.class_a.student_ids)
        self.assertEqual(self.class_a.student_count, 2)
        s2.write({'active': False})
        self.class_a.invalidate_recordset(['student_count'])
        self.assertEqual(self.class_a.student_count, 1)
        self.assertTrue(s_arch.exists())

    @mute_logger('odoo.sql_db')
    def test_03_lecturer_hr_portal_and_disjoint_links(self):
        """TC-PPL-03: Separate hr.employee (Internal) vs Portal user on tbu.lecturer & anti-sharing guards."""
        emp = self.create_employee('Nhân sự GV', user_id=self.leader.id)
        gv_portal_user = self.new_role_user('lecturer', '_p03')
        lecturer = self.create_lecturer(
            'GV-DUAL-01',
            employee_id=emp.id,
            user_id=gv_portal_user.id,
        )
        self.assertEqual(lecturer.employee_id, emp)
        self.assertEqual(emp.user_id, self.leader)
        self.assertFalse(emp.user_id.share)
        self.assertEqual(lecturer.user_id, gv_portal_user)
        self.assertTrue(lecturer.user_id.share)
        self.assertNotEqual(emp.user_id, lecturer.user_id)

        # Duplicate employee_id or user_id across lecturers is blocked at DB level.
        with self.assertRaises(IntegrityError):
            self.create_lecturer('GV-DUP-EMP', employee_id=emp.id)
            self.env.flush_all()
        with self.assertRaises(IntegrityError):
            self.create_lecturer('GV-DUP-USR', user_id=gv_portal_user.id)
            self.env.flush_all()

        # Duplicate user_id / partner_id across students is blocked.
        sv_portal_user = self.new_role_user('student', '_p03')
        sv_1 = self.create_student('SV-LINK-1', partner_id=sv_portal_user.partner_id.id, user_id=sv_portal_user.id)
        with self.assertRaises(IntegrityError):
            self.create_student('SV-DUP-PRT', partner_id=sv_1.partner_id.id)
            self.env.flush_all()
        with self.assertRaises((IntegrityError, ValidationError)):
            self.create_student('SV-DUP-USR', user_id=sv_portal_user.id)
            self.env.flush_all()

        # Disallow same Portal user assigned to both SV and GV.
        with self.assertRaises(ValidationError):
            self.create_lecturer('GV-CROSS-SV', user_id=sv_portal_user.id)
        with self.assertRaises(ValidationError):
            self.create_student('SV-CROSS-GV', partner_id=gv_portal_user.partner_id.id)
        with self.assertRaises(ValidationError):
            self.create_student('SV-CROSS-GV2', user_id=gv_portal_user.id)

        # Disallow assigning both group_tbu_student and group_tbu_lecturer to one user.
        lecturer_group = self.env.ref('tbu_base.group_tbu_lecturer')
        with self.assertRaises(ValidationError):
            sv_portal_user.write({'group_ids': [Command.link(lecturer_group.id)]})

        # Disallow assigning Internal user or plain Portal user to student/lecturer user_id.
        with self.assertRaises(ValidationError):
            self.create_student('SV-INT-USR', partner_id=self.leader.partner_id.id)
        with self.assertRaises(ValidationError):
            self.create_student('SV-INT-USR2', user_id=self.leader.id)
        with self.assertRaises(ValidationError):
            self.create_student(
                'SV-PLAIN-PRT', partner_id=self.plain_portal.partner_id.id, user_id=self.plain_portal.id,
            )
        with self.assertRaises(ValidationError):
            self.create_lecturer('GV-INT-USR', user_id=self.leader.id)
        with self.assertRaises(ValidationError):
            self.create_lecturer('GV-PLAIN-PRT', user_id=self.plain_portal.id)

        # Disallow linking company partner to student (Odoo 20 computes is_company from commercial entity + valid VAT).
        company_partner = self.env['res.partner'].create({'name': 'Org Co', 'vat': '0101234567'})
        self.assertTrue(company_partner.is_company)
        with self.assertRaises(ValidationError):
            self.create_student('SV-COMP-PRT', partner_id=company_partner.id)

        # Disallow linking an hr.employee whose user_id is a Portal user.
        portal_emp = self.create_employee('Portal Emp', user_id=self.plain_portal.id)
        with self.assertRaises(ValidationError):
            self.create_lecturer('GV-PORTAL-EMP', employee_id=portal_emp.id)

    @mute_logger('odoo.addons.base.models.ir_access')
    def test_04_state_machine_and_ondelete(self):
        """TC-PPL-04: Student & lecturer state machines, role guards, and @api.ondelete protections."""
        s1 = self.create_student('SV-SM-1')
        s2 = self.create_student('SV-SM-2')
        self.assertEqual(s1.academic_status, 'studying')

        # Non-academic_office roles cannot change status.
        for user in (self.admin, self.leader, self.accountant):
            with self.assertRaises(AccessError):
                s1.with_user(user).action_reserve()
            with self.assertRaises(AccessError):
                s1.with_user(user).write({'academic_status': 'reserved'})

        # Valid student transitions.
        s1.action_reserve()
        self.assertEqual(s1.academic_status, 'reserved')
        s1.action_resume()
        self.assertEqual(s1.academic_status, 'studying')
        s1.action_suspend()
        self.assertEqual(s1.academic_status, 'suspended')
        s1.action_resume()
        self.assertEqual(s1.academic_status, 'studying')
        s1.action_graduate()
        self.assertEqual(s1.academic_status, 'graduated')

        # Terminal states cannot transition backward (via actions or direct write).
        for bad_action in (s1.action_reserve, s1.action_suspend, s1.action_resume, s1.action_drop_out):
            with self.assertRaises(UserError):
                bad_action()
        with self.assertRaises(UserError):
            s1.write({'academic_status': 'studying'})

        s2.action_reserve()
        s2.action_drop_out()
        self.assertEqual(s2.academic_status, 'dropped')
        with self.assertRaises(UserError):
            s2.action_resume()
        with self.assertRaises(UserError):
            s2.write({'academic_status': 'studying'})

        # Lecturer state machine.
        l1 = self.create_lecturer('GV-SM-1')
        l2 = self.create_lecturer('GV-SM-2')
        self.assertEqual(l1.employment_status, 'active')
        for user in (self.admin, self.leader):
            with self.assertRaises(AccessError):
                l1.with_user(user).action_set_on_leave()
            with self.assertRaises(AccessError):
                l1.with_user(user).write({'employment_status': 'on_leave'})

        with self.assertRaises(UserError):
            l1.action_activate()
        l1.action_set_on_leave()
        self.assertEqual(l1.employment_status, 'on_leave')
        with self.assertRaises(UserError):
            l1.action_set_on_leave()
        l1.action_activate()
        self.assertEqual(l1.employment_status, 'active')
        l1.action_retire()
        self.assertEqual(l1.employment_status, 'retired')
        for bad_action in (l1.action_set_on_leave, l1.action_activate, l1.action_resign):
            with self.assertRaises(UserError):
                bad_action()
        with self.assertRaises(UserError):
            l1.write({'employment_status': 'active'})

        l2.action_set_on_leave()
        l2.action_resign()
        self.assertEqual(l2.employment_status, 'resigned')
        with self.assertRaises(UserError):
            l2.write({'employment_status': 'active'})

        # @api.ondelete protections on student.
        with self.assertRaises(UserError):
            s1.unlink()  # graduated
        s_linked_user = self.new_role_user('student', '_del')
        s_linked = self.create_student(
            'SV-DEL-LINK', partner_id=s_linked_user.partner_id.id, user_id=s_linked_user.id,
        )
        with self.assertRaises(UserError):
            s_linked.unlink()
        s_clean = self.create_student('SV-DEL-OK')
        s_clean.unlink()
        self.assertFalse(s_clean.exists())

        # @api.ondelete protections on lecturer.
        emp_del = self.create_employee('GV Delete Guard')
        l_emp = self.create_lecturer('GV-DEL-EMP', employee_id=emp_del.id)
        with self.assertRaises(UserError):
            l_emp.unlink()

        gv_del_user = self.new_role_user('lecturer', '_del')
        l_usr = self.create_lecturer('GV-DEL-USR', user_id=gv_del_user.id)
        with self.assertRaises(UserError):
            l_usr.unlink()

        l_adv = self.create_lecturer('GV-DEL-ADV')
        cls_adv = self.create_catalog_entry(
            'tbu.admin.class', 'PPL-CLS-ADV', major_id=self.major_a.id, cohort_id=self.cohort_a.id,
            advisor_id=l_adv.id, active=False,
        )
        with self.assertRaises(UserError):
            l_adv.unlink()
        cls_adv.write({'advisor_id': False})
        l_adv.unlink()
        self.assertFalse(l_adv.exists())
