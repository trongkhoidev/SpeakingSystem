"""Test session management service."""
from app.infra.db.repositories import random_order, select_rows
from sqlalchemy.orm import Session
from app.infra.db.models import TestSession, TestAnswer, Question, ExamSet, Topic
from app.domain.contracts import TestSessionCreate
import json
from datetime import datetime
from typing import List, Optional
from app.domain.scoring import ScoringService
from app.domain.dashboard import DashboardService
import logging

logger = logging.getLogger(__name__)


def _num(value) -> float | None:
    # 0.0 is a real score (e.g. an off-topic answer), so only None means "missing".
    return float(value) if value is not None else None


def _load_json(raw: str | None):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


class TestService:
    @staticmethod
    def create_session(
        db: Session,
        config: TestSessionCreate,
        user_id: str | None = None,
        guest_id: str | None = None,
    ) -> TestSession:
        """Create a test session owned by either a registered user or a guest."""
        session = TestSession(
            user_id=user_id,
            guest_id=guest_id,
            examiner_voice=config.examiner_voice,
            question_count=config.question_count,
            follow_up_enabled=config.follow_up_enabled,
            parts_included=config.parts_included,
            exam_set_id=config.exam_set_id,
        )
        db.add(session)
        db.flush()
        return session

    @staticmethod
    def get_test_questions(db: Session, config: TestSessionCreate) -> List[Question]:
        """Get questions for a test based on config."""

        # Scenario 1: Using a specific Exam Set
        if config.exam_set_id:
            exam_set = select_rows(db, ExamSet).filter(ExamSet.id == config.exam_set_id).first()
            if exam_set:
                try:
                    q_ids_dict = json.loads(exam_set.question_ids_json)
                    # Merge all part lists into one sequential list
                    all_ids = []
                    for part in ['part1', 'part2', 'part3']:
                        if part in q_ids_dict:
                            all_ids.extend(q_ids_dict[part])

                    # Fetch questions in order
                    questions = []
                    for q_id in all_ids:
                        q = select_rows(db, Question).filter(Question.id == q_id).first()
                        if q:
                            questions.append(q)
                    return questions
                except Exception as e:
                    logger.warning(f"Could not parse exam set {exam_set.id}: {e}")

        # Scenario 2: Random / Custom selection
        question_count = config.question_count or 5
        parts = config.parts_included

        # If no specific parts, do full test (Smart Random: Cluster P1 + P2 + Linked/Topic P3)
        if not parts:
            # 1. Pick 1 random Part 1 Topic cluster
            p1_topic = select_rows(db, Topic).filter(Topic.part == 1).order_by(random_order(db)).first()
            p1 = []
            if p1_topic:
                p1 = select_rows(db, Question).filter(Question.topic_id == p1_topic.id).all()

            if not p1:
                p1 = select_rows(db, Question).filter(Question.part == 1).order_by(random_order(db)).limit(4).all()

            # 2. Pick 1 random Part 2 cue card
            p2 = select_rows(db, Question).filter(Question.part == 2).order_by(random_order(db)).limit(1).all()

            p3 = []
            if p2:
                # 3. Smart Fallback for Part 3
                # Attempt 1: Explicitly linked
                p3 = select_rows(db, Question).filter(Question.part == 3, Question.linked_part2_id == p2[0].id).all()

                # Attempt 2: Topic match fallback
                if len(p3) < 2:
                    p2_topic = p2[0].topic
                    if p2_topic:
                        # Try to find a Part 3 Topic with a similar name
                        p3_topic = select_rows(db, Topic).filter(Topic.part == 3, Topic.name == p2_topic.name).first()
                        if p3_topic:
                            p3 = select_rows(db, Question).filter(Question.topic_id == p3_topic.id).all()

            # Final Fallback: Pure random Part 3
            if len(p3) < 2:
                remaining = 4 - len(p3)
                if remaining > 0:
                    fallback_p3 = select_rows(db, Question).filter(Question.part == 3).order_by(random_order(db)).limit(remaining).all()
                    p3.extend(fallback_p3)

            return p1 + p2 + p3

        # Single part
        return select_rows(db, Question).filter(Question.part == parts).order_by(random_order(db)).limit(question_count).all()

    @staticmethod
    def complete_session(db: Session, session_id: str) -> Optional[TestSession]:
        """Mark a test session as complete and calculate overall score."""
        session = select_rows(db, TestSession).filter(TestSession.id == session_id).first()
        if not session:
            return None

        answers = select_rows(db, TestAnswer).filter(TestAnswer.test_session_id == session_id).all()
        if answers:
            valid_answers = [a for a in answers if a.overall_band is not None]
            if valid_answers:
                total_band = sum(float(a.overall_band) for a in valid_answers)
                average_band = total_band / len(valid_answers)
                session.overall_band = ScoringService.round_ielts(average_band)

        session.completed_at = datetime.utcnow().isoformat()
        if session.user_id and session.overall_band is not None:
            DashboardService.record_progress(db, session.user_id, float(session.overall_band))
        db.commit()
        db.refresh(session)
        return session

    @staticmethod
    def get_session_report(db: Session, session_id: str, blob_service=None):
        """Build a detailed test report."""
        session = select_rows(db, TestSession).filter(TestSession.id == session_id).first()
        if not session:
            return None

        answers = select_rows(db, TestAnswer).filter(TestAnswer.test_session_id == session_id).all()

        results = []
        for answer in answers:
            # Parse the raw JSON text stored in llm_result
            try:
                import json as _json
                parsed_feedback = _json.loads(answer.llm_result) if answer.llm_result else None
            except (ValueError, TypeError):
                parsed_feedback = None
            fields = parsed_feedback if isinstance(parsed_feedback, dict) else {}

            results.append({
                "id": answer.id,
                "question": answer.question.question_text if answer.question else "N/A",
                "part": answer.part_number or (answer.question.part if answer.question else None),
                "overall_band": _num(answer.overall_band),
                "fc_band": _num(answer.fc_band),
                "lr_band": _num(answer.lr_band),
                "gra_band": _num(answer.gra_band),
                "pron_band": _num(answer.pronunciation_band),
                "student_transcript": answer.student_transcript,
                # Playable links must be signed; a raw blob name cannot be opened by the browser.
                "audio_url": (
                    blob_service.get_signed_url(answer.audio_blob_url)
                    if blob_service and answer.audio_blob_url and answer.audio_status not in {"pending", "failed"} else None
                ),
                "word_details": _load_json(answer.word_details),
                "speech_evidence": _load_json(answer.speech_evidence),
                "audio_status": answer.audio_status,
                "azure_pronunciation": {
                    "accuracy_score": _num(answer.accuracy_score),
                    "fluency_score": _num(answer.fluency_score),
                    "prosody_score": _num(answer.prosody_score),
                },
                "feedback_json": parsed_feedback,
                "band_scores": {"FC": _num(answer.fc_band), "LR": _num(answer.lr_band),
                                "GRA": _num(answer.gra_band), "PRON": _num(answer.pronunciation_band)},
                "thought_process": fields.get("thought_process"),
                "content_errors": fields.get("content_errors"),
                "upgrader": fields.get("upgrader"),
            })

        # Derive a meaningful test type label from session config
        parts = session.parts_included
        if parts == 1:
            test_type = "Part 1"
        elif parts == 2:
            test_type = "Part 2"
        elif parts == 3:
            test_type = "Part 3"
        else:
            test_type = "Full Test"

        return {
            "id": session.id,
            "date": str(session.started_at),
            "overallBand": _num(session.overall_band),
            "type": test_type,
            "results": results
        }

    @staticmethod
    def get_user_test_history(db: Session, user_id: str):
        """Get completed test sessions for a user."""
        return select_rows(db, TestSession).filter(
            TestSession.user_id == user_id,
            TestSession.completed_at.isnot(None)
        ).order_by(TestSession.started_at.desc()).all()
