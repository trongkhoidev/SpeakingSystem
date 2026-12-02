"""Regression tests for auth, token billing, guest flows, and test-session ownership.

Runs against in-memory SQLite and stubs the AI pipeline, so no network or database
server is needed:  python -m unittest tests.test_core_flows
"""

import asyncio
import math
import time
import unittest
import uuid
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from app.infra.config import settings
from app.infra.db import Base, get_db
from app.domain.assessment_contracts import BandScores, IELTSAssessmentResult
from app.infra.db.models import (
    PracticeSession, SubscriptionRequest, TestSession as TestSessionRow, User, UserTokenWallet,
)
from app.api import speech_routes, test_routes
from app.integrations.stt.contracts import TranscriptionResponse
from app.integrations.pronunciation import AcousticService
from app.domain.assessment import AssessmentService
from app.domain.feedback import color_words
from app.integrations.audio import AudioPreprocessor
from app.domain.scoring import ScoringService
from app.domain.wallet import TokenService
from app.domain.security import create_access_token

engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


def _override_get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


API = "/api/v1"
QUESTION_ID = "3f1c1f2e-0000-4000-8000-000000000001"
GUEST_FP = "fingerprint0001abcd"


def _token(sub: str, role: str = "user", **extra) -> str:
    return create_access_token({"sub": sub, "role": role, **extra})


def _auth(sub: str, role: str = "user", **extra) -> dict:
    return {"Authorization": f"Bearer {_token(sub, role, **extra)}"}


def _guest_auth(fingerprint: str = GUEST_FP) -> dict:
    return _auth(f"guest-{fingerprint[:16]}", "guest", fingerprint=fingerprint)


def _assessment_result() -> IELTSAssessmentResult:
    return IELTSAssessmentResult(
        question_id=uuid.UUID(QUESTION_ID),
        user_id="x",
        student_transcript="I live in a small town near the coast.",
        azure_pronunciation={},
        feedback_json={},
        band_scores=BandScores(FC=6, LR=6, GRA=6, PRON=5),
        overall_band=6.0,
        color_coded_transcript=[],
    )


class DBTestCase(unittest.TestCase):
    def setUp(self):
        secret = mock.patch.object(settings, "JWT_SECRET", "test-secret-for-unit-tests-only")
        secret.start()
        self.addCleanup(secret.stop)
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        app.dependency_overrides[get_db] = _override_get_db
        self.addCleanup(app.dependency_overrides.pop, get_db, None)
        self.client = TestClient(app)

    def db(self):
        return SessionLocal()

    def add_user(self, uid: str, role: str = "user", balance: int | None = None) -> str:
        db = self.db()
        try:
            db.add(User(id=uid, email=f"{uid}@example.com", full_name=uid, role=role))
            db.commit()
            if balance is not None:
                user = db.get(User, uid)
                TokenService.get_or_create_wallet(db, user)
                db.query(UserTokenWallet).filter(UserTokenWallet.user_id == uid).update(
                    {UserTokenWallet.token_balance: balance}
                )
                db.commit()
        finally:
            db.close()
        return uid

    def balance(self, uid: str) -> int:
        db = self.db()
        try:
            return db.query(UserTokenWallet).filter(UserTokenWallet.user_id == uid).one().token_balance
        finally:
            db.close()

    def count(self, model) -> int:
        db = self.db()
        try:
            return db.query(model).count()
        finally:
            db.close()

    def assess_request(self, headers: dict, size: int = 64):
        return self.client.post(
            f"{API}/speech/assess",
            headers=headers,
            data={"question_id": QUESTION_ID, "question_text": "Describe a park."},
            files={"audio_file": ("clip.webm", b"0" * size, "audio/webm")},
        )


