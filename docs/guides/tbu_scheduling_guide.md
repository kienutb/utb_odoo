# Hướng dẫn sử dụng Module `tbu_scheduling` (P06 — Lớp học phần, Phân công Giảng viên & Thời khóa biểu)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate P06`  
> **Phạm vi:** Hướng dẫn tạo và vận hành **Lớp học phần** (`tbu.class.section`), xếp **Lịch học / Thời khóa biểu** (`tbu.class.schedule`), cơ chế chống trùng lịch Phòng học & Giảng viên (kể cả đồng thời đa kết nối), kiểm tra sức chứa phòng theo tham số hệ thống, và phạm vi phân quyền theo từng vai trò trên Odoo 20.

---

## 1. Tổng quan Menu & Phạm vi Truy cập theo Vai trò

Các chức năng backend của `tbu_scheduling` nằm dưới menu gốc **`TBU-UIS -> Lớp học phần & TKB`**, gồm 2 menu chính:

| Đường dẫn menu | Model | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Kế toán | Giảng viên (Portal) | Sinh viên (Portal) |
|---|---|---|---|---|---|---|---|
| **Lớp học phần & TKB -> Lớp học phần** | `tbu.class.section` | Toàn quyền (`crud`) + các nút vòng đời | Chỉ đọc (`r`) toàn bộ, **không thấy nút vòng đời** | Chỉ đọc (`r`) lớp thuộc **`Khoa phụ trách`** ở học kỳ `Mở đăng ký` / `Đã đóng` | **Bị ẩn menu & chặn hoàn toàn** | **Ẩn menu backend**; chỉ đọc (`r`) lớp được phân công ở trạng thái `Mở đăng ký`, `Đã chốt lớp`, `Đã kết thúc` | **Ẩn menu backend**; chỉ đọc (`r`) lớp đang `Mở đăng ký` và `Hoạt động` |
| **Lớp học phần & TKB -> Lịch học / Thời khóa biểu** | `tbu.class.schedule` | Toàn quyền (`crud`) | Chỉ đọc (`r`) toàn bộ | Chỉ đọc (`r`) lịch của lớp thuộc **`Khoa phụ trách`** ở học kỳ `Mở đăng ký` / `Đã đóng` | **Bị ẩn menu & chặn hoàn toàn** | **Ẩn menu backend**; chỉ đọc (`r`) buổi dạy của chính mình ở trạng thái `Mở đăng ký`, `Đã chốt lớp`, `Đã kết thúc` | **Ẩn menu backend**; chỉ đọc (`r`) buổi học thuộc lớp đang `Mở đăng ký` và `Hoạt động` |

---

## 2. Hướng dẫn cho **Phòng Đào tạo**

### 2.1. Tạo và quản lý **Lớp học phần** (`tbu.class.section`)

Vào **`TBU-UIS -> Lớp học phần & TKB -> Lớp học phần`**, bấm **Mới** để tạo lớp học phần (mọi lớp tạo mới luôn khởi tạo ở trạng thái **`Nháp`** với **`Đã đăng ký`** = `0`):

1. **Khai báo thông tin lớp học phần:**
   - **`Mã lớp`** (`code`, bắt buộc): Chỉ dùng chữ cái Latin không dấu, chữ số và các dấu `_`, `-`, `.` (ví dụ `IT101-01`). Hệ thống kiểm tra duy nhất trong **cùng một Học kỳ** không phân biệt chữ hoa/thường (`it101-01` và `IT101-01` bị coi là trùng trong cùng học kỳ, nhưng được phép dùng lại mã ở học kỳ khác).
   - **`Tên lớp`** (`name`, bắt buộc): Tên hiển thị của lớp học phần (ví dụ `Nhập môn Lập trình - Nhóm 01`).
   - **`Học kỳ`** (`semester_id`, bắt buộc): Chọn học kỳ tổ chức lớp.
   - **`Học phần`** (`course_id`, bắt buộc): Chỉ chọn được các học phần đang hoạt động (`active = True`).
   - **`Khoa`** (`faculty_id`): Tự động đồng bộ từ `Học phần` đã chọn ở chế độ chỉ đọc (dùng để cô lập phạm vi xem cho `Lãnh đạo Khoa`).
   - **`Giảng viên phụ trách`** (`lecturer_id`, tùy chọn): Chỉ lọc giảng viên đang hoạt động và có trạng thái công tác là đang công tác (`employment_status = 'active'`). Giảng viên này là giảng viên mặc định cho mọi buổi học của lớp nếu từng buổi không chỉ định riêng.
   - **`Sĩ số tối đa`** (`max_capacity`, mặc định `40`): Bắt buộc **`> 0`**.
   - **`Đã đăng ký`** (`enrolled_count`, chỉ đọc) & **`Chỗ còn lại`** (`remaining_seats`, tự tính `max(0, Sĩ số tối đa - Đã đăng ký)`): Do module đăng ký tín chỉ (`P07b`) cập nhật tự động, không chỉnh sửa trực tiếp.
   - **`Hoạt động`** (`active`, mặc định bật): Bỏ chọn để lưu trữ khi cần ẩn lớp chưa dùng.
   - Tab **`Ghi chú và lịch sử`**: Nhập **`Ghi chú nội bộ`** (`note`) nếu cần và theo dõi thời điểm/người thực hiện ở các bước vòng đời.
