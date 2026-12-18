# Báo cáo Kiểm thử QA — Module `tbu_people` (P04)

- **Trạng thái Gate:** **`PASS`** (Vòng 2/3)
- **Cơ sở dữ liệu kiểm thử:** `tbu_test_p04_v2` (Vòng 1 dùng `tbu_test_p04`)
- **Log chạy gần nhất:** `D:\coding\wt_tbu_people\docs\qa\last_run_tbu_people.log`
- **Bộ test thực thi:**
  - `custom_addons/tbu_people/tests/common.py` (`PeopleCase`)
  - `custom_addons/tbu_people/tests/test_people_models.py` (`TC-PPL-01`..`TC-PPL-04`)
  - `custom_addons/tbu_people/tests/test_people_wizard.py` (`TC-PPL-05`..`TC-PPL-06`)
  - `custom_addons/tbu_people/tests/test_people_security.py` (`TC-PPL-07`..`TC-PPL-10`)

---

## 1. Tổng hợp Kết quả Thực thi (`scripts/run_test.ps1`)

| Vòng | Chế độ | DB kiểm thử | ExitCode | Thống kê Odoo (`odoo.tests.result`) | Trạng thái |
|---|---|---|---|---|---|
| Vòng 1 | `install (-i)` | `tbu_test_p04` | `1` | `4 failed, 0 error(s) of 12 tests` | `FAIL` (`BUG-PPL-01` + 3 điều chỉnh API Odoo 20 phía test) |
| **Vòng 2** | **`install (-i)`** | **`tbu_test_p04_v2`** | **`0`** | **`0 failed, 0 error(s) of 12 tests`** *(10 test `tbu_people` + 2 test phụ thuộc)* | **`PASS`** |
| **Vòng 2** | **`upgrade (-u)`** | **`tbu_test_p04_v2`** | **`0`** | **`0 failed, 0 error(s) of 10 tests`** *(10/10 test `tbu_people`)* | **`PASS`** |

---

## 2. Xử lý Lỗi từ Vòng 1 → Vòng 2

1. **`BUG-PPL-01` (Backend — Đã sửa & Xác minh PASS):**
   - **Vấn đề:** Ở Vòng 1, `tbu.portal.account.wizard` gán `user_sudo.password = temp_password` sau khi tạo user bằng `_create_user_from_template`, kích hoạt `mail/models/res_users.py` gửi email `"Security Update: Password Changed"` dù `sandbox_mode=True`.
   - **Khắc phục (`models/tbu_portal_account_wizard.py:178-189`):** Truyền `'password'` trực tiếp vào `user_values` trong `_create_user_from_template(user_values)` khi `self.sandbox_mode` là `True`.
   - **Xác minh:** `test_05_wizard_sandbox_provision` khẳng định `self._mails == []`, `len(self._new_mails) == 0`, `send_email_mocked.call_count == 0`, `mail_mail_create_mocked.call_count == 0`, `mail.mail` DB không tăng ở cả `install` và `upgrade`.
2. **Điều chỉnh kỹ thuật phía Test (không nới assertion):**
   - `test_people_models.py` (`TC-PPL-01`): sửa `(s_empty_1 & s_empty_2)` -> `(s_empty_1 | s_empty_2)`.
   - `test_people_models.py` (`TC-PPL-03`): tạo đối tác công ty với `vat='0101234567'` theo cơ chế computed `res.partner.is_company` của Odoo 20.
   - `test_people_security.py` (`TC-PPL-08`): kiểm tra ACL `hr.employee` bằng `check_access('read')` + `read(['birthday'])` (`AccessError`) do `HrEmployee.fetch()` trên Odoo 20 chủ động proxy trường công khai sang `hr.employee.public` cho `base.group_user`.

---

## 3. Đối chiếu Kịch bản Kiểm thử `TC-PPL-01`..`TC-PPL-10`

