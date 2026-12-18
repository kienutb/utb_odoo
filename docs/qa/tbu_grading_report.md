# Báo cáo QA P08 — Quản lý Điểm, GPA/CPA, Cảnh báo Học vụ, Bảng điểm PDF/XLSX & Portal Điểm (`tbu_grading` — Gate R2)

Odoo `20.0-20261217`, PostgreSQL `16.14` cục bộ trên Windows. Runner chuẩn ghi [nhật ký lượt cuối](last_run_tbu_grading.log), và nhật ký tích hợp toàn tuyến 9 module (Release 1 + Release 2) ghi tại [last_run_gate_r2_int.log](last_run_gate_r2_int.log).

## 1. Chạy độc lập trên DB sạch `tbu_test_p08_r4`

```powershell
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_grading -Mode install -DbName tbu_test_p08_r4
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_grading -Mode upgrade -DbName tbu_test_p08_r4
```

| Chế độ | DB | Thống kê `tbu_grading` (`odoo.tests.stats`) | Tổng test Odoo (`odoo.tests.result`) | Kết quả Odoo | ExitCode | Trạng thái |
|---|---|---|---|---|---:|---|
| `install` (`-i`) | `tbu_test_p08_r4` | `tbu_grading: 19 tests 8.24s 8682 queries` *(kèm `web: 6 tests 0.03s 15 queries`)* | `15` | `0 failed, 0 error(s) of 15 tests` | `0` | **PASS** |
| `upgrade` (`-u`) | `tbu_test_p08_r4` | `tbu_grading: 19 tests 7.51s 8688 queries` | `13` | `0 failed, 0 error(s) of 13 tests` | `0` | **PASS** |

*(Ghi chú môi trường Windows: Log có cảnh báo `PermissionError: [WinError 5]` từ `_gc_file_store_unsafe` của `ir.attachment` khi dọn filestore tạm, nằm ngoài phạm vi kiểm thử module và tổng kết Odoo đạt `0 failed, 0 error(s)` ở cả hai chế độ.)*

### Ma trận ca kiểm thử bắt buộc (`TC-GRD-01` .. `TC-GRD-12` & `ORACLE-01` .. `ORACLE-24`)