class AuthTests(DBTestCase):
    def google_sign_in(self, **claims):
        with mock.patch.object(settings, "GOOGLE_CLIENT_ID", "test-client"), mock.patch(
            "app.domain.auth.verify_google_token", return_value=claims,
        ):
            return self.client.post(f"{API}/auth/google", json={"id_token": "test-id-token"})

    def test_verified_google_login_links_seeded_admin_and_preserves_wallet(self):
        self.add_user("seed-admin", role="admin", balance=345)
        email = "seed-admin@gmail.com"
        with self.db() as db:
            db.get(User, "seed-admin").email = email
            db.commit()

        with mock.patch.object(settings, "ADMIN_EMAILS", email):
            result = self.google_sign_in(sub="123456789012345678901", email=email, email_verified=True)
        self.assertEqual(result.status_code, 200, result.text)
        headers = {"Authorization": "Bearer " + result.json()["access_token"]}
        me = self.client.get(f"{API}/auth/me", headers=headers)
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["id"], "seed-admin")
        self.assertEqual(me.json()["token_balance"], 345)
        self.assertEqual(self.count(User), 1)
        sign_in_again = self.google_sign_in(
            sub="123456789012345678901", email=email, email_verified=True,
        )
        self.assertEqual(sign_in_again.status_code, 200, sign_in_again.text)
        self.assertEqual(sign_in_again.json()["user"]["id"], "seed-admin")

    def test_google_email_conflict_does_not_replace_an_existing_identity(self):
        uid = self.add_user("seed-admin", role="admin")
        email = "protected@gmail.com"
        with self.db() as db:
            user = db.get(User, uid)
            user.email = email
            user.google_id = "123456789012345678901"
            db.commit()

        with mock.patch.object(settings, "ADMIN_EMAILS", email):
            result = self.google_sign_in(sub="123456789012345678902", email=email, email_verified=True)
        self.assertEqual(result.status_code, 409)
        with self.db() as db:
            self.assertEqual(db.get(User, uid).google_id, "123456789012345678901")

    def test_untrusted_google_email_cannot_claim_a_seeded_admin(self):
        uid = self.add_user("seed-admin", role="admin")
        for email, verified in (("protected@gmail.com", False), ("protected@example.com", True)):
            with self.subTest(email=email), self.db() as db, mock.patch.object(settings, "ADMIN_EMAILS", email):
                user = db.get(User, uid)
                user.email = email
                db.commit()
                db.close()
                result = self.google_sign_in(sub="123456789012345678902", email=email, email_verified=verified)
                self.assertEqual(result.status_code, 409)
                self.assertIsNone(db.get(User, uid).google_id)

    def test_guest_fingerprint_must_be_well_formed(self):
        r = self.client.post(f"{API}/auth/guest", headers={"X-Device-Fingerprint": "bad"})
        self.assertEqual(r.status_code, 400)

    def test_guest_cannot_create_custom_questions(self):
        r = self.client.post(
            f"{API}/questions/custom",
            headers=_guest_auth(),
            json={"question_text": "Tell me about trains.", "part": 1},
        )
        self.assertEqual(r.status_code, 403)

    def test_admin_role_comes_from_database_not_token(self):
        self.add_user("demoted-1", role="user")
        r = self.client.get(f"{API}/admin/dashboard", headers=_auth("demoted-1", role="admin"))
        self.assertEqual(r.status_code, 403)

    def test_token_cannot_be_signed_without_secret(self):
        with mock.patch.object(settings, "JWT_SECRET", ""):
            with self.assertRaises(RuntimeError):
                _token("anyone")

    def test_error_responses_do_not_leak_internal_text(self):
        self.add_user("leak-1", balance=100)
        with mock.patch.object(
            speech_routes.assessment_service, "run_assessment_pipeline",
            mock.AsyncMock(side_effect=RuntimeError("secret connection string")),
        ):
            r = self.assess_request(_auth("leak-1"))
        self.assertEqual(r.status_code, 500)
        self.assertNotIn("secret connection string", r.text)


