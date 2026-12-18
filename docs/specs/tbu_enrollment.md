# Đặc tả Kỹ thuật Module `tbu_enrollment` (P07b — Đăng ký Tín chỉ, Rút/Đổi lớp & TKB Portal — Gate R1 TBU-UIS)

- **Mã hạng mục:** `P07b` (**Chốt Gate Release 1 — Gate R1**)
- **Tên kỹ thuật module:** `tbu_enrollment`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_enrollment\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P05 (tbu_records)`, `P06 (tbu_scheduling)`, `P07a (tbu_portal)` (đều đã xác nhận `DONE` trong `docs/TASKS.md`)
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 & dự án (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/sql_db.py` (`ISOLATION_LEVEL_REPEATABLE_READ`, `PG_CONCURRENCY_EXCEPTIONS_TO_RETRY`, `Savepoint`)
  - `server/odoo/http/retrying.py` (`retrying()` tự động retry `SerializationFailure` tối đa 5 lần; chuyển `IntegrityError` sang `ValidationError`)
  - `server/odoo/http/dispatcher.py` (`HttpDispatcher`, kiểm tra `csrf=True` tự động trên `POST`, xử lý `UserError`/`HTTPException`)
  - `server/odoo/orm/models.py` (`_has_field_access`, `check_field_access`, `_order_to_sql`) & `server/odoo/orm/fields_relational.py`
  - `server/odoo/addons/base/models/ir_access.py` (chuẩn 6 cột `id,name,model_id,group_id/id,operation,domain`)
  - `custom_addons/tbu_records/models/tbu_academic_record.py` (`check_student_prerequisites`, `get_student_passed_course_ids`)
  - `custom_addons/tbu_scheduling/models/class_section.py`, `class_schedule.py`, `resources.py`, `tests/test_scheduling_concurrency.py`
  - `custom_addons/tbu_portal/controllers/portal.py`, `views/tbu_portal_templates.xml`

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Một chiều tuyệt đối — Không vòng phụ thuộc)

```mermaid
flowchart LR
  TB["tbu_base (P01 - DONE)"] --> TC["tbu_catalog (P02 - DONE)"]
  TC --> TK["tbu_curriculum (P03 - DONE)"]
  TC --> TP["tbu_people (P04 - DONE)"]
  TK --> TR["tbu_records (P05 - DONE)"]
  TP --> TR
  TK --> TS["tbu_scheduling (P06 - DONE)"]
  TP --> TS
  TP --> TO["tbu_portal (P07a - DONE)"]
  TR --> TE["tbu_enrollment (P07b - Gate R1)"]
  TS --> TE
  TO --> TE
  TE --> TG["tbu_grading (P08 - R2)"]
  TR --> TG
  TE --> TF["tbu_finance (P09 - R3)"]
```

- **`depends` trong `__manifest__.py`:** `['tbu_records', 'tbu_scheduling', 'tbu_portal']`
  - `tbu_records` cung cấp `tbu.academic.record` cùng các Public API `check_student_prerequisites()` và `get_student_passed_course_ids()` để kiểm tra điều kiện tiên quyết, học trước, song hành, môn tương đương và phân loại học lại/cải thiện ngay tại Release 1 (ADR-002).
  - `tbu_scheduling` cung cấp `tbu.class.section`, `tbu.class.schedule` và các Public API `has_available_seat()`, `get_open_sections_for_semester()`, `check_sections_time_conflict()`, `find_schedule_conflicts()`.
  - `tbu_portal` cung cấp `TbuPortalController` (`_require_tbu_student`, `_require_tbu_lecturer`, `_prepare_tbu_student_portal_values`, `_prepare_tbu_lecturer_portal_values`) và các XPath extension hooks trên shell Portal (`#tbu_portal_student_sidebar_links`, `#tbu_portal_student_cards`, `#tbu_portal_lecturer_sidebar_links`, `#tbu_portal_lecturer_cards`, `portal.portal_breadcrumbs`).
  - Các module `tbu_base`, `tbu_catalog`, `tbu_curriculum`, `tbu_people`, `portal` được kéo theo bắc cầu đầy đủ.
- **Khẳng định DAG một chiều:** `tbu_enrollment` **tuyệt đối KHÔNG** phụ thuộc ngược vào `tbu_grading` (`P08`) hay `tbu_finance` (`P09`), và **không** phụ thuộc `website` hay bất kỳ module Enterprise nào (ADR-005).
- **`application` trong `__manifest__.py`:** `False`
- **Menu gốc của module:**
  - `menu_tbu_enrollment_root`: `name="Đăng ký Tín chỉ"`, `parent="tbu_base.menu_tbu_root"`, `sequence="70"` (tách biệt hoàn toàn với `tbu_catalog` `20`, `tbu_curriculum` `30`, `tbu_people` `40`, `tbu_records` `50`, `tbu_scheduling` `60`, `tbu_base.menu_tbu_config` `90`).

### 1.2. Phạm vi Chức năng của `tbu_enrollment`

1. **Quản lý Đợt đăng ký tín chỉ (`tbu.enrollment.period`):**
   - Tham số hóa theo Học kỳ (`semester_id`), tập Khóa áp dụng (`cohort_ids`, rỗng = áp dụng mọi khóa), khung thời gian mở đăng ký (`start_datetime`..`end_datetime`), hạn rút học phần (`allow_drop_until`), hạn mức tín chỉ (`min_credits`, `max_credits`), và các cờ quy chế của đợt (`enforce_prerequisites`, `allow_retake`, `allow_cross_curriculum`).
2. **Bản ghi Đăng ký học phần (`tbu.enrollment`) & Bất biến `credits_snapshot`:**
   - Quản lý trạng thái đăng ký (`enrolled`, `dropped`, `cancelled`), phân loại (`normal`, `retake`, `improvement`, `override`), chụp bất biến `credits_snapshot` từ `tbu.course.credits` tại thời điểm đăng ký để chuẩn bị nguồn dữ liệu cho `P08` và `P09`.
   - Cung cấp bộ **Safe Portal Labels** (`compute_sudo=True`, `store=True`) để Sinh viên, Giảng viên, Lãnh đạo Khoa và Kế toán đọc được thông tin hiển thị mà không phải nới `ir.access` lên `tbu_catalog`, `tbu_curriculum`, `tbu_people`, hay `tbu_scheduling`.
3. **Giao thức Khóa Giao dịch Toàn cục & Chống Tranh chấp (Concurrency Safety):**
   - Mở rộng `enrollment_lock_version` trên `tbu.student` và `tbu.class.section` để triệt tiêu *Snapshot Skew* dưới `REPEATABLE READ` của Odoo 20.0.
   - Khóa tuần tự cố định `tbu_student` (`FOR UPDATE`) -> `tbu_class_section` (`ORDER BY id ASC FOR UPDATE`), kết hợp partial unique indexes và `idempotency_key` để đảm bảo **0 oversell**, **0 vượt tín chỉ**, **0 trùng lịch**, **0 đăng ký trùng**, **0 deadlock**.
