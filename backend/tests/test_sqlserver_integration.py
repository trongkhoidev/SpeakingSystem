"""Isolated SQL Server tests. Always connect to the local Docker instance."""
import os
import unittest
import uuid
from pathlib import Path

import pyodbc

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.infra.db import Base
from app.infra.db.models import (
    AdminAuditLog, PracticeAnswer, SubscriptionRequest, TokenTransaction, User, UserTokenWallet,
)
from sqlalchemy.exc import IntegrityError
from check_schema import local_url, schema_differences
from app.api.admin_routes import allocate_tokens, approve_subscription_request
from app.domain.wallet import TokenService
import migrate_db


@unittest.skipUnless(os.getenv("INTEGRATION_DB") == "1", "Set INTEGRATION_DB=1 for SQL Server in Docker")
class SQLServerIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = f"lexilearn_qa_{uuid.uuid4().hex}"
        url = local_url("master")
        pyodbc.pooling = False
        master = create_engine(url, isolation_level="AUTOCOMMIT", hide_parameters=True)
        with master.connect() as conn:
            conn.execute(text(f"CREATE DATABASE [{cls.name}]"))
        cls.addClassCleanup(master.dispose)
        cls.engine = create_engine(url.set(database=cls.name), hide_parameters=True)

        def drop_test_database():
            cls.engine.dispose()
            with master.connect() as conn:
                conn.execute(text(f"DROP DATABASE [{cls.name}]"))
        cls.addClassCleanup(drop_test_database)
        Base.metadata.create_all(cls.engine)
        with cls.engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE dbo.test_sessions DROP COLUMN guest_id")
            conn.exec_driver_sql("ALTER TABLE dbo.practice_answers DROP COLUMN request_id")
            conn.exec_driver_sql("ALTER TABLE dbo.user_feedbacks DROP CONSTRAINT ck_user_feedbacks_rating")
            conn.exec_driver_sql("INSERT INTO dbo.user_feedbacks (id, rating) VALUES ('legacy-invalid-rating', 9)")
            # Simulate an upgrade from databases that installed the old business triggers.
            conn.exec_driver_sql("""
                CREATE TRIGGER dbo.trg_TokenAllocations_SyncWallet ON token_allocations AFTER INSERT AS
                UPDATE w SET token_balance = w.token_balance + i.amount
                FROM user_token_wallets w JOIN inserted i ON i.user_id = w.user_id
            """)
            conn.exec_driver_sql("""
                CREATE TRIGGER dbo.trg_SubscriptionRequests_FulfillOnApproval ON subscription_requests AFTER UPDATE AS
                UPDATE w SET token_balance = w.token_balance + 1200, plan_code = i.plan_code
                FROM user_token_wallets w JOIN inserted i ON i.user_id = w.user_id
                JOIN deleted d ON d.id = i.id WHERE d.status = 'pending' AND i.status = 'approved'
            """)
        cls.legacy_violations = migrate_db.migrate(cls.engine)
        cls.second_pass_violations = migrate_db.migrate(cls.engine)

    def test_grants_and_subscription_credit_once_and_preserve_plus(self):
        with Session(self.engine, autoflush=False) as db:
            admin = User(id="admin", email="admin@example.com", role="admin")
            user = User(id="learner", email="learner@example.com")
            db.add_all([admin, user])
            db.commit()
            wallet = TokenService.get_or_create_wallet(db, user)
            wallet.plan_code = "plus"
            wallet.expires_at = "2099-09-01T00:00:00"
            wallet.token_balance = 100
            req = SubscriptionRequest(user_id=user.id, plan_code="basic", amount_vnd=69000)
            db.add(req)
            db.commit()
            self.assertEqual(allocate_tokens({"email": user.email, "amount": 25}, db, admin)["new_balance"], 125)
            self.assertEqual(approve_subscription_request(req.id, db, admin)["new_balance"], 1325)
            wallet = db.query(UserTokenWallet).filter_by(user_id=user.id).one()
            self.assertEqual(wallet.plan_code, "plus")
            self.assertEqual(wallet.expires_at, "2099-09-01T00:00:00")
            self.assertEqual([row[0] for row in db.query(TokenTransaction.amount).filter_by(user_id=user.id).order_by(
                TokenTransaction.created_at, TokenTransaction.amount
            )], [200, 25, 1200])
            self.assertEqual(db.query(AdminAuditLog).filter_by(admin_id=admin.id).count(), 2)


    def test_metadata_matches_after_two_migrations(self):
        self.assertEqual(schema_differences(self.engine), [])
        self.assertEqual(self.legacy_violations, {"ck_user_feedbacks_rating": 1})
        self.assertEqual(self.legacy_violations, self.second_pass_violations)
        with self.engine.connect() as conn:
            names = conn.execute(text("SELECT name FROM sys.triggers WHERE parent_class = 1")).scalars()
            self.assertEqual(set(names), {
                "trg_Wallets_PreventNegativeBalance", "trg_Users_PreventDeleteWithFinancialData",
            })

    def test_filtered_unique_index_and_check_are_enforced(self):
        with Session(self.engine) as db:
            db.add_all([PracticeAnswer(), PracticeAnswer(), PracticeAnswer(idempotency_key="unique-example")])
            db.commit()
            db.add(PracticeAnswer(idempotency_key="unique-example"))
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()
            db.add(PracticeAnswer(overall_band=10))
            with self.assertRaises(IntegrityError):
                db.commit()
