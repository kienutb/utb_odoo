# Đặc tả Kỹ thuật Module `tbu_people` (P04 — Hồ sơ Sinh viên, Giảng viên & Tài khoản Portal TBU-UIS)

- **Mã hạng mục:** `P04` (`Release 1`)
- **Tên kỹ thuật module:** `tbu_people`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_people\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P02 (tbu_catalog)` — đã xác nhận `DONE` trong `docs/TASKS.md`
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/orm/decorators.py` (`@api.constrains`, `@api.ondelete(at_uninstall=False)`)
  - `server/odoo/orm/models.py` (`_has_field_access`, `check_field_access`, `_fetch_field_names`) & `server/odoo/orm/domains.py` (`check_field_access` khi `search()`)
  - `server/odoo/addons/hr/models/hr_employee.py` (`user_id`, `_user_uniq`, `_get_or_create_light_user`, `_sync_user`, `_check_inherits_access = False`), `hr/models/hr_employee_public.py`, `hr/models/res_users.py` (`related_employee_field`), `hr/views/hr_employee_views.xml`, `hr/security/ir.access.csv`
  - `server/odoo/addons/base/models/res_users.py` (`_check_disjoint_groups`, `_has_field_access`, `user_writeable`, `_get_invalidation_fields`), `res_partner.py`, `base/security/ir.access.csv`
  - `server/odoo/addons/portal/wizard/portal_wizard.py`, `addons/auth_signup/models/res_users.py` (`_create_user_from_template`, `no_reset_password`), `addons/auth_signup/models/res_partner.py` (`signup_prepare`)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Không vòng phụ thuộc)

```mermaid
flowchart LR
  TB["tbu_base (P01 - DONE)"] --> TC["tbu_catalog (P02 - DONE)"]
  TC --> TK["tbu_curriculum (P03)"]
  TC --> TP["tbu_people (P04)"]
  TP --> TR["tbu_records (P05)"]
  TP --> TS["tbu_scheduling (P06)"]
  TP --> TO["tbu_portal (P07a)"]
```

- **`depends` trong `__manifest__.py`:** `['tbu_catalog', 'hr', 'portal']`
  - `tbu_catalog`: cung cấp `tbu_base` (6 nhóm quyền `tbu_base.group_tbu_*`, menu gốc `tbu_base.menu_tbu_root`, `tbu.system.parameter`) và các danh mục `tbu.faculty`, `tbu.department`, `tbu.major`, `tbu.cohort`, `tbu.admin.class`, `res.users.tbu_faculty_ids`.
  - `hr`: module lõi Odoo 20.0 (đã xác minh tại G00), cung cấp `hr.employee` để liên kết hồ sơ nhân sự cho Giảng viên (`tbu.lecturer.employee_id`).
  - `portal`: module lõi Odoo 20.0 (kéo theo `auth_signup`, `mail`), cung cấp `base.template_portal_user_id`, `res.users._create_user_from_template()`, ngữ cảnh `no_reset_password=True`, `res.partner.signup_prepare()` phục vụ Wizard cấp tài khoản Portal chế độ sandbox và làm nền tảng cho `P07a (tbu_portal)`.
  - **Không phụ thuộc** `tbu_curriculum` (`P03`), `tbu_records` (`P05`), `tbu_scheduling` (`P06`), `tbu_portal` (`P07a`), `tbu_enrollment` (`P07b`), `tbu_grading` (`P08`), `tbu_finance` (`P09`) — giữ DAG sạch tuyệt đối và có thể chạy song song với `P03 (tbu_curriculum)`.
- **`application` trong `__manifest__.py`:** `False`
  - Toàn bộ 10 module `tbu_*` gắn dưới root menu thống nhất `tbu_base.menu_tbu_root` (`TBU-UIS`).
- **Nhánh Menu gốc của module:**
  - `menu_tbu_people_root`: `name="Hồ sơ Nhân sự & Sinh viên"`, `parent="tbu_base.menu_tbu_root"`, `sequence="40"` (không xung đột với `tbu_catalog` sequence `20`, `tbu_curriculum` sequence `30`, `tbu_base.menu_tbu_config` sequence `90`).

### 1.2. Phát hiện Lõi Odoo 20.0 về `hr.employee` & Kiến trúc Liên kết `tbu.lecturer`

