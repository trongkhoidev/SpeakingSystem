# So sánh chi phí transcription: OpenAI và Azure AI Speech

> Thời điểm kiểm tra: 2026-10-21 08:14 ICT (UTC+7).<br>
> Phạm vi: giá niêm yết PAYG bằng USD, không gồm thuế, chiết khấu hợp đồng, chi phí lưu trữ/egress hay hạ tầng Railway.

## Kết luận ngắn

- Nếu hệ thống hiện dùng **Azure Standard realtime** ($1/giờ), OpenAI `whisper-1` ($0.36/giờ) rẻ hơn **64%**, tức Azure realtime đắt gấp khoảng **2,78 lần**.
- Không nên chọn `whisper-1` cho một tích hợp mới: OpenAI đã deprecate model này và thông báo ngừng vào **2027-02-26**. Model file-transcription hiện được OpenAI khuyến nghị là `gpt-transcribe`, giá ước tính $0.0045/phút ($0.27/giờ).
- Azure không luôn đắt hơn: **Azure Standard batch** có giá $0.18/giờ, rẻ hơn 50% so với `whisper-1` và rẻ hơn khoảng 33% so với `gpt-transcribe`, nhưng là xử lý bất đồng bộ và không phù hợp cho phản hồi tức thời.
- Với SpeakingSystem cần transcript gần realtime, phương án chi phí hợp lý hiện nay là thử `gpt-transcribe`, không phải `whisper-1`. Quyết định cuối cùng phải dựa trên benchmark audio Anh–Việt của chính dự án, không chỉ dựa trên giá.

## Bảng giá quy đổi

| Nhà cung cấp / chế độ | USD/phút | USD/giờ audio | 100 giờ | 1.000 giờ | Ghi chú |
|---|---:|---:|---:|---:|---|
| OpenAI `gpt-transcribe` | $0.0045 | $0.27 | $27 | $270 | Model OpenAI khuyến nghị cho file transcription |
| OpenAI `whisper-1` | $0.0060 | $0.36 | $36 | $360 | Deprecated; ngừng 2027-02-26 |
| OpenAI `gpt-4o-transcribe` | $0.0060 | $0.36 | $36 | $360 | Deprecated; ngừng 2027-02-26 |
| OpenAI `gpt-4o-mini-transcribe` | $0.0030 | $0.18 | $18 | $180 | Deprecated; ngừng 2027-02-26 |
| Azure Standard realtime | $0.016667 | $1.00 | $100 | $1,000 | PAYG, tính theo giây |
| Azure Standard fast | $0.0060 | $0.36 | $36 | $360 | API 2024-11-15 trở lên |
| Azure Standard batch | $0.0030 | $0.18 | $18 | $180 | REST API v3.2 trở lên |
| Azure Custom realtime | $0.0200 | $1.20 | $120 | $1,200 | Chưa gồm chi phí training/hosting liên quan |
| Azure Custom batch | $0.00375 | $0.225 | $22.50 | $225 | REST API v3.2 trở lên |

Công thức quy đổi: `USD/giờ = USD/phút × 60`; chi phí kịch bản bằng `USD/giờ × số giờ audio`.

## So sánh trực tiếp

### So với Azure Standard realtime

| Phương án | Tiết kiệm trên 100 giờ | Tiết kiệm trên 1.000 giờ | Mức giảm |
|---|---:|---:|---:|
| `whisper-1` | $64 | $640 | 64% |
| `gpt-transcribe` | $73 | $730 | 73% |

### Khi không cần realtime

Azure Standard batch ($0.18/giờ) có giá thấp hơn `whisper-1` ($0.36/giờ) và `gpt-transcribe` ($0.27/giờ). Tuy nhiên, Microsoft mô tả batch là hàng đợi best-effort: job có thể chờ tới 30 phút để bắt đầu trong giờ cao điểm và có thể mất tới 24 giờ để hoàn tất. Vì vậy, batch phù hợp với audio đã ghi sẵn, không phù hợp với luồng luyện nói cần phản hồi ngay.

## Các điều kiện và ngoại lệ

