# Báo cáo QA — P10 Hardening & Regression (Toàn dự án TBU-UIS / Odoo 20)

- **Ngày thực hiện:** 2026-12-18
- **Thực hiện bởi:** Agent 4 (`tbu-qa` — QA & Security/Concurrency Engineer)
- **Phạm vi:** 10 module (`tbu_base`, `tbu_catalog`, `tbu_curriculum`, `tbu_people`, `tbu_records`, `tbu_scheduling`, `tbu_portal`, `tbu_enrollment`, `tbu_grading`, `tbu_finance`)
- **Kết luận Gate P10:** **`PASS Gate P10 — Sẵn sàng nghiệm thu toàn dự án`**

---

## 1. Static Security Audit & Chuẩn Odoo 20.0

### 1.1. Rà soát `.sudo()`, `su=True`, `compute_sudo`, SQL
| Hạng mục | Kết quả | Ghi chú |
|---|---|---|
| `.sudo()` / `su=True` ngoài `tests/` | `56` hit (`53` dòng code + `3` comment) trên 6 file model | `0` nguy cơ bypass phân quyền; `0` hit trong `controllers/*.py` |
| `compute_sudo=True` | `95` field (`tbu_enrollment: 13`, `tbu_finance: 16`, `tbu_grading: 34`, `tbu_people: 6`, `tbu_records: 8`, `tbu_scheduling: 18`) | Phục vụ nhãn hiển thị/thống kê lưu trữ nội bộ |
| `cr.execute` | `8` chỗ (`enrollment_lock.py`, `tbu_grade_sheet.py`, `tbu_academic_record.py`, `resources.py`) | 100% dùng `odoo.tools.SQL` + `SQL.identifier()` + bound params |
| XML Views (`views/*.xml`) | `38` file, `0` parse error | `<tree`: `0`, `attrs=`: `0`, `states=`: `0` |
| Vệ sinh Git (`git ls-files`) | `233` file tracked | Không có `config/odoo_test.conf`, `.env`, `*.dump`, `filestore/`, `.local_data_dir/`, `server/`, `python/`, `PostgreSQL/` (chỉ có `config/odoo_test.conf.example`) |

Phân loại chi tiết các nhóm `.sudo()` / `su=True` (53 dòng code):
- `tbu_enrollment/models/tbu_enrollment.py` (22 dòng): đều chạy sau `_authorize_student_mutation()`, `get_student_enrollments()`, hoặc kiểm tra `group_tbu_academic_office` / `student.user_id == self.env.user` + `check_access()`.
- `tbu_enrollment/models/tbu_enrollment_period.py` (5 dòng): đọc `tbu.system.parameter` và kiểm tra toàn vẹn tham chiếu `tbu.enrollment` sau `check_access('write')` / `_check_office_workflow()`.
- `tbu_grading/models/tbu_grading_policy.py` (5 dòng): sinh mã version kế tiếp và tra cứu policy hiệu lực sau `self.check_access('read')`.
- `tbu_people/models/tbu_lecturer.py` (4 dòng) & `tbu_student.py` (5 dòng): kiểm tra ràng buộc liên module và tạo/đồng bộ `res.partner` tối thiểu không chứa PII sau `check_access()`.
- `tbu_people/models/tbu_portal_account_wizard.py` (5 dòng code + 3 comment): kiểm tra tường minh `group_tbu_academic_office` / `group_tbu_sys_admin` + `target.check_access('write')` + chặn trùng/hạ cấp tài khoản Internal trước khi `.sudo()`.
- `tbu_records/models/tbu_academic_record.py` (5 dòng): chỉ nâng quyền khi `portal=True` sau `_check_student()` xác thực ownership, chỉ đọc metadata môn học/tương đương/cờ `require_passed`.

### 1.2. Rà soát `security/ir.access.csv` (10 module)
- **9/9 module có model** đạt chuẩn header 6 cột `id,name,model_id,group_id/id,operation,domain`, `0` dòng sai số cột, `0` dòng sai tiền tố `model_`:

| Module | Data rows | Ghi chú quyền `c/u/d` nhóm rủi ro |
|---|---:|---|
| `tbu_base` | 4 | Không có |
| `tbu_catalog` | 36 | 2 dòng restriction blank-group (`crud` owner-only trên import wizard/line) |
| `tbu_curriculum` | 18 | Không có |
| `tbu_enrollment` | 10 | Không có |
| `tbu_finance` | 9 | Không có |
| `tbu_grading` | 41 | `group_tbu_lecturer` chỉ có `u` (không `c/d`) trên sheet/line/score phạm vi lớp được phân công & trạng thái `draft` |
| `tbu_people` | 13 | 1 dòng restriction blank-group (`crud` owner-only trên `tbu.portal.account.wizard`) |
| `tbu_portal` | N/A | Không định nghĩa model (chỉ controllers + templates) |
| `tbu_records` | 8 | 2 dòng restriction blank-group (`crud` owner-only trên import wizard/line) |
| `tbu_scheduling` | 10 | Không có |
| **Tổng** | **149** | `0` quyền `c/u/d` cho `base.group_user`, `base.group_portal`, `base.group_public`, `base.group_everyone`, `group_tbu_student` |