Qua tra cứu trực tiếp mã nguồn `D:\coding\Odoo_20\server\odoo\addons\hr\` và `base\`:

1. **`hr.employee.user_id` được thiết kế cho Internal user (`share=False`), KHÔNG dùng cho Portal user:**
   - Trong `hr/models/hr_employee.py`: `user_id` (`related='resource_id.user_id'`, `store=True`, `ondelete='restrict'`) có constraint `_user_uniq = UNIQUE(user_id, company_id)` (dòng 390). Mặc dù bảng `hr_employee` không đặt `CHECK(share IS FALSE)` ở mức SQL, phương thức `_get_or_create_light_user()` (dòng 2057) **từ chối tường minh** Portal user (`elif user.share: raise UserError(...)`) và view `hr_employee_views.xml` (dòng 444, 457) lọc `search_default_filter_no_share: 1`.
   - Trong `hr/models/res_users.py` (dòng 116–299): `hr` gắn cơ chế đồng bộ `user_writeable=True` (`name`, `email` -> `work_email`, `image_1920`, `tz`) từ `res.users` sang `hr.employee` theo `employee.user_id`.
   - Trong `hr/security/ir.access.csv` (dòng 7): `hr.employee.public` cho phép **toàn bộ `base.group_user`** đọc `user_id`, `work_email`, `work_phone`, `mobile_phone`. Đồng thời `hr.employee` chỉ cấp `crud` cho `hr.group_hr_user` và `r` cho `base.group_system`; `base.group_user` (bao gồm `Phòng Đào tạo`, `Lãnh đạo Khoa`, `Kế toán`) mặc định **không** có quyền đọc `hr.employee`.
   - Theo `ADR-006` (`base/models/res_users.py:642 _check_disjoint_groups`), một `res.users` không thể đồng thời mang nhóm Internal (`base.group_user`, vd `Lãnh đạo Khoa` / `hr.group_hr_user`) và nhóm Portal (`base.group_portal`, `tbu_base.group_tbu_lecturer`).

2. **Giải pháp Kiến trúc trong `tbu_people`:**
   - **Tách bạch hoàn toàn 2 liên kết trên `tbu.lecturer`:**
     - `employee_id` (`Many2one('hr.employee')`, `required=False`, `ondelete='restrict'`): liên kết tới hồ sơ nhân sự HR (nếu có). **TUYỆT ĐỐI KHÔNG** ghi `tbu.lecturer.user_id` (Portal) vào `hr.employee.user_id`! Nếu một giảng viên kiêm nhiệm vai trò nội bộ (vd `Lãnh đạo Khoa` dùng Internal user gắn với `hr.employee.user_id`), tài khoản Internal đó và tài khoản Portal Giảng viên (`tbu.lecturer.user_id`, `share=True`) là **2 bản ghi `res.users` riêng biệt**, không bao giờ xung đột `disjoint_ids` và không đồng bộ nhầm dữ liệu Portal vào `hr.employee`.
     - Để `Phòng Đào tạo` (`group_tbu_academic_office`) đọc/gán được `employee_id` trên `tbu.lecturer` mà không bị `AccessError` (và không cần cấp `hr.group_hr_user` làm lộ lương/hợp đồng/CCCD/ngân hàng HR): cấp **duy nhất quyền đọc `r`** trên `hr.employee` cho `tbu_base.group_tbu_academic_office` trong `ir.access.csv` (trên `hr.employee`, `_check_inherits_access = False` và toàn bộ trường nhạy cảm như `birthday`, `private_phone`, `private_email`, `bank_account_ids`, `identification_id`, `wage` đều đã khóa bằng `groups="hr.group_hr_user"`). `Lãnh đạo Khoa`, `Kế toán`, Portal users bị chặn hoàn toàn `hr.employee` (kể cả field `employee_id` trên `tbu.lecturer` được ẩn qua `field.groups`).

### 1.3. Phạm vi Chức năng của `tbu_people`

1. **`tbu.student` (Hồ sơ Sinh viên):** Định danh `student_code`, `name`, liên kết `partner_id` (`res.partner` tối giản phục vụ tài chính `P09`, không chứa PII), tài khoản Portal `user_id` (`group_tbu_student`), phân cấp `cohort_id`/`major_id`/`admin_class_id`/`faculty_id`, vòng đời học vụ `academic_status`, và bảo vệ PII cấp trường (`field.groups`).
2. **`tbu.lecturer` (Hồ sơ Giảng viên):** Định danh `lecturer_code`, `name`, liên kết `employee_id` (`hr.employee`), tài khoản Portal `user_id` (`group_tbu_lecturer`), phân cấp `faculty_id`/`department_id`, học hàm/học vị (`academic_title`, `degree`), `lecturer_type`, vòng đời công tác `employment_status`, và bảo vệ PII cấp trường (`field.groups`).
3. **Mở rộng `tbu.admin.class` (`_inherit = 'tbu.admin.class'`):** Bổ sung cố vấn học tập `advisor_id` (`Many2one('tbu.lecturer')`, cùng Khoa), danh sách sinh viên `student_ids`, và `student_count` (`store=False`).
4. **Mở rộng `res.users` (`_inherit = 'res.users'`):** Tham chiếu `tbu_student_ids`, `tbu_lecturer_ids`, helper `_get_tbu_student()` / `_get_tbu_lecturer()`, chống gán chéo `group_tbu_student` + `group_tbu_lecturer`, **không** dùng `user_writeable=True`.
5. **Wizard cấp tài khoản Portal chế độ Sandbox (`tbu.portal.account.wizard`):** Cấp tài khoản Portal (`group_tbu_student` hoặc `group_tbu_lecturer`) cho SV/GV chưa có `user_id`, mặc định `sandbox_mode=True` (không gửi email SMTP thật), chống ghi đè Internal user và kiểm soát `.sudo()` chặt chẽ.

### 1.4. Ranh giới ngoài phạm vi (`Out of Scope`)
- **KHÔNG** xây dựng giao diện Portal `/my/...` (thuộc `P07a tbu_portal`).
- **KHÔNG** quản lý kết quả học tập (`P05`), phân công giảng dạy / TKB (`P06`), đăng ký tín chỉ (`P07b`), bảng điểm (`P08`), hay hóa đơn học phí (`P09`).
- **KHÔNG** mở quyền đọc danh mục `tbu_catalog` (`tbu.faculty`, `tbu.major`, `tbu.cohort`, `tbu.admin.class`) cho `group_tbu_student` hoặc `group_tbu_lecturer` tại `P04` (giữ nguyên hợp đồng bảo mật `TC-CAT-09` của `tbu_catalog`; thay vào đó cung cấp các trường nhãn hiển thị an toàn `*_name` trên hồ sơ của chính SV/GV).

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    tbu_cohort ||--o{ tbu_student : "cohort_id (restrict)"
    tbu_major ||--o{ tbu_student : "major_id (restrict)"
    tbu_faculty ||--o{ tbu_student : "faculty_id (related stored)"
    tbu_admin_class |o--o{ tbu_student : "admin_class_id (restrict)"
    res_partner |o--|| tbu_student : "partner_id (restrict, unique)"
    res_users |o--o| tbu_student : "user_id (restrict, unique)"

    tbu_faculty ||--o{ tbu_lecturer : "faculty_id (restrict)"
    tbu_department |o--o{ tbu_lecturer : "department_id (restrict)"
    hr_employee |o--o| tbu_lecturer : "employee_id (restrict, unique)"
    res_users |o--o| tbu_lecturer : "user_id (restrict, unique)"

    tbu_lecturer |o--o{ tbu_admin_class : "advisor_id (restrict)"
    tbu_student |o--o{ tbu_portal_account_wizard : "student_id"
    tbu_lecturer |o--o{ tbu_portal_account_wizard : "lecturer_id"

    tbu_student {
        int id PK
        varchar student_code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int partner_id FK "UNIQUE WHERE NOT NULL"
        int user_id FK "UNIQUE WHERE NOT NULL"
        int cohort_id FK "NOT NULL"
        int major_id FK "NOT NULL"
        int admin_class_id FK
        int faculty_id FK "stored from major"
        date admission_date
        varchar academic_status "NOT NULL"
        varchar school_email
        varchar national_id "PII, UNIQUE WHERE NON-EMPTY"
        date date_of_birth "PII"
        varchar gender "PII"
        varchar personal_phone "PII"
        varchar personal_email "PII"
        varchar permanent_address "PII"
        varchar current_address "PII"
        varchar guardian_name "PII"
        varchar guardian_phone "PII"
        boolean active
    }

    tbu_lecturer {
        int id PK
        varchar lecturer_code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int employee_id FK "UNIQUE WHERE NOT NULL"
        int user_id FK "UNIQUE WHERE NOT NULL"
        int faculty_id FK "NOT NULL"
        int department_id FK
        varchar academic_title
        varchar degree "NOT NULL"
        varchar lecturer_type "NOT NULL"
        varchar employment_status "NOT NULL"
        varchar work_email
        varchar work_phone
        varchar office_room
        varchar national_id "PII, UNIQUE WHERE NON-EMPTY"
        date date_of_birth "PII"
        varchar gender "PII"
        varchar personal_phone "PII"
        varchar personal_email "PII"
        varchar address "PII"
        boolean active
    }

    tbu_admin_class {
        int id PK
        int advisor_id FK "tbu_lecturer (new)"
    }

    tbu_portal_account_wizard {
        int id PK
        varchar target_type "NOT NULL"
        int student_id FK
        int lecturer_id FK
        varchar login "NOT NULL"
        varchar portal_email "NOT NULL"
        boolean sandbox_mode
        varchar state "NOT NULL"
        int created_user_id FK
    }
```

