# Đặc tả Kỹ thuật Module `tbu_records` (P05 — Sổ Kết quả Học tập Chính thức / Source of Truth TBU-UIS)

- **Mã hạng mục:** `P05` (`Release 1`)
- **Tên kỹ thuật module:** `tbu_records`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_records\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P03 (tbu_curriculum)` & `P04 (tbu_people)` — cả hai đã xác nhận `DONE` trong `docs/TASKS.md`
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/sql_db.py` (`Cursor.savepoint()`, `_FlushingSavepoint`, `rollback()`)
  - `server/odoo/orm/fields.py` (`compute_sudo`, `related_sudo`) & `server/odoo/orm/fields_relational.py` (`Many2one.convert_to_read`)
  - `server/odoo/orm/domains.py` (`check_field_access`)
  - `server/odoo/addons/base/models/ir_access.py` & `server/odoo/addons/base/security/ir.access.csv` (chuẩn 6 cột `id,name,model_id,group_id/id,operation,domain`)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Source of Truth phá vòng phụ thuộc — ADR-002)

```mermaid
flowchart LR
  TB["tbu_base (P01 - DONE)"] --> TC["tbu_catalog (P02 - DONE)"]
  TC --> TK["tbu_curriculum (P03 - DONE)"]
  TC --> TP["tbu_people (P04 - DONE)"]
  TK --> TR["tbu_records (P05 - Source of Truth)"]
  TP --> TR
  TR --> TE["tbu_enrollment (P07b - R1)"]
  TR --> TG["tbu_grading (P08 - R2)"]
  TE --> TG
```

- **`depends` trong `__manifest__.py`:** `['tbu_curriculum', 'tbu_people']`
  - `tbu_curriculum` cung cấp `tbu.course`, `tbu.course.prerequisite`, `tbu.course.equivalence`, và các Public API đọc điều kiện/môn tương đương (`get_course_conditions()`, `get_equivalent_courses()`, `get_prerequisite_closure()`).
  - `tbu_people` cung cấp `tbu.student` (với `faculty_id` đồng bộ từ `major_id.faculty_id` và `user_id` Portal), đồng thời cả hai nhánh đều kéo theo `tbu_catalog` (`tbu.faculty`, `tbu.semester`, `res.users.tbu_faculty_ids`) và `tbu_base` (6 nhóm quyền chuẩn & `menu_tbu_root`).
  - **Tuyệt đối KHÔNG** phụ thuộc `tbu_scheduling`, `tbu_portal`, `tbu_enrollment`, `tbu_grading`, `tbu_finance`, hay bất kỳ module Enterprise nào.
- **Vai trò Source of Truth (ADR-002):**
  - `tbu_records` là nguồn sự thật duy nhất lưu kết quả học tập chính thức đã công nhận (kể cả dữ liệu lịch sử import từ hệ thống cũ, điểm chuyển đổi/miễn môn, và kết quả công bố từ `P08`).
  - Nhờ tách `tbu_records` ở Release 1, `P07b (tbu_enrollment)` chỉ phụ thuộc xuôi vào `tbu_records` để kiểm tra điều kiện tiên quyết/học trước/song hành ngay từ R1 mà **không phụ thuộc ngược vào `P08 (tbu_grading)`**.
  - Khi triển khai `P08 (tbu_grading)` ở Release 2, `tbu_grading` tính điểm theo quy chế rồi gọi API `publish_official_record(vals)` để ghi bản ghi chính thức có quản lý `revision` và `superseded` vào `tbu_records`.
- **`application` trong `__manifest__.py`:** `False`
- **Menu nhánh chính:** `menu_tbu_records_root` (`name="Kết quả Học tập"`, `parent="tbu_base.menu_tbu_root"`, `sequence="50"` — không xung đột với `tbu_catalog` `20`, `tbu_curriculum` `30`, `tbu_people` `40`, `tbu_base.menu_tbu_config` `90`).

### 1.2. Phạm vi Chức năng của `tbu_records`

1. **Sổ kết quả học tập chính thức (`tbu.academic.record`):**
   - Lưu trữ bất biến các kết quả học tập đã công bố (`state = 'official'`), hỗ trợ nhiều lần học (`attempt_number >= 1`) và nhiều phiên bản công bố/hiệu chỉnh (`revision >= 1`), truy vết chuỗi thay thế (`supersedes_id` / `superseded_by_id`) và dấu vết audit đầy đủ.
   - Bảo toàn số tín chỉ tại thời điểm ghi nhận (`credits_snapshot`).
   - Cung cấp các trường nhãn hiển thị an toàn cho Portal (`student_code`, `student_name`, `course_code`, `course_name`, `semester_code`, `semester_name`, `faculty_name` dùng `compute_sudo=True`, `store=True`) để `group_tbu_student` đọc được kết quả của chính mình mà **không cần** cấp `ir.access` lên `tbu_catalog`/`tbu_curriculum` (bảo toàn `TC-CAT-09` & `TC-CUR-09`).
2. **Wizard Import CSV Kết quả học tập (`tbu.record.import.wizard` & `tbu.record.import.line`):**
   - Hỗ trợ chế độ `dry_run` dùng `self.env.cr.savepoint()` để đối soát mã sinh viên (`student_code`), mã học phần (`course_code`), mã học kỳ (`semester_code`), kiểm tra định dạng/biên giá trị và chống trùng lặp trước khi ghi.
   - Hỗ trợ chế độ ghi **nguyên tử (atomic)**: lỗi 1 dòng -> rollback toàn batch, xuất báo cáo đối soát chi tiết theo từng dòng.
3. **Public Read/Write APIs:**
   - `check_student_prerequisites(student, course, target_semester=None)`
   - `get_student_passed_course_ids(student, include_equivalents=False, target_date=None)`
   - `publish_official_record(vals)` (contract cho `P08 tbu_grading` & điều chỉnh điểm).

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`) & Quy tắc Không Hard-code (ADR-004)

- **KHÔNG** hard-code quy chế đào tạo: không đặt công thức tính điểm thành phần, không tự quy đổi `score_10` -> `letter_grade` -> `score_4`, không gán cứng ngưỡng đạt (`>= 4.0` hay `>= 5.0`), không tự tính GPA/CPA hoặc xét cảnh báo học vụ/tốt nghiệp (thuộc `P08 tbu_grading`). `tbu_records` chỉ kiểm tra tính hợp lệ miền giá trị cơ học (`score_10` trong `[0, 10]`, `score_4` trong `[0, 4]`, `credits_snapshot > 0`) và lưu nguyên giá trị đã được nguồn công nhận truyền vào.
- **KHÔNG** chứa phiếu điểm nháp theo lớp học phần, bảng điểm thành phần, hay đăng ký tín chỉ (`P07b`, `P08`).
- **KHÔNG** cấp `ir.access` trên `tbu.course`, `tbu.course.prerequisite`, `tbu.course.equivalence`, `tbu.semester`, `tbu.faculty` cho `group_tbu_student` hay `group_tbu_lecturer`.

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    tbu_student ||--o{ tbu_academic_record : "student_id (restrict)"
    tbu_course ||--o{ tbu_academic_record : "course_id (restrict)"
    tbu_semester ||--o{ tbu_academic_record : "semester_id (restrict)"
    tbu_faculty ||--o{ tbu_academic_record : "faculty_id (stored from student)"
    tbu_academic_record |o--o| tbu_academic_record : "supersedes_id / superseded_by_id (restrict)"
    res_users |o--o{ tbu_academic_record : "published_by_id / cancelled_by_id (restrict)"

    tbu_record_import_wizard ||--o{ tbu_record_import_line : "wizard_id (cascade)"

    tbu_academic_record {
        int id PK
        int student_id FK "NOT NULL, restrict"
        int course_id FK "NOT NULL, restrict"
        int semester_id FK "NOT NULL, restrict"
        int faculty_id FK "stored from student_id.faculty_id"
        int attempt_number "NOT NULL, >= 1"
        int revision "NOT NULL, >= 1"
        varchar source_type "NOT NULL"
        varchar state "NOT NULL"
        float credits_snapshot "NOT NULL, > 0"
        float score_10 "NULL or [0, 10]"
        varchar letter_grade
        float score_4 "NULL or [0, 4]"
        boolean is_passed "NOT NULL"
        varchar external_ref "UNIQUE WHERE NON-EMPTY"
        text note
        int supersedes_id FK "restrict"
        int superseded_by_id FK "restrict"
        int published_by_id FK "restrict"
        timestamp published_at
        int cancelled_by_id FK "restrict"
        timestamp cancelled_at
        varchar cancel_reason
        varchar student_code "stored compute_sudo"
        varchar student_name "stored compute_sudo"
        varchar course_code "stored compute_sudo"
        varchar course_name "stored compute_sudo"
        varchar semester_code "stored compute_sudo"
        varchar semester_name "stored compute_sudo"
        varchar faculty_name "stored compute_sudo"
    }

    tbu_record_import_wizard {
        int id PK
        binary csv_file "NOT NULL"
        varchar filename
        varchar delimiter "NOT NULL"
        boolean dry_run
        boolean publish_immediately
        varchar default_source_type "NOT NULL"
        varchar state "NOT NULL"
        int total_rows
        int valid_rows
        int created_count
        int error_count
        text summary_message
    }

    tbu_record_import_line {
        int id PK
        int wizard_id FK "NOT NULL, cascade"
        int row_number "NOT NULL"
        varchar student_code
        varchar course_code
        varchar semester_code
        int attempt_number
        int revision
        varchar status "NOT NULL"
        varchar action_taken
        text message
        text raw_payload
    }
```

