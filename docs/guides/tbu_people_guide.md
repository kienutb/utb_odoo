# Hướng dẫn sử dụng Module `tbu_people` (P04 — Hồ sơ Sinh viên, Giảng viên & Tài khoản Portal)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate P04`  
> **Phạm vi:** Hướng dẫn vận hành hồ sơ Sinh viên (`tbu.student`), hồ sơ Giảng viên (`tbu.lecturer`), gắn Cố vấn học tập trên `Lớp hành chính` (`tbu.admin.class`), vòng đời trạng thái học vụ/công tác, quy tắc Lưu trữ (Archive), quy trình cấp tài khoản Portal chế độ Sandbox (`tbu.portal.account.wizard`), và ma trận phân quyền / bảo vệ PII theo 6 vai trò trên Odoo 20.

---

## 1. Tổng quan Menu & Phạm vi Truy cập theo Vai trò

Các chức năng của `tbu_people` nằm dưới menu gốc **`TBU-UIS -> Hồ sơ Nhân sự & Sinh viên`** (bên cạnh phần mở rộng trên **`TBU-UIS -> Danh mục Đào tạo -> Tổ chức & Đào tạo -> Lớp hành chính`**):

| Đường dẫn menu | Model | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Kế toán | Giảng viên (Portal) | Sinh viên (Portal) |
|---|---|---|---|---|---|---|---|
| **Hồ sơ Nhân sự & Sinh viên -> Hồ sơ Sinh viên** | `tbu.student` | Toàn quyền (`crud`), gồm tab `Thông tin Cá nhân (PII)` & `Ghi chú nội bộ` | Chỉ đọc (`r`), **ẩn toàn bộ PII** & `Ghi chú nội bộ` | Chỉ đọc (`r`) theo `Khoa phụ trách`, **ẩn toàn bộ PII** | Chỉ đọc (`r`) trường học phí tối thiểu; **ẩn `Lớp hành chính`, `Ngày nhập học`, `Email trường cấp`, toàn bộ PII** | **Bị chặn** | Chỉ đọc (`r`) **duy nhất hồ sơ của chính mình** (gồm PII của bản thân) |
| **Hồ sơ Nhân sự & Sinh viên -> Hồ sơ Giảng viên** | `tbu.lecturer` | Toàn quyền (`crud`), gồm tab `Thông tin Cá nhân (PII)`, `Hồ sơ nhân sự (HR)` & `Ghi chú nội bộ` | Chỉ đọc (`r`), thấy `Hồ sơ nhân sự (HR)`, **ẩn toàn bộ PII** | Chỉ đọc (`r`) theo `Khoa phụ trách`, **ẩn `Hồ sơ nhân sự (HR)` & toàn bộ PII** | **Bị chặn hoàn toàn** | Chỉ đọc (`r`) **duy nhất hồ sơ của chính mình** (gồm PII của bản thân) | **Bị chặn** |
| **Hồ sơ Nhân sự & Sinh viên -> Cấp tài khoản Portal (Sandbox)** | `tbu.portal.account.wizard` | Dùng trên phiên do mình tạo (`create_uid = user.id`) | Mở wizard trên phiên do mình tạo *(xem mục 3.2 về quyền ghi hồ sơ mục tiêu)* | **Bị chặn** | **Bị chặn** | **Bị chặn** | **Bị chặn** |
| **Danh mục Đào tạo -> Tổ chức & Đào tạo -> Lớp hành chính** | `tbu.admin.class` (mở rộng) | Đọc/gắn **`Cố vấn học tập`**, xem **`Sĩ số hiện tại`** & tab **`Danh sách Sinh viên`** | Chỉ đọc **`Cố vấn học tập`**, **`Sĩ số hiện tại`** & tab **`Danh sách Sinh viên`** | Chỉ đọc **`Cố vấn học tập`**, **`Sĩ số hiện tại`** & tab **`Danh sách Sinh viên`** (theo Khoa) | **Bị chặn** | **Bị chặn** | **Bị chặn** |

> **Bảo vệ Dữ liệu Cá nhân (PII) & `res.partner`:** Các trường nhạy cảm (`Số CCCD/CMND`, `Ngày sinh`, `Giới tính`, `Số điện thoại cá nhân`, `Email cá nhân`, địa chỉ cư trú, thông tin người giám hộ) được khóa ở mức trường ORM (`field.groups`) và **không** được đồng bộ sang `Đối tác liên kết` (`res.partner`) hay `res.users`.

