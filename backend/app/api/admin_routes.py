"""HTTP routes for admin."""
from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from app.api.deps import DbSession, Principal, get_current_user, get_db, require_admin
from app.domain import admin, subscription
from app.domain.contracts import User as UserSchema, UserFeedback as UserFeedbackSchema, UserFeedbackCreate

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get('/dashboard')
def get_admin_dashboard(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Get high-level aggregate stats for the admin dashboard (Optimized)."""
    return admin.get_admin_dashboard(db, admin_user)


@router.get('/users', response_model=List[UserSchema])
def list_users(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """List all registered users with their token balances."""
    return admin.list_users(db, admin_user)


@router.get('/feedback', response_model=List[UserFeedbackSchema])
def list_feedback(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """List all user feedback/ratings."""
    return admin.list_feedback(db, admin_user)


@router.post('/feedback')
def submit_feedback(
    feedback: UserFeedbackCreate,
    db: DbSession = Depends(get_db),
    current_user: Any = Depends(get_current_user),
):
    """Allow users to submit feedback."""
    return admin.submit_feedback(feedback, db, current_user)


@router.get('/billing/pending')
def list_pending_subscription_requests(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """List subscription requests waiting for admin review."""
    return admin.list_pending_subscription_requests(db, admin_user)


@router.post('/billing/requests/{request_id}/approve')
def approve_subscription_request(
    request_id: str,
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Approve transfer and activate user's plan. The claim and the credit share one transaction."""
    return subscription.approve_subscription_request(request_id, db, admin_user)


@router.post('/billing/requests/{request_id}/reject')
def reject_subscription_request(
    request_id: str,
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Reject transfer request."""
    return subscription.reject_subscription_request(request_id, db, admin_user)


@router.get('/billing/plans')
def list_plan_configs(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Get effective plan configs for admin."""
    return admin.list_plan_configs(db, admin_user)


@router.get('/users/{user_id}/detail')
def get_user_detail(
    user_id: str,
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Get comprehensive detail for a specific user."""
    return admin.get_user_detail(user_id, db, admin_user)


@router.post('/users/{user_id}/status')
def update_user_status(
    user_id: str,
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Admin can activate or suspend a user account."""
    return admin.update_user_status(user_id, payload, db, admin_user)


@router.post('/users/{user_id}/role')
def update_user_role(
    user_id: str,
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Admin can change a user's role (admin/user)."""
    return admin.update_user_role(user_id, payload, db, admin_user)


@router.put('/billing/plans/{plan_code}')
def update_plan_config(
    plan_code: str,
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Admin can update price/token/costs for each plan."""
    return admin.update_plan_config(plan_code, payload, db, admin_user)


@router.post('/tokens/allocate')
def allocate_tokens(
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Admin manually grants tokens to a user."""
    return admin.allocate_tokens(payload, db, admin_user)


@router.get('/tokens/history')
def get_token_allocation_history(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Get history of all manual token allocations."""
    return admin.get_token_allocation_history(db, admin_user)


@router.get('/exam-sets')
def list_exam_sets(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """List all exam sets for admin management."""
    return admin.list_exam_sets(db, admin_user)


@router.post('/exam-sets')
def create_exam_set(
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Create a new exam set."""
    return admin.create_exam_set(payload, db, admin_user)


@router.put('/exam-sets/{exam_set_id}')
def update_exam_set(
    exam_set_id: str,
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Update an existing exam set."""
    return admin.update_exam_set(exam_set_id, payload, db, admin_user)


@router.delete('/exam-sets/{exam_set_id}')
def delete_exam_set(
    exam_set_id: str,
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Delete an exam set."""
    return admin.delete_exam_set(exam_set_id, db, admin_user)


@router.get('/questions/bank')
def get_question_bank(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Get all questions in the bank for admin to pick from when building exam sets."""
    return admin.get_question_bank(db, admin_user)


@router.post('/questions/bank/batch')
def batch_add_to_bank(
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Add multiple questions to the bank at once."""
    return admin.batch_add_to_bank(payload, db, admin_user)


@router.post('/questions/bank')
def add_to_bank(
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Add a new question to the bank."""
    return admin.add_to_bank(payload, db, admin_user)


@router.put('/questions/bank/{q_id}')
def update_bank_question(
    q_id: str,
    payload: Dict[str, Any],
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Update a question in the bank."""
    return admin.update_bank_question(q_id, payload, db, admin_user)


@router.delete('/questions/bank/{q_id}')
def delete_bank_question(
    q_id: str,
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Delete a question from the bank."""
    return admin.delete_bank_question(q_id, db, admin_user)


@router.get('/topics')
def get_topics(
    db: DbSession = Depends(get_db),
    admin_user: Principal = Depends(require_admin),
):
    """Get all topics for question categorization."""
    return admin.get_topics(db, admin_user)


@router.get("/assessments/cost")
def get_daily_assessment_cost(db: DbSession = Depends(get_db), admin_user: Principal = Depends(require_admin)):
    return admin.get_daily_assessment_cost(db)


@router.get("/assessments/audit/{request_id}")
def get_assessment_audit(request_id: str, db: DbSession = Depends(get_db), admin_user: Principal = Depends(require_admin)):
    return admin.get_assessment_audit(request_id, db)
