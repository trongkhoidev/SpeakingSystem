# Đặc Tả Động Lực Kiến Trúc Hệ Thống (Architectural Drivers Specification)
## Hệ Thống Đánh Giá Năng Lực Nói Trực Tuyến — LexiLearn Speaking System

---

> **Phương pháp luận & Tiêu chuẩn:** Tuân thủ chuẩn mực của Viện Kỹ nghệ Phần mềm (Software Engineering Institute - SEI) và Giáo trình Kiến trúc & Thiết kế Phần mềm CMU-SE 403 (Carnegie Mellon University).  
> **Phân loại tài liệu:** Tài liệu Thiết kế Kiến trúc Cốt lõi (Core Architectural Artifact).  
> **Phạm vi hệ thống:** Phân hệ Thu nhận Tín hiệu Âm thanh (Audio Ingestion), Gỡ băng Lời nói Tự động (Speech-to-Text Transcription), Đánh giá Ngôn ngữ Bằng Trí tuệ Nhân tạo (AI-driven Linguistic Assessment), và Hạ tầng Triển khai Đám mây Container hóa.

---

## 1. Tổng Quan Hệ Thống và Mục Tiêu Nghiệp Vụ (System Overview & Business Context)

### 1.1. Bối cảnh Hệ thống
**LexiLearn Speaking System** là phân hệ cốt lõi trong hệ sinh thái giáo dục số LexiLearn, cung cấp giải pháp luyện thi và đánh giá tự động kỹ năng Nói tiếng Anh theo chuẩn khảo thí quốc tế (IELTS Speaking). Hệ thống phục vụ học viên thông qua quy trình: thu nhận tín hiệu âm thanh trực tiếp từ người học, chuyển đổi lời nói thành văn bản gỡ băng (transcript), và áp dụng các mô hình ngôn ngữ lớn (LLM) để phân tích, phản hồi và chấm điểm đa tiêu chí (Độ phong phú từ vựng, Độ chính xác và đa dạng ngữ pháp, Độ trôi chảy và mạch lạc, Mức độ đáp ứng yêu cầu đề bài).

Mục tiêu chiến lược của hệ thống bao gồm:
1. **Độ tin cậy sư phạm (Pedagogical Validity & Trust):** Phản ánh trung thực năng lực thực tế của thí sinh. Bản gỡ băng tuyệt đối không được tự động sửa lỗi (autocorrect / hallucinate) làm đẹp phát ngôn của học viên; toàn bộ các từ đệm (*um, uh*), hiện tượng ngập ngừng, lặp từ, vấp váp và các lỗi ngữ pháp thực tế phải được bảo toàn nguyên trạng để làm bằng chứng đánh giá khách quan.
2. **Hiệu quả kinh tế bền vững (Cost Efficiency & Unit Economics):** Kiểm soát tối đa chi phí xử lý trên từng đơn vị thời gian âm thanh (mục tiêu dịch vụ gỡ băng $\le$ 0.30 USD / giờ âm thanh), tạo nền tảng định giá dịch vụ cạnh tranh và đảm bảo biên lợi nhuận hoạt động ổn định khi quy mô người dùng tăng trưởng.
3. **Trải nghiệm học tập tương tác (Interactive User Experience):** Duy trì độ trễ phản hồi toàn diện trong ngưỡng tiêu chuẩn của một phiên tương tác trực tuyến (Tổng thời gian xử lý toàn pipeline $\le$ 30 giây cho câu trả lời tiêu chuẩn), bảo đảm nhịp độ tư duy và động lực học tập của người học.
4. **Độc lập công nghệ và Phòng ngừa rủi ro nhà cung cấp (Vendor Independence):** Bảo vệ vòng đời hệ thống trước các biến động về chính sách giá, sự thay đổi giao thức kết nối hoặc lộ trình khai tử mô hình (model deprecation) từ các nhà cung cấp nền tảng AI độc quyền.

### 1.2. Nguyên tắc Kiến trúc về Đánh giá Phát âm
Hệ thống thiết lập nguyên tắc phân định trách nhiệm sư phạm nghiêm ngặt: **Độ tin cậy nhận dạng của động cơ ASR (Speech-to-Text Confidence Score) không được sử dụng để đại diện cho Điểm số Phát âm chuẩn (Pronunciation Band Score)**. 
Khi phân hệ chưa tích hợp động cơ phân tích âm học ở cấp độ âm vị (Phoneme-level Acoustic Engine) đã qua kiểm định chuyên sâu, mọi chỉ báo âm học chỉ đóng vai trò chẩn đoán tham khảo và bắt buộc phải đi kèm thuộc tính định danh trạng thái `diagnostic_only=true`.

---

## 2. Phân Tích Các Bên Liên Quan và Mối Quan Tâm (Stakeholder Analysis & Concerns)

Theo phương pháp luận kiến trúc SEI, kiến trúc phần mềm là sự thỏa hiệp có chủ đích nhằm giải quyết hài hòa các mối quan tâm cốt lõi của các bên liên quan trong hệ thống:

| Bên liên quan (Stakeholder) | Vai trò hệ thống | Mối quan tâm kiến trúc trọng yếu (Architectural Concerns) |
|---|---|---|
| **Học viên (Learners)** | Người dùng trực tiếp thực hiện bài luyện nói | - Bản gỡ băng thể hiện chính xác từng từ đã phát âm, không bị chấm sai do ảnh hưởng bởi ngữ điệu bản địa (Vietnamese Accent).<br>- Thời gian nhận kết quả phản hồi nhanh chóng, không gây gián đoạn dòng suy nghĩ.<br>- Bản ghi âm và dữ liệu kết quả học tập được bảo mật riêng tư tuyệt đối. |
| **Giáo viên & Chuyên gia Học thuật (Academic Staff)** | Thẩm định chất lượng và hỗ trợ người học | - Khả năng truy vết toàn diện (Full Traceability) giữa âm thanh gốc, bản gỡ băng nguyên văn và các tiêu chí chấm điểm chi tiết.<br>- Tính minh bạch của hệ thống đối với những đoạn tín hiệu âm thanh chưa chắc chắn thay vì đưa ra kết luận thiếu căn cứ. |
| **Chủ sản phẩm & Ban Quản trị (Product Management)** | Định hướng sản phẩm và hiệu quả tài chính | - Đơn vị chi phí xử lý (Unit Cost per Minute) duy trì ở mức tối ưu, dễ dàng dự báo ngân sách vận hành.<br>- Ngăn chặn nguy cơ phụ thuộc công nghệ vào một đối tác duy nhất (Zero Vendor Lock-in). |
| **Nhóm Phát triển Hệ thống (Software Engineers)** | Xây dựng, bảo trì và tiến hóa phần mềm | - Cấu trúc phân lớp tách bạch, lỏng lẻo (Loosely Coupled); dễ dàng bổ sung hoặc thay thế các nhà cung cấp dịch vụ ngoại vi qua cơ chế cấu hình.<br>- Giao diện lập trình (API Contracts) ổn định, có hạ tầng kiểm thử tự động và đo lường giám sát hoàn chỉnh. |
| **Kỹ sư Vận hành & Hạ tầng (Operations / SRE)** | Bảo đảm tính sẵn sàng và ổn định | - Quy trình đóng gói và phát hành tự động hóa hoàn toàn trên nền tảng container, có khả năng quay lui tức thì (Instant Rollback) khi xảy ra sự cố.<br>- Cơ chế giám sát phân biệt rõ ràng giữa trạng thái sống của dịch vụ nội bộ (Liveness) và mức độ sẵn sàng của các dịch vụ đám mây ngoại vi (Readiness). |
| **Chuyên viên An toàn Thông tin & Pháp lý (Security & Compliance)** | Kiểm soát tuân thủ dữ liệu cá nhân | - Dữ liệu âm thanh giọng nói và bài làm cá nhân phải được kiểm soát quyền truy cập chặt chẽ, không bị rò rỉ.<br>- Tuyệt đối không để lộ thông tin chứng thực (API credentials, secret keys) trong hệ thống mã nguồn và nhật ký vận hành. |

---

## 3. Ràng Buộc Kiến Trúc (Architectural Constraints)

Theo giáo trình CMU-SE 403, ràng buộc kiến trúc là các quyết định thiết kế đã được định trước hoặc các giới hạn ngoại cảnh bắt buộc tuân thủ. Ràng buộc đóng vai trò như các **"bức tường chịu lực" (load-bearing walls)** giới hạn không gian thiết kế của kiến trúc sư và không cần xếp hạng ưu tiên vì bắt buộc phải thỏa mãn 100%.

### 3.1. Ràng buộc Kỹ thuật (Technical Constraints)
* **CON-T01 (Nền tảng Công nghệ Chủ đạo):** Phân hệ backend bắt buộc phát triển trên môi trường **Python 3.11**, sử dụng nền tảng web bất đồng bộ **FastAPI**, tầng trừu tượng cơ sở dữ liệu **SQLAlchemy**, và hệ quản trị cơ sở dữ liệu quan hệ **Microsoft SQL Server**. Giao diện người dùng phía client được xây dựng trên nền tảng **React** kết hợp **TypeScript**.
* **CON-T02 (Môi trường Thực thi & Tiện ích Chuyển mã):** Hệ thống vận hành trong môi trường container hóa (Docker) trên nền tảng đám mây PaaS, tích hợp sẵn tiện ích hệ thống **FFmpeg** phục vụ tác vụ chuẩn hóa tín hiệu âm thanh trực tiếp trên tài nguyên cục bộ của tiến trình.
* **CON-T03 (Giới hạn Kích thước & Độ dài Tín hiệu Đầu vào):** Giao diện nhận dạng giọng nói ngoại vi áp đặt trần dung lượng tệp tải lên tối đa là 25 MB. Kiến trúc hệ thống bắt buộc phải thiết lập chốt chặn kiểm tra tại biên tiếp nhận (Boundary Validation) đối với độ dài âm thanh từ **1 giây đến 600 giây (10 phút)**.
* **CON-T04 (Tương thích Ngược Lược đồ Dữ liệu Lịch sử):** Cơ sở dữ liệu hiện hữu lưu trữ các trường dữ liệu lịch sử phản ánh định danh nhà cung cấp cũ. Kiến trúc phiên bản hiện tại phải duy trì tính tương thích nhị phân và dữ liệu với các cấu trúc này nhằm đảm bảo tính liên tục của ứng dụng client, phân tách việc tái cấu trúc tên trường thành một đợt cập nhật độc lập có kiểm soát.
* **CON-T05 (Kế hoạch Vòng đời Mô hình Trí tuệ Nhân tạo Ngoại vi):** Mô hình nhận dạng giọng nói thế hệ cũ `whisper-1` chính thức bước vào lộ trình khai tử (dự kiến ngừng hoạt động hoàn toàn vào tháng 02/2027). Kiến trúc bắt buộc chuyển dịch toàn bộ sang mô hình thế hệ mới `gpt-transcribe`; việc mô hình mới chưa cung cấp nhãn thời gian chi tiết từng từ (word-level timestamps) phải được xử lý ở tầng logic kiến trúc như trạng thái khuyết thiếu bằng chứng âm học, không được phép làm gián đoạn pipeline xử lý.
* **CON-T06 (Phân lập Cơ chế Kiểm tra Sức khỏe Hệ thống):** Tình trạng thiếu hụt hạn mức tín dụng (credit) hoặc lỗi kết nối tới nhà cung cấp AI phải phản hồi mã lỗi dịch vụ tương ứng (HTTP 502/503) cho từng yêu cầu nghiệp vụ cụ thể. Điểm thăm dò sức khỏe cơ bản (Liveness Probe) của container không được phụ thuộc trực tiếp vào trạng thái kết nối ngoại vi nhằm tránh gây ra hiện tượng khởi động lại vòng lặp vô tận (CrashLoopBackOff).

