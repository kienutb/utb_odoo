---
name: tbu-security-matrix
description: Ma trận 6 nhóm quyền TBU-UIS, nguyên tắc default-deny, cấu hình ir.model.access.csv / ir.rule và kiểm thử cách ly dữ liệu (.with_user / chống IDOR).
---

# TBU Security Matrix

## Trigger
Sử dụng khi A1 viết mục phân quyền trong `docs/specs/<module>.md`, khi A2 viết `security/`, khi A4 viết test bảo mật/IDOR, hoặc khi A5 viết tài liệu vai trò.

## Quy trình kiểm tra
1. **6 Nhóm quyền chuẩn của TBU-UIS (tạo tại `tbu_base` / `tbu_people`):**
   - `Admin kỹ thuật` (`group_tbu_sys_admin`): quản trị tham số hệ thống, tích hợp, không can thiệp sửa điểm nghiệp vụ trái quy trình.
   - `Phòng Đào tạo` (`group_tbu_academic_office`): quản trị CTĐT, kế hoạch mở lớp, quy chế, phê duyệt bảng điểm chính thức, xử lý học vụ toàn trường.
   - `Lãnh đạo Khoa` (`group_tbu_faculty_leader`): xem/duyệt phạm vi **Khoa/Ngành trực thuộc**, không sửa dữ liệu Khoa khác.
   - `Giảng viên` (`group_tbu_lecturer`): xem TKB, danh sách sinh viên và nhập điểm cho **lớp học phần mình được phân công**.
   - `Sinh viên` (`group_tbu_student`): chỉ xem hồ sơ, CTĐT, kết quả học tập, lịch học, đăng ký tín chỉ và công nợ của **chính mình**.
   - `Kế toán` (`group_tbu_accountant`): quản trị biểu phí, công nợ, thanh toán, miễn giảm học phí; **cô lập hoàn toàn khỏi nghiệp vụ sửa điểm/CTĐT**.
2. **Nguyên tắc Default-Deny & Chuẩn `ir.model.access.csv` / `ir.rule`:**
   - Mặc định từ chối toàn bộ (`base.group_user` không có quyền ghi/sửa/xóa lên model nghiệp vụ nhạy cảm; chỉ cấp quyền tối thiểu theo từng nhóm).
   - Mọi model chứa dữ liệu phân tách theo Khoa, Lớp, hoặc Cá nhân BẮT BUỘC có `ir.rule` (record rule) tương ứng cho `read`, `write`, `create`, `unlink`.
   - Cấm dùng `.sudo()` để vượt qua `ir.rule` trong luồng người dùng cuối.
3. **Bắt buộc kiểm thử phân quyền & IDOR:**
   - A4 phải viết test dùng `self.env(user=...).with_user(...)` (hoặc `record.with_user(user)`) cho từng nhóm quyền: kiểm tra trường hợp được phép VÀ trường hợp bị chặn (`AccessError`).
   - Với `tbu_portal` và các route HTTP, bắt buộc có `HttpCase` kiểm tra **IDOR** (ví dụ: SV A gửi request tới ID/URL của SV B hoặc GV A truy cập lớp của GV B -> phải trả về 403/404/AccessError).

## Tiêu chuẩn đầu ra
- Bảng ma trận quyền (Model x 6 vai trò: C/R/U/D + Record Rule scope) khớp 100% giữa `docs/specs/<module>.md` và `security/`.
- 100% model mới có kiểm thử phân quyền tích cực (allow) và tiêu cực (deny) đạt PASS.

## Stop conditions
- **DỪNG** nếu phát hiện bất kỳ model nghiệp vụ nào cho phép `base.group_user` hoặc Portal user đọc/ghi dữ liệu của người khác.
- **DỪNG** nếu có `.sudo()` trong code xử lý request/action của người dùng mà không có kiểm tra quyền tường minh trước đó và lý do kỹ thuật được A0/A1 duyệt.
