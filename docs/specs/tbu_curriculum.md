# Đặc tả Kỹ thuật Module `tbu_curriculum` (P03 — Học phần & Chương trình Đào tạo TBU-UIS)

- **Mã hạng mục:** `P03` (`Release 1`)
- **Tên kỹ thuật module:** `tbu_curriculum`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_curriculum\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P02 (tbu_catalog)` — đã xác nhận `DONE` trong `docs/TASKS.md`
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/orm/decorators.py` (`@api.constrains`, `@api.ondelete(at_uninstall=False)`, `@api.depends`, `@api.model_create_multi`)
  - `server/odoo/orm/models.py` (`BaseModel._has_cycle()` thay cho `_check_recursion()` đã loại bỏ)
  - `server/odoo/orm/fields.py` (`recursive=True` cho field tính toán đệ quy trên cây khối kiến thức)
  - `server/odoo/orm/domains.py` (toán tử `'access'` trên field `Many2one` trong domain `ir.access`)
  - `server/odoo/addons/base/models/ir_access.py` & `server/odoo/addons/base/security/ir.access.csv` (chuẩn 6 cột `id,name,model_id,group_id/id,operation,domain`, kết hợp `Domain.OR` cho permissions và `Domain.AND` cho restrictions)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Không vòng phụ thuộc)

```mermaid
flowchart LR
  TB["tbu_base (P01 - DONE)"] --> TC["tbu_catalog (P02 - DONE)"]
  TC --> TK["tbu_curriculum (P03)"]
  TC --> TP["tbu_people (P04)"]
  TK --> TR["tbu_records (P05)"]
  TP --> TR
  TK --> TS["tbu_scheduling (P06)"]
  TP --> TS
  TR --> TE["tbu_enrollment (P07b)"]
```

- **`depends` trong `__manifest__.py`:** `['tbu_catalog']`
  - `tbu_catalog` cung cấp `tbu.catalog.entry` (AbstractModel chuẩn `code`, `name`, `active`, `_code_lower_uniq`, `_check_code_format`, `_compute_display_name`, `_rec_names_search`) cùng các thực thể nền tảng `tbu.faculty`, `tbu.department`, `tbu.major`, `tbu.cohort`, `tbu.semester` và trường phân quyền `res.users.tbu_faculty_ids`.
  - **Tuyệt đối KHÔNG** phụ thuộc `tbu_people`, `tbu_records`, `tbu_scheduling`, `tbu_portal`, `tbu_enrollment`, `tbu_grading`, `tbu_finance`, `hr`, `portal`, `mail`, `account`, hay bất kỳ module Enterprise nào.
- **`application` trong `__manifest__.py`:** `False`
  - Gắn chung dưới cây menu gốc `tbu_base.menu_tbu_root` (`TBU-UIS`).
- **Menu nhánh chính:** `menu_tbu_curriculum_root` (`name="Chương trình Đào tạo"`, `parent="tbu_base.menu_tbu_root"`, `sequence="30"` — tách biệt với `tbu_catalog` `sequence="20"`, `tbu_people` `sequence="40"`, và `tbu_base.menu_tbu_config` `sequence="90"`).

### 1.2. Phạm vi Chức năng của `tbu_curriculum`

Module quản lý 06 model nghiệp vụ cốt lõi và bộ API đọc chuẩn phục vụ tầng trên:

1. **Học phần (`tbu.course`):** Kế thừa `tbu.catalog.entry`; quản lý mã, tên tiếng Việt/tiếng Anh, Khoa quản lý, Bộ môn phụ trách, số tín chỉ, phân bổ tiết học (lý thuyết, thực hành, thí nghiệm/thảo luận), cờ học phần dùng chung toàn trường (`is_shared`).
2. **Điều kiện học phần (`tbu.course.prerequisite`):** Khai báo quan hệ `Tiên quyết` (`prerequisite`), `Học trước` (`previous`), `Song hành` (`corequisite`), ghi chú điều kiện đạt; kiểm tra đồ thị bằng thuật toán DFS/BFS **chặn tuyệt đối chu trình** trên các cạnh `prerequisite`/`previous` và cấm tự tham chiếu.
3. **Học phần tương đương / thay thế (`tbu.course.equivalence`):** Khai báo học phần thay thế một chiều hoặc hai chiều (`bidirectional`), khoảng thời gian hiệu lực (`effective_from`, `effective_to`), chống tự tham chiếu và chống trùng cặp.
4. **Khung Chương trình Đào tạo (`tbu.curriculum`):** Phiên bản hóa theo cặp Ngành (`major_id`) + Khóa (`cohort_id`) + `version`; gắn `faculty_id` (`related`, `store=True`) để cô lập quyền theo Khoa; vòng đời `draft -> approved -> archived`; **bất biến hoàn toàn sau khi phê duyệt**.
5. **Khối kiến thức / Nhóm tự chọn (`tbu.curriculum.group`):** Cấu trúc phân cấp cha-con (`parent_id`), phân loại `mandatory` / `elective`, định mức tín chỉ tối thiểu (`min_credits`), chống vòng lặp cây phân cấp.
6. **Chi tiết Học phần trong CTĐT (`tbu.curriculum.line`):** Gắn học phần vào khối kiến thức của CTĐT, học kỳ khuyến nghị (`recommended_semester`), cờ bắt buộc (`is_mandatory`), và **bảo toàn số tín chỉ tại thời điểm lập/duyệt (`credits_snapshot`)** để không bị biến đổi lịch sử nếu danh mục học phần thay đổi tín chỉ ở khóa sau.
7. **Public Read APIs (KHÔNG dùng `.sudo()`):** Cung cấp các hàm tra cứu chuẩn cho `P05 (tbu_records)` và `P07b (tbu_enrollment)` đọc cấu trúc CTĐT đã duyệt, điều kiện tiên quyết/học trước/song hành và danh sách học phần tương đương theo quyền của người gọi.

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`) & Quy tắc Không Hard-code (ADR-004)

- **KHÔNG** hard-code quy chế đào tạo: không gán cứng tổng số tín chỉ tốt nghiệp chuẩn (120/140/150), không gán cứng ngưỡng điểm qua môn (4.0/5.0/D/C), không gán cứng tỷ lệ giờ-tín chỉ hay giới hạn tín chỉ tối đa mỗi học kỳ.
- **KHÔNG** lưu hồ sơ sinh viên, lớp học phần, lịch giảng dạy, kết quả học tập, hay biểu phí (thuộc `P04`–`P09`).
- **KHÔNG** dùng `.sudo()` để vượt qua `ir.access` trong bất kỳ API hay logic nghiệp vụ nào.

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    tbu_faculty ||--o{ tbu_department : "faculty_id (restrict)"
    tbu_faculty ||--o{ tbu_major : "faculty_id (restrict)"
    tbu_faculty ||--o{ tbu_course : "faculty_id (restrict)"
    tbu_department |o--o{ tbu_course : "department_id (restrict)"

    tbu_course ||--o{ tbu_course_prerequisite : "course_id (restrict)"
    tbu_course ||--o{ tbu_course_prerequisite : "required_course_id (restrict)"
    tbu_course ||--o{ tbu_course_equivalence : "course_id (restrict)"
    tbu_course ||--o{ tbu_course_equivalence : "equivalent_course_id (restrict)"

    tbu_major ||--o{ tbu_curriculum : "major_id (restrict)"
    tbu_cohort ||--o{ tbu_curriculum : "cohort_id (restrict)"
    tbu_faculty ||--o{ tbu_curriculum : "faculty_id (stored from major)"
    tbu_semester |o--o{ tbu_curriculum : "effective_semester_id (restrict)"
    res_users |o--o{ tbu_curriculum : "approved_by_id / archived_by_id (restrict)"

    tbu_curriculum ||--o{ tbu_curriculum_group : "curriculum_id (cascade)"
    tbu_curriculum_group |o--o{ tbu_curriculum_group : "parent_id (restrict)"

    tbu_curriculum ||--o{ tbu_curriculum_line : "curriculum_id (cascade)"
    tbu_curriculum_group ||--o{ tbu_curriculum_line : "group_id (restrict)"
    tbu_course ||--o{ tbu_curriculum_line : "course_id (restrict)"
    tbu_faculty ||--o{ tbu_curriculum_line : "faculty_id (stored from curriculum)"

    tbu_course {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        varchar english_name
        int faculty_id FK "NOT NULL"
        int department_id FK
        float credits "NOT NULL, > 0"
        int theory_hours "NOT NULL, >= 0"
        int practice_hours "NOT NULL, >= 0"
        int lab_hours "NOT NULL, >= 0"
        int total_hours "store compute"
        boolean is_shared
        boolean active
    }

    tbu_course_prerequisite {
        int id PK
        int course_id FK "NOT NULL"
        int required_course_id FK "NOT NULL, <> course_id"
        varchar relation_type "NOT NULL"
        varchar min_grade_note
        varchar rule_param_code
        boolean active
    }

    tbu_course_equivalence {
        int id PK
        int course_id FK "NOT NULL"
        int equivalent_course_id FK "NOT NULL, <> course_id"
        boolean bidirectional
        date effective_from
        date effective_to
        varchar note
        boolean active
    }

    tbu_curriculum {
        int id PK
        varchar code "NOT NULL, UNIQUE LOWER"
        varchar name "NOT NULL"
        int major_id FK "NOT NULL"
        int cohort_id FK "NOT NULL"
        int faculty_id FK "stored from major"
        int version "NOT NULL, >= 1"
        float total_required_credits "NOT NULL, >= 0"
        int effective_semester_id FK
        varchar state "NOT NULL"
        int approved_by_id FK
        timestamp approved_at
        int archived_by_id FK
        timestamp archived_at
        boolean active
    }

    tbu_curriculum_group {
        int id PK
        int curriculum_id FK "NOT NULL, cascade"
        int parent_id FK "restrict"
        int faculty_id FK "stored from curriculum"
        varchar code "NOT NULL"
        varchar name "NOT NULL"
        varchar group_type "NOT NULL"
        float min_credits "NOT NULL, >= 0"
        float available_credits "store recursive compute"
        int sequence "NOT NULL"
    }

    tbu_curriculum_line {
        int id PK
        int curriculum_id FK "NOT NULL, cascade"
        int group_id FK "NOT NULL, restrict"
        int course_id FK "NOT NULL, restrict"
        int faculty_id FK "stored from curriculum"
        int recommended_semester "NOT NULL, >= 1"
        boolean is_mandatory
        float credits_snapshot "NOT NULL, > 0"
        int sequence "NOT NULL"
    }
```

