# Đặc tả Kỹ thuật Module `tbu_catalog` (P02 — Danh mục Đào tạo TBU-UIS)

- **Mã hạng mục:** `P02` (`Release 1`)
- **Tên kỹ thuật module:** `tbu_catalog`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_catalog\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P01 (tbu_base)` — đã xác nhận `DONE` trong `docs/TASKS.md`
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/orm/models_transient.py` (`TransientModel`, `_transient_vacuum`)
  - `server/odoo/orm/fields_binary.py` (`fields.Binary(attachment=False)`)
  - `server/odoo/orm/fields_relational.py` (`ondelete='restrict'` / `'cascade'`, quan hệ giữa `TransientModel` và `Model`)
  - `server/odoo/orm/decorators.py` (`@api.ondelete(at_uninstall=False)`, `@api.constrains`)
  - `server/odoo/sql_db.py` (`Savepoint`, `_FlushingSavepoint` cho `cr.savepoint()`)
  - `server/odoo/addons/base_import/models/base_import.py` (pattern `import_savepoint.close(rollback=dryrun)`)
  - `server/odoo/addons/base/models/ir_access.py` & `server/odoo/addons/base/security/ir.access.csv` (chuẩn 6 cột, domain với `user`, `restriction` khi `group_id/id` trống)
  - `server/odoo/addons/base/models/res_users.py` & `server/odoo/addons/base/views/res_users_views.xml` (`_has_field_access`, `user_writeable`, `_get_invalidation_fields`, `invalidate_access_cache()`)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Không vòng phụ thuộc)

```mermaid
flowchart LR
  TB["tbu_base (P01 - DONE)"] --> TC["tbu_catalog (P02)"]
  TC --> TK["tbu_curriculum (P03)"]
  TC --> TP["tbu_people (P04)"]
```

- **`depends` trong `__manifest__.py`:** `['tbu_base']`
  - `tbu_base` đã phụ thuộc `['base']` và cung cấp menu gốc `tbu_base.menu_tbu_root`, nhóm quyền 6 vai trò (`tbu_base.group_tbu_*`) và `tbu.system.parameter`.
  - Không phụ thuộc `hr`, `portal`, `mail`, hay `account` ở `tbu_catalog` để giữ DAG sạch sẽ và tối giản.
- **`application` trong `__manifest__.py`:** `False`
  - **Lý do:** Toàn bộ 10 module `tbu_*` dùng chung một root menu thống nhất (`tbu_base.menu_tbu_root`, tên `TBU-UIS`) để không phân mảnh App Switcher. `tbu_catalog` là module danh mục nền tảng gắn trực tiếp các submenu nghiệp vụ dưới `tbu_base.menu_tbu_root`.

### 1.2. Phạm vi Chức năng của `tbu_catalog`
Quản lý 9 thực thể danh mục đào tạo cốt lõi, mở rộng phân quyền theo Khoa trên `res.users` và 01 Wizard Import CSV có `dry-run`:
1. **Khoa (`tbu.faculty`)**: Đơn vị chuyên môn cấp Khoa.
2. **Bộ môn (`tbu.department`)**: Đơn vị chuyên môn trực thuộc Khoa.
3. **Ngành đào tạo (`tbu.major`)**: Ngành/chuyên ngành thuộc Khoa (và tùy chọn gắn Bộ môn).
4. **Khóa tuyển sinh (`tbu.cohort`)**: Khóa sinh viên theo năm nhập học.
5. **Lớp hành chính (`tbu.admin.class`)**: Lớp biên chế theo Khóa + Ngành (tự đồng bộ `faculty_id` từ Ngành).
6. **Năm học (`tbu.academic.year`)**: Chu kỳ năm học có ngày bắt đầu/kết thúc, vòng đời `draft -> open -> closed` và cờ năm học hiện hành.
7. **Học kỳ (`tbu.semester`)**: Học kỳ trực thuộc Năm học, chống chồng lấn thời gian và đảm bảo duy nhất 01 học kỳ hiện hành.
8. **Phòng học (`tbu.room`)**: Phòng học/giảng đường/phòng máy kèm sức chứa và loại phòng.
9. **Khung tiết học (`tbu.time.slot`)**: Chuẩn hóa tiết học (số thứ tự tiết, buổi, giờ bắt đầu/kết thúc) không chồng lấn khung giờ.
10. **Mở rộng `res.users` (`tbu_faculty_ids`)**: Gắn phạm vi Khoa phụ trách cho nhóm `Lãnh đạo Khoa` (`tbu_base.group_tbu_faculty_leader`), phục vụ cô lập ngang qua `ir.access` ngay tại `tbu_catalog` và tái sử dụng cho `P03`–`P08` (đúng ghi chú mục 1.3 của `docs/specs/tbu_base.md` và mục 3 của `docs/DECISIONS.md`).
11. **Wizard Import CSV có chế độ `dry-run` (`tbu.catalog.import.wizard` & `tbu.catalog.import.line`)**: Kiểm tra schema, khóa ngoại (tra cứu theo `code`), kiểu dữ liệu và ràng buộc DB trong PostgreSQL `savepoint`; hỗ trợ chạy thử (`dry_run=True`, rollback 100% không tạo dữ liệu rác) và xuất báo cáo lỗi chi tiết từng dòng.

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`)
- **KHÔNG** khai báo liên kết tới Giảng viên cố vấn (`tbu.lecturer`) hoặc danh sách Sinh viên (`tbu.student`) trên `tbu.admin.class` (các model này thuộc `P04 — tbu_people`, sẽ `_inherit = 'tbu.admin.class'` để bổ sung sau nhằm giữ sạch DAG).
- **KHÔNG** quản lý Học phần, Chương trình đào tạo, Khối kiến thức, Điều kiện tiên quyết (thuộc `P03 — tbu_curriculum`).
- **KHÔNG** quản lý Lớp học phần, Thời khóa biểu, Đăng ký tín chỉ (thuộc `P06 — tbu_scheduling`, `P07b — tbu_enrollment`).
- **KHÔNG** hard-code quy chế đào tạo (giới hạn tín chỉ, số tuần chuẩn quy chế, thang điểm, đơn giá tín chỉ). Các giá trị mang tính quy chế đặt ở `tbu.system.parameter` hoặc chính sách phiên bản hóa ở module tương ứng.

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    res_users }o--o{ tbu_faculty : "tbu_faculty_res_users_rel"
    tbu_faculty ||--o{ tbu_department : "faculty_id (restrict)"
    tbu_faculty ||--o{ tbu_major : "faculty_id (restrict)"
    tbu_department |o--o{ tbu_major : "department_id (restrict)"
    tbu_major ||--o{ tbu_admin_class : "major_id (restrict)"
    tbu_cohort ||--o{ tbu_admin_class : "cohort_id (restrict)"
    tbu_faculty ||--o{ tbu_admin_class : "faculty_id (related stored)"
    tbu_academic_year ||--o{ tbu_semester : "academic_year_id (restrict)"
    tbu_catalog_import_wizard ||--o{ tbu_catalog_import_line : "wizard_id (cascade)"
    res_users ||--o{ tbu_catalog_import_wizard : "create_uid"

    res_users {
        int id PK
        varchar login
        boolean share
    }

    tbu_faculty {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        varchar short_name
        varchar email
        varchar phone
        varchar office_location
        boolean active
    }

    tbu_department {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int faculty_id FK "NOT NULL"
        boolean active
    }

    tbu_major {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int faculty_id FK "NOT NULL"
        int department_id FK
        varchar degree_level "NOT NULL"
        varchar training_type "NOT NULL"
        float standard_duration_years
        boolean active
    }

    tbu_cohort {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int admission_year "NOT NULL"
        int expected_graduation_year
        boolean active
    }

    tbu_admin_class {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int cohort_id FK "NOT NULL"
        int major_id FK "NOT NULL"
        int faculty_id FK "stored from major"
        int expected_size
        boolean active
    }

    tbu_academic_year {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        date start_date "NOT NULL"
        date end_date "NOT NULL"
        varchar state "NOT NULL"
        boolean is_current "UNIQUE WHERE TRUE"
        boolean active
    }

    tbu_semester {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int academic_year_id FK "NOT NULL"
        int sequence "NOT NULL"
        varchar semester_type "NOT NULL"
        date start_date "NOT NULL"
        date end_date "NOT NULL"
        varchar state "NOT NULL"
        boolean is_current "UNIQUE WHERE TRUE"
        boolean active
    }

    tbu_room {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        varchar building
        int floor
        int capacity "NOT NULL"
        varchar room_type "NOT NULL"
        boolean active
    }

    tbu_time_slot {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int period_number "NOT NULL"
        varchar session "NOT NULL"
        varchar start_time "NOT NULL"
        varchar end_time "NOT NULL"
        int start_minute "store"
        int end_minute "store"
        int duration_minutes "store"
        boolean active
    }

    tbu_catalog_import_wizard {
        int id PK
        varchar target_model "NOT NULL"
        bytea csv_file "NOT NULL"
        varchar filename
        varchar delimiter "NOT NULL"
        boolean dry_run
        boolean update_existing
        varchar state "NOT NULL"
        int total_rows
        int valid_rows
        int created_count
        int updated_count
        int error_count
    }

    tbu_catalog_import_line {
        int id PK
        int wizard_id FK "NOT NULL, cascade"
        int row_number "NOT NULL"
        varchar record_code
        varchar status "NOT NULL"
        varchar action_taken
        text message
        text raw_payload
    }
```

