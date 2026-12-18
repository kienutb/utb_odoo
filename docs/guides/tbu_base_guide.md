# Hướng dẫn sử dụng Module `tbu_base` (P01 — Phân quyền & Tham số hệ thống)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate P01`  
> **Phạm vi:** Hướng dẫn thực hành phân quyền nền tảng (6 nhóm quyền TBU-UIS) và quản trị tham số hệ thống theo phiên bản hiệu lực (`tbu.system.parameter`) trên Odoo 20.

---

## 1. Tổng quan 6 nhóm quyền TBU-UIS & Nguyên tắc tách biệt Internal vs Portal

Hệ thống TBU-UIS tổ chức phân quyền dưới nhóm danh mục **TBU-UIS** (`tbu_base.module_category_tbu_uis`) với **6 nhóm quyền chuẩn** chia làm 2 khối tách biệt hoàn toàn:

| STT | Nhóm quyền (`res.groups`) | Quyền hạn chính (`res.groups.privilege`) | Loại tài khoản | Phạm vi vai trò |
|---|---|---|---|---|
| 1 | **Admin kỹ thuật** | Quản trị kỹ thuật | Internal (`base.group_system`) | Quản trị tham số hệ thống, cấu hình kỹ thuật và phân quyền; không can thiệp sửa điểm/nghiệp vụ đào tạo trái quy trình. |
| 2 | **Phòng Đào tạo** | Phòng Đào tạo | Internal (`base.group_user`) | Đọc tham số đang hiệu lực; vận hành CTĐT, kế hoạch mở lớp, quy chế, bảng điểm toàn trường (tại các module nghiệp vụ). |
| 3 | **Lãnh đạo Khoa** | Lãnh đạo Khoa | Internal (`base.group_user`) | Đọc tham số đang hiệu lực; xem/duyệt nghiệp vụ trong phạm vi Khoa/Ngành trực thuộc (tại các module nghiệp vụ). |
| 4 | **Kế toán** | Kế toán | Internal (`base.group_user`) | Đọc tham số đang hiệu lực; quản trị học phí, công nợ, thanh toán; cô lập khỏi nghiệp vụ sửa điểm/CTĐT. |
| 5 | **Giảng viên** | Giảng viên | Portal (`base.group_portal`) | Truy cập Cổng thông tin (Portal) cho lớp học phần được phân công; không truy cập cấu hình hệ thống Backend. |
| 6 | **Sinh viên** | Sinh viên | Portal (`base.group_portal`) | Truy cập Cổng thông tin (Portal) cho dữ liệu cá nhân; không truy cập cấu hình hệ thống Backend. |

### Lưu ý quan trọng khi gán quyền người dùng (`res.users`)
- **Không gán chéo nhóm Internal và Portal cho cùng 1 tài khoản:** Theo cơ chế `disjoint_ids` của Odoo 20, 4 nhóm nội bộ (`Admin kỹ thuật`, `Phòng Đào tạo`, `Lãnh đạo Khoa`, `Kế toán`) gắn với loại tài khoản **Internal** (`base.group_user`), còn 2 nhóm ngoài cổng (`Giảng viên`, `Sinh viên`) gắn với loại tài khoản **Portal** (`base.group_portal`).
- Nếu gán đồng thời một nhóm Internal và một nhóm Portal cho cùng 1 user, hệ thống sẽ **từ chối lưu** và báo lỗi xung đột loại người dùng (`ValidationError`).
- **Nguyên tắc mặc định từ chối (Default-Deny):** Tài khoản Internal hoặc Portal thuần không thuộc 6 nhóm trên sẽ không có quyền truy cập vào dữ liệu nghiệp vụ của TBU-UIS.

---

## 2. Hướng dẫn cho **Admin kỹ thuật** (`Admin kỹ thuật`)

### 2.1. Truy cập chức năng Tham số hệ thống
- Đăng nhập bằng tài khoản thuộc nhóm **Admin kỹ thuật** (mặc định hệ thống gán sẵn cho `base.user_root` và `base.user_admin`).
- Vào menu: **`TBU-UIS -> Cấu hình -> Tham số hệ thống`**.