2. **Lưu ý khóa trường theo trạng thái:**
   - **`Mã lớp`**, **`Học kỳ`**, **`Học phần`** chỉ sửa được khi lớp đang ở trạng thái **`Nháp`**.
   - Khi chuyển sang **`Đã chốt lớp`**, không thể sửa `Mã lớp`, `Học kỳ`, `Học phần` và không thể tắt **`Hoạt động`**.
   - Khi chuyển sang **`Đã kết thúc`** hoặc **`Đã hủy`**, toàn bộ thông tin lớp và các buổi lịch bên trong đều chuyển sang **chỉ đọc bất biến**.
3. **Vòng đời Lớp học phần (`Nháp -> Mở đăng ký -> Đã chốt lớp -> Đã kết thúc / Đã hủy`):**

```
[Nháp] ──(Mở đăng ký)──> [Mở đăng ký] ──(Chốt lớp)──> [Đã chốt lớp] ──(Kết thúc lớp)──> [Đã kết thúc]
  │                           │                              │
  └────────(Hủy lớp)──────────┴──────────(Hủy lớp)───────────┴──> [Đã hủy]
```

   - **`Mở đăng ký`** (`action_open`): Chỉ thực hiện được khi lớp đang ở **`Nháp`**, đang bật **`Hoạt động`**, học phần đang hoạt động và **Học kỳ phải đang ở trạng thái `Mở đăng ký` (`open`)** (sẽ bị chặn nếu học kỳ đang ở `Nháp` hoặc `Đã đóng`). Trước khi mở, hệ thống tự động kiểm tra lại toàn bộ ngày học, sức chứa phòng và trùng lịch phòng/giảng viên.
   - **`Chốt lớp`** (`action_lock`): Chuyển lớp từ **`Mở đăng ký`** sang **`Đã chốt lớp`** sau khi kết thúc đợt đăng ký.
   - **`Kết thúc lớp`** (`action_close`): Chuyển lớp từ **`Đã chốt lớp`** sang **`Đã kết thúc`** sau khi hoàn tất học kỳ. Lớp trở nên bất biến hoàn toàn.
   - **`Hủy lớp`** (`action_cancel`): Có thể thực hiện từ **`Nháp`**, **`Mở đăng ký`** hoặc **`Đã chốt lớp`**, với điều kiện bắt buộc **`Đã đăng ký == 0`** (không thể hủy lớp đã có sinh viên đăng ký). Sau khi hủy, phòng học và lịch giảng viên của lớp này được giải phóng ngay cho các lớp khác sử dụng.
4. **Quy tắc Xóa (`unlink`) & Thanh tìm kiếm:**
   - Chỉ có thể xóa **Lớp học phần** khi lớp đang ở trạng thái **`Nháp`** và **`Đã đăng ký == 0`**.
   - Thanh tìm kiếm hỗ trợ tìm theo `Mã lớp`, `Tên lớp`, mã/tên học phần, mã học kỳ, tên giảng viên; lọc nhanh theo **`Nháp`**, **`Mở đăng ký`**, **`Đã chốt`**, **`Đã kết thúc`**, **`Đã hủy`**, **`Đã lưu trữ`**; và nhóm theo **`Học kỳ`**, **`Khoa`**, **`Học phần`**, **`Trạng thái`**.

