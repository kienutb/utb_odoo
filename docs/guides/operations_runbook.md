# Sổ tay Vận hành & Hồi quy Hệ thống (`operations_runbook.md`)

> **Trạng thái tài liệu:** `OFFICIAL — Nghiệm thu P10 (Hardening & Regression)`  
> **Phạm vi:** Vận hành cục bộ/triển khai, kiểm thử hồi quy, chịu tải và sao lưu/khôi phục cho 10 module TBU-UIS trên **Odoo 20.0 Community (Windows PowerShell 5.1)**.  
> **Tham chiếu QA:** [Báo cáo QA P10](../qa/p10_hardening_regression_report.md)

---

## 1. Tổng quan Môi trường

| Thành phần | Thông số / Đường dẫn | Ghi chú |
|---|---|---|
| Workspace dự án | `D:\coding\Odoo_20\` | Repo Git chứa `custom_addons/`, `config/`, `scripts/`, `docs/`, `tests/load/` |
| Nền tảng ứng dụng | **Odoo 20.0-20261217 Community** | Chạy qua `D:\coding\Odoo_20\server\odoo-bin` |
| Python | **Python 3.12.3** | `D:\coding\Odoo_20\python\python.exe` |
| Cơ sở dữ liệu | **PostgreSQL 16.14** (`localhost:5432`) | CLI tại `D:\coding\Odoo_20\PostgreSQL\bin\` (`pg_dump.exe`, `pg_restore.exe`, `createdb.exe`, `psql.exe`) |
| Addons TBU-UIS | `D:\coding\Odoo_20\custom_addons\` | 10 module `tbu_*` |
| File cấu hình test | `D:\coding\Odoo_20\config\odoo_test.conf` | Sao chép từ `odoo_test.conf.example`; **bị `.gitignore` bỏ qua, không commit** |
| Thư mục dữ liệu local | `D:\coding\Odoo_20\.local_data_dir\` | Chứa `filestore\<db_name>` và thư mục backup tạm (không commit) |
| Thư mục lõi chỉ đọc | `server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\`, `Uninstall.exe` | **CHỈ ĐỌC** — tuyệt đối không tạo, sửa hay xóa file bên trong |

> **Lưu ý Windows:** Khi chạy Odoo test/upgrade trên Windows có thể xuất hiện dòng log `INFO` về `PermissionError: [WinError 5]` thuộc cơ chế dọn rác filestore (GC) của Windows; đây là hành vi đã biết và không phải lỗi nghiệp vụ nếu `0 failed, 0 error(s)` và `ExitCode: 0`.

---

## 2. Kiến trúc DAG 10 Module `tbu_*`

Hệ thống tổ chức theo đồ thị phụ thuộc có hướng không chu trình (DAG). Trong đó, **`tbu_grading` và `tbu_finance` độc lập hoàn toàn với nhau** (cả hai đều phụ thuộc `tbu_enrollment`, nhưng không phụ thuộc chéo):

```mermaid
flowchart TD
    tbu_base["tbu_base (P01) — Phân quyền & Tham số"]
    tbu_catalog["tbu_catalog (P02) — Danh mục đào tạo"]
    tbu_curriculum["tbu_curriculum (P03) — Học phần & CTĐT"]
    tbu_people["tbu_people (P04) — Hồ sơ SV/GV"]
    tbu_records["tbu_records (P05) — Sổ kết quả gốc"]
    tbu_scheduling["tbu_scheduling (P06) — Lớp HP & TKB"]
    tbu_portal["tbu_portal (P07a) — Shell Portal SV/GV"]
    tbu_enrollment["tbu_enrollment (P07b) — Đăng ký tín chỉ"]
    tbu_grading["tbu_grading (P08) — Điểm, GPA/CPA & Bảng điểm"]
    tbu_finance["tbu_finance (P09) — Học phí & Công nợ"]

    tbu_base --> tbu_catalog
    tbu_catalog --> tbu_curriculum
    tbu_catalog --> tbu_people
    tbu_curriculum --> tbu_records
    tbu_people --> tbu_records
    tbu_curriculum --> tbu_scheduling
    tbu_people --> tbu_scheduling
    tbu_people --> tbu_portal
    tbu_records --> tbu_enrollment
    tbu_scheduling --> tbu_enrollment
    tbu_portal --> tbu_enrollment
    tbu_records --> tbu_grading
    tbu_enrollment --> tbu_grading
    tbu_enrollment --> tbu_finance
