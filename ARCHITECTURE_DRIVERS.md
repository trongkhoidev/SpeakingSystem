# Architecture Drivers — LexiLearn Speaking System

> Phiên bản: 1.0 — 2026-10-21<br>
> Phạm vi: luồng ghi âm, transcription, đánh giá IELTS Speaking và triển khai Railway.

## 1. Mục tiêu hệ thống

LexiLearn cho phép học viên ghi câu trả lời IELTS Speaking, nhận transcript gần nguyên văn và phản hồi học tập. Hệ thống ưu tiên độ đúng của transcript, chi phí vận hành có thể dự đoán và phản hồi đủ nhanh cho một phiên luyện tập tương tác.

Hệ thống không được mô tả confidence của ASR là điểm phát âm chính thức. Khi không có engine đánh giá phoneme đã được kiểm định, điểm acoustic chỉ là diagnostic proxy và phải mang metadata `diagnostic_only=true`.

## 2. Stakeholders và mối quan tâm

| Stakeholder | Mối quan tâm chính |
|---|---|
| Học viên | Transcript đúng lời đã nói; phản hồi nhanh; không bị phạt vì lỗi nhận dạng |
| Giáo viên | Có thể truy vết audio, transcript và căn cứ chấm; biết phần nào chưa chắc chắn |
| Chủ sản phẩm | Chi phí theo phút thấp, không phụ thuộc một nhà cung cấp, dễ kiểm soát ngân sách |
| Nhóm phát triển | API ổn định, provider đổi được bằng cấu hình, có test và telemetry |
| Vận hành | Deploy lặp lại được trên Railway, health check rõ ràng, secret không nằm trong source |
| Bảo mật/pháp lý | Audio và transcript là dữ liệu cá nhân; giới hạn retention và quyền truy cập |

## 3. Functional drivers

1. Nhận audio WebM/WAV từ browser, kiểm tra rỗng và giới hạn 1–600 giây.
2. Chuẩn hóa audio thành WAV mono 16 kHz trước khi gọi STT.
3. Tạo transcript tiếng Anh gần nguyên văn, giữ filler, repetition, false start và lỗi ngữ pháp.
4. Dùng câu hỏi IELTS làm context hint nhưng không được sửa nội dung câu trả lời.
5. Lưu provider, model và evidence cùng transcript để audit.
6. Chấm relevance và ba tiêu chí ngôn ngữ từ transcript; acoustic/pronunciation phải nêu rõ mức bằng chứng.
7. Lưu audio và kết quả để học viên xem lại mà không gọi AI lần nữa.
8. Cho phép đổi model transcription bằng environment variable, không đổi route hay schema phía client.

## 4. Quality attribute scenarios

### QA-01 — Transcript accuracy (ưu tiên P0)

- Source: học viên Việt Nam nói tiếng Anh, có tên riêng Việt Nam và nhiều accent.
- Stimulus: upload một câu trả lời 15 giây–10 phút trong điều kiện phòng yên tĩnh hoặc nhiễu vừa.
- Response: hệ thống trả transcript nguyên văn, không tự sửa grammar; trường hợp bất định được ghi nhận thay vì biến thành lỗi người học.
- Measure: trên bộ golden audio tối thiểu 100 mẫu, WER ≤ 10% với audio sạch, WER ≤ 18% với nhiễu vừa, recall tên riêng ≥ 90%; không release nếu regression WER > 2 điểm phần trăm.

### QA-02 — Latency (P0)

- Stimulus: 20 request đồng thời, mỗi audio dài 60 giây.
- Response: API hoàn tất pipeline hoặc trả lỗi có thể retry, không treo worker.
- Measure: p95 transcription ≤ 15 giây và p95 toàn pipeline ≤ 30 giây; timeout provider 90 giây.

### QA-03 — Cost efficiency (P0)

