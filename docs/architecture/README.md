# Kiến trúc C4 — LexiLearn / SpeakingSystem

Bộ sơ đồ mô tả codebase tại ngày **2026-11-04**, theo cấu trúc trên [C4 Model — Diagrams](https://c4model.com/diagrams). Mã nguồn và cấu hình là căn cứ cho kiến trúc; cấu hình triển khai không chứng minh trạng thái hạ tầng đang chạy. Nghiên cứu nguồn chính thức và quy tắc áp dụng nằm trong [c4-research.md](c4-research.md).

Sơ đồ dùng tiếng Anh để thống nhất tên với code; tài liệu giải thích dùng tiếng Việt. Mỗi sơ đồ có tiêu đề, phạm vi, kiểu phần tử, trách nhiệm, công nghệ, nhãn quan hệ và chú giải. Static view được xếp theo tầng từ trên xuống; các phần tử cùng tầng giữ thứ tự từ trái sang phải. Đường nối dùng đoạn ngang/dọc vuông góc. Mũi tên có nhãn hành động ngắn cùng mã `R01…` để đối chiếu với bảng quan hệ ngay dưới mỗi ảnh (nguồn → đích, ý nghĩa, công nghệ); đây là mã tham chiếu, không phải thứ tự thực thi. Dynamic view dùng số bước để thể hiện thứ tự chạy. Dùng PlantUML thuần với [style cục bộ](_c4style.iuml), không phụ thuộc remote include.

## Mục lục và thứ tự đọc

| Mức / góc nhìn | Phạm vi và câu hỏi | Xem ảnh | Mã nguồn |
|---|---|---|---|
| **C1 — System Context** | LexiLearn phục vụ ai, liên kết hệ thống nào? | [SVG](06-c4-context.svg) · [PNG](06-c4-context.png) | [PlantUML](06-c4-context.puml) |
| **C2 — Container** | SPA, API và các kho dữ liệu giao tiếp thế nào? | [SVG](07-c4-container.svg) · [PNG](07-c4-container.png) | [PlantUML](07-c4-container.puml) |
| **C3 — Backend components** | Phân chia trách nhiệm trong Backend API | [SVG](08-c4-component.svg) · [PNG](08-c4-component.png) | [PlantUML](08-c4-component.puml) |
| **C3 — Frontend components** | Điều hướng, identity, ghi âm, feedback và HTTP client | [SVG](09-c4-frontend-component.svg) · [PNG](09-c4-frontend-component.png) | [PlantUML](09-c4-frontend-component.puml) |
| **C3 — Assessment components** | Phóng vào phần chấm một câu trả lời trong Backend API | [SVG](10-c4-assessment-component.svg) · [PNG](10-c4-assessment-component.png) | [PlantUML](10-c4-assessment-component.puml) |
| **C4 — Code** | Assessment Orchestrator và các lớp cộng tác | [SVG](11-c4-code-assessment.svg) · [PNG](11-c4-code-assessment.png) | [PlantUML](11-c4-code-assessment.puml) |
| **Dynamic** | Một lượt luyện tập của người đã đăng nhập, gồm các nhánh dừng sớm | [SVG](12-c4-dynamic-assessment.svg) · [PNG](12-c4-dynamic-assessment.png) | [PlantUML](12-c4-dynamic-assessment.puml) |
| **Deployment** | Ánh xạ container lên cấu hình production có căn cứ trong repo | [SVG](13-c4-deployment.svg) · [PNG](13-c4-deployment.png) | [PlantUML](13-c4-deployment.puml) |

Ưu tiên SVG khi phóng to các sơ đồ nhiều thành phần. Số thứ tự bắt đầu từ 06 để giữ đường dẫn của ba sơ đồ C4 có sẵn trong thư mục.

### C1 — System Context

![System Context](06-c4-context.svg)

### C2 — Container

![Containers](07-c4-container.svg)

## Cách phân rã theo C4

- **System:** LexiLearn là hệ thống đang xét. Learner, Guest và Administrator là các vai trò người dùng. Google Identity, OpenAI, Google Gemini, DeepSeek và Groq là các hệ thống ngoài kết nối trực tiếp.
- **Container:** Web App là ứng dụng chạy trong trình duyệt; Backend API là một ứng dụng FastAPI; Application Database và Recording Store là các kho dữ liệu do ứng dụng sử dụng. SQL Server và Blob Storage vẫn thuộc ranh giới logic LexiLearn dù do Azure vận hành. C4 container không đồng nghĩa Docker container. [Căn cứ C4](https://c4model.com/abstractions/container)
- **Component:** Mỗi nhóm có một trách nhiệm và interface ở trong cùng container. Nhóm router/service trong sơ đồ không phải microservice hay tiến trình triển khai riêng. Answer Assessment trong view 08 là nhóm thu gọn, được mở thành các component ngang cấp trong view 10, vẫn thuộc Backend API. Recording Storage là component dùng chung và được thể hiện riêng trong cả hai view. [Căn cứ C4](https://c4model.com/abstractions/component)
- **Code:** Phạm vi là Assessment Orchestrator (`AssessmentService`); các service cộng tác và kiểu kết quả được đưa vào để giải thích quan hệ của component này. Đây là ảnh chụp triển khai cần cập nhật khi đổi class/interface. C4 khuyến nghị dùng mức này có chọn lọc. [Căn cứ C4](https://c4model.com/diagrams/code)

Không thêm System Landscape vì phạm vi hiện tại tập trung vào một hệ thống; chưa có danh mục nhiều hệ thống của tổ chức cần thể hiện. Landscape là góc nhìn danh mục hệ thống, không phải một mức phân rã bắt buộc. [Căn cứ C4](https://c4model.com/diagrams/system-landscape)

## Đối chiếu phần tử với code

Các nhóm bên dưới cũng là căn cứ cho quan hệ gọi hàm và giao tiếp trong sơ đồ.

| Phần tử / trách nhiệm | Nguồn kiểm chứng |
|---|---|
| Web App, build Vite, router, provider và phân quyền UI | [package.json](../../frontend/package.json), [vite.config.ts](../../frontend/vite.config.ts), [index.tsx](../../frontend/src/index.tsx), [main.tsx](../../frontend/src/main.tsx), [ProtectedRoute.tsx](../../frontend/src/components/auth/ProtectedRoute.tsx) |
| Đăng nhập Google, guest fingerprint, JWT lưu localStorage và HTTP client | [auth-context.tsx](../../frontend/src/lib/auth-context.tsx), [GoogleLoginButton.tsx](../../frontend/src/components/auth/GoogleLoginButton.tsx), [fingerprint.ts](../../frontend/src/lib/fingerprint.ts), [api.ts](../../frontend/src/lib/api.ts) |
| Luyện tập, thi thử, upload multipart và live preview | [PracticeModePage.tsx](../../frontend/src/pages/PracticeModePage.tsx), [TestExamPage.tsx](../../frontend/src/pages/TestExamPage.tsx), [TestRunner.tsx](../../frontend/src/components/test/TestRunner.tsx), [useMediaRecorder.ts](../../frontend/src/hooks/useMediaRecorder.ts), [useTranscription.ts](../../frontend/src/hooks/useTranscription.ts), [useSpeechRecognition.ts](../../frontend/src/hooks/useSpeechRecognition.ts) |
| Feedback, dashboard, hồ sơ, plans và admin frontend | [FeedbackPanel.tsx](../../frontend/src/components/feedback/FeedbackPanel.tsx), [DashboardPage.tsx](../../frontend/src/pages/DashboardPage.tsx), [ProfilePage.tsx](../../frontend/src/pages/ProfilePage.tsx), [PlansPage.tsx](../../frontend/src/pages/PlansPage.tsx), [admin pages](../../frontend/src/pages/admin) |
| FastAPI entrypoint, `/api/v1`, middleware và health check | [main.py](../../backend/main.py), [routes/__init__.py](../../backend/app/routes/__init__.py) |
| Google ID token verification, guest login, JWT và kiểm tra vai trò | [auth_routes.py](../../backend/app/routes/auth_routes.py), [security.py](../../backend/app/utils/security.py) |
| API luyện tập / thi thử và orchestration phiên thi | [speech_routes.py](../../backend/app/routes/speech_routes.py), [test_routes.py](../../backend/app/routes/test_routes.py), [test_service.py](../../backend/app/services/test_service.py) |
| Content, custom questions, profile, history và dashboard | [practice_routes.py](../../backend/app/routes/practice_routes.py), [topic_routes.py](../../backend/app/routes/topic_routes.py), [question_routes.py](../../backend/app/routes/question_routes.py), [user_routes.py](../../backend/app/routes/user_routes.py), [dashboard_service.py](../../backend/app/services/dashboard_service.py) |
| Wallet, plan, trial, yêu cầu nâng gói và admin duyệt thủ công | [token_service.py](../../backend/app/services/token_service.py), [trial_service.py](../../backend/app/services/trial_service.py), [billing_routes.py](../../backend/app/routes/billing_routes.py), [admin_routes.py](../../backend/app/routes/admin_routes.py) |
| Điều phối và lưu kết quả assessment | [assessment_service.py](../../backend/app/services/assessment_service.py) |
| WAV 16 kHz mono; authoritative transcript; relevance embeddings / reasoning | [audio_preprocessor.py](../../backend/app/services/audio_preprocessor.py), [whisper_service.py](../../backend/app/services/whisper_service.py), [gatekeeper_service.py](../../backend/app/services/gatekeeper_service.py) |
| Chẩn đoán nội bộ, LLM provider được chọn và tính band | [acoustic_service.py](../../backend/app/services/acoustic_service.py), [llm_service.py](../../backend/app/services/llm_service.py), [scoring_service.py](../../backend/app/services/scoring_service.py) |
| Các lớp / DTO và ORM dùng trong Code view | [assessment.py](../../backend/app/models/assessment.py), [audio.py](../../backend/app/models/audio.py), [sqlalchemy_models.py](../../backend/app/models/sqlalchemy_models.py) |
| SQL Server qua SQLAlchemy / pyodbc; các bảng nghiệp vụ | [database.py](../../backend/app/core/database.py), [config.py](../../backend/app/core/config.py), [sqlalchemy_models.py](../../backend/app/models/sqlalchemy_models.py) |
| Blob upload, SAS URL và kiểm tra chủ sở hữu practice answer | [blob_service.py](../../backend/app/services/blob_service.py), [audio_routes.py](../../backend/app/routes/audio_routes.py) |
| Docker backend, Railway target và cấu hình môi trường | [Dockerfile](../../backend/Dockerfile), [railway.toml](../../backend/railway.toml), [config.py](../../backend/app/core/config.py), [vite.config.ts](../../frontend/vite.config.ts) |

## Những điểm cần đọc đúng theo triển khai hiện tại

1. **Transcription và LLM là hai vai trò khác nhau.** `WhisperService` gọi OpenAI cho transcript chính thức. Giá trị mặc định trong config là `gpt-transcribe`; `whisper-1` là nhánh tương thích có yêu cầu timestamp từ/đoạn. Sơ đồ ghi giá trị đang có trong code, không xác nhận khả dụng của model trên tài khoản bên ngoài. `LLM_PROVIDER` mặc định là Gemini, còn OpenAI / DeepSeek / Groq là các lựa chọn khác. [Config](../../backend/app/core/config.py), [transcription](../../backend/app/services/whisper_service.py), [LLM](../../backend/app/services/llm_service.py)
2. **Gatekeeper có đường gọi Gemini riêng.** Khi có Gemini client, nó dùng embeddings và cosine similarity; trường hợp trung gian, thiếu client hoặc lỗi embeddings sẽ dùng LLM reasoning theo provider đã chọn. Lỗi reasoning hiện trả về cho phép tiếp tục với điểm cơ sở. Vì vậy chọn một LLM khác không tự loại bỏ mọi đường gọi Gemini. [Gatekeeper](../../backend/app/services/gatekeeper_service.py)
3. **Không có Azure Speech trong pipeline đang chạy.** `AcousticService` tính proxy từ bằng chứng transcription, có fallback khi thiếu timing/confidence và ghi `diagnostic_only`. Khóa API `azure_pronunciation` là tên tương thích cũ (cột DB tương ứng nay là `speech_diagnostics`); không chứng minh có dịch vụ Azure Pronunciation hay đánh giá phoneme. Band phát âm hiện là chẩn đoán chưa hiệu chuẩn. [Acoustic diagnostics](../../backend/app/services/acoustic_service.py), [assessment](../../backend/app/services/assessment_service.py)
4. **Lượt practice của registered user bị trừ token trước validation.** Route tạo session rồi mới chạy pipeline. Nếu lạc đề, pipeline trả kết quả zero-band trước upload và lưu answer; route không hoàn token trong nhánh này. Guest practice truyền `db=None`, không upload/lưu answer và tăng trial sau khi pipeline trả về. Mock exam trừ token tại `/test/start`, không trừ lại trong từng lần submit answer. [Speech routes](../../backend/app/routes/speech_routes.py), [token service](../../backend/app/services/token_service.py), [assessment](../../backend/app/services/assessment_service.py), [test routes](../../backend/app/routes/test_routes.py)
5. **Blob Storage là tùy chọn.** Upload có thể trả `None` khi thiếu cấu hình hoặc lỗi. `audio_url` trong kết quả assessment thực tế nhận blob name, không phải SAS URL. Backend có `/audio/{answer_id}` kiểm tra quyền rồi tạo SAS URL, nhưng frontend hiện chưa gọi endpoint này; sơ đồ không vẽ luồng SPA phát trực tiếp từ Blob như một tích hợp đang hoạt động. [Blob service](../../backend/app/services/blob_service.py), [assessment](../../backend/app/services/assessment_service.py), [audio routes](../../backend/app/routes/audio_routes.py), [AudioPlayer](../../frontend/src/components/audio/AudioPlayer.tsx), [feedback](../../frontend/src/components/feedback/FeedbackPanel.tsx)
6. **Billing duyệt thủ công.** API lưu yêu cầu subscription và admin approve/reject; không có tích hợp payment gateway được thể hiện trong các route này. [Billing](../../backend/app/routes/billing_routes.py), [admin](../../backend/app/routes/admin_routes.py)
7. **Deployment là cấu hình có căn cứ, chưa phải khảo sát production.** Repo có Dockerfile backend và `railway.toml`; không xác nhận được frontend host, region, số replica hay ingress. HTTPS từ frontend được ghi là giả định production; local development dùng Vite 5173 và API 8000. [Dockerfile](../../backend/Dockerfile), [Railway](../../backend/railway.toml), [Vite](../../frontend/vite.config.ts), [start.sh](../../start.sh)

## Chú giải

| Ký pháp | Ý nghĩa |
|---|---|
| Hình người xanh lá | Vai trò người dùng |
| Hộp xanh dương, nhãn `[Software System]` / `[Container]` | Phần tử đang mô tả; nhãn xác định mức trừu tượng |
| Hộp xám, nhãn `[External Software System]` | Hệ thống ngoài LexiLearn |
| Hình trụ | Kho dữ liệu |
| Hộp có tab | Component bên trong một container |
| Khung bao có tên | Ranh giới system/container; Deployment dùng node lồng nhau |
| Mũi tên nét đứt ở static view | Nguồn sử dụng / gọi đích; nhãn mô tả hành động, tra mã `Rxx` trong bảng quan hệ dưới ảnh |
| Hình thoi đặc ở Code view | Đối tượng sở hữu instance hoặc model chứa model khác |
| Mũi tên nét chấm ở Code view | Quan hệ sử dụng / kiểu trả về |
| Dynamic sequence: nét liền / nét đứt | Gọi / trả kết quả; số và các nhánh thể hiện thứ tự chạy |

Các viết tắt: SPA = single-page application; API = application programming interface; JWT = JSON Web Token; STT = speech to text; LLM = large language model; ORM = object-relational mapping; ODBC = Open Database Connectivity; TDS = Tabular Data Stream; SAS = shared access signature; WAV / PCM = định dạng audio / pulse-code modulation; FC = fluency and coherence; LR = lexical resource; GRA = grammatical range and accuracy; PRON = pronunciation; DTO = data transfer object. HTTP(S) chỉ HTTP khi local hoặc HTTPS khi được cấu hình production, không khẳng định mọi môi trường đã bật TLS.

## Render và kiểm tra

Cần Java, PlantUML và Graphviz có sẵn trong môi trường. Chạy từ root repository:

```bash
plantuml -failfast2 -tsvg 'docs/architecture/*c4*.puml'
plantuml -failfast2 -tpng 'docs/architecture/*c4*.puml'
```

Trên máy macOS/Homebrew gặp lỗi GUI/font khi chạy wrapper, dùng Java headless. Đặt giới hạn ảnh đủ lớn cho các view nhiều quan hệ:

```bash
export PLANTUML_LIMIT_SIZE=8192
java -Djava.awt.headless=true \
  -jar /opt/homebrew/opt/plantuml/libexec/plantuml.jar \
  -failfast2 -tsvg 'docs/architecture/*c4*.puml'
java -Djava.awt.headless=true \
  -jar /opt/homebrew/opt/plantuml/libexec/plantuml.jar \
  -failfast2 -tpng 'docs/architecture/*c4*.puml'
```

Các liên kết `[hidden]` trong nguồn chỉ cố định tầng và thứ tự hộp, không phải dependency. Quan hệ `[norank]` vẫn được vẽ nhưng không tự đảo bố cục. Khi thêm/xóa quan hệ, cập nhật cả mã `Rxx` và dòng tương ứng trong legend.

Khi thay đổi kiến trúc, cập nhật nguồn `.puml`, bảng đối chiếu và render lại cả SVG/PNG. Kiểm tra syntax/render, phạm vi từng mức, nhãn hướng mũi tên, liên kết tài liệu và bố cục ảnh. Chi tiết checklist C4 chính thức có trong [ghi chú nghiên cứu](c4-research.md#checklist-trước-khi-công-bố).

Các sơ đồ `01`–`05` cũ là tài liệu riêng trong workspace; bộ C4 này không dựa vào chúng để suy ra kiến trúc hiện tại.

## Kết quả đối chiếu mẫu C4

Đã kiểm tra cả 8 sơ đồ theo [notation](https://c4model.com/diagrams/notation) và [review checklist](https://c4model.com/diagrams/checklist) chính thức. C4 không quy định bố cục hoặc bảng màu cố định; cách xếp tầng và đường nối vuông góc ở đây là lựa chọn trình bày cho codebase này.

| Hạng mục | Kết quả rà soát |
|---|---|
| Phạm vi C1–C4 | Phân biệt system, container, component; nhóm Assessment thu gọn được ghi rõ; Code view giới hạn vào Assessment Orchestrator |
| Quan hệ | Mỗi đường nối có nhãn ngắn có nghĩa và mã đối chiếu bảng chi tiết; giao tiếp giữa container có công nghệ/giao thức |
| Chú giải độc lập | Bổ sung công nghệ component, viết tắt, hình, màu, viền, kích thước và ký pháp UML/sequence ngay trong ảnh |
| Dynamic | Các bước có thứ tự, nhánh có điều kiện; màu actor/provider khớp chú giải |
| Deployment | Instance ánh xạ lên node trong một môi trường; giới hạn bằng chứng production được ghi rõ |
| Bố cục và xuất ảnh | Static view dùng đường ngang/dọc, thứ tự tầng cố định; kiểm tra bản render SVG và PNG |

Chi tiết phát hiện và cách sửa nằm trong [nghiên cứu — đối chiếu sau render](c4-research.md#đối-chiếu-sau-render-2026-11-04).
