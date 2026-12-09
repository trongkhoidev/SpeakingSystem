# Triển khai và quay lui

## Trước khi triển khai

- Dùng bộ kiểm thử SQL Server local và `check_schema.py` để kiểm tra schema. Với môi trường phát hành, chạy lại các kiểm tra và diễn tập trên staging có dữ liệu đại diện.
- Kiểm tra production có `trg_TokenAllocations_SyncWallet` hoặc `trg_SubscriptionRequests_FulfillOnApproval`. Nếu có, đối soát lịch sử cấp và nạp từ `token_allocations` và `subscription_requests` trước khi chuyển lưu lượng. Việc hiệu chỉnh số dư cần được phê duyệt độc lập.
- Kiểm tra tác vụ hoặc ứng dụng cũ gọi stored procedure ghi ví. Chuyển các thao tác cấp, duyệt, tiêu và reset token sang API D7/D8/D10.
- Khai báo khóa STT, LLM, embedding và cấu hình SQL/Blob trong secrets PaaS. Container Blob phải ở chế độ private. Thiết lập cảnh báo log `assessment_daily_cost_alert`, `provider_circuit_open` và `readiness_degraded` cho kênh vận hành.
- Giữ sẵn image digest của phiên bản ổn định. Xác nhận phiên bản đó đọc được schema expand và hành vi tài chính đúng với các trigger còn lại.

## Rolling release

1. Build image và chạy kiểm thử trong CI. Drivers yêu cầu hoàn tất đóng gói và phát hành trong 8 phút.
2. Khởi động revision mới. `migrate_db.py` lấy khóa giao dịch để chạy expand, thêm bảng/cột/index/CHECK và áp dụng hai trigger toàn vẹn. Tên cột cũ và dữ liệu lịch sử được giữ. Kiểm tra log số dòng mà CHECK mới cần `WITH NOCHECK`.
3. `/health` chỉ đo liveness và vẫn dùng cho cấu hình Railway hiện tại. Kiểm tra `/ready` của revision mới trước khi chuyển lưu lượng. Endpoint này kiểm SQL, cấu hình nhà cung cấp và trạng thái circuit đã quan sát.
4. Chuyển lưu lượng và để replica cũ hoàn tất request đang chạy theo cửa sổ drain phù hợp với timeout toàn bài 120 giây. Kiểm tra tỷ lệ lỗi, thời gian chấm và ledger. Drivers yêu cầu 0 giây downtime và hoàn tất 100% request dở dang.
5. Kiểm tra tracing bằng cách tra `GET /api/v1/admin/assessments/audit/{request_id}` và lọc log JSON cùng `X-Request-ID`. Duy trì truy cập log và audit tối thiểu 30 ngày phù hợp QA-07.3.

## Quay lui

1. Điều hướng về image digest ổn định đã kiểm schema. Giữ nguyên các bảng/cột expand, ledger và dữ liệu đã ghi.
2. Trong lúc chuyển, để các request mới dừng vào revision lỗi và cho giao dịch đang chạy kết thúc. Tiến trình sửa lỗi sau đó giải phóng các giữ chỗ đã quá 5 phút và tiếp tục xử lý audio pending.
3. Kiểm tra `/health`, `/ready`, một lượt nộp thử và trạng thái ví. Đối chiếu tỷ lệ lỗi và độ trễ sau khi khôi phục. Mục tiêu quay lui theo Drivers là tối đa 2 phút.
4. Rehearse trên staging và lưu số đo trước khi đánh dấu QA-07.1, QA-07.2 hoàn tất. Giai đoạn contract tách riêng sau khi hết cửa sổ rollback.
