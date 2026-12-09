"""HTTP routes for billing."""
from fastapi import APIRouter, Depends, Query
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import subscription

router = APIRouter(prefix="/billing", tags=["billing"])


@router.get('/plans')
def list_plans(
    db: DbSession = Depends(get_db),
):
    return subscription.list_plans(db)


@router.get('/usage')
def get_usage(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return subscription.get_usage(current_user, db)


@router.post('/claim-daily')
def claim_daily_tokens(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return subscription.claim_daily_tokens(current_user, db)


@router.post('/reward-follow/{platform}')
def reward_follow(
    platform: str,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return subscription.reward_follow(platform, current_user, db)


@router.post('/subscribe/{plan_code}')
def request_subscribe_plan(
    plan_code: str,
    transfer_ref: str | None = None,
    note: str | None = None,
    duration_months: int = 1,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return subscription.request_subscribe_plan(plan_code, transfer_ref, note, duration_months, current_user, db)


@router.get('/transactions')
def list_transactions(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return subscription.list_transactions(limit, offset, current_user, db)