---

### 2.2. Xếp **Lịch học / Thời khóa biểu** (`tbu.class.schedule`)

`Phòng Đào tạo` có thể xếp lịch theo 1 trong 2 cách:
- **Cách 1 (Inline ngay trên Form Lớp học phần):** Mở form **`Lớp học phần`**, vào tab **`Lịch học / Thời khóa biểu`** và thêm dòng trực tiếp trên lưới.
- **Cách 2 (Menu Thời khóa biểu tổng hợp):** Vào **`TBU-UIS -> Lớp học phần & TKB -> Lịch học / Thời khóa biểu`**, bấm **Mới** và chọn **`Lớp học phần`**.

Trong mỗi buổi học, nhập đầy đủ các thông tin sau:
1. **`Thứ`** (`day_of_week`, mặc định `Thứ 2`): Chọn từ `Thứ 2` đến `Chủ nhật`.
2. **`Tiết bắt đầu`** (`start_slot_id`) & **`Tiết kết thúc`** (`end_slot_id`): Chọn các khung tiết đang hoạt động theo đúng thứ tự (`Tiết kết thúc` không được đứng trước `Tiết bắt đầu`). Trên form chi tiết, hệ thống tự quy đổi sang phút trong ngày (`start_minute`, `end_minute`).
3. **`Ngày bắt đầu`** (`start_date`) & **`Ngày kết thúc`** (`end_date`):
   - Khi chọn `Lớp học phần` trên form riêng, hệ thống tự gợi ý ngày bắt đầu/kết thúc theo học kỳ.
   - Bắt buộc **`Ngày kết thúc >= Ngày bắt đầu`** và toàn bộ khoảng ngày của buổi học phải **nằm gọn trong `[Ngày bắt đầu, Ngày kết thúc]` của Học kỳ**.
4. **`Phòng học`** (`room_id`, bắt buộc): Chọn trong danh sách phòng đang hoạt động (`active = True`).
5. **`Giảng viên riêng`** (`lecturer_id`, tùy chọn):
   - Để trống nếu buổi học do **`Giảng viên phụ trách`** của lớp giảng dạy.
   - Chỉ chọn khi buổi này có giảng viên đứng lớp khác với giảng viên chính (ví dụ chia ca thực hành/thỉnh giảng).
6. **`Ghi chú`** (`note`, tùy chọn): Ghi chú ngắn cho buổi học (chỉ hiển thị trên form chi tiết của `Lịch học / Thời khóa biểu`).
7. **Quy tắc sửa/xóa buổi lịch:**
   - Không thể thêm, sửa hoặc xóa buổi lịch nếu lớp học phần đã ở **`Đã kết thúc`** hoặc **`Đã hủy`**.
   - Không thể xóa buổi lịch khi lớp đang ở **`Đã chốt lớp`**.

---

## 3. Các Ràng buộc Tự động & Cơ chế An toàn Lịch

### 3.1. Chống trùng lịch Phòng học & Giảng viên (kể cả đồng thời đa kết nối)

Hệ thống tự động ngăn chặn xung đột lịch đối với mọi buổi học thuộc các lớp đang bật **`Hoạt động`** và **chưa bị hủy (`state != 'cancelled'`)**:

1. **Điều kiện xác định hai buổi học giao thoa:**
   - Cùng **Học kỳ** (`semester_id`);
   - Cùng **Thứ** (`day_of_week`);
   - **Khoảng ngày giao nhau** (`Ngày bắt đầu A <= Ngày kết thúc B` và `Ngày kết thúc A >= Ngày bắt đầu B`);
   - **Khoảng giờ giao nhau** theo khoảng nửa mở `[start_minute, end_minute)`.
   - *Các trường hợp hợp lệ không bị coi là trùng:* hai buổi dùng cùng phòng/cùng giảng viên nhưng **chạm biên giờ liên tiếp** (ví dụ `07:00–07:50` và `07:50–08:40`) hoặc có **khoảng ngày rời nhau** (ví dụ đợt 1 và đợt 2 trong cùng học kỳ).