---

## 3. Data Dictionary

> **Quy ước chung kế thừa từ `tbu.catalog.entry` (`tbu_catalog`):**
> - Các model kế thừa `_inherit = 'tbu.catalog.entry'` (`tbu.course`, `tbu.curriculum`) tự động kế thừa `code`, `name`, `active`, `_code_lower_uniq`, `_check_code_format` (regex `[A-Za-z0-9_.-]+`), `_compute_display_name` (`[code] name`), và `_rec_names_search = ['code', 'name']`.
> - Khi dùng phép so sánh số thực tín chỉ trong Python, bắt buộc dùng `odoo.tools.float_compare(..., precision_digits=2)` để tránh sai số dấu phẩy động.

### 3.1. Model `tbu.course` (Học phần)

- **Bảng:** `tbu_course` | **`_inherit`:** `'tbu.catalog.entry'` | **`_description`:** `Học phần` | **`_rec_name`:** `'name'` | **`_rec_names_search`:** `['code', 'name', 'english_name']` | **`_order`:** `'code asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` *(kế thừa)* | `True` | `True` | — | — | `trim=True` | Mã học phần (vd `IT101`, `MAT1001`) |
| `name` | `fields.Char` *(kế thừa)* | `True` | `False` | — | — | `trim=True` | Tên học phần tiếng Việt |
| `english_name` | `fields.Char` | `False` | `False` | — | `False` | `trim=True` | Tên học phần tiếng Anh (in bảng điểm song ngữ) |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `True` | `True` | `'restrict'` | — | — | Khoa quản lý học phần |
| `department_id` | `fields.Many2one('tbu.department')` | `False` | `True` | `'restrict'` | `False` | `domain="[('faculty_id', '=', faculty_id)]"` | Bộ môn phụ trách chuyên môn |
| `credits` | `fields.Float` | `True` | `False` | — | `0.0` | `digits=(5, 2)` | Số tín chỉ học phần (bắt buộc nhập `> 0`) |
| `theory_hours` | `fields.Integer` | `True` | `False` | — | `0` | — | Số tiết lý thuyết (`>= 0`) |
| `practice_hours` | `fields.Integer` | `True` | `False` | — | `0` | — | Số tiết thực hành (`>= 0`) |
| `lab_hours` | `fields.Integer` | `True` | `False` | — | `0` | — | Số tiết thí nghiệm / thảo luận (`>= 0`) |
| `total_hours` | `fields.Integer` | `False` | `False` | — | — | `compute='_compute_total_hours'`, `store=True` | Tổng số tiết = `theory_hours + practice_hours + lab_hours` |
| `is_shared` | `fields.Boolean` | `False` | `True` | — | `False` | — | Cờ học phần dùng chung toàn trường / đại cương (cho phép các Khoa khác đọc và sử dụng trong CTĐT) |
| `description` | `fields.Text` | `False` | `False` | — | `False` | — | Đề cương tóm tắt / ghi chú |
| `active` | `fields.Boolean` *(kế thừa)* | `False` | `True` | — | `True` | — | Cờ lưu trữ học phần |
| `prerequisite_ids` | `fields.One2many('tbu.course.prerequisite', 'course_id')` | `False` | — | — | — | — | Danh sách điều kiện để học học phần này |
| `required_for_ids` | `fields.One2many('tbu.course.prerequisite', 'required_course_id')` | `False` | — | — | — | — | Danh sách học phần lấy học phần này làm điều kiện |
| `equivalence_ids` | `fields.One2many('tbu.course.equivalence', 'course_id')` | `False` | — | — | — | — | Danh sách học phần tương đương thay thế cho học phần này |
| `equivalent_to_ids` | `fields.One2many('tbu.course.equivalence', 'equivalent_course_id')` | `False` | — | — | — | — | Danh sách học phần mà học phần này có thể thay thế |
| `curriculum_line_ids` | `fields.One2many('tbu.curriculum.line', 'course_id')` | `False` | — | — | — | — | Danh sách dòng CTĐT có sử dụng học phần này |

### 3.2. Model `tbu.course.prerequisite` (Điều kiện học phần)

- **Bảng:** `tbu_course_prerequisite` | **`_description`:** `Điều kiện học phần` | **`_rec_name`:** `'display_name'` | **`_order`:** `'course_id asc, relation_type asc, required_course_id asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `course_id` | `fields.Many2one('tbu.course')` | `True` | `True` | `'restrict'` | — | — | Học phần đích (học phần cần kiểm tra điều kiện) |
| `required_course_id` | `fields.Many2one('tbu.course')` | `True` | `True` | `'restrict'` | — | `domain="[('id', '!=', course_id)]"` | Học phần điều kiện bắt buộc |
| `relation_type` | `fields.Selection` | `True` | `True` | — | `'prerequisite'` | `[('prerequisite','Tiên quyết'), ('previous','Học trước'), ('corequisite','Song hành')]` | Loại quan hệ học phần |
| `min_grade_note` | `fields.Char` | `False` | `False` | — | `False` | `trim=True` | Ghi chú mô tả mức đạt yêu cầu (vd "Đạt theo quy chế") |
| `rule_param_code` | `fields.Char` | `False` | `False` | — | `False` | `trim=True` | Mã tham chiếu tùy chọn tới `tbu.system.parameter.code` nếu quy chế quy định ngưỡng riêng |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ hiệu lực của quy tắc điều kiện |
| `display_name` | `fields.Char` *(BaseModel)* | `False` | `False` | — | — | `compute='_compute_display_name'` | Hiển thị dạng `[course.code] <- [relation_type] [required_course.code]` |

### 3.3. Model `tbu.course.equivalence` (Học phần tương đương / thay thế)

- **Bảng:** `tbu_course_equivalence` | **`_description`:** `Học phần tương đương / thay thế` | **`_rec_name`:** `'display_name'` | **`_order`:** `'course_id asc, equivalent_course_id asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `course_id` | `fields.Many2one('tbu.course')` | `True` | `True` | `'restrict'` | — | — | Học phần gốc trong CTĐT |
| `equivalent_course_id` | `fields.Many2one('tbu.course')` | `True` | `True` | `'restrict'` | — | `domain="[('id', '!=', course_id)]"` | Học phần tương đương / thay thế |
| `bidirectional` | `fields.Boolean` | `False` | `False` | — | `True` | — | Nếu `True`: hai học phần thay thế lẫn nhau; nếu `False`: chỉ `equivalent_course_id` thay thế cho `course_id` |
| `effective_from` | `fields.Date` | `False` | `True` | — | `False` | — | Ngày bắt đầu hiệu lực (để trống = không giới hạn đầu) |
| `effective_to` | `fields.Date` | `False` | `True` | — | `False` | — | Ngày kết thúc hiệu lực (để trống = vô thời hạn) |
| `note` | `fields.Char` | `False` | `False` | — | `False` | `trim=True` | Số quyết định / ghi chú chuyển đổi tương đương |
| `active` | `fields.Boolean` | `False` | `True` | — | `True` | — | Cờ hiệu lực của quy tắc tương đương |
| `display_name` | `fields.Char` *(BaseModel)* | `False` | `False` | — | — | `compute='_compute_display_name'` | Hiển thị dạng `[course.code] <-> [equivalent.code]` (hoặc `<-`) |