---

## 3. Data Dictionary

### 3.1. Model `tbu.academic.record` (Kết quả học tập chính thức)

- **Tên model:** `tbu.academic.record`
- **Bảng PostgreSQL:** `tbu_academic_record`
- **Mô tả (`_description`):** `Kết quả học tập chính thức`
- **`_rec_name`:** `'display_name'`
- **`_rec_names_search`:** `['student_code', 'student_name', 'course_code', 'course_name', 'semester_code', 'external_ref']`
- **`_order`:** `'student_id asc, semester_id desc, course_id asc, attempt_number desc, revision desc, id desc'`
- **`_log_access`:** `True` (lưu `create_uid`, `create_date`, `write_uid`, `write_date`)

> **Quy ước `faculty_id` (lọc Khoa cho `group_tbu_faculty_leader`):**
> `faculty_id` được lấy theo `related='student_id.faculty_id'` (`store=True`, `readonly=True`, `index=True`, `ondelete='restrict'`, tức Khoa quản lý Ngành của sinh viên). Lý do: sinh viên của một Khoa thường học cả các học phần đại cương/dùng chung do Khoa khác phụ trách (`is_shared=True`); Lãnh đạo Khoa cần xem toàn bộ kết quả học tập chính thức của sinh viên thuộc Khoa mình, đồng thời bị cô lập hoàn toàn khỏi sinh viên của Khoa khác.

