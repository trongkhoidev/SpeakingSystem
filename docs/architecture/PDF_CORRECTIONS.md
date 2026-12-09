# Hiệu chỉnh báo cáo module view và C&C

| Vị trí | Nội dung cập nhật |
| --- | --- |
| Phần 1, 2 và 3.4 | I2 chuyển Deepgram Nova-3 thành OpenAI `gpt-transcribe`. Faster-whisper là adapter local dùng trong phát triển. Bỏ Azure Speech khỏi sơ đồ tác nhân và bước xử lý. I3 triển khai PronunciationEvaluator bằng DiagnosticEvaluator với `diagnostic_only=true`. Azure Blob và Azure SQL vẫn là thành phần lưu trữ. |
| Hình 2.1 và phần 3.3 | D6 mock exam gọi D7 trước khi tạo phiên. D1 dùng nghiệp vụ ví khi nộp bài practice qua `domain/submissions.py`. API A1 chuyển tiếp yêu cầu và A2 xác thực/RBAC. Trước refactor, các route trực tiếp gọi ví và lưu phiên. |
| Bảng 5.2, bước ③ | Sửa D7 → I1 thành D1 → I1. I1 gọi FFmpeg và ffprobe bằng subprocess bất đồng bộ. |
| Phần 1 và S1, S2 | Dùng QA-02.1 p95 STT ≤ 8 giây và toàn luồng ≤ 20 giây ở tải thường dưới 5 request đồng thời. Dùng QA-02.2 với 25 request cùng lúc, p95 STT ≤ 15 giây, toàn luồng ≤ 30 giây và thành công 100%. |
| S3 | D2 gọi embedding qua I5 và dừng trước chấm LLM khi lạc đề. Hết adapter embedding dùng được trả 503. I3 là chẩn đoán nội bộ. Upload Blob chạy đồng thời với LLM sau khi qua Gatekeeper. |
| S4 | `LLM_PROVIDERS`, `LLM_MODEL_*` và `TRANSCRIPTION_PROVIDER` nằm ở R3. I4 dùng registry, schema thống nhất và fallback. |
| S5 | URL hiện hữu là `POST /api/v1/test/start`. SQL Server dùng khóa cập nhật trên hàng người dùng và giữ chỗ. Thành công HTTP 200, thiếu token HTTP 402 và không tạo phiên. |
| S6 | Trường API là `color_coded_transcript`. P6 WordChips hiển thị neutral và chú thích khi thiếu bằng chứng. `phonemes[]` rỗng với DiagnosticEvaluator và có điểm từng âm vị với GopEvaluator. Kết quả trả sau nộp hoặc đọc từ báo cáo test và bài luyện đã lưu. |

## Ánh xạ module

| Tầng | Trạng thái trong mã |
| --- | --- |
| Presentation | P1–P4 trong trang practice/test, bộ ghi âm và trình hiển thị thời gian/sóng. P5–P6 trong FeedbackPanel, TestFeedbackPanel, SpeechEvidencePanel và WordChips. P7 trong client Axios. P8 trong fingerprint, P9 trong ví và P10 trong giao diện quản trị. |
| API | A1 trong `backend/app/api/*_routes.py`. A2 trong `api/deps.py` và `domain/security.py`. |
| Domain | D1 assessment/submissions, D2 gatekeeper, D3 scoring, D4 linguistic, D5 feedback, D6 practice/mock exam, D7 wallet, D8 subscription, D9 guest trial, D10 admin/audit. |
| Integration | I1 audio, I2 stt, I3 pronunciation, I4 llm, I5 resilience. Adapter embedding và storage nằm cùng tầng. I3 có GopEvaluator chạy ONNX trên CPU và DiagnosticEvaluator dự phòng. Band PRON chờ cổng hiệu chuẩn. |
| Infrastructure | R1 SQLAlchemy và repository, R2 migrate lúc startup, R3 config, R4 request-id, log JSON, số đo audit. Azure Blob là adapter lưu trữ trong Integration. Chưa có đối soát hóa đơn hoặc kênh thông báo bên ngoài. |