### 3.4. Model `tbu.curriculum` (Chương trình Đào tạo)

- **Bảng:** `tbu_curriculum` | **`_inherit`:** `'tbu.catalog.entry'` | **`_description`:** `Chương trình đào tạo` | **`_rec_name`:** `'name'` | **`_order`:** `'cohort_id desc, major_id asc, version desc, id desc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `code` | `fields.Char` *(kế thừa)* | `True` | `True` | — | — | `trim=True` | Mã CTĐT duy nhất (vd `CTDT-CNTT-K65-V1`) |
| `name` | `fields.Char` *(kế thừa)* | `True` | `False` | — | — | `trim=True` | Tên CTĐT (vd `CTĐT Kỹ thuật phần mềm K65 (v1)`) |
| `major_id` | `fields.Many2one('tbu.major')` | `True` | `True` | `'restrict'` | — | — | Ngành đào tạo |
| `cohort_id` | `fields.Many2one('tbu.cohort')` | `True` | `True` | `'restrict'` | — | — | Khóa tuyển sinh áp dụng |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | — | — | `related='major_id.faculty_id'`, `store=True`, `readonly=True` | Khoa quản lý (đồng bộ từ Ngành phục vụ cô lập SQL theo Khoa) |
| `version` | `fields.Integer` | `True` | `False` | — | `1` | — | Số phiên bản CTĐT cho cặp `(major_id, cohort_id)` (`>= 1`) |
| `total_required_credits` | `fields.Float` | `True` | `False` | — | `0.0` | `digits=(6, 2)` | Tổng số tín chỉ tối thiểu yêu cầu tích lũy (`>= 0`, không hard-code) |
| `effective_semester_id` | `fields.Many2one('tbu.semester')` | `False` | `True` | `'restrict'` | `False` | — | Học kỳ bắt đầu áp dụng phiên bản này |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('approved','Đã phê duyệt'), ('archived','Đã lưu trữ')]`, `copy=False` | Trạng thái vòng đời CTĐT |
| `approved_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False` | Người phê duyệt CTĐT |
| `approved_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False` | Thời điểm phê duyệt |
| `archived_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False` | Người chuyển lưu trữ phiên bản |
| `archived_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False` | Thời điểm chuyển lưu trữ |
| `note` | `fields.Text` | `False` | `False` | — | `False` | — | Số quyết định ban hành / ghi chú |
| `active` | `fields.Boolean` *(kế thừa)* | `False` | `True` | — | `True` | — | Cờ lưu trữ kỹ thuật |
| `group_ids` | `fields.One2many('tbu.curriculum.group', 'curriculum_id')` | `False` | — | — | — | — | Các khối kiến thức thuộc CTĐT |
| `line_ids` | `fields.One2many('tbu.curriculum.line', 'curriculum_id')` | `False` | — | — | — | — | Toàn bộ chi tiết học phần thuộc CTĐT |
| `total_available_credits` | `fields.Float` | `False` | `False` | — | — | `compute='_compute_credit_totals'`, `store=True`, `digits=(6, 2)` | Tổng tín chỉ của tất cả học phần khai báo trong `line_ids` |
| `total_mandatory_credits` | `fields.Float` | `False` | `False` | — | — | `compute='_compute_credit_totals'`, `store=True`, `digits=(6, 2)` | Tổng tín chỉ các dòng học phần bắt buộc (`is_mandatory=True`) |
| `total_group_min_credits` | `fields.Float` | `False` | `False` | — | — | `compute='_compute_credit_totals'`, `store=True`, `digits=(6, 2)` | Tổng `min_credits` của các khối kiến thức cấp gốc (`parent_id=False`) |

### 3.5. Model `tbu.curriculum.group` (Khối kiến thức trong CTĐT)

