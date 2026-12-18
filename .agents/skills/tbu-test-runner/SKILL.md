---
name: tbu-test-runner
description: Quy trình thực thi scripts/run_test.ps1 trên Windows cho chế độ install và upgrade, kiểm tra test count > 0, phân tích log và giới hạn 3 vòng sửa lỗi.
---

# TBU Test Runner

## Trigger
Sử dụng ở Nhịp 4 (A4 chạy kiểm thử nghiệm thu module, A0 kiểm tra kết quả đóng Gate) hoặc khi tái kiểm thử sau khi sửa lỗi.

## Quy trình kiểm tra
1. **Điều kiện tiên quyết:**
   - File `D:\coding\Odoo_20\config\odoo_test.conf` đã được cấu hình local (chưa tồn tại -> báo người dùng copy từ `odoo_test.conf.example`, không tự tạo mật khẩu).
   - Tên DB kiểm thử BẮT BUỘC bắt đầu bằng `tbu_test_` (ví dụ `tbu_test_db` hoặc `tbu_test_r1`).
2. **Thực thi 2 chế độ bắt buộc:**
   - **Chế độ 1 — Cài mới trên DB sạch (`install`):**
     ```powershell
     powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module <module> -Mode install -DbName tbu_test_db
     ```
   - **Chế độ 2 — Nâng cấp trên DB đã cài (`upgrade`):**
     ```powershell
     powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module <module> -Mode upgrade -DbName tbu_test_db
     ```
3. **Thẩm định Log (`docs\qa\last_run_<module>.log`):**
   - Kiểm tra dòng kết quả kiểm thử của Odoo:
     - Phải có **`test count > 0`** (ví dụ: `Ran 12 tests in ...`). Nếu `0 tests` -> **FAIL Gate ngay lập tức** (thường do quên import trong `tests/__init__.py` hoặc sai `--test-tags`).
     - Phải đạt **`0 failed, 0 error(s)`** và `ExitCode == 0`.
   - Quét log tìm `ParseError`, `AssertionError`, `ValidationError` ngoài dự kiến, `Traceback`, `ERROR`, `CRITICAL`.
4. **Quy tắc vòng lặp sửa lỗi (Tối đa 3 vòng):**
   - Nếu FAIL: A4 ghi Bug Report vào `docs/qa/<module>_report.md` (kèm trích đoạn log lỗi), chuyển đúng owner (A2 hoặc A3) sửa -> A4 chạy lại `run_test.ps1`.
   - Đếm số vòng liên tiếp cho **cùng 1 bug** (Vòng 1 -> Vòng 2 -> Vòng 3).

## Tiêu chuẩn đầu ra
- Báo cáo `docs/qa/<module>_report.md` ghi rõ lệnh đã chạy, chế độ (`install` và `upgrade`), tên DB `tbu_test_*`, `test count`, thời gian chạy, kết quả `PASS`/`FAIL` và bằng chứng trích xuất từ `docs\qa\last_run_<module>.log`.

## Stop conditions
- **DỪNG VÀ BÁO `BLOCKED`** ngay lập tức nếu cùng một bug vẫn thất bại sau **3 vòng sửa lỗi liên tiếp**. Không tự ý sửa sang vòng 4, không nới lỏng assertion, không skip test.
- **DỪNG** nếu `$DbName` không bắt đầu bằng `tbu_test_` hoặc `test count == 0`.