---

## 3. Data Dictionary

> **Quy ước chung cho các bảng danh mục (`tbu.faculty` .. `tbu.time.slot`):**
> - Chuẩn `code`: chỉ gồm chữ cái Latin không dấu, chữ số, dấu gạch dưới `_`, gạch ngang `-`, dấu chấm `.` (regex `^[A-Za-z0-9_.-]+$`), không khoảng trắng; hỗ trợ kiểm tra duy nhất không phân biệt hoa/thường qua PostgreSQL `UniqueIndex('(LOWER(code))')`.
> - Hàm `name_get` / `_compute_display_name` (chuẩn Odoo 20): hiển thị dạng `[code] name` khi tìm kiếm/chọn FK, đồng thời hỗ trợ `_rec_names_search = ['code', 'name']` để gõ mã hoặc tên đều tìm ra bản ghi.

### 3.1. Model `tbu.faculty` (Khoa)
- **Bảng:** `tbu_faculty` | **`_description`:** `Khoa` | **`_rec_name`:** `'name'` | **`_order`:** `'code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã Khoa (vd `CNTT`, `KT`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên Khoa |
| `short_name` | `fields.Char` | `False` | `False` | — | — | `trim=True` | Tên viết tắt hiển thị gọn |
| `email` | `fields.Char` | `False` | `False` | — | — | `trim=True` | Email văn phòng Khoa |
| `phone` | `fields.Char` | `False` | `False` | — | — | `trim=True` | Điện thoại liên hệ Khoa |
| `office_location` | `fields.Char` | `False` | `False` | — | — | `trim=True` | Địa điểm văn phòng Khoa |
| `description` | `fields.Text` | `False` | `False` | — | — | — | Ghi chú / giới thiệu Khoa |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ (Archive) |
| `department_ids` | `fields.One2many('tbu.department', 'faculty_id')` | `False` | — | — | — | — | Danh sách Bộ môn trực thuộc |
| `major_ids` | `fields.One2many('tbu.major', 'faculty_id')` | `False` | — | — | — | — | Danh sách Ngành trực thuộc |
| `admin_class_ids` | `fields.One2many('tbu.admin.class', 'faculty_id')` | `False` | — | — | — | — | Danh sách Lớp hành chính thuộc Khoa |
| `leader_user_ids` | `fields.Many2many('res.users', 'tbu_faculty_res_users_rel', 'faculty_id', 'user_id')` | `False` | — | — | — | — | Tài khoản Lãnh đạo Khoa phụ trách |

### 3.2. Model `tbu.department` (Bộ môn)
- **Bảng:** `tbu_department` | **`_description`:** `Bộ môn` | **`_rec_name`:** `'name'` | **`_order`:** `'faculty_id asc, code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã Bộ môn (vd `CNPM`, `HTTT`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên Bộ môn |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `True` | `True` | `'restrict'` | — | — | Khoa chủ quản |
| `description` | `fields.Text` | `False` | `False` | — | — | — | Mô tả chuyên môn |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |

### 3.3. Model `tbu.major` (Ngành đào tạo)
- **Bảng:** `tbu_major` | **`_description`:** `Ngành đào tạo` | **`_rec_name`:** `'name'` | **`_order`:** `'code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã Ngành chuẩn Bộ GD&ĐT / nội bộ (vd `7480201`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên Ngành đào tạo |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `True` | `True` | `'restrict'` | — | — | Khoa quản lý Ngành |
| `department_id` | `fields.Many2one('tbu.department')` | `False` | `True` | `'restrict'` | `False` | `domain="[('faculty_id', '=', faculty_id)]"` | Bộ môn phụ trách (nếu có) |
| `degree_level` | `fields.Selection` | `True` | `True` | — | `'bachelor'` | `[('bachelor','Đại học'), ('engineer','Kỹ sư'), ('master','Thạc sĩ'), ('doctor','Tiến sĩ'), ('college','Cao đẳng')]` | Trình độ đào tạo |
| `training_type` | `fields.Selection` | `True` | `True` | — | `'regular'` | `[('regular','Chính quy'), ('in_service','Vừa làm vừa học'), ('bridging','Liên thông'), ('second_degree','Văn bằng 2')]` | Hình thức / Hệ đào tạo |
| `standard_duration_years` | `fields.Float` | `False` | `False` | — | `0.0` | `digits=(4, 1)` | Thời gian đào tạo tham khảo (năm, `>= 0`; không hard-code quy chế) |
| `description` | `fields.Text` | `False` | `False` | — | — | — | Ghi chú ngành đào tạo |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |
| `admin_class_ids` | `fields.One2many('tbu.admin.class', 'major_id')` | `False` | — | — | — | — | Các lớp hành chính của Ngành |

### 3.4. Model `tbu.cohort` (Khóa tuyển sinh)
- **Bảng:** `tbu_cohort` | **`_description`:** `Khóa tuyển sinh` | **`_rec_name`:** `'name'` | **`_order`:** `'admission_year desc, code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã Khóa (vd `K65`, `K2024`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên Khóa (vd `Khóa 65 (2024–2028)`) |
| `admission_year` | `fields.Integer` | `True` | `True` | — | — | — | Năm nhập học (`1950 <= admission_year <= 2100`) |
| `expected_graduation_year` | `fields.Integer` | `False` | `False` | — | `False` | — | Năm tốt nghiệp dự kiến (`>= admission_year` nếu có) |
| `note` | `fields.Text` | `False` | `False` | — | — | — | Ghi chú khóa tuyển sinh |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |
| `admin_class_ids` | `fields.One2many('tbu.admin.class', 'cohort_id')` | `False` | — | — | — | — | Các lớp hành chính thuộc Khóa |