- Stimulus: 1.000 giờ audio/tháng.
- Response: chi phí STT được log và cảnh báo khi vượt budget.
- Measure: mục tiêu STT ≤ $0.30/giờ; `gpt-transcribe` niêm yết khoảng $0.27/giờ. Azure Standard realtime khoảng $1/giờ nên không phải default.

### QA-04 — Availability and graceful degradation (P1)

- Stimulus: OpenAI timeout, 429 hoặc 5xx.
- Response: không ghi transcript rỗng như kết quả hợp lệ; trả lỗi nhất quán, log request context không chứa secret; cho phép retry có giới hạn.
- Measure: health endpoint phản hồi < 1 giây; không quá 2 lần retry; không duplicate bản ghi/billing.

### QA-05 — Modifiability (P1)

- Stimulus: model bị deprecate hoặc cần benchmark provider khác.
- Response: đổi model/provider qua adapter và environment variable; domain pipeline không phụ thuộc payload gốc.
- Measure: không đổi public endpoint; contract tests vẫn xanh; thay adapter trong ≤ 1 ngày kỹ thuật.

### QA-06 — Privacy and security (P1)

- Stimulus: người dùng không có quyền yêu cầu audio/transcript của người khác hoặc secret bị log.
- Response: JWT/ownership check chặn request; secret chỉ lấy từ Railway variables; log được redaction.
- Measure: 100% route dữ liệu cá nhân có authorization test; không có API key trong repo, response hay log.

### QA-07 — Deployability and observability (P1)

- Stimulus: push một release đã qua test lên `main`.
- Response: Railway build từ Dockerfile, chạy migration tương thích ngược, health check pass rồi mới nhận traffic.
- Measure: build/deploy ≤ 10 phút; rollback được về image trước; log mỗi lượt gồm provider, model, audio duration, latency và outcome.

## 5. Constraints

- Backend: Python 3.11, FastAPI, SQLAlchemy/SQL Server; frontend: React/TypeScript.
- Runtime hiện tại: Railway container và `ffmpeg`.
- File transcription của OpenAI có giới hạn kích thước; route hiện giới hạn thời lượng 10 phút và cần kiểm tra kích thước ở boundary.
- Cột legacy `azure_result` đã được đổi tên thành `speech_diagnostics` và `completeness_score` đã bị xóa bằng Alembic migration `0002`.
- `whisper-1` có word timestamps nhưng đã deprecated và dự kiến ngừng 2027-02-26. Tích hợp mới dùng `gpt-transcribe`; thiếu timestamps phải được thể hiện là thiếu evidence.
- Không có credit OpenAI thì request production phải fail rõ ràng; health liveness không đồng nghĩa provider readiness.

## 6. Quyết định kiến trúc

### AD-01 — OpenAI transcription là nguồn transcript authoritative

- Chọn: `gpt-transcribe` mặc định, `OPENAI_TRANSCRIPTION_MODEL` cho phép override.
- Lý do: model được OpenAI khuyến nghị cho file transcription, giá niêm yết khoảng $0.0045/phút, thấp hơn Azure realtime và `whisper-1`.
- Hệ quả: model mặc định chưa cung cấp word timestamps; UI không được diễn giải màu word-level như chấm phoneme.

### AD-02 — Bỏ Azure Speech khỏi critical path

- Chọn: không gọi Azure Speech trong pipeline mới và gỡ SDK khỏi production dependency.
- Lý do: Azure realtime khoảng $1/giờ, tạo thêm latency và failure point; mục tiêu hiện tại là transcript đúng với chi phí thấp.
- Hệ quả: không còn đánh giá phoneme chuẩn Azure. Contract legacy được giữ với metadata diagnostic rõ ràng; muốn chấm pronunciation chính thức phải bổ sung engine đã validate.

### AD-03 — Provider-neutral boundary

- Chọn: mọi payload provider được chuẩn hóa thành `TranscriptionResponse` gồm transcript, provider, model, duration và evidence tùy chọn.
- Lý do: chống lock-in và hỗ trợ benchmark/cutover khi model bị deprecate.

