# TBU-UIS on Odoo 20 — Hệ thống Thông tin Đại học

Workspace phát triển hệ thống **TBU-UIS** gồm 10 module `tbu_*` theo kiến trúc DAG trên nền tảng **Odoo 20** tại `D:\coding\Odoo_20\` (các thư mục lõi cài đặt `server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\` ở chế độ chỉ đọc và được chặn bởi `.gitignore`).

## 1. Cấu trúc Thư mục Chính
- `custom_addons/` — Mã nguồn 10 module `tbu_*` (`tbu_base` -> `tbu_finance`).
- `config/` — Chứa `odoo_test.conf.example` (file `odoo_test.conf` chứa mật khẩu local bị Git bỏ qua).
- `scripts/run_test.ps1` — Script chạy kiểm thử Odoo 20 trên Windows (khóa an toàn chỉ cho phép DB `tbu_test_*`).
- `docs/` — Đặc tả `specs/`, báo cáo kiểm thử `qa/`, hướng dẫn `guides/`, quản trị `TASKS.md` và `DECISIONS.md`.
- `tests/load/` — Kịch bản kiểm thử chịu tải/tranh chấp đa kết nối PostgreSQL cho `tbu_enrollment`.
- `.agents/` — Định nghĩa 6 vai trò Agent (`agents/`) và 6 kỹ năng chuẩn (`skills/`).

## 2. Thiết lập Cấu hình Test Local (Bắt buộc trước G00/G01)
1. Sao chép file mẫu thành file cấu hình local (không commit file đích):
   ```powershell
   Copy-Item "D:\coding\Odoo_20\config\odoo_test.conf.example" "D:\coding\Odoo_20\config\odoo_test.conf"
   ```
2. Mở `config\odoo_test.conf` và thay toàn bộ giá trị `CHANGE_ME` (`db_host`, `db_port`, `db_user`, `db_password`, `admin_passwd`) bằng thông số PostgreSQL test của máy bạn.

## 3. Chạy Kiểm thử với `scripts\run_test.ps1`
Script chỉ cho phép chạy trên database có tên bắt đầu bằng **`tbu_test_`**:

- **Cài mới trên DB sạch (`install`):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_base -Mode install -DbName tbu_test_db
  ```