### 3.5. Model `tbu.admin.class` (Lớp hành chính)
- **Bảng:** `tbu_admin_class` | **`_description`:** `Lớp hành chính` | **`_rec_name`:** `'name'` | **`_order`:** `'cohort_id desc, code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã lớp hành chính (vd `CNTT65A`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên lớp hành chính |
| `cohort_id` | `fields.Many2one('tbu.cohort')` | `True` | `True` | `'restrict'` | — | — | Khóa tuyển sinh |
| `major_id` | `fields.Many2one('tbu.major')` | `True` | `True` | `'restrict'` | — | — | Ngành đào tạo |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | — | — | `related='major_id.faculty_id'`, `store=True`, `readonly=True` | Khoa quản lý (đồng bộ từ Ngành để cô lập quyền SQL theo Khoa) |
| `expected_size` | `fields.Integer` | `False` | `False` | — | `0` | — | Sĩ số dự kiến (`>= 0`) |
| `note` | `fields.Text` | `False` | `False` | — | — | — | Ghi chú lớp hành chính |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |

> **Lưu ý DAG:** Không khai báo `advisor_id` (`tbu.lecturer`) hay `student_ids` (`tbu.student`) tại `tbu_catalog`; các trường này sẽ được bổ sung tại `P04 (tbu_people)`.

### 3.6. Model `tbu.academic.year` (Năm học)
- **Bảng:** `tbu_academic_year` | **`_description`:** `Năm học` | **`_rec_name`:** `'name'` | **`_order`:** `'start_date desc, code desc, id desc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã Năm học (vd `2025-2026`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên Năm học (vd `Năm học 2025–2026`) |
| `start_date` | `fields.Date` | `True` | `True` | — | — | — | Ngày bắt đầu năm học |
| `end_date` | `fields.Date` | `True` | `True` | — | — | — | Ngày kết thúc năm học (`> start_date`) |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('open','Đang mở'), ('closed','Đã đóng')]`, `copy=False` | Trạng thái vòng đời Năm học |
| `is_current` | `fields.Boolean` | `False` | `True` | — | `False` | `copy=False` | Đánh dấu Năm học hiện hành (tối đa 1 bản ghi `True`) |
| `semester_ids` | `fields.One2many('tbu.semester', 'academic_year_id')` | `False` | — | — | — | — | Danh sách Học kỳ trong năm học |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |

### 3.7. Model `tbu.semester` (Học kỳ)
- **Bảng:** `tbu_semester` | **`_description`:** `Học kỳ` | **`_rec_name`:** `'name'` | **`_order`:** `'academic_year_id desc, sequence asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã Học kỳ (vd `2025-2026-HK1`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên Học kỳ |
| `academic_year_id` | `fields.Many2one('tbu.academic.year')` | `True` | `True` | `'restrict'` | — | — | Năm học chủ quản |
| `sequence` | `fields.Integer` | `True` | `False` | — | `1` | — | Thứ tự học kỳ trong năm học (`>= 1`, duy nhất theo năm học) |
| `semester_type` | `fields.Selection` | `True` | `True` | — | `'regular'` | `[('regular','Học kỳ chính'), ('summer','Học kỳ hè'), ('extra','Học kỳ phụ')]` | Phân loại học kỳ |
| `start_date` | `fields.Date` | `True` | `True` | — | — | — | Ngày bắt đầu học kỳ |
| `end_date` | `fields.Date` | `True` | `True` | — | — | — | Ngày kết thúc học kỳ (`> start_date`) |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('open','Đang mở'), ('closed','Đã đóng')]`, `copy=False` | Trạng thái vòng đời Học kỳ |
| `is_current` | `fields.Boolean` | `False` | `True` | — | `False` | `copy=False` | Đánh dấu Học kỳ hiện hành (duy nhất toàn trường) |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |

> **Ghi chú không hard-code quy chế:** Không lưu `max_credits`, `min_credits`, hay `tuition_unit_price` trên `tbu.semester` hay `tbu.cohort`. Các tham số quy chế được tra cứu theo phiên bản hiệu lực ở tầng trên.

### 3.8. Model `tbu.room` (Phòng học)
- **Bảng:** `tbu_room` | **`_description`:** `Phòng học` | **`_rec_name`:** `'name'` | **`_order`:** `'building asc, code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã Phòng (vd `A1-301`, `PM-02`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên Phòng học |
| `building` | `fields.Char` | `False` | `True` | — | — | `trim=True` | Tòa nhà / Cơ sở |
| `floor` | `fields.Integer` | `False` | `False` | — | `1` | — | Tầng |
| `capacity` | `fields.Integer` | `True` | `False` | — | `40` | — | Sức chứa tối đa (`> 0`) |
| `room_type` | `fields.Selection` | `True` | `True` | — | `'lecture'` | `[('lecture','Giảng đường lý thuyết'), ('lab','Phòng thực hành / Máy tính'), ('hall','Hội trường'), ('online','Phòng trực tuyến')]` | Loại phòng học |
| `equipment_note` | `fields.Text` | `False` | `False` | — | — | — | Ghi chú trang thiết bị |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |

### 3.9. Model `tbu.time.slot` (Khung tiết học)
- **Bảng:** `tbu_time_slot` | **`_description`:** `Khung tiết học` | **`_rec_name`:** `'name'` | **`_order`:** `'period_number asc, start_minute asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã tiết (vd `TIET_01`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên hiển thị (vd `Tiết 1`) |
| `period_number` | `fields.Integer` | `True` | `True` | — | `1` | — | Số thứ tự tiết (`>= 1`, duy nhất trong các tiết `active=True`) |
| `session` | `fields.Selection` | `True` | `True` | — | `'morning'` | `[('morning','Sáng'), ('afternoon','Chiều'), ('evening','Tối')]` | Buổi học |
| `start_time` | `fields.Char` | `True` | `False` | — | `'07:00'` | `size=5`, `trim=True` | Giờ bắt đầu định dạng `HH:MM` (`00:00`–`23:59`) |
| `end_time` | `fields.Char` | `True` | `False` | — | `'07:50'` | `size=5`, `trim=True` | Giờ kết thúc định dạng `HH:MM` (`00:01`–`24:00`) |
| `start_minute` | `fields.Integer` | `False` | `True` | — | — | `compute='_compute_minutes'`, `store=True` | Số phút từ `00:00` (tránh sai số dấu phẩy động khi so khớp lịch) |
| `end_minute` | `fields.Integer` | `False` | `True` | — | — | `compute='_compute_minutes'`, `store=True` | Số phút kết thúc từ `00:00` (`> start_minute`, `<= 1440`) |
| `duration_minutes` | `fields.Integer` | `False` | `False` | — | — | `compute='_compute_minutes'`, `store=True` | Thời lượng tiết (phút) = `end_minute - start_minute` |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ lưu trữ |

### 3.10. Mở rộng Model lõi: `res.users`
- **Kế thừa:** `_inherit = 'res.users'`
- **Field bổ sung:**
  - `tbu_faculty_ids`: `fields.Many2many('tbu.faculty', 'tbu_faculty_res_users_rel', 'user_id', 'faculty_id', string='Khoa phụ trách')`
  - **Bảo mật bắt buộc:** **KHÔNG** gắn `user_writeable=True` trên `tbu_faculty_ids`. Theo cơ chế `res.users._has_field_access()` tại `server/odoo/addons/base/models/res_users.py`, chỉ user thuộc `base.group_erp_manager` (`tbu_base.group_tbu_sys_admin`) mới có quyền sửa trường này; `Lãnh đạo Khoa` không thể tự sửa `tbu_faculty_ids` của chính mình để leo thang quyền sang Khoa khác.
  - **Cache Invalidation:** Ghi đè `_get_invalidation_fields(self)` để bổ sung `'tbu_faculty_ids'`; đồng thời trong `write(self, vals)` nếu `'tbu_faculty_ids' in vals`, gọi `self.env.transaction.invalidate_access_cache()` trước và sau `super().write(vals)` để cập nhật ngay lập tức domain `ir.access` của user.

### 3.11. Wizard Import CSV: `tbu.catalog.import.wizard` & `tbu.catalog.import.line` (`TransientModel`)

#### A. `tbu.catalog.import.wizard` (`models.TransientModel`)
- **Bảng:** `tbu_catalog_import_wizard` | **`_description`:** `Wizard Import Danh mục từ CSV`

| Field | Kiểu Odoo | `required` | `default` | Thuộc tính | Mô tả |
|---|---|---|---|---|---|
| `target_model` | `fields.Selection` | `True` | `'tbu.faculty'` | 9 model danh mục (`tbu.faculty` .. `tbu.time.slot`) | Đối tượng danh mục cần import |
| `csv_file` | `fields.Binary` | `True` | — | `attachment=False` | Nội dung file CSV (UTF-8 / UTF-8-BOM, encode base64) |
| `filename` | `fields.Char` | `False` | — | — | Tên file upload |
| `delimiter` | `fields.Selection` | `True` | `','` | `[(',', 'Dấu phẩy (,)'), (';', 'Dấu chấm phẩy (;)')]` | Ký tự phân cách cột CSV |
| `dry_run` | `fields.Boolean` | `False` | `True` | — | Chạy thử trong `savepoint` và rollback toàn bộ thay đổi DB |
| `update_existing` | `fields.Boolean` | `False` | `False` | — | Cho phép cập nhật nếu đã tồn tại bản ghi khớp `code` (không phân biệt hoa thường) |
| `state` | `fields.Selection` | `True` | `'draft'` | `[('draft','Sẵn sàng'), ('done','Đã kiểm tra / Import')]` | Trạng thái phiên làm việc của wizard |
| `total_rows` | `fields.Integer` | `False` | `0` | `readonly=True` | Tổng số dòng dữ liệu đọc được từ CSV |
| `valid_rows` | `fields.Integer` | `False` | `0` | `readonly=True` | Số dòng hợp lệ |
| `created_count` | `fields.Integer` | `False` | `0` | `readonly=True` | Số bản ghi thực tế đã tạo (luôn `0` khi `dry_run=True` hoặc khi rollback do có lỗi) |
| `updated_count` | `fields.Integer` | `False` | `0` | `readonly=True` | Số bản ghi thực tế đã cập nhật (luôn `0` khi `dry_run=True` hoặc khi rollback do có lỗi) |
| `error_count` | `fields.Integer` | `False` | `0` | `readonly=True` | Số dòng phát sinh lỗi |
| `summary_message` | `fields.Text` | `False` | — | `readonly=True` | Tóm tắt kết quả chạy thử / import |
| `line_ids` | `fields.One2many('tbu.catalog.import.line', 'wizard_id')` | `False` | — | `readonly=True` | Chi tiết trạng thái & thông báo từng dòng CSV |

#### B. `tbu.catalog.import.line` (`models.TransientModel`)
- **Bảng:** `tbu_catalog_import_line` | **`_description`:** `Dòng kết quả Import CSV` | **`_order`:** `'row_number asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Mô tả |
|---|---|---|---|---|---|---|
| `wizard_id` | `fields.Many2one('tbu.catalog.import.wizard')` | `True` | `True` | `'cascade'` | — | Tham chiếu wizard cha |
| `row_number` | `fields.Integer` | `True` | `False` | — | — | Số thứ tự dòng trong file CSV (bắt đầu từ `2`, sau dòng header `1`) |
| `record_code` | `fields.Char` | `False` | `False` | — | — | Giá trị cột `code` của dòng |
| `status` | `fields.Selection` | `True` | `False` | — | — | `[('ok','Hợp lệ / Thành công'), ('error','Lỗi')]` |
| `action_taken` | `fields.Selection` | `False` | `False` | — | `'none'` | `[('create','Tạo mới'), ('update','Cập nhật'), ('none','Bỏ qua / Lỗi')]` |
| `message` | `fields.Text` | `False` | `False` | — | — | Chi tiết kết quả hoặc thông báo lỗi validate/FK/DB constraint |
| `raw_payload` | `fields.Text` | `False` | `False` | — | — | Chuỗi tóm tắt dữ liệu dòng CSV (giới hạn 500 ký tự) |