```

| Module | Phụ thuộc (`depends`) | Tài liệu hướng dẫn |
|---|---|---|
| `tbu_base` | `base` | [tbu_base_guide.md](tbu_base_guide.md) |
| `tbu_catalog` | `tbu_base` | [tbu_catalog_guide.md](tbu_catalog_guide.md) |
| `tbu_curriculum` | `tbu_catalog` | [tbu_curriculum_guide.md](tbu_curriculum_guide.md) |
| `tbu_people` | `tbu_catalog`, `hr`, `portal` | [tbu_people_guide.md](tbu_people_guide.md) |
| `tbu_records` | `tbu_curriculum`, `tbu_people` | [tbu_records_guide.md](tbu_records_guide.md) |
| `tbu_scheduling` | `tbu_curriculum`, `tbu_people` | [tbu_scheduling_guide.md](tbu_scheduling_guide.md) |
| `tbu_portal` | `tbu_people` | [tbu_portal_guide.md](tbu_portal_guide.md) |
| `tbu_enrollment` | `tbu_records`, `tbu_scheduling`, `tbu_portal` | [tbu_enrollment_guide.md](tbu_enrollment_guide.md) |
| `tbu_grading` | `tbu_records`, `tbu_enrollment` | [tbu_grading_guide.md](tbu_grading_guide.md) *(độc lập với `tbu_finance`)* |
| `tbu_finance` | `tbu_enrollment`, `account` | [tbu_finance_guide.md](tbu_finance_guide.md) *(độc lập với `tbu_grading`)* |

---

## 3. Phân quyền & Các Tuyến Portal Chính

### 3.1. Ma trận 6 Nhóm quyền Chuẩn (`tbu_base`)

Áp dụng nguyên tắc **default-deny** và tách biệt hoàn toàn **Internal vs Portal** (`disjoint_ids` trong Odoo 20 — không gán chéo nhóm Internal và Portal cho cùng 1 tài khoản).

| Nhóm quyền (`res.groups`) | XML ID | Loại tài khoản | Phạm vi chính |
|---|---|---|---|
| **Admin kỹ thuật** | `tbu_base.group_tbu_sys_admin` | Internal (`base.group_system`) | Quản trị tham số hệ thống, cấu hình kỹ thuật và phân quyền |
| **Phòng Đào tạo** | `tbu_base.group_tbu_academic_office` | Internal (`base.group_user`) | Danh mục, CTĐT, hồ sơ SV/GV, lớp HP, sổ kết quả, đăng ký tín chỉ, điểm/bảng điểm |
| **Lãnh đạo Khoa** | `tbu_base.group_tbu_faculty_leader` | Internal (`base.group_user`) | Xem/phê duyệt nghiệp vụ trong phạm vi Khoa/Ngành trực thuộc |
| **Kế toán** | `tbu_base.group_tbu_accountant` | Internal (`base.group_user`) | Biểu giá tín chỉ, miễn giảm, lô sinh hóa đơn, theo dõi công nợ & thanh toán |
| **Giảng viên** | `tbu_base.group_tbu_lecturer` | Portal (`base.group_portal`) | Lịch giảng dạy, danh sách lớp và nhập/gửi điểm các lớp được phân công |
| **Sinh viên** | `tbu_base.group_tbu_student` | Portal (`base.group_portal`) | Đăng ký tín chỉ, thời khóa biểu, kết quả học tập, bảng điểm và công nợ cá nhân |

### 3.2. Các Tuyến Portal & Export Chính

Tất cả tuyến Portal đều yêu cầu xác thực (`auth='user'`), dùng `readonly=True` cho `GET`, `csrf=True` cho `POST`, và kiểm tra quyền sở hữu chống IDOR.

| Tuyến URL | Module | Vai trò | Chức năng |
|---|---|---|---|
| `/my/tbu` | `tbu_portal` | SV / GV | Tự động điều hướng về cổng tương ứng |
| `/my/tbu/student` | `tbu_portal` | Sinh viên | Trang chủ Cổng Sinh viên (`/my/tbu/student/<int:student_id>` cho quản trị/so khớp) |
| `/my/tbu/lecturer` | `tbu_portal` | Giảng viên | Trang chủ Cổng Giảng viên (`/my/tbu/lecturer/<int:lecturer_id>` cho quản trị/so khớp) |
| `/my/tbu/student/enrollment` | `tbu_enrollment` | Sinh viên | Đăng ký tín chỉ (kèm `POST .../register`, `.../drop`, `.../swap`) |
| `/my/tbu/student/schedule` | `tbu_enrollment` | Sinh viên | Thời khóa biểu cá nhân |
| `/my/tbu/lecturer/schedule` | `tbu_enrollment` | Giảng viên | Lịch giảng dạy (và `/my/tbu/lecturer/sections/<int:section_id>/students`) |
| `/my/tbu/student/grades` | `tbu_grading` | Sinh viên | Xem điểm, GPA/CPA & cảnh báo học vụ |
| `/my/tbu/student/transcript/pdf` · `/xlsx` | `tbu_grading` | Sinh viên | Xuất bảng điểm cá nhân PDF / XLSX |
| `/my/tbu/lecturer/grades` | `tbu_grading` | Giảng viên | Nhập & gửi bảng điểm lớp được phân công (`/<int:sheet_id>`, `.../save`, `.../submit`) |
| `/tbu/grading/student/<int:student_id>/transcript/<pdf|xlsx>` | `tbu_grading` | Internal | Xuất bảng điểm Backend (chặn public/portal) |
| `/my/tbu/student/finance` | `tbu_finance` | Sinh viên | Xem công nợ & học phí (chi tiết tại `.../invoice/<int:move_id>`) |

---

## 4. Lệnh Cài đặt, Nâng cấp & Kiểm thử

> **Quy tắc an toàn:** Mọi kiểm thử tự động chỉ chạy trên DB có tên bắt đầu bằng **`tbu_test_`**. Không đặt mật khẩu thật trong dòng lệnh hay tài liệu.

### 4.1. Cài mới hoặc Nâng cấp Đơn module (`scripts\run_test.ps1`)

```powershell
# Cài mới một module trên DB sạch
powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_base -Mode install -DbName tbu_test_db

