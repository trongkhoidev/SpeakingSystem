"""Token quota and plan service."""
from app.infra.db.repositories import select_rows, get_row
from app.infra.db.repositories.wallet import lock_user, find_wallet
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.infra.config import settings
from app.infra.db.models import User, UserTokenWallet, BillingPlan, TokenReservation, TokenTransaction
from app.infra.observability import request_id


PLAN_DEFS: Dict[str, Dict[str, Any]] = {
    "free": {
        "name": "Free Starter",
        "monthly_tokens": 200,
        "practice_cost": 10,
        "test_start_cost": 35,
        "daily_trial_bonus": 15,
        "price_vnd": 0,
    },
    "basic": {
        "name": "Basic",
        "monthly_tokens": 1200,
        "practice_cost": 9,
        "test_start_cost": 30,
        "daily_trial_bonus": 20,
        "price_vnd": 69000,
    },
    "plus": {
        "name": "Plus",
        "monthly_tokens": 4000,
        "practice_cost": 8,
        "test_start_cost": 25,
        "daily_trial_bonus": 25,
        "price_vnd": 149000,
    },
}

SOCIAL_REWARD_TOKENS = 40


@dataclass
class TokenCheckResult:
    allowed: bool
    remaining: int
    required: int
    reason: str | None = None


def _insufficient_tokens(remaining: int, required: int) -> HTTPException:
    return HTTPException(
        status_code=402,
        detail=(
            f"Insufficient tokens ({remaining} left, need {required}). "
            "Please upgrade plan or claim daily trial tokens."
        ),
    )


