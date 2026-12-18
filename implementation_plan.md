# IMPLEMENTATION PLAN v5.0 — Hệ thống Thông tin Đại học (TBU-UIS) trên Odoo 20
*(Tối ưu thực thi cho Google Antigravity + Windows Installer `D:\coding\Odoo_20` + GitHub)*

## 1. Môi trường & Ràng buộc Bắt buộc
- **Lõi Odoo 20 (Chỉ đọc):** `D:\coding\Odoo_20\server\` (Python: `D:\coding\Odoo_20\python\python.exe`, PostgreSQL: `D:\coding\Odoo_20\PostgreSQL\bin\`).
- **Workspace & Git Repo:** `D:\coding\Odoo_20\` (chứa `custom_addons\`, `docs\`, `.agents\`, `config\`, `scripts\`, `tests\`; các thư mục lõi cài đặt Odoo được chặn qua `.gitignore`).
- **Luật thép cho mọi Agent:**
  1. **Cấm tuyệt đối** sửa bất kỳ file nào trong các thư mục lõi Odoo (`D:\coding\Odoo_20\server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\`, `Uninstall.exe`).
  2. **Không hard-code quy chế** (trọng số điểm, thang điểm, đơn giá tín chỉ, hạn mức tín chỉ). Mọi quy tắc phải cấu hình theo phiên bản (versioned) và ghi nhận trong `docs/DECISIONS.md`.
  3. **Bảo mật từ lõi:** Kiểm tra quyền ở Model (ACL/Record Rules) và Controller. Không dùng `sudo()` để lách phân quyền. Không commit `odoo_test.conf`, mật khẩu, hay dữ liệu sinh viên thật.
  4. **Chứng cứ thực thi:** Chỉ tính PASS khi lệnh `odoo-bin --test-enable` chạy trên DB test riêng (`tbu_test_*`) có `test count > 0` và `0 failed, 0 error(s)`. Tối đa **3 vòng sửa lỗi** cho cùng 1 bug; quá 3 vòng phải dừng và báo `BLOCKED`.
  5. **Quản lý ngữ cảnh tối giản:** Chỉ duy trì 3 file quản trị (`implementation_plan.md`, `docs/TASKS.md`, `docs/DECISIONS.md`) + 1 file đặc tả cho mỗi module (`docs/specs/<module>.md`). Không sinh thêm tài liệu hành chính thừa.

---

## 2. Đội hình 6 Agent & Quyền Sở hữu File Độc quyền

| Agent | Vai trò | Phạm vi ghi độc quyền | Nguyên tắc phối hợp |
| :--- | :--- | :--- | :--- |
| **A0** | PM / Integrator | `implementation_plan.md`, `docs/TASKS.md`, `docs/DECISIONS.md` | Mở/đóng Gate, chia task, tổng hợp PR, không sửa code thay owner. |
| **A1** | DB Architect | `docs/specs/<module>.md` | Xuất ERD (Mermaid), Data Dictionary, ràng buộc DB, ma trận quyền. Không code Python. |
| **A2** | Backend Dev | `models/`, `security/`, `data/`, `controllers/`, `__manifest__.py`, `__init__.py` | Bám sát 100% `specs/<module>.md`. **Chủ sở hữu duy nhất của `__manifest__.py`**. |
| **A3** | Frontend Dev | `views/`, `static/src/`, `i18n/` | Viết XML (`<list>`, không dùng `attrs`/`states`), QWeb/OWL. Gửi danh sách file view cho A2 khai báo vào manifest. |
| **A4** | QA Engineer | `tests/`, `tests/load/`, `docs/qa/<module>_report.md` | Viết `TransactionCase`/`HttpCase`, chạy `scripts/run_test.ps1`, xuất Bug Report. Không sửa code nghiệp vụ. |
| **A5** | Tech Writer | `docs/guides/`, `README.md` | Viết HDSD ngắn gọn theo vai trò sau khi tính năng đã pass test. |

**Quy trình 4 nhịp cho mỗi Module:**
1. **Nhịp 1 (Tuần tự):** `A1` viết `docs/specs/<module>.md` -> Người dùng duyệt.
2. **Nhịp 2 (Tuần tự):** `A2` dựng `models/`, `security/`, `controllers/` và khởi tạo `__manifest__.py`.
3. **Nhịp 3 (Song song 2–3 worker qua `/swarm` hoặc worktree):** `A3` làm UI, `A4` viết Test, `A5` phác thảo HDSD.
4. **Nhịp 4 (Tích hợp & Gate):** `A2` cập nhật file view/test vào `__manifest__.py` -> `A4` chạy `scripts/run_test.ps1` (cài mới + upgrade) -> `A0` tổng hợp báo cáo Gate chờ duyệt.

---

## 3. Kiến trúc 10 Module (DAG Không Vòng Phụ Thuộc)

```mermaid
flowchart TD
  B[1. tbu_base] --> C[2. tbu_catalog]
  C --> K[3. tbu_curriculum]
  C --> P[4. tbu_people]
  K --> R[5. tbu_records]
  P --> R
  K --> S[6. tbu_scheduling]
  P --> S
  P --> O[7. tbu_portal - shell]
  R --> E[8. tbu_enrollment]
  S --> E
  O --> E
  E --> G[9. tbu_grading]
  R --> G
  E --> F[10. tbu_finance]
