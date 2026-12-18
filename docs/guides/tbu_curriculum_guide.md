# Hướng dẫn sử dụng Module `tbu_curriculum` (P03 — Học phần & Chương trình Đào tạo)

> **Trạng thái tài liệu:** `OFFICIAL — Đã nghiệm thu Gate P03`  
> **Phạm vi:** Hướng dẫn quản lý **Học phần**, **Điều kiện học phần** (chống chu trình), **Học phần tương đương**, **Khung Chương trình đào tạo** (khối kiến thức cha-con, tín chỉ tối thiểu, vòng đời phiên bản & bảo toàn `Tín chỉ theo chương trình`), và phạm vi phân quyền theo từng vai trò trên Odoo 20.

---

## 1. Tổng quan Menu & Phạm vi Truy cập theo Vai trò

Toàn bộ chức năng của `tbu_curriculum` nằm dưới menu gốc **`TBU-UIS -> Chương trình Đào tạo`**, gồm 4 menu chính (và 2 cấu phần chi tiết mở trực tiếp trong form Khung CTĐT):

| Tên menu / Thành phần | Model | Phòng Đào tạo | Admin kỹ thuật | Lãnh đạo Khoa | Kế toán | Giảng viên / Sinh viên (Portal) |
|---|---|---|---|---|---|---|
| **Học phần** | `tbu.course` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (Khoa phụ trách, `Dùng chung toàn trường`, hoặc có trong CTĐT Khoa) | **Bị chặn** | **Bị chặn** |
| **Điều kiện học phần** | `tbu.course.prerequisite` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (khi cả 2 học phần đều trong phạm vi đọc) | **Bị chặn** | **Bị chặn** |
| **Học phần tương đương** | `tbu.course.equivalence` | Toàn quyền (`crud`) | Chỉ đọc | Chỉ đọc (khi cả 2 học phần đều trong phạm vi đọc) | **Bị chặn** | **Bị chặn** |
| **Khung Chương trình đào tạo** | `tbu.curriculum` | Toàn quyền (`crud`) + các nút vòng đời | Chỉ đọc (không thấy nút vòng đời) | Chỉ đọc (theo `Khoa phụ trách`) | **Bị chặn** | **Bị chặn** |
| *Tab `Khối kiến thức`* | `tbu.curriculum.group` | Toàn quyền khi CTĐT ở `Nháp` | Chỉ đọc | Chỉ đọc (theo `Khoa phụ trách`) | **Bị chặn** | **Bị chặn** |
| *Tab `Chi tiết học phần`* | `tbu.curriculum.line` | Toàn quyền khi CTĐT ở `Nháp` | Chỉ đọc | Chỉ đọc (theo `Khoa phụ trách`) | **Bị chặn** | **Bị chặn** |

---

## 2. Hướng dẫn cho **Phòng Đào tạo**

### 2.1. Quản lý **Học phần** (`tbu.course`)

Vào **`TBU-UIS -> Chương trình Đào tạo -> Học phần`**:

1. **Thông tin chính:**
   - **`Mã`** (`code`) & **`Tên`** (`name`): Bắt buộc nhập. `Mã` chỉ dùng chữ cái Latin không dấu, chữ số và các dấu `_`, `-` hoặc `.`; hệ thống kiểm tra trùng `Mã` không phân biệt chữ hoa/thường (ví dụ `it101` và `IT101` bị coi là trùng).
   - **`Tên tiếng Anh`** (`english_name`): Tùy chọn; hỗ trợ tìm kiếm nhanh trên ô tìm kiếm theo cả `Mã`, `Tên` và `Tên tiếng Anh`.
   - **`Khoa`** (`faculty_id`, bắt buộc) & **`Bộ môn`** (`department_id`, tùy chọn): Danh sách `Bộ môn` tự lọc theo `Khoa` đã chọn; nếu nhập `Bộ môn` khác `Khoa`, hệ thống sẽ chặn lưu.
   - **`Tín chỉ`** (`credits`): Bắt buộc nhập **`> 0`**.
   - **`Dùng chung toàn trường`** (`is_shared`): Bật nếu là học phần đại cương / dùng chung để các Khoa khác có thể tra cứu và đưa vào CTĐT của Khoa mình.
   - **`Đang sử dụng`** (`active`): Mặc định bật.