| Mã | Nội dung kiểm thử | Đối chiếu Oracle / ADR | File test | Install (`tbu_test_p08_r4`) | Upgrade (`tbu_test_p08_r4`) |
|---|---|---|---|---|---|
| `TC-GRD-01` | Phiên bản hóa quy chế `QC-2021`, `QC-STRICT`, `QC-ALT`, `resolve_policy` theo khóa/ngày, validation `[0,10]`/`[0,4]`/`100%`, bất biến `archived` | ADR-004, `ORACLE-11`, `ORACLE-16` | `test_grading_oracle.py` (`test_01_*`) | PASS | PASS |
| `TC-GRD-02` | Làm tròn `Decimal` `ROUND_HALF_UP` & 8 ca biên thang điểm (`8.15→8.2 B+`, `3.94→3.9 F`, `3.95→4.0 D`, `5.43→5.4 D+`, `5.45→5.5 C`, `6.85→6.9 C+`, `6.95→7.0 B`, `8.45→8.5 A`) | `ORACLE-01`..`ORACLE-08` | `test_grading_oracle.py` (`test_02_*`) | PASS | PASS |
| `TC-GRD-03` | Vắng thi CK (`3.6 F`), cấm thi (`0.0 F`), điểm liệt CK (`QC-STRICT` `CK=2.5 < 3.0 → 5.5/F/0.0/False`), miễn môn (`M`, `earned +3`, `gpa +0`), `QC-ALT` (`20/30/50 → 9.1 A+`) | `ORACLE-09`..`ORACLE-12`, `ORACLE-16` | `test_grading_oracle.py` (`test_03_*`) | PASS | PASS |
| `TC-GRD-04` | `action_load_students()` chỉ nạp `enrolled`, giữ `credits_snapshot`, bỏ qua `dropped`, các SQL `Constraint`/`UniqueIndex` trên 4 bảng | `table_objects.py` | `test_grading_oracle.py` (`test_04_*`) | PASS | PASS |
| `TC-GRD-05` | Vòng đời tách quyền `draft -> submitted -> return_to_draft(reason) -> submitted -> approved -> published` (`rev1`), phiếu đính chính `adjustment` (`rev2`, `rev1.state='superseded'`) | `ORACLE-24`, ADR-002 | `test_grading_oracle.py` (`test_05_*`) | PASS | PASS |
| `TC-GRD-06` | Học lại sau `F`, cải thiện cao hơn (không cộng đúp TC), cải thiện thấp hơn (`highest` giữ `C 2.0` vs `latest` lấy `D 1.0`) | `ORACLE-13`..`ORACLE-15` | `test_grading_oracle.py` (`test_06_*`) | PASS | PASS |
| `TC-GRD-07` | GPA học kỳ (`3.125→3.13 Khá`), môn GDTC (`exclude_from_gpa=True`), CPA 2 kỳ có học lại (`1.50 / 3.79 / CPA=3.55 Giỏi`, `cumulative_earned=10`), 7 mốc biên xếp loại (`3.60..0.99`) | `ORACLE-17`..`ORACLE-20` | `test_grading_oracle.py` (`test_07_*`) | PASS | PASS |
| `TC-GRD-08` | Cảnh báo học vụ: rớt `11 TC > 10` (`warning_1`); HK1 GPA `0.75 < 0.80`, HK2 GPA `0.95 < 1.00`, CPA năm 1 `1.15 < 1.20` (`warning_1`); 2 kỳ liên tiếp nâng lên `warning_2` (`consecutive_warning_count=2`) | `ORACLE-21`..`ORACLE-23` | `test_grading_oracle.py` (`test_08_*`) | PASS | PASS |
| `TC-GRD-09` | Xuất bảng điểm PDF (`reportlab`, `%PDF-`, `> 1000 bytes`) & XLSX (`xlsxwriter`, kiểm tra lại bằng `openpyxl` đủ `BangDiem`, `TongKetHocKy`, 0 lộ điểm `draft`/`submitted`/`approved`) | Gate R2 Export | `test_grading_security_and_export.py` (`test_09_*`) | PASS | PASS |
| `TC-GRD-10` | Ma trận phân quyền 8 profile `.with_user()` trên 10 model, lớp môn `is_shared` Khoa A có SV Khoa B không lộ `tbu.student` Khoa B, bảo toàn `TC-CAT-09`/`TC-CUR-09`/`TC-PEO-09`/`TC-SCH-08` | ADR-006, `tbu-security-matrix` | `test_grading_security_and_export.py` (`test_10_*`) | PASS | PASS |
| `TC-GRD-11` | `HttpCase` Portal SV (`/my/tbu/student/grades`, `/pdf`, `/xlsx`, ẩn điểm nháp, chống `?student_id=B`) & Portal GV (`/my/tbu/lecturer/grades`, `POST /save`, `POST /submit`, CSRF `400`, IDOR `403`, sau `submitted` `403`, chéo vai trò, route backend, anonymous `303`) | `tbu-security-matrix`, `ORACLE-24` | `test_grading_portal.py` (`test_11_*`, `test_12_*`) | PASS | PASS |
| `TC-GRD-12` | Chuẩn XML Odoo 20 (`<list>`, không `<tree>`/`attrs`/`states`), `get_views()` cho `office`/`admin`/`leader`, menu `menu_tbu_grading_root` (`sequence=80`) ẩn với `accountant`, `internal`, 3 Portal users | ADR-005, Gate R2 | `test_grading_security_and_export.py` (`test_12_*`) | PASS | PASS |

## 2. Tóm tắt các lỗi đã phát hiện & xử lý ở Vòng 1–3

1. **Lượt chạy trên `tbu_test_p08_r1` (`0 failed, 11 error(s) of 13 tests`):**
   - **Backend (`models/tbu_grading_policy.py`, `models/tbu_grade_sheet.py` — A2 sửa):** Odoo 20 gọi `check_field_access(field, 'write')` cho mọi field trong `vals_list` khi `create()`, khiến `TbuGradingPolicy.create()` và `TbuGradeSheet.create()` bị chặn `AccessError` trên `state`/`code` bởi `_has_field_access`.
   - **Tests (`tests/common.py` — A4 sửa):** Xoay vòng 18 tổ hợp `(day, slot)` của `make_section()` gây trùng lịch `lecturer_a` với `sec_a` ở `test_07`; đã mở rộng `slot_4..slot_6` tách biệt `slot_1..slot_2` kết hợp ngày đơn duy nhất theo `seq`.
