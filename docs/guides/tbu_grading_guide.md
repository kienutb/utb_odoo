# Hướng dẫn sử dụng Module `tbu_grading` (P08 — Quản lý Điểm, GPA/CPA, Cảnh báo Học vụ, Bảng điểm PDF/XLSX & Portal Điểm — Gate R2)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate R2`  
> **Phạm vi:** Hướng dẫn vận hành **Quy chế chấm điểm** (`tbu.grading.policy`), **Phiếu điểm lớp học phần** (`tbu.grade.sheet`), **Tổng kết học kỳ & Cảnh báo** (`tbu.student.term.summary`), xuất bảng điểm **PDF / XLSX** và Cổng Điểm Web (`/my/tbu/lecturer/grades`, `/my/tbu/student/grades`, `/my/tbu/student/transcript/pdf`, `/my/tbu/student/transcript/xlsx`) cho toàn bộ 6 vai trò TBU-UIS.

---

## 1. Tổng quan Menu, URL Portal & Phạm vi Truy cập theo Vai trò

Các chức năng backend của `tbu_grading` nằm dưới menu gốc **`TBU-UIS -> Khảo thí & Điểm`**, gồm 3 menu con:

| Đường dẫn / Giao diện | Đối tượng chính | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Kế toán | Giảng viên (Portal) | Sinh viên (Portal) |
|---|---|---|---|---|---|---|---|
| **Khảo thí & Điểm -> Quy chế chấm điểm** | `tbu.grading.policy` *(+ 4 bảng con)* | Toàn quyền (`crud`) + nút kích hoạt / lưu trữ / tạo phiên bản mới | Chỉ đọc (`r`) toàn bộ, **không thấy nút thao tác** | Chỉ đọc (`r`) quy chế ở trạng thái `Đang hiệu lực` / `Đã lưu trữ` | **Bị ẩn menu & chặn hoàn toàn (`0` quyền)** | **Ẩn menu backend**; chỉ đọc (`r`) quy chế `Đang hiệu lực` *(trừ bảng xếp loại & cảnh báo)* | **Ẩn menu & chặn hoàn toàn (`0` quyền)** |
| **Khảo thí & Điểm -> Phiếu điểm lớp học phần** | `tbu.grade.sheet`, `tbu.grade.sheet.component`, `tbu.grade.line`, `tbu.grade.component.score` | Toàn quyền (`crud`) + nạp SV, nộp, duyệt, trả về nháp, công bố, đính chính | Chỉ đọc (`r`) toàn bộ, **không thấy nút thao tác** | Chỉ đọc (`r`) các phiếu có `Khoa phụ trách` (`faculty_id`) thuộc **`Khoa phụ trách`** (`tbu_faculty_ids`) | **Bị ẩn menu & chặn hoàn toàn (`0` quyền trên mọi model phiếu điểm nháp)** | **Ẩn menu backend**; chỉ đọc (`r`) phiếu của lớp mình phụ trách; chỉ sửa (`u`) khi phiếu ở trạng thái **`Nháp`** (`draft`) | **Bị ẩn menu & chặn hoàn toàn (`0` quyền trên mọi model phiếu điểm nháp)** |
| **Khảo thí & Điểm -> Tổng kết học kỳ & Cảnh báo** | `tbu.student.term.summary` | Toàn quyền (`crud`) + nút **`Tính lại tổng kết`** | Chỉ đọc (`r`) toàn bộ, **không thấy nút thao tác** | Chỉ đọc (`r`) sinh viên có `Khoa quản lý` (`faculty_id`) thuộc **`Khoa phụ trách`** | **Bị ẩn menu & chặn hoàn toàn (`0` quyền)** | **Ẩn menu & chặn hoàn toàn (`0` quyền)** | **Ẩn menu backend**; chỉ đọc (`r`) tổng kết của **chính mình** |
| **Xuất Bảng điểm Backend** (`/tbu/grading/student/<id>/transcript/pdf` & `/xlsx`) | `tbu.academic.record` (`official`) + `tbu.student.term.summary` | **Truy cập đầy đủ** cho mọi sinh viên | **Truy cập đầy đủ** (chỉ đọc xuất file) | Chỉ xuất cho sinh viên thuộc **`Khoa phụ trách`** | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) |
| **Portal Giảng viên** (`/my/tbu/lecturer/grades`, `/my/tbu/lecturer/grades/<sheet_id>`) | Web Portal | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | **Truy cập đầy đủ** cho các phiếu của lớp được phân công *(chỉ nhập/nộp khi `Nháp`)* | Bị chặn (`403`) |
| **Portal Sinh viên** (`/my/tbu/student/grades`, `/my/tbu/student/transcript/pdf`, `/my/tbu/student/transcript/xlsx`) | Web Portal | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | Bị chặn (`403`) | **Truy cập đầy đủ** kết quả **`official`** & tổng kết của chính mình (**0 lộ điểm nháp**) |