class SpeechBillingTests(DBTestCase):
    def test_failed_assessment_is_not_charged_and_leaves_no_session(self):
        self.add_user("speaker-1", balance=100)
        pipeline = mock.AsyncMock(side_effect=HTTPException(400, "No speech detected."))
        with mock.patch.object(speech_routes.assessment_service, "run_assessment_pipeline", pipeline):
            r = self.assess_request(_auth("speaker-1"))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.balance("speaker-1"), 100)
        self.assertEqual(self.count(PracticeSession), 0)

    def test_successful_assessment_is_charged_once(self):
        self.add_user("speaker-2", balance=100)
        pipeline = mock.AsyncMock(return_value=_assessment_result())
        with mock.patch.object(speech_routes.assessment_service, "run_assessment_pipeline", pipeline):
            r = self.assess_request(_auth("speaker-2"))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.balance("speaker-2"), 100 - 10)  # free plan practice_cost

    def test_oversized_audio_is_rejected_before_any_work(self):
        self.add_user("speaker-3", balance=100)
        pipeline = mock.AsyncMock(return_value=_assessment_result())
        with mock.patch.object(settings, "MAX_AUDIO_UPLOAD_BYTES", 10), \
                mock.patch.object(speech_routes.assessment_service, "run_assessment_pipeline", pipeline):
            r = self.assess_request(_auth("speaker-3"), size=64)
        self.assertEqual(r.status_code, 413)
        pipeline.assert_not_called()

    def test_explain_more_is_paid_and_not_open_to_guests(self):
        self.add_user("explainer-1", balance=100)
        with mock.patch.object(speech_routes.llm_service, "explain_more", mock.AsyncMock()) as llm:
            guest = self.client.post(f"{API}/speech/explain-more", headers=_guest_auth(), json=self._explain_body())
            self.assertEqual(guest.status_code, 403)
            llm.assert_not_called()

        self.add_user("explainer-2", balance=1)
        with mock.patch.object(speech_routes.llm_service, "explain_more", mock.AsyncMock()) as llm:
            low = self.client.post(f"{API}/speech/explain-more", headers=_auth("explainer-2"), json=self._explain_body())
            self.assertEqual(low.status_code, 402)
            llm.assert_not_called()

        ok_llm = mock.AsyncMock(return_value={"detailed_explanation": "Bạn lặp từ 'good'.", "examples": []})
        with mock.patch.object(speech_routes.llm_service, "explain_more", ok_llm):
            ok = self.client.post(f"{API}/speech/explain-more", headers=_auth("explainer-1"), json=self._explain_body())
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.balance("explainer-1"), 100 - settings.EXPLAIN_MORE_COST)

    def test_failed_explain_more_is_not_charged(self):
        self.add_user("explainer-3", balance=100)
        failing = mock.AsyncMock(side_effect=ValueError("provider down"))
        with mock.patch.object(speech_routes.llm_service, "explain_more", failing):
            r = self.client.post(f"{API}/speech/explain-more", headers=_auth("explainer-3"), json=self._explain_body())
        self.assertEqual(r.status_code, 500)
        self.assertNotIn("provider down", r.text)
        self.assertEqual(self.balance("explainer-3"), 100)

    @staticmethod
    def _explain_body():
        return {
            "answer_id": "temporary",
            "criterion": "fluency_coherence",
            "original_reasoning": "Too many pauses.",
            "transcript": "Well, um, I like parks.",
        }


class GuestTestFlowTests(DBTestCase):
    def _start(self, headers: dict):
        with mock.patch.object(test_routes.TestService, "get_test_questions", return_value=[]):
            return self.client.post(
                f"{API}/test/start",
                headers=headers,
                json={"question_count": 1, "parts_included": 2},
            )

    def test_guest_can_complete_a_mock_test_and_report_it(self):
        start = self._start(_guest_auth())
        self.assertEqual(start.status_code, 200, start.text)
        session_id = start.json()["session"]["id"]

        pipeline = mock.AsyncMock(return_value=_assessment_result())
        with mock.patch.object(test_routes.assessment_service, "run_assessment_pipeline", pipeline):
            answer = self.client.post(
                f"{API}/test/{session_id}/answer",
                headers=_guest_auth(),
                data={"question_id": QUESTION_ID, "question_text": "Describe a park."},
                files={"audio_file": ("clip.webm", b"0" * 64, "audio/webm")},
            )
        self.assertEqual(answer.status_code, 200, answer.text)

        done = self.client.post(f"{API}/test/{session_id}/complete", headers=_guest_auth())
        self.assertEqual(done.status_code, 200, done.text)
        report = self.client.get(f"{API}/test/{session_id}/report", headers=_guest_auth())
        self.assertEqual(report.status_code, 200, report.text)

    def test_other_guest_cannot_touch_someone_elses_test(self):
        session_id = self._start(_guest_auth()).json()["session"]["id"]
        intruder = _guest_auth("otherfingerprint99")
        self.assertEqual(self.client.get(f"{API}/test/{session_id}/report", headers=intruder).status_code, 404)
        self.assertEqual(self.client.post(f"{API}/test/{session_id}/complete", headers=intruder).status_code, 404)

    def test_guest_test_start_consumes_trial_points(self):
        self._start(_guest_auth())
        db = self.db()
        try:
            from app.infra.db.models import GuestTrial
            trial = db.query(GuestTrial).filter(GuestTrial.guest_id == GUEST_FP).one()
            self.assertEqual(trial.test_count, 1)
        finally:
            db.close()