---

## 2. Hướng dẫn cho **Phòng Đào tạo**

### 2.1. Quản lý Hồ sơ Sinh viên (`tbu.student`)
Vào **`TBU-UIS -> Hồ sơ Nhân sự & Sinh viên -> Hồ sơ Sinh viên`**:
1. **Tab `Thông tin Học vụ & Liên kết`:**
   - **Nhóm `Đào tạo`:**
     - **`Mã sinh viên`** (`student_code`, bắt buộc): Chỉ gồm chữ cái Latin không dấu, chữ số và các dấu `_`, `-`, `.`. Hệ thống chặn trùng mã **không phân biệt chữ hoa/thường**.
     - **`Họ và tên`** (`name`, bắt buộc).
     - **`Khóa tuyển sinh`** (`cohort_id`, bắt buộc) và **`Ngành đào tạo`** (`major_id`, bắt buộc).
     - **`Khoa`** (`faculty_id`): Tự động đồng bộ theo `Ngành đào tạo` (chỉ đọc, không sửa trực tiếp).
     - **`Lớp hành chính`** (`admin_class_id`, tùy chọn): Danh sách tự lọc theo `Khóa tuyển sinh` và `Ngành đào tạo` đã chọn; nếu chọn lớp lệch Khóa hoặc lệch Ngành, hệ thống sẽ báo lỗi và không cho lưu.
     - **`Ngày nhập học`** (`admission_date`).
   - **Nhóm `Liên kết & Trạng thái`:**
     - **`Email trường cấp`** (`school_email`), **`Tài khoản Portal`** (`user_id`, chỉ đọc), **`Đối tác liên kết`** (`partner_id`, chỉ đọc), **`Đang sử dụng`** (`active`).
   - **Nhóm `Ghi chú nội bộ`:** Chỉ hiển thị và chỉnh sửa bởi **`Phòng Đào tạo`**.
2. **Tự động sinh `Đối tác liên kết` (`res.partner`):**
   - Khi tạo mới hồ sơ Sinh viên mà bỏ trống **`Đối tác liên kết`**, hệ thống tự động tạo một bản ghi `res.partner` tối giản (chỉ lưu `Họ và tên`, `Mã sinh viên` ở trường `ref`, không phải công ty, không sao chép bất kỳ dữ liệu PII nào) phục vụ liên kết tài chính/Portal về sau.
   - Không được xóa trắng **`Đối tác liên kết`** sau khi đã gắn; khi cập nhật `Họ và tên`, `Mã sinh viên` hoặc `Đang sử dụng`, hệ thống tự động đồng bộ 3 thông tin hành chính này sang `Đối tác liên kết`.
3. **Tab `Thông tin Cá nhân (PII)`:**
   - Chỉ **`Phòng Đào tạo`** (và chính Sinh viên ở tab PII của bản thân) được quyền xem và truy xuất:
     - **Nhóm `Thông tin cá nhân`:** **`Ngày sinh`** (từ `01/01/1900` đến trước ngày hiện tại, nhỏ hơn `Ngày nhập học`), **`Giới tính`** (`Nam`, `Nữ`, `Khác`), **`Nơi sinh`**, **`Dân tộc`**, **`Số CCCD/CMND`** (đúng `9` hoặc `12` chữ số, duy nhất trong toàn hệ thống), **`Ngày cấp CCCD/CMND`**, **`Nơi cấp CCCD/CMND`**.
     - **Nhóm `Liên hệ & Gia đình`:** **`Số điện thoại cá nhân`**, **`Email cá nhân`**, **`Địa chỉ thường trú`**, **`Địa chỉ tạm trú / liên hệ`**, **`Họ tên người giám hộ`**, **`Số điện thoại người giám hộ`**.
4. **Tra cứu & lọc trên danh sách:** Thanh tìm kiếm hỗ trợ tìm theo `Mã sinh viên`, `Họ và tên`, `Email trường cấp`; bộ lọc **`Đang học`**, **`Đã tốt nghiệp`**, **`Đã lưu trữ`**; nhóm theo `Khóa tuyển sinh`, `Khoa`, `Ngành đào tạo`, `Trạng thái học vụ`. *(Cột `Tài khoản Portal` trên danh sách mặc định ẩn, có thể bật trong menu chọn cột).*

