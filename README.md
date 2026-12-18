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

## 4. Quy trình Làm việc với 6 Agent (A0–A5)
Mỗi module đi qua **4 nhịp** theo [implementation_plan.md](implementation_plan.md) và [AGENTS.md](AGENTS.md):
1. **Nhịp 1 (A1):** Viết `docs/specs/<module>.md` (ERD, Data Dictionary, phân quyền) -> chờ duyệt.
2. **Nhịp 2 (A2):** Viết `models/`, `security/`, `data/`, `controllers/` và `__manifest__.py`.
3. **Nhịp 3 (A3 || A4 || A5):** Song song viết `views/`/`static/src/` (A3), `tests/` (A4) và khung HDSD (A5).
4. **Nhịp 4 (A2 -> A4 -> A5 -> A0):** A2 ghép manifest/init -> A4 chạy `run_test.ps1` (`install` & `upgrade`) và xuất `docs/qa/<module>_report.md` -> A5 hoàn tất `docs/guides/` -> A0 đóng Gate trên `docs/TASKS.md`.