> **Nhóm thuần (`base.group_user` / `base.group_portal`):** Áp dụng mặc định từ chối (**Default-Deny**, `0` quyền ở cả backend lẫn toàn bộ route `/my/tbu/*` và `/tbu/grading/*`).

---

## 2. Hướng dẫn cho **Phòng Đào tạo**

### 2.1. Thiết lập và phiên bản hóa **Quy chế chấm điểm** (`tbu.grading.policy`)

Vào **`TBU-UIS -> Khảo thí & Điểm -> Quy chế chấm điểm`**:

- **Quy chế seed sẵn `QC-2021`:** Hệ thống đã cài sẵn và kích hoạt (`Đang hiệu lực`) bản ghi **`[QC-2021] Quy chế Đào tạo Tín chỉ 2021 (TT 08/2021)`** có hiệu lực từ `2021-01-01` (`cohort_ids` trống — áp dụng mặc định chung):
  - **Thành phần điểm mặc định (tổng `100%`):** `CC` (*Chuyên cần*, `10%`), `GK` (*Giữa kỳ*, `30%`), `CK` (*Thi cuối kỳ*, `60%`, bật `Là điểm thi cuối kỳ`).
  - **Làm tròn & xử lý đặc biệt:** Điểm học phần làm tròn `1` chữ số (`ROUND_HALF_UP`), GPA/CPA làm tròn `2` chữ số, vắng thi cuối kỳ tính điểm thi `= 0.0` (`zero_final`), cấm thi ép tổng kết `= 0.0` (`force_zero_total`), quy tắc học lại/cải thiện `Lấy điểm cao nhất` (`highest`), điểm chữ môn miễn `M`.
  - **Thang quy đổi 8 bậc (`Thang quy đổi 10 → Chữ → 4`):** `8.5–10.0 → A (4.0)`, `8.0–8.4 → B+ (3.5)`, `7.0–7.9 → B (3.0)`, `6.5–6.9 → C+ (2.5)`, `5.5–6.4 → C (2.0)`, `5.0–5.4 → D+ (1.5)`, `4.0–4.9 → D (1.0)`, `0.0–3.9 → F (0.0, Không đạt)`.
  - **Ngưỡng xếp loại học lực (`Xếp loại học lực`):** `3.60–4.00 → Xuất sắc`, `3.20–3.59 → Giỏi`, `2.50–3.19 → Khá`, `2.00–2.49 → Trung bình`, `1.00–1.99 → Yếu`, `0.00–0.99 → Kém`.
  - **Quy tắc cảnh báo học vụ (`Quy tắc cảnh báo học vụ`):** `failed_credits_term > 10.0` (`Cảnh báo mức 1`), `semester_gpa_first_term < 0.80` ở năm thứ `1` (`Cảnh báo mức 1`), `semester_gpa < 1.00` (`Cảnh báo mức 1`), `cpa_year` năm `1..4` lần lượt `< 1.20 / 1.40 / 1.60 / 1.80` (`Cảnh báo mức 1`), và `consecutive_warnings >= 2` (`Cảnh báo mức 2`).