### 2.2. Tạo mới một tham số hệ thống
1. Bấm **Mới** (`New`) để tạo bản ghi tham số (trạng thái khởi tạo mặc định là **Nháp**).
2. Điền đầy đủ các thông tin:
   - **Tên tham số** (`name`): Tên mô tả dễ hiểu (ví dụ: *Chế độ bảo trì Portal*).
   - **Mã tham số** (`code`): Chỉ dùng chữ thường, chữ số, dấu chấm `.` và gạch dưới `_`, bắt đầu bằng chữ cái (ví dụ: `tbu.portal.maintenance_mode`). Không viết hoa, không chứa khoảng trắng.
   - **Nhóm cấu hình** (`category`): Chọn một trong 6 nhóm (`Hệ thống chung`, `Đào tạo & Quy chế`, `Đăng ký tín chỉ`, `Khảo thí & Điểm`, `Học phí & Tài chính`, `Bảo mật & Phiên`).
   - **Phiên bản** (`version`): Mặc định là `1` (`>= 1`). Cặp `(Mã tham số, Phiên bản)` là duy nhất.
   - **Kiểu dữ liệu** (`value_type`) và **Giá trị thô** (`value_raw`): Nhập giá trị đúng định dạng kiểu đã chọn:
     - `Chuỗi ký tự`: Văn bản bất kỳ.
     - `Số nguyên`: Số nguyên hợp lệ (ví dụ: `15`).
     - `Số thực`: Số thực hợp lệ (không chấp nhận `NaN` hoặc `Inf`).
     - `Đúng/Sai (Boolean)`: Chỉ nhận `true`, `false`, `1`, `0` (không phân biệt hoa thường).
     - `Ngày (YYYY-MM-DD)`: Đúng định dạng `YYYY-MM-DD` (ví dụ: `2026-09-01`).
     - `JSON`: Chuỗi JSON hợp lệ (ví dụ: `{"max_credits": 24}`).
   - **Hiệu lực từ** (`effective_from`): Ngày bắt đầu áp dụng (bắt buộc, mặc định là ngày hiện tại).
   - **Hiệu lực đến** (`effective_to`): Ngày kết thúc áp dụng (để trống nếu áp dụng vô thời hạn cho đến khi đóng; nếu nhập phải `>= Hiệu lực từ`).
   - Tab **Mô tả & Lý do**: Ghi rõ ý nghĩa/phạm vi tác động vào **Mô tả** và nguyên nhân tạo/sửa vào **Lý do thay đổi**.
3. Bấm **Lưu**. Khi còn ở trạng thái **Nháp**, Admin kỹ thuật có thể chỉnh sửa mọi trường hoặc xóa bản ghi nếu không còn nhu cầu.

### 2.3. Vòng đời & Các nút thao tác: `Kích hoạt`, `Lưu trữ`, `Tạo phiên bản mới`

```
[Nháp] ──(Kích hoạt)──> [Đang hiệu lực] ──(Lưu trữ)──> [Đã lưu trữ (Bất biến)]
                              │                             │
                              └──(Tạo phiên bản mới)────────┴──> [Nháp (version + 1)]
```

1. **Nút `Kích hoạt`** *(hiển thị ở trạng thái `Nháp`)*:
   - Chuyển bản ghi từ **Nháp** sang **Đang hiệu lực** và tự động ghi nhận **Người kích hoạt**, **Thời điểm kích hoạt** trong tab **Nhật ký hệ thống (Audit)**.
   - **Điều kiện:** Khoảng `[Hiệu lực từ, Hiệu lực đến]` không được chồng lấn với bất kỳ bản ghi **Đang hiệu lực** nào khác có cùng `Mã tham số`. Ngoài ra, tại cùng một thời điểm, mỗi `Mã tham số` chỉ được có **tối đa 1 phiên bản Đang hiệu lực chưa ấn định `Hiệu lực đến`**.
   - **Lưu ý sau khi kích hoạt:** Không thể xóa bản ghi; trên biểu mẫu chỉ còn sửa được `Hiệu lực đến`, `Lý do thay đổi` và `Mô tả` — các trường `Tên tham số`, `Mã tham số`, `Nhóm cấu hình`, `Phiên bản`, `Kiểu dữ liệu`, `Giá trị thô` và `Hiệu lực từ` chuyển sang chỉ đọc để bảo toàn lịch sử.

2. **Nút `Lưu trữ`** *(hiển thị ở trạng thái `Đang hiệu lực`)*:
   - Chuyển bản ghi từ **Đang hiệu lực** sang **Đã lưu trữ** và tự động ghi nhận **Người lưu trữ**, **Thời điểm lưu trữ**.
   - Bản ghi **Đã lưu trữ** là **bất biến**: không thể sửa bất kỳ trường nào và không thể xóa, cũng không thể chuyển ngược trạng thái.

3. **Nút `Tạo phiên bản mới`** *(hiển thị ở trạng thái `Đang hiệu lực` hoặc `Đã lưu trữ`)*:
   - Sinh ra một bản ghi **Nháp** mới sao chép thông tin tham số nguồn, tự động tăng **Phiên bản** (`max + 1`) và xóa trắng các thông tin audit kích hoạt/lưu trữ cũ.
   - Bản ghi nguồn không bị thay đổi trạng thái cho tới khi bạn chủ động đóng hạn hoặc lưu trữ nó.

