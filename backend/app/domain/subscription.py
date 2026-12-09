"""Billing, plans, and token usage routes."""
from app.infra.db.repositories import select_rows
from app.infra.db.repositories.wallet import lock_user
from datetime import datetime, timedelta
import logging
from app.domain.admin_audit import audit
from fastapi import HTTPException


from app.infra.db.models import SubscriptionRequest, User, UserTokenWallet
from app.domain.wallet import PLAN_DEFS, TokenService
from app.domain.guards import require_registered_user

ALLOWED_DURATIONS = {1, 3, 6, 12}

def list_plans(db):
    TokenService.ensure_plan_rows(db)
    plans = []
    for code in PLAN_DEFS.keys():
        plan = TokenService.get_effective_plan(db, code)
        plans.append({
            "code": code,
            "name": plan["name"],
            "monthly_tokens": plan["monthly_tokens"],
            "practice_cost": plan["practice_cost"],
            "test_start_cost": plan["test_start_cost"],
            "daily_trial_bonus": plan["daily_trial_bonus"],
            "price_vnd": plan["price_vnd"],
            "price_3m": plan.get("price_3m"),
            "price_6m": plan.get("price_6m"),
            "price_12m": plan.get("price_12m"),
        })
    return {"plans": plans}

def get_usage(current_user, db):
    user = require_registered_user(current_user)
    TokenService.ensure_user_plan_initialized(db, user)
    user._token_wallet = TokenService.get_or_create_wallet(db, user)
    user._available_token_balance = TokenService.available(db, user._token_wallet)
    user._effective_plan = TokenService.get_effective_plan(db, user._token_wallet.plan_code)
    return TokenService.get_user_usage(user)

def claim_daily_tokens(current_user, db):
    user = require_registered_user(current_user)
    TokenService.ensure_user_plan_initialized(db, user)
    added = TokenService.claim_daily_trial_tokens(db, user)
    user._token_wallet = TokenService.get_or_create_wallet(db, user)
    user._available_token_balance = TokenService.available(db, user._token_wallet)
    user._effective_plan = TokenService.get_effective_plan(db, user._token_wallet.plan_code)
    return {
        "added_tokens": added,
        "usage": TokenService.get_user_usage(user),
    }

def reward_follow(platform, current_user, db):
    user = require_registered_user(current_user)
    TokenService.ensure_user_plan_initialized(db, user)
    added = TokenService.reward_social_follow(db, user, platform)
    user._token_wallet = TokenService.get_or_create_wallet(db, user)
    user._available_token_balance = TokenService.available(db, user._token_wallet)
    user._effective_plan = TokenService.get_effective_plan(db, user._token_wallet.plan_code)
    return {
        "added_tokens": added,
        "platform": platform,
        "usage": TokenService.get_user_usage(user),
    }

def request_subscribe_plan(plan_code, transfer_ref, note, duration_months, current_user, db):
    user = require_registered_user(current_user)
    if plan_code not in PLAN_DEFS:
        raise HTTPException(status_code=404, detail="Plan not found")
    if duration_months not in ALLOWED_DURATIONS:
        raise HTTPException(status_code=400, detail="duration_months must be one of 1, 3, 6, 12")

    plan = TokenService.get_effective_plan(db, plan_code)
    if plan_code == "free" or int(plan["price_vnd"]) <= 0:
        raise HTTPException(status_code=400, detail="This plan cannot be purchased")

    lock_user(db, user.id)
    pending = select_rows(db, SubscriptionRequest).filter(
        SubscriptionRequest.user_id == user.id,
        SubscriptionRequest.status == "pending",
    ).first()
    if pending:
        raise HTTPException(
            status_code=409,
            detail="You already have a pending payment request. Wait for it to be reviewed."
        )

    if duration_months == 12:
        amount = plan.get("price_12m") or (plan["price_vnd"] * 12)
    elif duration_months == 6:
        amount = plan.get("price_6m") or (plan["price_vnd"] * 6)
    elif duration_months == 3:
        amount = plan.get("price_3m") or (plan["price_vnd"] * 3)
    else:
        amount = plan["price_vnd"]

    req = SubscriptionRequest(
        user_id=user.id,
        plan_code=plan_code,
        amount_vnd=int(amount),
        transfer_ref=transfer_ref,
        duration_months=duration_months,
        note=note,
        status="pending",
    )
    db.add(req)
    db.commit()
    return {
        "message": "Subscription request submitted and waiting for admin confirmation.",
        "request_id": req.id,
        "plan_code": plan_code,
        "amount_vnd": int(amount),
        "duration_months": duration_months,
        "status": "pending",
    }

