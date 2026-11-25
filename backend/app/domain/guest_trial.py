"""Trial service for managing guest usage limits."""
from app.infra.db.repositories import select_rows
import logging
from sqlalchemy.orm import Session
from app.infra.db.models import GuestTrial
from app.infra.db.repositories.assessments import pending_guest_practices
from datetime import datetime

logger = logging.getLogger(__name__)

# Trial budget:
# - Practice answer costs 2 points
# - Mock test start costs 6 points
# - Guest has 12 points total
# This allows flexible combinations:
#   6 practice, or 2 tests, or 3 practice + 1 test, etc.
TOTAL_TRIAL_POINTS = 12
PRACTICE_COST = 2
TEST_COST = 6

class TrialService:
    @staticmethod
    def _used_points(trial: GuestTrial) -> int:
        return (trial.practice_count * PRACTICE_COST) + (trial.test_count * TEST_COST)

    @staticmethod
    def remaining_points(trial: GuestTrial) -> int:
        return max(0, TOTAL_TRIAL_POINTS - TrialService._used_points(trial))

    @staticmethod
    def get_or_create_trial(db: Session, guest_id: str, user_agent: str = None, ip: str = None, *, commit=True, lock=False) -> GuestTrial:
        """Fetch or initialize a guest trial record based on device fingerprint."""
        query = select_rows(db, GuestTrial).filter_by(guest_id=guest_id)
        if lock:
            query = query.with_hint(GuestTrial, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql").populate_existing()
        trial = query.first()
        if not trial:
            now = datetime.utcnow().isoformat()
            trial = GuestTrial(
                guest_id=guest_id,
                user_agent=user_agent,
                last_ip=ip,
                created_at=now,
                last_active=now,
            )
            db.add(trial)
            db.flush()
        else:
            # Update last known IP/UA if provided
            if user_agent: trial.user_agent = user_agent
            if ip: trial.last_ip = ip
        if commit:
            db.commit()
        return trial

    @staticmethod
    def can_practice(db: Session, guest_id: str, *, commit=True, principal=None) -> bool:
        """Check if guest can perform more practices."""
        trial = TrialService.get_or_create_trial(db, guest_id, commit=commit, lock=not commit)
        reserved = pending_guest_practices(db, principal) * PRACTICE_COST if principal else 0
        return TrialService.remaining_points(trial) - reserved >= PRACTICE_COST

    @staticmethod
    def can_test(db: Session, guest_id: str, *, commit=True, principal=None) -> bool:
        """Check if guest can perform more mock tests."""
        trial = TrialService.get_or_create_trial(db, guest_id, commit=commit, lock=not commit)
        reserved = pending_guest_practices(db, principal) * PRACTICE_COST if principal else 0
        return TrialService.remaining_points(trial) - reserved >= TEST_COST

    @staticmethod
    def increment_practice(db: Session, guest_id: str, *, commit=True):
        trial = TrialService.get_or_create_trial(db, guest_id, commit=False, lock=True)
        trial.practice_count += 1
        trial.last_active = datetime.now().isoformat()
        if commit:
            db.commit()

    @staticmethod
    def increment_test(db: Session, guest_id: str, *, commit=True):
        trial = TrialService.get_or_create_trial(db, guest_id, commit=False, lock=True)
        trial.test_count += 1
        trial.last_active = datetime.now().isoformat()
        if commit:
            db.commit()

    @staticmethod
    def get_status(db: Session, guest_id: str):
        """Get guest trial status."""
        trial = TrialService.get_or_create_trial(db, guest_id)
        remaining_points = TrialService.remaining_points(trial)
        return {
            "guest_id": guest_id,
            "practice_count": trial.practice_count,
            "test_count": trial.test_count,
            "practice_remaining": remaining_points // PRACTICE_COST,
            "test_remaining": remaining_points // TEST_COST,
            "remaining_points": remaining_points,
            "total_points": TOTAL_TRIAL_POINTS,
            "costs": {
                "practice": PRACTICE_COST,
                "test": TEST_COST
            }
        }
