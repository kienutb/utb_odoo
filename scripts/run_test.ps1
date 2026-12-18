<#
.SYNOPSIS
    Chạy kiểm thử tự động cho module TBU-UIS trên Odoo 20 (Windows PowerShell 5.1).
.DESCRIPTION
    Bắt buộc tên DB kiểm thử phải bắt đầu bằng "tbu_test_".
    Ghi toàn bộ log ra docs\qa\last_run_<Module>.log, lọc tóm tắt số test và số lỗi, trả về đúng $LASTEXITCODE.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Module,

    [ValidateSet("install", "upgrade")]
    [string]$Mode = "install",

    [string]$DbName = "tbu_test_db",

    [string]$ConfigPath = "D:\coding\Odoo_20\config\odoo_test.conf",

    [string]$CustomAddonsPath = ""
)

# 1. Cơ chế an toàn bắt buộc: chống chạy nhầm DB thật
if ([string]::IsNullOrWhiteSpace($DbName) -or ($DbName -notmatch '^tbu_test_.+')) {
    Write-Host "[BLOCKED] Tên DB '$DbName' KHÔNG hợp lệ! Tên DB kiểm thử BẮT BUỘC phải bắt đầu bằng 'tbu_test_' (ví dụ: tbu_test_db)." -ForegroundColor Red
    exit 1
}

# 2. Đường dẫn cố định của lõi Odoo 20 (CHỈ ĐỌC) và thư mục làm việc hiện tại (hỗ trợ worktree)
$PythonExe  = "D:\coding\Odoo_20\python\python.exe"
$OdooBin    = "D:\coding\Odoo_20\server\odoo-bin"
$CoreAddons = "D:\coding\Odoo_20\server\odoo\addons"
$RepoRoot   = Split-Path -Parent $PSScriptRoot
$QaDir      = Join-Path $RepoRoot "docs\qa"
$LogFile    = Join-Path $QaDir ("last_run_" + $Module + ".log")
if ([string]::IsNullOrWhiteSpace($CustomAddonsPath)) {
    $CustomAddonsPath = Join-Path $RepoRoot "custom_addons"
}
$AddonsPath = "$CoreAddons,$CustomAddonsPath"

if (-not (Test-Path -LiteralPath $PythonExe)) {
    Write-Host "[ERROR] Không tìm thấy Python tại: $PythonExe" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path -LiteralPath $OdooBin)) {
    Write-Host "[ERROR] Không tìm thấy odoo-bin tại: $OdooBin" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path -LiteralPath $ConfigPath)) {
    Write-Host "[ERROR] Không tìm thấy file cấu hình: $ConfigPath" -ForegroundColor Red
    Write-Host "Hãy copy D:\coding\Odoo_20\config\odoo_test.conf.example thành $ConfigPath và điền thông số local." -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path -LiteralPath $QaDir)) {
    New-Item -ItemType Directory -Path $QaDir -Force | Out-Null
}

$ModeFlag = if ($Mode -eq "install") { "-i" } else { "-u" }
$TestTag  = "/$Module"

Write-Host "=== TBU-UIS TEST RUNNER ===" -ForegroundColor Cyan
Write-Host "Module : $Module"
Write-Host "Mode   : $Mode ($ModeFlag)"
Write-Host "DB     : $DbName"
Write-Host "Config : $ConfigPath"
Write-Host "Addons : $AddonsPath"
Write-Host "Log    : $LogFile"
Write-Host "===========================" -ForegroundColor Cyan

# 3. Thực thi Odoo test (Odoo ghi log ra stderr nên đặt Continue để không ngắt PowerShell khi gộp 2>&1)
$prevPref = $ErrorActionPreference
$ErrorActionPreference = "Continue"

& $PythonExe $OdooBin `
    -c $ConfigPath `
    --addons-path $AddonsPath `
    -d $DbName `
    $ModeFlag $Module `
    --test-enable `
    --test-tags $TestTag `
    --stop-after-init `
    --log-level=test 2>&1 |
    ForEach-Object { "$_" } |
    Tee-Object -FilePath $LogFile

$exitCode = $LASTEXITCODE
$ErrorActionPreference = $prevPref

# 4. Đọc log và tóm tắt kết quả
Write-Host ""
Write-Host "=== TÓM TẮT KẾT QUẢ ($Module - $Mode) ===" -ForegroundColor Cyan

if (Test-Path -LiteralPath $LogFile) {
    $lines = Get-Content -LiteralPath $LogFile -Encoding UTF8

    $resultLines = $lines | Where-Object {
        $_ -match 'odoo\.tests\.result' -or
        $_ -match '\bRan \d+ test' -or
        $_ -match '\d+\s+tests?,\s*\d+\s+failed' -or
        $_ -match '0 failed,\s*0 error\(s\)' -or
        $_ -match '\bfailed\b.*\berror\(s\)'
    }

    $errorLines = $lines | Where-Object {
        $_ -match 'ParseError' -or
        $_ -match 'AssertionError' -or
        $_ -match '\b(ERROR|CRITICAL)\b' -or
        $_ -match 'FAIL:' -or
        $_ -match 'ERROR:'
    }

    if ($resultLines) {
        Write-Host "Thống kê test từ Odoo:" -ForegroundColor White
        $resultLines | ForEach-Object { Write-Host "  $_" }
    } else {
        Write-Host "[CẢNH BÁO] Không tìm thấy dòng thống kê kết quả test trong log (nguy cơ test count = 0)." -ForegroundColor Yellow
    }

    if ($errorLines) {
        Write-Host "Các dòng lỗi phát hiện ($($errorLines.Count) dòng, hiển thị tối đa 25 dòng đầu):" -ForegroundColor Red
        $errorLines | Select-Object -First 25 | ForEach-Object { Write-Host "  $_" -ForegroundColor Red }
    } else {
        Write-Host "Không phát hiện dòng ParseError / AssertionError / ERROR / CRITICAL." -ForegroundColor Green
    }
} else {
    Write-Host "[ERROR] Không tạo được file log: $LogFile" -ForegroundColor Red
}

Write-Host "ExitCode: $exitCode" -ForegroundColor $(if ($exitCode -eq 0) { "Green" } else { "Red" })
exit $exitCode
