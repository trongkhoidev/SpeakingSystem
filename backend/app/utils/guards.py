"""Helpers that separate guest tokens from registered users.

Guests are not rows in the users table; get_current_user returns a dict for them.
Every route that touches user-owned rows should go through these helpers so a guest
never reaches a foreign key that points at users.id.
"""

from typing import Any

from fastapi import HTTPException, UploadFile

from app.core.config import settings

SIGN_IN_HINT = "Please sign in with Google to continue."


def is_guest(current_user: Any) -> bool:
    return isinstance(current_user, dict)


def principal_id(current_user: Any) -> str:
    """Ownership key: the user id for registered users, the guest id for guests."""
    return current_user["id"] if is_guest(current_user) else current_user.id


def require_registered_user(current_user: Any) -> Any:
    if is_guest(current_user):
        raise HTTPException(status_code=403, detail=f"This feature needs an account. {SIGN_IN_HINT}")
    return current_user


async def read_audio_upload(upload: UploadFile) -> bytes:
    """Read an uploaded recording without letting it exceed the configured size."""
    limit = settings.MAX_AUDIO_UPLOAD_BYTES
    data = await upload.read(limit + 1)
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio file")
    if len(data) > limit:
        raise HTTPException(status_code=413, detail="Audio file is too large")
    return data
