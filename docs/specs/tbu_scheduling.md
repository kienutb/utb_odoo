# Đặc tả Kỹ thuật Module `tbu_scheduling` (P06 — Lớp học phần, Phân công Giảng viên & Thời khóa biểu TBU-UIS)

- **Mã hạng mục:** `P06` (`Release 1`)
- **Tên kỹ thuật module:** `tbu_scheduling`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_scheduling\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P03 (tbu_curriculum)` và `P04 (tbu_people)` (đều đã hoàn thành)
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/orm/models.py` (`_access_domain`, `_search`, `_has_field_access`, `check_field_access`, `lock_for_update`)
  - `server/odoo/orm/domains.py` (`_optimize_field_search_method`, `_to_sql` kiểm tra `check_field_access` trên trường tìm kiếm)
  - `server/odoo/sql_db.py` (`ISOLATION_LEVEL_REPEATABLE_READ`, `PG_CONCURRENCY_EXCEPTIONS_TO_RETRY`, `Savepoint`)
  - `server/odoo/http/retrying.py` (`retrying()` tự động retry khi gặp `SerializationFailure` / `LockNotAvailable` / `DeadlockDetected`)
  - `server/odoo/addons/base/models/ir_access.py` & `server/odoo/addons/base/security/ir.access.csv` (chuẩn 6 cột `id,name,model_id,group_id/id,operation,domain`)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Không vòng phụ thuộc)

```mermaid
flowchart LR
  TB["tbu_base (P01 - DONE)"] --> TC["tbu_catalog (P02 - DONE)"]
  TC --> TK["tbu_curriculum (P03 - DONE)"]
  TC --> TP["tbu_people (P04 - DONE)"]
  TK --> TS["tbu_scheduling (P06)"]
  TP --> TS
  TS --> TE["tbu_enrollment (P07b)"]
  TS --> TA["tbu_portal (P07a)"]
```

- **`depends` trong `__manifest__.py`:** `['tbu_curriculum', 'tbu_people']`
  - `tbu_curriculum` cung cấp `tbu.course` (Học phần, tín chỉ, `faculty_id`) và gián tiếp `tbu_catalog` (`tbu.semester`, `tbu.faculty`, `tbu.room`, `tbu.time.slot`, `res.users.tbu_faculty_ids`) cùng `tbu_base` (6 nhóm quyền `tbu_base.group_tbu_*`, `tbu_base.menu_tbu_root`, `tbu.system.parameter`).
  - `tbu_people` cung cấp `tbu.lecturer` (Hồ sơ Giảng viên, liên kết tài khoản Portal `user_id`, `faculty_id`, `employment_status`).
  - **Tuyệt đối KHÔNG** phụ thuộc `tbu_records`, `tbu_portal`, `tbu_enrollment`, `tbu_grading`, `tbu_finance` — đảm bảo DAG một chiều tuyệt đối và cho phép phát triển song song với `P05 (tbu_records)`.
- **`application` trong `__manifest__.py`:** `False`
  - Dùng chung một root menu thống nhất `tbu_base.menu_tbu_root` (`TBU-UIS`).
- **Menu gốc của module:**
  - `menu_tbu_scheduling_root`: `name="Lớp học phần & TKB"`, `parent="tbu_base.menu_tbu_root"`, `sequence="60"` (tách biệt với `tbu_catalog` `20`, `tbu_curriculum` `30`, `tbu_people` `40`, `tbu_records` `50`, `tbu_base.menu_tbu_config` `90`).

### 1.2. Phạm vi Chức năng của `tbu_scheduling`

1. **Quản lý Lớp học phần (`tbu.class.section`):**
   - Khai báo lớp học phần theo Học kỳ (`semester_id`), Học phần (`course_id`), Giảng viên phụ trách chính (`lecturer_id`), sĩ số tối đa (`max_capacity`), bộ đếm sĩ số đã đăng ký (`enrolled_count`, chuẩn bị cho `P07b` cập nhật nguyên tử) và vòng đời `draft -> open -> locked -> closed / cancelled`.
   - Tự động đồng bộ `faculty_id` (`related='course_id.faculty_id'`, `store=True`) để cô lập phân quyền ngang cho `Lãnh đạo Khoa`.
2. **Quản lý Buổi lịch học & Phòng học (`tbu.class.schedule`):**
   - Khai báo từng buổi học hàng tuần theo thứ trong tuần (`day_of_week`: `'1'`..`'7'` tương ứng Thứ 2..Chủ nhật / `isoweekday`), khoảng tiết (`start_slot_id`..`end_slot_id` -> quy đổi `start_minute`/`end_minute` nguyên), khoảng ngày áp dụng (`start_date`..`end_date` nằm gọn trong `[semester_id.start_date, semester_id.end_date]`), Phòng học (`room_id`) và Giảng viên giảng dạy (`lecturer_id` riêng cho buổi hoặc kế thừa từ `section_id.lecturer_id` qua trường tính toán lưu trữ `effective_lecturer_id`).
   - Kiểm tra sức chứa phòng (`room_id.capacity >= section_id.max_capacity` theo cấu hình `tbu.system.parameter`) và chống chồng lấn lịch phòng / lịch giảng viên an toàn dưới truy cập đồng thời PostgreSQL.
3. **Cơ chế Khóa giao dịch Chống Trùng lịch (Concurrency-Safe PostgreSQL Locking):**
   - Mở rộng kỹ thuật nhẹ trên `tbu.room` và `tbu.lecturer` (`schedule_lock_version`), kết hợp khóa hàng `SELECT ... FOR UPDATE` theo thứ tự cố định toàn cục (`tbu_room` tăng dần theo `id` -> `tbu_lecturer` tăng dần theo `id`) để triệt tiêu cả deadlock lẫn hiện tượng *Snapshot Skew* của mức cô lập `REPEATABLE READ` mặc định trong Odoo 20.0.
4. **Bảo vệ Hợp đồng Bảo mật Portal (`TC-CAT-09`, `TC-CUR-09`, `TC-PEO-09`):**
   - Khóa `groups` ở tầng trường đối với các khóa ngoại `Many2one` trỏ tới `tbu_catalog` / `tbu_curriculum` / `tbu_people`, đồng thời cung cấp các trường nhãn hiển thị an toàn (`compute_sudo=True`) để Portal (`group_tbu_student`, `group_tbu_lecturer`) đọc được lịch lớp mà không cần cấp bất kỳ quyền `ir.access` nào lên các module nền tảng.
5. **Public APIs cho `P07b (tbu_enrollment)`:**
   - Cung cấp `check_sections_time_conflict()`, `find_schedule_conflicts()`, `get_open_sections_for_semester()`, `has_available_seat()` tuân thủ đầy đủ `ir.access` của người gọi.

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`)

- **KHÔNG** lưu danh sách sinh viên đăng ký vào lớp học phần, giỏ đăng ký, kiểm tra điều kiện tiên quyết hay giữ chỗ tín chỉ (thuộc `P07b — tbu_enrollment`).
- **KHÔNG** xây dựng giao diện Portal `/my/...` (thuộc `P07a — tbu_portal`).
- **KHÔNG** mở bất kỳ dòng quyền `ir.access` nào lên `tbu.semester`, `tbu.course`, `tbu.faculty`, `tbu.room`, `tbu.time.slot`, `tbu.lecturer` cho Portal (`group_tbu_student`, `group_tbu_lecturer`) hoặc `Kế toán` (`group_tbu_accountant`).
- **KHÔNG** hard-code quy chế đào tạo (số tuần học chuẩn, ngưỡng sĩ số tối thiểu để mở lớp, hay quy tắc cho phép vượt sức chứa phòng).

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    tbu_semester ||--o{ tbu_class_section : "semester_id (restrict)"
    tbu_course ||--o{ tbu_class_section : "course_id (restrict)"
    tbu_faculty ||--o{ tbu_class_section : "faculty_id (stored from course)"
    tbu_lecturer |o--o{ tbu_class_section : "lecturer_id (restrict)"
    res_users |o--o{ tbu_class_section : "opened/locked/closed/cancelled_by_id"

    tbu_class_section ||--o{ tbu_class_schedule : "section_id (cascade)"
    tbu_semester ||--o{ tbu_class_schedule : "semester_id (stored from section)"
    tbu_faculty ||--o{ tbu_class_schedule : "faculty_id (stored from section)"
    tbu_room ||--o{ tbu_class_schedule : "room_id (restrict)"
    tbu_time_slot ||--o{ tbu_class_schedule : "start_slot_id (restrict)"
    tbu_time_slot ||--o{ tbu_class_schedule : "end_slot_id (restrict)"
    tbu_lecturer |o--o{ tbu_class_schedule : "lecturer_id (restrict)"
    tbu_lecturer |o--o{ tbu_class_schedule : "effective_lecturer_id (stored compute)"

    tbu_room {
        int id PK
        varchar code
        int capacity
        int schedule_lock_version "added in P06 for MVCC lock"
    }

    tbu_lecturer {
        int id PK
        varchar lecturer_code
        int user_id FK
        int schedule_lock_version "added in P06 for MVCC lock"
    }

    tbu_class_section {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER per semester"
        varchar name "NOT NULL"
        int semester_id FK "NOT NULL, restrict"
        int course_id FK "NOT NULL, restrict"
        int faculty_id FK "stored from course"
        int lecturer_id FK "restrict"
        int max_capacity "NOT NULL, > 0"
        int enrolled_count "NOT NULL, >= 0, <= max_capacity"
        varchar state "NOT NULL (draft/open/locked/closed/cancelled)"
        boolean active
        varchar semester_code "compute_sudo, store"
        varchar semester_name "compute_sudo, store"
        varchar course_code "compute_sudo, store"
        varchar course_name "compute_sudo, store"
        float course_credits "compute_sudo, store"
        varchar faculty_name "compute_sudo, store"
        varchar lecturer_name "compute_sudo, store"
        int opened_by_id FK
        timestamp opened_at
        int locked_by_id FK
        timestamp locked_at
        int closed_by_id FK
        timestamp closed_at
        int cancelled_by_id FK
        timestamp cancelled_at
    }

    tbu_class_schedule {
        int id PK
        int section_id FK "NOT NULL, cascade"
        int semester_id FK "stored from section"
        int faculty_id FK "stored from section"
        varchar section_state "stored from section"
        varchar day_of_week "NOT NULL ('1'..'7')"
        int start_slot_id FK "NOT NULL, restrict"
        int end_slot_id FK "NOT NULL, restrict"
        int start_minute "compute_sudo, store"
        int end_minute "compute_sudo, store"
        date start_date "NOT NULL"
        date end_date "NOT NULL"
        int room_id FK "NOT NULL, restrict"
        int lecturer_id FK "restrict"
        int effective_lecturer_id FK "compute_sudo, store"
        varchar room_code "compute_sudo, store"
        varchar room_name "compute_sudo, store"
        varchar lecturer_name "compute_sudo, store"
        varchar course_code "compute_sudo, store"
        varchar course_name "compute_sudo, store"
        varchar slot_label "compute_sudo, store"
    }
```

