# Hướng dẫn sử dụng Module `tbu_enrollment` (P07b — Đăng ký Tín chỉ, Rút/Đổi lớp & TKB Portal — Gate R1)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate R1`  
> **Phạm vi:** Hướng dẫn vận hành **Đợt đăng ký tín chỉ** (`tbu.enrollment.period`), **Danh sách Đăng ký học phần** (`tbu.enrollment`) và Cổng đăng ký tín chỉ / thời khóa biểu Web (`/my/tbu/student/enrollment`, `/my/tbu/student/schedule`, `/my/tbu/lecturer/schedule`, `/my/tbu/lecturer/sections/<id>/students`) cho toàn bộ 6 vai trò TBU-UIS, cùng các nguyên tắc bảo mật, chống tranh chấp đồng thời và bất biến dữ liệu chuẩn bị cho `P08` và `P09`.

---

## 1. Tổng quan Menu, URL Portal & Phạm vi Truy cập theo Vai trò

Các chức năng backend của `tbu_enrollment` nằm dưới menu gốc **`TBU-UIS -> Đăng ký Tín chỉ`**, gồm 2 menu chính:

| Đường dẫn / Giao diện | Đối tượng | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Kế toán | Giảng viên (Portal) | Sinh viên (Portal) |
|---|---|---|---|---|---|---|---|
| **Đăng ký Tín chỉ -> Đợt đăng ký tín chỉ** | `tbu.enrollment.period` | Toàn quyền (`crud`) + nút vòng đời | Chỉ đọc (`r`) toàn bộ, **không thấy nút vòng đời** | Chỉ đọc (`r`) các đợt thuộc học kỳ `Mở đăng ký` / `Đã đóng` | **Bị ẩn menu & chặn hoàn toàn (`0` quyền)** | **Ẩn menu backend** (`0` quyền) | **Ẩn menu backend**; chỉ đọc (`r`) đợt đang `Đang mở` & `Hoạt động` |
| **Đăng ký Tín chỉ -> Danh sách Đăng ký học phần** | `tbu.enrollment` | Toàn quyền (`crud`) + nút `Rút học phần` / `Hủy bản ghi` | Chỉ đọc (`r`) toàn bộ, **không thấy nút thao tác** | Chỉ đọc (`r`) bản ghi có `Khoa quản lý SV` (`faculty_id`) thuộc **`Khoa phụ trách`** | Chỉ đọc (`r`) bản ghi ở trạng thái **`Đã đăng ký`** hoặc **`Đã rút`** *(phục vụ `P09`)* | **Ẩn menu backend**; chỉ đọc (`r`) SV `Đã đăng ký` của lớp mình dạy ở trạng thái `Mở đăng ký`, `Đã chốt lớp`, `Đã kết thúc` | **Ẩn menu backend**; chỉ đọc (`r`) bản ghi của chính mình |
| **Portal Sinh viên** (`/my/tbu/student/enrollment`, `/my/tbu/student/schedule`) | Web Portal | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | **Truy cập đầy đủ** cho hồ sơ của chính mình |
| **Portal Giảng viên** (`/my/tbu/lecturer/schedule`, `/my/tbu/lecturer/sections/<id>/students`) | Web Portal | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | **Truy cập đầy đủ** cho các lớp được phân công | Bị chặn (`403`) |

> **Nhóm thuần (`base.group_user` / `base.group_portal`):** Áp dụng mặc định từ chối (**Default-Deny**, `0` quyền ở cả backend lẫn các route Portal `/my/tbu/*`).

---

## 2. Hướng dẫn cho **Phòng Đào tạo**

### 2.1. Thiết lập và vận hành **Đợt đăng ký tín chỉ** (`tbu.enrollment.period`)

Vào **`TBU-UIS -> Đăng ký Tín chỉ -> Đợt đăng ký tín chỉ`**, bấm **Mới** (đợt tạo mới luôn khởi tạo ở trạng thái **`Nháp`**):

