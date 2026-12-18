# Báo cáo Kiểm thử & Thẩm định Bảo mật Độc lập Module `tbu_curriculum` (P03 — Nhịp 4)

- **Ngày thực hiện:** 2026-12-18
- **Người thực hiện:** A4 (QA & Security/Concurrency Engineer)
- **Nguồn triển khai Nhịp 2 & 3:** Codex (`D:\coding\wt_tbu_curriculum\custom_addons\tbu_curriculum\`)
- **Đặc tả đối chiếu:** [`docs/specs/tbu_curriculum.md`](file:///D:/coding/wt_tbu_curriculum/docs/specs/tbu_curriculum.md)
- **Môi trường:** Windows, Odoo `20.0-20261217`, PostgreSQL `localhost:5432`
- **Script thực thi:** [`scripts/run_test.ps1`](file:///D:/coding/wt_tbu_curriculum/scripts/run_test.ps1)
- **File test:**
  - [`custom_addons/tbu_curriculum/tests/common.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/tests/common.py)
  - [`custom_addons/tbu_curriculum/tests/test_course.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/tests/test_course.py)
  - [`custom_addons/tbu_curriculum/tests/test_curriculum.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/tests/test_curriculum.py)
  - [`custom_addons/tbu_curriculum/tests/test_curriculum_security.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/tests/test_curriculum_security.py)
- **Log lần chạy cuối:** [`docs/qa/last_run_tbu_curriculum.log`](file:///D:/coding/wt_tbu_curriculum/docs/qa/last_run_tbu_curriculum.log)
- **Kết luận Gate P03 (`tbu_curriculum`):** **`PASS`**
  - `test count > 0`, `0 failed, 0 error(s)`, `ExitCode == 0` ở cả `-Mode install` và `-Mode upgrade` trên DB sạch `tbu_test_p03_qa`.
  - **0 lỗi bảo mật / 0 sai lệch đặc tả** (số vòng sửa lỗi: `0/3`).

---

## 1. Kết quả Rà soát Tĩnh & Đối chiếu Đặc tả (`docs/specs/tbu_curriculum.md`)

| Hạng mục | Nội dung kiểm tra | Kết quả | Chi tiết bằng chứng |
|---|---|---|---|
| **1.a** | Kiểm tra `.sudo()` trái phép trong `models/` | **PASS** | Quét regex `\.sudo\(` và đọc toàn bộ 6 file trong `custom_addons/tbu_curriculum/models/`: **0 lần gọi `.sudo()`**. Các hàm Public Read API (`get_approved_curriculum`, `get_curriculum_structure`, `contains_course`, `get_course_conditions`, `get_equivalent_courses`, `get_prerequisite_closure`) đều gọi `check_access('read')` và truy vấn trực tiếp dưới quyền `self.env.user`. |
| **1.b** | Chuẩn XML Odoo 20 (`<tree>`, `attrs=`, `states=`) & Menu | **PASS** | Quét regex `<tree\|attrs=\|states=` trên toàn bộ 3 file `views/*.xml`: **0 kết quả khớp**. Toàn bộ view dùng `<list>`, biểu thức Python trực tiếp trong `invisible`/`readonly`. Menu gốc `menu_tbu_curriculum_root` trong [`views/tbu_curriculum_menus.xml`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/views/tbu_curriculum_menus.xml) đặt `parent="tbu_base.menu_tbu_root"`, `sequence="30"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"` (ẩn hoàn toàn với `group_tbu_accountant` và Portal). |
| **1.c** | Đối chiếu [`security/ir.access.csv`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/security/ir.access.csv) với Mục 6.3 đặc tả | **PASS** | Khớp **100% (19/19 dòng: 1 header 6 cột `id,name,model_id,group_id/id,operation,domain` + 18 dòng permission)**:<br>- `Phòng Đào tạo` (`tbu_base.group_tbu_academic_office`): `crud` trên cả 6 model.<br>- `Admin kỹ thuật` (`tbu_base.group_tbu_sys_admin`): chỉ `r` trên cả 6 model.<br>- `Lãnh đạo Khoa` (`tbu_base.group_tbu_faculty_leader`): chỉ `r`, cô lập ngang `('faculty_id', 'in', user.tbu_faculty_ids.ids)` trên `tbu.curriculum`, `tbu.curriculum.group`, `tbu.curriculum.line`; `['\|', '\|', ('faculty_id', 'in', user.tbu_faculty_ids.ids), ('is_shared', '=', True), ('curriculum_line_ids.curriculum_id.faculty_id', 'in', user.tbu_faculty_ids.ids)]` trên `tbu.course`; và toán tử `'access'` (`[('course_id', 'access', 'read'), ('required_course_id', 'access', 'read')]` / `[('course_id', 'access', 'read'), ('equivalent_course_id', 'access', 'read')]`) trên `tbu.course.prerequisite` và `tbu.course.equivalence`.<br>- `Kế toán` (`group_tbu_accountant`), Portal (`group_tbu_lecturer`, `group_tbu_student`), `base.group_user` thuần, `base.group_portal` thuần: **0 dòng cấp quyền (Default-Deny)** trên cả 6 model. |
| **1.d** | Kiểm tra logic cốt lõi trong `models/*.py` | **PASS** | - [`models/tbu_course_prerequisite.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/models/tbu_course_prerequisite.py): `_check_dependency_graph()` dùng BFS lặp (`collections.deque`) từ `required_course_id` tới `course_id` trên tập `active=True` & `relation_type in ('prerequisite', 'previous')`, báo lỗi kèm chuỗi chu trình; cho phép `corequisite` đối xứng hai chiều.<br>- [`models/tbu_curriculum_group.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/models/tbu_curriculum_group.py): `_check_group_structure()` gọi `self._has_cycle()` (chuẩn Odoo 20.0); `available_credits` và `mandatory_credits` đặt `store=True, recursive=True`.<br>- [`models/tbu_curriculum_line.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/models/tbu_curriculum_line.py): tự điền `credits_snapshot` từ `course_id.credits` khi `onchange`/`create`/đổi `course_id` ở `draft`, giữ nguyên lịch sử khi sửa `tbu.course.credits` sau duyệt.<br>- [`models/tbu_curriculum.py`](file:///D:/coding/wt_tbu_curriculum/custom_addons/tbu_curriculum/models/tbu_curriculum.py): bất biến hoàn toàn ở `approved`/`archived` (cả trực tiếp trên `tbu.curriculum` và lan truyền xuống `group`/`line`); dùng `action_archive_version()` (không trùng `action_archive()`); `unlink()` CTĐT `draft` xóa `line_ids` trước rồi xóa `group_ids` từ lá lên gốc (`leaves = groups - groups.parent_id`) tránh lỗi FK `RESTRICT`; đầy đủ `@api.ondelete(at_uninstall=False)` trên `tbu.course`, `tbu.curriculum`, `tbu.curriculum.group`, `tbu.curriculum.line`.<br>- `__manifest__.py` khai báo `'depends': ['tbu_catalog']`, `'application': False`, không chứa phụ thuộc thừa. |
| **1.e** | Bao phủ bộ test `TC-CUR-01`..`TC-CUR-10` & độ chặt assertion | **PASS** | Cả 10 kịch bản bắt buộc trong Mục 7.2 đặc tả được cài đặt đầy đủ qua `test_01`..`test_10` trong 3 file test, không có skip test, không nới lỏng assertion, kiểm tra chặt cả ràng buộc DB (`models.Constraint`, `models.UniqueIndex`) lẫn kiểm soát truy cập `.with_user()`. |

---

## 2. Kết quả Chạy Kiểm thử Độc lập (`scripts/run_test.ps1` trên `tbu_test_p03_qa`)

| Hạng mục | Lần 1 — `-Mode install` (DB sạch mới) | Lần 2 — `-Mode upgrade` (DB đã cài) |
|---|---|---|
| **Lệnh chạy** | `powershell -ExecutionPolicy Bypass -File "D:\coding\wt_tbu_curriculum\scripts\run_test.ps1" -Module tbu_curriculum -Mode install -DbName tbu_test_p03_qa` | `powershell -ExecutionPolicy Bypass -File "D:\coding\wt_tbu_curriculum\scripts\run_test.ps1" -Module tbu_curriculum -Mode upgrade -DbName tbu_test_p03_qa` |
| **DB kiểm thử** | `tbu_test_p03_qa` (khởi tạo sạch mới) | `tbu_test_p03_qa` (nâng cấp trên DB vừa cài) |
| **Thời gian chạy** | `1m4s` (`08:16:43` – `08:17:45`) | `~5s` (`08:17:58` – `08:18:03`) |
| **Tải module `tbu_curriculum`** | `Module tbu_curriculum loaded in 0.59s, 669 queries (+669 other)` | `Module tbu_curriculum loaded in 0.35s, 417 queries (+417 other)` |
| **Thống kê `odoo.tests.stats`** | `tbu_curriculum: 16 tests 1.75s 2525 queries`, `web: 6 tests 0.03s 12 queries`, `12 post-tests in 42.84s, 2943 queries` | `tbu_curriculum: 16 tests 1.72s 2584 queries`, `10 post-tests in 1.73s, 2584 queries` |
| **Thống kê `odoo.tests.result`** | `0 failed, 0 error(s) of 12 tests when loading database 'tbu_test_p03_qa'` | `0 failed, 0 error(s) of 10 tests when loading database 'tbu_test_p03_qa'` |
| **Lỗi nghiêm trọng (`ERROR`/`CRITICAL`/`ParseError`/`AssertionError`)** | `0` | `0` |
| **ExitCode** | `0` | `0` |

> **Ghi chú vận hành Windows (`ir_attachment` filestore GC):** Tương tự `P01`/`P02`, log có các dòng mức `INFO` của `odoo.addons.base.models.ir_attachment` (`_file_gc could not unlink/move ... PermissionError: [WinError 5] Access is denied` cho tệp `.__gc` trong `.local_data_dir\filestore\tbu_test_p03_qa\`). Đây là hành vi đã được lõi Odoo bắt nội bộ khi dọn filestore trên Windows, không ảnh hưởng kết quả test (`0 failed, 0 error(s)`, `ExitCode == 0`).

---

## 3. Bảng Đối chiếu 10 Kịch bản Kiểm thử Bắt buộc (`TC-CUR-01` .. `TC-CUR-10`)

| Mã Test Case | Phương thức kiểm thử | Kết quả (`install` & `upgrade`) | Bằng chứng kiểm chứng |
|---|---|---|---|
| `TC-CUR-01` | `TestCourse.test_01_course_crud_and_constraints` | **PASS** | Tạo `tbu.course` hợp lệ; kiểm chứng `total_hours` `store=True` tự tính (`45` -> `46`); `name_search('Programming')` tìm theo `english_name`; chặn trùng `code` không phân biệt hoa/thường (`'it101'` vs `'IT101'`), sai regex (`'BAD CODE'`), `credits <= 0`, `lab_hours < 0`, và `department_id` khác `faculty_id` (`ValidationError`). |
| `TC-CUR-02` | `TestCourse.test_02_dependency_graph` | **PASS** | Chặn tự tham chiếu `A -> A`; chặn trùng cặp `(A, B)`; chặn chu trình 2 đỉnh (`A -> B -> A`), 3 đỉnh hỗn hợp `prerequisite` + `previous` (`A -> B -> C -> A`) kèm regex đường đi chu trình; chặn batch `create([...])` chứa chu trình; kiểm chứng `get_prerequisite_closure()` và cho phép `corequisite` đối xứng `A <-> B`. |
| `TC-CUR-03` | `TestCourse.test_03_equivalence_dates_and_direction` | **PASS** | Chặn tự tương đương `A <-> A`, `effective_to < effective_from`, trùng cặp cùng chiều `(A, B)` (`IntegrityError`), và cặp đảo `(B, A)` chồng lấn ngày khi một chiều là `bidirectional=True` (`ValidationError`); kiểm chứng `get_equivalent_courses(target_date)` chính xác theo ngày biên và chiều một/hai chiều, bỏ qua quy tắc hoặc học phần `active=False`. |
| `TC-CUR-04` | `TestCurriculum.test_04_group_tree_and_unique_keys` | **PASS** | Xác nhận cây 3 tầng `root -> child -> grandchild` tính đệ quy `available_credits`/`mandatory_credits` (`recursive=True`); chặn vòng lặp `parent_id` qua `_has_cycle()`; chặn gắn `parent_id`/`line.group_id`/chuyển `curriculum_id` sang CTĐT khác; chặn trùng `LOWER(code)` của khối trong cùng CTĐT, sai regex mã khối, trùng `(major_id, cohort_id, version)`, và trùng `(curriculum_id, course_id)`. |
| `TC-CUR-05` | `TestCurriculum.test_05_credit_validation_and_snapshots` | **PASS** | Kiểm chứng đủ 6 điều kiện phê duyệt tín chỉ (`total_required_credits > 0`, `line_ids` không rỗng, `total_group_min_credits <= total_required_credits`, `grp.available_credits >= grp.min_credits`, `total_available_credits >= total_required_credits`, `total_mandatory_credits <= total_required_credits`); xác nhận `credits_snapshot` giữ nguyên `3` sau khi `approved` dù sửa `course.credits = 4`. |
| `TC-CUR-06` | `TestCurriculum.test_06_lifecycle_and_versions` | **PASS** | Kiểm chứng `draft -> approved -> archived` ghi nhận `approved_by_id`/`approved_at` và `archived_by_id`/`archived_at`; chặn ghi trực tiếp `state`/audit fields; khóa bất biến hoàn toàn ở cả `approved` và `archived` (`UserError` khi `write` trên CTĐT hoặc `create`/`write`/`unlink` trên `group`/`line`); `action_create_new_version()` từ `approved` và `archived` sinh `v2`, `v3` `draft` sao chép đầy đủ cây nhóm và dòng; chặn có 2 bản `approved` cùng `(major_id, cohort_id)`. |
| `TC-CUR-07` | `TestCurriculum.test_07_unlink_integrity` | **PASS** | Chặn `unlink()` `tbu.course` đang được tham chiếu trong `prerequisite`/`equivalence` (kể cả `active=False`) hoặc `curriculum.line` (`UserError`); chặn `unlink()` nhóm còn con/dòng hoặc CTĐT `approved`/`archived`; xóa thành công CTĐT `draft` có cây cha-con và dòng học phần theo thứ tự lá -> gốc không lỗi FK `RESTRICT`. |
| `TC-CUR-08` | `TestCurriculumSecurity.test_08_read_apis` | **PASS** | Kiểm chứng cả 6 Public Read APIs dưới quyền `academic_office` và `faculty_leader` (chỉ đọc phạm vi Khoa mình, không thấy `hidden`/CTĐT Khoa khác, `contains_course` đúng theo ngày hiệu lực tương đương); `accountant` bị `AccessError` khi gọi API; `leader` bị `AccessError` khi gọi trên bản ghi ngoài Khoa. |
| `TC-CUR-09` | `TestCurriculumSecurity.test_09_roles_and_faculty_isolation` | **PASS** | Kiểm chứng `.with_user()` đủ 8 profile (`academic_office`, `sys_admin`, `faculty_leader`, `accountant`, `lecturer`, `student`, `base.group_user`, `base.group_portal`) trên cả 6 model: `office` `crud`; `sys_admin` chỉ `r`; `leader` chỉ `r` đúng Khoa + `is_shared=True` + học phần trong CTĐT Khoa mình, bị `AccessError` với Khoa khác và mọi `c/u/d`/action phiên bản; `accountant` và 4 nhóm bị chặn gặp `AccessError` trên cả 6 model (`0` quyền). |
| `TC-CUR-10` | `TestCurriculumSecurity.test_10_views_and_menu` | **PASS** | Toàn bộ view `list`/`form`/`search` của 6 model tải qua `get_views()` không lỗi và `lxml` XPath xác nhận không có `<tree>`, `@attrs`, `@states`; `menu_tbu_curriculum_root` đặt dưới `tbu_base.menu_tbu_root` với `sequence == 30`, hiển thị cho `office`/`admin`/`leader` và ẩn với `accountant`/Portal. |

---

## 4. Kết luận & Đề xuất

- **Kết luận QA & Security Audit:** **`PASS`** — Đủ điều kiện đóng **Gate P03 (`tbu_curriculum`)**.
- **Bug Report:** Không phát hiện lỗi nghiệp vụ, bảo mật hay sai lệch đặc tả nào cần trả về Codex sửa.
- **Trạng thái cây làm việc:** Thư mục `D:\coding\wt_tbu_curriculum\custom_addons\tbu_curriculum\` sạch sẽ, không có tệp rác runtime/filestore dư thừa.
