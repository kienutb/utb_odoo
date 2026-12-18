---
name: odoo20-source-lookup
description: Tra cứu trực tiếp API, ORM, XML view, OWL và test pattern trong D:\coding\Odoo_20\server\odoo\ (chế độ CHỈ ĐỌC) trước khi thiết kế hoặc viết code.
---

# Odoo 20 Source Lookup

## Trigger
Sử dụng **trước khi** viết `docs/specs/<module>.md`, Python ORM (`models/`), XML views (`views/`), OWL (`static/src/`), controllers hoặc test (`tests/`) bất cứ khi nào cần xác nhận API hoặc cú pháp thực tế trên bản Odoo 20 đang cài.

## Quy trình kiểm tra
1. **Xác nhận phiên bản & lõi ORM (`D:\coding\Odoo_20\server\odoo\`):**
   - Kiểm tra `release.py` để nắm phiên bản chính xác.
   - Tra cứu `orm\` (`models.py`, `fields.py`, `api.py`, `decorators.py`) hoặc `models.py`, `fields.py` ở cấp `odoo\` để kiểm tra chữ ký hàm, `models.Constraint` / `_sql_constraints`, `@api.constrains`, `ondelete`, `Command`.
2. **Tra cứu chuẩn XML View (`import_xml.rng` & `addons\`):**
   - Kiểm tra `D:\coding\Odoo_20\server\odoo\import_xml.rng` và các view mẫu trong `addons\base\views\` hoặc `addons\portal\views\`.
   - Xác nhận thẻ danh sách là `<list>` (không dùng `<tree>`).
   - Xác nhận dùng biểu thức Python trực tiếp cho `invisible`, `readonly`, `required`, `column_invisible` (tuyệt đối không dùng `attrs="..."` hoặc `states="..."`).
3. **Tra cứu HTTP/Portal & OWL:**
   - Kiểm tra `odoo\http.py` và `addons\portal\controllers\portal.py` cho chuẩn `@http.route`, `auth='user'`/`'public'`, `_document_check_access`, CSRF.
   - Kiểm tra `addons\web\static\src\` cho OWL hooks/components chuẩn Odoo 20.
4. **Tra cứu Test Pattern:**
   - Kiểm tra `odoo\tests\common.py` (`TransactionCase`, `HttpCase`, `@tagged`, `users`, `Form`).

## Tiêu chuẩn đầu ra
- Mọi tên class, decorator, thuộc tính XML, phương thức kế thừa (`portal`, `mail.thread`, `res.users`) đều đối chiếu đúng với file thực tế trong `D:\coding\Odoo_20\server\odoo\`.
- Trích dẫn đường dẫn file tham chiếu khi thiết kế spec (A1) hoặc giải quyết lỗi API (A2/A3/A4).

## Stop conditions
- **DỪNG NGAY** nếu có bất kỳ thao tác nào định ghi/sửa/xóa file trong các thư mục lõi Odoo (`D:\coding\Odoo_20\server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\`).
- **DỪNG VÀ BÁO A0** nếu một module lõi mà spec phụ thuộc không tồn tại trong `D:\coding\Odoo_20\server\odoo\addons\`.