1. **Nhóm `Thông tin đợt đăng ký`:**
   - **`Mã đợt đăng ký`** (`code`, bắt buộc): Chỉ dùng chữ cái Latin không dấu, chữ số và các dấu `_`, `-`, `.` (ví dụ `DKTC-2026-1-D1`), duy nhất không phân biệt chữ hoa/thường.
   - **`Tên đợt đăng ký`** (`name`, bắt buộc): Tên hiển thị của đợt (ví dụ `Đăng ký tín chỉ HK1 2026-2027 - Đợt 1`).
   - **`Học kỳ`** (`semester_id`, bắt buộc): Chọn học kỳ tổ chức đăng ký.
   - **`Khóa áp dụng`** (`cohort_ids`, tùy chọn): Chọn một hoặc nhiều khóa tuyển sinh được phép tham gia đợt; **để trống** nếu áp dụng cho **`Tất cả khóa`**.
   - **`Hoạt động`** (`active`, mặc định bật): Bỏ chọn để lưu trữ khi chưa sử dụng.
2. **Nhóm `Thời gian & Quy chế tín chỉ`:**
   - **`Thời điểm bắt đầu`** (`start_datetime`) & **`Thời điểm kết thúc`** (`end_datetime`): Bắt buộc `Thời điểm kết thúc > Thời điểm bắt đầu`.
   - **`Hạn rút học phần`** (`allow_drop_until`, tùy chọn): Bắt buộc `>= Thời điểm bắt đầu` (nếu để trống, hệ thống mặc định dùng **`Thời điểm kết thúc`** làm hạn rút/đổi).
   - **`Tín chỉ tối thiểu`** (`min_credits`, mặc định lấy từ tham số `tbu.enrollment.default_min_credits`) & **`Tín chỉ tối đa`** (`max_credits`, mặc định lấy từ tham số `tbu.enrollment.default_max_credits`): Bắt buộc `min_credits >= 0`, `max_credits > 0` và `max_credits >= min_credits`.
   - **`Kiểm tra tiên quyết / học trước / song hành`** (`enforce_prerequisites`, mặc định bật): Đối chiếu điều kiện học phần từ `tbu.academic.record`.
   - **`Cho phép học lại / cải thiện`** (`allow_retake`, mặc định bật): Cho phép hoặc chặn đăng ký lại học phần đã có kết quả `official`.
   - **`Cho phép đăng ký ngoài CTĐT`** (`allow_cross_curriculum`, mặc định tắt): Nếu tắt, chỉ cho phép đăng ký học phần thuộc Chương trình đào tạo đã phê duyệt của sinh viên (kể cả học phần tương đương).
3. **Tham số hệ thống mặc định (`tbu.system.parameter`):**
   - `tbu.enrollment.default_min_credits` (`float`, mặc định `0.0`): Số tín chỉ tối thiểu mặc định khi tạo đợt mới.
   - `tbu.enrollment.default_max_credits` (`float`, mặc định `24.0`): Số tín chỉ tối đa mặc định khi tạo đợt mới.
   - `tbu.enrollment.allow_overload_override` (`bool`, mặc định `false`): Tham số quy chế cho phép đặc cách vượt hạn mức tín chỉ khi đăng ký.
4. **Vòng đời Đợt đăng ký (`Nháp -> Đang mở -> Đã đóng / Đã hủy`):**

