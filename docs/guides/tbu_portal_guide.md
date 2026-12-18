# Hướng dẫn sử dụng Module `tbu_portal` (P07a — Shell Cổng Sinh viên & Giảng viên TBU-UIS)

> **Phạm vi:** Hướng dẫn truy cập và sử dụng cổng thông tin web (`/my/tbu*`) cho **Sinh viên (Portal)** và **Giảng viên (Portal)**; cùng các lưu ý cấu hình, kiểm soát bảo mật (chống IDOR, chặn `403`) và danh sách điểm mở rộng QWeb (Extension Hooks) dành cho **Quản trị / Phòng Đào tạo** và các module kế tiếp (`P07b`, `P08`, `P09`).  
> **Lưu ý kiến trúc:** `tbu_portal` không tạo menu backend mới dưới `TBU-UIS` và không tạo bảng dữ liệu mới; toàn bộ thông tin trên cổng được đọc trực tiếp từ hồ sơ ở `tbu_people` theo đúng phiên đăng nhập hiện tại.

---

## 1. Hướng dẫn cho **Sinh viên (Portal)**

### 1.1. Cách truy cập Cổng Sinh viên
1. Đăng nhập vào hệ thống bằng tài khoản Portal Sinh viên (thuộc nhóm `tbu_base.group_tbu_student`).
2. Sau khi đăng nhập, bạn có thể mở cổng theo một trong các cách sau:
   - Tại trang chủ Portal **`/my/home`**, bấm vào thẻ **`Cổng Sinh viên TBU-UIS`** (*"Thông tin học vụ, lịch học, kết quả học tập và học phí"*).
   - Truy cập đường dẫn **`/my/tbu`**: hệ thống tự động chuyển hướng sang **`/my/tbu/student`**.
   - Truy cập trực tiếp **`/my/tbu/student`** (hoặc **`/my/tbu/student/<id>`** với đúng ID hồ sơ của chính bạn).
3. Giao diện cổng hiển thị thanh điều hướng bên trái (gồm **`Họ và tên`**, **`Mã sinh viên`** và mục **`Tổng quan & Hồ sơ`**) cùng breadcrumb **`Cổng Sinh viên`**.

### 1.2. Các thông tin được xem (Chỉ đọc)
Trên trang **`Cổng Sinh viên`**, thông tin được chia thành 2 thẻ chỉ đọc:
- **Thẻ `Thông tin học vụ`:**
  - **`Mã sinh viên`**, **`Họ và tên`**, **`Trạng thái học vụ`** (hiển thị dạng nhãn trạng thái), **`Khoa`**, **`Ngành`**, **`Khóa tuyển sinh`**, **`Lớp hành chính`**, **`Ngày nhập học`**, **`Email trường`**.
- **Thẻ `Thông tin liên hệ cá nhân`:**
  - **`Ngày sinh`**, **`Giới tính`**, **`Điện thoại`**, **`Email cá nhân`**, **`Địa chỉ hiện tại`**.
  - **`Số CCCD/CMND`** *(chỉ hiển thị khi hồ sơ đã có số CCCD/CMND)*: được **che mờ bảo mật**, chỉ hiển thị 4 ký tự cuối (ví dụ: `********8901`).

### 1.3. Tính chất chỉ đọc & Cô lập tài khoản
- **Chỉ đọc hoàn toàn:** Toàn bộ các trang của `tbu_portal` chỉ hỗ trợ xem (`GET`), không có nút hay biểu mẫu chỉnh sửa. Nếu gửi yêu cầu `POST` tới `/my/tbu/student`, hệ thống từ chối (`405 Method Not Allowed`). Khi cần điều chỉnh thông tin học vụ hoặc liên hệ cá nhân, Sinh viên liên hệ **`Phòng Đào tạo`** để cập nhật trên **`Hồ sơ Sinh viên`**.
- **Cô lập dữ liệu theo phiên đăng nhập:** Hệ thống luôn xác định Sinh viên từ chính tài khoản đang đăng nhập và bỏ qua mọi tham số trên URL như `?student_id=...` hay `?user_id=...`. Nếu cố tình mở `/my/tbu/student/<id>` của sinh viên khác hoặc truy cập vùng `/my/tbu/lecturer*`, hệ thống sẽ chặn ngay với mã lỗi **`403 Forbidden`**.

---

## 2. Hướng dẫn cho **Giảng viên (Portal)**