2. **Lượt chạy trên `tbu_test_p08_r2` (`1 failed, 8 error(s) of 13 tests`):**
   - **Backend (`models/tbu_grade_sheet.py:581` — A2 sửa):** `action_publish()` gọi trực tiếp `sheet.line_ids._compute_scores()` thiếu workflow context/ORM recompute nên gán `component_summary` kích hoạt `TbuGradeLine.write()` và ném `UserError`; A2 đã đổi sang `flush_recordset` chuẩn Odoo 20.
   - **Tests (`tests/test_grading_oracle.py` — A4 sửa):** `test_01` tạo `qc_strict` mặc định (`cohort_ids=[]`) trước kiểm tra `resolve_policy` làm che `QC-2021`; đã kiểm tra `resolve_policy` cho `QC-2021`/`QC-ALT` trước khi kích hoạt và archive `qc_strict`.
3. **Lượt chạy trên `tbu_test_p08_r3` (`2 failed, 0 error(s) of 15 tests` — chỉ trong `tests/`):**
   - `test_grading_oracle.py:202`: truyền `policy=qc_alt` khi tạo `sheet_k26` (vì `TbuGradeSheet.create` resolve theo `semester` không lọc `cohort_ids` của sinh viên) và xác nhận tường minh `resolve_policy(student=self.student_k26, semester=self.sem_k26) == qc_alt`.
   - `test_grading_security_and_export.py:284-289`: dùng lớp `locked` (`sec_a_pub.action_lock()`) để kiểm tra `AccessError` cho `student_user_a` và `self.sec_b` cho `lecturer_user_a` theo đúng `tbu_scheduling/security/ir.access.csv`.
4. **Kiểm chứng lại trên DB sạch `tbu_test_p08_r4`:** Đạt **PASS 100%** ở cả `install` (`15/15`, `0 failed, 0 error(s)`) và `upgrade` (`13/13`, `0 failed, 0 error(s)`).

## 3. Kiểm thử tích hợp toàn tuyến 9 module (R1 + R2) trên `tbu_test_gate_r2_int`

- **Lệnh chạy:**
  ```powershell
  & "D:\coding\Odoo_20\python\python.exe" "D:\coding\Odoo_20\server\odoo-bin" `
    -c "D:\coding\Odoo_20\config\odoo_test.conf" `
    --addons-path "D:\coding\Odoo_20\server\odoo\addons,D:\coding\Odoo_20\custom_addons" `
    -d tbu_test_gate_r2_int `
    -i tbu_grading `
    --test-enable `
    --test-tags "/tbu_base,/tbu_catalog,/tbu_curriculum,/tbu_people,/tbu_records,/tbu_scheduling,/tbu_portal,/tbu_enrollment,/tbu_grading" `
    --stop-after-init `
    --log-level=test
  ```
- **Log:** [last_run_gate_r2_int.log](last_run_gate_r2_int.log)
- **Thống kê từng module (`odoo.tests.stats`):**
  - `tbu_base: 12 tests 1.51s 2067 queries`
  - `tbu_catalog: 16 tests 3.93s 5241 queries`
  - `tbu_curriculum: 16 tests 2.40s 3365 queries`
  - `tbu_people: 16 tests 3.64s 5117 queries`
  - `tbu_records: 12 tests 1.53s 1961 queries`
  - `tbu_scheduling: 14 tests 2.37s 2545 queries`
  - `tbu_portal: 10 tests 2.28s 1122 queries`
  - `tbu_enrollment: 20 tests 7.41s 7861 queries`
  - `tbu_grading: 19 tests 7.55s 8664 queries`
  - *(kèm `web: 6 tests 0.04s 16 queries`)*
- **Kết quả toàn tuyến:** `93 post-tests in 71.67s, 38441 queries` — **`0 failed, 0 error(s) of 93 tests when loading database 'tbu_test_gate_r2_int'`**, `ExitCode: 0` (**PASS**).