### 3.2. Ràng buộc Nghiệp vụ và Kinh doanh (Business Constraints)
* **CON-B01 (Trần Chi phí Dịch vụ Gỡ băng):** Đơn vị chi phí trực tiếp cho tác vụ Speech-to-Text không được vượt quá ngưỡng **0.30 USD / giờ âm thanh**. Mọi giải pháp công nghệ có mức chi phí cao hơn (tiêu biểu như các dịch vụ nhận dạng thời gian thực thương mại ở mức xấp xỉ 1.00 USD / giờ) không được phép nằm trên luồng xử lý chính.
* **CON-B02 (Tối ưu Hóa Nguồn lực Quản trị Hạ tầng):** Hệ thống tận dụng tối đa các dịch vụ nền tảng đám mây được quản lý (Managed PaaS, Cloud Object Storage) để tập trung nguồn lực kỹ thuật vào việc nâng cao chất lượng thuật toán sư phạm, giảm thiểu chi phí bảo trì máy chủ vật lý.
* **CON-B03 (Bảo vệ và Sử dụng Dữ liệu Học viên Đúng mục đích):** Dữ liệu âm thanh của học viên không được lưu trữ trên các môi trường công cộng không kiểm soát và không được cung cấp cho bên thứ ba để huấn luyện các mô hình AI dùng chung mà không có sự đồng thuận từ người học.

---

## 4. Yêu Cầu Chức Năng Có Ý Nghĩa Kiến Trúc (Architecturally Significant Functional Requirements - ASFRs)

Theo chuẩn mực CMU-SE 403, ASFRs là tập hợp các yêu cầu chức năng cốt lõi có tác động trực tiếp và mang tính định hình cấu trúc module, luồng dữ liệu và ranh giới giao tiếp của hệ thống:

* **ASFR-01 (Thu nhận và Kiểm Thẩm tra Tín hiệu Âm thanh Đầu vào):** Tiếp nhận luồng dữ liệu âm thanh ở các định dạng phổ biến từ trình duyệt client (WebM, WAV, MP4, OGG); thực thi kiểm tra tính hợp lệ tại biên (Boundary Validation) về định dạng nhị phân, tính toàn vẹn và giới hạn thời lượng cho phép (1 đến 600 giây).
* **ASFR-02 (Chuẩn hóa Luồng Tín hiệu Âm thanh Đồng nhất):** Tự động chuyển đổi các định dạng âm thanh đa dạng thu được từ phía người dùng thành luồng tín hiệu âm thanh tiêu chuẩn công nghiệp: định dạng **WAV, kênh đơn (mono), tần số lấy mẫu 16.000 Hz (16 kHz)** thông qua tiến trình chuyển mã nội bộ trước khi chuyển tiếp cho động cơ gỡ băng.
* **ASFR-03 (Gỡ băng Lời nói Giữ nguyên Trạng thái Tự nhiên - Verbatim STT):** Sản sinh văn bản gỡ băng tiếng Anh phản ánh chân thực tối đa phát ngôn thực tế của người học; bảo toàn nguyên trạng các yếu tố ngôn ngữ tự nhiên bao gồm từ đệm (*um, uh, you know*), hiện tượng ngập ngừng, lặp từ, tự ngắt lời và toàn bộ lỗi sai cấu trúc ngữ pháp nguyên bản.
* **ASFR-04 (Bổ trợ Ngữ cảnh Định hướng Bài thi Chuyên biệt):** Tích hợp thông tin chủ đề bài thi và câu hỏi khảo thí làm gợi ý ngữ cảnh (Contextual Hinting) cho động cơ gỡ băng nhằm nâng cao độ chính xác nhận diện các thuật ngữ chuyên biệt và tên riêng địa danh, đồng thời thiết lập ranh giới nghiêm ngặt ngăn chặn mô hình AI tự ý hiệu đính câu trả lời.
* **ASFR-05 (Ghi nhận Nhật ký Bằng chứng Nhận dạng - Audit Trail):** Lưu giữ toàn diện dữ liệu chẩn đoán của từng phiên gỡ băng bao gồm định danh nhà cung cấp dịch vụ, phiên bản mô hình, thời lượng tín hiệu, độ trễ xử lý và toàn bộ gói siêu dữ liệu bằng chứng âm học phục vụ công tác thanh tra và kiểm chuẩn học thuật.
* **ASFR-06 (Phân tích và Đánh giá Năng lực Ngôn ngữ Độc lập):** Thực hiện thẩm định mức độ phù hợp chủ đề (Topic Relevance) và đánh giá độc lập ba tiêu chí chấm thi IELTS Speaking chuẩn (Vốn từ vựng, Ngữ pháp, Độ trôi chảy) dựa trên văn bản gỡ băng thông qua mô hình ngôn ngữ lớn (LLM); tách bạch hoàn toàn logic đánh giá ngôn ngữ với tiến trình gỡ băng âm thanh.
* **ASFR-07 (Lưu trữ và Truy xuất Kết quả Tối ưu):** Đẩy tệp âm thanh đã chuẩn hóa lên hệ thống lưu trữ đối tượng đám mây; ghi nhận kết quả đánh giá vào cơ sở dữ liệu quan hệ kèm mã định danh bất biến (Idempotency Key), đảm bảo học viên có thể xem lại kết quả tức thì mà không phải kích hoạt lại tiến trình AI.
* **ASFR-08 (Hoán đổi Động cơ AI Thông qua Cấu hình Động):** Cung cấp khả năng thay đổi nhà cung cấp nhận dạng âm thanh hoặc phiên bản mô hình thông qua cơ chế biến môi trường runtime, không làm thay đổi hợp đồng giao tiếp API với client và không làm xáo trộn cấu trúc lược đồ dữ liệu bền vững.

---

## 5. Thuộc Tính Chất Lượng và Kịch Bản Kiểm Thử Chuẩn SEI (Quality Attributes & Scenarios)

> **Căn cứ Giáo trình CMU-SE 403 & Tiêu chuẩn SEI:**
> - Một thuộc tính chất lượng chỉ thực sự có ý nghĩa kỹ thuật khi nó được định lượng hóa thông qua các kịch bản cụ thể (Quality Attribute Scenarios).
> - **Mỗi thuộc tính chất lượng dưới đây đều đi kèm luận giải chi tiết lý do lựa chọn (Rationale)** xuất phát từ yêu cầu kinh doanh và rủi ro kỹ thuật của hệ thống.
> - **Mỗi thuộc tính chất lượng được mô tả bằng ít nhất 3 kịch bản kiểm thử độc lập**, mỗi kịch bản đáp ứng đủ 6 thành phần chuẩn mực:
>   1. **Source of Stimulus (Nguồn kích thích):** Chủ thể khởi tạo kích thích lên hệ thống.
>   2. **Stimulus (Tác nhân kích thích):** Sự kiện hoặc điều kiện tác động đến hệ thống.
>   3. **Artifact / System Element (Thành phần hệ thống chịu tác động):** Cấu phần hoặc phân hệ trực tiếp xử lý kích thích.
>   4. **Environment (Môi trường & Trạng thái hoạt động):** Điều kiện của hệ thống khi sự kiện phát sinh.
>   5. **Response (Phản ứng của hệ thống):** Hành vi hoặc chuỗi xử lý của hệ thống trước kích thích.
>   6. **Response Measure (Thước đo phản ứng định lượng):** Tiêu chuẩn định lượng kiểm chứng mức độ thỏa mãn của phản ứng.
> - Độ ưu tiên được lượng hóa theo Cây Tiện ích (Utility Tree): `(Tầm quan trọng nghiệp vụ [H/M/L], Độ phức tạp kiến trúc [H/M/L])`.

---

### QA-01: Transcription Correctness & Verbatim Fidelity (Độ Chính Xác và Tính Chân Thực của Bản Gỡ Băng)
* **Mức độ ưu tiên Utility Tree:** `(H, H)` — Sống còn đối với nghiệp vụ, Độ phức tạp và rủi ro kiến trúc ở mức rất cao.
* **Lý do Lựa chọn (Rationale):**
  Trong một giải pháp khảo thí và luyện thi tự động như LexiLearn Speaking System, bản gỡ băng lời nói là nền tảng đầu vào duy nhất cho toàn bộ quá trình phân tích ngôn ngữ tiếp theo.
  - Nếu bản gỡ băng có tỷ lệ lỗi nhận dạng cao (Word Error Rate lớn), các tiêu chí đánh giá về độ phong phú từ vựng và độ chính xác ngữ pháp sẽ bị suy diễn sai lệch nghiêm trọng, làm sụp đổ hoàn toàn tính khách quan sư phạm và hủy hoại niềm tin của người học.
  - Nguy hiểm hơn, các mô hình ASR thế hệ mới có khuynh hướng tự động "chuẩn hóa" câu văn (autocorrect/hallucination) để câu nói trở nên mượt mà. Hiện tượng này vô tình xóa bỏ các lỗi ngữ pháp thực tế, từ đệm ngập ngừng (*um, uh*) hoặc các câu nói dở dang của học viên, dẫn đến việc mô hình LLM chấm điểm cao ảo so với năng lực thật.
  - Đối tượng học viên tại thị trường mục tiêu (Việt Nam) có đặc trưng ngữ âm địa phương (Vietnamese Accent), thường xuyên phát âm thiếu âm đuôi (*ending sounds*) và nói xen lẫn các thực thể tên riêng, địa danh bản địa. Vì vậy, khả năng nhận dạng chính xác và trung thực tuyệt đối là động lực kiến trúc hàng đầu chi phối việc lựa chọn mô hình, chiến lược tiền xử lý âm thanh và kỹ thuật prompt engineering.