- **Bảng:** `tbu_curriculum_group` | **`_description`:** `Khối kiến thức trong CTĐT` | **`_rec_name`:** `'name'` | **`_parent_name`:** `'parent_id'` | **`_order`:** `'curriculum_id asc, sequence asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `curriculum_id` | `fields.Many2one('tbu.curriculum')` | `True` | `True` | `'cascade'` | — | — | CTĐT sở hữu khối kiến thức |
| `parent_id` | `fields.Many2one('tbu.curriculum.group')` | `False` | `True` | `'restrict'` | `False` | `domain="[('curriculum_id', '=', curriculum_id), ('id', '!=', id)]"` | Khối kiến thức cha (cùng CTĐT) |
| `child_ids` | `fields.One2many('tbu.curriculum.group', 'parent_id')` | `False` | — | — | — | — | Các khối kiến thức con |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | — | — | `related='curriculum_id.faculty_id'`, `store=True`, `readonly=True` | Khoa quản lý (đồng bộ từ CTĐT phục vụ `ir.access`) |
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã khối trong CTĐT (vd `DAI_CUONG`, `TC_CNPM`) |
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên khối kiến thức |
| `group_type` | `fields.Selection` | `True` | `True` | — | `'mandatory'` | `[('mandatory','Bắt buộc'), ('elective','Tự chọn')]` | Loại khối kiến thức |
| `min_credits` | `fields.Float` | `True` | `False` | — | `0.0` | `digits=(6, 2)` | Số tín chỉ tối thiểu sinh viên phải tích lũy ở khối này (`>= 0`) |
| `sequence` | `fields.Integer` | `True` | `False` | — | `10` | — | Thứ tự hiển thị (`>= 0`) |
| `line_ids` | `fields.One2many('tbu.curriculum.line', 'group_id')` | `False` | — | — | — | — | Danh sách học phần gắn trực tiếp vào khối này |
| `available_credits` | `fields.Float` | `False` | `False` | — | — | `compute='_compute_group_credits'`, `store=True`, `recursive=True`, `digits=(6, 2)` | Tổng `credits_snapshot` trực tiếp + `child_ids.available_credits` (bắt buộc khai báo `recursive=True` theo `server/odoo/orm/fields.py`) |
| `mandatory_credits` | `fields.Float` | `False` | `False` | — | — | `compute='_compute_group_credits'`, `store=True`, `recursive=True`, `digits=(6, 2)` | Tổng `credits_snapshot` các học phần `is_mandatory=True` trực tiếp + các khối con (`recursive=True`) |

### 3.6. Model `tbu.curriculum.line` (Chi tiết học phần trong CTĐT)

- **Bảng:** `tbu_curriculum_line` | **`_description`:** `Chi tiết học phần trong CTĐT` | **`_rec_name`:** `'display_name'` | **`_order`:** `'curriculum_id asc, recommended_semester asc, sequence asc, id asc'`

| Field | Kiểu Odoo | `required` | `index` | `ondelete` | `default` | Thuộc tính / Compute | Mô tả |
|---|---|---|---|---|---|---|---|
| `curriculum_id` | `fields.Many2one('tbu.curriculum')` | `True` | `True` | `'cascade'` | — | — | CTĐT chủ quản |
| `group_id` | `fields.Many2one('tbu.curriculum.group')` | `True` | `True` | `'restrict'` | — | `domain="[('curriculum_id', '=', curriculum_id)]"` | Khối kiến thức chứa học phần (cùng CTĐT) |
| `course_id` | `fields.Many2one('tbu.course')` | `True` | `True` | `'restrict'` | — | — | Học phần trong CTĐT |
| `faculty_id` | `fields.Many2one('tbu.faculty')` | `False` | `True` | — | — | `related='curriculum_id.faculty_id'`, `store=True`, `readonly=True` | Khoa quản lý (đồng bộ từ CTĐT phục vụ `ir.access`) |
| `recommended_semester` | `fields.Integer` | `True` | `True` | — | `1` | — | Học kỳ khuyến nghị học trong khóa (`>= 1`) |
| `is_mandatory` | `fields.Boolean` | `False` | `True` | — | `True` | — | Học phần bắt buộc hay tự chọn |
| `credits_snapshot` | `fields.Float` | `True` | `False` | — | `0.0` | `digits=(5, 2)` | Số tín chỉ cố định của học phần trong phiên bản CTĐT này (`> 0`; tự điền từ `course_id.credits` khi tạo/đổi học phần ở trạng thái `draft`, bất biến sau khi duyệt) |
| `course_credits` | `fields.Float` | `False` | `False` | — | — | `related='course_id.credits'`, `readonly=True`, `digits=(5, 2)` | Số tín chỉ hiện hành trên danh mục học phần (chỉ để đối chiếu) |
| `sequence` | `fields.Integer` | `True` | `False` | — | `10` | — | Thứ tự sắp xếp trong khối / học kỳ (`>= 0`) |
| `note` | `fields.Char` | `False` | `False` | — | `False` | `trim=True` | Ghi chú triển khai học phần |

### 3.7. API Đọc Chuẩn cho `P05 (tbu_records)` & `P07b (tbu_enrollment)` (Không `.sudo()`)

Tất cả phương thức công khai dưới đây chạy dưới quyền `self.env.user` của người gọi (tuyệt đối không gọi `.sudo()`):

1. **`tbu.curriculum.get_approved_curriculum(major_id, cohort_id)`** (`@api.model`):
   - Tìm và trả về bản ghi `tbu.curriculum` duy nhất có `major_id`, `cohort_id`, `state == 'approved'`, `active == True` (hoặc recordset rỗng nếu chưa có).
2. **`tbu.curriculum.get_curriculum_structure()`** (`self.ensure_one()`):
   - Trả về dictionary chuẩn cấu trúc CTĐT gồm metadata (`id`, `code`, `name`, `major_id`, `cohort_id`, `version`, `state`, `total_required_credits`), danh sách `groups` (kèm `parent_id`, `group_type`, `min_credits`, `available_credits`), và danh sách `lines` (kèm `course_id`, `course_code`, `course_name`, `group_id`, `recommended_semester`, `is_mandatory`, `credits_snapshot`).
3. **`tbu.curriculum.contains_course(course_id, include_equivalents=True, target_date=None)`** (`self.ensure_one()`):
   - Kiểm tra `course_id` có thuộc `line_ids` của CTĐT không; nếu `include_equivalents=True`, kiểm tra thêm các học phần tương đương hiệu lực tại `target_date` qua `get_equivalent_courses()`. Trả về dictionary `{'matched': bool, 'line_id': int|False, 'matched_course_id': int|False, 'credits_snapshot': float, 'is_equivalence': bool}`.
4. **`tbu.course.get_course_conditions(relation_types=None)`** (`self.ensure_one()`):
   - Truy vấn `tbu.course.prerequisite` có `course_id = self.id`, `active = True` (lọc theo `relation_types` nếu truyền vào). Trả về dictionary phân loại theo 3 khóa `'prerequisite'`, `'previous'`, `'corequisite'` (mỗi phần tử chứa `rule_id`, `required_course_id`, `required_course_code`, `required_course_name`, `min_grade_note`, `rule_param_code`).
5. **`tbu.course.get_equivalent_courses(target_date=None)`** (`self.ensure_one()`):
   - Xác định ngày kiểm tra `check_date = fields.Date.to_date(target_date) if target_date else fields.Date.context_today(self)`.
   - Tìm các bản ghi `tbu.course.equivalence` đang `active = True` và thỏa hiệu lực ngày (`(effective_from == False or effective_from <= check_date)` và `(effective_to == False or effective_to >= check_date)`):
     - Chiều thuận: `course_id = self.id` -> lấy `equivalent_course_id`.
     - Chiều nghịch: `equivalent_course_id = self.id` và `bidirectional = True` -> lấy `course_id`.
   - Trả về recordset `tbu.course` các học phần có thể thay thế cho `self` (không gồm `self`, chỉ giữ học phần `active = True`).
6. **`tbu.course.get_prerequisite_closure(relation_types=('prerequisite', 'previous'))`** (`self.ensure_one()`):
   - Duyệt BFS/DFS trả về recordset `tbu.course` chứa toàn bộ học phần điều kiện bắc cầu của `self`.

---

## 4. Ràng buộc Dữ liệu & Logic Kiểm tra

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)

Tuân thủ Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` — tên bắt đầu bằng `_` và **không** kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Loại (`table_objects.py`) | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|---|
| `tbu.course` | `_code_lower_uniq` *(kế thừa)* | `models.UniqueIndex` | `'(LOWER(code))'` | `'Mã đã tồn tại (không phân biệt chữ hoa/thường).'` |
| `tbu.course` | `_credits_positive` | `models.Constraint` | `'CHECK (credits > 0)'` | `'Số tín chỉ của học phần phải lớn hơn 0.'` |
| `tbu.course` | `_hours_non_negative` | `models.Constraint` | `'CHECK (theory_hours >= 0 AND practice_hours >= 0 AND lab_hours >= 0)'` | `'Số tiết học phần không được âm.'` |
| `tbu.course.prerequisite` | `_self_reference_check` | `models.Constraint` | `'CHECK (course_id <> required_course_id)'` | `'Học phần không thể tự tham chiếu chính mình làm điều kiện.'` |
| `tbu.course.prerequisite` | `_pair_active_uniq` | `models.UniqueIndex` | `'(course_id, required_course_id) WHERE active IS TRUE'` | `'Quan hệ điều kiện giữa hai học phần này đã tồn tại.'` |
| `tbu.course.equivalence` | `_self_equivalence_check` | `models.Constraint` | `'CHECK (course_id <> equivalent_course_id)'` | `'Không thể khai báo học phần tương đương với chính nó.'` |
| `tbu.course.equivalence` | `_effective_date_check` | `models.Constraint` | `'CHECK (effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from)'` | `'Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu hiệu lực.'` |
| `tbu.course.equivalence` | `_directed_pair_active_uniq` | `models.UniqueIndex` | `'(course_id, equivalent_course_id) WHERE active IS TRUE'` | `'Cặp học phần tương đương đang áp dụng này đã tồn tại.'` |
| `tbu.curriculum` | `_code_lower_uniq` *(kế thừa)* | `models.UniqueIndex` | `'(LOWER(code))'` | `'Mã đã tồn tại (không phân biệt chữ hoa/thường).'` |
| `tbu.curriculum` | `_major_cohort_version_uniq` | `models.Constraint` | `'UNIQUE (major_id, cohort_id, version)'` | `'Phiên bản Chương trình đào tạo cho Ngành và Khóa này đã tồn tại.'` |
| `tbu.curriculum` | `_major_cohort_approved_uniq` | `models.UniqueIndex` | `"(major_id, cohort_id) WHERE state = 'approved'"` | `'Mỗi Ngành và Khóa chỉ được phép có tối đa một Chương trình đào tạo đang ở trạng thái Đã phê duyệt.'` |
| `tbu.curriculum` | `_version_positive` | `models.Constraint` | `'CHECK (version >= 1)'` | `'Số phiên bản Chương trình đào tạo phải lớn hơn hoặc bằng 1.'` |
| `tbu.curriculum` | `_total_required_credits_non_negative` | `models.Constraint` | `'CHECK (total_required_credits >= 0)'` | `'Tổng số tín chỉ yêu cầu không được âm.'` |
| `tbu.curriculum` | `_lookup_idx` | `models.Index` | `'(major_id, cohort_id, state, active)'` | *(Index tối ưu tra cứu CTĐT theo Ngành/Khóa)* |
| `tbu.curriculum.group` | `_curriculum_code_lower_uniq` | `models.UniqueIndex` | `'(curriculum_id, LOWER(code))'` | `'Mã khối kiến thức đã tồn tại trong Chương trình đào tạo này.'` |
| `tbu.curriculum.group` | `_min_credits_non_negative` | `models.Constraint` | `'CHECK (min_credits >= 0)'` | `'Số tín chỉ tối thiểu của khối kiến thức không được âm.'` |
| `tbu.curriculum.group` | `_sequence_non_negative` | `models.Constraint` | `'CHECK (sequence >= 0)'` | `'Thứ tự khối kiến thức không được âm.'` |
| `tbu.curriculum.line` | `_curriculum_course_uniq` | `models.Constraint` | `'UNIQUE (curriculum_id, course_id)'` | `'Mỗi học phần chỉ được xuất hiện một lần trong cùng một Chương trình đào tạo.'` |
| `tbu.curriculum.line` | `_credits_snapshot_positive` | `models.Constraint` | `'CHECK (credits_snapshot > 0)'` | `'Số tín chỉ học phần trong Chương trình đào tạo phải lớn hơn 0.'` |
| `tbu.curriculum.line` | `_recommended_semester_positive` | `models.Constraint` | `'CHECK (recommended_semester >= 1)'` | `'Học kỳ khuyến nghị phải lớn hơn hoặc bằng 1.'` |
| `tbu.curriculum.line` | `_sequence_non_negative` | `models.Constraint` | `'CHECK (sequence >= 0)'` | `'Thứ tự hiển thị không được âm.'` |

