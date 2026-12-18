# Đặc tả Kỹ thuật Module `tbu_base` (P01 — Nền tảng Hệ thống TBU-UIS)

- **Mã hạng mục:** `P01` (`Release 1`)
- **Tên kỹ thuật module:** `tbu_base`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_base\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/addons/base/security/base_groups.xml` (`ir.module.category`, `res.groups.privilege`, `res.groups`)
  - `server/odoo/addons/base/models/res_groups.py` (`privilege_id`, `disjoint_ids`, `_get_user_type_groups`)
  - `server/odoo/addons/base/models/res_groups_privilege.py` (`res.groups.privilege`)
  - `server/odoo/addons/base/models/ir_access.py` & `server/odoo/addons/base/security/ir.access.csv` (chuẩn 6 cột `id,name,model_id,group_id/id,operation,domain`)
  - `server/odoo/addons/base/views/ir_access_views.xml` & `server/odoo/import_xml.rng` (chuẩn XML `<list>`, biểu thức Python cho `invisible`/`readonly`/`required`, `<menuitem>`)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Không vòng phụ thuộc)
```mermaid
flowchart LR
  BASE["base (Odoo 20 Core)"] --> TB["tbu_base (P01)"]
  TB --> TC["tbu_catalog (P02)"]
  TC --> TR["tbu_curriculum / tbu_people / ..."]
```

- **`depends` trong `__manifest__.py`:** `['base']`
  - **Lý do giữ phụ thuộc tối giản (`['base']`):** Mọi thành phần `tbu_base` cần (`ir.module.category`, `res.groups.privilege`, `res.groups`, `res.users`, `ir.access`, `ir.ui.menu`, `ir.ui.view`, `ir.actions.act_window`) đều thuộc module `base`. Module `web` có `auto_install = True` trên Odoo 20 nên giao diện backend tự động hoạt động mà không cần khai báo phụ thuộc dư. Không phụ thuộc `mail` hoặc `portal` ở `tbu_base` để giữ lớp nền gọn nhẹ (chatter/portal controller sẽ đặt ở các module tầng trên như `tbu_people`, `tbu_portal`).
- **`application`:** `False` (module nền tảng kỹ thuật).

### 1.2. Phạm vi Chức năng của `tbu_base`
1. **Hệ thống 6 nhóm quyền chuẩn TBU-UIS (theo ADR-006):**
   - Tạo 01 `ir.module.category` (`module_category_tbu_uis`), 06 `res.groups.privilege` và 06 `res.groups` phân tách rõ 4 nhóm Internal (`base.group_user` / `base.group_system`) và 2 nhóm Portal (`base.group_portal`).
2. **Menu gốc & Khung điều hướng Backend TBU-UIS:**
   - Khai báo menu gốc `TBU-UIS` (`menu_tbu_root`) và nhánh `Cấu hình` (`menu_tbu_config`) làm neo chung cho `tbu_catalog` (`P02`) và các module nghiệp vụ về sau.
3. **Tham số cấu hình hệ thống phiên bản hóa theo hiệu lực (`tbu.system.parameter`):**
   - Quản lý các tham số cấu hình dùng chung cho toàn hệ thống có phiên bản (`version`), khoảng ngày hiệu lực (`effective_from`, `effective_to`), kiểu dữ liệu tường minh (`value_type`) và vòng đời bất biến (`draft -> active -> archived`).
   - Cung cấp API chuẩn cho các module lớp trên tra cứu tham số theo ngày hiệu lực (`get_param_value`, `get_typed_value`), **không hard-code quy chế đào tạo hoặc đơn giá**.
4. **Ghi nhật ký / Audit cơ bản (không tạo model thừa):**
   - Tận dụng cơ chế `_log_access = True` mặc định của Odoo (`create_uid`, `create_date`, `write_uid`, `write_date`) kết hợp các trường audit chuyển trạng thái (`activated_by_id`, `activated_at`, `archived_by_id`, `archived_at`, `change_reason`) trên `tbu.system.parameter` và Python structured logging (`_logger.info`) khi kích hoạt/lưu trữ tham số.

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`)
- **KHÔNG** chứa Khoa, Bộ môn, Ngành, Khóa tuyển sinh, Lớp hành chính, Năm học, Học kỳ, Phòng học, Khung tiết (thuộc `P02 — tbu_catalog`).
- **KHÔNG** mở rộng trường `tbu_faculty_ids` trên `res.users` tại `tbu_base` (vì model Khoa thuộc `tbu_catalog`; field liên kết Khoa cho `Lãnh đạo Khoa` sẽ được bổ sung đúng thứ tự DAG tại `tbu_catalog` / `tbu_people`).
- **KHÔNG** tạo thêm model `tbu.audit.log` hay phụ thuộc `mail.thread`.
- **KHÔNG** nạp dữ liệu hard-code công thức điểm, thang điểm hay đơn giá tín chỉ.

