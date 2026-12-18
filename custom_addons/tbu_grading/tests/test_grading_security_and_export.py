from io import BytesIO
from pathlib import Path

from lxml import etree
from openpyxl import load_workbook

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import GradingCase


@tagged('post_install', '-at_install')
class TestGradingSecurityAndExport(GradingCase):

    prefix = 'GRD-SEC'
    year = 2031
    year_k26 = 2036

    def test_09_export_transcript_pdf_and_xlsx(self):
        """TC-GRD-09: Xuất bảng điểm PDF (reportlab) & XLSX (xlsxwriter), không lộ điểm nháp."""
        # 1. Lớp chính thức đã công bố cho SV A
        sheet_pub = self.make_sheet(self.sec_a, policy=self.policy_qc_2021, load_students=True)
        line_pub = sheet_pub.line_ids.filtered(lambda l: l.student_id == self.student_a)
        self.set_line_scores(line_pub, {'CC': 8.5, 'GK': 8.5, 'CK': 8.5})
        self.publish_sheet(sheet_pub)

        # 2. Các phiếu điểm chưa công bố (draft, submitted, approved) phải bị loại trừ hoàn toàn khỏi export
        sec_draft = self.make_section('SEC09-DRF', course=self.course_3b, semester=self.sem1)
        sec_sub = self.make_section('SEC09-SUB', course=self.course_4, semester=self.sem1)
        sec_app = self.make_section('SEC09-APP', course=self.course_2, semester=self.sem2)
        for sec in (sec_draft, sec_sub, sec_app):
            self.enroll_student(self.student_a, sec)

        sh_draft = self.make_sheet(sec_draft, policy=self.policy_qc_2021, load_students=True)
        self.set_line_scores(sh_draft.line_ids, {'CC': 4.0, 'GK': 4.0, 'CK': 4.0})

        sh_sub = self.make_sheet(sec_sub, policy=self.policy_qc_2021, load_students=True)
        self.set_line_scores(sh_sub.line_ids, {'CC': 5.5, 'GK': 5.5, 'CK': 5.5})
        sh_sub.action_submit()

        sh_app = self.make_sheet(sec_app, policy=self.policy_qc_2021, load_students=True)
        self.set_line_scores(sh_app.line_ids, {'CC': 6.5, 'GK': 6.5, 'CK': 6.5})
        sh_app.action_submit()
        sh_app.action_approve()

        # Xuất PDF và XLSX dưới quyền Phòng Đào tạo và Sinh viên A
        for user in (self.office, self.student_user_a):
            SummaryUser = self.env['tbu.student.term.summary'].with_user(user)
            pdf_bytes = SummaryUser.export_student_transcript_pdf(self.student_a)
            self.assertIsInstance(pdf_bytes, bytes)
            self.assertTrue(pdf_bytes.startswith(b'%PDF-'))
            self.assertGreater(len(pdf_bytes), 1000)

            xlsx_bytes = SummaryUser.export_student_transcript_xlsx(self.student_a)
            self.assertIsInstance(xlsx_bytes, bytes)
            wb = load_workbook(BytesIO(xlsx_bytes), data_only=True)
            self.assertEqual(wb.sheetnames, ['BangDiem', 'TongKetHocKy'])

            ws_grades = wb['BangDiem']
            grade_values = [
                cell.value
                for row in ws_grades.iter_rows()
                for cell in row
                if cell.value is not None
            ]
            self.assertIn(self.student_a.student_code, grade_values)
            self.assertIn(self.course_3a.code, grade_values)
            self.assertIn('A', grade_values)
            self.assertIn(8.5, grade_values)
            # Không được rò rỉ bất kỳ học phần nào từ phiếu draft/submitted/approved
            self.assertNotIn(self.course_3b.code, grade_values)
            self.assertNotIn(self.course_4.code, grade_values)
            self.assertNotIn(self.course_2.code, grade_values)

            ws_sum = wb['TongKetHocKy']
            sum_values = [
                cell.value
                for row in ws_sum.iter_rows()
                for cell in row
                if cell.value is not None
            ]
            self.assertIn(self.sem1.code, sum_values)
            self.assertIn(4.0, sum_values)
            self.assertNotIn(self.sem2.code, sum_values)

        # Sinh viên A không được xuất bảng điểm của Sinh viên B
        with self.assertRaises(AccessError):
            self.env['tbu.student.term.summary'].with_user(self.student_user_a).export_student_transcript_pdf(self.student_b)
        with self.assertRaises(AccessError):
            self.env['tbu.student.term.summary'].with_user(self.student_user_a).export_student_transcript_xlsx(self.student_b)

    def test_10_security_matrix_8_profiles_and_foundation(self):
        """TC-GRD-10: Ma trận phân quyền 8 profile (.with_user()), is_shared & bảo toàn isolation nền tảng."""
        policy_draft = self.create_qc_strict(code='QC-SEC-DRF', activate=False)
        policy_active = self.policy_qc_2021
        policy_archived = self.create_qc_alt(
            code='QC-SEC-ARC',
            cohort_ids=self.cohort_k26.ids,
            effective_from_date='2036-01-01',
            activate=True,
        )
        policy_archived.action_archive()

        # Phiếu nháp Khoa A (GV A), phiếu môn dùng chung Khoa A (có cả SV A & SV B), phiếu đã nộp Khoa A, phiếu Khoa B (GV B)
        sheet_a_draft = self.make_sheet(self.sec_a, policy=policy_active, load_students=True)
        line_a_draft = sheet_a_draft.line_ids.filtered(lambda l: l.student_id == self.student_a)

        sheet_shared = self.make_sheet(self.sec_shared, policy=policy_active, load_students=True)
        line_shared_b = sheet_shared.line_ids.filtered(lambda l: l.student_id == self.student_b)
        self.assertTrue(line_shared_b)

        sec_a_sub = self.make_section('SEC10-SUB', course=self.course_3b, semester=self.sem1, lecturer=self.lecturer_a)
        self.enroll_student(self.student_a, sec_a_sub)
        sheet_a_sub = self.make_sheet(sec_a_sub, policy=policy_active, load_students=True)
        self.set_line_scores(sheet_a_sub.line_ids, {'CC': 7.0, 'GK': 7.0, 'CK': 7.0})
        sheet_a_sub.action_submit()

        sheet_b_draft = self.make_sheet(self.sec_b, policy=policy_active, load_students=True)

        # Tạo tổng kết học kỳ cho SV A (Khoa A) và SV B (Khoa B)
        sec_a_pub = self.make_section('SEC10-PUBA', course=self.course_4, semester=self.sem1, lecturer=self.lecturer_a)
        self.enroll_student(self.student_a, sec_a_pub)
        sh_a_pub = self.make_sheet(sec_a_pub, policy=policy_active, load_students=True)
        self.set_line_scores(sh_a_pub.line_ids, {'CC': 8.0, 'GK': 8.0, 'CK': 8.0})
        self.publish_sheet(sh_a_pub)

        sec_b_pub = self.make_section('SEC10-PUBB', course=self.course_fb, semester=self.sem2, lecturer=self.lecturer_b)
        self.enroll_student(self.student_b, sec_b_pub)
        sh_b_pub = self.make_sheet(sec_b_pub, policy=policy_active, load_students=True)
        self.set_line_scores(sh_b_pub.line_ids, {'CC': 7.5, 'GK': 7.5, 'CK': 7.5})
        self.publish_sheet(sh_b_pub)

        summary_a = self.summaries.search([('student_id', '=', self.student_a.id), ('semester_id', '=', self.sem1.id)])
        summary_b = self.summaries.search([('student_id', '=', self.student_b.id), ('semester_id', '=', self.sem2.id)])
        self.assertTrue(summary_a and summary_b)

        all_10_recs = (
            policy_active,
            policy_active.component_ids[:1],
            policy_active.scale_line_ids[:1],
            policy_active.classification_line_ids[:1],
            policy_active.warning_rule_ids[:1],
            sheet_a_draft,
            sheet_a_draft.component_ids[:1],
            line_a_draft,
            line_a_draft.component_score_ids[:1],
            summary_a,
        )

        # 1. Academic Office: CRUD toàn bộ 10 model
        for rec in all_10_recs:
            for op in ('read', 'create', 'write', 'unlink'):
                rec.with_user(self.office).check_access(op)

        # 2. Sys Admin: chỉ đọc 10 model, cấm c/u/d & workflow
        for rec in all_10_recs:
            self.assertTrue(rec.with_user(self.admin).read(['id']))
            for op in ('create', 'write', 'unlink'):
                with self.assertRaises(AccessError):
                    rec.with_user(self.admin).check_access(op)
        with self.assertRaises(AccessError):
            sheet_a_sub.with_user(self.admin).action_approve()
        with self.assertRaises(AccessError):
            sh_a_pub.with_user(self.admin).action_create_adjustment_sheet()
        with self.assertRaises(AccessError):
            self.env['tbu.student.term.summary'].with_user(self.admin).recompute_for_students(self.student_a)

        # 3. Faculty Leader (Khoa A):
        #    - Đọc quy chế active/archived; chặn quy chế draft
        for rec in (
            policy_active, policy_archived,
            policy_active.component_ids[:1], policy_active.scale_line_ids[:1],
            policy_active.classification_line_ids[:1], policy_active.warning_rule_ids[:1],
        ):
            self.assertTrue(rec.with_user(self.leader).read(['id']))
        for denied_pol in (
            policy_draft, policy_draft.component_ids[:1], policy_draft.scale_line_ids[:1],
            policy_draft.classification_line_ids[:1],
        ):
            with self.assertRaises(AccessError):
                denied_pol.with_user(self.leader).read(['id'])

        #    - Đọc phiếu điểm Khoa A (kể cả môn is_shared Khoa A có SV Khoa B qua Safe Labels), KHÔNG lộ tbu.student Khoa B
        for rec in (
            sheet_a_draft, sheet_shared, sheet_a_sub,
            sheet_shared.component_ids[:1], line_shared_b, line_shared_b.component_score_ids[:1],
            summary_a,
        ):
            self.assertTrue(rec.with_user(self.leader).read(['id']))
        shared_data = line_shared_b.with_user(self.leader).read(['student_code', 'student_name', 'course_code'])[0]
        self.assertEqual(shared_data['student_code'], self.student_b.student_code)
        with self.assertRaises(AccessError):
            line_shared_b.with_user(self.leader).read(['student_id'])
        with self.assertRaises(AccessError):
            self.student_b.with_user(self.leader).read(['display_name'])

        #    - Chặn phiếu/dòng/tổng kết Khoa B và mọi c/u/d
        for denied_rec in (
            sheet_b_draft, sheet_b_draft.component_ids[:1],
            sheet_b_draft.line_ids[:1], sheet_b_draft.line_ids[:1].component_score_ids[:1],
            summary_b,
        ):
            with self.assertRaises(AccessError):
                denied_rec.with_user(self.leader).read(['id'])
        for rec in all_10_recs:
            for op in ('create', 'write', 'unlink'):
                with self.assertRaises(AccessError):
                    rec.with_user(self.leader).check_access(op)

        # 4. Lecturer A (Portal):
        #    - Đọc policy active (+ component, scale); chặn draft/archived & classification/warning_rule
        for rec in (policy_active, policy_active.component_ids[:1], policy_active.scale_line_ids[:1]):
            self.assertTrue(rec.with_user(self.lecturer_user_a).read(['id']))
        for denied_rec in (
            policy_draft, policy_archived,
            policy_active.classification_line_ids[:1], policy_active.warning_rule_ids[:1],
            summary_a, summary_b,
        ):
            with self.assertRaises(AccessError):
                denied_rec.with_user(self.lecturer_user_a).read(['id'])

        #    - Đọc lớp mình (sheet_a_draft, sheet_a_sub, sheet_shared), chặn lớp GV B (sheet_b_draft)
        for rec in (
            sheet_a_draft, sheet_a_sub, sheet_shared,
            sheet_a_draft.component_ids[:1], line_a_draft, line_a_draft.component_score_ids[:1],
        ):
            self.assertTrue(rec.with_user(self.lecturer_user_a).read(['id']))
        for denied_rec in (
            sheet_b_draft, sheet_b_draft.component_ids[:1],
            sheet_b_draft.line_ids[:1], sheet_b_draft.line_ids[:1].component_score_ids[:1],
        ):
            with self.assertRaises(AccessError):
                denied_rec.with_user(self.lecturer_user_a).read(['id'])

        #    - Chỉ sửa điểm ở trạng thái draft; chặn sửa field nhạy cảm, chặn sửa sau submitted, chặn approve/publish
        comp_score_a = line_a_draft.component_score_ids[0]
        comp_score_a.with_user(self.lecturer_user_a).write({'score': 8.0})
        line_a_draft.with_user(self.lecturer_user_a).write({'note': 'GV ghi chú'})
        with self.assertRaises(AccessError):
            sheet_a_draft.with_user(self.lecturer_user_a).write({'policy_id': policy_active.id})
        with self.assertRaises(AccessError):
            line_a_draft.with_user(self.lecturer_user_a).write({'is_exempt': True})
        with self.assertRaises(AccessError):
            line_a_draft.with_user(self.lecturer_user_a).write({'exclude_from_gpa': True})
        with self.assertRaises(AccessError):
            sheet_a_draft.with_user(self.lecturer_user_a).action_load_students()
        with self.assertRaises(AccessError):
            sheet_a_sub.with_user(self.lecturer_user_a).write({'return_reason': 'Hack'})
        with self.assertRaises(AccessError):
            sheet_a_sub.line_ids[0].component_score_ids[0].with_user(self.lecturer_user_a).write({'score': 10.0})
        with self.assertRaises(AccessError):
            sheet_a_sub.with_user(self.lecturer_user_a).action_approve()
        with self.assertRaises(AccessError):
            sh_a_pub.with_user(self.lecturer_user_a).action_create_adjustment_sheet()
        for rec in all_10_recs:
            for op in ('create', 'unlink'):
                with self.assertRaises(AccessError):
                    rec.with_user(self.lecturer_user_a).check_access(op)

        # 5. Student A (Portal): 0 quyền trên mọi model quy chế & phiếu điểm; chỉ đọc summary của chính mình
        for rec in all_10_recs[:-1]:
            for op in ('read', 'create', 'write', 'unlink'):
                with self.assertRaises(AccessError):
                    rec.with_user(self.student_user_a).check_access(op)
        self.assertTrue(summary_a.with_user(self.student_user_a).read(['semester_code', 'semester_gpa', 'cpa']))
        with self.assertRaises(AccessError):
            summary_b.with_user(self.student_user_a).read(['id'])
        for op in ('create', 'write', 'unlink'):
            with self.assertRaises(AccessError):
                summary_a.with_user(self.student_user_a).check_access(op)
        with self.assertRaises(AccessError):
            self.env['tbu.student.term.summary'].with_user(self.student_user_a).recompute_for_students(self.student_a)

        # 6, 7, 8. Accountant, Plain Internal, Plain Portal: 0 quyền trên toàn bộ 10 model tbu_grading
        for user in (self.accountant, self.internal, self.portal):
            for rec in all_10_recs:
                for op in ('read', 'create', 'write', 'unlink'):
                    with self.subTest(user=user.login, model=rec._name, op=op), self.assertRaises(AccessError):
                        rec.with_user(user).check_access(op)

        # Bảo toàn cô lập module nền tảng (TC-CAT-09 / TC-CUR-09 / TC-PEO-09 / TC-SCH-08)
        sec_a_pub.action_lock()
        for blocked_rec in (self.course_3a, self.sem1, self.academic_year, self.lecturer_a, sec_a_pub, self.student_b):
            with self.assertRaises(AccessError):
                blocked_rec.with_user(self.student_user_a).read(['display_name'])
        for blocked_rec in (self.course_3a, self.sem1, self.academic_year, self.student_a, self.sec_b):
            with self.assertRaises(AccessError):
                blocked_rec.with_user(self.lecturer_user_a).read(['display_name'])
        for blocked_rec in (self.course_3a, sh_a_pub.line_ids[0].academic_record_id):
            with self.assertRaises(AccessError):
                blocked_rec.with_user(self.accountant).read(['display_name'])

    def test_12_views_and_menus(self):
        """TC-GRD-12: Kiểm tra XML Odoo 20 (<list>, không <tree>/attrs/states), get_views() & menu visibility."""
        view_dir = Path(__file__).resolve().parents[1] / 'views'
        paths = list(view_dir.glob('*.xml'))
        self.assertTrue(paths, 'Phải có các file XML view/template trong custom_addons/tbu_grading/views/')
        for path in paths:
            root = etree.parse(path)
            self.assertFalse(root.xpath('//tree | //*[@attrs or @states]'), path.name)

        for model_name in ('tbu.grading.policy', 'tbu.grade.sheet', 'tbu.student.term.summary'):
            for user in (self.office, self.admin, self.leader):
                with self.subTest(model=model_name, user=user.login):
                    result = self.env[model_name].with_user(user).get_views([
                        (False, 'list'), (False, 'form'), (False, 'search'),
                    ])
                    self.assertEqual(set(result['views']), {'list', 'form', 'search'})

        menu_root = self.env.ref('tbu_grading.menu_tbu_grading_root')
        self.assertEqual(menu_root.sequence, 80)

        for user in (self.office, self.admin, self.leader):
            visible = menu_root.with_user(user)._visible_menu_ids()
            self.assertIn(menu_root.id, visible)

        menu_groups = set(menu_root.sudo().group_ids.ids)
        for user in (self.accountant, self.internal):
            self.assertFalse(set(user.sudo().all_group_ids.ids) & menu_groups)
            self.assertNotIn(menu_root.id, menu_root.with_user(user)._visible_menu_ids())

        for user in (self.portal, self.student_user_a, self.lecturer_user_a):
            self.assertFalse(set(user.sudo().all_group_ids.ids) & menu_groups)
            with self.assertRaises(AccessError):
                menu_root.with_user(user)._visible_menu_ids()