- **Tạo / phiên bản hóa quy chế mới:**
  1. Bấm **Mới** hoặc mở quy chế hiện có và bấm **`Tạo phiên bản mới`** (`action_create_new_version`) để nhân bản sang bản `Nháp` mới (tự sinh mã `-V2`, `-V3`, ...).
  2. Trong tab **`Thông tin chung & Hiệu lực`**: đặt `Mã quy chế`, `Tên quy chế`, `Khóa áp dụng` (`cohort_ids` — để trống nếu làm mặc định chung, chọn khóa cụ thể nếu chỉ áp dụng riêng cho khóa mới để **không ảnh hưởng khóa cũ**), `Học kỳ bắt đầu hiệu lực`, `Ngày bắt đầu hiệu lực`, `Ngày hết hiệu lực`.
  3. Trong tab **`Quy tắc Tính điểm & Làm tròn`**: cấu hình `Ngưỡng điểm liệt cuối kỳ` (`min_final_score`), `Xử lý điểm liệt cuối kỳ`, `Xử lý vắng thi cuối kỳ`, `Xử lý cấm thi`, `Quy tắc học lại / cải thiện` (`highest` hoặc `latest`), `Cho phép chỉnh thành phần trên phiếu điểm`, `Cộng môn ngoài GPA vào TC tích lũy`, `Xét cảnh báo ở học kỳ hè/phụ`.
  4. Kiểm tra các tab **`Thành phần điểm`** (tổng trọng số bắt buộc `= 100%`), **`Thang quy đổi 10 → Chữ → 4`** (phủ kín `[0.0, 10.0]` không chồng lấn), **`Xếp loại học lực`** (phủ kín `[0.00, 4.00]` không chồng lấn), **`Quy tắc cảnh báo học vụ`**, rồi bấm **`Kích hoạt quy chế`** (`action_activate`).
  5. Khi cần ngừng sử dụng phiên bản cũ, bấm **`Lưu trữ quy chế`** (`action_archive`) — bản ghi chuyển sang `Đã lưu trữ` và trở thành **bất biến**.
- **Đánh dấu học phần không tính GPA/CPA (ví dụ GDTC, GDQP):**
  - Cách 1: Mở form **`Học phần`** (`tbu.course`), bật **`Không tính vào GPA/CPA`** (`exclude_from_gpa`) ngay sau trường `Học phần dùng chung`.
  - Cách 2: Trong form **`Quy chế chấm điểm`**, thêm học phần vào tab **`Học phần không tính GPA`** (`excluded_course_ids`), hoặc đánh dấu trực tiếp **`Không tính vào GPA/CPA`** (`exclude_from_gpa`) trên từng dòng điểm ở trạng thái `Nháp`.

### 2.2. Quản lý **Phiếu điểm lớp học phần** (`tbu.grade.sheet`)

Vào **`TBU-UIS -> Khảo thí & Điểm -> Phiếu điểm lớp học phần`**:

```
[Nháp] ──(Nộp phiếu điểm)──> [Đã nộp] ──(Duyệt phiếu điểm)──> [Đã duyệt] ──(Công bố chính thức)──> [Đã công bố]
  ▲                             │                                 │                                      │
  └───────────────(action_return_to_draft(reason))────────────────┘                                      │
  └──────────────────────────(Tạo phiếu đính chính -> revision + 1, Nháp)────────────────────────────────┘
```

1. **Khởi tạo phiếu & nạp danh sách sinh viên:**
   - Bấm **Mới**, chọn **`Lớp học phần`** (`section_id`, thuộc trạng thái `open`, `locked` hoặc `closed`). Hệ thống tự động giải quyết **`Quy chế chấm điểm`** (`policy_id`) đang hiệu lực và sinh mã `PD-{section_code}-R1`, cùng cấu trúc thành phần điểm ở tab **`Cấu trúc thành phần điểm`**.
   - Bấm **`Nạp sinh viên từ đăng ký`** (`action_load_students`): hệ thống nạp toàn bộ bản ghi `tbu.enrollment` ở trạng thái **`Đã đăng ký`** (`enrolled`) của lớp đó, giữ nguyên **`Số tín chỉ ghi nhận`** (`credits_snapshot`), khởi tạo các ô điểm thành phần và tự điền `exclude_from_gpa` theo học phần/quy chế.