### 4.2. Ràng buộc mức ORM (`@api.constrains`) & Thuật toán Đồ thị

1. **Chuẩn định dạng `code`:**
   - `tbu.course` và `tbu.curriculum` kế thừa kiểm tra `^[A-Za-z0-9_.-]+$` từ `tbu.catalog.entry`.
   - `tbu.curriculum.group`: `@api.constrains('code')` kiểm tra khớp `^[A-Za-z0-9_.-]+$`.
2. **Đồng nhất Khoa – Bộ môn trên `tbu.course`:**
   - `@api.constrains('faculty_id', 'department_id')`: nếu `department_id` được gán thì bắt buộc `department_id.faculty_id == faculty_id`, sai lệch -> `ValidationError`.
3. **Thuật toán DFS/BFS Chống Chu trình Đồ thị trên `tbu.course.prerequisite`:**
   - `@api.constrains('course_id', 'required_course_id', 'relation_type', 'active')`:
     - Kiểm tra `rec.course_id != rec.required_course_id` -> nếu trùng raise `ValidationError`.
     - Chỉ kiểm tra chu trình khi `rec.active` và `rec.relation_type in ('prerequisite', 'previous')`:
       - Xây dựng đồ thị có hướng từ toàn bộ các bản ghi `tbu.course.prerequisite` có `active = True` và `relation_type in ('prerequisite', 'previous')` (dùng `search_fetch` hoặc `search_read` các cặp `(course_id, required_course_id)` để không bị sót khi tạo hàng loạt trong 1 transaction).
       - Cạnh có hướng: `u -> v` nghĩa là học phần `u` yêu cầu `v` (`prerequisite` hoặc `previous`).
       - Chạy BFS/DFS lặp (dùng `collections.deque` hoặc stack, giữ tập `visited` để độ phức tạp $O(V + E)$ và tránh tràn đệ quy Python) bắt đầu từ `start = rec.required_course_id.id`:
         - Nếu tới được `target = rec.course_id.id`, chứng tỏ thêm cạnh `course_id -> required_course_id` tạo thành chu trình `course_id -> required_course_id -> ... -> course_id` -> raise `ValidationError("Phát hiện chu trình điều kiện học phần (tiên quyết/học trước): ...")` (kèm chuỗi mã học phần trên đường đi chu trình).
     - Lưu ý: quan hệ `corequisite` (song hành) được phép đối xứng hai chiều `A <-> B` (ví dụ Lý thuyết <-> Thực hành) miễn là `course_id != required_course_id`.
4. **Chống trùng cặp & chồng lấn đối xứng trên `tbu.course.equivalence`:**
   - `@api.constrains('course_id', 'equivalent_course_id', 'bidirectional', 'effective_from', 'effective_to', 'active')`:
     - Kiểm tra `course_id != equivalent_course_id` và `effective_to >= effective_from` (nếu có cả hai).
     - Nếu `rec.active`: tìm các bản ghi `active=True` khác (`id != rec.id`) có cặp đảo ngược `(course_id = rec.equivalent_course_id.id, equivalent_course_id = rec.course_id.id)`:
       - Nếu `rec.bidirectional` hoặc `other.bidirectional` là `True` VÀ khoảng hiệu lực `[effective_from, effective_to]` giao nhau (coi `False` là vô cực $-\infty$ / $+\infty$) -> raise `ValidationError("Đã tồn tại khai báo tương đương hai chiều hoặc chồng lấn hiệu lực cho cặp học phần này.")`.
5. **Chống vòng lặp cây Khối kiến thức (`tbu.curriculum.group`):**
   - `@api.constrains('parent_id', 'curriculum_id')`:
     - Kiểm tra `if self._has_cycle(): raise ValidationError(...)` (dùng `_has_cycle()` chuẩn Odoo 20.0 tại `server/odoo/orm/models.py`, không dùng `_check_recursion()`).
     - Nếu `rec.parent_id` được chọn, bắt buộc `rec.parent_id.curriculum_id == rec.curriculum_id` -> nếu khác CTĐT raise `ValidationError`.
   - `@api.constrains('curriculum_id')`: nếu nhóm đã có `line_ids` hoặc `child_ids`, cấm đổi `curriculum_id` sang CTĐT khác.
6. **Đồng nhất `group_id` & Auto-snapshot `credits_snapshot` trên `tbu.curriculum.line`:**
   - `@api.constrains('curriculum_id', 'group_id')`: bắt buộc `rec.group_id.curriculum_id == rec.curriculum_id` -> sai lệch raise `ValidationError`.
   - `@api.onchange('course_id')`: cập nhật `credits_snapshot = course_id.credits` khi `curriculum_id.state == 'draft'`.
   - Trong `create(vals_list)`: nếu `credits_snapshot` không được truyền (hoặc `<= 0`) và có `course_id`, tự động lấy `course.credits` gán vào `credits_snapshot`.
   - Trong `write(vals)`: nếu đổi `course_id` khi `curriculum_id.state == 'draft'` mà không truyền `credits_snapshot` mới, tự động đồng bộ `credits_snapshot = new_course.credits`.
7. **Kiểm tra Nhất quán Tổng Tín chỉ trên `tbu.curriculum` (khi phê duyệt hoặc ở trạng thái `approved`):**
   - Khi gọi `action_approve()` và trong `@api.constrains('state', 'total_required_credits', 'group_ids', 'line_ids')` khi `rec.state == 'approved'`:
     - `float_compare(rec.total_required_credits, 0.0, precision_digits=2) > 0`
     - `bool(rec.line_ids)` (CTĐT không được rỗng)
     - `float_compare(rec.total_available_credits, rec.total_required_credits, precision_digits=2) >= 0` (tổng tín chỉ khả dụng không nhỏ hơn số tín chỉ yêu cầu)
     - `float_compare(rec.total_mandatory_credits, rec.total_required_credits, precision_digits=2) <= 0` (tổng tín chỉ bắt buộc không vượt quá tổng tín chỉ yêu cầu)
     - `float_compare(rec.total_group_min_credits, rec.total_required_credits, precision_digits=2) <= 0` (tổng định mức `min_credits` của các khối gốc không vượt quá tổng tín chỉ yêu cầu)
     - Với **mỗi** khối `grp` trong `rec.group_ids`: `float_compare(grp.available_credits, grp.min_credits, precision_digits=2) >= 0` (mỗi khối phải có đủ học phần khả dụng để đạt được `min_credits` của khối đó).