#### Kịch bản QA-01.1: Nhận dạng lời nói trong điều kiện phòng học yên tĩnh với phát âm chuẩn
* **Source of Stimulus:** Thí sinh có năng lực phát âm tương đối chuẩn xác, thu âm bài thi trong môi trường học tập yên tĩnh.
* **Stimulus:** Gửi tệp âm thanh câu trả lời bài thi có độ dài từ 90 đến 120 giây với chất lượng âm thanh rõ nét.
* **Artifact:** Phân hệ Tiền xử lý Tín hiệu Âm thanh và Bộ điều hợp Nhận dạng Giọng nói.
* **Environment:** Trạng thái hệ thống vận hành bình thường.
* **Response:** Hệ thống chuẩn hóa tín hiệu, trích xuất văn bản gỡ băng phản ánh chính xác cấu trúc ngữ pháp và từ vựng của thí sinh, không làm biến dạng ngữ nghĩa bài nói.
* **Response Measure:** Tỷ lệ lỗi từ (Word Error Rate - WER) $\le 8\%$; Tỷ lệ nhận diện chính xác các từ vựng chuyên ngành theo chủ đề bài thi đạt $\ge 95\%$; không xảy ra hiện tượng mất câu.

#### Kịch bản QA-01.2: Nhận dạng phát ngôn tiếng Anh có ảnh hưởng bởi ngữ điệu địa phương và chứa tên riêng bản địa
* **Source of Stimulus:** Thí sinh có ngữ điệu tiếng Anh mang đặc trưng ngữ âm tiếng Việt, trả lời câu hỏi có chứa các danh từ riêng bản địa (địa danh, món ăn, danh nhân văn hóa) trong điều kiện môi trường có tạp âm nền vừa phải (quạt gió, âm thanh phòng học thông thường).
* **Stimulus:** Gửi bài thi nói độ dài 180 giây chứa các danh từ riêng gắn liền ngữ cảnh văn hóa Việt Nam (ví dụ các địa danh và nét văn hóa truyền thống).
* **Artifact:** Bộ Chuẩn hóa Âm thanh và Bộ điều hợp Nhận dạng Giọng nói có bổ trợ Ngữ cảnh Bài thi.
* **Environment:** Hệ thống vận hành bình thường, tín hiệu thu âm từ thiết bị micro thông dụng của người dùng.
* **Response:** Tầng tiền xử lý lọc bớt tạp âm băng thông thấp; hệ thống truyền mã chủ đề bài thi vào tham số gợi ý của bộ điều hợp để hỗ trợ động cơ ASR nhận diện chính xác tên riêng, ngăn chặn việc phiên âm sai thành các từ ngữ tiếng Anh vô nghĩa.
* **Response Measure:** Tỷ lệ WER $\le 15\%$ trên tập dữ liệu kiểm chuẩn đại diện cho người học trong nước; Tỷ lệ nhận diện chính xác các thực thể tên riêng hợp lệ (Named Entity Recall) $\ge 90\%$.

#### Kịch bản QA-01.3: Bảo toàn nguyên trạng các yếu tố ngập ngừng, từ đệm và lỗi sai ngữ pháp nguyên bản
* **Source of Stimulus:** Thí sinh ở trình độ cơ bản, nói ngập ngừng liên tục, sử dụng nhiều từ đệm và mắc các lỗi ngữ pháp điển hình về chia thì và hòa hợp chủ vị.
* **Stimulus:** Gửi bài thi ghi âm độ dài 60 giây chứa nhiều từ ngập ngừng (*"um, uh"*) và các cấu trúc ngữ pháp sai nguyên bản.
* **Artifact:** Bộ điều hợp Gỡ băng Nguyên văn và Phân hệ Đánh giá Ngôn ngữ Bằng AI.
* **Environment:** Hệ thống vận hành bình thường.
* **Response:** Động cơ gỡ băng duy trì chế độ phiên âm trung thực, tuyệt đối không tự động sửa lỗi ngữ pháp và bảo toàn đầy đủ các từ đệm; phân hệ đánh giá ngôn ngữ tiếp nhận chính xác lỗi thật của học viên để cung cấp nhận xét sư phạm thỏa đáng.
* **Response Measure:** Tỷ lệ tự động sửa lỗi ngoài ý muốn (Autocorrect False Positive Rate) $\le 2\%$; $100\%$ các từ đệm và hiện tượng ngắt quãng tự sửa lời được lưu lại trong văn bản gỡ băng; không xuất hiện hiện tượng tạo từ ảo (Hallucination) khi có khoảng lặng kéo dài.

---

### QA-02: Performance & Interactive Latency (Hiệu Năng và Độ Trễ Phản Hồi Tương Tác)
* **Mức độ ưu tiên Utility Tree:** `(H, M)` — Quan trọng cao đối với trải nghiệm người dùng, Độ phức tạp kiến trúc ở mức trung bình.
* **Lý do Lựa chọn (Rationale):**
  LexiLearn là ứng dụng tự học có tính tương tác cao (Interactive Self-study Platform). Trải nghiệm học tập gắn liền với sự phản hồi tức thì:
  - Khi học viên vừa hoàn thành bài nói, nếu phải chờ đợi kết quả quá lâu (> 45 - 60 giây), sự tập trung và động lực học tập sẽ bị suy giảm rõ rệt; người dùng có xu hướng tải lại trang hoặc thoát khỏi ứng dụng, dẫn đến tỷ lệ rời bỏ bài học cao.
  - Về mặt quản trị tài nguyên, toàn bộ quy trình từ chuẩn hóa âm thanh, truyền dữ liệu qua mạng đến gọi các API trí tuệ nhân tạo bên ngoài là chuỗi tác vụ tiêu tốn nhiều thời gian. Nếu kiến trúc xử lý bất đồng bộ không được thiết kế tối ưu, hàng đợi tác vụ sẽ nhanh chóng bị tắc nghẽn (Queue Starvation) trong điều kiện tài nguyên container bị giới hạn.

#### Kịch bản QA-02.1: Độ trễ phản hồi tương tác đối với câu trả lời tiêu chuẩn dưới điều kiện tải bình thường
* **Source of Stimulus:** Học viên nộp bài luyện tập cho một câu hỏi thi tiêu chuẩn.
* **Stimulus:** 01 yêu cầu đánh giá bài thi với tệp âm thanh có độ dài chuẩn 60 giây được gửi tới cổng tiếp nhận của hệ thống.
* **Artifact:** Chuỗi xử lý toàn diện gồm Cổng tiếp nhận API, Bộ chuyển mã âm thanh, Bộ điều hợp gỡ băng, Cổng kiểm soát độ liên quan và Động cơ đánh giá ngôn ngữ.
* **Environment:** Hệ thống vận hành trong điều kiện tải bình thường (dưới 5 yêu cầu đồng thời).
* **Response:** Hệ thống tiếp nhận, chuyển mã tín hiệu, thực thi gỡ băng ngoại vi, kiểm tra độ liên quan đề bài, chấm điểm ba tiêu chí ngôn ngữ và phản hồi đầy đủ cấu trúc kết quả cho người dùng.
* **Response Measure:** Thời gian hoàn tất khâu gỡ băng (STT p95 Latency) $\le 8$ giây; Thời gian hoàn tất toàn bộ tiến trình trả kết quả về cho client (End-to-End p95 Latency) $\le 20$ giây.

#### Kịch bản QA-02.2: Năng lực đáp ứng tải đồng thời trong khung giờ cao điểm
* **Source of Stimulus:** Số lượng lớn học viên đồng loạt thực hiện bài thi trong khung giờ cao điểm buổi tối.
* **Stimulus:** 25 yêu cầu đánh giá bài nói đồng thời gửi về hệ thống, mỗi yêu cầu mang tệp âm thanh có độ dài trung bình 60 giây.
* **Artifact:** Hạ tầng điều phối tiến trình bất đồng bộ của ứng dụng backend và hồ bơi kết nối cơ sở dữ liệu (Connection Pool).
* **Environment:** Trạng thái tải đỉnh (Peak Load), hạ tầng thực thi hoạt động trong định mức tài nguyên định sẵn.
* **Response:** Hệ thống điều phối luồng xử lý bất đồng bộ (Async I/O), thực thi song song các tác vụ gỡ băng và đánh giá mà không làm sập tiến trình máy chủ, không làm tràn bộ nhớ đệm và không từ chối các yêu cầu hợp lệ.
* **Response Measure:** Tỷ lệ xử lý thành công đạt $100\%$; Độ trễ gỡ băng p95 $\le 15$ giây; Độ trễ phản hồi toàn pipeline p95 $\le 30$ giây; Tỷ lệ chiếm dụng tài nguyên tính toán không vượt ngưỡng an toàn của hạ tầng máy chủ.

#### Kịch bản QA-02.3: Cơ chế ngắt kết nối an toàn đối với các tệp âm thanh có độ dài tối đa (Timeout Guard)
* **Source of Stimulus:** Thí sinh nộp bài thi nói có độ dài chạm trần tối đa theo quy chuẩn (10 phút / 600 giây).
* **Stimulus:** Gửi bài thi âm thanh độ dài 600 giây (dung lượng nén tương đương 8 - 12 MB).
* **Artifact:** Bộ Chuyển mã Tín hiệu Nội bộ và Ứng dụng Khách giao tiếp API Gỡ băng Ngoại vi.
* **Environment:** Vận hành bình thường trong điều kiện đường truyền mạng quốc tế có độ biến động trễ.
* **Response:** Bộ chuyển mã tối ưu hóa tiến trình xử lý trên bộ nhớ đệm; ứng dụng khách thiết lập ngưỡng ngắt kết nối an toàn (Provider Timeout) ở mức 90 giây nhằm ngăn chặn hiện tượng phong tỏa tài nguyên vô hạn khi dịch vụ đám mây ngoại vi bị treo.
* **Response Measure:** Hoàn thành gỡ băng audio 600 giây trong thời gian $\le 45$ giây; Trong trường hợp đối tác ngoại vi không phản hồi sau 90 giây, hệ thống chủ động ngắt kết nối an toàn, giải phóng tài nguyên tiến trình và thông báo lỗi rõ ràng kèm cơ chế thử lại cho người học.

---

