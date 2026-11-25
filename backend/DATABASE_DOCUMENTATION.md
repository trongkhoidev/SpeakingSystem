# 📚 TÀI LIỆU TOÀN DIỆN CƠ SỞ DỮ LIỆU SPEAKINGSYSTEM (LEXILEARN)
> **Hệ quản trị CSDL:** Microsoft SQL Server (T-SQL)
> **Schema chính:** `dbo`
> **Cập nhật ngày:** 29/10/2026
> **Quy mô:** 15 Bảng vật lý (hơn 40,000 dòng), 30 SQL Views, 10 Stored Procedures, 8 Triggers

---

## MỤC LỤC
1. [Khái niệm Nền tảng: View, Stored Procedure và Trigger](#1-khái-niệm-nền-tảng)
2. [Chi tiết 30 SQL Views (Phân theo 3 Đối tượng Người dùng)](#2-chi-tiết-30-sql-views)
   - [Phần 1: Dành cho Học viên (Learner Insights & Self-Dashboard)](#phần-1-dành-cho-học-viên-views-1---10)
   - [Phần 2: Dành cho Giáo viên & Học vụ (Academic & Pedagogy)](#phần-2-dành-cho-giáo-viên--học-vụ-views-11---18)
   - [Phần 3: Dành cho Quản trị viên & Kinh doanh (Executive & Business Intelligence)](#phần-3-dành-cho-quản-trị-viên--kinh-doanh-views-19---30)
3. [Chi tiết 10 Stored Procedures (Xử lý Nghiệp vụ & Giao dịch)](#3-chi-tiết-10-stored-procedures)
4. [Chi tiết 8 Database Triggers (Tự động hóa Ngầm & Bảo toàn Dữ liệu)](#4-chi-tiết-8-database-triggers)
5. [Hướng dẫn thao tác trên DBeaver](#5-hướng-dẫn-thao-tác-trên-dbeaver)

---

## 1. KHÁI NIỆM NỀN TẢNG

| Đối tượng | Định nghĩa ngắn gọn | Khi nào nên dùng? | So sánh tương quan |
| :--- | :--- | :--- | :--- |
| **VIEW** | Là **bảng ảo** được tạo từ một câu lệnh `SELECT`. Không lưu trữ dữ liệu vật lý riêng mà truy xuất trực tiếp từ các bảng gốc mỗi khi được gọi. | Dùng để gom nhóm các câu truy vấn phức tạp (nhiều `JOIN`, hàm tính toán `AVG`, `COUNT`), phân quyền bảo mật dữ liệu, tạo báo cáo trực quan cho Dashboard. | Chỉ đọc (`Read-only` trong hầu hết trường hợp), không nhận tham số truyền vào như function, gọi bằng `SELECT * FROM ten_view`. |
| **STORED PROCEDURE** | Là một **tập hợp các câu lệnh SQL** (có thể chứa biến, điều kiện `IF/ELSE`, vòng lặp, giao dịch `TRANSACTION`, xử lý lỗi `TRY...CATCH`) được biên dịch và lưu sẵn trên Database Server. | Dùng để thực thi các logic nghiệp vụ phức tạp liên quan đến cập nhật dữ liệu (`INSERT`, `UPDATE`, `DELETE`), đảm bảo tính toàn vẹn đa bảng, bảo mật và tối ưu tốc độ thực thi. | Có thể nhận tham số đầu vào (`INPUT`) và trả về tham số (`OUTPUT`), được gọi bằng lệnh `EXEC ten_procedure @param = val`. |
| **TRIGGER** | Là một khối mã SQL **tự động kích hoạt (chạy ngầm)** khi có một sự kiện dữ liệu xảy ra trên một bảng cụ thể (`AFTER INSERT`, `AFTER UPDATE`, `AFTER DELETE`, `INSTEAD OF`). | Dùng để thực thi các ràng buộc toàn vẹn dữ liệu nâng cao, tự động cập nhật bảng phụ thuộc (đồng bộ dữ liệu), ghi log kiểm toán (Audit Trail) mà tầng ứng dụng không cần can thiệp. | Hoàn toàn tự động, lập trình viên hay người dùng không thể gọi trực tiếp bằng tay; sử dụng 2 bảng ảo đặc biệt của SQL Server là `inserted` và `deleted`. |

---

## 2. CHI TIẾT 30 SQL VIEWS

Danh mục 30 view phân tích lịch sử thuộc script SQL báo cáo tùy chọn `create_views.sql`. Startup chỉ chạy migration nghiệp vụ.

### PHẦN 1: DÀNH CHO HỌC VIÊN (Views 1 - 10)
*Tập trung vào: Chẩn đoán điểm yếu cá nhân, thời lượng nói thực tế, nỗ lực acoustic AI, và độ tiến bộ qua từng bài thi thử.*

1. **`vw_StudentWeakestSkillDiagnosis`**
   - **Mục đích:** Tự động so sánh 4 tiêu chí IELTS (`Fluency`, `Lexical`, `Grammar`, `Pronunciation`) của học viên để tìm ra kỹ năng yếu nhất (`weakest_skill_name`) và đưa ra lời khuyên hành động (`action_recommendation`).
   - **Truy vấn mẫu:** `SELECT * FROM vw_StudentWeakestSkillDiagnosis WHERE student_id = 'usr_00001';`
2. **`vw_StudentSkillAverages`**
   - **Mục đích:** Thống kê điểm trung bình 4 tiêu chí chấm thi IELTS của mỗi học viên dựa trên toàn bộ bài luyện tập.
   - **Truy vấn mẫu:** `SELECT TOP 50 * FROM vw_StudentSkillAverages ORDER BY avg_overall DESC;`
3. **`vw_StudentSpeakingEffortStats`**
   - **Mục đích:** Thống kê tổng số phút nói thực tế (`total_speaking_minutes`), thời lượng trung bình mỗi câu và các chỉ số đo âm học chuyên sâu từ dữ liệu chẩn đoán nhận dạng hoặc bản ghi Azure lịch sử (`accuracy`, `fluency`, `completeness`, `prosody`).
   - **Truy vấn mẫu:** `SELECT * FROM vw_StudentSpeakingEffortStats ORDER BY total_speaking_minutes DESC;`
4. **`vw_StudentMockTestPerformanceHistory`**
   - **Mục đích:** Lịch sử hành trình thi thử IELTS Mock Test: so sánh điểm bài thi đầu tiên vs bài thi gần nhất, tính mức độ tiến bộ (`band_improvement`) và điểm cao nhất.
   - **Truy vấn mẫu:** `SELECT * FROM vw_StudentMockTestPerformanceHistory ORDER BY band_improvement DESC;`
5. **`vw_StudentPracticeOverview`**
   - **Mục đích:** Báo cáo tổng hợp số phiên luyện tập, tổng số câu đã trả lời và tổng số bài thi thử của từng học viên.
   - **Truy vấn mẫu:** `SELECT TOP 100 * FROM vw_StudentPracticeOverview;`
6. **`vw_DailyStreakLeaderboard`**
   - **Mục đích:** Bảng xếp hạng học viên chăm chỉ nhất hệ thống dựa theo chuỗi ngày luyện tập liên tục (`day_streak > 0`), có đánh số thứ hạng `ranking`.
   - **Truy vấn mẫu:** `SELECT TOP 50 * FROM vw_DailyStreakLeaderboard;`
7. **`vw_TopHighScoringStudents`**
   - **Mục đích:** Lọc ra danh sách học viên xuất sắc có điểm ước tính IELTS Band $\ge 6.5$, hiển thị chuỗi ngày học (`day_streak`) và số dư token.
   - **Truy vấn mẫu:** `SELECT * FROM vw_TopHighScoringStudents ORDER BY estimated_band DESC;`
8. **`vw_UserWalletStatus`**
   - **Mục đích:** Quản lý số dư ví token của học viên, hạn mức gói, số token đã tiêu thụ và ngày hết hạn gói.
   - **Truy vấn mẫu:** `SELECT * FROM vw_UserWalletStatus WHERE student_id = 'usr_00001';`
9. **`vw_UnfinishedTestSessions`**
   - **Mục đích:** Danh sách bài thi thử bị bỏ dở hoặc chưa nộp (`completed_at IS NULL`) để hỗ trợ học viên tiếp tục làm bài.
   - **Truy vấn mẫu:** `SELECT * FROM vw_UnfinishedTestSessions;`
10. **`vw_CustomQuestionsUsage`**
    - **Mục đích:** Thống kê các câu hỏi do chính học viên tự tạo và số lượt đã được luyện tập thực tế.
    - **Truy vấn mẫu:** `SELECT * FROM vw_CustomQuestionsUsage ORDER BY practice_count DESC;`

---

### PHẦN 2: DÀNH CHO GIÁO VIÊN & HỌC VỤ (Views 11 - 18)
*Tập trung vào: Độ khó đề thi, câu hỏi học sinh hay phát âm sai, chủ đề được yêu thích/bỏ xó, và cảnh báo học viên bỏ bê học tập.*

11. **`vw_TopicPopularityRanking`**
    - **Mục đích:** Xếp hạng các chủ đề (Topic) theo số lượng người học và tổng lượt luyện tập trong từng Part, kèm điểm trung bình của Topic đó.
    - **Truy vấn mẫu:** `SELECT * FROM vw_TopicPopularityRanking WHERE part = 1 ORDER BY rank_in_part ASC;`
12. **`vw_DifficultPronunciationQuestions`**
    - **Mục đích:** Lọc ra những câu hỏi mà học viên thường xuyên bị điểm phát âm thấp (`Pronunciation Band < 5.5`) để giáo viên chuẩn bị bài giảng sửa phát âm chuyên đề.
    - **Truy vấn mẫu:** `SELECT * FROM vw_DifficultPronunciationQuestions ORDER BY attempt_count DESC;`
13. **`vw_InactiveStudentsAlert`**
    - **Mục đích:** Cảnh báo các học viên đã bỏ bê luyện tập trên 7 ngày (`days_inactive >= 7`) để đội ngũ học vụ gửi email hoặc notification nhắc nhở.
    - **Truy vấn mẫu:** `SELECT * FROM vw_InactiveStudentsAlert ORDER BY days_inactive DESC;`
14. **`vw_ExamSetDifficultyStats`**
    - **Mục đích:** Đo lường độ khó thực tế của từng bộ đề thi thử (Exam Sets) thông qua điểm trung bình, điểm cao nhất/thấp nhất của thí sinh.
    - **Truy vấn mẫu:** `SELECT * FROM vw_ExamSetDifficultyStats;`
15. **`vw_ExaminerVoiceEvaluationStats`**
    - **Mục đích:** Đánh giá điểm thi thử phân theo từng giọng giám khảo AI (Anh, Mỹ, Úc) để kiểm định tính công bằng và độ khắt khe của AI.
    - **Truy vấn mẫu:** `SELECT * FROM vw_ExaminerVoiceEvaluationStats;`
16. **`vw_CompletedMockTests`**
    - **Mục đích:** Danh sách các đợt thi thử IELTS đã hoàn tất nộp bài, hiển thị thí sinh, giọng giám khảo AI và điểm Overall Band.
    - **Truy vấn mẫu:** `SELECT TOP 100 * FROM vw_CompletedMockTests ORDER BY completed_at DESC;`
17. **`vw_AdvancedSpeakingQuestions`**
    - **Mục đích:** Danh sách câu hỏi nâng cao trình độ CEFR `B2`, `C1`, `C2` hoặc câu hỏi chuyên sâu Part 2 & Part 3.
    - **Truy vấn mẫu:** `SELECT * FROM vw_AdvancedSpeakingQuestions WHERE cefr_level = 'C1';`
18. **`vw_TopicQuestionCoverage`**
    - **Mục đích:** Thống kê độ phủ số lượng câu hỏi hiện có theo từng Chủ đề (`Topic`) và từng Part IELTS.
    - **Truy vấn mẫu:** `SELECT * FROM vw_TopicQuestionCoverage ORDER BY question_count DESC;`

---

### PHẦN 3: DÀNH CHO QUẢN TRỊ VIÊN & KINH DOANH (Views 19 - 30)
*Tập trung vào: Báo cáo tài chính MRR theo tháng, phễu chuyển đổi khách hàng, cảnh báo rủi ro rời bỏ (Churn Risk), kiểm toán ví và quản lý khiếu nại CSAT.*

19. **`vw_MonthlyRevenueGrowth`**
    - **Mục đích:** Báo cáo tăng trưởng doanh thu theo tháng (MRR): phân tách rõ doanh thu gói Pro vs VIP, số lượng khách hàng thanh toán độc bản và giá trị đơn trung bình.
    - **Truy vấn mẫu:** `SELECT * FROM vw_MonthlyRevenueGrowth ORDER BY order_year DESC, order_month DESC;`
20. **`vw_UserAcquisitionFunnel`**
    - **Mục đích:** Báo cáo phễu chuyển đổi toàn diện: từ Thiết bị khách vãng lai ➔ Đăng ký tài khoản ➔ Người dùng tích cực luyện nói ➔ Khách hàng trả tiền (tính tỷ lệ chuyển đổi %).
    - **Truy vấn mẫu:** `SELECT * FROM vw_UserAcquisitionFunnel;`
21. **`vw_ExpiringSubscriptionsAlert`**
    - **Mục đích:** Cảnh báo học viên sắp hết hạn gói Pro/VIP trong 7 ngày tới hoặc vừa hết hạn trong 3 ngày qua để đội ngũ CSKH/Sales liên hệ tư vấn gia hạn.
    - **Truy vấn mẫu:** `SELECT * FROM vw_ExpiringSubscriptionsAlert ORDER BY days_until_expiration ASC;`
22. **`vw_PendingSubscriptionRequests`**
    - **Mục đích:** Màn hình chờ duyệt dành cho Admin: lọc tất cả đơn chuyển khoản nâng cấp gói đang ở trạng thái `pending`.
    - **Truy vấn mẫu:** `SELECT * FROM vw_PendingSubscriptionRequests ORDER BY created_at ASC;`
23. **`vw_RevenueByBillingPlan`**
    - **Mục đích:** Thống kê tổng doanh thu thực tế (VND) và số lượng đơn hàng thành công phân theo từng gói cước (`free`, `pro`, `vip`).
    - **Truy vấn mẫu:** `SELECT * FROM vw_RevenueByBillingPlan;`
24. **`vw_SubscriptionApprovalMetrics`**
    - **Mục đích:** Thống kê tỷ lệ duyệt đơn thanh toán (`approved`, `rejected`, `pending`) và tổng dòng tiền theo trạng thái.
    - **Truy vấn mẫu:** `SELECT * FROM vw_SubscriptionApprovalMetrics;`
25. **`vw_TopMonthlyTokenConsumers`**
    - **Mục đích:** Danh sách những học viên tiêu hao nhiều token nhất tháng để đánh giá người dùng tích cực và dự trù chi phí API LLM/Speech.
    - **Truy vấn mẫu:** `SELECT TOP 20 * FROM vw_TopMonthlyTokenConsumers ORDER BY monthly_token_used DESC;`
26. **`vw_AdminTokenGrantAudit`**
    - **Mục đích:** Nhật ký kiểm toán minh bạch ghi lại lịch sử Admin cấp/tặng token thủ công cho học viên kèm lý do cụ thể.
    - **Truy vấn mẫu:** `SELECT TOP 50 * FROM vw_AdminTokenGrantAudit ORDER BY created_at DESC;`
27. **`vw_UrgentFeedbackTickets`**
    - **Mục đích:** Lọc ra ngay lập tức các khiếu nại, đánh giá 1-2 sao hoặc có gắn cờ khẩn cấp để ban hỗ trợ giải quyết sự cố trong vòng 24 giờ.
    - **Truy vấn mẫu:** `SELECT * FROM vw_UrgentFeedbackTickets ORDER BY created_at DESC;`
28. **`vw_SystemFeedbackAnalysis`**
    - **Mục đích:** Tổng hợp điểm số đánh giá độ hài lòng CSAT (1 - 5 sao) phân theo từng hạng mục (UI, AI Accuracy, Audio Quality...).
    - **Truy vấn mẫu:** `SELECT * FROM vw_SystemFeedbackAnalysis;`
29. **`vw_GuestConversionStats`**
    - **Mục đích:** Thống kê số lượng thiết bị khách trải nghiệm thử và tỷ lệ chuyển đổi (`conversion_rate_percent`) sang tài khoản chính thức.
    - **Truy vấn mẫu:** `SELECT * FROM vw_GuestConversionStats;`
30. **`vw_Part2CueCardWithFollowUps`**
    - **Mục đích:** Nối cặp câu hỏi Part 2 (có Cue Card dàn ý) với các câu hỏi đào sâu Part 3 liên kết (`linked_part2_id`).
    - **Truy vấn mẫu:** `SELECT * FROM vw_Part2CueCardWithFollowUps;`

---

## 3. Stored procedure báo cáo

[create_stored_procedures.sql](create_stored_procedures.sql) định nghĩa hai procedure tùy chọn chỉ đọc, `sp_GetStudentReport` và `sp_GetSystemRevenueReport`. Các procedure nghiệp vụ cũ dùng để tạo ví, duyệt hoặc từ chối gói, cấp/trừ/reset token, hoàn tất thi và dọn guest thuộc lịch sử. Startup chỉ chạy migration và script trigger. Những DB đã cài bản cũ cần chuyển mọi caller ghi sang API trước khi phát hành.

## 4. Trigger và schema expand

Hai trigger được duy trì trong [create_triggers.sql](create_triggers.sql).

- `trg_Wallets_PreventNegativeBalance` ngăn cập nhật số dư âm.
- `trg_Users_PreventDeleteWithFinancialData` bảo vệ lịch sử học tập, thanh toán, giữ chỗ, số dư và audit.

Migration bỏ `trg_Users_AutoCreateWallet`, `trg_PracticeAnswers_UpdateStreakAndBand`, `trg_TestSessions_SyncUserProgress`, `trg_SubscriptionRequests_FulfillOnApproval`, `trg_TokenAllocations_SyncWallet` và `trg_Feedbacks_FlagLowRating`. Domain xử lý ví, tiến độ và chỉ báo đánh giá thấp. Bình luận giữ nguyên văn bản người dùng nhập.

| Bảng hoặc cột | Nội dung |
| --- | --- |
| `token_transactions` | Ledger theo người dùng với amount, kind, ref_type/ref_id, balance_after, request_id và created_at. Reserve/release ghi thay đổi giữ chỗ, còn commit/grant/subscription/daily_bonus/monthly_reset ghi thay đổi số dư. |
| `token_reservations` | Mỗi giữ chỗ ở trạng thái open, committed hoặc released. Giữ chỗ quá 5 phút không giảm số dư khả dụng và được scan để giải phóng. |
| `admin_audit_logs` | Hành động quản trị, đối tượng, snapshot trước/sau, người thực hiện và request_id. |
| `assessment_audit` | STT provider/model, thời lượng, giai đoạn, chi phí ước tính, outcome và correlation ID cho chẩn đoán. |
| `assessment_submissions` | Claim idempotency có lease và payload kết quả để replay, gồm bài khách và bài lạc đề. |
| `practice_answers`, `test_answers` | Thêm idempotency_key, request_id, provider, model, speech_evidence, audio_status và dữ liệu audio đang chờ upload. Ghi song song azure_result. |

Các timestamp mới dùng DATETIME2. Kiểu NVARCHAR(50) lịch sử là backlog pha contract. Index theo FK và unique index lọc NOT NULL bảo vệ answer. CHECK kiểm rating 1–5, part 1–3, band 0–9, trạng thái và số dư. Migration ghi số vi phạm và dùng WITH NOCHECK khi dữ liệu lịch sử cần được giữ.

Cơ sở dữ liệu `speakingsystem` trong container local có **6.000** bản ghi lịch sử có `parts_included=7` và vi phạm `ck_test_sessions_parts_included` và **0** sai lệch cột ORM sau hai lần migrate. Mã mới kiểm tra part lúc tạo phiên. Lịch sử vẫn đọc được.

```bash
cd backend
DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib venv/bin/python check_schema.py --database speakingsystem
```

---

## 5. `sp_CompleteMockTestSession`
- **Mục đích:** Hoàn tất bài thi thử: tự động tính trung bình cộng điểm các câu trả lời, lưu vào `test_sessions` và cập nhật `estimated_band` trên bảng `users`.
- **Tham số:** `@TestSessionId`

### 6. `sp_GetStudentReport`
- **Mục đích:** Xuất toàn bộ hồ sơ học tập của 1 học viên (Trả về 3 bảng kết quả: Thông tin cá nhân & ví, Điểm TB 4 kỹ năng, 5 bài luyện gần nhất).
- **Tham số:** `@StudentId`

### 7. `sp_DeductTokensForPractice`
- **Mục đích:** Trừ token khi học viên luyện nói; kiểm tra số dư an toàn, tăng `monthly_token_used` và tự động cộng dồn `day_streak`.
- **Tham số:** `@UserId`, `@TokensToDeduct`, `@IsSuccess OUTPUT`

### 8. `sp_GetSystemRevenueReport`
- **Mục đích:** Báo cáo tài chính doanh thu toàn hệ thống theo khoảng thời gian tùy chọn (mặc định lấy 30 ngày gần nhất).
- **Tham số:** `@StartDate`, `@EndDate`

### 9. `sp_ResetMonthlyTokensAllWallets`
- **Mục đích:** Chạy định kỳ vào ngày 1 hàng tháng để reset hạn mức token cho toàn bộ ví học viên theo chính sách gói cước.

### 10. `sp_CleanupStaleGuestTrials`
- **Mục đích:** Dọn dẹp dữ liệu rác khách vãng lai không hoạt động quá số ngày quy định để tối ưu dung lượng DB.
- **Tham số:** `@DaysInactive = 60`

---

## 4. TRIGGER VÀ SCHEMA EXPAND

Toàn bộ 8 Triggers nằm tại file [create_triggers.sql](create_triggers.sql) và được chia thành 4 nhóm nghiệp vụ:

### NHÓM A: Quản lý Tài khoản & Bảo toàn Dữ liệu
1. **`trg_Users_AutoCreateWallet`** (`users` | `AFTER INSERT`)
   - Tự động tạo ví `user_token_wallets` với 200 token khởi điểm khi có người dùng mới đăng ký.
2. **`trg_Users_PreventDeleteWithFinancialData`** (`users` | `INSTEAD OF DELETE`)
   - Chặn tuyệt đối hành vi xoá tài khoản người dùng đã có lịch sử làm bài hoặc nạp tiền; yêu cầu chuyển `status` thành `inactive` hoặc `banned`. Nếu là user trống chưa có hoạt động thì cho phép xoá an toàn.

### NHÓM B: Đồng bộ Tiến độ & Điểm số (Streak & Band)
3. **`trg_PracticeAnswers_UpdateStreakAndBand`** (`practice_answers` | `AFTER INSERT`)
   - Khi có bài luyện tập mới, tự động cập nhật `last_practice_date = GETDATE()`, tăng `day_streak` và làm tròn lại `estimated_band` của học viên.
4. **`trg_TestSessions_SyncUserProgress`** (`test_sessions` | `AFTER INSERT, UPDATE`)
   - Khi bài thi thử IELTS hoàn thành (`completed_at` và `overall_band`), tự động đồng bộ ngày luyện tập, cập nhật `day_streak` và cập nhật `estimated_band` chuẩn xác từ kết quả thi thử.

### NHÓM C: Tài chính & Kiểm soát Token
5. **`trg_Wallets_PreventNegativeBalance`** (`user_token_wallets` | `AFTER UPDATE`)
   - Kiểm tra số dư token; nếu `token_balance < 0` lập tức `ROLLBACK TRANSACTION` để bảo vệ tài chính trước lỗi race condition hoặc tấn công gian lận.
6. **`trg_SubscriptionRequests_FulfillOnApproval`** (`subscription_requests` | `AFTER UPDATE`)
   - Khi trạng thái đơn hàng nạp tiền đổi từ `pending` sang `approved`, trigger tự động cộng token tương ứng của gói, nâng cấp `plan_code` và gia hạn ngày hết hạn `expires_at` của ví.
7. **`trg_TokenAllocations_SyncWallet`** (`token_allocations` | `AFTER INSERT`)
   - Khi Admin cấp phát/tặng token qua bảng kiểm toán, trigger tự động tăng số dư `token_balance` của học viên mà không phụ thuộc vào code backend.

### NHÓM D: Chăm sóc Khách hàng & Hài lòng (CSAT)
8. **`trg_Feedbacks_FlagLowRating`** (`user_feedbacks` | `AFTER INSERT`)
   - Khi học viên đánh giá 1 hoặc 2 sao, trigger tự động gắn cờ `[CẦN HỖ TRỢ GẤP - ĐÁNH GIÁ THẤP]` để CSKH ưu tiên xử lý trong vòng 24 giờ.

---

## 5. HƯỚNG DẪN THAO TÁC TRÊN DBEAVER

1. **Vị trí cây thư mục chuẩn:**
   - Mở rộng: **`speakingsystem`** ➔ **`Schemas`** ➔ **`dbo`**
   - Click vào:
     - 📁 **`Tables`**: Các bảng nghiệp vụ và audit sau migration.
     - 📁 **`Views`**: Đủ **30 Views** nghiệp vụ phân theo 3 nhóm người dùng.
     - 📁 **`Procedures`**: Các procedure báo cáo có thể cài riêng.
     - Nhấp đúp vào bảng `users`, `practice_answers`, `user_token_wallets`, `test_sessions`, `subscription_requests`... ➔ Chọn tab **Triggers** để xem các trigger toàn vẹn còn hiệu lực.

2. **Cách mở tab gõ lệnh SQL (SQL Editor):**
   - Nhấn phím tắt **`F3`** (hoặc chuột phải vào `speakingsystem` ➔ chọn **SQL Editor**).
   - Luôn nhớ dòng đầu tiên:
     ```sql
     USE speakingsystem;
     ```
   - Quét chọn khối lệnh cần chạy và nhấn **`Ctrl + Enter`** (hoặc `Cmd + Enter` trên Mac).