### 2.2. Quản lý Hồ sơ Giảng viên (`tbu.lecturer`) & Liên kết `hr.employee`
Vào **`TBU-UIS -> Hồ sơ Nhân sự & Sinh viên -> Hồ sơ Giảng viên`**:
1. **Tab `Công tác & Nhân sự`:**
   - **Nhóm `Đơn vị & Chức danh`:**
     - **`Mã giảng viên`** (`lecturer_code`, bắt buộc): Chuẩn ký tự như mã sinh viên, duy nhất **không phân biệt chữ hoa/thường**.
     - **`Họ và tên`** (`name`, bắt buộc).
     - **`Khoa chủ quản`** (`faculty_id`, bắt buộc) và **`Bộ môn`** (`department_id`, tùy chọn — phải trực thuộc cùng `Khoa chủ quản`).
     - **`Học hàm`** (`Không`, `Phó Giáo sư`, `Giáo sư`), **`Học vị`** (`Cử nhân / Kỹ sư`, `Thạc sĩ`, `Tiến sĩ`, `Tiến sĩ khoa học`), **`Loại giảng viên`** (`Cơ hữu`, `Thỉnh giảng`).
   - **Nhóm `Liên hệ & Tài khoản`:**
     - **`Email công tác`** (`work_email`), **`Điện thoại công tác`** (`work_phone`), **`Phòng làm việc`** (`office_room`), **`Hồ sơ nhân sự (HR)`** (`employee_id`), **`Tài khoản Portal`** (`user_id`, chỉ đọc), **`Đang sử dụng`** (`active`).
   - **Nhóm `Ghi chú nội bộ`:** Chỉ hiển thị và chỉnh sửa bởi **`Phòng Đào tạo`**.
2. **Liên kết `Hồ sơ nhân sự (HR)` (`employee_id` -> `hr.employee`):**
   - `Phòng Đào tạo` có quyền **chỉ đọc tối thiểu** trên `hr.employee` để tìm và gắn **`Hồ sơ nhân sự (HR)`** tương ứng cho Giảng viên (mỗi `hr.employee` chỉ được gắn tối đa cho một Giảng viên).
   - `Phòng Đào tạo` **không** xem được các trường nhân sự nhạy cảm trên `hr.employee` (như ngày sinh HR, số tài khoản ngân hàng, lương, CCCD HR) và **không** được sửa hồ sơ HR.
   - **Quy tắc tách biệt tài khoản:** Nếu `hr.employee` đã gắn tài khoản nội bộ (`hr.employee.user_id`, ví dụ tài khoản Internal của Lãnh đạo Khoa), tài khoản đó **phải là tài khoản Internal** và **tuyệt đối tách biệt** với **`Tài khoản Portal`** (`user_id`) trên hồ sơ Giảng viên. Không bao giờ gắn tài khoản Portal vào `hr.employee.user_id`.
3. **Tab `Thông tin Cá nhân (PII)`:**
   - **Nhóm `Thông tin cá nhân`:** **`Ngày sinh`**, **`Giới tính`**, **`Số CCCD/CMND`** (9 hoặc 12 chữ số, duy nhất trong tập Giảng viên).
   - **Nhóm `Liên hệ cá nhân`:** **`Số điện thoại cá nhân`**, **`Email cá nhân`**, **`Địa chỉ cư trú cá nhân`**.
4. **Tra cứu & lọc trên danh sách:** Thanh tìm kiếm hỗ trợ tìm theo `Mã giảng viên`, `Họ và tên`, `Email công tác`; bộ lọc **`Đang công tác`**, **`Cơ hữu`**, **`Thỉnh giảng`**, **`Đã lưu trữ`**; nhóm theo `Khoa`, `Bộ môn`, `Học vị`, `Trạng thái công tác`.

### 2.3. Gắn Cố vấn học tập trên `Lớp hành chính` (`tbu.admin.class`)
Vào **`TBU-UIS -> Danh mục Đào tạo -> Tổ chức & Đào tạo -> Lớp hành chính`**:
1. Mở biểu mẫu **`Lớp hành chính`**, chọn trường **`Cố vấn học tập`** (`advisor_id`, nằm sau `Sĩ số dự kiến`).
2. **Điều kiện bắt buộc:** Giảng viên được chọn làm Cố vấn học tập phải **`Đang sử dụng`** (`active = True`) và trực thuộc **cùng Khoa** với Lớp hành chính.
3. Theo dõi **`Sĩ số hiện tại`** (`student_count`, tự động đếm số sinh viên đang hoạt động thuộc lớp) và tab **`Danh sách Sinh viên`** (chỉ đọc trên form lớp).