### QA-03: Cost Efficiency & Financial Predictability (Hiệu Quả Chi Phí và Khả Năng Dự Báo Tài Chính)
* **Mức độ ưu tiên Utility Tree:** `(H, M)` — Trọng yếu đối với tính khả thi tài chính của mô hình kinh doanh, Rủi ro kiến trúc trung bình.
* **Lý do Lựa chọn (Rationale):**
  Mô hình kinh doanh của các sản phẩm công nghệ giáo dục đòi hỏi chi phí cận biên trên mỗi lượt sử dụng (Marginal Cost per Session) phải được kiểm soát chặt chẽ:
  - Nếu tiếp tục sử dụng các dịch vụ nhận dạng giọng nói thương mại truyền thống tính cước theo luồng thời gian thực với chi phí cao (xấp xỉ **1.00 USD / giờ âm thanh**), tổng chi phí vận hành sẽ nhanh chóng vượt quá doanh thu thu được từ người học khi quy mô mở rộng.
  - Việc chuyển đổi kiến trúc sang mô hình gỡ băng tệp tối ưu chi phí (`gpt-transcribe`) với đơn giá **$0.0045/phút (tương đương 0.27 USD / giờ âm thanh)** giúp tiết kiệm hơn **$73\%$ chi phí nhận dạng lời nói**.
  - Tuy nhiên, kiến trúc phải thiết lập các rào chắn kỹ thuật ngăn chặn việc lãng phí tài nguyên: loại trừ các yêu cầu gọi trùng lặp (Duplicate Requests) do thao tác người dùng và xây dựng hệ thống giám sát cảnh báo tài chính để bảo đảm ngân sách vận hành luôn nằm trong tầm kiểm soát.

#### Kịch bản QA-03.1: Duy trì đơn giá xử lý trong định mức ngân sách khi lưu lượng đạt quy mô lớn
* **Source of Stimulus:** Toàn bộ cộng đồng người học tạo ra lưu lượng âm thanh tích lũy trong tháng.
* **Stimulus:** Hệ thống tiếp nhận và xử lý tổng cộng 2.000 giờ âm thanh bài thi trong một chu kỳ thanh toán.
* **Artifact:** Cấu phần Dịch vụ Nhận dạng Âm thanh cấu hình định tuyến mô hình tối ưu.
* **Environment:** Môi trường vận hành sản xuất.
* **Response:** Toàn bộ các yêu cầu trên đường dẫn thực thi chính (Critical Path) được định tuyến chính xác đến mô hình có chi phí tối ưu, không phát sinh bất kỳ yêu cầu nào định tuyến nhầm sang các dịch vụ đắt tiền ngoài danh mục.
* **Response Measure:** Tổng chi phí trực tiếp cho tác vụ nhận dạng âm thanh trong tháng $\le 540$ USD (tương đương đơn giá bình quân $\le 0.27$ USD / giờ âm thanh), thỏa mãn mục tiêu ngân sách $\le 0.30$ USD / giờ đề ra.

#### Kịch bản QA-03.2: Cơ chế ngăn chặn chi phí phát sinh do thao tác gửi yêu cầu trùng lặp (Idempotency Defense)
* **Source of Stimulus:** Người dùng nhấn nút nộp bài liên tục 3 lần trong khoảng thời gian ngắn do độ trễ đường truyền phía người dùng.
* **Stimulus:** 03 yêu cầu HTTP mang cùng một tệp âm thanh (trùng khớp chữ ký băm nhị phân) và cùng mã định danh phiên làm việc gửi tới cổng tiếp nhận của hệ thống.
* **Artifact:** Cổng Kiểm soát Tần suất và Bộ chặn Thẩm định Trùng lặp (Idempotency Interceptor).
* **Environment:** Môi trường vận hành bình thường.
* **Response:** Hệ thống ghi nhận chữ ký của yêu cầu đầu tiên; hai yêu cầu tiếp theo bị chặn lại tại tầng kiểm soát biên; hệ thống chia sẻ kết quả đang xử lý của yêu cầu đầu tiên hoặc từ chối tạo tiến trình mới, tuyệt đối không tạo thêm cuộc gọi trùng lặp tới nhà cung cấp AI ngoại vi.
* **Response Measure:** Tiết kiệm chính xác $66.7\%$ chi phí API phát sinh ngoài ý muốn (chỉ kích hoạt duy nhất 01 cuộc gọi ngoại vi cho phiên nộp bài đó); không phát sinh bản ghi trùng lặp trong cơ sở dữ liệu.

#### Kịch bản QA-03.3: Giám sát tốc độ tiêu hao ngân sách và kích hoạt cảnh báo ngưỡng tài chính tự động
* **Source of Stimulus:** Tiến trình kiểm soát ngân sách định kỳ trong hệ thống.
* **Stimulus:** Lưu lượng bài thi tăng đột biến khiến mức chi phí tiêu hao trong 24 giờ vượt quá $150\%$ so với định mức ngân sách ngày dự kiến.
* **Artifact:** Phân hệ Thu thập Dữ liệu Đo lường và Dịch vụ Phát thông báo Cảnh báo Tự động.
* **Environment:** Môi trường sản xuất trực tuyến.
* **Response:** Hệ thống tự động tính toán tổng thời lượng âm thanh đã xử lý từ nhật ký vận hành, phát hiện chỉ số chi phí vượt ngưỡng trần an toàn, tự động kích hoạt thông báo khẩn cấp tới kênh liên lạc quản trị kèm báo cáo chi tiết về phân bổ lưu lượng.
* **Response Measure:** Thông báo cảnh báo được gửi đi trong vòng dưới 05 phút kể từ thời điểm vượt ngưỡng; dữ liệu chi phí dự báo sai lệch dưới $1\%$ so với hóa đơn thực tế từ nhà cung cấp dịch vụ.

---

### QA-04: Availability, Reliability & Graceful Degradation (Độ Sẵn Sàng, Độ Tin Cậy và Khả Năng Suy Thoái Mềm)
* **Mức độ ưu tiên Utility Tree:** `(H, H)` — Trọng yếu đối với tính liên tục của dịch vụ, Rủi ro kiến trúc cao.
* **Lý do Lựa chọn (Rationale):**
  Hệ thống Speaking System phụ thuộc chặt chẽ vào các nền tảng đám mây và dịch vụ trí tuệ nhân tạo bên thứ ba (Dịch vụ ASR, Dịch vụ Lưu trữ Tệp, Cơ sở dữ liệu Đám mây). Các dịch vụ này nằm ngoài tầm kiểm soát trực tiếp của đội ngũ phát triển và luôn tiềm ẩn nguy cơ gián đoạn (Nghẽn mạng quốc tế, Mã lỗi 429 quá tải tần suất, Sự cố bảo trì dịch vụ 503, cạn kiệt tài khoản tín dụng):
  - Kiến trúc không được phép sụp đổ dây chuyền (Cascading Failure) khi một cấu phần ngoại vi gặp trục trặc.
  - Tuyệt đối không được che giấu lỗi bằng cách ghi nhận bản gỡ băng rỗng thành kết quả hợp lệ, vì điều này sẽ dẫn đến việc hệ thống chấm điểm 0 oan uổng cho thí sinh.
  - Hệ thống phải có khả năng suy thoái mềm (Graceful Degradation), cung cấp cơ chế thử lại có kiểm soát (Exponential Backoff Retry), cô lập lỗi và phân tách rõ ràng trạng thái hoạt động để đảm bảo tính sẵn sàng của toàn hệ thống.

#### Kịch bản QA-04.1: Xử lý sự cố nhà cung cấp AI phản hồi mã lỗi Giới hạn Tần suất (HTTP 429) hoặc Tạm ngừng Phục vụ (HTTP 503)
* **Source of Stimulus:** Cổng dịch vụ nhận dạng âm thanh của đối tác AI bên ngoài.
* **Stimulus:** Phản hồi mã lỗi HTTP 429 (Too Many Requests) hoặc HTTP 503 (Service Unavailable) khi hệ thống gửi yêu cầu gỡ băng.
* **Artifact:** Bộ điều hợp Gỡ băng tích hợp Chính sách Kháng lỗi và Tự động Thử lại (Resilience Retry Policy).
* **Environment:** Khung giờ cao điểm, dịch vụ đối tác ngoại vi gặp hiện tượng nghẽn tải cục bộ.
* **Response:** Hệ thống chặn bắt mã lỗi, kích hoạt chính sách thử lại tối đa 02 lần áp dụng thuật toán giãn cách thời gian lũy tiến ngẫu nhiên (Exponential Backoff with Jitter); nếu cả hai lần thử lại đều thất bại, hệ thống không ghi nhận transcript rỗng, chuyển trạng thái bài thi sang trạng thái lỗi tạm thời và phản hồi thông báo rõ ràng cho người học kèm cơ chế thi lại miễn phí.
* **Response Measure:** Tuyệt đối không lưu bản ghi kết quả rác vào cơ sở dữ liệu; Không phát sinh quá 02 lần gọi thử lại; Thời gian phản hồi thông báo cho người học $\le 12$ giây.

#### Kịch bản QA-04.2: Cô lập lỗi mất kết nối tầng lưu trữ khi tiến trình chấm điểm đã hoàn tất
* **Source of Stimulus:** Dịch vụ lưu trữ tệp đám mây hoặc hệ quản trị cơ sở dữ liệu gặp sự cố ngắt quãng kết nối mạng tạm thời trong 10 giây.
* **Stimulus:** Quá trình lưu trữ tệp âm thanh hoặc ghi nhận điểm số bài thi phát sinh ngoại lệ mất kết nối mạng.
* **Artifact:** Tầng Quản lý Giao dịch Dữ liệu (Transaction Manager) và Tầng Lưu trữ Bền vững của phân hệ backend.
* **Environment:** Môi trường sản xuất, hạ tầng mạng đám mây gặp sự cố định tuyến ngắn hạn.
* **Response:** Tầng quản lý giao dịch lập tức thực hiện thu hồi giao dịch (Rollback) an toàn; dữ liệu kết quả đánh giá được tạm lưu trong bộ nhớ đệm an toàn để xử lý đồng bộ bù; hệ thống ngăn chặn triệt để tình trạng dữ liệu mồ côi hoặc không nhất quán giữa tệp âm thanh và bảng điểm.
* **Response Measure:** Đảm bảo toàn vẹn dữ liệu $100\%$ theo nguyên lý ACID; Không làm mất mát dữ liệu đã chấm của người học; Tự động hoàn tất việc đồng bộ dữ liệu vào cơ sở dữ liệu khi kết nối được phục hồi trong vòng 30 giây.