| Mã TC | Phương thức Test | Phạm vi kiểm chứng | Kết quả (`install` & `upgrade`) |
|---|---|---|---|
| `TC-PPL-01` | `TestPeopleModels.test_01_crud_uniqueness_and_partner` | CRUD SV/GV, unique `student_code`/`lecturer_code` (lowercase), unique `national_id` non-empty, regex CCCD/ngày sinh/ngày nhập học, tự sinh & đồng bộ `res.partner` tối giản không chứa PII | **PASS** |
| `TC-PPL-02` | `TestPeopleModels.test_02_org_consistency_and_admin_class` | Nhất quán Khoa–Bộ môn–Khóa–Ngành–Lớp, khóa ghi trực tiếp `faculty_id` (`AccessError`), `tbu.admin.class.advisor_id` cùng Khoa & active, `student_ids` & `student_count` | **PASS** |
| `TC-PPL-03` | `TestPeopleModels.test_03_lecturer_hr_portal_and_disjoint_links` | Liên kết song song `hr.employee` (`user_id` Internal) & `tbu.lecturer.user_id` (Portal), chặn trùng/chia sẻ chéo user/partner/employee, chặn gán đồng thời `group_tbu_student` + `group_tbu_lecturer`, chặn Internal user | **PASS** |
| `TC-PPL-04` | `TestPeopleModels.test_04_state_machine_and_ondelete` | State machine SV (`academic_status`) & GV (`employment_status`), chặn chuyển ngược & ngoài `Phòng Đào tạo`, bảo vệ `@api.ondelete` | **PASS** |
| `TC-PPL-05` | `TestPeopleWizard.test_05_wizard_sandbox_provision` | Wizard Portal `sandbox_mode=True`: tạo user đúng nhóm, `student.user_id.partner_id == student.partner_id`, partner riêng cho Portal GV, **0 email SMTP / 0 `mail.mail`**, chặn chạy lại | **PASS** |
| `TC-PPL-06` | `TestPeopleWizard.test_06_wizard_anti_overwrite_and_access` | Chống ghi đè Internal user (`UserError`), owner restriction & chặn vai trò trái phép (`AccessError`) | **PASS** |
| `TC-PPL-07` | `TestPeopleSecurity.test_07_pii_field_protection_and_no_partner_leak` | Chặn `read`/`search`/`read_group` trường PII đối với `accountant`, `faculty_leader`, `sys_admin`; không rò rỉ PII lên `res.partner` / `res.users` | **PASS** |
| `TC-PPL-08` | `TestPeopleSecurity.test_08_access_matrix_8_roles` | Ma trận `.with_user()` đủ 8 hồ sơ vai trò, cô lập ngang Khoa, ranh giới đọc tối thiểu `hr.employee` cho `Phòng Đào tạo`, chặn `Kế toán` trên `admin_class_id`/PII/`tbu.lecturer` | **PASS** |
| `TC-PPL-09` | `TestPeopleSecurity.test_09_portal_isolation_and_res_users_hardening` | Cô lập Portal `SV A`/`GV A` (chỉ đọc chính mình qua nhãn `*_name` & PII bản thân), helper `_get_tbu_student()`/`_get_tbu_lecturer()`, chặn tự sửa `tbu_student_ids`/`tbu_lecturer_ids`/`group_ids` | **PASS** |
| `TC-PPL-10` | `TestPeopleSecurity.test_10_odoo20_views_and_role_get_views` | Kiểm tra tất cả XML view của `tbu_people` không dùng `<tree>`/`@attrs`/`@states`, gọi `get_views()` thành công dưới từng vai trò (`office`, `admin`, `leader`, `accountant`) | **PASS** |

---

## 4. Kiểm tra Tĩnh Bổ sung

- **Kiểm soát `.sudo()` (`custom_addons/tbu_people/models/*.py`):** Chỉ sử dụng ở các điểm kiểm tra ràng buộc chéo/ondelete nội bộ và 2 luồng đã được duyệt trong `docs/specs/tbu_people.md` (`res.partner` tối giản trong `tbu_student.py` sau `check_access()`, và cấp tài khoản Portal trong `tbu_portal_account_wizard.py` sau kiểm tra quyền gọi + `target.check_access('write')` + white-list nhóm Portal).
- **Tuân thủ XML Odoo 20 (`custom_addons/tbu_people/views/*.xml`):** `Select-String` tìm `<tree|attrs=|states=` trả về **0 kết quả**.
