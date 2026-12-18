# Hướng dẫn sử dụng Module `tbu_records` (P05 — Sổ Kết quả Học tập Chính thức)

> **Phạm vi:** Hướng dẫn tra cứu, quản lý vòng đời **Sổ kết quả học tập chính thức** (`tbu.academic.record`), quy trình **Import Kết quả học tập (CSV)** (`tbu.record.import.wizard`), cơ chế kiểm tra điều kiện tiên quyết từ nguồn sự thật duy nhất (Source of Truth), và phạm vi phân quyền theo từng vai trò trên Odoo 20.

---

## 1. Tổng quan Menu & Phạm vi Truy cập theo Vai trò

Toàn bộ chức năng backend của `tbu_records` nằm dưới menu **`TBU-UIS -> Kết quả Học tập`**, gồm 2 menu:

| Tên menu | Model | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Sinh viên (Portal) | Giảng viên (Portal) | Kế toán |
|---|---|---|---|---|---|---|---|
| **Sổ kết quả học tập** | `tbu.academic.record` | Toàn quyền (`crud`) + công bố / điều chỉnh / hủy | Chỉ đọc toàn trường (không thấy nút thao tác) | Chỉ đọc bản ghi **`Chính thức`** của SV thuộc `Khoa phụ trách` | Không thấy menu backend; chỉ đọc bản ghi **`Chính thức`** của chính mình qua API / Portal (`P07a`, `P07b`) | **Bị chặn** (0 quyền, ẩn menu) | **Bị chặn** (0 quyền, ẩn menu) |
| **Import Kết quả học tập (CSV)** | `tbu.record.import.wizard` / `tbu.record.import.line` | Toàn quyền trên phiên import do mình tạo | **Bị chặn** (ẩn menu) | **Bị chặn** (ẩn menu) | **Bị chặn** (0 quyền) | **Bị chặn** (0 quyền) | **Bị chặn** (0 quyền) |

---

## 2. Hướng dẫn cho **Phòng Đào tạo**

### 2.1. Tra cứu & Quản lý **Sổ kết quả học tập** (`tbu.academic.record`)

Vào **`TBU-UIS -> Kết quả Học tập -> Sổ kết quả học tập`**:

#### A. Tìm kiếm, Lọc & Nhóm dữ liệu
- **Ô tìm kiếm nhanh:** Hỗ trợ tìm theo **`Mã sinh viên`** (`student_code`), **`Tên sinh viên`** (`student_name`), **`Mã học phần`** (`course_code`), **`Tên học phần`** (`course_name`), **`Mã học kỳ`** (`semester_code`) và **`Mã tham chiếu`** (`external_ref`).
- **Bộ lọc nhanh:** **`Chính thức`**, **`Nháp`**, **`Đã thay thế`**, **`Đã hủy`**, **`Đạt`**, **`Không đạt`**.
- **Nhóm theo:** **`Học kỳ`**, **`Học phần`**, **`Khoa`**, **`Trạng thái`**, **`Nguồn`**.

#### B. Tạo mới bản ghi **`Nháp`** & Công bố **`Chính thức`** (`draft -> official`)
1. Bấm **Tạo mới** — mọi bản ghi tạo trực tiếp luôn khởi tạo ở trạng thái **`Nháp`** (`draft`).
2. Điền thông tin tại nhóm **`Kết quả học tập`**:
   - **`Sinh viên`** (`student_id`), **`Học phần`** (`course_id`), **`Học kỳ`** (`semester_id`).
   - **`Lần học`** (`attempt_number`, mặc định `1`, `>= 1`), **`Phiên bản`** (`revision`, mặc định `1`, `>= 1`).
   - **`Nguồn`** (`source_type`): chọn `Import dữ liệu lịch sử`, `Công nhận / Chuyển đổi điểm`, `Công bố từ Khảo thí`, hoặc `Điều chỉnh / Phúc khảo`.
3. Điền thông tin tại nhóm **`Điểm và tín chỉ`**:
   - **`Tín chỉ ghi nhận`** (`credits_snapshot`, bắt buộc `> 0`): khi chọn **`Học phần`** ở trạng thái `Nháp`, hệ thống tự gợi ý lấy theo số tín chỉ hiện hành của học phần đó.
   - **`Điểm hệ 10`** (`score_10`, trong khoảng `0–10` hoặc để trống với môn miễn/chuyển đổi), **`Điểm chữ`** (`letter_grade`, tối đa 10 ký tự), **`Điểm hệ 4`** (`score_4`, trong khoảng `0–4` hoặc để trống), **`Đạt`** (`is_passed`).
   - *Lưu ý:* `tbu_records` lưu nguyên giá trị do nguồn công nhận nhập vào, không tự quy đổi điểm hay tự gán cờ `Đạt`. Điểm `0` được lưu tách biệt với ô điểm để trống.