### 2.4. Vòng đời Trạng thái Học vụ & Trạng thái Công tác

#### Vòng đời Học vụ Sinh viên (`Trạng thái học vụ`)
```
                  ┌──(Bảo lưu)────────> [Bảo lưu] ────────┐
                  │                        │              │
                  │                 (Tiếp tục học)        │
                  v                        │              v
[Tạo mới] ──> [Đang học] <─────────────────┘         [Thôi học] (Kết thúc)
                  │   │                                   ^
                  │   └──(Đình chỉ)───> [Đình chỉ] ───────┤
                  │                        │              │
                  │                 (Tiếp tục học)────────┘
                  │
                  └──(Tốt nghiệp)─────> [Đã tốt nghiệp] (Kết thúc)
```
- **Các nút thao tác trên thanh đầu form `Hồ sơ Sinh viên` (chỉ `Phòng Đào tạo` sử dụng):**
  - Khi ở **`Đang học`**: hiển thị các nút **`Bảo lưu`**, **`Đình chỉ`**, **`Tốt nghiệp`**, **`Thôi học`**.
  - Khi ở **`Bảo lưu`** hoặc **`Đình chỉ`**: hiển thị các nút **`Tiếp tục học`** và **`Thôi học`**.
  - Khi ở **`Đã tốt nghiệp`** hoặc **`Thôi học`**: đây là **trạng thái kết thúc**, mọi nút chuyển trạng thái bị ẩn và hệ thống chặn chuyển ngược kể cả qua API.

#### Vòng đời Công tác Giảng viên (`Trạng thái công tác`)
```
[Tạo mới] ──> [Đang công tác] <──(Quay lại công tác)── [Tạm nghỉ / Đi học]
                  │     │                                  │         │
                  │     └──(Nghỉ hưu)──> [Nghỉ hưu] <──────┘         │
                  │                                                  │
                  └────────(Nghỉ việc)─> [Nghỉ việc] <───────────────┘
```
- **Các nút thao tác trên thanh đầu form `Hồ sơ Giảng viên` (chỉ `Phòng Đào tạo` sử dụng):**
  - Khi ở **`Đang công tác`**: hiển thị các nút **`Tạm nghỉ / Đi học`**, **`Nghỉ hưu`**, **`Nghỉ việc`**.
  - Khi ở **`Tạm nghỉ / Đi học`**: hiển thị các nút **`Quay lại công tác`**, **`Nghỉ hưu`**, **`Nghỉ việc`**.
  - Khi ở **`Nghỉ hưu`** hoặc **`Nghỉ việc`**: **trạng thái kết thúc**, không thể chuyển ngược lại.

### 2.5. Quy tắc **Lưu trữ (Archive)** thay cho **Xóa**
Hệ thống bảo vệ toàn vẹn lịch sử nhân sự và học vụ, **không cho phép Xóa** trong các trường hợp sau:
- **Sinh viên (`tbu.student`):** Không thể xóa nếu hồ sơ đã gắn **`Tài khoản Portal`** (`user_id`) hoặc có **`Trạng thái học vụ`** khác **`Đang học`**.
- **Giảng viên (`tbu.lecturer`):** Không thể xóa nếu hồ sơ đã gắn **`Tài khoản Portal`** (`user_id`), đã gắn **`Hồ sơ nhân sự (HR)`** (`employee_id`), hoặc đang được gán làm **`Cố vấn học tập`** của bất kỳ `Lớp hành chính` nào.
- **Cách xử lý khi ngừng quản lý:** Mở hồ sơ và tắt **`Đang sử dụng`** (hoặc dùng thao tác **Lưu trữ** / *Archive*). Khi muốn tra cứu lại, bật bộ lọc **`Đã lưu trữ`** trên thanh tìm kiếm.