---

## 3. Data Dictionary

> **Quy ước bảo mật PII cấp Field (`field.groups`) & Bảo vệ `res.partner`:**
> - Theo `base/security/ir.access.csv`, mọi Internal user (`base.group_user`, gồm `Kế toán`, `Lãnh đạo Khoa`) đều đọc được `res.partner`. Vì vậy **TUYỆT ĐỐI KHÔNG** đồng bộ `national_id`, `date_of_birth`, `personal_email`, `personal_phone`, `permanent_address`, `current_address`, hay `guardian_*` sang `res.partner` hay `res.users`. `res.partner` của Sinh viên chỉ lưu `name`, `ref = student_code`, `is_company = False`, `active` (và tùy chọn `email = school_email` khi cấp Portal).
> - Mọi trường PII nhạy cảm đặt `groups` tường minh để `ORM` (`check_field_access` trên `read`, `write`, `search`, `read_group`, `fields_get`) chặn tuyệt đối các nhóm không được phép.

### 3.1. Model `tbu.student` (Hồ sơ Sinh viên)
- **Bảng:** `tbu_student` | **`_description`:** `Hồ sơ Sinh viên` | **`_rec_name`:** `'name'` | **`_rec_names_search`:** `['student_code', 'name']` | **`_order`:** `'student_code asc, id asc'`
- **`_compute_display_name`:** `f'[{rec.student_code}] {rec.name}'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` (Field ACL) | Mô tả & Thuộc tính |
|---|---|---|---|---|---|---|---|
| `student_code` | `fields.Char` | `True` | `True` | — | — | *(Tất cả nhóm có quyền đọc model)* | Mã sinh viên (`trim=True`, regex `^[A-Za-z0-9_.-]+$`) |
| `name` | `fields.Char` | `True` | `True` | — | — | *(Tất cả)* | Họ và tên sinh viên (`trim=True`) |
| `cohort_id` | `fields.Many2one('tbu.cohort')` | `True` | `True` | `'restrict'` | — | `sys_admin,academic_office,faculty_leader,accountant` | Khóa tuyển sinh (ẩn M2O khỏi Portal để giữ contract `tbu_catalog`) |
| `major_id` | `fields.Many2one('tbu.major')` | `True` | `True` | `'restrict'` | — | `sys_admin,academic_office,faculty_leader,accountant` | Ngành đào tạo |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `sys_admin,academic_office,faculty_leader,accountant` | `related='major_id.faculty_id'`, `store=True`, `readonly=True` |
| `admin_class_id` | `fields.Many2one('tbu.admin.class')` | `False` | `True` | `'restrict'` | `False` | `sys_admin,academic_office,faculty_leader` | Lớp hành chính (`domain="[('cohort_id','=',cohort_id),('major_id','=',major_id)]"`; ẩn khỏi `Kế toán` & Portal) |
| `cohort_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_academic_labels'`, `compute_sudo=True` (tên Khóa an toàn cho Portal) |
| `major_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_academic_labels'`, `compute_sudo=True` (tên Ngành an toàn cho Portal) |
| `faculty_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_academic_labels'`, `compute_sudo=True` (tên Khoa an toàn cho Portal) |
| `admin_class_name` | `fields.Char` | `False` | `False` | — | — | `sys_admin,academic_office,faculty_leader,student` | `compute='_compute_academic_labels'`, `compute_sudo=True` (ẩn khỏi `Kế toán`) |
| `partner_id` | `fields.Many2one('res.partner')` | `False` | `True` | `'restrict'` | `False` | `sys_admin,academic_office,faculty_leader,accountant,student` | `copy=False`; tự động tạo tối giản trong `create()` nếu bỏ trống |
| `user_id` | `fields.Many2one('res.users')` | `False` | `True` | `'restrict'` | `False` | `sys_admin,academic_office,faculty_leader,student` | `copy=False`; tài khoản Portal `group_tbu_student` |
| `admission_date` | `fields.Date` | `False` | `False` | — | `False` | `sys_admin,academic_office,faculty_leader,student` | Ngày nhập học |
| `academic_status` | `fields.Selection` | `True` | `True` | — | `'studying'` | *(Tất cả)* | `copy=False`: `studying`, `reserved`, `suspended`, `graduated`, `dropped` |
| `school_email` | `fields.Char` | `False` | `True` | — | — | `sys_admin,academic_office,faculty_leader,student` | Email công vụ trường cấp (`trim=True`), không phải email cá nhân |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | *(Tất cả)* | Cờ lưu trữ |
| `national_id` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Số CCCD/CMND (`trim=True`; ẩn khỏi `Kế toán`, `Lãnh đạo Khoa`, `Admin kỹ thuật`) |
| `national_id_issue_date` | `fields.Date` | `False` | `False` | — | `False` | `academic_office,student` | **PII**: Ngày cấp CCCD/CMND |
| `national_id_issue_place` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Nơi cấp CCCD/CMND |
| `date_of_birth` | `fields.Date` | `False` | `False` | — | `False` | `academic_office,student` | **PII**: Ngày sinh |
| `gender` | `fields.Selection` | `False` | `False` | — | `False` | `academic_office,student` | **PII**: `[('male','Nam'), ('female','Nữ'), ('other','Khác')]` |
| `place_of_birth` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Nơi sinh |
| `ethnicity` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Dân tộc |
| `personal_phone` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Số điện thoại cá nhân |
| `personal_email` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Email cá nhân |
| `permanent_address` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Địa chỉ thường trú |
| `current_address` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Địa chỉ tạm trú / liên hệ |
| `guardian_name` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Họ tên người giám hộ / gia đình |
| `guardian_phone` | `fields.Char` | `False` | `False` | — | — | `academic_office,student` | **PII**: Số điện thoại người giám hộ |
| `note` | `fields.Text` | `False` | `False` | — | — | `academic_office` | Ghi chú nội bộ Phòng Đào tạo |

> *(Lưu ý ký hiệu rút gọn cột `groups`: dùng tiền tố đầy đủ `tbu_base.group_tbu_*` trong mã Python.)*

