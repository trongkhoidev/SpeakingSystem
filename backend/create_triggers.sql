-- ============================================================================
-- DATABASE TRIGGERS CHO HỆ THỐNG SPEAKINGSYSTEM (LEXILEARN)
-- Microsoft SQL Server / Azure SQL Database
-- Bao gồm 8 Triggers nghiệp vụ tự động hóa và bảo vệ tính toàn vẹn dữ liệu
-- ============================================================================

-- ============================================================================
-- NHÓM 1: QUẢN LÝ TÀI KHOẢN VÀ BẢO TOÀN DỮ LIỆU NGƯỜI DÙNG
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Trigger 1: Tự động khởi tạo ví Token khi có Học viên mới đăng ký
-- Bảng áp dụng: users | Sự kiện: AFTER INSERT
-- Nghiệp vụ: Đảm bảo 100% người dùng luôn có ví token đi kèm với 200 token
-- khởi điểm mà không cần code backend phải gọi 2 lần lệnh insert.
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_Users_AutoCreateWallet
ON users
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO user_token_wallets (
        id, user_id, plan_code, token_balance, monthly_token_used, lifetime_token_used, monthly_token_limit, created_at
    )
    SELECT 
        LOWER(NEWID()),
        i.id,
        'free',
        200, -- 200 tokens khởi điểm cho tài khoản mới
        0,
        0,
        200,
        CONVERT(NVARCHAR(50), GETDATE(), 126)
    FROM inserted i
    WHERE NOT EXISTS (
        SELECT 1 FROM user_token_wallets w WHERE w.user_id = i.id
    );
END;
GO

-- ----------------------------------------------------------------------------
-- Trigger 2: Ngăn chặn xóa nhầm tài khoản có dữ liệu học tập hoặc thanh toán
-- Bảng áp dụng: users | Sự kiện: INSTEAD OF DELETE
-- Nghiệp vụ: Bảo vệ tính toàn vẹn dữ liệu và kiểm toán tài chính. Nếu tài khoản
-- đã phát sinh lịch sử nạp tiền hoặc làm bài luyện tập/thi thử, trigger chặn xóa
-- và yêu cầu chuyển trạng thái status = 'inactive' hoặc 'banned'. Nếu tài khoản
-- rác/trống thì cho phép xóa an toàn và xóa ví liên quan.
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_Users_PreventDeleteWithFinancialData
ON users
INSTEAD OF DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (
        SELECT 1 
        FROM deleted d
        WHERE EXISTS (SELECT 1 FROM subscription_requests sr WHERE sr.user_id = d.id)
           OR EXISTS (SELECT 1 FROM practice_sessions ps WHERE ps.user_id = d.id)
           OR EXISTS (SELECT 1 FROM test_sessions ts WHERE ts.user_id = d.id)
    )
    BEGIN
        RAISERROR(N'Bảo mật dữ liệu: Không thể xoá tài khoản người dùng đã có lịch sử học tập hoặc giao dịch thanh toán! Vui lòng cập nhật status = ''inactive'' hoặc ''banned''.', 16, 1);
        ROLLBACK TRANSACTION;
        RETURN;
    END

    -- Nếu là user rác chưa có dữ liệu lịch sử, cho phép xóa an toàn kèm ví
    DELETE w FROM user_token_wallets w JOIN deleted d ON w.user_id = d.id;
    DELETE u FROM users u JOIN deleted d ON u.id = d.id;
END;
GO

