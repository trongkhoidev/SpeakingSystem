"""Admin dashboard and management routes."""
from app.infra.db.repositories import select_rows
from datetime import datetime, timedelta
from fastapi import HTTPException


from sqlalchemy import func
from app.infra.db.repositories.admin import active_user_count, daily_admin_trends
from typing import Any
from app.infra.db.models import (
    User, PracticeSession, TestSession, UserFeedback, PracticeAnswer,
    SubscriptionRequest, UserTokenWallet, TokenAllocation
)


from app.domain.wallet import TokenService, PLAN_DEFS
from app.domain.admin_audit import audit, snapshot
import logging

logger = logging.getLogger(__name__)
EXAM_FIELDS = ("name", "description", "estimated_minutes", "difficulty", "is_active", "tag", "question_ids_json")
QUESTION_FIELDS = ("question_text", "part", "topic_id", "model_answer", "cue_card_json")

def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        cleaned = value.replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(cleaned)
        except ValueError:
            return None
    return None

def get_admin_dashboard(db, admin_user):
    """Get high-level aggregate stats for the admin dashboard (Optimized)."""

    from app.infra.db.models import GuestTrial

    # 1. Basic Stats (Registered Users Only)
    total_users = select_rows(db, User).filter(User.role != "guest").count()
    total_practices = select_rows(db, PracticeAnswer).count()
    total_tests = select_rows(db, TestSession).count()

    avg_duration = select_rows(db, func.avg(PracticeAnswer.duration_seconds)).scalar() or 0
    avg_rating = select_rows(db, func.avg(UserFeedback.rating)).scalar() or 0
    low_feedbacks = select_rows(db, UserFeedback).filter(UserFeedback.rating <= 2).count()

    # 2. Guest Trial Analytics
    total_trials = select_rows(db, GuestTrial).count()
    converted_trials = select_rows(db, GuestTrial).filter(GuestTrial.converted_user_id.isnot(None)).count()
    conversion_rate = (converted_trials / max(1, total_trials)) * 100

    # 3. 7-Day Retention & Active Users (SQL Optimized)
    threshold_7d = (datetime.utcnow() - timedelta(days=7)).isoformat()[:10]

    # Active user count via UNION of activities (excluding guests)
    active_users_7d = active_user_count(db, threshold_7d)
    retention_7d = (active_users_7d / max(1, total_users) * 100)

    # 4. Refined Satisfaction Index
    # Satisfaction = 0.35*Rating + 0.25*Engagement + 0.25*Retention + 0.15*Conversion
    explicit_rating_score = (float(avg_rating) / 5.0) * 100 if avg_rating > 0 else 0.0

    # 5. 30-Day Trends (Grouped SQL Queries)
    threshold_30d = (datetime.utcnow() - timedelta(days=30)).isoformat()[:10]

    # User growth by day (Registered only)
    user_growth_raw, activity_raw = daily_admin_trends(db, threshold_30d)

    # Fill gaps for 30 days to ensure smooth charts
    user_growth_trend = []
    activity_trend = []
    user_map = {r[0]: r[1] for r in user_growth_raw}
    act_map = {r[0]: (r[1], r[2]) for r in activity_raw}

    for i in range(29, -1, -1):
        d = (datetime.utcnow() - timedelta(days=i)).date().isoformat()
        user_growth_trend.append({"date": d, "count": user_map.get(d, 0)})
        p, t = act_map.get(d, (0, 0))
        activity_trend.append({"date": d, "practices": p, "tests": t, "total": p + t})

    # Engagement compares last-7-day actions (not all-time) with last-7-day active users.
    actions_7d = sum(day["total"] for day in activity_trend[-7:])
    avg_actions_per_active = actions_7d / max(1, active_users_7d)
    engagement_score = min(100.0, (avg_actions_per_active / 15.0) * 100.0) # Target 15 actions/week

    satisfaction_index = round(
        (explicit_rating_score * 0.35) +
        (engagement_score * 0.25) +
        (retention_7d * 0.25) +
        (conversion_rate * 0.15),
        1
    )

    return {
        "stats": {
            "totalUsers": total_users,
            "totalPractices": total_practices,
            "totalTests": total_tests,
            "totalTrials": total_trials,
            "conversionRate": round(conversion_rate, 1),
            "avgDurationPerAnswer": round(float(avg_duration), 1),
            "avgSatisfaction": round(float(avg_rating), 1),
            "activeUsers7d": active_users_7d,
            "retention7dPercent": round(retention_7d, 1),
            "satisfactionIndex": satisfaction_index,
            "lowRatingCount": low_feedbacks,
            "actions7d": actions_7d,
        },
        "generatedAt": datetime.utcnow().isoformat() + "Z",
        "trends": {
            "userGrowth": user_growth_trend,
            "activity": activity_trend
        },
        "logic": {
            "formula": "0.35*Rating + 0.25*Engagement + 0.25*Retention + 0.15*Conversion",
            "scores": {
                "rating": round(explicit_rating_score, 1),
                "engagement": round(engagement_score, 1),
                "retention": round(retention_7d, 1),
                "conversion": round(conversion_rate, 1)
            }
        }
    }