### 3.2. Model `tbu.lecturer` (Hồ sơ Giảng viên)
- **Bảng:** `tbu_lecturer` | **`_description`:** `Hồ sơ Giảng viên` | **`_rec_name`:** `'name'` | **`_rec_names_search`:** `['lecturer_code', 'name']` | **`_order`:** `'lecturer_code asc, id asc'`
- **`_compute_display_name`:** `f'[{rec.lecturer_code}] {rec.name}'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` (Field ACL) | Mô tả & Thuộc tính |
|---|---|---|---|---|---|---|---|
| `lecturer_code` | `fields.Char` | `True` | `True` | — | — | *(Tất cả nhóm có quyền đọc model)* | Mã giảng viên (`trim=True`, regex `^[A-Za-z0-9_.-]+$`) |
| `name` | `fields.Char` | `True` | `True` | — | — | *(Tất cả)* | Họ và tên giảng viên (`trim=True`) |
| `employee_id` | `fields.Many2one('hr.employee')` | `False` | `True` | `'restrict'` | `False` | `hr.group_hr_user,sys_admin,academic_office` | `copy=False`; liên kết hồ sơ HR (KHÔNG gán Portal user vào `employee_id.user_id`) |
| `user_id` | `fields.Many2one('res.users')` | `False` | `True` | `'restrict'` | `False` | `sys_admin,academic_office,faculty_leader,lecturer` | `copy=False`; tài khoản Portal `group_tbu_lecturer` |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `True` | `True` | `'restrict'` | — | `sys_admin,academic_office,faculty_leader` | Khoa chủ quản |
| `department_id` | `fields.Many2one('tbu.department')` | `False` | `True` | `'restrict'` | `False` | `sys_admin,academic_office,faculty_leader` | Bộ môn (`domain="[('faculty_id','=',faculty_id)]"`) |
| `faculty_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_org_labels'`, `compute_sudo=True` (tên Khoa an toàn cho Portal) |
| `department_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_org_labels'`, `compute_sudo=True` (tên Bộ môn an toàn cho Portal) |
| `academic_title` | `fields.Selection` | `False` | `False` | — | `'none'` | *(Tất cả)* | `[('none','Không'), ('assoc_prof','Phó Giáo sư'), ('prof','Giáo sư')]` |
| `degree` | `fields.Selection` | `True` | `False` | — | `'master'` | *(Tất cả)* | `[('bachelor','Cử nhân / Kỹ sư'), ('master','Thạc sĩ'), ('doctor','Tiến sĩ'), ('doctor_sc','Tiến sĩ khoa học')]` |
| `lecturer_type` | `fields.Selection` | `True` | `True` | — | `'full_time'` | *(Tất cả)* | `[('full_time','Cơ hữu'), ('visiting','Thỉnh giảng')]` |
| `employment_status` | `fields.Selection` | `True` | `True` | — | `'active'` | *(Tất cả)* | `copy=False`: `active`, `on_leave`, `retired`, `resigned` |
| `work_email` | `fields.Char` | `False` | `True` | — | — | *(Tất cả)* | Email công tác trường (`trim=True`) |
| `work_phone` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | Điện thoại công tác (`trim=True`) |
| `office_room` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | Phòng làm việc / văn phòng bộ môn |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | *(Tất cả)* | Cờ lưu trữ |
| `national_id` | `fields.Char` | `False` | `False` | — | — | `academic_office,lecturer` | **PII**: Số CCCD/CMND (`trim=True`) |
| `date_of_birth` | `fields.Date` | `False` | `False` | — | `False` | `academic_office,lecturer` | **PII**: Ngày sinh |
| `gender` | `fields.Selection` | `False` | `False` | — | `False` | `academic_office,lecturer` | **PII**: `[('male','Nam'), ('female','Nữ'), ('other','Khác')]` |
| `personal_phone` | `fields.Char` | `False` | `False` | — | — | `academic_office,lecturer` | **PII**: Số điện thoại cá nhân |
| `personal_email` | `fields.Char` | `False` | `False` | — | — | `academic_office,lecturer` | **PII**: Email cá nhân |
| `address` | `fields.Char` | `False` | `False` | — | — | `academic_office,lecturer` | **PII**: Địa chỉ cư trú cá nhân |
| `note` | `fields.Text` | `False` | `False` | — | — | `academic_office` | Ghi chú nội bộ Phòng Đào tạo |

### 3.3. Mở rộng `tbu.admin.class` (`_inherit = 'tbu.admin.class'`)

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `groups` | Mô tả |
|---|---|---|---|---|---|---|
| `advisor_id` | `fields.Many2one('tbu.lecturer')` | `False` | `True` | `'restrict'` | `sys_admin,academic_office,faculty_leader` | Giảng viên cố vấn học tập (`domain="[('faculty_id','=',faculty_id),('active','=',True)]"`) |
| `student_ids` | `fields.One2many('tbu.student', 'admin_class_id')` | `False` | — | — | `sys_admin,academic_office,faculty_leader` | Danh sách sinh viên thuộc lớp hành chính |
| `student_count` | `fields.Integer` | `False` | — | — | `sys_admin,academic_office,faculty_leader` | `compute='_compute_student_count'`, `store=False` (đếm qua `_read_group`) |

### 3.4. Mở rộng `res.users` (`_inherit = 'res.users'`)
- **Không** gắn `user_writeable=True` trên bất kỳ trường mới nào (kế thừa bảo vệ `res.users._has_field_access()` từ `base`).
- Bổ sung:
  - `tbu_student_ids`: `fields.One2many('tbu.student', 'user_id', string='Hồ sơ Sinh viên', groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_student')`
  - `tbu_lecturer_ids`: `fields.One2many('tbu.lecturer', 'user_id', string='Hồ sơ Giảng viên', groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_lecturer')`
  - `tbu_student_id`: `fields.Many2one('tbu.student', compute='_compute_tbu_profiles', compute_sudo=False)` (bản ghi SV active gắn với user)
  - `tbu_lecturer_id`: `fields.Many2one('tbu.lecturer', compute='_compute_tbu_profiles', compute_sudo=False)` (bản ghi GV active gắn với user)
  - Helper `_get_tbu_student(self)` & `_get_tbu_lecturer(self)`: chỉ đọc qua ORM của `self.env` (không `.sudo()`), trả về bản ghi tương ứng hoặc recordset rỗng.

### 3.5. Wizard Cấp Tài khoản Portal Sandbox: `tbu.portal.account.wizard` (`TransientModel`)
- **Bảng:** `tbu_portal_account_wizard` | **`_description`:** `Wizard Cấp tài khoản Portal (Sandbox)`

| Field | Kiểu Odoo | `required` | `default` | Mô tả |
|---|---|---|---|---|
| `target_type` | `fields.Selection` | `True` | `'student'` | `[('student','Sinh viên'), ('lecturer','Giảng viên')]` |
| `student_id` | `fields.Many2one('tbu.student')` | `False` | `False` | `domain="[('user_id','=',False),('active','=',True)]"` |
| `lecturer_id` | `fields.Many2one('tbu.lecturer')` | `False` | `False` | `domain="[('user_id','=',False),('active','=',True)]"` |
| `login` | `fields.Char` | `True` | — | Tên đăng nhập Portal (`trim=True`, tự gợi ý từ `school_email`/`work_email` hoặc mã SV/GV viết thường) |
| `portal_email` | `fields.Char` | `True` | — | Email tài khoản Portal (`trim=True`, tự gợi ý từ `school_email`/`work_email`; **KHÔNG** lấy `personal_email`) |
| `sandbox_mode` | `fields.Boolean` | `False` | `True` | Mặc định `True`: tạo tài khoản không gửi email SMTP thật |
| `initial_password` | `fields.Char` | `False` | `False` | Mật khẩu tạm trong chế độ Sandbox (không lưu lại sau khi tạo user; để trống sẽ sinh ngẫu nhiên `secrets.token_urlsafe(12)`) |
| `state` | `fields.Selection` | `True` | `'draft'` | `[('draft','Chuẩn bị'), ('done','Đã cấp tài khoản')]`, `readonly=True` |
| `created_user_id` | `fields.Many2one('res.users')` | `False` | `False` | Tài khoản vừa tạo (`readonly=True`) |
| `result_message` | `fields.Text` | `False` | — | Thông báo kết quả sandbox (`readonly=True`) |

