# Báo cáo QA P07b — Đăng ký Tín chỉ, Rút/Đổi lớp & TKB Portal (`tbu_enrollment` — Gate R1)

Odoo `20.0-20261217`, PostgreSQL `16.14` cục bộ trên Windows. Runner chuẩn ghi [nhật ký lượt cuối](last_run_tbu_enrollment.log), nhật ký tích hợp 8 module Release 1 ghi tại [last_run_gate_r1_int.log](last_run_gate_r1_int.log), và nhật ký load test ghi tại [last_run_load_enrollment.log](last_run_load_enrollment.log).

## 1. Chạy độc lập trên DB sạch `tbu_test_p07b_r4`

```powershell
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_enrollment -Mode install -DbName tbu_test_p07b_r4
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_enrollment -Mode upgrade -DbName tbu_test_p07b_r4
```

| Chế độ | DB | Thống kê `tbu_enrollment` (`odoo.tests.stats`) | Tổng test Odoo (`odoo.tests.result`) | Kết quả Odoo | ExitCode | Trạng thái |
|---|---|---|---|---|---:|---|
| `install` (`-i`) | `tbu_test_p07b_r4` | `tbu_enrollment: 20 tests 7.12s 7834 queries` *(kèm `web: 6 tests 0.03s 16 queries`)* | `14` | `0 failed, 0 error(s) of 14 tests` | `0` | **PASS** |
| `upgrade` (`-u`) | `tbu_test_p07b_r4` | `tbu_enrollment: 20 tests 6.52s 7844 queries` | `12` | `0 failed, 0 error(s) of 12 tests` | `0` | **PASS** |

*(Ghi chú môi trường Windows: Log có cảnh báo `PermissionError: [WinError 5]` từ `_gc_file_store_unsafe` của `ir.attachment` khi dọn filestore tạm, nằm ngoài phạm vi kiểm thử module và tổng kết Odoo đạt `0 failed, 0 error(s)` ở cả hai chế độ.)*

### Ma trận ca kiểm thử bắt buộc (`TC-ENR-01` .. `TC-ENR-12`)

| Mã | Nội dung kiểm thử | File test | Install (`tbu_test_p07b_r4`) | Upgrade (`tbu_test_p07b_r4`) |
|---|---|---|---|---|
| `TC-ENR-01` | CRUD, tham số hạt giống `tbu.enrollment.*`, ràng buộc DB & bảo vệ field | `test_enrollment.py` (`test_01_*`) | PASS | PASS |
| `TC-ENR-02` | State machine đợt/đăng ký, audit & bất biến `write`/`unlink` | `test_enrollment.py` (`test_02_*`) | PASS | PASS |
| `TC-ENR-03` | Điều kiện đợt/thời gian/khóa, trạng thái SV/lớp/sĩ số, bất biến `credits_snapshot`, đăng ký lại sau `dropped` | `test_enrollment.py` (`test_03_*`) | PASS | PASS |
| `TC-ENR-04` | Hạn mức `min_credits`/`max_credits`, trùng lịch (kể cả lớp `locked` & chạm biên giờ) & `allow_cross_curriculum` | `test_enrollment.py` (`test_04_*`) | PASS | PASS |
| `TC-ENR-05` | Tiên quyết, học trước, song hành (chặn rút môn song hành phụ thuộc), tương đương & phân loại `normal`/`retake`/`improvement` | `test_enrollment.py` (`test_05_*`) | PASS | PASS |
| `TC-ENR-06` | `swap_section` (cùng môn & khác môn), `idempotency_key` & `allow_override` | `test_enrollment.py` (`test_06_*`) | PASS | PASS |
| `TC-ENR-07` | Safe Labels, `get_student_schedule_entries` (gồm lớp `locked`/`closed`) & bảo toàn ACL nền (`TC-CAT-09`/`TC-CUR-09`/`TC-PEO-09`/`TC-SCH-08`) | `test_enrollment_security.py` (`test_07_*`) | PASS | PASS |
| `TC-ENR-08` | Ma trận `.with_user()` đủ 8 profile (`academic_office`, `sys_admin`, `faculty_leader` theo Khoa SV, `accountant`, `lecturer`, `student`, `base.group_user`, `base.group_portal`) & chống IDOR API | `test_enrollment_security.py` (`test_08_*`) | PASS | PASS |
| `TC-ENR-09` | `HttpCase` Portal SV E2E (`GET /enrollment`, `/schedule`, `POST /register`, `/swap`, `/drop`), CSRF (`400`), giả mạo `student_id`, IDOR (`403`) & XPath hooks | `test_enrollment_portal.py` (`test_09_*`) | PASS | PASS |
| `TC-ENR-10` | `HttpCase` Portal GV (`/my/tbu/lecturer/schedule`, `/sections/<id>/students`, 0 lộ PII), chống IDOR (`403`), cách ly chéo vai trò & Anonymous (`303`) | `test_enrollment_portal.py` (`test_10_*`) | PASS | PASS |
| `TC-ENR-11` | Kiểm thử đồng thời đa kết nối PostgreSQL độc lập (Kịch bản A, B1, B2, C1, C2) | `test_enrollment_concurrency.py` (`test_11_*`) | PASS | PASS |
| `TC-ENR-12` | Chuẩn XML view Odoo 20 (`<list>`, không `<tree>`/`attrs`/`states`), `get_views()` cho nội bộ & Kế toán, menu `sequence=70` | `test_enrollment.py` (`test_12_*`) | PASS | PASS |