# Nâng cấp một module trên DB đã tồn tại
powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module tbu_finance -Mode upgrade -DbName tbu_test_db
```

- Log kết quả lưu tự động tại `D:\coding\Odoo_20\docs\qa\last_run_<Module>.log`.
- Tiêu chí PASS: `test count > 0`, `0 failed, 0 error(s)`, `ExitCode: 0`.

### 4.2. Nâng cấp Đồng thời 10 Module & Hồi quy (`odoo-bin`)

```powershell
$Modules = "tbu_base,tbu_catalog,tbu_curriculum,tbu_people,tbu_records,tbu_scheduling,tbu_portal,tbu_enrollment,tbu_grading,tbu_finance"
$LogFile = "D:\coding\Odoo_20\docs\qa\last_run_p10_upgrade_all.log"

& "D:\coding\Odoo_20\python\python.exe" "D:\coding\Odoo_20\server\odoo-bin" `
    -c "D:\coding\Odoo_20\config\odoo_test.conf" `
    --addons-path "D:\coding\Odoo_20\server\odoo\addons,D:\coding\Odoo_20\custom_addons" `
    -d tbu_test_gate_r3_int `
    -u $Modules `
    --test-enable `
    --test-tags "/tbu_*" `
    --stop-after-init `
    --log-level=test 2>&1 |
    ForEach-Object { "$_" } |
    Tee-Object -FilePath $LogFile

Write-Host "ExitCode: $LASTEXITCODE"
```

- Tham chiếu kết quả nghiệm thu P10: `104 post-tests`, `0 failed, 0 error(s)`, `ExitCode: 0`.

### 4.3. Kiểm thử Chịu tải Đăng ký Tín chỉ (`load_test_enrollment.py`)

Chạy sau khi đã cài đủ `tbu_enrollment` trên DB test có tiền tố `tbu_test_`:

```powershell
D:\coding\Odoo_20\python\python.exe D:\coding\Odoo_20\tests\load\load_test_enrollment.py --db tbu_test_load --cleanup
```

- Các tham số tùy chọn: `--config`, `--students` (`60`), `--sections` (`12`), `--capacity` (`15`), `--workers` (`24`), `--rounds` (`3`), `--cleanup` (tự dọn dữ liệu benchmark sau hậu kiểm).
- Tiêu chí PASS: `GATE_R1_LOAD_AUDIT : PASS` (`0` oversell, `0` vượt tín chỉ, `0` trùng đăng ký, `0` trùng TKB, `0` deadlock, `0` lỗi ngoài dự kiến).

---

## 5. Quy trình Backup & Restore (PostgreSQL DB + Filestore)

Thực hiện trên **Windows PowerShell 5.1**. **Tuyệt đối không ghi cứng mật khẩu** vào script hay command history: sử dụng `$env:PGPASSWORD` trong phiên tạm thời và **xóa biến ngay sau khi hoàn tất**.

### 5.1. Thiết lập biến môi trường tạm thời

```powershell
$PgBin     = "D:\coding\Odoo_20\PostgreSQL\bin"
$DbHost    = "localhost"
$DbPort    = "5432"
$DbUser    = "<DB_USER>"
$SrcDb     = "tbu_test_source"          # Thay bằng tên DB nguồn cần backup
$DstDb     = "tbu_test_restore_drill"   # Thay bằng tên DB đích sạch (khi test dùng tiền tố tbu_test_)
$DataDir   = "D:\coding\Odoo_20\.local_data_dir"
$BackupDir = Join-Path $DataDir "backups\$(Get-Date -Format 'yyyyMMdd_HHmmss')"

