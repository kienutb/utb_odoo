# Báo cáo QA P09 — Biểu phí Phiên bản hóa, Miễn giảm, Hóa đơn `account.move`, Điều chỉnh Rút/Đổi lớp & Portal Công nợ (`tbu_finance` — Gate R3)

- **Môi trường:** Odoo `20.0-20261217` (Community Edition), Python `3.12.3`, PostgreSQL `16.14` cục bộ trên Windows.
- **Phạm vi & DAG:** `P09 (tbu_finance)` phụ thuộc `tbu_enrollment` và `account` (Odoo 20 Core), **không** phụ thuộc `tbu_grading` (đảm bảo cô lập một chiều giữa phân hệ Tài chính/Học phí và Khảo thí/Điểm, không dùng `l10n_*`).
- **Nhật ký kiểm thử:** [last_run_tbu_finance.log](last_run_tbu_finance.log) (lượt độc lập `install` + `upgrade`) và [last_run_gate_r3_int.log](last_run_gate_r3_int.log) (tích hợp 10 module Gate R3).

---

## 1. Chạy độc lập trên DB sạch `tbu_test_p09_r3` (`install` & `upgrade`)

```powershell
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_finance -Mode install -DbName tbu_test_p09_r3
powershell -ExecutionPolicy Bypass -File D:\coding\Odoo_20\scripts\run_test.ps1 -Module tbu_finance -Mode upgrade -DbName tbu_test_p09_r3
```

| Lượt / Chế độ | DB | Thống kê `tbu_finance` (`odoo.tests.stats`) | Tổng test Odoo (`odoo.tests.result`) | Kết quả Odoo | Thời gian | ExitCode | Trạng thái |
|---|---|---|---|---|---|---:|---|
| Lượt 1 — `install` (`-i`) | `tbu_test_p09_r3` | `tbu_finance: 23 tests 10.69s 9902 queries` *(kèm `web: 6 tests 0.03s 16 queries`)* | `15` (`55.06s, 10441 queries`) | `0 failed, 0 error(s) of 15 tests` | `1m45s` | `0` | **PASS** |
| Lượt 2 — `upgrade` (`-u`) | `tbu_test_p09_r3` | `tbu_finance: 23 tests 10.37s 9914 queries` | `13` (`12.30s, 10239 queries`) | `0 failed, 0 error(s) of 13 tests` | `19s` | `0` | **PASS** |

*(Ghi chú môi trường Windows: Log có thông báo `PermissionError: [WinError 5]` ở mức `INFO` từ `_gc_file_store_unsafe` của `ir.attachment` khi dọn filestore tạm, nằm ngoài phạm vi module và kết quả Odoo đạt `0 failed, 0 error(s)` với `ExitCode: 0` ở cả hai chế độ.)*

---

## 2. Ma trận ca kiểm thử bắt buộc (`TC-FIN-01` .. `TC-FIN-12`)

