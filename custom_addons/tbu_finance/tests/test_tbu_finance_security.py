from pathlib import Path

from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import FinanceCase


@tagged('post_install', '-at_install')
class TestTbuFinanceSecurity(FinanceCase):

    prefix = 'FIN-SEC'
    year = 2058

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.course_a1 = cls.school['tbu.course'].create({
            'code': f'{cls.prefix}-C1',
            'name': 'Môn Công nợ Posted SV A',
            'credits': 3.0,
            'faculty_id': cls.faculty_a.id,
        })
        cls.course_a2 = cls.school['tbu.course'].create({
            'code': f'{cls.prefix}-C2',
            'name': 'Môn Công nợ Draft SV A',
            'credits': 2.0,
            'faculty_id': cls.faculty_a.id,
        })
        cls.course_a3 = cls.school['tbu.course'].create({
            'code': f'{cls.prefix}-C3',
            'name': 'Môn Công nợ Cancel SV A',
            'credits': 2.0,
            'faculty_id': cls.faculty_a.id,
        })
        cls.course_b1 = cls.school['tbu.course'].create({
            'code': f'{cls.prefix}-CB',
            'name': 'Môn Công nợ Posted SV B',
            'credits': 3.0,
            'faculty_id': cls.faculty_b.id,
        })

        def _mk_sec(code, course, day, slot):
            sec = cls.school['tbu.class.section'].create({
                'code': code,
                'name': f'Lớp {code}',
                'semester_id': cls.semester.id,
                'course_id': course.id,
                'max_capacity': 40,
                'lecturer_id': cls.lecturer_a.id,
            })
            cls.school['tbu.class.schedule'].create({
                'section_id': sec.id,
                'room_id': cls.room_1.id,
                'day_of_week': day,
                'start_slot_id': slot.id,
                'end_slot_id': slot.id,
                'start_date': cls.semester.start_date,
                'end_date': cls.semester.end_date,
            })
            sec.action_open()
            return sec

        sec_a1 = _mk_sec(f'{cls.prefix}-SA1', cls.course_a1, '1', cls.slot_1)
        sec_a2 = _mk_sec(f'{cls.prefix}-SA2', cls.course_a2, '2', cls.slot_2)
        sec_a3 = _mk_sec(f'{cls.prefix}-SA3', cls.course_a3, '3', cls.slot_3)
        sec_b1 = _mk_sec(f'{cls.prefix}-SB1', cls.course_b1, '4', cls.slot_1)

        cls.enr_a1 = cls.school['tbu.enrollment'].register_enrollment(cls.student_a, sec_a1, period=cls.period)
        cls.enr_a2 = cls.school['tbu.enrollment'].register_enrollment(cls.student_a, sec_a2, period=cls.period)
        cls.enr_a3 = cls.school['tbu.enrollment'].register_enrollment(cls.student_a, sec_a3, period=cls.period)
        cls.enr_b1 = cls.school['tbu.enrollment'].register_enrollment(
            cls.student_b, sec_b1, period=cls.period, allow_override=True,
        )

        cls.schedule = cls.fin['tbu.tuition.fee.schedule'].create({
            'code': f'{cls.prefix}-FEE-01',
            'name': 'Biểu giá Bảo mật',
            'company_id': cls.company.id,
            'currency_id': cls.vnd.id,
            'effective_from_date': cls.semester.start_date,
            'unit_price_per_credit': 500000.0,
            'journal_id': cls.sale_journal.id,
            'income_account_id': cls.income_account.id,
        })
        cls.schedule.action_activate()

        cls.exemption = cls.fin['tbu.tuition.exemption'].create({
            'code': f'{cls.prefix}-EX-01',
            'name': 'Miễn giảm Bảo mật',
            'company_id': cls.company.id,
            'currency_id': cls.vnd.id,
            'student_id': cls.student_a.id,
            'semester_id': cls.semester.id,
            'effective_from_date': cls.semester.start_date,
            'discount_type': 'percent',
            'discount_percent': 10.0,
            'reason': 'Kiểm thử phân quyền',
        })
        cls.exemption.action_approve()

        # Sinh hóa đơn posted cho SV A (enr_a1) và SV B (enr_b1)
        cls.batch = cls.fin['tbu.tuition.billing.batch'].create({
            'code': f'{cls.prefix}-BILL-01',
            'name': 'Đợt Bảo mật 01',
            'company_id': cls.company.id,
            'semester_id': cls.semester.id,
            'journal_id': cls.sale_journal.id,
            'income_account_id': cls.income_account.id,
            'invoice_date': cls.semester.start_date,
            'due_date': cls.semester.start_date,
        })
        cls.batch.action_generate_charges_and_invoices()

        cls.charge_a_posted = cls.fin['tbu.tuition.charge'].search([('enrollment_id', '=', cls.enr_a1.id)], limit=1)
        cls.charge_b_posted = cls.fin['tbu.tuition.charge'].search([('enrollment_id', '=', cls.enr_b1.id)], limit=1)
        cls.inv_a_posted = cls.charge_a_posted.invoice_id
        cls.inv_b_posted = cls.charge_b_posted.invoice_id
        cls.inv_a_posted.action_post()
        cls.inv_b_posted.action_post()

        # Sinh thêm 1 hóa đơn draft (enr_a2) và 1 hóa đơn cancel (enr_a3) cho SV A
        # Tạo bản ghi charge ở batch mới trên một journal bán hàng thứ 2 để tách riêng hóa đơn draft/cancel
        cls.sale_journal_2 = cls.env(su=True)['account.journal'].create({
            'name': 'Sổ học phí phụ SEC',
            'code': 'TSEC',
            'type': 'sale',
            'default_account_id': cls.income_account.id,
            'company_id': cls.company.id,
        })
        cls.charge_a_draft = cls.fin['tbu.tuition.charge'].create({
            'charge_key': f'TUIT-S{cls.semester.id}-ST{cls.student_a.id}-E{cls.enr_a2.id}-SEC-DRF',
            'charge_type': 'tuition',
            'company_id': cls.company.id,
            'currency_id': cls.vnd.id,
            'student_id': cls.student_a.id,
            'semester_id': cls.semester.id,
            'enrollment_id': cls.enr_a2.id,
            'fee_schedule_id': cls.schedule.id,
            'billing_batch_id': cls.batch.id,
            'enrollment_type_snapshot': 'normal',
            'credits_snapshot': 2.0,
            'unit_price': 500000.0,
            'multiplier': 1.0,
            'gross_amount': 1000000.0,
            'discount_amount': 0.0,
            'net_amount': 1000000.0,
            'state': 'draft',
        })
        cls.inv_a_draft = cls.fin['account.move'].create({
            'move_type': 'out_invoice',
            'company_id': cls.company.id,
            'partner_id': cls.student_a.partner_id.id,
            'journal_id': cls.sale_journal_2.id,
            'currency_id': cls.vnd.id,
            'tbu_student_id': cls.student_a.id,
            'tbu_semester_id': cls.semester.id,
            'tbu_billing_batch_id': cls.batch.id,
        })
        cls.inv_a_cancel = cls.fin['account.move'].create({
            'move_type': 'out_invoice',
            'company_id': cls.company.id,
            'partner_id': cls.student_a.partner_id.id,
            'journal_id': cls.sale_journal_2.id,
            'currency_id': cls.vnd.id,
            'tbu_student_id': cls.student_a.id,
            'tbu_semester_id': cls.semester.id,
            'tbu_billing_batch_id': cls.batch.id,
        })
        cls.inv_a_cancel.button_cancel()

    def test_08_security_matrix_8_profiles(self):
        """TC-FIN-08: Ma trận phân quyền 8 profile (.with_user()) trên tbu_finance & account.move."""
        finance_recs = (self.schedule, self.exemption, self.charge_a_posted, self.batch)

        # 1. Kế toán: CRUD toàn bộ 4 model tbu_finance & account.move
        for rec in (*finance_recs, self.inv_a_posted):
            for op in ('read', 'create', 'write', 'unlink'):
                rec.with_user(self.accountant).check_access(op)

        # 2. Sys Admin: chỉ r trên 4 model tbu_finance, cấm C/U/D & workflow; 0 quyền account.move
        for rec in finance_recs:
            self.assertTrue(rec.with_user(self.admin).read(['id']))
            for op in ('create', 'write', 'unlink'):
                with self.subTest(role='sys_admin', model=rec._name, op=op), self.assertRaises(AccessError):
                    rec.with_user(self.admin).check_access(op)
        with self.assertRaises(AccessError):
            self.schedule.with_user(self.admin).action_activate()
        with self.assertRaises(AccessError):
            self.schedule.with_user(self.admin).action_archive_schedule()
        with self.assertRaises(AccessError):
            self.exemption.with_user(self.admin).action_approve()
        with self.assertRaises(AccessError):
            self.exemption.with_user(self.admin).action_cancel()
        with self.assertRaises(AccessError):
            self.batch.with_user(self.admin).action_generate_charges_and_invoices()
        with self.assertRaises(AccessError):
            self.batch.with_user(self.admin).action_done()
        for op in ('read', 'create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                self.inv_a_posted.with_user(self.admin).check_access(op)

        # 3, 4, 5, 6, 7. academic_office, faculty_leader, lecturer, base_internal, base_portal:
        # 0 quyền trên 4 model tbu_finance & bị chặn đọc/tạo/sửa/xóa hóa đơn của SV A
        for user in (self.office, self.leader, self.lecturer_user_a, self.internal, self.portal):
            for rec in finance_recs:
                for op in ('read', 'create', 'write', 'unlink'):
                    with self.subTest(user=user.login, model=rec._name, op=op), self.assertRaises(AccessError):
                        rec.with_user(user).check_access(op)
            for op in ('create', 'write', 'unlink'):
                with self.subTest(user=user.login, model='account.move', op=op), self.assertRaises(AccessError):
                    self.env['account.move'].with_user(user).check_access(op)
            with self.subTest(user=user.login, model='account.move', op='read_sv_a'), self.assertRaises(AccessError):
                self.inv_a_posted.with_user(user).read(['name'])

        # 8. Student A:
        # - 0 quyền trên fee.schedule, exemption, billing.batch
        for rec in (self.schedule, self.exemption, self.batch):
            for op in ('read', 'create', 'write', 'unlink'):
                with self.assertRaises(AccessError):
                    rec.with_user(self.student_user_a).check_access(op)

        # - tbu.tuition.charge: chỉ đọc được bản ghi của chính mình có invoice_state='posted' qua Safe Labels
        safe_data = self.charge_a_posted.with_user(self.student_user_a).read([
            'charge_key', 'course_code', 'net_amount', 'invoice_number', 'invoice_state',
        ])[0]
        self.assertEqual(safe_data['charge_key'], self.charge_a_posted.charge_key)
        self.assertEqual(safe_data['invoice_state'], 'posted')
        for secret_field in ('semester_id', 'fee_schedule_id', 'exemption_id', 'billing_batch_id'):
            with self.subTest(student_blocked_field=secret_field), self.assertRaises(AccessError):
                self.charge_a_posted.with_user(self.student_user_a).read([secret_field])
        for denied_charge in (self.charge_a_draft, self.charge_b_posted):
            with self.assertRaises(AccessError):
                denied_charge.with_user(self.student_user_a).read(['id'])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                self.charge_a_posted.with_user(self.student_user_a).check_access(op)

        # - account.move: chỉ đọc posted của chính mình; chặn draft, cancel, SV B và mọi C/U/D
        move_data = self.inv_a_posted.with_user(self.student_user_a).read([
            'name', 'amount_total', 'tbu_semester_code', 'tbu_semester_name',
        ])[0]
        self.assertEqual(move_data['name'], self.inv_a_posted.name)
        self.assertEqual(move_data['tbu_semester_code'], self.semester.code)
        for denied_move in (self.inv_a_draft, self.inv_a_cancel, self.inv_b_posted):
            with self.assertRaises(AccessError):
                denied_move.with_user(self.student_user_a).read(['id'])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                self.inv_a_posted.with_user(self.student_user_a).check_access(op)

    def test_09_cross_module_isolation_gate_r3_and_accountant_group_integrity(self):
        """TC-FIN-09: Cô lập chéo Gate R3 (Kế toán <-> Đào tạo/Điểm) & bảo toàn group_tbu_accountant."""
        # 1. group_tbu_accountant vẫn giữ base.group_user, có account.group_account_invoice, share=False
        group_user = self.env.ref('base.group_user')
        group_invoice = self.env.ref('account.group_account_invoice')
        group_accountant = self.env.ref('tbu_base.group_tbu_accountant')
        self.assertIn(group_user, group_accountant.implied_ids)
        self.assertIn(group_invoice, group_accountant.implied_ids)
        self.assertFalse(self.accountant.share)

        # 2. user_accountant bị AccessError trên các model học vụ/CTĐT/lớp/kết quả học vụ
        acad_rec = self.school['tbu.academic.record'].create({
            'student_id': self.student_a.id,
            'course_id': self.course_a1.id,
            'semester_id': self.past_semester.id,
            'credits_snapshot': 3.0,
            'is_passed': True,
            'score_10': 8.5,
            'score_4': 4.0,
            'letter_grade': 'A',
        })
        acad_rec.action_publish()

        sec_a1 = self.enr_a1.section_id
        for blocked_rec in (acad_rec, self.course_a1, self.curriculum_a, sec_a1):
            for op in ('read', 'create', 'write', 'unlink'):
                with self.subTest(accountant_blocked=blocked_rec._name, op=op), self.assertRaises(AccessError):
                    blocked_rec.with_user(self.accountant).check_access(op)

        # Nếu tbu_grading được cài trên cùng DB: Kế toán bị AccessError trên 3 model điểm/tổng kết
        if 'tbu.grade.sheet' in self.env:
            for grading_model in ('tbu.grade.sheet', 'tbu.grade.line', 'tbu.student.term.summary'):
                for op in ('read', 'create', 'write', 'unlink'):
                    with self.subTest(grading_model=grading_model, op=op), self.assertRaises(AccessError):
                        self.env[grading_model].with_user(self.accountant).check_access(op)

        # 3. user_academic_office bị AccessError toàn bộ 4 model tbu_finance và account.move
        for fin_rec in (self.schedule, self.exemption, self.charge_a_posted, self.batch, self.inv_a_posted):
            for op in ('read', 'create', 'write', 'unlink'):
                with self.subTest(office_blocked=fin_rec._name, op=op), self.assertRaises(AccessError):
                    fin_rec.with_user(self.office).check_access(op)

    def test_12_xml_views_odoo20_compliance_and_menu_visibility(self):
        """TC-FIN-12: Quét XML Odoo 20 (<list>, không <tree>/attrs/states), get_views() & menu visibility."""
        module_dir = Path(__file__).resolve().parents[1]
        xml_paths = []
        for subdir in ('views', 'security'):
            subpath = module_dir / subdir
            if subpath.exists():
                xml_paths.extend(subpath.glob('*.xml'))
        self.assertTrue(
            list((module_dir / 'views').glob('*.xml')),
            'Phải có các file XML view/template trong custom_addons/tbu_finance/views/',
        )
        for path in xml_paths:
            root = etree.parse(path)
            self.assertFalse(root.xpath('//tree | //*[@attrs or @states]'), path.name)

        for model_name in (
            'tbu.tuition.fee.schedule',
            'tbu.tuition.exemption',
            'tbu.tuition.charge',
            'tbu.tuition.billing.batch',
        ):
            for user in (self.accountant, self.admin):
                with self.subTest(model=model_name, user=user.login):
                    result = self.env[model_name].with_user(user).get_views([
                        (False, 'list'), (False, 'form'), (False, 'search'),
                    ])
                    self.assertEqual(set(result['views']), {'list', 'form', 'search'})

        menu_root = self.env.ref('tbu_finance.menu_tbu_finance_root')
        self.assertEqual(menu_root.sequence, 85)
        self.assertEqual(menu_root.parent_id, self.env.ref('tbu_base.menu_tbu_root'))

        expected_groups = {
            self.env.ref('tbu_base.group_tbu_accountant').id,
            self.env.ref('tbu_base.group_tbu_sys_admin').id,
        }
        menu_groups = set(menu_root.sudo().group_ids.ids)
        self.assertEqual(menu_groups, expected_groups)

        for user in (self.accountant, self.admin):
            visible = menu_root.with_user(user)._visible_menu_ids()
            self.assertIn(menu_root.id, visible)

        for user in (self.office, self.leader, self.internal):
            self.assertFalse(set(user.sudo().all_group_ids.ids) & menu_groups)
            self.assertNotIn(menu_root.id, menu_root.with_user(user)._visible_menu_ids())

        for user in (self.portal, self.student_user_a, self.lecturer_user_a):
            self.assertFalse(set(user.sudo().all_group_ids.ids) & menu_groups)
            with self.assertRaises(AccessError):
                menu_root.with_user(user)._visible_menu_ids()
