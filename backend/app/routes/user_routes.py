"""User routes — dashboard data and practice history."""

import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Any, Dict
from ..core.database import get_db
from ..routes.auth_routes import get_current_user
from ..models.sqlalchemy_models import User
from ..services.dashboard_service import DashboardService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/user", tags=["user"])


@router.get("/dashboard", response_model=Dict[str, Any])
async def get_dashboard_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Aggregate dashboard metrics for the user."""
    
    try:
        service = DashboardService()
        
        return {
            "streak": service.get_streak(current_user.id, db),
            "dailyMission": service.get_daily_mission(current_user.id, db),
            "bandEstimate": service.get_band_estimate(current_user.id, db),
            "forecast": service.get_forecast_progress(current_user.id, db),
            "heatmap": service.get_heatmap_data(current_user.id, db)
        }
    except Exception:
        logger.exception("Failed to fetch dashboard")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch dashboard"
        )
