# Hướng dẫn sử dụng Module `tbu_finance` (P09 — Biểu giá Tín chỉ, Miễn giảm, Sinh hóa đơn `account.move` & Portal Công nợ — Gate R3)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate R3`  
> **Phạm vi:** Hướng dẫn vận hành **Biểu giá tín chỉ phiên bản hóa** (`tbu.tuition.fee.schedule`), **Miễn giảm học phí** (`tbu.tuition.exemption`), **Đợt tính học phí** (`tbu.tuition.billing.batch`), **Công nợ học phí** (`tbu.tuition.charge`), **Hóa đơn / Phiếu ghi có điều chỉnh** (`account.move`) và **Cổng Học phí & Công nợ Sinh viên** (`/my/tbu/student/finance`, `/my/tbu/student/finance/invoice/<id>`) theo từng vai trò TBU-UIS.

---

## 1. Tổng quan Menu, URL Portal & Phạm vi Truy cập theo Vai trò

Các chức năng backend của `tbu_finance` nằm dưới menu gốc **`TBU-UIS -> Tài chính & Học phí`**, gồm 6 menu con:

| Đường dẫn / Giao diện | Đối tượng chính | Kế toán (`group_tbu_accountant`) | Admin kỹ thuật (`group_tbu_sys_admin`) | Sinh viên (`group_tbu_student`) | Giảng viên, Phòng Đào tạo, Lãnh đạo Khoa |
|---|---|---|---|---|---|
| **Tài chính & Học phí -> Biểu giá tín chỉ** | `tbu.tuition.fee.schedule` | Toàn quyền (`crud`) + nút `Kích hoạt biểu giá` / `Lưu trữ biểu giá` | Chỉ đọc (`r`), **không thấy nút thao tác** | **Ẩn menu & chặn hoàn toàn (`0` quyền)** | **Ẩn menu & chặn hoàn toàn (`0` quyền)** |
| **Tài chính & Học phí -> Miễn giảm học phí** | `tbu.tuition.exemption` | Toàn quyền (`crud`) + nút `Duyệt miễn giảm` / `Hủy miễn giảm` | Chỉ đọc (`r`), **không thấy nút thao tác** | **Ẩn menu & chặn hoàn toàn (`0` quyền)** | **Ẩn menu & chặn hoàn toàn (`0` quyền)** |
| **Tài chính & Học phí -> Đợt tính học phí** | `tbu.tuition.billing.batch` | Toàn quyền (`crud`) + nút `Sinh công nợ & Hóa đơn` / `Chốt đợt tính học phí` | Chỉ đọc (`r`), **không thấy nút thao tác & tab Hóa đơn** | **Ẩn menu & chặn hoàn toàn (`0` quyền)** | **Ẩn menu & chặn hoàn toàn (`0` quyền)** |
| **Tài chính & Học phí -> Công nợ học phí** | `tbu.tuition.charge` | Toàn quyền (`crud` qua engine đợt tính; form đối soát + nút `Mở chứng từ kế toán`) | Chỉ đọc (`r`) đối soát | **Ẩn menu backend**; chỉ đọc (`r`) công nợ của **chính mình** khi `invoice_state = 'posted'` | **Ẩn menu & chặn hoàn toàn (`0` quyền)** |
| **Tài chính & Học phí -> Hóa đơn học phí** | `account.move` (`out_invoice`, `tbu_student_id != False`) | Toàn quyền (`crud` qua `account.group_account_invoice`): vào sổ & ghi nhận thanh toán | **Ẩn menu** (không thao tác chứng từ kế toán) | **Ẩn menu backend**; chỉ đọc (`r`) hóa đơn `posted` của **chính mình** | **Ẩn menu & chặn truy cập chứng từ TBU** |
| **Tài chính & Học phí -> Phiếu ghi có điều chỉnh** | `account.move` (`out_refund`, `tbu_student_id != False`) | Toàn quyền (`crud` qua `account.group_account_invoice`): vào sổ & đối trừ ghi có | **Ẩn menu** (không thao tác chứng từ kế toán) | **Ẩn menu backend**; chỉ đọc (`r`) phiếu ghi có `posted` của **chính mình** | **Ẩn menu & chặn truy cập chứng từ TBU** |
| **Portal Sinh viên** (`/my/tbu/student/finance`, `/my/tbu/student/finance/invoice/<id>`) | Web Portal | Bị chặn (`403`) | Bị chặn (`403`) | **Truy cập đầy đủ** hóa đơn/phiếu ghi có **`posted`** của **chính mình** | Bị chặn (`403`) |

