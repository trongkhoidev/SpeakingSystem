"""QA scenarios with local audio, SQLite and injected external adapters."""
import asyncio
from contextlib import ExitStack
from datetime import timedelta
from decimal import Decimal
import io
import json
import logging
from pathlib import Path
import sys
import time
from urllib.parse import parse_qs, urlparse
from unittest import IsolatedAsyncioTestCase, TestCase, mock
import wave

import httpx

from main import app
from app.domain import health, maintenance, submissions
from app.domain.assessment_contracts import TranscriptWord
from app.domain.feedback import color_words
from app.domain.linguistic import LinguisticFeedback
from app.domain.wallet import TokenService
from app.infra.assessment_metrics import stt_cost
from app.infra.config import settings
from app.infra.db.models import (
    AssessmentAudit, CustomQuestion, PracticeAnswer, PracticeSession, TestSession as ExamSession,
    TokenReservation, TokenTransaction,
)
from app.infra.db.repositories.assessments import utc_now
from app.infra.observability import RedactSecrets
from app.integrations.audio import AudioPreprocessor
from app.integrations.llm import PROVIDERS, generate_json
from app.integrations.pronunciation import DiagnosticEvaluator
from app.integrations.storage import BlobService
from app.integrations.stt.contracts import TranscriptionResponse
from app.resilience import ProviderError, ResilientCall
try:
    from test_core_flows import API, DBTestCase, QUESTION_ID, _auth
except ModuleNotFoundError:
    from tests.test_core_flows import API, DBTestCase, QUESTION_ID, _auth


FIXTURE = Path(__file__).parent / "fixtures" / "ielts_sample_en.wav"
FEEDBACK = {
    criterion: {"score": 6, "reasoning": "Dẫn chứng.", "solution": "Practice."}
    for criterion in ("FC", "LR", "GRA")
}


def example_transcription():
    return TranscriptionResponse(
        transcript="I visited Da Nang last summer.", confidence=0, duration=2,
        words=[], provider="openai", model="gpt-transcribe", raw_response={},
    )


def wav_bytes(seconds=2):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as file:
        file.setparams((1, 2, 16_000, 0, "NONE", "not compressed"))
        file.writeframes(b"\x00\x00" * (seconds * 16_000))
    return stream.getvalue()


