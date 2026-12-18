# Báo cáo QA P06 — Lập lịch học phần (`tbu_scheduling`)

Odoo `20.0-20261217`, PostgreSQL cục bộ, cơ sở dữ liệu sạch `tbu_test_p06_r3` (sau khi `tbu_test_p06_r1` đã được cài sẵn ở lượt trước và bị ngắt tiến trình treo). Runner chuẩn ghi [nhật ký lượt cuối](last_run_tbu_scheduling.log).

## Chạy độc lập (Vòng 1/3 — sau sửa `tests/`)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_test.ps1 -Module tbu_scheduling -Mode install -DbName tbu_test_p06_r3
powershell -ExecutionPolicy Bypass -File scripts/run_test.ps1 -Module tbu_scheduling -Mode upgrade -DbName tbu_test_p06_r3
```

| Chế độ | DB | Số test `tbu_scheduling` | Thống kê Odoo | `test_09_independent_transactions` | ExitCode | Kết quả |
|---|---|---:|---|---|---:|---|
| `install` (`-i`) | `tbu_test_p06_r3` | 14 (2.23s, 2518 queries) | `0 failed, 0 error(s) of 12 tests` | PASS | `0` | **PASS** |
| `upgrade` (`-u`) | `tbu_test_p06_r3` | 14 (2.02s, 2512 queries) | `0 failed, 0 error(s) of 10 tests` | PASS | `0` | **PASS** |

Cả hai lượt có `PermissionError: [WinError 5] Access is denied` từ tác vụ `_gc_file_store_unsafe` của `ir.attachment` trên Windows; thông báo này nằm ngoài phạm vi assertion của module và tổng kết Odoo đạt `0 failed, 0 error(s)`.

## Các lỗi đã phát hiện & xử lý ở Vòng 1/3 (chỉ trong `tests/`)

1. **`custom_addons/tbu_scheduling/tests/test_scheduling.py` (`test_07_safe_labels_and_fk_access`):**
   - `tbu.class.schedule.room_id` có `required=True`, nên `Domain([('room_id', '!=', False)]).optimize_full(self)` trong Odoo 20 rút gọn thành `Domain.TRUE` trước khi qua `_to_sql` (`check_field_access`).
   - Đã đổi kiểm chứng thành `schedule.with_user(user).search([('room_id', '=', self.room.id)])` và `schedule.with_user(user).read(['room_id'])` trong `assertRaises(AccessError)`.
2. **`custom_addons/tbu_scheduling/tests/test_scheduling_concurrency.py` (`test_09_independent_transactions`):**
   - Bổ sung helper `make_env(cr, uid)` gọi `Transaction(self.registry)` + `transaction._check_signaling(cr)` trước `api.Environment(cr, uid, {})` để khởi tạo đầy đủ `ormcaches__` mà không tranh chấp lock `Registry._lock`.
   - Trước khi gọi `cr.commit()` trong worker thread (`ThreadPoolExecutor`), thực hiện `cr.flush()` và tách `cr.transaction = None` (kèm `transaction.clear()` và `transaction._free_resources()` trong `finally`) để tránh `Transaction.reset() -> Registry(dbname)` deadlock với `Registry._lock` đang được luồng chính (`preload_registries`) giữ trong suốt bộ `post_install`.

## Bằng chứng `TC-SCH-09` (từ `last_run_tbu_scheduling.log`)

- `TC-SCH-09 room outcomes=['committed', 'serialization'] persistent=1`
- `TC-SCH-09 lecturer outcomes=['serialization', 'committed'] persistent=1`
- `TC-SCH-09 crossed outcomes=['committed', 'committed'] persistent=4`

## Kiểm thử tích hợp R1 (7 modules)

- DB sạch: `tbu_test_r1_p05_p06_p07a_int`, cài đồng thời `tbu_records,tbu_scheduling,tbu_portal`, `--test-tags "/tbu_base,/tbu_catalog,/tbu_curriculum,/tbu_people,/tbu_records,/tbu_scheduling,/tbu_portal"`.
- Log: [last_run_r1_p05_p06_p07a_int.log](last_run_r1_p05_p06_p07a_int.log)
- Thống kê `tbu_scheduling`: `tbu_scheduling: 14 tests 2.75s 2501 queries`
- Bằng chứng `TC-SCH-09` (tính đồng thời đa kết nối PostgreSQL) trong lượt tích hợp:
  - `TC-SCH-09 room outcomes=['committed', 'serialization'] persistent=1`
  - `TC-SCH-09 lecturer outcomes=['serialization', 'committed'] persistent=1`
  - `TC-SCH-09 crossed outcomes=['committed', 'committed'] persistent=4`
- Kết quả toàn tuyến: `0 failed, 0 error(s) of 68 tests when loading database 'tbu_test_r1_p05_p06_p07a_int'`, `ExitCode: 0` (**PASS**).


---

## Mở rộng: Wizard Xếp TKB Tự động & Lưới Thời khóa biểu OWL 3 (`TC-SCH-11` & `TC-SCH-12`)

### 1. Lỗi phát hiện & xử lý ở Vòng 1/3

- **Lượt chạy đầu (`tbu_test_p06_auto_r1`, `-Mode install`):** `ExitCode: 1` — `0 failed, 5 error(s) of 19 tests`. Toàn bộ `TC-SCH-01`..`TC-SCH-11` PASS; riêng `test_12a` (cùng 3 subtest `view_mode`) và `test_12b` gặp lỗi:
  - `AttributeError: 'tbu.lecturer' object has no attribute 'code'` tại `custom_addons/tbu_scheduling/models/class_schedule.py:457` (và dòng `459`).
- **Khắc phục (A2):** Đổi `lec.code` → `lec.lecturer_code` tại `custom_addons/tbu_scheduling/models/class_schedule.py` dòng `457` & `459`.
- **Tổng số vòng sửa:** `1/3`.

### 2. Kết quả chạy kiểm thử tuần tự (r2 — sau khi sửa)

| Lượt | Chế độ / Phạm vi | DB | Thời gian | Thống kê Odoo | Chi tiết theo module | ExitCode | Kết quả |
|---|---|---|---|---|---|---:|---|
| 1 | `install` (`-i tbu_scheduling`) | `tbu_test_p06_auto_r2` | `1m28s` (`post-tests: 52.28s`) | `0 failed, 0 error(s) of 19 tests` | `tbu_scheduling: 23 tests (4.21s, 4823 queries)`; `web: 6 tests (0.03s, 14 queries)` | `0` | **PASS** |
| 2 | `upgrade` (`-u tbu_scheduling`) | `tbu_test_p06_auto_r2` | `post-tests: 4.06s` | `0 failed, 0 error(s) of 17 tests` | `tbu_scheduling: 23 tests (4.05s, 4814 queries)` | `0` | **PASS** |
| 3 | Hồi quy liên module (`-u tbu_scheduling --test-tags '/tbu_scheduling,/tbu_enrollment,/tbu_grading,/tbu_finance'`) | `tbu_test_gate_r3_int` | `1m9s` (`post-tests: 61.48s`) | `0 failed, 0 error(s) of 55 tests` | `tbu_scheduling: 23 tests (5.43s, 4893 queries)`; `tbu_enrollment: 20 tests (8.41s, 7895 queries)`; `tbu_grading: 19 tests (9.12s, 8671 queries)`; `tbu_finance: 23 tests (12.93s, 9950 queries)` | `0` | **PASS** |

- Log Lượt 2: [last_run_tbu_scheduling.log](last_run_tbu_scheduling.log)
- Log Lượt 3: [last_run_p06_auto_reg.log](last_run_p06_auto_reg.log)
- Đã kiểm tra log hồi quy: `0` dòng `ERROR:` / `FAIL:` / `CRITICAL` từ `odoo.addons.*` (bỏ qua cảnh báo `PermissionError: [WinError 5]` từ `_gc_file_store_unsafe` trên Windows).

### 3. Bảng tóm tắt ca kiểm thử `TC-SCH-11` & `TC-SCH-12`

File kiểm thử: `custom_addons/tbu_scheduling/tests/test_auto_schedule_and_grid.py` (`TestAutoScheduleAndGrid`)

| Mã TC | Phương thức test | Nội dung kiểm chứng | Kết quả |
|---|---|---|---|
| `TC-SCH-11(a)` | `test_11a_wizard_validation_and_slot_blocks` | Ràng buộc `sessions_per_week` / `slots_per_session` trong `1..6` (`ValidationError`); `_build_slot_blocks()` không ghép xuyên buổi (`morning`→`afternoon`) hay xuyên khoảng trống `period_number`; `slots_per_session=6` sinh dòng `unscheduled` kèm lý do tiếng Việt. | **PASS** |
| `TC-SCH-11(b)` | `test_11b_wizard_preview_mcf_best_fit_balancing_and_no_db_write` | `action_preview()` không tạo `tbu.class.schedule` thật (`state == 'preview'`, có `summary_note`); 0 trùng phòng/giảng viên; chọn phòng Best-Fit (`20→25`, `40→45`, `70→80`, `15→25`); cân bằng 3 ngày khác nhau cho cùng 1 GV; ưu tiên MCF; `action_back_to_config()` reset về `config`. | **PASS** |
| `TC-SCH-11(c)` | `test_11c_wizard_unscheduled_reasons_and_capacity_param` | Bật/tắt `tbu.system.parameter` `tbu.scheduling.enforce_room_capacity`; sinh dòng `unscheduled` kèm lý do tiếng Việt khi thiếu sức chứa phòng, cạn kiệt lịch GV, hoặc cạn kiệt phòng. | **PASS** |
| `TC-SCH-11(d)` | `test_11d_wizard_apply_and_replace_draft_preserves_open_locked` | `action_apply()` tạo bản ghi `tbu.class.schedule` qua ORM chuẩn (`create_uid == office`), `state == 'done'`, trả về `display_notification` nối `next` action `tbu_scheduling.timetable_grid`; `replace_draft_schedules=True` không xóa gì khi `preview`, khi `apply` chỉ thay thế lịch lớp `draft` và bảo toàn 100% lịch lớp `open` & `locked`. | **PASS** |
| `TC-SCH-11(e)` | `test_11e_wizard_security_and_owner_only_access` | Xác minh 4 dòng owner-only trong `security/ir.access.csv` và DB `ir.access`; cô lập owner-only giữa 2 user `group_tbu_academic_office` trên cả wizard & line; chặn `AccessError` toàn bộ 7 vai trò không phải `office` (`admin`, `leader`, `accountant`, `teacher`, `student`, `internal`, `portal`). | **PASS** |
| `TC-SCH-12(a)` | `test_12a_grid_data_structure_modes_and_filters` | Trả đủ 14 khóa bắt buộc cho cả 3 chế độ `week`, `room`, `lecturer` (giá trị lạ fallback về `week`), loại lớp `cancelled` và học kỳ khác; lọc đúng theo `week_date`, `room_id`, `lecturer_id`, `faculty_id`. | **PASS** |
| `TC-SCH-12(b)` | `test_12b_grid_data_8_profiles_and_safe_labels` | Phân quyền đủ 8 profile (`office`: `can_auto_schedule=True`; `admin`: toàn trường & `can_auto_schedule=False`; `leader`: chỉ Khoa mình, `can_auto_schedule=False`, không `AccessError` dù có GV Khoa khác & phòng/tiết đã archive, lọc bằng Safe Labels hoạt động, không thấy học kỳ `draft`; `accountant`, `internal`, `portal`, `teacher`, `student`: đều `AccessError`). | **PASS** |

### 4. Kết luận bản mở rộng `tbu_scheduling`

**PASS** — Bản mở rộng Wizard Xếp TKB Tự động & Lưới Thời khóa biểu OWL 3 (`TC-SCH-11` & `TC-SCH-12`) đạt toàn bộ tiêu chí kiểm thử cài mới (`install`), nâng cấp (`upgrade`) và hồi quy liên module (`tbu_scheduling`, `tbu_enrollment`, `tbu_grading`, `tbu_finance`) với `test count > 0` và `0 failed, 0 error(s)`.