## 2. Tóm tắt các lỗi đã phát hiện & xử lý ở Vòng 1–3

1. **Vòng 1 (`tbu_test_p07b_r1`, `0 failed, 30 error(s)`):**
   - **Backend (`custom_addons/tbu_enrollment/models/tbu_enrollment.py:667` — A2 sửa):** `_execute_register()` gọi `env_sudo = self.env.sudo()` gây `AttributeError: 'Environment' object has no attribute 'sudo'` -> A2 đã sửa thành `self.env(su=True)`.
   - **Tests (`test_enrollment.py` — A4 sửa):** Sửa xung đột tham số `code` trong `make_period`, cập nhật subtest ràng buộc `CHECK` của `tbu_enrollment_period` sang `IntegrityError` (PostgreSQL `CheckViolation` chạy khi `INSERT` trước `@api.constrains`), tách `UserError` cho `write({'opened_by_id': ...})`, và tách kiểm tra truy cập menu cho nhóm không có quyền đọc `ir.ui.menu`.
2. **Vòng 2 (`tbu_test_p07b_r2`, `0 failed, 14 error(s)` — chỉ trong `tests/`):**
   - `test_enrollment.py:113`: `tbu.enrollment.write()` chặn bằng `UserError` trước `check_field_access()`, đã tách kiểm chứng cả `UserError` trên `write()` và `AccessError` trên `check_field_access(..., 'write')`.
   - `test_enrollment.py:658`: Odoo 20 dùng `menu_root.group_ids` thay cho `groups_id`.
   - `test_enrollment_portal.py:57`: Đổi `start_datetime`/`end_datetime` trong `setUpClass` sang `now - 1 day` .. `now + 7 days` thay vì năm cố định `2060`.
3. **Vòng 3 (`tbu_test_p07b_r3`, `1 failed, 0 error(s)` — chỉ trong `tests/`):**
   - `test_enrollment.py:664`: `self.internal` (`base.group_user`) có quyền đọc `ir.ui.menu` nên `_visible_menu_ids()` trả về danh sách menu (không chứa `menu_root.id`) thay vì ném `AccessError` như 3 tài khoản Portal; đã tách assertion cho `self.internal` (`assertNotIn`) và giữ `assertRaises(AccessError)` cho 3 tài khoản Portal.
4. **Kiểm chứng lại trên DB sạch `tbu_test_p07b_r4`:** Đạt **PASS 100%** ở cả `install` và `upgrade`.

## 3. Kiểm thử tích hợp toàn tuyến 8 module Release 1 (`tbu_test_gate_r1_int`)

- **Lệnh chạy:**
  ```powershell
  & "D:\coding\Odoo_20\python\python.exe" "D:\coding\Odoo_20\server\odoo-bin" `
    -c "D:\coding\Odoo_20\config\odoo_test.conf" `
    --addons-path "D:\coding\Odoo_20\server\odoo\addons,D:\coding\Odoo_20\custom_addons" `
    -d tbu_test_gate_r1_int `
    -i tbu_enrollment `
    --test-enable `
    --test-tags "/tbu_base,/tbu_catalog,/tbu_curriculum,/tbu_people,/tbu_records,/tbu_scheduling,/tbu_portal,/tbu_enrollment" `
    --stop-after-init `
    --log-level=test
  ```