2. **Khối `Phân bổ tiết`:**
   - Nhập **`Tiết lý thuyết`** (`theory_hours`), **`Tiết thực hành`** (`practice_hours`), **`Tiết thí nghiệm / thảo luận`** (`lab_hours`) đều **`>= 0`**.
   - **`Tổng số tiết`** (`total_hours`) ở chế độ chỉ đọc, tự động tính bằng tổng 3 loại tiết trên.
3. **Các tab trên form `Học phần`:**
   - **`Điều kiện học phần`**, **`Học phần tương đương`**: Xem hoặc thêm nhanh các quy tắc điều kiện/tương đương gắn trực tiếp với học phần đang mở.
   - **`Mô tả`**: Ghi đề cương tóm tắt hoặc ghi chú học phần.
4. **Bộ lọc & Lưu trữ thay cho Xóa:**
   - Thanh tìm kiếm hỗ trợ lọc **`Học phần dùng chung`**, **`Đã lưu trữ`**, và nhóm theo **`Khoa`**, **`Bộ môn`**.
   - Không thể **Xóa** học phần đã được tham chiếu trong `Điều kiện học phần`, `Học phần tương đương` (kể cả quy tắc đã tắt hiệu lực) hoặc `Chi tiết học phần` của CTĐT. Khi ngừng dùng, hãy tắt **`Đang sử dụng`** (Lưu trữ) để bảo toàn lịch sử các CTĐT cũ.

---

### 2.2. Quản lý **Điều kiện học phần** (`tbu.course.prerequisite`)

Vào **`TBU-UIS -> Chương trình Đào tạo -> Điều kiện học phần`** (hoặc thao tác trên tab **`Điều kiện học phần`** của form `Học phần`):

1. **Khai báo quy tắc:**
   - **`Học phần`** (`course_id`): Học phần cần kiểm tra điều kiện.
   - **`Loại điều kiện`** (`relation_type`): Chọn 1 trong 3 giá trị:
     - **`Tiên quyết`** (`prerequisite`): Phải học và đạt học phần điều kiện trước khi học học phần này.
     - **`Học trước`** (`previous`): Phải đã học học phần điều kiện ở kỳ trước.
     - **`Song hành`** (`corequisite`): Học đồng thời cùng kỳ.
   - **`Học phần điều kiện`** (`required_course_id`): Không được chọn trùng với chính **`Học phần`** đó.
   - **`Mức đạt yêu cầu`** (`min_grade_note`) & **`Mã tham số quy chế`** (`rule_param_code`): Ghi chú mức đạt hoặc mã tham số quy chế áp dụng.
   - **`Hiệu lực`** (`active`): Bật/tắt hiệu lực quy tắc.
2. **Quy tắc chống trùng & chống chu trình đồ thị:**
   - Không được khai báo trùng cặp `(Học phần, Học phần điều kiện)` cùng đang có **`Hiệu lực = True`**.
   - **Chống chu trình (`Tiên quyết` / `Học trước`):** Trên toàn bộ các quy tắc đang có `Hiệu lực` thuộc loại `Tiên quyết` hoặc `Học trước`, hệ thống kiểm tra đồ thị có hướng và **chặn tuyệt đối mọi chu trình** (cả trực tiếp `A -> B -> A` lẫn bắc cầu nhiều bước hoặc hỗn hợp `Tiên quyết` + `Học trước`, ví dụ `A -> B -> C -> A`), đồng thời hiển thị chuỗi mã học phần tạo vòng lặp để xử lý.
   - Riêng quan hệ **`Song hành`** được phép khai báo đối xứng hai chiều (`A <-> B`) giữa hai học phần khác nhau.
3. **Thanh tìm kiếm:** Hỗ trợ lọc nhanh theo **`Tiên quyết`**, **`Học trước`**, **`Song hành`**, **`Đã lưu trữ`**, và nhóm theo **`Loại quan hệ`**, **`Học phần`**.

---

### 2.3. Quản lý **Học phần tương đương** (`tbu.course.equivalence`)

Vào **`TBU-UIS -> Chương trình Đào tạo -> Học phần tương đương`** (hoặc tab **`Học phần tương đương`** trên form `Học phần`):

