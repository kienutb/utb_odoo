# Bảng Theo dõi Tiến độ & Milestone (TBU-UIS Odoo 20)

**Quy ước trạng thái:** `TODO` | `IN_PROGRESS` | `REVIEW` | `DONE` | `BLOCKED`

| Mã | Release | Hạng mục / Module | Phụ thuộc | Owner chính | Trạng thái | Ghi chú / Tiêu chí Gate |
|---|---|---|---|---|---|---|
| **BOOTSTRAP** | Chuẩn bị | Khởi tạo cấu trúc dự án, AGENTS, Skills, `run_test.ps1` | — | A0 | `DONE` | Đã chuyển vào `D:\coding\Odoo_20\` và đẩy GitHub (`08ac75a`) |
| **G00** | Chuẩn bị | Khảo sát Odoo 20 Windows, Python, PostgreSQL & module chuẩn | BOOTSTRAP | A0, A1 | `DONE` | Odoo 20.0-20261217 Community, Py 3.12.3, PG 16.14 Running (`localhost:5432`), đủ 10 core addons & 6 agents/6 skills |
| **G01** | Chuẩn bị | Chốt ma trận 6 nhóm quyền & Smoke Test `run_test.ps1` | G00 | A0, A1, A4 | `DONE` | Đã chốt ADR-006 + Ma trận 6 nhóm quyền; Smoke Test `tbu_test_smoke` (`install` & `upgrade`) xác nhận PG + `run_test.ps1` OK (`docs/qa/g01_smoke_report.md`) |
| **P01** | R1 | `tbu_base` (Menu gốc, cấu hình dùng chung, 6 nhóm quyền chuẩn) | G01 | A1–A5 | `DONE` | `install` & `upgrade` PASS (`tbu_base: 12 tests`, `0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_base_report.md` & `docs/guides/tbu_base_guide.md` |
| **P02** | R1 | `tbu_catalog` (Khoa, Bộ môn, Ngành, Khóa, Năm học, Học kỳ, Phòng, Tiết) | P01 | A1–A5 | `DONE` | `install` & `upgrade` PASS (`tbu_catalog: 16 tests`, `0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_catalog_report.md` & `docs/guides/tbu_catalog_guide.md` |
| **P03** | R1 | `tbu_curriculum` (Học phần, CTĐT theo khóa, Tiên quyết/Học trước/Song hành) | P02 | A1–A5 | `DONE` | `install` & `upgrade` PASS (`tbu_curriculum: 16 tests`, `0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_curriculum_report.md` & `docs/guides/tbu_curriculum_guide.md` |
| **P04** | R1 | `tbu_people` (Hồ sơ SV/GV, `res.partner`/`hr.employee`, Portal sandbox) | P02 | A1–A5 | `DONE` | `install` & `upgrade` PASS (`0 failed, 0 error(s)` trên `12`/`10` tests, `ExitCode: 0`); xem `docs/qa/tbu_people_report.md` & `docs/guides/tbu_people_guide.md` |
| **P05** | R1 | `tbu_records` (Sổ kết quả học tập chính thức - Source of Truth) | P03, P04 | A1–A5 | `DONE` | `install` (`12/12`) & `upgrade` (`10/10`) + tích hợp R1 (`68/68`, `tbu_records: 12 tests`) PASS (`0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_records_report.md` & `docs/guides/tbu_records_guide.md` |
| **P06** | R1 | `tbu_scheduling` (Lớp học phần, Phân công GV, Lịch học/phòng) | P03, P04 | A1–A5 | `DONE` | `install` (`12/12`) & `upgrade` (`10/10`) + `TC-SCH-09` concurrency + tích hợp R1 (`68/68`, `tbu_scheduling: 14 tests`) PASS (`0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_scheduling_report.md` & `docs/guides/tbu_scheduling_guide.md` |
| **P07a** | R1 | `tbu_portal` (Shell Cổng SV/GV, định danh session, chống IDOR) | P04 | A1–A5 | `DONE` | `install` (`10/10`) & `upgrade` (`8/8`) + tích hợp R1 (`68/68`, `tbu_portal: 10 tests`) PASS (`0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_portal_report.md` & `docs/guides/tbu_portal_guide.md` |
| **P07b** | R1 | `tbu_enrollment` + Portal Đăng ký/Lịch (**Gate R1**) | P05, P06, P07a | A0, A1–A5 | `DONE` | **Gate R1 PASS:** `install` (`14/14`) & `upgrade` (`12/12`) + tích hợp 8 module (`80/80`, `tbu_enrollment: 20 tests`) + concurrency `TC-ENR-11` & load test `tbu_test_load` (`810` req, `110.94 RPS`, `0` oversell/over-credit/dup/conflict/deadlock, `ExitCode: 0`); xem `docs/qa/tbu_enrollment_report.md` & `docs/guides/tbu_enrollment_guide.md` |
| **P08** | R2 | `tbu_grading` + Portal Điểm (**Gate R2**) | P05, P07b | A1–A5 | `DONE` | **Gate R2 PASS:** `install` (`15/15`) & `upgrade` (`13/13`) + tích hợp 9 module (`93/93`, `tbu_grading: 19 tests`) + 24/24 ca Test Oracle (`docs/DECISIONS.md`) PASS (`0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_grading_report.md` & `docs/guides/tbu_grading_guide.md` |
| **P09** | R3 | `tbu_finance` + Portal Học phí (**Gate R3**) | P07b | A1–A5 | `DONE` | **Gate R3 PASS:** `install` (`15/15`, `tbu_finance: 23`) & `upgrade` (`13/13`, `tbu_finance: 23`) trên `tbu_test_p09_r3` + tích hợp 10 module (`106/106`, `158` sub-tests TBU + `web: 6`) trên `tbu_test_gate_r3_int` PASS (`0 failed, 0 error(s)`, `ExitCode: 0`); xem `docs/qa/tbu_finance_report.md` & `docs/guides/tbu_finance_guide.md` |
| **P10** | R3 | **Hardening & Regression** (Tổng thể 10 module, Backup/Restore, Guides) | P08, P09 | A0, A4, A5 | `DONE` | **PASS Gate P10:** Static security audit (`0` High/Critical, `0` `.sudo()` controller, `38/38` XML sạch, `149` dòng `ir.access.csv` 6 cột) + vá & xác minh 4 điểm hardening (`tbu_grading`, `tbu_finance`: `26/26`, hết `UserWarning`) + hồi quy nâng cấp 10 module (`104/104` trên `tbu_test_gate_r3_int`) + Backup/Restore parity 100% & verify (`34/34` trên `tbu_test_p10_restore`) + load test (`810` req, `83.29 RPS`, `GATE_R1_LOAD_AUDIT : PASS`); xem `docs/qa/p10_hardening_regression_report.md` & `docs/guides/operations_runbook.md` |

---

## Chi tiết Task cho Gate G01 (Sau khi duyệt G00)

| Mã | Việc cần làm | Phụ trách | Tiêu chí hoàn thành | Trạng thái |
|---|---|---|---|---|
| **G01.1** | Tạo `config/odoo_test.conf` từ `config/odoo_test.conf.example` (`db_host = localhost`, `db_port = 5432`, user/pass PostgreSQL local) | Người dùng | File tồn tại local và bị `.gitignore` bỏ qua | `DONE` |
| **G01.2** | Kiểm tra kết nối PostgreSQL local và chuẩn bị DB kiểm thử `tbu_test_smoke` (hoặc `tbu_test_db`) | A4 | Kết nối PostgreSQL thành công trên DB tiền tố `tbu_test_` | `DONE` |
| **G01.3** | Chốt chi tiết ma trận 6 nhóm quyền chuẩn (`res.groups.privilege` & `ir.access.csv`) trong `docs/DECISIONS.md` | A0, A1 | Đủ 6 vai trò, `default-deny` và chuẩn Odoo 20.0 được ghi nhận | `DONE` |
| **G01.4** | Chạy Smoke Test bằng `scripts/run_test.ps1` với DB `tbu_test_*` | A4 | Odoo khởi động, chạy test (`install`) và ghi `docs/qa/last_run_*.log` không lỗi | `DONE` |
| **G01.5** | Rà soát `git status` (chắc chắn không lộ `odoo_test.conf`), đóng Gate G01 và mở `P01 (tbu_base)` | A0 | `G01` đánh dấu `DONE` trong `docs/TASKS.md` | `DONE` |