---

## 3. Data Dictionary

> **Quy ước bảo mật Field-Level ACL (`groups`) trong `tbu_scheduling`:**
> - Các hằng số nhóm quyền:
>   - `OFFICE_ADMIN_GROUPS = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office'`
>   - `INTERNAL_ACADEMIC_GROUPS = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'`
> - **Lý do kỹ thuật:**
>   1. `group_tbu_student` và `group_tbu_lecturer` (Portal) không có quyền đọc `tbu.semester`, `tbu.course`, `tbu.faculty`, `tbu.room`, `tbu.time.slot`, hay `tbu.lecturer` của người khác. Gắn `groups=INTERNAL_ACADEMIC_GROUPS` hoặc `groups=OFFICE_ADMIN_GROUPS` trên các trường `Many2one` ngăn Odoo ORM ném `AccessError` khi Portal gọi `read()` và ngăn dò quét ID qua `search()` (`server/odoo/orm/domains.py:1047, 1180`).
>   2. Gắn `groups=OFFICE_ADMIN_GROUPS` cho `lecturer_id`, `effective_lecturer_id`, `room_id`, `start_slot_id`, `end_slot_id` giúp `Lãnh đạo Khoa` (`faculty_leader`, chỉ đọc) **không** gặp `AccessError` nếu lớp thuộc Khoa mình có giảng viên thỉnh giảng từ Khoa khác (`tbu.lecturer` cô lập theo Khoa) hoặc dùng phòng/khung tiết cũ sau này bị `active=False` (`tbu.room`/`tbu.time.slot` chỉ cho `faculty_leader` đọc bản `active=True`); thay vào đó `faculty_leader` đọc đầy đủ thông tin qua các trường nhãn an toàn (`lecturer_name`, `room_code`, `room_name`, `slot_label`).

### 3.1. Model `tbu.class.section` (Lớp học phần)

- **Bảng PostgreSQL:** `tbu_class_section`
- **`_description`:** `Lớp học phần`
- **`_rec_name`:** `'name'`
- **`_rec_names_search`:** `['code', 'name', 'course_code', 'course_name']`
- **`_order`:** `'semester_id desc, course_code asc, code asc, id asc'`
- **`_compute_display_name`:** `f'[{rec.code}] {rec.name}'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` (Field ACL) | Thuộc tính / Compute | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | *(Tất cả nhóm đọc được model)* | `trim=True` | Mã lớp học phần (vd `IT101-01`), duy nhất trong học kỳ không phân biệt hoa/thường |
| `name` | `fields.Char` | `True` | `True` | — | — | *(Tất cả)* | `trim=True` | Tên lớp học phần (vd `Nhập môn Lập trình - Nhóm 01`) |
| `semester_id` | `fields.Many2one('tbu.semester')` | `True` | `True` | `'restrict'` | — | `INTERNAL_ACADEMIC_GROUPS` | — | Học kỳ tổ chức lớp |
| `course_id` | `fields.Many2one('tbu.course')` | `True` | `True` | `'restrict'` | — | `INTERNAL_ACADEMIC_GROUPS` | `domain="[('active', '=', True)]"` | Học phần giảng dạy |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `INTERNAL_ACADEMIC_GROUPS` | `related='course_id.faculty_id'`, `store=True`, `readonly=True` | Khoa quản lý học phần (dùng cô lập `ir.access` cho `Lãnh đạo Khoa`) |
| `lecturer_id` | `fields.Many2one('tbu.lecturer')` | `False` | `True` | `'restrict'` | `False` | `OFFICE_ADMIN_GROUPS` | `domain="[('active', '=', True), ('employment_status', '=', 'active')]"` | Giảng viên phụ trách chính của lớp học phần |
| `max_capacity` | `fields.Integer` | `True` | `False` | — | `40` | *(Tất cả)* | — | Sĩ số tối đa của lớp (`> 0`) |
| `enrolled_count` | `fields.Integer` | `True` | `False` | — | `0` | *(Tất cả)* | `readonly=True`, `copy=False` | Số sinh viên đã đăng ký (bảo vệ ghi trực tiếp, cập nhật nguyên tử tại `P07b`) |
| `remaining_seats` | `fields.Integer` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_remaining_seats'`, `store=False` | Số chỗ còn trống = `max(0, max_capacity - enrolled_count)` |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | *(Tất cả)* | `copy=False`, `readonly=True`: `('draft','Nháp')`, `('open','Mở đăng ký')`, `('locked','Đã chốt lớp')`, `('closed','Đã kết thúc')`, `('cancelled','Đã hủy')` | Trạng thái vòng đời lớp học phần |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | *(Tất cả)* | — | Cờ lưu trữ |
| `note` | `fields.Text` | `False` | `False` | — | `False` | `INTERNAL_ACADEMIC_GROUPS` | — | Ghi chú nội bộ mở lớp |
| `schedule_ids` | `fields.One2many('tbu.class.schedule', 'section_id')` | `False` | — | — | — | *(Tất cả)* | `copy=False` | Danh sách các buổi lịch học của lớp |
| `schedule_count` | `fields.Integer` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_schedule_count'`, `store=False` | Tổng số buổi lịch học |
| `semester_code` | `fields.Char` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Mã học kỳ an toàn cho Portal |
| `semester_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Tên học kỳ an toàn cho Portal |
| `course_code` | `fields.Char` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Mã học phần an toàn cho Portal |
| `course_name` | `fields.Char` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Tên học phần an toàn cho Portal |
| `course_credits` | `fields.Float` | `False` | `False` | — | `0.0` | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `digits=(5, 2)` | Số tín chỉ học phần an toàn cho Portal |
| `faculty_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Tên Khoa quản lý an toàn cho Portal |
| `lecturer_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Tên giảng viên phụ trách chính an toàn cho Portal |
| `schedule_summary` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_schedule_summary'`, `compute_sudo=True`, `store=False` | Chuỗi tóm tắt TKB (vd `Thứ 2 (Tiết 1–3, A1-301); Thứ 4 (Tiết 1–2, A1-301)`) |
| `opened_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Người mở đăng ký lớp |
| `opened_at` | `fields.Datetime` | `False` | `False` | — | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Thời điểm mở đăng ký |
| `locked_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Người chốt lớp |
| `locked_at` | `fields.Datetime` | `False` | `False` | — | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Thời điểm chốt lớp |
| `closed_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Người kết thúc lớp |
| `closed_at` | `fields.Datetime` | `False` | `False` | — | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Thời điểm kết thúc lớp |
| `cancelled_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Người hủy lớp |
| `cancelled_at` | `fields.Datetime` | `False` | `False` | — | `False` | `INTERNAL_ACADEMIC_GROUPS` | `readonly=True`, `copy=False` | Thời điểm hủy lớp |

### 3.2. Model `tbu.class.schedule` (Buổi lịch học của lớp học phần)

