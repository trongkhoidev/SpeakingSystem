"""Assessment submission, idempotency, token settlement and replay."""
import asyncio
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import json
import logging
import re
import time
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.domain.assessment import AssessmentService
from app.domain.assessment_contracts import IELTSAssessmentResult
from app.domain.dashboard import DashboardService
from app.domain.guards import is_guest, principal_id, read_audio_upload, require_registered_user
from app.domain.guest_trial import TrialService
from app.domain.linguistic import LLMService
from app.domain.ownership import require_owner
from app.domain.scoring import ScoringService
from app.domain.wallet import TokenService
from app.infra.assessment_metrics import AssessmentMetrics, current_metrics
from app.infra.config import settings
from app.infra.db.models import AssessmentAudit, AssessmentSubmission, PracticeAnswer, PracticeSession, TestAnswer
from app.infra.db.repositories import ConcurrentWrite, DatabaseError
from app.infra.db.repositories import assessments as repo
from app.infra.observability import request_id
from app.resilience import ProviderError

logger = logging.getLogger(__name__)
assessment_service = AssessmentService()
llm_service = LLMService()
assessment_slots = asyncio.Semaphore(settings.ASSESSMENT_CONCURRENCY)


@dataclass
class Submission:
    user: object
    owner: str
    key: str
    lease: str
    custom_id: str | None
    session_id: str | None
    part: int | None
    hold_id: str | None = None

    @property
    def practice(self):
        return self.session_id is None