---

## 4. Ràng buộc Dữ liệu & Logic Kiểm tra

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)

Tuân thủ Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` — tên bắt đầu bằng `_` và không kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Loại (`table_objects.py`) | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|---|
| `tbu.student` | `_student_code_lower_uniq` | `models.UniqueIndex` | `'(LOWER(student_code))'` | `'Mã sinh viên đã tồn tại (không phân biệt chữ hoa/thường).'` |
| `tbu.student` | `_partner_uniq` | `models.UniqueIndex` | `'(partner_id) WHERE partner_id IS NOT NULL'` | `'Mỗi đối tác (res.partner) chỉ được liên kết tối đa một hồ sơ sinh viên.'` |
| `tbu.student` | `_user_uniq` | `models.UniqueIndex` | `'(user_id) WHERE user_id IS NOT NULL'` | `'Mỗi tài khoản người dùng chỉ được gắn tối đa một hồ sơ sinh viên.'` |
| `tbu.student` | `_national_id_uniq` | `models.UniqueIndex` | `"(LOWER(TRIM(national_id))) WHERE national_id IS NOT NULL AND TRIM(national_id) <> ''"` | `'Số CCCD/CMND đã tồn tại trên một hồ sơ sinh viên khác.'` |
| `tbu.student` | `_faculty_major_lookup_idx` | `models.Index` | `'(faculty_id, major_id, cohort_id, academic_status)'` | *(Index tối ưu lọc theo Khoa/Ngành/Khóa/Trạng thái)* |
| `tbu.lecturer` | `_lecturer_code_lower_uniq` | `models.UniqueIndex` | `'(LOWER(lecturer_code))'` | `'Mã giảng viên đã tồn tại (không phân biệt chữ hoa/thường).'` |
| `tbu.lecturer` | `_employee_uniq` | `models.UniqueIndex` | `'(employee_id) WHERE employee_id IS NOT NULL'` | `'Mỗi hồ sơ nhân sự (hr.employee) chỉ được gắn tối đa một giảng viên.'` |
| `tbu.lecturer` | `_user_uniq` | `models.UniqueIndex` | `'(user_id) WHERE user_id IS NOT NULL'` | `'Mỗi tài khoản người dùng chỉ được gắn tối đa một hồ sơ giảng viên.'` |
| `tbu.lecturer` | `_national_id_uniq` | `models.UniqueIndex` | `"(LOWER(TRIM(national_id))) WHERE national_id IS NOT NULL AND TRIM(national_id) <> ''"` | `'Số CCCD/CMND đã tồn tại trên một hồ sơ giảng viên khác.'` |
| `tbu.lecturer` | `_faculty_dept_status_idx` | `models.Index` | `'(faculty_id, department_id, employment_status)'` | *(Index tối ưu lọc giảng viên theo Khoa/Bộ môn)* |

### 4.2. Ràng buộc mức ORM (`@api.constrains`), Bảo vệ Field & `@api.ondelete`

1. **Chuẩn mã định danh & định dạng PII (`tbu.student`, `tbu.lecturer`):**
   - `@api.constrains('student_code')` / `@api.constrains('lecturer_code')`: kiểm tra không rỗng, khớp regex `^[A-Za-z0-9_.-]+$`.
   - `@api.constrains('national_id')`: nếu có giá trị (sau `strip()`), phải khớp `^\d{9}(\d{3})?$` (CMND 9 số hoặc CCCD 12 số).
   - `@api.constrains('date_of_birth', 'admission_date')` trên `tbu.student` (và `'date_of_birth'` trên `tbu.lecturer`): `date_of_birth` phải trong khoảng `[1900-01-01, today)`; trên SV nếu có cả 2 thì `admission_date > date_of_birth`.
2. **Nhất quán Danh mục trên `tbu.student`:**
   - `@api.constrains('admin_class_id', 'major_id', 'cohort_id')`: nếu `admin_class_id` được gán, bắt buộc `admin_class_id.major_id == major_id` và `admin_class_id.cohort_id == cohort_id` (`ValidationError`).
   - Chặn sửa trực tiếp `faculty_id` trong `_has_field_access(self, field, operation)` (`if field.name == 'faculty_id' and operation == 'write': return False`).
3. **Nhất quán Danh mục trên `tbu.lecturer` & `tbu.admin.class`:**
   - `tbu.lecturer`: `@api.constrains('faculty_id', 'department_id')`: nếu `department_id` được gán thì `department_id.faculty_id == faculty_id`.
   - `tbu.admin.class`: `@api.constrains('advisor_id', 'faculty_id')`: nếu `advisor_id` được gán thì `advisor_id.faculty_id == faculty_id` và `advisor_id.active` là `True`.
4. **Cách ly User Portal / Internal & Chặn Giao chéo SV ↔ GV ↔ HR:**
   - Trên `res.users`: `@api.constrains('group_ids')` kiểm tra một user **không thể** thuộc đồng thời `tbu_base.group_tbu_student` và `tbu_base.group_tbu_lecturer` (`ValidationError`).
   - Trên `tbu.student`: `@api.constrains('user_id', 'partner_id')`:
     - Nếu `user_id` được gán: phải thỏa `user_id.share is True` (`_is_portal()`), thuộc `tbu_base.group_tbu_student`, không thuộc `tbu_base.group_tbu_lecturer`, `user_id.partner_id == partner_id`, và `tbu.lecturer` không tồn tại bản ghi nào có `user_id == rec.user_id`.
     - Nếu `partner_id` được gán: `not partner_id.is_company`, không gắn trùng với `tbu.lecturer.user_id.partner_id`, và `partner_id.user_ids` không chứa Internal user (`not u.share`).
   - Trên `tbu.lecturer`: `@api.constrains('user_id', 'employee_id')`:
     - Nếu `user_id` được gán: phải thỏa `user_id.share is True` (`_is_portal()`), thuộc `tbu_base.group_tbu_lecturer`, không thuộc `tbu_base.group_tbu_student`, và `tbu.student` không tồn tại bản ghi nào có `user_id == rec.user_id`.
     - Nếu `employee_id` được gán và `employee_id.user_id` tồn tại: bắt buộc `employee_id.user_id.share is False` (Internal) và `employee_id.user_id != rec.user_id`.
5. **Tạo & Đồng bộ `res.partner` tối giản trong `tbu.student` (xử lý `.sudo()` có kiểm soát):**
   - Trong `create(vals_list)`: ORM đã xác thực quyền `create` trên `tbu.student`. Nếu `partner_id` không được truyền vào, gọi `self.env['res.partner'].sudo().create({'name': vals['name'], 'ref': vals['student_code'], 'is_company': False, 'active': vals.get('active', True)})` — **chỉ 4 trường hành chính tối thiểu, không chép bất kỳ PII nào**.
   - Trong `write(vals)`: chặn xóa trắng `partner_id` (`partner_id=False`). Nếu `name`, `student_code`, hoặc `active` thay đổi, đồng bộ `name`/`ref`/`active` sang `partner_id` tương ứng (bằng `.sudo()` sau khi `check_access('write')` đã qua và không chạm trường nào khác).
6. **Cơ chế An toàn cho `tbu.portal.account.wizard.action_provision_portal_account()`:**
   - **Lý do kỹ thuật `.sudo()`:** `base/security/ir.access.csv` giới hạn `create` trên `res.users` cho `base.group_erp_manager`; không được cấp nhóm này cho `Phòng Đào tạo` để tránh leo thang thành `Admin kỹ thuật`.
   - **Kiểm tra quyền trước khi `.sudo()`:**
     1. `self.check_access('write')` và xác nhận `self.env.user` thuộc `tbu_base.group_tbu_academic_office` hoặc `tbu_base.group_tbu_sys_admin` (nếu không -> `AccessError`).
     2. Xác nhận người gọi có quyền `write` trên chính hồ sơ mục tiêu (`target.check_access('write')`).
     3. Kiểm tra `target.active is True` và `not target.user_id`.
     4. Kiểm tra `res.users.with_context(active_test=False).sudo()` xem `login` hoặc `email` đã tồn tại chưa: nếu user trùng là Internal (`not u.share`) hoặc đã gắn hồ sơ khác -> **raise `UserError`**, tuyệt đối không ghi đè/hạ cấp Internal user.
     5. Tạo user Portal bằng `ResUsers.with_context(no_reset_password=True, mail_create_nosubscribe=True, mail_notrack=True).sudo()._create_user_from_template(...)` (gắn `partner_id = target.partner_id.id` cho SV, hoặc tạo partner mới tối giản cho GV — tuyệt đối không dùng lại `hr.employee.work_contact_id` của Internal user). Ép `group_ids = [Command.set([target_group.id])]` theo white-list cứng (`group_tbu_student` hoặc `group_tbu_lecturer`).
     6. Khi `sandbox_mode=True`: không gọi `send_mail()` / `action_reset_password()`, đặt mật khẩu tạm trực tiếp trên `user.sudo().password` rồi xóa trắng `initial_password` trên bản ghi wizard.
     7. Gán `target.user_id = user` bằng quyền người gọi (KHÔNG `.sudo()`).
7. **Bảo vệ xóa (`@api.ondelete(at_uninstall=False)`):**
   - `tbu.student`: cấm `unlink()` nếu `rec.user_id` đã tồn tại hoặc `rec.academic_status != 'studying'` (`UserError`, yêu cầu dùng Lưu trữ / `active=False`).
   - `tbu.lecturer`: cấm `unlink()` nếu `rec.user_id`, `rec.employee_id` đã tồn tại hoặc đang được gán làm `advisor_id` của bất kỳ `tbu.admin.class` nào (`UserError`, yêu cầu dùng Lưu trữ).

---

## 5. State Machine / Vòng đời

### 5.1. Vòng đời Học vụ Sinh viên (`tbu.student.academic_status`)

```mermaid
stateDiagram-v2
    [*] --> studying : Tạo mới (Đang học)
    studying --> reserved : action_reserve()\n[Phòng Đào tạo]
    studying --> suspended : action_suspend()\n[Phòng Đào tạo]
    studying --> graduated : action_graduate()\n[Phòng Đào tạo]
    studying --> dropped : action_drop_out()\n[Phòng Đào tạo]
    reserved --> studying : action_resume()\n[Phòng Đào tạo]
    reserved --> dropped : action_drop_out()\n[Phòng Đào tạo]
    suspended --> studying : action_resume()\n[Phòng Đào tạo]
    suspended --> dropped : action_drop_out()\n[Phòng Đào tạo]
    graduated --> [*] : Trạng thái kết thúc
    dropped --> [*] : Trạng thái kết thúc