### 1.3. Rà soát `controllers/*.py` & Export
- 4 file controller (`tbu_portal`, `tbu_enrollment`, `tbu_grading`, `tbu_finance`): 100% `auth='user'`, khai báo tường minh `methods=['GET']` (`readonly=True`) hoặc `methods=['POST']` (`csrf=True`), `0` `.sudo()`.
- Chống IDOR bằng `_require_tbu_student()` / `_require_tbu_lecturer()`, đối chiếu ownership và ACL/domain `ir.access.csv` -> `Forbidden()`.
- Backend export `/tbu/grading/student/<int:student_id>/transcript/<any(pdf,xlsx):fmt>` chặn `user._is_public() or user.share` và kiểm tra `student.check_access('read')`.
- `Content-Disposition` filename (`transcript_{student.student_code}.{fmt}`) an toàn trước header/path injection nhờ regex `^[A-Za-z0-9_.-]+$` trong `tbu.student._check_student_code()`.
- `export_student_transcript_pdf()` và `export_student_transcript_xlsx()` đều đi qua `build_student_transcript_data(student)` để kiểm quyền trước khi xuất.

### 1.4. 4 Điểm Hardening đã phát hiện, A2 vá và xác minh sau vá
| # | Mức độ | Phát hiện | Trạng thái |
|---|---|---|---|
| 1 | Low–Medium | Nguy cơ Excel Formula Injection trong `tbu_student_term_summary.py` (`xlsxwriter` mặc định `strings_to_formulas=True`) | **FIXED & VERIFIED** (`'strings_to_formulas': False` + `_safe_xlsx_text()`) |
| 2 | Low–Medium | ReportLab `Paragraph()` nhận text chưa escape XML trong `tbu_student_term_summary.py` | **FIXED & VERIFIED** (`xml_escape(...)`) |
| 3 | Low | `tbu_grading_policy.py::resolve_policy()` thiếu `student_rec.check_access('read')` | **FIXED & VERIFIED** (`student_rec.check_access('read')` hiện diện) |
| 4 | Low (Warning) | `tbu.tuition.billing.batch` cảnh báo `inconsistent 'compute_sudo'` & `inconsistent 'store'` | **FIXED & VERIFIED** (`INCONSISTENT_WARNING_HITS=0` trong log sau vá) |

**Bằng chứng kiểm tra sau vá (`python.exe` + Odoo upgrade):**
- Static/unit check:
  - `HAS_STRINGS_TO_FORMULAS_FALSE: True`, `HAS_XML_ESCAPE_CALL: True`, `HAS_SAFE_XLSX_TEXT_DEF: True`, `POLICY_HAS_STUDENT_CHECK_ACCESS: True`
  - `_safe_xlsx_text('=SUM(1,2)') == "'=SUM(1,2)"` (`ok=True`), `_safe_xlsx_text('+1') == "'+1"` (`ok=True`), `_safe_xlsx_text('-1+2') == "'-1+2"` (`ok=True`), `_safe_xlsx_text('@SUM') == "'@SUM"` (`ok=True`), `_safe_xlsx_text('Nguyễn Văn A') == 'Nguyễn Văn A'` (`ok=True`)
  - `xml_escape('A <B> & C') == 'A &lt;B&gt; &amp; C'` (`ok=True`)
- Odoo upgrade verify (`tbu_test_gate_r3_int`, `-u tbu_grading,tbu_finance --test-tags /tbu_grading,/tbu_finance`, log `docs/qa/last_run_p10_post_hardening.log`):
  - **`EXIT_CODE=0`**, Duration: `30s`
  - `26 post-tests in 22.85s, 19027 queries` (`tbu_finance: 23 tests 12.37s 10007 queries`, `tbu_grading: 19 tests 8.45s 8695 queries`)
  - **`0 failed, 0 error(s) of 26 tests when loading database 'tbu_test_gate_r3_int'`**
  - `INCONSISTENT_WARNING_HITS=0`, non-GC error: `0` (461 dòng `INFO` Windows filestore GC `WinError 5` đã biết).

---

## 2. Hồi quy Nâng cấp Toàn bộ 10 Module (`tbu_test_gate_r3_int`)

- **Log:** `docs/qa/last_run_p10_upgrade_all.log`
- **Kết quả:** **`EXIT_CODE=0`**, Duration: `56s`, `104 post-tests in 45.92s, 48555 queries`
- **Summary:** **`0 failed, 0 error(s) of 104 tests when loading database 'tbu_test_gate_r3_int'`**
- **Non-GC errors:** `0` (`913` dòng `PermissionError: [WinError 5]` thuộc filestore GC Windows đã biết).
- Ghi chú: Số test theo từng module `tbu_*` khớp 100% với Gate R3 (ở Gate R3 có thêm `web: 6 tests` nên tổng unique là `106`, còn P10 chạy thuần `--test-tags '/tbu_*'` cho `104` unique tests).

