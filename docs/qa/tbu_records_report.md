# Báo cáo QA P05 — Sổ kết quả học tập (`tbu_records`)

Odoo `20.0-20261217`, PostgreSQL cục bộ, cơ sở dữ liệu sạch `tbu_test_p05_r2`. Runner chuẩn ghi [nhật ký lượt cuối](last_run_tbu_records.log). Dữ liệu chạy thử nằm trong thư mục tạm Windows.

## Chạy độc lập

```powershell
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_records -Mode install -DbName tbu_test_p05_r2
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_records -Mode upgrade -DbName tbu_test_p05_r2
```

| Chế độ | DB | Số test `tbu_records` (`odoo.tests.stats`) | Tổng test Odoo (`odoo.tests.result`) | Thống kê Odoo | ExitCode | Kết quả |
|---|---|---|---:|---|---:|---|
| `install` (`-i`) | `tbu_test_p05_r2` | `tbu_records: 12 tests 1.50s 1938 queries` (kèm `web: 6 tests 0.02s 14 queries`) | `12` | `0 failed, 0 error(s) of 12 tests` | `0` | **PASS** |
| `upgrade` (`-u`) | `tbu_test_p05_r2` | `tbu_records: 12 tests 1.41s 1935 queries` | `10` | `0 failed, 0 error(s) of 10 tests` | `0` | **PASS** |

*(Ghi chú lịch sử: Ở phiên trước trên `tbu_test_p05`, lượt `install` lần đầu dừng tại fixture `res.partner` của Portal (`0 failed, 1 error(s)`, ExitCode `1`) trước khi sửa fixture và PASS `upgrade`; lượt kiểm chứng lại trên DB sạch `tbu_test_p05_r2` đã xác nhận PASS cả `install` lẫn `upgrade`. Log có `PermissionError: [WinError 5]` từ `_gc_file_store_unsafe` của `ir.attachment` khi dọn filestore tạm trên Windows, nằm ngoài kết quả test Odoo.)*

## Ma trận ca kiểm thử

| Mã | Nội dung | Install (`tbu_test_p05_r2`) | Upgrade (`tbu_test_p05_r2`) |
|---|---|---|---|
| TC-REC-01 | CRUD, chỉ mục duy nhất, biên điểm và phân biệt điểm trống với 0 | PASS | PASS |
| TC-REC-02 | Công bố, bất biến và nhật ký hủy | PASS | PASS |
| TC-REC-03 | Giữ nguyên tín chỉ đã ghi nhận khi danh mục thay đổi | PASS | PASS |
| TC-REC-04 | API công bố, chuỗi điều chỉnh và lần học mới | PASS | PASS |
| TC-REC-05 | CSV chạy thử, đối soát mã có dấu gạch dưới, dữ liệu lịch sử | PASS | PASS |
| TC-REC-06 | CSV ghi nguyên tử và chặn trùng bản chính thức | PASS | PASS |
| TC-REC-07 | Tiên quyết, học trước, song hành và hiệu lực tương đương | PASS | PASS |
| TC-REC-08 | API Portal chính chủ, nhãn và quyền đọc danh mục | PASS | PASS |
| TC-REC-09 | Tám hồ sơ quyền, phân vùng theo sinh viên và Khoa | PASS | PASS |
| TC-REC-10 | Tải view Odoo 20 và ẩn menu với Kế toán | PASS | PASS |

## Kiểm thử tích hợp R1 (7 modules)

- DB sạch: `tbu_test_r1_p05_p06_p07a_int`, cài đồng thời `tbu_records,tbu_scheduling,tbu_portal`, `--test-tags "/tbu_base,/tbu_catalog,/tbu_curriculum,/tbu_people,/tbu_records,/tbu_scheduling,/tbu_portal"`.
- Log: [last_run_r1_p05_p06_p07a_int.log](last_run_r1_p05_p06_p07a_int.log)
- Thống kê `tbu_records`: `tbu_records: 12 tests 1.82s 1929 queries`
- Kết quả toàn tuyến: `0 failed, 0 error(s) of 68 tests when loading database 'tbu_test_r1_p05_p06_p07a_int'`, `ExitCode: 0` (**PASS**).

## Ghi chú triển khai

`credits_snapshot` bị chặn nếu người gọi truyền tường minh giá trị không dương, theo tiêu chí TC-REC-01. Khi không truyền tín chỉ, hệ thống lấy tín chỉ từ học phần.

Portal kiểm tra quyền sổ kết quả và chính chủ hồ sơ trước khi tra cứu quy tắc học phần, học kỳ và cờ quy chế. Các truy vấn sổ kết quả dùng quyền của người gọi và API trả recordset học phần trong cùng môi trường quyền.
