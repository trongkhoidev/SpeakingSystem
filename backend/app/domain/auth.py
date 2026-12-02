"""Authentication routes for Google OAuth login and guest trials."""
from app.infra.db.repositories import select_rows
import asyncio
import logging
import re
from datetime import datetime


from fastapi import HTTPException, status
from app.integrations.identity import verify_google_token
from sqlalchemy.orm import Session
from app.infra.config import settings
from app.domain.wallet import TokenService
from sqlalchemy import func, or_


from app.infra.db.models import GuestTrial, User
from app.domain.guest_trial import TrialService
from app.domain.security import create_access_token

logger = logging.getLogger(__name__)

FINGERPRINT_PATTERN = re.compile(r"[A-Za-z0-9_-]{8,128}")

def _get_admin_email_set() -> set[str]:
    return {
        e.strip().lower()
        for e in (settings.ADMIN_EMAILS or "").split(",")
        if e.strip()
    }

def attach_wallet_info(user: User) -> None:
    """Attach wallet fields used by the response schema."""
    if user.wallet:
        user.token_balance = user.wallet.token_balance or 0
        user.plan_code = user.wallet.plan_code or "free"
        user.expires_at = user.wallet.expires_at
    else:
        user.token_balance = 0
        user.plan_code = "free"
        user.expires_at = None

async def google_login(login_data, request, db):
    """Authenticate with Google ID Token."""

    if not settings.GOOGLE_CLIENT_ID:
        logger.error("GOOGLE_CLIENT_ID is not configured")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Auth system misconfigured"
        )

    try:
        payload = await verify_google_token(login_data.id_token, settings.GOOGLE_CLIENT_ID)
    except Exception:
        logger.warning("google_identity_rejected")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google ID Token"
        )

    return await asyncio.to_thread(_sign_in, db, payload, request.headers.get("X-Device-Fingerprint"))


def _sign_in(db, payload, fingerprint):
    google_sub = payload.get("sub")
    email = payload.get("email")
    name = payload.get("name")
    picture = payload.get("picture")

    if not google_sub:
        raise HTTPException(status_code=401, detail="Invalid Google ID Token")

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email not provided in Google ID Token"
        )

    normalized_email = email.lower()
    verified_email = payload.get("email_verified") is True and (
        normalized_email.endswith("@gmail.com") or bool(payload.get("hd"))
    )
    is_env_admin = verified_email and normalized_email in _get_admin_email_set()

    try:
        user = select_rows(db, User).filter(or_(User.google_id == google_sub, User.id == google_sub)).one_or_none()
        if user is None:
            user = (
                select_rows(db, User)
                .with_hint(User, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
                .filter(func.lower(User.email) == normalized_email)
                .one_or_none()
            )
            if user is None:
                user = User(id=google_sub, email=email, role="admin" if is_env_admin else "user")
                db.add(user)
            elif user.google_id != google_sub and not (
                is_env_admin and user.google_id is None and not user.id.isdecimal()
            ):
                raise HTTPException(409, "This email is already registered. Contact support to link your Google account.")

        if user.google_id and user.google_id != google_sub:
            raise HTTPException(409, "This account is already linked to a different Google account.")
        if user.status in {"suspended", "inactive", "banned"}:
            raise HTTPException(403, "Account suspended")
        user.full_name = name
        user.avatar_url = picture
        user.google_id = google_sub
        if is_env_admin:
            user.role = "admin"

        db.flush()
        TokenService.lock_wallet(db, user)
        db.commit()
        db.refresh(user)

        # Link the device fingerprint to this account for conversion tracking.
        if fingerprint:
            trial = select_rows(db, GuestTrial).filter(GuestTrial.guest_id == fingerprint).first()
            if trial and not trial.converted_user_id:
                trial.converted_user_id = user.id
                db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.error("Database error during Google login", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable. Please try again."
        )

    access_token = create_access_token(data={
        "sub": user.id,
        "email": user.email,
        "role": user.role,
    })

    attach_wallet_info(user)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }

def _new_guest_trials_today(db: Session, ip: str) -> int:
    today = datetime.utcnow().strftime("%Y-%m-%d")
    return select_rows(db, GuestTrial).filter(
        GuestTrial.last_ip == ip,
        GuestTrial.created_at >= today,
    ).count()

def guest_login(request, db):
    """Issue a trial token for a guest user using device fingerprint."""
    fingerprint = (request.headers.get("X-Device-Fingerprint") or "").strip()
    if not FINGERPRINT_PATTERN.fullmatch(fingerprint):
        raise HTTPException(
            status_code=400,
            detail="A valid device fingerprint is required for guest trial."
        )

    ip = request.client.host if request.client else None
    known = select_rows(db, GuestTrial).filter(GuestTrial.guest_id == fingerprint).first()
    if known is None and ip and _new_guest_trials_today(db, ip) >= settings.MAX_NEW_GUEST_TRIALS_PER_IP_PER_DAY:
        raise HTTPException(
            status_code=403,
            detail="Too many guest trials from this network today. Please sign in with Google to continue."
        )

    trial = TrialService.get_or_create_trial(
        db,
        fingerprint,
        user_agent=request.headers.get("User-Agent"),
        ip=ip,
    )

    if TrialService.remaining_points(trial) <= 0:
        raise HTTPException(
            status_code=403,
            detail="Guest trial quota reached on this device. Please sign in with Google to continue."
        )

    guest_id = f"guest-{fingerprint[:16]}"
    guest_email = f"{guest_id}@lexilearn.guest"

    access_token = create_access_token(data={
        "sub": guest_id,
        "email": guest_email,
        "role": "guest",
        "fingerprint": fingerprint
    })

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": guest_id,
            "email": guest_email,
            "full_name": "Guest User",
            "role": "guest"
        }
    }

def get_me(current_user):
    """Get current authenticated user profile."""
    return current_user

def find_user(db, user_id):
    return select_rows(db, User).filter_by(id=user_id).first()
