# Báo cáo QA P07a · Cổng Sinh viên và Giảng viên TBU-UIS (`tbu_portal`)

- Module `tbu_portal`, Odoo Community `20.0-20261217`
- DB sạch `tbu_test_p07a_r1`, PostgreSQL cục bộ
- Filestore và session kiểm thử nằm dưới thư mục tạm Windows. Runner chuẩn ghi [last_run_tbu_portal.log](last_run_tbu_portal.log).

## Lệnh kiểm thử độc lập

```powershell
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_portal -Mode install -DbName tbu_test_p07a_r1
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_portal -Mode upgrade -DbName tbu_test_p07a_r1
```

| Lượt chạy | DB | Thống kê `tbu_portal` (`odoo.tests.stats`) | Tổng test Odoo (`odoo.tests.result`) | Lỗi | ExitCode | Kết quả |
|---|---|---|---:|---|---:|---|
| `install` (`-i`) | `tbu_test_p07a_r1` | `tbu_portal: 10 tests 2.34s 1108 queries` (kèm `web: 6 tests 0.02s 14 queries`) | `10` | `0 failed, 0 error(s)` | `0` | **PASS** |
| `upgrade` (`-u`) | `tbu_test_p07a_r1` | `tbu_portal: 10 tests 2.32s 1108 queries` | `8` | `0 failed, 0 error(s)` | `0` | **PASS** |

*(Ghi chú lịch sử: Ở phiên trước trên `tbu_test_p07a`, lượt `install` lần đầu dừng tại fixture `tbu.student.partner_id` trước khi sửa fixture và PASS `upgrade`; lượt chạy mới trên DB sạch `tbu_test_p07a_r1` đã xác nhận PASS toàn bộ cả `install` và `upgrade`.)*

## Ma trận ca kiểm thử

| Ca | Kiểm chứng | Install (`tbu_test_p07a_r1`) | Upgrade (`tbu_test_p07a_r1`) |
|---|---|---|---|
| TC-PRT-01 | 5 URL Portal chuyển đến đăng nhập đối với khách ẩn danh | PASS | PASS |
| TC-PRT-02 | Tài khoản Portal thường và Internal bị từ chối truy cập, trang chủ không hiện card TBU-UIS | PASS | PASS |
| TC-PRT-03 | Sinh viên thấy card, chuyển hướng và hồ sơ của mình với thông tin tổ chức an toàn, CCCD được che | PASS | PASS |
| TC-PRT-04 | Đường dẫn tới hồ sơ khác bị từ chối, query không đổi hồ sơ, URL sai kiểu trả 404 | PASS | PASS |
| TC-PRT-05 | Giảng viên thấy card, chuyển hướng và hồ sơ công tác của mình | PASS | PASS |
| TC-PRT-06 | Hồ sơ Giảng viên được cô lập và hai vai trò không đọc chéo | PASS | PASS |
| TC-PRT-07 | Tài khoản thiếu hồ sơ hoặc có hồ sơ không hoạt động bị từ chối | PASS | PASS |
| TC-PRT-08 | Từ chối POST, xác nhận CSRF trên route chuẩn và kiểm tra đủ DOM hook | PASS | PASS |

## Kiểm thử tích hợp R1 (7 modules)

- DB sạch: `tbu_test_r1_p05_p06_p07a_int`, cài đồng thời `tbu_records,tbu_scheduling,tbu_portal`, `--test-tags "/tbu_base,/tbu_catalog,/tbu_curriculum,/tbu_people,/tbu_records,/tbu_scheduling,/tbu_portal"`.
- Log: [last_run_r1_p05_p06_p07a_int.log](last_run_r1_p05_p06_p07a_int.log)
- Thống kê `tbu_portal`: `tbu_portal: 10 tests 2.30s 1108 queries`
- Kết quả toàn tuyến: `0 failed, 0 error(s) of 68 tests when loading database 'tbu_test_r1_p05_p06_p07a_int'`, `ExitCode: 0` (**PASS**).

## Ghi chú

- Controller gắn lại người dùng phiên vào môi trường request trước khi gọi helper định danh, vì accessor `Environment.user` của Odoo trả recordset ở chế độ superuser. Hồ sơ được tra theo quyền ORM của người dùng phiên.
- Log ghi nhận `WinError 5` khi lõi Odoo dọn một tệp filestore tạm trên Windows. Lượt upgrade kết thúc exit `0`.
- Kiểm thử tích hợp cùng P05/P06 và các module nền do Integrator thực hiện sau khi các lượt kiểm thử độc lập đạt PASS.