### 2.1. Cách truy cập Cổng Giảng viên
1. Đăng nhập vào hệ thống bằng tài khoản Portal Giảng viên (thuộc nhóm `tbu_base.group_tbu_lecturer`).
2. Mở cổng bằng một trong các cách sau:
   - Tại trang chủ Portal **`/my/home`**, bấm vào thẻ **`Cổng Giảng viên TBU-UIS`** (*"Hồ sơ công tác, lịch giảng dạy và nhập điểm lớp học phần"*).
   - Truy cập đường dẫn **`/my/tbu`**: hệ thống tự động chuyển hướng sang **`/my/tbu/lecturer`**.
   - Truy cập trực tiếp **`/my/tbu/lecturer`** (hoặc **`/my/tbu/lecturer/<id>`** với đúng ID hồ sơ của chính bạn).
3. Giao diện cổng hiển thị thanh điều hướng bên trái (gồm **`Họ và tên`**, **`Mã giảng viên`** và mục **`Tổng quan & Hồ sơ`**) cùng breadcrumb **`Cổng Giảng viên`**.

### 2.2. Hồ sơ công tác chỉ đọc
Trên trang **`Cổng Giảng viên`**, thẻ **`Thông tin công tác`** hiển thị các trường chỉ đọc sau:
- **`Mã giảng viên`**, **`Họ và tên`**, **`Học hàm`**, **`Học vị`**, **`Loại giảng viên`**, **`Trạng thái công tác`**, **`Khoa`**, **`Bộ môn`**, **`Email công tác`**, **`Điện thoại công tác`**, **`Phòng làm việc`**.
- **`Số CCCD/CMND`** *(nếu có)*: hiển thị dạng **che mờ 4 ký tự cuối** (ví dụ: `********1234`).

### 2.3. Tính chất chỉ đọc & Cô lập tài khoản
- Toàn bộ giao diện ở chế độ **chỉ đọc (`GET`)**, không cho phép tự sửa thông tin công tác qua Portal và không hiển thị các thông tin nội bộ như `Hồ sơ nhân sự (HR)` (`employee_id`) hay `Ghi chú nội bộ` (`note`).
- Hệ thống bỏ qua mọi tham số query string (`?lecturer_id=...`, `?user_id=...`). Truy cập `/my/tbu/lecturer/<id>` của giảng viên khác hoặc truy cập `/my/tbu/student*` đều bị chặn **`403 Forbidden`**.

---

## 3. Lưu ý Cấu hình, Bảo mật & Mở rộng cho **Quản trị / Phòng Đào tạo**

### 3.1. Điều kiện để tài khoản Portal vào được Cổng TBU-UIS
Một tài khoản `res.users` chỉ truy cập được `/my/tbu/student` hoặc `/my/tbu/lecturer` khi thỏa mãn **đồng thời** tất cả điều kiện sau:
1. Đã đăng nhập (không phải Public user) và là **tài khoản Portal** (`share = True`).
2. Thuộc **duy nhất một** trong hai nhóm quyền:
   - `tbu_base.group_tbu_student` *(và không đồng thời thuộc `tbu_base.group_tbu_lecturer`)* để vào **Cổng Sinh viên**; hoặc
   - `tbu_base.group_tbu_lecturer` *(và không đồng thời thuộc `tbu_base.group_tbu_student`)* để vào **Cổng Giảng viên**.
3. Tài khoản đó đã được gắn vào trường `user_id` của đúng một hồ sơ **`tbu.student`** hoặc **`tbu.lecturer`** đang ở trạng thái **`Đang sử dụng` (`active = True`)**.

> **Khuyến nghị vận hành:** Sử dụng wizard **`Cấp tài khoản Portal (Sandbox)`** trong `tbu_people` để bảo đảm tài khoản được tạo đúng chuẩn `share = True`, đúng nhóm quyền và liên kết `user_id` hợp lệ. Nếu hồ sơ vẫn `active = True` nhưng thay đổi `Trạng thái học vụ` / `Trạng thái công tác`, người dùng vẫn vào xem cổng ở chế độ chỉ đọc; khi hồ sơ bị **Lưu trữ (`active = False`)**, quyền vào cổng lập tức bị khóa (`403`).

### 3.2. Ma trận hành vi chặn & Kiểm soát truy cập HTTP

