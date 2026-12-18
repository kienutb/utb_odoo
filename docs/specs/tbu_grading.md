# Đặc tả Kỹ thuật Module `tbu_grading` (P08 — Quản lý Điểm, GPA/CPA, Cảnh báo Học vụ, Bảng điểm PDF/XLSX & Portal Điểm — Gate R2 TBU-UIS)

- **Mã hạng mục:** `P08` (**Chốt Gate Release 2 — Gate R2**)
- **Tên kỹ thuật module:** `tbu_grading`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_grading\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P05 (tbu_records)` & `P07b (tbu_enrollment)` (đều đã xác nhận `DONE` trong `docs/TASKS.md`)
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG / PHÒNG ĐÀO TẠO DUYỆT ORACLE & SPEC TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 & dự án (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/addons/base/models/ir_access.py` (chuẩn 6 cột `id,name,model_id,group_id/id,operation,domain`, gộp domain theo `IN_SELECTION`)
  - `server/odoo/addons/base/models/ir_actions_report.py` (đối chiếu quyết định dùng `reportlab` thay cho `wkhtmltopdf` PATH)
  - `custom_addons/tbu_records/models/tbu_academic_record.py` (`publish_official_record(vals)`, `OptionalScore`, Safe Labels, `attempt_number`/`revision`/`supersedes_id`/`external_ref`)
  - `custom_addons/tbu_enrollment/models/tbu_enrollment.py` (`_read_enrollment_keys`, `credits_snapshot`, `state='enrolled'`, Field ACL)
  - `custom_addons/tbu_portal/controllers/portal.py` & `views/tbu_portal_templates.xml` (`TbuPortalController`, hooks `#tbu_portal_student_sidebar_links`, `#tbu_portal_lecturer_sidebar_links`, `#tbu_portal_student_cards`, `#tbu_portal_lecturer_cards`)
  - `custom_addons/tbu_enrollment/controllers/portal.py` & `views/tbu_enrollment_portal_templates.xml` (mẫu controller & QWeb Portal đạt PASS)
  - `docs/DECISIONS.md` (ADR-001..007, Ma trận 6 nhóm quyền, Bảng 24 ca Test Oracle `ORACLE-01`..`ORACLE-24`)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Một chiều tuyệt đối — ADR-002)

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
  TR --> TE["tbu_enrollment (P07b - DONE / Gate R1)"]
  TS --> TE
  TO --> TE
  TR --> TG["tbu_grading (P08 - Gate R2)"]
  TE --> TG
  TE --> TF["tbu_finance (P09 - R3)"]
```

- **`depends` trong `__manifest__.py`:** `['tbu_records', 'tbu_enrollment']`
  - `tbu_records` cung cấp `tbu.academic.record` và contract `publish_official_record(vals)` (Source of Truth kết quả học tập chính thức), đồng thời kéo theo `tbu_curriculum`, `tbu_people`, `tbu_catalog`, `tbu_base`.
  - `tbu_enrollment` cung cấp `tbu.enrollment` (`state='enrolled'`, `credits_snapshot`, `_read_enrollment_keys()`), đồng thời kéo theo `tbu_scheduling` (`tbu.class.section`) và `tbu_portal` (`TbuPortalController` & các Portal hooks).
- **`external_dependencies` trong `__manifest__.py`:** `{'python': ['xlsxwriter', 'reportlab']}` *(cả hai thư viện cùng `openpyxl` cho kiểm thử đã được xác minh cài sẵn trong `D:\coding\Odoo_20\python\python.exe`)*.
- **Khẳng định DAG một chiều:** `tbu_grading` **tuyệt đối KHÔNG** phụ thuộc ngược vào `tbu_finance` (`P09`), **không** phụ thuộc `website`, và **không** sử dụng bất kỳ module Enterprise nào (ADR-005).
- **`application` trong `__manifest__.py`:** `False`.
- **Menu gốc của module:**
  - `menu_tbu_grading_root`: `name="Khảo thí & Điểm"`, `parent="tbu_base.menu_tbu_root"`, `sequence="80"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"` (không xung đột `tbu_catalog` `20`, `tbu_curriculum` `30`, `tbu_people` `40`, `tbu_records` `50`, `tbu_scheduling` `60`, `tbu_enrollment` `70`, `tbu_base.menu_tbu_config` `90`).

### 1.2. Phạm vi Chức năng của `tbu_grading`

1. **Bộ Quy chế Chấm điểm & Học vụ Phiên bản hóa (`tbu.grading.policy` & các bảng con):**
   - Lưu trữ phiên bản hóa theo Khóa tuyển sinh (`cohort_ids`) và ngày/học kỳ bắt đầu hiệu lực (`effective_from_date` / `effective_from_semester_id`).
   - Cấu hình động: thành phần điểm & trọng số (`tbu.grading.component`), thang quy đổi Hệ 10 → Điểm Chữ → Hệ 4 → Đạt (`tbu.grading.scale.line`), ngưỡng xếp loại học lực (`tbu.grading.classification.line`), quy tắc cảnh báo học vụ (`tbu.grading.warning.rule`), quy tắc làm tròn (`Decimal` + `ROUND_HALF_UP`/`ROUND_HALF_EVEN`), điểm liệt cuối kỳ (`min_final_score`), xử lý vắng thi/cấm thi/miễn môn, và quy tắc học lại/cải thiện (`highest` vs `latest`).
2. **Quản lý Phiếu điểm Lớp học phần & Tách quyền Nháp vs Công bố:**
   - `tbu.grade.sheet` (kèm `tbu.grade.sheet.component`), `tbu.grade.line`, `tbu.grade.component.score`.
   - Nạp tự động danh sách sinh viên đang `enrolled` từ `tbu.enrollment` của `section_id`, bảo toàn `credits_snapshot`.
   - Luồng tách quyền nghiêm ngặt: Giảng viên chỉ nhập/lưu/nộp điểm ở trạng thái `draft` cho lớp mình phụ trách; Phòng Đào tạo kiểm tra, duyệt (`approved`) hoặc trả về nháp (`action_return_to_draft(reason)`), và công bố chính thức (`published`) qua `tbu.academic.record.publish_official_record()`. Hỗ trợ tạo phiếu đính chính (`adjustment`, tăng `revision`) sau công bố.
3. **Tổng kết Học kỳ, Tính GPA/CPA, Xếp loại & Cảnh báo Học vụ (`tbu.student.term.summary`):**
   - Tính toán 100% từ nguồn chính thức `tbu.academic.record` (`state='official'`), hỗ trợ học lại/cải thiện (`highest` vs `latest`), môn miễn (`is_exempt`), môn không tính GPA như GDTC/GDQP (`exclude_from_gpa`), và cảnh báo học vụ liên tiếp.
4. **Xuất Bảng điểm PDF (`reportlab`) & XLSX (`xlsxwriter`):**
   - Chỉ đọc từ `tbu.academic.record` (`state='official'`) và `tbu.student.term.summary` (0 lộ điểm nháp).
   - Dùng `reportlab` tạo PDF chuẩn (`%PDF-`) độc lập hoàn toàn với `wkhtmltopdf` PATH trên Windows.
5. **Cổng Điểm Sinh viên & Giảng viên (`TbuGradingPortalController`):**
   - Sinh viên: xem bảng điểm chính thức & tổng kết học kỳ của chính mình; tải bảng điểm PDF/XLSX (chống IDOR, 0 đọc bảng điểm nháp).
   - Giảng viên: xem phiếu điểm các lớp mình phụ trách; nhập điểm thành phần/cờ vắng thi/cấm thi và nộp phiếu điểm khi `state='draft'` (CSRF + chống IDOR, 0 `.sudo()`).

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`) & Quy tắc Bảo vệ Module Đã `DONE`

- **KHÔNG** hard-code bất kỳ trọng số, thang điểm, ngưỡng đạt, ngưỡng xếp loại, hay ngưỡng cảnh báo nào trong Python (ADR-004).
- **KHÔNG** sửa file trong `tbu_base`, `tbu_catalog`, `tbu_curriculum`, `tbu_people`, `tbu_records`, `tbu_scheduling`, `tbu_portal`, `tbu_enrollment` — mọi mở rộng field lên `tbu.course` (`exclude_from_gpa`) và `tbu.academic.record` (`exclude_from_gpa`, `is_exempt`, `grade_line_id`) được khai báo bằng `_inherit` ngay bên trong `tbu_grading/models/` với `default=False` và giữ nguyên 100% `ir.access` của các module đầu nguồn.
- **KHÔNG** thu học phí hay sinh hóa đơn `account.move` (`P09 tbu_finance`).

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    tbu_grading_policy ||--o{ tbu_grading_component : "policy_id (cascade)"
    tbu_grading_policy ||--o{ tbu_grading_scale_line : "policy_id (cascade)"
    tbu_grading_policy ||--o{ tbu_grading_classification_line : "policy_id (cascade)"
    tbu_grading_policy ||--o{ tbu_grading_warning_rule : "policy_id (cascade)"
    tbu_grading_policy }o--o{ tbu_cohort : "cohort_ids (M2M)"
    tbu_grading_policy }o--o{ tbu_course : "excluded_course_ids (M2M)"
    tbu_semester |o--o{ tbu_grading_policy : "effective_from_semester_id (restrict)"

    tbu_class_section ||--o{ tbu_grade_sheet : "section_id (restrict)"
    tbu_grading_policy ||--o{ tbu_grade_sheet : "policy_id (restrict)"
    tbu_grade_sheet |o--o| tbu_grade_sheet : "supersedes_sheet_id (restrict)"
    tbu_grade_sheet ||--o{ tbu_grade_sheet_component : "sheet_id (cascade)"
    tbu_grade_sheet ||--o{ tbu_grade_line : "sheet_id (cascade)"

    tbu_grade_line ||--o{ tbu_grade_component_score : "grade_line_id (cascade)"
    tbu_grade_sheet_component ||--o{ tbu_grade_component_score : "sheet_component_id (cascade)"
    tbu_enrollment |o--o{ tbu_grade_line : "enrollment_id (restrict)"
    tbu_student ||--o{ tbu_grade_line : "student_id (restrict)"
    tbu_academic_record |o--o{ tbu_grade_line : "academic_record_id (restrict)"

    tbu_student ||--o{ tbu_student_term_summary : "student_id (restrict)"
    tbu_semester ||--o{ tbu_student_term_summary : "semester_id (restrict)"
    tbu_grading_policy ||--o{ tbu_student_term_summary : "policy_id (restrict)"

    tbu_grading_policy {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int effective_from_semester_id FK
        date effective_from_date "NOT NULL"
        date effective_to_date
        int score_rounding_decimals "NOT NULL, default 1"
        int gpa_rounding_decimals "NOT NULL, default 2"
        varchar rounding_mode "NOT NULL (half_up/half_even)"
        float min_final_score "NULLABLE"
        varchar final_fail_behavior "NOT NULL (keep_weighted/force_zero)"
        varchar absent_behavior "NOT NULL (zero_final/force_zero_total)"
        varchar banned_behavior "NOT NULL (force_zero_total/zero_final)"
        varchar retake_rule "NOT NULL (highest/latest)"
        varchar exempt_letter_grade "default M"
        boolean allow_section_component_override
        boolean count_excluded_in_earned_credits
        boolean apply_warning_on_non_regular_terms
        varchar state "NOT NULL (draft/active/archived)"
        boolean active
    }

    tbu_grading_component {
        int id PK
        int policy_id FK "NOT NULL, cascade"
        int sequence "NOT NULL"
        varchar code "NOT NULL, UNIQUE LOWER per policy"
        varchar name "NOT NULL"
        float weight "NOT NULL, (0, 100]"
        boolean is_final_exam
    }

    tbu_grading_scale_line {
        int id PK
        int policy_id FK "NOT NULL, cascade"
        int sequence "NOT NULL"
        float min_score_10 "NOT NULL"
        float max_score_10 "NOT NULL"
        varchar letter_grade "NOT NULL"
        float score_4 "NOT NULL"
        boolean is_passed "NOT NULL"
    }

    tbu_grading_classification_line {
        int id PK
        int policy_id FK "NOT NULL, cascade"
        int sequence "NOT NULL"
        varchar code "NOT NULL"
        varchar name "NOT NULL"
        float min_gpa "NOT NULL"
        float max_gpa "NOT NULL"
    }

    tbu_grading_warning_rule {
        int id PK
        int policy_id FK "NOT NULL, cascade"
        int sequence "NOT NULL"
        varchar name "NOT NULL"
        varchar rule_type "NOT NULL"
        int year_of_study "NOT NULL, >= 0"
        varchar operator "NOT NULL"
        float threshold_value "NOT NULL"
        varchar warning_level "NOT NULL"
        boolean active
    }

    tbu_grade_sheet {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        int section_id FK "NOT NULL, restrict"
        int policy_id FK "NOT NULL, restrict"
        int semester_id FK "stored from section"
        int course_id FK "stored from section"
        int faculty_id FK "stored from section"
        int lecturer_id FK "stored from section"
        varchar sheet_type "NOT NULL (regular/adjustment)"
        int revision "NOT NULL, >= 1"
        int supersedes_sheet_id FK
        varchar state "NOT NULL (draft/submitted/approved/published)"
        varchar return_reason
        varchar section_code "compute_sudo, store"
        varchar course_code "compute_sudo, store"
        varchar semester_code "compute_sudo, store"
        varchar faculty_name "compute_sudo, store"
        varchar lecturer_name "compute_sudo, store"
    }

    tbu_grade_sheet_component {
        int id PK
        int sheet_id FK "NOT NULL, cascade"
        int policy_component_id FK
        int sequence "NOT NULL"
        varchar code "NOT NULL, UNIQUE LOWER per sheet"
        varchar name "NOT NULL"
        float weight "NOT NULL"
        boolean is_final_exam
    }

    tbu_grade_line {
        int id PK
        int sheet_id FK "NOT NULL, cascade"
        varchar sheet_state "related stored"
        int enrollment_id FK "restrict"
        int student_id FK "NOT NULL, restrict"
        int faculty_id FK "related stored"
        int lecturer_id FK "related stored"
        float credits_snapshot "NOT NULL, > 0"
        boolean is_absent
        boolean is_banned
        boolean is_exempt
        boolean exclude_from_gpa
        float raw_score_10 "NULLABLE"
        float score_10 "NULLABLE"
        varchar letter_grade
        float score_4 "NULLABLE"
        boolean is_passed
        boolean is_failed_by_final
        int academic_record_id FK
        int publish_revision
        varchar student_code "compute_sudo, store"
        varchar student_name "compute_sudo, store"
    }

    tbu_grade_component_score {
        int id PK
        int grade_line_id FK "NOT NULL, cascade"
        int sheet_id FK "related stored"
        int sheet_component_id FK "NOT NULL, cascade"
        float score "NULLABLE, [0, 10]"
    }

    tbu_student_term_summary {
        int id PK
        int student_id FK "NOT NULL, restrict"
        int semester_id FK "NOT NULL, restrict"
        int faculty_id FK "related stored"
        int policy_id FK "NOT NULL, restrict"
        int year_of_study "NOT NULL"
        float attempted_credits
        float earned_credits
        float non_gpa_earned_credits
        float gpa_credits
        float failed_credits
        float semester_gpa
        varchar semester_rank
        float cumulative_earned_credits
        float cumulative_gpa_credits
        float cumulative_non_gpa_earned_credits
        float cpa
        varchar academic_rank
        varchar warning_level "NOT NULL"
        text warning_reasons
        int consecutive_warning_count "NOT NULL"
        varchar student_code "compute_sudo, store"
        varchar semester_code "compute_sudo, store"
    }
```