- **Log:** [last_run_gate_r1_int.log](last_run_gate_r1_int.log)
- **Thống kê từng module (`odoo.tests.stats`):**
  - `tbu_base: 12 tests 1.63s 2067 queries`
  - `tbu_catalog: 16 tests 3.95s 5236 queries`
  - `tbu_curriculum: 16 tests 2.54s 3365 queries`
  - `tbu_people: 16 tests 3.99s 5111 queries`
  - `tbu_portal: 10 tests 2.03s 1106 queries`
  - `tbu_records: 12 tests 1.64s 1929 queries`
  - `tbu_scheduling: 14 tests 2.40s 2536 queries`
  - `tbu_enrollment: 20 tests 7.58s 7834 queries`
  - *(kèm `web: 6 tests 0.05s 16 queries`)*
- **Kết quả toàn tuyến:** `0 failed, 0 error(s) of 80 tests when loading database 'tbu_test_gate_r1_int'`, `ExitCode: 0` (**PASS**).

## 4. Bằng chứng Concurrency đa kết nối (`TC-ENR-11`) & Load Test Gate R1 (`tbu_test_load`)

### 4.1. Bằng chứng `TC-ENR-11` (đa kết nối PostgreSQL độc lập)

- **Trên `tbu_test_p07b_r4` (`install`):**
  - Scenario A (10 SV tranh 1 chỗ cuối): `outcomes=['committed', 'validation', 'validation', 'validation', 'validation', 'validation', 'validation', 'validation', 'validation', 'validation']` (`enrolled_count == 1 == max_capacity`)
  - Scenario B1 (1 SV bắn song song vượt `max_credits=3.0`): `outcomes=['validation', 'committed']` (`SUM(credits_snapshot) == 3.0`)
  - Scenario B2 (1 SV bắn song song 2 lớp trùng TKB): `outcomes=['validation', 'committed']` (`0` xung đột TKB)
  - Scenario C1 (4 request trùng `idempotency_key`): `outcomes=['committed', 'committed', 'committed', 'committed'] ids={30}` (`enrolled_count == 1`)
  - Scenario C2 (đổi chéo đồng thời `A->B` và `B->A`): `outcomes=['committed', 'committed']` (`0` deadlock)
- **Trên `tbu_test_gate_r1_int` (tích hợp 8 module):** Cả 5 kịch bản A, B1, B2, C1, C2 đều lặp lại kết quả nhất quán tuyệt đối (`0` oversell, `0` vượt tín chỉ, `0` trùng lịch, `0` deadlock).

### 4.2. Kết quả Load Test Gate R1 trên DB sạch `tbu_test_load`

- **Lệnh chạy:**
  ```powershell
  & "D:\coding\Odoo_20\tests\load\load_test_enrollment.py" --db tbu_test_load --cleanup
  ```
- **Log:** [last_run_load_enrollment.log](last_run_load_enrollment.log)
- **Cấu hình mặc định:** `students=60`, `sections=12`, `capacity=15`, `workers=24`, `rounds=3`, `run_prefix: LOAD-8002BC`, `ExitCode: 0`.

| Chỉ số | Giá trị đo được |
|---|---:|
| `total_requests` | `810` |
| `committed_success` | `137` |
| `business_rejected` | `663` |
| `serialization_retries` | `310` |
| `serialization_exhausted` | `10` |
| `deadlocks` | `0` |
| `unexpected_errors` | `0` |
| `elapsed_seconds` | `7.301 s` |
| `throughput_rps` | `110.94 req/s` |
| `latency_p50_ms` | `100.76 ms` |
| `latency_p95_ms` | `396.79 ms` |
| `latency_max_ms` | `1052.22 ms` |

- **Hậu kiểm 5 bất biến trực tiếp trên SQL & ORM:**
  - `oversell_violations`: `0`
  - `over_credit_violations`: `0`
  - `dup_enrollments`: `0`
  - `schedule_conflicts`: `0`
  - `deadlocks`: `0`
  - **`GATE_R1_LOAD_AUDIT`:** **`PASS`**