### 4.3. Quy tắc Bất biến (`approved`/`archived`) & Bảo vệ `unlink` (`@api.ondelete`)

1. **Bất biến trên `tbu.curriculum`:**
   - Khi `rec.state == 'archived'`: cấm **mọi** thao tác `write()` (kể cả sửa `name`, `note`, `active`, `state`) -> `UserError("Chương trình đào tạo đã lưu trữ và bất biến, không thể chỉnh sửa.")`.
   - Khi `rec.state == 'approved'`: cấm `write()` mọi trường; duy nhất thao tác hợp lệ là chuyển sang `'archived'` thông qua `action_archive_version()` (dùng context cờ nội bộ `_tbu_allow_archive_version=True`). Cố tình gọi `write({'state': ...})` hoặc sửa bất kỳ trường nào trực tiếp -> `UserError("Chương trình đào tạo đã phê duyệt là bất biến. Hãy tạo phiên bản mới nếu cần điều chỉnh.")`.
   - Khi `rec.state == 'draft'`: chặn gán trực tiếp `state = 'approved'` hoặc `state = 'archived'` qua `write()` nếu không đi qua `action_approve()` (cờ `_tbu_allow_approve=True`).
2. **Bất biến lan truyền xuống `tbu.curriculum.group` & `tbu.curriculum.line`:**
   - `create(vals_list)`: kiểm tra mọi `curriculum_id` trong `vals_list` (và `group_id.curriculum_id` nếu có) phải có `state == 'draft'`; nếu `approved` hoặc `archived` -> `UserError`.
   - `write(vals)`: kiểm tra mọi bản ghi hiện tại có `rec.curriculum_id.state == 'draft'`; nếu đổi `curriculum_id` hoặc `group_id`, đích mới cũng phải có `state == 'draft'`; vi phạm -> `UserError`.
   - `unlink()` & `@api.ondelete(at_uninstall=False)`: cấm xóa nhóm/dòng thuộc CTĐT có `state != 'draft'` -> `UserError`.
3. **Bảo vệ xóa (`@api.ondelete(at_uninstall=False)`) & Xử lý xóa CTĐT Nháp:**
   - `tbu.course`: cấm `unlink()` nếu tồn tại liên kết trong `curriculum_line_ids`, `prerequisite_ids`, `required_for_ids`, `equivalence_ids`, hoặc `equivalent_to_ids` (kiểm tra với `active_test=False`) -> `UserError("Học phần đang được tham chiếu. Hãy lưu trữ (active=False) thay vì xóa.")`.
   - `tbu.curriculum.group`: cấm `unlink()` trực tiếp nếu còn `child_ids` hoặc `line_ids` (khi không nằm trong context xóa toàn bộ CTĐT nháp `_tbu_deleting_draft_curriculum=True`).
   - `tbu.curriculum`: `@api.ondelete(at_uninstall=False)` cấm `unlink()` nếu `state != 'draft'` -> `UserError`. Khi `unlink()` một CTĐT `draft` hợp lệ, phương thức `unlink()` chủ động xóa `line_ids` trước, sau đó xóa `group_ids` từ tầng lá lên tầng gốc (children trước parents) trước khi gọi `super().unlink()` nhằm tránh lỗi khóa ngoại PostgreSQL `ON DELETE RESTRICT` trên `tbu_curriculum_line.group_id` và `tbu_curriculum_group.parent_id`.

---

## 5. State Machine / Vòng đời

### 5.1. Vòng đời Chương trình Đào tạo (`tbu.curriculum`)

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo mới / action_create_new_version()
    draft --> approved : action_approve()\n[Phòng Đào tạo]
    approved --> archived : action_archive_version()\n[Phòng Đào tạo]
    approved --> draft : action_create_new_version()\n(Sinh bản ghi mới v+1)
    archived --> draft : action_create_new_version()\n(Sinh bản ghi mới v+1)
    archived --> [*] : Bất biến vĩnh viễn (Không xóa / Không sửa)
