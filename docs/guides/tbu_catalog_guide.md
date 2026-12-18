# Hướng dẫn sử dụng Module `tbu_catalog` (P02 — Danh mục Đào tạo)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate P02`  
> **Phạm vi:** Hướng dẫn vận hành 9 danh mục đào tạo cốt lõi, quản lý vòng đời Năm học/Học kỳ, tiện ích **Import CSV Danh mục** (`dry-run`), và phân quyền phạm vi Khoa theo vai trò trên Odoo 20.

---

## 1. Tổng quan Menu & Phạm vi Truy cập theo Vai trò

Toàn bộ danh mục của `tbu_catalog` nằm dưới menu gốc **`TBU-UIS -> Danh mục Đào tạo`**, chia thành 3 nhóm chức năng:

| Nhóm menu | Tên menu | Model | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Kế toán | Giảng viên / Sinh viên (Portal) |
|---|---|---|---|---|---|---|---|
| **Tổ chức & Đào tạo** | **Khoa** | `tbu.faculty` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (theo `Khoa phụ trách`) | Chỉ đọc (`Đang sử dụng`) | **Bị chặn** |
| **Tổ chức & Đào tạo** | **Bộ môn** | `tbu.department` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (theo `Khoa phụ trách`) | **Bị chặn** | **Bị chặn** |
| **Tổ chức & Đào tạo** | **Ngành đào tạo** | `tbu.major` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (theo `Khoa phụ trách`) | Chỉ đọc (`Đang sử dụng`, ẩn trường `Bộ môn`) | **Bị chặn** |
| **Tổ chức & Đào tạo** | **Khóa tuyển sinh** | `tbu.cohort` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (`Đang sử dụng`) | Chỉ đọc (`Đang sử dụng`) | **Bị chặn** |
| **Tổ chức & Đào tạo** | **Lớp hành chính** | `tbu.admin.class` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (theo `Khoa phụ trách`) | **Bị chặn** | **Bị chặn** |
| **Thời gian & Cơ sở vật chất** | **Năm học** | `tbu.academic.year` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (`Đang mở` / `Đã đóng`) | Chỉ đọc (`Đang mở` / `Đã đóng`) | **Bị chặn** |
| **Thời gian & Cơ sở vật chất** | **Học kỳ** | `tbu.semester` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (`Đang mở` / `Đã đóng`) | Chỉ đọc (`Đang mở` / `Đã đóng`) | **Bị chặn** |
| **Thời gian & Cơ sở vật chất** | **Phòng học** | `tbu.room` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (`Đang sử dụng`) | **Bị chặn** | **Bị chặn** |
| **Thời gian & Cơ sở vật chất** | **Khung tiết học** | `tbu.time.slot` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (`Đang sử dụng`) | **Bị chặn** | **Bị chặn** |
| **Tiện ích Import** | **Import CSV Danh mục** | `tbu.catalog.import.wizard` | Dùng trên phiên do mình tạo | **Bị chặn** | **Bị chặn** | **Bị chặn** | **Bị chặn** |

---

## 2. Hướng dẫn cho **Phòng Đào tạo**

### 2.1. Quy tắc chung khi khai báo 9 danh mục đào tạo
- **Quy chuẩn `Mã` (`code`)**: Bắt buộc nhập, không chứa khoảng trắng hay dấu tiếng Việt, chỉ dùng chữ cái Latin không dấu, chữ số và các dấu `_`, `-` hoặc `.` (ví dụ: `CNTT`, `TIET_01`, `2025-2026`). Hệ thống kiểm tra trùng `Mã` **không phân biệt chữ hoa/thường** (ví dụ `cntt` và `CNTT` bị coi là trùng).
- **Tìm kiếm nhanh**: Ở các trường liên kết (ví dụ chọn `Khoa`, `Ngành đào tạo`), bản ghi hiển thị theo dạng `[Mã] Tên`; có thể gõ theo cả `Mã` hoặc `Tên` để chọn nhanh.