---

## 3. Data Dictionary, Quyết định Kỹ thuật & Public APIs

> **Quy ước hằng số nhóm quyền Field-Level ACL (`groups`) trong `tbu_grading`:**
> - `OFFICE = 'tbu_base.group_tbu_academic_office'`
> - `OFFICE_ADMIN = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office'`
> - `ACADEMIC_INTERNAL = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader'`
> - `LECTURER_AND_OFFICE = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_lecturer'`
> - `SECTION_ACCESS_GROUPS = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_lecturer'`
> - `STUDENT_READ_GROUPS = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_student'`
>
> **Lưu ý quan trọng chống rò rỉ/AccessError khi có môn dùng chung (`is_shared=True`):**
> - Trên `tbu.grade.sheet` và `tbu.grade.line`, `faculty_id` lấy theo `section_id.faculty_id` (Khoa phụ trách học phần/lớp học phần).
> - Khi một sinh viên Khoa B đăng ký học phần dùng chung của Khoa A: `faculty_leader` Khoa A đọc được phiếu điểm lớp đó của Khoa A, **nhưng không có `ir.access` đọc `tbu.student` hay `tbu.enrollment` của sinh viên Khoa B**, và `group_tbu_lecturer` **không có `ir.access` trên `tbu.student`, `tbu.course`, `tbu.semester`**.
> - Do đó, trên `tbu.grade.line`, các trường `student_id`, `enrollment_id`, `academic_record_id` bắt buộc gắn `groups=OFFICE_ADMIN`; `course_id`, `semester_id` gắn `groups=ACADEMIC_INTERNAL`; `lecturer_id` gắn `groups=LECTURER_AND_OFFICE`; còn toàn bộ dữ liệu hiển thị cho `faculty_leader` và `lecturer` đi qua **Safe Labels** (`compute_sudo=True, store=True, readonly=True`).
> - Tái sử dụng descriptor `OptionalScore` (tương tự `tbu_records/models/tbu_academic_record.py`) để phân biệt tuyệt đối `NULL`/`False` (chưa nhập điểm / không áp dụng) với `0.0` (điểm `0` hợp lệ!).

### 3.1. Mở rộng Model đầu nguồn (khai báo nội bộ trong `tbu_grading/models/`, không sửa module đầu nguồn)

1. **`tbu.course` (`_inherit = 'tbu.course'`):**
   - `exclude_from_gpa = fields.Boolean('Không tính vào GPA/CPA', default=False, index=True, help='Đánh dấu học phần điều kiện như GDTC, GDQP không tính vào mẫu số GPA/CPA.')`
   - Không sửa `tbu_curriculum/security/ir.access.csv`.
2. **`tbu.academic.record` (`_inherit = 'tbu.academic.record'`):**
   - `exclude_from_gpa = fields.Boolean('Không tính vào GPA/CPA', default=False, index=True)`
   - `is_exempt = fields.Boolean('Miễn / Chuyển đổi', default=False)`
   - `grade_line_id = fields.Many2one('tbu.grade.line', string='Dòng phiếu điểm nguồn', ondelete='set null', readonly=True, copy=False, groups=OFFICE_ADMIN)`
   - Không sửa `tbu_records/security/ir.access.csv`; `publish_official_record(vals)` của `tbu_records` truyền thẳng 3 field này vào `super().create(...)` khi `tbu_grading` công bố điểm.

### 3.2. Bộ Model Phiên bản hóa Quy chế (`tbu.grading.policy` & 4 bảng con)

#### 3.2.1. `tbu.grading.policy` (`Phiên bản Quy chế Chấm điểm`)
- **Bảng:** `tbu_grading_policy` | **`_rec_name`:** `'display_name'` (`f'[{code}] {name}'`) | **`_order`:** `'effective_from_date desc, id desc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` / Thuộc tính | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã quy chế (vd `QC-2021`), regex `^[A-Za-z0-9_.-]+$`, unique lower |
| `name` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Tên quy chế đào tạo |
| `cohort_ids` | `fields.Many2many('tbu.cohort')` | `False` | — | — | — | `relation='tbu_grading_policy_cohort_rel'`, `groups=ACADEMIC_INTERNAL` | Danh sách khóa áp dụng; rỗng = quy chế mặc định chung |
| `effective_from_semester_id` | `fields.Many2one('tbu.semester')` | `False` | `True` | `'restrict'` | `False` | `groups=ACADEMIC_INTERNAL` | Học kỳ bắt đầu hiệu lực (tùy chọn; tự đồng bộ ngày nếu chưa nhập `effective_from_date`) |
| `effective_from_date` | `fields.Date` | `True` | `True` | — | `fields.Date.context_today` | — | Ngày bắt đầu hiệu lực của phiên bản quy chế |
| `effective_to_date` | `fields.Date` | `False` | `True` | — | `False` | — | Ngày hết hiệu lực (để trống = còn hiệu lực vô thời hạn) |
| `score_rounding_decimals` | `fields.Integer` | `True` | — | — | `1` | — | Số chữ số thập phân khi làm tròn điểm học phần hệ 10 (`0..4`) |
| `gpa_rounding_decimals` | `fields.Integer` | `True` | — | — | `2` | — | Số chữ số thập phân khi làm tròn GPA/CPA (`0..4`) |
| `rounding_mode` | `fields.Selection` | `True` | — | — | `'half_up'` | `[('half_up','Làm tròn nửa lên (ROUND_HALF_UP)'), ('half_even','Làm tròn ngân hàng (ROUND_HALF_EVEN)')]` | Phương thức làm tròn chuẩn `decimal.Decimal` |
| `min_final_score` | `OptionalScore` | `False` | — | — | `False` | `digits=(4, 2)` | Ngưỡng điểm liệt thi cuối kỳ (rỗng = không áp dụng; vd `3.0`) |
| `final_fail_behavior` | `fields.Selection` | `True` | — | — | `'keep_weighted'` | `[('keep_weighted','Giữ điểm hệ 10, ép F/0.0/Không đạt'), ('force_zero','Ép điểm hệ 10 về 0.0')]` | Cách xử lý khi chạm `min_final_score` |
| `absent_behavior` | `fields.Selection` | `True` | — | — | `'zero_final'` | `[('zero_final','Tính điểm thi cuối kỳ = 0.0'), ('force_zero_total','Ép điểm tổng kết = 0.0')]` | Quy tắc xử lý vắng thi cuối kỳ (`is_absent=True`) |
| `banned_behavior` | `fields.Selection` | `True` | — | — | `'force_zero_total'` | `[('force_zero_total','Cưỡng bức điểm tổng kết = 0.0'), ('zero_final','Tính điểm thi cuối kỳ = 0.0')]` | Quy tắc xử lý cấm thi (`is_banned=True`) |
| `retake_rule` | `fields.Selection` | `True` | — | — | `'highest'` | `[('highest','Lấy điểm cao nhất'), ('latest','Lấy điểm lần học cuối cùng')]` | Quy tắc tổng hợp CPA khi học lại / học cải thiện |
| `exempt_letter_grade` | `fields.Char` | `False` | — | — | `'M'` | `trim=True` | Ký hiệu điểm chữ cho học phần miễn/chuyển đổi |
| `allow_section_component_override` | `fields.Boolean` | `True` | — | — | `True` | — | Cho phép Phòng Đào tạo điều chỉnh thành phần điểm riêng trên phiếu điểm lớp |
| `count_excluded_in_earned_credits` | `fields.Boolean` | `True` | — | — | `False` | — | Có cộng tín chỉ các môn `exclude_from_gpa=True` vào `earned_credits` hay tách riêng `non_gpa_earned_credits` |
| `apply_warning_on_non_regular_terms` | `fields.Boolean` | `True` | — | — | `False` | — | Có xét cảnh báo học vụ ở học kỳ hè/phụ hay chỉ học kỳ chính (`regular`) |
| `excluded_course_ids` | `fields.Many2many('tbu.course')` | `False` | — | — | — | `relation='tbu_grading_policy_excluded_course_rel'`, `groups=ACADEMIC_INTERNAL` | Danh sách học phần không tính vào GPA/CPA theo quy chế |
| `component_ids` | `fields.One2many('tbu.grading.component', 'policy_id')` | `False` | — | — | — | `copy=True` | Danh sách thành phần điểm mặc định |
| `scale_line_ids` | `fields.One2many('tbu.grading.scale.line', 'policy_id')` | `False` | — | — | — | `copy=True` | Bảng quy đổi Hệ 10 → Chữ → Hệ 4 |
| `classification_line_ids` | `fields.One2many('tbu.grading.classification.line', 'policy_id')` | `False` | — | — | — | `copy=True` | Bảng xếp loại học lực theo GPA/CPA |
| `warning_rule_ids` | `fields.One2many('tbu.grading.warning.rule', 'policy_id')` | `False` | — | — | — | `copy=True` | Quy tắc cảnh báo học vụ |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('active','Đang hiệu lực'), ('archived','Đã lưu trữ')]`, `readonly=True`, `copy=False` | Trạng thái phiên bản quy chế |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ hoạt động |
| `activated_by_id` / `activated_at` / `archived_by_id` / `archived_at` | `Many2one` / `Datetime` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups=ACADEMIC_INTERNAL` | Audit kích hoạt / lưu trữ |
| `note` | `fields.Text` | `False` | `False` | — | `False` | — | Ghi chú quy chế |