class OwnershipTests(DBTestCase):
    def test_other_user_cannot_complete_a_test_and_nothing_is_written(self):
        self.add_user("owner-1", balance=100)
        self.add_user("stranger-1", balance=100)
        with mock.patch.object(test_routes.TestService, "get_test_questions", return_value=[]):
            start = self.client.post(
                f"{API}/test/start", headers=_auth("owner-1"),
                json={"question_count": 1, "parts_included": 2},
            )
        self.assertEqual(start.status_code, 200, start.text)
        session_id = start.json()["session"]["id"]

        r = self.client.post(f"{API}/test/{session_id}/complete", headers=_auth("stranger-1"))
        self.assertEqual(r.status_code, 404)

        db = self.db()
        try:
            session = db.get(TestSessionRow, session_id)
            self.assertIsNone(session.completed_at)
            self.assertIsNone(session.overall_band)
        finally:
            db.close()

    def test_registered_test_start_is_charged_after_creation(self):
        self.add_user("starter-1", balance=100)
        with mock.patch.object(test_routes.TestService, "get_test_questions", return_value=[]):
            r = self.client.post(
                f"{API}/test/start", headers=_auth("starter-1"),
                json={"question_count": 1, "parts_included": 2},
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.balance("starter-1"), 100 - 35)  # free plan test_start_cost


class TokenEconomyTests(DBTestCase):
    def test_approval_credits_once_and_second_approval_is_refused(self):
        self.add_user("admin-1", role="admin")
        self.add_user("buyer-1", balance=0)
        db = self.db()
        try:
            db.add(SubscriptionRequest(
                id="req-1", user_id="buyer-1", plan_code="basic", amount_vnd=69000,
                duration_months=1, status="pending",
            ))
            db.commit()
        finally:
            db.close()

        first = self.client.post(f"{API}/admin/billing/requests/req-1/approve", headers=_auth("admin-1", "admin"))
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["new_balance"], 1200)

        second = self.client.post(f"{API}/admin/billing/requests/req-1/approve", headers=_auth("admin-1", "admin"))
        self.assertEqual(second.status_code, 400)
        self.assertEqual(self.balance("buyer-1"), 1200)

    def test_allocation_adds_to_current_balance(self):
        self.add_user("admin-2", role="admin")
        self.add_user("receiver-1", balance=40)
        r = self.client.post(
            f"{API}/admin/tokens/allocate", headers=_auth("admin-2", "admin"),
            json={"email": "receiver-1@example.com", "amount": 50, "reason": "test"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.balance("receiver-1"), 90)

    def test_daily_bonus_can_only_be_claimed_once_per_day(self):
        self.add_user("claimer-1", balance=0)
        first = self.client.post(f"{API}/billing/claim-daily", headers=_auth("claimer-1"))
        second = self.client.post(f"{API}/billing/claim-daily", headers=_auth("claimer-1"))
        self.assertEqual(first.json()["added_tokens"], 15)
        self.assertEqual(second.json()["added_tokens"], 0)
        self.assertEqual(self.balance("claimer-1"), 15)

    def test_social_follow_reward_is_disabled_by_default(self):
        self.add_user("follower-1", balance=0)
        r = self.client.post(f"{API}/billing/reward-follow/facebook", headers=_auth("follower-1"))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.balance("follower-1"), 0)

    def test_spending_more_than_balance_is_refused_and_leaves_balance(self):
        self.add_user("spender-1", balance=10)
        db = self.db()
        try:
            user = db.get(User, "spender-1")
            with self.assertRaises(HTTPException) as ctx:
                TokenService.consume_tokens(db, user, 20)
            self.assertEqual(ctx.exception.status_code, 402)
        finally:
            db.close()
        self.assertEqual(self.balance("spender-1"), 10)

    def test_monthly_reset_tops_up_but_never_removes_tokens(self):
        for uid, balance, expected in (("reset-high", 5000, 5000), ("reset-low", 50, 200)):
            self.add_user(uid, balance=balance)
            db = self.db()
            try:
                db.query(UserTokenWallet).filter(UserTokenWallet.user_id == uid).update(
                    {UserTokenWallet.last_token_reset_at: "2000-01"}
                )
                db.commit()
                TokenService.maybe_reset_monthly_quota(db, db.get(User, uid))
            finally:
                db.close()
            self.assertEqual(self.balance(uid), expected, uid)