4. **Cổng Sinh viên & Giảng viên (`TbuEnrollmentPortalController` kế thừa `TbuPortalController`):**
   - Sinh viên: xem đợt đăng ký & điều kiện từng lớp, đăng ký (`POST`, `csrf=True`), rút lớp (`POST`, `csrf=True`), đổi lớp (`POST`, `csrf=True`), và xem thời khóa biểu chính thức (kể cả khi lớp chuyển sang `locked`/`closed` mà không phá `TC-SCH-08`).
   - Giảng viên: xem lịch giảng dạy và danh sách sinh viên `enrolled` của lớp mình phụ trách (chống IDOR triệt để, 0 lộ PII sinh viên).

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`) & Quy tắc Không Hard-code (ADR-004)

- **KHÔNG** hard-code hạn mức tín chỉ tối thiểu/tối đa, ngưỡng điểm đạt, thang điểm, hoặc đơn giá học phí trong Python: giá trị mặc định của `min_credits`/`max_credits` khi tạo đợt lấy từ `tbu.system.parameter` (`data/tbu_enrollment_data.xml`), và quy tắc cụ thể cho từng đợt lưu trong `tbu.enrollment.period`.
- **KHÔNG** sinh hóa đơn `account.move`, tính biểu giá học phí hay thu tiền (thuộc `P09 tbu_finance`).
- **KHÔNG** nhập điểm thành phần, tính GPA/CPA hay công bố điểm (thuộc `P08 tbu_grading`).
- **KHÔNG** sửa hay mở rộng `ir.access.csv` của `tbu_catalog`, `tbu_curriculum`, `tbu_people`, `tbu_records`, `tbu_scheduling` (bảo toàn 100% `TC-CAT-09`, `TC-CUR-09`, `TC-PEO-09`, `TC-SCH-08`).

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    tbu_semester ||--o{ tbu_enrollment_period : "semester_id (restrict)"
    tbu_enrollment_period }o--o{ tbu_cohort : "cohort_ids (M2M)"
    res_users |o--o{ tbu_enrollment_period : "opened/closed/cancelled_by_id (restrict)"

    tbu_student ||--o{ tbu_enrollment : "student_id (restrict)"
    tbu_class_section ||--o{ tbu_enrollment : "section_id (restrict)"
    tbu_enrollment_period ||--o{ tbu_enrollment : "period_id (restrict)"
    tbu_semester ||--o{ tbu_enrollment : "semester_id (stored from section)"
    tbu_course ||--o{ tbu_enrollment : "course_id (stored from section)"
    tbu_faculty ||--o{ tbu_enrollment : "faculty_id (stored from student)"
    res_users |o--o{ tbu_enrollment : "enrolled/dropped/cancelled_by_id (restrict)"

    tbu_student {
        int id PK
        varchar student_code
        int faculty_id FK
        int user_id FK
        varchar academic_status
        int enrollment_lock_version "added in P07b for MVCC lock"
    }

    tbu_class_section {
        int id PK
        varchar code
        int semester_id FK
        int course_id FK
        int max_capacity
        int enrolled_count "atomic update in P07b"
        varchar state
        int enrollment_lock_version "added in P07b for MVCC lock"
    }

    tbu_enrollment_period {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int semester_id FK "NOT NULL, restrict"
        timestamp start_datetime "NOT NULL"
        timestamp end_datetime "NOT NULL"
        timestamp allow_drop_until "NULLABLE"
        float min_credits "NOT NULL, >= 0"
        float max_credits "NOT NULL, > 0"
        boolean enforce_prerequisites "NOT NULL"
        boolean allow_retake "NOT NULL"
        boolean allow_cross_curriculum "NOT NULL"
        varchar state "NOT NULL (draft/open/closed/cancelled)"
        boolean active
        varchar semester_code "compute_sudo, store"
        varchar semester_name "compute_sudo, store"
        varchar cohort_names "compute_sudo, store"
    }

    tbu_enrollment {
        int id PK
        int student_id FK "NOT NULL, restrict"
        int section_id FK "NOT NULL, restrict"
        int period_id FK "NOT NULL, restrict"
        int semester_id FK "stored from section"
        int course_id FK "stored from section"
        int faculty_id FK "stored from student"
        float credits_snapshot "NOT NULL, > 0"
        varchar state "NOT NULL (enrolled/dropped/cancelled)"
        varchar enrollment_type "NOT NULL"
        varchar idempotency_key "PARTIAL UNIQUE per student+semester"
        timestamp enrolled_at "NOT NULL"
        int enrolled_by_id FK
        timestamp dropped_at
        int dropped_by_id FK
        varchar drop_reason
        timestamp cancelled_at
        int cancelled_by_id FK
        varchar cancel_reason
        varchar student_code "compute_sudo, store"
        varchar student_name "compute_sudo, store"
        varchar section_code "compute_sudo, store"
        varchar section_name "compute_sudo, store"
        varchar course_code "compute_sudo, store"
        varchar course_name "compute_sudo, store"
        varchar semester_code "compute_sudo, store"
        varchar semester_name "compute_sudo, store"
        varchar lecturer_name "compute_sudo, store"
        varchar schedule_summary "compute_sudo, store"
    }
```

---

## 3. Data Dictionary & Public APIs

> **Quy ước hằng số nhóm quyền Field-Level ACL (`groups`) trong `tbu_enrollment`:**
> - `OFFICE_ADMIN = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office'`
> - `ACADEMIC_INTERNAL = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'`
> - `ACADEMIC_FINANCE = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant'`
> - `STUDENT_READ_GROUPS = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant,tbu_base.group_tbu_student'` *(loại trừ `group_tbu_lecturer` vì GV không có `ir.access` trên `tbu.student`)*
> - `SECTION_READ_GROUPS = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_lecturer'` *(loại trừ `student` để không lỗi khi lớp chuyển `locked`/`closed`, loại trừ `accountant` vì Kế toán không có `ir.access` trên `tbu.class.section`, loại trừ `faculty_leader` để không lỗi nếu SV Khoa mình đăng ký môn `is_shared` của Khoa khác)*

### 3.1. Model `tbu.enrollment.period` (Đợt đăng ký tín chỉ)

- **Bảng PostgreSQL:** `tbu_enrollment_period`
- **`_description`:** `Đợt đăng ký tín chỉ`
- **`_rec_name`:** `'display_name'` (`f'[{rec.code}] {rec.name}'`)
- **`_rec_names_search`:** `['code', 'name', 'semester_code', 'semester_name']`
- **`_order`:** `'start_datetime desc, id desc'`
- **`_log_access`:** `True`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` / Thuộc tính / Compute | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã đợt đăng ký (vd `DKTC-2026-1-D1`), regex `^[A-Za-z0-9_.-]+$`, duy nhất không phân biệt hoa/thường |
| `name` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Tên đợt đăng ký tín chỉ |
| `semester_id` | `fields.Many2one('tbu.semester')` | `True` | `True` | `'restrict'` | — | `groups=ACADEMIC_INTERNAL`, `domain="[('active', '=', True)]"` | Học kỳ áp dụng đợt đăng ký |
| `cohort_ids` | `fields.Many2many('tbu.cohort')` | `False` | — | — | — | `relation='tbu_enrollment_period_cohort_rel'`, `groups=ACADEMIC_INTERNAL`, `domain="[('active', '=', True)]"` | Các khóa tuyển sinh được phép đăng ký; để trống = áp dụng cho mọi khóa |
| `start_datetime` | `fields.Datetime` | `True` | `True` | — | — | — | Thời điểm bắt đầu cho phép đăng ký |
| `end_datetime` | `fields.Datetime` | `True` | `True` | — | — | — | Thời điểm kết thúc đăng ký mới (`> start_datetime`) |
| `allow_drop_until` | `fields.Datetime` | `False` | `False` | — | `False` | — | Hạn chót cho phép rút/đổi học phần (`>= start_datetime`). Nếu trống, dùng `end_datetime` |
| `min_credits` | `fields.Float` | `True` | `False` | — | *(từ `tbu.system.parameter` `tbu.enrollment.default_min_credits`)* | `digits=(5, 2)` | Số tín chỉ tối thiểu trong học kỳ của đợt (`>= 0`) |
| `max_credits` | `fields.Float` | `True` | `False` | — | *(từ `tbu.system.parameter` `tbu.enrollment.default_max_credits`)* | `digits=(5, 2)` | Số tín chỉ tối đa trong học kỳ của đợt (`> 0` và `>= min_credits`) |
| `enforce_prerequisites` | `fields.Boolean` | `True` | `False` | — | `True` | — | Bật kiểm tra tiên quyết / học trước / song hành qua `tbu.academic.record` |
| `allow_retake` | `fields.Boolean` | `True` | `False` | — | `True` | — | Cho phép đăng ký học lại / học cải thiện môn đã có kết quả `official` |
| `allow_cross_curriculum` | `fields.Boolean` | `True` | `False` | — | `False` | — | Cho phép đăng ký học phần ngoài CTĐT đã phê duyệt của sinh viên |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('open','Đang mở'), ('closed','Đã đóng'), ('cancelled','Đã hủy')]`, `readonly=True`, `copy=False` | Trạng thái vòng đời đợt đăng ký |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ hoạt động |
| `note` | `fields.Text` | `False` | `False` | — | `False` | `groups=ACADEMIC_INTERNAL` | Ghi chú nội bộ |
| `semester_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Mã học kỳ an toàn cho Portal |
| `semester_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Tên học kỳ an toàn cho Portal |
| `cohort_names` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Danh sách tên khóa an toàn (`'Tất cả khóa'` khi `cohort_ids` rỗng) |
| `enrollment_count` | `fields.Integer` | `False` | `False` | — | — | `compute='_compute_enrollment_count'`, `store=False`, `groups=ACADEMIC_INTERNAL` | Số lượt đăng ký đang hiệu lực thuộc đợt |
| `opened_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Người mở đợt |
| `opened_at` | `fields.Datetime` | `False` | `False` | — | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Thời điểm mở đợt |
| `closed_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Người đóng đợt |
| `closed_at` | `fields.Datetime` | `False` | `False` | — | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Thời điểm đóng đợt |
| `cancelled_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Người hủy đợt |
| `cancelled_at` | `fields.Datetime` | `False` | `False` | — | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Thời điểm hủy đợt |

> **Lưu ý `_has_field_access` trên `tbu.enrollment.period`:** Chặn ghi trực tiếp (`operation == 'write'` với `not self.env.su`) vào `semester_code`, `semester_name`, `cohort_names` và toàn bộ trường audit `opened_*`/`closed_*`/`cancelled_*`.

### 3.2. Model `tbu.enrollment` (Bản ghi đăng ký học phần)

- **Bảng PostgreSQL:** `tbu_enrollment`
- **`_description`:** `Đăng ký học phần`
- **`_rec_name`:** `'display_name'` (`f'[{rec.student_code}] {rec.section_code} ({rec.semester_code})'`)
- **`_rec_names_search`:** `['student_code', 'student_name', 'section_code', 'course_code', 'course_name', 'semester_code']`
- **`_order`:** `'semester_id desc, student_code asc, course_code asc, id desc'`
  - *Lưu ý `_order_to_sql`:* Nếu người gọi không có quyền đọc `semester_id` (`group_tbu_student`, `group_tbu_lecturer`), tự động chuyển `_order` mặc định sang `'semester_code desc, student_code asc, course_code asc, id desc'` (tương tự `tbu.class.section._order_to_sql`) để tránh `AccessError` khi search/render!

> **Quyết định Kiến trúc về `faculty_id` (Scope `Lãnh đạo Khoa`):**
> `faculty_id` trên `tbu.enrollment` được định nghĩa bằng **`related='student_id.faculty_id'`** (`store=True`, `readonly=True`, `index=True`, `ondelete='restrict'`), tức **Khoa quản lý Ngành của sinh viên**.
> - **Lý do kỹ thuật & nghiệp vụ:**
>   1. Đồng bộ 100% với `tbu.student` (`tbu_people`) và `tbu.academic.record` (`tbu_records`): `Lãnh đạo Khoa` cần quản lý và theo dõi toàn bộ tình hình đăng ký học phần của sinh viên thuộc Khoa mình (kể cả khi sinh viên đăng ký học phần đại cương/dùng chung `is_shared=True` do Khoa khác phụ trách).
>   2. Trong `tbu_people`, `tbu.student` bị cô lập theo `student.faculty_id` (`access_tbu_student_faculty_leader`). Nếu `tbu.enrollment.faculty_id` lấy theo `section_id.faculty_id`, Lãnh đạo Khoa A có thể đọc bản ghi `tbu.enrollment` của sinh viên Khoa B học môn của Khoa A và gặp `AccessError` khi chạm `student_id`. Gắn theo `student_id.faculty_id` đảm bảo `faculty_leader` luôn có quyền đọc hợp lệ `student_id` và cô lập tuyệt đối sinh viên Khoa khác.
>   3. Để Lãnh đạo Khoa đọc bản ghi đăng ký của sinh viên Khoa mình học môn của Khoa khác mà không lỗi trên `section_id`/`course_id`, các trường `section_id` và `course_id` được bảo vệ bằng Field ACL (`groups`), trong khi `section_code`, `section_name`, `course_code`, `course_name`, `lecturer_name`, `schedule_summary` là Safe Labels (`compute_sudo=True`, `store=True`).

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` / Thuộc tính / Compute | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `student_id` | `fields.Many2one('tbu.student')` | `True` | `True` | `'restrict'` | — | `groups=STUDENT_READ_GROUPS` | Sinh viên đăng ký |
| `section_id` | `fields.Many2one('tbu.class.section')` | `True` | `True` | `'restrict'` | — | `groups=SECTION_READ_GROUPS` | Lớp học phần đăng ký |
| `period_id` | `fields.Many2one('tbu.enrollment.period')` | `True` | `True` | `'restrict'` | — | `groups=ACADEMIC_INTERNAL` | Đợt đăng ký phát sinh bản ghi |
| `semester_id` | `fields.Many2one('tbu.semester')` | `False` | `True` | `'restrict'` | — | `related='section_id.semester_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_FINANCE` | Học kỳ (đồng bộ lưu trữ từ lớp học phần phục vụ partial unique index & truy vấn) |
| `course_id` | `fields.Many2one('tbu.course')` | `False` | `True` | `'restrict'` | — | `related='section_id.course_id'`, `store=True`, `readonly=True`, `groups=OFFICE_ADMIN` | Học phần (đồng bộ lưu trữ từ lớp học phần phục vụ partial unique index chống trùng môn cùng kỳ) |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `related='student_id.faculty_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_FINANCE` | Khoa quản lý sinh viên (phục vụ `ir.access` của `Lãnh đạo Khoa`) |
| `credits_snapshot` | `fields.Float` | `True` | `False` | — | — | `digits=(5, 2)`, `readonly=True`, `copy=False` | Số tín chỉ chụp từ `course_id.credits` lúc đăng ký (`> 0`); bất biến phục vụ `P09 tbu_finance` |
| `state` | `fields.Selection` | `True` | `True` | — | `'enrolled'` | `[('enrolled','Đã đăng ký'), ('dropped','Đã rút'), ('cancelled','Đã hủy')]`, `readonly=True`, `copy=False` | Trạng thái đăng ký |
| `enrollment_type` | `fields.Selection` | `True` | `True` | — | `'normal'` | `[('normal','Đăng ký lần đầu'), ('retake','Học lại'), ('improvement','Học cải thiện'), ('override','Đặc cách / Phòng Đào tạo')]`, `readonly=True` | Phân loại lượt đăng ký |
| `idempotency_key` | `fields.Char` | `False` | `True` | — | `False` | `trim=True`, `copy=False`, `groups=ACADEMIC_INTERNAL` | Khóa chống gửi trùng / retry theo `(student_id, semester_id, idempotency_key)` |
| `enrolled_at` | `fields.Datetime` | `True` | `False` | — | `fields.Datetime.now` | `readonly=True`, `copy=False` | Thời điểm đăng ký |
| `enrolled_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Tài khoản thực hiện đăng ký |
| `dropped_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False` | Thời điểm rút học phần |
| `dropped_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Tài khoản thực hiện rút |
| `drop_reason` | `fields.Char` | `False` | `False` | — | `False` | `trim=True`, `readonly=True`, `copy=False` | Lý do rút học phần |
| `cancelled_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False` | Thời điểm hủy bản ghi |
| `cancelled_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `groups=ACADEMIC_INTERNAL`, `readonly=True`, `copy=False` | Tài khoản thực hiện hủy |
| `cancel_reason` | `fields.Char` | `False` | `False` | — | `False` | `trim=True`, `readonly=True`, `copy=False` | Lý do hủy bản ghi |
| `student_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Mã sinh viên an toàn cho Portal/GV/Kế toán |
| `student_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Họ tên sinh viên an toàn cho Portal/GV/Kế toán |
| `section_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Mã lớp học phần an toàn |
| `section_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Tên lớp học phần an toàn |
| `course_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Mã học phần an toàn |
| `course_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Tên học phần an toàn |
| `semester_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Mã học kỳ an toàn |
| `semester_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Tên học kỳ an toàn |
| `lecturer_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Tên giảng viên phụ trách chính an toàn |
| `schedule_summary` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Tóm tắt TKB tính trực tiếp dưới `compute_sudo=True` từ `section_id.schedule_ids` (không gọi `section.schedule_summary` vì `section.schedule_summary` phụ thuộc `uid`) |

