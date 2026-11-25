-- Integrity triggers only. Applied by migrate_db.py after schema expansion.
DROP TRIGGER IF EXISTS dbo.trg_Users_AutoCreateWallet;
DROP TRIGGER IF EXISTS dbo.trg_PracticeAnswers_UpdateStreakAndBand;
DROP TRIGGER IF EXISTS dbo.trg_TestSessions_SyncUserProgress;
DROP TRIGGER IF EXISTS dbo.trg_SubscriptionRequests_FulfillOnApproval;
DROP TRIGGER IF EXISTS dbo.trg_TokenAllocations_SyncWallet;
DROP TRIGGER IF EXISTS dbo.trg_Feedbacks_FlagLowRating;
GO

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
           OR EXISTS (SELECT 1 FROM token_allocations ta WHERE ta.user_id = d.id OR ta.admin_id = d.id)
           OR EXISTS (SELECT 1 FROM token_transactions tx WHERE tx.user_id = d.id)
           OR EXISTS (SELECT 1 FROM token_reservations tr WHERE tr.user_id = d.id)
           OR EXISTS (SELECT 1 FROM admin_audit_logs a WHERE a.admin_id = d.id)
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