### AD-04 — Transcript accuracy được chứng minh bằng evaluation, không bằng cảm nhận

- Chọn: xây golden dataset từ audio thật của người học; đo WER/CER, tên riêng, code-switching, latency và chi phí.
- Release gate: đạt các ngưỡng QA-01 và không regression quá 2 điểm phần trăm.

### AD-05 — Triển khai tương thích ngược trước, migration schema sau

- Chọn: giữ khóa `azure_pronunciation` trong API (tương thích frontend và dữ liệu cũ), payload ghi provider thật và `diagnostic_only`; cột DB đã đổi thành `speech_diagnostics` (migration `0002`).
- Lý do: tránh phá frontend và dữ liệu lịch sử trong cùng một cutover provider.
- Debt: đổi tên thành `speech_evidence` trong một migration versioned riêng.

## 7. Runtime view

```text
Browser MediaRecorder
        |
        v
FastAPI /speech/assess
  -> validate duration
  -> ffmpeg: mono 16 kHz WAV
  -> OpenAI transcription adapter
  -> relevance gate
  -> LLM linguistic assessment
  -> compatibility mapper + persistence
        |                         |
        v                         v
 SQL Server                 Azure Blob Storage
```

## 8. Cost model

| Phương án | Giá/phút | Giá/giờ | 1.000 giờ |
|---|---:|---:|---:|
| OpenAI `gpt-transcribe` | $0.0045 | $0.27 | $270 |
| OpenAI `whisper-1` | $0.0060 | $0.36 | $360 |
| Azure Standard realtime | $0.016667 | $1.00 | $1,000 |
| Azure Standard batch | $0.0030 | $0.18 | $180 |

Azure batch rẻ nhất trong bảng nhưng không phù hợp feedback tương tác vì là job bất đồng bộ. Chi phí LLM, storage, database, egress và Railway không nằm trong bảng STT này. Chi tiết và nguồn chính thức nằm tại `docs/transcription-cost-comparison.md`.

## 9. Risks và mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Tài khoản OpenAI hết credit | Transcript fail toàn bộ | readiness check, billing alert, lỗi 503 rõ ràng, provider fallback sau benchmark |
| Không có timestamps từ model mới | Không có word-level evidence | hiển thị transcript text; không gắn nhãn pronunciation; cân nhắc aligner riêng |
| Accent/tên Việt bị nhận sai | Chấm grammar sai theo transcript | question context, language hints, golden dataset, transcript review |
| Provider sửa lời nói cho “đẹp” | Che lỗi thật của học viên | prompt verbatim, regression fixtures chứa filler/grammar errors |
| Legacy schema gây hiểu nhầm Azure còn chạy | Vận hành/báo cáo sai | metadata provider thật, tài liệu hóa debt, migration đổi tên tiếp theo |
| Retry gây double cost | Tăng bill | idempotency key, retry giới hạn, log provider request outcome |

## 10. Acceptance criteria cho release

- Unit/contract tests của adapter và compatibility mapper xanh.
- Backend import/compile sạch; frontend production build thành công.
- Benchmark golden dataset được chạy khi account có credit và lưu báo cáo WER.
- Railway có đủ `OPENAI_API_KEY`; `OPENAI_TRANSCRIPTION_MODEL=gpt-transcribe` hoặc dùng default.
- Deploy health check pass và smoke test một audio thật trả transcript.
- Dashboard billing/alert được cấu hình trước khi mở traffic lớn.

## 11. Nguồn

- OpenAI, [API pricing](https://developers.openai.com/api/docs/pricing).
- OpenAI, [Speech-to-text guide](https://developers.openai.com/api/docs/guides/speech-to-text).
- OpenAI, [`gpt-transcribe`](https://developers.openai.com/api/docs/models/gpt-transcribe).
- Microsoft Azure, [Speech pricing](https://azure.microsoft.com/en-us/pricing/details/speech/).
- Microsoft Learn, [Speech-to-text overview](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-to-text).