2. **Kiểm tra, duyệt & trả về Nháp:**
   - Kiểm tra bảng điểm trong tab **`Danh sách điểm sinh viên`** (bao gồm điểm thành phần, cờ `Vắng thi CK`, `Cấm thi`, `Miễn / Chuyển đổi`, `Không tính vào GPA/CPA`, `Điểm 10`, `Điểm chữ`, `Điểm 4`, `Đạt`, `Điểm liệt CK`).
   - Nếu giảng viên chưa nộp từ Portal, Phòng Đào tạo có thể bấm **`Nộp phiếu điểm`** (`action_submit`) khi đã nhập đủ các điểm thành phần bắt buộc và tổng trọng số `= 100%`.
   - Tại trạng thái **`Đã nộp`**, bấm **`Duyệt phiếu điểm`** (`action_approve`) để chuyển sang **`Đã duyệt`**.
   - Nếu cần trả lại cho giảng viên chỉnh sửa trước khi công bố, gọi phương thức nghiệp vụ **`action_return_to_draft(reason)`** (trên bản ghi `Đã nộp` hoặc `Đã duyệt`, bắt buộc truyền `reason` khác rỗng). Phiếu quay về **`Nháp`**, hiển thị banner **`Lý do trả về Nháp:`** và ghi nhận người/thời điểm trả ở tab **`Nhật ký quy trình`**.
3. **Công bố chính thức (`Công bố chính thức` — `action_publish`):**
   - Trên phiếu ở trạng thái **`Đã duyệt`**, bấm **`Công bố chính thức`**.
   - Hệ thống khóa hàng sinh viên theo thứ tự ID tăng dần, gọi `tbu.academic.record.publish_official_record()` ghi kết quả **`official`** sang `tbu_records` (gắn `academic_record_id` và `publish_revision` lên từng dòng), đồng thời tự động chạy **`tbu.student.term.summary.recompute_for_students()`** để tính lại GPA học kỳ, CPA tích lũy, xếp loại và cảnh báo học vụ.
4. **Đính chính / Phúc khảo sau công bố (`Tạo phiếu đính chính` — `action_create_adjustment_sheet`):**
   - Trên phiếu **`Đã công bố`**, bấm **`Tạo phiếu đính chính`**.
   - Hệ thống tạo phiếu mới loại **`Đính chính`** (`adjustment`) ở trạng thái **`Nháp`** với **`Phiên bản`** (`revision`) tăng lên `+ 1`, liên kết **`Thay thế phiếu điểm`** (`supersedes_sheet_id`), sao chép toàn bộ thành phần và điểm hiện tại để chỉnh sửa rồi nộp → duyệt → công bố lại (khi công bố lại, bản ghi `tbu.academic.record` cũ chuyển sang `superseded` và tạo bản ghi `official` mới giữ nguyên `attempt_number`).

### 2.3. Tra cứu **Tổng kết học kỳ & Cảnh báo** và Xuất Bảng điểm PDF/XLSX

- Vào **`TBU-UIS -> Khảo thí & Điểm -> Tổng kết học kỳ & Cảnh báo`**:
  - Tìm kiếm / lọc theo `Mã sinh viên`, `Họ tên`, `Mã học kỳ`, `Khoa quản lý`, `Khóa`, hoặc bộ lọc nhanh **`Bình thường`**, **`Có cảnh báo học vụ`**, **`Cảnh báo mức 1`**, **`Cảnh báo mức 2`**, **`Xem xét buộc thôi học`**.
  - Mở chi tiết bản ghi để xem `TC học trong kỳ`, `TC đạt trong kỳ`, `TC đạt ngoài GPA`, `TC tính GPA kỳ`, `TC không đạt trong kỳ`, `GPA học kỳ`, `Xếp loại học kỳ`, `TC tích lũy`, `CPA tích lũy`, `Xếp loại tích lũy`, `Cảnh báo học vụ`, `Số kỳ cảnh báo liên tiếp` và `Lý do cảnh báo`. Khi cần tính lại thủ công sau thay đổi dữ liệu lịch sử, bấm **`Tính lại tổng kết`** (`action_recompute`).
- **Tải bảng điểm chính thức PDF / XLSX từ Backend:**
  - Truy cập URL (với tài khoản nội bộ có quyền đọc sinh viên tương ứng):
    - PDF (`reportlab`): `/tbu/grading/student/<student_id>/transcript/pdf`
    - Excel (`xlsxwriter`, gồm 2 sheet `BangDiem` & `TongKetHocKy`): `/tbu/grading/student/<student_id>/transcript/xlsx`
  - Cả hai định dạng **chỉ đọc từ `tbu.academic.record` (`state='official'`) và `tbu.student.term.summary`**, bảo đảm **không** xuất điểm từ phiếu nháp/chưa công bố.