```

| Chuyển trạng thái | Phương thức | Điều kiện tiên quyết | Tác vụ phụ & Ghi chú | Nhóm quyền |
|---|---|---|---|---|
| `draft -> approved` | `action_approve()` | `state == 'draft'`, `active == True`; thỏa toàn bộ ràng buộc tín chỉ mục 4.2.7; chưa có bản `approved` nào khác cùng `(major_id, cohort_id)` | Đặt `state = 'approved'`, ghi `approved_by_id`, `approved_at`; khóa bất biến CTĐT và toàn bộ khối/dòng | `group_tbu_academic_office` |
| `approved -> archived` | `action_archive_version()` | `state == 'approved'` | Đặt `state = 'archived'`, ghi `archived_by_id`, `archived_at`; giải phóng khe `approved` của `(major_id, cohort_id)` cho phiên bản mới | `group_tbu_academic_office` |
| `(Sinh phiên bản mới)` | `action_create_new_version()` | `state in ('approved', 'archived')` | Nhân bản thành bản ghi mới `state = 'draft'`, `version = max(version) + 1`, cấp `code` mới không trùng, sao chép toàn bộ cây `group_ids` (ánh xạ lại `parent_id`) và `line_ids` (ánh xạ lại `group_id`) | `group_tbu_academic_office` |

> **Lưu ý tên phương thức:** Sử dụng `action_archive_version()` thay vì ghi đè `action_archive()` của `models.BaseModel` để không xung đột với hành động Archive (`active=False`) mặc định của Odoo.

### 5.2. Vòng đời Lưu trữ (`active`) trên Học phần & Quy tắc

- `tbu.course`, `tbu.course.prerequisite`, `tbu.course.equivalence` quản lý hiệu lực qua trường `active` (`True` <-> `False`).
- Khi `tbu.course` bị lưu trữ (`active=False`), các CTĐT `approved`/`archived` đã dùng học phần này vẫn giữ nguyên toàn vẹn lịch sử; các CTĐT `draft` mới hoặc việc tìm kiếm mặc định sẽ ẩn học phần đã lưu trữ.

---

## 6. Ma trận Phân quyền 6 Vai trò & `security/ir.access.csv` (Odoo 20.0, ADR-006)

### 6.1. Nguyên tắc Phân tách Vai trò tại `tbu_curriculum`

1. **`Phòng Đào tạo` (`tbu_base.group_tbu_academic_office`):** Toàn quyền `crud` trên cả 6 model của `tbu_curriculum` (vẫn chịu sự bảo vệ bất biến ORM ở mục 4.3 đối với CTĐT đã duyệt/lưu trữ).
2. **`Lãnh đạo Khoa` (`tbu_base.group_tbu_faculty_leader`):**
   - **Chỉ đọc (`r`), tuyệt đối không `c/u/d` hay phê duyệt/lưu trữ.**
   - **Cô lập ngang theo `user.tbu_faculty_ids.ids`:**
     - `tbu.curriculum`, `tbu.curriculum.group`, `tbu.curriculum.line`: chỉ đọc bản ghi thuộc Khoa mình (`[('faculty_id', 'in', user.tbu_faculty_ids.ids)]`).
     - `tbu.course`: chỉ đọc học phần thuộc Khoa mình (`faculty_id in user.tbu_faculty_ids.ids`), **HOẶC** học phần dùng chung toàn trường (`is_shared = True`), **HOẶC** học phần có mặt trong CTĐT của Khoa mình (`curriculum_line_ids.curriculum_id.faculty_id in user.tbu_faculty_ids.ids`).
     - `tbu.course.prerequisite` & `tbu.course.equivalence`: chỉ đọc quy tắc mà cả hai đầu học phần đều nằm trong phạm vi được phép đọc (`[('course_id', 'access', 'read'), ('required_course_id', 'access', 'read')]` và `[('course_id', 'access', 'read'), ('equivalent_course_id', 'access', 'read')]` theo chuẩn toán tử `'access'` tại `server/odoo/orm/domains.py`).
3. **`Admin kỹ thuật` (`tbu_base.group_tbu_sys_admin`):** Chỉ đọc `r` toàn bộ 6 model để hỗ trợ vận hành; **KHÔNG** có quyền `c/u/d`.
4. **`Kế toán` (`tbu_base.group_tbu_accountant`):** **Cấm hoàn toàn (`0` quyền C/R/U/D)** trên toàn bộ 6 model của `tbu_curriculum` (0 dòng cấp quyền trong `ir.access.csv`) theo `tbu-security-matrix` và ADR-006.
5. **`Giảng viên` (`tbu_base.group_tbu_lecturer`) & `Sinh viên` (`tbu_base.group_tbu_student`) — Portal:** **Cấm hoàn toàn (Default-Deny)** trên toàn bộ 6 model (0 dòng trong `ir.access.csv`); dữ liệu CTĐT/học phần cho Portal sẽ được kiểm soát chặt qua controller ở `P07a` / `P07b`.
6. **`base.group_user` (thuần), `base.group_portal` (thuần), `base.group_public`, `base.group_everyone`:** **Cấm hoàn toàn (Default-Deny)**.

### 6.2. Bảng Ma trận Quyền (Model × 6 Vai trò)

| Model | `Phòng Đào tạo` | `Admin kỹ thuật` | `Lãnh đạo Khoa` | `Kế toán` | `Giảng viên` / `Sinh viên` (Portal) | `base.group_user` / `portal` thuần |
|---|---|---|---|---|---|---|
| `tbu.course` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in tbu_faculty_ids` \| `is_shared` \| `curriculum_line_ids.curriculum_id.faculty_id in tbu_faculty_ids`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.course.prerequisite` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`course_id` & `required_course_id` access `read`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.course.equivalence` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`course_id` & `equivalent_course_id` access `read`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.curriculum` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.curriculum.group` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids`) | **Cấm** | **Cấm** | **Cấm** |
| `tbu.curriculum.line` | `crud` (Toàn bộ) | `r` (Toàn bộ) | `r` (`faculty_id in user.tbu_faculty_ids`) | **Cấm** | **Cấm** | **Cấm** |

### 6.3. Nội dung `security/ir.access.csv` (Chuẩn 6 cột Odoo 20.0)

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_course_academic_office,tbu.course academic_office,tbu.course,tbu_base.group_tbu_academic_office,crud,
access_tbu_course_sys_admin,tbu.course sys_admin read,tbu.course,tbu_base.group_tbu_sys_admin,r,
access_tbu_course_faculty_leader,tbu.course faculty_leader read scoped,tbu.course,tbu_base.group_tbu_faculty_leader,r,"['|', '|', ('faculty_id', 'in', user.tbu_faculty_ids.ids), ('is_shared', '=', True), ('curriculum_line_ids.curriculum_id.faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_course_prerequisite_academic_office,tbu.course.prerequisite academic_office,tbu.course.prerequisite,tbu_base.group_tbu_academic_office,crud,
access_tbu_course_prerequisite_sys_admin,tbu.course.prerequisite sys_admin read,tbu.course.prerequisite,tbu_base.group_tbu_sys_admin,r,
access_tbu_course_prerequisite_faculty_leader,tbu.course.prerequisite faculty_leader read scoped,tbu.course.prerequisite,tbu_base.group_tbu_faculty_leader,r,"[('course_id', 'access', 'read'), ('required_course_id', 'access', 'read')]"
access_tbu_course_equivalence_academic_office,tbu.course.equivalence academic_office,tbu.course.equivalence,tbu_base.group_tbu_academic_office,crud,
access_tbu_course_equivalence_sys_admin,tbu.course.equivalence sys_admin read,tbu.course.equivalence,tbu_base.group_tbu_sys_admin,r,
access_tbu_course_equivalence_faculty_leader,tbu.course.equivalence faculty_leader read scoped,tbu.course.equivalence,tbu_base.group_tbu_faculty_leader,r,"[('course_id', 'access', 'read'), ('equivalent_course_id', 'access', 'read')]"
access_tbu_curriculum_academic_office,tbu.curriculum academic_office,tbu.curriculum,tbu_base.group_tbu_academic_office,crud,
access_tbu_curriculum_sys_admin,tbu.curriculum sys_admin read,tbu.curriculum,tbu_base.group_tbu_sys_admin,r,
access_tbu_curriculum_faculty_leader,tbu.curriculum faculty_leader read own,tbu.curriculum,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_curriculum_group_academic_office,tbu.curriculum.group academic_office,tbu.curriculum.group,tbu_base.group_tbu_academic_office,crud,
access_tbu_curriculum_group_sys_admin,tbu.curriculum.group sys_admin read,tbu.curriculum.group,tbu_base.group_tbu_sys_admin,r,
access_tbu_curriculum_group_faculty_leader,tbu.curriculum.group faculty_leader read own,tbu.curriculum.group,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
access_tbu_curriculum_line_academic_office,tbu.curriculum.line academic_office,tbu.curriculum.line,tbu_base.group_tbu_academic_office,crud,
access_tbu_curriculum_line_sys_admin,tbu.curriculum.line sys_admin read,tbu.curriculum.line,tbu_base.group_tbu_sys_admin,r,
access_tbu_curriculum_line_faculty_leader,tbu.curriculum.line faculty_leader read own,tbu.curriculum.line,tbu_base.group_tbu_faculty_leader,r,"[('faculty_id', 'in', user.tbu_faculty_ids.ids)]"
```

---

## 7. Danh sách View/Menu Dự kiến (A3) & Kịch bản Kiểm thử Bắt buộc (A4)

### 7.1. Danh sách View & Menu Dự kiến cho A3

Mọi XML view tuân thủ chuẩn Odoo 20.0 (`<list>`, tuyệt đối **không** dùng `<tree>`, `attrs`, `states`; dùng biểu thức Python trực tiếp cho `invisible`, `readonly`, `required`).

1. **Cây Menu (`views/tbu_curriculum_menus.xml`)** gắn dưới `tbu_base.menu_tbu_root` (không hiển thị cho `group_tbu_accountant` và Portal):
   - `menu_tbu_curriculum_root` (`name="Chương trình Đào tạo"`, `parent="tbu_base.menu_tbu_root"`, `sequence="30"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader"`):
     - `menu_tbu_course` (`name="Học phần"`, `action="action_tbu_course"`, `sequence="10"`)
     - `menu_tbu_course_prerequisite` (`name="Điều kiện học phần"`, `action="action_tbu_course_prerequisite"`, `sequence="20"`)
     - `menu_tbu_course_equivalence` (`name="Học phần tương đương"`, `action="action_tbu_course_equivalence"`, `sequence="30"`)
     - `menu_tbu_curriculum` (`name="Khung Chương trình đào tạo"`, `action="action_tbu_curriculum"`, `sequence="40"`)