class SocialRewardTests(DBTestCase):
    def test_follow_reward_credits_once_when_enabled(self):
        self.add_user("follower-2", balance=0)
        with mock.patch.object(settings, "SOCIAL_REWARD_ENABLED", True):
            first = self.client.post(f"{API}/billing/reward-follow/x", headers=_auth("follower-2"))
            second = self.client.post(f"{API}/billing/reward-follow/x", headers=_auth("follower-2"))
        self.assertEqual(first.json()["added_tokens"], 40)
        self.assertEqual(second.json()["added_tokens"], 0)
        self.assertEqual(self.balance("follower-2"), 40)


class ExplainNormalisationTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_output_is_trimmed_and_filtered(self):
        from app.domain.linguistic import LLMService
        service = LLMService()
        raw = {"detailed_explanation": "  Giải thích  ", "examples": ["A", "", "B"]}
        with mock.patch.object(service, "_generate_json", mock.AsyncMock(return_value=raw)):
            result = await service.explain_more("fluency_coherence", "reason", "transcript")
        self.assertEqual(result, {"detailed_explanation": "Giải thích", "examples": ["A", "B"]})

    async def test_empty_explanation_is_treated_as_failure(self):
        from app.domain.linguistic import LLMService
        service = LLMService()
        with mock.patch.object(service, "_generate_json", mock.AsyncMock(return_value={"detailed_explanation": " "})):
            with self.assertRaises(ValueError):
                await service.explain_more("fluency_coherence", "reason", "transcript")


class PronunciationFormulaTests(unittest.TestCase):
    """Score_Pron = 0.6 × Accuracy + 0.2 × Fluency + 0.2 × Prosody, then the 0-100 → band table."""

    def test_weights_are_0_6_0_2_0_2(self):
        self.assertAlmostEqual(ScoringService.pronunciation_raw_score(100, 0, 0), 60.0)
        self.assertAlmostEqual(ScoringService.pronunciation_raw_score(0, 100, 0), 20.0)
        self.assertAlmostEqual(ScoringService.pronunciation_raw_score(0, 0, 100), 20.0)
        self.assertAlmostEqual(ScoringService.pronunciation_raw_score(50, 100, 0), 50.0)

    def test_band_comes_from_the_weighted_score(self):
        self.assertEqual(ScoringService.calculate_pronunciation_band(100, 100, 100), 9.0)
        self.assertEqual(ScoringService.calculate_pronunciation_band(50, 100, 0), 3.5)  # raw 50 → 3.5
        self.assertEqual(ScoringService.calculate_pronunciation_band(80, 100, 100), 8.5)  # raw 88 → 8.5

    def test_missing_input_gives_no_band_instead_of_a_guess(self):
        self.assertIsNone(ScoringService.pronunciation_raw_score(None, 80, 80))
        self.assertIsNone(ScoringService.calculate_pronunciation_band(80, None, 80))


class OverallBandTests(unittest.TestCase):
    def test_overall_is_the_average_of_all_four_criteria(self):
        # (6 + 6 + 6 + 3) / 4 = 5.25, which IELTS rounding turns into 5.5
        self.assertEqual(ScoringService.calculate_overall_band(BandScores(FC=6, LR=6, GRA=6, PRON=3)), 5.5)

    def test_criterion_without_evidence_is_left_out_not_counted_as_zero(self):
        self.assertEqual(ScoringService.calculate_overall_band(BandScores(FC=6, LR=6, GRA=6, PRON=None)), 6.0)


def _timed_transcription(confidence_per_word: float = 0.8) -> TranscriptionResponse:
    """Four back-to-back words over 4 s, with per-word probabilities and a segment logprob."""
    words = [
        {"word": w, "start": float(i), "end": float(i + 1), "probability": confidence_per_word}
        for i, w in enumerate(["I", "live", "in", "Quang"])
    ]
    segments = [{"start": 0.0, "end": 4.0, "avg_logprob": math.log(confidence_per_word)}]
    return TranscriptionResponse(
        transcript="I live in Quang.", confidence=confidence_per_word, duration=4.0,
        words=words, segments=segments, provider="openai", model="whisper-1", raw_response={},
    )


def _text_only_transcription() -> TranscriptionResponse:
    """What gpt-transcribe returns by default: text, no timestamps, no logprobs."""
    return TranscriptionResponse(
        transcript="I live in Quang.", confidence=0.0, duration=4.0,
        words=[], segments=[], provider="openai", model="gpt-transcribe",
        raw_response={"text": "I live in Quang."},
    )