```
[Nháp] ──(Mở đăng ký)──> [Đang mở] ──(Đóng đợt)──> [Đã đóng]
  │                           │
  └────────(Hủy đợt)──────────┴──> [Đã hủy]
```

   - **`Mở đăng ký`** (`action_open`): Chỉ thực hiện khi đợt ở **`Nháp`**, đang bật **`Hoạt động`**, **`Học kỳ` phải đang ở trạng thái `Mở đăng ký` (`open`) và hoạt động**, đồng thời toàn bộ **`Khóa áp dụng`** đều đang hoạt động. Hệ thống tự ghi nhận `Người mở đợt` và `Thời điểm mở đợt` trong tab **`Ghi chú & Audit`**.
   - **`Đóng đợt`** (`action_close`): Chuyển từ **`Đang mở`** sang **`Đã đóng`** khi kết thúc đợt; ghi nhận `Người đóng đợt` và `Thời điểm đóng đợt`.
   - **`Hủy đợt`** (`action_cancel`): Thực hiện từ **`Nháp`** hoặc **`Đang mở`** khi **chưa có bản ghi nào ở trạng thái `Đã đăng ký`**; ghi nhận `Người hủy đợt` và `Thời điểm hủy đợt`.
   - **Quy tắc khóa sửa & xóa:** Đợt ở **`Đã đóng`** hoặc **`Đã hủy`** là **chỉ đọc bất biến**. Đợt **`Đang mở`** đã có sinh viên đăng ký không được đổi `Mã đợt đăng ký`, `Học kỳ` hoặc tắt `Hoạt động`. Chỉ được xóa (`unlink`) đợt ở **`Nháp`** chưa có bản ghi đăng ký tham chiếu.

### 2.2. Quản lý **Danh sách Đăng ký học phần** & Xử lý Đặc cách / Rút / Hủy

Vào **`TBU-UIS -> Đăng ký Tín chỉ -> Danh sách Đăng ký học phần`**:

- **Thanh tìm kiếm & lọc nhanh:** Tìm theo `Mã sinh viên`, `Họ tên sinh viên`, `Mã lớp học phần`, `Mã học phần`, `Tên học phần`, `Mã học kỳ`; lọc theo trạng thái (**`Đã đăng ký`**, **`Đã rút`**, **`Đã hủy`**) hoặc phân loại (**`Đăng ký lần đầu`**, **`Học lại`**, **`Học cải thiện`**, **`Đặc cách / Phòng Đào tạo`**); nhóm theo `Học kỳ`, `Khoa quản lý SV`, `Trạng thái`, `Loại đăng ký`.
- **Tạo / Đặc cách đăng ký:** Mọi thao tác tạo bản ghi `tbu.enrollment` đều đi qua bộ máy khóa giao dịch và kiểm tra quy chế. Khi Phòng Đào tạo thực hiện đăng ký đặc cách (`allow_override=True` qua API `register_enrollment()` hoặc `enrollment_type = 'override'`), bản ghi được gắn nhãn **`Đặc cách / Phòng Đào tạo`**, có thể vượt qua kiểm tra tiên quyết, CTĐT, hạn mức `max_credits` và trùng TKB, nhưng **tuyệt đối vẫn bị chặn** nếu lớp học phần đã hết sĩ số (`max_capacity`) hoặc sinh viên đã đăng ký một lớp khác của cùng học phần trong học kỳ.
- **Rút học phần từ giao diện quản trị:** Trên form bản ghi đang **`Đã đăng ký`**, bấm nút **`Rút học phần`** (`action_drop`). Thao tác này tự động **bỏ qua kiểm tra `Tín chỉ tối thiểu` (`ignore_min_credits=True`)**, ghi nhận lý do `Phòng Đào tạo rút học phần`, chuyển trạng thái sang **`Đã rút`** và giải phóng 1 chỗ cho lớp học phần.
- **Hủy bản ghi đăng ký:** Trên form bản ghi đang **`Đã đăng ký`**, bấm nút **`Hủy bản ghi`** (`action_cancel_from_ui`, hoặc gọi API `action_cancel(reason=...)` bắt buộc kèm lý do hủy). Bản ghi chuyển sang **`Đã hủy`** và giải phóng 1 chỗ cho lớp học phần.

---

## 3. Hướng dẫn cho **Sinh viên (Portal)**

### 3.1. Truy cập chức năng Đăng ký tín chỉ & Thời khóa biểu

1. Đăng nhập vào Cổng Sinh viên **`/my/tbu/student`** bằng tài khoản Portal Sinh viên (`tbu_base.group_tbu_student`).
2. Từ thẻ Dashboard hoặc thanh điều hướng bên trái, chọn:
   - **`Đăng ký tín chỉ`** (`/my/tbu/student/enrollment`): Xem đợt đang mở phù hợp với khóa của bạn, thao tác đăng ký, rút và đổi lớp.
   - **`Thời khóa biểu`** (`/my/tbu/student/schedule`): Xem **`Thời khóa biểu chính thức`** nhóm theo ngày trong tuần và danh sách các lớp đang theo học.

