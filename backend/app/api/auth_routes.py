"""HTTP routes for auth."""
from fastapi import APIRouter, Depends, Request
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import auth
from app.domain.contracts import GoogleLoginRequest, Token, User as UserSchema

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post('/google', response_model=Token)
async def google_login(
    login_data: GoogleLoginRequest,
    request: Request,
    db: DbSession = Depends(get_db),
):
    """Authenticate with Google ID Token."""
    return await auth.google_login(login_data, request, db)


@router.post('/guest', response_model=Token)
def guest_login(
    request: Request,
    db: DbSession = Depends(get_db),
):
    """Issue a trial token for a guest user using device fingerprint."""
    return auth.guest_login(request, db)


@router.get('/me', response_model=UserSchema)
def get_me(
    current_user: Principal = Depends(get_current_user),
):
    """Get current authenticated user profile."""
    return auth.get_me(current_user)