4. *(Tùy chọn)* Nhập **`Ghi chú`** (`note`) và **`Mã tham chiếu`** (`external_ref`, phải là duy nhất nếu có) trong tab **`Ghi chú và tham chiếu`**.
5. Lưu bản ghi, kiểm tra lại số liệu rồi bấm nút **`Công bố chính thức`** trên thanh tiêu đề để chuyển trạng thái **`Nháp` -> `Chính thức`**.
   - Mỗi tổ hợp `(Sinh viên, Học phần, Học kỳ, Lần học)` chỉ được có tối đa **1 bản ghi `Chính thức`**.
   - Khi công bố thành công, hệ thống tự ghi **`Người công bố`** và **`Ngày công bố`** trong tab **`Nhật ký`**.

#### C. Điều chỉnh bản ghi đã công bố (**`Tạo bản điều chỉnh`**)
Khi cần phúc khảo hoặc sửa sai sót trên bản ghi **`Chính thức`**:
1. Mở bản ghi **`Chính thức`** cần điều chỉnh, bấm nút **`Tạo bản điều chỉnh`** trên thanh tiêu đề.
2. Hệ thống tự tạo và mở một bản ghi **`Nháp`** mới với:
   - Cùng `(Sinh viên, Học phần, Học kỳ, Lần học)`;
   - **`Phiên bản`** (`revision`) tự động tăng thêm `1`;
   - **`Nguồn`** đặt thành `Điều chỉnh / Phúc khảo`;
   - Trường **`Thay thế`** (`supersedes_id`) trong tab **`Ghi chú và tham chiếu`** liên kết tới bản ghi `Chính thức` cũ.
3. Chỉnh sửa điểm, trạng thái **`Đạt`**, **`Tín chỉ ghi nhận`** hoặc **`Ghi chú`** trên bản `Nháp` mới, sau đó bấm **`Công bố chính thức`**.
4. Bản mới chuyển sang **`Chính thức`**, đồng thời bản cũ tự động chuyển sang **`Đã thay thế`** (`superseded`) và gắn liên kết **`Bản thay thế`** (`superseded_by_id`) để bảo toàn chuỗi truy vết lịch sử.

#### D. Hủy bản ghi (`cancelled`) & Quy tắc bất biến
- **Với bản ghi `Nháp`:** Có thể sửa trực tiếp, xóa (nếu chưa được tham chiếu), hoặc bấm **`Hủy bản nháp`** trên thanh tiêu đề để chuyển sang **`Đã hủy`**.
- **Với bản ghi `Chính thức`:** Trên giao diện form không có nút hủy trực tiếp; việc hủy bản ghi `Chính thức` chỉ thực hiện qua phương thức nghiệp vụ **`action_cancel(reason)`** (RPC/API) và **bắt buộc** phải có lý do không rỗng (`reason`). Sau khi hủy, hệ thống ghi **`Người hủy`**, **`Ngày hủy`** và **`Lý do hủy`** trong tab **`Nhật ký`**.
- **Tính bất biến & Bảo toàn `credits_snapshot`:**
  - Ngay khi chuyển sang **`Chính thức`**, **`Đã thay thế`** hoặc **`Đã hủy`**, toàn bộ bản ghi trở thành **bất biến hoàn toàn**: không thể chỉnh sửa bất kỳ trường nào, không thể xóa và không thể chuyển ngược về `Nháp`.
  - **`Tín chỉ ghi nhận`** (`credits_snapshot`) được đóng băng theo bản ghi đã công bố; việc thay đổi số tín chỉ trên danh mục **`Học phần`** về sau **không** làm thay đổi kết quả lịch sử trong sổ.

---

### 2.2. Quy trình **Import Kết quả học tập (CSV)** (`tbu.record.import.wizard`)

Vào **`TBU-UIS -> Kết quả Học tập -> Import Kết quả học tập (CSV)`**:

#### Bước 1: Chuẩn bị tệp CSV (mã hóa UTF-8)
- **4 cột bắt buộc:**
  - `student_code`: Mã sinh viên (khớp không phân biệt hoa/thường, hỗ trợ cả sinh viên đã lưu trữ/tốt nghiệp).
  - `course_code`: Mã học phần (khớp không phân biệt hoa/thường).
  - `semester_code`: Mã học kỳ (khớp không phân biệt hoa/thường, hỗ trợ cả học kỳ đã đóng).
  - `is_passed`: Kết quả đạt (`true`/`false`, `yes`/`no`, hoặc `1`/`0`).
- **9 cột tùy chọn:**
  - `attempt_number` (mặc định `1`), `revision` (mặc định `1`), `source_type` (`historical_import`, `recognized_transfer`, `grading_publish`, `adjustment`; nếu để trống sẽ lấy theo **`Nguồn mặc định`**), `score_10` (`0–10`), `letter_grade` (tối đa 10 ký tự), `score_4` (`0–4`), `credits_snapshot` (`> 0`; nếu để trống tự lấy từ tín chỉ hiện hành của học phần), `external_ref` (duy nhất), `note`.

#### Bước 2: Chạy thử đối soát (`dry_run`)
1. Chọn **`Tệp CSV`** và **`Dấu phân cách`** (`Dấu phẩy (,)` hoặc `Dấu chấm phẩy (;)`).
2. Giữ bật **`Chạy thử`** (`dry_run = True`, mặc định bật).
3. Chọn **`Công bố ngay`** (bật để tạo & chuyển thẳng `Chính thức`; tắt để tạo ở trạng thái `Nháp`) và **`Nguồn mặc định`** (`Import dữ liệu lịch sử` hoặc `Công nhận / Chuyển đổi điểm`).
4. Bấm **`Chạy đối soát / Import`**.
5. Hệ thống kiểm tra từng dòng bên trong `savepoint()` rồi **hoàn tác toàn bộ** (`Đã tạo = 0`), hiển thị kết quả tổng hợp (**`Tổng số dòng`**, **`Dòng hợp lệ`**, **`Dòng lỗi`**) và bảng **`Đối soát`** chi tiết từng dòng (`Dòng`, `Trạng thái`, `Thao tác`, `Thông báo`).

#### Bước 3: Import chính thức & Cơ chế Rollback Nguyên tử
1. Sau khi `Chạy thử` đạt `Dòng lỗi = 0`, mở lại **`Import Kết quả học tập (CSV)`** (hoặc tạo phiên mới), tải lại tệp CSV sạch, **tắt `Chạy thử`** (`dry_run = False`) và bấm **`Chạy đối soát / Import`**.
2. **Cơ chế rollback nguyên tử (Atomic):** Nếu trong tệp có **dù chỉ 1 dòng lỗi** (sai mã SV/học phần/học kỳ, sai số cột, điểm vượt biên, trùng `(sinh viên, học phần, học kỳ, lần học, phiên bản)` trong tệp, trùng `external_ref`, hoặc trùng lần học đã có bản `Chính thức` khi bật **`Công bố ngay`**), toàn bộ lô import bị **hoàn tác hoàn toàn** (`Đã tạo = 0`, không có dữ liệu dở dang nào được ghi vào DB) kèm thông báo lỗi cụ thể cho từng dòng để xử lý trước khi chạy lại.

---

## 3. Hướng dẫn cho **Lãnh đạo Khoa**

- Tài khoản **`Lãnh đạo Khoa`** vào **`TBU-UIS -> Kết quả Học tập -> Sổ kết quả học tập`** với quyền **chỉ đọc**.
- Hệ thống tự động cô lập dữ liệu theo phạm vi được cấp:
  - Chỉ xem được các bản ghi ở trạng thái **`Chính thức`** (`state = 'official'`) của sinh viên thuộc danh sách **`Khoa phụ trách`** (`tbu_faculty_ids`), bao gồm cả các học phần đại cương/dùng chung mà sinh viên Khoa mình đã học.
  - Toàn bộ bản ghi **`Nháp`**, **`Đã thay thế`**, **`Đã hủy`** và kết quả của sinh viên Khoa khác bị ẩn hoàn toàn.
- **Không** thấy menu **`Import Kết quả học tập (CSV)`** và **không** thấy các nút **`Công bố chính thức`**, **`Tạo bản điều chỉnh`**, **`Hủy bản nháp`**.

---

## 4. Hướng dẫn cho **Admin kỹ thuật**