- **Public API `resolve_policy(self, student=None, semester=None, target_date=None)` (`@api.model`):**
  1. Xác định `check_date`: ưu tiên `target_date`, sau đó `semester.start_date` (đọc an toàn qua `semester.sudo().start_date` chỉ sau khi xác nhận `semester.sudo().exists()` nếu caller không phải Internal), cuối cùng `fields.Date.context_today(self)`.
  2. Tìm toàn bộ bản ghi `tbu.grading.policy` có `state = 'active'`, `active = True`, `effective_from_date <= check_date`, `(effective_to_date = False or effective_to_date >= check_date)` (và nếu có `effective_from_semester_id`, `effective_from_semester_id.start_date <= check_date`).
  3. Nếu `student` có `cohort_id`: ưu tiên tập policy mà `student.cohort_id in policy.cohort_ids`; nếu không có policy riêng cho khóa đó, fallback về tập policy mặc định có `not policy.cohort_ids`.
  4. Trả về bản ghi đầu tiên theo thứ tự `effective_from_date desc, id desc` (nếu không tìm thấy -> `ValidationError`).
  5. **Đảm bảo bất biến lịch sử (ADR-004):** Tạo policy mới cho khóa mới (`cohort_ids = [K2026]`) hoặc ngày hiệu lực mới không bao giờ thay đổi policy khớp cho khóa cũ (`K2021`) hoặc học kỳ cũ!

#### 3.2.2. `tbu.grading.component` (`Thành phần điểm mặc định`)
- **Bảng:** `tbu_grading_component` | **`_order`:** `'sequence asc, id asc'`
- Fields: `policy_id` (`Many2one`, `required=True`, `ondelete='cascade'`, `index=True`), `sequence` (`Integer`, `default=10`), `code` (`Char`, `required=True`, `trim=True`), `name` (`Char`, `required=True`, `trim=True`), `weight` (`Float(5, 2)`, `required=True`), `is_final_exam` (`Boolean`, `default=False`).

#### 3.2.3. `tbu.grading.scale.line` (`Thang quy đổi điểm`)
- **Bảng:** `tbu_grading_scale_line` | **`_order`:** `'min_score_10 desc, id asc'`
- Fields: `policy_id` (`Many2one`, `required=True`, `ondelete='cascade'`, `index=True`), `sequence` (`Integer`, `default=10`), `min_score_10` (`Float(4, 2)`, `required=True`), `max_score_10` (`Float(4, 2)`, `required=True`), `letter_grade` (`Char`, `required=True`, `trim=True`), `score_4` (`Float(4, 2)`, `required=True`), `is_passed` (`Boolean`, `required=True`, `default=True`).

#### 3.2.4. `tbu.grading.classification.line` (`Ngưỡng xếp loại học lực`)
- **Bảng:** `tbu_grading_classification_line` | **`_order`:** `'min_gpa desc, id asc'`
- Fields: `policy_id` (`Many2one`, `required=True`, `ondelete='cascade'`, `index=True`), `sequence` (`Integer`, `default=10`), `code` (`Char`, `required=True`, `trim=True`), `name` (`Char`, `required=True`, `trim=True`), `min_gpa` (`Float(4, 2)`, `required=True`), `max_gpa` (`Float(4, 2)`, `required=True`).

#### 3.2.5. `tbu.grading.warning.rule` (`Quy tắc cảnh báo học vụ`)
- **Bảng:** `tbu_grading_warning_rule` | **`_order`:** `'sequence asc, id asc'`
- Fields:
  - `policy_id` (`Many2one`, `required=True`, `ondelete='cascade'`, `index=True`), `sequence` (`Integer`, `default=10`), `name` (`Char`, `required=True`, `trim=True`)
  - `rule_type` (`Selection`: `failed_credits_term`, `semester_gpa_first_term`, `semester_gpa`, `cpa_year`, `consecutive_warnings`, `required=True`)
  - `year_of_study` (`Integer`, `required=True`, `default=0` — `0` = mọi năm, `1, 2, ...` = năm học thứ N)
  - `operator` (`Selection`: `lt`, `le`, `gt`, `ge`, `required=True`, `default='lt'`)
  - `threshold_value` (`Float(6, 2)`, `required=True`)
  - `warning_level` (`Selection`: `warning_1`, `warning_2`, `expulsion_review`, `required=True`, `default='warning_1'`)
  - `active` (`Boolean`, `default=True`)

#### 3.2.6. Dữ liệu mẫu chuẩn `QC-2021` (`data/tbu_grading_data.xml`, `noupdate="1"`)
- `policy_qc_2021`: `code='QC-2021'`, `name='Quy chế Đào tạo Tín chỉ 2021 (TT 08/2021)'`, `effective_from_date='2021-01-01'`, `score_rounding_decimals=1`, `gpa_rounding_decimals=2`, `rounding_mode='half_up'`, `min_final_score=False`, `absent_behavior='zero_final'`, `banned_behavior='force_zero_total'`, `retake_rule='highest'`, `exempt_letter_grade='M'`, `state='active'`, `cohort_ids=[]`.
- Thành phần: `CC` (`10%`), `GK` (`30%`), `CK` (`60%`, `is_final_exam=True`).
- Thang điểm: `[8.5, 10.0] → A (4.0, Đạt)`, `[8.0, 8.4] → B+ (3.5, Đạt)`, `[7.0, 7.9] → B (3.0, Đạt)`, `[6.5, 6.9] → C+ (2.5, Đạt)`, `[5.5, 6.4] → C (2.0, Đạt)`, `[5.0, 5.4] → D+ (1.5, Đạt)`, `[4.0, 4.9] → D (1.0, Đạt)`, `[0.0, 3.9] → F (0.0, Không đạt)`.
- Xếp loại: `[3.60, 4.00] → Xuất sắc`, `[3.20, 3.59] → Giỏi`, `[2.50, 3.19] → Khá`, `[2.00, 2.49] → Trung bình`, `[1.00, 1.99] → Yếu`, `[0.00, 0.99] → Kém`.
- Cảnh báo học vụ:
  - `failed_credits_term > 10.0` → `warning_1`
  - `semester_gpa_first_term < 0.80` (`year_of_study=1`) → `warning_1`
  - `semester_gpa < 1.00` → `warning_1`
  - `cpa_year < 1.20` (`year_of_study=1`), `< 1.40` (`year_of_study=2`), `< 1.60` (`year_of_study=3`), `< 1.80` (`year_of_study=4`) → `warning_1`
  - `consecutive_warnings >= 2` → `warning_2`

---

### 3.3. Bộ Model Phiếu điểm Lớp học phần

#### 3.3.1. `tbu.grade.sheet` (`Phiếu điểm lớp học phần`)
- **Bảng:** `tbu_grade_sheet` | **`_rec_name`:** `'display_name'` (`f'[{code}] {section_code} (v{revision})'`) | **`_order`:** `'semester_code desc, course_code asc, section_code asc, revision desc, id desc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` / Thuộc tính | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` | `True` | `True` | — | `'NEW'` | `copy=False`, `readonly=True` | Mã phiếu điểm tự sinh (`PD-{section_code}-R{revision}`) |
| `section_id` | `fields.Many2one('tbu.class.section')` | `True` | `True` | `'restrict'` | — | `groups=SECTION_ACCESS_GROUPS`, `domain="[('state', 'in', ('open', 'locked', 'closed'))]"` | Lớp học phần |
| `policy_id` | `fields.Many2one('tbu.grading.policy')` | `True` | `True` | `'restrict'` | *(tự động resolve)* | `domain="[('state', '=', 'active')]"` | Phiên bản quy chế chấm điểm áp dụng cho phiếu |
| `semester_id` | `fields.Many2one('tbu.semester')` | `False` | `True` | `'restrict'` | — | `related='section_id.semester_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_INTERNAL` | Học kỳ của lớp |
| `course_id` | `fields.Many2one('tbu.course')` | `False` | `True` | `'restrict'` | — | `related='section_id.course_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_INTERNAL` | Học phần |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `related='section_id.faculty_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_INTERNAL` | Khoa phụ trách học phần (dùng cho `ir.access` Lãnh đạo Khoa) |
| `lecturer_id` | `fields.Many2one('tbu.lecturer')` | `False` | `True` | `'restrict'` | — | `related='section_id.lecturer_id'`, `store=True`, `readonly=True`, `groups=LECTURER_AND_OFFICE` | Giảng viên phụ trách (dùng cho `ir.access` Giảng viên Portal) |
| `sheet_type` | `fields.Selection` | `True` | `True` | — | `'regular'` | `[('regular','Chính thức'), ('adjustment','Đính chính')]`, `readonly=True`, `copy=False` | Loại phiếu điểm |
| `revision` | `fields.Integer` | `True` | `False` | — | `1` | `readonly=True`, `copy=False` | Phiên bản phiếu điểm của lớp (`>= 1`) |
| `supersedes_sheet_id` | `fields.Many2one('tbu.grade.sheet')` | `False` | `True` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups=ACADEMIC_INTERNAL` | Phiếu đã công bố trước đó được đính chính |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('submitted','Đã nộp'), ('approved','Đã duyệt'), ('published','Đã công bố')]`, `readonly=True`, `copy=False` | Trạng thái tách quyền |
| `component_ids` | `fields.One2many('tbu.grade.sheet.component', 'sheet_id')` | `False` | — | — | — | — | Cấu trúc thành phần điểm của phiếu (khởi tạo từ `policy_id`) |
| `line_ids` | `fields.One2many('tbu.grade.line', 'sheet_id')` | `False` | — | — | — | — | Danh sách dòng điểm sinh viên |
| `line_count` | `fields.Integer` | `False` | — | — | — | `compute='_compute_line_stats'`, `store=True` | Tổng số sinh viên trên phiếu |
| `passed_count` | `fields.Integer` | `False` | — | — | — | `compute='_compute_line_stats'`, `store=True` | Số sinh viên đạt |
| `return_reason` | `fields.Char` | `False` | — | — | `False` | `readonly=True`, `copy=False` | Lý do trả phiếu về Nháp |
| `submitted_by_id` / `submitted_at` | `Many2one` / `Datetime` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False` | Audit nộp điểm |
| `approved_by_id` / `approved_at` | `Many2one` / `Datetime` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups=ACADEMIC_INTERNAL` | Audit duyệt điểm |
| `published_by_id` / `published_at` | `Many2one` / `Datetime` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups=ACADEMIC_INTERNAL` | Audit công bố chính thức |
| `returned_by_id` / `returned_at` | `Many2one` / `Datetime` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups=ACADEMIC_INTERNAL` | Audit trả về Nháp |
| `section_code`, `section_name`, `course_code`, `course_name`, `semester_code`, `semester_name`, `faculty_name`, `lecturer_name`, `course_credits` | `fields.Char` / `fields.Float` | `False` | *(các mã)* | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Safe Labels cho Portal & Lãnh đạo Khoa |

