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

> **Trạng thái:** `APPROVED (Người dùng phê duyệt thay mặt Phòng Đào tạo ngày 18/12/2026)`
>
> **Nguyên tắc phiên bản hóa (ADR-004 & `tbu-academic-rules`):** Toàn bộ trọng số thành phần, ngưỡng điểm liệt, quy tắc làm tròn (`ROUND_HALF_UP`), thang quy đổi Điểm 10 → Điểm Chữ → Hệ 4, quy tắc học lại/cải thiện (`highest` vs `latest`), xếp loại học lực và ngưỡng cảnh báo học vụ dưới đây được lưu dưới dạng **bản ghi cấu hình quy chế theo Khóa/Học kỳ trong DB (`tbu.grading.policy`)** — tuyệt đối **không** hard-code trong Python.

### 4.1. Các Phiên bản Quy chế Mẫu dùng trong Test Oracle
1. **`QC-2021` (Quy chế chuẩn tham chiếu TT 08/2021/TT-BGDĐT):**
   - **Thành phần mặc định:** `CC` (10%) + `GK` (30%) + `CK` (60%), làm tròn điểm tổng kết hệ 10 tới **1 chữ số thập phân** (`ROUND_HALF_UP`), làm tròn GPA/CPA tới **2 chữ số thập phân** (`ROUND_HALF_UP`).
   - **Thang quy đổi Hệ 10 → Chữ → Hệ 4 → Đạt:**
     - `8.5 – 10.0`: `A` (`4.0`, Đạt) | `8.0 – 8.4`: `B+` (`3.5`, Đạt) | `7.0 – 7.9`: `B` (`3.0`, Đạt) | `6.5 – 6.9`: `C+` (`2.5`, Đạt)
     - `5.5 – 6.4`: `C` (`2.0`, Đạt) | `5.0 – 5.4`: `D+` (`1.5`, Đạt) | `4.0 – 4.9`: `D` (`1.0`, Đạt) | `0.0 – 3.9`: `F` (`0.0`, Không đạt)
   - **Vắng thi / Cấm thi:** Vắng thi cuối kỳ (`absent_behavior='zero_final'`) tính `CK = 0.0` trước khi nhân trọng số; Cấm thi (`is_banned=True`) cưỡng bức `score_10 = 0.0`, `F`, `0.0`, Không đạt.
   - **Học lại / Cải thiện:** Mặc định `retake_rule = 'highest'` (lấy điểm hệ 4/hệ 10 cao nhất giữa các lần đã công bố).
   - **Xếp loại học lực (theo GPA/CPA):** `>= 3.60` Xuất sắc | `3.20 – 3.59` Giỏi | `2.50 – 3.19` Khá | `2.00 – 2.49` Trung bình | `1.00 – 1.99` Yếu | `< 1.00` Kém.
   - **Cảnh báo học vụ:** Mức 1 nếu `failed_credits_in_term > 10.0` hoặc `semester_gpa < 0.80` (kỳ đầu năm 1) / `< 1.00` (kỳ sau) hoặc `cpa < 1.20` (năm 1) / `< 1.40` (năm 2); Mức 2 (`warning_2` / `expulsion_review`) nếu bị cảnh báo **2 học kỳ liên tiếp**.
2. **`QC-STRICT` (Biến thể có điểm liệt cuối kỳ):** Giống `QC-2021`, bổ sung `min_final_score = 3.0` (nếu `CK < 3.0` thì giữ `score_10` tính theo trọng số hoặc đánh dấu liệt và ép `F`, `0.0`, Không đạt).
3. **`QC-ALT` (Biến thể chứng minh không hard-code):** Trọng số `20% CC + 30% GK + 50% CK`, thang có mức `A+` (`>= 9.0 → 4.0`), `retake_rule = 'latest'` (lấy điểm lần học cuối cùng).

### 4.2. Bảng 24 Ca Kiểm thử Tính tay (`ORACLE-01` .. `ORACLE-24`)