```

### 5.2. Vòng đời Công tác Giảng viên (`tbu.lecturer.employment_status`)

```mermaid
stateDiagram-v2
    [*] --> active : Tạo mới (Đang công tác)
    active --> on_leave : action_set_on_leave()\n[Phòng Đào tạo]
    on_leave --> active : action_activate()\n[Phòng Đào tạo]
    active --> retired : action_retire()\n[Phòng Đào tạo]
    active --> resigned : action_resign()\n[Phòng Đào tạo]
    on_leave --> retired : action_retire()\n[Phòng Đào tạo]
    on_leave --> resigned : action_resign()\n[Phòng Đào tạo]
    retired --> [*] : Trạng thái kết thúc
    resigned --> [*] : Trạng thái kết thúc
```

- **Chặn chuyển trạng thái trái phép:**
  - Mọi phương thức chuyển trạng thái kiểm tra quyền `self.check_access('write')` + thuộc `tbu_base.group_tbu_academic_office` và kiểm tra trạng thái nguồn hợp lệ (`UserError` nếu sai).
  - Ghi đè `write()` trên cả `tbu.student` và `tbu.lecturer`: nếu `academic_status` / `employment_status` nằm trong `vals`, kiểm tra cặp `(old_state, new_state)` nằm trong bảng chuyển hợp lệ (không cho chuyển từ `graduated`/`dropped` hoặc `retired`/`resigned` sang trạng thái khác).

---

## 6. Ma trận Phân quyền 6 Vai trò, Bảo vệ PII & `security/ir.access.csv` (Odoo 20.0, ADR-006)

### 6.1. Bảng Ma trận Quyền (Model × 6 Vai trò + Default-Deny)

| Model | `Phòng Đào tạo` | `Admin kỹ thuật` | `Lãnh đạo Khoa` | `Kế toán` | `Giảng viên` (Portal) | `Sinh viên` (Portal) | `base.group_user` / `portal` thuần |
|---|---|---|---|---|---|---|---|
| `tbu.student` | `crud` (Toàn bộ + PII) | `r` (Toàn bộ, **ẩn PII**) | `r` (`faculty_id in user.tbu_faculty_ids`, **ẩn PII**) | `r` (Toàn bộ, chỉ trường học phí tối thiểu; **ẩn `admin_class_id`, `user_id`, PII**) | **Cấm** | `r` (`user_id = user.id`, gồm PII của chính mình) | **Cấm** |
| `tbu.lecturer` | `crud` (Toàn bộ + PII) | `r` (Toàn bộ, **ẩn PII**) | `r` (`faculty_id in user.tbu_faculty_ids`, **ẩn PII & `employee_id`**) | **Cấm hoàn toàn** | `r` (`user_id = user.id`, gồm PII của chính mình) | **Cấm** | **Cấm** |
| `tbu.portal.account.wizard` | `crud` (`create_uid = user.id`) + Restriction | `crud` (`create_uid = user.id`) + Restriction | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** |
| `hr.employee` *(mở rộng tối thiểu)* | `r` *(chỉ đọc cơ bản; HR PII đã bị `hr.group_hr_user` khóa)* | `r` *(đã có từ `base.group_system`)* | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** |

### 6.2. Nội dung `security/ir.access.csv` (Chuẩn 6 cột Odoo 20.0)

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_student_academic_office,tbu.student academic_office,tbu.student,tbu_base.group_tbu_academic_office,crud,
access_tbu_student_sys_admin,tbu.student sys_admin read,tbu.student,tbu_base.group_tbu_sys_admin,r,
access_tbu_student_faculty_leader,tbu.student faculty_leader read own,tbu.student,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_student_accountant,tbu.student accountant read billing,tbu.student,tbu_base.group_tbu_accountant,r,
access_tbu_student_portal_self,tbu.student student read own,tbu.student,tbu_base.group_tbu_student,r,"[('user_id', '=', user.id)]"
access_tbu_lecturer_academic_office,tbu.lecturer academic_office,tbu.lecturer,tbu_base.group_tbu_academic_office,crud,
access_tbu_lecturer_sys_admin,tbu.lecturer sys_admin read,tbu.lecturer,tbu_base.group_tbu_sys_admin,r,
access_tbu_lecturer_faculty_leader,tbu.lecturer faculty_leader read own,tbu.lecturer,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_lecturer_portal_self,tbu.lecturer lecturer read own,tbu.lecturer,tbu_base.group_tbu_lecturer,r,"[('user_id', '=', user.id)]"
access_tbu_portal_account_wizard_academic_office,tbu.portal.account.wizard academic_office,tbu.portal.account.wizard,tbu_base.group_tbu_academic_office,crud,"[('create_uid', '=', user.id)]"
access_tbu_portal_account_wizard_sys_admin,tbu.portal.account.wizard sys_admin,tbu.portal.account.wizard,tbu_base.group_tbu_sys_admin,crud,"[('create_uid', '=', user.id)]"
access_tbu_portal_account_wizard_owner_restriction,tbu.portal.account.wizard owner restriction,tbu.portal.account.wizard,,crud,"[('create_uid', '=', user.id)]"
access_hr_employee_tbu_academic_office,hr.employee tbu_academic_office read,hr.employee,tbu_base.group_tbu_academic_office,r,
```