### 2.6. Quy trình dùng Wizard **Cấp tài khoản Portal (Sandbox)** (`tbu.portal.account.wizard`)
Có 2 cách mở cửa sổ **`Cấp tài khoản Portal (Sandbox)`**:
- Mở trực tiếp từ hồ sơ Sinh viên hoặc Giảng viên (đang sử dụng và chưa có `Tài khoản Portal`) bằng nút **`Cấp tài khoản Portal`** trên thanh đầu form (tự điền sẵn đối tượng và gợi ý thông tin).
- Hoặc vào **`TBU-UIS -> Hồ sơ Nhân sự & Sinh viên -> Cấp tài khoản Portal (Sandbox)`**.

**Các bước thực hiện:**
1. Tại nhóm **`Đối tượng cấp tài khoản`**: chọn **`Đối tượng`** (`Sinh viên` hoặc `Giảng viên`) và chọn hồ sơ **`Sinh viên`** / **`Giảng viên`** chưa gắn **`Tài khoản Portal`** và đang **`Đang sử dụng`**.
2. Tại nhóm **`Thông tin tài khoản Portal`**: kiểm tra **`Tên đăng nhập Portal`** (`login`) và **`Email tài khoản Portal`** (`portal_email`):
   - Hệ thống tự gợi ý từ **`Email trường cấp`** (đối với SV) hoặc **`Email công tác`** (đối với GV), hoặc từ `Mã SV`/`Mã GV` viết thường nếu chưa có email công vụ. **Tuyệt đối không sử dụng `Email cá nhân`** để cấp tài khoản Portal.
3. Giữ nguyên tùy chọn **`Chế độ Sandbox (không gửi email SMTP)`** ở trạng thái **bật** (`True`, mặc định) trong môi trường kiểm thử/nội bộ:
   - Có thể nhập **`Mật khẩu tạm (Sandbox)`** (`initial_password`) hoặc để trống (*"Để trống để tự sinh mật khẩu ngẫu nhiên"*).
   - Hệ thống truyền mật khẩu tạm trực tiếp lúc khởi tạo tài khoản và xóa trắng trường **`Mật khẩu tạm (Sandbox)`** ngay sau khi cấp xong (không lưu vết mật khẩu tạm trên DB và **không gửi bất kỳ email SMTP nào**). *(Chỉ tắt chế độ Sandbox khi môi trường đã cấu hình SMTP chính thức và cần gửi email kích hoạt đặt mật khẩu).*
4. Bấm nút **`Cấp tài khoản Portal`** (hoặc **`Hủy`** để thoát):
   - Hệ thống kiểm tra chống trùng `login`/`email` với mọi tài khoản hiện có (kể cả tài khoản đã lưu trữ). Nếu trùng với **tài khoản nội bộ (Internal)**, hệ thống **từ chối ngay** và không bao giờ ghi đè hay hạ cấp tài khoản Internal.
   - Hệ thống tạo mới `res.users` ở chế độ Portal (`share = True`), gắn đúng duy nhất nhóm **`Sinh viên`** (dùng `Đối tác liên kết` của SV) hoặc nhóm **`Giảng viên`** (tạo đối tác tối giản riêng cho GV — không dùng lại liên hệ nội bộ từ `hr.employee`).
   - Liên kết tài khoản vào **`Tài khoản Portal`** của hồ sơ SV/GV và hiển thị nhóm **`Kết quả cấp tài khoản`** (`Tài khoản vừa tạo`, `Kết quả`), sau đó bấm **`Đóng`**.
5. Nếu hồ sơ đã có `Tài khoản Portal` hoặc đã bị lưu trữ, nút **`Cấp tài khoản Portal`** trên form tự động ẩn và wizard không cho phép cấp lại.

---

## 3. Hướng dẫn cho **Admin kỹ thuật**

### 3.1. Phạm vi xem hồ sơ hành chính (Ẩn PII)
- **`Admin kỹ thuật`** có quyền **chỉ đọc (`r`)** trên toàn bộ **`Hồ sơ Sinh viên`** và **`Hồ sơ Giảng viên`** để kiểm tra mã định danh, trạng thái liên kết **`Tài khoản Portal`**, **`Đối tác liên kết`**, **`Hồ sơ nhân sự (HR)`**, và thông tin **`Cố vấn học tập`**, **`Sĩ số hiện tại`**, tab **`Danh sách Sinh viên`** trên **`Lớp hành chính`**.
- Tab **`Thông tin Cá nhân (PII)`** và nhóm **`Ghi chú nội bộ`** được **ẩn hoàn toàn** trên giao diện và bị chặn ở mức ORM đối với **`Admin kỹ thuật`** (kể cả khi tìm kiếm hoặc truy xuất qua API).