### 2.4. Cách đóng `Ngày hết hiệu lực` (`effective_to`) khi thay đổi tham số theo mốc thời gian
Khi cần thay đổi giá trị tham số áp dụng từ một mốc mới (ví dụ chuyển tiếp từ `2026-09-01`) mà vẫn giữ đúng giá trị lịch sử cho giai đoạn trước:
1. Mở phiên bản **Đang hiệu lực** hiện tại.
2. Điền **Hiệu lực đến** (`effective_to`, ví dụ `2026-08-31`) và cập nhật **Lý do thay đổi** (hoặc **Mô tả** trong tab `Mô tả & Lý do`), sau đó bấm **Lưu**. *(Chỉ `Hiệu lực đến`, `Lý do thay đổi` và `Mô tả` được phép cập nhật khi bản ghi đang ở trạng thái `Đang hiệu lực`, miễn là `Hiệu lực đến >= Hiệu lực từ` và không gây chồng lấn).*
3. Bấm **`Tạo phiên bản mới`** trên thanh tiêu đề để sinh bản **Nháp** tiếp theo (`v2`).
4. Trên bản **Nháp** mới: sửa **Giá trị thô**, đặt **Hiệu lực từ** là `2026-09-01`, đặt **Hiệu lực đến** (hoặc để trống nếu áp dụng tiếp vô thời hạn), ghi **Lý do thay đổi** rồi bấm **`Kích hoạt`**.

### 2.5. Tra cứu tham số theo ngày
- **Trên giao diện danh sách (`TBU-UIS -> Cấu hình -> Tham số hệ thống`):**
  - Dùng thanh tìm kiếm theo `Mã tham số`, `Tên tham số`, `Mô tả`.
  - Dùng bộ lọc trạng thái (`Nháp`, `Đang hiệu lực`, `Đã lưu trữ`) hoặc nhóm theo (`Nhóm cấu hình`, `Trạng thái`, `Kiểu dữ liệu`).
  - Kiểm tra cột **Hiệu lực từ**, **Hiệu lực đến** và cờ **Đang áp dụng hiện tại** (`is_current`) để biết phiên bản nào đang có hiệu lực ở ngày hiện tại.
- **Ở lớp tra cứu nghiệp vụ (dành cho vận hành/kỹ thuật):**
  - Hệ thống cung cấp phương thức `get_param_record(code, target_date=...)` và `get_param_value(code, target_date=..., default=...)` trên model `tbu.system.parameter`.
  - Khi truyền ngày `target_date` (mặc định là ngày hiện tại), hệ thống tự động chọn phiên bản ở trạng thái **Đang hiệu lực** có `effective_from <= target_date` và (`effective_to` trống hoặc `effective_to >= target_date`). Nếu không có phiên bản nào phủ ngày đó, hàm trả về giá trị `default`.

---

## 3. Quyền hạn của các vai trò nghiệp vụ & Portal

### 3.1. Phòng Đào tạo, Lãnh đạo Khoa, Kế toán (Internal — Chỉ đọc tham số đang hiệu lực)
- Có thể truy cập menu **`TBU-UIS -> Cấu hình -> Tham số hệ thống`** để xem cấu hình hệ thống đang áp dụng.
- **Phạm vi dữ liệu:** Chỉ nhìn thấy và đọc được các bản ghi có trạng thái **`Đang hiệu lực`** (`state = 'active'`). Các bản ghi **`Nháp`** và **`Đã lưu trữ`** được ẩn hoàn toàn bởi phân quyền truy cập (`ir.access`).
- **Giới hạn thao tác:** Không có quyền Tạo, Sửa, Xóa; các nút `Kích hoạt`, `Lưu trữ`, `Tạo phiên bản mới` không hiển thị và bị chặn ở tầng bảo mật (`AccessError`). Khi cần điều chỉnh tham số, liên hệ **Admin kỹ thuật**.

### 3.2. Giảng viên & Sinh viên (Portal — Bị chặn hoàn toàn)
- Hai nhóm **Giảng viên** và **Sinh viên** là tài khoản Portal (`share=True`), phục vụ các nghiệp vụ trên Cổng thông tin ở các module tầng trên.
- Tại `tbu_base`, hai nhóm này **không thấy menu Backend `TBU-UIS`** và **bị chặn hoàn toàn (Default-Deny)** mọi quyền Tạo/Đọc/Sửa/Xóa trực tiếp trên model `tbu.system.parameter`.