> **Quy ước Safe Portal Labels & Field ACL (`groups`):**
> - Theo `TC-CAT-09` & `TC-CUR-09`, `group_tbu_student` không có `ir.access` trên `tbu.faculty`, `tbu.course`, `tbu.semester`.
> - Vì vậy, các trường nhãn hiển thị (`student_code`, `student_name`, `course_code`, `course_name`, `semester_code`, `semester_name`, `faculty_name`) sử dụng `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True`. Portal `group_tbu_student` đọc và tìm kiếm trực tiếp trên các trường này mà không cần truy vấn sang `tbu.course`/`tbu.semester`/`tbu.faculty`.
> - Trường `faculty_id` (M2O) và các trường audit nội bộ (`published_by_id`, `cancelled_by_id`, `cancelled_at`, `cancel_reason`, `supersedes_id`, `superseded_by_id`, `external_ref`) giới hạn `groups` chỉ cho các nhóm Internal có quyền (`sys_admin`, `academic_office`, `faculty_leader`).

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` / Thuộc tính / Compute | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `student_id` | `fields.Many2one('tbu.student')` | `True` | `True` | `'restrict'` | — | *(Mọi nhóm có quyền đọc model)* | Sinh viên |
| `course_id` | `fields.Many2one('tbu.course')` | `True` | `True` | `'restrict'` | — | *(Mọi nhóm có quyền đọc model)* | Học phần |
| `semester_id` | `fields.Many2one('tbu.semester')` | `True` | `True` | `'restrict'` | — | *(Mọi nhóm có quyền đọc model)* | Học kỳ ghi nhận kết quả |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `related='student_id.faculty_id'`, `store=True`, `readonly=True`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Khoa quản lý sinh viên (phục vụ domain `ir.access` của Lãnh đạo Khoa) |
| `attempt_number` | `fields.Integer` | `True` | `True` | — | `1` | — | Lần học (`>= 1`; lần đầu `= 1`, học lại/cải thiện tăng dần) |
| `revision` | `fields.Integer` | `True` | `False` | — | `1` | `copy=False` | Phiên bản kết quả của cùng một lần học (`>= 1`) |
| `source_type` | `fields.Selection` | `True` | `True` | — | `'historical_import'` | `[('historical_import','Import dữ liệu lịch sử'), ('recognized_transfer','Công nhận / Chuyển đổi điểm'), ('grading_publish','Công bố từ Khảo thí'), ('adjustment','Điều chỉnh / Phúc khảo')]` | Nguồn phát sinh kết quả |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('official','Chính thức'), ('superseded','Đã thay thế'), ('cancelled','Đã hủy')]`, `readonly=True`, `copy=False` | Trạng thái vòng đời bản ghi |
| `credits_snapshot` | `fields.Float` | `True` | `False` | — | `0.0` | `digits=(5, 2)` | Số tín chỉ cố định tại thời điểm ghi nhận (`> 0`; mặc định lấy `course_id.credits` khi tạo nếu không truyền rõ) |
| `score_10` | `fields.Float` | `False` | `False` | — | `False` | `digits=(4, 2)` | Điểm hệ 10 nhận từ nguồn công nhận (`[0.0, 10.0]`, có thể trống với môn miễn/chuyển đổi chỉ ghi Đạt) |
| `letter_grade` | `fields.Char` | `False` | `False` | — | `False` | `trim=True` | Điểm chữ nhận từ nguồn công nhận (vd `A`, `B+`, `F`, `P`, `M` — không hard-code) |
| `score_4` | `fields.Float` | `False` | `False` | — | `False` | `digits=(4, 2)` | Điểm hệ 4 nhận từ nguồn công nhận (`[0.0, 4.0]`, có thể trống) |
| `is_passed` | `fields.Boolean` | `True` | `True` | — | `False` | — | Cờ Đạt / Không đạt nhận từ nguồn công nhận (không tự suy diễn từ ngưỡng cứng) |
| `external_ref` | `fields.Char` | `False` | `True` | — | `False` | `trim=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Mã tham chiếu ngoài / khóa chống công bố trùng (`idempotency_key` từ P08 hoặc số QĐ) |
| `note` | `fields.Text` | `False` | `False` | — | `False` | — | Ghi chú / Số quyết định công nhận / Lý do điều chỉnh |
| `supersedes_id` | `fields.Many2one('tbu.academic.record')` | `False` | `True` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Bản ghi `official` cũ mà bản ghi này thay thế |
| `superseded_by_id` | `fields.Many2one('tbu.academic.record')` | `False` | `True` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Bản ghi mới hơn đã thay thế bản ghi này |
| `published_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Người công bố chính thức |
| `published_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Thời điểm công bố chính thức |
| `cancelled_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Người hủy bản ghi |
| `cancelled_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Thời điểm hủy bản ghi |
| `cancel_reason` | `fields.Char` | `False` | `False` | — | `False` | `readonly=True`, `copy=False`, `groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'` | Lý do hủy bản ghi |
| `student_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn mã sinh viên an toàn cho Portal |
| `student_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn tên sinh viên an toàn cho Portal |
| `course_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn mã học phần an toàn cho Portal |
| `course_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn tên học phần an toàn cho Portal |
| `semester_code` | `fields.Char` | `False` | `True` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn mã học kỳ an toàn cho Portal |
| `semester_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn tên học kỳ an toàn cho Portal |
| `faculty_name` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn tên Khoa an toàn cho Portal |
| `display_name` | `fields.Char` *(BaseModel)* | `False` | `False` | — | — | `compute='_compute_display_name'`, `compute_sudo=True` | Dạng `[student_code] course_code (semester_code #attempt/rev)` — dùng `safe labels` để Portal đọc không lỗi |

> **Lưu ý `_has_field_access`:** Chặn ghi trực tiếp (`operation == 'write'`) từ RPC/ORM thông thường lên các trường tính toán/audit (`faculty_id`, `student_code`, `student_name`, `course_code`, `course_name`, `semester_code`, `semester_name`, `faculty_name`, `supersedes_id`, `superseded_by_id`, `published_by_id`, `published_at`, `cancelled_by_id`, `cancelled_at`, `cancel_reason`).

### 3.2. Model `tbu.record.import.wizard` (`TransientModel`)

- **Tên model:** `tbu.record.import.wizard`
- **Bảng PostgreSQL:** `tbu_record_import_wizard`
- **Mô tả (`_description`):** `Wizard Import Kết quả học tập từ CSV`

| Field | Kiểu Odoo | `required` | `default` | Thuộc tính | Mô tả |
|---|---|---|---|---|---|
| `csv_file` | `fields.Binary` | `True` | — | `attachment=False` | Tệp CSV kết quả học tập UTF-8 |
| `filename` | `fields.Char` | `False` | `False` | — | Tên tệp upload |
| `delimiter` | `fields.Selection` | `True` | `','` | `[(',', 'Dấu phẩy (,)'), (';', 'Dấu chấm phẩy (;)')]` | Ký tự phân cách cột CSV |
| `dry_run` | `fields.Boolean` | `False` | `True` | — | Mặc định `True`: chạy thử bằng `savepoint()`, không ghi dữ liệu thật |
| `publish_immediately` | `fields.Boolean` | `False` | `True` | — | Nếu `True`: công bố ngay sang `official`; nếu `False`: nhập ở trạng thái `draft` |
| `default_source_type` | `fields.Selection` | `True` | `'historical_import'` | `[('historical_import','Import dữ liệu lịch sử'), ('recognized_transfer','Công nhận / Chuyển đổi điểm')]` | Nguồn mặc định khi cột `source_type` trong CSV để trống |
| `state` | `fields.Selection` | `True` | `'draft'` | `[('draft','Sẵn sàng'), ('done','Đã kiểm tra / Import')]`, `readonly=True` | Trạng thái phiên wizard |
| `total_rows` | `fields.Integer` | `False` | `0` | `readonly=True` | Tổng số dòng dữ liệu đọc được |
| `valid_rows` | `fields.Integer` | `False` | `0` | `readonly=True` | Số dòng hợp lệ |
| `created_count` | `fields.Integer` | `False` | `0` | `readonly=True` | Số bản ghi thực sự tạo vào DB (`0` nếu `dry_run` hoặc rollback do có lỗi) |
| `error_count` | `fields.Integer` | `False` | `0` | `readonly=True` | Số dòng lỗi |
| `summary_message` | `fields.Text` | `False` | `False` | `readonly=True` | Thông báo tổng kết batch |
| `line_ids` | `fields.One2many('tbu.record.import.line', 'wizard_id')` | `False` | — | `readonly=True` | Danh sách kết quả đối soát từng dòng |

- **Quy chuẩn định dạng CSV (`_read_csv`):**
  - Cột bắt buộc (`required`): `student_code`, `course_code`, `semester_code`, `is_passed`.
  - Cột tùy chọn (`optional`): `attempt_number`, `revision`, `source_type`, `score_10`, `letter_grade`, `score_4`, `credits_snapshot`, `external_ref`, `note`.
  - Khớp mã bằng tìm kiếm không phân biệt hoa/thường và escape ký tự `_` (`code.replace('_', r'\_')`, tham chiếu mẫu `tbu_catalog_import_wizard.py`), truy vấn trên `with_context(active_test=False)` để hỗ trợ import lịch sử cho học kỳ đã đóng (`closed`) hoặc sinh viên đã tốt nghiệp/lưu trữ.

### 3.3. Model `tbu.record.import.line` (`TransientModel`)

- **Tên model:** `tbu.record.import.line`
- **Bảng PostgreSQL:** `tbu_record_import_line`
- **Mô tả (`_description`):** `Dòng đối soát Import Kết quả học tập`
- **`_order`:** `'row_number asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Mô tả |
|---|---|---|---|---|---|---|
| `wizard_id` | `fields.Many2one('tbu.record.import.wizard')` | `True` | `True` | `'cascade'` | — | Phiên import |
| `row_number` | `fields.Integer` | `True` | `False` | — | — | Số thứ tự dòng trong tệp CSV (tính cả header = dòng 1) |
| `student_code` | `fields.Char` | `False` | `False` | — | — | Mã sinh viên trên dòng CSV |
| `course_code` | `fields.Char` | `False` | `False` | — | — | Mã học phần trên dòng CSV |
| `semester_code` | `fields.Char` | `False` | `False` | — | — | Mã học kỳ trên dòng CSV |
| `attempt_number` | `fields.Integer` | `False` | `False` | — | `False` | Lần học phân tích được |
| `revision` | `fields.Integer` | `False` | `False` | — | `False` | Phiên bản phân tích được |
| `status` | `fields.Selection` | `True` | `False` | — | — | `[('ok','Hợp lệ / Thành công'), ('error','Lỗi')]` |
| `action_taken` | `fields.Selection` | `False` | `False` | — | `'none'` | `[('create','Tạo Nháp'), ('publish','Tạo & Công bố'), ('none','Bỏ qua / Lỗi')]` |
| `message` | `fields.Text` | `False` | `False` | — | — | Chi tiết thông báo hợp lệ hoặc nguyên nhân lỗi |
| `raw_payload` | `fields.Text` | `False` | `False` | — | — | JSON dữ liệu gốc của dòng (cắt tối đa 500 ký tự) |

### 3.4. Public APIs trên `tbu.academic.record` (Kiểm soát Quyền & Không `.sudo()` né quyền)

#### API 1: `check_student_prerequisites(self, student, course, target_semester=None)` (`@api.model`)
- **Mục đích:** Kiểm tra toàn bộ điều kiện `prerequisite` (Tiên quyết), `previous` (Học trước), và `corequisite` (Song hành) của `course` đối với `student` (tùy chọn tại học kỳ đăng ký `target_semester`), dựa trên sổ `tbu.academic.record` và các học phần tương đương hiệu lực.
- **Tham số:**
  - `student`: bản ghi `tbu.student` (đơn lẻ `ensure_one()`) hoặc `int` ID.
  - `course`: bản ghi `tbu.course` (đơn lẻ `ensure_one()`) hoặc `int` ID.
  - `target_semester`: tùy chọn `tbu.semester` (hoặc `int` ID hoặc `None`).
- **Quy tắc bảo mật & chống `.sudo()` né quyền:**
  1. **Kiểm tra quyền đọc trên `tbu.academic.record` và `tbu.student` hoàn toàn bằng `self.env` (TUYỆT ĐỐI KHÔNG `.sudo()`):**
     - `self.check_access('read')` -> chặn tức thì `lecturer`, `accountant`, `base.group_user` thuần, `base.group_portal` thuần (`AccessError`).
     - `student = self.env['tbu.student'].browse(student.id if isinstance(student, models.BaseModel) else student)` -> `student.ensure_one()`, `student.check_access('read')`. Nếu SV A gọi cho SV B hoặc Lãnh đạo Khoa gọi cho SV Khoa khác -> **`AccessError`**.
     - Nếu người gọi là Portal (`self.env.user.has_group('tbu_base.group_tbu_student')` và `not self.env.su`), kiểm tra bổ sung `student.user_id == self.env.user`; nếu sai -> **`AccessError`**.
  2. **Truy vấn `tbu.academic.record` bằng `self.env` (KHÔNG `.sudo()`):**
     - Thực hiện `self.search([('student_id', '=', student.id), ('state', '=', 'official')])` với đúng ngữ cảnh người gọi để đảm bảo domain `ir.access` trên `tbu.academic.record` luôn được PostgreSQL thực thi.
  3. **Đọc quy tắc điều kiện & tương đương của `course` (`tbu_curriculum`):**
     - Với người dùng **Internal** (`academic_office`, `sys_admin`, `faculty_leader`): gọi trực tiếp `course.get_course_conditions()` và `req_course.get_equivalent_courses(check_date)` **KHÔNG `.sudo()`** (giữ nguyên cô lập theo Khoa `TC-CUR-08`).
     - Với người dùng **Portal Sinh viên** (`group_tbu_student` đã vượt qua bước 1 — tức chính chủ `student.user_id == self.env.user`):
       - *Lý do kỹ thuật được duyệt cho `.sudo()` có phạm vi hẹp:* Theo `TC-CAT-09` & `TC-CUR-09`, `group_tbu_student` bị cấm `ir.access` trên `tbu.course`, `tbu.course.prerequisite`, `tbu.course.equivalence`, và `tbu.semester`. Tuy nhiên, Portal / `P07b (tbu_enrollment)` cần cho phép sinh viên tự kiểm tra điều kiện tiên quyết của môn học trước khi đăng ký.
       - Vì vậy, **chỉ sau khi** đã xác thực `self.check_access('read')`, `student.check_access('read')`, `student.user_id == self.env.user`, và xác nhận `course.sudo().exists()` + `course.sudo().active` (và `target_semester.sudo().exists()` nếu có), hàm mới gọi `course.sudo().get_course_conditions()` và `req_course.sudo().get_equivalent_courses(check_date)` để lấy danh mục điều kiện tĩnh của môn học, tuyệt đối không dùng `.sudo()` để đọc bất kỳ bản ghi `tbu.student` hay `tbu.academic.record` nào.
- **Logic đối chiếu điều kiện:**
  - Ngày hiệu lực kiểm tra tương đương: `check_date = target_semester_start_date` (nếu có `target_semester`) hoặc `fields.Date.context_today(self)`.
  - Nếu có `target_semester`:
    - Tập bản ghi có hiệu lực *trước* học kỳ mục tiêu (`prior_records`): các bản ghi `official` có `semester_id != target_semester.id` và `semester_start_date < target_semester_start_date` (đọc ngày `semester_id.start_date` qua cache nội bộ hoặc `compute_sudo` nếu Portal).
    - Tập bản ghi *tính đến* học kỳ mục tiêu (`up_to_records`): `prior_records` cộng thêm các bản ghi `official` trong chính `target_semester` (nếu đã có kết quả công bố).
    - Nếu `target_semester is None`: `prior_records = up_to_records = toàn bộ bản ghi official của student`.
  - Đối chiếu từng nhóm điều kiện từ `get_course_conditions()`:
    - Cho mỗi rule `req_course_id`, tập học phần được chấp nhận là `{req_course_id} | set(req_course.get_equivalent_courses(check_date).ids)` (chú ý chiều thay thế: `get_equivalent_courses()` trả về tất cả học phần có thể thay thế cho `req_course`, bao gồm cả quy tắc `bidirectional=True` và một chiều `equivalent_course_id -> course_id`).
    - **`prerequisite` (Tiên quyết):** Đạt nếu trong `prior_records` tồn tại ít nhất 1 bản ghi có `course_id` nằm trong tập chấp nhận VÀ `is_passed == True`.
    - **`previous` (Học trước):** Đạt nếu trong `prior_records` tồn tại ít nhất 1 bản ghi `official` có `course_id` nằm trong tập chấp nhận (mặc định chỉ cần đã học qua dù `is_passed` là `True` hoặc `False`; nếu `rule_param_code` được khai báo và trỏ tới một `tbu.system.parameter` hợp lệ có cấu hình yêu cầu đạt như `'require_passed': true`, thì đọc tham số đó từ `tbu.system.parameter.get_param_value()` thay vì hard-code).
    - **`corequisite` (Song hành):** Đạt ở mức `tbu_records` nếu trong `up_to_records` tồn tại bản ghi `official` (`is_passed=True` hoặc đã học ở học kỳ trước/hiện tại) có `course_id` nằm trong tập chấp nhận. Nếu chưa có trong `tbu_records`, ghi vào `missing_corequisites` để `P07b (tbu_enrollment)` kiểm tra tiếp xem sinh viên có đang đăng ký song hành môn đó trong cùng `target_semester` hay không.
- **Giá trị trả về (`dict`):**
  ```python
  {
      'eligible': bool,  # True nếu mọi prerequisite, previous, corequisite đều thỏa từ sổ kết quả
      'is_eligible_without_corequisite': bool,  # True nếu mọi prerequisite & previous đều thỏa
      'student_id': int,
      'course_id': int,
      'target_semester_id': int | False,
      'details': {
          'prerequisite': [
              {
                  'rule_id': int,
                  'required_course_id': int,
                  'required_course_code': str,
                  'required_course_name': str,
                  'equivalent_course_ids': list[int],
                  'satisfied': bool,
                  'matched_record_id': int | False,
                  'matched_course_id': int | False,
                  'is_equivalence': bool,
              },
              ...
          ],
          'previous': [...],
          'corequisite': [...],
      },
      'missing_prerequisites': list[dict],
      'missing_previous': list[dict],
      'missing_corequisites': list[dict],
  }
  ```

#### API 2: `get_student_passed_course_ids(self, student, include_equivalents=False, target_date=None)` (`@api.model`)
- **Mục đích:** Trả về recordset `tbu.course` các học phần sinh viên đã đạt (`state='official'` và `is_passed=True`).
- **Quy tắc bảo mật:**
  - `self.check_access('read')`, `student.ensure_one()`, `student.check_access('read')` (và kiểm tra `student.user_id == self.env.user` nếu là `group_tbu_student`).
  - Truy vấn `self.search([('student_id', '=', student.id), ('state', '=', 'official'), ('is_passed', '=', True)])` hoàn toàn **không `.sudo()`**.
- **Xử lý tương đương (`include_equivalents=True`):**
  - Khi `include_equivalents=False`: trả về `records.mapped('course_id')`.
  - Khi `include_equivalents=True`: từ tập `passed = records.mapped('course_id')`, mở rộng thêm các học phần mục tiêu `Y` mà một học phần đã đạt `X` trong `passed` có thể thay thế tại `target_date` (dựa trên `tbu.course.equivalence` đang `active=True` và trong khoảng `[effective_from, effective_to]`: chiều thuận `equivalent_course_id in passed.ids` -> lấy `course_id`; chiều nghịch `course_id in passed.ids` & `bidirectional=True` -> lấy `equivalent_course_id`). Trả về `(passed | substituted_courses)` (chỉ các học phần `active=True`).
  - Áp dụng cùng quy tắc kiểm soát `.sudo()` hẹp cho `group_tbu_student` chính chủ khi `include_equivalents=True` để không vi phạm `TC-CUR-09`; với Internal users chạy trực tiếp không `.sudo()`.

#### API 3: `publish_official_record(self, vals)` (`@api.model`) — Contract cho `P08 (tbu_grading)`
- **Mục đích:** Công bố một kết quả học tập chính thức vào sổ `tbu.academic.record`, tự động quản lý `attempt_number`, `revision`, chuyển `superseded` cho bản ghi cũ cùng lần học nếu hiệu chỉnh/công bố lại, chụp `credits_snapshot`, ghi audit và log.
- **Kiểm tra quyền:**
  - `self.check_access('create')` & `self.check_access('write')`.
  - `if not self.env.su and not self.env.user.has_group('tbu_base.group_tbu_academic_office'): raise AccessError(...)`.
- **Tham số `vals` (`dict`):**
  - Bắt buộc: `student_id`, `course_id`, `semester_id`, `is_passed` (bool).
  - Tùy chọn: `attempt_number` (int `>= 1`), `source_type` (mặc định `'grading_publish'`), `credits_snapshot` (mặc định `course.credits`), `score_10`, `letter_grade`, `score_4`, `external_ref`, `note`.
- **Quy trình thực thi nguyên tử (`with self.env.cr.savepoint():`):**
  1. Khóa bản ghi `student.lock_for_update(allow_referencing=True)` để tuần tự hóa các giao dịch công bố/hiệu chỉnh đồng thời cho cùng sinh viên.
  2. Nếu `external_ref` được truyền và không rỗng: kiểm tra không trùng với bản ghi hiện hữu (vi phạm -> `ValidationError`).
  3. Xác định `attempt_number`:
     - Nếu caller truyền `attempt_number`: dùng giá trị đó (kiểm tra `>= 1`).
     - Nếu caller không truyền `attempt_number`:
       - Tìm các bản ghi `official` / `superseded` của `(student_id, course_id)` (`active_test=False`).
       - Nếu đã có bản `official` trong **cùng** `semester_id` -> lấy `attempt_number` cao nhất trong `semester_id` đó (kịch bản hiệu chỉnh / phúc khảo cùng học kỳ).
       - Nếu chưa có trong `semester_id` đó -> lấy `max(attempt_number của student + course) + 1` (hoặc `1` nếu chưa học bao giờ — kịch bản học lại / cải thiện ở học kỳ mới).
  4. Tìm tất cả bản ghi cùng khóa `(student_id, course_id, semester_id, attempt_number)` (`active_test=False`):
     - `revision = max(existing.mapped('revision'), default=0) + 1`.
     - `old_official = existing.filtered(lambda r: r.state == 'official')`.
  5. Nếu có `old_official`:
     - Chuyển `old_official` sang `state = 'superseded'` qua `super(TbuAcademicRecord, old_official).write({'state': 'superseded'})` và gọi `old_official.flush_recordset(['state'])` để giải phóng ràng buộc partial unique index `_single_official_per_attempt_uniq`.
  6. Tạo bản ghi mới với `state='official'`, `revision=revision`, `supersedes_id=old_official.id or False`, `published_by_id=self.env.uid`, `published_at=fields.Datetime.now()` qua `super(TbuAcademicRecord, self).create(...)`.
  7. Nếu có `old_official`: cập nhật ngược `super(TbuAcademicRecord, old_official).write({'superseded_by_id': new_rec.id})`.
  8. Ghi `_logger.info` đầy đủ thông tin audit (không ghi PII nhạy cảm ngoài `student_id`/`student_code`) và trả về `new_rec`.

---

## 4. Ràng buộc Dữ liệu & Logic Kiểm tra

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)

Tuân thủ Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` — tên bắt đầu bằng `_` và **không** kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Loại (`table_objects.py`) | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|---|
| `tbu.academic.record` | `_record_revision_uniq` | `models.Constraint` | `'UNIQUE (student_id, course_id, semester_id, attempt_number, revision)'` | `'Bản ghi kết quả học tập cho sinh viên, học phần, học kỳ, lần học và phiên bản này đã tồn tại.'` |
| `tbu.academic.record` | `_single_official_per_attempt_uniq` | `models.UniqueIndex` | `"(student_id, course_id, semester_id, attempt_number) WHERE state = 'official'"` | `'Mỗi lần học của sinh viên trong một học kỳ chỉ được có tối đa một bản ghi Chính thức.'` |
| `tbu.academic.record` | `_external_ref_uniq` | `models.UniqueIndex` | `"(external_ref) WHERE external_ref IS NOT NULL AND TRIM(external_ref) <> ''"` | `'Mã tham chiếu công bố kết quả (external_ref) đã tồn tại.'` |
| `tbu.academic.record` | `_attempt_positive_check` | `models.Constraint` | `'CHECK (attempt_number >= 1)'` | `'Lần học phải lớn hơn hoặc bằng 1.'` |
| `tbu.academic.record` | `_revision_positive_check` | `models.Constraint` | `'CHECK (revision >= 1)'` | `'Phiên bản kết quả phải lớn hơn hoặc bằng 1.'` |
| `tbu.academic.record` | `_credits_snapshot_positive_check` | `models.Constraint` | `'CHECK (credits_snapshot > 0)'` | `'Số tín chỉ ghi nhận phải lớn hơn 0.'` |
| `tbu.academic.record` | `_score_10_range_check` | `models.Constraint` | `'CHECK (score_10 IS NULL OR (score_10 >= 0 AND score_10 <= 10))'` | `'Điểm hệ 10 phải nằm trong khoảng từ 0 đến 10.'` |
| `tbu.academic.record` | `_score_4_range_check` | `models.Constraint` | `'CHECK (score_4 IS NULL OR (score_4 >= 0 AND score_4 <= 4))'` | `'Điểm hệ 4 phải nằm trong khoảng từ 0 đến 4.'` |
| `tbu.academic.record` | `_official_passed_lookup_idx` | `models.Index` | `'(student_id, state, is_passed, course_id)'` | *(Index tối ưu tra cứu tiên quyết & môn đã đạt)* |
| `tbu.academic.record` | `_faculty_state_lookup_idx` | `models.Index` | `'(faculty_id, state, semester_id)'` | *(Index tối ưu lọc kết quả theo Khoa & trạng thái)* |

### 4.2. Ràng buộc mức ORM (`@api.constrains`)

1. **`_check_numeric_bounds` (`@api.constrains('attempt_number', 'revision', 'credits_snapshot', 'score_10', 'score_4')`):**
   - `attempt_number >= 1`, `revision >= 1`.
   - `credits_snapshot`: `math.isfinite(credits_snapshot)` và `float_compare(credits_snapshot, 0.0, precision_digits=2) > 0`.
   - `score_10` (nếu không phải `False`/`None`): `math.isfinite(score_10)` và `0.0 <= score_10 <= 10.0` (so sánh `float_compare(..., precision_digits=2)`).
   - `score_4` (nếu không phải `False`/`None`): `math.isfinite(score_4)` và `0.0 <= score_4 <= 4.0`.
   - Lưu ý quan trọng trong Python/Odoo ORM: phân biệt `score_10 is False` (hoặc `None` -> bỏ qua, `NULL` trong DB) với `score_10 == 0.0` (điểm `0` hợp lệ!).
2. **`_check_letter_grade` (`@api.constrains('letter_grade')`):**
   - Nếu có `letter_grade`: không vượt quá 10 ký tự và không chứa ký tự điều khiển; **không** kiểm tra danh sách chữ cứng.
3. **`_check_supersede_consistency` (`@api.constrains('supersedes_id', 'superseded_by_id', 'state')`):**
   - Nếu có `supersedes_id`: phải cùng `(student_id, course_id, semester_id, attempt_number)` và `supersedes_id.id != id`.
4. **Tự động điền `credits_snapshot` khi tạo/sửa `draft`:**
   - Trong `create(vals_list)`: nếu `credits_snapshot` không được truyền (hoặc `<= 0`) và có `course_id`, tự động lấy `course.credits` gán vào `credits_snapshot`.
   - Trong `@api.onchange('course_id')`: cập nhật gợi ý `credits_snapshot = course_id.credits` khi `state == 'draft'`.

### 4.3. Quy tắc Bất biến (`official` / `superseded` / `cancelled`) & Bảo vệ `unlink` (`@api.ondelete`)

1. **Chặn khởi tạo sai trạng thái qua `create()`:**
   - Gọi `create()` trực tiếp (từ UI / RPC / API thông thường) luôn kiểm tra `self.check_access('create')`, ép `state = 'draft'`, và xóa sạch các trường audit (`published_by_id`, `published_at`, `cancelled_by_id`, `cancelled_at`, `cancel_reason`, `supersedes_id`, `superseded_by_id`). Nếu caller cố truyền `state != 'draft'` vào `create()` -> `UserError`.
   - Chỉ `publish_official_record()` hoặc `tbu.record.import.wizard` (sau khi kiểm quyền `group_tbu_academic_office`) mới được gọi `super(TbuAcademicRecord, self).create(...)` để sinh thẳng bản ghi `official`.
2. **Bảo vệ bất biến trong `write(vals)`:**
   - **KHÔNG** dùng context flag dễ bị giả mạo; chỉ các phương thức chuyển trạng thái được ủy quyền mới gọi `super(TbuAcademicRecord, ...).write(...)`.
   - Khi `rec.state == 'official'`: cấm **mọi** thao tác `write(vals)` (`raise UserError("Kết quả học tập đã công bố chính thức là bất biến, không thể chỉnh sửa. Hãy dùng chức năng Công bố phiên bản mới / Điều chỉnh hoặc Hủy.")`).
   - Khi `rec.state in ('superseded', 'cancelled')`: cấm **mọi** thao tác `write(vals)` (`raise UserError("Bản ghi kết quả học tập đã bị thay thế hoặc đã hủy là bất biến.")`).
   - Khi `rec.state == 'draft'`: chặn gán trực tiếp `state` hoặc các trường audit (`published_by_id`, `published_at`, `cancelled_by_id`, `cancelled_at`, `cancel_reason`, `supersedes_id`, `superseded_by_id`) qua `write(vals)` (`raise UserError`).
3. **Bảo vệ xóa (`@api.ondelete(at_uninstall=False)`):**
   - Cấm `unlink()` nếu `rec.state != 'draft'` (`raise UserError("Chỉ có thể xóa bản ghi kết quả học tập ở trạng thái Nháp. Bản ghi Chính thức phải được giữ nguyên để đối chiếu lịch sử hoặc chuyển sang Đã hủy / Đã thay thế.")`).
   - Chặn xóa nếu bản ghi đã bị tham chiếu bởi `superseded_by_id` hoặc `supersedes_id`.

---

## 5. State Machine / Vòng đời `tbu.academic.record`

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo mới / Import Nháp
    [*] --> official : publish_official_record()\n[Phòng Đào tạo / P08]
    draft --> official : action_publish()\n[Phòng Đào tạo]
    draft --> cancelled : action_cancel(reason)\n[Phòng Đào tạo]
    official --> superseded : publish_official_record() / action_publish()\ncủa revision mới [Phòng Đào tạo]
    official --> cancelled : action_cancel(reason)\n[Phòng Đào tạo]
    superseded --> [*] : Bất biến vĩnh viễn
    cancelled --> [*] : Bất biến vĩnh viễn
```

| Chuyển trạng thái | Phương thức | Điều kiện tiên quyết | Tác vụ phụ & Audit | Nhóm quyền được phép |
|---|---|---|---|---|
| `[*] -> draft` | `create()` | Hợp lệ `student_id`, `course_id`, `semester_id`, `credits_snapshot > 0`, điểm trong biên | Ghi `create_uid`, `create_date` | `tbu_base.group_tbu_academic_office` |
| `draft -> official` | `action_publish()` | `state == 'draft'`; khóa `student_id.lock_for_update()`; nếu chưa có bản `official` khác cùng `(student, course, semester, attempt)` thì công bố; nếu đang có bản `official` cũ và `supersedes_id` khớp hoặc là `source_type == 'adjustment'` thì chuyển bản cũ sang `superseded` | Đặt `state = 'official'`, ghi `published_by_id = env.uid`, `published_at = now()`; ghi `_logger.info` | `tbu_base.group_tbu_academic_office` |
| `[*] -> official` (hoặc tạo `revision + 1` & `official -> superseded`) | `publish_official_record(vals)` | Caller thuộc `group_tbu_academic_office`; dữ liệu hợp lệ | Nếu có `official` cũ cùng `(student, course, semester, attempt)`: chuyển cũ sang `superseded`, gán `supersedes_id`/`superseded_by_id`, tăng `revision + 1`, ghi `published_by_id`, `published_at`, `_logger.info` | `tbu_base.group_tbu_academic_office` |
| `draft / official -> cancelled` | `action_cancel(reason='')` | `state in ('draft', 'official')`; nếu `state == 'official'` **bắt buộc** `reason` không rỗng (`ValidationError` nếu thiếu lý do); riêng nút form trên `draft` có thể gọi `action_cancel_draft()` | Đặt `state = 'cancelled'`, ghi `cancelled_by_id = env.uid`, `cancelled_at = now()`, `cancel_reason = reason`; ghi `_logger.info` | `tbu_base.group_tbu_academic_office` |
| `official -> bản adjustment draft mới` | `action_create_adjustment()` | `state == 'official'` | Sinh bản `draft` mới với cùng `(student, course, semester, attempt)`, `revision = max_rev + 1`, `source_type = 'adjustment'`, `supersedes_id = self.id` để chỉnh điểm trước khi `action_publish()` | `tbu_base.group_tbu_academic_office` |

> **Chặn chuyển ngược:** Không có bất kỳ đường chuyển nào từ `official -> draft`, `superseded -> *`, hoặc `cancelled -> *`.

---

## 6. Ma trận Phân quyền 6 Vai trò & `security/ir.access.csv` (Odoo 20.0, ADR-006)

### 6.1. Bảng Ma trận Quyền (Model × 6 Vai trò + Default-Deny)

| Model | `Phòng Đào tạo` (`group_tbu_academic_office`) | `Admin kỹ thuật` (`group_tbu_sys_admin`) | `Lãnh đạo Khoa` (`group_tbu_faculty_leader`) | `Sinh viên` (`group_tbu_student` — Portal) | `Giảng viên` (`group_tbu_lecturer` — Portal) | `Kế toán` (`group_tbu_accountant`) | `base.group_user` / `base.group_portal` thuần |
|---|---|---|---|---|---|---|---|
| `tbu.academic.record` | `crud` (Toàn trường; `u`/`d` trên `official`/`superseded`/`cancelled` bị chặn bởi logic bất biến ORM) | `r` (Toàn trường, read-only audit; cấm `c/u/d`) | `r` (`[('state', '=', 'official'), ('faculty_id', 'in', user.tbu_faculty_ids.ids)]`) | `r` (`[('state', '=', 'official'), ('student_id.user_id', '=', user.id)]`) | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** |
| `tbu.record.import.wizard` | `crud` (`[('create_uid', '=', user.id)]` + Restriction) | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** |
| `tbu.record.import.line` | `crud` (`[('wizard_id.create_uid', '=', user.id)]` + Restriction) | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** | **Cấm (0 quyền)** |

### 6.2. Nội dung `security/ir.access.csv` (Chuẩn 6 cột Odoo 20.0)

Header bắt buộc: `id,name,model_id,group_id/id,operation,domain` (cột `model_id` dùng tên kỹ thuật model, không có tiền tố `model_`).

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_academic_record_academic_office,tbu.academic.record academic_office,tbu.academic.record,tbu_base.group_tbu_academic_office,crud,
access_tbu_academic_record_sys_admin,tbu.academic.record sys_admin read,tbu.academic.record,tbu_base.group_tbu_sys_admin,r,
access_tbu_academic_record_faculty_leader,tbu.academic.record faculty_leader read official own,tbu.academic.record,tbu_base.group_tbu_faculty_leader,r,"[('state', '=', 'official'), ('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_academic_record_student,tbu.academic.record student read official self,tbu.academic.record,tbu_base.group_tbu_student,r,"[('state', '=', 'official'), ('student_id.user_id', '=', user.id)]"
access_tbu_record_import_wizard_academic_office,tbu.record.import.wizard academic_office,tbu.record.import.wizard,tbu_base.group_tbu_academic_office,crud,"[('create_uid', '=', user.id)]"
access_tbu_record_import_wizard_owner_restriction,tbu.record.import.wizard owner restriction,tbu.record.import.wizard,,crud,"[('create_uid', '=', user.id)]"
access_tbu_record_import_line_academic_office,tbu.record.import.line academic_office,tbu.record.import.line,tbu_base.group_tbu_academic_office,crud,"[('wizard_id.create_uid', '=', user.id)]"
access_tbu_record_import_line_owner_restriction,tbu.record.import.line owner restriction,tbu.record.import.line,,crud,"[('wizard_id.create_uid', '=', user.id)]"
```

---

## 7. Danh sách View/Menu Dự kiến (A3) & Kịch bản Kiểm thử Bắt buộc (A4)

### 7.1. Danh sách View & Menu Dự kiến cho A3

Mọi XML view tuân thủ nghiêm ngặt chuẩn Odoo 20.0 (`<list>` thay `<tree>`, tuyệt đối **không** dùng `attrs` hay `states`, dùng biểu thức Python trực tiếp cho `invisible`, `readonly`, `required`):

1. **Cây Menu (`views/tbu_records_menus.xml`)** gắn dưới `tbu_base.menu_tbu_root` (ẩn với `group_tbu_accountant` và các nhóm Portal):
   - `menu_tbu_records_root` (`name="Kết quả Học tập"`, `parent="tbu_base.menu_tbu_root"`, `sequence="50"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"`):
     - `menu_tbu_academic_record` (`name="Sổ kết quả học tập"`, `action="action_tbu_academic_record"`, `sequence="10"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"`)
     - `menu_tbu_record_import_wizard` (`name="Import Kết quả học tập (CSV)"`, `action="action_tbu_record_import_wizard"`, `sequence="20"`, `groups="tbu_base.group_tbu_academic_office"`)

2. **Views cho `tbu.academic.record` (`views/tbu_academic_record_views.xml`):**
   - `view_tbu_academic_record_list` (`<list>`):
     - Các cột: `student_code`, `student_name`, `course_code`, `course_name`, `semester_code`, `attempt_number`, `revision`, `credits_snapshot`, `score_10`, `letter_grade`, `score_4`, `is_passed` (`widget="boolean"`), `source_type`, `state` (`widget="badge"`, trang trí màu theo trạng thái).
   - `view_tbu_academic_record_form` (`<form>`):
     - `<header>`:
       - Nút `Công bố chính thức` (`name="action_publish"`, `type="object"`, `class="btn-primary"`, `invisible="state != 'draft'"`, `groups="tbu_base.group_tbu_academic_office"`)
       - Nút `Tạo bản điều chỉnh` (`name="action_create_adjustment"`, `type="object"`, `invisible="state != 'official'"`, `groups="tbu_base.group_tbu_academic_office"`)
       - Nút `Hủy bản nháp` (`name="action_cancel_draft"`, `type="object"`, `invisible="state != 'draft'"`, `groups="tbu_base.group_tbu_academic_office"`)
       - `<field name="state" widget="statusbar" statusbar_visible="draft,official,superseded,cancelled"/>`
     - `<sheet>`:
       - `<widget name="web_ribbon" title="Chính thức" bg_color="text-bg-success" invisible="state != 'official'"/>`
       - `<widget name="web_ribbon" title="Đã thay thế" bg_color="text-bg-warning" invisible="state != 'superseded'"/>`
       - `<widget name="web_ribbon" title="Đã hủy" bg_color="text-bg-danger" invisible="state != 'cancelled'"/>`
       - Nhóm trái/phải thông tin định danh & điểm (`student_id`, `course_id`, `semester_id`, `faculty_id`, `attempt_number`, `revision`, `source_type`, `credits_snapshot`, `score_10`, `letter_grade`, `score_4`, `is_passed`), tất cả đặt `readonly="state != 'draft'"`.
       - `<notebook>`:
         - Tab `Ghi chú & Tham chiếu`: `note` (`readonly="state != 'draft'"`), `external_ref` (`readonly="state != 'draft'"`), `supersedes_id`, `superseded_by_id`.
         - Tab `Nhật ký Audit`: `create_uid`, `create_date`, `published_by_id`, `published_at`, `cancelled_by_id`, `cancelled_at`, `cancel_reason`.
   - `view_tbu_academic_record_search` (`<search>`):
     - Tìm theo `student_code`, `student_name`, `course_code`, `course_name`, `semester_code`, `external_ref`.
     - Bộ lọc: `Chính thức` (`state='official'`), `Đạt` (`is_passed=True`), `Không đạt` (`is_passed=False`), `Nháp` (`state='draft'`), `Đã thay thế` (`state='superseded'`), `Đã hủy` (`state='cancelled'`).
     - Nhóm theo (`Group By`): `Học kỳ` (`semester_id`), `Học phần` (`course_id`), `Khoa` (`faculty_id`), `Trạng thái` (`state`), `Nguồn` (`source_type`).
   - `action_tbu_academic_record` (`ir.actions.act_window`): `res_model="tbu.academic.record"`, `view_mode="list,form"`.

3. **Views cho Wizard Import (`views/tbu_record_import_wizard_views.xml`):**
   - `view_tbu_record_import_wizard_form` (`<form>`):
     - Nhóm cấu hình: `csv_file` (`filename="filename"`, `readonly="state == 'done'"`), `filename` (`invisible="1"`), `delimiter`, `dry_run`, `publish_immediately`, `default_source_type`.
     - Phần kết quả (`invisible="state == 'draft'"`): `total_rows`, `valid_rows`, `created_count`, `error_count`, `summary_message`, và `line_ids` dạng inline `<list>` (`row_number`, `student_code`, `course_code`, `semester_code`, `attempt_number`, `revision`, `status` (`widget="badge"`), `action_taken`, `message`).
     - `<footer>`:
       - Nút `Chạy đối soát / Import` (`name="action_run_import"`, `type="object"`, `class="btn-primary"`, `invisible="state == 'done'"`)
       - Nút `Đóng` (`special="cancel"`)
   - `action_tbu_record_import_wizard` (`ir.actions.act_window`): `res_model="tbu.record.import.wizard"`, `view_mode="form"`, `target="new"`.

### 7.2. Kịch bản Kiểm thử Bắt buộc cho A4 (`tests/`)

Chạy độc lập qua `scripts/run_test.ps1 -Module tbu_records` ở cả hai chế độ `-Mode install` và `-Mode upgrade` trên DB tiền tố `tbu_test_*` (bắt buộc `test count > 0` và `0 failed, 0 error(s)`):

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-REC-01` | CRUD, DB Constraints & Không hard-code quy chế | Tạo `tbu.academic.record` hợp lệ (kể cả `score_10 = 0.0`, `score_10 = False` cho môn miễn); kiểm chứng `attempt_number < 1`, `revision < 1`, `credits_snapshot <= 0`, `score_10 < 0` hoặc `> 10`, `score_4 < 0` hoặc `> 4` bị chặn; trùng `(student_id, course_id, semester_id, attempt_number, revision)` bị chặn; 2 bản `official` cùng `(student_id, course_id, semester_id, attempt_number)` bị chặn bởi `_single_official_per_attempt_uniq`; trùng `external_ref` khác rỗng bị chặn; xác nhận hệ thống không tự ghi đè `letter_grade`/`score_4`/`is_passed`. |
| `TC-REC-02` | State Machine & Bất biến bản ghi `official` / `superseded` / `cancelled` | Kiểm chứng `create()` trực tiếp luôn khởi tạo `draft`; `draft -> official` điền `published_by_id`/`published_at`; khi đã `official`, mọi `write()` trực tiếp sửa điểm/môn/tín chỉ/trạng thái và mọi `unlink()` đều raise `UserError`; `official -> cancelled` bắt buộc `cancel_reason` và ghi `cancelled_by_id`/`cancelled_at`; sau `superseded` hoặc `cancelled` cấm mọi `write`/`unlink`. |
| `TC-REC-03` | Bảo toàn `credits_snapshot` lịch sử | Tạo và công bố bản ghi cho học phần có `credits = 3.0` (`credits_snapshot = 3.0`). Sau khi sửa `tbu.course.credits = 4.0`, xác nhận `credits_snapshot` trên bản ghi `official` vẫn giữ nguyên `3.0`. |
| `TC-REC-04` | API `publish_official_record(vals)` & Chuỗi Revision / Học lại | Gọi `publish_official_record` lần 1 -> `attempt=1, revision=1, state='official'`. Gọi lại với cùng `(student, course, semester, attempt=1)` để điều chỉnh điểm -> bản mới `revision=2, state='official', supersedes_id=rec1`, bản cũ tự động chuyển `state='superseded', superseded_by_id=rec2`. Gọi cho học kỳ mới để học lại/cải thiện -> tạo `attempt=2, revision=1, state='official'` mà vẫn giữ nguyên `official` của lần 1. Kiểm chứng lỗi nếu caller không phải `academic_office`. |
| `TC-REC-05` | Wizard Import CSV `dry_run=True` (`savepoint` & Đối soát mã) | Import file CSV gồm mã sinh viên có dấu `_`, học kỳ lịch sử ở trạng thái `closed`, sinh viên đã tốt nghiệp (`graduated`). Kiểm chứng `dry_run=True` đối soát chính xác từng dòng vào `line_ids`, trả về `created_count = 0`, và hoàn tác hoàn toàn qua `savepoint()` (`0` bản ghi `tbu.academic.record` được tạo trong DB). |
| `TC-REC-06` | Wizard Import CSV `dry_run=False` & Rollback Nguyên tử (Atomic) | (a) File CSV có 2 dòng hợp lệ + 1 dòng lỗi (sai mã SV/HP/HK, hoặc điểm `> 10`, hoặc trùng khóa trong batch, hoặc đụng bản `official` đã có) -> **rollback toàn bộ batch** (`created_count = 0`, không dòng hợp lệ nào lọt vào DB) và xuất đủ thông báo lỗi từng dòng trên `line_ids`; (b) File CSV sạch hoàn toàn -> commit thành công toàn bộ batch. |
| `TC-REC-07` | API `check_student_prerequisites` & `get_student_passed_course_ids` | Kiểm chứng đủ 3 loại điều kiện: `prerequisite` (chỉ đạt khi `official` + `is_passed=True` ở học kỳ trước), `previous` (đạt khi có bản ghi `official` ở học kỳ trước dù `is_passed=False` khi không có rule riêng), `corequisite` (trả `missing_corequisites` nếu chưa có trong sổ); kiểm chứng lọc đúng theo `target_semester` (không tính kết quả học kỳ sau `target_semester`); kiểm chứng thỏa điều kiện qua **học phần tương đương** (1 chiều và 2 chiều, đúng ngày hiệu lực của `target_semester.start_date`). |
| `TC-REC-08` | An toàn Portal `group_tbu_student` trên API & Safe Labels | (a) Sinh viên A gọi `check_student_prerequisites(student_a, course)` và `get_student_passed_course_ids(student_a, include_equivalents=True)` thành công mà không cần cấp `ir.access` lên `tbu.course`/`tbu.semester`; (b) Sinh viên A gọi cho Sinh viên B -> `AccessError` (chống IDOR); (c) Sinh viên A đọc trực tiếp `student_code`, `student_name`, `course_code`, `course_name`, `semester_code`, `semester_name` trên bản ghi `official` của mình bình thường, nhưng đọc trực tiếp `tbu.course` / `tbu.semester` / `tbu.faculty` vẫn bị `AccessError` (bảo toàn `TC-CAT-09` & `TC-CUR-09`). |
| `TC-REC-09` | Ma trận Phân quyền 6 Vai trò `.with_user()` (8 Profile) | Kiểm tra đủ 8 user (`academic_office`, `sys_admin`, `faculty_leader`, `student`, `lecturer`, `accountant`, `base.group_user` thuần, `base.group_portal` thuần): (a) `academic_office` có `crud` + import wizard; (b) `sys_admin` chỉ `r` trên `tbu.academic.record`, `AccessError` khi `c/u/d` hoặc mở import wizard; (c) `faculty_leader` chỉ `r` bản ghi `official` thuộc `tbu_faculty_ids`, bị chặn/ẩn với bản `draft`/`superseded`/`cancelled` và Khoa khác, cấm `c/u/d`; (d) `student` chỉ `r` bản `official` của chính mình, bị chặn/ẩn với `draft` và SV khác; (e) `lecturer`, `accountant`, `base.group_user`, `base.group_portal` bị `AccessError` hoàn toàn (`0` quyền). |
| `TC-REC-10` | Tuân thủ View Odoo 20.0 & Upgrade Mode | Xác minh toàn bộ XML view không chứa `<tree>`, `attrs`, `states`; gọi `get_views` cho `tbu.academic.record` và `tbu.record.import.wizard` thành công; kiểm tra menu `menu_tbu_records_root` (`sequence="50"`) ẩn với `accountant`; toàn bộ suite chạy PASS ở cả `-Mode install` và `-Mode upgrade`. |
