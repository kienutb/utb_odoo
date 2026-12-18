# Báo cáo Kiểm thử Nghiệm thu Module `tbu_base` (P01 — Nhịp 4)

- **Ngày thực hiện:** 2026-12-18
- **Người thực hiện:** A4 (QA & Security/Concurrency Engineer)
- **Môi trường:** Windows, Odoo `20.0-20261217`, PostgreSQL `localhost:5432`
- **Script thực thi:** [`scripts/run_test.ps1`](file:///D:/coding/Odoo_20/scripts/run_test.ps1)
- **File test:**
  - [`custom_addons/tbu_base/tests/test_tbu_base_security.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_base/tests/test_tbu_base_security.py)
  - [`custom_addons/tbu_base/tests/test_tbu_system_parameter.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_base/tests/test_tbu_system_parameter.py)
- **Log lần chạy cuối:** [`docs/qa/last_run_tbu_base.log`](file:///D:/coding/Odoo_20/docs/qa/last_run_tbu_base.log)
- **Trạng thái Gate P01 (`tbu_base`):** **`PASS`** (`test count > 0`, `0 failed, 0 error(s)`, `ExitCode == 0` ở cả `-Mode install` và `-Mode upgrade`)

---

## 1. Tổng hợp kết quả thực thi cuối cùng (Sau Vòng 1 sửa lỗi test)

| Hạng mục | `-Mode install` (DB sạch `tbu_test_p01_install`) | `-Mode upgrade` (`tbu_test_p01_install`) | `-Mode upgrade` (`tbu_test_db`) |
|---|---|---|---|
| **Lệnh chạy** | `powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_base -Mode install -DbName tbu_test_p01_install` | `powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_base -Mode upgrade -DbName tbu_test_p01_install` | `powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_base -Mode upgrade -DbName tbu_test_db` |
| **DB kiểm thử** | `tbu_test_p01_install` (khởi tạo mới) | `tbu_test_p01_install` (đã cài `tbu_base`) | `tbu_test_db` (đã cài `tbu_base` từ lần chạy đầu) |
| **Thời lượng** | 47s (`06:16:30` – `06:17:15`) | 3s (`06:17:20` – `06:17:23`) | 3s (`06:16:20` – `06:16:23`) |
| **Thống kê `odoo.tests.result`** | `0 failed, 0 error(s) of 10 tests when loading database 'tbu_test_p01_install'` | `0 failed, 0 error(s) of 8 tests when loading database 'tbu_test_p01_install'` | `0 failed, 0 error(s) of 8 tests when loading database 'tbu_test_db'` |
| **Thống kê `odoo.tests.stats`** | `tbu_base: 12 tests 0.67s 1393 queries`, `web: 6 tests 0.02s 12 queries`, `10 post-tests in 32.33s, 1811 queries` | `tbu_base: 12 tests 0.67s 1375 queries`, `8 post-tests in 0.67s, 1375 queries` | `tbu_base: 12 tests 0.69s 1375 queries`, `8 post-tests in 0.69s, 1375 queries` |
| **ExitCode** | `0` | `0` | `0` |

> **Ghi chú vận hành Windows (`ir_attachment` filestore GC):** Trong log có các thông báo mức `INFO` của `odoo.addons.base.models.ir_attachment` (`_file_gc could not unlink ... PermissionError: [WinError 5] Access is denied` đối với file `.__gc` trong `.local_data_dir\filestore\`). Đây là hành vi bắt ngoại lệ nội bộ của garbage collector tệp đính kèm Odoo trên Windows (không phải lỗi test, `0 failed, 0 error(s)`).

> **Ghi chú về `-Mode install` trên DB đã cài sẵn:** Lần chạy `-Mode install` thứ 2 trên cùng `tbu_test_db` (khi `tbu_base` đã được cài ở lần đầu) ghi nhận `0 tests` vì Odoo bỏ qua cài lại module đã ở trạng thái `installed`. Vì vậy đã chạy kiểm chứng cài mới trên DB sạch `tbu_test_p01_install` để đảm bảo `-Mode install` đạt `test count > 0` (`10 tests` / `12 tests` trong `tbu_base`) và `0 failed, 0 error(s)`.

---

## 2. Kết quả chi tiết theo Test Case (`TC-BASE-01` .. `TC-BASE-06`)

| Mã Test Case | Phương thức kiểm thử | Kết quả | Nội dung đã xác minh |
|---|---|---|---|
| `TC-BASE-01` | `TestTbuBaseSecurity.test_01_security_structure_and_disjoint_groups` | **PASS** | Đủ `module_category_tbu_uis`, 6 `res.groups.privilege`, 6 `res.groups` gắn đúng `privilege_id` và `implied_ids`; `base.user_root` & `base.user_admin` nằm trong `group_tbu_sys_admin`; phân tách `share` Internal (`False`) vs Portal (`True`); gán đồng thời `group_tbu_academic_office` với `group_tbu_student` / `group_tbu_lecturer` raise `ValidationError` (`disjoint_ids`). |
| `TC-BASE-02` | `TestTbuBaseSecurity.test_02_default_deny_blocked_groups`, `test_03_internal_read_only_groups`, `test_04_sys_admin_full_crud` | **PASS** | Kiểm thử `.with_user()` cho đủ 8 user (`sys_admin`, `academic_office`, `faculty_leader`, `accountant`, `lecturer`, `student`, `base.group_user`, `base.group_portal`): 4 nhóm bị chặn (`base.group_user`, `base.group_portal`, `lecturer`, `student`) bị `AccessError` ở mọi thao tác C/R/U/D và API tra cứu; 3 nhóm Internal đọc-only chỉ đọc được bản ghi `active` (ẩn `draft`/`archived`) và bị `AccessError` khi C/U/D hoặc gọi `action_activate`/`action_archive`/`action_create_new_version`; `sys_admin` thực hiện đầy đủ CRUD hợp lệ. |
| `TC-BASE-03` | `TestTbuSystemParameter.test_01_db_and_orm_constraints` | **PASS** | Ràng buộc DB (`IntegrityError`): trùng `(code, version)`, `version < 1`, `effective_to < effective_from`, partial unique index `_active_open_end_uniq` trong `pg_indexes` và qua SQL insert; ràng buộc ORM (`ValidationError`): định dạng `code`, `value_raw` không hợp lệ & hợp lệ cho đủ 6 kiểu `char`/`int`/`float`/`bool`/`date`/`json`. |
| `TC-BASE-04` | `TestTbuSystemParameter.test_02_overlap_prevention_and_date_lookup` | **PASS** | Chặn chồng lấn ngày hiệu lực khi `action_activate()` (gồm open-end `effective_to=False` kích hoạt partial unique index `tbu_system_parameter_active_open_end_uniq` -> `IntegrityError` khi `flush_model()`, và khoảng đóng giao nhau -> `ValidationError`) cũng như khi sửa `effective_to` trên bản `active`; bản `archived` không chặn kích hoạt bản mới; `get_param_record`/`get_param_value` tra cứu đúng theo `target_date`, ép kiểu và trả `default` khi ngoài vùng hiệu lực; `display_value` cắt 120 ký tự với `...`; `is_current` chính xác. |
| `TC-BASE-05` | `TestTbuSystemParameter.test_03_state_machine_immutability_and_versioning` | **PASS** | Vòng đời `draft -> active -> archived`; audit fields `activated_by_id`/`activated_at`/`archived_by_id`/`archived_at`; cấm chuyển trạng thái trực tiếp qua `write()`; bất biến `write`/`unlink` khi `active` và `archived`; `action_create_new_version()` và `copy()`/`copy_data()` sinh bản `draft` với `version = max + 1`. |
| `TC-BASE-06` | `TestTbuSystemParameter.test_04_views_menus_and_seed_data` | **PASS** | Kiểm tra `tbu_system_parameter_view_list`, `tbu_system_parameter_view_form`, `tbu_system_parameter_view_search`, `action_tbu_system_parameter` không chứa `<tree>`, `attrs=`, `states=`; `get_views()` và `Form` render/lưu sạch ở cả `draft` và `active`; tồn tại `menu_tbu_root`, `menu_tbu_config`, `menu_tbu_system_parameter` và dữ liệu seed `tbu.system.timezone` (`Asia/Ho_Chi_Minh`), `tbu.portal.maintenance_mode` (`False`). |

---

## 3. Lịch sử Bug Report & Vòng sửa lỗi (1/3 vòng)

### Lần chạy đầu (`install` trên `tbu_test_db` — `06:14:48`)
- **Kết quả:** `FAIL` (`1 failed, 2 error(s) of 10 tests`, `ExitCode: 1`).
- **3 lỗi đều nằm ở kịch bản test của A4 (không cần sửa code nghiệp vụ `models/`/`views/`/`security/`):**
  1. `test_01_security_structure_and_disjoint_groups` (`FAIL`): `AssertionError: res.users(1,) not found in res.users(2, 5)` do `base.user_root` (`id=1`) có `active=False`, cần đọc `self.group_sys_admin.with_context(active_test=False).user_ids`.
  2. `test_02_overlap_prevention_and_date_lookup` (`ERROR`): `open_v2.action_activate()` gây `flush_model()` trước `self.search()` trong `_check_active_date_overlap`, khiến PostgreSQL partial unique index `tbu_system_parameter_active_open_end_uniq` ném `IntegrityError` (`UniqueViolation`) — phù hợp đặc tả `TC-BASE-04` (`ValidationError/IntegrityError`), test đã được bổ sung bắt `(ValidationError, IntegrityError)` kèm `mute_logger('odoo.sql_db')`.
  3. `test_03_state_machine_immutability_and_versioning` (`ERROR`): `rec_v3.copy({'effective_from': '2026-07-01'})` kế thừa `effective_to='2026-06-30'` từ `rec_v1`, vi phạm `CHECK (effective_to IS NULL OR effective_to >= effective_from)`; đã truyền `'effective_to': False` trong test `copy()`.
- **Vòng 1 sau khi sửa test:** Cả `-Mode install` (`tbu_test_p01_install`) và `-Mode upgrade` (`tbu_test_db`, `tbu_test_p01_install`) đều đạt **`0 failed, 0 error(s)`** và **`ExitCode == 0`**.