### 3.2. Đọc trạng thái điều kiện lớp & Đăng ký học phần

Trên trang **`/my/tbu/student/enrollment`**:

1. **Khung thông tin đợt đăng ký:** Hiển thị mã/tên đợt, học kỳ, khóa áp dụng, `Thời gian đăng ký`, `Hạn rút / đổi học phần`, tiến độ **`Tín chỉ hiện tại`** (`hiện tại / tối đa`) và mức **`Tối thiểu`**.
2. **Bảng `Danh sách lớp học phần đang mở`:** Mỗi lớp hiển thị `Lớp học phần`, `Học phần` (kèm nhãn loại đăng ký dự kiến: `Đăng ký lần đầu`, `Học lại`, `Học cải thiện`), `TC`, `Sĩ số` (`đã đăng ký / tối đa` và `Còn ... chỗ`), `Lịch học & Giảng viên`, và cột `Trạng thái / Đăng ký`:
   - Nếu **đủ toàn bộ điều kiện**: Hiển thị nút **`Đăng ký`**. Bấm nút để gửi yêu cầu kèm `csrf_token` và mã chống trùng lặp **`idempotency_key`** (an toàn khi bấm đúp hoặc mạng chập chờn — không tạo bản ghi trùng và không trừ nhầm 2 chỗ).
   - Nếu **chưa đủ điều kiện**: Hệ thống hiển thị nhãn lý do cụ thể như `Đã đăng ký lớp này`, `Đã đăng ký lớp khác của học phần này`, `Ngoài thời gian đăng ký mới`, `Sinh viên không ở trạng thái đang học`, `Lớp học phần đã đủ sĩ số`, `Ngoài Chương trình đào tạo`, `Đợt không cho phép học lại / cải thiện`, `Thiếu tiên quyết: ...`, `Thiếu học trước: ...`, `Thiếu song hành: ...`, `Vượt quá tối đa ... tín chỉ`, hoặc `Trùng lịch học với ...`.

### 3.3. Rút học phần & Đổi lớp

Trong bảng **`Học phần đã đăng ký trong kỳ`** trên **`/my/tbu/student/enrollment`**:

- **Rút học phần:** Nhập `Lý do rút (tùy chọn)` và bấm **`Rút học phần`**. Hệ thống chỉ cho phép rút khi:
  - Đợt vẫn đang `Đang mở` và thời điểm hiện tại chưa vượt quá **`Hạn rút / đổi học phần`** (`allow_drop_until` hoặc `end_datetime` nếu không đặt riêng);
  - Lớp học phần vẫn đang ở trạng thái `Mở đăng ký`;
  - Việc rút **không** làm tổng tín chỉ còn lại tụt xuống dưới **`Tín chỉ tối thiểu`** (`min_credits`, khi `min_credits > 0` và trước khi rút sinh viên đã đạt `>= min_credits`);
  - Học phần sắp rút **không** phải là môn song hành bắt buộc của một học phần khác mà bạn đang đăng ký trong cùng học kỳ.
  - Nếu bị chặn, giao diện hiển thị rõ lý do ngay tại cột `Thao tác`.
- **Đổi lớp (`Đổi lớp`):** Khi đang trong khung thời gian cho phép đăng ký và rút/đổi, hệ thống liệt kê sẵn danh sách lớp đủ điều kiện đổi (cùng học phần hoặc khác học phần, còn chỗ, không trùng lịch, trong hạn mức tín chỉ). Chọn lớp muốn chuyển sang ở danh sách thả xuống và bấm **`Đổi lớp`**. Thao tác rút lớp cũ và đăng ký lớp mới diễn ra **nguyên tử trong một giao dịch** (không lo mất lớp cũ nếu lớp mới vừa hết chỗ).

### 3.4. Xem Thời khóa biểu chính thức (`/my/tbu/student/schedule`)

