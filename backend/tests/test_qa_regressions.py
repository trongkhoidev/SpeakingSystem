"""Regression coverage through HTTP and the configured provider boundary."""
import unittest
from unittest import mock

from fastapi import HTTPException

try:
    from test_core_flows import API, DBTestCase, _auth
except ModuleNotFoundError:
    from tests.test_core_flows import API, DBTestCase, _auth
from app.infra.config import settings
from app.integrations.stt.contracts import TranscriptionResponse
from app.infra.db.models import PracticeAnswer, PracticeSession, TestSession
from app.api import speech_routes, test_routes
from app.domain.gatekeeper import GatekeeperService


class AssessmentFailures(DBTestCase):
    def test_provider_failure_never_records_or_charges(self):
        self.add_user("provider-failure", balance=100)
        service = speech_routes.assessment_service
        transcript = TranscriptionResponse(transcript="I often go to the park.", confidence=0, duration=2, words=[], provider="fake", model="fake", raw_response={})
        with mock.patch.object(service.whisper_service, "transcribe", mock.AsyncMock(return_value=transcript)), \
             mock.patch.object(service.gatekeeper_service, "check_relevance", mock.AsyncMock(return_value=(True, 90))), \
             mock.patch("app.domain.assessment.AudioPreprocessor.prepare", mock.AsyncMock(return_value=(b"wav", 2, "wav"))), \
             mock.patch.object(service.blob_service, "store", mock.AsyncMock(return_value=None)), \
             mock.patch.object(service.blob_service, "delete", mock.AsyncMock()), \
             mock.patch.object(service.llm_service, "_generate_json", mock.AsyncMock(side_effect=HTTPException(502))):
            response = self.assess_request(_auth("provider-failure"))
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.balance("provider-failure"), 100)
        self.assertEqual(self.count(PracticeSession), 0)
        self.assertEqual(self.count(PracticeAnswer), 0)

    def test_start_rolls_back_if_debit_fails(self):
        self.add_user("failed-start", balance=100)
        with mock.patch.object(test_routes.TestService, "get_test_questions", return_value=[]), \
             mock.patch.object(test_routes.TokenService, "commit_reservation", side_effect=HTTPException(402)):
            response = self.client.post(f"{API}/test/start", headers=_auth("failed-start"), json={})
        self.assertEqual(response.status_code, 402)
        self.assertEqual(self.count(TestSession), 0)
        self.assertEqual(self.balance("failed-start"), 100)


class ProviderConfiguration(unittest.IsolatedAsyncioTestCase):
    async def test_embedding_failure_stops_assessment(self):
        service = GatekeeperService()
        with mock.patch.object(settings, "GEMINI_API_KEY", None), \
             mock.patch.object(settings, "OPENAI_API_KEY", None), \
             mock.patch.object(service, "client", None, create=True):
            with self.assertRaises(HTTPException) as error:
                await service.check_relevance("Describe a park.", "I often go to the park.")
        self.assertEqual(error.exception.status_code, 503)

    async def test_gatekeeper_asks_llm_only_in_the_ambiguous_band(self):
        import math
        from app.domain import gatekeeper

        class Fixed:
            def __init__(self, similarity):
                self.vectors = [[1.0, 0.0], [similarity, math.sqrt(1 - similarity ** 2)]]

            async def embed(self, texts):
                return self.vectors

        for similarity, verdict, expected, asked in (
            (0.80, None, True, False),
            (0.40, None, False, False),
            (0.58, {"is_relevant": False}, False, True),
            (0.58, {"is_relevant": True}, True, True),
        ):
            llm = mock.AsyncMock(return_value=verdict)
            with mock.patch.object(gatekeeper, "generate_json", llm):
                relevant, score = await GatekeeperService(Fixed(similarity)).check_relevance(
                    "What are your future plans?", "The climate weather leads to global warming.")
            self.assertEqual((relevant, score), (expected, int(similarity * 100)))
            self.assertEqual(llm.await_count, int(asked))

    def test_groq_default_is_current_configured_model(self):
        self.assertEqual(type(settings).model_fields["LLM_MODEL_GROQ"].default, "openai/gpt-oss-120b")