#### Kịch bản QA-04.3: Cơ chế giám sát sức khỏe phân lập phục vụ điều phối hạ tầng (Liveness vs. Readiness Probes)
* **Source of Stimulus:** Bộ điều phối container của nền tảng PaaS thực hiện thăm dò trạng thái sức khỏe định kỳ.
* **Stimulus:** Gửi yêu cầu kiểm tra sức khỏe tới cổng dịch vụ giám sát của container.
* **Artifact:** Điểm Thăm dò Giám sát Sức khỏe và Phân hệ Kiểm tra Mức độ Sẵn sàng của các phụ thuộc ngoại vi.
* **Environment:** Trạng thái tài khoản dịch vụ AI ngoại vi tạm thời hết hạn mức tín dụng, nhưng máy chủ ứng dụng nội bộ vẫn đang hoạt động ổn định.
* **Response:** Điểm thăm dò sức khỏe cơ bản (Liveness Probe) phản hồi tức thì trạng thái thành công HTTP 200 để xác nhận tiến trình máy chủ đang hoạt động, ngăn chặn hành động khởi động lại container vô nghĩa từ hạ tầng PaaS; đồng thời điểm thăm dò mức độ sẵn sàng (Readiness Probe) báo cáo trạng thái suy thoái (Degraded) để hệ thống giám sát gửi cảnh báo tới quản trị viên.
* **Response Measure:** Thời gian phản hồi của điểm thăm dò sức khỏe cơ bản luôn $\le 500$ ms; Container duy trì sự ổn định $100\%$ (không bị khởi động lại ngoài ý muốn); Đội ngũ vận hành nhận được cảnh báo suy thoái trong vòng 1 phút.

---

### QA-05: Modifiability & Extensibility (Khả Năng Thay Đổi, Mở Rộng và Tiến Hóa Kiến Trúc)
* **Mức độ ưu tiên Utility Tree:** `(H, L)` — Trọng yếu đối với tuổi thọ của kiến trúc, Độ khó triển khai thấp nếu tuân thủ mẫu thiết kế chuẩn.
* **Lý do Lựa chọn (Rationale):**
  Lĩnh vực Trí tuệ Nhân tạo đang trải qua tốc độ thay đổi nhanh chóng. Một mô hình nhận dạng tốt nhất hôm nay có thể bị thay thế hoặc ngừng hỗ trợ bởi nhà cung cấp chỉ trong vòng 1 năm:
  - Minh chứng cụ thể là lộ trình khai tử mô hình `whisper-1` của OpenAI để chuyển sang `gpt-transcribe`.
  - Nếu mã nguồn nghiệp vụ phụ thuộc trực tiếp vào thư viện SDK độc quyền hoặc cấu trúc dữ liệu trả về của một nhà cung cấp cụ thể, mỗi lần nâng cấp mô hình hoặc thay đổi đối tác cung cấp dịch vụ sẽ đòi hỏi phải chỉnh sửa lại toàn bộ ứng dụng, gây tốn kém chi phí và tiềm ẩn nguy cơ lỗi hồi quy nghiêm trọng.
  - Do đó, kiến trúc bắt buộc phải thiết lập **Ranh giới Trung lập với Nhà cung cấp (Provider-neutral Boundary)** kết hợp mẫu thiết kế **Bộ điều hợp (Adapter Pattern)**, cho phép hệ thống hoán đổi toàn bộ động cơ ASR chỉ thông qua thay đổi tham số cấu hình runtime mà không làm ảnh hưởng đến tầng nghiệp vụ sư phạm hay hợp đồng giao tiếp với client.

#### Kịch bản QA-05.1: Hoán đổi mô hình hoặc nhà cung cấp ASR hoàn toàn qua tham số cấu hình runtime
* **Source of Stimulus:** Kỹ sư Trưởng quyết định chuyển đổi mô hình gỡ băng sang phiên bản mới hoặc thử nghiệm một đối tác nhận dạng âm thanh khác nhằm tối ưu chi phí.
* **Stimulus:** Yêu cầu thay đổi cấu hình môi trường vận hành sang mô hình mới mà không được can thiệp vào mã nguồn nghiệp vụ và không làm thay đổi giao diện API với client.
* **Artifact:** Phân hệ Điều phối Bộ điều hợp Gỡ băng và Cơ chế Nạp Cấu hình Môi trường Động.
* **Environment:** Hệ thống đang vận hành trực tuyến trên hạ tầng đám mây.
* **Response:** Quản trị viên cập nhật giá trị biến cấu hình môi trường và kích hoạt khởi động lại phiên bản; phân hệ điều phối tự động nạp bộ điều hợp tương ứng; dữ liệu nhận dạng từ mô hình mới được chuẩn hóa về định dạng dữ liệu thống nhất của hệ thống.
* **Response Measure:** Thời gian kỹ thuật để hoàn tất quá trình chuyển đổi $\le 15$ phút; Số lượng dòng mã nguồn nghiệp vụ phải chỉnh sửa: $0$ dòng; $100\%$ các bài kiểm thử hợp đồng giao tiếp và kiểm thử tích hợp tự động giữ vững trạng thái đạt.

#### Kịch bản QA-05.2: Khả năng tích hợp Động cơ Chấm Phát âm Âm học Chuyên biệt trong tương lai
* **Source of Stimulus:** Nhóm chuyên môn hoàn thiện mô hình học sâu chuyên biệt phục vụ phân tích âm học ở cấp độ âm vị (Acoustic Phoneme Assessment Engine) cho người học trong nước.
* **Stimulus:** Yêu cầu tích hợp động cơ mới vào pipeline xử lý để cung cấp điểm số phát âm chính thức thay thế cho nhãn chẩn đoán tạm thời.
* **Artifact:** Bộ Điều phối Quy trình Đánh giá và Khối Ánh xạ Bằng chứng Âm học.
* **Environment:** Môi trường phát triển và kiểm thử tích hợp.
* **Response:** Kỹ sư bổ sung một bước phân tích âm học độc lập trong pipeline mà không làm xáo trộn các khối đánh giá ngữ pháp hay từ vựng hiện có; cờ định danh chẩn đoán được chuyển đổi trạng thái sang đánh giá chính thức kèm cấu trúc dữ liệu âm vị chuẩn.
* **Response Measure:** Tổng thời gian lập trình tích hợp cấu phần mới $\le 2$ ngày công; Kiến trúc tổng thể không phải thay đổi cấu trúc phân lớp.

#### Kịch bản QA-05.3: Tiến hóa lược đồ cơ sở dữ liệu hai pha đảm bảo tương thích ngược tuyệt đối
* **Source of Stimulus:** Yêu cầu tái cấu trúc các trường dữ liệu lịch sử trong cơ sở dữ liệu sang tên trường chuẩn hóa theo kiến trúc mới.
* **Stimulus:** Thực thi kịch bản cập nhật cấu trúc cơ sở dữ liệu trên hệ thống đang lưu trữ hàng trăm nghìn bản ghi bài thi lịch sử và đang phục vụ người dùng thật.
* **Artifact:** Tầng Trừu tượng Dữ liệu, Mô hình Thực thể và Bộ Chuyển đổi Tương thích Lược đồ.
* **Environment:** Triển khai phiên bản cập nhật trên môi trường sản xuất có lưu lượng truy cập thực tế.
* **Response:** Hệ thống áp dụng chiến lược tiến hóa hai pha (Two-phase Migration); tầng ánh xạ tương thích thực hiện đọc và ghi đồng thời trên cả cấu trúc mới lẫn cấu trúc cũ; các phiên bản ứng dụng client cũ vẫn tiếp nhận dữ liệu bình thường, không gây gián đoạn dịch vụ.
* **Response Measure:** Thời gian gián đoạn dịch vụ bằng $0$ giây; Tỷ lệ lỗi truy vấn dữ liệu lịch sử bằng $0\%$; Hoàn thành toàn diện việc chuyển đổi cấu trúc trong một chu kỳ bảo trì theo kế hoạch.

---

### QA-06: Security & Data Privacy (An Toàn Thông Tin và Quyền Riêng Tư Dữ Liệu)
* **Mức độ ưu tiên Utility Tree:** `(H, M)` — Bắt buộc tuân thủ pháp lý và quy chuẩn đạo đức, Rủi ro kiến trúc trung bình.
* **Lý do Lựa chọn (Rationale):**
  Tệp âm thanh giọng nói (Voice Data) và kết quả học tập của người học là dữ liệu cá nhân nhạy cảm:
  - Nếu hệ thống tồn tại lỗ hổng kiểm soát phân quyền ở cấp độ bản ghi (Broken Object Level Authorization - BOLA), một người dùng có thể nghe lén tệp ghi âm hoặc xem điểm số của thí sinh khác, dẫn đến vi phạm nghiêm trọng quy định pháp luật về bảo vệ dữ liệu cá nhân và gây khủng hoảng danh tiếng cho tổ chức.
  - Ngoài ra, việc tích hợp các dịch vụ AI trả phí đòi hỏi sự bảo vệ nghiêm ngặt đối với các khóa chứng thực bí mật (API Keys). Việc để lộ thông tin chứng thực vào kho mã nguồn hoặc tệp nhật ký sẽ dẫn đến nguy cơ tài khoản bị chiếm đoạt và cạn kiệt ngân sách trong thời gian ngắn.
  - Hệ thống cũng phải phòng ngừa các hình thức tấn công lợi dụng tệp âm thanh dị dạng (Malformed Audio Attacks, Buffer Overflow) nhằm làm tê liệt dịch vụ chuyển mã.

#### Kịch bản QA-06.1: Ngăn chặn triệt để hành vi truy cập trái phép vào tệp âm thanh và kết quả bài thi của người khác (BOLA Defense)
* **Source of Stimulus:** Người dùng có tài khoản hợp lệ nhưng cố tình thay đổi tham số định danh phiên làm việc trên đường dẫn để truy cập bài thi của thí sinh khác.
* **Stimulus:** Gửi yêu cầu HTTP kèm token xác thực cá nhân hợp lệ nhưng yêu cầu truy xuất dữ liệu thuộc quyền sở hữu của một định danh người dùng khác.
* **Artifact:** Tầng Kiểm soát Phân quyền và Dịch vụ Thẩm định Quyền Sở hữu Dữ liệu.
* **Environment:** Môi trường sản xuất mở kết nối Internet công cộng.
* **Response:** Tầng phân quyền giải mã thông tin danh tính từ token chứng thực, đối chiếu quyền sở hữu thực tế của bản ghi trong cơ sở dữ liệu; ngay lập tức từ chối quyền truy cập, ghi nhận sự kiện cảnh báo an ninh vào nhật ký kiểm toán kèm địa chỉ mạng của người gửi yêu cầu.
* **Response Measure:** $100\%$ các yêu cầu truy cập sai quyền sở hữu bị từ chối với mã lỗi HTTP 403 Forbidden; Tuyệt đối không để lộ dữ liệu âm thanh hoặc thông tin cá nhân của người học khác.

