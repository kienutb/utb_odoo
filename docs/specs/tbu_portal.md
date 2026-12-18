# Đặc tả Kỹ thuật Module `tbu_portal` (P07a — Shell Cổng Sinh viên & Giảng viên TBU-UIS)

- **Mã hạng mục:** `P07a` (`Release 1`)
- **Tên kỹ thuật module:** `tbu_portal`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_portal\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P04 (tbu_people)` (kéo theo bắc cầu `tbu_catalog`, `tbu_base`, `portal`, `hr`, `auth_signup`, `http_routing`, `mail`, `web`)
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG DUYỆT TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 & dự án (CHỈ ĐỌC):**
  - `server/odoo/addons/portal/controllers/portal.py` (`CustomerPortal`, `_prepare_portal_layout_values`, `home`, `security`)
  - `server/odoo/addons/portal/views/portal_templates.xml` (`portal.portal_layout`, `portal.portal_my_home`, `portal.portal_breadcrumbs`, `#oe_structure_portal_my_home_1`, `.o_portal_docs`, `#portal_cards`, `ol.o_portal_submenu`)
  - `server/odoo/addons/portal/__manifest__.py` (xác nhận `portal` hoạt động độc lập không cần phụ thuộc `website`)
  - `server/odoo/http/routing_map.py` (`Controller`, `@http.route`) & `server/odoo/http/dispatcher.py` (`HttpDispatcher`, kiểm tra CSRF tự động trên unsafe methods, xử lý `SessionExpiredException` và `HTTPException`)
  - `server/odoo/http/requestlib.py` (`request.redirect` mặc định trả HTTP `303`) & `server/odoo/addons/http_routing/models/ir_http.py` (`_handle_error` giữ nguyên HTTP `403` cho `Forbidden` và `404` cho `NotFound`)
  - `server/odoo/addons/base/models/ir_http.py` (`_auth_method_user`, `SignedIntConverter`)
  - `server/odoo/tests/common.py` (`HttpCase`, `authenticate`, `url_open`, `csrf_token`)
  - `custom_addons/tbu_people/models/res_users.py` (`_get_tbu_student`, `_get_tbu_lecturer`), `tbu_student.py`, `tbu_lecturer.py`, `security/ir.access.csv`

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Không vòng phụ thuộc)

```mermaid
flowchart LR
  TB["tbu_base (P01)"] --> TC["tbu_catalog (P02)"]
  TC --> TP["tbu_people (P04)"]
  TP --> TO["tbu_portal (P07a - Shell)"]
  TO --> TE["tbu_enrollment (P07b)"]
  TE --> TG["tbu_grading (P08)"]
  TE --> TF["tbu_finance (P09)"]
```

- **`depends` trong `__manifest__.py`:** `['tbu_people']`
  - `tbu_people` đã khai báo phụ thuộc `['tbu_catalog', 'hr', 'portal']` (và `tbu_catalog` phụ thuộc `tbu_base`), do đó toàn bộ lớp quyền `tbu_base.group_tbu_*`, model `tbu.student`, `tbu.lecturer`, helper `res.users._get_tbu_student()` / `_get_tbu_lecturer()`, và khung `portal` (`CustomerPortal`, `portal.portal_layout`, `portal.portal_my_home`, `portal.portal_breadcrumbs`) đều sẵn sàng mà không cần khai báo dư thừa.
  - **Không phụ thuộc** `website` (theo `server/odoo/addons/portal/__manifest__.py`, module `portal` không phụ thuộc `website`).
  - **Không phụ thuộc** `tbu_curriculum`, `tbu_records`, `tbu_scheduling`, `tbu_enrollment`, `tbu_grading`, `tbu_finance` — bảo toàn DAG một chiều sạch tuyệt đối.
- **`application` trong `__manifest__.py`:** `False`
- **Backend Menu:** **KHÔNG tạo** backend menu mới dưới `tbu_base.menu_tbu_root` (`tbu_portal` chỉ cung cấp giao diện Portal Frontend `/my/tbu*` và QWeb templates).

### 1.2. Phạm vi Chức năng của `tbu_portal`
1. **Controller Shell & Định danh Session (`TbuPortalController(CustomerPortal)`):**
   - Cung cấp các HTTP routes chuẩn `/my/tbu`, `/my/tbu/student`, `/my/tbu/student/<int:student_id>`, `/my/tbu/lecturer`, `/my/tbu/lecturer/<int:lecturer_id>`.
   - Định danh tuyệt đối từ `request.env.user` thông qua `request.env.user._get_tbu_student()` và `request.env.user._get_tbu_lecturer()` với kiểm tra nhóm quyền tường minh (`tbu_base.group_tbu_student` / `tbu_base.group_tbu_lecturer`), **không dùng `.sudo()`**, **không tin query/form params**.
   - Cung cấp bộ helper tái sử dụng cho `P07b`, `P08`, `P09`: `_is_tbu_portal_student()`, `_is_tbu_portal_lecturer()`, `_require_tbu_student(student_id=None)`, `_require_tbu_lecturer(lecturer_id=None)`, `_prepare_tbu_student_portal_values(...)`, `_prepare_tbu_lecturer_portal_values(...)`.