1. **Khai báo quy tắc:**
   - **`Học phần gốc`** (`course_id`) & **`Học phần thay thế`** (`equivalent_course_id`): Bắt buộc chọn hai học phần khác nhau.
   - **`Hai chiều`** (`bidirectional`, mặc định bật):
     - Khi **bật**: Hai học phần thay thế lẫn nhau.
     - Khi **tắt**: Chỉ **`Học phần thay thế`** được dùng để thay thế cho **`Học phần gốc`** (một chiều).
   - **`Từ ngày`** (`effective_from`) & **`Đến ngày`** (`effective_to`): Giới hạn khoảng ngày hiệu lực (để trống nếu không giới hạn đầu/cuối). Nếu nhập cả hai mốc thì bắt buộc **`Đến ngày >= Từ ngày`**.
   - **`Ghi chú`** (`note`) & **`Hiệu lực`** (`active`).
2. **Kiểm soát trùng lặp & chồng lấn:**
   - Không được trùng cặp cùng chiều `(Học phần gốc, Học phần thay thế)` đang có `Hiệu lực = True`.
   - Hệ thống cũng chặn nếu khai báo cặp đảo chiều đang có `Hiệu lực = True` mà một trong hai chiều bật **`Hai chiều`** và khoảng thời gian `[Từ ngày, Đến ngày]` bị giao nhau.
3. **Thanh tìm kiếm:** Hỗ trợ lọc **`Hai chiều`**, **`Đã lưu trữ`**.

---

### 2.4. Quản lý **Khung Chương trình đào tạo** (`tbu.curriculum`)

Vào **`TBU-UIS -> Chương trình Đào tạo -> Khung Chương trình đào tạo`**:

#### Bước 1: Tạo khung CTĐT ở trạng thái **`Nháp`**
1. Điền thông tin chung (mọi CTĐT tạo mới luôn khởi tạo ở trạng thái **`Nháp`**):
   - **`Mã`** (`code`, duy nhất không phân biệt hoa/thường theo chuẩn `[A-Za-z0-9_.-]+`), **`Tên`** (`name`).
   - **`Ngành`** (`major_id`), **`Khóa`** (`cohort_id`), **`Phiên bản`** (`version`, mặc định `1`, `>= 1`). Cặp `(Ngành, Khóa, Phiên bản)` phải là duy nhất.
   - **`Khoa`** (`faculty_id`): Tự động đồng bộ từ `Ngành` và ở chế độ chỉ đọc.
   - **`Tổng tín chỉ yêu cầu`** (`total_required_credits`, `>= 0`).
   - **`Học kỳ bắt đầu áp dụng`** (`effective_semester_id`), **`Đang sử dụng`** (`active`), **`Ghi chú`** (`note`).
2. Khai báo tab **`Khối kiến thức`** (hỗ trợ cấu trúc cây cha-con):
   - Mỗi dòng khai báo: **`Thứ tự`** (`sequence >= 0`), **`Mã khối`** (`code`, duy nhất không phân biệt hoa/thường trong cùng CTĐT), **`Tên khối`** (`name`), **`Khối cha`** (`parent_id`, tùy chọn trong cùng CTĐT), **`Loại khối`** (`Bắt buộc` / `Tự chọn`), **`Tín chỉ tối thiểu`** (`min_credits >= 0`).
   - Hệ thống tự động chặn vòng lặp cây **`Khối cha`** và tự cộng dồn đệ quy từ học phần trực thuộc + các khối con lên **`Tín chỉ khả dụng`** (`available_credits`) và **`Tín chỉ bắt buộc`** (`mandatory_credits`) của từng khối.
   - Khi mở form chi tiết của khối, không thể xóa một khối đang còn khối con hoặc học phần trực thuộc (phải xóa con/học phần trước, trừ khi xóa toàn bộ CTĐT ở trạng thái `Nháp`).