class AssessmentScenarios(DBTestCase):
    def fake_pipeline(self, *, relevant=True, blocked=False):
        service = submissions.assessment_service
        stack = ExitStack()
        self.addCleanup(stack.close)
        stt = mock.AsyncMock(return_value=example_transcription())
        if blocked:
            async def hang(*args):
                await asyncio.Event().wait()
            stt.side_effect = hang
        stack.enter_context(mock.patch.object(service, "whisper_service", mock.Mock(transcribe=stt)))
        gate = mock.AsyncMock(return_value=(relevant, 91 if relevant else 4))
        stack.enter_context(mock.patch.object(service.gatekeeper_service, "check_relevance", gate))
        llm = mock.AsyncMock(return_value=FEEDBACK)
        stack.enter_context(mock.patch.object(service.llm_service, "analyze_comprehensive_stage2", llm))
        self.llm = llm
        stack.enter_context(mock.patch.object(service.blob_service, "store", mock.AsyncMock(return_value=None)))
        stack.enter_context(mock.patch.object(service.blob_service, "delete", mock.AsyncMock()))
        return stt

    def submit(self, user="learner", data=None, key=None, **fields):
        headers = _auth(user)
        if key:
            headers.update({"Idempotency-Key": key, "X-Request-ID": "trace-example"})
        return self.client.post(
            f"{API}/speech/assess", headers=headers,
            data={"question_id": QUESTION_ID, "question_text": "Describe a park.", **fields},
            files={"audio_file": ("recording.wav", wav_bytes() if data is None else data, "audio/wav")},
        )

    def test_replay_uses_one_provider_call_one_answer_and_one_charge(self):
        self.add_user("learner", balance=100)
        stt = self.fake_pipeline()
        first = self.submit(key="one-recording")
        second = self.submit(key="one-recording")
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.json(), first.json())
        self.assertEqual(self.submit(key="one-recording").json(), first.json())
        self.assertEqual(first.headers["X-Request-ID"], "trace-example")
        self.assertEqual(first.json()["audio_status"], "pending")
        self.assertEqual(first.json()["color_coded_transcript"][0]["color"], "neutral")
        self.assertEqual(first.json()["color_coded_transcript"][0]["phonemes"], [])
        stt.assert_awaited_once()
        self.llm.assert_awaited_once()
        self.assertEqual(self.balance("learner"), 90)
        ledger = self.client.get(f"{API}/billing/transactions", headers=_auth("learner")).json()["transactions"]
        self.assertEqual([(tx["amount"], tx["balance_after"]) for tx in ledger if tx["kind"] == "commit"], [(-10, 90)])
        with self.db() as db:
            answer = db.query(PracticeAnswer).one()
            audit = db.query(AssessmentAudit).one()
            self.assertEqual(answer.request_id, audit.request_id)
            self.assertEqual(answer.provider, "openai")
            self.assertEqual(answer.audio_status, "pending")
            self.assertTrue(answer.audio_pending_data)
            self.assertEqual(json.loads(answer.speech_evidence)["raw_data"], json.loads(answer.azure_result))
            self.assertEqual(db.query(TokenTransaction).filter_by(kind="commit").count(), 1)
            self.assertEqual(db.query(TokenReservation).one().status, "committed")
        self.assertEqual(self.submit(key="one-recording", data=wav_bytes(3)).status_code, 409)

    def test_owned_practice_can_reopen_saved_feedback_and_neutral_evidence(self):
        self.add_user("learner", balance=100)
        self.fake_pipeline()
        with self.db() as db:
            session = PracticeSession(user_id="learner", title="My practice")
            db.add(session)
            db.flush()
            question = CustomQuestion(
                user_id="learner", session_id=session.id, part=1, question_text="Describe a park.",
            )
            db.add(question)
            db.flush()
            session_id, question_id = session.id, question.id
            db.commit()
        response = self.submit(key="persisted-question", custom_question_id=question_id, question_id=question_id)
        self.assertEqual(response.status_code, 200, response.text)
        saved = self.client.get(f"{API}/practice/sessions/{session_id}/questions", headers=_auth("learner")).json()[0]
        self.assertEqual(saved["feedback"], response.json()["feedback_json"])
        self.assertEqual(saved["assessment"]["color_coded_transcript"][0]["color"], "neutral")
        self.assertEqual(saved["assessment"]["id"], response.json()["id"])

    def test_timeout_releases_hold_and_does_not_persist_answer(self):
        self.add_user("learner", balance=100)
        stt = self.fake_pipeline(blocked=True)
        with mock.patch.object(settings, "OPENAI_TRANSCRIPTION_TIMEOUT_SECONDS", 0.015):
            response = self.submit(key="hanging-stt")
        self.assertEqual(response.status_code, 504)
        stt.assert_awaited_once()
        self.assertEqual(self.balance("learner"), 100)
        self.assertEqual(self.count(PracticeAnswer), 0)
        self.assertEqual(self.count(PracticeSession), 0)
        with self.db() as db:
            self.assertEqual(db.query(TokenReservation).one().status, "released")
            self.assertEqual(db.query(AssessmentAudit).one().outcome, "http_504")

    def test_llm_and_whole_request_timeout_are_504_and_release_tokens(self):
        self.add_user("learner", balance=100)
        self.fake_pipeline()

        async def hang(*args):
            await asyncio.Event().wait()

        self.llm.side_effect = hang
        for index, setting in enumerate(("LLM_TIMEOUT_SECONDS", "ASSESSMENT_TIMEOUT_SECONDS")):
            with self.subTest(setting=setting), \
                 mock.patch.object(settings, setting, 0.03), \
                 mock.patch.object(AudioPreprocessor, "prepare", mock.AsyncMock(return_value=(b"wav", 2, "wav"))):
                response = self.submit(key=f"linguistic-timeout-{index}")
                self.assertEqual(response.status_code, 504, response.text)
        self.assertEqual(self.balance("learner"), 100)
        self.assertEqual(self.count(PracticeAnswer), 0)
        with self.db() as db:
            self.assertEqual({hold.status for hold in db.query(TokenReservation)}, {"released"})

    def test_off_topic_skips_llm_and_releases_credit_by_default(self):
        self.add_user("learner", balance=100)
        stt = self.fake_pipeline(relevant=False)
        first = self.submit(key="off-topic")
        self.assertEqual(first.status_code, 200, first.text)
        self.assertFalse(first.json()["is_relevant"])
        self.assertEqual(self.submit(key="off-topic").json(), first.json())
        stt.assert_awaited_once()
        self.llm.assert_not_awaited()
        self.assertEqual(self.balance("learner"), 100)
        self.assertEqual(self.count(PracticeAnswer), 0)
        with self.db() as db:
            self.assertEqual(db.query(TokenReservation).one().status, "released")

    def test_daily_cost_log_and_admin_totals(self):
        self.add_user("learner", balance=100)
        self.add_user("staff", role="admin")
        self.fake_pipeline()
        with mock.patch.object(settings, "DAILY_COST_ALERT_USD", 0.0001), \
             self.assertLogs("app.domain.submissions", "WARNING") as entries:
            self.assertEqual(self.submit(key="costing").status_code, 200)
            result = self.client.get(f"{API}/admin/assessments/cost", headers=_auth("staff"))
        self.assertAlmostEqual(result.json()["cost_usd"], 0.00015)
        self.assertEqual(entries.records[0].msg, "assessment_daily_cost_alert")
        audit = self.client.get(f"{API}/admin/assessments/audit/trace-example", headers=_auth("staff"))
        self.assertEqual(audit.json()["assessments"][0]["outcome"], "success")

    def test_storage_failure_retains_result_and_can_retry(self):
        self.add_user("learner", balance=100)
        self.fake_pipeline()
        result = self.submit(key="pending-audio").json()
        self.assertEqual(result["audio_status"], "pending")
        storage = mock.Mock(store=mock.AsyncMock(return_value="uploaded"))
        with mock.patch.object(maintenance, "SessionLocal", self.db):
            self.assertTrue(asyncio.run(maintenance.retry_audio_upload(False, result["id"], storage)))
        remaining = self.submit(key="pending-audio").json()
        self.assertEqual(remaining["audio_status"], "stored")
        with self.db() as db:
            self.assertIsNone(db.query(PracticeAnswer).one().audio_pending_data)

    def test_insufficient_tokens_create_no_session_ledger_rows_or_provider_calls(self):
        self.add_user("learner", balance=2)
        old_count = self.count(TokenTransaction)
        stt = self.fake_pipeline()
        response = self.client.post(f"{API}/test/start", headers=_auth("learner"), json={})
        self.assertEqual(response.status_code, 402)
        stt.assert_not_called()
        self.assertEqual(self.count(ExamSession), 0)
        self.assertEqual(self.count(TokenReservation), 0)
        self.assertEqual(self.count(TokenTransaction), old_count)

    def test_token_hold_expires_and_frees_available_balance(self):
        self.add_user("learner", balance=10)
        with self.db() as db:
            from app.infra.db.models import User
            user = db.get(User, "learner")
            hold = TokenService.reserve(db, user, ref_type="practice")
            hold.expires_at = utc_now() - timedelta(seconds=1)
            db.commit()
            next_hold = TokenService.reserve(db, user, ref_type="practice")
            self.assertEqual(hold.status, "released")
            self.assertEqual(next_hold.status, "open")
            self.assertEqual(self.balance("learner"), 10)

    def test_assessment_queue_times_out_before_creating_a_hold(self):
        self.add_user("learner", balance=100)
        stt = self.fake_pipeline()
        with mock.patch.object(submissions, "assessment_slots", asyncio.Semaphore(0)), \
             mock.patch.object(settings, "ASSESSMENT_QUEUE_TIMEOUT_SECONDS", 0.02):
            response = self.submit(key="waiting")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)
        self.assertEqual(self.count(TokenReservation), 0)
        stt.assert_not_awaited()

    def test_transient_database_failure_retries_keeping_single_result(self):
        from app.infra.db.repositories import DatabaseError
        self.add_user("learner", balance=100)
        stt = self.fake_pipeline()
        finish = submissions._finish
        attempts = 0

        def fail_once(*args):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise DatabaseError("update", None, OSError("08006"), connection_invalidated=True)
            return finish(*args)

        with mock.patch.object(submissions, "_finish", side_effect=fail_once):
            first = self.submit(key="recovered-assessment")
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(attempts, 2)
        stt.assert_awaited_once()
        self.assertEqual(self.count(PracticeAnswer), 1)
        self.assertEqual(self.balance("learner"), 90)

    def test_cross_account_reads_and_writes_share_the_missing_response(self):
        self.add_user("learner", balance=100)
        self.add_user("other", balance=100)
        with self.db() as db:
            practice = PracticeSession(user_id="learner")
            exam = ExamSession(user_id="learner")
            db.add_all([practice, exam])
            db.flush()
            answer = PracticeAnswer(session_id=practice.id, audio_blob_url="blob.wav")
            db.add(answer)
            db.flush()
            practice_id, exam_id, answer_id = practice.id, exam.id, answer.id
            db.commit()
        for route, existing in [
            ("audio/{}", answer_id),
            ("practice/sessions/{}/questions", practice_id),
            ("test/{}/report", exam_id),
        ]:
            with self.subTest(route=route):
                forbidden = self.client.get(f"{API}/" + route.format(existing), headers=_auth("other"))
                missing = self.client.get(f"{API}/" + route.format(QUESTION_ID), headers=_auth("other"))
                self.assertEqual(forbidden.status_code, 404)
                self.assertEqual(forbidden.json(), missing.json())

    def test_ingest_rejects_spoofed_and_damaged_files_before_ai(self):
        self.add_user("learner", balance=100)
        stt = self.fake_pipeline()
        for data, expected in [(b"not-wav", 415), (b"RIFF" + b"\x00" * 4 + b"WAVE", 400)]:
            started = time.perf_counter()
            self.assertEqual(self.submit(data=data).status_code, expected)
            self.assertLess(time.perf_counter() - started, 0.2)
        stt.assert_not_awaited()
        self.assertEqual(self.balance("learner"), 100)


