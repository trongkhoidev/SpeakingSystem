"""Authentication routes for Google OAuth login and guest trials."""

import logging
import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.token_service import TokenService
from app.core.database import get_db
from app.models.schemas import GoogleLoginRequest, Token, User as UserSchema
from app.models.sqlalchemy_models import GuestTrial, User
from app.services.trial_service import TrialService
from app.utils.security import create_access_token, decode_access_token

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

security = HTTPBearer()

# Fingerprints come from the client, so only accept a plausible, bounded format.
FINGERPRINT_PATTERN = re.compile(r"[A-Za-z0-9_-]{8,128}")


def _get_admin_email_set() -> set[str]:
    return {
        e.strip().lower()
        for e in (settings.ADMIN_EMAILS or "").split(",")
        if e.strip()
    }


def _attach_wallet_info(user: User) -> None:
    """Attach wallet fields used by the response schema."""
    if user.wallet:
        user.token_balance = user.wallet.token_balance or 0
        user.plan_code = user.wallet.plan_code or "free"
        user.expires_at = user.wallet.expires_at
    else:
        user.token_balance = 0
        user.plan_code = "free"
        user.expires_at = None


async def get_current_user(
    auth: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> Any:
    """Dependency to get the current authenticated user."""

    payload = decode_access_token(auth.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    role = payload.get("role", "user")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not find user ID in token",
        )

    if role == "guest":
        # Guests are not stored in the users table; endpoints use the dict form.
        return {
            "id": user_id,
            "role": "guest",
            "email": f"{user_id}@lexilearn.guest",
            "full_name": "Guest User",
            "fingerprint": payload.get("fingerprint", "")
        }

    try:
        user = db.query(User).filter(User.id == user_id).first()
    except OperationalError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable.",
        )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in database",
        )

    # The database role is authoritative: a demoted admin loses access on the next request,
    # not when an old 24h token expires.
    _attach_wallet_info(user)
    return user


@router.post("/google", response_model=Token)
async def google_login(
    login_data: GoogleLoginRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """Authenticate with Google ID Token."""

    if not settings.GOOGLE_CLIENT_ID:
        logger.error("GOOGLE_CLIENT_ID is not configured")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Auth system misconfigured"
        )

    try:
        # Handles JWKS fetching, caching, and iss/aud/exp validation.
        payload = id_token.verify_oauth2_token(
            login_data.id_token,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID
        )
    except Exception as jwt_err:
        logger.warning(f"Google ID token rejected: {jwt_err}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google ID Token"
        )

    google_sub = payload.get("sub")
    email = payload.get("email")
    name = payload.get("name")
    picture = payload.get("picture")

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email not provided in Google ID Token"
        )

    try:
        is_env_admin = email.lower() in _get_admin_email_set()

        user = db.query(User).filter(User.id == google_sub).first()
        if not user:
            user = User(
                id=google_sub,
                email=email,
                full_name=name,
                avatar_url=picture,
                google_id=google_sub,
                role="admin" if is_env_admin else "user"
            )
            db.add(user)
        else:
            user.full_name = name
            user.avatar_url = picture
            user.google_id = google_sub
            if is_env_admin and user.role != "admin":
                user.role = "admin"

        db.flush()
        TokenService.lock_wallet(db, user)
        db.commit()
        db.refresh(user)

        # Link the device fingerprint to this account for conversion tracking.
        fingerprint = request.headers.get("X-Device-Fingerprint")
        if fingerprint:
            trial = db.query(GuestTrial).filter(GuestTrial.guest_id == fingerprint).first()
            if trial and not trial.converted_user_id:
                trial.converted_user_id = user.id
                db.commit()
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

    _attach_wallet_info(user)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }


def _new_guest_trials_today(db: Session, ip: str) -> int:
    today = datetime.utcnow().strftime("%Y-%m-%d")
    return db.query(GuestTrial).filter(
        GuestTrial.last_ip == ip,
        GuestTrial.created_at >= today,
    ).count()


@router.post("/guest", response_model=Token)
async def guest_login(request: Request, db: Session = Depends(get_db)):
    """Issue a trial token for a guest user using device fingerprint."""
    fingerprint = (request.headers.get("X-Device-Fingerprint") or "").strip()
    if not FINGERPRINT_PATTERN.fullmatch(fingerprint):
        raise HTTPException(
            status_code=400,
            detail="A valid device fingerprint is required for guest trial."
        )

    ip = request.client.host if request.client else None
    known = db.query(GuestTrial).filter(GuestTrial.guest_id == fingerprint).first()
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

    if TrialService._remaining_points(trial) <= 0:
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


@router.get("/me", response_model=UserSchema)
async def get_me(current_user: User = Depends(get_current_user)):
    """Get current authenticated user profile."""
    return current_user