New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null

# Nhập mật khẩu tương tác (không lưu plaintext trong lệnh/script)
$secPwd = Read-Host "Nhap mat khau PostgreSQL cho $DbUser" -AsSecureString
$env:PGPASSWORD = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPwd)
)
```

### 5.2. Backup (PostgreSQL Dump + Filestore ZIP)

```powershell
$DumpFile      = Join-Path $BackupDir "$SrcDb.dump"
$FilestoreSrc  = Join-Path $DataDir "filestore\$SrcDb"
$FilestoreZip  = Join-Path $BackupDir "${SrcDb}_filestore.zip"

# 1. Sao lưu DB định dạng custom (-Fc)
& "$PgBin\pg_dump.exe" -h $DbHost -p $DbPort -U $DbUser -Fc -f $DumpFile $SrcDb
if ($LASTEXITCODE -ne 0) { throw "pg_dump that bai (ExitCode=$LASTEXITCODE)" }

# 2. Sao lưu Filestore tương ứng
if (Test-Path -LiteralPath $FilestoreSrc) {
    Compress-Archive -Path (Join-Path $FilestoreSrc "*") -DestinationPath $FilestoreZip -Force
} else {
    Write-Warning "Khong tim thay filestore tai: $FilestoreSrc"
}
```

### 5.3. Restore (DB đích sạch + Filestore)

```powershell
$FilestoreDst = Join-Path $DataDir "filestore\$DstDb"

# 1. Tạo DB đích rỗng
& "$PgBin\createdb.exe" -h $DbHost -p $DbPort -U $DbUser $DstDb
if ($LASTEXITCODE -ne 0) { throw "createdb that bai (ExitCode=$LASTEXITCODE)" }

# 2. Khôi phục DB (loại bỏ owner/privileges cũ để tránh xung đột môi trường)
& "$PgBin\pg_restore.exe" -h $DbHost -p $DbPort -U $DbUser -d $DstDb --no-owner --no-privileges $DumpFile
if ($LASTEXITCODE -ne 0) { throw "pg_restore that bai (ExitCode=$LASTEXITCODE)" }

# 3. Giải nén Filestore vào đúng thư mục tên DB đích
New-Item -ItemType Directory -Path $FilestoreDst -Force | Out-Null
if (Test-Path -LiteralPath $FilestoreZip) {
    Expand-Archive -Path $FilestoreZip -DestinationPath $FilestoreDst -Force
}
```

### 5.4. Đối chiếu Parity (Nguồn vs Đích)

Kiểm tra nhanh 10 module `tbu_*` đã cài (`state = 'installed'`), số dòng các bảng cốt lõi và số file filestore khớp 100%:

```powershell
$ParitySql = @"
SELECT 'installed_tbu_modules' AS metric, count(*) FROM ir_module_module WHERE name LIKE 'tbu_%' AND state = 'installed'
UNION ALL SELECT 'res_users', count(*) FROM res_users
UNION ALL SELECT 'res_groups', count(*) FROM res_groups
UNION ALL SELECT 'ir_model_data', count(*) FROM ir_model_data
UNION ALL SELECT 'ir_attachment', count(*) FROM ir_attachment
UNION ALL SELECT 'ir_ui_view', count(*) FROM ir_ui_view
UNION ALL SELECT 'ir_ui_menu', count(*) FROM ir_ui_menu
UNION ALL SELECT 'tbu_system_parameter', count(*) FROM tbu_system_parameter
UNION ALL SELECT 'tbu_semester', count(*) FROM tbu_semester
UNION ALL SELECT 'tbu_course', count(*) FROM tbu_course
UNION ALL SELECT 'tbu_student', count(*) FROM tbu_student
ORDER BY 1;
"@

