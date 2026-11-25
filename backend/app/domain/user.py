"""User routes — dashboard data and practice history."""
from app.infra.db.repositories import select_rows
import logging


from fastapi import HTTPException, status
from sqlalchemy import desc


from app.infra.db.models import PracticeAnswer
from app.domain.dashboard import DashboardService
from app.domain.guards import principal_id

logger = logging.getLogger(__name__)

def get_dashboard_data(current_user, db):
    """Aggregate dashboard metrics. Guests get empty metrics because they own no rows."""
    owner = principal_id(current_user)
    try:
        service = DashboardService()
        return {
            "streak": service.get_streak(owner, db),
            "dailyMission": service.get_daily_mission(owner, db),
            "bandEstimate": service.get_band_estimate(owner, db),
            "forecast": service.get_forecast_progress(owner, db),
            "heatmap": service.get_heatmap_data(owner, db)
        }
    except Exception:
        logger.error("Dashboard aggregation failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not load the dashboard. Please try again."
        )

def get_user_history(current_user, db, limit, offset):
    """Fetch recent practice history with pagination. Includes custom-question answers."""
    try:
        # Outer join: custom-question answers have no library question, and used to disappear.
        answers = select_rows(db, PracticeAnswer).outerjoin(
            PracticeAnswer.question
        ).filter(
            PracticeAnswer.session.has(user_id=principal_id(current_user))
        ).order_by(desc(PracticeAnswer.created_at)).offset(offset).limit(limit).all()

        def _part(a: PracticeAnswer):
            if a.question:
                return a.question.part
            return a.custom_question.part if a.custom_question else None

        return [
            {
                "id": str(a.id),
                "question_text": (
                    a.question.question_text if a.question
                    else a.custom_question.question_text if a.custom_question
                    else "Custom question"
                ),
                "overall_band": float(a.overall_band) if a.overall_band is not None else None,
                "created_at": str(a.created_at),
                "part": _part(a),
            }
            for a in answers
        ]
    except Exception:
        logger.error("Practice history query failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not load the history. Please try again."
        )