2. **Hai lớp xung đột bị chặn:**
   - **Trùng phòng học:** Cùng `Phòng học` trong khoảng thời gian giao thoa -> hệ thống báo lỗi `Trùng lịch phòng học ...` và không cho lưu.
   - **Trùng giảng viên hiệu lực:** Giảng viên hiệu lực của buổi học (`Giảng viên riêng` nếu có, ngược lại kế thừa `Giảng viên phụ trách` của lớp) bị trùng giờ ở lớp khác (kể cả khác phòng) -> báo lỗi `Trùng lịch giảng dạy của giảng viên ...`. Kiểm tra này cũng tự động chạy khi **`Phòng Đào tạo`** thay đổi `Giảng viên phụ trách` trên form lớp học phần hoặc bấm **`Mở đăng ký`**.
3. **An toàn đồng thời đa kết nối (Concurrency-Safe Locking):**
   - Khi nhiều chuyên viên `Phòng Đào tạo` cùng xếp lịch hoặc bấm `Mở đăng ký` tại cùng một thời điểm trên PostgreSQL, hệ thống tự động khóa giao dịch theo thứ tự tài nguyên cố định (`Lớp học phần` -> `Phòng học` -> `Giảng viên`) và tăng phiên bản khóa lịch (`schedule_lock_version`).
   - Nếu hai thao tác cùng nhắm vào một phòng học hoặc một giảng viên bị trùng khung giờ, hệ thống đảm bảo **tối đa 1 giao dịch thành công**, thao tác còn lại bị chặn/từ chối để tuyệt đối không xảy ra xếp trùng lịch (`0` double-booking) và không deadlock.

### 3.2. Kiểm tra sức chứa phòng học (tham số hóa)

- Hành vi kiểm tra sức chứa được điều khiển bởi tham số hệ thống **`tbu.scheduling.enforce_room_capacity`** (mặc định bật `True` trong `tbu.system.parameter`).
- Khi tham số này đang bật, hệ thống yêu cầu **`Sức chứa phòng học >= Sĩ số tối đa`** của lớp học phần (kiểm tra cả khi xếp lịch, khi đổi phòng, khi tăng `Sĩ số tối đa` của lớp, và khi bấm `Mở đăng ký`).
- Nếu phòng nhỏ hơn sĩ số tối đa của lớp, hệ thống báo lỗi `Sức chứa phòng học nhỏ hơn sĩ số tối đa của lớp học phần.`. Trường hợp đặc thù được quy chế cho phép vượt sức chứa, quản trị viên có thể cấu hình tham số `tbu.scheduling.enforce_room_capacity` thành `false`.

---

## 4. Phạm vi Sử dụng cho các Vai trò khác

### 4.1. **Lãnh đạo Khoa** (`group_tbu_faculty_leader`)

- Truy cập **`TBU-UIS -> Lớp học phần & TKB`** với quyền **chỉ đọc (`r`)**, không thể tạo, sửa, xóa và không thấy các nút **`Mở đăng ký`**, **`Chốt lớp`**, **`Kết thúc lớp`**, **`Hủy lớp`**.
- **Phạm vi dữ liệu nhìn thấy:** Chỉ thấy các `Lớp học phần` và `Lịch học / Thời khóa biểu` thuộc **`Khoa phụ trách`** (`tbu_faculty_ids`) trong các học kỳ đang **`Mở đăng ký` (`open`)** hoặc **`Đã đóng` (`closed`)**. Các lớp của Khoa khác hoặc lớp thuộc học kỳ đang `Nháp` bị ẩn hoàn toàn.
- Trên danh sách và form chi tiết, các thông tin giảng viên, phòng học và khung tiết được hiển thị an toàn qua các trường nhãn (`lecturer_name`, `room_code` / `room_name`, `slot_label`) mà không bị lỗi phân quyền ngay cả khi lớp có giảng viên thỉnh giảng từ Khoa khác.

### 4.2. **Admin kỹ thuật** (`group_tbu_sys_admin`)