Write-Host "=== PARITY: $SrcDb ===" -ForegroundColor Cyan
& "$PgBin\psql.exe" -h $DbHost -p $DbPort -U $DbUser -d $SrcDb -c $ParitySql
Write-Host "=== PARITY: $DstDb ===" -ForegroundColor Cyan
& "$PgBin\psql.exe" -h $DbHost -p $DbPort -U $DbUser -d $DstDb -c $ParitySql

$SrcFiles = (Get-ChildItem -LiteralPath $FilestoreSrc -Recurse -File).Count
$DstFiles = (Get-ChildItem -LiteralPath $FilestoreDst -Recurse -File).Count
Write-Host "Filestore files: src=$SrcFiles | dst=$DstFiles | match=$($SrcFiles -eq $DstFiles)"
```

### 5.5. Kiểm thử Xác minh trên DB đã Khôi phục & Dọn biến môi trường

```powershell
# Xác minh Odoo khởi động, nâng cấp và pass test trên DB khôi phục (chỉ áp dụng DB tbu_test_*)
& "D:\coding\Odoo_20\python\python.exe" "D:\coding\Odoo_20\server\odoo-bin" `
    -c "D:\coding\Odoo_20\config\odoo_test.conf" `
    --addons-path "D:\coding\Odoo_20\server\odoo\addons,D:\coding\Odoo_20\custom_addons" `
    -d $DstDb `
    -u tbu_base,tbu_grading,tbu_finance `
    --test-enable `
    --test-tags "/tbu_base,/tbu_grading,/tbu_finance" `
    --stop-after-init `
    --log-level=test 2>&1 |
    ForEach-Object { "$_" } |
    Tee-Object -FilePath "D:\coding\Odoo_20\docs\qa\last_run_restore_verify.log"

# (Tùy chọn) Kiểm tra hồi quy load test trên DB khôi phục
D:\coding\Odoo_20\python\python.exe D:\coding\Odoo_20\tests\load\load_test_enrollment.py --db $DstDb --cleanup

# BẮT BUỘC: Xóa mật khẩu tạm khỏi phiên PowerShell sau khi hoàn tất
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
Clear-Variable secPwd -ErrorAction SilentlyContinue
```

> Trong diễn tập P10 (`tbu_test_gate_r3_int` -> `tbu_test_p10_restore`), toàn bộ 12 chỉ số parity đạt **`match=True`** (`10/10` module, `339/339` file filestore), Odoo verify đạt **`34/34`** (`0 failed, 0 error(s)`) và load test đạt **`GATE_R1_LOAD_AUDIT : PASS`** (`810` req, `0` vi phạm).

---

## 6. Checklist Ngắn Trước khi Triển khai / Nâng cấp

- [ ] Đã tách biệt DB kiểm thử có tiền tố **`tbu_test_*`**; không chạy `run_test.ps1` hoặc `load_test_enrollment.py` trên DB vận hành.
- [ ] Đã sao lưu đủ cặp **PostgreSQL dump (`.dump`) + Filestore (`.zip`)** vào thư mục ngoài Git (`.local_data_dir\backups\...`) trước khi nâng cấp.
- [ ] Đã kiểm tra `git status` — không lộ hoặc commit `config/odoo_test.conf`, `.env`, `*.dump`, `filestore/`, `.local_data_dir/`.
- [ ] Không chỉnh sửa bất kỳ file nào trong thư mục lõi chỉ đọc (`server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\`).
- [ ] Đã xóa biến `$env:PGPASSWORD` sau khi chạy `pg_dump` / `pg_restore` / `psql`.
- [ ] Đã chạy kiểm thử nâng cấp với **`test count > 0`**, **`0 failed, 0 error(s)`** và **`ExitCode: 0`** trước khi nghiệm thu.
- [ ] Đã đối chiếu phân quyền 6 nhóm (`Admin kỹ thuật`, `Phòng Đào tạo`, `Lãnh đạo Khoa`, `Kế toán`, `Giảng viên`, `Sinh viên`) — không gán chéo Internal và Portal.
