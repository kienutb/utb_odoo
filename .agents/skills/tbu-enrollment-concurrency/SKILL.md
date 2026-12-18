---
name: tbu-enrollment-concurrency
description: Quy chuẩn xử lý tranh chấp đăng ký tín chỉ bằng locking có thứ tự nhất quán, idempotency_key, unique DB constraint và kiểm thử đa kết nối PostgreSQL.
---

# TBU Enrollment Concurrency

## Trigger
Sử dụng bắt buộc khi thiết kế (A1), lập trình (A2) và kiểm thử (A4) cho `P07b (tbu_enrollment)` và mọi luồng giữ chỗ/đăng ký lớp học phần có truy cập đồng thời.

## Quy trình kiểm tra
1. **Thứ tự khóa giao dịch nhất quán (Anti-Deadlock & Race Condition):**
   - Khi sinh viên `S` đăng ký vào lớp học phần `C` (và/hoặc rút lớp `C_old`), giao dịch PostgreSQL **BẮT BUỘC** khóa theo một thứ tự cố định toàn cục để bảo vệ **cả hai** bất biến:
     1. Khóa bản ghi sinh viên/kỳ đăng ký của `S` (`SELECT ... FOR UPDATE` trên bản ghi sinh viên hoặc lock key theo `student_id + semester_id`) -> bảo vệ **giới hạn tín chỉ tối đa/tối thiểu** và **kiểm tra trùng thời khóa biểu** của chính sinh viên `S` khi `S` gửi nhiều request song song.
     2. Khóa các bản ghi lớp học phần liên quan theo thứ tự `id` tăng dần (`ORDER BY id FOR UPDATE`) -> bảo vệ **sĩ số tối đa (`max_capacity`)** của lớp `C` mà không gây deadlock khi 2 sinh viên cùng đổi chéo 2 lớp.
   - Tuyệt đối không chỉ kiểm tra `enrolled_count < max_capacity` bằng ORM thường rồi mới `create()`.
2. **Chống gửi trùng & Ràng buộc DB (`Idempotency` & `Unique Constraint`):**
   - API/action đăng ký phải hỗ trợ `idempotency_key` (ví dụ: cặp `(student_id, semester_id, idempotency_key)` có unique index/constraint) để request retry do nghẽn mạng không tạo đăng ký trùng hoặc lỗi sai.
   - Có **unique DB constraint** ngăn cùng 1 sinh viên có 2 bản ghi đăng ký đang hiệu lực (`active`/`enrolled`) trong cùng 1 lớp học phần (hoặc cùng 1 học phần trong cùng học kỳ theo quy chế).
   - Dùng Savepoint/xử lý lỗi `SerializationFailure` / `LockNotAvailable` / `UniqueViolation` rõ ràng, trả thông báo thân thiện cho người dùng.
3. **Kiểm thử cạnh tranh thực tế (Multi-Connection Load Test):**
   - `TransactionCase` đơn lẻ chạy trong 1 transaction duy nhất **KHÔNG** kiểm chứng được race condition giữa nhiều kết nối đồng thời.
   - A4 bắt buộc viết test (trong `tests/` hoặc `tests/load/`) mở **nhiều kết nối PostgreSQL độc lập (multi-thread / multi-cursor riêng biệt, commit thật trên DB `tbu_test_*`)** mô phỏng ít nhất các kịch bản:
     - *Kịch bản A (Tranh chỗ cuối):* Lớp còn 1 chỗ, 10–20 kết nối của các SV khác nhau cùng đăng ký -> đúng **1** SV thành công, số còn lại bị từ chối sạch, `enrolled_count == max_capacity`.
     - *Kịch bản B (Cùng 1 SV bắn song song):* 1 SV còn hạn mức 3 tín chỉ gửi đồng thời 2 request đăng ký 2 lớp khác nhau (mỗi lớp 3 tín chỉ) hoặc 2 lớp trùng giờ -> chỉ tối đa **1** request thành công, không vượt quá hạn mức tín chỉ và không trùng lịch.
     - *Kịch bản C (Idempotency & Anti-Deadlock):* Gửi trùng `idempotency_key` không tạo bản ghi thứ 2; 2 SV đổi chéo lớp `(A->B)` và `(B->A)` đồng thời không deadlock.

## Tiêu chuẩn đầu ra
- Spec `docs/specs/tbu_enrollment.md` chỉ rõ thứ tự `FOR UPDATE`, `idempotency_key` và các unique DB constraints.
- Kết quả load/concurrency test trên nhiều kết nối PostgreSQL độc lập đạt **0 race condition, 0 oversell sĩ số, 0 vượt tín chỉ, 0 deadlock**.

## Stop conditions
- **DỪNG** nghiệm thu `P07b (tbu_enrollment)` nếu chỉ có unit test `TransactionCase` đơn luồng mà không có bằng chứng kiểm thử cạnh tranh đa kết nối PostgreSQL.
- **DỪNG** nếu phát hiện kiểm tra sĩ số hoặc giới hạn tín chỉ mà không khóa bản ghi ở tầng DB.