| Mã TC | Nội dung kiểm thử | Minh chứng thực thi trong `custom_addons/tbu_finance/tests/` | Install (`tbu_test_p09_r3`) | Upgrade (`tbu_test_p09_r3`) |
|---|---|---|---|---|
| `TC-FIN-01` | Biểu giá phiên bản hóa & `resolve_fee_schedule` theo độ khớp (`Khóa+Ngành > Ngành > Khóa > Hình thức/Trình độ > Mặc định`), loại trừ `draft`/`archived`/hết hạn/khác kỳ, không khớp → `ValidationError` (0 hard-code) | `test_tbu_finance_schedule_exemption.py` (`test_01_fee_schedule_versioning_and_specificity_resolution`) | PASS | PASS |
| `TC-FIN-02` | `UniqueIndex` mã không phân biệt hoa/thường, các PG `CHECK` constraint (`unit_price > 0`, hệ số `> 0`, khoảng ngày hiệu lực, `%` `(0,100]`, `fixed_amount > 0`, trần `>= 0`), bất biến sau kích hoạt/duyệt & cấm hủy miễn giảm đã áp vào công nợ | `test_tbu_finance_schedule_exemption.py` (`test_02_db_constraints_and_immutability`) | PASS | PASS |
| `TC-FIN-03` | Toán học `Decimal` (`ROUND_HALF_UP`) trên `VND` (0 lẻ) & `USD` (2 lẻ), học lần đầu / học lại (`1.25`) / cải thiện (`1.15`), miễn giảm `33.33%` có trần `max_discount_amount`, `fixed_amount = 500,000` trừ dần qua nhiều môn (`300k` + `200k`), không cộng dồn, `account.move.amount_total == sum(charge.net_amount)` | `test_tbu_finance_schedule_exemption.py` (`test_03_decimal_rounding_multipliers_and_exemption_caps`) & `test_tbu_finance_billing_idempotency.py` (`test_03_invoice_amount_matches_decimal_sum_across_enrollment_types`) | PASS | PASS |
| `TC-FIN-04` | Sinh hóa đơn hàng loạt, idempotency 100% khi chạy lặp lại 3 lần trên cùng batch và trên `batch_2` cùng học kỳ (0 trùng `charge`/`account.move`/`account.move.line`), DB `UniqueIndex` `charge_key`, vòng đời & bất biến `tbu.tuition.billing.batch` | `test_tbu_finance_billing_idempotency.py` (`test_04_billing_idempotency_unique_charge_key_and_batch_lifecycle`) | PASS | PASS |
| `TC-FIN-05` | Rút học phần khi hóa đơn đang `draft`: gỡ dòng khỏi hóa đơn nháp (`2,500,000 → 1,500,000`), hủy charge sang `cancelled`, 0 sinh `out_refund`; rút môn cuối cùng → tự động `button_cancel()` hóa đơn nháp rỗng | `test_tbu_finance_drop_swap_adjustment.py` (`test_05_drop_course_when_invoice_draft_and_last_course_cancel`) | PASS | PASS |
| `TC-FIN-06` | Rút học phần khi hóa đơn gốc đã `posted`: giữ nguyên hóa đơn gốc (`2,500,000`), charge gốc → `adjusted`, sinh đúng 1 `drop_adjustment` (`-1,000,000`) + 1 `out_refund` nháp (`reversed_entry_id = inv`), chạy lặp lại 2–3 lần vẫn idempotent, `action_post()` phiếu ghi có cập nhật `invoice_state='posted'` | `test_tbu_finance_drop_swap_adjustment.py` (`test_06_drop_course_when_invoice_posted_creates_credit_note`) | PASS | PASS |
| `TC-FIN-07` | Đổi lớp (`swap_section`) từ `3 TC` sang `4 TC` ở cả hóa đơn `draft` (cập nhật đúng `2,000,000`, 0 `out_refund`) lẫn `posted` (sinh đồng thời `drop_adjustment` + `out_refund` `1,500,000` và `tuition` + `out_invoice` mới `2,000,000`; tổng ròng `signed_net_amount == 2,000,000`) | `test_tbu_finance_drop_swap_adjustment.py` (`test_07_swap_section_at_draft_and_posted`) | PASS | PASS |
| `TC-FIN-08` | Ma trận phân quyền 8 profile `.with_user()` (`accountant`, `sys_admin`, `academic_office`, `faculty_leader`, `lecturer`, `student_a`, `base_internal`, `base_portal`) trên 4 model `tbu_finance` & `account.move`, bảo vệ field `groups=FINANCE_ADMIN` với SV và chặn `draft`/`cancel`/SV khác | `test_tbu_finance_security.py` (`test_08_security_matrix_8_profiles`) | PASS | PASS |
| `TC-FIN-09` | Cô lập chéo Gate R3: `user_accountant` bị `AccessError` trên `tbu.academic.record`, `tbu.course`, `tbu.curriculum`, `tbu.class.section` (và `tbu.grade.sheet`, `tbu.grade.line`, `tbu.student.term.summary` khi cài cùng `tbu_grading`); `user_academic_office` bị `AccessError` trên 4 model `tbu_finance` & `account.move`; `group_tbu_accountant` giữ `base.group_user` + `account.group_account_invoice` và `share=False` | `test_tbu_finance_security.py` (`test_09_cross_module_isolation_gate_r3_and_accountant_group_integrity`) | PASS | PASS |
| `TC-FIN-10` | `HttpCase` Portal SV: dashboard `/my/tbu/student` (XPath hooks `#tbu_portal_student_sidebar_links` & `#tbu_portal_student_cards`), `/my/tbu/student/finance` (lọc `semester_code`, bỏ qua `?student_id=B`), `/my/tbu/student/finance/invoice/<id>`, thanh toán 1 phần `500,000` qua `account.payment.register` với `user_accountant` (`amount_residual=1,000,000`), ẩn tuyệt đối hóa đơn `draft`/`cancel` | `test_tbu_finance_portal.py` (`test_10_student_portal_finance_and_hide_draft_cancel`) | PASS | PASS |
| `TC-FIN-11` | `HttpCase` chống IDOR & phân quyền Portal: SV A truy cập hóa đơn SV B / `draft` / `cancel` / `999999` → `403`; 7 vai trò không phải SV truy cập route Portal tài chính → `403`; chưa đăng nhập → `302`/`303` về `/web/login` | `test_tbu_finance_portal.py` (`test_11_portal_anti_idor_roles_and_anonymous`) | PASS | PASS |
| `TC-FIN-12` | Chuẩn XML Odoo 20 (`<list>`, không `<tree>`/`attrs`/`states`), `get_views()` cho `accountant` & `sys_admin`, menu `tbu_finance.menu_tbu_finance_root` (`sequence=85`, chỉ hiển thị cho `accountant`/`sys_admin`), cài sạch (`install`), nâng cấp (`upgrade`) và tích hợp 10 module | `test_tbu_finance_security.py` (`test_12_xml_views_odoo20_compliance_and_menu_visibility`) + Lượt 1, 2, 3 | PASS | PASS |