#### Kịch bản QA-06.2: Triệt tiêu nguy cơ rò rỉ khóa bí mật và thông tin nhạy cảm vào hệ thống nhật ký
* **Source of Stimulus:** Tình huống phát sinh lỗi ngoại lệ nghiêm trọng khi gọi dịch vụ ngoại vi khiến toàn bộ thông tin yêu cầu và vết ngăn xếp lỗi (stacktrace) bị xuất ra màn hình console.
* **Stimulus:** Phát sinh lỗi hệ thống không mong muốn trong quá trình tương tác với dịch vụ nhận dạng đám mây.
* **Artifact:** Bộ Định dạng Nhật ký Hệ thống và Bộ Lọc Khử Dữ liệu Nhạy cảm (Telemetry Redaction Filter).
* **Environment:** Môi trường vận hành sản xuất và thử nghiệm.
* **Response:** Bộ lọc khử dữ liệu tự động quét và che giấu (redact) toàn bộ các chuỗi có định dạng khóa bí mật, mã thông báo chứng thực người dùng, thông tin chuỗi kết nối cơ sở dữ liệu và dữ liệu định danh cá nhân trước khi ghi nhận ra luồng nhật ký.
* **Response Measure:** Tỷ lệ rò rỉ thông tin khóa bí mật trong mã nguồn, tài liệu, phản hồi API và nhật ký vận hành đạt đúng $0\%$; Toàn bộ khóa bảo mật được nạp an toàn từ cơ chế lưu trữ bí mật của nền tảng PaaS.

#### Kịch bản QA-06.3: Phòng chống tấn công khai thác lỗ hổng từ tệp âm thanh dị dạng và kiểm soát bề mặt tấn công
* **Source of Stimulus:** Đối tượng tấn công cố tình tải lên tệp tin nhị phân độc hại được ngụy trang dưới định dạng âm thanh nhằm khai thác lỗ hổng xử lý của bộ chuyển mã hoặc gây cạn kiệt bộ nhớ.
* **Stimulus:** Tải lên tệp tin độc hại có dung lượng vượt mức cho phép hoặc tệp bị phá hỏng cấu trúc nhị phân tới cổng tiếp nhận bài thi.
* **Artifact:** Bộ Kiểm Thẩm tra Định dạng Nhị phân tại Biên và Cơ chế Thực thi An toàn của Bộ chuyển mã.
* **Environment:** Hệ thống vận hành bình thường.
* **Response:** Hệ thống kiểm tra chữ ký nhị phân (magic bytes) của tệp tin, phát hiện tệp không tương thích tiêu chuẩn; từ chối xử lý ngay tại cổng tiếp nhận mà không chuyển tiếp tới bộ chuyển mã; trong trường hợp tệp vượt qua tầng kiểm tra ban đầu nhưng gây lỗi phân tích, tiến trình chuyển mã bị cô lập với thời gian tối đa 5 giây và bị hủy tức thì, bảo vệ máy chủ chính không bị treo.
* **Response Measure:** $100\%$ các tệp tin không hợp lệ bị từ chối với mã lỗi HTTP 400 hoặc 415 trong thời gian $\le 200$ ms; Tiến trình máy chủ duy trì hoạt động an toàn, không rò rỉ bộ nhớ.

---

### QA-07: Deployability & Observability (Khả Năng Triển Khai và Năng Lực Giám Sát Vận Hành)
* **Mức độ ưu tiên Utility Tree:** `(M, L)` — Cần thiết cho tính bền vững của quy trình vận hành, Độ phức tạp kỹ thuật trung bình.
* **Lý do Lựa chọn (Rationale):**
  Trong mô hình phân phối phần mềm hiện đại liên tục (Continuous Delivery), khả năng triển khai nhanh chóng, an toàn và quan sát toàn diện trạng thái hệ thống là điều kiện tiên quyết để đảm bảo chất lượng dịch vụ:
  - Khi một bản cập nhật thuật toán hoặc bản vá lỗi được phê duyệt, quy trình đóng gói và phát hành lên hạ tầng đám mây phải diễn ra tự động, không gây gián đoạn dịch vụ và phải có khả năng quay lui (Rollback) tức thì nếu phát sinh lỗi hồi quy.
  - Hơn nữa, do hệ thống tích hợp các mô hình trí tuệ nhân tạo mang tính xác suất, việc thu thập đầy đủ dữ liệu đo kiểm vận hành (Telemetry) gồm: thời lượng âm thanh, độ trễ từng chặng, định danh mô hình, chi phí ước tính và mã lỗi là bắt buộc để đội ngũ kỹ thuật có thể chẩn đoán sự cố và liên tục cải tiến chất lượng hệ thống.

#### Kịch bản QA-07.1: Triển khai phát hành tự động không gây gián đoạn dịch vụ (Zero-Downtime Deployment)
* **Source of Stimulus:** Kỹ sư phần mềm hợp nhất một phiên bản mã nguồn đã vượt qua toàn bộ các bài kiểm thử tự động vào nhánh phát hành chính thức.
* **Stimulus:** Cơ chế kích hoạt tự động quy trình đóng gói container và triển khai lên hạ tầng PaaS.
* **Artifact:** Bản Mô tả Đóng gói Ứng dụng, Động cơ Triển khai Đám mây và Bộ Thực thi Kiểm tra Tương thích Dữ liệu.
* **Environment:** Môi trường sản xuất đang có học viên thực hiện bài thi trực tuyến.
* **Response:** Hạ tầng đám mây tiến hành biên dịch hình ảnh container mới; thực thi các bước kiểm tra tương thích cơ sở dữ liệu; khởi chạy phiên bản container mới và chờ đợi tín hiệu phản hồi thành công từ điểm kiểm tra sức khỏe; sau đó mới thực hiện chuyển hướng lưu lượng mạng sang phiên bản mới và chấm dứt phiên bản cũ một cách êm thuận (Graceful Shutdown).
* **Response Measure:** Tổng thời gian đóng gói và phát hành hoàn tất $\le 8$ phút; Thời gian gián đoạn dịch vụ đối với người dùng (Downtime) bằng $0$ giây; $100\%$ các yêu cầu đang xử lý dở dang trên phiên bản cũ được hoàn thành trọn vẹn trước khi phiên bản cũ dừng hẳn.

#### Kịch bản QA-07.2: Năng lực quay lui khẩn cấp về trạng thái ổn định khi bản phát hành mới gặp sự cố (Instant Rollback)
* **Source of Stimulus:** Kỹ sư vận hành phát hiện bản phát hành mới làm gia tăng bất thường tỷ lệ lỗi nhận dạng giọng nói trên môi trường thực tế.
* **Stimulus:** Kỹ sư kích hoạt lệnh quay lui khẩn cấp về phiên bản phát hành ổn định liền trước trên giao diện quản trị hạ tầng đám mây.
* **Artifact:** Kho Lưu trữ Hình ảnh Container và Hệ thống Điều phối Phiên bản Phát hành.
* **Environment:** Tình huống sự cố khẩn cấp sau triển khai (Post-deployment Incident).
* **Response:** Hệ thống điều phối lập tức kích hoạt lại hình ảnh container của phiên bản ổn định trước đó đã được lưu trữ sẵn trong kho ảnh, điều hướng toàn bộ lưu lượng mạng về phiên bản cũ mà không cần biên dịch lại mã nguồn.
* **Response Measure:** Thời gian hoàn tất khôi phục trạng thái hoạt động ổn định (Mean Time to Rollback) $\le 2$ phút; Toàn bộ các chỉ số chất lượng dịch vụ trở về mức chuẩn định mức.

#### Kịch bản QA-07.3: Năng lực truy vết toàn diện và chẩn đoán sự cố cho từng phiên chấm điểm (End-to-End Tracing)
* **Source of Stimulus:** Quản trị viên hệ thống hoặc chuyên gia học thuật yêu cầu kiểm tra nguyên nhân khiếu nại của học viên về một lượt chấm điểm bất thường.
* **Stimulus:** Nhập mã định danh của phiên bài làm vào công cụ truy xuất nhật ký vận hành.
* **Artifact:** Phân hệ Ghi nhận Nhật ký Cấu trúc và Bảng Lưu trữ Dữ liệu Đo lường Vận hành.
* **Environment:** Hệ thống đang hoạt động trực tuyến.
* **Response:** Hệ thống truy xuất tức thì toàn bộ chuỗi dữ liệu đo lường có cấu trúc của phiên làm việc đó, phản ánh minh bạch: định dạng tệp gốc, thời lượng miligiây, thời gian chuyển mã, nhà cung cấp và phiên bản mô hình ASR đã sử dụng, thời gian phản hồi của API ngoại vi, độ dài văn bản gỡ băng, thời gian chấm điểm của mô hình ngôn ngữ và kết quả đánh giá độ liên quan đề bài.
* **Response Measure:** Truy vết thành công $100\%$ thông tin chi tiết của bất kỳ phiên làm việc nào trong vòng 30 ngày gần nhất với thời gian tra cứu $\le 3$ giây; Không thiếu sót bất kỳ chỉ số chẩn đoán trọng yếu nào.

---

## 6. Cây Tiện Ích Thuộc Tính Chất Lượng (Quality Attribute Utility Tree)

Theo phương pháp luận ATAM (Architecture Tradeoff Analysis Method) trong giáo trình **CMU-SE 403 (Lecture 17)**, Cây Tiện ích là công cụ trực quan hóa hàng đầu giúp cấu trúc hóa, phân cấp và thiết lập mức độ ưu tiên cho các thuộc tính chất lượng. 
Cây phân rã từ gốc tiện ích tổng thể (**Utility**) $ightarrow$ **Thuộc tính Chất lượng** $ightarrow$ **Khía cạnh Quan ngại Cụ thể (Quality Concern)** $ightarrow$ **Kịch bản Lá (Scenarios)**.

Mỗi kịch bản được định vị mức độ ưu tiên thông qua cặp giá trị `(Tính quan trọng đối với nghiệp vụ [H/M/L], Độ phức tạp/rủi ro kiến trúc [H/M/L])`:

