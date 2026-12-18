---
name: tbu-security-matrix
description: Ma trận 6 nhóm quyền TBU-UIS, nguyên tắc default-deny, cấu hình res.groups.privilege / security/ir.access.csv (Odoo 20.0) và kiểm thử cách ly dữ liệu (.with_user / chống IDOR).
---

# TBU Security Matrix

## Trigger
Sử dụng khi A1 viết mục phân quyền trong `docs/specs/<module>.md`, khi A2 viết `security/`, khi A4 viết test bảo mật/IDOR, hoặc khi A5 viết tài liệu vai trò.

## Quy trình kiểm tra
1. **6 Nhóm quyền chuẩn của TBU-UIS (tạo tại `tbu_base`, xem ADR-006 trong `docs/DECISIONS.md`):**
   - Dùng `ir.module.category` (`tbu_base.module_category_tbu_uis`) -> 6 `res.groups.privilege` độc lập -> 6 `res.groups` gắn qua `privilege_id` (không dùng `category_id` trực tiếp trên `res.groups`).
   - Tuân thủ `disjoint_ids` Internal (`base.group_user` / `base.group_system`) vs Portal (`base.group_portal`):
     - `Admin kỹ thuật` (`tbu_base.group_tbu_sys_admin`, Internal `base.group_system`): quản trị tham số hệ thống, tích hợp, không can thiệp sửa điểm nghiệp vụ trái quy trình.
     - `Phòng Đào tạo` (`tbu_base.group_tbu_academic_office`, Internal `base.group_user`): quản trị CTĐT, kế hoạch mở lớp, quy chế, phê duyệt bảng điểm chính thức, xử lý học vụ toàn trường.
     - `Lãnh đạo Khoa` (`tbu_base.group_tbu_faculty_leader`, Internal `base.group_user`): xem/duyệt phạm vi **Khoa/Ngành trực thuộc**, không sửa dữ liệu Khoa khác.
     - `Kế toán` (`tbu_base.group_tbu_accountant`, Internal `base.group_user`): quản trị biểu phí, công nợ, thanh toán, miễn giảm học phí; **cô lập hoàn toàn khỏi nghiệp vụ sửa điểm/CTĐT**.
     - `Giảng viên` (`tbu_base.group_tbu_lecturer`, Portal `base.group_portal`): xem TKB, danh sách sinh viên và nhập điểm nháp cho **lớp học phần mình được phân công** qua Portal.
     - `Sinh viên` (`tbu_base.group_tbu_student`, Portal `base.group_portal`): chỉ xem hồ sơ, CTĐT, kết quả học tập đã công bố, lịch học, đăng ký tín chỉ và công nợ của **chính mình** qua Portal.
2. **Nguyên tắc Default-Deny & Chuẩn `security/ir.access.csv` (Odoo 20.0):**
   - Odoo 20.0 hợp nhất ACL + record rule vào `security/ir.access.csv` với header 6 cột: `id,name,model_id,group_id/id,operation,domain` (cột `model_id` dùng tên kỹ thuật `tbu.xxx`, không thêm tiền tố `model_`).
   - Mặc định từ chối toàn bộ (`base.group_user`, `base.group_portal`, `base.group_public`, `base.group_everyone` không có quyền ghi/sửa/xóa lên model nghiệp vụ nhạy cảm; chỉ cấp quyền tối thiểu theo từng nhóm).
   - Mọi model chứa dữ liệu phân tách theo Khoa, Lớp, hoặc Cá nhân BẮT BUỘC gắn `domain` trên dòng `ir.access` cho các thao tác `c/r/u/d` tương ứng (dùng dòng `restriction` để `group_id/id` trống khi khóa toàn cục).
   - Cấm dùng `.sudo()` để vượt qua `ir.access` trong luồng người dùng cuối.
3. **Bắt buộc kiểm thử phân quyền & IDOR:**
   - A4 phải viết test dùng `self.env(user=...).with_user(...)` (hoặc `record.with_user(user)`) cho từng nhóm quyền: kiểm tra trường hợp được phép VÀ trường hợp bị chặn (`AccessError`).
   - Với `tbu_portal` và các route HTTP, bắt buộc có `HttpCase` kiểm tra **IDOR** (ví dụ: SV A gửi request tới ID/URL của SV B hoặc GV A truy cập lớp của GV B -> phải trả về 403/404/AccessError).

## Tiêu chuẩn đầu ra
- Bảng ma trận quyền (Model x 6 vai trò: C/R/U/D + `domain` trên `ir.access`) khớp 100% giữa `docs/specs/<module>.md` và `security/ir.access.csv`.
- 100% model mới có kiểm thử phân quyền tích cực (allow) và tiêu cực (deny) đạt PASS.

## Stop conditions
- **DỪNG** nếu phát hiện bất kỳ model nghiệp vụ nào cho phép `base.group_user` hoặc Portal user đọc/ghi dữ liệu của người khác.
- **DỪNG** nếu có `.sudo()` trong code xử lý request/action của người dùng mà không có kiểm tra quyền tường minh trước đó và lý do kỹ thuật được A0/A1 duyệt.