---

## 3. Quá trình xử lý lỗi test (Vòng sửa lỗi trong phạm vi `tests/`)

1. **Lượt chạy đầu trên `tbu_test_p09_r1` (`1 failed, 1 error(s) of 13 tests` — 0 lỗi ở code nghiệp vụ A2 và XML view/template A3):**
   - `tests/test_tbu_finance_portal.py:89` (A4): mở `tbu.enrollment.period` trên `past_semester` (trạng thái `'closed'`) nên bị `ValidationError` từ `tbu_enrollment`. Đã sửa dùng học kỳ mở riêng (`credit_semester` từ `draft_semester.action_open()`).
   - `tests/test_tbu_finance_schedule_exemption.py:150` (A4): đặt `FIN-SCH-EXP` kết thúc ở `eff_from - 1 ngày` trùng với `target_date` kiểm tra ngoài hiệu lực. Đã sửa `effective_to_date = eff_from - 10 ngày` để kiểm chứng cả ngày ranh giới (`eff_from - 10 ngày`) lẫn khoảng trống trước biểu giá chính thức (`eff_from - 1 ngày`).
2. **Lượt chạy trên `tbu_test_p09_r2` (`1 failed, 0 error(s) of 15 tests` — 0 lỗi ở code nghiệp vụ A2 và XML view/template A3):**
   - `tests/test_tbu_finance_portal.py:284` (A4): template chi tiết hóa đơn (`tbu_finance_portal_templates.xml:254`) hiển thị `move.tbu_semester_name or move.tbu_semester_code`, trong khi test đối chiếu `semester.code`. Đã cập nhật assertion trong `test_10_student_portal_finance_and_hide_draft_cancel` khớp `semester.name` / `credit_semester.name` và kiểm chứng thêm các số tiền `1,500,000`, `500,000`, `1,000,000`, `300,000`.
3. **Kiểm chứng lại trên DB sạch `tbu_test_p09_r3` & `tbu_test_gate_r3_int`:** Đạt **PASS 100%** ở cả `install` (`15/15`), `upgrade` (`13/13`), và tích hợp 10 module (`106/106`), `0 failed, 0 error(s)`, `ExitCode: 0`.

---

## 4. Lượt 3 — Kiểm thử tích hợp 10 module Gate R3 trên DB sạch `tbu_test_gate_r3_int`

- **Lệnh chạy:**
  ```powershell
  & 'D:\coding\Odoo_20\python\python.exe' 'D:\coding\Odoo_20\server\odoo-bin' `
    -c 'D:\coding\Odoo_20\config\odoo_test.conf' `
    -d 'tbu_test_gate_r3_int' `
    -i 'tbu_grading,tbu_finance' `
    --test-enable `
    --test-tags '/tbu_base,/tbu_catalog,/tbu_curriculum,/tbu_people,/tbu_records,/tbu_scheduling,/tbu_portal,/tbu_enrollment,/tbu_grading,/tbu_finance' `
    --stop-after-init `
    --log-level=test `
    --logfile 'D:\coding\Odoo_20\docs\qa\last_run_gate_r3_int.log'
  ```
- **Nhật ký:** [last_run_gate_r3_int.log](last_run_gate_r3_int.log)
- **Thống kê từng module (`odoo.tests.stats`):**
  - `tbu_base: 12 tests 1.69s 2085 queries`
  - `tbu_catalog: 16 tests 3.86s 5263 queries`
  - `tbu_curriculum: 16 tests 2.62s 3381 queries`
  - `tbu_people: 16 tests 4.16s 5194 queries`
  - `tbu_records: 12 tests 1.71s 1976 queries`
  - `tbu_scheduling: 14 tests 2.61s 2571 queries`
  - `tbu_portal: 10 tests 2.41s 1159 queries`
  - `tbu_enrollment: 20 tests 8.51s 7895 queries`
  - `tbu_grading: 19 tests 8.15s 8671 queries`
  - `tbu_finance: 23 tests 10.75s 9954 queries`
  - *(kèm `web: 6 tests 0.05s 16 queries`)*
- **Kết quả toàn tuyến:** `106 post-tests in 90.73s, 48688 queries` — **`0 failed, 0 error(s) of 106 tests when loading database 'tbu_test_gate_r3_int'`**, thời lượng `2m22s`, `ExitCode: 0`.

---

## 5. Kết luận

**`PASS Gate R3`** — Module `tbu_finance` (`P09`) đạt toàn bộ tiêu chuẩn kiểm thử cài đặt sạch (`install`), nâng cấp (`upgrade`), toán học `Decimal`, idempotency `charge_key`, phân quyền 8 vai trò, cô lập chéo tài chính ↔ đào tạo/điểm, Portal chống IDOR, và tích hợp không xung đột trên toàn bộ 10 module TBU-UIS (`0 failed, 0 error(s)`, `ExitCode: 0`).