> **Lưu ý `_has_field_access` trên `tbu.enrollment`:** Chặn ghi trực tiếp (`operation == 'write'` với `not self.env.su`) lên toàn bộ các trường `related` lưu trữ (`semester_id`, `course_id`, `faculty_id`), `credits_snapshot`, `state`, `enrollment_type`, `idempotency_key`, các trường audit (`enrolled_*`, `dropped_*`, `cancelled_*`), và toàn bộ 10 trường Safe Labels (`student_code`..`schedule_summary`).

### 3.3. Mở rộng Kỹ thuật `enrollment_lock_version` trên `tbu.student` và `tbu.class.section`

Khai báo AbstractModel `tbu.enrollment.lock.resource` (tương tự `tbu.scheduling.resource`):
- Field duy nhất: `enrollment_lock_version = fields.Integer('Phiên bản khóa đăng ký', default=0, copy=False, readonly=True, groups=OFFICE_ADMIN)`.
- `_has_field_access`: chặn hoàn toàn `operation == 'write'` trên `enrollment_lock_version` từ ORM/RPC.
- Kế thừa áp dụng vào `_inherit = ['tbu.student', 'tbu.enrollment.lock.resource']` và `_inherit = ['tbu.class.section', 'tbu.enrollment.lock.resource']`.
- Trường này **không** đưa lên view và **không** làm thay đổi `ir.access` của `tbu_people` hay `tbu_scheduling`.

### 3.4. Public APIs trên `tbu.enrollment` (Chuẩn bị cho Portal, `P08`, `P09`)

Tất cả các API dưới đây kiểm tra quyền caller tường minh trước khi thực thi bất kỳ logic nào:

1. **`register_enrollment(self, student, section, period=None, idempotency_key=None, allow_override=False)` (`@api.model`)**
   - **Quyền gọi:**
     - `env.su` hoặc `group_tbu_academic_office`: được phép đăng ký cho bất kỳ sinh viên hợp lệ; chỉ `academic_office`/`su` mới được truyền `allow_override=True`.
     - `group_tbu_student`: chỉ được phép khi `student.check_access('read')`, `student.user_id == env.user`, `student.active == True`, và `allow_override is False`; nếu sai hoặc SV truyền `allow_override=True` -> `AccessError`.
     - Mọi vai trò khác -> `AccessError`.
   - **Tham số:** `student` (`tbu.student` hoặc `int`), `section` (`tbu.class.section` hoặc `int`), `period` (`tbu.enrollment.period` hoặc `int` hoặc `None` — tự xác định đợt đang mở phù hợp với `semester_id` và `student.cohort_id`), `idempotency_key` (`str` tối đa 128 ký tự hoặc `None`), `allow_override` (`bool`).
   - **Đầu ra:** Bản ghi `tbu.enrollment` (mới tạo hoặc bản ghi đã tồn tại ứng với `idempotency_key`), trong ngữ cảnh `self.env` của người gọi.

2. **`drop_enrollment(self, enrollment=None, reason='', ignore_min_credits=False)`**
   - Cho phép gọi dạng `enrollment.drop_enrollment(reason=...)` hoặc `env['tbu.enrollment'].drop_enrollment(enrollment_id, reason=...)`.
   - **Quyền gọi:** `env.su` hoặc `group_tbu_academic_office` (duy nhất được truyền `ignore_min_credits=True`), hoặc `group_tbu_student` chính chủ (`enrollment.student_id.user_id == env.user`). Nhóm khác -> `AccessError`.
   - **Đầu ra:** `True` sau khi chuyển `enrolled -> dropped`, giảm `enrolled_count`, tăng `enrollment_lock_version`.

3. **`swap_section(self, old_enrollment, new_section, idempotency_key=None)` (`@api.model`)**
   - **Quyền gọi:** Tương tự `register_enrollment` (chính chủ `group_tbu_student` hoặc `group_tbu_academic_office`).
   - **Đầu ra:** Bản ghi `tbu.enrollment` mới cho `new_section` (sau khi chuyển `old_enrollment` sang `dropped`, giữ nguyên tính nguyên tử toàn phần và anti-deadlock).

