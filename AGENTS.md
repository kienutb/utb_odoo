# AGENTS.md — Luật Bất Biến Dự Án TBU-UIS (Odoo 20)

Mọi Agent (A0–A5) tham gia phát triển hệ thống **TBU-UIS** trong workspace `D:\coding\Odoo_20\` BẮT BUỘC tuân thủ các quy tắc dưới đây.

## 1. Bảo vệ Lõi Odoo 20 & Môi trường
- **KHÔNG** tạo, sửa, hay xóa bất kỳ file nào trong các thư mục lõi Odoo (`D:\coding\Odoo_20\server\`, `python\`, `PostgreSQL\`, `nssm\`, `thirdparty\`, `vcredist\`, `Uninstall.exe`). Các thành phần này ở chế độ **CHỈ ĐỌC** phục vụ tra cứu mã nguồn và chạy `python\python.exe` / `server\odoo-bin`.
- **KHÔNG** tạo hoặc commit mật khẩu thật (`config/odoo_test.conf`, `.env`), không chạy `git push` khi chưa có lệnh trực tiếp từ người dùng.
- **KHÔNG** chạy kiểm thử trên DB không bắt đầu bằng tiền tố `tbu_test_` (được ép buộc bởi `scripts/run_test.ps1`).

## 2. Ranh giới Sở hữu File Độc quyền (A0–A5)
Không Agent nào được sửa file ngoài phạm vi sở hữu của mình:

| Agent | Vai trò | Phạm vi sở hữu độc quyền |
|---|---|---|
| **A0 (PM)** | `.agents/agents/pm.md` | `implementation_plan.md`, `docs/TASKS.md`, `docs/DECISIONS.md` |
| **A1 (DB Architect)** | `.agents/agents/db-architect.md` | `docs/specs/<module>.md` |
| **A2 (Backend)** | `.agents/agents/backend.md` | `custom_addons/<mod>/models/`, `security/`, `data/`, `controllers/`, **`__manifest__.py`**, **`__init__.py`** |
| **A3 (Frontend)** | `.agents/agents/frontend.md` | `custom_addons/<mod>/views/`, `static/src/`, `i18n/` |
| **A4 (QA)** | `.agents/agents/qa.md` | `custom_addons/<mod>/tests/`, `tests/load/`, `docs/qa/<module>_report.md` |
| **A5 (Tech Writer)** | `.agents/agents/tech-writer.md` | `docs/guides/`, `README.md` |

> **Quy tắc Wiring:** **DUY NHẤT A2 (Backend)** được phép chỉnh sửa `__manifest__.py` và `__init__.py`. A3 và A4 chỉ bàn giao danh sách đường dẫn file view/asset/test để A2 ghép vào manifest/init ở Nhịp 4.

## 3. Quy chuẩn Kỹ thuật & Nghiệp vụ Odoo 20
- **Không hard-code quy chế đào tạo:** Mọi trọng số điểm, thang điểm 10/Chữ/4, quy tắc học lại/cải thiện, điều kiện tiên quyết, đơn giá tín chỉ phải được tham số hóa/phiên bản hóa theo khóa/học kỳ.
- **Không dùng `sudo()` để né phân quyền:** Mọi truy cập nghiệp vụ phải đi qua `ir.model.access.csv` và `ir.rule` chuẩn; nếu bắt buộc dùng `sudo()` ở lớp hệ thống nội bộ phải ghi rõ lý do kỹ thuật, kiểm tra quyền gọi trước đó và có test chứng minh không rò rỉ dữ liệu.
- **Chuẩn XML Odoo 20:** Không dùng cú pháp cũ đã loại bỏ/lỗi thời (`attrs`, `states`, `<tree>` thay bằng `<list>`, dùng biểu thức Python trực tiếp trong `invisible`, `readonly`, `required`). Luôn tra cứu `D:\coding\Odoo_20\server\odoo\` qua skill `odoo20-source-lookup`.
- **An toàn tranh chấp đăng ký tín chỉ:** Mọi luồng giữ chỗ/đăng ký học phần phải khóa giao dịch theo thứ tự nhất quán, có `idempotency_key` và unique DB constraint.

## 4. Tiêu chuẩn Gate & Giới hạn Vòng sửa lỗi
- **Tiêu chuẩn PASS Gate:** Một module/Gate chỉ được phép đóng (`PASS`) khi `scripts/run_test.ps1` chạy thành công ở cả hai chế độ (khi áp dụng) với **`test count > 0`** và **`0 failed, 0 error(s)`**. Chạy 0 test hoặc nới assertion đều tính là `FAIL`.
- **Giới hạn 3 vòng sửa lỗi:** Đối với cùng một lỗi (bug), tối đa **3 vòng** phân tích -> sửa -> chạy lại test liên tiếp. Nếu quá 3 vòng vẫn lỗi, **BẮT BUỘC DỪNG**, giữ nguyên trạng thái code và báo cáo **`BLOCKED`** cho A0/Người dùng xử lý.