```text
Utility (LexiLearn Speaking System)
│
├── Transcription Correctness (QA-01)
│   ├── Baseline Accuracy ───────────────────────────────► QA-01.1: Nhận dạng chuẩn phòng yên tĩnh (H, M)
│   ├── Accent & Proper Names Robustness ────────────────► QA-01.2: Xử lý giọng Việt & Tên riêng (H, H)
│   └── Verbatim & Disfluency Preservation ──────────────► QA-01.3: Bảo toàn từ đệm & lỗi ngữ pháp (H, H)
│
├── Performance & Latency (QA-02)
│   ├── Interactive Latency ─────────────────────────────► QA-02.1: Phản hồi tiêu chuẩn p95 ≤ 20s (H, M)
│   ├── Concurrency Scalability ─────────────────────────► QA-02.2: Chịu tải 25 request đồng thời (H, M)
│   └── Resource Protection & Timeout ───────────────────► QA-02.3: Ngắt kết nối an toàn 90s (M, L)
│
├── Cost Efficiency (QA-03)
│   ├── Low Unit Cost ───────────────────────────────────► QA-03.1: Đơn giá STT ≤ $0.27/giờ (H, M)
│   ├── Idempotency / No Waste ──────────────────────────► QA-03.2: Chống trùng lặp cuộc gọi (H, L)
│   └── Financial Telemetry ─────────────────────────────► QA-03.3: Cảnh báo tiêu hao ngân sách (M, L)
│
├── Availability & Degradation (QA-04)
│   ├── Fault Tolerance & Retry ─────────────────────────► QA-04.1: Bắt lỗi 429/503 & Exponential Retry (H, H)
│   ├── Data Consistency Under Failure ──────────────────► QA-04.2: Thu hồi giao dịch & bảo toàn dữ liệu (H, M)
│   └── Operational Health Checks ───────────────────────► QA-04.3: Phân lập Liveness vs Readiness (H, L)
│
├── Modifiability (QA-05)
│   ├── Provider Neutrality ─────────────────────────────► QA-05.1: Đổi model/provider qua config (H, L)
│   ├── Future Engine Extensibility ─────────────────────► QA-05.2: Tích hợp Acoustic Evaluator mới (M, M)
│   └── Schema Evolution ────────────────────────────────► QA-05.3: Tương thích ngược dữ liệu lịch sử (M, L)
│
├── Security & Privacy (QA-06)
│   ├── Authorization & Isolation ───────────────────────► QA-06.1: Ngăn chặn tấn công BOLA (H, M)
│   ├── Secret Management ───────────────────────────────► QA-06.2: Triệt tiêu rò rỉ secret trong log (H, L)
│   └── Input Sanitization ──────────────────────────────► QA-06.3: Chặn tệp âm thanh dị dạng (M, L)
│
└── Deployability & Observability (QA-07)
    ├── Continuous Delivery ─────────────────────────────► QA-07.1: Zero-downtime deployment (M, L)
    ├── Rapid Recovery ──────────────────────────────────► QA-07.2: Instant rollback ≤ 2 phút (M, L)
    └── Diagnostic Traceability ─────────────────────────► QA-07.3: Truy vết 100% dữ liệu phiên đo (M, L)
```

---

## 7. Quyết Định Kiến Trúc và Chiến Thuật Hiện Thực Hóa (Architectural Decisions & Tactics)

Căn cứ lý thuyết về Chiến thuật Kiến trúc (Architectural Tactics) trong CMU-SE 403, kiến trúc sư xác lập các quyết định thiết kế chủ đạo nhằm trực tiếp giải quyết các kịch bản chất lượng:

### AD-01: Lựa chọn Mô hình Gỡ băng Ngoại vi Tối ưu Chi phí làm Nguồn Gỡ băng Thẩm quyền
* **Nội dung Quyết định:** Thiết lập mô hình `gpt-transcribe` làm động cơ nhận dạng âm thanh mặc định, cho phép ghi đè cấu hình thông qua biến môi trường.
* **Chiến thuật Kiến trúc Áp dụng:**
  - *Chiến thuật Chi phí (Cost Tactic):* Giảm thiểu mức tiêu hao tài nguyên (Reduce Resource Consumption) — Chi phí niêm yết $0.0045/phút ($0.27/giờ) thấp hơn $73\%$ so với giải pháp nhận dạng thời gian thực và thấp hơn $25\%$ so với thế hệ mô hình cũ.
  - *Chiến thuật Hiệu năng (Performance Tactic):* Quản lý khối lượng công việc (Manage Workload) — Đóng gói tệp âm thanh đã chuẩn hóa và gửi nhận dạng theo lô tối ưu thay vì duy trì kênh truyền trực tiếp tốn kém.
* **Hệ quả & Đánh đổi (Trade-off):** Mô hình hiện tại chưa cung cấp nhãn thời gian chi tiết từng từ; hệ thống chấp nhận việc không thể hiển thị màu sắc phân tích âm vị trên giao diện người dùng ở giai đoạn này để đổi lấy độ chính xác ngôn ngữ cao và chi phí tối ưu.

### AD-02: Loại bỏ Dịch vụ Nhận dạng Thời Gian Thực Khỏi Đường Dẫn Thực Thi Chính
* **Nội dung Quyết định:** Chấm dứt việc tích hợp dịch vụ nhận dạng thời gian thực thương mại trong luồng chấm điểm chính; loại bỏ các thư viện liên quan khỏi môi trường thực thi sản xuất.
* **Chiến thuật Kiến trúc Áp dụng:**
  - *Chiến thuật Tính Sẵn sàng (Availability Tactic):* Loại bỏ điểm lỗi đơn lẻ (Remove Single Point of Failure) — Giảm thiểu số lượng dịch vụ đám mây phụ thuộc trong một yêu cầu chấm điểm.
  - *Chiến thuật Hiệu năng (Performance Tactic):* Cắt giảm các chặng mạng thừa (Reduce Latency Hops) — Loại bỏ độ trễ của các kết nối mạng không cần thiết.
* **Hệ quả & Đánh đổi (Trade-off):** Tạm thời không cung cấp điểm số phát âm âm học chính thức; hệ thống duy trì cờ chẩn đoán tham khảo `diagnostic_only=true` để đảm bảo tính minh bạch học thuật.

### AD-03: Thiết lập Ranh giới Trừu tượng Trung lập với Nhà Cung cấp (Provider-neutral Boundary)
* **Nội dung Quyết định:** Toàn bộ phản hồi từ các đối tác AI bên ngoài bắt buộc phải đi qua Bộ điều hợp (Adapter) để chuẩn hóa về cấu trúc thực thể thống nhất nội bộ bao gồm: văn bản gỡ băng, định danh nhà cung cấp, phiên bản mô hình, thời lượng âm thanh và gói dữ liệu bằng chứng.
* **Chiến thuật Kiến trúc Áp dụng:**
  - *Chiến thuật Khả năng Thay đổi (Modifiability Tactic):* Đóng gói và Trừu tượng hóa dịch vụ chung (Encapsulate & Abstract Common Services) — Cô lập hoàn toàn sự phụ thuộc của tầng nghiệp vụ vào cấu trúc phản hồi độc quyền của từng hãng công nghệ.

### AD-04: Thẩm định Chất lượng Bằng Tập Dữ liệu Kiểm chuẩn Khách quan (Golden Dataset Benchmark)
* **Nội dung Quyết định:** Thiết lập cổng phê duyệt phát hành (Release Gate) định lượng: mọi sự thay đổi về mô hình hoặc cấu trúc chỉ dẫn (prompting) đều bắt buộc phải vượt qua bài kiểm tra hồi quy trên tập dữ liệu chuẩn hóa gồm ít nhất 100 mẫu giọng nói thực tế của người học trong nước.
* **Chiến thuật Kiến trúc Áp dụng:**
  - *Chiến thuật Khả năng Kiểm thử (Testability Tactic):* Tự động hóa kiểm tra tính tuân thủ (Automated Conformance Testing) — Giám sát chỉ số WER và tỷ lệ nhận diện tên riêng định lượng.

### AD-05: Tiến hóa Cấu trúc Cơ sở Dữ liệu Hai Pha Nhằm Đảm bảo Tính Liên tục
* **Nội dung Quyết định:** Duy trì khả năng tương thích ngược của các cột dữ liệu lịch sử trong đợt cập nhật này; dữ liệu mới được ghi nhận kèm định danh nhà cung cấp chính xác bên trong cấu trúc dữ liệu; việc chuẩn hóa tên trường được thực hiện trong một đợt cập nhật cấu trúc dữ liệu riêng biệt.
* **Chiến thuật Kiến trúc Áp dụng:**
  - *Chiến thuật Khả năng Thay đổi (Modifiability Tactic):* Duy trì tính tương thích ngược (Maintain Backward Compatibility) — Ngăn ngừa rủi ro phá vỡ tính liên tục của dữ liệu lịch sử và đảm bảo tương thích với các phiên bản ứng dụng client đang lưu cache.

---

## 8. Khung Nhìn Cấu Trúc Thời Gian Thực Thi (Runtime View & Processing Sequence)

Sơ đồ tuần tự thể hiện luồng dữ liệu và các chốt chặn kiến trúc kiểm soát chất lượng trong thời gian thực thi:

```text
  [ Trình Duyệt Học Viên (Client App) ]
                   │
                   │  1. Gửi Audio (WebM/WAV) + Mã Phiên Làm Bài
                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ Cổng Tiếp Nhận API Backend (Boundary Enforcement - QA-02, QA-06)      │
│  ├── Thẩm tra quyền sở hữu bài thi (BOLA Authorization Check)          │
│  ├── Kiểm tra tính hợp lệ: Thời lượng (1s - 600s), Dung lượng (≤ 25MB) │
│  └── Thẩm tra chống trùng lặp yêu cầu (Idempotency Key Verification)   │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   │  2. Luồng âm thanh hợp lệ
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ Phân Hệ Tiền Xử Lý Tín Hiệu (Audio Preprocessing Worker - ASFR-02)     │
│  └── Chuẩn hóa tín hiệu: WAV, Kênh Đơn (Mono), Tần số 16.000 Hz        │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   │  3. Dữ liệu WAV 16kHz tiêu chuẩn
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ Bộ Điều Hợp Gỡ Băng Kháng Lỗi (Resilient STT Adapter - QA-01, QA-04)   │
│  ├── Tích hợp Gợi ý Ngữ cảnh Đề thi (Context Hint Injection)          │
│  ├── Gọi Dịch vụ AI Ngoại vi với Timeout 90s & Tối đa 02 lần Retry    │
│  └── Chuẩn hóa dữ liệu về Thực thể Nội bộ Thống nhất                   │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   │  4. Văn bản Gỡ băng Nguyên văn (Verbatim)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ Bộ Điều Phối Đánh Giá Ngôn Ngữ Bằng AI (ASFR-06, QA-02)                │
│  ├── Cổng Kiểm soát Mức độ Phù hợp Chủ đề (Relevance Gate)             │
│  └── Động cơ Phân tích Ngôn ngữ LLM: Chấm Từ vựng, Ngữ pháp, Độ trôi   │
│      chảy kèm nhận xét sư phạm chi tiết                                │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   │  5. Lưu trữ đồng thời và toàn vẹn
                  ┌────────────────┴────────────────┐
                  ▼                                 ▼
┌──────────────────────────────────┐ ┌──────────────────────────────────┐
│ Hệ Thống Lưu Trữ Đối Tượng Đám Mây│ │ Cơ Sở Dữ Liệu Quan Hệ Bền Vững  │
│ - Lưu tệp âm thanh gốc chuẩn hóa │ │ - Lưu Văn bản Gỡ băng & Bảng điểm│
│ - Lưu gói dữ liệu phân tích chi  │ │ - Lưu Siêu dữ liệu Nhật ký Vận   │
│   tiết phục vụ kiểm chuẩn        │ │   hành phục vụ kiểm toán         │
└──────────────────────────────────┘ └──────────────────────────────────┘
```