2. **Views chi tiết (`views/tbu_course_views.xml` & `views/tbu_curriculum_views.xml`):**
   - **`tbu.course`** (`views/tbu_course_views.xml`):
     - `<list>`: `code`, `name`, `english_name`, `faculty_id`, `department_id`, `credits`, `total_hours`, `is_shared`, `active`.
     - `<form>`: thông tin cơ bản + phân bổ tiết (`theory_hours`, `practice_hours`, `lab_hours`, `total_hours` `readonly="1"`), `department_id` có `domain="[('faculty_id', '=', faculty_id)]"`, `notebook` gồm 3 tab: `Điều kiện học phần` (`prerequisite_ids` inline `<list>`), `Học phần tương đương` (`equivalence_ids` inline `<list>`), `Mô tả` (`description`).
     - `<search>`: tìm theo `code`, `name`, `english_name`; filter `Học phần dùng chung` (`is_shared=True`), `Đã lưu trữ` (`active=False`); `group_by` theo `faculty_id`, `department_id`.
   - **`tbu.course.prerequisite`** (`views/tbu_course_views.xml`):
     - `<list>`: `course_id`, `relation_type` (`widget="badge"`), `required_course_id`, `min_grade_note`, `rule_param_code`, `active`.
     - `<form>`: `course_id`, `relation_type`, `required_course_id` (`domain="[('id', '!=', course_id)]"`), `min_grade_note`, `rule_param_code`, `active`.
     - `<search>`: tìm `course_id`, `required_course_id`; filter theo `relation_type`, `active=False`; `group_by` theo `relation_type`, `course_id`.
   - **`tbu.course.equivalence`** (`views/tbu_course_views.xml`):
     - `<list>`: `course_id`, `equivalent_course_id`, `bidirectional`, `effective_from`, `effective_to`, `note`, `active`.
     - `<form>`: `course_id`, `equivalent_course_id` (`domain="[('id', '!=', course_id)]"`), `bidirectional`, `effective_from`, `effective_to`, `note`, `active`.
     - `<search>`: tìm `course_id`, `equivalent_course_id`, `note`; filter `Hai chiều`, `Đã lưu trữ`.
   - **`tbu.curriculum`** (`views/tbu_curriculum_views.xml`):
     - `<list>`: `code`, `name`, `major_id`, `cohort_id`, `faculty_id`, `version`, `total_required_credits`, `total_available_credits`, `state` (`widget="badge"`).
     - `<form>`:
       - `<header>`: nút `Phê duyệt` (`action_approve`, `class="btn-primary"`, `invisible="state != 'draft'"`, `groups="tbu_base.group_tbu_academic_office"`), nút `Lưu trữ phiên bản` (`action_archive_version`, `invisible="state != 'approved'"`, `groups="tbu_base.group_tbu_academic_office"`), nút `Tạo phiên bản mới` (`action_create_new_version`, `invisible="state == 'draft'"`, `groups="tbu_base.group_tbu_academic_office"`), và `<field name="state" widget="statusbar" statusbar_visible="draft,approved,archived"/>`.
       - `<sheet>`: các trường cấu trúc đặt `readonly="state != 'draft'"`; phần tổng hợp (`total_available_credits`, `total_mandatory_credits`, `total_group_min_credits`, `approved_by_id`, `approved_at`, `archived_by_id`, `archived_at`) đặt `readonly="1"`; `notebook` gồm 2 tab: `Khối kiến thức` (`group_ids` inline `<list>` với `readonly="state != 'draft'"`) và `Chi tiết học phần` (`line_ids` inline `<list>` với `readonly="state != 'draft'"`, `group_id` có `domain="[('curriculum_id', '=', parent.id)]"`).
     - `<search>`: tìm `code`, `name`, `major_id`, `cohort_id`; filter theo `state` (`Nháp`, `Đã phê duyệt`, `Đã lưu trữ`); `group_by` theo `faculty_id`, `major_id`, `cohort_id`, `state`.
   - **`tbu.curriculum.group` & `tbu.curriculum.line`** (`views/tbu_curriculum_views.xml`):
     - Có `<list>` và `<form>` chuẩn phục vụ mở trực tiếp hoặc từ tab CTĐT (các trường `readonly="parent_state != 'draft'"` hoặc dựa trên `curriculum_id` readonly khi `state != 'draft'`).

### 7.2. Kịch bản Kiểm thử Bắt buộc cho A4 (`tests/`)

Chạy độc lập qua `scripts/run_test.ps1 -Module tbu_curriculum` ở cả `-Mode install` và `-Mode upgrade` trên DB `tbu_test_*` (bắt buộc `test count > 0` và `0 failed, 0 error(s)`):

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-CUR-01` | CRUD Học phần & Ràng buộc Danh mục | Tạo `tbu.course` hợp lệ; xác nhận `total_hours` tự tính và `store=True`; kiểm chứng trùng `code` không phân biệt hoa/thường (`'it101'` vs `'IT101'`) và sai regex bị chặn; kiểm chứng `credits <= 0` và giờ âm bị chặn; kiểm chứng gán `department_id` khác `faculty_id` raise `ValidationError`. |
| `TC-CUR-02` | Điều kiện Học phần & Chặn Chu trình Đồ thị (DFS/BFS) | Kiểm chứng tự tham chiếu `A -> A` bị chặn; trùng cặp `(A, B)` bị chặn; chu trình 2 đỉnh (`A -> B -> A` với `prerequisite`/`previous`) raise `ValidationError`; chu trình 3 đỉnh (`A -> B -> C -> A` và chuỗi hỗn hợp `prerequisite` + `previous`) raise `ValidationError`; tạo lô `create([...])` chứa chu trình bị chặn; xác nhận `corequisite` hai chiều (`A <-> B`) được phép hợp lệ. |
| `TC-CUR-03` | Học phần Tương đương & Hiệu lực Thời gian | Kiểm chứng tự tương đương `A <-> A` bị chặn; `effective_to < effective_from` bị chặn; trùng cặp `(A, B)` và cặp đảo `(B, A)` khi `bidirectional=True` chồng lấn ngày bị chặn; xác minh `get_equivalent_courses(target_date)` trả đúng kết quả theo ngày hiệu lực và chiều `bidirectional=True/False`. |
| `TC-CUR-04` | CTĐT, Cây Khối kiến thức (`_has_cycle`) & Tính duy nhất | Tạo CTĐT cùng cây khối kiến thức cha-con; kiểm chứng tạo vòng lặp `parent_id` bị chặn qua `_has_cycle()`; kiểm chứng gán `parent_id` hoặc `line.group_id` từ CTĐT khác bị chặn; kiểm chứng trùng `(major_id, cohort_id, version)` và trùng `(curriculum_id, course_id)` bị chặn. |
| `TC-CUR-05` | Nhất quán Tín chỉ & Bảo toàn `credits_snapshot` | Phê duyệt CTĐT rỗng hoặc `total_required_credits == 0` bị chặn; khối có `available_credits < min_credits` bị chặn; `total_group_min_credits > total_required_credits`, `total_available_credits < total_required_credits`, `total_mandatory_credits > total_required_credits` bị chặn; sau khi `approved`, sửa `course.credits` trên danh mục KHÔNG làm thay đổi `credits_snapshot` của CTĐT đã duyệt. |
| `TC-CUR-06` | State Machine, Bất biến `approved`/`archived` & Phiên bản mới | Kiểm chứng luồng `draft -> approved -> archived`; cấm có 2 CTĐT `approved` cùng `(major_id, cohort_id)`; sau `approved` hoặc `archived`, mọi thao tác `write` trực tiếp trên CTĐT và `create`/`write`/`unlink` trên `group_ids`/`line_ids` đều raise `UserError`; `action_create_new_version()` sinh bản `version + 1` trạng thái `draft` đầy đủ nhóm và dòng. |
| `TC-CUR-07` | Bảo vệ `@api.ondelete` & Toàn vẹn Khóa ngoại | Cấm `unlink` `tbu.course` đang được dùng trong `prerequisite`/`equivalence`/`curriculum.line` (`UserError`); cấm `unlink` CTĐT ở trạng thái `approved`/`archived`; xóa CTĐT `draft` có cây khối kiến thức cha-con và dòng học phần thành công sạch sẽ không lỗi FK `RESTRICT`. |
| `TC-CUR-08` | Public Read APIs (Không `.sudo()`) | Gọi `get_approved_curriculum`, `get_curriculum_structure`, `contains_course` (kèm tương đương), `get_course_conditions`, `get_equivalent_courses`, `get_prerequisite_closure` dưới quyền `academic_office` và `faculty_leader` (chỉ đọc được phạm vi Khoa mình, không vượt quyền `.sudo()`). |
| `TC-CUR-09` | Ma trận Phân quyền `.with_user()` (8 Profile & Cô lập Khoa) | Kiểm tra bằng `self.env(user=...)`: (a) `academic_office` có CRUD cả 6 model; (b) `sys_admin` chỉ `r`, bị `AccessError` khi `c/u/d`; (c) `faculty_leader` chỉ `r` CTĐT/nhóm/dòng thuộc `tbu_faculty_ids`, đọc được học phần Khoa mình + `is_shared=True` + học phần nằm trong CTĐT Khoa mình, bị `AccessError` với CTĐT và học phần riêng của Khoa khác và mọi thao tác `c/u/d`; (d) **`accountant` bị `AccessError` trên cả 6 model (`0` quyền)**; (e) `lecturer`, `student`, `base.group_user` thuần, `base.group_portal` thuần bị `AccessError` trên cả 6 model. |
| `TC-CUR-10` | Tuân thủ View Odoo 20.0 & Upgrade Mode | Xác minh toàn bộ XML view không chứa `<tree>`, `attrs`, `states`; gọi `get_views` cho tất cả model không lỗi; xác minh menu `Chương trình Đào tạo` (`sequence="30"`) ẩn với `accountant`; toàn bộ suite PASS ở cả `install` và `upgrade`. |