- **Bảng PostgreSQL:** `tbu_class_schedule`
- **`_description`:** `Lịch học lớp học phần`
- **`_rec_name`:** `'display_name'`
- **`_order`:** `'day_of_week asc, start_minute asc, start_date asc, id asc'`
- **`_compute_display_name`:** `f'{rec.course_code or ""} - {dict(DAY_OF_WEEK_SELECTION).get(rec.day_of_week, "")} ({rec.slot_label or ""})'` (dùng `compute_sudo=True` để hiển thị an toàn cho cả Portal)

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` (Field ACL) | Thuộc tính / Compute | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|---|
| `section_id` | `fields.Many2one('tbu.class.section')` | `True` | `True` | `'cascade'` | — | *(Tất cả nhóm đọc được model)* | — | Lớp học phần chủ quản |
| `semester_id` | `fields.Many2one('tbu.semester')` | `False` | `True` | `'restrict'` | — | `INTERNAL_ACADEMIC_GROUPS` | `related='section_id.semester_id'`, `store=True`, `readonly=True` | Học kỳ (đồng bộ từ lớp phục vụ SQL index & kiểm tra trùng lịch) |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `INTERNAL_ACADEMIC_GROUPS` | `related='section_id.faculty_id'`, `store=True`, `readonly=True` | Khoa quản lý (đồng bộ từ lớp phục vụ `ir.access` của `Lãnh đạo Khoa`) |
| `section_state` | `fields.Selection` | `False` | `True` | — | — | *(Tất cả)* | `related='section_id.state'`, `store=True`, `readonly=True` | Trạng thái lớp học phần (lưu trữ để lọc `ir.access` cho Portal) |
| `day_of_week` | `fields.Selection` | `True` | `True` | — | `'1'` | *(Tất cả)* | `[('1','Thứ 2'), ('2','Thứ 3'), ('3','Thứ 4'), ('4','Thứ 5'), ('5','Thứ 6'), ('6','Thứ 7'), ('7','Chủ nhật')]` | Thứ trong tuần (khớp chuẩn `date.isoweekday()` `1..7`) |
| `start_slot_id` | `fields.Many2one('tbu.time.slot')` | `True` | `True` | `'restrict'` | — | `OFFICE_ADMIN_GROUPS` | `domain="[('active', '=', True)]"` | Tiết bắt đầu |
| `end_slot_id` | `fields.Many2one('tbu.time.slot')` | `True` | `True` | `'restrict'` | — | `OFFICE_ADMIN_GROUPS` | `domain="[('active', '=', True)]"` | Tiết kết thúc (`>= start_slot_id`) |
| `start_minute` | `fields.Integer` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_minutes'`, `compute_sudo=True`, `store=True` | Phút bắt đầu từ `00:00` (= `start_slot_id.start_minute`) |
| `end_minute` | `fields.Integer` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_minutes'`, `compute_sudo=True`, `store=True` | Phút kết thúc từ `00:00` (= `end_slot_id.end_minute`, nửa mở `[start_minute, end_minute)`) |
| `start_date` | `fields.Date` | `True` | `True` | — | — | *(Tất cả)* | Tự gợi ý `section_id.semester_id.start_date` ở `onchange` | Ngày bắt đầu áp dụng buổi học trong học kỳ |
| `end_date` | `fields.Date` | `True` | `True` | — | — | *(Tất cả)* | Tự gợi ý `section_id.semester_id.end_date` ở `onchange` | Ngày kết thúc áp dụng buổi học trong học kỳ |
| `room_id` | `fields.Many2one('tbu.room')` | `True` | `True` | `'restrict'` | — | `OFFICE_ADMIN_GROUPS` | `domain="[('active', '=', True)]"` | Phòng học |
| `lecturer_id` | `fields.Many2one('tbu.lecturer')` | `False` | `True` | `'restrict'` | `False` | `OFFICE_ADMIN_GROUPS` | `domain="[('active', '=', True), ('employment_status', '=', 'active')]"` | Giảng viên chỉ định riêng cho buổi học (để trống sẽ kế thừa từ `section_id.lecturer_id`) |
| `effective_lecturer_id` | `fields.Many2one('tbu.lecturer')` | `False` | `True` | `'restrict'` | `False` | `OFFICE_ADMIN_GROUPS` | `compute='_compute_effective_lecturer'`, `compute_sudo=True`, `store=True` | `lecturer_id or section_id.lecturer_id` (nguồn sự thật chống trùng lịch & phân quyền GV) |
| `room_code` | `fields.Char` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Mã phòng học an toàn cho Portal & Lãnh đạo Khoa |
| `room_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Tên phòng học an toàn cho Portal & Lãnh đạo Khoa |
| `lecturer_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Tên giảng viên hiệu lực (`effective_lecturer_id.name`) |
| `course_code` | `fields.Char` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Mã học phần an toàn |
| `course_name` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Tên học phần an toàn |
| `semester_code` | `fields.Char` | `False` | `True` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Mã học kỳ an toàn |
| `slot_label` | `fields.Char` | `False` | `False` | — | — | *(Tất cả)* | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True` | Nhãn khung tiết (vd `Tiết 1–3 (07:00–09:30)`) |
| `note` | `fields.Char` | `False` | `False` | — | `False` | *(Tất cả)* | `trim=True` | Ghi chú buổi học (vd phòng máy/tuần chẵn lẻ mô tả) |

### 3.3. Mở rộng Kỹ thuật trên `tbu.room` & `tbu.lecturer` (Khóa giao dịch)

- **`tbu.room` (`_inherit = 'tbu.room'`)** và **`tbu.lecturer` (`_inherit = 'tbu.lecturer'`)**:
  - Bổ sung 01 trường kỹ thuật: `schedule_lock_version = fields.Integer('Phiên bản khóa lịch', default=0, copy=False, readonly=True, groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office')`.
  - Trường này **không** hiển thị trên giao diện người dùng và **không** làm thay đổi `ir.access` của `tbu_catalog` hay `tbu_people`. Tác dụng duy nhất là để PostgreSQL cập nhật phiên bản tuple MVCC khi thực hiện khóa giao dịch xếp lịch (xem Mục 5).

### 3.4. Public APIs chuẩn bị cho `P07b (tbu_enrollment)` (Không bypass `ir.access`)

Tất cả các phương thức dưới đây chạy dưới quyền `self.env.user` của người gọi (`check_access('read')` bắt buộc, không dùng `.sudo()` để mở rộng phạm vi bản ghi vượt quá `ir.access`):

1. **`tbu.class.section.check_sections_time_conflict(self, other_section)`**:
   - Kiểm tra `self.check_access('read')` và `other_section.check_access('read')`.
   - Gọi `find_schedule_conflicts(self | other_section)` (hoặc so sánh chéo giữa tập `self` và `other_section`) và trả về danh sách dictionary mô tả các cặp buổi lịch giao thoa:
     `{'section_a_id', 'section_b_id', 'schedule_a_id', 'schedule_b_id', 'day_of_week', 'start_minute', 'end_minute', 'overlap_start_date', 'overlap_end_date'}`.
   - Điều kiện giao thoa giữa buổi `A` và buổi `B` (cả hai thuộc lớp `state != 'cancelled'` và `active == True`):
     - Cùng `semester_id` (`A.semester_id == B.semester_id`, truy xuất nội bộ sau khi `check_access('read')` trên cả hai section đã qua)
     - Cùng `day_of_week`
     - Giao khoảng ngày: `A.start_date <= B.end_date and A.end_date >= B.start_date`
     - Giao khoảng phút nửa mở `[start_minute, end_minute)`: `A.start_minute < B.end_minute and A.end_minute > B.start_minute`.
2. **`tbu.class.section.find_schedule_conflicts(self, sections)` (`@api.model`)**:
   - Nhận `sections` là recordset `tbu.class.section` hoặc iterable các `int` IDs.
   - Kiểm tra `records.check_access('read')` và `records.schedule_ids.check_access('read')`.
   - Duyệt toàn bộ các cặp lớp `(sec_i, sec_j)` với `i < j`, trả về danh sách dictionary xung đột (trả `[]` nếu không trùng lịch hoặc tập rỗng/1 phần tử).
3. **`tbu.class.section.get_open_sections_for_semester(self, semester_id, course_id=None)` (`@api.model`)**:
   - Kiểm tra `self.check_access('read')`.
   - Chuẩn hóa `semester_id` và `course_id` (nhận record hoặc `int`).
   - Thực thi `open_sections = self.search([('state', '=', 'open'), ('active', '=', True)])` dưới quyền người gọi để áp dụng trọn vẹn `ir.access` (vd `faculty_leader` chỉ thấy lớp Khoa mình, `student` thấy các lớp `open`, `accountant` bị `AccessError`).
   - Lọc trên tập `open_sections` đã được cấp quyền theo `semester_id` và `course_id` (nếu có) và trả về recordset `self.browse(matched_ids)` (giữ nguyên thứ tự `_order` của `tbu.class.section`).
4. **`tbu.class.section.has_available_seat(self)`**:
   - `self.ensure_one()`, `self.check_access('read')`.
   - Trả về `bool(self.state == 'open' and self.active and self.enrolled_count < self.max_capacity)`.

---

## 4. Ràng buộc Dữ liệu & Logic Kiểm tra

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)