#### 3.3.2. `tbu.grade.sheet.component` (`Thành phần điểm trên Phiếu`)
- **Bảng:** `tbu_grade_sheet_component` | **`_order`:** `'sequence asc, id asc'`
- Fields: `sheet_id` (`Many2one`, `required=True`, `ondelete='cascade'`, `index=True`), `policy_component_id` (`Many2one('tbu.grading.component')`, `ondelete='set null'`), `sequence` (`Integer`, `required=True`, `default=10`), `code` (`Char`, `required=True`, `trim=True`), `name` (`Char`, `required=True`, `trim=True`), `weight` (`Float(5, 2)`, `required=True`), `is_final_exam` (`Boolean`, `default=False`).

#### 3.3.3. `tbu.grade.line` (`Dòng điểm tổng hợp sinh viên`)
- **Bảng:** `tbu_grade_line` | **`_rec_name`:** `'display_name'` (`f'[{student_code}] {course_code}'`) | **`_order`:** `'student_code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` / Thuộc tính | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `sheet_id` | `fields.Many2one('tbu.grade.sheet')` | `True` | `True` | `'cascade'` | — | — | Phiếu điểm |
| `sheet_state` | `fields.Selection` | `False` | `True` | — | — | `related='sheet_id.state'`, `store=True`, `readonly=True` | Trạng thái phiếu (dùng cho `ir.access` GV `draft`) |
| `section_id` | `fields.Many2one('tbu.class.section')` | `False` | `True` | `'restrict'` | — | `related='sheet_id.section_id'`, `store=True`, `readonly=True`, `groups=SECTION_ACCESS_GROUPS` | Lớp học phần |
| `semester_id` | `fields.Many2one('tbu.semester')` | `False` | `True` | `'restrict'` | — | `related='sheet_id.semester_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_INTERNAL` | Học kỳ |
| `course_id` | `fields.Many2one('tbu.course')` | `False` | `True` | `'restrict'` | — | `related='sheet_id.course_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_INTERNAL` | Học phần |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `related='sheet_id.faculty_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_INTERNAL` | Khoa phụ trách lớp (dùng cho `ir.access` Lãnh đạo Khoa) |
| `lecturer_id` | `fields.Many2one('tbu.lecturer')` | `False` | `True` | `'restrict'` | — | `related='sheet_id.lecturer_id'`, `store=True`, `readonly=True`, `groups=LECTURER_AND_OFFICE` | Giảng viên lớp (dùng cho `ir.access` Giảng viên Portal) |
| `enrollment_id` | `fields.Many2one('tbu.enrollment')` | `False` | `True` | `'restrict'` | `False` | `groups=OFFICE_ADMIN` | Bản ghi đăng ký tín chỉ nguồn |
| `student_id` | `fields.Many2one('tbu.student')` | `True` | `True` | `'restrict'` | — | `groups=OFFICE_ADMIN` | Sinh viên |
| `credits_snapshot` | `fields.Float` | `True` | `False` | — | — | `digits=(5, 2)`, `readonly=True` | Số tín chỉ lấy từ `enrollment_id.credits_snapshot` (bất biến) |
| `is_absent` | `fields.Boolean` | `True` | `False` | — | `False` | — | Cờ vắng thi cuối kỳ |
| `is_banned` | `fields.Boolean` | `True` | `False` | — | `False` | — | Cờ cấm thi |
| `is_exempt` | `fields.Boolean` | `True` | `False` | — | `False` | *(chỉ `academic_office` sửa được trong `write()`)* | Cờ miễn / chuyển đổi điểm |
| `exclude_from_gpa` | `fields.Boolean` | `True` | `False` | — | `False` | *(chỉ `academic_office` sửa được trong `write()`)* | Không tính vào GPA/CPA (mặc định từ `course.exclude_from_gpa` hoặc `policy.excluded_course_ids`) |
| `component_score_ids` | `fields.One2many('tbu.grade.component.score', 'grade_line_id')` | `False` | — | — | — | — | Điểm các thành phần (`CC`, `GK`, `CK`) |
| `component_summary` | `fields.Char` | `False` | — | — | — | `compute='_compute_scores'`, `compute_sudo=True`, `store=True` | Chuỗi tóm tắt điểm TP (`CC: 8.0 \| GK: 7.5 \| CK: 8.5`) |
| `raw_score_10` | `OptionalScore` | `False` | `False` | — | `False` | `digits=(8, 4)`, `compute='_compute_scores'`, `compute_sudo=True`, `store=True` | Điểm 10 chưa làm tròn |
| `score_10` | `OptionalScore` | `False` | `False` | — | `False` | `digits=(4, 2)`, `compute='_compute_scores'`, `compute_sudo=True`, `store=True` | Điểm hệ 10 đã làm tròn bằng `Decimal` |
| `letter_grade` | `fields.Char` | `False` | `False` | — | `False` | `compute='_compute_scores'`, `compute_sudo=True`, `store=True` | Điểm chữ quy đổi theo `policy.scale_line_ids` |
| `score_4` | `OptionalScore` | `False` | `False` | — | `False` | `digits=(4, 2)`, `compute='_compute_scores'`, `compute_sudo=True`, `store=True` | Điểm hệ 4 quy đổi theo `policy.scale_line_ids` |
| `is_passed` | `fields.Boolean` | `True` | `True` | — | `False` | `compute='_compute_scores'`, `compute_sudo=True`, `store=True` | Cờ Đạt / Không đạt |
| `is_failed_by_final` | `fields.Boolean` | `True` | `False` | — | `False` | `compute='_compute_scores'`, `compute_sudo=True`, `store=True` | Đánh dấu trượt do chạm điểm liệt thi cuối kỳ (`CK < min_final_score`) |
| `academic_record_id` | `fields.Many2one('tbu.academic.record')` | `False` | `True` | `'restrict'` | `False` | `readonly=True`, `copy=False`, `groups=OFFICE_ADMIN` | Bản ghi chính thức sinh ra khi `published` |
| `publish_revision` | `fields.Integer` | `False` | `False` | — | `0` | `readonly=True`, `copy=False` | Số `revision` của `academic_record_id` |
| `note` | `fields.Char` | `False` | `False` | — | `False` | `trim=True` | Ghi chú dòng điểm |
| `student_code`, `student_name`, `section_code`, `course_code`, `course_name`, `semester_code`, `semester_name` | `fields.Char` | `False` | *(mã)* | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Safe Labels |

#### 3.3.4. `tbu.grade.component.score` (`Điểm thành phần`)
- **Bảng:** `tbu_grade_component_score` | **`_order`:** `'sequence asc, id asc'`
- Fields: `grade_line_id` (`Many2one`, `required=True`, `ondelete='cascade'`, `index=True`), `sheet_id` (`related='grade_line_id.sheet_id'`, `store=True`, `index=True`), `sheet_component_id` (`Many2one('tbu.grade.sheet.component')`, `required=True`, `ondelete='cascade'`, `index=True`), `sequence` (`related`, `store=True`), `component_code` (`related`, `store=True`), `component_name` (`related`, `store=True`), `weight` (`related`, `store=True`), `is_final_exam` (`related`, `store=True`), `faculty_id` (`related='grade_line_id.faculty_id'`, `store=True`, `index=True`, `groups=ACADEMIC_INTERNAL`), `lecturer_id` (`related='grade_line_id.lecturer_id'`, `store=True`, `index=True`, `groups=LECTURER_AND_OFFICE`), `sheet_state` (`related='grade_line_id.sheet_state'`, `store=True`, `index=True`), `score` (`OptionalScore`, `digits=(4, 2)`, `default=False`).

#### 3.3.5. Thuật toán Tính điểm Học phần (`Decimal` — khớp 100% `ORACLE-01`..`ORACLE-16`)
Với mỗi `line` thuộc `sheet` (`policy = sheet.policy_id`, `comps = sheet.component_ids`):
1. **Nhánh Miễn môn (`line.is_exempt is True`):**
   - `raw_score_10 = False`, `score_10 = False`, `letter_grade = policy.exempt_letter_grade or 'M'`, `score_4 = False`, `is_passed = True`, `is_failed_by_final = False`. *(Khớp `ORACLE-12`)*
2. **Nhánh Cấm thi (`line.is_banned is True`):**
   - Nếu `policy.banned_behavior == 'force_zero_total'`: `raw_score_10 = 0.0`, `score_10 = 0.0`, tra `scale_line` tại `Decimal('0.0')` → `F / 0.0 / False`. *(Khớp `ORACLE-10`)*
   - Nếu `policy.banned_behavior == 'zero_final'`: ép điểm thành phần `is_final_exam=True` thành `0.0` rồi tính theo trọng số bên dưới.
3. **Nhánh Vắng thi (`line.is_absent is True`):**
   - Nếu `policy.absent_behavior == 'force_zero_total'`: `raw_score_10 = 0.0`, `score_10 = 0.0`, tra `scale_line` tại `Decimal('0.0')`.
   - Nếu `policy.absent_behavior == 'zero_final'`: ép điểm thành phần `is_final_exam=True` thành `Decimal('0.0')` rồi tính tổng trọng số. *(Khớp `ORACLE-09`)*
4. **Tính tổng trọng số bằng `decimal.Decimal`:**
   - Kiểm tra các thành phần bắt buộc (mọi thành phần `not is_final_exam`, và thành phần `is_final_exam` nếu `not is_absent`): nếu còn thành phần chưa nhập điểm (`score is False`), đặt `raw_score_10 = False`, `score_10 = False`, `letter_grade = False`, `score_4 = False`, `is_passed = False`, `is_failed_by_final = False` (nhưng **chặn** khi `action_submit` / `action_approve` / `action_publish`).
   - Khi đủ điểm:
     `raw = sum(Decimal(str(s)) * Decimal(str(comp.weight)) / Decimal('100') for comp, s in items)`
   - Làm tròn: `q = Decimal('10') ** (-policy.score_rounding_decimals)` (với `1` → `Decimal('0.1')`), `rmode = ROUND_HALF_UP if policy.rounding_mode == 'half_up' else ROUND_HALF_EVEN`, `rounded = raw.quantize(q, rounding=rmode)`.
5. **Kiểm tra Điểm liệt Cuối kỳ (`policy.min_final_score is not False`):**
   - Nếu tồn tại thành phần `is_final_exam=True` có điểm `final_dec < Decimal(str(policy.min_final_score))` (kể cả khi `is_absent=True` với `zero_final`):
     - `is_failed_by_final = True`.
     - Nếu `policy.final_fail_behavior == 'force_zero'`: `score_10 = 0.0`, tra `scale_line` tại `Decimal('0.0')`.
     - Nếu `policy.final_fail_behavior == 'keep_weighted'`: giữ `score_10 = float(rounded)` (vd `5.5`), nhưng lấy `scale_line` không đạt thấp nhất (`scale_line_ids.filtered(lambda l: not l.is_passed).sorted('min_score_10')[:1]`) → `F / 0.0 / is_passed=False`. *(Khớp `ORACLE-11`)*
6. **Quy đổi Thang điểm (`tbu.grading.scale.line`):**
   - Tìm dòng đầu tiên có `Decimal(str(line.min_score_10)) <= rounded <= Decimal(str(line.max_score_10))` → gán `letter_grade`, `score_4`, `is_passed`. *(Khớp `ORACLE-01`..`08`, `ORACLE-16`)*