2. **QWeb Portal Shell & Extension Hooks cho `P07b` / `P08` / `P09`:**
   - Mở rộng `portal.portal_my_home` bằng XPath đúng chuẩn Odoo 20.0 để chỉ hiển thị card Cổng Sinh viên cho `tbu_base.group_tbu_student` và card Cổng Giảng viên cho `tbu_base.group_tbu_lecturer` (user Portal thường và Internal user không thấy card TBU-UIS).
   - Mở rộng `portal.portal_breadcrumbs` để hiển thị breadcrumb cho các trang TBU-UIS.
   - Cung cấp layout shell `tbu_portal.portal_tbu_shell`, trang dashboard Sinh viên `tbu_portal.portal_tbu_student_dashboard` và trang dashboard Giảng viên `tbu_portal.portal_tbu_lecturer_dashboard` với các XPath hook ổn định: `#tbu_portal_sidebar_links`, `#tbu_portal_student_sidebar_links`, `#tbu_portal_lecturer_sidebar_links`, `#tbu_portal_student_cards`, `#tbu_portal_lecturer_cards`.

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`)
- **KHÔNG** tạo bảng/model ORM mới (không tạo `portal.entry` record riêng vì `portal.entry` trong Odoo 20 cho `base.group_everyone` đọc công khai).
- **KHÔNG** xây dựng nghiệp vụ đăng ký tín chỉ / thời khóa biểu (`P07b`), bảng điểm / nhập điểm (`P08`), hay hóa đơn / công nợ học phí (`P09`).
- **KHÔNG** cho phép Sinh viên hoặc Giảng viên tự sửa thông tin hồ sơ học vụ/nhân sự qua `tbu_portal` (toàn bộ route `tbu_portal` chỉ đọc `methods=['GET']`, `readonly=True`).

---

## 2. Sơ đồ Kiến trúc Định danh Session, Chống IDOR & Quan hệ Thực thể

### 2.1. Sơ đồ Thực thể Tham chiếu (`erDiagram` — Chỉ đọc từ `tbu_people`, không tạo bảng mới)

```mermaid
erDiagram
    res_users ||--o| tbu_student : "user_id (unique, active=True)"
    res_users ||--o| tbu_lecturer : "user_id (unique, active=True)"
    res_users }o--o{ res_groups : "group_tbu_student / group_tbu_lecturer"

    res_users {
        int id PK
        varchar login
        boolean share "True for Portal"
    }

    tbu_student {
        int id PK
        varchar student_code
        varchar name
        int user_id FK
        varchar faculty_name "safe computed label"
        varchar major_name "safe computed label"
        varchar cohort_name "safe computed label"
        varchar admin_class_name "safe computed label"
        varchar academic_status
        boolean active
    }

    tbu_lecturer {
        int id PK
        varchar lecturer_code
        varchar name
        int user_id FK
        varchar faculty_name "safe computed label"
        varchar department_name "safe computed label"
        varchar academic_title
        varchar degree
        varchar lecturer_type
        varchar employment_status
        boolean active
    }
```

### 2.2. Luồng Kiểm soát Định danh Session & Chống IDOR

```mermaid
flowchart TD
    REQ["HTTP Request /my/tbu*"] --> AUTH{"auth='user'<br/>Đã đăng nhập?"}
    AUTH -- "Chưa (Anonymous)" --> LOGIN["303 Redirect -> /web/login?redirect=..."]
    AUTH -- "Đã đăng nhập" --> ROLE{"Kiểm tra nhóm<br/>request.env.user"}
    ROLE -- "Plain Portal / Internal" --> DENY403["403 Forbidden (Zero info leak)"]
    ROLE -- "group_tbu_student" --> GET_STU["request.env.user._get_tbu_student()<br/>(KHÔNG .sudo(), bỏ qua query ?student_id=)"]
    ROLE -- "group_tbu_lecturer" --> GET_LEC["request.env.user._get_tbu_lecturer()<br/>(KHÔNG .sudo(), bỏ qua query ?lecturer_id=)"]
    GET_STU --> CHK_STU{"Hồ sơ active tồn tại<br/>& path student_id khớp?"}
    CHK_STU -- "Không / IDOR != current_student.id" --> DENY403
    CHK_STU -- "Khớp" --> RENDER_STU["200 OK: Render student_dashboard<br/>(chỉ đọc trường an toàn)"]
    GET_LEC --> CHK_LEC{"Hồ sơ active tồn tại<br/>& path lecturer_id khớp?"}
    CHK_LEC -- "Không / IDOR != current_lecturer.id" --> DENY403
    CHK_LEC -- "Khớp" --> RENDER_LEC["200 OK: Render lecturer_dashboard<br/>(chỉ đọc trường an toàn)"]
```

---

## 3. Data Dictionary & Hợp đồng Dữ liệu An toàn

### 3.1. Mô hình Dữ liệu của `tbu_portal`
- **`tbu_portal` không tạo model dữ liệu lưu trữ mới** (`0` bảng PostgreSQL mới).
- Mọi dữ liệu hiển thị đều đọc qua ORM của `request.env.user` (tuân thủ nguyên tắc `ir.access.csv` và `field.groups` đã chốt tại `tbu_people`).
- **Cảnh báo bảo mật quan trọng về `tbu.system.parameter`:** Theo `docs/specs/tbu_base.md`, nhóm `group_tbu_student` và `group_tbu_lecturer` bị **Default-Deny** trên `tbu.system.parameter`. Do đó `tbu_portal` **KHÔNG** truy vấn `tbu.system.parameter` trong luồng render Portal để giữ tuyệt đối `0` lần gọi `.sudo()`.

### 3.2. Hợp đồng Trường được Phép đọc & Trường Cấm truy cập (`tbu_people` Field ACL)

Vì controller và QWeb template chạy dưới ngữ cảnh `request.env.user` (KHÔNG `.sudo()`), truy cập vào các trường bị khóa bởi `field.groups` trong `custom_addons/tbu_people/models/` sẽ lập tức gây `AccessError` (dẫn tới HTTP `500` nếu lộ vào QWeb). A2 và A3 BẮT BUỘC tuân thủ bảng sau:

| Model | Nhóm Session | Trường AN TOÀN được phép render trong QWeb/Controller | Trường CẤM truy cập (`field.groups` chặn -> gây `AccessError`) |
|---|---|---|---|
| `tbu.student` | `tbu_base.group_tbu_student` | `id`, `student_code`, `name`, `display_name`, `faculty_name`, `major_name`, `cohort_name`, `admin_class_name`, `admission_date`, `academic_status`, `school_email`, `date_of_birth`, `gender`, `personal_phone`, `personal_email`, `current_address` | **`faculty_id`**, **`major_id`**, **`cohort_id`**, **`admin_class_id`**, **`note`** |
| `tbu.lecturer` | `tbu_base.group_tbu_lecturer` | `id`, `lecturer_code`, `name`, `display_name`, `faculty_name`, `department_name`, `academic_title`, `degree`, `lecturer_type`, `employment_status`, `work_email`, `work_phone`, `office_room`, `date_of_birth`, `gender`, `personal_phone`, `personal_email`, `address` | **`employee_id`**, **`faculty_id`**, **`department_id`**, **`note`** |

> **Quy tắc hiển thị CCCD (`national_id`):** Mặc dù `tbu_people` cho phép chủ sở hữu tự đọc `national_id` của chính mình, giao diện tổng quan `/my/tbu/student` và `/my/tbu/lecturer` **không hiển thị nguyên văn số CCCD** (hoặc nếu hiển thị chỉ hiển thị dạng che mờ 4 số cuối qua helper Python trên controller, ví dụ `********1234`, nhằm giảm thiểu rủi ro lộ thông tin qua màn hình dùng chung).

### 3.3. Thiết kế Chi tiết `TbuPortalController` (`controllers/portal.py`)

Kế thừa `CustomerPortal` từ `odoo.addons.portal.controllers.portal`:

#### A. Các Helper Chuẩn (Public/Protected API cho `P07b`, `P08`, `P09`)

1. **`_is_tbu_portal_student(self)` -> `bool`:**
   - Lấy `user = request.env.user`.
   - Trả về `True` khi và chỉ khi:
     - `not user._is_public()`
     - `bool(user.share)` (đảm bảo là tài khoản Portal, không phải Internal)
     - `user.has_group('tbu_base.group_tbu_student')`
     - `not user.has_group('tbu_base.group_tbu_lecturer')`
2. **`_is_tbu_portal_lecturer(self)` -> `bool`:**
   - Lấy `user = request.env.user`.
   - Trả về `True` khi và chỉ khi:
     - `not user._is_public()`
     - `bool(user.share)`
     - `user.has_group('tbu_base.group_tbu_lecturer')`
     - `not user.has_group('tbu_base.group_tbu_student')`
3. **`_require_tbu_student(self, student_id=None)` -> `tbu.student`:**
   - Nếu `not self._is_tbu_portal_student()`: `raise Forbidden()`.
   - Gọi `student = request.env.user._get_tbu_student()` (tuyệt đối không `.sudo()`).
   - Nếu `not student`: `raise Forbidden()` (chặn user Portal có nhóm `group_tbu_student` nhưng chưa được gắn hồ sơ active hoặc hồ sơ đã bị lưu trữ `active=False`).
   - Nếu `student_id is not None and student.id != student_id`: `raise Forbidden()` (chống IDOR tường minh; không trả `404` để tránh dò ID tồn tại/không tồn tại).
   - Trả về `student`.
4. **`_require_tbu_lecturer(self, lecturer_id=None)` -> `tbu.lecturer`:**
   - Nếu `not self._is_tbu_portal_lecturer()`: `raise Forbidden()`.
   - Gọi `lecturer = request.env.user._get_tbu_lecturer()` (tuyệt đối không `.sudo()`).
   - Nếu `not lecturer`: `raise Forbidden()`.
   - Nếu `lecturer_id is not None and lecturer.id != lecturer_id`: `raise Forbidden()`.
   - Trả về `lecturer`.
5. **`_mask_national_id(self, national_id)` -> `str`:**
   - Helper thuần túy: nếu `national_id` có chuỗi hợp lệ độ dài `>= 4`, trả về `'*' * (len(val) - 4) + val[-4:]`; ngược lại trả `''`.
6. **`_prepare_tbu_student_portal_values(self, student, page_name='tbu_student_dashboard', active_nav='overview', **kw)` -> `dict`:**
   - Khởi tạo `values = self._prepare_portal_layout_values()`
   - Cập nhật:
     - `'page_name': page_name`
     - `'tbu_role': 'student'`
     - `'tbu_portal_active_nav': active_nav`
     - `'student': student`
     - `'masked_national_id': self._mask_national_id(student.national_id)`
     - `'tbu_portal_home_url': '/my/tbu/student'`
   - Các module downstream (`P07b`, `P08`, `P09`) có thể override method này qua `super()` để chèn số liệu tóm tắt lên dashboard Sinh viên.
7. **`_prepare_tbu_lecturer_portal_values(self, lecturer, page_name='tbu_lecturer_dashboard', active_nav='overview', **kw)` -> `dict`:**
   - Khởi tạo `values = self._prepare_portal_layout_values()`
   - Cập nhật:
     - `'page_name': page_name`
     - `'tbu_role': 'lecturer'`
     - `'tbu_portal_active_nav': active_nav`
     - `'lecturer': lecturer`
     - `'masked_national_id': self._mask_national_id(lecturer.national_id)`
     - `'tbu_portal_home_url': '/my/tbu/lecturer'`

#### B. Bảng Chi tiết 5 HTTP Routes

Tất cả 5 routes đều khai báo: `type='http'`, `auth='user'`, `methods=['GET']`, `website=True`, `readonly=True`.

| Route | Tên hàm | Đầu vào | Logic xử lý & Chống IDOR | Kết quả trả về |
|---|---|---|---|---|
| `/my/tbu` | `tbu_portal_index(self, **kw)` | `**kw` (bỏ qua hoàn toàn mọi param giả mạo) | Nếu `_is_tbu_portal_student()` và `_get_tbu_student()` tồn tại -> `request.redirect('/my/tbu/student')`. Nếu `_is_tbu_portal_lecturer()` và `_get_tbu_lecturer()` tồn tại -> `request.redirect('/my/tbu/lecturer')`. Mọi trường hợp còn lại -> `raise Forbidden()`. | `303` tới `/my/tbu/student` hoặc `/my/tbu/lecturer`; hoặc `403 Forbidden` |
| `/my/tbu/student` | `tbu_student_dashboard(self, **kw)` | `**kw` (bỏ qua hoàn toàn `?student_id=`, `?user_id=`, `?lecturer_id=`) | `student = self._require_tbu_student()`. Chuẩn bị values qua `_prepare_tbu_student_portal_values(student, **kw)`. | `200 OK` render `tbu_portal.portal_tbu_student_dashboard` (hoặc `403`) |
| `/my/tbu/student/<int:student_id>` | `tbu_student_detail_guard(self, student_id, **kw)` | `int student_id`, `**kw` | `student = self._require_tbu_student(student_id=student_id)`. Nếu `student_id != student.id` -> `403 Forbidden`. Nếu khớp -> render cùng dashboard SV của chính `student`. | `200 OK` nếu `student_id == current_student.id`; `403 Forbidden` nếu khác; `404` nếu path không phải số nguyên |
| `/my/tbu/lecturer` | `tbu_lecturer_dashboard(self, **kw)` | `**kw` (bỏ qua hoàn toàn `?lecturer_id=`, `?user_id=`, `?student_id=`) | `lecturer = self._require_tbu_lecturer()`. Chuẩn bị values qua `_prepare_tbu_lecturer_portal_values(lecturer, **kw)`. | `200 OK` render `tbu_portal.portal_tbu_lecturer_dashboard` (hoặc `403`) |
| `/my/tbu/lecturer/<int:lecturer_id>` | `tbu_lecturer_detail_guard(self, lecturer_id, **kw)` | `int lecturer_id`, `**kw` | `lecturer = self._require_tbu_lecturer(lecturer_id=lecturer_id)`. Nếu `lecturer_id != lecturer.id` -> `403 Forbidden`. Nếu khớp -> render cùng dashboard GV của chính `lecturer`. | `200 OK` nếu `lecturer_id == current_lecturer.id`; `403 Forbidden` nếu khác; `404` nếu path không phải số nguyên |

> **Lưu ý về route không khớp kiểu `<int:...>` (vd `/my/tbu/student/abc`):** Vì `ir.http` dùng `SignedIntConverter` (`regex = r'-?\d+'`) cho `<int:...>`, path `/my/tbu/student/abc` không khớp rule nào và Odoo tự trả `404 Not Found`; còn `/my/tbu/student/-1` hay `/my/tbu/student/0` khớp `SignedIntConverter`, đi vào `_require_tbu_student(student_id=-1)` và bị chặn trả `403 Forbidden`. Cả hai trường hợp đều **không bao giờ** gây `500 Internal Server Error`.

---

## 4. Ràng buộc Dữ liệu, Kiểm soát Lỗi & Bảo mật HTTP

### 4.1. Ràng buộc ORM / DB
- `tbu_portal` không thêm bảng hay ràng buộc DB mới.
- Mọi ràng buộc tách biệt Portal vs Internal (`disjoint_ids` trên `res.groups`), cấm gắn trùng SV và GV (`_check_tbu_portal_disjoint_roles` trên `res.users`), và unique `user_id` trên `tbu.student` / `tbu.lecturer` tiếp tục được đảm bảo ở tầng DB/ORM của `tbu_base` và `tbu_people`.

### 4.2. Quy tắc An toàn HTTP & CSRF
1. **Không có route đọc dựa trên tham số đầu vào:** Không chấp nhận `student_id`, `lecturer_id`, `user_id`, `partner_id` từ query string hay POST body để đổi ngữ cảnh người dùng.
2. **Read-only Shell (`methods=['GET']`, `readonly=True`):**
   - Toàn bộ 5 routes của `tbu_portal` chỉ nhận `GET`. Nếu client gửi `POST` tới `/my/tbu/student` (kể cả thiếu CSRF token), Werkzeug routing trả `405 Method Not Allowed` (không thực thi nghiệp vụ và không gây `500`).
   - Mọi route `POST` sẽ bổ sung ở `P07b`, `P08`, `P09` BẮT BUỘC giữ mặc định `csrf=True` của Odoo `@http.route` và nhúng `<input type="hidden" name="csrf_token" t-att-value="request.csrf_token()"/>` trong mọi form QWeb.
3. **Không dùng `auth='public'` cho bất kỳ route `/my/tbu*` nào:** Tất cả bắt buộc `auth='user'`.
4. **Không dùng `.sudo()` trong controller hay QWeb:** Bảo đảm `ir.access.csv` và `field.groups` của `tbu_people` là lớp khóa cuối cùng ở tầng ORM ngay cả khi có sai sót ở tầng hiển thị.
5. **Chống lộ thông tin qua thông báo lỗi:** Khi từ chối truy cập (`Forbidden()`), tuyệt đối không in ra tên, mã, email hay thông tin tồn tại của hồ sơ mục tiêu (`student_id` / `lecturer_id`).

---

## 5. State Machine / Vòng đời Phiên & Điều hướng Portal

```mermaid
stateDiagram-v2
    [*] --> Anonymous : Chưa có session uid
    Anonymous --> LoginRedirect : GET /my/tbu*\n[auth='user' -> 303 /web/login]
    Anonymous --> Authenticated : Đăng nhập thành công

    state Authenticated {
        [*] --> RoleCheck
        RoleCheck --> PlainOrInternal : Không thuộc SV/GV\nhoặc thiếu hồ sơ active
        RoleCheck --> StudentSession : group_tbu_student\n+ tbu.student active
        RoleCheck --> LecturerSession : group_tbu_lecturer\n+ tbu.lecturer active

        PlainOrInternal --> Forbidden403 : GET /my/tbu* -> 403
        StudentSession --> StudentDashboard : GET /my/tbu -> 303 /my/tbu/student\nGET /my/tbu/student[/own_id] -> 200
        StudentSession --> Forbidden403 : GET /my/tbu/student/other_id\nhoặc /my/tbu/lecturer* -> 403
        LecturerSession --> LecturerDashboard : GET /my/tbu -> 303 /my/tbu/lecturer\nGET /my/tbu/lecturer[/own_id] -> 200
        LecturerSession --> Forbidden403 : GET /my/tbu/lecturer/other_id\nhoặc /my/tbu/student* -> 403
    }
```

- **Trạng thái hồ sơ trên `tbu.student.academic_status` / `tbu.lecturer.employment_status`:**
  - Khi hồ sơ vẫn `active = True`, Sinh viên/Giảng viên vẫn xem được cổng thông tin ở chế độ chỉ đọc (để theo dõi trạng thái học vụ/công tác hoặc tra cứu kết quả cũ). Việc khóa đăng ký tín chỉ khi `academic_status != 'studying'` sẽ do `tbu_enrollment` (`P07b`) kiểm soát.
  - Khi hồ sơ bị lưu trữ (`active = False`), `_get_tbu_student()` / `_get_tbu_lecturer()` trả về recordset rỗng -> controller chặn với `403 Forbidden`.

---

## 6. Ma trận Phân quyền HTTP & Chính sách `security/ir.access.csv`

### 6.1. Chính sách `security/ir.access.csv`
- Module `tbu_portal` **không định nghĩa model ORM mới** nên **không tạo file `security/ir.access.csv`** (và không cần `security/*.xml`).
- Quyền truy cập dữ liệu kế thừa nguyên vẹn từ `custom_addons/tbu_people/security/ir.access.csv` (`tbu_base.group_tbu_student` chỉ `r` trên `tbu.student` với `[('user_id', '=', user.id)]`; `tbu_base.group_tbu_lecturer` chỉ `r` trên `tbu.lecturer` với `[('user_id', '=', user.id)]`; `base.group_portal` và `base.group_user` thuần bị Default-Deny).

### 6.2. Ma trận Trạng thái HTTP cho 7 Nhóm Đối tượng

| # | Đối tượng thực hiện Request | `/my/home` | `/my/tbu` | `/my/tbu/student` | `/my/tbu/student/<id>` | `/my/tbu/lecturer` | `/my/tbu/lecturer/<id>` |
|---|---|---|---|---|---|---|---|
| 1 | **Anonymous** *(chưa đăng nhập)* | `303` -> `/web/login` | `303` -> `/web/login` | `303` -> `/web/login` | `303` -> `/web/login` | `303` -> `/web/login` | `303` -> `/web/login` |
| 2 | **Plain Portal** *(`base.group_portal` thuần)* | `200` *(không có card TBU)* | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` |
| 3 | **Internal User** *(`academic_office`, `sys_admin`, `base.group_user`)* | `200` *(không có card TBU)* | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` |
| 4 | **Sinh viên A** -> Tài nguyên **SV A** | `200` *(chỉ hiện card SV)* | `303` -> `/my/tbu/student` | `200` *(hồ sơ SV A)* | `200` *(khi `id == sv_a.id`)* | `403 Forbidden` | `403 Forbidden` |
| 5 | **Sinh viên A** -> Tài nguyên **SV B** *(IDOR)* | — | — | `200` nếu kèm `?student_id=B` *(vẫn chỉ hiện SV A, 0 dữ liệu SV B)* | `403 Forbidden` *(khi `id == sv_b.id`)* | `403 Forbidden` | `403 Forbidden` |
| 6 | **Sinh viên A** -> Route **Giảng viên** | — | — | — | — | `403 Forbidden` | `403 Forbidden` |
| 7 | **Giảng viên A** -> **GV A** / **GV B** *(IDOR)* / **SV** | `200` *(chỉ hiện card GV)* | `303` -> `/my/tbu/lecturer` | `403 Forbidden` | `403 Forbidden` | `200` *(GV A; bỏ qua `?lecturer_id=B`)* | `200` (`id == gv_a.id`) / `403` (`id == gv_b.id`) |

> *(Ghi chú: Giá trị `303` áp dụng khi gọi `url_open(..., allow_redirects=False)`; nếu `allow_redirects=True`, client sẽ theo redirect nhận `200` của `/web/login` hoặc `/my/tbu/student` / `/my/tbu/lecturer`.)*

---

## 7. Danh sách QWeb Templates / Extension Hooks (A3) & Kịch bản Kiểm thử (A4)

### 7.1. Danh sách QWeb Templates & XPath Hooks cho A3 (`views/tbu_portal_templates.xml`)

Mọi template tuân thủ chuẩn QWeb Odoo 20.0 (tuyệt đối không dùng cú pháp deprecated XML view như `<tree>`, `attrs`, `states`; dùng Bootstrap 5 và icon `oi` / FontAwesome sẵn có của `portal`).

1. **Mở rộng `portal.portal_my_home` (`tbu_portal.portal_my_home_tbu`):**
   - `inherit_id="portal.portal_my_home"`
   - XPath đã xác minh trên `server/odoo/addons/portal/views/portal_templates.xml` (dòng 227):
     ```xml
     <xpath expr="//div[hasclass('o_portal_docs')]" position="before">
     ```
   - Nội dung chèn vào `<div id="tbu_portal_my_home_cards" class="mb-4">`:
     - Khối **Sinh viên** (`groups="tbu_base.group_tbu_student"`, `id="tbu_portal_home_card_student"`): thẻ dẫn tới `href="/my/tbu/student"` với tiêu đề *"Cổng Sinh viên TBU-UIS"* và mô tả *"Thông tin học vụ, lịch học, kết quả học tập và học phí"*.
     - Khối **Giảng viên** (`groups="tbu_base.group_tbu_lecturer"`, `id="tbu_portal_home_card_lecturer"`): thẻ dẫn tới `href="/my/tbu/lecturer"` với tiêu đề *"Cổng Giảng viên TBU-UIS"* và mô tả *"Hồ sơ công tác, lịch giảng dạy và nhập điểm lớp học phần"*.
   - **Đảm bảo:** Không có nhóm TBU (`base.group_portal` thuần, `base.group_user`) -> QWeb không render bất kỳ phần tử nào của `#tbu_portal_home_card_student` hoặc `#tbu_portal_home_card_lecturer`.

2. **Mở rộng `portal.portal_breadcrumbs` (`tbu_portal.portal_breadcrumbs_tbu`):**
   - `inherit_id="portal.portal_breadcrumbs"`
   - XPath đã xác minh trên `server/odoo/addons/portal/views/portal_templates.xml` (dòng 145):
     ```xml
     <xpath expr="//ol[hasclass('o_portal_submenu')]" position="inside">
     ```
   - Thêm breadcrumb cho:
     - `page_name == 'tbu_student_dashboard'`: `<li class="breadcrumb-item active">Cổng Sinh viên</li>`
     - `page_name == 'tbu_lecturer_dashboard'`: `<li class="breadcrumb-item active">Cổng Giảng viên</li>`
   - Các module `P07b`, `P08`, `P09` kế thừa trực tiếp `portal.portal_breadcrumbs` tại `//ol[hasclass('o_portal_submenu')]` (tương tự `sale_portal_templates.xml` & `account_portal_templates.xml`) để gắn crumb `<a href="/my/tbu/student">Cổng Sinh viên</a> / <trang con>`.

3. **Shell Layout Chung (`tbu_portal.portal_tbu_shell`):**
   - Gọi `<t t-call="portal.portal_layout">`.
   - Bố cục Bootstrap 5 responsive gồm:
     - **Cột Sidebar (`col-12 col-lg-3`):**
       - Hiển thị tóm tắt định danh người dùng (`student.name` + `student.student_code` hoặc `lecturer.name` + `lecturer.lecturer_code`).
       - Danh sách điều hướng `<ul id="tbu_portal_sidebar_links" class="nav nav-pills flex-column gap-1">`:
         - Mục mặc định *Tổng quan & Hồ sơ* (`href="/my/tbu/student"` hoặc `"/my/tbu/lecturer"`, `active` khi `tbu_portal_active_nav == 'overview'`).
         - Container hook dành riêng cho module Sinh viên: `<t id="tbu_portal_student_sidebar_links" t-if="tbu_role == 'student'"/>` (hoặc `<div id="tbu_portal_student_sidebar_links" class="d-flex flex-column gap-1" t-if="tbu_role == 'student'"/>` — dùng thẻ `div`/`li` ổn định để XPath `//div[@id='tbu_portal_student_sidebar_links']` `position="inside"` luôn hợp lệ trong XML).
         - Container hook dành riêng cho module Giảng viên: `<div id="tbu_portal_lecturer_sidebar_links" class="d-flex flex-column gap-1" t-if="tbu_role == 'lecturer'"/>`.
     - **Cột Nội dung chính (`col-12 col-lg-9`, `<div id="tbu_portal_main_content">`):**
       - Chứa `<t t-out="0"/>`.

4. **Dashboard Sinh viên (`tbu_portal.portal_tbu_student_dashboard`):**
   - Gọi `<t t-call="tbu_portal.portal_tbu_shell">`.
   - Hiển thị 2 thẻ thông tin chỉ đọc (dùng duy nhất các trường an toàn ở Mục 3.2):
     - **Thông tin Học vụ:** `student.student_code`, `student.name`, `student.academic_status` (badge hiển thị nhãn lựa chọn), `student.faculty_name`, `student.major_name`, `student.cohort_name`, `student.admin_class_name`, `student.admission_date`, `student.school_email`.
     - **Thông tin Liên hệ Cá nhân:** `student.date_of_birth`, `student.gender`, `student.personal_phone`, `student.personal_email`, `student.current_address`, `masked_national_id`.
   - **Extension Hook cho P07b / P08 / P09:**
     - `<div id="tbu_portal_student_cards" class="row g-3 mt-3"/>` (nằm ở cuối vùng chính; `P07b`, `P08`, `P09` inherit `tbu_portal.portal_tbu_student_dashboard` với `<xpath expr="//div[@id='tbu_portal_student_cards']" position="inside">` để gắn các card Đăng ký tín chỉ, Thời khóa biểu, Kết quả học tập, Học phí).

5. **Dashboard Giảng viên (`tbu_portal.portal_tbu_lecturer_dashboard`):**
   - Gọi `<t t-call="tbu_portal.portal_tbu_shell">`.
   - Hiển thị thông tin công tác chỉ đọc (dùng duy nhất các trường an toàn ở Mục 3.2):
     - `lecturer.lecturer_code`, `lecturer.name`, `lecturer.academic_title`, `lecturer.degree`, `lecturer.lecturer_type`, `lecturer.employment_status`, `lecturer.faculty_name`, `lecturer.department_name`, `lecturer.work_email`, `lecturer.work_phone`, `lecturer.office_room`, `masked_national_id`.
   - **Extension Hook cho P07b / P08:**
     - `<div id="tbu_portal_lecturer_cards" class="row g-3 mt-3"/>` (`P07b`/`P08` inherit `tbu_portal.portal_tbu_lecturer_dashboard` với `<xpath expr="//div[@id='tbu_portal_lecturer_cards']" position="inside">` để gắn card Lịch giảng dạy và Nhập điểm).

### 7.2. Kịch bản Kiểm thử Bắt buộc cho A4 (`tests/test_tbu_portal.py`)

Chạy bằng `scripts/run_test.ps1 -Module tbu_portal` ở cả `-Mode install` và `-Mode upgrade` trên DB tiền tố `tbu_test_*` (bắt buộc `test count > 0` và `0 failed, 0 error(s)`). Toàn bộ HTTP test kế thừa `HttpCase` với `@tagged('-at_install', 'post_install')`.

| Mã Test Case | Tên kịch bản | Cách thức kiểm thử (`HttpCase`) & Kết quả kỳ vọng |
|---|---|---|
| `TC-PRT-01` | Truy cập ẩn danh (Anonymous) | Chưa gọi `authenticate()` (`self.authenticate(None, None)`), gọi `url_open(..., allow_redirects=False)` tới `/my/tbu`, `/my/tbu/student`, `/my/tbu/student/1`, `/my/tbu/lecturer`, `/my/tbu/lecturer/1` -> tất cả trả về `303` với header `Location` chứa `/web/login`. |
| `TC-PRT-02` | Plain Portal & Internal User bị chặn trên `/my/tbu*` và không thấy card trên `/my/home` | Tạo 1 Plain Portal user (`base.group_portal`) và 1 Internal user (`tbu_base.group_tbu_academic_office`). Đăng nhập từng user -> `/my/tbu`, `/my/tbu/student`, `/my/tbu/lecturer` đều trả `403`. Gọi `/my/home` -> trả `200`, HTML không chứa `tbu_portal_home_card_student` hoặc `tbu_portal_home_card_lecturer`. |
| `TC-PRT-03` | Sinh viên A đăng nhập session thật & hiển thị đúng trường an toàn | Tạo SV A (`student_a` gắn `user_sv_a`, có đủ `cohort_id`, `major_id`, `admin_class_id`, `school_email`, `national_id='012345678901'`). `authenticate(user_sv_a.login, ...)` -> (a) `/my/home` trả `200`, chứa `tbu_portal_home_card_student` và không chứa `tbu_portal_home_card_lecturer`; (b) `/my/tbu` (`allow_redirects=False`) trả `303` tới `/my/tbu/student`; (c) `/my/tbu/student` và `/my/tbu/student/<student_a.id>` trả `200`, chứa `student_a.student_code`, `student_a.name`, `faculty_name`, `major_name`, `cohort_name`, `admin_class_name`, CCCD bị che mờ (`8901` xuất hiện, không lộ nguyên `012345678901`), không lỗi `AccessError`/`500`. |
| `TC-PRT-04` | Chống IDOR Sinh viên (SV A -> SV B) & URL bất hợp lệ | Tạo SV B (`student_b` gắn `user_sv_b`, dữ liệu phân biệt hoàn toàn). Đăng nhập SV A -> (a) `/my/tbu/student/<student_b.id>` trả `403`, body không chứa `student_b.student_code` hay `student_b.name`; (b) `/my/tbu/student?student_id=<student_b.id>&user_id=<user_sv_b.id>` trả `200` nhưng body **chỉ** chứa dữ liệu SV A, tuyệt đối không chứa `student_b.student_code` hay `student_b.name`; (c) `/my/tbu/student/999999` và `/my/tbu/student/-1` trả `403`; (d) `/my/tbu/student/not-an-id` trả `404` (tuyệt đối không `500`). |
| `TC-PRT-05` | Giảng viên A đăng nhập session thật & hiển thị đúng trường an toàn | Tạo GV A (`lecturer_a` gắn `user_gv_a`, có `faculty_id`, `department_id`, `work_email`, `office_room`). `authenticate(user_gv_a.login, ...)` -> (a) `/my/home` trả `200`, chứa `tbu_portal_home_card_lecturer` và không chứa `tbu_portal_home_card_student`; (b) `/my/tbu` (`allow_redirects=False`) trả `303` tới `/my/tbu/lecturer`; (c) `/my/tbu/lecturer` và `/my/tbu/lecturer/<lecturer_a.id>` trả `200`, chứa `lecturer_a.lecturer_code`, `lecturer_a.name`, `faculty_name`, `department_name`, không lỗi `AccessError`/`500`. |
| `TC-PRT-06` | Chống IDOR Giảng viên (GV A -> GV B) & Chặn chéo SV ↔ GV | Tạo GV B (`lecturer_b`). (a) Đăng nhập GV A -> `/my/tbu/lecturer/<lecturer_b.id>` trả `403` (0 dữ liệu GV B); `/my/tbu/lecturer?lecturer_id=<lecturer_b.id>` trả `200` chỉ chứa GV A; `/my/tbu/student` và `/my/tbu/student/<student_a.id>` trả `403`. (b) Đăng nhập SV A -> `/my/tbu/lecturer` và `/my/tbu/lecturer/<lecturer_a.id>` trả `403`. |
| `TC-PRT-07` | User Portal nhóm TBU chưa gắn hồ sơ hoặc hồ sơ bị lưu trữ (`active=False`) | Tạo `user_sv_orphan` thuộc `group_tbu_student` nhưng không có `tbu.student`, và cho `student_b.active = False` rồi đăng nhập `user_sv_b`. Gọi `/my/tbu`, `/my/tbu/student`, `/my/tbu/student/<student_b.id>` -> tất cả trả `403 Forbidden`, tuyệt đối không `500`. |
| `TC-PRT-08` | Kiểm tra HTTP Method, CSRF & Extension Hooks cho P07b/P08/P09 | Đăng nhập SV A -> (a) Gửi `POST` tới `/my/tbu/student` (không có CSRF token) -> trả `405` (hoặc `400`, tuyệt đối không `200`/`500`); (b) Gửi `POST` tới `/my/security` thiếu `csrf_token` -> trả `400` xác nhận CSRF protection đang bật; (c) Kiểm tra DOM HTML `/my/tbu/student` chứa `id="tbu_portal_sidebar_links"`, `id="tbu_portal_student_sidebar_links"`, `id="tbu_portal_student_cards"` và `/my/tbu/lecturer` chứa `id="tbu_portal_sidebar_links"`, `id="tbu_portal_lecturer_sidebar_links"`, `id="tbu_portal_lecturer_cards"`. |

---

## 8. Checklist Bàn giao Nhịp 2 & 3 (Cho Codex sau khi Spec được duyệt)

1. Khởi tạo cấu trúc trong `D:\coding\Odoo_20\custom_addons\tbu_portal\`:
   - `__manifest__.py` (`depends = ['tbu_people']`, `application = False`, `data = ['views/tbu_portal_templates.xml']`)
   - `__init__.py` (`from . import controllers`)
   - `controllers/__init__.py` (`from . import portal`)
   - `controllers/portal.py` (`TbuPortalController(CustomerPortal)`)
   - `views/tbu_portal_templates.xml`
   - `tests/__init__.py` (`from . import test_tbu_portal`)
   - `tests/test_tbu_portal.py` (`HttpCase` cài đủ `TC-PRT-01` .. `TC-PRT-08`)
2. Không tạo `security/ir.access.csv`, không tạo backend menu, không gọi `.sudo()`, không truy cập trường bị khóa `field.groups`.
3. Chạy kiểm thử bắt buộc trên cả `-Mode install` và `-Mode upgrade` qua `scripts/run_test.ps1` (`test count > 0`, `0 failed, 0 error(s)`).
