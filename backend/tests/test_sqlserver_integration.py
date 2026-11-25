"""Isolated SQL Server tests. Always connect to the local Docker instance."""
import os
import subprocess
import unittest
import uuid
from pathlib import Path

import pyodbc

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models.sqlalchemy_models import SubscriptionRequest, User, UserTokenWallet
from app.routes.admin_routes import allocate_tokens, approve_subscription_request
from app.services.token_service import TokenService
import migrate_db


@unittest.skipUnless(os.getenv("INTEGRATION_DB") == "1", "Set INTEGRATION_DB=1 for SQL Server in Docker")
class SQLServerIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        password = os.getenv("LOCAL_SQLSERVER_PASSWORD") or subprocess.check_output(
            ["docker", "exec", "english_learning_sqlserver", "printenv", "SA_PASSWORD"], text=True
        ).strip()
        if not password:
            raise RuntimeError("The local SQL Server password is unavailable")
        cls.name = f"lexilearn_qa_{uuid.uuid4().hex}"
        url = URL.create(
            "mssql+pyodbc", username="sa", password=password,
            host="127.0.0.1", port=1433, database="master",
            query={"driver": "ODBC Driver 18 for SQL Server", "TrustServerCertificate": "yes"},
        )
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
        migrate_db.migrate(cls.engine)
        migrate_db.migrate(cls.engine)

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