---

### 3.4. Tổng kết Học kỳ, GPA/CPA, Xếp loại & Cảnh báo (`tbu.student.term.summary`)

- **Bảng:** `tbu_student_term_summary` | **`_rec_name`:** `'display_name'` (`f'[{student_code}] {semester_code}'`) | **`_order`:** `'semester_start_date desc, student_code asc, id desc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | `groups` / Thuộc tính | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `student_id` | `fields.Many2one('tbu.student')` | `True` | `True` | `'restrict'` | — | `groups=STUDENT_READ_GROUPS` | Sinh viên |
| `semester_id` | `fields.Many2one('tbu.semester')` | `True` | `True` | `'restrict'` | — | `groups=ACADEMIC_INTERNAL` | Học kỳ |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | `'restrict'` | — | `related='student_id.faculty_id'`, `store=True`, `readonly=True`, `groups=ACADEMIC_INTERNAL` | Khoa quản lý sinh viên |
| `policy_id` | `fields.Many2one('tbu.grading.policy')` | `True` | `True` | `'restrict'` | — | `groups=ACADEMIC_INTERNAL` | Quy chế áp dụng (resolve theo Khóa & Học kỳ) |
| `year_of_study` | `fields.Integer` | `True` | `False` | — | `1` | `readonly=True` | Năm học thứ N (`max(1, semester_year - cohort_admission_year + 1)`) |
| `attempted_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Tổng TC học trong kỳ (trừ `is_exempt` / `exclude_from_gpa`) |
| `earned_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Tổng TC đạt trong kỳ (`is_passed=True`, gồm cả `is_exempt`) |
| `non_gpa_earned_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Tổng TC đạt của học phần `exclude_from_gpa=True` |
| `gpa_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Mẫu số tính `semester_gpa` |
| `failed_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Tổng TC không đạt trong kỳ (`is_passed=False`) |
| `semester_gpa` | `fields.Float(4, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Điểm TB học kỳ (hệ 4, làm tròn `Decimal`) |
| `semester_rank` | `fields.Char` | `False` | `False` | — | `False` | `readonly=True` | Xếp loại học lực theo `semester_gpa` |
| `cumulative_earned_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Tổng TC tích lũy đến hết kỳ |
| `cumulative_gpa_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Mẫu số tính `cpa` tích lũy |
| `cumulative_non_gpa_earned_credits` | `fields.Float(6, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Tổng TC chứng chỉ `exclude_from_gpa=True` đạt tích lũy |
| `cpa` | `fields.Float(4, 2)` | `True` | `False` | — | `0.0` | `readonly=True` | Điểm TB tích lũy toàn khóa đến hết kỳ (hệ 4) |
| `academic_rank` | `fields.Char` | `False` | `False` | — | `False` | `readonly=True` | Xếp loại học lực tích lũy theo `cpa` |
| `warning_level` | `fields.Selection` | `True` | `True` | — | `'none'` | `[('none','Bình thường'), ('warning_1','Cảnh báo mức 1'), ('warning_2','Cảnh báo mức 2'), ('expulsion_review','Xem xét buộc thôi học')]`, `readonly=True` | Mức cảnh báo học vụ |
| `warning_reasons` | `fields.Text` | `False` | `False` | — | `False` | `readonly=True` | Chi tiết lý do cảnh báo học vụ |
| `consecutive_warning_count` | `fields.Integer` | `True` | `False` | — | `0` | `readonly=True` | Số học kỳ chính bị cảnh báo liên tiếp |
| `computed_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True` | Thời điểm tổng hợp gần nhất |
| `computed_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `groups=ACADEMIC_INTERNAL` | Người thực hiện tổng hợp |
| `student_code`, `student_name`, `semester_code`, `semester_name`, `semester_start_date`, `semester_type`, `faculty_name`, `cohort_name`, `major_name`, `policy_code`, `policy_name` | Safe Labels | `False` | *(mã/ngày)* | — | — | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Nhãn an toàn cho Portal SV & Lãnh đạo Khoa |

#### Thuật toán Tổng hợp GPA/CPA & Cảnh báo (khớp 100% `ORACLE-13`..`ORACLE-23`)
- **Nguồn dữ liệu:** Duy nhất `tbu.academic.record` có `state = 'official'` (tuyệt đối không đọc `draft`/`superseded`/`cancelled`, không đọc `tbu.grade.line`).
- **Tính trong kỳ (`semester_id`):**
  - Với mỗi bản ghi `official` của `(student, semester)`:
    - Xác định `is_excluded = rec.exclude_from_gpa or rec.course_id.exclude_from_gpa or (rec.course_id in policy.excluded_course_ids)`.
    - Xác định `is_exempt_rec = rec.is_exempt or (rec.score_10 is False and rec.score_4 is False and rec.is_passed)`.
    - Nếu `is_excluded`: nếu `rec.is_passed`: `non_gpa_earned_credits += credits` (và chỉ cộng `earned_credits` nếu `policy.count_excluded_in_earned_credits` bật); không cộng vào `gpa_credits` *(khớp `ORACLE-18`)*.
    - Nếu `is_exempt_rec`: nếu `rec.is_passed`: `earned_credits += credits`; không cộng vào `gpa_credits` *(khớp `ORACLE-12`)*.
    - Ngược lại (học phần tính điểm thường): `attempted_credits += credits`; nếu `rec.is_passed`: `earned_credits += credits`; nếu `not rec.is_passed`: `failed_credits += credits`; nếu `rec.score_4 is not False`: cộng `credits` vào `gpa_credits` và `Decimal(str(credits)) * Decimal(str(rec.score_4))` vào `term_points`.
  - `semester_gpa = float((term_points / term_gpa_credits).quantize(gpa_q, rounding=rmode))` nếu `term_gpa_credits > 0` else `0.0`. *(Khớp `ORACLE-17`)*
  - `semester_rank`: tra `policy.classification_line_ids` theo `semester_gpa` (nếu `gpa_credits > 0`).
- **Tính tích lũy (`semester_start_date <= target_semester.start_date`):**
  - Nhóm tất cả bản ghi `official` đến hết kỳ mục tiêu theo `course_id`.
  - Với mỗi `course_id`:
    - Nếu là nhóm `is_excluded`: nếu có ít nhất 1 lần `is_passed=True`, cộng `credits_snapshot` vào `cumulative_non_gpa_earned_credits` (1 lần duy nhất).
    - Nếu toàn bộ là `is_exempt_rec`: nếu có ít nhất 1 lần `is_passed=True`, cộng `credits_snapshot` vào `cumulative_earned_credits` (1 lần duy nhất).
    - Ngược lại (môn tính GPA/CPA):
      - Nếu `policy.retake_rule == 'highest'`: chọn lần học có `(score_4 or -1, score_10 or -1, semester_start_date, attempt_number, id)` lớn nhất *(khớp `ORACLE-13`, `ORACLE-14`, `ORACLE-15`, `ORACLE-19`)*.
      - Nếu `policy.retake_rule == 'latest'`: chọn lần học có `(semester_start_date, attempt_number, id)` lớn nhất *(khớp `ORACLE-15`)*.
      - Nếu lần được chọn có `is_passed=True`: cộng `credits_snapshot` vào `cumulative_earned_credits` (chỉ 1 lần cho cả quá trình học!).
      - Nếu lần được chọn có `score_4 is not False`: cộng `credits_snapshot` vào `cumulative_gpa_credits` và `credits * score_4` vào `cum_points`.
  - `cpa = float((cum_points / cum_gpa_credits).quantize(gpa_q, rounding=rmode))` nếu `cum_gpa_credits > 0` else `0.0`. *(Khớp `ORACLE-19`)*
  - `academic_rank`: tra `policy.classification_line_ids` theo `cpa` (nếu `cumulative_gpa_credits > 0`). *(Khớp `ORACLE-20`)*
- **Đánh giá Cảnh báo học vụ (`tbu.grading.warning.rule`):**
  - Khi `semester.semester_type == 'regular'` (hoặc `policy.apply_warning_on_non_regular_terms` bật):
    - Xác định `is_first_term = (year_of_study == 1 and semester.sequence == 1 and semester.semester_type == 'regular')` (hoặc chưa có kỳ `regular` nào trước đó của sinh viên).
    - Duyệt các quy tắc cơ sở (`failed_credits_term`, `semester_gpa_first_term` chỉ khi `is_first_term and gpa_credits > 0`, `semester_gpa` chỉ khi `not is_first_term and gpa_credits > 0`, `cpa_year` chỉ khi `cumulative_gpa_credits > 0` và `rule.year_of_study in (0, year_of_study)`).
    - Nếu ít nhất 1 quy tắc cơ sở kích hoạt: `consecutive_warning_count = prev_regular_summary.consecutive_warning_count + 1` (khớp `ORACLE-21`, `ORACLE-22`), sau đó xét tiếp các quy tắc `consecutive_warnings` trên `consecutive_warning_count` để nâng mức lên `warning_2` / `expulsion_review` *(khớp `ORACLE-23`)*. Nếu không có quy tắc cơ sở nào kích hoạt: `consecutive_warning_count = 0`, `warning_level = 'none'`.

### 3.5. Public APIs & Xuất Bảng điểm PDF/XLSX

1. **`tbu.grading.policy.resolve_policy(student=None, semester=None, target_date=None)` (`@api.model`)**
2. **`tbu.grade.sheet` Actions:**
   - `action_load_students()`: chỉ `group_tbu_academic_office`, khi `state == 'draft'`, nạp các `tbu.enrollment` (`state='enrolled'`) của `section_id` chưa có dòng trong phiếu; giữ nguyên `credits_snapshot`, tạo sẵn các `tbu.grade.component.score`.
   - `action_submit()`: cho phép `group_tbu_lecturer` (đúng lớp phụ trách) và `group_tbu_academic_office`; kiểm tra tổng trọng số == `100%` và mọi dòng đã đủ điểm thành phần bắt buộc (`not is_exempt`, `not is_banned`, `not is_absent`) → `draft -> submitted`.
   - `action_approve()`: chỉ `group_tbu_academic_office`; `submitted -> approved`.
   - `action_return_to_draft(reason='')`: chỉ `group_tbu_academic_office`; `submitted / approved -> draft` (bắt buộc `reason` không rỗng).
   - `action_publish()`: chỉ `group_tbu_academic_office`; `approved -> published`. Khóa giao dịch `student_id` theo thứ tự ID tăng dần, gọi `tbu.academic.record.publish_official_record(...)` với `external_ref = f'GRD-{sheet.section_id.id}-R{sheet.revision}-S{line.student_id.id}'`, cập nhật `line.academic_record_id` & `line.publish_revision`, rồi tự động gọi `tbu.student.term.summary.recompute_for_students(students, from_semester=sheet.semester_id)`.
   - `action_create_adjustment_sheet()`: chỉ `group_tbu_academic_office`; từ `published` tạo phiếu `adjustment` mới ở trạng thái `draft` (`revision = max + 1`, `supersedes_sheet_id = self.id`), nhân bản thành phần & dòng điểm hiện tại để chỉnh sửa phúc khảo/đính chính (`ORACLE-24`).
3. **`tbu.student.term.summary` APIs & Transcript Export:**
   - `recompute_for_students(students, from_semester=None)` (`@api.model`)
   - `recompute_for_semester(semester)` (`@api.model`)
   - `build_student_transcript_data(student)` (`@api.model`): kiểm tra `tbu.academic.record.check_access('read')`, `self.check_access('read')`, `student.check_access('read')`, và nếu là `group_tbu_student` kiểm tra `student.user_id == env.user` (0 `.sudo()`, chỉ đọc `tbu.academic.record` `state='official'` và `tbu.student.term.summary`).
   - `export_student_transcript_pdf(student)` (`@api.model`) → trả về `bytes` PDF sinh bằng `reportlab` (kiểm tra `%PDF-`, font Unicode TTF với fallback an toàn trên Windows, hoàn toàn không phụ thuộc `wkhtmltopdf` PATH).
   - `export_student_transcript_xlsx(student)` (`@api.model`) → trả về `bytes` XLSX sinh bằng `xlsxwriter` gồm 2 sheet `BangDiem` và `TongKetHocKy`.

> **Quyết định Kiến trúc PDF (`reportlab` thay `wkhtmltopdf`):** Trong môi trường Windows test/production, `wkhtmltopdf` phụ thuộc binary ngoài & PATH hệ thống dễ gây lỗi QWeb PDF khi chạy `HttpCase` hoặc worker tách biệt. `reportlab` đã cài sẵn trong `D:\coding\Odoo_20\python\python.exe`, tạo PDF thuần Python trong bộ nhớ (`BytesIO`), cho phép kiểm thử 100% ổn định trên `TransactionCase` và `HttpCase` với header `%PDF-`.

### 3.6. Portal Controller (`TbuGradingPortalController(TbuPortalController)`)

- **Kế thừa:** `class TbuGradingPortalController(TbuPortalController)` (`custom_addons/tbu_grading/controllers/portal.py`).
- **Quy tắc chung:** `auth='user'`, **KHÔNG `.sudo()`**, mọi định danh lấy từ `_require_tbu_student()` hoặc `_require_tbu_lecturer()` của `tbu_portal`, mọi route `POST` bắt buộc `csrf=True`.
- **Routes Sinh viên:**
  - `GET /my/tbu/student/grades` (`readonly=True`): gọi `student = self._require_tbu_student()`, chỉ truy vấn `tbu.academic.record` (`[('student_id', '=', student.id), ('state', '=', 'official')]`) và `tbu.student.term.summary` (`[('student_id', '=', student.id)]`). Tuyệt đối không chạm `tbu.grade.sheet`/`tbu.grade.line`.
  - `GET /my/tbu/student/transcript/pdf` (`readonly=True`): gọi `student = self._require_tbu_student()` (bỏ qua mọi `?student_id=` query param; non-student nhận `403 Forbidden`), trả `application/pdf`.
  - `GET /my/tbu/student/transcript/xlsx` (`readonly=True`): gọi `student = self._require_tbu_student()`, trả `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.
- **Routes Giảng viên:**
  - `GET /my/tbu/lecturer/grades` (`readonly=True`): gọi `lecturer = self._require_tbu_lecturer()`, liệt kê `tbu.grade.sheet` qua `request.env['tbu.grade.sheet'].search([])`.
  - `GET /my/tbu/lecturer/grades/<int:sheet_id>` (`readonly=True`): gọi `lecturer = self._require_tbu_lecturer()`, `sheet = request.env['tbu.grade.sheet'].search([('id', '=', sheet_id)], limit=1)`; nếu rỗng → `raise Forbidden()` (`403`). Render bảng nhập điểm (chỉ cho phép nhập khi `sheet.state == 'draft'`).
  - `POST /my/tbu/lecturer/grades/<int:sheet_id>/save` (`csrf=True`): xác thực `_require_tbu_lecturer()` + `sheet` tồn tại trong scope GV + `sheet.state == 'draft'`. Kiểm tra từng `line_id` & `comp_id` trong payload thực sự thuộc `sheet` (IDOR trên form field → `Forbidden()`). Ghi bằng `request.env` (không `.sudo()`), redirect `303`.
  - `POST /my/tbu/lecturer/grades/<int:sheet_id>/submit` (`csrf=True`): xác thực tương tự, gọi `sheet.action_submit()` (không `.sudo()`), redirect `303`.
- **Route Backend Internal tải bảng điểm:**
  - `GET /tbu/grading/student/<int:student_id>/transcript/<any(pdf,xlsx):fmt>` (`auth='user'`, `methods=['GET']`, `readonly=True`): chặn Portal (`share=True` → `403`), kiểm tra `student.check_access('read')` và xuất file qua `tbu.student.term.summary`.

---

## 4. Ràng buộc Dữ liệu & Kiểm soát Toàn vẹn

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)