---

## 3. Hướng dẫn cho **Giảng viên (Portal)**

1. Đăng nhập Cổng Giảng viên **`/my/tbu/lecturer`** bằng tài khoản Portal Giảng viên (`tbu_base.group_tbu_lecturer`).
2. Bấm thẻ **`Nhập điểm lớp học phần`** trên Dashboard hoặc chọn mục **`Nhập điểm lớp học phần`** ở thanh điều hướng bên trái để mở **`/my/tbu/lecturer/grades`**.
3. Trong danh sách phiếu điểm được phân công (`Mã phiếu`, `Học kỳ`, `Lớp học phần`, `Học phần`, `Loại / Phiên bản`, `Sĩ số / Đạt`, `Trạng thái`), bấm **`Nhập điểm`** (với phiếu **`Nháp`**) hoặc **`Xem phiếu`** (với phiếu đã nộp/duyệt/công bố) để mở **`/my/tbu/lecturer/grades/<sheet_id>`**.
4. Khi phiếu đang ở trạng thái **`Nháp`** (`draft`):
   - Nhập điểm các thành phần (thang `0.0`–`10.0`) cho từng sinh viên; đánh dấu **`Vắng CK`** (`is_absent`), **`Cấm thi`** (`is_banned`) và **`Ghi chú`** (`note`) nếu có *(các dòng **`Miễn`** được khóa chỉnh sửa điểm và cờ)*.
   - Bấm **`Lưu điểm nháp`** (`POST /my/tbu/lecturer/grades/<sheet_id>/save` kèm `csrf_token`) để lưu tạm và xem ngay điểm quy đổi dự kiến (`Điểm 10`, `Chữ`, `Điểm 4`, `Kết quả`, `Điểm liệt CK`).
   - Khi đã nhập đầy đủ điểm thành phần bắt buộc cho toàn bộ lớp, bấm **`Nộp phiếu điểm`** (`POST /my/tbu/lecturer/grades/<sheet_id>/submit` kèm `csrf_token`) để gửi về Phòng Đào tạo.
5. **Ràng buộc bảo mật & khóa sửa:**
   - Sau khi nộp (`Đã nộp`, `Đã duyệt`, `Đã công bố`), giảng viên **chỉ được xem**, mọi yêu cầu `POST /save` hoặc `POST /submit` đều bị từ chối với **`403 Forbidden`** (chỉ chỉnh sửa lại được nếu Phòng Đào tạo trả phiếu về `Nháp`).
   - Truy cập `/my/tbu/lecturer/grades/<sheet_id>` của lớp do giảng viên khác phụ trách hoặc gửi `line_id`/`comp_id` không thuộc phiếu sẽ bị chặn **`403 Forbidden`**.

---

## 4. Hướng dẫn cho **Sinh viên (Portal)**

1. Đăng nhập Cổng Sinh viên **`/my/tbu/student`** bằng tài khoản Portal Sinh viên (`tbu_base.group_tbu_student`).
2. Bấm thẻ **`Kết quả học tập & GPA/CPA`** trên Dashboard hoặc chọn mục **`Kết quả học tập`** ở thanh điều hướng bên trái để mở **`/my/tbu/student/grades`**.
3. Trên trang **`Kết quả học tập chính thức`**:
   - **Khối tổng quan:** Xem `CPA tích lũy`, `Tín chỉ tích lũy`, `Xếp loại tích lũy`, trạng thái `Cảnh báo học vụ` và `Lý do cảnh báo` (nếu có).
   - **Bảng `Điểm học phần chính thức`:** Chọn học kỳ trong danh sách thả xuống và bấm **`Lọc`** (`GET /my/tbu/student/grades?semester_code=...`) để xem điểm từng học phần (`Học kỳ`, `Mã HP`, `Tên học phần`, nhãn `Ngoài GPA` nếu có, `TC`, `Lần`, `Điểm 10`, `Chữ`, `Điểm 4`, `Kết quả`).
   - **Bảng `Tổng kết học kỳ & Cảnh báo học vụ`:** Xem chi tiết từng học kỳ (`TC đạt`, `TC ngoài GPA`, `TC tính GPA`, `TC không đạt`, `GPA kỳ`, `Xếp loại kỳ`, `TC tích lũy`, `CPA`, `Xếp loại TL`, `Cảnh báo`).
