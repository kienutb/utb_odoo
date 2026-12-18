# Báo cáo Kiểm thử & Thẩm định Bảo mật Độc lập Module `tbu_catalog` (P02 — Nhịp 4)

- **Ngày thực hiện:** 2026-12-18
- **Người thực hiện:** A4 (QA & Security/Concurrency Engineer)
- **Nguồn triển khai Nhịp 2 & 3:** Codex (`D:\coding\Odoo_20\custom_addons\tbu_catalog\`)
- **Đặc tả đối chiếu:** [`docs/specs/tbu_catalog.md`](file:///D:/coding/Odoo_20/docs/specs/tbu_catalog.md)
- **Môi trường:** Windows, Odoo `20.0-20261217`, PostgreSQL `localhost:5432`
- **Script thực thi:** [`scripts/run_test.ps1`](file:///D:/coding/Odoo_20/scripts/run_test.ps1)
- **File test:**
  - [`custom_addons/tbu_catalog/tests/common.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/tests/common.py)
  - [`custom_addons/tbu_catalog/tests/test_catalog_models.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/tests/test_catalog_models.py)
  - [`custom_addons/tbu_catalog/tests/test_catalog_import.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/tests/test_catalog_import.py)
  - [`custom_addons/tbu_catalog/tests/test_catalog_security.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/tests/test_catalog_security.py)
- **Log lần chạy cuối:** [`docs/qa/last_run_tbu_catalog.log`](file:///D:/coding/Odoo_20/docs/qa/last_run_tbu_catalog.log)
- **Kết luận Gate P02 (`tbu_catalog`):** **`PASS`** *(kèm khuyến nghị dọn dẹp rác runtime trước khi commit — xem Mục 1.g)*
  - `test count > 0`, `0 failed, 0 error(s)`, `ExitCode == 0` ở cả `-Mode install` và `-Mode upgrade` trên DB sạch `tbu_test_p02_qa`.
  - **0 lỗi bảo mật / 0 sai lệch đặc tả** (số vòng sửa lỗi: `0/3`).

---

## 1. Kết quả Rà soát Tĩnh & Đối chiếu Đặc tả (`docs/specs/tbu_catalog.md`)

| Hạng mục | Nội dung kiểm tra | Kết quả | Chi tiết bằng chứng |
|---|---|---|---|
| **1.a** | Kiểm tra `.sudo()` trái phép trong `models/` | **PASS** | Quét regex `sudo\s*\(` và đọc toàn bộ 13 file trong `custom_addons/tbu_catalog/models/`: **0 lần gọi `.sudo()`**. Các kiểm tra quyền nội bộ (`academic_period.py`, `tbu_catalog_import_wizard.py`, `tbu_faculty.py`) chỉ dùng `if not self.env.su` để ép rào chắn bảo mật, không leo thang quyền. |
| **1.b** | Chuẩn XML Odoo 20 (`<tree>`, `attrs=`, `states=`) trong `views/` | **PASS** | Quét regex `<tree|\battrs\s*=|\bstates\s*=` trên toàn bộ 5 file `views/*.xml`: **0 kết quả khớp**. Toàn bộ view dùng `<list>`, biểu thức Python trực tiếp trong `invisible`/`readonly`, và được kiểm chứng thêm bằng `lxml` XPath trên cả `arch_db` lẫn `get_views()` trong `TC-CAT-10`. |
| **1.c** | Đối chiếu [`security/ir.access.csv`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/security/ir.access.csv) với Mục 6.3 đặc tả | **PASS** | Khớp **100% (37/37 dòng: 1 header 6 cột `id,name,model_id,group_id/id,operation,domain` + 36 dòng quyền/restriction)**:<br>- `academic_office`: `crud` trên 9 danh mục và `crud` theo `create_uid`/`wizard_id.create_uid` trên wizard + line.<br>- `sys_admin`: chỉ `r` trên 9 danh mục, không có quyền wizard.<br>- `faculty_leader`: cô lập ngang `tbu_faculty_ids` trên `tbu.faculty`/`tbu.department`/`tbu.major`/`tbu.admin.class`; đọc `active=True` trên `cohort`/`room`/`time.slot`; đọc `state in ('open', 'closed')` trên `academic.year`/`semester`.<br>- `accountant`: giới hạn đúng 5 model (`tbu.faculty`, `tbu.major`, `tbu.cohort`, `tbu.academic.year`, `tbu.semester`) ở chế độ đọc tối thiểu; đồng thời trường `tbu.major.department_id` giới hạn `groups` nên kế toán không đọc lọt `department_id`.<br>- Portal (`lecturer`, `student`, `base.group_portal`) và `base.group_user` thuần: **0 dòng cấp quyền (Default-Deny)** trên cả 11 model.<br>- Có đủ 2 dòng global restriction (cột `group_id/id` để trống) khóa `create_uid`/`wizard_id.create_uid` trên `tbu.catalog.import.wizard` và `tbu.catalog.import.line`. |
| **1.d** | Bảo vệ [`models/res_users.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/models/res_users.py) (`tbu_faculty_ids`) | **PASS** | - `tbu_faculty_ids` **KHÔNG** gắn `user_writeable=True` (`copy=False`, `context={'active_test': False}`).<br>- Ghi đè `_get_invalidation_fields()` bổ sung `'tbu_faculty_ids'`.<br>- Ghi đè `write(vals)` gọi `self.env.transaction.invalidate_access_cache()` trước và sau `super().write(vals)` khi `'tbu_faculty_ids' in vals`.<br>- Bổ sung lớp phòng thủ chiều ngược tại [`models/tbu_faculty.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/models/tbu_faculty.py): `leader_user_ids` đặt `readonly=True, copy=False` và `_has_field_access()` trả `False` cho `operation == 'write'` với non-su để `academic_office` không thể sửa quyền Khoa qua `tbu.faculty`. |
| **1.e** | Cơ chế `savepoint`, `dry_run` & atomic rollback của [`models/tbu_catalog_import_wizard.py`](file:///D:/coding/Odoo_20/custom_addons/tbu_catalog/models/tbu_catalog_import_wizard.py) | **PASS** | - Kiểm tra quyền tường minh (`self.check_access('write')`, `ACADEMIC_OFFICE`, `target.check_access('create'/'write')`), không dùng `.sudo()`.<br>- Cấu trúc savepoint 3 tầng: outer `with self.env.cr.savepoint():` -> batch `with self.env.cr.savepoint() as import_batch:` -> per-row `with self.env.cr.savepoint():` kèm `self.env.flush_all()` để bắt lỗi `IntegrityError`/`ValidationError`/`UserError` theo từng dòng.<br>- Đóng batch bằng `import_batch.close(rollback=self.dry_run or bool(counts['error']))`: đảm bảo `dry_run=True` rollback 100% không tạo rác DB và `error_count > 0` rollback atomic toàn bộ lô, đặt `created_count = 0`, `updated_count = 0`, sau đó mới ghi `line_ids` và thống kê. |
| **1.f** | Bao phủ bộ test `TC-CAT-01`..`TC-CAT-10` & độ chặt assertion | **PASS** | Cả 10 kịch bản bắt buộc trong Mục 7.2 đặc tả đều được cài đặt đầy đủ trong 3 file test (`test_01`..`test_10`), không có skip test, không nới lỏng assertion, kiểm tra đầy đủ các nhánh allow/deny và ràng buộc DB (`models.Constraint`, `models.UniqueIndex`, `models.Index`). |
| **1.g** | **Rác runtime trong thư mục addon (Cần dọn trước khi commit)** | **CẢNH BÁO DỌN DẸP** | Phát hiện các tệp/thư mục runtime do phiên chạy Codex để lại bên trong `D:\coding\Odoo_20\custom_addons\tbu_catalog\` (ngoài phạm vi ghi của A4, cần A0/Người dùng xóa trước khi `git add`/`commit`):<br>- Thư mục `custom_addons\tbu_catalog\.local_data_dir\` (chứa filestore `tbu_test_p02`, `tbu_test_p02_clean`, `tbu_test_p02_final`)<br>- `custom_addons\tbu_catalog\last_run_tbu_catalog_clean_install.log` (100,046 bytes)<br>- `custom_addons\tbu_catalog\last_run_tbu_catalog_final_install.log` (101,012 bytes)<br>- `custom_addons\tbu_catalog\last_run_tbu_catalog_install.log` (113,974 bytes)<br>- `custom_addons\tbu_catalog\last_run_tbu_catalog_upgrade.log` (37,194 bytes) |

---

## 2. Kết quả Chạy Kiểm thử Độc lập (`scripts/run_test.ps1` trên `tbu_test_p02_qa`)

| Hạng mục | Lần 1 — `-Mode install` (DB sạch mới) | Lần 2 — `-Mode upgrade` (DB đã cài) |
|---|---|---|
| **Lệnh chạy** | `powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_catalog -Mode install -DbName tbu_test_p02_qa` | `powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_catalog -Mode upgrade -DbName tbu_test_p02_qa` |
| **DB kiểm thử** | `tbu_test_p02_qa` (khởi tạo sạch mới) | `tbu_test_p02_qa` (nâng cấp trên DB vừa cài) |
| **Thời gian chạy** | `59s` (`07:29:53` – `07:30:50`) | `~6s` (`07:31:06` – `07:31:11`) |
| **Tải module `tbu_catalog`** | `Module tbu_catalog loaded in 1.07s, 1061 queries` | `Module tbu_catalog loaded in 0.60s, 823 queries` |
| **Thống kê `odoo.tests.stats`** | `tbu_catalog: 16 tests 2.06s 3866 queries`, `web: 6 tests 0.03s 12 queries`, `12 post-tests in 36.07s, 4284 queries` | `tbu_catalog: 16 tests 1.91s 3567 queries`, `10 post-tests in 1.91s, 3567 queries` |
| **Thống kê `odoo.tests.result`** | `0 failed, 0 error(s) of 12 tests when loading database 'tbu_test_p02_qa'` | `0 failed, 0 error(s) of 10 tests when loading database 'tbu_test_p02_qa'` |
| **Lỗi nghiêm trọng (`ERROR`/`CRITICAL`/`ParseError`/`AssertionError`)** | `0` | `0` |
| **ExitCode** | `0` | `0` |

> **Ghi chú vận hành Windows (`ir_attachment` filestore GC):** Tương tự báo cáo `P01`, log có các dòng mức `INFO` của `odoo.addons.base.models.ir_attachment` (`_file_gc could not unlink ... PermissionError: [WinError 5] Access is denied` cho tệp `.__gc` trong `.local_data_dir\filestore\tbu_test_p02_qa\`). Đây là ngoại lệ đã được lõi Odoo bắt nội bộ khi dọn filestore trên Windows, không ảnh hưởng kết quả test (`0 failed, 0 error(s)`, `ExitCode == 0`).

---

## 3. Bảng Đối chiếu 10 Kịch bản Kiểm thử Bắt buộc (`TC-CAT-01` .. `TC-CAT-10`)

| Mã Test Case | Phương thức kiểm thử | Kết quả (`install` & `upgrade`) | Bằng chứng kiểm chứng |
|---|---|---|---|
| `TC-CAT-01` | `TestCatalogModels.test_01_catalog_crud_codes` | **PASS** | CRUD đầy đủ trên cả 9 model danh mục; kiểm tra `display_name == '[code] name'`, `name_search(code)`; chặn trùng `code` không phân biệt hoa/thường (`UniqueIndex(LOWER(code))`) và chặn mã chứa khoảng trắng/ký tự đặc biệt/dấu tiếng Việt (`ValidationError`). |
| `TC-CAT-02` | `TestCatalogModels.test_02_organization_constraints` | **PASS** | Chặn `tbu.major` gắn `department_id` khác Khoa và chặn đổi `department.faculty_id` gây lệch Khoa của Ngành; xác nhận `tbu.admin.class.faculty_id` `store=True`, tự đồng bộ từ `major_id.faculty_id` và chặn ghi trực tiếp (`AccessError`); chặn biên số học không hợp lệ (`admission_year`, `expected_graduation_year`, `expected_size`, `standard_duration_years`). |
| `TC-CAT-03` | `TestCatalogModels.test_03_academic_dates` | **PASS** | Chặn `end_date <= start_date`, chồng lấn năm học (kể cả khi bỏ lưu trữ bản chồng lấn), học kỳ nằm ngoài phạm vi năm học cha, chồng lấn học kỳ trong cùng năm học, trùng `(academic_year_id, sequence)` và thu hẹp ngày năm học cắt qua học kỳ hiện có (kể cả học kỳ đã lưu trữ). |
| `TC-CAT-04` | `TestCatalogModels.test_04_period_lifecycle` | **PASS** | Chặn mở học kỳ khi năm học còn `draft`, chặn tạo kỳ ở trạng thái `open` hoặc gán `is_current=True` khi `draft`; chặn đóng năm học khi còn học kỳ `draft`/`open`; `action_set_current()` tự gỡ `is_current` ở kỳ cũ (kể cả kỳ đã lưu trữ) và đảm bảo duy nhất 01 kỳ hiện hành (gán trực tiếp bị chặn bởi `UniqueIndex`); `action_close()` gỡ `is_current=False`; chặn mở lại, sửa trường cấu trúc và `unlink()` trên kỳ `open`/`closed`. |
| `TC-CAT-05` | `TestCatalogModels.test_05_rooms_and_slots` | **PASS** | Chặn `tbu.room` có `capacity <= 0`; hai tiết liền kề `07:00–07:50` và `07:50–08:40` hợp lệ (`470`, `duration=50`); chặn ghi trực tiếp `start_minute`; chặn giao giờ `07:30–08:20`, trùng `period_number`, sai định dạng `HH:MM` và `end_time <= start_time`; chấp nhận `23:59–24:00`; lưu trữ cho phép tái sử dụng `period_number` và chặn kích hoạt lại nếu trùng. |
| `TC-CAT-06` | `TestCatalogModels.test_06_delete_and_archive` | **PASS** | Chặn `unlink()` (`UserError`) trên `faculty`, `department`, `major`, `cohort`, `academic.year` khi còn bản ghi phụ thuộc (kể cả bản ghi phụ thuộc đã lưu trữ `active=False`); xác nhận lưu trữ `active=False` hoạt động bình thường. |
| `TC-CAT-07` | `TestCatalogImport.test_07_dry_run_and_row_reports` | **PASS** | Import `dry_run=True` cho `tbu.faculty` (UTF-8 BOM, `;`) và `tbu.department` (tra cứu FK theo mã không phân biệt hoa/thường và escape `_`): `valid_rows > 0`, `created_count == 0`, `error_count == 0`, `line_ids` ghi đúng `row_number`, **0 bản ghi mới lưu vào DB**; nạp file chứa dòng thiếu FK (`FACXA`) và trùng mã nội bộ (`good`) báo đúng dòng `3, 4` và thông báo lỗi; thiếu cột header bắt buộc raise `ValidationError`. |
| `TC-CAT-08` | `TestCatalogImport.test_08_real_import_atomic_and_update` | **PASS** | Import thật (`dry_run=False`) có 2 dòng hợp lệ + 1 dòng lỗi (`capacity=0`) rollback atomic toàn bộ (`created_count == 0`, 0 bản ghi lưu DB); import hợp lệ 100% tạo đủ 2 bản ghi; `update_existing=True` rollback atomic khi có dòng lỗi và cập nhật đúng theo `code` không phân biệt hoa/thường (kể cả bản ghi đang lưu trữ) khi toàn bộ dòng hợp lệ mà không sinh trùng. |
| `TC-CAT-09` | `TestCatalogSecurity.test_09_access_matrix` | **PASS** | Kiểm thử `.with_user()` đủ 8 hồ sơ vai trò (`academic_office` x2, `sys_admin`, `faculty_leader`, `accountant`, `lecturer`, `student`, `base.group_user`, `base.group_portal`): xác nhận CRUD & cô lập `create_uid` wizard/line giữa 2 `academic_office`; `sys_admin` chỉ đọc; `faculty_leader` chỉ thấy đúng Khoa thuộc `tbu_faculty_ids` và danh mục công bố/active; `accountant` chỉ đọc đúng 5 model tối thiểu và bị chặn `major.read(['department_id'])`; 4 nhóm bị chặn gặp `AccessError` trên đủ 11 model. |
| `TC-CAT-10` | `TestCatalogSecurity.test_10_faculty_assignment_and_views` | **PASS** | Chặn `faculty_leader` tự ghi `tbu_faculty_ids` và chặn `academic_office` ghi `tbu.faculty.leader_user_ids`; `sys_admin` đổi `tbu_faculty_ids` làm mới cache phân quyền ngay lập tức; toàn bộ view của 9 danh mục, wizard và form `res.users` kế thừa tải sạch qua `get_views()` và không chứa `<tree>`, `@attrs`, `@states`. |

---

## 4. Kết luận & Hành động tiếp theo

- **Kết luận QA & Security Audit:** **`PASS`** — Đủ điều kiện đóng **Gate P02 (`tbu_catalog`)**.
- **Bug Report:** Không có lỗi nghiệp vụ/bảo mật nào cần trả về Codex sửa.
- **Khuyến nghị dọn dẹp trước khi commit (chuyển A0/Người dùng):** Xóa thư mục `custom_addons\tbu_catalog\.local_data_dir\` và 4 file `custom_addons\tbu_catalog\last_run_tbu_catalog_*.log` để tránh đưa rác runtime/filestore vào kho mã nguồn Git.