### OpenAI

- Trang giá OpenAI niêm yết `gpt-transcribe` $0.0045/phút, `gpt-4o-transcribe` $0.006/phút và `gpt-4o-mini-transcribe` $0.003/phút.
- Tài liệu file transcription yêu cầu bắt đầu tích hợp mới bằng `gpt-transcribe`. `whisper-1` và các model `gpt-4o-*-transcribe` nêu trên đã deprecated và sẽ ngừng ngày 2027-02-26.
- API file transcription chấp nhận file tối đa 25 MB. File lớn hơn cần nén hoặc chia nhỏ; cách chia đoạn có thể ảnh hưởng context và độ chính xác.
- OpenAI credit giúp thanh toán phần usage này nhưng không làm thay đổi đơn giá niêm yết; cần kiểm tra ngày hết hạn và phạm vi áp dụng của credit trong tài khoản.

### Azure

- Số liệu trong bảng là giá PAYG Standard từ dữ liệu region nhúng trên trang giá Azure, trong đó **Asia Pacific Southeast** có cùng mức giá. Region và loại cloud khác có thể khác; ví dụ US Government đắt hơn.
- Speech-to-text được đo theo thời lượng audio và tính tiền theo từng giây.
- Free F0 có 5 giờ realtime/tháng dùng chung cho Standard và Custom; F0 không hỗ trợ batch. Không giả định 5 giờ này được tự động trừ khỏi tài nguyên S0.
- Giá batch mới yêu cầu Speech-to-text REST API v3.2 trở lên. Fast transcription yêu cầu API 2024-11-15 trở lên.
- Commitment tier bắt đầu từ 2.000 giờ/tháng, nên không áp dụng cho hai kịch bản 100 và 1.000 giờ trong tài liệu này.

## Khuyến nghị kiến trúc cho SpeakingSystem

1. Dùng một `TranscriptionProvider` abstraction để có thể benchmark và chuyển provider mà không ảnh hưởng luồng nghiệp vụ.
2. Chạy benchmark `gpt-transcribe` và Azure hiện tại trên cùng một tập audio Anh–Việt đã gán nhãn. Đo ít nhất WER/CER, từ riêng, punctuation, code-switching và p95 latency.
3. Nếu `gpt-transcribe` đạt ngưỡng chất lượng, dùng nó cho transcript gần realtime. Không tích hợp mới với `whisper-1` do thời hạn shutdown đã được công bố.
4. Chỉ chọn Azure batch cho công việc offline chấp nhận được thời gian chờ; đây là phương án rẻ nhất trong các giá PAYG đã so sánh.
5. Ghi log `provider`, `model`, audio duration, latency, retry và chi phí ước tính cho mỗi request; đặt budget alert trên cả OpenAI và Azure trong giai đoạn chuyển đổi.

Giá chỉ là một architecture driver. Transcript “chính xác” phải được chứng minh bằng evaluation dataset đại diện cho accent, nhiễu nền, thiết bị thu âm và kiểu code-switching thực tế của người học.

## Nguồn chính thức

- OpenAI, [API pricing – Transcription models](https://developers.openai.com/api/docs/pricing).
- OpenAI, [`whisper-1` model pricing](https://developers.openai.com/api/docs/models/whisper-1).
- OpenAI, [`gpt-transcribe` model pricing](https://developers.openai.com/api/docs/models/gpt-transcribe).
- OpenAI, [File transcription guide](https://developers.openai.com/api/docs/guides/speech-to-text) – model khuyến nghị, deprecation và giới hạn file.
- Microsoft Azure, [Azure Speech pricing](https://azure.microsoft.com/en-us/pricing/details/speech/) – giá theo region, cách tính theo giây, F0 và điều kiện API.
- Microsoft Learn, [Speech to text overview](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-to-text) – phân biệt realtime, fast và batch.
- Microsoft Learn, [Batch transcription overview](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/batch-transcription) – cách xử lý và latency best-effort.
- Microsoft Learn, [Azure Retail Prices REST API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices) – định nghĩa retail price và USD.
