# Nhật ký Quyết định Kiến trúc & Quy chế (DECISIONS.md)

## 1. Thông tin Môi trường Thực thi (Xác minh tại Gate G00)

| Thành phần | Giá trị xác minh | Ghi chú |
|---|---|---|
| **Odoo 20 Version / Series** | `Odoo Server 20.0-20261217` (`20.0 final`, commit `d9d8825ac6ae9601461c91800a12470aacf72193`, `LGPL-3`) | Đọc từ `D:\coding\Odoo_20\server\odoo\release.py` (yêu cầu Python 3.12–3.14, PG >= 16) |
| **Odoo Edition** | `Community Edition` (`web_enterprise = False`, `account_accountant = False`, `710` core addons) | Không có thư mục `enterprise/`; không dùng phụ thuộc Enterprise |
| **Python Version** | `Python 3.12.3` | Chạy `D:\coding\Odoo_20\python\python.exe --version` |
| **PostgreSQL Version** | `PostgreSQL 16.14` (`PostgreSQL_For_Odoo` đang **Running**, `localhost:5432`) | Xác minh `psql.exe` / `postgres.exe`, service `Automatic` |
| **Windows OS / PowerShell** | `Microsoft Windows 11 Pro (10.0.26300)` / `Windows PowerShell 5.1.26100.10248 (Desktop)` | Tương thích `scripts/run_test.ps1` |
| **Standard Core Addons** | Đủ: `base`, `web`, `mail`, `portal`, `hr`, `account`, `contacts`, `calendar`, `board`, `website` | Đã kiểm tra trong `D:\coding\Odoo_20\server\odoo\addons\` |
| **Dịch vụ Odoo / Cấu hình Test** | `odoo-server-20.0` đang `Stopped`; `config/odoo_test.conf` đã tạo local (được `.gitignore` chặn); Smoke Test G01 trên `tbu_test_smoke` đã xác minh kết nối PG & `run_test.ps1` (`install` + `upgrade`) | Chi tiết tại `docs/qa/g01_smoke_report.md`; `wkhtmltopdf.exe` có sẵn tại `D:\coding\Odoo_20\thirdparty\` (cần bổ sung PATH/config khi test PDF ở `P08`/`P09`) |
| **Antigravity Discovery (`.agents/`)** | Nhận diện đủ `AGENTS.md`, 6 subagents (`pm`, `db-architect`, `backend`, `frontend`, `qa`, `tech-writer`), 6 skills | Sẵn sàng điều phối 4 nhịp từ G01 |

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

### ADR-005: Chuẩn hóa trên Odoo 20.0 Community & ORM `odoo/orm/`
- **Trạng thái:** `APPROVED`
- **Quyết định:** Hệ thống chỉ sử dụng các module của Odoo 20.0 Community Edition (không phụ thuộc `web_enterprise` hay module Enterprise). Mọi thiết kế DB constraint/index và XML view phải đối chiếu trực tiếp `D:\coding\Odoo_20\server\odoo\orm\table_objects.py` (`models.Constraint`, `models.Index`) và view mẫu trong `addons/` (`<list>`, không dùng `attrs`/`states`).
- **Lý do:** Đảm bảo 100% tương thích với bản cài đặt Odoo 20.0-20261217 hiện có trên Windows.

### ADR-006: Chuẩn phân quyền Odoo 20.0 (`res.groups.privilege` & `security/ir.access.csv`)
- **Trạng thái:** `APPROVED` (Xác minh trực tiếp trên source Odoo 20.0 tại G01.3)
- **Quyết định:**
  1. Định nghĩa nhóm quyền `res.groups` gắn qua `privilege_id` (`res.groups.privilege` liên kết tới `ir.module.category`), không dùng `category_id` trực tiếp trên `res.groups`.
  2. Toàn bộ phân quyền model + record domain dùng chuẩn hợp nhất `ir.access` qua file `security/ir.access.csv` với header `id,name,model_id,group_id/id,operation,domain` (thay cho cặp `ir.model.access.csv` + `ir.rule` ở các bản Odoo cũ).
  3. Tách riêng 2 nhóm Portal (`base.group_portal` — Giảng viên, Sinh viên) và 4 nhóm Internal (`base.group_user` — Admin kỹ thuật, Phòng Đào tạo, Lãnh đạo Khoa, Kế toán) theo đúng cơ chế `disjoint_ids` của Odoo 20.0.
- **Tài liệu tham chiếu:** `server/odoo/addons/base/models/res_groups.py`, `res_groups_privilege.py`, `ir_access.py`, `base/security/ir.access.csv`, `account/security/account_security.xml`.

### ADR-007: Kiến trúc phối hợp Hybrid Antigravity + Codex
- **Trạng thái:** `APPROVED`
- **Quyết định:** Vận hành theo mô hình **Separation of Duties (Chia theo Nhịp)**:
  1. **Antigravity (A0 + A1)** thực hiện Nhịp 1 (tra cứu lõi Odoo 20, chốt đặc tả `docs/specs/<module>.md`) và **Antigravity (A4 + A5 + A0)** thực hiện Nhịp 4 (chạy lại độc lập `scripts/run_test.ps1` `install` + `upgrade`, kiểm thử phân quyền/IDOR/concurrency, xuất `docs/qa/<module>_report.md`, viết guide & đóng Gate).
  2. **Codex** thực hiện Nhịp 2 & 3 (code trọn gói `custom_addons/<module>/` bám sát 100% `docs/specs/<module>.md`, chạy thử `run_test.ps1`).
  3. Đối với cặp module độc lập trên DAG (`P03 || P04`, `P05 || P06`), cho phép Antigravity và Codex triển khai song song trên 2 nhánh/worktree riêng (`feat/<module>`).
- **Lý do:** Kết hợp khả năng kiến trúc, kiểm soát chuẩn Odoo 20 và nghiệm thu bảo mật độc lập của Antigravity với tốc độ triển khai code tập trung của Codex qua chuẩn chung `AGENTS.md` + `.agents/skills/`.

---

## 3. Ma trận 6 Nhóm quyền Chuẩn TBU-UIS (Chốt tại G01.3)

- **Category:** `tbu_base.module_category_tbu_uis` (`name = TBU-UIS`, `sequence = 15`)
- **Privileges (6 privilege độc lập gắn `category_id = tbu_base.module_category_tbu_uis`):**
  1. `tbu_base.res_groups_privilege_tbu_sys_admin`
  2. `tbu_base.res_groups_privilege_tbu_academic_office`
  3. `tbu_base.res_groups_privilege_tbu_faculty_leader`
  4. `tbu_base.res_groups_privilege_tbu_accountant`
  5. `tbu_base.res_groups_privilege_tbu_lecturer`
  6. `tbu_base.res_groups_privilege_tbu_student`

| # | Vai trò | XML ID (`tbu_base`) | Loại TK | `implied_ids` | Phạm vi `ir.access` (`domain`) & Cô lập |
|---|---|---|---|---|---|
| 1 | **Admin kỹ thuật** | `group_tbu_sys_admin` | Internal | `base.group_system` | Cấu hình kỹ thuật, `res.users`, tham số `tbu_base`. Không cấp `c/u/d` trên bảng điểm, CTĐT, đăng ký tín chỉ, chứng từ kế toán. |
| 2 | **Phòng Đào tạo** | `group_tbu_academic_office` | Internal | `base.group_user` | Toàn trường về đào tạo (`tbu_catalog` -> `tbu_grading`). Cô lập khỏi chứng từ/thanh toán tài chính (`tbu_finance`, `account.move`). |
| 3 | **Lãnh đạo Khoa** | `group_tbu_faculty_leader` | Internal | `base.group_user` | Cô lập theo Khoa/Ngành trực thuộc (`[('faculty_id', 'in', user.tbu_faculty_ids.ids)]`). Chặn đọc/ghi Khoa khác; tách khỏi Kế toán & sửa điểm đã công bố. |
| 4 | **Giảng viên** | `group_tbu_lecturer` | Portal | `base.group_portal` | Chỉ Portal (`/my/...`): lớp được phân công (`[('lecturer_id.user_id', '=', user.id)]`), nhập điểm nháp lớp mình dạy. Chặn IDOR lớp GV khác. |
| 5 | **Sinh viên** | `group_tbu_student` | Portal | `base.group_portal` | Chỉ Portal (`/my/...`): hồ sơ, điểm đã công bố, TKB, đăng ký lớp, công nợ của chính mình (`[('student_id.user_id', '=', user.id)]`). Cấm lộ điểm nháp & IDOR SV khác. |
| 6 | **Kế toán** | `group_tbu_accountant` | Internal | `base.group_user` | Biểu phí, miễn giảm, hóa đơn/công nợ (`tbu_finance`, `account.move`). Cô lập hoàn toàn khỏi `tbu_grading`, `tbu_records`, `tbu_curriculum`. |

**Nguyên tắc `default-deny` (`P01`–`P10`):**
1. Không cấp `c/r/u/d` trên model `tbu.*` cho `base.group_user`, `base.group_portal`, `base.group_public`, hay `base.group_everyone`.
2. Mọi model phân tách theo Khoa/Lớp/Cá nhân phải gắn `domain` ngay trong `security/ir.access.csv` (dùng `restriction` khi khóa toàn cục).
3. Cấm dùng `.sudo()` để né `ir.access`; controller Portal (`auth='user'`) luôn định danh từ `request.env.user` và bắt buộc kiểm thử bằng `.with_user()` + `HttpCase` IDOR.

---

## 4. Bảng Đối chiếu Quy chế Đào tạo (Test Oracle cho `P08 — tbu_grading`)

> **Trạng thái:** `[CHỜ PHÒNG ĐÀO TẠO CUNG CẤP & DUYỆT TRƯỚC NHỊP 2 CỦA P08]`
>
> Khi chuẩn bị triển khai `P08`, bổ sung tối thiểu 20 ca kiểm thử tính tay (làm tròn điểm, ngưỡng F/D/D+/C/C+/B/B+/A, xử lý vắng thi, học lại/cải thiện, miễn môn, cảnh báo học vụ).

| Ca kiểm thử | Đầu vào mẫu (Quy chế / Điểm TP / Học lại) | Kết quả kỳ vọng (Hệ 10 / Chữ / Hệ 4 / Đạt) | Trạng thái duyệt |
|---|---|---|---|
| `ORACLE-01` | `[Chờ bổ sung trước P08]` | `[Chờ bổ sung trước P08]` | `PENDING` |