Tuân thủ Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` — tên bắt đầu bằng `_` và không kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Loại | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|---|
| `tbu.grading.policy` | `_code_lower_uniq` | `models.UniqueIndex` | `'(LOWER(code))'` | `'Mã quy chế chấm điểm đã tồn tại (không phân biệt chữ hoa/thường).'` |
| `tbu.grading.policy` | `_rounding_bounds_check` | `models.Constraint` | `'CHECK (score_rounding_decimals >= 0 AND score_rounding_decimals <= 4 AND gpa_rounding_decimals >= 0 AND gpa_rounding_decimals <= 4)'` | `'Số chữ số thập phân làm tròn phải từ 0 đến 4.'` |
| `tbu.grading.policy` | `_effective_dates_check` | `models.Constraint` | `'CHECK (effective_to_date IS NULL OR effective_to_date >= effective_from_date)'` | `'Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.'` |
| `tbu.grading.policy` | `_min_final_score_check` | `models.Constraint` | `'CHECK (min_final_score IS NULL OR (min_final_score >= 0 AND min_final_score <= 10))'` | `'Điểm liệt cuối kỳ phải nằm trong khoảng 0–10.'` |
| `tbu.grading.component` | `_policy_code_lower_uniq` | `models.UniqueIndex` | `'(policy_id, LOWER(code))'` | `'Mã thành phần điểm đã tồn tại trong quy chế này.'` |
| `tbu.grading.component` | `_weight_range_check` | `models.Constraint` | `'CHECK (weight > 0 AND weight <= 100)'` | `'Trọng số thành phần điểm phải lớn hơn 0 và không quá 100%.'` |
| `tbu.grading.scale.line` | `_score_10_bounds_check` | `models.Constraint` | `'CHECK (min_score_10 >= 0 AND max_score_10 <= 10 AND max_score_10 >= min_score_10)'` | `'Khoảng điểm hệ 10 không hợp lệ.'` |
| `tbu.grading.scale.line` | `_score_4_bounds_check` | `models.Constraint` | `'CHECK (score_4 >= 0 AND score_4 <= 4)'` | `'Điểm hệ 4 phải nằm trong khoảng 0–4.'` |
| `tbu.grading.classification.line` | `_gpa_bounds_check` | `models.Constraint` | `'CHECK (min_gpa >= 0 AND max_gpa <= 4 AND max_gpa >= min_gpa)'` | `'Khoảng điểm xếp loại GPA/CPA không hợp lệ.'` |
| `tbu.grading.warning.rule` | `_year_non_negative_check` | `models.Constraint` | `'CHECK (year_of_study >= 0)'` | `'Năm học áp dụng phải lớn hơn hoặc bằng 0.'` |
| `tbu.grade.sheet` | `_code_lower_uniq` | `models.UniqueIndex` | `'(LOWER(code))'` | `'Mã phiếu điểm đã tồn tại.'` |
| `tbu.grade.sheet` | `_section_revision_uniq` | `models.Constraint` | `'UNIQUE (section_id, revision)'` | `'Phiên bản phiếu điểm của lớp học phần đã tồn tại.'` |
| `tbu.grade.sheet` | `_section_active_sheet_uniq` | `models.UniqueIndex` | `"(section_id) WHERE state IN ('draft', 'submitted', 'approved')"` | `'Lớp học phần đang có một phiếu điểm chưa công bố.'` |
| `tbu.grade.sheet` | `_revision_positive_check` | `models.Constraint` | `'CHECK (revision >= 1)'` | `'Phiên bản phiếu điểm phải lớn hơn hoặc bằng 1.'` |
| `tbu.grade.sheet` | `_faculty_state_idx` | `models.Index` | `'(faculty_id, state, semester_id)'` | — |
| `tbu.grade.sheet` | `_lecturer_state_idx` | `models.Index` | `'(lecturer_id, state)'` | — |
| `tbu.grade.sheet.component` | `_sheet_code_lower_uniq` | `models.UniqueIndex` | `'(sheet_id, LOWER(code))'` | `'Mã thành phần điểm trên phiếu đã tồn tại.'` |
| `tbu.grade.sheet.component` | `_weight_range_check` | `models.Constraint` | `'CHECK (weight > 0 AND weight <= 100)'` | `'Trọng số thành phần điểm phải trong khoảng (0, 100].'` |
| `tbu.grade.line` | `_sheet_student_uniq` | `models.Constraint` | `'UNIQUE (sheet_id, student_id)'` | `'Mỗi sinh viên chỉ xuất hiện tối đa một dòng trên cùng phiếu điểm.'` |
| `tbu.grade.line` | `_credits_positive_check` | `models.Constraint` | `'CHECK (credits_snapshot > 0)'` | `'Số tín chỉ ghi nhận phải lớn hơn 0.'` |
| `tbu.grade.line` | `_scores_bounds_check` | `models.Constraint` | `'CHECK ((score_10 IS NULL OR (score_10 >= 0 AND score_10 <= 10)) AND (score_4 IS NULL OR (score_4 >= 0 AND score_4 <= 4)))'` | `'Điểm tổng kết nằm ngoài biên hợp lệ.'` |
| `tbu.grade.component.score` | `_line_component_uniq` | `models.Constraint` | `'UNIQUE (grade_line_id, sheet_component_id)'` | `'Mỗi thành phần điểm của sinh viên chỉ được lưu một giá trị.'` |
| `tbu.grade.component.score` | `_score_bounds_check` | `models.Constraint` | `'CHECK (score IS NULL OR (score >= 0 AND score <= 10))'` | `'Điểm thành phần phải nằm trong khoảng 0 đến 10.'` |
| `tbu.student.term.summary` | `_student_semester_uniq` | `models.Constraint` | `'UNIQUE (student_id, semester_id)'` | `'Mỗi sinh viên chỉ có một bản tổng kết cho mỗi học kỳ.'` |
| `tbu.student.term.summary` | `_faculty_semester_idx` | `models.Index` | `'(faculty_id, semester_id, warning_level)'` | — |

### 4.2. Ràng buộc ORM (`@api.constrains`), Bất biến & Chống Sửa trái phép

1. **`tbu.grading.policy`:**
   - Khi `action_activate()`: kiểm tra `sum(component_ids.weight) == Decimal('100')`; `scale_line_ids` phủ kín `[0.0, 10.0]` không chồng lấn và khoảng hở giữa các bậc liên tiếp `<= 10 ** (-score_rounding_decimals)`; `classification_line_ids` phủ kín `[0.00, 4.00]` không chồng lấn và khoảng hở `<= 10 ** (-gpa_rounding_decimals)`.
   - `write(vals)` & `@api.ondelete(at_uninstall=False)`: khi `state == 'archived'` → cấm mọi chỉnh sửa (`UserError`); khi `state == 'active'` → chỉ cho phép sửa `effective_to_date`, `note`, `cohort_ids` (hoặc tạo bản sao mới để không làm sai lệch khóa cũ đã áp dụng); chỉ được xóa ở `state == 'draft'`.
2. **`tbu.grade.sheet` & `tbu.grade.line` & `tbu.grade.component.score`:**
   - Chặn `write()` trực tiếp khi `sheet.state != 'draft'` (`UserError`), chỉ các phương thức `action_submit`, `action_approve`, `action_return_to_draft`, `action_publish` được chuyển trạng thái.
   - `_has_field_access()` + `write()` trên `tbu.grade.line` và `tbu.grade.sheet`: chặn Giảng viên sửa `policy_id`, `section_id`, `component_ids`, `credits_snapshot`, `is_exempt`, `exclude_from_gpa`, `academic_record_id`, `publish_revision`.
   - `tbu.grade.component.score`: `@api.constrains('score')` kiểm tra hữu hạn (`math.isfinite`) và `[0.0, 10.0]`; chặn sửa/tạo/xóa khi `sheet.state != 'draft'`.
   - `@api.ondelete(at_uninstall=False)` trên `tbu.grade.sheet`: chỉ được xóa ở `state == 'draft'`.

---

## 5. State Machine / Vòng đời

### 5.1. Vòng đời `tbu.grading.policy`

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo quy chế mới
    draft --> active : action_activate()\n[Phòng Đào tạo]
    active --> archived : action_archive()\n[Phòng Đào tạo]
    archived --> [*] : Bất biến vĩnh viễn
```