-- ============================================================================
-- NHÓM 2: THEO DÕI TIẾN ĐỘ HỌC TẬP VÀ ĐIỂM SỐ (STREAK & BAND)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Trigger 3: Cập nhật Streak và Band điểm khi có bài luyện tập mới (Practice)
-- Bảng áp dụng: practice_answers | Sự kiện: AFTER INSERT
-- Nghiệp vụ: Mỗi khi AI chấm xong 1 câu trả lời trong phòng luyện tập, trigger:
--   1. Cập nhật last_practice_date = ngày hôm nay
--   2. day_streak = tăng thêm 1 nếu là ngày liên tiếp, hoặc reset thành 1 nếu gián đoạn
--   3. estimated_band = tính lại điểm trung bình làm tròn 0.5 theo chuẩn IELTS
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_PracticeAnswers_UpdateStreakAndBand
ON practice_answers
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    ;WITH NewAnswerUsers AS (
        SELECT DISTINCT ps.user_id, i.overall_band
        FROM inserted i
        JOIN practice_sessions ps ON i.session_id = ps.id
        WHERE ps.user_id IS NOT NULL AND i.overall_band IS NOT NULL
    )
    UPDATE u
    SET 
        u.day_streak = CASE 
            WHEN u.last_practice_date = CAST(GETDATE() AS DATE) THEN u.day_streak
            WHEN u.last_practice_date = CAST(DATEADD(day, -1, GETDATE()) AS DATE) THEN u.day_streak + 1
            ELSE 1
        END,
        u.last_practice_date = CAST(GETDATE() AS DATE),
        u.estimated_band = ISNULL((
            SELECT CAST(ROUND(AVG(pa.overall_band) * 2, 0) / 2 AS DECIMAL(3, 1))
            FROM practice_answers pa
            JOIN practice_sessions ps ON pa.session_id = ps.id
            WHERE ps.user_id = u.id AND pa.overall_band IS NOT NULL
        ), u.estimated_band)
    FROM users u
    JOIN NewAnswerUsers nau ON u.id = nau.user_id;
END;
GO

-- ----------------------------------------------------------------------------
-- Trigger 4: Đồng bộ Tiến độ và Band điểm khi hoàn thành Bài Thi Thử (Mock Test)
-- Bảng áp dụng: test_sessions | Sự kiện: AFTER INSERT, UPDATE
-- Nghiệp vụ: Khi học viên hoàn thành bài thi thử IELTS (test_sessions có completed_at
-- và overall_band), trigger tự động ghi nhận ngày luyện, cập nhật chuỗi Streak
-- và gán điểm thi thử chuẩn xác vào hồ sơ học viên.
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_TestSessions_SyncUserProgress
ON test_sessions
AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    ;WITH CompletedSessions AS (
        SELECT DISTINCT i.user_id, i.overall_band
        FROM inserted i
        WHERE i.user_id IS NOT NULL 
          AND i.completed_at IS NOT NULL 
          AND i.overall_band IS NOT NULL
    )
    UPDATE u
    SET 
        u.day_streak = CASE 
            WHEN u.last_practice_date = CAST(GETDATE() AS DATE) THEN u.day_streak
            WHEN u.last_practice_date = CAST(DATEADD(day, -1, GETDATE()) AS DATE) THEN u.day_streak + 1
            ELSE 1
        END,
        u.last_practice_date = CAST(GETDATE() AS DATE),
        u.estimated_band = cs.overall_band
    FROM users u
    JOIN CompletedSessions cs ON u.id = cs.user_id;
END;
GO

-- ============================================================================
-- NHÓM 3: TÀI CHÍNH, GÓI CƯỚC VÀ KIỂM SOÁT TOKEN
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Trigger 5: Ngăn chặn số dư Token bị âm (Data Integrity Protection)
-- Bảng áp dụng: user_token_wallets | Sự kiện: AFTER UPDATE
-- Nghiệp vụ: Bảo vệ doanh thu hệ thống. Nếu bất kỳ luồng nào cố tình trừ token
-- vượt quá số dư hiện có (dẫn đến token_balance < 0), trigger sẽ tự động
-- ROLLBACK TRANSACTION và ném lỗi từ chối giao dịch.
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_Wallets_PreventNegativeBalance
ON user_token_wallets
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM inserted WHERE token_balance < 0)
    BEGIN
        RAISERROR(N'Lỗi nghiêm trọng: Số dư token không thể là số âm! Giao dịch đã bị huỷ.', 16, 1);
        ROLLBACK TRANSACTION;
        RETURN;
    END
