---
name: tbu-addon-scaffold
description: Quy chuẩn khởi tạo và cấu trúc module tbu_* trong custom_addons/ theo chuẩn Odoo 20 và phân quyền sở hữu file A2/A3/A4.
---

# TBU Addon Scaffold

## Trigger
Sử dụng khi bắt đầu Nhịp 2 (A2 khởi tạo cấu trúc `custom_addons/<module>/`) hoặc Nhịp 4 (A2 cập nhật wiring `__manifest__.py` và `__init__.py`).

## Quy trình kiểm tra
1. **Cấu trúc thư mục chuẩn của `custom_addons/tbu_<name>/`:**
   - `__init__.py`, `__manifest__.py` (chỉ A2 sửa)
   - `models/__init__.py`, `models/<model>.py` (A2)
   - `security/ir.access.csv`, `security/<module>_security.xml` (A2)
   - `data/<module>_data.xml` (A2 — chỉ chứa dữ liệu cấu hình/tham số chuẩn, tách biệt hoàn toàn khỏi `demo`)
   - `controllers/__init__.py`, `controllers/main.py` (A2, nếu có route)
   - `views/<model>_views.xml`, `views/<module>_menus.xml` (A3)
   - `static/src/` (A3, nếu có OWL/CSS/JS)
   - `i18n/vi.po` (A3, nếu cần)
   - `tests/__init__.py` (A2 wiring), `tests/test_*.py` (A4)
2. **Thứ tự nạp trong `__manifest__.py`:**
   - `depends`: chỉ khai báo phụ thuộc đúng theo DAG trong `implementation_plan.md` (không vòng lặp).
   - `data`: luôn nạp theo thứ tự **1. `security/*.xml` -> 2. `security/ir.access.csv` -> 3. `data/*.xml` -> 4. `views/*.xml` -> 5. `views/*_menus.xml`**.
   - `demo`: tách riêng vào khóa `'demo': [...]`, không trộn dữ liệu giả vào `'data'`.
   - `license`: `'LGPL-3'` (hoặc thống nhất trong dự án), `application`: `True` với module nghiệp vụ chính hoặc `False` với module nền.
3. **Quy ước Model Python:**
   - Mọi model đều có `_name = "tbu.<domain>.<entity>"`, `_description` rõ ràng.
   - Mọi quan hệ `Many2one` bắt buộc xác định rõ `ondelete` (`restrict`, `cascade` hoặc `set null` phù hợp spec; dữ liệu giao dịch/lịch sử ưu tiên `restrict`).
   - Định nghĩa constraint ở mức DB theo chuẩn Odoo 20.0 (`models.Constraint`, `models.Index`, `models.UniqueIndex` từ `server/odoo/orm/table_objects.py`) cho các khóa nghiệp vụ.

## Tiêu chuẩn đầu ra
- Module cài đặt sạch trên DB mới (`-Mode install`) và nâng cấp không lỗi trên DB cũ (`-Mode upgrade`) qua `scripts/run_test.ps1`.
- Không có file nào của A3/A4 bị bỏ sót ngoài `__manifest__.py` hoặc `tests/__init__.py`.

## Stop conditions
- **DỪNG** nếu phát hiện A3 hoặc A4 tự ý chỉnh sửa `__manifest__.py` hoặc `__init__.py`.
- **DỪNG** nếu `depends` tạo ra chu trình phụ thuộc hoặc vi phạm thứ tự DAG trong `implementation_plan.md`.