### 3.2. Hỗ trợ cấp tài khoản Portal (Sandbox) & Quyền hạn thực tế
- **`Admin kỹ thuật`** thấy menu **`Cấp tài khoản Portal (Sandbox)`** và nút **`Cấp tài khoản Portal`** trên form, được mở và tạo phiên wizard của chính mình (`create_uid = user.id`).
- **Lưu ý bảo mật khi thực thi wizard:** Thao tác bấm **`Cấp tài khoản Portal`** trên wizard kiểm tra quyền **ghi (`write`)** trên chính hồ sơ `Sinh viên` hoặc `Giảng viên` mục tiêu trước khi tạo tài khoản Portal. Theo ma trận quyền hiện tại, **`Admin kỹ thuật`** chỉ có quyền **chỉ đọc (`r`)** trên `tbu.student` và `tbu.lecturer`, trong khi **`Phòng Đào tạo`** nắm quyền ghi (`crud`). Do đó, trong vận hành chuẩn, việc cấp tài khoản Portal trên hồ sơ do **`Phòng Đào tạo`** thực hiện (hoặc tài khoản vận hành cần được gán thêm nhóm **`Phòng Đào tạo`** nếu được ủy quyền xử lý trực tiếp).

### 3.3. Quy tắc tách biệt tài khoản Internal (`hr.employee`) và Portal (`tbu.lecturer`)
Tuân thủ quy tắc tách rời nhóm Internal và Portal (`disjoint_ids` — ADR-006):
1. **Không bao giờ gộp nhóm Internal và Portal trên cùng một `res.users`:** Một tài khoản thuộc nhóm nội bộ (`Admin kỹ thuật`, `Phòng Đào tạo`, `Lãnh đạo Khoa`, `Kế toán`, hoặc nhân sự `hr.group_hr_user`) **không thể** đồng thời được gán nhóm **`Sinh viên`** hoặc **`Giảng viên`** (Portal).
2. **Không bao giờ gán đồng thời `Sinh viên` và `Giảng viên`:** Hệ thống chặn ở mức ORM nếu một `res.users` mang cả hai nhóm Portal này.
3. **Trường hợp Giảng viên kiêm nhiệm vai trò quản lý (ví dụ Trưởng Khoa / Phó Khoa):**
   - Tài khoản **Internal** dùng để đăng nhập quản lý (gắn với nhóm **`Lãnh đạo Khoa`** và có thể liên kết với `hr.employee.user_id`) và tài khoản **Portal** dùng cho tư cách Giảng viên (`tbu.lecturer.user_id`, nhóm **`Giảng viên`**) **bắt buộc phải là 2 bản ghi `res.users` tách biệt hoàn toàn**.
   - **Tuyệt đối không** gán `tbu.lecturer.user_id` vào `hr.employee.user_id` và không tái sử dụng `res.partner` của tài khoản Internal cho tài khoản Portal Giảng viên/Sinh viên.

---

## 4. Hướng dẫn cho **Lãnh đạo Khoa** & **Kế toán**

### 4.1. Vai trò **Lãnh đạo Khoa** (Chỉ đọc theo Khoa phụ trách, ẩn PII & HR)
- **Phạm vi dữ liệu:** Chỉ đọc (`r`) **`Hồ sơ Sinh viên`** và **`Hồ sơ Giảng viên`** thuộc các Khoa được **`Admin kỹ thuật`** gán trong trường **`Khoa phụ trách`** (`tbu_faculty_ids`). Hồ sơ thuộc Khoa khác bị ẩn hoàn toàn.
- **Thông tin bị ẩn & giới hạn thao tác:**
  - **Bị ẩn hoàn toàn** tab **`Thông tin Cá nhân (PII)`**, nhóm **`Ghi chú nội bộ`**, và trường **`Hồ sơ nhân sự (HR)`** (`employee_id`) trên Giảng viên.
  - Các nút chuyển trạng thái học vụ/công tác và menu/nút **`Cấp tài khoản Portal`** bị ẩn và chặn quyền.
- **Theo dõi lớp hành chính:** Tại **`TBU-UIS -> Danh mục Đào tạo -> Tổ chức & Đào tạo -> Lớp hành chính`**, xem được **`Cố vấn học tập`**, **`Sĩ số hiện tại`** và tab **`Danh sách Sinh viên`** của các lớp thuộc Khoa phụ trách.

