# Bảng Theo dõi Tiến độ & Milestone (TBU-UIS Odoo 20)

**Quy ước trạng thái:** `TODO` | `IN_PROGRESS` | `REVIEW` | `DONE` | `BLOCKED`

| Mã | Release | Hạng mục / Module | Phụ thuộc | Owner chính | Trạng thái | Ghi chú / Tiêu chí Gate |
|---|---|---|---|---|---|---|
| **BOOTSTRAP** | Chuẩn bị | Khởi tạo cấu trúc dự án, AGENTS, Skills, `run_test.ps1` | — | A0 | `DONE (Chờ nghiệm thu)` | Đã chuyển toàn bộ khung dự án vào thư mục gốc `D:\coding\Odoo_20\` |
| **G00** | Chuẩn bị | Khảo sát Odoo 20 Windows, Python, PostgreSQL & module chuẩn | BOOTSTRAP | A0, A1 | `TODO` | Cập nhật `[CHỜ G00 XÁC MINH]` trong `docs/DECISIONS.md` |
| **G01** | Chuẩn bị | Chốt ma trận 6 nhóm quyền & Smoke Test `run_test.ps1` | G00 | A0, A2, A4 | `TODO` | Xác nhận `run_test.ps1` chạy với DB `tbu_test_*` |
| **P01** | R1 | `tbu_base` (Menu gốc, cấu hình dùng chung, 6 nhóm quyền chuẩn) | G01 | A1–A5 | `TODO` | `install` & `upgrade` PASS (`test count > 0`, 0 lỗi) |
| **P02** | R1 | `tbu_catalog` (Khoa, Bộ môn, Ngành, Khóa, Năm học, Học kỳ, Phòng, Tiết) | P01 | A1–A5 | `TODO` | Import CSV dry-run; `install` & `upgrade` PASS |
| **P03** | R1 | `tbu_curriculum` (Học phần, CTĐT theo khóa, Tiên quyết/Học trước/Song hành) | P02 | A1–A5 | `TODO` | Chống chu trình đồ thị môn học; `install` & `upgrade` PASS |
| **P04** | R1 | `tbu_people` (Hồ sơ SV/GV, `res.partner`/`hr.employee`, Portal sandbox) | P02 | A1–A5 | `TODO` | Test cô lập `.with_user()` cho đủ 6 vai trò PASS |
| **P05** | R1 | `tbu_records` (Sổ kết quả học tập chính thức - Source of Truth) | P03, P04 | A1–A5 | `TODO` | Import điểm lịch sử có đối soát & API tiên quyết PASS |
| **P06** | R1 | `tbu_scheduling` (Lớp học phần, Phân công GV, Lịch học/phòng) | P03, P04 | A1–A5 | `TODO` | Kiểm tra chống trùng lịch phòng & giảng viên đồng thời PASS |
| **P07a** | R1 | `tbu_portal` (Shell Cổng SV/GV, định danh session, chống IDOR) | P04 | A1–A5 | `TODO` | `HttpCase` chống IDOR PASS |
| **P07b** | R1 | `tbu_enrollment` + Portal Đăng ký/Lịch (**Gate R1**) | P05, P06, P07a | A0, A1–A5 | `TODO` | Kiểm thử đa kết nối PostgreSQL: 0 vượt sĩ số, 0 trùng đăng ký, load test PASS |
| **P08** | R2 | `tbu_grading` + Portal Điểm (**Gate R2**) | P05, P07b | A1–A5 | `TODO` | Chốt >=20 case Test Oracle trong `DECISIONS.md`; khớp 100%, không lộ điểm nháp |
| **P09** | R3 | `tbu_finance` + Portal Học phí (**Gate R3**) | P07b | A1–A5 | `TODO` | Sinh hóa đơn theo `charge_key` không trùng; cô lập quyền Kế toán PASS |
| **P10** | R3 | **Hardening & Regression** (Tổng thể 10 module, Backup/Restore, Guides) | P08, P09 | A0, A4, A5 | `TODO` | Nâng cấp + test toàn bộ 10 module PASS, rà soát bảo mật & tài liệu |