def list_transactions(limit, offset, current_user, db):
    user = require_registered_user(current_user)
    return {"transactions": TokenService.transactions(db, user, limit, offset)}


logger = logging.getLogger(__name__)


def approve_subscription_request(request_id, db, admin_user):
    """Approve transfer and activate user's plan. The claim and the credit share one transaction."""
    req = select_rows(db, SubscriptionRequest).filter(SubscriptionRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail="Request already reviewed")

    user = select_rows(db, User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    plan = TokenService.get_effective_plan(db, req.plan_code)
    wallet = TokenService.lock_wallet(db, user)

    # Tier weights decide between a renewal/upgrade and a top-up of a cheaper plan.
    TIER_WEIGHTS = {"free": 0, "basic": 1, "plus": 2}
    current_tier = TIER_WEIGHTS.get(wallet.plan_code, 0)
    new_tier = TIER_WEIGHTS.get(req.plan_code, 0)
    tokens_to_add = int(plan["monthly_tokens"])

    # Relative update, so a concurrent spend or grant is never overwritten.
    wallet_updates = {}
    if new_tier >= current_tier:
        now = TokenService.now()
        duration = req.duration_months or 1
        current_expiry = TokenService.parse_datetime(wallet.expires_at)
        base_date = current_expiry if (current_expiry and current_expiry > now) else now
        wallet_updates.update({
            UserTokenWallet.plan_code: req.plan_code,
            UserTokenWallet.monthly_token_limit: tokens_to_add,
            UserTokenWallet.monthly_token_used: 0,
            UserTokenWallet.last_token_reset_at: TokenService.month_key(now),
            UserTokenWallet.expires_at: (base_date + timedelta(days=30 * duration)).isoformat(),
        })
        logger.info(f"Subscription UPGRADE/RENEWAL: user {user.id} | plan {req.plan_code} | added {tokens_to_add}")
    else:
        # Top-up of a cheaper plan: add tokens, keep the higher plan and its expiry.
        logger.info(f"Subscription TOP-UP: user {user.id} | keeps {wallet.plan_code} | added {tokens_to_add}")

    reviewer_id = admin_user.get("id") if isinstance(admin_user, dict) else admin_user.id
    claimed = (
        select_rows(db, SubscriptionRequest)
        .filter(SubscriptionRequest.id == request_id, SubscriptionRequest.status == "pending")
        .update({
            SubscriptionRequest.status: "approved",
            SubscriptionRequest.reviewed_by: reviewer_id,
            SubscriptionRequest.reviewed_at: datetime.utcnow().isoformat(),
        }, synchronize_session=False)
    )
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=400, detail="Request already reviewed")

    for field, value in wallet_updates.items():
        setattr(wallet, field.key, value)
    previous = wallet.token_balance
    TokenService.apply_delta(db, wallet, tokens_to_add, "subscription", "subscription_request", request_id)
    audit(db, admin_user, "approve", "subscription_request", request_id,
          {"status": "pending", "token_balance": previous},
          {"status": "approved", "token_balance": wallet.token_balance, "plan_code": wallet.plan_code})
    db.commit()

    return {
        "message": "Request approved",
        "request_id": request_id,
        "status": "approved",
        "new_balance": int(wallet.token_balance or 0),
    }


def reject_subscription_request(request_id, db, admin_user):
    """Reject transfer request."""
    req = select_rows(db, SubscriptionRequest).filter(SubscriptionRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")

    reviewer_id = admin_user.get("id") if isinstance(admin_user, dict) else admin_user.id
    claimed = (
        select_rows(db, SubscriptionRequest)
        .filter(SubscriptionRequest.id == request_id, SubscriptionRequest.status == "pending")
        .update({
            SubscriptionRequest.status: "rejected",
            SubscriptionRequest.reviewed_by: reviewer_id,
            SubscriptionRequest.reviewed_at: datetime.utcnow().isoformat(),
        }, synchronize_session=False)
    )
    if not claimed:
        raise HTTPException(status_code=400, detail="Request already reviewed")
    audit(db, admin_user, "reject", "subscription_request", request_id,
          {"status": "pending"}, {"status": "rejected"})
    db.commit()
    return {"message": "Request rejected", "request_id": request_id, "status": "rejected"}