#### C. Schema Cột CSV Chuẩn theo từng `target_model`

| `target_model` | Cột bắt buộc (Header) | Cột tùy chọn (Header) | Quy tắc ánh xạ FK (theo `code` không phân biệt hoa thường) |
|---|---|---|---|
| `tbu.faculty` | `code`, `name` | `short_name`, `email`, `phone`, `office_location`, `description`, `active` | — |
| `tbu.department` | `code`, `name`, `faculty_code` | `description`, `active` | `faculty_code` -> `tbu.faculty` |
| `tbu.major` | `code`, `name`, `faculty_code` | `department_code`, `degree_level`, `training_type`, `standard_duration_years`, `description`, `active` | `faculty_code` -> `tbu.faculty`; `department_code` -> `tbu.department` |
| `tbu.cohort` | `code`, `name`, `admission_year` | `expected_graduation_year`, `note`, `active` | — |
| `tbu.admin.class` | `code`, `name`, `cohort_code`, `major_code` | `expected_size`, `note`, `active` | `cohort_code` -> `tbu.cohort`; `major_code` -> `tbu.major` |
| `tbu.academic.year` | `code`, `name`, `start_date`, `end_date` | `active` | Ngày định dạng `YYYY-MM-DD`; tạo mới luôn ở `state='draft'` |
| `tbu.semester` | `code`, `name`, `academic_year_code`, `sequence`, `start_date`, `end_date` | `semester_type`, `active` | `academic_year_code` -> `tbu.academic.year`; tạo mới luôn ở `state='draft'` |
| `tbu.room` | `code`, `name`, `capacity` | `building`, `floor`, `room_type`, `equipment_note`, `active` | — |
| `tbu.time.slot` | `code`, `name`, `period_number`, `start_time`, `end_time` | `session`, `active` | Giờ định dạng `HH:MM` |

---

## 4. Ràng buộc Dữ liệu & Logic Kiểm tra

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)