- Trang **`Thời khóa biểu chính thức`** hiển thị 2 phần: **`Lịch học theo ngày trong tuần`** (Thứ 2 đến Chủ nhật, kèm `Tiết / Giờ`, `Lớp học phần`, `Học phần`, `Phòng học`, `Giảng viên`, `Thời gian học`) và **`Danh sách lớp học phần đang theo học`**.
- Bạn luôn xem được đầy đủ thời khóa biểu của các lớp đã `Đã đăng ký` **ngay cả khi lớp học phần đã chuyển sang trạng thái `Đã chốt lớp` (`locked`) hoặc `Đã kết thúc` (`closed`)**.

---

## 4. Hướng dẫn cho **Giảng viên (Portal)**

1. Đăng nhập Cổng Giảng viên **`/my/tbu/lecturer`** bằng tài khoản Portal Giảng viên (`tbu_base.group_tbu_lecturer`).
2. Bấm thẻ **`Lịch giảng dạy & Danh sách sinh viên`** hoặc chọn mục **`Lịch giảng dạy & Lớp học phần`** trên thanh điều hướng bên trái để mở **`/my/tbu/lecturer/schedule`**:
   - **Bảng `Các lớp học phần được phân công`:** Liệt kê các lớp bạn làm giảng viên phụ trách chính hoặc giảng viên đứng lớp một buổi học (thuộc trạng thái `Mở đăng ký`, `Đã chốt lớp`, `Đã kết thúc`), kèm `Học kỳ`, `Lớp học phần`, `Học phần`, `Sĩ số`, `Trạng thái` và nút **`Xem sinh viên`**.
   - **Bảng `Chi tiết lịch giảng dạy`:** Liệt kê các buổi dạy được xếp lịch (`Thứ`, `Tiết / Giờ`, `Học kỳ`, `Lớp / Học phần`, `Phòng học`, `Từ ngày - Đến ngày`).
3. Bấm **`Xem sinh viên`** để truy cập **`/my/tbu/lecturer/sections/<id>/students`**:
   - Chỉ hiển thị danh sách sinh viên đang **`Đã đăng ký`** (`enrolled`) của chính lớp học phần đó gồm: `Mã sinh viên`, `Họ và tên`, `Loại đăng ký`, `Thời điểm đăng ký` (không hiển thị thông tin liên hệ hay dữ liệu nhạy cảm khác của sinh viên).
   - **Cô lập bảo mật:** Cố truy cập đường dẫn `/my/tbu/lecturer/sections/<id>/students` của lớp do giảng viên khác phụ trách, lớp ở trạng thái `Nháp`/`Đã hủy`, hoặc ID không tồn tại sẽ bị hệ thống từ chối ngay với lỗi **`403 Forbidden`**.

---

## 5. Phạm vi Quyền cho **Lãnh đạo Khoa**, **Kế toán**, **Admin kỹ thuật** & **Nhóm thuần**

- **Lãnh đạo Khoa (`tbu_base.group_tbu_faculty_leader`):**
  - Thấy cả 2 menu dưới **`TBU-UIS -> Đăng ký Tín chỉ`** ở chế độ **chỉ đọc (`r`)**, không thấy các nút `Mở đăng ký`, `Đóng đợt`, `Hủy đợt`, `Rút học phần`, `Hủy bản ghi`.
  - Tại **`Đợt đăng ký tín chỉ`**: Chỉ đọc các đợt thuộc học kỳ đang `Mở đăng ký` (`open`) hoặc `Đã đóng` (`closed`).
  - Tại **`Danh sách Đăng ký học phần`**: Chỉ thấy bản ghi có **`Khoa quản lý SV` (`faculty_id`) thuộc `Khoa phụ trách` (`tbu_faculty_ids`)**, bao gồm cả trường hợp sinh viên Khoa mình đăng ký học phần dùng chung (`is_shared`) do Khoa khác mở lớp; sinh viên thuộc Khoa khác bị cô lập hoàn toàn. Các trường tham chiếu `Lớp học phần` (`section_id`) và `Học phần` (`course_id`) được ẩn ở mức trường để tránh xung đột quyền đọc chéo Khoa, thông tin vẫn hiển thị đầy đủ qua các nhãn an toàn (`section_code`, `course_code`, `course_name`, `lecturer_name`, `schedule_summary`).