> **Lưu ý cô lập quyền (Default-Deny):**
> - **Giảng viên** (`tbu_base.group_tbu_lecturer`), **Phòng Đào tạo** (`tbu_base.group_tbu_academic_office`), **Lãnh đạo Khoa** (`tbu_base.group_tbu_faculty_leader`) và các nhóm thuần (`base.group_user`, `base.group_portal`) **không có quyền truy cập** phân hệ Tài chính (`0` quyền trên cả 4 model của `tbu_finance` và bị chặn `403` trên các route `/my/tbu/student/finance*`).
> - Ngược lại, **Kế toán** vẫn giữ `0` quyền trên các phân hệ Đào tạo / Điểm (`tbu_grading`, `tbu_records`, `tbu_curriculum`, `tbu_scheduling`).

---

## 2. Hướng dẫn cho **Kế toán (`tbu_base.group_tbu_accountant`)**

### 2.1. Lập & kích hoạt **Biểu giá tín chỉ phiên bản hóa** (`tbu.tuition.fee.schedule`)

Vào **`TBU-UIS -> Tài chính & Học phí -> Biểu giá tín chỉ`**, bấm **Mới** (bản ghi khởi tạo ở trạng thái **`Nháp`**):

1. **Nhóm `Thông tin chung & Hiệu lực`:**
   - **`Mã biểu giá`** (`code`, bắt buộc): Chỉ gồm chữ cái Latin, chữ số và các dấu `_`, `-`, `.` (duy nhất không phân biệt hoa/thường, ví dụ `FEE-2026-CNTT-K20`).
   - **`Tên biểu giá`** (`name`, bắt buộc): Tên mô tả biểu giá.
   - **`Tiền tệ`** (`currency_id`), **`Hiệu lực từ ngày`** (`effective_from_date`, bắt buộc), **`Hiệu lực đến ngày`** (`effective_to_date`, để trống = vô thời hạn cho đến khi lưu trữ), **`Đang sử dụng`** (`active`).
2. **Nhóm `Đơn giá, Hệ số & Kế toán`:**
   - **`Đơn giá / tín chỉ`** (`unit_price_per_credit`, bắt buộc `> 0`), **`Hệ số học lại`** (`retake_multiplier`, mặc định `1.0`, `> 0`), **`Hệ số học cải thiện`** (`improvement_multiplier`, mặc định `1.0`, `> 0`).
   - **`Sổ nhật ký doanh thu`** (`journal_id`, tùy chọn, loại `Bán hàng`) & **`Tài khoản doanh thu`** (`income_account_id`, tùy chọn — nếu để trống sẽ lấy theo cấu hình trên Đợt tính học phí hoặc tài khoản mặc định của Sổ nhật ký).
3. **Nhóm `Phạm vi áp dụng (Để trống = Áp dụng chung)`:**
   - Có thể giới hạn theo **`Học kỳ áp dụng`** (`semester_id`), **`Khóa tuyển sinh`** (`cohort_ids`), **`Ngành đào tạo`** (`major_ids`), **`Trình độ đào tạo`** (`degree_level`), **`Hình thức đào tạo`** (`training_type`).
   - **Quy tắc ưu tiên độ khớp (`resolve_fee_schedule`):** Khi tính học phí, hệ thống tự động lọc các biểu giá **`Đang hiệu lực`** khớp ngày và đối tượng sinh viên, rồi chọn biểu giá có độ đặc thù cao nhất theo thứ tự:
     **`Khóa + Ngành` (`24`) > `Ngành` (`16`) > `Khóa` (`8`) > `Hình thức đào tạo` (`4`) / `Trình độ đào tạo` (`2`) > `Học kỳ` (`1`) > `Mặc định toàn trường` (`0`)** *(nếu đồng điểm, ưu tiên `Hiệu lực từ ngày` mới nhất)*. Nếu không có biểu giá nào khớp, hệ thống báo lỗi và **không** dùng đơn giá mặc định ngầm định.