### 2.2. Quản lý nhóm **Tổ chức & Đào tạo**
Vào **`TBU-UIS -> Danh mục Đào tạo -> Tổ chức & Đào tạo`**:
1. **Khoa**: Khai báo `Mã`, `Tên`, `Tên viết tắt`, `Email`, `Điện thoại`, `Văn phòng`, `Ghi chú`, `Đang sử dụng`.
   - Các tab `Bộ môn trực thuộc`, `Ngành đào tạo`, `Lớp hành chính`, `Lãnh đạo Khoa phụ trách` trên form `Khoa` ở chế độ chỉ đọc để tra cứu tổng hợp. *(Lưu ý: `Phòng Đào tạo` không tự gán `Lãnh đạo Khoa phụ trách` tại đây; việc phân công phạm vi Khoa cho Lãnh đạo Khoa do `Admin kỹ thuật` thực hiện trên form Người dùng).*
2. **Bộ môn**: Khai báo `Mã`, `Tên`, `Khoa` (bắt buộc), `Mô tả`, `Đang sử dụng`.
   - Nếu đổi `Khoa` của một `Bộ môn` đã gắn với `Ngành đào tạo`, hệ thống sẽ chặn nếu gây lệch Khoa giữa Bộ môn và Ngành.
3. **Ngành đào tạo**: Khai báo `Mã`, `Tên`, `Khoa` (bắt buộc), `Bộ môn` (tùy chọn — danh sách tự lọc theo `Khoa` đã chọn), `Trình độ đào tạo` (`Đại học`, `Kỹ sư`, `Thạc sĩ`, `Tiến sĩ`, `Cao đẳng`), `Hình thức đào tạo` (`Chính quy`, `Vừa làm vừa học`, `Liên thông`, `Văn bằng 2`), `Thời gian đào tạo (năm)` (`>= 0`), `Ghi chú`, `Đang sử dụng`.
4. **Khóa tuyển sinh**: Khai báo `Mã`, `Tên`, `Năm nhập học` (trong khoảng `1950–2100`), `Năm tốt nghiệp dự kiến` (nếu nhập phải `>= Năm nhập học`), `Ghi chú`, `Đang sử dụng`.
5. **Lớp hành chính**: Khai báo `Mã`, `Tên`, `Khóa tuyển sinh` (bắt buộc), `Ngành đào tạo` (bắt buộc), `Sĩ số dự kiến` (`>= 0`), `Ghi chú`, `Đang sử dụng`. Trường `Khoa` trên lớp hành chính được hệ thống tự động đồng bộ từ `Ngành đào tạo` (chỉ đọc).

### 2.3. Quản lý nhóm **Thời gian & Cơ sở vật chất**
Vào **`TBU-UIS -> Danh mục Đào tạo -> Thời gian & Cơ sở vật chất`**:
1. **Năm học**: Khai báo `Mã`, `Tên`, `Ngày bắt đầu`, `Ngày kết thúc` (`Ngày kết thúc > Ngày bắt đầu`). Khoảng ngày giữa các năm học đang sử dụng không được chồng lấn nhau.
2. **Học kỳ**: Khai báo `Mã`, `Tên`, `Năm học` (bắt buộc), `Thứ tự` (`>= 1`, duy nhất trong cùng một năm học), `Loại học kỳ` (`Học kỳ chính`, `Học kỳ hè`, `Học kỳ phụ`), `Ngày bắt đầu`, `Ngày kết thúc`.
   - Thời gian học kỳ phải nằm trọn trong `[Ngày bắt đầu, Ngày kết thúc]` của `Năm học` chủ quản và không được chồng lấn với học kỳ khác cùng năm học.