class AdapterScenarios(IsolatedAsyncioTestCase):
    async def test_retry_then_success_and_circuit_half_open(self):
        class RateLimit(Exception):
            status_code = 429

        resilience = ResilientCall(1, 1, cooldown=0.01)
        operation = mock.AsyncMock(side_effect=[RateLimit(), "ok"])
        self.assertEqual(await resilience.run("fake", operation, timeout=2), "ok")
        self.assertEqual(operation.await_count, 2)
        bad = mock.AsyncMock(side_effect=RateLimit)
        for _ in range(4):
            with self.assertRaises(ProviderError):
                await resilience.run("fake", bad, timeout=2, retries=0)
        self.assertTrue(resilience.degraded("fake"))
        with self.assertRaises(ProviderError) as error:
            await resilience.run("fake", operation, timeout=2, retries=0)
        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("Retry-After", error.exception.headers)
        await asyncio.sleep(0.015)
        good = mock.AsyncMock(return_value="ready")
        self.assertEqual(await resilience.run("fake", good, timeout=2), "ready")
        self.assertFalse(resilience.degraded("fake"))

    async def test_exhausted_credit_opens_circuit_without_retry_and_degrades_readiness(self):
        class NoCredit(Exception):
            status_code = 429
            code = "credit_balance_exhausted"

        resilience = ResilientCall(1, 1)
        operation = mock.AsyncMock(side_effect=NoCredit)
        with self.assertRaises(ProviderError) as error:
            await resilience.run("openai", operation, timeout=2)
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(operation.await_count, 1)
        self.assertTrue(resilience.degraded("openai"))
        with mock.patch.object(health, "external_call", resilience), \
                mock.patch.object(health, "probe_database"), \
                mock.patch.object(settings, "TRANSCRIPTION_PROVIDER", "openai"), \
                mock.patch.object(settings, "OPENAI_API_KEY", "fake"):
            self.assertEqual((await health.readiness(True))["status"], "degraded")

    async def test_all_llm_adapters_share_schema_and_retry_invalid_json_once(self):
        for name in PROVIDERS:
            with self.subTest(provider=name):
                adapter = mock.Mock(api_key="fake", model=f"fake-{name}")
                adapter.generate = mock.AsyncMock(side_effect=['{"FC":{"score":12}}', json.dumps(FEEDBACK)])
                with mock.patch.dict(PROVIDERS, {name: lambda: adapter}), mock.patch.object(settings, "LLM_PROVIDERS", name):
                    value = await generate_json("grade", LinguisticFeedback)
                self.assertEqual(value, FEEDBACK)
                self.assertEqual(adapter.generate.await_count, 2)

    async def test_invalid_schema_falls_back_or_returns_502(self):
        bad = mock.Mock(api_key="fake", generate=mock.AsyncMock(return_value='{}'))
        good = mock.Mock(api_key="fake", generate=mock.AsyncMock(return_value=json.dumps(FEEDBACK)))
        with mock.patch.dict(PROVIDERS, {"groq": lambda: bad, "openai": lambda: good}):
            with mock.patch.object(settings, "LLM_PROVIDERS", "groq,openai"):
                self.assertEqual(await generate_json("grade", LinguisticFeedback), FEEDBACK)
            with mock.patch.object(settings, "LLM_PROVIDERS", "groq"):
                with self.assertRaises(ProviderError) as error:
                    await generate_json("grade", LinguisticFeedback)
        self.assertEqual(error.exception.status_code, 502)
        self.assertEqual(bad.generate.await_count, 4)

    async def test_health_during_actual_transcoding(self):
        real_subprocess = asyncio.create_subprocess_exec
        converting = asyncio.Event()

        async def slow_ffmpeg(program, *args, **kwargs):
            if program == "ffmpeg":
                converting.set()
                return await real_subprocess(
                    sys.executable, "-c", "import os,sys,time; time.sleep(.25); os.execvp(sys.argv[1], sys.argv[1:])",
                    program, *args, **kwargs,
                )
            return await real_subprocess(program, *args, **kwargs)

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with mock.patch("asyncio.create_subprocess_exec", side_effect=slow_ffmpeg):
                work = asyncio.create_task(AudioPreprocessor.prepare(FIXTURE.read_bytes()))
                await asyncio.wait_for(converting.wait(), 2)
                started = time.perf_counter()
                response = await client.get("/health")
                elapsed = time.perf_counter() - started
                self.assertFalse(work.done())
                audio, duration, _ = await work
        self.assertEqual(response.status_code, 200)
        self.assertLess(elapsed, 0.2)
        self.assertGreater(duration, 1)
        with wave.open(io.BytesIO(audio)) as wav:
            self.assertEqual((wav.getnchannels(), wav.getframerate()), (1, 16000))

    async def test_liveness_independent_of_failed_readiness(self):
        app.state.migration_ok = True
        try:
            with mock.patch.object(health, "probe_database", side_effect=OSError):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                    self.assertEqual((await client.get("/ready")).status_code, 503)
                    self.assertEqual((await client.get("/health")).status_code, 200)
        finally:
            app.state.migration_ok = False


