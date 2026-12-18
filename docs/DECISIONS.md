# Nhật ký Quyết định Kiến trúc & Quy chế (DECISIONS.md)

## 1. Thông tin Môi trường Thực thi (Xác minh tại Gate G00)

| Thành phần | Giá trị xác minh | Ghi chú |
|---|---|---|
| **Odoo 20 Version / Series** | `[CHỜ G00 XÁC MINH]` | Đọc từ `D:\coding\Odoo_20\server\odoo\release.py` |
| **Odoo Edition** | `[CHỜ G00 XÁC MINH]` | Community / Enterprise |
| **Python Version** | `[CHỜ G00 XÁC MINH]` | Chạy `D:\coding\Odoo_20\python\python.exe --version` |
| **PostgreSQL Version** | `[CHỜ G00 XÁC MINH]` | Kiểm tra dịch vụ PostgreSQL local & kết nối DB `tbu_test_*` |
| **Windows OS / PowerShell** | `[CHỜ G00 XÁC MINH]` | Ghi nhận phiên bản PS để tương thích `scripts/run_test.ps1` |

---

## 2. Quyết định Kiến trúc Nền tảng (ADRs)

### ADR-001: Giữ nguyên lõi Odoo trong `D:\coding\Odoo_20\` ở chế độ CHỈ ĐỌC
- **Trạng thái:** `APPROVED`
- **Quyết định:** Mã nguồn dự án TBU-UIS đặt tại `D:\coding\Odoo_20\custom_addons\` (cùng `.agents\`, `config\`, `docs\`, `scripts\`, `tests\` ở gốc `D:\coding\Odoo_20\`). Các thư mục/file lõi cài đặt Odoo (`server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\`, `Uninstall.exe`) ở chế độ **CHỈ ĐỌC** và bị loại trừ bởi `.gitignore`.
- **Lý do:** Làm việc trực tiếp trên workspace `D:\coding\Odoo_20\` nhưng vẫn bảo toàn nguyên trạng bộ cài Odoo 20 gốc trên Windows.

### ADR-002: Tách `tbu_records` làm Source of Truth để phá vòng phụ thuộc DAG
- **Trạng thái:** `APPROVED`
- **Quyết định:** `tbu_records` (R1) lưu kết quả học tập chính thức; `tbu_enrollment` (R1 - `P07b`) đọc điều kiện tiên quyết từ `tbu_records`; `tbu_grading` (R2 - `P08`) tính điểm theo quy chế rồi ghi kết quả đã duyệt vào `tbu_records`.
- **Lý do:** Loại bỏ phụ thuộc vòng giữa đăng ký tín chỉ và nhập/tính điểm, cho phép nghiệm thu R1 độc lập trước R2.

### ADR-003: Phân quyền sở hữu file nghiêm ngặt & Wiring tập trung tại A2
- **Trạng thái:** `APPROVED`
- **Quyết định:** Chỉ A2 được phép chỉnh sửa `__manifest__.py` và `__init__.py` (kể cả `tests/__init__.py`). A3 và A4 tạo file và gửi danh sách đường dẫn cho A2 ghép ở Nhịp 4.
- **Lý do:** Tránh xung đột khi A3, A4, A5 chạy song song ở Nhịp 3.

### ADR-004: Cấm hard-code quy chế đào tạo và đơn giá tín chỉ
- **Trạng thái:** `APPROVED`
- **Quyết định:** Mọi trọng số điểm, thang điểm, quy tắc học lại/cải thiện và biểu phí phải gắn với phiên bản hiệu lực theo khóa/học kỳ trong cơ sở dữ liệu.

---

## 3. Bảng Đối chiếu Quy chế Đào tạo (Test Oracle cho `P08 — tbu_grading`)

> **Trạng thái:** `[CHỜ PHÒNG ĐÀO TẠO CUNG CẤP & DUYỆT TRƯỚC NHỊP 2 CỦA P08]`
>
> Khi chuẩn bị triển khai `P08`, bổ sung tối thiểu 20 ca kiểm thử tính tay (làm tròn điểm, ngưỡng F/D/D+/C/C+/B/B+/A, xử lý vắng thi, học lại/cải thiện, miễn môn, cảnh báo học vụ).

| Ca kiểm thử | Đầu vào mẫu (Quy chế / Điểm TP / Học lại) | Kết quả kỳ vọng (Hệ 10 / Chữ / Hệ 4 / Đạt) | Trạng thái duyệt |
|---|---|---|---|
| `ORACLE-01` | `[Chờ bổ sung trước P08]` | `[Chờ bổ sung trước P08]` | `PENDING` |