### 5.2. Vòng đời `tbu.grade.sheet` (Tách quyền Nháp vs Công bố & Revision)

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo phiếu điểm (regular r1)\nhoặc action_create_adjustment_sheet() (r+1)
    draft --> submitted : action_submit()\n[Giảng viên lớp / Phòng Đào tạo]
    submitted --> approved : action_approve()\n[Phòng Đào tạo]
    submitted --> draft : action_return_to_draft(reason)\n[Phòng Đào tạo]
    approved --> draft : action_return_to_draft(reason)\n[Phòng Đào tạo]
    approved --> published : action_publish()\n[Phòng Đào tạo -> ghi tbu.academic.record]
    published --> draft : action_create_adjustment_sheet()\n[Sinh phiếu adjustment revision + 1]
```

| Chuyển trạng thái | Phương thức | Điều kiện tiên quyết | Tác vụ phụ | Quyền được phép |
|---|---|---|---|---|
| `draft -> submitted` | `action_submit()` | Có ít nhất 1 dòng điểm; tổng trọng số == 100%; mọi dòng đều đủ điểm thành phần bắt buộc | Ghi `submitted_by_id`, `submitted_at` | `group_tbu_lecturer` (đúng lớp) hoặc `group_tbu_academic_office` |
| `submitted -> approved` | `action_approve()` | `state == 'submitted'`; kiểm tra lại tổng trọng số == 100% & tính đầy đủ | Ghi `approved_by_id`, `approved_at` | `group_tbu_academic_office` |
| `submitted / approved -> draft` | `action_return_to_draft(reason)` | Bắt buộc `reason` khác rỗng (`ValidationError`) | Ghi `return_reason`, `returned_by_id`, `returned_at` | `group_tbu_academic_office` |
| `approved -> published` | `action_publish()` | `state == 'approved'` | Gọi `tbu.academic.record.publish_official_record()` cho từng dòng → gắn `academic_record_id` & `publish_revision` → gọi `tbu.student.term.summary.recompute_for_students()` | `group_tbu_academic_office` |
| `published -> phiếu mới (draft)` | `action_create_adjustment_sheet()` | `state == 'published'` và lớp chưa có phiếu `draft`/`submitted`/`approved` khác | Tạo phiếu `adjustment`, `revision = max + 1`, `supersedes_sheet_id = self.id`, sao chép `component_ids`, `line_ids`, `component_score_ids` | `group_tbu_academic_office` |

---

## 6. Ma trận Phân quyền 6 Vai trò (`security/ir.access.csv` — Odoo 20.0)

### 6.1. Bảng Tóm tắt Phân quyền (6 Vai trò + Default-Deny)

| Model | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Giảng viên (Portal) | Sinh viên (Portal) | Kế toán | `group_user` / `group_portal` thuần |
|---|---|---|---|---|---|---|---|
| `tbu.grading.policy` | `crud` | `r` | `r` (`active`/`archived`) | `r` (`active`) | **0** | **0** | **0** |
| `tbu.grading.component` | `crud` | `r` | `r` (`policy` `active`/`archived`) | `r` (`policy` `active`) | **0** | **0** | **0** |
| `tbu.grading.scale.line` | `crud` | `r` | `r` (`policy` `active`/`archived`) | `r` (`policy` `active`) | **0** | **0** | **0** |
| `tbu.grading.classification.line` | `crud` | `r` | `r` (`policy` `active`/`archived`) | **0** | **0** | **0** | **0** |
| `tbu.grading.warning.rule` | `crud` | `r` | `r` (`policy` `active`/`archived`) | **0** | **0** | **0** | **0** |
| `tbu.grade.sheet` | `crud` | `r` | `r` (`faculty_id in tbu_faculty_ids`) | `r` (lớp mình); `u` (lớp mình & `state='draft'`) | **0** | **0** | **0** |
| `tbu.grade.sheet.component` | `crud` | `r` | `r` (`sheet_id.faculty_id in tbu_faculty_ids`) | `r` (lớp mình) | **0** | **0** | **0** |
| `tbu.grade.line` | `crud` | `r` | `r` (`faculty_id in tbu_faculty_ids`) | `r` (lớp mình); `u` (lớp mình & `sheet_state='draft'`) | **0** | **0** | **0** |
| `tbu.grade.component.score` | `crud` | `r` | `r` (`faculty_id in tbu_faculty_ids`) | `r` (lớp mình); `u` (lớp mình & `sheet_state='draft'`) | **0** | **0** | **0** |
| `tbu.student.term.summary` | `crud` | `r` | `r` (`faculty_id in tbu_faculty_ids`) | **0** | `r` (`student_id.user_id = user.id`) | **0** | **0** |

### 6.2. Nội dung `security/ir.access.csv` (Đúng chuẩn 6 cột Odoo 20.0)

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_grading_policy_academic_office,tbu.grading.policy academic_office,tbu.grading.policy,tbu_base.group_tbu_academic_office,crud,
access_tbu_grading_policy_sys_admin,tbu.grading.policy sys_admin read,tbu.grading.policy,tbu_base.group_tbu_sys_admin,r,
access_tbu_grading_policy_faculty_leader,tbu.grading.policy faculty_leader read,tbu.grading.policy,tbu_base.group_tbu_faculty_leader,r,"[('state', 'in', ('active', 'archived'))]"
access_tbu_grading_policy_lecturer,tbu.grading.policy lecturer read active,tbu.grading.policy,tbu_base.group_tbu_lecturer,r,"[('state', '=', 'active')]"
access_tbu_grading_component_academic_office,tbu.grading.component academic_office,tbu.grading.component,tbu_base.group_tbu_academic_office,crud,
access_tbu_grading_component_sys_admin,tbu.grading.component sys_admin read,tbu.grading.component,tbu_base.group_tbu_sys_admin,r,
access_tbu_grading_component_faculty_leader,tbu.grading.component faculty_leader read,tbu.grading.component,tbu_base.group_tbu_faculty_leader,r,"[('policy_id.state', 'in', ('active', 'archived'))]"
access_tbu_grading_component_lecturer,tbu.grading.component lecturer read active,tbu.grading.component,tbu_base.group_tbu_lecturer,r,"[('policy_id.state', '=', 'active')]"
access_tbu_grading_scale_line_academic_office,tbu.grading.scale.line academic_office,tbu.grading.scale.line,tbu_base.group_tbu_academic_office,crud,
access_tbu_grading_scale_line_sys_admin,tbu.grading.scale.line sys_admin read,tbu.grading.scale.line,tbu_base.group_tbu_sys_admin,r,
access_tbu_grading_scale_line_faculty_leader,tbu.grading.scale.line faculty_leader read,tbu.grading.scale.line,tbu_base.group_tbu_faculty_leader,r,"[('policy_id.state', 'in', ('active', 'archived'))]"
access_tbu_grading_scale_line_lecturer,tbu.grading.scale.line lecturer read active,tbu.grading.scale.line,tbu_base.group_tbu_lecturer,r,"[('policy_id.state', '=', 'active')]"
access_tbu_grading_classification_line_academic_office,tbu.grading.classification.line academic_office,tbu.grading.classification.line,tbu_base.group_tbu_academic_office,crud,
access_tbu_grading_classification_line_sys_admin,tbu.grading.classification.line sys_admin read,tbu.grading.classification.line,tbu_base.group_tbu_sys_admin,r,
access_tbu_grading_classification_line_faculty_leader,tbu.grading.classification.line faculty_leader read,tbu.grading.classification.line,tbu_base.group_tbu_faculty_leader,r,"[('policy_id.state', 'in', ('active', 'archived'))]"
access_tbu_grading_warning_rule_academic_office,tbu.grading.warning.rule academic_office,tbu.grading.warning.rule,tbu_base.group_tbu_academic_office,crud,
access_tbu_grading_warning_rule_sys_admin,tbu.grading.warning.rule sys_admin read,tbu.grading.warning.rule,tbu_base.group_tbu_sys_admin,r,
access_tbu_grading_warning_rule_faculty_leader,tbu.grading.warning.rule faculty_leader read,tbu.grading.warning.rule,tbu_base.group_tbu_faculty_leader,r,"[('policy_id.state', 'in', ('active', 'archived'))]"
access_tbu_grade_sheet_academic_office,tbu.grade.sheet academic_office,tbu.grade.sheet,tbu_base.group_tbu_academic_office,crud,
access_tbu_grade_sheet_sys_admin,tbu.grade.sheet sys_admin read,tbu.grade.sheet,tbu_base.group_tbu_sys_admin,r,
access_tbu_grade_sheet_faculty_leader,tbu.grade.sheet faculty_leader read own,tbu.grade.sheet,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_grade_sheet_lecturer_read,tbu.grade.sheet lecturer read assigned,tbu.grade.sheet,tbu_base.group_tbu_lecturer,r,"[('lecturer_id.user_id', '=', user.id)]"
access_tbu_grade_sheet_lecturer_write,tbu.grade.sheet lecturer write draft,tbu.grade.sheet,tbu_base.group_tbu_lecturer,u,"[('lecturer_id.user_id', '=', user.id), ('state', '=', 'draft')]"
access_tbu_grade_sheet_component_academic_office,tbu.grade.sheet.component academic_office,tbu.grade.sheet.component,tbu_base.group_tbu_academic_office,crud,
access_tbu_grade_sheet_component_sys_admin,tbu.grade.sheet.component sys_admin read,tbu.grade.sheet.component,tbu_base.group_tbu_sys_admin,r,
access_tbu_grade_sheet_component_faculty_leader,tbu.grade.sheet.component faculty_leader read own,tbu.grade.sheet.component,tbu_base.group_tbu_faculty_leader,r,"[('sheet_id.faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_grade_sheet_component_lecturer,tbu.grade.sheet.component lecturer read assigned,tbu.grade.sheet.component,tbu_base.group_tbu_lecturer,r,"[('sheet_id.lecturer_id.user_id', '=', user.id)]"
access_tbu_grade_line_academic_office,tbu.grade.line academic_office,tbu.grade.line,tbu_base.group_tbu_academic_office,crud,
access_tbu_grade_line_sys_admin,tbu.grade.line sys_admin read,tbu.grade.line,tbu_base.group_tbu_sys_admin,r,
access_tbu_grade_line_faculty_leader,tbu.grade.line faculty_leader read own,tbu.grade.line,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_grade_line_lecturer_read,tbu.grade.line lecturer read assigned,tbu.grade.line,tbu_base.group_tbu_lecturer,r,"[('lecturer_id.user_id', '=', user.id)]"
access_tbu_grade_line_lecturer_write,tbu.grade.line lecturer write draft,tbu.grade.line,tbu_base.group_tbu_lecturer,u,"[('lecturer_id.user_id', '=', user.id), ('sheet_state', '=', 'draft')]"
access_tbu_grade_component_score_academic_office,tbu.grade.component.score academic_office,tbu.grade.component.score,tbu_base.group_tbu_academic_office,crud,
access_tbu_grade_component_score_sys_admin,tbu.grade.component.score sys_admin read,tbu.grade.component.score,tbu_base.group_tbu_sys_admin,r,
access_tbu_grade_component_score_faculty_leader,tbu.grade.component.score faculty_leader read own,tbu.grade.component.score,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_grade_component_score_lecturer_read,tbu.grade.component.score lecturer read assigned,tbu.grade.component.score,tbu_base.group_tbu_lecturer,r,"[('lecturer_id.user_id', '=', user.id)]"
access_tbu_grade_component_score_lecturer_write,tbu.grade.component.score lecturer write draft,tbu.grade.component.score,tbu_base.group_tbu_lecturer,u,"[('lecturer_id.user_id', '=', user.id), ('sheet_state', '=', 'draft')]"
access_tbu_student_term_summary_academic_office,tbu.student.term.summary academic_office,tbu.student.term.summary,tbu_base.group_tbu_academic_office,crud,
access_tbu_student_term_summary_sys_admin,tbu.student.term.summary sys_admin read,tbu.student.term.summary,tbu_base.group_tbu_sys_admin,r,
access_tbu_student_term_summary_faculty_leader,tbu.student.term.summary faculty_leader read own,tbu.student.term.summary,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_student_term_summary_student,tbu.student.term.summary student read self,tbu.student.term.summary,tbu_base.group_tbu_student,r,"[('student_id.user_id', '=', user.id)]"
```

