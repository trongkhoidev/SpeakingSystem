-- Optional read-only reports. Business writes use domain services.

CREATE OR ALTER PROCEDURE sp_GetStudentReport
    @StudentId NVARCHAR(255)
AS
BEGIN
    SET NOCOUNT ON;

    -- Phần 1: Thông tin học viên & Ví token
    SELECT
        u.id AS student_id,
        u.full_name,
        u.email,
        u.day_streak,
        u.estimated_band,
        u.last_practice_date,
        w.plan_code,
        w.token_balance,
        w.monthly_token_used,
        w.lifetime_token_used,
        w.expires_at
    FROM users u
    LEFT JOIN user_token_wallets w ON u.id = w.user_id
    WHERE u.id = @StudentId;

    -- Phần 2: Điểm số trung bình 4 kỹ năng IELTS
    SELECT
        COUNT(pa.id) AS total_answers_graded,
        CAST(AVG(pa.fc_band) AS DECIMAL(3, 1)) AS avg_fluency,
        CAST(AVG(pa.lr_band) AS DECIMAL(3, 1)) AS avg_lexical,
        CAST(AVG(pa.gra_band) AS DECIMAL(3, 1)) AS avg_grammar,
        CAST(AVG(pa.pronunciation_band) AS DECIMAL(3, 1)) AS avg_pronunciation,
        CAST(AVG(pa.overall_band) AS DECIMAL(3, 1)) AS avg_overall_band
    FROM practice_sessions ps
    JOIN practice_answers pa ON ps.id = pa.session_id
    WHERE ps.user_id = @StudentId AND pa.overall_band IS NOT NULL;

    -- Phần 3: 5 bài luyện tập gần nhất
    SELECT TOP 5
        ps.title AS session_title,
        ps.part,
        pa.overall_band,
        pa.pronunciation_band,
        pa.created_at
    FROM practice_sessions ps
    JOIN practice_answers pa ON ps.id = pa.session_id
    WHERE ps.user_id = @StudentId
    ORDER BY pa.created_at DESC;
END;
GO

CREATE OR ALTER PROCEDURE sp_GetSystemRevenueReport
    @StartDate NVARCHAR(50) = NULL,
    @EndDate NVARCHAR(50) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    IF @StartDate IS NULL
        SET @StartDate = CONVERT(NVARCHAR(50), DATEADD(month, -1, GETDATE()), 126);
    IF @EndDate IS NULL
        SET @EndDate = CONVERT(NVARCHAR(50), GETDATE(), 126);

    SELECT
        sr.plan_code,
        ISNULL(bp.name, sr.plan_code) AS plan_name,
        COUNT(*) AS total_transactions,
        SUM(sr.amount_vnd) AS total_revenue_vnd,
        AVG(sr.amount_vnd) AS avg_transaction_value_vnd
    FROM subscription_requests sr
    LEFT JOIN billing_plans bp ON sr.plan_code = bp.code
    WHERE sr.status = 'approved'
      AND sr.created_at >= @StartDate
      AND sr.created_at <= @EndDate
    GROUP BY sr.plan_code, bp.name
    ORDER BY total_revenue_vnd DESC;

    -- Tổng kết toàn hệ thống
    SELECT
        COUNT(*) AS overall_total_transactions,
        SUM(amount_vnd) AS overall_revenue_vnd,
        @StartDate AS report_from_date,
        @EndDate AS report_to_date
    FROM subscription_requests
    WHERE status = 'approved'
      AND created_at >= @StartDate
      AND created_at <= @EndDate;
END;
GO