4. **Kích hoạt, khóa sửa & lưu trữ:**
   - Bấm **`Kích hoạt biểu giá`** (`action_activate`) để chuyển từ **`Nháp`** sang **`Đang hiệu lực`**.
   - **Khóa sửa sau `Đang hiệu lực`:** Ngay khi ở trạng thái `Đang hiệu lực`, toàn bộ các trường cốt lõi (`Mã biểu giá`, `Tiền tệ`, `Đơn giá / tín chỉ`, `Hệ số học lại`, `Hệ số học cải thiện`, `Hiệu lực từ ngày` và toàn bộ phạm vi `Học kỳ / Khóa / Ngành / Trình độ / Hình thức`) **bị khóa sửa** để bảo toàn lịch sử tính phí. Chỉ còn chỉnh được `Hiệu lực đến ngày`, `Sổ nhật ký doanh thu`, `Tài khoản doanh thu`, `Ghi chú` hoặc bấm **`Lưu trữ biểu giá`** (`action_archive_schedule`) để chuyển sang **`Đã lưu trữ`** (bất biến hoàn toàn). Muốn áp dụng mức giá mới cho khóa/kỳ mới, hãy tạo một bản ghi biểu giá phiên bản mới.

### 2.2. Lập & phê duyệt **Miễn giảm học phí** (`tbu.tuition.exemption`)

Vào **`TBU-UIS -> Tài chính & Học phí -> Miễn giảm học phí`**, bấm **Mới**:

1. **Nhóm `Hồ sơ & Đối tượng áp dụng`:**
   - Nhập **`Mã hồ sơ miễn giảm`** (`code`), **`Tên chính sách miễn giảm`** (`name`), chọn **`Sinh viên`** (`student_id`), **`Học kỳ áp dụng`** (`semester_id` — để trống nếu áp dụng mọi học kỳ trong khoảng ngày hiệu lực), **`Hiệu lực từ ngày`**, **`Hiệu lực đến ngày`** (tùy chọn).
2. **Nhóm `Mức miễn giảm & Phê duyệt`:**
   - Chọn **`Loại miễn giảm`** (`discount_type`):
     - **`Theo tỷ lệ (%)`** (`percent`): Nhập **`Tỷ lệ giảm (%)`** (`(0, 100]`) và tùy chọn **`Trần giảm tối đa / học kỳ`** (`max_discount_amount`, để `0` nếu không giới hạn trần).
     - **`Số tiền cố định`** (`fixed_amount`): Nhập **`Số tiền giảm cố định`** (`discount_amount > 0`) — đây là hạn mức tối đa được trừ dần qua các học phần của sinh viên trong 1 học kỳ.
   - Nhập **`Lý do / Số quyết định`** (`reason`, bắt buộc).
3. **Duyệt & khóa hủy:**
   - Bấm **`Duyệt miễn giảm`** (`action_approve`) để chuyển từ **`Nháp`** sang **`Đã duyệt`** (hệ thống tự ghi nhận người duyệt và thời điểm duyệt, đồng thời khóa sửa các trường cốt lõi).
   - **Lưu ý quy tắc áp dụng & khóa hủy:** Hệ thống **không** cộng dồn nhiều chính sách miễn giảm — nếu sinh viên có nhiều hồ sơ `Đã duyệt` cùng khớp trong kỳ, đợt tính sẽ chọn **1 chính sách có lợi nhất** (giảm được nhiều nhất). Nút **`Hủy miễn giảm`** (`action_cancel`) chỉ cho phép thực hiện nếu hồ sơ miễn giảm **chưa** được áp vào công nợ (`tbu.tuition.charge`); nếu đã vào công nợ, hệ thống sẽ chặn hủy để giữ nguyên chứng từ đối soát.

### 2.3. Chạy **Đợt tính học phí** & Sinh / Quản lý **Hóa đơn** (`tbu.tuition.billing.batch`)

Vào **`TBU-UIS -> Tài chính & Học phí -> Đợt tính học phí`**, bấm **Mới**:

```
[Nháp] ──(Sinh công nợ & Hóa đơn)──> [Đã sinh công nợ & hóa đơn] ──(Chốt đợt tính học phí)──> [Đã chốt đợt]
                                            │   ▲
                                            └───┘ (Chạy lại: idempotent, đồng bộ ĐK mới & rút/đổi lớp)
```

1. **Thiết lập đợt tính học phí:**
   - Nhập **`Mã đợt tính học phí`** (`code`), **`Tên đợt tính học phí`** (`name`), chọn **`Học kỳ`** (`semester_id`, bắt buộc đang ở trạng thái `Mở đăng ký` hoặc `Đã đóng`), **`Ngày lập hóa đơn`** (`invoice_date`), **`Hạn thanh toán`** (`due_date >= invoice_date`).
   - Trong **`Cấu hình Kế toán & Tổng hợp`**: chọn **`Sổ nhật ký bán hàng`** (`journal_id`, loại `Bán hàng`) và tùy chọn **`Tài khoản doanh thu`** (`income_account_id`). *(Lưu ý: Công ty phải có sẵn tài khoản công nợ phải thu `asset_receivable` và tài khoản doanh thu ở Biểu giá / Đợt tính / Sổ nhật ký).*