def list_users(db, admin_user):
    """List all registered users with their token balances."""

    from app.infra.db.models import UserTokenWallet

    # Query registered users (non-guests) and join with wallet to get plan details
    results = select_rows(db, User, UserTokenWallet.token_balance, UserTokenWallet.plan_code, UserTokenWallet.expires_at).\
        outerjoin(UserTokenWallet, User.id == UserTokenWallet.user_id).\
        filter(User.role != "guest").all()

    users = []
    from dateutil import parser as date_parser
    for user_obj, token_balance, plan_code, expires_at in results:
        # Map wallet fields back to the user object dynamically for the schema
        user_obj.token_balance = token_balance or 0
        user_obj.plan_code = plan_code or "free"
        user_obj.expires_at = expires_at
        user_obj.day_streak = user_obj.day_streak or 0
        user_obj.estimated_band = float(user_obj.estimated_band or 0.0)
        user_obj.role = user_obj.role or "user"
        user_obj.status = user_obj.status or "active"

        # Format created_at for frontend
        if user_obj.created_at:
            try:
                dt_obj = date_parser.parse(user_obj.created_at)
                user_obj.created_at = dt_obj.isoformat()
            except:
                pass

        users.append(user_obj)

    return users

def list_feedback(db, admin_user):
    """List all user feedback/ratings."""
    return select_rows(db, UserFeedback).order_by(UserFeedback.created_at.desc()).all()

def submit_feedback(feedback, db, current_user):
    """Allow users to submit feedback."""
    user_id = None if isinstance(current_user, dict) else current_user.id

    db_feedback = UserFeedback(
        user_id=user_id,
        rating=feedback.rating,
        comment=feedback.comment,
        category=feedback.category
    )
    db.add(db_feedback)
    db.flush()
    if not isinstance(current_user, dict) and current_user.role == "admin":
        audit(db, current_user, "submit_feedback", "feedback", db_feedback.id,
              after={"rating": feedback.rating, "category": feedback.category})
    db.commit()
    db.refresh(db_feedback)
    return db_feedback

def list_pending_subscription_requests(db, admin_user):
    """List subscription requests waiting for admin review."""
    results = (
        select_rows(db, SubscriptionRequest, User.email)
        .join(User, SubscriptionRequest.user_id == User.id)
        .filter(SubscriptionRequest.status == "pending")
        .order_by(SubscriptionRequest.created_at.desc())
        .all()
    )

    rows = []
    for req, email in results:
        rows.append({
            "id": req.id,
            "user_id": req.user_id,
            "user_email": email,
            "plan_code": req.plan_code,
            "amount_vnd": req.amount_vnd,
            "transfer_ref": req.transfer_ref,
            "duration_months": req.duration_months,
            "status": req.status,
            "created_at": req.created_at
        })
    return rows

def list_plan_configs(db, admin_user):
    """Get effective plan configs for admin."""
    TokenService.ensure_plan_rows(db)
    return {
        "plans": [
            {"code": code, **TokenService.get_effective_plan(db, code)}
            for code in PLAN_DEFS.keys()
        ]
    }