- **`Admin kỹ thuật`** truy cập **`TBU-UIS -> Kết quả Học tập -> Sổ kết quả học tập`** với quyền **chỉ đọc toàn trường** (xem được mọi trạng thái và tab **`Nhật ký`** để kiểm tra dữ liệu, đối chiếu audit và hỗ trợ vận hành).
- **Không** có quyền tạo, sửa, xóa trên `tbu.academic.record`, **không** thấy các nút thao tác vòng đời trên form và **bị chặn** truy cập menu **`Import Kết quả học tập (CSV)`**. Mọi nghiệp vụ nhập/công bố/điều chỉnh điểm do **`Phòng Đào tạo`** thực hiện.

---

## 5. Vai trò **Sinh viên** & Các vai trò bị ẩn/cấm (**Kế toán**, **Giảng viên**)

- **Sinh viên (`group_tbu_student` — Portal):**
  - Không dùng giao diện backend; chỉ được phép đọc bản ghi ở trạng thái **`Chính thức`** của **chính mình** thông qua API và các module Portal/Đăng ký tín chỉ sau này (`P07a`, `P07b`).
  - Các trường nhãn hiển thị an toàn (`student_code`, `student_name`, `course_code`, `course_name`, `semester_code`, `semester_name`, `faculty_name`) được tính sẵn trên bản ghi để sinh viên xem được kết quả mà không cần cấp quyền đọc trực tiếp danh mục học phần/học kỳ/khoa; mọi truy cập chéo sang sinh viên khác (IDOR) hoặc bản ghi ngoài `Chính thức` đều bị chặn.
- **Kế toán (`group_tbu_accountant`) & Giảng viên (`group_tbu_lecturer`):**
  - Bị **chặn truy cập hoàn toàn (Default-Deny, 0 quyền)** trên toàn bộ các model của `tbu_records` và **không thấy menu `Kết quả Học tập`**.

---

## 6. Cơ chế Kiểm tra Tiên quyết cho Đăng ký Tín chỉ (Source of Truth)

`tbu_records` đóng vai trò **nguồn sự thật duy nhất (Source of Truth)** phục vụ tra cứu lịch sử học tập và kiểm tra điều kiện đăng ký tín chỉ cho `P07b (tbu_enrollment)` mà **không hard-code quy chế đào tạo**:

1. **Tách biệt quy chế chấm điểm khỏi sổ kết quả:** `tbu_records` không đặt công thức tính điểm trung bình hay ngưỡng điểm đạt cố định; tiêu chí **`Đạt`** (`is_passed`) do nguồn công nhận (`Import`, `Công nhận / Chuyển đổi`, hoặc `P08 — Khảo thí`) xác định theo quy chế của từng khóa/học kỳ trước khi ghi vào sổ.
2. **Chỉ xét kết quả `Chính thức`:** Hai API công khai `check_student_prerequisites(student, course, target_semester=None)` và `get_student_passed_course_ids(student, include_equivalents=False, target_date=None)` chỉ căn cứ trên các bản ghi có `state = 'official'` (bỏ qua `Nháp`, `Đã thay thế`, `Đã hủy`).
3. **Đối chiếu 3 loại điều kiện & Học phần tương đương theo học kỳ mục tiêu:**
   - Khi kiểm tra cho học kỳ mục tiêu (`target_semester`), hệ thống tự động lọc lịch sử trước ngày bắt đầu học kỳ đó và tính cả các **Học phần tương đương** còn hiệu lực tại thời điểm kiểm tra.
   - **`Tiên quyết`** (`prerequisite`): Phải có bản ghi **`Chính thức`** ở học kỳ trước với **`Đạt = True`**.
   - **`Học trước`** (`previous`): Mặc định chỉ cần đã có bản ghi **`Chính thức`** ở học kỳ trước; nếu quy tắc trong `tbu_curriculum` gắn **`Mã tham số quy chế`** (`rule_param_code`) cấu hình yêu cầu đạt (`'require_passed': true`) trong tham số hệ thống (`tbu.system.parameter`), hệ thống tự đọc tham số động đó thay vì hard-code.
   - **`Song hành`** (`corequisite`): Kiểm tra đã có bản ghi **`Chính thức`** tính đến học kỳ mục tiêu hay chưa; nếu chưa có trong sổ, API trả về danh sách thiếu (`missing_corequisites`) để module đăng ký tín chỉ kiểm tra sinh viên có đăng ký đồng thời trong cùng học kỳ hay không.