- Thấy đầy đủ menu **`TBU-UIS -> Lớp học phần & TKB`** (`Lớp học phần` và `Lịch học / Thời khóa biểu`) với quyền **chỉ đọc (`r`)** toàn bộ dữ liệu để tra cứu và hỗ trợ kiểm tra vận hành.
- Không có quyền tạo, sửa, xóa lớp/lịch và không thấy các nút chuyển trạng thái vòng đời lớp học phần.

### 4.3. **Giảng viên** & **Sinh viên** (Portal)

- Cả hai nhóm tài khoản Portal **không thấy menu backend `Lớp học phần & TKB`**. Việc hiển thị thời khóa biểu giao diện web cho người dùng cuối được thực hiện qua Cổng thông tin Portal (`P07a`) và Đăng ký tín chỉ (`P07b`).
- Ở tầng dữ liệu hệ thống, quyền đọc (`r`) được cô lập chặt như sau:
  - **Giảng viên:** Chỉ đọc được các **Lớp học phần** mà mình được phân công làm `Giảng viên phụ trách` chính hoặc có buổi dạy được gán `Giảng viên riêng`, và chỉ đọc được các **buổi lịch** do chính mình đứng lớp khi lớp ở trạng thái **`Mở đăng ký`**, **`Đã chốt lớp`**, hoặc **`Đã kết thúc`** (các lớp `Nháp`, `Đã hủy` và lớp của giảng viên khác bị chặn).
  - **Sinh viên:** Chỉ đọc được các **Lớp học phần** và **buổi lịch** đang ở trạng thái **`Mở đăng ký`** và bật **`Hoạt động`**; các lớp `Nháp`, `Đã chốt lớp`, `Đã kết thúc`, `Đã hủy` hoặc đã lưu trữ đều bị ẩn.
- Mọi thông tin hiển thị cho Portal (mã/tên học phần, tín chỉ, học kỳ, khoa, tên giảng viên, mã/tên phòng, khung tiết, chuỗi tóm tắt TKB) đều đi qua các trường nhãn an toàn (`compute_sudo=True`), giữ nguyên cơ chế bảo vệ cấm đọc trực tiếp các bảng danh mục gốc (`tbu.room`, `tbu.time.slot`, `tbu.semester`, `tbu.course`, hồ sơ `tbu.lecturer` của người khác).

### 4.4. **Kế toán** (`group_tbu_accountant`)

- Nhóm **`Kế toán`** bị **ẩn menu `Lớp học phần & TKB` và chặn truy cập hoàn toàn (Default-Deny, 0 quyền)** trên cả `Lớp học phần` và `Lịch học / Thời khóa biểu`.

---

## 5. Lưới Thời khóa biểu (3 chế độ: Theo tuần / Theo phòng học / Theo giảng viên)

- **Đường dẫn menu:** **`TBU-UIS -> Lớp học phần & TKB -> Lưới Thời khóa biểu`** (action `tbu_scheduling.timetable_grid`).
- **Chuyển 3 chế độ xem** trên thanh điều khiển phía trên:
  - **`Theo tuần`**: hiển thị một ma trận chung theo `Tiết / Giờ` × `Thứ` cho các buổi học khớp bộ lọc.
  - **`Theo phòng học`**: tách ma trận theo từng phòng học, kèm tổng số buổi học của mỗi phòng.
  - **`Theo giảng viên`**: tách ma trận theo từng giảng viên hiệu lực, kèm tổng số buổi học của mỗi giảng viên.
- **Bộ lọc & điều hướng:**
  - Bộ lọc: **`Học kỳ`**, **`Khoa`** (hiển thị khi người dùng có danh sách khoa), **`Phòng học`**, **`Giảng viên`**. Chọn **`Tải lại`** khi cần làm mới dữ liệu.
  - Điều hướng tuần: **`‹ Tuần trước`**, **`Cả học kỳ`** (hiển thị toàn bộ khoảng ngày của học kỳ), **`Tuần sau ›`**.
  - Chú thích màu trạng thái lớp học phần ngay trên thanh lọc: **`Nháp`**, **`Mở đăng ký`**, **`Đã chốt`**, **`Kết thúc`**.