END;
GO

-- ----------------------------------------------------------------------------
-- Trigger 6: Tự động cộng Token và gia hạn gói khi Admin duyệt nạp tiền
-- Bảng áp dụng: subscription_requests | Sự kiện: AFTER UPDATE
-- Nghiệp vụ: Bất cứ khi nào trạng thái đơn hàng chuyển sang 'approved' (kể cả thao tác
-- qua giao diện Admin Web, DBeaver hay API bên thứ 3), trigger tự động:
--   1. Cập nhật mã gói cước (pro / vip) vào ví người dùng
--   2. Cộng thêm hạn mức token của gói (lấy từ billing_plans)
--   3. Tính toán gia hạn expires_at chính xác theo số tháng (duration_months)
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_SubscriptionRequests_FulfillOnApproval
ON subscription_requests
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (
        SELECT 1 
        FROM inserted i
        JOIN deleted d ON i.id = d.id
        WHERE d.status = 'pending' AND i.status = 'approved'
    )
    BEGIN
        UPDATE w
        SET 
            w.plan_code = i.plan_code,
            w.token_balance = w.token_balance + ISNULL(bp.monthly_tokens, 500),
            w.monthly_token_limit = ISNULL(bp.monthly_tokens, 500),
            w.expires_at = CONVERT(NVARCHAR(50), DATEADD(month, ISNULL(i.duration_months, 1), GETDATE()), 126)
        FROM user_token_wallets w
        JOIN inserted i ON w.user_id = i.user_id
        JOIN deleted d ON i.id = d.id
        LEFT JOIN billing_plans bp ON i.plan_code = bp.code
        WHERE d.status = 'pending' AND i.status = 'approved';
    END
END;
GO

-- ----------------------------------------------------------------------------
-- Trigger 7: Tự động cộng Token khi Admin cấp phát / Thưởng (Token Allocations)
-- Bảng áp dụng: token_allocations | Sự kiện: AFTER INSERT
-- Nghiệp vụ: Mỗi khi Admin ghi nhận một bản ghi tặng token thủ công hoặc thưởng
-- thử thách, trigger tự động tăng token_balance trong bảng user_token_wallets.
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_TokenAllocations_SyncWallet
ON token_allocations
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    UPDATE w
    SET w.token_balance = w.token_balance + i.amount
    FROM user_token_wallets w
    JOIN inserted i ON w.user_id = i.user_id;
END;
GO

-- ============================================================================
-- NHÓM 4: CHĂM SÓC KHÁCH HÀNG & PHẢN HỒI (CSAT)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Trigger 8: Tự động phát hiện phản hồi đánh giá tiêu cực (1-2 sao)
-- Bảng áp dụng: user_feedbacks | Sự kiện: AFTER INSERT
-- Nghiệp vụ: Gắn tiền tố [CẦN HỖ TRỢ GẤP - ĐÁNH GIÁ THẤP] vào nội dung
-- khi học viên đánh giá 1-2 sao để bộ phận CSKH và kỹ thuật AI ưu tiên xử lý.
-- ----------------------------------------------------------------------------
CREATE OR ALTER TRIGGER trg_Feedbacks_FlagLowRating
ON user_feedbacks
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    UPDATE f
    SET f.comment = N'[CẦN HỖ TRỢ GẤP - ĐÁNH GIÁ THẤP] ' + ISNULL(f.comment, N'')
    FROM user_feedbacks f
    JOIN inserted i ON f.id = i.id
    WHERE i.rating <= 2 
      AND (f.comment IS NULL OR f.comment NOT LIKE N'[CẦN HỖ TRỢ GẤP%');
END;
GO