---

## 7. Danh sách View/Menu Dự kiến (A3) & Kịch bản Kiểm thử Bắt buộc (A4)

### 7.1. Danh sách View & Menu Dự kiến cho A3

Tuân thủ 100% chuẩn XML Odoo 20.0 (dùng `<list>`, biểu thức Python trực tiếp cho `invisible`/`readonly`/`required`; tuyệt đối không dùng `<tree>`, `attrs`, `states`):

1. **Menu (`views/tbu_people_menus.xml`):**
   - `menu_tbu_people_root` (`name="Hồ sơ Nhân sự & Sinh viên"`, `parent="tbu_base.menu_tbu_root"`, `sequence="40"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`)
     - `menu_tbu_student` (`sequence="10"`, `action="action_tbu_student"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`)
     - `menu_tbu_lecturer` (`sequence="20"`, `action="action_tbu_lecturer"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"`)
     - `menu_tbu_portal_account_wizard` (`name="Cấp tài khoản Portal (Sandbox)"`, `sequence="90"`, `action="action_tbu_portal_account_wizard"`, `groups="tbu_base.group_tbu_academic_office,tbu_base.group_tbu_sys_admin"`)
2. **Views (`views/tbu_student_views.xml`, `views/tbu_lecturer_views.xml`, `views/tbu_admin_class_views.xml`, `views/tbu_portal_account_wizard_views.xml`):**
   - `tbu.student`:
     - `<list>`: `student_code`, `name`, `cohort_id`, `major_id`, `faculty_id`, `admin_class_id`, `academic_status` (`widget="badge"`), `user_id` (`optional="hide"`).
     - `<form>`: `<header>` với các nút chuyển trạng thái (`action_reserve`, `action_suspend`, `action_resume`, `action_graduate`, `action_drop_out`, `groups="tbu_base.group_tbu_academic_office"`), nút `Cấp tài khoản Portal` (mở wizard với `default_target_type='student'`, `default_student_id=id`, `invisible="user_id or not active"`, `groups="tbu_base.group_tbu_academic_office,tbu_base.group_tbu_sys_admin"`), `statusbar` `academic_status`; `<sheet>` chia 2 tab: tab `Thông tin Học vụ & Liên kết` và tab `Thông tin Cá nhân (PII)` (gắn `groups="tbu_base.group_tbu_academic_office,tbu_base.group_tbu_student"`).
     - `<search>`: tìm `student_code`/`name`/`school_email`, filter `Đang học`, `Đã tốt nghiệp`, `Đã lưu trữ`, group by `cohort_id`, `faculty_id`, `major_id`, `academic_status`.
   - `tbu.lecturer`:
     - `<list>`: `lecturer_code`, `name`, `academic_title`, `degree`, `faculty_id`, `department_id`, `lecturer_type`, `employment_status` (`widget="badge"`).
     - `<form>`: `<header>` với các nút trạng thái (`action_set_on_leave`, `action_activate`, `action_retire`, `action_resign`, `groups="tbu_base.group_tbu_academic_office"`), nút `Cấp tài khoản Portal` (`invisible="user_id or not active"`, `groups="tbu_base.group_tbu_academic_office,tbu_base.group_tbu_sys_admin"`), `statusbar` `employment_status`; `<sheet>` gồm tab `Công tác & Nhân sự` (`employee_id` gắn `groups="hr.group_hr_user,tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`) và tab `Thông tin Cá nhân (PII)` (`groups="tbu_base.group_tbu_academic_office,tbu_base.group_tbu_lecturer"`).
     - `<search>`: tìm `lecturer_code`/`name`/`work_email`, filter `Đang công tác`, `Cơ hữu`, `Thỉnh giảng`, group by `faculty_id`, `department_id`, `degree`, `employment_status`.
   - `tbu.admin.class` (inherit `tbu_catalog.view_tbu_admin_class_list` & `tbu_catalog.view_tbu_admin_class_form`):
     - Thêm `advisor_id`, `student_count` vào `<list>` và `<form>`, thêm `<notebook><page string="Danh sách Sinh viên">` hiển thị `student_ids` (`readonly="1"`).
   - `tbu.portal.account.wizard`: `<form>` modal (`target="new"`) với `target_type`, `student_id` (`invisible="target_type != 'student'"`, `required="target_type == 'student'"`), `lecturer_id` (`invisible="target_type != 'lecturer'"`, `required="target_type == 'lecturer'"`), `login`, `portal_email`, `sandbox_mode`, `initial_password` (`password="True"`, `invisible="not sandbox_mode"`), khối kết quả `invisible="state != 'done'"`.