4. **`get_student_enrollments(self, student, semester=None, states=('enrolled',))` (`@api.model`)**
   - **Quyền gọi:** Kiểm tra `self.check_access('read')`, `student.check_access('read')`, và nếu là `group_tbu_student` bắt buộc `student.user_id == env.user`.
   - **Truy vấn:** Dùng `self.search(...)` bằng quyền người gọi (không `.sudo()`); nếu truyền `semester` thì đối chiếu qua `semester_id` nội bộ bằng SQL trên các `id` đã qua `ir.access` (hoặc `semester_code`) để không lỗi `check_field_access` khi người gọi là SV Portal (`semester_id` có `groups=ACADEMIC_FINANCE`).
   - **Đầu ra:** Recordset `tbu.enrollment`.

5. **`get_student_schedule_entries(self, student, semester=None)` (`@api.model`)**
   - **Quyền gọi:** Như `get_student_enrollments`.
   - **Logic:** Lấy các `tbu.enrollment` có `state = 'enrolled'` của `student` qua `get_student_enrollments()`. Sau khi đã xác thực chính chủ và giới hạn tập ID lớp đúng các lớp SV đang `enrolled`, đọc có kiểm soát các buổi `tbu.class.schedule` thuộc các lớp đó (`section_state in ('open', 'locked', 'closed')`, `section_id.active = True`) và trả về `list[dict]` các trường an toàn (`enrollment_id`, `section_code`, `section_name`, `course_code`, `course_name`, `semester_code`, `semester_name`, `day_of_week`, `slot_label`, `start_minute`, `end_minute`, `start_date`, `end_date`, `room_code`, `room_name`, `lecturer_name`, `section_state`), sắp xếp theo `(day_of_week, start_minute, start_date)`.

6. **`_read_enrollment_keys(self)` (Internal helper cho `P08`/`P09` & controller nội bộ)**
   - Kiểm tra `self.check_access('read')`, flush `['student_id', 'section_id', 'semester_id', 'course_id']` và trả `{enrollment_id: (student_id, section_id, semester_id, course_id)}` chỉ cho các bản ghi đã qua `ir.access` của caller (tương tự `tbu.class.section._read_reference_keys`).

---

## 4. Ràng buộc Dữ liệu, Cơ chế Khóa Giao dịch & Kiểm soát `.sudo()`

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)