- **Mở chi tiết buổi học:** Bấm trực tiếp vào bất kỳ thẻ lớp học phần nào trên lưới (thẻ hiển thị mã/tên học phần, mã lớp, phòng, giảng viên, khung tiết và sĩ số `đã đăng ký / tối đa`) để mở form chi tiết bản ghi **`tbu.class.schedule`** tương ứng.
- **Quyền truy cập:**
  - **`Phòng Đào tạo`**: xem toàn trường và thấy nút **`Xếp TKB tự động`** trên thanh công cụ (hoặc **`Chạy xếp TKB tự động`** khi lưới chưa có dữ liệu).
  - **`Admin kỹ thuật`**: chỉ xem toàn trường, không thấy nút **`Xếp TKB tự động`**.
  - **`Lãnh đạo Khoa`**: chỉ xem các buổi học trong phạm vi **`Khoa`** được gán (không thấy nút **`Xếp TKB tự động`**).
  - **Các vai trò khác (`Kế toán`, `Giảng viên` Portal, `Sinh viên` Portal)**: không truy cập được menu này.

---

## 6. Wizard Xếp TKB tự động (Xem trước → Áp dụng)

- **Đường dẫn menu:** **`TBU-UIS -> Lớp học phần & TKB -> Xếp TKB tự động`** (chỉ hiển thị và cấp quyền cho **`Phòng Đào tạo`**). Cũng có thể mở nhanh từ nút **`Xếp TKB tự động`** trên màn hình **Lưới Thời khóa biểu** (tự truyền học kỳ đang chọn).
- **Các tham số cấu hình chính** (bước **`Cấu hình`**):
  - **`Học kỳ`** (`semester_id`, bắt buộc): chỉ chọn học kỳ ở trạng thái `Nháp` hoặc `Mở đăng ký`.
  - **`Khoa`** (`faculty_id`, tùy chọn): giới hạn xếp lịch trong một khoa cụ thể.
  - **`Lớp học phần chỉ định`** (`section_ids`, tùy chọn): để trống để xếp tất cả lớp `Nháp` / `Mở đăng ký` trong phạm vi.
  - **`Phòng học ứng viên`** (`room_ids`, tùy chọn): để trống để sử dụng toàn bộ phòng học đang hoạt động.
  - **`Số buổi mỗi tuần`** (`sessions_per_week`, mặc định `1`): số buổi cần xếp mỗi tuần cho từng lớp.
  - **`Số tiết liên tiếp mỗi buổi`** (`slots_per_session`, mặc định `3`): độ dài mỗi buổi học theo khung tiết liên tiếp.
  - **`Phạm vi ngày trong tuần`** (`weekday_scope`, mặc định `Thứ 2 – Thứ 7`): chọn `Thứ 2 – Thứ 7`, `Thứ 2 – Thứ 6`, hoặc `Cả tuần (Thứ 2 – CN)`.
  - **`Chỉ xếp lớp chưa đủ buổi lịch`** (`only_unscheduled`, mặc định bật): bỏ qua các lớp đã đủ số buổi yêu cầu.
  - **`Thay thế lịch của lớp Nháp`** (`replace_draft_schedules`, mặc định tắt): nếu bật, hệ thống sẽ xóa thay thế lịch cũ của các lớp đang ở trạng thái `Nháp` trong phạm vi khi áp dụng.
- **Quy trình 2 bước (Xem trước → Áp dụng):**
  1. **Xem trước phương án (`action_preview`):** Nhấn **`Xem trước phương án`** để chạy thử (**dry-run**, chưa ghi thay đổi vào bảng `tbu.class.schedule`). Kiểm tra danh sách kết quả gồm các dòng trạng thái **`Đề xuất`** (`proposed`, màu xanh) và **`Không xếp được`** (`unscheduled`, màu đỏ) kèm cột **`Lý do`** chi tiết. Nếu cần điều chỉnh tham số, nhấn **`Quay lại cấu hình`**.
  2. **Áp dụng xếp lịch (`action_apply`):** Nhấn **`Áp dụng xếp lịch`** để tạo các bản ghi **`tbu.class.schedule`** từ các dòng **`Đề xuất`** qua cơ chế khóa đồng thời chuẩn (và xóa thay thế lịch cũ của lớp `Nháp` nếu tùy chọn tương ứng đang bật). Sau khi hoàn tất, hệ thống hiển thị thông báo kết quả và **tự động chuyển sang Lưới Thời khóa biểu** của học kỳ đã xếp.
