# Quyết định triển khai refactor

Nguồn quyết định theo thứ tự Drivers, ADD 3.0, module view PDF và hiện trạng mã. Các URL dưới `/api/v1` và tên trường JSON lịch sử được giữ theo CON-T04. Các trường mới của kết quả gồm `speech_evidence`, `provider`, `model`, `request_id` và `audio_status`.

| Vấn đề | Quyết định |
| --- | --- |
| AD-01, AD-02 và I2 | `TRANSCRIPTION_PROVIDER=openai` và `OPENAI_TRANSCRIPTION_MODEL=gpt-transcribe` là mặc định. `local` dùng faster-whisper từ cache trên máy phát triển. Adapter giữ prompt verbatim và ngữ cảnh câu hỏi. |
| AD-03, I3 và PRON lịch sử | DiagnosticEvaluator triển khai PronunciationEvaluator. Timing và confidence có thể sinh chỉ báo chẩn đoán, còn band PRON của bài mới là `null` và overall dùng FC, LR, GRA. Thiếu bằng chứng từng từ thì màu neutral và `phonemes: []`. Báo cáo cũ vẫn đọc các band và trường Azure đã lưu. |
| AD-04 và mẫu kiểm thử | Cổng nghiệm thu offline dùng ít nhất 100 audio, các ngưỡng QA-01 và WER tăng tối đa 2 điểm phần trăm so với baseline cùng tập. Hai fixture tổng hợp chỉ xác nhận script tính đúng và giúp so thử adapter local. |
| AD-05 và dữ liệu cũ | Ghi đồng thời `azure_result` và `speech_evidence`. Giữ tên cột và `NVARCHAR(50)` lịch sử. Bản contract sẽ kiểm kê định dạng thời gian, backfill DATETIME2 và chuyển phụ thuộc trước khi bỏ cột tương thích. |
| S1, S2 và QA-02 | Drivers dùng 25 yêu cầu đồng thời, audio trung bình 60 giây và p95 STT/toàn luồng 15/30 giây ở tải đỉnh. Tải thường dùng p95 8/20 giây. Các mốc 5 giây và 200 bài trong PDF thuộc phiên bản thiết kế trước. |
| S3 và lỗi embedding | D2 dùng một lời gọi embedding chứa cả câu hỏi lẫn transcript, ngưỡng cosine mặc định 0,30. Fallback rẻ theo `EMBEDDING_PROVIDERS=gemini,openai`. Hết adapter dùng được trả 503. Transcript lạc đề bỏ qua chấm LLM và upload Blob. |
| S3 và tính token | `CHARGE_OFF_TOPIC=false` mặc định giải phóng giữ chỗ luyện tập. Khi bật, kết quả band 0 của nhánh lạc đề được tính phí. Mock exam tính token ở lúc tạo phiên, các câu trong phiên dùng chung phí mở phiên. |
| S4 và model Groq | Registry đọc `LLM_PROVIDERS=groq,openai` theo thứ tự và bốn biến `LLM_MODEL_*`. Groq mặc định `openai/gpt-oss-120b`. Schema lỗi được thử lại một lần, rồi dùng provider kế tiếp. Lỗi provider trả 502/503, timeout trả 504. |
| S5 và HTTP | Giữ `POST /api/v1/test/start` và HTTP 200 cho thành công theo hợp đồng hiện tại. Không đủ số dư khả dụng trả 402 trước khi tạo phiên. Giữ chỗ, tạo phiên và ghi nợ trong một giao dịch SQL. |
| QA-06.1 và status quyền sở hữu | Drivers ghi 403. Yêu cầu HTTP cụ thể của đợt refactor dùng 404 cho cả bản ghi thiếu và khác chủ. Các route cùng dùng `require_owner` và log cảnh báo cho truy cập sai chủ. Bảng truy vết ghi rõ chênh lệch status với Drivers. |
| QA-06.3 và file vượt trần | Giữ HTTP 413 đã có cho payload quá 25 MiB. File sai chữ ký dùng 415, file lỗi cấu trúc hoặc thời lượng dùng 400. |
| QA-04.2 và phục hồi | SQL lưu audio chuẩn hóa còn pending cùng kết quả để có thể retry sau restart. Tiến trình FastAPI quét theo lô mỗi 5 giây. Kết quả giữ trong RAM khi SQL gián đoạn ngắn và được thử lưu lại trong ngân sách request tối đa 25 giây. Mất tiến trình hoặc mất SQL kéo dài có thể yêu cầu nộp lại. |
| Chi phí ngày | Mặc định 27 USD, tức 150% của 540 USD chia 30 ngày. Ledger chi phí lưu ước tính STT và phí LLM khi có định mức theo model. Đối soát hóa đơn và gửi cảnh báo tới kênh vận hành cần hệ thống giám sát của môi trường triển khai. |
| Trigger nghiệp vụ | D7 cập nhật ví và ledger. D6/D1 cập nhật tiến độ. Phản hồi thấp được đếm từ rating trong dashboard và giữ nguyên nội dung người học. Migration bỏ sáu trigger nghiệp vụ và index trùng theo ngoại lệ được yêu cầu. |
