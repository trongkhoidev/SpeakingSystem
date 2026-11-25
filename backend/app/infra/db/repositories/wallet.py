"""Repository queries for wallet serialization and reservation expiry."""
from app.infra.db.models import TokenReservation, User, UserTokenWallet
from app.infra.db.repositories.assessments import utc_now


def lock_user(db, user_id):
    return db.query(User).with_hint(User, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql").filter_by(
        id=user_id,
    ).populate_existing().one()


def find_wallet(db, user_id, *, refresh=False):
    query = db.query(UserTokenWallet).filter_by(user_id=user_id)
    return (query.populate_existing() if refresh else query).first()


def expired_users(db):
    return db.query(User).join(TokenReservation, TokenReservation.user_id == User.id).filter(
        TokenReservation.status == "open", TokenReservation.expires_at <= utc_now(),
    ).order_by(User.id).distinct().limit(100).all()