Tuân thủ Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` — tên bắt đầu bằng `_` và **không** kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Loại (`table_objects.py`) | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|---|
| Tất cả 9 model danh mục | `_code_lower_uniq` | `models.UniqueIndex` | `'(LOWER(code))'` | `'Mã đã tồn tại (không phân biệt chữ hoa/thường).'` |
| `tbu.major` | `_duration_non_negative` | `models.Constraint` | `'CHECK (standard_duration_years IS NULL OR standard_duration_years >= 0)'` | `'Thời gian đào tạo chuẩn không được âm.'` |
| `tbu.cohort` | `_admission_year_range` | `models.Constraint` | `'CHECK (admission_year >= 1950 AND admission_year <= 2100)'` | `'Năm nhập học phải nằm trong khoảng 1950–2100.'` |
| `tbu.cohort` | `_graduation_year_check` | `models.Constraint` | `'CHECK (expected_graduation_year IS NULL OR expected_graduation_year >= admission_year)'` | `'Năm tốt nghiệp dự kiến phải lớn hơn hoặc bằng năm nhập học.'` |
| `tbu.admin.class` | `_expected_size_non_negative` | `models.Constraint` | `'CHECK (expected_size >= 0)'` | `'Sĩ số dự kiến không được âm.'` |
| `tbu.academic.year` | `_date_range_check` | `models.Constraint` | `'CHECK (end_date > start_date)'` | `'Ngày kết thúc năm học phải lớn hơn ngày bắt đầu.'` |
| `tbu.academic.year` | `_current_single_uniq` | `models.UniqueIndex` | `'(is_current) WHERE is_current IS TRUE'` | `'Chỉ được phép có duy nhất một Năm học hiện hành.'` |
| `tbu.academic.year` | `_current_requires_open` | `models.Constraint` | `"CHECK (NOT is_current OR state = 'open')"` | `'Chỉ Năm học ở trạng thái Đang mở mới có thể đặt làm Năm học hiện hành.'` |
| `tbu.academic.year` | `_date_lookup_idx` | `models.Index` | `'(active, start_date, end_date)'` | *(Index tối ưu kiểm tra chồng lấn ngày)* |
| `tbu.semester` | `_year_sequence_uniq` | `models.Constraint` | `'UNIQUE (academic_year_id, sequence)'` | `'Thứ tự học kỳ phải là duy nhất trong cùng một năm học.'` |
| `tbu.semester` | `_sequence_positive` | `models.Constraint` | `'CHECK (sequence >= 1)'` | `'Thứ tự học kỳ phải lớn hơn hoặc bằng 1.'` |
| `tbu.semester` | `_date_range_check` | `models.Constraint` | `'CHECK (end_date > start_date)'` | `'Ngày kết thúc học kỳ phải lớn hơn ngày bắt đầu.'` |
| `tbu.semester` | `_current_single_uniq` | `models.UniqueIndex` | `'(is_current) WHERE is_current IS TRUE'` | `'Chỉ được phép có duy nhất một Học kỳ hiện hành.'` |
| `tbu.semester` | `_current_requires_open` | `models.Constraint` | `"CHECK (NOT is_current OR state = 'open')"` | `'Chỉ Học kỳ ở trạng thái Đang mở mới có thể đặt làm Học kỳ hiện hành.'` |
| `tbu.semester` | `_year_date_idx` | `models.Index` | `'(academic_year_id, active, start_date, end_date)'` | *(Index tối ưu kiểm tra chồng lấn học kỳ)* |
| `tbu.room` | `_capacity_positive` | `models.Constraint` | `'CHECK (capacity > 0)'` | `'Sức chứa phòng học phải lớn hơn 0.'` |
| `tbu.time.slot` | `_period_active_uniq` | `models.UniqueIndex` | `'(period_number) WHERE active IS TRUE'` | `'Số thứ tự tiết học đã tồn tại trong các khung tiết đang hoạt động.'` |
| `tbu.time.slot` | `_period_positive` | `models.Constraint` | `'CHECK (period_number >= 1)'` | `'Số thứ tự tiết học phải lớn hơn hoặc bằng 1.'` |
| `tbu.time.slot` | `_minute_range_check` | `models.Constraint` | `'CHECK (start_minute >= 0 AND end_minute <= 1440 AND end_minute > start_minute)'` | `'Khung giờ tiết học không hợp lệ (giờ kết thúc phải lớn hơn giờ bắt đầu trong phạm vi 00:00–24:00).'` |

### 4.2. Ràng buộc mức ORM (`@api.constrains`) & Logic Nghiệp vụ

1. **Chuẩn định dạng `code` (trên tất cả 9 model danh mục):**
   - `@api.constrains('code')`: kiểm tra `code` không rỗng, không chứa khoảng trắng, khớp regex `^[A-Za-z0-9_.-]+$`. Vi phạm -> `ValidationError`.
2. **Tính nhất quán Khoa – Bộ môn trên `tbu.major`:**
   - `@api.constrains('faculty_id', 'department_id')`: nếu `department_id` được chọn thì bắt buộc `department_id.faculty_id == faculty_id`. Vi phạm -> `ValidationError`.
3. **Chống chồng lấn thời gian trên `tbu.academic.year`:**
   - `@api.constrains('start_date', 'end_date', 'active')`:
     - Kiểm tra `end_date > start_date`.
     - Nếu `rec.active`: tìm các bản ghi `tbu.academic.year` khác (`id != rec.id`, `active = True`) thỏa `start_date <= rec.end_date` AND `end_date >= rec.start_date`. Nếu tồn tại -> `ValidationError("Khoảng thời gian của năm học bị chồng lấn với năm học khác.")`.
     - Ngoài ra, khi sửa `start_date` hoặc `end_date` của năm học đã có học kỳ trực thuộc: `@api.constrains('start_date', 'end_date')` phải xác minh toàn bộ `rec.semester_ids` vẫn nằm gọn trong `[rec.start_date, rec.end_date]`.
4. **Kiểm tra phạm vi & chồng lấn trên `tbu.semester`:**
   - `@api.constrains('academic_year_id', 'start_date', 'end_date', 'active')`:
     - Kiểm tra `rec.start_date >= rec.academic_year_id.start_date` và `rec.end_date <= rec.academic_year_id.end_date`. Nếu vượt ra ngoài năm học cha -> `ValidationError`.
     - Nếu `rec.active`: tìm các bản ghi `tbu.semester` khác (`id != rec.id`, `academic_year_id = rec.academic_year_id.id`, `active = True`) thỏa `start_date <= rec.end_date` AND `end_date >= rec.start_date`. Nếu tồn tại -> `ValidationError("Khoảng thời gian của học kỳ bị chồng lấn với một học kỳ khác trong cùng năm học.")`.
   - `@api.constrains('state', 'academic_year_id')`:
     - Không cho phép học kỳ ở trạng thái `open` khi `academic_year_id.state != 'open'` -> `ValidationError`.
5. **Kiểm tra định dạng giờ & chống chồng lấn khung giờ trên `tbu.time.slot`:**
   - Hàm parse `_parse_hhmm(value, allow_24=False)` kiểm tra `start_time` khớp `^([01]\d|2[0-3]):[0-5]\d$` và `end_time` khớp `^(([01]\d|2[0-3]):[0-5]\d|24:00)$`, quy đổi sang số phút nguyên `[0..1440]`. Sai định dạng -> `ValidationError`.
   - `@api.constrains('start_time', 'end_time', 'active', 'period_number')`:
     - Kiểm tra `end_minute > start_minute`.
     - Nếu `rec.active`: tìm các `tbu.time.slot` khác (`id != rec.id`, `active = True`) có khoảng nửa mở `[start_minute, end_minute)` giao nhau: `start_minute < rec.end_minute` AND `end_minute > rec.start_minute`. (Lưu ý: hai tiết liền kề như `07:00–07:50` và `07:50–08:40` có `470 == 470` là **hợp lệ**, không bị báo chồng lấn). Nếu giao nhau thực sự -> `ValidationError("Khung giờ tiết học bị chồng lấn với một khung tiết đang hoạt động khác.")`.
6. **Logic `action_run_import()` trên `tbu.catalog.import.wizard`:**
   - Kiểm tra quyền trước khi chạy (`self.check_access('write')` và quyền `create`/`write` trên `target_model`, không dùng `.sudo()`).
   - Giải mã `csv_file` (UTF-8 / `utf-8-sig`), kiểm tra file không rỗng và có đủ các cột bắt buộc theo bảng 3.11.C; nếu thiếu cột bắt buộc -> `ValidationError` ngay trước khi mở vòng lặp.
   - Mở outer savepoint `outer_sp = self.env.cr.savepoint()`:
     - Với mỗi dòng CSV (`row_number = 2, 3, ...`):
       - Validate dữ liệu thô (trống mã/tên, sai định dạng số/ngày/giờ/selection, không tìm thấy mã FK).
       - Nếu hợp lệ ở tầng parse, mở inner savepoint `with self.env.cr.savepoint():` để tìm bản ghi trùng `code` (qua `=ilike` hoặc `LOWER` matching), gọi `create()` hoặc `write()` (khi `update_existing=True`), và gọi `self.env[target_model].flush_model()` (hoặc `self.env.cr.flush()`) bên trong inner savepoint để ép mọi `models.Constraint` / `UniqueIndex` của PostgreSQL thực thi ngay tại dòng đó!
       - Bắt mọi `(ValidationError, UserError, IntegrityError)` ở inner savepoint -> inner savepoint tự động rollback riêng dòng lỗi đó mà không hỏng giao dịch ngoài, ghi nhận chi tiết lỗi vào `results_buffer` và tiếp tục kiểm tra các dòng còn lại để báo cáo đầy đủ trong 1 lần chạy.
     - Kết thúc vòng lặp:
       - Nếu `self.dry_run` is `True`: gọi `outer_sp.close(rollback=True)` -> **rollback 100% dữ liệu vừa ghi thử**, đặt `created_count = 0`, `updated_count = 0`.
       - Nếu `self.dry_run` is `False` và `error_count > 0`: gọi `outer_sp.close(rollback=True)` -> **rollback toàn bộ lô import (atomic)** để không tạo dữ liệu dở dang, đặt `created_count = 0`, `updated_count = 0`.
       - Nếu `self.dry_run` is `False` và `error_count == 0`: gọi `outer_sp.close(rollback=False)` -> giữ toàn bộ thay đổi trong transaction hiện hành.
   - Sau khi `outer_sp` đã đóng an toàn, xóa `line_ids` cũ của wizard và ghi toàn bộ `results_buffer` vào `line_ids`, cập nhật thống kê (`total_rows`, `valid_rows`, `created_count`, `updated_count`, `error_count`, `summary_message`, `state = 'done'`).

---

## 5. State Machine / Vòng đời

### 5.1. Vòng đời Năm học (`tbu.academic.year`) & Học kỳ (`tbu.semester`)

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo mới / Import CSV
    draft --> open : action_open()\n[Phòng Đào tạo]
    open --> closed : action_close()\n[Phòng Đào tạo]
    closed --> [*] : Đóng vĩnh viễn (Không xóa / Không mở lại)
```

| Thực thể | Chuyển trạng thái | Phương thức | Điều kiện tiên quyết | Tác vụ phụ & Ghi chú | Nhóm quyền |
|---|---|---|---|---|---|
| `tbu.academic.year` | `draft -> open` | `action_open()` | `state == 'draft'`, `active == True` | Chuyển `state = 'open'` | `group_tbu_academic_office` |
| `tbu.academic.year` | *(Cờ hiện hành)* | `action_set_current()` | `state == 'open'`, `active == True` | Gỡ `is_current=False` ở năm học cũ (nếu có), đặt `is_current=True` cho bản ghi hiện tại | `group_tbu_academic_office` |
| `tbu.academic.year` | `open -> closed` | `action_close()` | `state == 'open'`; **không còn học kỳ nào ở `draft` hoặc `open`** (phải đóng hết học kỳ trước) | Đặt `state = 'closed'`, `is_current = False` | `group_tbu_academic_office` |
| `tbu.semester` | `draft -> open` | `action_open()` | `state == 'draft'`, `active == True`, `academic_year_id.state == 'open'` | Chuyển `state = 'open'` | `group_tbu_academic_office` |
| `tbu.semester` | *(Cờ hiện hành)* | `action_set_current()` | `state == 'open'`, `active == True`, `academic_year_id.state == 'open'` | Gỡ `is_current=False` ở học kỳ cũ (nếu có), đặt `is_current=True` cho bản ghi hiện tại (đảm bảo duy nhất 01 học kỳ hiện hành) | `group_tbu_academic_office` |
| `tbu.semester` | `open -> closed` | `action_close()` | `state == 'open'` | Đặt `state = 'closed'`, `is_current = False` | `group_tbu_academic_office` |

- **Chặn chuyển ngược & sửa trực tiếp `state` / `is_current`:**
  - Không cho phép chuyển ngược `closed -> open` hoặc `open -> draft` trên cùng bản ghi (gợi ý tạo bản ghi năm học/học kỳ mới nếu cần).
  - Trong `write()`, khi `state == 'closed'` trên `tbu.academic.year` / `tbu.semester`: cấm sửa `code`, `start_date`, `end_date`, `academic_year_id`, `sequence`, `state`, `is_current` (`UserError`).
  - Trong `write()`, chặn gán trực tiếp `is_current = True` nếu `state != 'open'`; khuyến khích thao tác qua `action_set_current()` (nếu gọi `write({'is_current': True})` khi bản khác đang `is_current=True`, DB `UniqueIndex` sẽ chặn trừ khi thông qua `action_set_current()`).