| Module | Tests | Thời gian | Queries |
|---|---:|---:|---:|
| `tbu_base` | 12 | 1.63s | 2,093 |
| `tbu_catalog` | 16 | 3.96s | 5,275 |
| `tbu_curriculum` | 16 | 2.52s | 3,393 |
| `tbu_enrollment` | 20 | 7.38s | 7,905 |
| `tbu_finance` | 23 | 10.13s | 9,966 |
| `tbu_grading` | 19 | 7.92s | 8,677 |
| `tbu_people` | 16 | 3.97s | 5,203 |
| `tbu_portal` | 10 | 2.29s | 1,159 |
| `tbu_records` | 12 | 1.71s | 1,980 |
| `tbu_scheduling` | 14 | 2.35s | 2,579 |

---

## 3. Diễn tập Backup & Restore (`tbu_test_gate_r3_int` -> `tbu_test_p10_restore`)

- **Thư mục backup:** `.local_data_dir\backups\p10_drill\` (ignored bởi `.gitignore`)
- **DB Dump (`pg_dump -Fc`):** `tbu_test_gate_r3_int.dump` — `5,938,753` bytes (`0.96s`)
- **Filestore Backup (`Compress-Archive`):** `tbu_test_gate_r3_int_filestore.zip` — `339` files, raw `64,327,847` bytes, zip `12,853,531` bytes (`9.39s`)
- **DB Restore (`createdb` + `pg_restore --no-owner --no-privileges`):** `exit_code=0` (`9.88s`)
- **Filestore Restore (`Expand-Archive`):** `339` files (`5.84s`)

### Đối chiếu Parity (`src` vs `dst`) — **100% `match=True`**
| Đối tượng | `tbu_test_gate_r3_int` | `tbu_test_p10_restore` | Match |
|---|---:|---:|:---:|
| `installed_tbu_modules` | 10 | 10 | True |
| `res_users` | 4 | 4 | True |
| `res_groups` | 43 | 43 | True |
| `ir_model_data` | 19,344 | 19,344 | True |
| `ir_attachment` | 145 | 145 | True |
| `ir_ui_view` | 1,188 | 1,188 | True |
| `ir_ui_menu` | 258 | 258 | True |
| `tbu_system_parameter` | 5 | 5 | True |
| `tbu_semester` | 0 | 0 | True |
| `tbu_course` | 0 | 0 | True |
| `tbu_student` | 0 | 0 | True |
| `filestore_files` | 339 | 339 | True |

### Xác minh Odoo trên DB vừa khôi phục (`tbu_test_p10_restore`)
- **Lệnh:** `-u tbu_base,tbu_grading,tbu_finance --test-enable --test-tags /tbu_base,/tbu_grading,/tbu_finance`
- **Log:** `docs/qa/last_run_p10_restore_verify.log`
- **Kết quả:** **`EXIT_CODE=0`**, Duration: `37s`, `34 post-tests in 26.02s, 21124 queries` (`tbu_base: 12`, `tbu_finance: 23`, `tbu_grading: 19`)
- **Summary:** **`0 failed, 0 error(s) of 34 tests when loading database 'tbu_test_p10_restore'`**
- **Non-GC errors:** `0` (`62` dòng `INFO` Windows filestore GC `WinError 5`).

---

## 4. Hồi quy Concurrency / Load Test trên DB khôi phục (`tbu_test_p10_restore`)

- **Lệnh:** `tests/load/load_test_enrollment.py --db tbu_test_p10_restore --cleanup`
- **Run prefix:** `LOAD-F3BCE3` (`--cleanup` hoàn tất sạch), **`EXIT_CODE=0`**, Duration: `17s`

| Chỉ số | Giá trị |
|---|---:|
| `total_requests` | 810 |
| `committed_success` | 137 |
| `business_rejected` | 660 |
| `serialization_retries` | 328 |
| `serialization_exhausted` | 13 |
| `elapsed_seconds` | 9.725 |
| `throughput_rps` | 83.29 |
| `latency_p50_ms` / `p95` / `max` | 128.70 / 538.31 / 1444.39 |
| `oversell_violations` | **0** |
| `over_credit_violations` | **0** |
| `dup_enrollments` | **0** |
| `schedule_conflicts` | **0** |
| `deadlocks` | **0** |
| `unexpected_errors` | **0** |
| **`GATE_R1_LOAD_AUDIT`** | **`PASS`** |

---

## 5. Kết luận

Toàn bộ hạng mục P10 (Static Security Audit, 4 bản vá Hardening sau xác minh, hồi quy nâng cấp đồng thời 10 module `104/104`, diễn tập Backup/Restore parity 100% + Odoo verify `34/34`, và Load Test `810` req `GATE_R1_LOAD_AUDIT : PASS`) đều đạt **`0 failed, 0 error(s)`** với `ExitCode: 0`.

**Trạng thái:** **`PASS Gate P10 — Sẵn sàng nghiệm thu toàn dự án`**