---

## 7. Danh sách Views, Menus & Portal Templates Dự kiến (Cho A3)

Tất cả XML backend tuân thủ chuẩn Odoo 20.0: `<list>` (tuyệt đối không `<tree>`), biểu thức Python trực tiếp cho `invisible` / `readonly` / `required` (tuyệt đối không `attrs` hay `states`).

1. **`views/tbu_grading_policy_views.xml`:**
   - `<list>`, `<form>`, `<search>` cho `tbu.grading.policy` với các notebook page: *Thành phần điểm*, *Thang quy đổi 10 → Chữ → 4*, *Xếp loại học lực*, *Quy tắc cảnh báo học vụ*, *Học phần không tính GPA*.
   - Nút header: `action_activate` (`invisible="state != 'draft'"`), `action_archive` (`invisible="state != 'active'"`), `action_create_new_version` (`invisible="state == 'draft'"`), gắn `groups="tbu_base.group_tbu_academic_office"`.
2. **`views/tbu_grade_sheet_views.xml`:**
   - `<list>`, `<form>`, `<search>` cho `tbu.grade.sheet` (hiển thị Safe Labels `section_code`, `course_code`, `semester_code`, `lecturer_name` cùng các nút `action_load_students`, `action_submit`, `action_approve`, `action_return_to_draft_ui` / wizard nhập lý do trả nháp, `action_publish`, `action_create_adjustment_sheet`).
   - Editable `<list>` cho `line_ids` và form/sublist cho `component_score_ids`.
   - `<list>` & `<form>` cho `tbu.grade.line` (nếu cần tra cứu trực tiếp) và kế thừa nhẹ `tbu_course_form` / `tbu_student_form` thêm `exclude_from_gpa` và nút tải bảng điểm PDF/XLSX (hoặc action URL).
3. **`views/tbu_student_term_summary_views.xml`:**
   - `<list>`, `<form>`, `<search>` cho `tbu.student.term.summary` (lọc theo học kỳ, mức cảnh báo, xếp loại; nút xuất PDF/XLSX và nút tính lại tổng kết cho `Phòng Đào tạo`).
4. **`views/tbu_grading_menus.xml`:**
   - `menu_tbu_grading_root` (`parent="tbu_base.menu_tbu_root"`, `sequence="80"`)
   - `menu_tbu_grade_sheet` (`sequence="10"`, `action_tbu_grade_sheet`)
   - `menu_tbu_student_term_summary` (`sequence="20"`, `action_tbu_student_term_summary`)
   - `menu_tbu_grading_policy` (`sequence="30"`, `action_tbu_grading_policy`)
5. **`views/tbu_grading_portal_templates.xml`:**
   - Kế thừa `portal.portal_breadcrumbs` thêm breadcrumbs `tbu_student_grades`, `tbu_lecturer_grades`, `tbu_lecturer_grade_sheet`.
   - Kế thừa `tbu_portal.portal_tbu_shell` (`#tbu_portal_student_sidebar_links`, `#tbu_portal_lecturer_sidebar_links`).
   - Kế thừa `tbu_portal.portal_tbu_student_dashboard` (`#tbu_portal_student_cards`) & `tbu_portal.portal_tbu_lecturer_dashboard` (`#tbu_portal_lecturer_cards`).
   - Templates mới: `portal_tbu_student_grades`, `portal_tbu_lecturer_grades`, `portal_tbu_lecturer_grade_sheet` (form `POST` có `csrf_token`).

---

## 8. Kịch bản Kiểm thử Bắt buộc (Cho A4 — Gate R2)

Yêu cầu chạy thành công bằng `scripts/run_test.ps1` ở cả hai chế độ `install` và `upgrade`, **`0 failed, 0 error(s)`** và **`test count > 0`**, bao phủ toàn bộ 24 ca `ORACLE-01`..`ORACLE-24` trong `docs/DECISIONS.md`:

| Mã Test Case | Phạm vi & Nội dung kiểm thử | Đối chiếu Oracle / ADR |
|---|---|---|
| `TC-GRD-01` | **Phiên bản hóa Quy chế & 0 Hard-code (`resolve_policy`):** Tạo `QC-2021` (seed), `QC-STRICT` (`min_final_score=3.0`), `QC-ALT` (`20/30/50`, `A+ >= 9.0`, `retake_rule='latest'`). Kiểm tra khóa cũ vẫn resolve về `QC-2021`, khóa mới resolve về `QC-ALT`; kiểm tra validation phủ kín `[0, 10]` & `[0, 4]` & tổng trọng số `100%`; bất biến khi `archived`. | ADR-004, `ORACLE-11`, `ORACLE-16` |
| `TC-GRD-02` | **Làm tròn `Decimal` `ROUND_HALF_UP` & Biên thang điểm (`ORACLE-01`..`ORACLE-08`):** Kiểm tra chính xác 8 ca biên `8.15→8.2 (B+)`, `3.94→3.9 (F)`, `3.95→4.0 (D)`, `5.43→5.4 (D+)`, `5.45→5.5 (C)`, `6.85→6.9 (C+)`, `6.95→7.0 (B)`, `8.45→8.5 (A)`. | `ORACLE-01`..`ORACLE-08` |
| `TC-GRD-03` | **Các trường hợp đặc biệt (`ORACLE-09`..`ORACLE-12`, `ORACLE-16`):** Vắng thi CK (`is_absent=True` → `3.6 F`), Cấm thi (`is_banned=True` → cưỡng bức `0.0 F`), Điểm liệt CK (`QC-STRICT` `CK=2.5 < 3.0` → `5.5 / F / 0.0 / False`), Miễn/chuyển đổi (`is_exempt=True` → `M`, `score_10=False`, `score_4=False`, `is_passed=True`, `earned_credits +3`, `gpa_credits +0`), và `QC-ALT` (`A+`). | `ORACLE-09`..`ORACLE-12`, `ORACLE-16` |
| `TC-GRD-04` | **Nạp danh sách từ `tbu.enrollment` & Ràng buộc DB:** Kiểm tra `action_load_students()` chỉ nạp `state='enrolled'`, bảo toàn `credits_snapshot`, không nạp SV đã `dropped`; kiểm tra SQL constraints (`UNIQUE (section_id, revision)`, partial unique active sheet, `[0, 10]`). | `table_objects.py` |
| `TC-GRD-05` | **Vòng đời Tách quyền Nháp vs Công bố & Revision (`ORACLE-24`):** GV nhập/lưu/nộp `draft -> submitted`; Phòng Đào tạo trả về nháp `action_return_to_draft(reason)` → nộp lại → `approved` → `published`. Xác minh trước khi `published`, SV không có bản ghi `tbu.academic.record`; sau `published`, có `official revision=1`; tạo phiếu đính chính `adjustment` → công bố lại → `revision=2`, `rev1.state='superseded'`, `supersedes_id=rev1`. | `ORACLE-24`, ADR-002 |
| `TC-GRD-06` | **Học lại & Học cải thiện (`ORACLE-13`, `ORACLE-14`, `ORACLE-15`):** Học lại sau `F` đạt `B`; cải thiện `D -> B+` (chỉ tính 1 lần `3 TC` tích lũy); cải thiện thấp hơn `C -> D` chứng minh `QC-2021 (highest)` chọn `C (2.0)` còn `QC-ALT (latest)` chọn `D (1.0)`. | `ORACLE-13`..`ORACLE-15` |
| `TC-GRD-07` | **Tính GPA, CPA, Môn GDTC không tính GPA & Xếp loại (`ORACLE-17`..`ORACLE-20`):** GPA `3.125 → 3.13 (Khá)`, GDTC `exclude_from_gpa=True` không cộng vào mẫu số `gpa_credits`, CPA 2 kỳ có học lại `1.50 / 3.79 / CPA=3.55 (Giỏi)`, và 7 điểm biên xếp loại (`3.60..0.99`). | `ORACLE-17`..`ORACLE-20` |
| `TC-GRD-08` | **Cảnh báo Học vụ (`ORACLE-21`..`ORACLE-23`):** Rớt `11 TC > 10` (`warning_1`); GPA HK1 năm 1 `0.75 < 0.80`, HK2 `0.95 < 1.00`, CPA năm 1 `1.15 < 1.20` (`warning_1`); 2 kỳ cảnh báo liên tiếp nâng lên `warning_2` (`consecutive_warning_count=2`). | `ORACLE-21`..`ORACLE-23` |
| `TC-GRD-09` | **Xuất Bảng điểm PDF (`reportlab`) & XLSX (`xlsxwriter`):** Kiểm tra file PDF bắt đầu bằng `b'%PDF-'` và độ dài > 0; đọc lại file XLSX bằng `openpyxl.load_workbook` xác nhận đủ sheet `BangDiem`, `TongKetHocKy`, có điểm chính thức/GPA/CPA và **không** chứa điểm từ phiếu `draft`/`submitted`/`approved`. | Gate R2 Export |
| `TC-GRD-10` | **Ma trận Phân quyền 8 Profile (`.with_user()`):** Kiểm tra đầy đủ `academic_office`, `sys_admin`, `faculty_leader` (Khoa mình vs Khoa khác, kể cả lớp môn dùng chung), `lecturer` (chỉ sửa lớp mình khi `draft`, cấm `action_approve`/`action_publish`), `student` (0 quyền trên mọi model phiếu điểm nháp, chỉ đọc `tbu.student.term.summary` của chính mình), `accountant` (0 quyền), `base.group_user` thuần, `base.group_portal` thuần. | ADR-006, `tbu-security-matrix` |
| `TC-GRD-11` | **Portal `HttpCase` + CSRF + Chống IDOR & Lộ điểm nháp:** SV A xem `/my/tbu/student/grades`, tải `/my/tbu/student/transcript/pdf` & `/xlsx` (chỉ thấy điểm `official`, ẩn hoàn toàn điểm nháp; thử `?student_id=B` vẫn chỉ trả dữ liệu A hoặc `403`); GV khác / SV gọi `/my/tbu/lecturer/grades/<sheet_id>` nhận `403`; GV A `POST` `/save` & `/submit` thành công với CSRF và bị từ chối khi không có CSRF hoặc sau khi đã `submitted`; Kế toán gọi route Portal nhận `403`. | `tbu-security-matrix`, `ORACLE-24` |
| `TC-GRD-12` | **Kiểm thử View XML Odoo 20 & Chế độ `upgrade`:** Xác nhận toàn bộ view hợp lệ (`<list>`, không `<tree>`/`attrs`/`states`), không nới quyền `tbu_catalog`..`tbu_enrollment`, và toàn bộ suite chạy PASS ở cả `install` lẫn `upgrade`. | ADR-005, Gate R2 |