2. **Chạy sinh công nợ & hóa đơn (`Sinh công nợ & Hóa đơn`):**
   - Bấm **`Sinh công nợ & Hóa đơn`** (`action_generate_charges_and_invoices`).
   - Hệ thống đọc các lượt đăng ký `tbu.enrollment` của học kỳ đó, tính tiền chính xác bằng `Decimal` (`ROUND_HALF_UP`), sinh công nợ `tbu.tuition.charge` với khóa **`charge_key`** (`UniqueIndex` ở tầng PostgreSQL) và gom theo `(Sinh viên, Học kỳ, Tiền tệ, Sổ nhật ký)` vào hóa đơn nháp **`account.move` (`out_invoice`)**.
   - **Tính chất Idempotent chống trùng:** Bạn có thể bấm **`Sinh công nợ & Hóa đơn`** nhiều lần (hoặc tạo đợt mới cùng học kỳ) để đồng bộ thêm sinh viên mới đăng ký — hệ thống **tuyệt đối không** sinh trùng công nợ, không tạo trùng hóa đơn hay trùng dòng chi tiết cho các lượt đăng ký đã tính.
3. **Vào sổ hóa đơn (`out_invoice`) & Ghi nhận thanh toán chuẩn `account`:**
   - Trên form Đợt tính học phí, mở tab **`Hóa đơn & Phiếu ghi có`** hoặc bấm stat button **`Hóa đơn`** (hoặc vào menu **`Tài chính & Học phí -> Hóa đơn học phí`**).
   - Kiểm tra khối **`Thông tin Truy vết TBU-UIS`** (`Sinh viên TBU`, `Học kỳ TBU`, `Đợt tính học phí`) và bấm **`Xác nhận`** (`action_post` của `account.move`) để **vào sổ (`posted`)** hóa đơn. *(Chỉ các hóa đơn đã vào sổ mới hiển thị cho Sinh viên trên Portal).*
   - Khi sinh viên nộp tiền, mở hóa đơn đã vào sổ và bấm **`Ghi nhận thanh toán`** (`account.payment.register` chuẩn của Odoo `account`) để ghi nhận thanh toán một phần hoặc toàn phần.
4. **Xử lý khi Sinh viên rút lớp / đổi lớp (`dropped`):**
   - Khi Phòng Đào tạo hoặc Sinh viên thực hiện rút/đổi lớp trên `tbu.enrollment` (chuyển lượt đăng ký cũ sang `Đã rút` — và tạo lượt mới nếu đổi lớp), Kế toán chỉ cần bấm lại **`Sinh công nợ & Hóa đơn`** trên đợt tính học phí:
     - **Trường hợp hóa đơn gốc còn `Nháp` (`draft`):** Hệ thống tự động gỡ dòng học phần đã rút khỏi hóa đơn nháp và chuyển bản ghi công nợ về **`Đã hủy`** (nếu hóa đơn nháp không còn dòng nào sẽ tự động hủy hóa đơn nháp đó), không phát sinh phiếu ghi có.
     - **Trường hợp hóa đơn gốc đã `Đã vào sổ` (`posted`):** Hóa đơn gốc giữ nguyên bất biến; hệ thống tự sinh công nợ điều chỉnh **`Điều chỉnh rút/đổi lớp`** (`charge_key` kết thúc `-DROP`), chuyển công nợ gốc sang **`Đã điều chỉnh`**, và tự tạo **`Phiếu ghi có điều chỉnh`** (`out_refund` ở trạng thái **`Nháp`**, liên kết hóa đơn gốc). Kế toán vào menu **`Tài chính & Học phí -> Phiếu ghi có điều chỉnh`** (hoặc stat button **`Phiếu ghi có`**), kiểm tra và bấm **`Xác nhận`** để vào sổ phiếu ghi có. *(Nếu đổi lớp, hệ thống đồng thời sinh công nợ và hóa đơn nháp cho lớp mới).*
5. **Chốt đợt tính học phí:**
   - Khi đã hoàn tất đối soát và không cần đồng bộ thêm đăng ký/rút lớp cho đợt này, bấm **`Chốt đợt tính học phí`** (`action_done`) để khóa đợt ở trạng thái **`Đã chốt đợt`**.