Tuân thủ chuẩn Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` — tên bắt đầu bằng `_` và không kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Loại (`table_objects.py`) | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|---|
| `tbu.class.section` | `_semester_code_lower_uniq` | `models.UniqueIndex` | `'(semester_id, LOWER(code))'` | `'Mã lớp học phần đã tồn tại trong học kỳ này (không phân biệt chữ hoa/thường).'` |
| `tbu.class.section` | `_max_capacity_positive` | `models.Constraint` | `'CHECK (max_capacity > 0)'` | `'Sĩ số tối đa của lớp học phần phải lớn hơn 0.'` |
| `tbu.class.section` | `_enrolled_count_bounds` | `models.Constraint` | `'CHECK (enrolled_count >= 0 AND enrolled_count <= max_capacity)'` | `'Sĩ số đã đăng ký phải nằm trong khoảng từ 0 đến sĩ số tối đa.'` |
| `tbu.class.section` | `_semester_course_state_idx` | `models.Index` | `'(semester_id, course_id, state, active)'` | *(Index tối ưu truy vấn mở lớp theo học kỳ & học phần)* |
| `tbu.class.schedule` | `_day_of_week_check` | `models.Constraint` | `"CHECK (day_of_week IN ('1','2','3','4','5','6','7'))"` | `'Thứ trong tuần phải thuộc giá trị từ 1 (Thứ 2) đến 7 (Chủ nhật).'` |
| `tbu.class.schedule` | `_minute_range_check` | `models.Constraint` | `'CHECK (start_minute >= 0 AND end_minute <= 1440 AND end_minute > start_minute)'` | `'Khung thời gian buổi học không hợp lệ (giờ kết thúc phải lớn hơn giờ bắt đầu trong 00:00–24:00).'` |
| `tbu.class.schedule` | `_date_range_check` | `models.Constraint` | `'CHECK (end_date >= start_date)'` | `'Ngày kết thúc buổi học phải lớn hơn hoặc bằng ngày bắt đầu.'` |
| `tbu.class.schedule` | `_room_conflict_idx` | `models.Index` | `'(semester_id, room_id, day_of_week, start_date, end_date, start_minute, end_minute)'` | *(Index tối ưu phát hiện trùng phòng)* |
| `tbu.class.schedule` | `_lecturer_conflict_idx` | `models.Index` | `'(semester_id, effective_lecturer_id, day_of_week, start_date, end_date, start_minute, end_minute)'` | *(Index tối ưu phát hiện trùng giảng viên)* |
| `tbu.class.schedule` | `_section_order_idx` | `models.Index` | `'(section_id, day_of_week, start_minute)'` | *(Index tối ưu đọc lịch theo lớp)* |

### 4.2. Ràng buộc mức ORM (`@api.constrains`) & Bảo vệ Field

1. **Chuẩn mã & bảo vệ ghi trường hệ thống trên `tbu.class.section`:**
   - `@api.constrains('code')`: kiểm tra `code` không rỗng, khớp regex `^[A-Za-z0-9_.-]+$`.
   - `_has_field_access(self, field, operation)`: chặn người dùng (`not self.env.su`) ghi trực tiếp (`operation == 'write'`) vào `faculty_id`, `enrolled_count`, và toàn bộ các trường nhãn `compute_sudo` (`semester_code`, `semester_name`, `course_code`, `course_name`, `course_credits`, `faculty_name`, `lecturer_name`). Trong `create()`, ép `enrolled_count = 0` và `state = 'draft'`.
   - `@api.constrains('course_id')`: khi ở trạng thái `draft`, yêu cầu `course_id.active` là `True`.
   - `@api.constrains('lecturer_id')`: nếu có `lecturer_id`, yêu cầu `lecturer_id.active` là `True` và `lecturer_id.employment_status == 'active'`.
   - `@api.constrains('semester_id', 'max_capacity')`:
     - Nếu `section` đã có `schedule_ids`: mọi buổi lịch phải có `start_date >= semester_id.start_date` và `end_date <= semester_id.end_date`.
     - Kiểm tra sức chứa các phòng đang gán trong `schedule_ids` (khi quy tắc sức chứa được bật).
2. **Ràng buộc khung giờ, ngày học & sức chứa phòng trên `tbu.class.schedule`:**
   - `_has_field_access(self, field, operation)`: chặn ghi trực tiếp (`not self.env.su`) vào `semester_id`, `faculty_id`, `section_state`, `start_minute`, `end_minute`, `effective_lecturer_id` và các trường nhãn `*_code`/`*_name`/`slot_label`.
   - `@api.constrains('start_slot_id', 'end_slot_id')`: kiểm tra `start_slot_id.active` và `end_slot_id.active` (khi tạo/sửa tiết), và `end_slot_id.start_minute >= start_slot_id.start_minute` (đảm bảo `start_minute < end_minute`).
   - `@api.constrains('start_date', 'end_date', 'section_id')`: kiểm tra `end_date >= start_date`, đồng thời `start_date >= section_id.semester_id.start_date` và `end_date <= section_id.semester_id.end_date`.
   - `@api.constrains('room_id', 'section_id')` (Kiểm tra sức chứa phòng — không hard-code):
     - Tra cứu `tbu.system.parameter.sudo().get_param_value('tbu.scheduling.enforce_room_capacity', default=True)` (với `check_access` trên `tbu.class.schedule` đã xác thực trước đó).
     - Khi tham số là `True`, kiểm tra `schedule.room_id.capacity >= schedule.section_id.max_capacity`. Nếu nhỏ hơn -> `ValidationError` ("Sức chứa phòng học nhỏ hơn sĩ số tối đa của lớp học phần.").
   - `@api.constrains('lecturer_id')`: nếu chỉ định riêng `lecturer_id`, yêu cầu `lecturer_id.active` là `True` và `lecturer_id.employment_status == 'active'`.
3. **Kiểm tra trùng lịch Phòng học & Giảng viên (`_check_schedule_conflicts`):**
   - Áp dụng cho mọi bản ghi `tbu.class.schedule` mà lớp chủ quản có `section_id.state != 'cancelled'` và `section_id.active == True`.
   - Hai buổi lịch `A` và `B` (`A.id != B.id`) giao thoa khi thỏa đồng thời:
     1. `A.semester_id == B.semester_id`
     2. `A.day_of_week == B.day_of_week`
     3. `A.start_date <= B.end_date` AND `A.end_date >= B.start_date`
     4. `A.start_minute < B.end_minute` AND `A.end_minute > B.start_minute` *(khoảng nửa mở: biên chạm nhau như `07:00–07:50` và `07:50–08:40` có `470 < 470` là `False` -> hợp lệ, KHÔNG trùng)*
     5. `B.section_id.state != 'cancelled'` AND `B.section_id.active == True`.
   - Nếu thỏa điều kiện giao thoa trên:
     - `A.room_id == B.room_id` -> `ValidationError` ("Trùng lịch phòng học ...")
     - `A.effective_lecturer_id` khác rỗng và `A.effective_lecturer_id == B.effective_lecturer_id` -> `ValidationError` ("Trùng lịch giảng dạy của giảng viên ...")

---

## 5. Cơ chế Chống Trùng lịch & An toàn Đồng thời (Concurrency-Safe PostgreSQL Locking)

### 5.1. Tại sao chỉ dùng `@api.constrains` là KHÔNG ĐỦ trong Odoo 20.0?

Theo kiểm chứng tại `D:\coding\Odoo_20\server\odoo\sql_db.py` (dòng 238 & 818), toàn bộ cursor của Odoo 20.0 mở giao dịch ở mức cô lập **`ISOLATION_LEVEL_REPEATABLE_READ`** (*Snapshot Isolation* của PostgreSQL):

1. Nếu chỉ dùng `@api.constrains` (thực thi `SELECT` thông thường không khóa hàng), hai giao dịch đồng thời `T1` và `T2` đều nhìn thấy **snapshot tại thời điểm bắt đầu giao dịch của riêng mình** — không giao dịch nào nhìn thấy bản ghi `tbu_class_schedule` chưa commit của giao dịch kia.
2. Vì `T1` và `T2` cùng `INSERT` hai dòng mới (PK khác nhau) vào `tbu_class_schedule`, không xảy ra xung đột ghi trên cùng một dòng `tbu_class_schedule`, nên PostgreSQL **không** tự hủy một trong hai giao dịch -> cả `T1` và `T2` cùng commit thành công -> **trùng phòng hoặc trùng giảng viên (double-booking)**.
3. **Điểm đặc biệt của `REPEATABLE READ` khi chỉ `SELECT ... FOR UPDATE` mà không cập nhật hàng cha:**
   - Ngay cả khi `T1` và `T2` cùng chạy `SELECT id FROM tbu_room WHERE id = R1 FOR UPDATE`, nếu `T1` chỉ khóa đọc-ghi (`FOR UPDATE`) trên `tbu_room` rồi `INSERT` vào `tbu_class_schedule` mà **không** thực hiện lệnh `UPDATE` nào lên dòng `tbu_room`, thì khi `T1` commit, `T2` thức dậy vẫn tiếp tục chạy bằng **snapshot cũ của `T2`** (đã chụp trước khi `T1` commit) nên `SELECT` trên `tbu_class_schedule` của `T2` **vẫn không thấy dòng mới của `T1`**!

### 5.2. Giao thức Khóa Giao dịch Nhất quán (Consistent Lock Ordering + MVCC Lock Version Bump)

Mọi luồng ghi có thể làm phát sinh/thay đổi lịch hoạt động — bao gồm:
- `tbu.class.schedule.create(vals_list)`
- `tbu.class.schedule.write(vals)` (đặc biệt khi đổi `room_id`, `lecturer_id`, `section_id`, `day_of_week`, `start_slot_id`, `end_slot_id`, `start_date`, `end_date`)
- `tbu.class.section.write(vals)` (đặc biệt khi đổi `lecturer_id`, `semester_id`, `active`, `state`)
- `tbu.class.section.action_open()`

**BẮT BUỘC** thực thi tuần tự theo đúng 4 bước sau trong cùng transaction (sau khi `self.check_access(...)` đã qua):

1. **Thu thập đầy đủ tài nguyên liên quan (cả cũ lẫn mới):**
   - `room_ids`: tập tất cả `room_id` cũ và mới của các buổi lịch bị tác động.
   - `lecturer_ids`: tập tất cả `effective_lecturer_id` cũ và mới (gồm `schedule.lecturer_id`, `section.lecturer_id` cũ, `vals.get('lecturer_id')` mới).
2. **Khóa theo Thứ tự Toàn cục Cố định (Anti-Deadlock):**
   - Luôn khóa **`tbu_room` trước**, sắp xếp theo `id` tăng dần (`sorted(set(room_ids))`):
     ```sql
     SELECT id FROM tbu_room WHERE id IN %s ORDER BY id FOR UPDATE
     ```
   - Sau đó khóa **`tbu_lecturer`**, sắp xếp theo `id` tăng dần (`sorted(set(lecturer_ids))`):
     ```sql
     SELECT id FROM tbu_lecturer WHERE id IN %s ORDER BY id FOR UPDATE
     ```
   - Vì mọi giao dịch đều tuân thủ duy nhất thứ tự `(tbu_room.id ASC) -> (tbu_lecturer.id ASC)`, đồ thị chờ không bao giờ có chu trình -> **0 deadlock**.
3. **Ghi thay đổi và Kiểm tra giao thoa (Flush + Conflict Check):**
   - Gọi `super().create(...)` / `super().write(...)`, `flush_model()` để đẩy dữ liệu mới xuống cursor hiện tại, sau đó chạy kiểm tra trùng lịch `_check_schedule_conflicts()` trên toàn bộ lịch bị ảnh hưởng (`ValidationError` nếu trùng ngay trong snapshot hiện tại).
4. **Cập nhật `schedule_lock_version` trên các hàng `tbu_room` / `tbu_lecturer` đã khóa (Triệt tiêu Snapshot Skew của `REPEATABLE READ`):**
   - Chỉ khi kiểm tra xung đột ở bước 3 hợp lệ và chuẩn bị hoàn tất ghi:
     ```sql
     UPDATE tbu_room
        SET schedule_lock_version = COALESCE(schedule_lock_version, 0) + 1
      WHERE id IN %s;

     UPDATE tbu_lecturer
        SET schedule_lock_version = COALESCE(schedule_lock_version, 0) + 1
      WHERE id IN %s;
     ```
   - **Hiệu ứng trên PostgreSQL `REPEATABLE READ`:** Nếu giao dịch `T2` đang chờ `FOR UPDATE` (có snapshot chụp trước khi `T1` commit), ngay khi `T1` commit lệnh `UPDATE` này, PostgreSQL lập tức ném **`psycopg2.errors.SerializationFailure` (`could not serialize access due to concurrent update`)** cho `T2` và rollback `T2` — đảm bảo tuyệt đối **không bao giờ có 2 giao dịch cùng commit đè lịch**. Trên tầng HTTP/RPC của Odoo 20 (`server/odoo/http/retrying.py`), `SerializationFailure` tự động được retry bằng một transaction/snapshot mới, khi đó `T2` nhìn thấy lịch đã commit của `T1` và báo `ValidationError` thân thiện.

> **Lưu ý khi dùng `tbu.room` / `tbu.lecturer` trong `create`/`write` của `tbu_scheduling`:** Dùng SQL trực tiếp cho 2 lệnh `SELECT ... FOR UPDATE` và `UPDATE ... schedule_lock_version` (chỉ sau khi `self.check_access(...)` trên `tbu.class.section` / `tbu.class.schedule` đã thành công) để không làm thay đổi `write_date`/`write_uid` của `tbu.room`/`tbu.lecturer` và không bị vướng `FOR UPDATE SKIP LOCKED` của `lock_for_update()` (vốn bỏ qua hàng đang khóa và ném `LockError` ngay lập tức thay vì tuần tự hóa).

---

## 6. State Machine / Vòng đời `tbu.class.section`

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo mới (Phòng Đào tạo)
    draft --> open : action_open()\n[Học kỳ open, không trùng lịch]
    open --> locked : action_lock()\n[Chốt danh sách lớp]
    locked --> closed : action_close()\n[Kết thúc lớp học phần]
    draft --> cancelled : action_cancel()\n[enrolled_count == 0]
    open --> cancelled : action_cancel()\n[enrolled_count == 0]
    locked --> cancelled : action_cancel()\n[enrolled_count == 0]
    closed --> [*] : Bất biến (Không sửa / Không xóa)
    cancelled --> [*] : Bất biến (Giải phóng phòng & GV)
```

