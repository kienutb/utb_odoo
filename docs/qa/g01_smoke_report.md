# Báo cáo Smoke Test Hạ tầng G01 (G01.2 & G01.4)

- **Ngày thực hiện:** 2026-12-18
- **Người thực hiện:** A4 (QA & Security/Concurrency Engineer)
- **Môi trường:** Windows, Odoo `20.0-20261217`, PostgreSQL `localhost:5432`, DB kiểm thử `tbu_test_smoke`
- **Script thực thi:** [`scripts/run_test.ps1`](file:///D:/coding/Odoo_20/scripts/run_test.ps1)
- **Log hiện tại:** [`docs/qa/last_run_base.log`](file:///D:/coding/Odoo_20/docs/qa/last_run_base.log) *(lưu log của lần chạy cuối `-Mode upgrade`; kết quả lần chạy `-Mode install` được trích xuất trực tiếp khi hoàn tất trước khi chạy `-Mode upgrade`)*

---

## 1. Tổng hợp kết quả thực thi

| Hạng mục | Lần 1: `-Mode install` | Lần 2: `-Mode upgrade` |
|---|---|---|
| **Lệnh chạy** | `powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module base -Mode install -DbName tbu_test_smoke` | `powershell -ExecutionPolicy Bypass -File "D:\coding\Odoo_20\scripts\run_test.ps1" -Module base -Mode upgrade -DbName tbu_test_smoke` |
| **DB kiểm thử** | `tbu_test_smoke` (khởi tạo mới thành công) | `tbu_test_smoke` (đã tồn tại từ lần 1) |
| **Thời lượng** | 2m 08s (`05:26:15` – `05:28:21`) | 48s (`05:28:48` – `05:29:34`) |
| **Kết nối PostgreSQL** | Thành công (`localhost:5432`, khởi tạo DB & nạp 16 modules) | Thành công (`localhost:5432`, cập nhật & nạp 16 modules) |
| **Thống kê test (`odoo.tests.result`)** | `1 failed, 12 error(s) of 765 tests when loading database 'tbu_test_smoke'` | `1 failed, 12 error(s) of 765 tests when loading database 'tbu_test_smoke'` |
| **Thống kê chi tiết (`odoo.tests.stats` / `server`)** | `base: 991 tests 36.07s`, `web: 6 tests 0.05s`, `289 post-tests in 71.57s` | `base: 991 tests 35.27s`, `web: 6 tests 0.12s`, `289 post-tests in 14.92s` |
| **ExitCode** | `1` | `1` |

---

## 2. Xác minh hạ tầng (G01.2 & G01.4)

1. **Kết nối PostgreSQL & khởi tạo DB `tbu_test_smoke`:** **PASS**
   - Odoo tạo bảng, nạp dữ liệu gốc của module `base` và hoàn tất `Modules loaded.` trên DB `tbu_test_smoke` ở cả 2 chế độ `-i` (`install`) và `-u` (`upgrade`).
2. **Test runner `scripts/run_test.ps1`:** **PASS**
   - Guard tiền tố `tbu_test_` hoạt động đúng, gộp log thành công ra `docs\qa\last_run_base.log`, lọc thống kê lỗi và trả về đúng `ExitCode`.
   - `test count > 0` được xác nhận rõ ràng (`765 tests` trong `odoo.tests.result`; `991 tests` ở `base` + `6 tests` ở `web` + `289 post-tests`).
3. **Lưu ý cấu hình `addons_path` khi chạy:**
   - Log ghi nhận 2 cảnh báo lúc khởi động:
     - `option addons_path, no such directory 'd:\coding\odoo_20\server\odoo\addons\custom_addons', skipped`
     - `option addons_path, invalid addons directory 'd:\coding\odoo_20\custom_addons', skipped` (do thư mục `D:\coding\Odoo_20\custom_addons` hiện mới chỉ có `.gitkeep`, chưa có module nào).

---

## 3. Phân tích 13 lỗi của core `base` trên môi trường Windows (`1 failed, 12 error(s)`)

Toàn bộ 13 lỗi xuất hiện giống hệt nhau ở cả `-Mode install` và `-Mode upgrade`, đều thuộc test suite lõi của Odoo `base` do đặc thù môi trường Windows và thiếu PDF engine (`wkhtmltopdf`), **không phải lỗi kết nối DB hay lỗi của `run_test.ps1`**:

### 3.1. Nhóm lỗi PDF Report (`10 error(s)`, `1 failed`) — Thiếu `wkhtmltopdf`
Kiểm tra `Get-Command wkhtmltopdf` trên PATH trả về không tìm thấy.
- **10 `ERROR`** với thông báo `odoo.exceptions.UserError: Unable to find the pdf engine on this system. The PDF can not be created.`:
  - `odoo.addons.base.tests.test_ir_actions_report.TestReports.test_report_reload_from_attachment`
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_format_A4`
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_format_landscape`
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_format_letter`
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_layout`
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_pdf_render_page_overflow`
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_report_pdf_page_break`
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_thead_tbody_repeat`
  - `odoo.addons.base.tests.test_ir_actions_report.TestAggregatePdfReports.test_aggregate_report_with_some_resources_reloaded_from_attachment`
  - `odoo.addons.base.tests.test_ir_actions_report.TestAggregatePdfReports.test_aggregate_report_with_some_resources_reloaded_from_attachment_with_multiple_page_report`
- **1 `FAIL`**:
  - `odoo.addons.base.tests.test_ir_actions_report.TestReportsRendering.test_report_specific_paperformat_args`: `AssertionError: Lists differ` — thiếu tham số `'--zoom', '1.0'` và `'--orientation', 'landscape'` trong danh sách tham số lệnh sinh ra.

### 3.2. Nhóm lỗi `ir.attachment` trên Windows (`2 error(s)`)
- `odoo.addons.base.tests.test_ir_attachment.TestPermissions.test_write_chmod_permission_error`:
  - `AttributeError: <module 'os' (frozen)> does not have the attribute 'fchmod'` (test patch `os.fchmod`, hàm chỉ tồn tại trên POSIX/Linux, không có trên Windows).
- `odoo.addons.base.tests.test_ir_attachment.TestIrAttachment.test_16_upload_stream_without_hardlink`:
  - `PermissionError: [Errno 13] Permission denied: 'd:\coding\odoo_20\.local_data_dir\filestore\tbu_test_smoke\upload\--1-hbfucz4g.part'` khi `guess_file_mimetype` mở file tạm đang bị giữ handle trên Windows.
- *(Thông tin bổ sung)* Trong log cũng xuất hiện các thông báo `INFO` của `ir_attachment` (`_file_gc could not move` / `could not unlink` với `PermissionError: [WinError 5] Access is denied`) trong `.local_data_dir\filestore\tbu_test_smoke\...`.

---

## 4. Kết luận & Khuyến nghị cho Gate G01

- **Hạ tầng DB + Test Runner (`scripts/run_test.ps1`):** Đã xác minh hoạt động bình thường trên cả `-Mode install` và `-Mode upgrade` với DB `tbu_test_smoke`, `test count > 0` (`765` tests trong `odoo.tests.result`, `991` `base` + `6` `web`).
- **Lưu ý đóng Gate G01:**
  - Nếu các module `tbu_*` sau này cần xuất báo cáo PDF QWeb (bảng điểm, phiếu thu học phí, danh sách lớp...), cần cài đặt `wkhtmltopdf` trên máy và cấu hình PATH trước khi nghiệm thu các test report PDF.
  - Khi chạy test cho các module `tbu_*` riêng bằng `--test-tags /<module>`, `run_test.ps1` sẽ chỉ chạy test của module đó (không chạy lại test core `base` gây nhiễu `ExitCode = 1`).
  - Cần kiểm tra lại `addons_path` để đảm bảo `D:\coding\Odoo_20\custom_addons` được Odoo nhận diện ngay khi A2 tạo module `tbu_*` đầu tiên (và cân nhắc loại bỏ đường dẫn không tồn tại `server\odoo\addons\custom_addons` nếu không dùng).
