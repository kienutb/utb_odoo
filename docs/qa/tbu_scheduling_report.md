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