| Chuyển trạng thái | Phương thức | Điều kiện tiên quyết | Tác vụ phụ & Audit | Nhóm quyền |
|---|---|---|---|---|
| `[*] -> draft` | `create()` | Hợp lệ `code`, `max_capacity > 0`, `course_id.active` | Ép `state = 'draft'`, `enrolled_count = 0` | `group_tbu_academic_office` |
| `draft -> open` | `action_open()` | `state == 'draft'`, `active == True`, `semester_id.state == 'open'`, `course_id.active == True`, không xung đột lịch phòng/GV | Khóa phòng & GV -> kiểm tra trùng lịch -> đặt `state = 'open'`, ghi `opened_by_id`, `opened_at` | `group_tbu_academic_office` |
| `open -> locked` | `action_lock()` | `state == 'open'` | Đặt `state = 'locked'`, ghi `locked_by_id`, `locked_at` | `group_tbu_academic_office` |
| `locked -> closed` | `action_close()` | `state == 'locked'` | Đặt `state = 'closed'`, ghi `closed_by_id`, `closed_at` | `group_tbu_academic_office` |
| `draft / open / locked -> cancelled` | `action_cancel()` | `state in ('draft', 'open', 'locked')`, **`enrolled_count == 0`** | Đặt `state = 'cancelled'`, ghi `cancelled_by_id`, `cancelled_at` (tự động giải phóng khe phòng & GV cho lớp khác) | `group_tbu_academic_office` |

### Quy tắc Bất biến & Bảo vệ `write` / `unlink`

1. **Chặn sửa `state` trực tiếp:** Mọi thay đổi `state` qua `write()` không thông qua các phương thức `action_*()` (`_tbu_allow_state_transition` context hoặc gọi `super().write(...)` nội bộ) đều bị chặn (`UserError`).
2. **Khi `state in ('closed', 'cancelled')`:**
   - Cấm sửa bất kỳ trường nghiệp vụ nào trên `tbu.class.section` (kể cả `code`, `name`, `semester_id`, `course_id`, `lecturer_id`, `max_capacity`, `active`) -> `UserError`.
   - Cấm `create`, `write`, `unlink` trên các `tbu.class.schedule` thuộc lớp đó -> `UserError`.
3. **Khi `state == 'locked'`:**
   - Cấm đổi `semester_id`, `course_id`, `code`, `active=False` -> `UserError`.
   - Nếu có `enrolled_count > 0`, cấm giảm `max_capacity < enrolled_count`.
4. **Bảo vệ xóa (`@api.ondelete(at_uninstall=False)`):**
   - `tbu.class.section`: chỉ cho phép `unlink()` khi `state == 'draft'` và `enrolled_count == 0`; các trạng thái khác hoặc `enrolled_count > 0` -> `UserError`.
   - `tbu.class.schedule`: cấm `unlink()` nếu `section_id.state in ('locked', 'closed', 'cancelled')` -> `UserError`.

---

## 7. Ma trận Phân quyền 6 Vai trò & `security/ir.access.csv` (Odoo 20.0, ADR-006)

### 7.1. Bảng Ma trận Quyền (Model × 6 Vai trò + Default-Deny)

| Model | `Phòng Đào tạo` | `Admin kỹ thuật` | `Lãnh đạo Khoa` | `Kế toán` | `Giảng viên` (Portal) | `Sinh viên` (Portal) | `base.group_user` / `portal` thuần |
|---|---|---|---|---|---|---|---|
| `tbu.class.section` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids` & `semester_id.state in ('open','closed')`) | **Cấm (`0` quyền)** | `r` (Lớp được phân công chính hoặc có buổi dạy thuộc lớp & `state in ('open','locked','closed')`) | `r` (Lớp đang mở: `state = 'open'` & `active = True`) | **Cấm (`0` quyền)** |
| `tbu.class.schedule` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids` & `semester_id.state in ('open','closed')`) | **Cấm (`0` quyền)** | `r` (`effective_lecturer_id.user_id = user.id` & `section_state in ('open','locked','closed')`) | `r` (`section_state = 'open'` & `section_id.active = True`) | **Cấm (`0` quyền)** |

> **Kiểm chứng Default-Deny & Bảo vệ Danh mục nền (`TC-CAT-09` / `TC-CUR-09` / `TC-PEO-09`):**
> - **Không** bổ sung bất kỳ dòng nào cho `tbu.room`, `tbu.time.slot`, `tbu.semester`, `tbu.course`, `tbu.faculty`, `tbu.lecturer` trong `tbu_scheduling/security/ir.access.csv`.
> - Trong `ir.access.csv` cho `group_tbu_faculty_leader`, thêm điều kiện `('semester_id.state', 'in', ('open', 'closed'))` để đồng bộ với quyền đọc `tbu.semester` đã thiết kế tại `P02 (tbu_catalog)`.
> - Nhờ đánh giá `sec_domain` dưới `su=True` tại `server/odoo/orm/models.py:4920`, domain `('effective_lecturer_id.user_id', '=', user.id)` của Portal Giảng viên hoạt động chuẩn xác dù trường `effective_lecturer_id` được bảo vệ `groups=OFFICE_ADMIN_GROUPS`.

### 7.2. Nội dung `security/ir.access.csv` (Chuẩn 6 cột Odoo 20.0)

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_class_section_academic_office,tbu.class.section academic_office,tbu.class.section,tbu_base.group_tbu_academic_office,crud,
access_tbu_class_section_sys_admin,tbu.class.section sys_admin read,tbu.class.section,tbu_base.group_tbu_sys_admin,r,
access_tbu_class_section_faculty_leader,tbu.class.section faculty_leader read own,tbu.class.section,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids), ('semester_id.state', 'in', ('open', 'closed'))]"
access_tbu_class_section_lecturer,tbu.class.section lecturer read assigned,tbu.class.section,tbu_base.group_tbu_lecturer,r,"['&', ('state', 'in', ('open', 'locked', 'closed')), '|', ('lecturer_id.user_id', '=', user.id), ('schedule_ids.effective_lecturer_id.user_id', '=', user.id)]"
access_tbu_class_section_student,tbu.class.section student read open,tbu.class.section,tbu_base.group_tbu_student,r,"[('state', '=', 'open'), ('active', '=', True)]"
access_tbu_class_schedule_academic_office,tbu.class.schedule academic_office,tbu.class.schedule,tbu_base.group_tbu_academic_office,crud,
access_tbu_class_schedule_sys_admin,tbu.class.schedule sys_admin read,tbu.class.schedule,tbu_base.group_tbu_sys_admin,r,
access_tbu_class_schedule_faculty_leader,tbu.class.schedule faculty_leader read own,tbu.class.schedule,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids), ('semester_id.state', 'in', ('open', 'closed'))]"
access_tbu_class_schedule_lecturer,tbu.class.schedule lecturer read assigned,tbu.class.schedule,tbu_base.group_tbu_lecturer,r,"[('effective_lecturer_id.user_id', '=', user.id), ('section_state', 'in', ('open', 'locked', 'closed'))]"
access_tbu_class_schedule_student,tbu.class.schedule student read open,tbu.class.schedule,tbu_base.group_tbu_student,r,"[('section_state', '=', 'open'), ('section_id.active', '=', True)]"
```

---

## 8. Danh sách View/Menu Dự kiến (A3) & Kịch bản Kiểm thử Bắt buộc (A4)

### 8.1. Danh sách View & Menu Dự kiến cho A3

Mọi XML view tuân thủ nghiêm ngặt chuẩn Odoo 20.0 (dùng `<list>`, tuyệt đối **không** dùng `<tree>`, `attrs`, `states`; dùng biểu thức Python trực tiếp cho `invisible`, `readonly`, `required`):

1. **Cây Menu (`views/tbu_scheduling_menus.xml`):**
   - `menu_tbu_scheduling_root`: `name="Lớp học phần & TKB"`, `parent="tbu_base.menu_tbu_root"`, `sequence="60"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"`
     - `menu_tbu_class_section`: `name="Lớp học phần"`, `parent="menu_tbu_scheduling_root"`, `action="action_tbu_class_section"`, `sequence="10"`
     - `menu_tbu_class_schedule`: `name="Lịch học / Thời khóa biểu"`, `parent="menu_tbu_scheduling_root"`, `action="action_tbu_class_schedule"`, `sequence="20"`

