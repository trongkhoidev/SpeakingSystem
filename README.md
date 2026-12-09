# LexiLearn Speaking System

LexiLearn hỗ trợ luyện nói và thi thử IELTS qua React 19, TypeScript và Vite. Backend FastAPI trên Python 3.11 dùng SQLAlchemy, ODBC 18, SQL Server và Azure Blob Storage riêng tư.

## Luồng chấm bài

1. Frontend nộp audio cùng `Idempotency-Key`. Backend kiểm hạn mức, định dạng, 25 MiB và thời lượng 1–600 giây. FFmpeg chuyển audio thành WAV mono 16 kHz.
2. OpenAI `gpt-transcribe` nhận prompt verbatim và ngữ cảnh câu hỏi. Gatekeeper dùng embedding để chặn bài lạc đề trước bước chấm LLM.
3. LLM đánh giá FC, LR và GRA. Song song đó, GopEvaluator (khi có model trong `backend/models/phoneme`) hoặc DiagnosticEvaluator tạo bằng chứng phát âm, và WordChips đánh dấu neutral khi thiếu bằng chứng. Điểm PRON là `null` tới khi cổng hiệu chuẩn mở, xem [chấm phát âm](docs/pronunciation-scoring.md).
4. Upload Blob chạy song song với LLM. Kết quả, audit và phần ghi nợ được lưu trong giao dịch SQL. Audio gặp lỗi upload ở trạng thái pending và được tiến trình FastAPI thử lại.
5. Ví hiển thị lịch sử giữ chỗ, ghi nợ, hoàn giữ chỗ và cộng token. Thi thử giữ chỗ, tạo phiên và ghi nợ trong cùng giao dịch. Gói nạp có hạng thấp hơn bổ sung token đồng thời giữ gói hiện tại.

## Chạy local

Cần Python 3.11, Node.js, FFmpeg/ffprobe, ODBC 18 và container SQL Server local `english_learning_sqlserver` trên cổng 1433. Tạo `.env` ở thư mục gốc hoặc `backend/.env` (xem `backend/.env.example`; `backend/.env` ưu tiên hơn) với cấu hình SQL, JWT và thông tin nhà cung cấp. Đặt host SQL dev là `127.0.0.1,1433`. Chạy `cd backend && alembic upgrade head` (hoặc `python init_db.py`) để tạo/nâng cấp schema; `migrate_db.py` vẫn chạy lúc khởi động để áp dụng check constraint, index và trigger.

```bash
cd backend
python3.11 -m venv venv
venv/bin/pip install -r requirements.txt
DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib venv/bin/python main.py
```

Khởi động áp dụng migration expand. `/health` báo tiến trình sống, `/ready` kiểm SQL và cấu hình provider. Frontend có thể dùng mặc định `http://localhost:8000/api/v1` hoặc `VITE_API_URL`.

```bash
cd frontend
npm ci
npm run dev
```

### Cấu hình AI và pipeline

| Biến | Mặc định |
| --- | --- |
| `TRANSCRIPTION_PROVIDER`, `OPENAI_TRANSCRIPTION_MODEL` | `openai`, `gpt-transcribe` |
| `LLM_PROVIDERS` | `groq,openai` |
| `LLM_MODEL_GROQ`, `LLM_MODEL_OPENAI` | `openai/gpt-oss-120b`, `gpt-4o-mini` |
| `LLM_MODEL_GEMINI`, `LLM_MODEL_DEEPSEEK` | `gemini-2.5-flash`, `deepseek-chat` |
| `EMBEDDING_PROVIDERS` | `gemini,openai` |
| `ASSESSMENT_CONCURRENCY`, `PROVIDER_CONCURRENCY` | 25, 25 |
| `ASSESSMENT_QUEUE_TIMEOUT_SECONDS`, `PROVIDER_QUEUE_TIMEOUT_SECONDS` | 5 s, 5 s |
| `OPENAI_TRANSCRIPTION_TIMEOUT_SECONDS`, `LLM_TIMEOUT_SECONDS`, `ASSESSMENT_TIMEOUT_SECONDS` | 90 s, 30 s, 120 s |
| `CHARGE_OFF_TOPIC`, `DAILY_COST_ALERT_USD` | false, 27 USD |

Đặt khóa cho provider được chọn, gồm `OPENAI_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` hoặc `DEEPSEEK_API_KEY`. Blob dùng `AZURE_STORAGE_CONNECTION_STRING` và `AUDIO_STORAGE_BUCKET` mặc định `audio-recordings`. Adapter dev `TRANSCRIPTION_PROVIDER=local` dùng model faster-whisper có sẵn trong cache hoặc đường dẫn `LOCAL_WHISPER_MODEL`.

## Kiểm thử và benchmark

```bash
cd backend
venv/bin/python -m unittest discover -s tests
INTEGRATION_DB=1 DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib venv/bin/python -m unittest discover -s tests
```

Bộ tích hợp tạo cơ sở dữ liệu riêng trên loopback. Chạy thêm `RUN_LOCAL_WHISPER=1 HF_HUB_OFFLINE=1` khi đã có weights local. Kiểm tra frontend với `npm run type-check`, `npm run lint` và `npm run build`.

```bash
# Từ thư mục gốc
backend/venv/bin/python scripts/eval_golden.py backend/tests/fixtures
DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib backend/venv/bin/python scripts/load_test.py --sql-server
backend/venv/bin/python scripts/smoke_pipeline.py backend/tests/fixtures/golden_speech.wav
```

Golden nhận `manifest.jsonl` với `audio`, `reference`, `entities` và transcript ghi sẵn hoặc file `--hypotheses`. Dùng `--baseline` và `--gate` cho bộ chuẩn phát hành. Provider thật chỉ được chạy thủ công qua `smoke_pipeline.py --live`. Chạy smoke từ `backend/` nếu dùng `.env` trong thư mục đó.

Các lớp chính nằm trong `backend/app/api`, `domain`, `integrations` và `infra`. Tài liệu bổ sung gồm [quyết định](docs/architecture/DECISIONS.md), [truy vết QA](docs/architecture/TRACEABILITY.md), [triển khai](docs/architecture/DEPLOY.md), [C4 component](docs/c4/c4_3_component_backend.svg), [C4 deployment](docs/c4/c4_4_deployment.svg) và [lược đồ SQL](backend/DATABASE_DOCUMENTATION.md).

## License

This project is proprietary and confidential. Unauthorized copying, distribution, or modification is strictly prohibited.