- **Kế toán (`tbu_base.group_tbu_accountant`):**
  - **Bị ẩn hoàn toàn menu `Đợt đăng ký tín chỉ`** và không có quyền truy cập `tbu.enrollment.period` (`0` quyền).
  - Chỉ thấy menu **`Danh sách Đăng ký học phần`** ở chế độ **chỉ đọc (`r`)** và **chỉ thấy các bản ghi ở trạng thái `Đã đăng ký` (`enrolled`) hoặc `Đã rút` (`dropped`)** để phục vụ đối soát học phí ở `P09 tbu_finance` (bản ghi `Đã hủy` bị ẩn; các trường nội bộ `Đợt đăng ký`, `Lớp học phần`, `Học phần`, `Khóa chống trùng lặp` và `Người thực hiện` bị ẩn theo Field ACL).
- **Admin kỹ thuật (`tbu_base.group_tbu_sys_admin`):**
  - Thấy đầy đủ 2 menu dưới **`TBU-UIS -> Đăng ký Tín chỉ`** với quyền **chỉ đọc (`r`)** toàn bộ dữ liệu để tra cứu và hỗ trợ vận hành; không có quyền tạo/sửa/xóa và không thấy các nút thao tác nghiệp vụ.
- **Nhóm thuần (`base.group_user` / `base.group_portal`):**
  - Không thấy menu backend và bị chặn `403 Forbidden` trên toàn bộ cổng `/my/tbu/*`.

---

## 6. Lưu ý Bảo mật, Chống Tranh chấp Đồng thời & Bất biến Dữ liệu

1. **Khóa giao dịch 2 tầng (Anti-Deadlock & Anti-Oversell):**
   - Mọi thao tác làm thay đổi đăng ký (`register_enrollment`, `drop_enrollment`, `swap_section`, `action_cancel`) đều khóa hàng theo đúng thứ tự toàn cục: **`tbu_student` (`SELECT ... FOR UPDATE`) -> `tbu_class_section` (`ORDER BY id ASC FOR UPDATE`)**, kết hợp cập nhật nguyên tử `enrolled_count` và tăng `enrollment_lock_version` (triệt tiêu *Snapshot Skew* dưới `REPEATABLE READ` của Odoo 20.0).
   - Hệ thống bảo đảm **0 vượt sĩ số**, **0 vượt hạn mức tín chỉ**, **0 trùng môn/trùng lịch** và **0 deadlock** ngay cả khi hai sinh viên đổi chéo lớp `(A -> B)` và `(B -> A)` đồng thời.
2. **Bất biến `credits_snapshot` & Bản ghi `tbu.enrollment`:**
   - Số tín chỉ **`Tín chỉ ghi nhận`** (`credits_snapshot`) được chụp từ `tbu.course.credits` tại đúng thời điểm đăng ký thành công và **không thay đổi** nếu học phần điều chỉnh số tín chỉ về sau.
   - Hệ thống **cấm sửa trực tiếp** (`write()`) và **cấm xóa tuyệt đối** (`unlink()`) mọi bản ghi `tbu.enrollment` (chỉ chuyển trạng thái qua `Rút học phần`, `Đổi lớp` hoặc `Hủy bản ghi`) nhằm bảo toàn lịch sử học vụ (`P08`) và đối soát công nợ học phí (`P09`).
3. **Bảo vệ Portal (CSRF & Chống IDOR):**
   - Mọi biểu mẫu `POST` trên Portal đều yêu cầu `csrf_token` hợp lệ (`csrf=True`).
   - Controller luôn định danh sinh viên/giảng viên từ tài khoản đang đăng nhập (`_require_tbu_student()` / `_require_tbu_lecturer()`), bỏ qua mọi `student_id` / `lecturer_id` / `user_id` gửi kèm từ client, và trả **`403 Forbidden`** khi cố thao tác hoặc truy vấn tài nguyên của người khác.