2. **Views cho `tbu.class.section` (`views/tbu_class_section_views.xml`):**
   - `tbu_class_section_view_list` (`<list>`):
     - Các cột: `code`, `name`, `semester_id`, `course_id`, `faculty_id`, `lecturer_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`), `lecturer_name` (`groups="tbu_base.group_tbu_faculty_leader"`), `enrolled_count`, `max_capacity`, `schedule_summary` (`optional="show"`), `state` (`widget="badge"`).
   - `tbu_class_section_view_form` (`<form>`):
     - `<header>`:
       - `Mở đăng ký` (`name="action_open"`, `type="object"`, `class="btn-primary"`, `invisible="state != 'draft'"`, `groups="tbu_base.group_tbu_academic_office"`)
       - `Chốt lớp` (`name="action_lock"`, `type="object"`, `invisible="state != 'open'"`, `groups="tbu_base.group_tbu_academic_office"`)
       - `Kết thúc lớp` (`name="action_close"`, `type="object"`, `invisible="state != 'locked'"`, `groups="tbu_base.group_tbu_academic_office"`)
       - `Hủy lớp` (`name="action_cancel"`, `type="object"`, `invisible="state not in ('draft', 'open', 'locked')"`, `groups="tbu_base.group_tbu_academic_office"`)
       - `<field name="state" widget="statusbar" statusbar_visible="draft,open,locked,closed"/>`
     - `<sheet>`:
       - Nhóm thông tin lớp: `code` (`readonly="state != 'draft'"`), `name` (`readonly="state in ('closed', 'cancelled')"`), `semester_id` (`readonly="state != 'draft'"`), `course_id` (`readonly="state != 'draft'"`), `faculty_id`, `lecturer_id` (`readonly="state in ('closed', 'cancelled')"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`), `lecturer_name` (`groups="tbu_base.group_tbu_faculty_leader"`), `max_capacity` (`readonly="state in ('closed', 'cancelled')"`), `enrolled_count`, `remaining_seats`, `active` (`readonly="state in ('locked', 'closed', 'cancelled')"`).
       - `<notebook>`:
         - Tab `Lịch học / Thời khóa biểu`: `<field name="schedule_ids" readonly="state in ('closed', 'cancelled')">` với `<list editable="bottom">` gồm `day_of_week`, `start_slot_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`), `end_slot_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`), `slot_label` (`groups="tbu_base.group_tbu_faculty_leader"`), `room_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`), `room_code` (`groups="tbu_base.group_tbu_faculty_leader"`), `lecturer_id` (`groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office"`), `lecturer_name` (`groups="tbu_base.group_tbu_faculty_leader"`), `start_date`, `end_date`.
         - Tab `Ghi chú & Audit`: `note`, `opened_by_id`, `opened_at`, `locked_by_id`, `locked_at`, `closed_by_id`, `closed_at`, `cancelled_by_id`, `cancelled_at`.
   - `tbu_class_section_view_search` (`<search>`):
     - Tìm theo `code`, `name`, `course_code`, `course_name`, `semester_code`, `lecturer_name`.
     - Filter: `Nháp`, `Mở đăng ký`, `Đã chốt`, `Đã kết thúc`, `Đã hủy`, `Đã lưu trữ`.
     - Group By: `semester_id`, `faculty_id`, `course_id`, `state`.

3. **Views cho `tbu.class.schedule` (`views/tbu_class_schedule_views.xml`):**
   - `tbu_class_schedule_view_list` (`<list>`): `section_id`, `course_code`, `course_name`, `day_of_week`, `slot_label`, `room_code`, `lecturer_name`, `start_date`, `end_date`, `section_state` (`widget="badge"`).
   - `tbu_class_schedule_view_form` (`<form>`): chọn `section_id`, `day_of_week`, `start_slot_id`/`end_slot_id`, `room_id`, `lecturer_id` (kèm nhóm hiển thị nhãn an toàn cho `faculty_leader`), `start_date`, `end_date`, `start_minute`, `end_minute`, `note`.
   - `tbu_class_schedule_view_search` (`<search>`): tìm theo `section_id`, `course_code`, `room_code`, `lecturer_name`; Group By `semester_id`, `day_of_week`, `faculty_id`, `section_state`.

### 8.2. Kịch bản Kiểm thử Bắt buộc cho A4 (`tests/`)