4. **Tải bảng điểm cá nhân:**
   - Bấm **`Tải bảng điểm PDF`** (`/my/tbu/student/transcript/pdf`) để tải file PDF chuẩn (`ReportLab`).
   - Bấm **`Tải bảng điểm Excel`** (`/my/tbu/student/transcript/xlsx`) để tải file `.xlsx` gồm 2 sheet `BangDiem` và `TongKetHocKy`.
5. **Bảo đảm không lộ điểm nháp & chống IDOR:**
   - Sinh viên chỉ xem được kết quả đã **`Công bố chính thức`** (`tbu.academic.record` ở trạng thái `official`) và **`tbu.student.term.summary`** của chính mình; mọi phiếu điểm **`Nháp` / `Đã nộp` / `Đã duyệt`** hoàn toàn vô hình (`0` quyền đọc trên mọi model phiếu điểm nháp).
   - Các route `/my/tbu/student/grades`, `/my/tbu/student/transcript/pdf`, `/my/tbu/student/transcript/xlsx` luôn xác định sinh viên theo tài khoản đang đăng nhập (bỏ qua mọi tham số `student_id` giả mạo từ trình duyệt).

---

## 5. Phạm vi cho **Lãnh đạo Khoa**, **Admin kỹ thuật**, **Kế toán** & **Nhóm thuần**

- **Lãnh đạo Khoa (`tbu_base.group_tbu_faculty_leader`):**
  - Thấy toàn bộ 3 menu dưới **`TBU-UIS -> Khảo thí & Điểm`** ở chế độ **chỉ đọc (`r`)**, không thấy các nút nghiệp vụ (`Nạp sinh viên từ đăng ký`, `Nộp phiếu điểm`, `Duyệt phiếu điểm`, `Công bố chính thức`, `Tạo phiếu đính chính`, `Kích hoạt quy chế`, `Lưu trữ quy chế`, `Tạo phiên bản mới`, `Tính lại tổng kết`).
  - Tại **`Phiếu điểm lớp học phần`**: chỉ đọc các phiếu có `Khoa phụ trách` (`faculty_id`) thuộc `Khoa phụ trách` (`tbu_faculty_ids`), kể cả khi lớp học phần dùng chung có sinh viên Khoa khác theo học; thông tin sinh viên hiển thị an toàn qua `student_code`, `student_name` mà không cần quyền đọc `tbu.student` của Khoa khác.
  - Tại **`Tổng kết học kỳ & Cảnh báo`**: chỉ đọc tổng kết của sinh viên thuộc `Khoa phụ trách` và có thể tải bảng điểm PDF/XLSX qua `/tbu/grading/student/<id>/transcript/pdf|xlsx` cho sinh viên thuộc Khoa mình.
- **Admin kỹ thuật (`tbu_base.group_tbu_sys_admin`):**
  - Thấy đầy đủ 3 menu dưới **`TBU-UIS -> Khảo thí & Điểm`** với quyền **chỉ đọc (`r`)** toàn bộ dữ liệu để tra cứu và kiểm tra nhật ký; không có quyền tạo/sửa/xóa và không thấy các nút thao tác nghiệp vụ.
- **Kế toán (`tbu_base.group_tbu_accountant`):**
  - **Cô lập hoàn toàn:** bị ẩn menu `Khảo thí & Điểm`, có **`0` quyền** trên tất cả các model của `tbu_grading` (bao gồm toàn bộ model quy chế, phiếu điểm nháp, dòng điểm và tổng kết học kỳ), đồng thời bị chặn **`403 Forbidden`** trên các route Portal điểm và route xuất bảng điểm `/tbu/grading/student/<id>/transcript/*`.
- **Nhóm thuần (`base.group_user` / `base.group_portal`):**
  - Default-Deny: ẩn toàn bộ menu backend và bị chặn **`403 Forbidden`** trên mọi route Portal và xuất bảng điểm.