3. Khai báo tab **`Chi tiết học phần`**:
   - Chọn **`Khối kiến thức`** (tự lọc theo CTĐT hiện tại), **`Học phần`**, **`Học kỳ khuyến nghị`** (`>= 1`, mặc định `1`), **`Thứ tự`**, **`Bắt buộc`** (`is_mandatory`), và **`Tín chỉ theo chương trình`** (`credits_snapshot`, bắt buộc `> 0`).
   - Mỗi **`Học phần`** chỉ được xuất hiện **tối đa 1 lần** trong cùng một CTĐT.
   - **Cơ chế tự điền & bảo toàn `credits_snapshot`:** Khi chọn hoặc đổi `Học phần` ở trạng thái **`Nháp`**, trường **`Tín chỉ theo chương trình`** tự động lấy giá trị từ **`Tín chỉ`** hiện hành trên danh mục `Học phần` (trên form chi tiết còn hiển thị thêm trường **`Tín chỉ danh mục`** chỉ đọc để đối chiếu). Sau khi CTĐT được phê duyệt, **`Tín chỉ theo chương trình`** được bảo toàn cố định theo phiên bản CTĐT — việc cập nhật lại số tín chỉ trên danh mục `Học phần` về sau **không** làm biến đổi CTĐT đã ban hành.

#### Bước 2: Vòng đời **`Phê duyệt`** -> **`Lưu trữ phiên bản`** -> **`Tạo phiên bản mới`**

```
[Nháp] ──(Phê duyệt)──> [Đã phê duyệt] ──(Lưu trữ phiên bản)──> [Đã lưu trữ]
                              │                                       │
                              └──────────(Tạo phiên bản mới)──────────┴──> [Nháp (Phiên bản + 1)]
```

1. **Phê duyệt (`Phê duyệt`):**
   - Trên CTĐT ở trạng thái **`Nháp`** và đang bật **`Đang sử dụng`**, bấm nút **`Phê duyệt`** trên thanh tiêu đề.
   - Mỗi cặp `(Ngành, Khóa)` tại một thời điểm chỉ được phép có **tối đa 1 phiên bản ở trạng thái `Đã phê duyệt`**.
   - Hệ thống kiểm tra đồng thời **6 điều kiện nhất quán tín chỉ** trước khi duyệt:
     1. **`Tổng tín chỉ yêu cầu` > `0`**.
     2. Tab **`Chi tiết học phần`** phải có **ít nhất 1 học phần**.
     3. **`Tổng tín chỉ khả dụng` >= `Tổng tín chỉ yêu cầu`**.
     4. **`Tổng tín chỉ bắt buộc` <= `Tổng tín chỉ yêu cầu`**.
     5. **`Tổng tín chỉ tối thiểu của các khối gốc` <= `Tổng tín chỉ yêu cầu`**.
     6. Mọi khối trong **`Khối kiến thức`** phải có **`Tín chỉ khả dụng` >= `Tín chỉ tối thiểu`** của khối đó.
   - Khi duyệt thành công, hệ thống ghi nhận **`Người phê duyệt`** và **`Thời điểm phê duyệt`** trong nhóm **`Tổng hợp và lịch sử`**.
2. **Tính bất biến sau phê duyệt / lưu trữ:**
   - Ngay khi chuyển sang **`Đã phê duyệt`** hoặc **`Đã lưu trữ`**, toàn bộ CTĐT (bao gồm cả **`Khối kiến thức`** và **`Chi tiết học phần`**) chuyển sang **chỉ đọc và bất biến hoàn toàn**: không thể chỉnh sửa bất kỳ trường nào, không thể thêm/sửa/xóa khối hay dòng học phần, và không thể xóa CTĐT.
   - Chỉ khi CTĐT còn ở trạng thái **`Nháp`** mới có thể chỉnh sửa hoặc xóa (khi xóa CTĐT `Nháp`, hệ thống tự động xóa toàn bộ `Chi tiết học phần` và cây `Khối kiến thức` trực thuộc).
3. **Lưu trữ phiên bản (`Lưu trữ phiên bản`):**
   - Khi cần thay thế CTĐT đang **`Đã phê duyệt`** bằng phiên bản khác cho cùng `(Ngành, Khóa)`, bấm **`Lưu trữ phiên bản`** để chuyển sang **`Đã lưu trữ`** (tự động ghi **`Người lưu trữ`** và **`Thời điểm lưu trữ`**). Sau bước này mới có thể phê duyệt phiên bản mới cho cùng Ngành và Khóa đó.