def get_user_detail(user_id, db, admin_user):
    """Get comprehensive detail for a specific user."""

    user = select_rows(db, User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Get wallet
    wallet = TokenService.get_or_create_wallet(db, user)

    # Get subscription history
    sub_requests = (
        select_rows(db, SubscriptionRequest)
        .filter(SubscriptionRequest.user_id == user_id)
        .order_by(SubscriptionRequest.created_at.desc())
        .all()
    )

    # Aggregated stats
    practice_count = select_rows(db, PracticeAnswer).join(PracticeSession).filter(PracticeSession.user_id == user_id).count()
    test_count = select_rows(db, TestSession).filter(TestSession.user_id == user_id).count()

    avg_band = select_rows(db, func.avg(TestSession.overall_band)).filter(TestSession.user_id == user_id).scalar() or 0

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "status": user.status,
            "avatar_url": user.avatar_url,
            "created_at": user.created_at,
            "estimated_band": float(user.estimated_band or 0),
            "day_streak": user.day_streak
        },
        "wallet": {
            "plan_code": wallet.plan_code,
            "token_balance": wallet.token_balance,
            "monthly_token_used": wallet.monthly_token_used,
            "monthly_token_limit": wallet.monthly_token_limit,
            "lifetime_token_used": wallet.lifetime_token_used,
            "last_reset": wallet.last_token_reset_at
        },
        "stats": {
            "total_practices": practice_count,
            "total_tests": test_count,
            "avg_test_band": round(float(avg_band), 1)
        },
        "subscription_history": sub_requests
    }