### 7.2. Kịch bản Kiểm thử Bắt buộc cho A4 (`tests/`)

Chạy độc lập qua `scripts/run_test.ps1 -Module tbu_people` ở cả `-Mode install` và `-Mode upgrade` trên DB `tbu_test_*` (`test count > 0`, `0 failed, 0 error(s)`):

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-PPL-01` | CRUD, tính duy nhất mã/CCCD & tự sinh `res.partner` tối giản | Tạo `tbu.student` và `tbu.lecturer` hợp lệ; kiểm chứng trùng `student_code`/`lecturer_code` khác hoa/thường bị chặn (`IntegrityError`); trùng `national_id` bị chặn; `national_id` sai định dạng / `date_of_birth` không hợp lệ bị chặn (`ValidationError`); xác nhận `student.partner_id` tự tạo không chứa PII. |
| `TC-PPL-02` | Nhất quán Khoa – Bộ môn – Khóa – Ngành – Lớp & Mở rộng `tbu.admin.class` | SV có `admin_class_id` lệch `major_id` hoặc `cohort_id` -> `ValidationError`; `faculty_id` tự đồng bộ từ `major_id` và chặn ghi trực tiếp (`AccessError`); GV có `department_id` khác `faculty_id` -> `ValidationError`; `tbu.admin.class.advisor_id` khác Khoa -> `ValidationError`; `student_count` tính đúng. |
| `TC-PPL-03` | Liên kết `hr.employee` + Portal User trên `tbu.lecturer` & Chặn `disjoint_ids`/giao chéo | Gắn `employee_id` (có `hr.employee.user_id` là Internal user `share=False`) đồng thời gắn `tbu.lecturer.user_id` (Portal `group_tbu_lecturer`, `share=True`) -> thành công, `hr.employee.user_id` không bị ghi đè; chặn gắn 1 `user_id` cho 2 SV / 2 GV / vừa SV vừa GV; chặn gán đồng thời `group_tbu_student` + `group_tbu_lecturer`; chặn gắn Internal user vào `student.user_id`/`lecturer.user_id`. |
| `TC-PPL-04` | State Machine học vụ/công tác & Bảo vệ `@api.ondelete` | Chuyển trạng thái hợp lệ (`studying -> reserved -> studying -> graduated`, `active -> on_leave -> active -> retired`), chặn chuyển ngược từ `graduated`/`dropped`/`retired`/`resigned` (`UserError`), chặn vai trò ngoài `Phòng Đào tạo`; chặn `unlink()` SV đã có `user_id` hoặc khác `studying`, chặn `unlink()` GV có `user_id`/`employee_id` hoặc đang làm `advisor_id`. |
| `TC-PPL-05` | Wizard cấp tài khoản Portal chế độ Sandbox (`sandbox_mode=True`) | `Phòng Đào tạo` chạy wizard cấp cho SV và GV ở `sandbox_mode=True` -> sinh `res.users` (`share=True`), đúng nhóm `group_tbu_student` / `group_tbu_lecturer`, `student.user_id.partner_id == student.partner_id`, **0 email SMTP nào được gửi** (`mock_mail_gateway` / kiểm tra `mail.mail`), và không thể chạy lại nếu đã có `user_id`. |
| `TC-PPL-06` | Wizard Portal: Chống ghi đè Internal user & Bảo vệ `.sudo()` | Nhập `login`/`portal_email` trùng Internal user (`Lãnh đạo Khoa`/`Admin`) -> raise `UserError`, không biến Internal user thành Portal user; chặn `Lãnh đạo Khoa`, `Kế toán`, `Giảng viên`, `Sinh viên`, và `Phòng Đào tạo` khác (owner restriction) mở/chạy wizard (`AccessError`). |
| `TC-PPL-07` | Bảo vệ PII cấp Field & Chống rò rỉ qua `res.partner` / `search()` | `Kế toán`, `Lãnh đạo Khoa`, `Admin kỹ thuật` bị `AccessError` khi `read(['national_id'])`, `read(['date_of_birth'])`, `read(['personal_phone'])`, `read(['permanent_address'])`, `search([('national_id', '=', ...)])` trên SV/GV; xác nhận `student.partner_id` và `student.user_id` không lưu `national_id`/`date_of_birth`/`personal_email`/`personal_phone`/`permanent_address`. |
| `TC-PPL-08` | Ma trận phân quyền `.with_user()` (8 hồ sơ) & Cô lập ngang Khoa | `Phòng Đào tạo` có `crud` SV/GV và `r` tối thiểu `hr.employee` (nhưng bị `AccessError` khi đọc field HR `groups="hr.group_hr_user"` như `birthday`, `bank_account_ids` và khi ghi `hr.employee`); `Lãnh đạo Khoa` chỉ đọc SV/GV Khoa mình, bị `AccessError` Khoa khác & `hr.employee`; `Kế toán` đọc được trường học phí SV, bị `AccessError` trên `admin_class_id`/PII và **chặn hoàn toàn `tbu.lecturer`**; `base.group_user` thuần & `base.group_portal` thuần bị `AccessError` toàn bộ. |
| `TC-PPL-09` | Cô lập Portal (`Sinh viên` / `Giảng viên`) & Chống leo thang `res.users` | `Sinh viên A` chỉ đọc được chính mình (kể cả qua `cohort_name`/`major_name`), bị `AccessError` khi đọc/tìm `Sinh viên B`, ghi SV, hoặc đọc GV; `Giảng viên A` chỉ đọc được chính mình, bị `AccessError` khi đọc `Giảng viên B` hoặc `tbu.student`; Portal user và `Lãnh đạo Khoa` không thể tự sửa `tbu_student_ids`/`tbu_lecturer_ids`/`group_ids` trên `res.users`. |
| `TC-PPL-10` | Kiểm tra View Odoo 20.0 (`get_views`) & Regression `install`/`upgrade` | Toàn bộ view không dùng `<tree>`/`attrs`/`states`; `get_views` tải sạch dưới từng vai trò (bao gồm `Kế toán` mở view `tbu.student`, `Admin` mở `tbu.student`/`tbu.lecturer`, `Lãnh đạo Khoa` mở `tbu.admin.class`); toàn bộ test suite đạt PASS qua `run_test.ps1` ở cả `install` và `upgrade`. |
