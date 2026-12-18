---
name: tbu-academic-rules
description: Quy chuẩn phiên bản hóa quy chế đào tạo tín chỉ theo khóa/học kỳ, bảng đối chiếu Test Oracle trong docs/DECISIONS.md và kiểm soát điều kiện học tập.
---

# TBU Academic Rules

## Trigger
Sử dụng khi thiết kế hoặc lập trình các module liên quan tới quy chế đào tạo, điều kiện môn học, kết quả học tập và tính điểm: `tbu_base`, `tbu_curriculum`, `tbu_records`, `tbu_enrollment`, `tbu_grading`, `tbu_finance`.

## Quy trình kiểm tra
1. **Phiên bản hóa quy chế (Versioning — CẤM hard-code):**
   - Không viết cứng trong Python các thông số: trọng số điểm thành phần (chuyên cần/giữa kỳ/cuối kỳ), ngưỡng qua môn, thang quy đổi Điểm 10 -> Điểm chữ (A/B+/B/C+/C/D+/D/F) -> Hệ 4, quy tắc tính điểm học lại/cải thiện (lấy điểm cao nhất hay điểm lần cuối), ngưỡng cảnh báo học vụ, hay đơn giá tín chỉ.
   - Mọi quy tắc phải gắn với **Phiên bản Quy chế / Khóa tuyển sinh / Hiệu lực học kỳ** (bảng cấu hình trong DB), đảm bảo sửa quy chế cho khóa mới không làm biến đổi kết quả lịch sử của khóa cũ.
2. **Tách biệt nguồn sự thật & điều kiện tiên quyết (`tbu_records`):**
   - `tbu_curriculum` định nghĩa loại quan hệ học phần: `Tiên quyết` (phải đã đạt), `Học trước` (phải đã học qua dù chưa đạt/đạt tùy quy chế), `Song hành` (đăng ký cùng kỳ hoặc đã học trước) và kiểm tra chống chu trình đồ thị môn học.
   - `tbu_enrollment` chỉ đọc trạng thái kết quả chính thức từ `tbu_records`, tuyệt đối không phụ thuộc vào `tbu_grading`.
3. **Bắt buộc Test Oracle trước khi code `tbu_grading` (P08):**
   - Trước khi A2 viết 1 dòng code nào cho `tbu_grading`, A1/A0 phải tổng hợp **Bảng đối chiếu tính điểm (Test Oracle)** gồm các ca biên (làm tròn điểm, vắng thi, học lại, cải thiện, miễn môn, xếp loại học lực) lưu vào `docs/DECISIONS.md`.
   - Phải được đại diện **Phòng Đào tạo** (hoặc Người dùng xác nhận thay mặt Phòng Đào tạo) phê duyệt chính thức.
   - A4 chuyển 100% các ca trong Test Oracle thành unit test tự động cho `tbu_grading`.

## Tiêu chuẩn đầu ra
- 0 hằng số quy chế/điểm/đơn giá hard-code trong code Python.
- Bảng Test Oracle được ghi nhận và đánh dấu `APPROVED` trong `docs/DECISIONS.md` trước khi mở Nhịp 2 của `P08 (tbu_grading)`.

## Stop conditions
- **DỪNG** bất kỳ thiết kế hoặc PR/commit nào hard-code công thức tính điểm, thang điểm hoặc đơn giá tín chỉ.
- **DỪNG** triển khai `tbu_grading` nếu Test Oracle trong `docs/DECISIONS.md` chưa được phê duyệt.
