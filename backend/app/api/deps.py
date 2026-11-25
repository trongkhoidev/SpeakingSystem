"""Authentication, RBAC and request-scoped database dependencies."""
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.domain import auth
from app.domain.security import decode_access_token
from app.infra.db import get_db
from app.infra.db.repositories import DatabaseUnavailable, DbSession

Principal = Any
security = HTTPBearer()


def get_current_user(
    authorization: HTTPAuthorizationCredentials = Depends(security),
    db: DbSession = Depends(get_db),
) -> Principal:
    payload = decode_access_token(authorization.credentials)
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
        user = auth.find_user(db, user_id)
    except DatabaseUnavailable:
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
    if user.status in {"suspended", "inactive", "banned"}:
        raise HTTPException(403, "Account suspended")
    auth.attach_wallet_info(user)
    return user


def require_admin(current_user: Principal = Depends(get_current_user)) -> Principal:
    if isinstance(current_user, dict) or current_user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return current_user