3. **Phòng học**: Khai báo `Mã`, `Tên`, `Tòa nhà / Cơ sở`, `Tầng`, `Loại phòng` (`Giảng đường lý thuyết`, `Phòng thực hành / Máy tính`, `Hội trường`, `Phòng trực tuyến`), `Sức chứa` (`> 0`), `Trang thiết bị`, `Đang sử dụng`.
4. **Khung tiết học**: Khai báo `Số thứ tự tiết` (`>= 1`, duy nhất trong các khung tiết đang sử dụng), `Mã`, `Tên`, `Buổi học` (`Sáng`, `Chiều`, `Tối`), `Giờ bắt đầu` (`HH:MM` từ `00:00` đến `23:59`), `Giờ kết thúc` (`HH:MM` từ `00:01` đến `24:00`, phải lớn hơn `Giờ bắt đầu`).
   - Trường `Thời lượng (phút)` được tự động tính và chỉ đọc.
   - Hai tiết liền kề (ví dụ `07:00–07:50` và `07:50–08:40`) là hợp lệ; hai tiết đang sử dụng có khoảng giờ giao nhau sẽ bị chặn.

### 2.4. Vòng đời **Năm học** & **Học kỳ** (`Mở`, `Đặt làm hiện hành`, `Đóng`)

```
[Nháp] ──(Mở năm học / Mở học kỳ)──> [Đang mở] ──(Đóng năm học / Đóng học kỳ)──> [Đã đóng]
                                          │
                                          └──(Đặt làm năm học hiện hành / Đặt làm học kỳ hiện hành)
```

1. **Tạo mới:** Mọi `Năm học` và `Học kỳ` tạo mới (hoặc import từ CSV) luôn khởi tạo ở trạng thái **`Nháp`** (`draft`), `Hiện hành = False`.
2. **Mở kỳ:**
   - Trên `Năm học` ở trạng thái `Nháp`: bấm nút **`Mở năm học`** để chuyển sang **`Đang mở`**.
   - Trên `Học kỳ` ở trạng thái `Nháp`: chỉ bấm được **`Mở học kỳ`** khi `Năm học` chủ quản đã ở trạng thái **`Đang mở`**.
3. **Đặt làm hiện hành:**
   - Khi bản ghi ở trạng thái **`Đang mở`** và chưa được đánh dấu `Hiện hành`, bấm nút **`Đặt làm năm học hiện hành`** (hoặc **`Đặt làm học kỳ hiện hành`**).
   - Hệ thống tự động bỏ cờ `Hiện hành` ở năm học/học kỳ cũ và gắn cho bản ghi mới, đảm bảo toàn trường tại một thời điểm chỉ có **duy nhất 1 Năm học hiện hành** và **duy nhất 1 Học kỳ hiện hành**.
4. **Đóng kỳ:**
   - Trên `Học kỳ` đang mở: bấm **`Đóng học kỳ`** (nếu học kỳ đang là hiện hành, hệ thống tự động gỡ cờ `Hiện hành`).
   - Trên `Năm học` đang mở: bấm **`Đóng năm học`**. **Điều kiện bắt buộc:** toàn bộ các `Học kỳ` trực thuộc phải ở trạng thái **`Đã đóng`** trước khi đóng `Năm học`.
   - Sau khi **`Đã đóng`**: không thể mở lại; các trường cấu trúc (`Mã`, `Ngày bắt đầu`, `Ngày kết thúc`, và `Năm học`/`Thứ tự`/`Loại học kỳ` trên Học kỳ) chuyển sang chỉ đọc.

### 2.5. Quy tắc **Lưu trữ (Archive)** thay cho **Xóa**
- Hệ thống bảo vệ dữ liệu tham chiếu và không cho phép **Xóa** khi đã phát sinh liên kết:
  - `Khoa` đã có `Bộ môn`, `Ngành đào tạo`, `Lớp hành chính` hoặc đã gắn `Lãnh đạo Khoa phụ trách`.
  - `Bộ môn` đã có `Ngành đào tạo` tham chiếu.
  - `Ngành đào tạo` hoặc `Khóa tuyển sinh` đã có `Lớp hành chính` tham chiếu.
  - `Năm học` đã có `Học kỳ` trực thuộc; hoặc bất kỳ `Năm học`/`Học kỳ` nào không còn ở trạng thái **`Nháp`** (`Đang mở` hoặc `Đã đóng`).