4. **Tạo phiên bản mới (`Tạo phiên bản mới`):**
   - Trên CTĐT ở trạng thái **`Đã phê duyệt`** hoặc **`Đã lưu trữ`**, bấm **`Tạo phiên bản mới`**.
   - Hệ thống tự động tạo một bản CTĐT **`Nháp`** mới có `Phiên bản` tăng lên `max + 1` (theo cùng `Ngành`, `Khóa`), sinh `Mã` mới dạng `<Mã gốc>-V<Phiên bản>`, sao chép nguyên vẹn toàn bộ cây **`Khối kiến thức`** (giữ đúng quan hệ `Khối cha` – con) và **`Chi tiết học phần`** (giữ nguyên `Tín chỉ theo chương trình`), rồi mở ngay biểu mẫu phiên bản mới để chỉnh sửa.

---

## 3. Hướng dẫn cho **Lãnh đạo Khoa**

Tài khoản **`Lãnh đạo Khoa`** truy cập **`TBU-UIS -> Chương trình Đào tạo`** với quyền **chỉ đọc** (không thể tạo, sửa, xóa và không thấy các nút **`Phê duyệt`**, **`Lưu trữ phiên bản`**, **`Tạo phiên bản mới`**). Dữ liệu được cô lập chặt theo danh sách **`Khoa phụ trách`** (`tbu_faculty_ids`) do `Admin kỹ thuật` cấu hình:

1. **Khung Chương trình đào tạo (`Khối kiến thức` & `Chi tiết học phần`):**
   - Chỉ xem được các CTĐT có **`Khoa`** nằm trong **`Khoa phụ trách`** của mình. Toàn bộ CTĐT của Khoa khác bị ẩn hoàn toàn.
2. **Học phần:**
   - Xem được 3 nhóm học phần:
     - Học phần thuộc **`Khoa phụ trách`** của mình;
     - Học phần dùng chung toàn trường (**`Dùng chung toàn trường`** được bật, `is_shared = True`);
     - Học phần của Khoa khác nhưng đang được sử dụng trong **`Chi tiết học phần`** của một CTĐT thuộc **`Khoa phụ trách`** của mình.
   - Học phần riêng của Khoa khác không nằm trong hai trường hợp mở rộng trên sẽ bị ẩn.
3. **Điều kiện học phần & Học phần tương đương:**
   - Chỉ xem được các quy tắc mà **cả hai học phần ở hai đầu quan hệ** (`Học phần` và `Học phần điều kiện`; hoặc `Học phần gốc` và `Học phần thay thế`) đều nằm trong phạm vi `Học phần` mình được phép đọc.

---

## 4. Hướng dẫn cho **Admin kỹ thuật**

- **`Admin kỹ thuật`** thấy menu **`TBU-UIS -> Chương trình Đào tạo`** với quyền **chỉ đọc** trên toàn bộ 6 model (`Học phần`, `Điều kiện học phần`, `Học phần tương đương`, `Khung Chương trình đào tạo`, `Khối kiến thức`, `Chi tiết học phần`) để tra cứu, kiểm tra dữ liệu và hỗ trợ vận hành.
- **Không** có quyền tạo, sửa, xóa dữ liệu chương trình đào tạo và **không** thấy các nút **`Phê duyệt`**, **`Lưu trữ phiên bản`**, **`Tạo phiên bản mới`**. Mọi thay đổi về học phần và CTĐT do **`Phòng Đào tạo`** thực hiện.

---

## 5. Vai trò **Kế toán**, **Giảng viên** & **Sinh viên** (Portal)

- **Kế toán:** Tại `P03 (tbu_curriculum)`, nhóm **`Kế toán`** bị **chặn truy cập hoàn toàn (Default-Deny, 0 quyền)** trên cả 6 model học phần/CTĐT và **không thấy menu `Chương trình Đào tạo`**, đảm bảo cô lập nghiệp vụ tài chính khỏi dữ liệu cấu trúc đào tạo.
- **Giảng viên & Sinh viên (Portal):** Hai nhóm tài khoản Portal **không thấy menu backend `Chương trình Đào tạo`** và **bị chặn truy cập trực tiếp (0 quyền)** vào toàn bộ 6 bảng dữ liệu của `P03`. Giao diện xem Chương trình đào tạo và Học phần dành cho Sinh viên / Giảng viên trên Cổng thông tin (Portal) sẽ được mở thông qua controller chuyên biệt tại **`P07a`**.