class ContractsAndLogging(TestCase):
    def test_stt_cost_matches_drivers(self):
        self.assertEqual(stt_cost(3600, "openai"), Decimal("0.27"))
        self.assertEqual(stt_cost(3600, "faster-whisper"), Decimal(0))
        with mock.patch.object(settings, "STT_PRICE_USD_PER_MINUTE", 0.006), \
             self.assertLogs("app.infra.assessment_metrics", "WARNING") as logs:
            self.assertEqual(stt_cost(3600, "openai"), Decimal("0.36"))
        self.assertEqual(logs.records[0].msg, "stt_hourly_cost_limit_exceeded")

    def test_diagnostic_contract_has_neutral_words_and_no_phonemes(self):
        evidence = DiagnosticEvaluator().assess(example_transcription(), 2)
        words = [TranscriptWord.model_validate(item) for item in color_words(evidence.words)]
        self.assertTrue(evidence.raw_response["diagnostic_only"])
        self.assertTrue(all(word.accuracy_score is None and word.color == "neutral" and word.note for word in words))
        self.assertTrue(all(not word.phonemes for word in words))

    def test_sas_is_read_only_and_expires_in_ten_minutes(self):
        credential = "DefaultEndpointsProtocol=https;AccountName=devtest;AccountKey=" + "YQ=="
        with mock.patch.object(settings, "AZURE_STORAGE_CONNECTION_STRING", credential):
            url = BlobService().get_signed_url("dev/fixture.wav")
        parsed = parse_qs(urlparse(url).query)
        self.assertEqual(parsed["sp"], ["r"])
        from datetime import datetime, timezone
        expiry = datetime.fromisoformat(parsed["se"][0].replace("Z", "+00:00"))
        self.assertTrue(590 <= (expiry - datetime.now(timezone.utc)).total_seconds() <= 600)

    def test_log_filter_redacts_tokens_connection_strings_and_password(self):
        examples = ["sk-123ABC", "Bearer JWT-123", "gsk_123XYZ", "AIza123XYZ", "bare-local-password",
                    "mssql+pyodbc://dev:other@db/database", "Password=encoded123"]
        with mock.patch.object(settings, "DB_PASSWORD", examples[4]):
            record = logging.LogRecord("qa", logging.ERROR, __file__, 1, "%s", (" ".join(examples),), None)
            self.assertTrue(RedactSecrets().filter(record))
        for value in examples:
            self.assertNotIn(value, record.getMessage())

    def test_structured_log_contains_request_id(self):
        from fastapi.testclient import TestClient
        target = logging.getLogger("app.infra.observability")
        with self.assertLogs(target, "INFO") as logs:
            target.handlers[0].addFilter(RedactSecrets())
            response = TestClient(app).get("/health", headers={"X-Request-ID": "qa-correlation"})
        self.assertEqual(response.headers["X-Request-ID"], "qa-correlation")
        self.assertEqual(logs.records[0].request_id, "qa-correlation")