class AcousticEvidenceTests(unittest.TestCase):
    def test_timed_transcription_gives_the_formula_inputs(self):
        ev = AcousticService.assess(_timed_transcription(0.8), 4.0)
        self.assertEqual(ev.accuracy_score, 80.0)  # ASR confidence × 100
        self.assertEqual(ev.fluency_score, 100.0)  # no pauses
        self.assertEqual(ev.prosody_score, 100.0)
        self.assertEqual(ev.pronunciation_score, 88.0)  # 0.6×80 + 0.2×100 + 0.2×100
        self.assertTrue(ev.raw_response["evidence_available"])

    def test_text_only_transcription_gives_no_inputs(self):
        ev = AcousticService.assess(_text_only_transcription(), 4.0)
        self.assertIsNone(ev.accuracy_score)
        self.assertIsNone(ev.fluency_score)
        self.assertIsNone(ev.pronunciation_score)
        self.assertFalse(ev.raw_response["evidence_available"])

    def test_word_colour_is_neutral_without_word_evidence(self):
        timed = AcousticService.assess(_timed_transcription(0.9), 4.0).words
        self.assertEqual(color_words(timed)[0]["color"], "green")
        untimed = [SimpleNamespace(word="I", accuracy_score=None, error_type=None, phonemes=[])]
        self.assertEqual(color_words(untimed)[0]["color"], "neutral")

    def test_mispronounced_phone_reports_what_was_heard(self):
        phone = SimpleNamespace(phoneme="AH0", accuracy_score=30.0, errortype="Mispronunciation", heard="IH")
        word = SimpleNamespace(word="a", accuracy_score=30.0, error_type="Mispronunciation", phonemes=[phone])
        self.assertEqual(color_words([word])[0]["phonemes"][0]["heard"], "IH")


class PronunciationPipelineTests(unittest.IsolatedAsyncioTestCase):
    """Runs the real assessment pipeline with only the external calls stubbed."""

    async def _run(self, transcription: TranscriptionResponse, pronunciation=None, llm_delay=0.0):
        service = AssessmentService(pronunciation=pronunciation or AcousticService())
        llm = {"FC": {"score": 6.0}, "LR": {"score": 6.0}, "GRA": {"score": 6.0}, "thought_process": "ok"}

        async def grade(*_):
            await asyncio.sleep(llm_delay)
            return llm

        with mock.patch.object(AudioPreprocessor, "prepare", mock.AsyncMock(return_value=(b"wav", 4.0, "wav"))), \
                mock.patch.object(service.whisper_service, "transcribe", mock.AsyncMock(return_value=transcription)), \
                mock.patch.object(service.gatekeeper_service, "check_relevance", mock.AsyncMock(return_value=(True, 90))), \
                mock.patch.object(service.llm_service, "analyze_comprehensive_stage2", grade):
            return await service.run_assessment_pipeline(
                audio_data=b"audio", audio_filename="clip.webm", question_text="Describe a park.",
                user_id="user-1", question_id=QUESTION_ID,
            )

    async def test_timed_answer_gets_estimated_band_before_calibration(self):
        result = await self._run(_timed_transcription(0.8))
        self.assertEqual(result.band_scores.pronunciation, 8.5)  # raw 88, flagged as estimate below
        self.assertEqual(result.overall_band, 6.5)
        self.assertEqual(result.speech_evidence["pronunciation_score"], 88.0)
        self.assertTrue(result.speech_evidence["diagnostic_only"])
        self.assertEqual(result.azure_pronunciation["accuracy_score"], 80.0)

    async def test_acoustic_evaluator_overlaps_llm_grading(self):
        class SlowEvaluator:
            def assess(self, transcription, duration, audio=None, reference_text=None):
                time.sleep(0.3)
                return AcousticService.assess(transcription, duration)

        started = time.perf_counter()
        result = await self._run(_timed_transcription(0.8), SlowEvaluator(), llm_delay=0.3)
        self.assertLess(time.perf_counter() - started, 0.5)
        self.assertEqual(result.speech_evidence["accuracy_score"], 80.0)

    async def test_text_only_answer_returns_no_pronunciation_band(self):
        result = await self._run(_text_only_transcription())
        self.assertIsNone(result.band_scores.pronunciation)
        self.assertEqual(result.overall_band, 6.0)  # average of FC, LR, GRA only
        self.assertIsNone(result.azure_pronunciation["accuracy_score"])


if __name__ == "__main__":
    unittest.main()
