"""HTTP routes for user."""
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, Query
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import user

router = APIRouter(prefix="/user", tags=["user"])


@router.get('/dashboard', response_model=Dict[str, Any])
def get_dashboard_data(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Aggregate dashboard metrics. Guests get empty metrics because they own no rows."""
    return user.get_dashboard_data(current_user, db)


@router.get('/history', response_model=List[Dict[str, Any]])
def get_user_history(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """Fetch recent practice history with pagination. Includes custom-question answers."""
    return user.get_user_history(current_user, db, limit, offset)