- **Cách xử lý khi ngừng sử dụng:** Mở bản ghi và tắt **`Đang sử dụng`** (hoặc chọn **Lưu trữ** / *Archive* trong menu thao tác `Hành động`). Khi cần xem lại, dùng bộ lọc **`Đã lưu trữ`** trên thanh tìm kiếm.

### 2.6. Quy trình dùng Wizard **Import CSV Danh mục** (`dry-run` -> nhập thật)

Vào **`TBU-UIS -> Danh mục Đào tạo -> Tiện ích Import -> Import CSV Danh mục`** (mở cửa sổ wizard):

#### Bước 1: Chuẩn bị file CSV
- Mã hóa tệp bắt buộc là **UTF-8** (hỗ trợ cả UTF-8 BOM).
- Dòng đầu tiên (header) phải viết đúng tên cột kỹ thuật trong bảng schema chuẩn mục 2.6.1 bên dưới; chỉ sử dụng dấu phẩy `,` hoặc dấu chấm phẩy `;`.
- Nếu có dữ liệu phụ thuộc (ví dụ `Bộ môn` cần `faculty_code`, `Lớp hành chính` cần `cohort_code` và `major_code`), cần đảm bảo danh mục cha đã tồn tại trên hệ thống trước khi import danh mục con.

#### Bước 2: Chạy kiểm tra trước (`Chạy thử` = Bật)
1. Chọn **`Danh mục`** cần nhập (`Khoa`, `Bộ môn`, `Ngành đào tạo`, ...).
2. Tải lên **`Tệp CSV`** và chọn đúng **`Dấu phân cách`** (`Dấu phẩy (,)` hoặc `Dấu chấm phẩy (;)`).
3. Giữ nguyên tùy chọn **`Chạy thử`** ở trạng thái **bật** (`True`, mặc định).
4. Tùy chọn **`Cập nhật bản ghi đã có`**: bật nếu muốn cập nhật dữ liệu cho các mã đã tồn tại (khớp `code` không phân biệt hoa/thường); tắt nếu chỉ tạo mới và muốn báo lỗi khi trùng mã.
5. Bấm nút **`Chạy kiểm tra (Dry-run)`**.
6. Kiểm tra kết quả hiển thị ngay trên cửa sổ:
   - Xem tổng hợp `Tổng số dòng`, `Dòng hợp lệ`, `Đã tạo`, `Đã cập nhật`, `Dòng lỗi` và `Kết quả`.
   - Kiểm tra bảng chi tiết từng dòng (`Dòng`, `Mã`, `Trạng thái`, `Thao tác`, `Thông báo`). Ở chế độ `Chạy thử`, hệ thống kiểm tra toàn bộ cú pháp, mã FK và ràng buộc cơ sở dữ liệu rồi **hoàn tác 100%**, không ghi dữ liệu nào vào DB (`Đã tạo = 0`, `Đã cập nhật = 0`).

#### Bước 3: Thực thi nhập dữ liệu thật (`Chạy thử` = Tắt)
1. Sau khi kiểm tra báo `Dòng lỗi = 0`, bỏ chọn **`Chạy thử`** (`False`) ngay trên wizard (hoặc nạp lại file đã sửa lỗi).
2. Nút chính sẽ chuyển tên thành **`Thực thi Import`** — bấm để nhập dữ liệu thật.
3. **Nguyên tắc toàn vẹn (Atomic Rollback):** Nếu trong file có **ít nhất 1 dòng lỗi** khi đang tắt `Chạy thử`, hệ thống sẽ **hoàn tác toàn bộ lô import** (`Đã tạo = 0`, `Đã cập nhật = 0`) để không phát sinh dữ liệu nửa chừng; chỉ khi 100% dòng hợp lệ thì toàn bộ lô mới được lưu.

#### 2.6.1. Bảng Schema CSV Chuẩn theo từng `Danh mục`