---

## 3. Hướng dẫn cho **Admin kỹ thuật (`tbu_base.group_tbu_sys_admin`)**

- Dưới menu **`TBU-UIS -> Tài chính & Học phí`**, Admin kỹ thuật thấy 4 mục: **`Đợt tính học phí`**, **`Công nợ học phí`**, **`Miễn giảm học phí`**, **`Biểu giá tín chỉ`** ở chế độ **chỉ đọc (`r`)** phục vụ kiểm tra cấu hình và đối soát dữ liệu.
- Admin kỹ thuật **không thấy** các menu kế toán **`Hóa đơn học phí`** và **`Phiếu ghi có điều chỉnh`**, **không thấy** các nút nghiệp vụ (`Kích hoạt biểu giá`, `Lưu trữ biểu giá`, `Duyệt miễn giảm`, `Hủy miễn giảm`, `Sinh công nợ & Hóa đơn`, `Chốt đợt tính học phí`, tab `Hóa đơn & Phiếu ghi có`) và không thể tạo/sửa/xóa số liệu tài chính.
- Trong **`Công nợ học phí`**, có thể lọc nhanh theo `Hóa đơn đã vào sổ`, `Chưa thanh toán`, `Thanh toán một phần`, `Đã thanh toán` hoặc theo `Loại công nợ` để hỗ trợ đối soát kỹ thuật.

---

## 4. Hướng dẫn cho **Sinh viên (Portal — `tbu_base.group_tbu_student`)**

1. Đăng nhập Cổng Sinh viên **`/my/tbu/student`** bằng tài khoản Portal Sinh viên.
2. Bấm thẻ **`Học phí & Công nợ`** trên Dashboard hoặc chọn mục **`Học phí & Công nợ`** ở thanh điều hướng bên trái để mở **`/my/tbu/student/finance`**.
3. Trên trang **`Học phí & Công nợ`**:
   - **Khối tổng hợp 4 chỉ số:** Theo dõi **`Tổng học phí đã phát hành`**, **`Điều chỉnh / Ghi có`**, **`Đã thanh toán`** và **`Còn phải nộp`**.
   - **Lọc theo học kỳ:** Chọn học kỳ trong danh sách thả xuống và bấm **`Lọc`** (`GET /my/tbu/student/finance?semester_code=...`).
   - **Bảng `Hóa đơn & Phiếu ghi có đã phát hành`:** Xem danh sách các chứng từ đã phát hành (`Hóa đơn học phí` và `Phiếu ghi có điều chỉnh`), `Ngày lập`, `Hạn thanh toán`, `Tổng tiền`, `Còn nợ` và trạng thái `Thanh toán` (`Chưa thanh toán`, `Thanh toán một phần`, `Đã thanh toán`, `Đã đảo / ghi có`, ...).
   - **Bảng `Chi tiết công nợ học phần`:** Theo dõi từng học phần gắn với hóa đơn đã phát hành (`Học kỳ`, `Học phần`, `Lớp HP`, `TC`, `Loại`, `Học phí gốc`, `Miễn giảm`, `Giá trị ròng`, `Chứng từ`).
4. **Xem chi tiết từng hóa đơn / phiếu ghi có:**
   - Bấm vào `Số chứng từ` hoặc nút **`Xem`** để mở **`/my/tbu/student/finance/invoice/<id>`**.
   - Xem thông tin tổng quan (`Ngày lập`, `Hạn thanh toán`, `Tổng tiền`, `Còn phải nộp`), **`Nội dung chứng từ`** (kèm tổng kết `Tổng cộng`, `Đã thanh toán / bù trừ`, `Còn lại`) và **`Bảng kê công nợ học phần`** (`Đơn giá`, `Hệ số`, `Học phí gốc`, `Miễn giảm`, `Thực thu / hoàn`).
5. **Quy tắc bảo mật & ẩn chứng từ chưa phát hành:**
   - Sinh viên **chỉ thấy** hóa đơn và phiếu ghi có ở trạng thái **đã phát hành (`posted`)** của **chính mình**.
   - Toàn bộ hóa đơn đang ở trạng thái **`Nháp` (`draft`)** hoặc **`Đã hủy` (`cancel`)** được **ẩn hoàn toàn** khỏi Portal; mọi truy cập trực tiếp qua URL `/my/tbu/student/finance/invoice/<id>` tới chứng từ nháp/hủy hoặc chứng từ của sinh viên khác đều bị chặn với **`403 Forbidden`**.