### 4.2. Vai trò **Kế toán** (Chỉ đọc tối thiểu thông tin Sinh viên phục vụ học phí)
- **Phạm vi dữ liệu:** Chỉ đọc (`r`) **`Hồ sơ Sinh viên`** với tập trường tối thiểu phục vụ đối chiếu học phí và liên kết công nợ/hóa đơn:
  - **`Mã sinh viên`**, **`Họ và tên`**, **`Khóa tuyển sinh`**, **`Ngành đào tạo`**, **`Khoa`**, **`Trạng thái học vụ`**, **`Đang sử dụng`**, **`Đối tác liên kết`** (bản ghi `res.partner` tối giản không chứa PII) và **`Tài khoản Portal`**.
- **Thông tin bị ẩn & chặn hoàn toàn:**
  - Trên hồ sơ Sinh viên: **`Lớp hành chính`**, **`Ngày nhập học`**, **`Email trường cấp`**, **`Ghi chú nội bộ`** và **toàn bộ tab `Thông tin Cá nhân (PII)`** bị ẩn hoàn toàn ở mức ORM.
  - Trên toàn module: **Bị chặn hoàn toàn** menu và dữ liệu **`Hồ sơ Giảng viên`** (`tbu.lecturer`), **`Lớp hành chính`** (`tbu.admin.class`), `hr.employee` và **`Cấp tài khoản Portal (Sandbox)`**.

---

## 5. Vai trò **Giảng viên** & **Sinh viên** (Portal)

### 5.1. Phạm vi cô lập dữ liệu tự xem hồ sơ chính mình
- **Sinh viên (`tbu_base.group_tbu_student`):** Chỉ có quyền đọc (`r`) **duy nhất hồ sơ `tbu.student` gắn với chính tài khoản của mình** (`user_id = user.id`), bao gồm thông tin học vụ cơ bản (`Mã sinh viên`, `Họ và tên`, tên Khóa/Ngành/Khoa/Lớp hiển thị an toàn qua `cohort_name`, `major_name`, `faculty_name`, `admin_class_name`, `Ngày nhập học`, `Trạng thái học vụ`, `Email trường cấp`) và các thông tin cá nhân trên tab **`Thông tin Cá nhân (PII)`** của bản thân. Mọi truy cập tới hồ sơ Sinh viên khác, hồ sơ Giảng viên, `Ghi chú nội bộ` hay thao tác chỉnh sửa dữ liệu đều bị chặn (`AccessError`).
- **Giảng viên (`tbu_base.group_tbu_lecturer`):** Chỉ có quyền đọc (`r`) **duy nhất hồ sơ `tbu.lecturer` gắn với chính tài khoản của mình** (`user_id = user.id`), bao gồm thông tin công tác (`Mã giảng viên`, `Họ và tên`, tên Khoa/Bộ môn hiển thị an toàn qua `faculty_name`, `department_name`, `Học hàm`, `Học vị`, `Loại giảng viên`, `Trạng thái công tác`, `Email công tác`, `Điện thoại công tác`, `Phòng làm việc`) và thông tin cá nhân trên tab **`Thông tin Cá nhân (PII)`** của bản thân. Mọi truy cập tới hồ sơ Giảng viên khác, hồ sơ Sinh viên, `Hồ sơ nhân sự (HR)`, `Ghi chú nội bộ` hay chỉnh sửa dữ liệu đều bị chặn.
- **Bảo vệ danh mục & chống tự sửa liên kết:** Hai nhóm Portal không được mở quyền đọc các danh mục backend `tbu_catalog` (`Khoa`, `Bộ môn`, `Ngành đào tạo`, `Khóa tuyển sinh`, `Lớp hành chính`) và không thể tự chỉnh sửa liên kết hồ sơ hoặc nhóm quyền trên tài khoản `res.users` của mình.

### 5.2. Lộ trình Cổng thông tin Portal (`/my/...`)
- Tại phạm vi **`tbu_people` (`P04`)**, hệ thống thiết lập dữ liệu hồ sơ nền tảng, bảo mật cô lập ở mức ORM/DB và tài khoản Portal.
- Giao diện tự phục vụ cho Sinh viên và Giảng viên trên Cổng thông tin web **`/my/...`** sẽ được mở và cung cấp tại module **`tbu_portal` (`P07a`)**.