### 5.2. Vòng đời Lưu trữ (`active`) & Bảo vệ `unlink` toàn bộ Danh mục

- 7 danh mục còn lại (`tbu.faculty`, `tbu.department`, `tbu.major`, `tbu.cohort`, `tbu.admin.class`, `tbu.room`, `tbu.time.slot`) quản lý vòng đời qua `active` (`True` = Đang sử dụng <-> `False` = Đã lưu trữ).
- **Bảo vệ xóa (`unlink`) bằng `@api.ondelete(at_uninstall=False)` + `ondelete='restrict'`:**
  1. `tbu.academic.year` & `tbu.semester`: cấm `unlink()` nếu `state != 'draft'` (`UserError`). Năm học có `semester_ids` cũng bị chặn xóa (`UserError`).
  2. `tbu.faculty`: cấm `unlink()` nếu còn `department_ids`, `major_ids`, `admin_class_ids` hoặc còn gắn `leader_user_ids` (`UserError`, hướng dẫn dùng Lưu trữ / Archive).
  3. `tbu.department`: cấm `unlink()` nếu còn Ngành đào tạo (`tbu.major`) tham chiếu tới.
  4. `tbu.major`: cấm `unlink()` nếu còn `admin_class_ids`.
  5. `tbu.cohort`: cấm `unlink()` nếu còn `admin_class_ids`.
  6. Các module tầng trên (`P03`–`P09`) khi liên kết tới 9 model này phải đặt `ondelete='restrict'` để PostgreSQL và `@api.ondelete` tự động chặn xóa dữ liệu danh mục đã phát sinh nghiệp vụ.

---

## 6. Ma trận Phân quyền 6 Vai trò & `security/ir.access.csv` (Odoo 20.0, ADR-006)

### 6.1. Nguyên tắc Phân tách Vai trò tại `tbu_catalog`

1. **`Phòng Đào tạo` (`tbu_base.group_tbu_academic_office`):** Toàn quyền `crud` trên 9 danh mục đào tạo và quyền `crud` trên Wizard Import CSV do chính mình tạo (`[('create_uid', '=', user.id)]`).
2. **`Admin kỹ thuật` (`tbu_base.group_tbu_sys_admin`):** Chỉ có quyền đọc `r` trên 9 danh mục đào tạo để kiểm tra mã, gán `res.users.tbu_faculty_ids` cho `Lãnh đạo Khoa` và hỗ trợ vận hành; **KHÔNG** có quyền `c/u/d` danh mục nghiệp vụ và **KHÔNG** dùng Wizard Import CSV danh mục.
3. **`Lãnh đạo Khoa` (`tbu_base.group_tbu_faculty_leader`):**
   - **Cô lập ngang theo Khoa phụ trách (`user.tbu_faculty_ids.ids`):** chỉ đọc `r` đúng Khoa, Bộ môn, Ngành và Lớp hành chính thuộc Khoa mình phụ trách (`[('id', 'in', user.tbu_faculty_ids.ids)]` hoặc `[('faculty_id', 'in', user.tbu_faculty_ids.ids)]`); bị chặn đọc/sửa/xóa dữ liệu của Khoa khác.
   - Đọc `r` danh mục dùng chung toàn trường (`tbu.cohort`, `tbu.room`, `tbu.time.slot` đang `active=True`; `tbu.academic.year` và `tbu.semester` ở trạng thái `('open', 'closed')` — ẩn bản `draft` đang soạn thảo). Không có quyền `c/u/d` hay Import CSV.
4. **`Kế toán` (`tbu_base.group_tbu_accountant`):**
   - Theo nguyên tắc tối thiểu (`least privilege` + chuẩn bị cho `P09 tbu_finance` không dùng `.sudo()`): chỉ đọc `r` các danh mục cần thiết để đối chiếu Khóa/Ngành/Khoa/Năm học/Học kỳ (`tbu.faculty`, `tbu.major`, `tbu.cohort` với `active=True`; `tbu.academic.year`, `tbu.semester` với `state in ('open', 'closed')`).
   - **Chặn hoàn toàn** (`0` quyền C/R/U/D) trên `tbu.department`, `tbu.admin.class`, `tbu.room`, `tbu.time.slot`, `tbu.catalog.import.wizard`, `tbu.catalog.import.line`.
5. **`Giảng viên` (`tbu_base.group_tbu_lecturer`) & `Sinh viên` (`tbu_base.group_tbu_student`) — Portal:**
   - **Chặn hoàn toàn (Default-Deny)** tại `tbu_catalog` (`0` dòng cấp quyền trên tất cả 11 model).
   - **Lý do:** Module `tbu_catalog` chỉ cung cấp danh mục quản trị backend; giao diện Portal chưa tồn tại ở `P02` (thuộc `P07a tbu_portal`). Việc chặn truy cập trực tiếp ở `P02` ngăn Portal user dùng RPC (`/web/dataset/call_kw`) dò quét cấu trúc lớp/phòng/khoa toàn trường; ở `P07a`/`P07b` nếu route Portal cần hiển thị lịch/phòng đã công bố sẽ kiểm soát chặt qua controller hoặc cấp domain tối thiểu tương ứng.
6. **`base.group_user` (thuần), `base.group_portal` (thuần), `base.group_public`, `base.group_everyone`:**
   - **Chặn hoàn toàn (Default-Deny)** trên toàn bộ 11 model của `tbu_catalog`.

### 6.2. Bảng Ma trận Quyền (Model × 6 Vai trò)