def update_user_status(user_id, payload, db, admin_user):
    """Admin can activate or suspend a user account."""
    new_status = payload.get("status")
    if new_status not in ["active", "suspended"]:
        raise HTTPException(status_code=400, detail="Invalid status")

    user = select_rows(db, User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    before = {"status": user.status}
    user.status = new_status
    audit(db, admin_user, "update_status", "user", user.id, before, {"status": new_status})
    db.commit()
    return {"message": f"User status updated to {new_status}", "user_id": user_id, "status": new_status}

def update_user_role(user_id, payload, db, admin_user):
    """Admin can change a user's role (admin/user)."""
    new_role = payload.get("role")
    if new_role not in ["admin", "user"]:
        raise HTTPException(status_code=400, detail="Invalid role")

    user = select_rows(db, User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    before = {"role": user.role}
    user.role = new_role
    audit(db, admin_user, "update_role", "user", user.id, before, {"role": new_role})
    db.commit()
    return {"message": f"User role updated to {new_role}", "user_id": user_id, "role": new_role}

def update_plan_config(plan_code, payload, db, admin_user):
    """Admin can update price/token/costs for each plan."""
    if plan_code not in PLAN_DEFS:
        raise HTTPException(status_code=404, detail="Plan not found")

    TokenService.ensure_plan_rows(db)
    from app.infra.db.models import BillingPlan
    row = select_rows(db, BillingPlan).filter(BillingPlan.code == plan_code).first()
    if not row:
        raise HTTPException(status_code=404, detail="Plan config not found")

    allowed_fields = {
        "name", "monthly_tokens", "practice_cost",
        "test_start_cost", "daily_trial_bonus", "price_vnd",
        "price_3m", "price_6m", "price_12m", "bank_account_info"
    }
    before = snapshot(row, sorted(allowed_fields))
    for k, v in payload.items():
        if k in allowed_fields and v is not None:
            if k not in {"name", "bank_account_info"} and (type(v) is not int or v < 0):
                raise HTTPException(400, f"{k} must be a non-negative integer")
            setattr(row, k, v)

    row.updated_at = datetime.utcnow().isoformat()
    audit(db, admin_user, "update_plan", "billing_plan", plan_code, before, snapshot(row, sorted(allowed_fields)))
    db.commit()
    return {"message": "Plan updated", "plan": {"code": plan_code, **TokenService.get_effective_plan(db, plan_code)}}

def allocate_tokens(payload, db, admin_user):
    """Admin manually grants tokens to a user."""

    target_email = payload.get("email")
    reason = payload.get("reason") or "Manual allocation"
    try:
        amount = int(payload.get("amount"))
    except (TypeError, ValueError):
        amount = 0
    if not target_email or amount <= 0:
        raise HTTPException(status_code=400, detail="Email and positive amount required")

    user = select_rows(db, User).filter(User.email == target_email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    wallet = TokenService.lock_wallet(db, user)
    allocation = TokenAllocation(
        admin_id=admin_user.id, user_id=user.id, amount=amount, reason=reason,
        created_at=datetime.utcnow().isoformat(),
    )
    db.add(allocation)
    db.flush()
    previous = wallet.token_balance
    TokenService.apply_delta(db, wallet, amount, "grant", "token_allocation", allocation.id)
    audit(db, admin_user, "allocate_tokens", "user", user.id, {"token_balance": previous},
          {"token_balance": wallet.token_balance, "allocation_id": allocation.id})
    db.commit()
    return {
        "message": f"Allocated {amount} tokens to {target_email}",
        "new_balance": int(wallet.token_balance or 0),
    }

def get_token_allocation_history(db, admin_user):
    """Get history of all manual token allocations."""
    from app.infra.db.models import TokenAllocation

    rows = (
        select_rows(db, TokenAllocation)
        .order_by(TokenAllocation.created_at.desc())
        .limit(100)
        .all()
    )

    result = []
    from dateutil import parser as date_parser
    for r in rows:
        # Safely parse the DB date string
        try:
            dt_str = r.created_at
            if dt_str:
                dt_obj = date_parser.parse(dt_str)
                iso_date = dt_obj.isoformat()
            else:
                iso_date = None
        except:
            iso_date = r.created_at

        result.append({
            "id": r.id,
            "admin_email": select_rows(db, User.email).filter(User.id == r.admin_id).scalar(),
            "recipient_email": select_rows(db, User.email).filter(User.id == r.user_id).scalar(),
            "amount": r.amount,
            "reason": r.reason,
            "created_at": iso_date
        })

    return result

def list_exam_sets(db, admin_user):
    """List all exam sets for admin management."""
    from app.infra.db.models import ExamSet, Question
    import json

    sets = select_rows(db, ExamSet).order_by(ExamSet.name).all()
    result = []
    for es in sets:
        try:
            q_ids = json.loads(es.question_ids_json)
        except:
            q_ids = {"part1": [], "part2": [], "part3": []}

        # Resolve question texts for preview
        questions_preview = {}
        for part_key in ["part1", "part2", "part3"]:
            ids = q_ids.get(part_key, [])
            questions = []
            for qid in ids:
                q = select_rows(db, Question).filter(Question.id == qid).first()
                if q:
                    questions.append({"id": q.id, "text": q.question_text, "part": q.part})
            questions_preview[part_key] = questions

        result.append({
            "id": es.id,
            "name": es.name,
            "description": es.description,
            "estimated_minutes": es.estimated_minutes,
            "difficulty": es.difficulty,
            "is_active": es.is_active,
            "tag": es.tag,
            "question_ids_json": es.question_ids_json,
            "questions_preview": questions_preview,
            "question_counts": {
                "part1": len(q_ids.get("part1", [])),
                "part2": len(q_ids.get("part2", [])),
                "part3": len(q_ids.get("part3", [])),
            },
            "created_at": es.created_at
        })

    return result

def create_exam_set(payload, db, admin_user):
    """Create a new exam set."""
    from app.infra.db.models import ExamSet
    import json

    name = payload.get("name")
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")

    question_ids = payload.get("question_ids", {"part1": [], "part2": [], "part3": []})

    exam_set = ExamSet(
        name=name,
        description=payload.get("description", ""),
        question_ids_json=json.dumps(question_ids),
        estimated_minutes=payload.get("estimated_minutes", 14),
        difficulty=payload.get("difficulty", "medium"),
        is_active=payload.get("is_active", True),
        tag=payload.get("tag")
    )
    db.add(exam_set)
    db.flush()
    audit(db, admin_user, "create", "exam_set", exam_set.id, after=snapshot(exam_set, EXAM_FIELDS))
    db.commit()
    db.refresh(exam_set)

    return {"message": "Exam set created", "id": exam_set.id, "name": exam_set.name}

def update_exam_set(exam_set_id, payload, db, admin_user):
    """Update an existing exam set."""
    from app.infra.db.models import ExamSet
    import json

    es = select_rows(db, ExamSet).filter(ExamSet.id == exam_set_id).first()
    if not es:
        raise HTTPException(status_code=404, detail="Exam set not found")

    before = snapshot(es, EXAM_FIELDS)
    allowed = set(EXAM_FIELDS) - {"question_ids_json"}
    for k, v in payload.items():
        if k in allowed and v is not None:
            setattr(es, k, v)

    if "question_ids" in payload:
        es.question_ids_json = json.dumps(payload["question_ids"])

    audit(db, admin_user, "update", "exam_set", es.id, before, snapshot(es, EXAM_FIELDS))
    db.commit()
    return {"message": "Exam set updated", "id": es.id}

def delete_exam_set(exam_set_id, db, admin_user):
    """Delete an exam set."""
    from app.infra.db.models import ExamSet

    es = select_rows(db, ExamSet).filter(ExamSet.id == exam_set_id).first()
    if not es:
        raise HTTPException(status_code=404, detail="Exam set not found")

    audit(db, admin_user, "delete", "exam_set", es.id, before=snapshot(es, EXAM_FIELDS))
    db.delete(es)
    db.commit()
    return {"message": "Exam set deleted", "id": exam_set_id}

def get_question_bank(db, admin_user):
    """Get all questions in the bank for admin to pick from when building exam sets."""
    from app.infra.db.models import Question, Topic

    questions = select_rows(db, Question).order_by(Question.part, Question.id).all()
    result = []
    for q in questions:
        topic_name = q.topic.name if q.topic else None
        result.append({
            "id": q.id,
            "part": q.part,
            "question_text": q.question_text,
            "topic": topic_name,
            "cue_card_json": q.cue_card_json
        })
    return result

def batch_add_to_bank(payload, db, admin_user):
    """Add multiple questions to the bank at once."""
    from app.infra.db.models import Question

    questions_texts = payload.get("questions", [])
    part = payload.get("part")
    topic_id = payload.get("topic_id")

    if not questions_texts or not part:
        raise HTTPException(status_code=400, detail="Missing questions or part")

    added = []
    for text in questions_texts:
        if not text.strip():
            continue
        q = Question(
            question_text=text.strip(),
            part=part,
            topic_id=topic_id
        )
        db.add(q)
        added_count += 1

    db.commit()
    return {"message": f"Successfully added {added_count} questions", "count": added_count}

def add_to_bank(payload, db, admin_user):
    """Add a new question to the bank."""
    from app.infra.db.models import Question

    q = Question(
        question_text=payload["question_text"],
        part=payload["part"],
        topic_id=payload.get("topic_id"),
        model_answer=payload.get("model_answer"),
        cue_card_json=payload.get("cue_card_json")
    )
    db.add(q)
    db.flush()
    audit(db, admin_user, "create", "question", q.id, after=snapshot(q, QUESTION_FIELDS))
    db.commit()
    db.refresh(q)
    return {"message": "Question added", "id": q.id}

def update_bank_question(q_id, payload, db, admin_user):
    """Update a question in the bank."""
    from app.infra.db.models import Question

    q = select_rows(db, Question).filter(Question.id == q_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")

    before = snapshot(q, QUESTION_FIELDS)
    allowed = set(QUESTION_FIELDS)
    for k, v in payload.items():
        if k in allowed and v is not None:
            setattr(q, k, v)

    audit(db, admin_user, "update", "question", q.id, before, snapshot(q, QUESTION_FIELDS))
    db.commit()
    return {"message": "Question updated", "id": q.id}

def delete_bank_question(q_id, db, admin_user):
    """Delete a question from the bank."""
    from app.infra.db.models import Question

    q = select_rows(db, Question).filter(Question.id == q_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")

    audit(db, admin_user, "delete", "question", q.id, before=snapshot(q, QUESTION_FIELDS))
    db.delete(q)
    db.commit()
    return {"message": "Question deleted", "id": q_id}

def get_topics(db, admin_user):
    """Get all topics for question categorization."""
    from app.infra.db.models import Topic
    topics = select_rows(db, Topic).order_by(Topic.part, Topic.name).all()
    return topics


def get_daily_assessment_cost(db):
    from app.infra.config import settings
    from app.infra.db.repositories.assessments import daily_cost, utc_now

    return {
        "date": utc_now().date().isoformat(),
        "cost_usd": float(daily_cost(db)),
        "threshold_usd": settings.DAILY_COST_ALERT_USD,
    }


def get_assessment_audit(correlation, db):
    from app.infra.db.repositories.assessments import audit_by_request

    return {"assessments": audit_by_request(db, correlation)}