- **Nâng cấp trên DB đã tồn tại (`upgrade`):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_base -Mode upgrade -DbName tbu_test_db
  ```
- Log chi tiết được lưu tự động tại `docs\qa\last_run_<Module>.log`. Gate chỉ PASS khi `test count > 0` và `0 failed, 0 error(s)`.

### 3.1. Chạy Load Test Cục bộ `tbu_enrollment` (Gate R1)
Sau khi cài đặt `tbu_enrollment` trên DB test có tiền tố `tbu_test_` (ví dụ `tbu_test_load`), chạy kịch bản mô phỏng tranh chấp đa kết nối PostgreSQL bằng `python\python.exe`:

```powershell
D:\coding\Odoo_20\python\python.exe D:\coding\Odoo_20\tests\load\load_test_enrollment.py --db tbu_test_load --cleanup
```

- Script bắt buộc `--db` khớp `^tbu_test_.+` (từ chối nếu sai tên DB) và hỗ trợ tùy chỉnh `--config`, `--students` (`60`), `--sections` (`12`), `--capacity` (`15`), `--workers` (`24`), `--rounds` (`3`), `--cleanup` (dọn dữ liệu benchmark sau khi hậu kiểm).
- Kết quả chỉ PASS khi `GATE_R1_LOAD_AUDIT : PASS` (`0` oversell, `0` vượt tín chỉ, `0` trùng đăng ký, `0` trùng TKB, `0` deadlock, `0` lỗi ngoài dự kiến).

### 3.2. Backup & Restore DB + Filestore
- Quy trình sao lưu/khôi phục cặp **PostgreSQL DB (`pg_dump.exe -Fc` / `pg_restore.exe --no-owner --no-privileges`) + Filestore (`Compress-Archive` / `Expand-Archive`)**, đối chiếu parity 10 module/bảng cốt lõi/filestore và kiểm thử xác minh được hướng dẫn chi tiết tại [Sổ tay Vận hành (`docs/guides/operations_runbook.md`)](docs/guides/operations_runbook.md).
- Khi chạy thao tác CLI trên Windows, chỉ truyền mật khẩu qua biến phiên tạm `$env:PGPASSWORD` (không ghi cứng vào script/Git) và xóa biến sau khi hoàn tất.

## 4. Quy trình Làm việc Hybrid (Antigravity + Codex)
Mỗi module đi qua **4 nhịp** theo [implementation_plan.md](implementation_plan.md) (v5.1) và [AGENTS.md](AGENTS.md):
1. **Nhịp 1 (Antigravity — A1):** Viết `docs/specs/<module>.md` (ERD, Data Dictionary, `security/ir.access.csv`) -> chờ duyệt.
2. **Nhịp 2 & 3 (Codex — A2 + A3 + Unit Test):** Code trọn gói `custom_addons/<module>/` theo spec đã duyệt và chạy thử `run_test.ps1`. *(Các cặp module độc lập `P03 || P04` và `P05 || P06` có thể chạy song song trên 2 nhánh/worktree riêng).*
3. **Nhịp 4 (Antigravity — A4 -> A5 -> A0):** Chạy lại độc lập `run_test.ps1` (`install` & `upgrade`), kiểm tra phân quyền/IDOR/concurrency, xuất `docs/qa/<module>_report.md`, hoàn tất `docs/guides/` và đóng Gate trên `docs/TASKS.md`.

## 5. Tài liệu Hướng dẫn Sử dụng (`docs/guides/`)
- **`P01 — tbu_base`:** [Hướng dẫn phân quyền & Tham số hệ thống (`tbu_base_guide.md`)](docs/guides/tbu_base_guide.md) *(OFFICIAL — Đã nghiệm thu Gate P01)*
- **`P02 — tbu_catalog`:** [Hướng dẫn quản trị Danh mục Đào tạo & Import CSV (`tbu_catalog_guide.md`)](docs/guides/tbu_catalog_guide.md) *(OFFICIAL — Đã nghiệm thu Gate P02)*
- **`P03 — tbu_curriculum`:** [Hướng dẫn quản lý Học phần & Chương trình Đào tạo (`tbu_curriculum_guide.md`)](docs/guides/tbu_curriculum_guide.md) *(OFFICIAL — Đã nghiệm thu Gate P03)*
- **`P04 — tbu_people`:** [Hướng dẫn quản lý Hồ sơ Sinh viên, Giảng viên & Tài khoản Portal (`tbu_people_guide.md`)](docs/guides/tbu_people_guide.md) *(OFFICIAL — Đã nghiệm thu Gate P04)*
- **`P05 — tbu_records`:** [Hướng dẫn Sổ Kết quả Học tập Chính thức & Import CSV (`tbu_records_guide.md`)](docs/guides/tbu_records_guide.md) *(PASS Gate P05 — [Báo cáo QA](docs/qa/tbu_records_report.md))*
- **`P06 — tbu_scheduling`:** [Hướng dẫn Lớp học phần, Phân công Giảng viên & Thời khóa biểu (`tbu_scheduling_guide.md`)](docs/guides/tbu_scheduling_guide.md) *(PASS Gate P06 — [Báo cáo QA](docs/qa/tbu_scheduling_report.md))*
- **`P07a — tbu_portal`:** [Hướng dẫn Shell Cổng Sinh viên & Giảng viên TBU-UIS (`tbu_portal_guide.md`)](docs/guides/tbu_portal_guide.md) *(PASS Gate P07a — [Báo cáo QA](docs/qa/tbu_portal_report.md))*
- **`P07b — tbu_enrollment`:** [Hướng dẫn Đăng ký Tín chỉ, Rút/Đổi lớp & TKB Portal (`tbu_enrollment_guide.md`)](docs/guides/tbu_enrollment_guide.md) *(PASS Gate R1 — [Báo cáo QA](docs/qa/tbu_enrollment_report.md))*
- **`P08 — tbu_grading`:** [Hướng dẫn Quản lý Điểm, GPA/CPA, Cảnh báo Học vụ, Bảng điểm PDF/XLSX & Portal Điểm (`tbu_grading_guide.md`)](docs/guides/tbu_grading_guide.md) *(PASS Gate R2 — [Báo cáo QA](docs/qa/tbu_grading_report.md))*
- **`P09 — tbu_finance`:** [Hướng dẫn Biểu giá Tín chỉ, Miễn giảm, Sinh hóa đơn & Portal Công nợ (`tbu_finance_guide.md`)](docs/guides/tbu_finance_guide.md) *(PASS Gate R3 — [Báo cáo QA](docs/qa/tbu_finance_report.md))*
- **`P10 — Hardening & Regression`:** [Sổ tay Vận hành, Hồi quy & Backup/Restore (`operations_runbook.md`)](docs/guides/operations_runbook.md) *(PASS Gate P10 — [Báo cáo QA](docs/qa/p10_hardening_regression_report.md))*