class TokenService:
    @staticmethod
    def _plan_from_row(row: BillingPlan) -> Dict[str, Any]:
        return {
            "name": row.name,
            "monthly_tokens": int(row.monthly_tokens),
            "practice_cost": int(row.practice_cost),
            "test_start_cost": int(row.test_start_cost),
            "daily_trial_bonus": int(row.daily_trial_bonus),
            "price_vnd": int(row.price_vnd),
            "price_3m": row.price_3m,
            "price_6m": row.price_6m,
            "price_12m": row.price_12m,
            "bank_account_info": row.bank_account_info,
        }

    @staticmethod
    def ensure_plan_rows(db: Session, *, commit: bool = True) -> None:
        changed = False
        for code, plan in PLAN_DEFS.items():
            row = select_rows(db, BillingPlan).filter(BillingPlan.code == code).first()
            if not row:
                db.add(BillingPlan(
                    code=code,
                    name=plan["name"],
                    monthly_tokens=int(plan["monthly_tokens"]),
                    practice_cost=int(plan["practice_cost"]),
                    test_start_cost=int(plan["test_start_cost"]),
                    daily_trial_bonus=int(plan["daily_trial_bonus"]),
                    price_vnd=int(plan["price_vnd"]),
                    price_3m=plan.get("price_3m"),
                    price_6m=plan.get("price_6m"),
                    price_12m=plan.get("price_12m"),
                ))
                changed = True
        if changed:
            db.commit() if commit else db.flush()

    @staticmethod
    def now() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def parse_datetime(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed
        except ValueError:
            return None

    @staticmethod
    def _today_key(now: datetime) -> str:
        return now.strftime("%Y-%m-%d")

    @staticmethod
    def month_key(now: datetime) -> str:
        return now.strftime("%Y-%m")

    @staticmethod
    def get_plan(plan_code: str | None) -> Dict[str, Any]:
        return PLAN_DEFS.get(plan_code or "free", PLAN_DEFS["free"])

    @staticmethod
    def get_effective_plan(db: Session, plan_code: str | None) -> Dict[str, Any]:
        code = plan_code or "free"
        row = select_rows(db, BillingPlan).filter(BillingPlan.code == code).first()
        if row:
            return TokenService._plan_from_row(row)
        return TokenService.get_plan(code)

    @staticmethod
    def lock_wallet(db: Session, user: User) -> UserTokenWallet:
        # A stable parent row also serializes creation of a missing wallet.
        lock_user(db, user.id)
        wallet = find_wallet(db, user.id, refresh=True)
        if wallet is None:
            allowance = int(TokenService.get_effective_plan(db, "free")["monthly_tokens"])
            wallet = UserTokenWallet(
                user_id=user.id, plan_code="free", token_balance=0,
                monthly_token_limit=allowance,
                last_token_reset_at=TokenService.month_key(TokenService.now()),
            )
            db.add(wallet)
            TokenService.apply_delta(db, wallet, allowance, "grant", "initial_wallet")
            db.flush()
        return wallet

    @staticmethod
    def get_or_create_wallet(db: Session, user: User) -> UserTokenWallet:
        wallet = find_wallet(db, user.id)
        if wallet is None:
            wallet = TokenService.lock_wallet(db, user)
            db.commit()
        return wallet

    @staticmethod
    def record(db, wallet, amount, kind, ref_type=None, ref_id=None):
        db.add(TokenTransaction(
            user_id=wallet.user_id, amount=amount, kind=kind, ref_type=ref_type,
            ref_id=ref_id, balance_after=wallet.token_balance or 0, request_id=request_id.get(),
        ))

    @staticmethod
    def apply_delta(db, wallet, amount, kind, ref_type=None, ref_id=None):
        wallet.token_balance = int(wallet.token_balance or 0) + amount
        if wallet.token_balance < 0:
            raise _insufficient_tokens(wallet.token_balance - amount, -amount)
        TokenService.record(db, wallet, amount, kind, ref_type, ref_id)
        return wallet.token_balance

    @staticmethod
    def _prepare(db, user):
        wallet = TokenService.lock_wallet(db, user)
        now = TokenService.now()
        expires_at = TokenService.parse_datetime(wallet.expires_at)
        expired = bool(wallet.plan_code != "free" and expires_at and expires_at < now)
        if expired:
            wallet.plan_code = "free"
            wallet.expires_at = None
        allowance = int(TokenService.get_effective_plan(db, wallet.plan_code)["monthly_tokens"])
        if expired or not wallet.monthly_token_limit:
            wallet.monthly_token_limit = allowance
        if not wallet.plan_code:
            wallet.plan_code = "free"
        if wallet.token_balance is None:
            TokenService.apply_delta(db, wallet, allowance, "grant", "initial_wallet")
        month = TokenService.month_key(now)
        if wallet.last_token_reset_at != month:
            if wallet.last_token_reset_at and wallet.token_balance < allowance:
                TokenService.apply_delta(db, wallet, allowance - wallet.token_balance, "monthly_reset")
            wallet.monthly_token_limit = allowance
            wallet.monthly_token_used = 0
            wallet.last_token_reset_at = month
        TokenService.release_expired(db, wallet)
        return wallet

    @staticmethod
    def ensure_user_plan_initialized(db: Session, user: User) -> None:
        TokenService._prepare(db, user)
        db.commit()

    maybe_reset_monthly_quota = ensure_user_plan_initialized

    @staticmethod
    def release_expired(db, wallet):
        for hold in select_rows(db, TokenReservation).filter(
            TokenReservation.user_id == wallet.user_id, TokenReservation.status == "open",
            TokenReservation.expires_at <= TokenService.now(),
        ):
            TokenService._release(db, wallet, hold)
        db.flush()

    @staticmethod
    def available(db, wallet):
        held = select_rows(db, func.sum(TokenReservation.amount)).filter(
            TokenReservation.user_id == wallet.user_id, TokenReservation.status == "open",
            TokenReservation.expires_at > TokenService.now(),
        ).scalar() or 0
        return int(wallet.token_balance or 0) - held

    @staticmethod
    def check_can_consume(db: Session, user: User, required_tokens: int) -> TokenCheckResult:
        wallet = TokenService._prepare(db, user)
        remaining = TokenService.available(db, wallet)
        allowed = remaining >= required_tokens
        return TokenCheckResult(allowed, remaining, required_tokens, None if allowed else "insufficient_tokens")

    @staticmethod
    def require_balance(db: Session, user: User, amount: int) -> None:
        check = TokenService.check_can_consume(db, user, amount)
        if not check.allowed:
            raise _insufficient_tokens(check.remaining, check.required)

    @staticmethod
    def reserve(db, user, *, ref_type, ref_id=None, amount=None):
        wallet = TokenService._prepare(db, user)
        if amount is None:
            plan = TokenService.get_effective_plan(db, wallet.plan_code)
            amount = int(plan[{"practice": "practice_cost", "test_start": "test_start_cost"}[ref_type]])
        if amount < 0:
            raise ValueError("Cannot reserve a negative amount")
        available = TokenService.available(db, wallet)
        if available < amount:
            raise _insufficient_tokens(available, amount)
        hold = TokenReservation(
            user_id=wallet.user_id, amount=amount, status="open", ref_type=ref_type, ref_id=ref_id,
            request_id=request_id.get(), expires_at=TokenService.now() + timedelta(minutes=5),
        )
        db.add(hold)
        db.flush()
        TokenService.record(db, wallet, -amount, "reserve", ref_type, ref_id or hold.id)
        return hold

    @staticmethod
    def _release(db, wallet, hold):
        hold.status = "released"
        TokenService.record(db, wallet, hold.amount, "release", hold.ref_type, hold.ref_id or hold.id)

    @staticmethod
    def release_reservation(db, user, hold_id):
        wallet = TokenService.lock_wallet(db, user)
        hold = get_row(db, TokenReservation, hold_id, populate_existing=True)
        if hold and hold.user_id == user.id and hold.status == "open":
            TokenService._release(db, wallet, hold)

    @staticmethod
    def commit_reservation(db, user, hold_id, ref_id=None):
        wallet = TokenService.lock_wallet(db, user)
        hold = get_row(db, TokenReservation, hold_id, populate_existing=True)
        if not hold or hold.user_id != user.id or hold.status != "open" or hold.expires_at <= TokenService.now():
            raise HTTPException(409, "Token reservation expired. Please retry.")
        hold.status = "committed"
        hold.ref_id = ref_id or hold.ref_id
        wallet.monthly_token_used = int(wallet.monthly_token_used or 0) + hold.amount
        wallet.lifetime_token_used = int(wallet.lifetime_token_used or 0) + hold.amount
        TokenService.apply_delta(db, wallet, -hold.amount, "commit", hold.ref_type, hold.ref_id or hold.id)

    @staticmethod
    def consume_tokens(db: Session, user: User, amount: int) -> None:
        hold = TokenService.reserve(db, user, ref_type="usage", amount=amount)
        TokenService.commit_reservation(db, user, hold.id)
        db.commit()

    @staticmethod
    def add_tokens(db: Session, user: User, amount: int) -> int:
        wallet = TokenService.lock_wallet(db, user)
        balance = TokenService.apply_delta(db, wallet, amount, "grant")
        db.commit()
        return balance

    @staticmethod
    def claim_daily_trial_tokens(db: Session, user: User) -> int:
        wallet = TokenService._prepare(db, user)
        today = TokenService._today_key(TokenService.now())
        if wallet.daily_trial_claimed_at == today:
            db.commit()
            return 0
        bonus = int(TokenService.get_effective_plan(db, wallet.plan_code)["daily_trial_bonus"])
        wallet.daily_trial_claimed_at = today
        TokenService.apply_delta(db, wallet, bonus, "daily_bonus")
        db.commit()
        return bonus

    @staticmethod
    def reward_social_follow(db: Session, user: User, platform: str) -> int:
        if not settings.SOCIAL_REWARD_ENABLED:
            raise HTTPException(403, "Social follow rewards are currently disabled.")
        flag = {"facebook": "facebook_rewarded", "x": "x_rewarded"}.get(platform.lower())
        if not flag:
            raise HTTPException(400, "Unsupported platform")
        wallet = TokenService._prepare(db, user)
        if getattr(wallet, flag):
            db.commit()
            return 0
        setattr(wallet, flag, True)
        TokenService.apply_delta(db, wallet, SOCIAL_REWARD_TOKENS, "grant", platform)
        db.commit()
        return SOCIAL_REWARD_TOKENS

    @staticmethod
    def transactions(db, user, limit=50, offset=0):
        return select_rows(db, TokenTransaction).filter_by(user_id=user.id).order_by(
            TokenTransaction.created_at.desc(), TokenTransaction.id.desc()
        ).offset(offset).limit(limit).all()

    @staticmethod
    def get_user_usage(user: User) -> Dict[str, Any]:
        wallet = getattr(user, "_token_wallet", None)
        if wallet is None:
            raise HTTPException(status_code=500, detail="Wallet not loaded")
        plan = getattr(user, "_effective_plan", None)
        if plan is None:
            raise HTTPException(status_code=500, detail="Plan not loaded")
        return {
            "plan_code": wallet.plan_code,
            "plan_name": plan["name"],
            "price_vnd": plan["price_vnd"],
            "token_balance": int(wallet.token_balance or 0),
            "available_token_balance": getattr(user, "_available_token_balance", int(wallet.token_balance or 0)),
            "monthly_token_used": int(wallet.monthly_token_used or 0),
            "monthly_token_limit": int(wallet.monthly_token_limit or plan["monthly_tokens"]),
            "lifetime_token_used": int(wallet.lifetime_token_used or 0),
            "costs": {
                "practice": int(plan["practice_cost"]),
                "test_start": int(plan["test_start_cost"]),
            },
            "daily_trial_bonus": int(plan["daily_trial_bonus"]),
            "social_reward_tokens": SOCIAL_REWARD_TOKENS,
            "social_reward_enabled": settings.SOCIAL_REWARD_ENABLED,
            "facebook_rewarded": bool(wallet.facebook_rewarded),
            "x_rewarded": bool(wallet.x_rewarded),
            "expires_at": wallet.expires_at,
        }