| Model | `Phòng Đào tạo` | `Admin kỹ thuật` | `Lãnh đạo Khoa` | `Kế toán` | `Giảng viên` / `Sinh viên` (Portal) | `base.group_user` / `portal` thuần |
|---|---|---|---|---|---|---|
| `tbu.faculty` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`id in user.tbu_faculty_ids`) | `r` (`active = True`) | **Cấm** | **Cấm** |
| `tbu.department` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.major` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids`) | `r` (`active = True`) | **Cấm** | **Cấm** |
| `tbu.cohort` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`active = True`) | `r` (`active = True`) | **Cấm** | **Cấm** |
| `tbu.admin.class` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.academic.year` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`state in ('open','closed')`) | `r` (`state in ('open','closed')`) | **Cấm** | **Cấm** |
| `tbu.semester` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`state in ('open','closed')`) | `r` (`state in ('open','closed')`) | **Cấm** | **Cấm** |
| `tbu.room` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`active = True`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.time.slot` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`active = True`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.catalog.import.wizard` | `crud` (`create_uid = user.id`) + Restriction | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** |
| `tbu.catalog.import.line` | `crud` (`wizard_id.create_uid = user.id`) + Restriction | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** |

### 6.3. Nội dung `security/ir.access.csv` (Chuẩn 6 cột Odoo 20.0)

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_faculty_academic_office,tbu.faculty academic_office,tbu.faculty,tbu_base.group_tbu_academic_office,crud,
access_tbu_faculty_sys_admin,tbu.faculty sys_admin read,tbu.faculty,tbu_base.group_tbu_sys_admin,r,
access_tbu_faculty_faculty_leader,tbu.faculty faculty_leader read own,tbu.faculty,tbu_base.group_tbu_faculty_leader,r,"[('id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_faculty_accountant,tbu.faculty accountant read active,tbu.faculty,tbu_base.group_tbu_accountant,r,"[('active', '=', True)]"
access_tbu_department_academic_office,tbu.department academic_office,tbu.department,tbu_base.group_tbu_academic_office,crud,
access_tbu_department_sys_admin,tbu.department sys_admin read,tbu.department,tbu_base.group_tbu_sys_admin,r,
access_tbu_department_faculty_leader,tbu.department faculty_leader read own,tbu.department,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_major_academic_office,tbu.major academic_office,tbu.major,tbu_base.group_tbu_academic_office,crud,
access_tbu_major_sys_admin,tbu.major sys_admin read,tbu.major,tbu_base.group_tbu_sys_admin,r,
access_tbu_major_faculty_leader,tbu.major faculty_leader read own,tbu.major,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_major_accountant,tbu.major accountant read active,tbu.major,tbu_base.group_tbu_accountant,r,"[('active', '=', True)]"
access_tbu_cohort_academic_office,tbu.cohort academic_office,tbu.cohort,tbu_base.group_tbu_academic_office,crud,
access_tbu_cohort_sys_admin,tbu.cohort sys_admin read,tbu.cohort,tbu_base.group_tbu_sys_admin,r,
access_tbu_cohort_faculty_leader,tbu.cohort faculty_leader read active,tbu.cohort,tbu_base.group_tbu_faculty_leader,r,"[('active', '=', True)]"
access_tbu_cohort_accountant,tbu.cohort accountant read active,tbu.cohort,tbu_base.group_tbu_accountant,r,"[('active', '=', True)]"
access_tbu_admin_class_academic_office,tbu.admin.class academic_office,tbu.admin.class,tbu_base.group_tbu_academic_office,crud,
access_tbu_admin_class_sys_admin,tbu.admin.class sys_admin read,tbu.admin.class,tbu_base.group_tbu_sys_admin,r,
access_tbu_admin_class_faculty_leader,tbu.admin.class faculty_leader read own,tbu.admin.class,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_academic_year_academic_office,tbu.academic.year academic_office,tbu.academic.year,tbu_base.group_tbu_academic_office,crud,
access_tbu_academic_year_sys_admin,tbu.academic.year sys_admin read,tbu.academic.year,tbu_base.group_tbu_sys_admin,r,
access_tbu_academic_year_faculty_leader,tbu.academic.year faculty_leader read published,tbu.academic.year,tbu_base.group_tbu_faculty_leader,r,"[('state', 'in', ('open', 'closed'))]"
access_tbu_academic_year_accountant,tbu.academic.year accountant read published,tbu.academic.year,tbu_base.group_tbu_accountant,r,"[('state', 'in', ('open', 'closed'))]"
access_tbu_semester_academic_office,tbu.semester academic_office,tbu.semester,tbu_base.group_tbu_academic_office,crud,
access_tbu_semester_sys_admin,tbu.semester sys_admin read,tbu.semester,tbu_base.group_tbu_sys_admin,r,
access_tbu_semester_faculty_leader,tbu.semester faculty_leader read published,tbu.semester,tbu_base.group_tbu_faculty_leader,r,"[('state', 'in', ('open', 'closed'))]"
access_tbu_semester_accountant,tbu.semester accountant read published,tbu.semester,tbu_base.group_tbu_accountant,r,"[('state', 'in', ('open', 'closed'))]"
access_tbu_room_academic_office,tbu.room academic_office,tbu.room,tbu_base.group_tbu_academic_office,crud,
access_tbu_room_sys_admin,tbu.room sys_admin read,tbu.room,tbu_base.group_tbu_sys_admin,r,
access_tbu_room_faculty_leader,tbu.room faculty_leader read active,tbu.room,tbu_base.group_tbu_faculty_leader,r,"[('active', '=', True)]"
access_tbu_time_slot_academic_office,tbu.time.slot academic_office,tbu.time.slot,tbu_base.group_tbu_academic_office,crud,
access_tbu_time_slot_sys_admin,tbu.time.slot sys_admin read,tbu.time.slot,tbu_base.group_tbu_sys_admin,r,
access_tbu_time_slot_faculty_leader,tbu.time.slot faculty_leader read active,tbu.time.slot,tbu_base.group_tbu_faculty_leader,r,"[('active', '=', True)]"
access_tbu_catalog_import_wizard_academic_office,tbu.catalog.import.wizard academic_office,tbu.catalog.import.wizard,tbu_base.group_tbu_academic_office,crud,"[('create_uid', '=', user.id)]"
access_tbu_catalog_import_wizard_owner_restriction,tbu.catalog.import.wizard owner restriction,tbu.catalog.import.wizard,,crud,"[('create_uid', '=', user.id)]"
access_tbu_catalog_import_line_academic_office,tbu.catalog.import.line academic_office,tbu.catalog.import.line,tbu_base.group_tbu_academic_office,crud,"[('wizard_id.create_uid', '=', user.id)]"
access_tbu_catalog_import_line_owner_restriction,tbu.catalog.import.line owner restriction,tbu.catalog.import.line,,crud,"[('wizard_id.create_uid', '=', user.id)]"
```

---

## 7. Danh sách View/Menu Dự kiến (A3) & Kịch bản Kiểm thử Bắt buộc (A4)

### 7.1. Danh sách View & Menu Dự kiến cho A3

Mọi XML view tuân thủ chuẩn Odoo 20.0 (`<list>`, tuyệt đối không dùng `<tree>`, `attrs`, `states`; dùng biểu thức Python trực tiếp cho `invisible`, `readonly`, `required`).

1. **Cây Menu (`views/tbu_catalog_menus.xml`)** gắn dưới `tbu_base.menu_tbu_root`:
   - `menu_tbu_catalog_root` (`name="Danh mục Đào tạo"`, `parent="tbu_base.menu_tbu_root"`, `sequence="20"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`):
     - Nhóm 1 — Tổ chức & Đào tạo (`sequence="10"`):
       - `menu_tbu_faculty` -> `action_tbu_faculty` (`sequence="10"`, nhóm `sys_admin, academic_office, faculty_leader, accountant`)
       - `menu_tbu_department` -> `action_tbu_department` (`sequence="20"`, nhóm `sys_admin, academic_office, faculty_leader`)
       - `menu_tbu_major` -> `action_tbu_major` (`sequence="30"`, nhóm `sys_admin, academic_office, faculty_leader, accountant`)
       - `menu_tbu_cohort` -> `action_tbu_cohort` (`sequence="40"`, nhóm `sys_admin, academic_office, faculty_leader, accountant`)
       - `menu_tbu_admin_class` -> `action_tbu_admin_class` (`sequence="50"`, nhóm `sys_admin, academic_office, faculty_leader`)
     - Nhóm 2 — Thời gian & Cơ sở vật chất (`sequence="20"`):
       - `menu_tbu_academic_year` -> `action_tbu_academic_year` (`sequence="60"`, nhóm `sys_admin, academic_office, faculty_leader, accountant`)
       - `menu_tbu_semester` -> `action_tbu_semester` (`sequence="70"`, nhóm `sys_admin, academic_office, faculty_leader, accountant`)
       - `menu_tbu_room` -> `action_tbu_room` (`sequence="80"`, nhóm `sys_admin, academic_office, faculty_leader`)
       - `menu_tbu_time_slot` -> `action_tbu_time_slot` (`sequence="90"`, nhóm `sys_admin, academic_office, faculty_leader`)
     - Nhóm 3 — Tiện ích Import (`sequence="90"`):
       - `menu_tbu_catalog_import_wizard` -> `action_tbu_catalog_import_wizard` (`name="Import CSV Danh mục"`, `sequence="95"`, `groups="tbu_base.group_tbu_academic_office"`)