Chạy độc lập qua `scripts/run_test.ps1 -Module tbu_scheduling` ở cả `-Mode install` và `-Mode upgrade` trên DB `tbu_test_*` (bắt buộc `test count > 0` và `0 failed, 0 error(s)`):

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-SCH-01` | CRUD Lớp học phần & Tính duy nhất `code` theo học kỳ | Tạo `tbu.class.section` hợp lệ, xác nhận `faculty_id` tự đồng bộ từ `course_id.faculty_id`; kiểm chứng trùng `code` không phân biệt hoa/thường (`'it101-01'` vs `'IT101-01'`) trong **cùng** học kỳ bị chặn, nhưng cho phép dùng cùng `code` ở **học kỳ khác**; kiểm chứng `code` chứa khoảng trắng, `max_capacity <= 0`, `enrolled_count < 0` hoặc sửa trực tiếp `enrolled_count` qua RPC bị chặn. |
| `TC-SCH-02` | CRUD Buổi lịch học, Phạm vi ngày & Sức chứa phòng | Kiểm tra `end_date < start_date`, ngày ngoài `[semester.start_date, semester.end_date]`, `end_slot` trước `start_slot` đều raise `ValidationError`; kiểm tra mặc định phòng có `capacity < section.max_capacity` bị chặn (`ValidationError`), và cho phép khi tham số `tbu.scheduling.enforce_room_capacity` đặt `false`. |
| `TC-SCH-03` | Chống trùng lịch Phòng học & Các ca biên hợp lệ | (a) Hai lớp khác nhau trùng học kỳ, trùng thứ, giao khoảng ngày, giao `[start_minute, end_minute)` trên cùng phòng -> `ValidationError`; (b) Hai lớp dùng cùng phòng, cùng thứ nhưng khung giờ **biên chạm nhau** (`07:00–07:50` và `07:50–08:40`) -> tạo thành công; (c) Hai lớp dùng cùng phòng nhưng **khoảng ngày rời nhau** (`[start_date, end_date]` không giao nhau) -> tạo thành công; (d) Lớp ở trạng thái `cancelled` không chặn phòng của lớp mới. |
| `TC-SCH-04` | Chống trùng lịch Giảng viên (Kế thừa, Riêng buổi & Đổi GV trên Section) | (a) Hai lớp khác phòng cùng giao giờ có cùng `section.lecturer_id` (để trống `schedule.lecturer_id`) -> `ValidationError`; (b) Lớp có `schedule.lecturer_id` chỉ định riêng gây trùng với buổi học của giảng viên đó ở lớp khác -> `ValidationError`; (c) Tạo trước lớp `S2` chưa gán GV với lịch trùng giờ lớp `S1` (của GV A), sau đó gọi `S2.write({'lecturer_id': GV_A.id})` -> phải raise `ValidationError` và giữ nguyên `S2.lecturer_id == False`. |
| `TC-SCH-05` | State Machine, Bất biến & Bảo vệ `unlink` | Kiểm chứng `draft -> open -> locked -> closed` và `open -> cancelled`; không thể mở lớp khi học kỳ đang `draft`; `action_cancel()` bị chặn khi `enrolled_count > 0`; khi `closed`/`cancelled` cấm sửa cấu trúc và cấm tạo/sửa/xóa `schedule_ids`; `unlink` chỉ thành công ở `draft` với `enrolled_count == 0`. |
| `TC-SCH-06` | Public APIs cho `P07b (tbu_enrollment)` | Kiểm chứng `check_sections_time_conflict()`, `find_schedule_conflicts()`, `get_open_sections_for_semester(semester_id, course_id)`, `has_available_seat()`: trả đúng cặp xung đột khi giao giờ/ngày/thứ/học kỳ, trả `[]` khi chạm biên giờ hoặc khác tuần/ngày, lọc đúng theo quyền người gọi (`academic_office`, `faculty_leader`, `student`). |
| `TC-SCH-07` | Safe Labels (`compute_sudo=True`) & Bảo vệ hợp đồng `TC-CAT-09`/`TC-CUR-09`/`TC-PEO-09` | Portal `student` và `lecturer` đọc được `course_code`, `course_name`, `course_credits`, `semester_name`, `faculty_name`, `lecturer_name`, `room_code`, `room_name`, `slot_label`, `schedule_summary` trên lớp/lịch được phép; nhưng gọi trực tiếp `tbu.room`, `tbu.time.slot`, `tbu.semester`, `tbu.course`, `tbu.lecturer` (người khác) hoặc `search([('room_id', '!=', False)])` phải bị `AccessError`. |
| `TC-SCH-08` | Ma trận Phân quyền `.with_user()` đủ 8 nhóm (Chống IDOR) | Kiểm tra đủ 6 vai trò TBU + `base.group_user` thuần + `base.group_portal` thuần trên cả `tbu.class.section` và `tbu.class.schedule`: (a) `academic_office`: `crud`; (b) `sys_admin`: chỉ `r`; (c) `faculty_leader`: chỉ `r` lớp/lịch thuộc `tbu_faculty_ids` & học kỳ `open`/`closed`, chặn Khoa khác; (d) `lecturer`: chỉ `r` lớp/lịch được phân công (cả qua `section.lecturer_id` lẫn `schedule.lecturer_id`) với `state in ('open','locked','closed')`, chặn lớp GV khác & `draft`/`cancelled`; (e) `student`: chỉ `r` lớp/lịch `open`, chặn `draft`/`locked`/`closed`/`cancelled`; (f) `accountant`, `base.group_user`, `base.group_portal`: `AccessError` toàn phần. |
| `TC-SCH-09` | Kiểm thử Cạnh tranh Đa Kết nối PostgreSQL (Multi-Connection Concurrency) | Mở các kết nối PostgreSQL độc lập (cursor/thread riêng với `threading.Barrier`, commit thật trên DB `tbu_test_*`, dọn sạch bản ghi test sau chạy): (a) 2+ kết nối đồng thời đặt 2 lớp khác nhau vào **cùng 1 phòng** trùng giờ -> đúng **1** kết nối thành công, kết nối còn lại bị chặn (`SerializationFailure` hoặc `ValidationError` sau retry), DB chỉ có đúng 1 buổi lịch (`0` double-booking); (b) 2+ kết nối đồng thời đặt 2 lớp ở 2 phòng khác nhau cho **cùng 1 giảng viên** trùng giờ -> đúng **1** kết nối thành công; (c) 2 kết nối đồng thời đặt lịch liên quan chéo `(Room A, Room B)` hoặc `(Room, Lecturer)` -> **0 deadlock**. |
| `TC-SCH-10` | Tuân thủ XML View Odoo 20.0 & Upgrade Mode | Xác minh toàn bộ XML view không chứa `<tree>`, `attrs`, `states`; gọi `get_views` không lỗi; xác minh `menu_tbu_scheduling_root` (`sequence="60"`) tồn tại và ẩn với `accountant`; toàn bộ suite PASS ở cả `-Mode install` và `-Mode upgrade`. |

---

## Phụ lục: Mở rộng Wizard Xếp TKB Tự động & Lưới Thời khóa biểu (OWL 3)

> **Phạm vi mở rộng:** Bổ sung 02 model `TransientModel` phục vụ xếp thời khóa biểu tự động theo luồng `Preview -> Apply`, 01 Public API trả dữ liệu lưới thời khóa biểu tuân thủ `ir.access` (0 `.sudo()`), 01 Client Action OWL 3 (`tbu_scheduling.timetable_grid`) và 02 menu mới dưới `menu_tbu_scheduling_root`. Không thay đổi cấu trúc/DAG hay hợp đồng bảo mật hiện hữu của `tbu_scheduling`.

### A.1. Sơ đồ Quan hệ Mở rộng (`erDiagram`)

```mermaid
erDiagram
    tbu_auto_schedule_wizard ||--o{ tbu_auto_schedule_wizard_line : "line_ids (cascade)"
    tbu_semester ||--o{ tbu_auto_schedule_wizard : "semester_id (cascade)"
    tbu_faculty |o--o{ tbu_auto_schedule_wizard : "faculty_id (set null)"
    tbu_auto_schedule_wizard }o--o{ tbu_class_section : "section_ids"
    tbu_auto_schedule_wizard }o--o{ tbu_room : "room_ids"
    tbu_class_section ||--o{ tbu_auto_schedule_wizard_line : "section_id (cascade)"
    tbu_time_slot |o--o{ tbu_auto_schedule_wizard_line : "start_slot_id / end_slot_id"
    tbu_room |o--o{ tbu_auto_schedule_wizard_line : "room_id"
```

### A.2. Data Dictionary cho Wizard Xếp TKB Tự động

#### A.2.1. Model `tbu.auto.schedule.wizard` (`TransientModel`)

- **Bảng PostgreSQL:** `tbu_auto_schedule_wizard`
- **`_description`:** `Trình hướng dẫn xếp thời khóa biểu tự động`

| Field | Kiểu Odoo | `required` | `default` | `domain` / Thuộc tính | Mô tả nghiệp vụ |
|---|---|---|---|---|---|
| `semester_id` | `fields.Many2one('tbu.semester')` | `True` | — | `domain="[('state', 'in', ('draft', 'open'))]"`, `ondelete='cascade'` | Học kỳ cần xếp TKB |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `False` | `ondelete='set null'` | Lọc tùy chọn theo Khoa quản lý học phần |
| `section_ids` | `fields.Many2many('tbu.class.section')` | `False` | — | `domain="[('semester_id', '=', semester_id), ('state', 'in', ('draft', 'open'))]"` | Danh sách lớp chỉ định; để trống = lấy tất cả lớp có `state in ('draft', 'open')` và `active=True` thuộc `semester_id` (và `faculty_id` nếu chọn) |
| `room_ids` | `fields.Many2many('tbu.room')` | `False` | — | `domain="[('active', '=', True)]"` | Danh sách phòng ứng viên; để trống = mọi phòng `active=True` |
| `sessions_per_week` | `fields.Integer` | `True` | `1` | Ràng buộc `1 <= sessions_per_week <= 6` | Số buổi học/tuần cần xếp cho mỗi lớp |
| `slots_per_session` | `fields.Integer` | `True` | `3` | Ràng buộc `1 <= slots_per_session <= 6` | Số tiết liên tiếp mỗi buổi (ghép các `tbu.time.slot` `active=True`, cùng `session`, `period_number` liên tiếp) |
| `weekday_scope` | `fields.Selection` | `True` | `'mon_sat'` | `[('mon_sat','Thứ 2 – Thứ 7'), ('mon_fri','Thứ 2 – Thứ 6'), ('all','Cả tuần (Thứ 2 – CN)')]` | Phạm vi các thứ trong tuần được phép xếp lịch |
| `only_unscheduled` | `fields.Boolean` | `False` | `True` | — | Chỉ xếp cho lớp chưa có buổi lịch nào trong `schedule_ids` |
| `replace_draft_schedules` | `fields.Boolean` | `False` | `False` | — | Nếu bật: chỉ xóa lịch cũ của lớp ở trạng thái **`'draft'`** trước khi áp dụng; **cấm xóa** lịch của lớp `'open'`, `'locked'`, `'closed'`, `'cancelled'` |
| `state` | `fields.Selection` | `True` | `'config'` | `readonly=True`: `[('config','Cấu hình'), ('preview','Xem trước'), ('done','Hoàn tất')]` | Trạng thái luồng `config -> preview -> done` |
| `line_ids` | `fields.One2many('tbu.auto.schedule.wizard.line', 'wizard_id')` | `False` | — | — | Kết quả đề xuất từng buổi học & danh sách không xếp được |
| `scheduled_count` | `fields.Integer` | `False` | `0` | `compute` (số dòng `status == 'proposed'`) | Số buổi đề xuất xếp được |
| `unscheduled_count` | `fields.Integer` | `False` | `0` | `compute` (số dòng `status == 'unscheduled'`) | Số buổi/lớp không thể xếp được |
| `summary_note` | `fields.Text` | `False` | `False` | `readonly=True` | Tóm tắt kết quả xem trước hoặc áp dụng |

#### A.2.2. Model `tbu.auto.schedule.wizard.line` (`TransientModel`)

- **Bảng PostgreSQL:** `tbu_auto_schedule_wizard_line`
- **`_description`:** `Dòng đề xuất xếp thời khóa biểu tự động`

| Field | Kiểu Odoo | `required` | Thuộc tính | Mô tả nghiệp vụ |
|---|---|---|---|---|
| `wizard_id` | `fields.Many2one('tbu.auto.schedule.wizard')` | `True` | `ondelete='cascade'`, `index=True` | Wizard chủ quản |
| `section_id` | `fields.Many2one('tbu.class.section')` | `True` | `ondelete='cascade'`, `index=True` | Lớp học phần được xét |
| `course_code` | `fields.Char` | `False` | `related='section_id.course_code'` (hoặc sao chép lúc preview), `readonly=True` | Mã học phần |
| `section_code` | `fields.Char` | `False` | `related='section_id.code'`, `readonly=True` | Mã lớp học phần |
| `lecturer_name` | `fields.Char` | `False` | `readonly=True` | Tên giảng viên phụ trách chính |
| `day_of_week` | `fields.Selection` | `False` | `[('1','Thứ 2')..('7','Chủ nhật')]` | Thứ trong tuần được đề xuất |
| `start_slot_id` | `fields.Many2one('tbu.time.slot')` | `False` | `ondelete='set null'` | Tiết bắt đầu |
| `end_slot_id` | `fields.Many2one('tbu.time.slot')` | `False` | `ondelete='set null'` | Tiết kết thúc |
| `room_id` | `fields.Many2one('tbu.room')` | `False` | `ondelete='set null'` | Phòng học đề xuất (Best-Fit) |
| `start_date` | `fields.Date` | `False` | — | Ngày bắt đầu (`semester_id.start_date`) |
| `end_date` | `fields.Date` | `False` | — | Ngày kết thúc (`semester_id.end_date`) |
| `status` | `fields.Selection` | `True` | `[('proposed','Đề xuất'), ('unscheduled','Không xếp được')]`, `default='proposed'` | Trạng thái đề xuất |
| `reason` | `fields.Char` | `False` | `readonly=True` | Lý do không xếp được (vd thiếu phòng đủ sức chứa, kín lịch GV/phòng, thiếu cụm tiết liên tiếp) |

### A.3. Thuật toán `Preview -> Apply` & Ràng buộc Nghiệp vụ

1. **Ràng buộc đầu vào (`@api.constrains`):**
   - `sessions_per_week`: bắt buộc `1 <= sessions_per_week <= 6` (`ValidationError`).
   - `slots_per_session`: bắt buộc `1 <= slots_per_session <= 6` (`ValidationError`).
2. **Xây dựng cụm tiết liên tiếp hợp lệ (`slot blocks`):**
   - Lấy các `tbu.time.slot` có `active=True`, nhóm theo `session`, sắp xếp theo `period_number asc, start_minute asc`.
   - Ghép các cửa sổ trượt độ dài `slots_per_session` sao cho mọi tiết trong cụm cùng `session` và có `period_number` liên tiếp nhau (`p, p+1, ..., p+k-1`).
3. **Sắp xếp lớp theo Most-Constrained-First (MCF):**
   - Khóa sắp xếp giảm dần: **`(1 if sec.lecturer_id else 0, sec.max_capacity, -sec.id)`** (ưu tiên lớp đã có giảng viên, sĩ số lớn, và lớp có `id` nhỏ hơn khi bằng nhau).
4. **Lọc phòng ứng viên & chọn Best-Fit:**
   - Đọc tham số hệ thống `tbu.scheduling.enforce_room_capacity` (mặc định `True`, không hard-code).
   - Nếu bật, chỉ giữ phòng có `room.capacity >= sec.max_capacity`.
   - Sắp xếp phòng theo **Best-Fit**: `(room.capacity, room.id)` tăng dần (`capacity` nhỏ nhất thỏa `>= max_capacity`, hòa thì `id asc`).
5. **Cân bằng phân bổ ngày & tránh xung đột:**
   - Tập thứ hợp lệ theo `weekday_scope`: `mon_fri` = `['1'..'5']`, `mon_sat` = `['1'..'6']`, `all` = `['1'..'7']`.
   - Khi xếp từng buổi `k` trong `sessions_per_week`:
     - **Ưu tiên ngày ít buổi đã xếp hơn** (đếm tổng số buổi đã có + đã đề xuất trên từng thứ trong tuần để phân bổ đều).
     - Kiểm tra giao thoa khoảng phút nửa mở `[start_minute, end_minute)` và khoảng ngày `[semester.start_date, semester.end_date]` với:
       - Lịch hiện hữu của các lớp khác (`state != 'cancelled'`, `active == True`) — ngoại trừ lịch của chính các lớp `'draft'` đang được đánh dấu thay thế khi `replace_draft_schedules=True`.
       - Các dòng `proposed` đã sinh trước đó trong cùng phiên `preview`.
     - **Ràng buộc bắt buộc:** không trùng phòng (`room_id`), không trùng giảng viên (`effective_lecturer_id`), không xếp 2 buổi cùng ngày giao giờ cho cùng 1 lớp học phần (`section_id`).
   - Nếu không tìm được khe `(day_of_week, slot_block, room)` hợp lệ, sinh dòng `status='unscheduled'` kèm `reason` cụ thể; vẫn tiếp tục xét các lớp còn lại.
   - Chuyển `state = 'preview'`. Cho phép quay lại `config` để điều chỉnh tham số.
6. **Áp dụng (`action_apply()`):**
   - Kiểm tra quyền tường minh: bắt buộc người gọi thuộc `tbu_base.group_tbu_academic_office` (nếu không -> `AccessError`).
   - Kiểm tra `state == 'preview'` và chỉ thực thi với các dòng `status == 'proposed'`.
   - **Xử lý `replace_draft_schedules=True`:** chỉ xóa (`unlink()`) lịch cũ của các lớp có `section_id.state == 'draft'`; **tuyệt đối cấm xóa** lịch của các lớp có `state in ('open', 'locked', 'closed', 'cancelled')`.
   - **Tạo lịch chính thức qua ORM chuẩn (`self.env['tbu.class.schedule'].create(...)`)** — đi đầy đủ qua `lock_resources()` (khóa PostgreSQL chống trùng lịch đa kết nối) và `_check_schedule_conflicts()`. **0 `.sudo()`**.
   - Chuyển `state = 'done'` và cập nhật `summary_note`.

### A.4. Bổ sung Ma trận Quyền `security/ir.access.csv` (6 cột Odoo 20.0)

Bổ sung **04 dòng** vào `custom_addons/tbu_scheduling/security/ir.access.csv` (theo mẫu owner-only restriction chuẩn Odoo 20.0 tại `server/odoo/addons/base/security/ir.access.csv`):

| Model | `Phòng Đào tạo` | `Admin kỹ thuật` | `Lãnh đạo Khoa` | `Kế toán` | `Giảng viên` (Portal) | `Sinh viên` (Portal) | `base.group_user` / `portal` thuần |
|---|---|---|---|---|---|---|---|
| `tbu.auto.schedule.wizard` | `crud` (Chỉ bản ghi do chính mình tạo) | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** |
| `tbu.auto.schedule.wizard.line` | `crud` (Chỉ bản ghi do chính mình tạo) | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** | **Cấm (`0` quyền)** |

```csv
access_tbu_auto_schedule_wizard_academic_office,tbu.auto.schedule.wizard academic_office,tbu.auto.schedule.wizard,tbu_base.group_tbu_academic_office,crud,
access_tbu_auto_schedule_wizard_owner_restriction,tbu.auto.schedule.wizard owner only,tbu.auto.schedule.wizard,,crud,"[('create_uid', '=', user.id)]"
access_tbu_auto_schedule_wizard_line_academic_office,tbu.auto.schedule.wizard.line academic_office,tbu.auto.schedule.wizard.line,tbu_base.group_tbu_academic_office,crud,
access_tbu_auto_schedule_wizard_line_owner_restriction,tbu.auto.schedule.wizard.line owner only,tbu.auto.schedule.wizard.line,,crud,"[('create_uid', '=', user.id)]"
```

### A.5. Public API Lưới Thời khóa biểu (`tbu.class.schedule.get_timetable_grid_data`)

- **Chữ ký (`@api.model`):**
  ```python
  get_timetable_grid_data(
      self,
      semester_id=False,
      view_mode='week',
      room_id=False,
      lecturer_id=False,
      faculty_id=False,
      week_date=False,
  )
  ```
- **Nguyên tắc Bảo mật (0 `.sudo()`):**
  - Bắt buộc gọi `self.check_access('read')` ngay đầu hàm và chỉ cho phép 3 nhóm nội bộ học thuật (`group_tbu_academic_office`, `group_tbu_sys_admin`, `group_tbu_faculty_leader`).
  - Truy vấn lịch học hoàn toàn bằng `self.search(...)` dưới quyền người gọi để tôn trọng trọn vẹn `ir.access` theo vai trò:
    - `group_tbu_academic_office` & `group_tbu_sys_admin`: thấy toàn trường (kèm đầy đủ metadata `rooms`, `lecturers`, `faculties`, `slots` trong phạm vi quyền đọc).
    - `group_tbu_faculty_leader`: chỉ thấy các buổi lịch thuộc Khoa mình (`faculty_id in user.tbu_faculty_ids`) và học kỳ `open`/`closed`. Do không có quyền đọc trực tiếp `tbu.room`/`tbu.time.slot`/`tbu.lecturer` toàn trường (hoặc trường `Many2one` bị khóa `groups=OFFICE_ADMIN_GROUPS`), API **tự suy luận danh sách filter & nhãn trục** từ các **Safe Labels** (`room_code`, `room_name`, `lecturer_name`, `slot_label`, `start_minute`, `end_minute`, `course_code`, `course_name`, `semester_code`) trên tập bản ghi `tbu.class.schedule` đã đọc được mà không ném `AccessError`.
    - `group_tbu_accountant`, `base.group_user` thuần, `base.group_portal` thuần và các tài khoản Portal (`group_tbu_student`, `group_tbu_lecturer`): bị từ chối với `AccessError`.
- **Cấu trúc dictionary trả về (14 khóa bắt buộc):**
  - `semesters`: danh sách học kỳ khả dụng cho dropdown chọn học kỳ.
  - `selected_semester_id`: `int | False` — học kỳ đang chọn.
  - `selected_semester`: `dict | False` — thông tin tóm tắt học kỳ (`id`, `code`, `name`, `start_date`, `end_date`, `state`).
  - `rooms`: danh sách phòng học phục vụ bộ lọc / trục nhóm `view_mode='room'`.
  - `lecturers`: danh sách giảng viên phục vụ bộ lọc / trục nhóm `view_mode='lecturer'`.
  - `faculties`: danh sách khoa phục vụ bộ lọc.
  - `slots`: danh sách khung tiết học (sắp theo `period_number` / `start_minute`).
  - `weekdays`: danh sách thứ trong tuần (`'1'`..`'7'` kèm nhãn hiển thị).
  - `view_mode`: `'week' | 'room' | 'lecturer'`.
  - `week_start`: ngày Thứ 2 của tuần đang xem (`YYYY-MM-DD`).
  - `week_end`: ngày Chủ nhật của tuần đang xem (`YYYY-MM-DD`).
  - `can_auto_schedule`: `bool` (`self.env.user.has_group('tbu_base.group_tbu_academic_office')`).
  - `entries`: danh sách các buổi học phẳng đã lọc theo `semester_id`, tuần `[week_start, week_end]`, `room_id`, `lecturer_id`, `faculty_id` (đủ thông tin mở form `tbu.class.schedule`).
  - `groups`: danh sách nhóm hàng/cột đã gom sẵn theo `view_mode` (`room` hoặc `lecturer`; rỗng hoặc gom theo cấu trúc chuẩn khi `view_mode='week'`).

### A.6. OWL 3 Client Action & Menus (Dự kiến cho A3)

1. **Client Action (`tbu_scheduling.timetable_grid`):**
   - Thư mục nguồn: `custom_addons/tbu_scheduling/static/src/timetable/`
     - `timetable_grid.js` (OWL 3 component đăng ký qua `registry.category("actions").add("tbu_scheduling.timetable_grid", ...)`)
     - `timetable_grid.xml` (template OWL 3)
     - `timetable_grid.scss` (bố cục lưới TKB responsive)
   - Tính năng giao diện:
     - Chuyển đổi 3 chế độ hiển thị: **Theo tuần** (`week`), **Theo phòng học** (`room`), **Theo giảng viên** (`lecturer`).
     - Điều hướng tuần trước / tuần sau / về tuần hiện tại (hoặc tuần bắt đầu học kỳ).
     - Bộ lọc theo Học kỳ, Khoa, Phòng học, Giảng viên.
     - Click trực tiếp vào ô lịch học để mở form `tbu.class.schedule`.
     - Hiển thị nút mở Wizard **Xếp TKB tự động** (`tbu.auto.schedule.wizard`) chỉ khi `can_auto_schedule === true`.
2. **Menu mới trong `views/tbu_scheduling_menus.xml` (dưới `menu_tbu_scheduling_root`):**
   - `menu_tbu_timetable_grid`: `name="Lưới thời khóa biểu"`, `parent="menu_tbu_scheduling_root"`, `action="action_tbu_timetable_grid"`, `sequence="25"`.
   - `menu_tbu_auto_schedule_wizard`: `name="Xếp TKB tự động"`, `parent="menu_tbu_scheduling_root"`, `action="action_tbu_auto_schedule_wizard"`, `sequence="30"`, `groups="tbu_base.group_tbu_academic_office"`.

### A.7. Tiêu chí Kiểm thử Bổ sung (`TC-SCH-11` & `TC-SCH-12`)

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-SCH-11` | Wizard Xếp TKB Tự động (`Preview -> Apply`) | (a) Kiểm chứng ràng buộc `sessions_per_week` & `slots_per_session` trong `1..6`, ghép đúng các `tbu.time.slot` cùng `session` và `period_number` liên tiếp; (b) Kiểm chứng thứ tự Most-Constrained-First và chọn phòng **Best-Fit** (`capacity` nhỏ nhất >= `max_capacity`, rồi `id asc`), tôn trọng tham số `tbu.scheduling.enforce_room_capacity`; (c) Kiểm chứng phân bổ cân bằng ngày trong tuần, không trùng phòng/giảng viên/cùng lớp giao giờ, và sinh dòng `unscheduled` kèm `reason` khi không còn khe hợp lệ; (d) Kiểm chứng `replace_draft_schedules=True` chỉ xóa lịch lớp `'draft'` và cấm xóa lịch lớp `'open'`/`'locked'`/`'closed'`/`'cancelled'`; (e) Kiểm chứng `action_apply()` tạo bản ghi `tbu.class.schedule` qua ORM chuẩn (không `.sudo()`), chặn vai trò không phải `group_tbu_academic_office`, và cách ly bản ghi wizard theo `create_uid` (owner-only restriction). |
| `TC-SCH-12` | API Lưới TKB `get_timetable_grid_data` (3 chế độ & 8 profile) | (a) Kiểm chứng đủ 14 khóa trả về cho cả 3 chế độ `view_mode` (`'week'`, `'room'`, `'lecturer'`), lọc đúng theo `semester_id`, `week_date`, `room_id`, `lecturer_id`, `faculty_id`; (b) Kiểm chứng `can_auto_schedule` chỉ `True` với `group_tbu_academic_office`; (c) Kiểm chứng phân quyền đầy đủ **8 profile**: `academic_office` & `sys_admin` thấy toàn trường; `faculty_leader` chỉ thấy Khoa mình & tự suy filter từ Safe Labels mà không lỗi `AccessError` dù không có quyền đọc `tbu.room`/`tbu.time.slot`; `accountant`, `base.group_user` thuần, `base.group_portal` thuần và Portal (`lecturer`, `student`) bị `AccessError`. |