> Tất cả 9 danh mục đều hỗ trợ thêm cột tùy chọn `active` (nhận giá trị `1`/`0`, `true`/`false` hoặc `yes`/`no`). Các cột tham chiếu (`*_code`) tra cứu theo `Mã` không phân biệt chữ hoa/thường.

| Danh mục (`target_model`) | Cột bắt buộc (Header) | Cột tùy chọn (Header) | Lưu ý định dạng giá trị |
|---|---|---|---|
| **Khoa** (`tbu.faculty`) | `code`, `name` | `short_name`, `email`, `phone`, `office_location`, `description`, `active` | — |
| **Bộ môn** (`tbu.department`) | `code`, `name`, `faculty_code` | `description`, `active` | `faculty_code`: mã Khoa đã tồn tại |
| **Ngành đào tạo** (`tbu.major`) | `code`, `name`, `faculty_code` | `department_code`, `degree_level`, `training_type`, `standard_duration_years`, `description`, `active` | `degree_level`: `bachelor`, `engineer`, `master`, `doctor`, `college`<br>`training_type`: `regular`, `in_service`, `bridging`, `second_degree` |
| **Khóa tuyển sinh** (`tbu.cohort`) | `code`, `name`, `admission_year` | `expected_graduation_year`, `note`, `active` | `admission_year`: số nguyên `1950–2100` |
| **Lớp hành chính** (`tbu.admin.class`) | `code`, `name`, `cohort_code`, `major_code` | `expected_size`, `note`, `active` | `cohort_code`, `major_code`: mã Khóa & Ngành đã có |
| **Năm học** (`tbu.academic.year`) | `code`, `name`, `start_date`, `end_date` | `active` | Ngày định dạng `YYYY-MM-DD`; tạo mới luôn ở `Nháp` |
| **Học kỳ** (`tbu.semester`) | `code`, `name`, `academic_year_code`, `sequence`, `start_date`, `end_date` | `semester_type`, `active` | Ngày `YYYY-MM-DD`; `sequence` số nguyên `>= 1`; `semester_type`: `regular`, `summer`, `extra`; tạo mới luôn ở `Nháp` |
| **Phòng học** (`tbu.room`) | `code`, `name`, `capacity` | `building`, `floor`, `room_type`, `equipment_note`, `active` | `capacity` `> 0`; `room_type`: `lecture`, `lab`, `hall`, `online` |
| **Khung tiết học** (`tbu.time.slot`) | `code`, `name`, `period_number`, `start_time`, `end_time` | `session`, `active` | `start_time`/`end_time` định dạng `HH:MM` (vd `07:00`, `07:50`; `end_time` tối đa `24:00`); `session`: `morning`, `afternoon`, `evening` |

---

## 3. Hướng dẫn cho **Admin kỹ thuật**

### 3.1. Gán `Khoa phụ trách` cho `Lãnh đạo Khoa` trên form Người dùng
Việc giới hạn phạm vi Khoa cho từng tài khoản `Lãnh đạo Khoa` chỉ được phép thực hiện bởi **`Admin kỹ thuật`**:
1. Vào menu **`Thiết lập -> Người dùng & Công ty -> Người dùng`** (hoặc mở biểu mẫu chi tiết người dùng `res.users`).
2. Mở tài khoản nội bộ (Internal) đã được gán nhóm **`Lãnh đạo Khoa`**. *(Lưu ý: trường `Khoa phụ trách` tự động ẩn đối với tài khoản Portal).*
3. Tại tab **`Quyền truy cập`**, tìm trường **`Khoa phụ trách`** (`tbu_faculty_ids`) và chọn một hoặc nhiều `Khoa` mà người dùng đó phụ trách (không tạo mới Khoa trực tiếp từ đây).
4. Bấm **Lưu**. Hệ thống tự động làm mới bộ nhớ đệm phân quyền ngay lập tức để tài khoản `Lãnh đạo Khoa` chỉ nhìn thấy dữ liệu thuộc các Khoa được gán.