---

## 2. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    ir_module_category ||--o{ res_groups_privilege : "groups privileges"
    res_groups_privilege ||--o{ res_groups : "defines scope"
    res_groups }o--o{ res_groups : "implied_ids"
    res_groups }o--o{ res_users : "res_groups_users_rel"
    res_groups ||--o{ ir_access : "grants/restricts"
    res_groups }o--o{ ir_ui_menu : "menu_access"
    ir_ui_menu ||--o{ ir_ui_menu : "parent_id"

    res_users ||--o{ tbu_system_parameter : "create_uid / write_uid"
    res_users ||--o{ tbu_system_parameter : "activated_by_id"
    res_users ||--o{ tbu_system_parameter : "archived_by_id"

    ir_module_category {
        int id PK
        varchar name
        int sequence
    }

    res_groups_privilege {
        int id PK
        varchar name
        int category_id FK
        int sequence
    }

    res_groups {
        int id PK
        varchar name
        int privilege_id FK
        int sequence
    }

    res_users {
        int id PK
        varchar login
        boolean active
        boolean share
    }

    ir_access {
        int id PK
        varchar name
        int model_id FK
        int group_id FK
        varchar operation
        varchar domain
        boolean active
    }

    ir_ui_menu {
        int id PK
        varchar name
        int parent_id FK
        int sequence
    }

    tbu_system_parameter {
        int id PK
        varchar name
        varchar code "NOT NULL"
        varchar category "NOT NULL"
        varchar value_type "NOT NULL"
        text value_raw "NOT NULL"
        varchar display_value "compute, store"
        int version "NOT NULL"
        date effective_from "NOT NULL"
        date effective_to
        varchar state "NOT NULL"
        text description
        varchar change_reason
        int activated_by_id FK
        timestamp activated_at
        int archived_by_id FK
        timestamp archived_at
        int create_uid FK
        timestamp create_date
        int write_uid FK
        timestamp write_date
    }
```

---

## 3. Data Dictionary

### 3.1. Model mới: `tbu.system.parameter`
- **Tên model:** `tbu.system.parameter`
- **Bảng PostgreSQL:** `tbu_system_parameter`
- **Mô tả (`_description`):** `Tham số cấu hình hệ thống TBU-UIS`
- **`_rec_name`:** `'name'`
- **`_order`:** `'code asc, effective_from desc, version desc, id desc'`
- **`_log_access`:** `True` (mặc định của `models.Model`, tự động lưu `create_uid`, `create_date`, `write_uid`, `write_date`)

| Tên Field | Kiểu Odoo | Bắt buộc (`required`) | Chỉ mục (`index`) | `ondelete` | Mặc định (`default`) | `compute` / `store` / Thuộc tính | Mô tả nghiệp vụ |
|---|---|---|---|---|---|---|---|
| `name` | `fields.Char` | `True` | `False` | — | — | `trim=True` | Tên hiển thị mô tả tham số |
| `code` | `fields.Char` | `True` | `True` | — | — | `trim=True` | Mã tham số duy nhất theo phiên bản (vd: `tbu.portal.maintenance_mode`) |
| `category` | `fields.Selection` | `True` | `True` | — | `'general'` | `[('general','Hệ thống chung'), ('academic','Đào tạo & Quy chế'), ('enrollment','Đăng ký tín chỉ'), ('grading','Khảo thí & Điểm'), ('finance','Học phí & Tài chính'), ('security','Bảo mật & Phiên')]` | Nhóm phân loại cấu hình (chỉ phục vụ phân nhóm quản trị) |
| `value_type` | `fields.Selection` | `True` | `False` | — | `'char'` | `[('char','Chuỗi ký tự'), ('int','Số nguyên'), ('float','Số thực'), ('bool','Đúng/Sai (Boolean)'), ('date','Ngày (YYYY-MM-DD)'), ('json','JSON')]` | Kiểu dữ liệu để ép kiểu và kiểm tra tính hợp lệ |
| `value_raw` | `fields.Text` | `True` | `False` | — | `''` | — | Giá trị thô lưu trữ dưới dạng chuỗi chuẩn hóa |
| `display_value` | `fields.Char` | `False` | `False` | — | — | `compute='_compute_display_value'`, `store=True` | Giá trị rút gọn hiển thị trên danh sách (tối đa 120 ký tự, có hậu tố `...` nếu dài) |
| `version` | `fields.Integer` | `True` | `False` | — | `1` | — | Số phiên bản tăng dần cho mỗi `code` (`>= 1`) |
| `effective_from` | `fields.Date` | `True` | `True` | — | `fields.Date.context_today` | — | Ngày bắt đầu có hiệu lực (tính bao gồm cả ngày này) |
| `effective_to` | `fields.Date` | `False` | `True` | — | `False` | — | Ngày kết thúc hiệu lực (`False` = còn hiệu lực vô thời hạn đến khi đóng) |
| `state` | `fields.Selection` | `True` | `True` | — | `'draft'` | `[('draft','Nháp'), ('active','Đang hiệu lực'), ('archived','Đã lưu trữ')]` | Trạng thái vòng đời phiên bản tham số |
| `is_current` | `fields.Boolean` | `False` | `False` | — | — | `compute='_compute_is_current'`, `store=False` | `True` nếu `state == 'active'` và ngày hiện tại nằm trong `[effective_from, effective_to]` |
| `description` | `fields.Text` | `False` | `False` | — | — | — | Giải thích ý nghĩa, đơn vị và phạm vi ảnh hưởng của tham số |
| `change_reason` | `fields.Char` | `False` | `False` | — | — | — | Lý do tạo mới/thay đổi/kích hoạt/lưu trữ phiên bản (phục vụ audit) |
| `activated_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False` | Người thực hiện kích hoạt phiên bản |
| `activated_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False` | Thời điểm kích hoạt phiên bản |
| `archived_by_id` | `fields.Many2one('res.users')` | `False` | `False` | `'restrict'` | `False` | `readonly=True`, `copy=False` | Người thực hiện lưu trữ phiên bản |
| `archived_at` | `fields.Datetime` | `False` | `False` | — | `False` | `readonly=True`, `copy=False` | Thời điểm lưu trữ phiên bản |

> **Lưu ý thiết kế:** Không dùng trường `active = fields.Boolean` chuẩn Odoo trên `tbu.system.parameter`, tránh việc Odoo tự động ẩn các phiên bản `archived` khỏi truy vấn thông thường. Việc phân biệt hiệu lực và lưu trữ lịch sử được quản lý tường minh qua `state` (`draft` / `active` / `archived`).

### 3.2. Phương thức API chuẩn trên `tbu.system.parameter`
Các module downstream (`tbu_catalog` -> `tbu_finance`) gọi qua các phương thức `@api.model`:
1. `get_param_record(self, code, target_date=None)`:
   - Tìm bản ghi thỏa: `('code', '=', code)`, `('state', '=', 'active')`, `('effective_from', '<=', target_date)`, `'|', ('effective_to', '=', False), ('effective_to', '>=', target_date)` (mặc định `target_date = fields.Date.context_today(self)`), sắp xếp `effective_from desc, version desc, id desc`, `limit=1`.
   - **Không dùng `.sudo()`**: chạy dưới ngữ cảnh `self.env` của người gọi (các nhóm Internal đã có quyền `r` trên bản ghi `active` qua `ir.access.csv`).
2. `get_param_value(self, code, target_date=None, default=None)`:
   - Gọi `get_param_record`, nếu tìm thấy thì ép kiểu theo `value_type` (`int`, `float`, `bool`, `date`, `json`, `char`) và trả về giá trị Python tương ứng; nếu không thấy trả về `default`.
3. `copy_data(self, default=None)` / `action_create_new_version(self)`:
   - Hỗ trợ nhân bản an toàn: luôn sinh bản `draft`, tự tính `version = max_version_of_code + 1`, xóa sạch `activated_by_id`, `activated_at`, `archived_by_id`, `archived_at`.

### 3.3. Dữ liệu cấu hình chuẩn (`data/tbu_base_data.xml`)
- Chỉ khai báo tham số kỹ thuật dùng chung không mang tính quy chế đào tạo (dùng `noupdate="1"`), ví dụ:
  - `tbu.system.timezone` (`char`, `'Asia/Ho_Chi_Minh'`, `state='active'`)
  - `tbu.portal.maintenance_mode` (`bool`, `'false'`, `state='active'`)
- Không khai báo demo data vào `data/`; nếu có dữ liệu demo phải đặt trong `'demo': [...]` của `__manifest__.py`.

---

## 4. Ràng buộc Dữ liệu & Logic Kiểm tra

### 4.1. Ràng buộc mức Database (`odoo/orm/table_objects.py`)
Theo chuẩn Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex`), tên thuộc tính bắt đầu bằng `_` và **không** kết thúc bằng `_not_null`:

| Tên thuộc tính trên Model | Loại (`table_objects.py`) | Định nghĩa SQL / Index | Thông báo lỗi |
|---|---|---|---|
| `_code_version_uniq` | `models.Constraint` | `UNIQUE (code, version)` | `'Mã tham số và số phiên bản phải là duy nhất.'` |
| `_version_positive_check` | `models.Constraint` | `CHECK (version >= 1)` | `'Số phiên bản phải lớn hơn hoặc bằng 1.'` |
| `_effective_date_range_check` | `models.Constraint` | `CHECK (effective_to IS NULL OR effective_to >= effective_from)` | `'Ngày hết hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu hiệu lực.'` |
| `_active_open_end_uniq` | `models.UniqueIndex` | `(code) WHERE state = 'active' AND effective_to IS NULL` | `'Mỗi mã tham số chỉ được có một phiên bản đang hiệu lực chưa ấn định ngày kết thúc.'` |
| `_lookup_idx` | `models.Index` | `(code, state, effective_from, effective_to)` | *(Index tối ưu truy vấn tra cứu theo ngày)* |

### 4.2. Ràng buộc mức ORM (`@api.constrains`)
1. **`_check_code_format` (`@api.constrains('code')`):**
   - Kiểm tra `code` khớp regex `^[a-z][a-z0-9_.]*$` (chỉ gồm chữ thường, chữ số, dấu chấm `.`, gạch dưới `_`, không khoảng trắng, không viết hoa). Vi phạm -> `ValidationError`.
2. **`_check_value_raw_by_type` (`@api.constrains('value_type', 'value_raw')`):**
   - `int`: ép kiểu `int(value_raw.strip())` thành công.
   - `float`: ép kiểu `float(value_raw.strip())` thành công và không phải `NaN`/`Inf`.
   - `bool`: `value_raw.strip().lower() in ('true', 'false', '1', '0')`.
   - `date`: parse thành công định dạng `YYYY-MM-DD` (`fields.Date.from_string`).
   - `json`: parse thành công qua `json.loads(value_raw)`.
   - `char`: luôn hợp lệ (nếu `False`/`None` chuẩn hóa thành `''`).
   - Vi phạm -> `ValidationError`.
3. **`_check_active_date_overlap` (`@api.constrains('code', 'state', 'effective_from', 'effective_to')`):**
   - Khi `record.state == 'active'`, kiểm tra không tồn tại bản ghi `active` khác (`id != record.id`) có cùng `code` mà khoảng `[effective_from, effective_to]` giao nhau:
     - Điều kiện giao nhau: `(other.effective_from <= (record.effective_to or date.max))` AND `((other.effective_to or date.max) >= record.effective_from)`.
     - Nếu giao nhau -> `ValidationError` ("Khoảng ngày hiệu lực bị chồng lấn với một phiên bản đang hiệu lực khác của cùng mã tham số.").

### 4.3. Bảo vệ tính bất biến lịch sử (`write` / `unlink`)
1. **Khi `state == 'archived'`:**
   - Cấm `write` bất kỳ trường nghiệp vụ nào (`raise UserError`).
   - Cấm `unlink` (`raise UserError`).
2. **Khi `state == 'active'`:**
   - Cấm `unlink` (`raise UserError`).
   - Cấm sửa trực tiếp các trường cấu trúc/giá trị: `code`, `version`, `value_type`, `value_raw`, `effective_from` (`raise UserError`, hướng dẫn tạo phiên bản mới hoặc lưu trữ bản hiện tại).
   - Chỉ cho phép cập nhật `effective_to` (để đóng hạn hiệu lực của phiên bản hiện hành, phải `>= effective_from` và không gây chồng lấn), `description`, `change_reason`, hoặc thực hiện chuyển sang `archived`.
3. **Khi `state == 'draft'`:**
   - Cho phép sửa và xóa (`unlink`) bình thường (trong phạm vi quyền của `group_tbu_sys_admin`).

---

## 5. State Machine / Vòng đời `tbu.system.parameter`

```mermaid
stateDiagram-v2
    [*] --> draft : Tạo mới / Nhân bản phiên bản
    draft --> active : action_activate()\n[Admin kỹ thuật]
    active --> archived : action_archive()\n[Admin kỹ thuật]
    active --> draft : action_create_new_version()\n(Sinh bản mới version + 1)
    archived --> draft : action_create_new_version()\n(Sinh bản mới version + 1)
    archived --> [*] : Bất biến (Không sửa / Không xóa)
```

| Chuyển trạng thái | Phương thức | Điều kiện tiên quyết | Tác vụ phụ & Audit | Nhóm quyền được phép |
|---|---|---|---|---|
| `[*] -> draft` | `create()` | Hợp lệ `code`, `value_raw`, `effective_from <= effective_to` | Ghi `create_uid`, `create_date` | `tbu_base.group_tbu_sys_admin` |
| `draft -> active` | `action_activate()` | `state == 'draft'`; không chồng lấn khoảng hiệu lực với bản `active` cùng `code` | Ghi `activated_by_id = env.user`, `activated_at = now()`; ghi `_logger.info` | `tbu_base.group_tbu_sys_admin` |
| `active -> archived` | `action_archive()` | `state == 'active'` | Ghi `archived_by_id = env.user`, `archived_at = now()`; nếu `effective_to` trống và `effective_from <= today` có thể giữ nguyên hoặc đóng theo thao tác người dùng; ghi `_logger.info` | `tbu_base.group_tbu_sys_admin` |
| `active / archived -> bản draft mới` | `action_create_new_version()` | Bản nguồn ở `active` hoặc `archived` | Tạo bản ghi mới `state = 'draft'`, `version = max(version cùng code) + 1`; không làm thay đổi bản nguồn | `tbu_base.group_tbu_sys_admin` |

> **Chặn chuyển ngược:** Không cho phép chuyển từ `active -> draft` hoặc `archived -> active/draft` trên cùng một bản ghi để bảo toàn tuyệt đối dấu vết lịch sử cấu hình.

---

## 6. Ma trận Phân quyền Chuẩn Odoo 20.0 (ADR-006)

### 6.1. Định nghĩa Category, Privileges & 6 Nhóm quyền (`security/tbu_base_security.xml`)

1. **`ir.module.category`:**
   - `id="module_category_tbu_uis"`, `name="TBU-UIS"`, `sequence=15`

2. **`res.groups.privilege` (6 bản ghi gắn `category_id = module_category_tbu_uis`):**

| XML ID (`tbu_base.*`) | `name` | `sequence` | `category_id` |
|---|---|---|---|
| `res_groups_privilege_tbu_sys_admin` | `Quản trị kỹ thuật` | `10` | `module_category_tbu_uis` |
| `res_groups_privilege_tbu_academic_office` | `Phòng Đào tạo` | `20` | `module_category_tbu_uis` |
| `res_groups_privilege_tbu_faculty_leader` | `Lãnh đạo Khoa` | `30` | `module_category_tbu_uis` |
| `res_groups_privilege_tbu_accountant` | `Kế toán` | `40` | `module_category_tbu_uis` |
| `res_groups_privilege_tbu_lecturer` | `Giảng viên` | `50` | `module_category_tbu_uis` |
| `res_groups_privilege_tbu_student` | `Sinh viên` | `60` | `module_category_tbu_uis` |

3. **`res.groups` (6 nhóm chuẩn, tuân thủ `disjoint_ids` Internal vs Portal):**

| XML ID (`tbu_base.*`) | `name` | `privilege_id` | `implied_ids` | Loại TK | `user_ids` mặc định |
|---|---|---|---|---|---|
| `group_tbu_sys_admin` | `Admin kỹ thuật` | `res_groups_privilege_tbu_sys_admin` | `base.group_system` | Internal | `base.user_root`, `base.user_admin` |
| `group_tbu_academic_office` | `Phòng Đào tạo` | `res_groups_privilege_tbu_academic_office` | `base.group_user` | Internal | *(Không)* |
| `group_tbu_faculty_leader` | `Lãnh đạo Khoa` | `res_groups_privilege_tbu_faculty_leader` | `base.group_user` | Internal | *(Không)* |
| `group_tbu_accountant` | `Kế toán` | `res_groups_privilege_tbu_accountant` | `base.group_user` | Internal | *(Không)* |
| `group_tbu_lecturer` | `Giảng viên` | `res_groups_privilege_tbu_lecturer` | `base.group_portal` | Portal (`share=True`) | *(Không)* |
| `group_tbu_student` | `Sinh viên` | `res_groups_privilege_tbu_student` | `base.group_portal` | Portal (`share=True`) | *(Không)* |

> **Kiểm tra chuẩn Odoo 20 (`res_groups.py`):**
> - Không dùng `category_id` trực tiếp trên `res.groups`; luôn gắn qua `privilege_id`.
> - Dùng `Command.link(ref('...'))` trong `implied_ids` và `user_ids` (phù hợp `base_groups.xml`).
> - Do 4 nhóm Internal ngụ ý `base.group_user` và 2 nhóm Portal ngụ ý `base.group_portal`, cơ chế `_check_disjoint_groups` / `_check_user_disjoint_groups` của Odoo 20 tự động ngăn một người dùng vừa là Internal vừa là Portal.

### 6.2. Ma trận quyền trên Model `tbu.system.parameter` (Default-Deny)

| Vai trò / Nhóm | Create (`c`) | Read (`r`) | Update (`u`) | Delete (`d`) | Domain (`ir.access`) | Ghi chú |
|---|---|---|---|---|---|---|
| `tbu_base.group_tbu_sys_admin` | Có | Có | Có | Có | *(Toàn bộ)* | Sửa/xóa `active`/`archived` bị chặn thêm bởi logic bất biến ở ORM |
| `tbu_base.group_tbu_academic_office` | Không | Có | Không | Không | `[('state', '=', 'active')]` | Chỉ đọc tham số đang hiệu lực |
| `tbu_base.group_tbu_faculty_leader` | Không | Có | Không | Không | `[('state', '=', 'active')]` | Chỉ đọc tham số đang hiệu lực |
| `tbu_base.group_tbu_accountant` | Không | Có | Không | Không | `[('state', '=', 'active')]` | Chỉ đọc tham số đang hiệu lực |
| `tbu_base.group_tbu_lecturer` | **Không** | **Không** | **Không** | **Không** | — | Portal: bị chặn hoàn toàn (Default-Deny) |
| `tbu_base.group_tbu_student` | **Không** | **Không** | **Không** | **Không** | — | Portal: bị chặn hoàn toàn (Default-Deny) |
| `base.group_user` (thuần) | **Không** | **Không** | **Không** | **Không** | — | Default-Deny |
| `base.group_portal` (thuần) | **Không** | **Không** | **Không** | **Không** | — | Default-Deny |
| `base.group_public` / `base.group_everyone` | **Không** | **Không** | **Không** | **Không** | — | Default-Deny |

### 6.3. Nội dung `security/ir.access.csv` (Chuẩn 6 cột Odoo 20.0)
Theo kiểm chứng tại `server/odoo/addons/base/security/ir.access.csv` và `ir_access.py`:
- Header bắt buộc: `id,name,model_id,group_id/id,operation,domain`
- Cột `model_id` dùng tên kỹ thuật của model (`tbu.system.parameter`), **không** dùng tiền tố `model_`.

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_system_parameter_sys_admin,tbu.system.parameter sys_admin,tbu.system.parameter,tbu_base.group_tbu_sys_admin,crud,
access_tbu_system_parameter_academic_office,tbu.system.parameter academic_office read active,tbu.system.parameter,tbu_base.group_tbu_academic_office,r,"[('state', '=', 'active')]"
access_tbu_system_parameter_faculty_leader,tbu.system.parameter faculty_leader read active,tbu.system.parameter,tbu_base.group_tbu_faculty_leader,r,"[('state', '=', 'active')]"
access_tbu_system_parameter_accountant,tbu.system.parameter accountant read active,tbu.system.parameter,tbu_base.group_tbu_accountant,r,"[('state', '=', 'active')]"
```

> **Lưu ý:** Quyền quản trị `res.users`, `res.groups`, `res.groups.privilege`, `ir.access` cho `group_tbu_sys_admin` đã được thừa kế trực tiếp từ `base.group_system` (`implied_ids` -> `base.group_erp_manager`), không cần khai báo lại hay nới quyền trên core models.

---

## 7. Danh sách View/Menu dự kiến (A3) & Kịch bản Kiểm thử bắt buộc (A4)

### 7.1. Danh sách View & Menu dự kiến cho A3
Mọi XML view tuân thủ nghiêm ngặt chuẩn Odoo 20.0 (`<list>` thay `<tree>`, không dùng `attrs`/`states`, dùng biểu thức Python trực tiếp cho `invisible`/`readonly`/`required`).

1. **`views/tbu_system_parameter_views.xml`:**
   - `tbu_system_parameter_view_list` (`<list>`):
     - Các cột: `code`, `name`, `category`, `version`, `value_type`, `display_value`, `effective_from`, `effective_to`, `is_current` (`widget="boolean"`), `state` (`widget="badge"`, trang trí màu `draft`/`active`/`archived`).
   - `tbu_system_parameter_view_form` (`<form>`):
     - `<header>`:
       - Nút `Kích hoạt` (`name="action_activate"`, `type="object"`, `class="btn-primary"`, `invisible="state != 'draft'"`, `groups="tbu_base.group_tbu_sys_admin"`)
       - Nút `Lưu trữ` (`name="action_archive"`, `type="object"`, `invisible="state != 'active'"`, `groups="tbu_base.group_tbu_sys_admin"`)
       - Nút `Tạo phiên bản mới` (`name="action_create_new_version"`, `type="object"`, `invisible="state == 'draft'"`, `groups="tbu_base.group_tbu_sys_admin"`)
       - `<field name="state" widget="statusbar" statusbar_visible="draft,active,archived"/>`
     - `<sheet>`:
       - `<widget name="web_ribbon" title="Đã lưu trữ" bg_color="text-bg-secondary" invisible="state != 'archived'"/>`
       - `<widget name="web_ribbon" title="Đang hiệu lực" bg_color="text-bg-success" invisible="state != 'active'"/>`
       - `<group>`:
         - Nhóm trái: `name`, `code` (`readonly="state != 'draft'"`), `category`, `version` (`readonly="state != 'draft'"`)
         - Nhóm phải: `value_type` (`readonly="state != 'draft'"`), `effective_from` (`readonly="state != 'draft'"`), `effective_to` (`readonly="state == 'archived'"`), `is_current`
       - `<group string="Giá trị tham số">`:
         - `value_raw` (`readonly="state != 'draft'"`)
         - `display_value`
       - `<notebook>`:
         - Tab `Mô tả & Lý do`: `description` (`readonly="state == 'archived'"`), `change_reason` (`readonly="state == 'archived'"`)
         - Tab `Nhật ký hệ thống (Audit)`: `create_uid`, `create_date`, `write_uid`, `write_date`, `activated_by_id`, `activated_at`, `archived_by_id`, `archived_at`
   - `tbu_system_parameter_view_search` (`<search>`):
     - Tìm kiếm theo `code`, `name`, `description`
     - Bộ lọc: `Nháp` (`state = 'draft'`), `Đang hiệu lực` (`state = 'active'`), `Đã lưu trữ` (`state = 'archived'`)
     - Nhóm theo (`Group By`): `Nhóm cấu hình` (`category`), `Trạng thái` (`state`), `Kiểu dữ liệu` (`value_type`)
   - `action_tbu_system_parameter` (`ir.actions.act_window`):
     - `res_model`: `tbu.system.parameter`, `view_mode`: `list,form`

2. **`views/tbu_base_menus.xml`:**
   - `menu_tbu_root`: `name="TBU-UIS"`, `sequence="10"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`
   - `menu_tbu_config`: `name="Cấu hình"`, `parent="menu_tbu_root"`, `sequence="90"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`
   - `menu_tbu_system_parameter`: `name="Tham số hệ thống"`, `parent="menu_tbu_config"`, `action="action_tbu_system_parameter"`, `sequence="10"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_faculty_leader,tbu_base.group_tbu_accountant"`

### 7.2. Kịch bản Kiểm thử Bắt buộc cho A4 (`tests/`)
Chạy qua `scripts/run_test.ps1 -Module tbu_base` ở cả hai chế độ `-Mode install` và `-Mode upgrade` trên DB tiền tố `tbu_test_*` (bắt buộc `test count > 0` và `0 failed, 0 error(s)`):

| Mã Test Case | Tên kịch bản | Mục tiêu & Điều kiện kiểm chứng |
|---|---|---|
| `TC-BASE-01` | Cấu trúc nhóm quyền & Disjoint Internal/Portal | Xác nhận đủ `module_category_tbu_uis`, 6 privileges, 6 groups gắn đúng `privilege_id`. Gán 1 user đồng thời `group_tbu_academic_office` (Internal) và `group_tbu_student` hoặc `group_tbu_lecturer` (Portal) -> phải raise `ValidationError` theo cơ chế `disjoint_ids` Odoo 20. |
| `TC-BASE-02` | Phân quyền `.with_user()` cho đủ 8 nhóm (Default-Deny) | Tạo 8 user test (`sys_admin`, `academic_office`, `faculty_leader`, `accountant`, `lecturer`, `student`, `base.group_user` thuần, `base.group_portal` thuần). Kiểm tra trên `tbu.system.parameter`: (a) `base.group_user`, `base.group_portal`, `lecturer`, `student` bị `AccessError` với mọi thao tác C/R/U/D; (b) `academic_office`, `faculty_leader`, `accountant` chỉ `read`/`search` được bản ghi `active` (ẩn `draft`/`archived`), bị `AccessError` khi `create`/`write`/`unlink`/`action_activate`/`action_archive`; (c) `sys_admin` thực hiện được toàn bộ CRUD hợp lệ. |
| `TC-BASE-03` | Ràng buộc DB & ORM (`Constraint`, `UniqueIndex`, `@api.constrains`) | Kiểm tra: trùng `(code, version)` -> lỗi DB; `version < 1` -> lỗi DB; `effective_to < effective_from` -> lỗi DB; `code` chứa chữ hoa/khoảng trắng -> `ValidationError`; `value_raw` sai kiểu `int`/`float`/`bool`/`date`/`json` -> `ValidationError`. |
| `TC-BASE-04` | Chống chồng lấn hiệu lực & Tra cứu theo ngày (`get_param_value`) | Tạo 2 bản ghi cùng `code` có khoảng hiệu lực giao nhau (kể cả khi `effective_to = False`) -> `action_activate()` trên bản thứ 2 phải raise `ValidationError`/`IntegrityError`. Tạo 2 bản ghi nối tiếp hợp lệ (v1 `2025-01-01..2025-12-31`, v2 `2026-01-01..False`) và kiểm chứng `get_param_value(code, target_date=...)` trả đúng giá trị ép kiểu theo ngày, trả `default` khi ngoài khoảng hiệu lực. |
| `TC-BASE-05` | State machine, Bất biến lịch sử & Audit | Kiểm tra `draft -> active` điền `activated_by_id`/`activated_at`; khi `active` cấm sửa `code`/`version`/`value_type`/`value_raw`/`effective_from` và cấm `unlink()`; `active -> archived` điền `archived_by_id`/`archived_at`; khi `archived` cấm mọi `write`/`unlink`; `action_create_new_version()` sinh bản `draft` với `version = max + 1`. |
| `TC-BASE-06` | Kiểm thử XML View, Menu & Nâng cấp (`install` + `upgrade`) | Kiểm tra `ir.ui.view` của `tbu.system.parameter` render sạch bằng `Form` / `get_views`, không dùng `<tree>`/`attrs`/`states`; kiểm tra `menu_tbu_root` và `menu_tbu_system_parameter` tồn tại; đảm bảo test suite chạy PASS ở cả `-Mode install` và `-Mode upgrade`. |
