from datetime import timedelta

from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import GradingCase


@tagged('post_install', '-at_install')
class TestGradingOracle(GradingCase):

    prefix = 'GRD-ORA'
    year = 2021
    year_k26 = 2026

    def test_01_policy_versioning_resolve_and_immutability(self):
        """TC-GRD-01: Phiên bản hóa quy chế, resolve_policy theo khóa/ngày, validation & bất biến."""
        self.assertEqual(self.policy_qc_2021.code, 'QC-2021')
        self.assertEqual(self.policy_qc_2021.state, 'active')

        qc_alt = self.create_qc_alt(
            code='QC-ALT-01',
            cohort_ids=self.cohort_k26.ids,
            effective_from_date='2026-01-01',
        )
        self.assertEqual(qc_alt.state, 'active')

        # Khóa cũ K21 luôn resolve về QC-2021 (kể cả ở học kỳ 2026); K26 ở 2026 resolve về QC-ALT
        Policy = self.env['tbu.grading.policy'].with_user(self.office)
        self.assertEqual(Policy.resolve_policy(student=self.student_a, semester=self.sem1), self.policy_qc_2021)
        self.assertEqual(Policy.resolve_policy(student=self.student_a, semester=self.sem_k26), self.policy_qc_2021)
        self.assertEqual(Policy.resolve_policy(student=self.student_k26, semester=self.sem_k26), qc_alt)
        self.assertEqual(Policy.resolve_policy(student=self.student_k26, semester=self.sem1), self.policy_qc_2021)

        # Kiểm tra QC-STRICT (biến thể có điểm liệt CK=3.0) kích hoạt độc lập mà không ghi đè mặc định QC-2021
        qc_strict = self.create_qc_strict(code='QC-STRICT-01')
        self.assertEqual(qc_strict.state, 'active')
        self.assertAlmostEqual(qc_strict.min_final_score, 3.0, places=2)
        qc_strict.action_archive()

        # Kiểm tra validation kích hoạt: tổng trọng số != 100%, khoảng hở / chồng lấn / thiếu biên [0,10] & [0,4]
        bad_weight = self.policies.create({
            'code': 'QC-BAD-W',
            'name': 'Sai trọng số',
            'component_ids': [
                Command.create({'code': 'CC', 'name': 'CC', 'weight': 20.0}),
                Command.create({'code': 'CK', 'name': 'CK', 'weight': 70.0, 'is_final_exam': True}),
            ],
            'scale_line_ids': [
                Command.create({'min_score_10': 4.0, 'max_score_10': 10.0, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True}),
                Command.create({'min_score_10': 0.0, 'max_score_10': 3.9, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False}),
            ],
            'classification_line_ids': [
                Command.create({'code': 'TB', 'name': 'TB', 'min_gpa': 0.0, 'max_gpa': 4.0}),
            ],
        })
        with self.assertRaises(ValidationError):
            bad_weight.action_activate()

        bad_scale_gap = self.policies.create({
            'code': 'QC-BAD-GAP',
            'name': 'Hở thang điểm',
            'component_ids': [Command.create({'code': 'CK', 'name': 'CK', 'weight': 100.0, 'is_final_exam': True})],
            'scale_line_ids': [
                Command.create({'min_score_10': 4.5, 'max_score_10': 10.0, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True}),
                Command.create({'min_score_10': 0.0, 'max_score_10': 3.9, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False}),
            ],
            'classification_line_ids': [
                Command.create({'code': 'TB', 'name': 'TB', 'min_gpa': 0.0, 'max_gpa': 4.0}),
            ],
        })
        with self.assertRaises(ValidationError):
            bad_scale_gap.action_activate()

        bad_class_gap = self.policies.create({
            'code': 'QC-BAD-CLS',
            'name': 'Hở xếp loại',
            'component_ids': [Command.create({'code': 'CK', 'name': 'CK', 'weight': 100.0, 'is_final_exam': True})],
            'scale_line_ids': [
                Command.create({'min_score_10': 4.0, 'max_score_10': 10.0, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True}),
                Command.create({'min_score_10': 0.0, 'max_score_10': 3.9, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False}),
            ],
            'classification_line_ids': [
                Command.create({'code': 'G', 'name': 'Giỏi', 'min_gpa': 2.50, 'max_gpa': 4.00}),
                Command.create({'code': 'KEM', 'name': 'Kém', 'min_gpa': 0.00, 'max_gpa': 2.40}),
            ],
        })
        with self.assertRaises(ValidationError):
            bad_class_gap.action_activate()

        # Active policy không cho sửa quy tắc tính điểm hoặc xóa, nhưng cho cập nhật note/effective_to_date/cohort_ids
        with self.assertRaises(UserError):
            qc_alt.write({'retake_rule': 'highest'})
        with self.assertRaises(UserError):
            qc_alt.unlink()
        qc_alt.write({'note': 'Cập nhật ghi chú hợp lệ'})

        # Tạo phiên bản mới & lưu trữ: archived bất biến hoàn toàn
        action_new = qc_alt.action_create_new_version()
        qc_alt_v2 = self.policies.browse(action_new['res_id'])
        self.assertEqual(qc_alt_v2.state, 'draft')
        self.assertEqual(qc_alt_v2.code, 'QC-ALT-01-V2')
        self.assertTrue(qc_alt_v2.unlink())

        qc_alt.action_archive()
        self.assertEqual(qc_alt.state, 'archived')
        with self.assertRaises(UserError):
            qc_alt.write({'note': 'Không được phép sửa sau archive'})
        with self.assertRaises(UserError):
            qc_alt.action_activate()
        with self.assertRaises(UserError):
            qc_alt.unlink()
        # Sau khi archive QC-ALT, K26 fallback về QC-2021
        self.assertEqual(Policy.resolve_policy(student=self.student_k26, semester=self.sem_k26), self.policy_qc_2021)

    def test_policy_resolution_requires_semester_read_access(self):
        policy = self.env['tbu.grading.policy'].with_user(self.lecturer_user_a)
        with self.assertRaises(AccessError):
            policy.resolve_policy(semester=self.sem1)
        self.assertEqual(
            policy.resolve_policy(target_date=self.sem1.start_date),
            self.policy_qc_2021,
        )

    def test_02_rounding_and_scale_boundaries_oracle_01_to_08(self):
        """TC-GRD-02: Làm tròn Decimal ROUND_HALF_UP & biên thang điểm (ORACLE-01..ORACLE-08)."""
        cases = [
            ('ORACLE-01', 8.0, 7.5, 8.5, 8.15, 8.2, 'B+', 3.5, True),
            ('ORACLE-02', 4.0, 3.8, 4.0, 3.94, 3.9, 'F', 0.0, False),
            ('ORACLE-03', 5.0, 3.5, 4.0, 3.95, 4.0, 'D', 1.0, True),
            ('ORACLE-04', 6.0, 5.5, 5.3, 5.43, 5.4, 'D+', 1.5, True),
            ('ORACLE-05', 5.0, 5.5, 5.5, 5.45, 5.5, 'C', 2.0, True),
            ('ORACLE-06', 7.0, 6.5, 7.0, 6.85, 6.9, 'C+', 2.5, True),
            ('ORACLE-07', 8.0, 6.5, 7.0, 6.95, 7.0, 'B', 3.0, True),
            ('ORACLE-08', 8.0, 8.5, 8.5, 8.45, 8.5, 'A', 4.0, True),
        ]
        sheet = self.make_sheet(self.sec_a, policy=self.policy_qc_2021, load_students=True)
        line = sheet.line_ids.filtered(lambda l: l.student_id == self.student_a)
        self.assertEqual(len(line), 1)

        for oracle_id, cc, gk, ck, exp_raw, exp_10, exp_letter, exp_4, exp_passed in cases:
            with self.subTest(oracle=oracle_id):
                self.set_line_scores(line, {'CC': cc, 'GK': gk, 'CK': ck})
                self.assertAlmostEqual(line.raw_score_10, exp_raw, places=4)
                self.assertAlmostEqual(line.score_10, exp_10, places=2)
                self.assertEqual(line.letter_grade, exp_letter)
                self.assertAlmostEqual(line.score_4, exp_4, places=2)
                self.assertEqual(line.is_passed, exp_passed)
                self.assertFalse(line.is_failed_by_final)

    def test_03_special_cases_oracle_09_to_12_and_16(self):
        """TC-GRD-03: Vắng thi, cấm thi, điểm liệt CK, miễn môn & QC-ALT A+ (ORACLE-09..12, ORACLE-16)."""
        sheet = self.make_sheet(self.sec_a, policy=self.policy_qc_2021, load_students=True)
        line = sheet.line_ids.filtered(lambda l: l.student_id == self.student_a)

        # ORACLE-09: Vắng thi CK (is_absent=True, zero_final) -> 0.9 + 2.7 + 0.0 = 3.6 / F / 0.0 / False
        self.set_line_scores(line, {'CC': 9.0, 'GK': 9.0, 'CK': 8.0}, is_absent=True, is_banned=False, is_exempt=False)
        self.assertAlmostEqual(line.score_10, 3.6, places=2)
        self.assertEqual(line.letter_grade, 'F')
        self.assertAlmostEqual(line.score_4, 0.0, places=2)
        self.assertFalse(line.is_passed)

        # ORACLE-10: Cấm thi (is_banned=True, force_zero_total) -> 0.0 / F / 0.0 / False
        self.set_line_scores(line, {'CC': 8.0, 'GK': 8.0}, is_absent=False, is_banned=True, is_exempt=False)
        self.assertAlmostEqual(line.score_10, 0.0, places=2)
        self.assertEqual(line.letter_grade, 'F')
        self.assertAlmostEqual(line.score_4, 0.0, places=2)
        self.assertFalse(line.is_passed)

        # ORACLE-11: QC-STRICT (min_final_score=3.0): CC=10, GK=10, CK=2.5 -> TB 5.5 nhưng liệt -> F / 0.0 / False
        qc_strict = self.create_qc_strict(code='QC-STRICT-03')
        sec_strict = self.make_section('ORA03-STR', course=self.course_3b, semester=self.sem1)
        self.enroll_student(self.student_a, sec_strict)
        sheet_strict = self.make_sheet(sec_strict, policy=qc_strict, load_students=True)
        line_strict = sheet_strict.line_ids.filtered(lambda l: l.student_id == self.student_a)
        self.set_line_scores(line_strict, {'CC': 10.0, 'GK': 10.0, 'CK': 2.5})
        self.assertAlmostEqual(line_strict.score_10, 5.5, places=2)
        self.assertTrue(line_strict.is_failed_by_final)
        self.assertEqual(line_strict.letter_grade, 'F')
        self.assertAlmostEqual(line_strict.score_4, 0.0, places=2)
        self.assertFalse(line_strict.is_passed)

        # ORACLE-12: Miễn / Chuyển đổi (is_exempt=True, 3 TC) -> score_10=False, M, score_4=False, is_passed=True
        self.set_line_scores(line, is_absent=False, is_banned=False, is_exempt=True)
        self.assertIs(line.score_10, False)
        self.assertIs(line.raw_score_10, False)
        self.assertEqual(line.letter_grade, 'M')
        self.assertIs(line.score_4, False)
        self.assertTrue(line.is_passed)
        self.publish_sheet(sheet)
        summary_a = self.summaries.search([
            ('student_id', '=', self.student_a.id),
            ('semester_id', '=', self.sem1.id),
        ])
        self.assertEqual(len(summary_a), 1)
        self.assertAlmostEqual(summary_a.earned_credits, 3.0, places=2)
        self.assertAlmostEqual(summary_a.gpa_credits, 0.0, places=2)
        self.assertAlmostEqual(summary_a.attempted_credits, 0.0, places=2)

        # ORACLE-16: QC-ALT (20/30/50, A+ >= 9.0): CC=9.5, GK=9.0, CK=9.0 -> 9.1 / A+ / 4.0 / True
        qc_alt = self.create_qc_alt(
            code='QC-ALT-03',
            cohort_ids=self.cohort_k26.ids,
            effective_from_date='2026-01-01',
        )
        self.assertEqual(
            self.policies.resolve_policy(student=self.student_k26, semester=self.sem_k26),
            qc_alt,
        )
        sheet_k26 = self.make_sheet(self.sec_k26, policy=qc_alt, load_students=True)
        self.assertEqual(sheet_k26.policy_id, qc_alt)
        line_k26 = sheet_k26.line_ids.filtered(lambda l: l.student_id == self.student_k26)
        self.set_line_scores(line_k26, {'CC': 9.5, 'GK': 9.0, 'CK': 9.0})
        self.assertAlmostEqual(line_k26.score_10, 9.1, places=2)
        self.assertEqual(line_k26.letter_grade, 'A+')
        self.assertAlmostEqual(line_k26.score_4, 4.0, places=2)
        self.assertTrue(line_k26.is_passed)

    @mute_logger('odoo.sql_db')
    def test_04_load_students_snapshot_and_db_constraints(self):
        """TC-GRD-04: action_load_students() chỉ nạp enrolled, giữ credits_snapshot, bỏ qua dropped & SQL constraints."""
        course_snap = self.make_course('ORA04-SNAP', credits=3.0)
        sec = self.make_section('ORA04-SEC', course=course_snap, semester=self.sem1)
        sv_kept = self.make_extra_student('ORA04-SV1')
        sv_dropped = self.make_extra_student('ORA04-SV2')
        enr_kept = self.enroll_student(sv_kept, sec)
        enr_drop = self.enroll_student(sv_dropped, sec)
        enr_drop.drop_enrollment(reason='Rút học phần trước khi lập phiếu', ignore_min_credits=True)

        # Thay đổi tín chỉ gốc học phần sau khi đăng ký -> phiếu điểm vẫn phải giữ credits_snapshot=3.0
        course_snap.write({'credits': 4.0})
        sheet = self.make_sheet(sec, policy=self.policy_qc_2021, load_students=True)
        self.assertEqual(len(sheet.line_ids), 1)
        line = sheet.line_ids
        self.assertEqual(line.student_id, sv_kept)
        self.assertEqual(line.enrollment_id, enr_kept)
        self.assertAlmostEqual(line.credits_snapshot, 3.0, places=2)

        # Idempotent load
        sheet.action_load_students()
        self.assertEqual(len(sheet.line_ids), 1)

        # SQL constraints: tbu_grade_sheet
        with self.assertRaises(IntegrityError):
            self.sheets.create({'section_id': sec.id, 'policy_id': self.policy_qc_2021.id})
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_grade_sheet
                    (code, section_id, policy_id, sheet_type, revision, state)
                VALUES (%s, %s, %s, 'regular', 2, 'draft')
                """,
                [sheet.code.lower(), sec.id, self.policy_qc_2021.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_grade_sheet
                    (code, section_id, policy_id, sheet_type, revision, state)
                VALUES ('ORA04-DUP-REV', %s, %s, 'regular', 1, 'published')
                """,
                [sec.id, self.policy_qc_2021.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_grade_sheet
                    (code, section_id, policy_id, sheet_type, revision, state)
                VALUES ('ORA04-BAD-REV', %s, %s, 'regular', 0, 'published')
                """,
                [sec.id, self.policy_qc_2021.id],
            )

        # SQL constraints: tbu_grade_line
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_grade_line
                    (sheet_id, student_id, credits_snapshot, is_absent, is_banned, is_exempt, exclude_from_gpa, is_passed, is_failed_by_final)
                VALUES (%s, %s, 3.0, false, false, false, false, false, false)
                """,
                [sheet.id, sv_kept.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_grade_line
                    (sheet_id, student_id, credits_snapshot, is_absent, is_banned, is_exempt, exclude_from_gpa, is_passed, is_failed_by_final)
                VALUES (%s, %s, 0.0, false, false, false, false, false, false)
                """,
                [sheet.id, sv_dropped.id],
            )

        # Component score bounds (ORM & SQL)
        comp_score = line.component_score_ids[0]
        with self.assertRaises(ValidationError):
            comp_score.write({'score': 10.5})
        with self.assertRaises(ValidationError):
            comp_score.write({'score': -0.1})
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                'UPDATE tbu_grade_component_score SET score = 11.0 WHERE id = %s',
                [comp_score.id],
            )
        with self.assertRaises(IntegrityError):
            self.env.cr.execute(
                """
                INSERT INTO tbu_grade_component_score (grade_line_id, sheet_component_id, score)
                VALUES (%s, %s, 7.0)
                """,
                [line.id, comp_score.sheet_component_id.id],
            )

        # Summary unique (student_id, semester_id)
        self.summaries.create({
            'student_id': sv_kept.id,
            'semester_id': self.sem1.id,
            'policy_id': self.policy_qc_2021.id,
        })
        with self.assertRaises(IntegrityError):
            self.summaries.create({
                'student_id': sv_kept.id,
                'semester_id': self.sem1.id,
                'policy_id': self.policy_qc_2021.id,
            })

    def test_05_sheet_lifecycle_and_adjustment_revision_oracle_24(self):
        """TC-GRD-05: Tách quyền Nháp vs Công bố, return_to_draft(reason), đính chính revision (ORACLE-24)."""
        AcademicRecord = self.school['tbu.academic.record']
        sheet = self.make_sheet(self.sec_a, policy=self.policy_qc_2021, load_students=True)
        line = sheet.line_ids.filtered(lambda l: l.student_id == self.student_a)

        # Thiếu điểm thành phần -> chặn submit
        self.set_line_scores(line, {'CC': 7.0, 'GK': 7.0})
        with self.assertRaises(ValidationError):
            sheet.with_user(self.lecturer_user_a).action_submit()

        # Nhập đủ điểm & GV nộp phiếu -> submitted; chưa có bản ghi tbu.academic.record
        self.set_line_scores(line, {'CK': 7.0}, user=self.lecturer_user_a)
        sheet.with_user(self.lecturer_user_a).action_submit()
        self.assertEqual(sheet.state, 'submitted')
        self.assertEqual(sheet.submitted_by_id, self.lecturer_user_a)
        self.assertFalse(AcademicRecord.search([
            ('student_id', '=', self.student_a.id),
            ('course_id', '=', self.course_3a.id),
            ('semester_id', '=', self.sem1.id),
        ]))

        # Trả về nháp bắt buộc có lý do
        with self.assertRaises(ValidationError):
            sheet.action_return_to_draft('   ')
        sheet.action_return_to_draft('Kiểm tra lại điểm giữa kỳ')
        self.assertEqual(sheet.state, 'draft')
        self.assertEqual(sheet.return_reason, 'Kiểm tra lại điểm giữa kỳ')
        self.assertEqual(sheet.returned_by_id, self.office)

        # Nộp lại -> duyệt -> vẫn chưa công bố vào tbu.academic.record
        sheet.with_user(self.lecturer_user_a).action_submit()
        sheet.action_approve()
        self.assertEqual(sheet.state, 'approved')
        self.assertFalse(AcademicRecord.search([
            ('student_id', '=', self.student_a.id),
            ('course_id', '=', self.course_3a.id),
            ('semester_id', '=', self.sem1.id),
        ]))

        # Công bố chính thức -> tạo official rev1 & tổng kết học kỳ
        sheet.action_publish()
        self.assertEqual(sheet.state, 'published')
        rev1 = line.academic_record_id
        self.assertTrue(rev1)
        self.assertEqual(rev1.state, 'official')
        self.assertEqual(rev1.revision, 1)
        self.assertAlmostEqual(rev1.score_10, 7.0, places=2)
        self.assertEqual(rev1.letter_grade, 'B')
        self.assertEqual(line.publish_revision, 1)

        # Tạo phiếu đính chính (adjustment rev2), trước khi publish rev1 vẫn là official
        act_adj = sheet.action_create_adjustment_sheet()
        sheet_adj = self.sheets.browse(act_adj['res_id'])
        self.assertEqual(sheet_adj.sheet_type, 'adjustment')
        self.assertEqual(sheet_adj.revision, 2)
        self.assertEqual(sheet_adj.supersedes_sheet_id, sheet)
        self.assertEqual(sheet_adj.state, 'draft')

        line_adj = sheet_adj.line_ids.filtered(lambda l: l.student_id == self.student_a)
        self.set_line_scores(line_adj, {'CC': 9.0, 'GK': 9.0, 'CK': 9.0})
        self.assertEqual(rev1.state, 'official')

        # Công bố phiếu đính chính -> rev2 official, rev1 superseded
        self.publish_sheet(sheet_adj)
        rev2 = line_adj.academic_record_id
        self.assertEqual(rev2.state, 'official')
        self.assertEqual(rev2.revision, 2)
        self.assertEqual(rev2.supersedes_id, rev1)
        self.assertEqual(rev1.state, 'superseded')
        self.assertEqual(rev1.superseded_by_id, rev2)
        self.assertAlmostEqual(rev2.score_10, 9.0, places=2)
        self.assertEqual(rev2.letter_grade, 'A')

        summary = self.summaries.search([
            ('student_id', '=', self.student_a.id),
            ('semester_id', '=', self.sem1.id),
        ])
        self.assertAlmostEqual(summary.semester_gpa, 4.0, places=2)
        self.assertAlmostEqual(summary.cpa, 4.0, places=2)

    def test_06_retake_and_improvement_oracle_13_to_15(self):
        """TC-GRD-06: Học lại sau F & học cải thiện highest vs latest (ORACLE-13..ORACLE-15)."""
        # ORACLE-13: Học lại sau F (3 TC): Lần 1 2.0 (F), Lần 2 7.2 (B/3.0)
        sv13 = self.make_extra_student('ORA13-SV')
        sec13_1 = self.make_section('ORA13-S1', course=self.course_3a, semester=self.sem1)
        sec13_2 = self.make_section('ORA13-S2', course=self.course_3a, semester=self.sem2)
        self.enroll_student(sv13, sec13_1)
        self.enroll_student(sv13, sec13_2)

        sh13_1 = self.make_sheet(sec13_1, policy=self.policy_qc_2021)
        self.set_line_scores(sh13_1.line_ids, {'CC': 2.0, 'GK': 2.0, 'CK': 2.0})
        self.publish_sheet(sh13_1)

        sh13_2 = self.make_sheet(sec13_2, policy=self.policy_qc_2021)
        self.set_line_scores(sh13_2.line_ids, {'CC': 7.2, 'GK': 7.2, 'CK': 7.2})
        self.publish_sheet(sh13_2)

        sum13 = self.summaries.search([('student_id', '=', sv13.id), ('semester_id', '=', self.sem2.id)])
        self.assertAlmostEqual(sum13.cumulative_earned_credits, 3.0, places=2)
        self.assertAlmostEqual(sum13.cumulative_gpa_credits, 3.0, places=2)
        self.assertAlmostEqual(sum13.cpa, 3.0, places=2)

        # ORACLE-14: Cải thiện cao hơn (3 TC): Lần 1 4.5 (D/1.0), Lần 2 8.2 (B+/3.5) -> CPA 3.5, không cộng đúp TC
        sv14 = self.make_extra_student('ORA14-SV')
        sec14_1 = self.make_section('ORA14-S1', course=self.course_3a, semester=self.sem1)
        sec14_2 = self.make_section('ORA14-S2', course=self.course_3a, semester=self.sem2)
        self.enroll_student(sv14, sec14_1)
        self.enroll_student(sv14, sec14_2)

        sh14_1 = self.make_sheet(sec14_1, policy=self.policy_qc_2021)
        self.set_line_scores(sh14_1.line_ids, {'CC': 4.5, 'GK': 4.5, 'CK': 4.5})
        self.publish_sheet(sh14_1)

        sh14_2 = self.make_sheet(sec14_2, policy=self.policy_qc_2021)
        self.set_line_scores(sh14_2.line_ids, {'CC': 8.2, 'GK': 8.2, 'CK': 8.2})
        self.publish_sheet(sh14_2)

        sum14 = self.summaries.search([('student_id', '=', sv14.id), ('semester_id', '=', self.sem2.id)])
        self.assertAlmostEqual(sum14.cumulative_earned_credits, 3.0, places=2)
        self.assertAlmostEqual(sum14.cumulative_gpa_credits, 3.0, places=2)
        self.assertAlmostEqual(sum14.cpa, 3.5, places=2)

        # ORACLE-15: Cải thiện thấp hơn (3 TC): Lần 1 6.0 (C/2.0), Lần 2 4.2 (D/1.0)
        # QC-2021 (highest) chọn C (2.0)
        sv15_high = self.make_extra_student('ORA15-H')
        sec15_h1 = self.make_section('ORA15-H1', course=self.course_3a, semester=self.sem1)
        sec15_h2 = self.make_section('ORA15-H2', course=self.course_3a, semester=self.sem2)
        self.enroll_student(sv15_high, sec15_h1)
        self.enroll_student(sv15_high, sec15_h2)

        sh15_h1 = self.make_sheet(sec15_h1, policy=self.policy_qc_2021)
        self.set_line_scores(sh15_h1.line_ids, {'CC': 6.0, 'GK': 6.0, 'CK': 6.0})
        self.publish_sheet(sh15_h1)

        sh15_h2 = self.make_sheet(sec15_h2, policy=self.policy_qc_2021)
        self.set_line_scores(sh15_h2.line_ids, {'CC': 4.2, 'GK': 4.2, 'CK': 4.2})
        self.publish_sheet(sh15_h2)

        sum15_high = self.summaries.search([('student_id', '=', sv15_high.id), ('semester_id', '=', self.sem2.id)])
        self.assertAlmostEqual(sum15_high.cpa, 2.0, places=2)
        self.assertAlmostEqual(sum15_high.cumulative_earned_credits, 3.0, places=2)

        # QC-ALT (latest) chọn D (1.0)
        self.create_qc_alt(code='QC-ALT-15', cohort_ids=self.cohort_k26.ids, effective_from_date='2026-01-01')
        sem_k26_2 = self.school['tbu.semester'].create({
            'code': f'{self.prefix}-K26-HK2',
            'name': 'HK2 K26',
            'academic_year_id': self.academic_year_k26.id,
            'sequence': 2,
            'semester_type': 'regular',
            'start_date': f'{self.year_k26}-06-01',
            'end_date': f'{self.year_k26}-10-31',
        })
        sem_k26_2.action_open()
        sec15_l1 = self.make_section('ORA15-L1', course=self.course_3b, semester=self.sem_k26)
        sec15_l2 = self.make_section('ORA15-L2', course=self.course_3b, semester=sem_k26_2)
        self.enroll_student(self.student_k26, sec15_l1)
        self.enroll_student(self.student_k26, sec15_l2)

        sh15_l1 = self.make_sheet(sec15_l1)
        self.set_line_scores(sh15_l1.line_ids, {'CC': 6.0, 'GK': 6.0, 'CK': 6.0})
        self.publish_sheet(sh15_l1)

        sh15_l2 = self.make_sheet(sec15_l2)
        self.set_line_scores(sh15_l2.line_ids, {'CC': 4.2, 'GK': 4.2, 'CK': 4.2})
        self.publish_sheet(sh15_l2)

        sum15_lat = self.summaries.search([('student_id', '=', self.student_k26.id), ('semester_id', '=', sem_k26_2.id)])
        self.assertAlmostEqual(sum15_lat.cpa, 1.0, places=2)
        self.assertAlmostEqual(sum15_lat.cumulative_earned_credits, 3.0, places=2)

    def test_07_gpa_cpa_gdtc_and_classification_oracle_17_to_20(self):
        """TC-GRD-07: GPA, GDTC ngoài GPA, CPA 2 kỳ có học lại & 7 mốc xếp loại (ORACLE-17..ORACLE-20)."""
        # ORACLE-17 + ORACLE-18: M1 3TC (4.0), M2 3TC (3.0), M3 2TC (2.0), GDTC 2TC (exclude_from_gpa=True, 8.0 B+)
        sv17 = self.make_extra_student('ORA17-SV')
        sec_m1 = self.make_section('ORA17-M1', course=self.course_3a, semester=self.sem1)
        sec_m2 = self.make_section('ORA17-M2', course=self.course_3b, semester=self.sem1)
        sec_m3 = self.make_section('ORA17-M3', course=self.course_2, semester=self.sem1)
        sec_gdtc = self.make_section('ORA17-GD', course=self.course_gdtc, semester=self.sem1)
        for sec, score_val in ((sec_m1, 9.0), (sec_m2, 7.5), (sec_m3, 6.0), (sec_gdtc, 8.0)):
            self.enroll_student(sv17, sec)
            sh = self.make_sheet(sec, policy=self.policy_qc_2021)
            self.set_line_scores(sh.line_ids, {'CC': score_val, 'GK': score_val, 'CK': score_val})
            self.publish_sheet(sh)

        sum17 = self.summaries.search([('student_id', '=', sv17.id), ('semester_id', '=', self.sem1.id)])
        # (12 + 9 + 4) / 8 = 3.125 -> 3.13 Khá; GDTC không cộng vào gpa_credits / cumulative_gpa_credits
        self.assertAlmostEqual(sum17.semester_gpa, 3.13, places=2)
        self.assertEqual(sum17.semester_rank, 'Khá')
        self.assertAlmostEqual(sum17.earned_credits, 8.0, places=2)
        self.assertAlmostEqual(sum17.gpa_credits, 8.0, places=2)
        self.assertAlmostEqual(sum17.non_gpa_earned_credits, 2.0, places=2)
        self.assertAlmostEqual(sum17.cumulative_gpa_credits, 8.0, places=2)
        self.assertAlmostEqual(sum17.cumulative_non_gpa_earned_credits, 2.0, places=2)

        # Kiểm tra ORACLE-18 đứng riêng chỉ có môn GDTC
        sv18 = self.make_extra_student('ORA18-SV')
        sec_gd_only = self.make_section('ORA18-GD', course=self.course_gdtc, semester=self.sem1)
        self.enroll_student(sv18, sec_gd_only)
        sh18 = self.make_sheet(sec_gd_only, policy=self.policy_qc_2021)
        self.set_line_scores(sh18.line_ids, {'CC': 8.0, 'GK': 8.0, 'CK': 8.0})
        self.assertTrue(sh18.line_ids.is_passed)
        self.publish_sheet(sh18)
        sum18 = self.summaries.search([('student_id', '=', sv18.id), ('semester_id', '=', self.sem1.id)])
        self.assertAlmostEqual(sum18.non_gpa_earned_credits, 2.0, places=2)
        self.assertAlmostEqual(sum18.gpa_credits, 0.0, places=2)
        self.assertAlmostEqual(sum18.cumulative_gpa_credits, 0.0, places=2)

        # ORACLE-19: HK1 M1 3TC (F/0.0), M2 3TC (B/3.0) -> HK1 GPA=1.50;
        # HK2 M1 3TC (B+/3.5), M3 4TC (A/4.0) -> HK2 GPA=3.79, CPA=3.55 Giỏi, cumulative_earned=10
        sv19 = self.make_extra_student('ORA19-SV')
        for sec, sc in (
            (self.make_section('ORA19-H1M1', course=self.course_3a, semester=self.sem1), 2.0),
            (self.make_section('ORA19-H1M2', course=self.course_3b, semester=self.sem1), 7.5),
            (self.make_section('ORA19-H2M1', course=self.course_3a, semester=self.sem2), 8.2),
            (self.make_section('ORA19-H2M3', course=self.course_4, semester=self.sem2), 9.0),
        ):
            self.enroll_student(sv19, sec)
            sh = self.make_sheet(sec, policy=self.policy_qc_2021)
            self.set_line_scores(sh.line_ids, {'CC': sc, 'GK': sc, 'CK': sc})
            self.publish_sheet(sh)

        sum19_1 = self.summaries.search([('student_id', '=', sv19.id), ('semester_id', '=', self.sem1.id)])
        sum19_2 = self.summaries.search([('student_id', '=', sv19.id), ('semester_id', '=', self.sem2.id)])
        self.assertAlmostEqual(sum19_1.semester_gpa, 1.50, places=2)
        self.assertAlmostEqual(sum19_2.semester_gpa, 3.79, places=2)
        self.assertAlmostEqual(sum19_2.cpa, 3.55, places=2)
        self.assertEqual(sum19_2.academic_rank, 'Giỏi')
        self.assertAlmostEqual(sum19_2.cumulative_earned_credits, 10.0, places=2)

        # ORACLE-20: Kiểm tra đủ 7 mốc biên xếp loại qua dữ liệu thật recompute_for_students
        boundary_cases = [
            (3.60, 'Xuất sắc', [(9.0, 9.0, 'A', 4.0, True), (1.0, 2.0, 'F', 0.0, False)]),
            (3.59, 'Giỏi', [(26.0, 9.0, 'A', 4.0, True), (3.0, 2.0, 'F', 0.0, False)]),
            (3.20, 'Giỏi', [(4.0, 9.0, 'A', 4.0, True), (1.0, 2.0, 'F', 0.0, False)]),
            (2.50, 'Khá', [(5.0, 7.5, 'B', 3.0, True), (1.0, 2.0, 'F', 0.0, False)]),
            (2.00, 'Trung bình', [(2.0, 7.5, 'B', 3.0, True), (1.0, 2.0, 'F', 0.0, False)]),
            (1.99, 'Yếu', [(39.0, 6.0, 'C', 2.0, True), (1.0, 5.2, 'D+', 1.5, True)]),
            (0.99, 'Kém', [(33.0, 5.2, 'D+', 1.5, True), (17.0, 2.0, 'F', 0.0, False)]),
        ]
        AcademicRecord = self.school['tbu.academic.record']
        for idx, (expected_gpa, expected_rank, parts) in enumerate(boundary_cases, start=1):
            with self.subTest(gpa=expected_gpa, rank=expected_rank):
                sv = self.make_extra_student(f'ORA20-SV{idx}')
                for pidx, (cr, s10, letter, s4, passed) in enumerate(parts, start=1):
                    crs = self.make_course(f'ORA20-C{idx}-{pidx}', credits=cr)
                    AcademicRecord.publish_official_record({
                        'student_id': sv.id,
                        'course_id': crs.id,
                        'semester_id': self.sem1.id,
                        'credits_snapshot': cr,
                        'score_10': s10,
                        'letter_grade': letter,
                        'score_4': s4,
                        'is_passed': passed,
                    })
                self.summaries.recompute_for_students(sv, from_semester=self.sem1)
                sm = self.summaries.search([('student_id', '=', sv.id), ('semester_id', '=', self.sem1.id)])
                self.assertAlmostEqual(sm.semester_gpa, expected_gpa, places=2)
                self.assertAlmostEqual(sm.cpa, expected_gpa, places=2)
                self.assertEqual(sm.semester_rank, expected_rank)
                self.assertEqual(sm.academic_rank, expected_rank)

    def test_08_academic_warnings_oracle_21_to_23(self):
        """TC-GRD-08: Cảnh báo rớt > 10 TC, GPA/CPA dưới ngưỡng & 2 kỳ liên tiếp (ORACLE-21..ORACLE-23)."""
        AcademicRecord = self.school['tbu.academic.record']

        # ORACLE-21: Rớt 11 TC trong 1 kỳ (> 10 TC) -> warning_1
        sv21 = self.make_extra_student('ORA21-SV')
        c4_a = self.make_course('ORA21-C4A', credits=4.0)
        c4_b = self.make_course('ORA21-C4B', credits=4.0)
        c3_c = self.make_course('ORA21-C3C', credits=3.0)
        for crs in (c4_a, c4_b, c3_c):
            sec = self.make_section(f'SEC-{crs.code}', course=crs, semester=self.sem1)
            self.enroll_student(sv21, sec)
            sh = self.make_sheet(sec, policy=self.policy_qc_2021)
            self.set_line_scores(sh.line_ids, {'CC': 2.0, 'GK': 2.0, 'CK': 2.0})
            self.publish_sheet(sh)
        sum21 = self.summaries.search([('student_id', '=', sv21.id), ('semester_id', '=', self.sem1.id)])
        self.assertAlmostEqual(sum21.failed_credits, 11.0, places=2)
        self.assertEqual(sum21.warning_level, 'warning_1')
        self.assertIn('10', sum21.warning_reasons)

        # ORACLE-22 (1): HK1 năm 1 GPA = 0.75 (< 0.80) -> warning_1
        sv22a = self.make_extra_student('ORA22A-SV')
        c22a_1 = self.make_course('ORA22A-C1', credits=3.0)
        c22a_2 = self.make_course('ORA22A-C2', credits=1.0)
        AcademicRecord.publish_official_record({
            'student_id': sv22a.id, 'course_id': c22a_1.id, 'semester_id': self.sem1.id,
            'credits_snapshot': 3.0, 'score_10': 4.5, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True,
        })
        AcademicRecord.publish_official_record({
            'student_id': sv22a.id, 'course_id': c22a_2.id, 'semester_id': self.sem1.id,
            'credits_snapshot': 1.0, 'score_10': 2.0, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False,
        })
        self.summaries.recompute_for_students(sv22a, from_semester=self.sem1)
        sum22a = self.summaries.search([('student_id', '=', sv22a.id), ('semester_id', '=', self.sem1.id)])
        self.assertAlmostEqual(sum22a.semester_gpa, 0.75, places=2)
        self.assertEqual(sum22a.warning_level, 'warning_1')

        # ORACLE-22 (2): HK1 bình thường (3 TC A -> 4.0), HK2 GPA = 0.95 (< 1.00, CPA >= 1.20, failed <= 10) -> warning_1
        sv22b = self.make_extra_student('ORA22B-SV')
        c22b_1 = self.make_course('ORA22B-C1', credits=3.0)
        c22b_2 = self.make_course('ORA22B-C2', credits=19.0)
        c22b_3 = self.make_course('ORA22B-C3', credits=1.0)
        AcademicRecord.publish_official_record({
            'student_id': sv22b.id, 'course_id': c22b_1.id, 'semester_id': self.sem1.id,
            'credits_snapshot': 3.0, 'score_10': 9.0, 'letter_grade': 'A', 'score_4': 4.0, 'is_passed': True,
        })
        AcademicRecord.publish_official_record({
            'student_id': sv22b.id, 'course_id': c22b_2.id, 'semester_id': self.sem2.id,
            'credits_snapshot': 19.0, 'score_10': 4.5, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True,
        })
        AcademicRecord.publish_official_record({
            'student_id': sv22b.id, 'course_id': c22b_3.id, 'semester_id': self.sem2.id,
            'credits_snapshot': 1.0, 'score_10': 2.0, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False,
        })
        self.summaries.recompute_for_students(sv22b, from_semester=self.sem1)
        sum22b_1 = self.summaries.search([('student_id', '=', sv22b.id), ('semester_id', '=', self.sem1.id)])
        sum22b_2 = self.summaries.search([('student_id', '=', sv22b.id), ('semester_id', '=', self.sem2.id)])
        self.assertEqual(sum22b_1.warning_level, 'none')
        self.assertAlmostEqual(sum22b_2.semester_gpa, 0.95, places=2)
        self.assertGreaterEqual(sum22b_2.cpa, 1.20)
        self.assertEqual(sum22b_2.warning_level, 'warning_1')

        # ORACLE-22 (3): HK1 bình thường (6 TC D+ -> 1.50), HK2 GPA=1.00 (>= 1.00), CPA=1.15 (< 1.20) -> warning_1
        sv22c = self.make_extra_student('ORA22C-SV')
        c22c_1 = self.make_course('ORA22C-C1', credits=6.0)
        c22c_2 = self.make_course('ORA22C-C2', credits=14.0)
        AcademicRecord.publish_official_record({
            'student_id': sv22c.id, 'course_id': c22c_1.id, 'semester_id': self.sem1.id,
            'credits_snapshot': 6.0, 'score_10': 5.2, 'letter_grade': 'D+', 'score_4': 1.5, 'is_passed': True,
        })
        AcademicRecord.publish_official_record({
            'student_id': sv22c.id, 'course_id': c22c_2.id, 'semester_id': self.sem2.id,
            'credits_snapshot': 14.0, 'score_10': 4.5, 'letter_grade': 'D', 'score_4': 1.0, 'is_passed': True,
        })
        self.summaries.recompute_for_students(sv22c, from_semester=self.sem1)
        sum22c_1 = self.summaries.search([('student_id', '=', sv22c.id), ('semester_id', '=', self.sem1.id)])
        sum22c_2 = self.summaries.search([('student_id', '=', sv22c.id), ('semester_id', '=', self.sem2.id)])
        self.assertEqual(sum22c_1.warning_level, 'none')
        self.assertAlmostEqual(sum22c_2.semester_gpa, 1.00, places=2)
        self.assertAlmostEqual(sum22c_2.cpa, 1.15, places=2)
        self.assertEqual(sum22c_2.warning_level, 'warning_1')

        # ORACLE-23: Cảnh báo 2 học kỳ chính liên tiếp -> nâng lên warning_2 (học kỳ hè không xét / không làm gãy chuỗi)
        sv23 = self.make_extra_student('ORA23-SV')
        c23_1 = self.make_course('ORA23-C1', credits=3.0)
        c23_2 = self.make_course('ORA23-C2', credits=3.0)
        c23_3 = self.make_course('ORA23-C3', credits=3.0)
        AcademicRecord.publish_official_record({
            'student_id': sv23.id, 'course_id': c23_1.id, 'semester_id': self.sem1.id,
            'credits_snapshot': 3.0, 'score_10': 2.0, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False,
        })
        AcademicRecord.publish_official_record({
            'student_id': sv23.id, 'course_id': c23_2.id, 'semester_id': self.sem2.id,
            'credits_snapshot': 3.0, 'score_10': 2.0, 'letter_grade': 'F', 'score_4': 0.0, 'is_passed': False,
        })
        AcademicRecord.publish_official_record({
            'student_id': sv23.id, 'course_id': c23_3.id, 'semester_id': self.sem_summer.id,
            'credits_snapshot': 3.0, 'score_10': 9.0, 'letter_grade': 'A', 'score_4': 4.0, 'is_passed': True,
        })
        self.summaries.recompute_for_students(sv23, from_semester=self.sem1)

        sum23_1 = self.summaries.search([('student_id', '=', sv23.id), ('semester_id', '=', self.sem1.id)])
        sum23_2 = self.summaries.search([('student_id', '=', sv23.id), ('semester_id', '=', self.sem2.id)])
        sum23_h = self.summaries.search([('student_id', '=', sv23.id), ('semester_id', '=', self.sem_summer.id)])
        self.assertEqual(sum23_1.warning_level, 'warning_1')
        self.assertEqual(sum23_1.consecutive_warning_count, 1)
        self.assertEqual(sum23_2.warning_level, 'warning_2')
        self.assertEqual(sum23_2.consecutive_warning_count, 2)
        self.assertEqual(sum23_h.warning_level, 'none')