### 3.2. Giới hạn quyền trên danh mục đào tạo
- **`Admin kỹ thuật`** có quyền **chỉ đọc** trên toàn bộ 9 danh mục dưới **`TBU-UIS -> Danh mục Đào tạo`** để tra cứu mã và đối chiếu thông tin khi cấu hình người dùng.
- Không có quyền tạo mới, chỉnh sửa, xóa, mở/đóng `Năm học`/`Học kỳ`, và không thấy menu **`Import CSV Danh mục`**. Khi cần cập nhật danh mục đào tạo, liên hệ **`Phòng Đào tạo`**.

---

## 4. Hướng dẫn cho **Lãnh đạo Khoa** & **Kế toán**

### 4.1. Vai trò **Lãnh đạo Khoa** (Chỉ đọc, cô lập theo Khoa phụ trách)
- Truy cập **`TBU-UIS -> Danh mục Đào tạo`** với quyền **chỉ đọc** (không thể tạo, sửa, xóa hay import CSV):
  - **Cô lập ngang theo Khoa (`Khoa phụ trách`):** Tại 4 danh mục **`Khoa`**, **`Bộ môn`**, **`Ngành đào tạo`**, **`Lớp hành chính`**, hệ thống chỉ hiển thị các bản ghi thuộc danh sách Khoa mà `Admin kỹ thuật` đã gán trong `Khoa phụ trách`. Dữ liệu của Khoa khác được ẩn hoàn toàn.
  - **Bảo mật chống tự leo thang quyền:** Tài khoản `Lãnh đạo Khoa` không thể tự chỉnh sửa trường `Khoa phụ trách` của chính mình hoặc thay đổi danh sách `Lãnh đạo Khoa phụ trách` trên form `Khoa`.
  - **Danh mục dùng chung toàn trường:** Xem được **`Khóa tuyển sinh`**, **`Phòng học`**, **`Khung tiết học`** đang sử dụng (`Đang sử dụng = True`), và **`Năm học`**, **`Học kỳ`** đã công bố (trạng thái **`Đang mở`** hoặc **`Đã đóng`**; bản **`Nháp`** bị ẩn).

### 4.2. Vai trò **Kế toán** (Chỉ đọc 5 danh mục tối thiểu)
- Truy cập **`TBU-UIS -> Danh mục Đào tạo`** với quyền **chỉ đọc** giới hạn đúng **5 danh mục tối thiểu** phục vụ đối chiếu học phí/tài chính:
  1. **`Khoa`** (chỉ các bản ghi `Đang sử dụng`).
  2. **`Ngành đào tạo`** (chỉ các bản ghi `Đang sử dụng`; trường `Bộ môn` được ẩn khỏi danh sách và form).
  3. **`Khóa tuyển sinh`** (chỉ các bản ghi `Đang sử dụng`).
  4. **`Năm học`** (chỉ các bản ghi ở trạng thái **`Đang mở`** hoặc **`Đã đóng`**).
  5. **`Học kỳ`** (chỉ các bản ghi ở trạng thái **`Đang mở`** hoặc **`Đã đóng`**).
- Các menu và dữ liệu **`Bộ môn`**, **`Lớp hành chính`**, **`Phòng học`**, **`Khung tiết học`** và **`Import CSV Danh mục`** bị ẩn và chặn truy cập hoàn toàn.

---

## 5. Vai trò **Giảng viên** & **Sinh viên** (Portal)
- Tại module `tbu_catalog` (P02), hai nhóm tài khoản Portal (**`Giảng viên`** và **`Sinh viên`**) **không thấy menu `Danh mục Đào tạo`** và **bị chặn hoàn toàn (Default-Deny)** mọi quyền truy cập trực tiếp vào 9 bảng danh mục backend cũng như wizard Import CSV.
- Các thông tin liên quan đến thời khóa biểu, phòng học hoặc lớp học phần dành cho Giảng viên và Sinh viên sẽ được cung cấp qua các giao diện Cổng thông tin (Portal) chuyên biệt ở các module tầng trên (`tbu_portal`, `tbu_enrollment`).