```

*Nguyên tắc chống vòng lặp:* `tbu_records` là nguồn chuẩn duy nhất lưu kết quả học tập đã công nhận (kể cả dữ liệu lịch sử import) để `tbu_enrollment` kiểm tra môn tiên quyết ngay từ Release 1. Khi `tbu_grading` duyệt/công bố điểm ở Release 2, nó ghi kết quả chính thức vào `tbu_records` theo revision.

---

## 4. Lộ trình 3 Release & Các Cổng Nghiệm thu (Gates)

### Giai đoạn Chuẩn bị (G00 – G01)
- [ ] **G00 — Khảo sát Odoo 20 Windows & Môi trường `[A0 + A1]`:**
  - Chạy read-only kiểm tra phiên bản thực tế tại `D:\coding\Odoo_20\server\odoo\release.py`, kiểm tra `python.exe --version`, kết nối PostgreSQL local, liệt kê các module chuẩn đang có (`hr`, `portal`, `account`).
  - Ghi kết quả vào `docs/DECISIONS.md`.
- [ ] **G01 — Thiết lập Repo, Script Test & 6 Skills `[A0 + A2 + A4]`:**
  - Tạo `.gitignore`, `config/odoo_test.conf.example`, `AGENTS.md`, 6 file trong `.agents/agents/` và kiểm tra 6 skill trong `.agents/skills/`:
    1. `odoo20-source-lookup`
    2. `tbu-addon-scaffold`
    3. `tbu-security-matrix`
    4. `tbu-test-runner`
    5. `tbu-academic-rules`
    6. `tbu-enrollment-concurrency`
  - Viết `scripts/run_test.ps1` (nhận tham số `-Module`, `-Mode install|upgrade`, kiểm tra DB tên bắt đầu bằng `tbu_test_`).
  - Kết nối GitHub Private Repo (sau khi chủ dự án duyệt danh sách file).

### Release 1 — Vận hành Đào tạo & Đăng ký Tín chỉ (P01 – P07)
- [ ] **P01 `tbu_base`:** Menu gốc, cấu hình dùng chung, 6 nhóm quyền chuẩn (`Admin kỹ thuật`, `Phòng Đào tạo`, `Lãnh đạo Khoa`, `Giảng viên`, `Sinh viên`, `Kế toán`).
- [ ] **P02 `tbu_catalog`:** Khoa, Bộ môn, Ngành, Khóa, Lớp hành chính, Năm học, Học kỳ, Phòng học, Khung tiết + Wizard import CSV có dry-run.
- [ ] **P03 `tbu_curriculum`:** Học phần, CTĐT phiên bản hóa theo khóa, nhóm tự chọn, quan hệ tiên quyết/học trước/song hành (chặn vòng lặp), học phần tương đương. *(Có thể chạy song song P04)*.
- [ ] **P04 `tbu_people`:** Hồ sơ Sinh viên (liên kết `res.partner`), Giảng viên (liên kết `hr.employee`), cấp tài khoản Portal sandbox, bảo vệ dữ liệu cá nhân.
- [ ] **P05 `tbu_records`:** Sổ kết quả học tập chính thức (hỗ trợ import điểm lịch sử có đối soát), cung cấp API đọc điều kiện tiên quyết.
- [ ] **P06 `tbu_scheduling`:** Lớp học phần theo học kỳ, lịch học/phòng/giảng viên, kiểm tra xung đột phòng & giảng viên kể cả khi ghi đồng thời. *(Có thể chạy song song P05)*.
- [ ] **P07a `tbu_portal` (Shell):** Khung Portal Sinh viên/Giảng viên, định danh chặt từ session user, chặn IDOR (SV A không xem được dữ liệu SV B).
- [ ] **P07b `tbu_enrollment` + Portal Đăng ký/Lịch:**
  - Đợt đăng ký, đăng ký/hủy lớp, kiểm tra tiên quyết (qua `tbu_records`), trùng lịch, giới hạn tín chỉ.
  - **Bắt buộc toàn vẹn đồng thời:** Khóa giao dịch (lock) bảo vệ đồng thời cả sĩ số lớp lẫn tổng tín chỉ/trùng lịch của cùng 1 sinh viên; có `idempotency_key` chống double-click.
  - **Gate R1:** Pass test cạnh tranh nhiều kết nối PostgreSQL độc lập (0 vượt sĩ số, 0 trùng đăng ký) và test tải cục bộ trên `tbu_test_load`.

### Release 2 — Quản lý Điểm & Học vụ (P08)
- [ ] **P08 `tbu_grading` + Portal Điểm:**
  - Chốt bảng công thức quy chế & tối thiểu 20 case tính tay (bao gồm mốc biên làm tròn và học lại/cải thiện) vào `docs/DECISIONS.md` trước khi code.
  - Tách biệt phiếu điểm nháp (Giảng viên nhập) và kết quả chính thức (Phòng Đào tạo duyệt -> công bố có revision vào `tbu_records`).
  - Tính GPA học kỳ, CPA tích lũy, cảnh báo học vụ, xuất bảng điểm PDF/XLSX, hiển thị điểm đã công bố trên Portal.
  - **Gate R2:** 100% khớp 20 case tính tay, tách quyền nhập/duyệt, không lộ điểm nháp lên Portal.

### Release 3 — Học phí, Kiểm thử Tổng thể & Đóng gói (P09 – P10)
- [ ] **P09 `tbu_finance` + Portal Học phí:**
  - Biểu giá tín chỉ phiên bản hóa theo khóa/ngành/hệ, miễn giảm học phí.
  - Sinh hóa đơn nháp (`account.move`) theo `charge_key` chống xuất trùng; xử lý điều chỉnh khi hủy/đổi lớp; hiển thị công nợ trên Portal.
  - **Gate R3:** Đối chiếu chính xác số tiền, chạy lặp không trùng hóa đơn, tách quyền Kế toán không sửa được điểm.
- [ ] **P10 Hardening & Regression:**
  - Chạy `run_test.ps1` nâng cấp và test toàn bộ 10 module cùng lúc; rà soát bảo mật (IDOR, ACL, export), kiểm tra backup/restore DB + filestore và hoàn thiện `README.md` + `docs/guides/`.

---

## 5. Bộ Prompt Thực thi Ngắn gọn cho Antigravity

### Prompt 1 — Khởi động G00 (Gửi đầu tiên)
```text
Bạn là Agent 0 (PM). Đọc `implementation_plan.md` v5.0 tại `D:\coding\Odoo_20\implementation_plan.md`.
Thực hiện G00 ở chế độ READ-ONLY với các thư mục lõi Odoo (`D:\coding\Odoo_20\server\`, `python\`, `PostgreSQL\`):
1. Kiểm tra phiên bản Odoo tại `D:\coding\Odoo_20\server\odoo\release.py`, phiên bản Python tại `D:\coding\Odoo_20\python\python.exe` và dịch vụ PostgreSQL.
2. Kiểm tra danh sách module chuẩn (`hr`, `portal`, `account`) trong `D:\coding\Odoo_20\server\odoo\addons\`.
3. Kiểm tra cấu trúc `.agents/` mà Antigravity đang hỗ trợ discovery trên máy này.
4. Ghi kết quả khảo sát vào `docs/DECISIONS.md` và lập danh sách task G01 trong `docs/TASKS.md`.
Không sửa file trong các thư mục lõi Odoo (`server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\`), không push Git. Báo cáo kết quả và DỪNG ở Gate G00.
```

### Prompt 2 — Thực thi từng Module (P01 đến P09)
```text
Thực hiện module [TÊN_MODULE] theo `implementation_plan.md` v5.0 và `AGENTS.md`.
1. A0 kiểm tra dependency đã qua Gate trong `docs/TASKS.md`.
2. A1 viết đặc tả `docs/specs/[TÊN_MODULE].md` (ERD, fields, constraints, ma trận quyền) và DỪNG chờ tôi duyệt hợp đồng trước khi code.
3. Sau khi tôi duyệt:
   - A2 dựng `models/`, `security/`, `controllers/` và `__manifest__.py`.
   - Chạy song song tối đa 2-3 worker: A3 làm `views/`/`static/`, A4 viết `tests/`, A5 viết `docs/guides/`.
   - A2 cập nhật danh sách view/test vào `__manifest__.py`.
   - A4 chạy `.\scripts\run_test.ps1 -Module [TÊN_MODULE] -Mode install` và `-Mode upgrade`.
4. Giới hạn tối đa 3 vòng sửa lỗi. Báo cáo số lượng test thực chạy, kết quả PASS/FAIL và dừng ở Gate.
```

### Prompt 3 — Tiếp tục phiên làm việc (Resume)
```text
Đọc `implementation_plan.md`, `docs/TASKS.md`, `docs/DECISIONS.md` và kiểm tra `git status`.
Tóm tắt tối đa 8 dòng: Gate hiện tại, việc đã xong, blocker (nếu có) và task READY tiếp theo. Chờ tôi xác nhận trước khi thực thi.
```