async def run_db(call, *args):
    # Let an ODBC call finish before cancellation can run rollback on the same Session.
    task = asyncio.create_task(asyncio.to_thread(call, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


def _identity(owner, scope, raw_key, audio, question, question_text, custom_id, part):
    if raw_key is not None and not re.fullmatch(r"[A-Za-z0-9._:-]{1,100}", raw_key):
        raise HTTPException(400, "Invalid Idempotency-Key.")
    key = sha256(f"{owner}\0{scope}\0{raw_key or uuid.uuid4()}".encode()).hexdigest()
    digest = sha256(json.dumps([question, question_text, custom_id, part], ensure_ascii=False).encode())
    digest.update(audio)
    return key, digest.hexdigest()


def _replay(db, row, submission, service):
    result = IELTSAssessmentResult.model_validate_json(row.result_json)
    if result.id:
        answer = repo.answer(db, str(result.id), test=not submission.practice)
        if answer is None:
            raise HTTPException(404, "Answer not found.")
        result.audio_status = answer.audio_status
        result.audio_url = (
            service.blob_service.get_signed_url(answer.audio_blob_url)
            if answer.audio_status == "stored" else None
        )
    return result


def _begin(db, submission, scope, fingerprint, service):
    user = submission.user
    row = repo.claim_row(db, submission.key)
    if row:
        if row.fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency-Key already used for a different recording.")
        if row.result_json:
            result = _replay(db, row, submission, service)
            db.commit()
            return result
        if row.expires_at > repo.utc_now():
            raise HTTPException(429, "This recording is already being assessed.", headers={"Retry-After": "2"})

    if submission.practice:
        if is_guest(user):
            if not TrialService.can_practice(db, user["fingerprint"], commit=False, principal=submission.owner):
                raise HTTPException(403, "Guest trial quota reached. Please sign in with Google to continue.")
        else:
            if submission.custom_id:
                require_owner(repo.custom_question(db, submission.custom_id), user, detail="Question not found")
            hold = TokenService.reserve(db, user, ref_type="practice", ref_id=submission.key)
            submission.hold_id = hold.id
    else:
        session = require_owner(repo.test_session(db, submission.session_id), user, detail="Test session not found")
        if session.completed_at:
            raise HTTPException(400, "This test has already been completed.")

    expires = repo.utc_now() + timedelta(minutes=5)
    # A guest-trial lookup may have committed prior work.
    if row is None:
        row = AssessmentSubmission(
            key=submission.key, principal=submission.owner, scope=scope, fingerprint=fingerprint,
            lease_id=submission.lease, expires_at=expires,
        )
        db.add(row)
    else:
        row.lease_id = submission.lease
        row.expires_at = expires
    db.commit()
    return None


def _persist_answer(db, submission, result, metrics):
    if not result._audio:
        return
    name, pending_data = result._audio
    evidence = result.speech_evidence or {}
    scores = result.band_scores
    fields = dict(
        id=str(result.id), student_transcript=result.student_transcript, audio_blob_url=name,
        azure_result=json.dumps(evidence.get("raw_data"), ensure_ascii=False),
        speech_evidence=json.dumps(evidence, ensure_ascii=False), audio_status=result.audio_status,
        audio_pending_data=pending_data, llm_result=json.dumps(result.feedback_json, ensure_ascii=False),
        accuracy_score=evidence.get("accuracy_score"), fluency_score=evidence.get("fluency_score"),
        completeness_score=evidence.get("completeness_score"), prosody_score=evidence.get("prosody_score"),
        fc_band=scores.fluency_coherence, lr_band=scores.lexical_resource,
        gra_band=scores.grammatical_accuracy, pronunciation_band=scores.pronunciation,
        overall_band=result.overall_band,
        word_details=json.dumps([word.model_dump() for word in result.color_coded_transcript], ensure_ascii=False),
        idempotency_key=submission.key, request_id=result.request_id,
        provider=result.provider, model=result.model,
    )
    question_id = str(result.question_id)
    if submission.practice:
        if submission.custom_id:
            custom = require_owner(repo.custom_question(db, submission.custom_id), submission.user, detail="Question not found")
            session_id = custom.session_id
        else:
            session_id = None
        if not session_id:
            session = PracticeSession(user_id=submission.owner)
            db.add(session)
            db.flush()
            session_id = session.id
        db.add(PracticeAnswer(
            **fields, session_id=session_id, custom_question_id=submission.custom_id,
            question_id=question_id if not submission.custom_id and repo.question(db, question_id) else None,
            duration_seconds=metrics.audio_seconds,
        ))
        db.flush()
        average = repo.practice_average(db, submission.owner)
        DashboardService.record_progress(db, submission.owner, ScoringService.round_ielts(float(average)))
    else:
        session = require_owner(
            repo.test_session(db, submission.session_id, lock=True), submission.user, detail="Test session not found",
        )
        if session.completed_at:
            raise HTTPException(409, "This test has already been completed.")
        if not repo.question(db, question_id):
            raise HTTPException(404, "Question not found.")
        db.add(TestAnswer(**fields, test_session_id=session.id, question_id=question_id, part_number=submission.part))


def _audit(db, submission, metrics, outcome):
    guest = is_guest(submission.user)
    db.add(AssessmentAudit(
        request_id=request_id.get(), idempotency_key=submission.key,
        user_id=None if guest else submission.owner, guest_id=submission.owner if guest else None,
        provider=metrics.provider, model=metrics.model, audio_seconds=metrics.audio_seconds,
        latency_ms=json.dumps(metrics.measures), cost_usd=metrics.cost_usd, outcome=outcome,
    ))


def _warn_budget(db):
    try:
        total = repo.daily_cost(db)
    except DatabaseError:
        db.rollback()
        logger.warning("assessment_budget_check_deferred")
        return
    if total > settings.DAILY_COST_ALERT_USD:
        logger.warning("assessment_daily_cost_alert", extra={
            "cost_usd": float(total), "threshold_usd": settings.DAILY_COST_ALERT_USD,
        })


def _finish(db, submission, metrics, service, result=None, outcome="error"):
    row = repo.claim_row(db, submission.key)
    if row and row.result_json:
        cached = _replay(db, row, submission, service)
        db.commit()
        return cached
    if not row or row.lease_id != submission.lease:
        if result is not None:
            raise HTTPException(409, "Assessment reservation expired. Please retry.")
        db.rollback()
        return None

    charge = result is not None and (result.is_relevant or settings.CHARGE_OFF_TOPIC)
    if submission.hold_id:
        if charge:
            TokenService.commit_reservation(db, submission.user, submission.hold_id, str(result.id) if result.id else None)
        else:
            TokenService.release_reservation(db, submission.user, submission.hold_id)
    elif charge and submission.practice and is_guest(submission.user):
        TrialService.increment_practice(db, submission.user["fingerprint"], commit=False)

    if result is not None:
        _persist_answer(db, submission, result, metrics)
        row.result_json = result.model_copy(update={"audio_url": None}).model_dump_json()
    else:
        db.delete(row)
    _audit(db, submission, metrics, outcome)
    db.commit()
    if metrics.cost_usd:
        _warn_budget(db)
    return result


async def _finish_with_recovery(db, submission, metrics, service, result, deadline):
    stop = min(deadline, time.monotonic() + settings.DB_RECOVERY_SECONDS)
    while True:
        try:
            outcome = "success" if result.is_relevant else "off_topic"
            return await run_db(_finish, db, submission, metrics, service, result, outcome)
        except DatabaseError as error:
            await run_db(db.rollback)
            if time.monotonic() + 1 >= stop:
                raise ProviderError(503, "Could not save the assessment. Please retry.", 2) from None
            code = str(error.orig.args[0])[:5] if error.orig.args else ""
            logger.warning("assessment_persistence_retry", extra={"error_type": type(error).__name__, "sqlstate": code})
            await asyncio.sleep(0.2 if code == "40001" else 1)


async def submit_recording(
    service, db, current_user, audio_file, question_id, question_text, idempotency_key=None,
    *, custom_id=None, session_id=None, part=None,
):
    entered = time.monotonic()
    metrics = AssessmentMetrics()
    correlation = current_metrics.set(metrics)
    deadline = entered + settings.ASSESSMENT_TIMEOUT_SECONDS
    submission = None
    acquired = False
    result = None
    try:
        async with asyncio.timeout(settings.ASSESSMENT_TIMEOUT_SECONDS):
            # Do not reserve a token or start paid work until an assessment slot is available.
            try:
                await asyncio.wait_for(assessment_slots.acquire(), settings.ASSESSMENT_QUEUE_TIMEOUT_SECONDS)
                acquired = True
            except TimeoutError:
                raise HTTPException(429, "Assessment queue is full. Please retry.", headers={"Retry-After": "2"}) from None
            metrics.measures["queue"] = round((time.monotonic() - entered) * 1000, 2)
            audio = await read_audio_upload(audio_file)
            owner = principal_id(current_user)
            scope = f"test:{session_id}" if session_id else "practice"
            key, fingerprint = await asyncio.to_thread(
                _identity, owner, scope, idempotency_key, audio, question_id, question_text, custom_id, part,
            )
            submission = Submission(current_user, owner, key, str(uuid.uuid4()), custom_id, session_id, part)
            try:
                replay = await run_db(_begin, db, submission, scope, fingerprint, service)
            except ConcurrentWrite:
                await run_db(db.rollback)
                replay = await run_db(_begin, db, submission, scope, fingerprint, service)
            if replay is not None:
                return replay

            result = await service.run_assessment_pipeline(
                audio_data=audio, audio_filename=audio_file.filename or "recording.webm",
                question_text=question_text, user_id=owner, question_id=question_id,
                persist_audio=bool(session_id or not is_guest(current_user)),
            )
            metrics.measures["total"] = round((time.monotonic() - entered) * 1000, 2)
            return await _finish_with_recovery(db, submission, metrics, service, result, deadline)
    except (Exception, asyncio.CancelledError) as error:
        metrics.measures["total"] = round((time.monotonic() - entered) * 1000, 2)
        await run_db(db.rollback)
        if submission and acquired:
            outcome = "timeout" if isinstance(error, TimeoutError) else "cancelled" if isinstance(error, asyncio.CancelledError) else f"http_{getattr(error, 'status_code', 500)}"
            try:
                saved = await run_db(_finish, db, submission, metrics, service, None, outcome)
                if saved is not None and result is not None and not isinstance(error, asyncio.CancelledError):
                    return saved
                if saved is None and result is not None and result._audio:
                    await service.blob_service.delete(result._audio[0])
            except DatabaseError as release_error:
                await run_db(db.rollback)
                logger.warning("assessment_release_deferred", extra={"error_type": type(release_error).__name__})
        if isinstance(error, TimeoutError):
            raise ProviderError(504, "Assessment timed out. Please retry.", 1) from None
        if isinstance(error, (HTTPException, asyncio.CancelledError)):
            raise
        logger.error("assessment_failed", extra={"error_type": type(error).__name__})
        raise HTTPException(500, "Could not assess this recording. Please try again.") from None
    finally:
        if acquired:
            assessment_slots.release()
        current_metrics.reset(correlation)


async def assess_speech(audio_file, question_id, question_text, mode, custom_question_id, current_user, db, idempotency_key=None):
    return await submit_recording(
        assessment_service, db, current_user, audio_file, question_id, question_text, idempotency_key,
        custom_id=custom_question_id,
    )


class ExplainMoreRequest(BaseModel):
    answer_id: str = Field(max_length=64)
    criterion: str = Field(max_length=40)
    original_reasoning: str = Field(max_length=4000)
    transcript: str = Field(max_length=8000)


async def explain_more(request, current_user, db):
    require_registered_user(current_user)
    if request.criterion not in {"fluency_coherence", "lexical_resource", "grammatical_accuracy", "pronunciation"}:
        raise HTTPException(400, "Unknown criterion")

    def reserve():
        hold = TokenService.reserve(
            db, current_user, ref_type="explain_more", ref_id=request.answer_id, amount=settings.EXPLAIN_MORE_COST,
        )
        hold_id = hold.id
        db.commit()
        return hold_id

    def settle(hold_id, charge):
        operation = TokenService.commit_reservation if charge else TokenService.release_reservation
        operation(db, current_user, hold_id)
        db.commit()

    hold_id = await run_db(reserve)
    try:
        async with asyncio.timeout(settings.LLM_TIMEOUT_SECONDS):
            result = await llm_service.explain_more(
                criterion=request.criterion, original_reasoning=request.original_reasoning, transcript=request.transcript,
            )
        await run_db(settle, hold_id, True)
        return result
    except (Exception, asyncio.CancelledError) as error:
        await run_db(db.rollback)
        await run_db(settle, hold_id, False)
        if isinstance(error, TimeoutError):
            raise ProviderError(504, "Explanation timed out. Please retry.", 1) from None
        if isinstance(error, (HTTPException, asyncio.CancelledError)):
            raise
        raise HTTPException(500, "Could not generate the explanation. Please try again.") from None


def get_trial_status(current_user, db):
    if not is_guest(current_user):
        raise HTTPException(400, "Trial status is only available for guest users.")
    return TrialService.get_status(db, current_user["fingerprint"])