| Ca kiểm thử | Phiên bản & Đầu vào mẫu | Kết quả kỳ vọng (Hệ 10 / Chữ / Hệ 4 / Đạt / CPA / Cảnh báo) | Trạng thái duyệt |
|---|---|---|---|
| `ORACLE-01` | `QC-2021`: `CC=8.0, GK=7.5, CK=8.5` (`10/30/60`) | `0.80 + 2.25 + 5.10 = 8.15 → 8.2` / `B+` / `3.5` / `Đạt` | `APPROVED` |
| `ORACLE-02` | `QC-2021` (Biên dưới `D`): `CC=4.0, GK=3.8, CK=4.0` | `0.40 + 1.14 + 2.40 = 3.94 → 3.9` / `F` / `0.0` / `Không đạt` | `APPROVED` |
| `ORACLE-03` | `QC-2021` (Biên làm tròn lên `D`): `CC=5.0, GK=3.5, CK=4.0` | `0.50 + 1.05 + 2.40 = 3.95 → 4.0` / `D` / `1.0` / `Đạt` | `APPROVED` |
| `ORACLE-04` | `QC-2021` (Biên trên `D+`): `CC=6.0, GK=5.5, CK=5.3` | `0.60 + 1.65 + 3.18 = 5.43 → 5.4` / `D+` / `1.5` / `Đạt` | `APPROVED` |
| `ORACLE-05` | `QC-2021` (Biên làm tròn lên `C`): `CC=5.0, GK=5.5, CK=5.5` | `0.50 + 1.65 + 3.30 = 5.45 → 5.5` / `C` / `2.0` / `Đạt` | `APPROVED` |
| `ORACLE-06` | `QC-2021` (Biên trên `C+`): `CC=7.0, GK=6.5, CK=7.0` | `0.70 + 1.95 + 4.20 = 6.85 → 6.9` / `C+` / `2.5` / `Đạt` | `APPROVED` |
| `ORACLE-07` | `QC-2021` (Biên làm tròn lên `B`): `CC=8.0, GK=6.5, CK=7.0` | `0.80 + 1.95 + 4.20 = 6.95 → 7.0` / `B` / `3.0` / `Đạt` | `APPROVED` |
| `ORACLE-08` | `QC-2021` (Biên làm tròn lên `A`): `CC=8.0, GK=8.5, CK=8.5` | `0.80 + 2.55 + 5.10 = 8.45 → 8.5` / `A` / `4.0` / `Đạt` | `APPROVED` |
| `ORACLE-09` | `QC-2021` (Vắng thi CK `is_absent=True`): `CC=9.0, GK=9.0, CK=0.0` | `0.90 + 2.70 + 0.00 = 3.6` / `F` / `0.0` / `Không đạt` | `APPROVED` |
| `ORACLE-10` | `QC-2021` (Cấm thi `is_banned=True`): `CC=8.0, GK=8.0` | Cưỡng bức `0.0` / `F` / `0.0` / `Không đạt` | `APPROVED` |
| `ORACLE-11` | `QC-STRICT` (`min_final_score=3.0`): `CC=10.0, GK=10.0, CK=2.5` | Trung bình `5.5`, chạm điểm liệt `CK < 3.0` → `F` / `0.0` / `Không đạt` | `APPROVED` |
| `ORACLE-12` | `QC-2021` (Miễn/Chuyển đổi `is_exempt=True`, `3 TC`) | `score_10=None` / `M` (hoặc `None`) / `score_4=None` / `Đạt`; `earned_credits +3`, `gpa_credits +0` | `APPROVED` |
| `ORACLE-13` | `QC-2021` (Học lại sau `F`, `3 TC`): Lần 1 `2.0 (F)`, Lần 2 `7.2 (B/3.0)` | Cả `highest` & `latest` lấy `B (3.0)`, `earned_credits = 3`, `gpa_credits = 3` | `APPROVED` |
| `ORACLE-14` | `QC-2021` (Cải thiện cao hơn, `3 TC`): Lần 1 `4.5 (D/1.0)`, Lần 2 `8.2 (B+/3.5)` | Lấy `B+ (3.5)` vào CPA; chỉ tính **1 lần** `3 TC` tích lũy | `APPROVED` |
| `ORACLE-15` | Cải thiện **thấp hơn** (`3 TC`): Lần 1 `6.0 (C/2.0)`, Lần 2 `4.2 (D/1.0)` | Với `QC-2021 (highest)` CPA dùng `C (2.0)`; với `QC-ALT (latest)` CPA dùng `D (1.0)` | `APPROVED` |
| `ORACLE-16` | `QC-ALT` (`20/30/50`, có `A+ >= 9.0`): `CC=9.5, GK=9.0, CK=9.0` | `1.90 + 2.70 + 4.50 = 9.1` / `A+` / `4.0` / `Đạt` | `APPROVED` |
| `ORACLE-17` | `QC-2021` (GPA học kỳ): M1 `3 TC (4.0)`, M2 `3 TC (3.0)`, M3 `2 TC (2.0)` | `(12 + 9 + 4) / 8 = 3.125 → 3.13` / Xếp loại `Khá` / `earned_credits = 8` | `APPROVED` |
| `ORACLE-18` | `QC-2021` (Môn GDTC `exclude_from_gpa=True`, `2 TC`, `8.0 B+`) | `is_passed = True`; không cộng `2 TC` vào mẫu số `gpa_credits`/`cumulative_gpa_credits` | `APPROVED` |
| `ORACLE-19` | `QC-2021` (CPA 2 kỳ có học lại): HK1 M1 `3 TC (F/0.0)`, M2 `3 TC (B/3.0)`; HK2 M1 `3 TC (B+/3.5)`, M3 `4 TC (A/4.0)` | HK1 GPA=`1.50`; HK2 GPA=`26.5/7 = 3.79`; **CPA = `(10.5+9.0+16.0)/10 = 3.55`** (`Giỏi`), `cumulative_earned_credits = 10` | `APPROVED` |
| `ORACLE-20` | `QC-2021` (Biên xếp loại học lực theo GPA/CPA) | `3.60→Xuất sắc`; `3.59→Giỏi`; `3.20→Giỏi`; `2.50→Khá`; `2.00→Trung bình`; `1.99→Yếu`; `0.99→Kém` | `APPROVED` |
| `ORACLE-21` | `QC-2021` (Cảnh báo TC rớt trong kỳ): rớt `11 TC` trong 1 kỳ (`> 10 TC`) | Kích hoạt cảnh báo học vụ mức 1 (`warning_1`, lý do vượt ngưỡng TC không đạt) | `APPROVED` |
| `ORACLE-22` | `QC-2021` (Cảnh báo GPA/CPA): HK1 năm 1 GPA `0.75 (< 0.80)`, hoặc HK2 GPA `0.95 (< 1.00)`, hoặc CPA năm 1 `1.15 (< 1.20)` | Kích hoạt cảnh báo học vụ mức 1 (`warning_1`, lý do GPA/CPA dưới ngưỡng) | `APPROVED` |
| `ORACLE-23` | `QC-2021` (Cảnh báo liên tiếp): Sinh viên đã bị `warning_1` ở HK1, tiếp tục chạm ngưỡng ở HK2 | Nâng mức cảnh báo lên `warning_2` (hoặc `expulsion_review` theo cấu hình `consecutive_count >= 2`) | `APPROVED` |
| `ORACLE-24` | Tách quyền Nháp vs Công bố & Đính chính `revision` | Phiếu điểm `draft`/`submitted`/`approved` **không** có trong `tbu.academic.record` và **ẩn** trên Portal SV; `action_publish()` ghi `tbu.academic.record` (`official`, `revision=1`) -> hiện trên Portal SV; đính chính & công bố lại -> `revision=2` (`supersedes_id = rev1`, `rev1.state = 'superseded'`) | `APPROVED` |