2. **Views chi tiết cho từng nhóm model:**
   - `views/tbu_organization_views.xml` (hoặc tách file theo từng thực thể rõ ràng):
     - `tbu.faculty`: `<list>` (`code`, `name`, `short_name`, `email`, `phone`, `active`), `<form>` (có notebook tabs `Bộ môn trực thuộc`, `Ngành đào tạo`, `Lớp hành chính`, `Lãnh đạo Khoa phụ trách`), `<search>` (tìm `code`/`name`, filter `active=False`).
     - `tbu.department`: `<list>` (`code`, `name`, `faculty_id`, `active`), `<form>`, `<search>` (group by `faculty_id`).
     - `tbu.major`: `<list>` (`code`, `name`, `faculty_id`, `department_id`, `degree_level`, `training_type`, `standard_duration_years`), `<form>` (`department_id` có `domain="[('faculty_id', '=', faculty_id)]"`), `<search>` (group by `faculty_id`, `degree_level`, `training_type`).
     - `tbu.cohort`: `<list>` (`code`, `name`, `admission_year`, `expected_graduation_year`), `<form>` (kèm tab `Lớp hành chính`), `<search>`.
     - `tbu.admin.class`: `<list>` (`code`, `name`, `cohort_id`, `major_id`, `faculty_id`, `expected_size`), `<form>`, `<search>` (group by `cohort_id`, `faculty_id`, `major_id`).
   - `views/tbu_calendar_facility_views.xml`:
     - `tbu.academic.year`: `<list>` (`code`, `name`, `start_date`, `end_date`, `is_current` `widget="boolean"`, `state` `widget="badge"`), `<form>` với `<header>` gồm các nút `Mở năm học` (`action_open`, `invisible="state != 'draft'"`, `groups="tbu_base.group_tbu_academic_office"`), `Đặt làm năm học hiện hành` (`action_set_current`, `invisible="state != 'open' or is_current"`, `groups="tbu_base.group_tbu_academic_office"`), `Đóng năm học` (`action_close`, `invisible="state != 'open'"`, `groups="tbu_base.group_tbu_academic_office"`), statusbar `state` (`draft,open,closed`), và notebook danh sách `semester_ids`.
     - `tbu.semester`: `<list>` (`code`, `name`, `academic_year_id`, `sequence`, `semester_type`, `start_date`, `end_date`, `is_current` `widget="boolean"`, `state` `widget="badge"`), `<form>` với `<header>` gồm `Mở học kỳ` (`action_open`), `Đặt làm học kỳ hiện hành` (`action_set_current`), `Đóng học kỳ` (`action_close`), statusbar `state`, các trường cấu trúc `readonly="state == 'closed'"`, `<search>` (filter `Đang mở`, `Hiện hành`, group by `academic_year_id`, `state`).
     - `tbu.room`: `<list>` (`code`, `name`, `building`, `floor`, `room_type`, `capacity`), `<form>`, `<search>` (group by `building`, `room_type`).
     - `tbu.time.slot`: `<list>` (`period_number`, `code`, `name`, `session`, `start_time`, `end_time`, `duration_minutes`), `<form>`, `<search>` (group by `session`).
   - `views/res_users_views.xml`:
     - Kế thừa `base.view_users_form` (chèn sau `<page name="access_rights">` hoặc bên trong nhóm vai trò của `access_rights`): hiển thị `<field name="tbu_faculty_ids" widget="many2many_tags" options="{'no_create': True}" groups="tbu_base.group_tbu_sys_admin"/>` (chỉ hiển thị cho Internal user `invisible="share"`).
   - `views/tbu_catalog_import_wizard_views.xml`:
     - `<form>` modal wizard (`target="new"`):
       - Nhóm cấu hình nhập: `target_model`, `csv_file` (`filename="filename"`), `filename` (`invisible="1"`), `delimiter`, `dry_run`, `update_existing`.
       - Khu vực kết quả (`invisible="state != 'done'"`): badge/thống kê `total_rows`, `valid_rows`, `created_count`, `updated_count`, `error_count`, `summary_message`, và `<field name="line_ids" nolabel="1">` dùng `<list>` inline trang trí `decoration-danger="status == 'error'"`, `decoration-success="status == 'ok'"`.
       - `<footer>`: nút `Chạy kiểm tra (Dry-run)` / `Thực thi Import` (`name="action_run_import"`, `type="object"`, `class="btn-primary"`), nút `Đóng` (`special="cancel"`).

### 7.2. Kịch bản Kiểm thử Bắt buộc cho A4 (`tests/`)

Chạy độc lập qua `scripts/run_test.ps1 -Module tbu_catalog` ở cả `-Mode install` và `-Mode upgrade` trên DB `tbu_test_*` (bắt buộc `test count > 0` và `0 failed, 0 error(s)`):

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-CAT-01` | CRUD & Tính duy nhất `code` không phân biệt hoa/thường | Tạo đủ 9 model danh mục liên kết nhau hợp lệ; kiểm chứng tạo trùng `code` khác hoa/thường (vd `'cntt'` vs `'CNTT'`) hoặc `code` chứa khoảng trắng/ký tự đặc biệt bị chặn (`IntegrityError`/`ValidationError`). |
| `TC-CAT-02` | Ràng buộc Khoa – Bộ môn – Ngành – Khóa – Lớp hành chính | Tạo `tbu.major` gắn `department_id` thuộc Khoa khác -> phải raise `ValidationError`. Tạo `tbu.admin.class` và xác nhận `faculty_id` tự động điền và `store=True` khớp `major_id.faculty_id`. Kiểm tra `admission_year` ngoài khoảng / `expected_graduation_year < admission_year` / `expected_size < 0` bị chặn. |
| `TC-CAT-03` | Năm học & Học kỳ: Vòng đời, ngày hợp lệ & chống chồng lấn | Kiểm tra `end_date <= start_date` bị chặn; 2 năm học giao nhau thời gian bị chặn; học kỳ nằm ngoài `[academic_year.start_date, academic_year.end_date]` bị chặn; 2 học kỳ trong cùng năm học giao nhau bị chặn; trùng `(academic_year_id, sequence)` bị chặn. |
| `TC-CAT-04` | State Machine & Quy tắc duy nhất `is_current` | Kiểm tra: không mở được học kỳ khi năm học còn `draft`; không đóng được năm học khi còn học kỳ `draft`/`open`; `action_set_current()` tự động bỏ `is_current` bản cũ và đảm bảo duy nhất 01 học kỳ/năm học hiện hành; `action_close()` tự động đặt `is_current=False`; cấm mở lại `closed` và cấm `unlink` bản ghi `open`/`closed`. |
| `TC-CAT-05` | Phòng học & Khung tiết học (chống trùng số tiết & chồng lấn giờ) | `tbu.room` với `capacity <= 0` bị chặn. `tbu.time.slot`: hai tiết liền kề (`07:00–07:50` và `07:50–08:40`) tạo thành công; hai tiết giao giờ (`07:30–08:20`) phải raise `ValidationError`; trùng `period_number` bị chặn; sai định dạng `HH:MM` hoặc `end_time <= start_time` bị chặn. |
| `TC-CAT-06` | Bảo vệ `unlink` dữ liệu danh mục đã phát sinh liên kết | Thử xóa `tbu.faculty` đang có bộ môn/ngành, `tbu.major` đang có lớp, `tbu.cohort` đang có lớp, `tbu.academic.year` đang có học kỳ -> phải raise `UserError` (thông báo rõ ràng). Kiểm tra lưu trữ (`active = False`) hoạt động bình thường. |
| `TC-CAT-07` | Wizard Import CSV chế độ `dry-run=True` (không tạo rác DB) | Nạp CSV hợp lệ cho `tbu.faculty` và `tbu.department` với `dry_run=True` -> `valid_rows > 0`, `created_count == 0`, `error_count == 0`, `line_ids` ghi đủ từng dòng; truy vấn lại `tbu.faculty` / `tbu.department` xác nhận **0 bản ghi mới nào được ghi vào DB**. Nạp CSV có 1 dòng lỗi (thiếu FK / trùng mã nội bộ file) với `dry_run=True` -> báo đúng `row_number` và thông báo lỗi trên `line_ids`. |
| `TC-CAT-08` | Wizard Import CSV thật (`dry_run=False`), Atomic Rollback & `update_existing` | (a) Nạp CSV có 1 dòng hợp lệ + 1 dòng lỗi với `dry_run=False` -> rollback toàn bộ (atomic), không tạo dòng hợp lệ nửa chừng; (b) Nạp CSV hợp lệ 100% -> tạo đủ bản ghi, `created_count` chính xác; (c) Chạy lại với `update_existing=True` -> cập nhật đúng `name`/thuộc tính theo `code` không tạo trùng. |
| `TC-CAT-09` | Ma trận phân quyền `.with_user()` đủ 8 nhóm & Cô lập ngang Khoa | Kiểm tra bằng `self.env(user=...)` cho đủ 6 vai trò TBU + `base.group_user` thuần + `base.group_portal` thuần: (a) `academic_office` có CRUD danh mục & dùng được import wizard (nhưng bị chặn đọc wizard của người `academic_office` khác); (b) `sys_admin` chỉ đọc được danh mục, bị `AccessError` khi `create`/`write`/`unlink` danh mục hoặc chạy wizard; (c) `faculty_leader` chỉ đọc được `faculty`/`department`/`major`/`admin_class` thuộc `tbu_faculty_ids` của mình, bị `AccessError` khi đọc bản ghi Khoa khác hoặc `create`/`write`/`unlink`; (d) `accountant` chỉ đọc được 5 model tham chiếu tối thiểu, bị `AccessError` trên `department`/`admin.class`/`room`/`time.slot`/wizard và mọi thao tác ghi; (e) `lecturer`, `student`, `base.group_user` thuần, `base.group_portal` thuần bị `AccessError` trên toàn bộ 11 model. |
| `TC-CAT-10` | Chống leo thang quyền `res.users.tbu_faculty_ids` & Kiểm tra View/Upgrade | User `faculty_leader` thử ghi `self.env.user.write({'tbu_faculty_ids': ...})` phải bị `AccessError` (nhờ không đặt `user_writeable=True`); `sys_admin` gán được `tbu_faculty_ids` và cache phân quyền cập nhật ngay lập tức. Kiểm tra mọi XML view không chứa `<tree>`/`attrs`/`states`, load được bằng `get_views`, và test suite PASS ở cả `install` và `upgrade`. |