Tuân thủ Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` — tên bắt đầu bằng `_` và không kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Loại (`table_objects.py`) | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|---|
| `tbu.enrollment.period` | `_code_lower_uniq` | `models.UniqueIndex` | `'(LOWER(code))'` | `'Mã đợt đăng ký tín chỉ đã tồn tại (không phân biệt chữ hoa/thường).'` |
| `tbu.enrollment.period` | `_datetime_range_check` | `models.Constraint` | `'CHECK (end_datetime > start_datetime)'` | `'Thời điểm kết thúc đợt đăng ký phải lớn hơn thời điểm bắt đầu.'` |
| `tbu.enrollment.period` | `_drop_until_check` | `models.Constraint` | `'CHECK (allow_drop_until IS NULL OR allow_drop_until >= start_datetime)'` | `'Hạn rút học phần phải lớn hơn hoặc bằng thời điểm bắt đầu đợt đăng ký.'` |
| `tbu.enrollment.period` | `_credits_bounds_check` | `models.Constraint` | `'CHECK (min_credits >= 0 AND max_credits > 0 AND max_credits >= min_credits)'` | `'Hạn mức tín chỉ của đợt đăng ký không hợp lệ.'` |
| `tbu.enrollment.period` | `_semester_state_idx` | `models.Index` | `'(semester_id, state, active)'` | *(Index tra cứu đợt đăng ký theo học kỳ & trạng thái)* |
| `tbu.enrollment` | `_student_section_enrolled_uniq` | `models.UniqueIndex` | `"(student_id, section_id) WHERE state = 'enrolled'"` | `'Sinh viên đã đăng ký vào lớp học phần này.'` |
| `tbu.enrollment` | `_student_semester_course_enrolled_uniq` | `models.UniqueIndex` | `"(student_id, semester_id, course_id) WHERE state = 'enrolled'"` | `'Sinh viên đã đăng ký một lớp khác của cùng học phần trong học kỳ này.'` |
| `tbu.enrollment` | `_student_semester_idempotency_uniq` | `models.UniqueIndex` | `"(student_id, semester_id, idempotency_key) WHERE idempotency_key IS NOT NULL AND idempotency_key <> ''"` | `'Yêu cầu đăng ký trùng mã idempotency_key trong học kỳ này.'` |
| `tbu.enrollment` | `_credits_snapshot_positive_check` | `models.Constraint` | `'CHECK (credits_snapshot > 0)'` | `'Số tín chỉ ghi nhận khi đăng ký phải lớn hơn 0.'` |
| `tbu.enrollment` | `_student_semester_state_idx` | `models.Index` | `'(student_id, semester_id, state)'` | *(Index tính tổng tín chỉ & TKB đang đăng ký của SV)* |
| `tbu.enrollment` | `_section_state_idx` | `models.Index` | `'(section_id, state)'` | *(Index đếm/liệt kê SV của lớp học phần)* |
| `tbu.enrollment` | `_faculty_state_idx` | `models.Index` | `'(faculty_id, semester_id, state)'` | *(Index cô lập theo Khoa cho Lãnh đạo Khoa)* |

### 4.2. Ràng buộc mức ORM (`@api.constrains`) & Bất biến `write` / `unlink`

1. **Trên `tbu.enrollment.period`:**
   - `@api.constrains('code')`: kiểm tra `code` khớp `^[A-Za-z0-9_.-]+$`.
   - `@api.constrains('start_datetime', 'end_datetime', 'allow_drop_until', 'min_credits', 'max_credits')`: kiểm tra tương ứng với CHECK SQL.
   - `write(vals)`: chặn sửa `state` trực tiếp (ngoài các phương thức `action_*`); khi `closed`/`cancelled` cấm sửa mọi trường (`UserError`); khi `open` cấm đổi `semester_id`, `code` hoặc `active=False` nếu đã có `tbu.enrollment` tham chiếu.
   - `@api.ondelete(at_uninstall=False)`: chỉ cho phép xóa ở `state == 'draft'` khi chưa có `tbu.enrollment`.
2. **Trên `tbu.enrollment`:**
   - `create(vals_list)`: kiểm tra `self.check_access('create')` (chỉ `academic_office` có `c`), và định tuyến qua bộ máy khóa `_execute_register(...)` thay vì chèn trực tiếp bỏ qua kiểm tra sĩ số/tín chỉ/trùng lịch!
   - `write(vals)`: cấm sửa trực tiếp từ ORM/RPC (`UserError`: *"Không thể sửa trực tiếp bản ghi đăng ký. Hãy dùng thao tác Rút học phần, Đổi lớp hoặc Hủy."*). Chỉ `drop_enrollment()`, `swap_section()`, và `action_cancel()` được phép gọi `super(TbuEnrollment, ...).write(...)` sau khi khóa giao dịch và xác thực quyền.
   - `@api.ondelete(at_uninstall=False)`: cấm tuyệt đối `unlink()` (`UserError`: *"Không thể xóa bản ghi đăng ký học phần để bảo toàn lịch sử học vụ và đối soát học phí."*).
   - `@api.constrains('idempotency_key')`: độ dài `<= 128` ký tự, không chứa ký tự điều khiển.

### 4.3. Giao thức Khóa Giao dịch Toàn cục (Anti-Deadlock + Anti-Oversell + Anti-Over-Credit)

Mọi tác vụ thay đổi trạng thái đăng ký (`register_enrollment`, `drop_enrollment`, `swap_section`, `action_cancel`) **BẮT BUỘC** thực thi trong cùng giao dịch theo đúng 4 bước dưới đây (sau khi xác thực quyền caller):

1. **Bước 1 — Khóa bản ghi Sinh viên trước (`tbu_student`):**
   ```sql
   SELECT id FROM tbu_student WHERE id = %s FOR UPDATE
   ```
   - Bảo vệ đồng thời: tổng tín chỉ `[min_credits, max_credits]` của sinh viên trong học kỳ, kiểm tra không trùng môn học trong cùng kỳ, kiểm tra trùng TKB giữa các lớp sinh viên đang `enrolled`, và xử lý `idempotency_key` khi 1 sinh viên gửi nhiều request song song.
2. **Bước 2 — Khóa các Lớp học phần liên quan theo thứ tự `id` tăng dần (`tbu_class_section`):**
   ```sql
   SELECT id FROM tbu_class_section WHERE id IN %s ORDER BY id ASC FOR UPDATE
   ```
   - Với `register_enrollment` / `drop_enrollment` / `action_cancel`: danh sách gồm `(section_id,)`.
   - Với `swap_section(old_enrollment, new_section)`: danh sách gồm `tuple(sorted({old_section_id, new_section_id}))`.
   - Vì **mọi** giao dịch đều khóa theo đúng thứ tự toàn cục `(tbu_student) -> (tbu_class_section ORDER BY id ASC)`, đồ thị chờ không bao giờ có chu trình -> **0 deadlock** kể cả khi 2 SV đổi chéo `(A -> B)` và `(B -> A)` đồng thời.
3. **Bước 3 — Thực thi đầy đủ chuỗi kiểm tra (trong cùng transaction đã khóa):**
   - **Idempotency (chỉ `register_enrollment` & `swap_section`):** nếu `idempotency_key` khác rỗng và đã tồn tại bản ghi khớp `(student_id, semester_id, idempotency_key)` -> trả ngay bản ghi đó, **không** tăng `enrolled_count`.
   - **Hợp lệ đợt & sinh viên:** `period.state == 'open'`, `period.active == True`, `start_datetime <= now <= end_datetime` (hoặc `<= effective_drop_until` khi rút); `student.active == True`, `student.academic_status == 'studying'`; nếu `period.cohort_ids` khác rỗng thì `student.cohort_id in period.cohort_ids`.
   - **Hợp lệ lớp học phần:** `section.state == 'open'`, `section.active == True`, `section.semester_id == period.semester_id`, `section.enrolled_count < section.max_capacity` (bất biến sĩ số này không bao giờ được bỏ qua, kể cả khi `allow_override=True`).
   - **Không trùng lớp / trùng môn:** chưa có bản ghi `enrolled` của `student` trong `section` hoặc cùng `(student_id, semester_id, course_id)` (với `swap_section`, bỏ qua `old_enrollment` sẽ được rút trước khi tạo mới).
   - **Quy chế học phần:**
     - *Tiên quyết / Học trước / Song hành:* Khi `period.enforce_prerequisites` là `True` (và không `allow_override`): gọi `tbu.academic.record.check_student_prerequisites(student, course, semester)` (KHÔNG `.sudo()`). Nếu `missing_prerequisites` hoặc `missing_previous` khác rỗng -> `ValidationError`. Với `missing_corequisites`: kiểm tra sinh viên có đang `enrolled` trong cùng `semester_id` cho môn song hành (hoặc học phần tương đương `equivalent_course_ids`) hay không; nếu thiếu -> `ValidationError`.
     - *Học lại / Học cải thiện:* Tra cứu bản ghi `official` của `(student, course)` (và các học phần tương đương đã đạt qua `get_student_passed_course_ids(student, include_equivalents=True, target_date=semester.start_date)`). Nếu đã từng học (`is_passed=True` hoặc `is_passed=False`) mà `period.allow_retake == False` (và không `allow_override`) -> `ValidationError`; ngược lại tự gán `enrollment_type = 'improvement'` (nếu đã đạt) hoặc `'retake'` (nếu từng học nhưng chưa đạt) hoặc `'normal'` (chưa học).
     - *Chương trình đào tạo:* Khi `period.allow_cross_curriculum == False` (và không `allow_override`): lấy CTĐT duyệt `tbu.curriculum.get_approved_curriculum(student.major_id.id, student.cohort_id.id)`, gọi `contains_course(course.id, include_equivalents=True, target_date=semester.start_date)`; nếu không có CTĐT duyệt hoặc `matched == False` -> `ValidationError`.
   - **Hạn mức tín chỉ:**
     - Khi đăng ký / đổi lớp (không `allow_override`): `new_total = current_enrolled_credits - dropped_credits + new_credits <= period.max_credits`.
     - Khi rút / đổi lớp (không `ignore_min_credits`): nếu `period.min_credits > 0` và `current_enrolled_credits >= period.min_credits` và `new_total < period.min_credits` -> `ValidationError`.
     - Khi rút / đổi sang môn khác (khi `period.enforce_prerequisites` bật và không `ignore_min_credits`): kiểm tra không còn môn `enrolled` nào khác trong cùng kỳ yêu cầu môn sắp rút làm `corequisite` (trừ khi đã có trong `tbu.academic.record`).
   - **Trùng thời khóa biểu:** Gọi `new_section.sudo().check_sections_time_conflict((current_enrolled_sections - old_section).sudo())`; nếu trả về xung đột khác rỗng (và không `allow_override`) -> `ValidationError` kèm mã lớp và khung giờ bị trùng.
4. **Bước 4 — Ghi bản ghi, Cập nhật Nguyên tử & Bump MVCC `enrollment_lock_version`:**
   - Trong `swap_section`: chuyển `old_enrollment` sang `dropped` và gọi `old_enrollment.flush_recordset(['state'])` **trước** khi tạo `new_enrollment` (để giải phóng partial unique index `_student_semester_course_enrolled_uniq` khi đổi nhóm cùng học phần).
   - Tạo `tbu.enrollment` (hoặc ghi `dropped`/`cancelled`) rồi gọi `self.env.flush_all()`.
   - Thực thi SQL nguyên tử:
     ```sql
     UPDATE tbu_class_section
        SET enrolled_count = enrolled_count + %s,
            enrollment_lock_version = COALESCE(enrollment_lock_version, 0) + 1
      WHERE id = %s;

     UPDATE tbu_student
        SET enrollment_lock_version = COALESCE(enrollment_lock_version, 0) + 1
      WHERE id = %s;
     ```
   - **Chỉ invalidate đúng các trường bị SQL update:**
     ```python
     student.invalidate_recordset(['enrollment_lock_version'], flush=False)
     sections.invalidate_recordset(['enrollment_lock_version', 'enrolled_count'], flush=False)
     ```
   - **TUYỆT ĐỐI KHÔNG** cập nhật hay `invalidate_recordset(['write_date'])`.
   - **Hiệu ứng dưới `REPEATABLE READ`:** Khi giao dịch thắng cuộc `T1` commit, mọi giao dịch đồng thời `T2` đang đợi trên `SELECT ... FOR UPDATE` (cùng `student_id` hoặc cùng `section_id`) sẽ nhận ngay `psycopg2.errors.SerializationFailure` thay vì chạy tiếp trên snapshot cũ (*Snapshot Skew*). Trên HTTP/RPC, `odoo.http.retrying()` tự động rollback và thử lại với snapshot mới để trả kết quả idempotent hoặc `ValidationError` sạch.

### 4.4. Bảng Giải trình `.sudo()` có Kiểm soát (Tuân thủ `AGENTS.md` & `tbu-security-matrix`)

| Vị trí sử dụng `.sudo()` | Lý do kỹ thuật bắt buộc | Điều kiện xác thực caller TRƯỚC khi gọi `.sudo()` | Biện pháp chống rò rỉ dữ liệu |
|---|---|---|---|
| `tbu.enrollment` (`compute_sudo=True`, `store=True` trên Safe Labels) | Bảo toàn `TC-CAT-09`, `TC-CUR-09`, `TC-PEO-09`, `TC-SCH-08`: SV/GV/Kế toán không có `ir.access` đọc trực tiếp `tbu.course`, `tbu.semester`, `tbu.room`, `tbu.class.section` (khi `locked`/`closed`) | Không áp dụng trên input người dùng; chỉ chạy ở compute ORM lưu chuỗi hiển thị vào `tbu_enrollment` | Chỉ lưu chuỗi nhãn tĩnh (`*_code`, `*_name`, `schedule_summary`), không lưu PII, `_has_field_access` chặn RPC `write` |
| `register_enrollment` / `drop_enrollment` / `swap_section` | `group_tbu_student` chỉ có quyền `r` trên `tbu.enrollment` (`ir.access.csv`), không có `c/u` trực tiếp lên `tbu.enrollment` / `tbu.class.section` / `tbu.curriculum`; và SV cần kiểm tra trùng lịch cả với lớp đã `enrolled` nhưng chuyển sang `locked` | Xác thực `_is_tbu_portal_student()` / `student.check_access('read')` + `student.user_id == env.user` (hoặc `group_tbu_academic_office`); chặn mọi nhóm khác bằng `AccessError`; `allow_override` chỉ cho `academic_office` | Không trả bất kỳ record `tbu.curriculum`/`tbu.class.schedule`/`tbu.student` nào khác ra ngoài; không gọi `.sudo()` khi gọi `tbu.academic.record.check_student_prerequisites()` |
| `get_student_schedule_entries` & Eligibility View trên Portal SV | Sinh viên cần xem thời khóa biểu các lớp **đã đăng ký** ngay cả khi lớp chuyển sang `locked`/`closed`, và xem trạng thái điều kiện CTĐT trên màn hình đăng ký mà không nới `ir.access` của `tbu_scheduling`/`tbu_curriculum` | `self.check_access('read')`, `student.check_access('read')`, `student.user_id == env.user`; truy vấn `tbu.enrollment` của SV hoàn toàn **KHÔNG `.sudo()`** | Chỉ đọc `tbu.class.schedule` khớp chính xác danh sách `section_id` đã `enrolled` của chính SV đó (`section_state in ('open','locked','closed')`), trả về `list[dict]` Safe Labels (không trả M2O record) |
| Portal Giảng viên (`/my/tbu/lecturer/*`) | **KHÔNG DÙNG `.sudo()`** | `_require_tbu_lecturer()` | Chạy 100% dưới `request.env` nhờ `ir.access` của `tbu_scheduling` và `tbu_enrollment` |

---

## 5. State Machine

### 5.1. Vòng đời `tbu.enrollment.period` (Đợt đăng ký tín chỉ)

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo mới (Phòng Đào tạo)
    draft --> open : action_open()\n[Học kỳ open, active=True]
    open --> closed : action_close()\n[Kết thúc đợt đăng ký]
    draft --> cancelled : action_cancel()\n[Chưa có SV enrolled]
    open --> cancelled : action_cancel()\n[Chưa có SV enrolled]
    closed --> [*] : Bất biến
    cancelled --> [*] : Bất biến
```

| Chuyển trạng thái | Phương thức | Điều kiện tiên quyết | Tác vụ phụ & Audit | Nhóm quyền |
|---|---|---|---|---|
| `[*] -> draft` | `create()` | Hợp lệ `code`, `end_datetime > start_datetime`, `max_credits >= min_credits` | Ép `state = 'draft'`, xóa sạch trường audit | `group_tbu_academic_office` |
| `draft -> open` | `action_open()` | `state == 'draft'`, `active == True`, `semester_id.state == 'open'`, mọi `cohort_ids` `active == True` | Đặt `state = 'open'`, ghi `opened_by_id`, `opened_at` | `group_tbu_academic_office` |
| `open -> closed` | `action_close()` | `state == 'open'` | Đặt `state = 'closed'`, ghi `closed_by_id`, `closed_at` | `group_tbu_academic_office` |
| `draft / open -> cancelled` | `action_cancel()` | `state in ('draft', 'open')`, chưa có `tbu.enrollment` ở trạng thái `enrolled` | Đặt `state = 'cancelled'`, ghi `cancelled_by_id`, `cancelled_at` | `group_tbu_academic_office` |

### 5.2. Vòng đời `tbu.enrollment` (Bản ghi đăng ký học phần)

```mermaid
stateDiagram-v2
    [*] --> enrolled : register_enrollment() / swap_section()\n[Khóa SV -> Lớp, đủ điều kiện, còn chỗ]
    enrolled --> dropped : drop_enrollment() / swap_section()\n[Khóa SV -> Lớp, trong hạn rút & đủ min_credits]
    enrolled --> cancelled : action_cancel(reason)\n[Phòng Đào tạo hủy kèm lý do]
    dropped --> [*] : Bất biến (Giữ dấu vết đối soát học phí P09)
    cancelled --> [*] : Bất biến
```

---

## 6. Ma trận Phân quyền 6 Vai trò & `security/ir.access.csv` (Odoo 20.0, ADR-006)

### 6.1. Bảng Ma trận Quyền (Model × 6 Vai trò + Default-Deny)

| Model | `Phòng Đào tạo` | `Admin kỹ thuật` | `Lãnh đạo Khoa` | `Kế toán` | `Giảng viên` (Portal) | `Sinh viên` (Portal) | `base.group_user` / `portal` thuần |
|---|---|---|---|---|---|---|---|
| `tbu.enrollment.period` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`semester_id.state in ('open', 'closed')`) | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | `r` (`state = 'open'` & `active = True`) | **Cấm (`0` quyền)** |
| `tbu.enrollment` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids.ids`) | `r` (`state in ('enrolled', 'dropped')`, chuẩn bị `P09`) | `r` (`state = 'enrolled'` của lớp mình dạy ở trạng thái `open`/`locked`/`closed`) | `r` (`student_id.user_id = user.id`; ghi qua Portal POST có xác thực & khóa DB) | **Cấm (`0` quyền)** |

> **Khẳng định bảo toàn hợp đồng `P02`–`P06`:** `tbu_enrollment/security/ir.access.csv` **CHỈ** khai báo quyền cho `tbu.enrollment.period` và `tbu.enrollment`; tuyệt đối không thêm bất kỳ dòng quyền nào lên `tbu_catalog`, `tbu_curriculum`, `tbu_people`, `tbu_records`, hoặc `tbu_scheduling` (bảo toàn 100% `TC-CAT-09`, `TC-CUR-09`, `TC-PEO-09`, `TC-SCH-08`).

### 6.2. Nội dung `security/ir.access.csv` (Chuẩn 6 cột Odoo 20.0)

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_enrollment_period_academic_office,tbu.enrollment.period academic_office,tbu.enrollment.period,tbu_base.group_tbu_academic_office,crud,
access_tbu_enrollment_period_sys_admin,tbu.enrollment.period sys_admin read,tbu.enrollment.period,tbu_base.group_tbu_sys_admin,r,
access_tbu_enrollment_period_faculty_leader,tbu.enrollment.period faculty_leader read published,tbu.enrollment.period,tbu_base.group_tbu_faculty_leader,r,"[('semester_id.state', 'in', ('open', 'closed'))]"
access_tbu_enrollment_period_student,tbu.enrollment.period student read open,tbu.enrollment.period,tbu_base.group_tbu_student,r,"[('state', '=', 'open'), ('active', '=', True)]"
access_tbu_enrollment_academic_office,tbu.enrollment academic_office,tbu.enrollment,tbu_base.group_tbu_academic_office,crud,
access_tbu_enrollment_sys_admin,tbu.enrollment sys_admin read,tbu.enrollment,tbu_base.group_tbu_sys_admin,r,
access_tbu_enrollment_faculty_leader,tbu.enrollment faculty_leader read own,tbu.enrollment,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_enrollment_accountant,tbu.enrollment accountant read billing,tbu.enrollment,tbu_base.group_tbu_accountant,r,"[('state', 'in', ('enrolled', 'dropped'))]"
access_tbu_enrollment_lecturer,tbu.enrollment lecturer read assigned,tbu.enrollment,tbu_base.group_tbu_lecturer,r,"[('state', '=', 'enrolled'), ('section_id.state', 'in', ('open', 'locked', 'closed')), '|', ('section_id.lecturer_id.user_id', '=', user.id), ('section_id.schedule_ids.effective_lecturer_id.user_id', '=', user.id)]"
access_tbu_enrollment_student,tbu.enrollment student read self,tbu.enrollment,tbu_base.group_tbu_student,r,"[('student_id.user_id', '=', user.id)]"
```

---

## 7. Portal Controllers & QWeb Extension Hooks (`TbuEnrollmentPortalController`)

Kế thừa `TbuPortalController` từ `odoo.addons.tbu_portal.controllers.portal`:
- Ghi đè `_prepare_tbu_student_portal_values` và `_prepare_tbu_lecturer_portal_values` (gọi `super()`) để bổ sung số liệu tóm tắt (số lớp đã đăng ký, tổng tín chỉ, số lớp đang giảng dạy) lên card Dashboard.
- Mọi route đều bắt buộc `auth='user'`, `website=True`.
- Mọi route `POST` bắt buộc `csrf=True` (mặc định của Odoo), bỏ qua hoàn toàn mọi `student_id`/`lecturer_id`/`user_id` từ query hoặc form body, xử lý lỗi tham số/nghiệp vụ trả về flash message (`303` redirect) hoặc `400`/`403` (tuyệt đối không `500`).

### 7.1. Bảng Chi tiết HTTP Routes

| Route | Method | Quyền & Định danh | Chức năng & Chống IDOR |
|---|---|---|---|
| `/my/tbu/student/enrollment` | `GET` (`readonly=True`) | `student = self._require_tbu_student()` | Hiển thị đợt đăng ký đang mở phù hợp với khóa của `student`, danh sách lớp mở + trạng thái chi tiết (đủ điều kiện / thiếu tiên quyết / ngoài CTĐT / trùng lịch / hết chỗ), các lớp `enrolled` + tiến độ `[min_credits, max_credits]`, form đăng ký/rút/đổi kèm `csrf_token` và `idempotency_key`. |
| `/my/tbu/student/enrollment/register` | `POST` (`csrf=True`) | `student = self._require_tbu_student()` | Nhận `section_id`, `period_id` (tùy chọn), `idempotency_key`. Bỏ qua mọi `student_id` giả mạo. Gọi `register_enrollment(student, section_id, period=period_id, idempotency_key=idempotency_key)`. Redirect `303` về `/my/tbu/student/enrollment` kèm thông báo thành công/lỗi nghiệp vụ. |
| `/my/tbu/student/enrollment/drop` | `POST` (`csrf=True`) | `student = self._require_tbu_student()` | Nhận `enrollment_id` (hoặc `section_id`) và `reason`. Xác minh `enrollment` tồn tại và `enrollment.student_id == student`; nếu thuộc SV khác hoặc không tồn tại -> **`raise Forbidden()`** (`403` chống IDOR). Gọi `enrollment.drop_enrollment(reason=...)` và redirect `303`. |
| `/my/tbu/student/enrollment/swap` | `POST` (`csrf=True`) | `student = self._require_tbu_student()` | Nhận `old_enrollment_id`, `new_section_id`, `idempotency_key`. Xác minh `old_enrollment.student_id == student` (sai -> `403`). Gọi `swap_section(old_enrollment, new_section_id, idempotency_key=...)` và redirect `303`. |
| `/my/tbu/student/schedule` | `GET` (`readonly=True`) | `student = self._require_tbu_student()` | Hiển thị TKB chính thức của chính SV (nhóm theo Thứ 2..Chủ nhật và danh sách lớp `enrolled`) thông qua `get_student_schedule_entries(student)` — hiển thị đầy đủ cả khi lớp chuyển sang `locked`/`closed`. |
| `/my/tbu/lecturer/schedule` | `GET` (`readonly=True`) | `lecturer = self._require_tbu_lecturer()` | Truy vấn trực tiếp `tbu.class.section` & `tbu.class.schedule` dưới `request.env` (0 `.sudo()`) cho các lớp GV được phân công (`open`, `locked`, `closed`), hiển thị TKB giảng dạy & liên kết xem danh sách SV. |
| `/my/tbu/lecturer/sections/<int:section_id>/students` | `GET` (`readonly=True`) | `lecturer = self._require_tbu_lecturer()` | Tìm `section = request.env['tbu.class.section'].search([('id', '=', section_id)], limit=1)` (0 `.sudo()`). Nếu `not section` (lớp của GV khác, lớp `draft`/`cancelled`, hoặc ID không tồn tại) -> **`raise Forbidden()`** (`403`). Đọc `tbu.enrollment` (`state='enrolled'`) của `section` (0 `.sudo()`) và chỉ render `student_code`, `student_name`, `enrollment_type`, `enrolled_at`. |

### 7.2. QWeb Extension Hooks (`views/tbu_enrollment_portal_templates.xml`)

Kế thừa đúng các hook đã chốt tại `custom_addons/tbu_portal/views/tbu_portal_templates.xml`:
1. `portal.portal_breadcrumbs` (`//ol[hasclass('o_portal_submenu')]`, `position="inside"`): breadcrumb cho `tbu_student_enrollment`, `tbu_student_schedule`, `tbu_lecturer_schedule`, `tbu_lecturer_section_students`.
2. `tbu_portal.portal_tbu_shell`:
   - `//li[@id='tbu_portal_student_sidebar_links']`, `position="inside"`: thêm các `<a class="nav-link ...">` dẫn tới `/my/tbu/student/enrollment` (*Đăng ký tín chỉ*) và `/my/tbu/student/schedule` (*Thời khóa biểu*).
   - `//li[@id='tbu_portal_lecturer_sidebar_links']`, `position="inside"`: thêm `<a class="nav-link ...">` dẫn tới `/my/tbu/lecturer/schedule` (*Lịch giảng dạy & Lớp học phần*).
3. `tbu_portal.portal_tbu_student_dashboard` (`//div[@id='tbu_portal_student_cards']`, `position="inside"`): gắn card *Đăng ký tín chỉ* và *Thời khóa biểu chính thức*.
4. `tbu_portal.portal_tbu_lecturer_dashboard` (`//div[@id='tbu_portal_lecturer_cards']`, `position="inside"`): gắn card *Lịch giảng dạy & Danh sách sinh viên*.

---

## 8. Danh sách View/Menu Dự kiến (A3), Bộ Test Gate R1 (A4) & Load Test (`tests/load/`)

### 8.1. Danh sách View & Menu Dự kiến cho A3

Mọi XML view tuân thủ nghiêm ngặt chuẩn Odoo 20.0 (dùng `<list>`, tuyệt đối **không** dùng `<tree>`, `attrs`, `states`; dùng biểu thức Python trực tiếp cho `invisible`, `readonly`, `required`):

1. **Cây Menu (`views/tbu_enrollment_menus.xml`):**
   - `menu_tbu_enrollment_root`: `name="Đăng ký Tín chỉ"`, `parent="tbu_base.menu_tbu_root"`, `sequence="70"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`
     - `menu_tbu_enrollment_period`: `name="Đợt đăng ký tín chỉ"`, `parent="menu_tbu_enrollment_root"`, `action="action_tbu_enrollment_period"`, `sequence="10"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"`
     - `menu_tbu_enrollment`: `name="Danh sách Đăng ký học phần"`, `parent="menu_tbu_enrollment_root"`, `action="action_tbu_enrollment"`, `sequence="20"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`
2. **Views `tbu.enrollment.period` (`views/tbu_enrollment_period_views.xml`):**
   - `tbu_enrollment_period_view_list` (`<list>`): `code`, `name`, `semester_code`, `cohort_names`, `start_datetime`, `end_datetime`, `allow_drop_until`, `min_credits`, `max_credits`, `state` (`widget="badge"`).
   - `tbu_enrollment_period_view_form` (`<form>`): `<header>` với `Mở đăng ký` (`action_open`, `invisible="state != 'draft'"`, `groups="tbu_base.group_tbu_academic_office"`), `Đóng đợt` (`action_close`, `invisible="state != 'open'"`), `Hủy đợt` (`action_cancel`, `invisible="state not in ('draft', 'open')"`), `<field name="state" widget="statusbar" statusbar_visible="draft,open,closed"/>`; `<sheet>` với các trường cấu hình (`readonly="state in ('closed', 'cancelled')"`), tab `Ghi chú & Audit`.
   - `tbu_enrollment_period_view_search` (`<search>`): tìm theo `code`, `name`, `semester_code`; filter `Nháp`/`Đang mở`/`Đã đóng`/`Đã hủy`; Group By `semester_id`, `state`.
3. **Views `tbu.enrollment` (`views/tbu_enrollment_views.xml`):**
   - `tbu_enrollment_view_list` (`<list>`): `student_code`, `student_name`, `section_code`, `course_code`, `course_name`, `semester_code`, `credits_snapshot`, `enrollment_type`, `enrolled_at`, `state` (`widget="badge"`).
   - `tbu_enrollment_view_form` (`<form>`): `<header>` với nút `Rút học phần` (`action_drop`, `invisible="state != 'enrolled'"`, `groups="tbu_base.group_tbu_academic_office"`), `Hủy bản ghi` (`action_cancel_from_ui`, `invisible="state != 'enrolled'"`, `groups="tbu_base.group_tbu_academic_office"`), `<field name="state" widget="statusbar" statusbar_visible="enrolled,dropped,cancelled"/>`; `<sheet>` dùng `student_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`), `section_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`), `period_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"`), cùng nhóm Safe Labels (`section_code`, `course_code`, `course_name`, `semester_code`, `lecturer_name`, `schedule_summary`), `credits_snapshot`, `enrollment_type`, và tab `Nhật ký Đăng ký / Rút / Hủy`.
   - `tbu_enrollment_view_search` (`<search>`): tìm theo `student_code`, `student_name`, `section_code`, `course_code`, `course_name`, `semester_code`; filter `Đã đăng ký`/`Đã rút`/`Đã hủy`; Group By `semester_id`, `faculty_id`, `state`, `enrollment_type`.
4. **Seed Data (`data/tbu_enrollment_data.xml`):**
   - Nạp 3 bản ghi `tbu.system.parameter` (`noupdate="1"`, `state="active"`, `category="enrollment"`): `tbu.enrollment.default_min_credits` (`float`, `0.0`), `tbu.enrollment.default_max_credits` (`float`, `24.0`), `tbu.enrollment.allow_overload_override` (`bool`, `false`).

### 8.2. Bộ Test Oracle Bắt buộc cho A4 (`TC-ENR-01` .. `TC-ENR-12`)

Chạy bằng `scripts/run_test.ps1 -Module tbu_enrollment` ở cả `-Mode install` và `-Mode upgrade` trên DB tiền tố `tbu_test_*` (bắt buộc `test count > 0` và `0 failed, 0 error(s)`):

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-ENR-01` | CRUD, DB Constraints & Bảo vệ Field | Kiểm tra `tbu.enrollment.period` unique `LOWER(code)`, CHECK `end_datetime > start_datetime`, `allow_drop_until >= start_datetime`, `min_credits`/`max_credits`; kiểm tra `tbu.enrollment` partial unique index `(student_id, section_id) WHERE state = 'enrolled'`, `(student_id, semester_id, course_id) WHERE state = 'enrolled'`, `(student_id, semester_id, idempotency_key)`, CHECK `credits_snapshot > 0`; chặn RPC `write` lên `enrollment_lock_version` và Safe Labels. |
| `TC-ENR-02` | State Machine & Bất biến `write` / `unlink` | Kiểm chứng `tbu.enrollment.period` vòng đời `draft -> open -> closed / cancelled`, chặn hủy đợt đã có SV `enrolled`, chặn sửa `closed`/`cancelled`; kiểm chứng `tbu.enrollment` cấm `write()` trực tiếp sửa `credits_snapshot`/`state`/`section_id` và cấm tuyệt đối `unlink()` ở mọi trạng thái. |
| `TC-ENR-03` | Điều kiện Đợt, Trạng thái SV/Lớp & Bất biến `credits_snapshot` | Chặn đăng ký khi đợt chưa `open` hoặc ngoài khung `start_datetime`..`end_datetime`, sai `cohort_ids`, SV không ở trạng thái `studying` (`reserved`/`suspended`/`graduated`/`dropped`), lớp khác `semester_id` hoặc không `open` hoặc đầy sĩ số; sửa `tbu.course.credits` sau khi đăng ký -> `credits_snapshot` trên `tbu.enrollment` giữ nguyên giá trị cũ; cho phép đăng ký lại sau khi đã `dropped`. |
| `TC-ENR-04` | Quy chế Tín chỉ, Trùng Lịch & CTĐT (`allow_cross_curriculum`) | Chặn vượt `max_credits` khi đăng ký; chặn rút môn khiến tổng tín chỉ tụt xuống dưới `min_credits` (khi `min_credits > 0`); chặn trùng giờ/ngày/thứ với lớp đã `enrolled` (kể cả khi lớp đã `enrolled` chuyển sang `locked`), cho phép chạm biên giờ (`07:00–07:50` & `07:50–08:40`); chặn học phần ngoài CTĐT khi `allow_cross_curriculum=False` và cho phép khi `True`. |
| `TC-ENR-05` | Tiên quyết, Học trước, Song hành, Tương đương & Học lại/Cải thiện | Kiểm chứng đủ 3 điều kiện từ `tbu.academic.record`: `prerequisite` (đòi hỏi `is_passed=True`), `previous`, `corequisite` (đạt khi SV đang `enrolled` môn song hành trong cùng kỳ, và chặn rút môn song hành nếu còn môn phụ thuộc); thỏa điều kiện qua học phần tương đương; phân loại `normal` / `retake` / `improvement` và chặn khi `allow_retake=False`. |
| `TC-ENR-06` | `swap_section`, `idempotency_key` & `allow_override` | Kiểm chứng `swap_section` đổi cùng môn và đổi khác môn cập nhật nguyên tử `old_section.enrolled_count - 1` và `new_section.enrolled_count + 1`; gửi trùng `idempotency_key` trả về cùng 1 bản ghi và không tăng `enrolled_count`; `allow_override=True` của `academic_office` vượt qua tiên quyết/`max_credits` nhưng **vẫn bị chặn** khi hết chỗ `max_capacity` hoặc trùng môn cùng kỳ (và bị `AccessError` nếu Portal SV gọi). |
| `TC-ENR-07` | Safe Labels, `get_student_schedule_entries` & Bảo toàn `TC-CAT-09`/`TC-CUR-09`/`TC-PEO-09`/`TC-SCH-08` | SV đọc được lịch lớp đã đăng ký qua `get_student_schedule_entries` ngay cả sau khi lớp chuyển `locked`/`closed`, nhưng gọi trực tiếp `tbu.class.section` / `tbu.class.schedule` / `tbu.course` / `tbu.semester` vẫn giữ nguyên hành vi chặn của các module nền (`AccessError` / chỉ thấy lớp `open`). |
| `TC-ENR-08` | Ma trận Phân quyền `.with_user()` 8 Profile (Chống IDOR) | Kiểm tra đủ 6 vai trò TBU + `base.group_user` + `base.group_portal`: `academic_office` (`crud`), `sys_admin` (`r`), `faculty_leader` (`r` theo Khoa của SV, kể cả SV học môn `is_shared` Khoa khác, chặn Khoa khác), `accountant` (`r` `enrolled`/`dropped` trên `tbu.enrollment`, 0 `c/u/d`, 0 quyền `period`), `lecturer` (`r` `enrolled` lớp mình dạy `open`/`locked`/`closed`, không đọc `student_id`), `student` (`r` bản ghi của chính mình, 0 `c/u/d` ORM trực tiếp), 2 nhóm thuần `AccessError`. |
| `TC-ENR-09` | `HttpCase` Portal Sinh viên (E2E, CSRF & Chống IDOR) | Kiểm chứng `GET /my/tbu/student/enrollment` & `GET /my/tbu/student/schedule` (hiện lớp `locked`/`closed` đã đăng ký), `POST /register` & `POST /drop` & `POST /swap` kèm `csrf_token` thành công; `POST` thiếu `csrf_token` -> `400`; truyền `?student_id=B` hoặc POST `student_id=B` bị bỏ qua; SV A cố `POST /drop` hoặc `/swap` `enrollment_id` của SV B -> `403 Forbidden`; kiểm tra XPath hooks trên dashboard/sidebar SV. |
| `TC-ENR-10` | `HttpCase` Portal Giảng viên (TKB, Danh sách SV & Chống IDOR) | GV A xem `/my/tbu/lecturer/schedule` và `/my/tbu/lecturer/sections/<sec_a>/students` thành công (`200`, hiển thị `student_code`/`student_name`, không lộ PII `tbu.student`); GV A truy cập lớp GV B, lớp `draft`/`cancelled`, hoặc ID không tồn tại -> `403 Forbidden`; SV / Plain Portal / Internal / Anonymous truy cập -> `403` / `303`. |
| `TC-ENR-11` | **Multi-Connection PostgreSQL Concurrency Tests** (Kịch bản A, B, C) | Mở nhiều kết nối PostgreSQL độc lập (cursor/thread riêng với `threading.Barrier`, `Transaction(self.registry)._check_signaling(cr)`, tách `cr.transaction = None` trước `cr.commit()`, dọn sạch sau chạy): **(A)** 10+ kết nối cùng tranh 1 chỗ cuối -> đúng **1** SV thành công, `enrolled_count == max_capacity`; **(B)** 1 SV còn 3 TC bắn song song 2 request (2 lớp 3 TC khác nhau hoặc 2 lớp trùng giờ) -> tối đa **1** thành công; **(C)** Gửi trùng `idempotency_key` chỉ tạo 1 bản ghi, 2 SV đổi chéo `(A->B)` và `(B->A)` đồng thời -> **0 deadlock**. |
| `TC-ENR-12` | Chuẩn View Odoo 20.0 & Upgrade Mode | Xác minh XML view không chứa `<tree>`, `attrs`, `states`; gọi `get_views` không lỗi; xác minh `menu_tbu_enrollment_root` (`sequence="70"`); toàn bộ suite PASS ở cả `-Mode install` và `-Mode upgrade`. |

### 8.3. Đặc tả Script Load Test Cục bộ (`D:\coding\Odoo_20\tests\load\load_test_enrollment.py` — Đóng Gate R1)

Script chạy độc lập trên Windows bằng `D:\coding\Odoo_20\python\python.exe` (không sửa lõi Odoo) để kiểm chứng tải thực tế trước khi đóng **Gate R1**:

1. **An toàn DB bắt buộc:** Tham số `--db` (mặc định `tbu_test_load`) **BẮT BUỘC** khớp regex `^tbu_test_.+` — từ chối chạy ngay với exit code `1` nếu sai tên DB.
2. **Tham số cấu hình CLI:**
   - `--config` (mặc định `D:\coding\Odoo_20\config\odoo_test.conf`)
   - `--db` (mặc định `tbu_test_load`)
   - `--students` (mặc định `60`), `--sections` (mặc định `12`), `--capacity` (mặc định `15`), `--workers` (mặc định `24`), `--rounds` (mặc định `3`)
   - `--cleanup` (dọn dữ liệu benchmark sau khi kiểm toán xong, mặc định giữ/dọn theo cờ).
3. **Kịch bản mô phỏng đồng thời:**
   - Nạp Registry của `tbu_test_load` qua `odoo.modules.registry.Registry(db_name)` và khởi tạo fixture sạch (Học kỳ `open`, Đợt `open` với `max_credits=12`, các `tbu.class.section` với sức chứa nhỏ để ép xung đột tranh chỗ, các cặp lớp trùng giờ và nhiều SV Portal).
   - Dùng `ThreadPoolExecutor(max_workers=args.workers)` với `threading.Barrier`, mỗi worker mở cursor PostgreSQL độc lập (`sql_db.db_connect(db_name)`), thực hiện hỗn hợp:
     - Nhiều SV tranh nhau các chỗ cuối của cùng lớp học phần,
     - Mỗi SV bắn đồng thời nhiều request vượt `max_credits` hoặc trùng TKB,
     - Lặp request trùng `idempotency_key`,
     - Đổi chéo lớp `swap_section(A->B)` và `swap_section(B->A)`.
   - Tái lập cơ chế retry `SerializationFailure` tối đa 5 lần (đồng bộ với `odoo.http.retrying`) và đo thời gian phản hồi từng request (`time.perf_counter()`).
4. **Chỉ số báo cáo & Điều kiện PASS Gate R1:**
   - In báo cáo: `total_requests`, `committed_success`, `business_rejected` (`ValidationError`/`UserError`), `serialization_retries`, `deadlocks`, `throughput_rps`, `latency_p50_ms`, `latency_p95_ms`, `latency_max_ms`.
   - Chạy hậu kiểm trực tiếp trên SQL & ORM cuối bài test và **exit code != 0** nếu vi phạm bất kỳ bất biến nào:
     - `0` oversell (`enrolled_count <= max_capacity` và `enrolled_count == COUNT(state='enrolled')` trên mọi section),
     - `0` vượt tín chỉ (`SUM(credits_snapshot) <= period.max_credits` trên mọi SV),
     - `0` trùng đăng ký (khớp 100% partial unique constraints),
     - `0` trùng thời khóa biểu (`find_schedule_conflicts` rỗng trên mọi SV),
     - `0` deadlock (`DeadlockDetected == 0`).

---

## 9. Checklist Bàn giao Nhịp 2 & 3 (Cho Codex sau khi Spec được duyệt)

1. Khởi tạo trọn gói bên trong `D:\coding\Odoo_20\custom_addons\tbu_enrollment\`:
   - `__manifest__.py` (`depends = ['tbu_records', 'tbu_scheduling', 'tbu_portal']`, `application = False`)
   - `__init__.py`, `models/__init__.py`, `controllers/__init__.py`, `tests/__init__.py`
   - `models/enrollment_lock.py`, `models/tbu_enrollment_period.py`, `models/tbu_enrollment.py`
   - `security/ir.access.csv` (đúng 6 cột chuẩn Odoo 20.0)
   - `data/tbu_enrollment_data.xml`
   - `controllers/portal.py` (`TbuEnrollmentPortalController`)
   - `views/tbu_enrollment_menus.xml`, `views/tbu_enrollment_period_views.xml`, `views/tbu_enrollment_views.xml`, `views/tbu_enrollment_portal_templates.xml`
   - `tests/common.py`, `tests/test_enrollment.py`, `tests/test_enrollment_security.py`, `tests/test_enrollment_portal.py`, `tests/test_enrollment_concurrency.py`
2. Tạo script load test tại `D:\coding\Odoo_20\tests\load\load_test_enrollment.py`.
3. Tuyệt đối **không** sửa lõi Odoo (`server\`, `python\`, `PostgreSQL\`), không sửa `docs/TASKS.md`, `docs/DECISIONS.md`, `docs/specs/`, hoặc các module `tbu_base`..`tbu_portal`.
4. Chạy `scripts/run_test.ps1 -Module tbu_enrollment` ở cả `-Mode install` và `-Mode upgrade` trên `tbu_test_db` (`test count > 0`, `0 failed, 0 error(s)`) và chạy thử `load_test_enrollment.py` trên `tbu_test_load`.