| Đối tượng / Tình huống truy cập | `/my/home` | `/my/tbu` | `/my/tbu/student` / `/my/tbu/lecturer` | `/my/tbu/.../<id>` |
|---|---|---|---|---|
| **Chưa đăng nhập (Anonymous)** | `303` -> `/web/login` | `303` -> `/web/login` | `303` -> `/web/login` | `303` -> `/web/login` |
| **Internal user** (`share = False`, gồm `Admin kỹ thuật`, `Phòng Đào tạo`, `Lãnh đạo Khoa`, `Kế toán`) | `200` *(không thấy thẻ TBU-UIS)* | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` |
| **Plain Portal user** *(chỉ có `base.group_portal`, chưa gán nhóm SV/GV)* | `200` *(không thấy thẻ TBU-UIS)* | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` |
| **User thuộc nhóm SV/GV nhưng chưa gắn hồ sơ hoặc hồ sơ `active = False`** | `200` *(thẻ theo nhóm quyền)* | `403 Forbidden` | `403 Forbidden` | `403 Forbidden` |
| **Sinh viên / Giảng viên truy cập chéo vai trò hoặc IDOR** *(ID hồ sơ khác, `-1`, `999999`)* | `200` *(chỉ thấy thẻ vai trò mình)* | `303` về cổng của mình | `403` nếu sai vai trò; `200` nếu cùng vai trò *(bỏ qua `?student_id=` / `?lecturer_id=`)* | `403 Forbidden` *(0 rò rỉ thông tin)* |
| **URL sai định dạng số nguyên** *(vd `/my/tbu/student/abc`)* | — | — | — | `404 Not Found` |

> **Nguyên tắc Zero-Sudo & Bảo vệ Field ACL:** `TbuPortalController` chạy hoàn toàn dưới ngữ cảnh `request.env.user` (không dùng `.sudo()`). Các trường bị khóa bởi `field.groups` trong `tbu_people` (`faculty_id`, `major_id`, `cohort_id`, `admin_class_id`, `department_id`, `employee_id`, `note`) và `tbu.system.parameter` không được truy vấn trên luồng Portal; giao diện chỉ đọc các nhãn an toàn (`faculty_name`, `major_name`, `cohort_name`, `admin_class_name`, `department_name`).

### 3.3. Danh sách QWeb Extension Hooks & Controller Helpers cho `P07b`, `P08`, `P09`

Các module nghiệp vụ Portal tiếp theo (`tbu_enrollment` — `P07b`, `tbu_grading` — `P08`, `tbu_finance` — `P09`) mở rộng giao diện từ các điểm neo chuẩn trong `views/tbu_portal_templates.xml` và các helper trong `controllers/portal.py` (`TbuPortalController`):

1. **QWeb Extension Hooks (`views/tbu_portal_templates.xml`):**
   - **Breadcrumb (`portal.portal_breadcrumbs`):** Kế thừa theo XPath `//ol[hasclass('o_portal_submenu')]` (`position="inside"`) để gắn đường dẫn con dưới **`Cổng Sinh viên`** (`/my/tbu/student`) hoặc **`Cổng Giảng viên`** (`/my/tbu/lecturer`).
   - **Shell chung (`tbu_portal.portal_tbu_shell`):**
     - `#tbu_portal_sidebar_links` (`<ul id="tbu_portal_sidebar_links">`): danh sách điều hướng sidebar chung.
     - `#tbu_portal_student_sidebar_links` (`<li id="tbu_portal_student_sidebar_links">`, chỉ hiển thị khi `tbu_role == 'student'`): điểm gắn mục menu sidebar cho Sinh viên (`P07b`, `P08`, `P09`).
     - `#tbu_portal_lecturer_sidebar_links` (`<li id="tbu_portal_lecturer_sidebar_links">`, chỉ hiển thị khi `tbu_role == 'lecturer'`): điểm gắn mục menu sidebar cho Giảng viên (`P07b`, `P08`).
     - `#tbu_portal_main_content` (`<main id="tbu_portal_main_content">`): vùng nội dung chính của shell.
   - **Dashboard Sinh viên (`tbu_portal.portal_tbu_student_dashboard`):**
     - `#tbu_portal_student_cards` (`<div id="tbu_portal_student_cards">`): điểm chèn các thẻ chức năng Sinh viên (`P07b` Đăng ký tín chỉ & Thời khóa biểu, `P08` Kết quả học tập, `P09` Học phí).
   - **Dashboard Giảng viên (`tbu_portal.portal_tbu_lecturer_dashboard`):**
     - `#tbu_portal_lecturer_cards` (`<div id="tbu_portal_lecturer_cards">`): điểm chèn các thẻ chức năng Giảng viên (`P07b` Lịch giảng dạy, `P08` Nhập điểm lớp học phần).

2. **Controller Helpers (`TbuPortalController` trong `controllers/portal.py`):**
   - Kiểm tra vai trò: `_is_tbu_portal_student()`, `_is_tbu_portal_lecturer()`.
   - Kiểm tra & lấy hồ sơ chống IDOR: `_require_tbu_student(student_id=None)`, `_require_tbu_lecturer(lecturer_id=None)`.
   - Chuẩn bị dữ liệu render shell: `_prepare_tbu_student_portal_values(...)`, `_prepare_tbu_lecturer_portal_values(...)`.