---

## 9. Mô Hình Phân Tích và Tối Ưu Hóa Chi Phí (Cost Model & Economic Feasibility)

Bảng phân tích so sánh chi phí dịch vụ nhận dạng âm thanh giữa các phương án công nghệ (Căn cứ trên biểu giá chính thức cập nhật năm 2026):

| Phương án Công nghệ | Đơn giá / Phút | Đơn giá / Giờ | Chi phí trên 1.000 Giờ | Đánh giá Phù hợp Kiến trúc & Nghiệp vụ |
|---|---:|---:|---:|---|
| **Mô hình Gỡ băng Ngoại vi Tối ưu (Phương án chọn)** | **$0.0045** | **$0.27** | **$270** | **Tối ưu nhất:** Thấp hơn mục tiêu trần chi phí, độ chính xác ngôn ngữ vượt trội, phù hợp mô hình học tập tương tác. |
| **Mô hình Nhận dạng Thế hệ Trước (Legacy)** | $0.0060 | $0.36 | $360 | Chi phí cao hơn $33\%$; Nằm trong lộ trình chính thức ngừng cung cấp dịch vụ (Deprecation 2027). |
| **Dịch vụ Nhận dạng Thời Gian Thực Thương mại** | $0.0167 | $1.00 | $1,000 | Chi phí quá cao (gấp 3.7 lần); Phá vỡ bài toán hiệu quả kinh tế đơn vị của sản phẩm. |
| **Dịch vụ Nhận dạng Ngoại vi Dạng Lô (Batch STT)** | $0.0030 | $0.18 | $180 | Chi phí thấp nhất nhưng xử lý theo hàng đợi bất đồng bộ trễ lớn, không đáp ứng yêu cầu độ trễ phản hồi tương tác (QA-02). |

*Lưu ý:* Bảng trên phân tích riêng chi phí dịch vụ Speech-to-Text. Các chi phí hạ tầng máy chủ ứng dụng, dịch vụ lưu trữ đối tượng, cơ sở dữ liệu quan hệ và chi phí token của mô hình ngôn ngữ được hoạch định độc lập trong kế hoạch ngân sách vận hành tổng thể của hệ thống.

---

## 10. Đánh Đổi Kiến Trúc, Điểm Nhạy Cảm và Quản Lý Rủi Ro (Trade-offs, Sensitivity Points & Risks)

Theo phương pháp đánh giá kiến trúc ATAM (CMU-SE 403, Lecture 17), mọi quyết định kiến trúc lớn đều tạo ra sự đánh đổi (Trade-offs) và điểm nhạy cảm (Sensitivity Points) cần được chủ động nhận diện và quản lý:

| Điểm Nhạy cảm / Rủi ro Tiềm ẩn (Risk / Sensitivity Point) | Tác động Tiềm tàng Đến Hệ thống | Thuộc tính Chất lượng Bị ảnh hưởng | Chiến lược Kiến trúc Giảm thiểu Rủi ro (Mitigation Strategy) |
|---|---|---|---|
| **Tài khoản dịch vụ AI ngoại vi hết hạn mức tín dụng** | Toàn bộ yêu cầu chấm bài bị từ chối với lỗi hệ thống. | Độ Sẵn Sàng (QA-04) | Thiết lập điểm kiểm tra mức độ sẵn sàng (Readiness Probe); Tự động gửi cảnh báo số dư; Phản hồi mã lỗi dịch vụ rõ ràng cho người dùng. |
| **Mô hình nhận dạng mới chưa hỗ trợ nhãn thời gian từng từ** | Không thể hiển thị bằng chứng phát âm chi tiết ở cấp độ âm vị trên giao diện. | Khả Năng Thay Đổi (QA-05) | Đánh dấu thuộc tính `diagnostic_only=true`; hiển thị văn bản gỡ băng đầy đủ; chuẩn bị sẵn kiến trúc bộ điều hợp để tích hợp động cơ chuyên dụng trong tương lai. |
| **Ngữ điệu tiếng Anh của người học có độ lệch âm lớn** | Văn bản gỡ băng nhận dạng sai từ ngữ, dẫn đến việc mô hình LLM chấm sai ngữ pháp. | Độ Chính Xác (QA-01) | Tích hợp ngữ cảnh câu hỏi thi vào tham số gợi ý của bộ gỡ băng; Xây dựng tập dữ liệu kiểm chuẩn khách quan để đánh giá định kỳ. |
| **Mô hình AI tự động sửa lỗi diễn đạt của học viên** | Làm đẹp câu văn, che giấu lỗi sai thực tế của thí sinh và làm mất tính khách quan sư phạm. | Độ Chính Xác (QA-01) | Tinh chỉnh cấu trúc chỉ dẫn ép buộc phiên âm trung thực (verbatim); thiết lập bài kiểm thử hồi quy với các mẫu thu âm chứa nhiều từ đệm và lỗi sai ngữ pháp. |
| **Người học gửi yêu cầu liên tục do thao tác nhầm** | Chi phí dịch vụ ngoại vi tăng đột biến ngoài dự kiến. | Hiệu Quả Chi Phí (QA-03) | Thiết lập khóa định danh bất biến (Idempotency Key) tại cổng tiếp nhận; Áp dụng giới hạn tần suất yêu cầu trên từng phiên người dùng. |
| **Nợ kỹ thuật từ tên trường cơ sở dữ liệu lịch sử** | Gây nhầm lẫn trong quá trình bảo trì và báo cáo dữ liệu nội bộ. | Khả Năng Thay Đổi (QA-05) | Ghi nhận siêu dữ liệu định danh nhà cung cấp thực tế bên trong cấu trúc gói tin; lập kế hoạch chuyển đổi cấu trúc dữ liệu thành một đợt cập nhật độc lập. |

---

## 11. Tiêu Chí Nghiệm Thu Kiến Trúc Cho Bản Phát Hành (Architectural Acceptance Criteria)

Một phiên bản phát hành phần mềm chỉ được công nhận đạt chuẩn kiến trúc khi vượt qua đầy đủ các tiêu chuẩn nghiệm thu định lượng sau:

1. **Kiểm thử Hợp đồng và Chuyển đổi Dữ liệu Đạt Chuẩn Tuyệt đối:** $100\%$ các bài kiểm thử tự động cho Bộ điều hợp gỡ băng, Phân hệ tiền xử lý âm thanh và Bộ chuyển đổi tương thích dữ liệu đều vượt qua thành công trong quy trình tích hợp liên tục.
2. **Vượt qua Cổng Kiểm chuẩn Chất lượng Nhận dạng (Golden Benchmark Gate):** Khi tài khoản kiểm thử có đủ định mức, bài kiểm thử hồi quy trên 100 tệp âm thanh mẫu phải chứng minh: chỉ số WER không tăng quá $2\%$ so với phiên bản trước và tỷ lệ nhận diện chính xác danh từ riêng đạt $\ge 90\%$.
3. **Đóng gói Hình ảnh Ứng dụng Chuẩn mực:** Quá trình đóng gói container diễn ra hoàn chỉnh trên hạ tầng đám mây, không chứa mã khóa chứng thực bí mật trong tệp hình ảnh và vượt qua các công cụ quét lỗ hổng bảo mật.
4. **Thiết lập Đầy đủ Tham số Cấu hình Runtime:** Khai báo chính xác các biến môi trường cấu hình nhà cung cấp dịch vụ và khóa bí mật trên giao diện quản trị hạ tầng PaaS trước khi tiếp nhận lưu lượng mạng.
5. **Kiểm tra Sức khỏe Triển khai Thực tế Thành công:** Thực hiện một chu trình chấm điểm hoàn chỉnh từ giao diện người dùng thành công; điểm kiểm tra sức khỏe hệ thống phản hồi mã trạng thái 200 trong thời gian dưới 500 ms.
6. **Hệ thống Nhật ký Vận hành Kích hoạt Toàn diện:** Toàn bộ các yêu cầu xử lý âm thanh đều được ghi nhận đầy đủ các thông số đo lường: thời lượng âm thanh, nhà cung cấp, phiên bản mô hình, thời gian xử lý và chi phí ước tính phục vụ kiểm toán vận hành.

---

## 12. Tài Liệu Tham Khảo Chuẩn Mực (Normative References)

1. **Bass, L., Clements, P., & Kazman, R.** *Software Architecture in Practice (3rd & 4th Editions)*. Addison-Wesley Professional, SEI Series in Software Engineering.
2. **Lattanze, Anthony J.** *Architecting Software Intensive Systems: A Practitioner's Guide*. Auerbach Publications, CRC Press.
3. **Software Engineering Institute (SEI), Carnegie Mellon University.** *Quality Attribute Workshops (QAWs)* (Technical Report CMU/SEI-2003-TR-016).
4. **Software Engineering Institute (SEI), Carnegie Mellon University.** *Architecture Tradeoff Analysis Method (ATAM)*.
5. **OpenAI Developer Platform Documentation:**
   - *Speech-to-Text Model Guide & Best Practices (2026)*: Hướng dẫn tích hợp và thực hành chuẩn cho phân hệ gỡ băng âm thanh.
   - *Model Reference & Deprecation Notices*: Lộ trình vòng đời và kế hoạch chuyển dịch mô hình nhận dạng giọng nói.
   - *API Pricing Schedule*: Biểu phí dịch vụ và quy định định mức tài nguyên.
6. **Microsoft Azure Documentation:**
   - *Azure AI Speech Service Pricing & Capabilities*: Tài liệu năng lực và biểu phí dịch vụ nhận dạng tiếng nói đám mây.
