"""D1 assessment pipeline. Remote calls are delegated to integration ports."""
import asyncio
import logging
import uuid
from contextlib import suppress
from functools import cached_property
from uuid import UUID

from fastapi import HTTPException

from app.domain.assessment_contracts import BandScores, IELTSAssessmentResult
from app.domain.feedback import color_words
from app.domain.gatekeeper import GatekeeperService
from app.domain.linguistic import LLMService
from app.domain.scoring import ScoringService
from app.infra.assessment_metrics import AssessmentMetrics, current_metrics, stt_cost
from app.infra.config import settings
from app.infra.observability import request_id
from app.integrations.audio import AudioPreprocessor
from app.integrations.pronunciation import DiagnosticEvaluator, PronunciationEvaluator, create_evaluator
from app.integrations.storage import BlobService
from app.integrations.stt import create_transcriber
from app.integrations.stt.contracts import Transcriber
from app.resilience import ProviderError

logger = logging.getLogger(__name__)


class AssessmentService:
    def __init__(self, transcriber: Transcriber | None = None, pronunciation: PronunciationEvaluator | None = None):
        self._transcriber = transcriber
        self.pronunciation = pronunciation or create_evaluator()
        self.llm_service = LLMService()
        self.scoring_service = ScoringService()
        self.gatekeeper_service = GatekeeperService()
        self.blob_service = BlobService()

    @cached_property
    def whisper_service(self) -> Transcriber:
        return self._transcriber or create_transcriber()

    async def run_assessment_pipeline(
        self, audio_data: bytes, audio_filename: str, question_text: str, user_id: str,
        question_id: str, *, persist_audio: bool = False,
    ) -> IELTSAssessmentResult:
        metrics = current_metrics.get() or AssessmentMetrics()
        try:
            question_uuid = UUID(question_id)
        except ValueError:
            raise HTTPException(400, "Invalid question id.") from None

        with metrics.stage("transcode"):
            processed, duration, format_name = await AudioPreprocessor.prepare(audio_data)
        metrics.audio_seconds = duration
        metrics.measures["audio_format"] = format_name

        try:
            transcriber = self.whisper_service
        except ValueError:
            raise ProviderError(503, "Speech-to-text is not configured.", 1) from None
        provider = getattr(transcriber, "provider", None)
        model = getattr(transcriber, "model", getattr(transcriber, "model_name", None))
        metrics.provider = provider if isinstance(provider, str) else settings.TRANSCRIPTION_PROVIDER
        metrics.model = model if isinstance(model, str) else None
        try:
            with metrics.stage("stt"):
                async with asyncio.timeout(settings.OPENAI_TRANSCRIPTION_TIMEOUT_SECONDS):
                    transcription = await transcriber.transcribe(processed, "recording.wav", "en", question_text)
        except TimeoutError:
            raise ProviderError(504, "Speech-to-text timed out. Please retry.", 1) from None

        metrics.provider = transcription.provider
        metrics.model = transcription.model
        metrics.cost_usd += stt_cost(duration, transcription.provider)
        transcript = transcription.transcript
        metrics.measures["transcript_length"] = len(transcript)
        if len(transcript.strip()) < 5:
            raise HTTPException(400, "No speech detected. Please try again with clearer audio.")

        with metrics.stage("relevance"):
            is_relevant, relevance_score = await self.gatekeeper_service.check_relevance(question_text, transcript)
        metrics.measures.update(is_relevant=is_relevant, relevance_score=relevance_score)
        if not is_relevant:
            return IELTSAssessmentResult(
                question_id=question_uuid,
                user_id=user_id,
                student_transcript=transcript,
                is_relevant=False,
                relevance_score=relevance_score,
                azure_pronunciation={},
                feedback_json={
                    "FC": {"score": 0.0, "reasoning": "Câu trả lời không liên quan đến chủ đề.", "solution": "Hãy tập trung vào từ khóa của câu hỏi.", "signposting_found": []},
                    "LR": {"score": 0.0, "reasoning": "N/A", "solution": "N/A", "suggested_collocations": [], "idioms_to_use": []},
                    "GRA": {"score": 0.0, "reasoning": "N/A", "solution": "N/A", "errors": []},
                    "upgrader": {
                        "target_band": 0.0,
                        "topic_vocabulary": [],
                        "collocations": [],
                        "idioms": [],
                        "improved_sample_answer": "N/A"
                    },
                    "overall_advice": "Câu trả lời của bạn lạc đề. Hãy thử lại và bám sát câu hỏi hơn.",
                    "thought_process": "Nội dung không liên quan đến câu hỏi."
                },
                band_scores=BandScores(FC=0, LR=0, GRA=0, PRON=None),
                overall_band=0.0,
                color_coded_transcript=[],
                thought_process="Nội dung không liên quan đến câu hỏi.",
                upgrader={
                    "vocabulary": [],
                    "improved_sample_answer": "N/A"
                },
                audio_url=None,
                request_id=request_id.get(), provider=metrics.provider, model=metrics.model
            )

        async def assess_pronunciation():
            with metrics.stage("pronunciation"):
                if isinstance(self.pronunciation, DiagnosticEvaluator):
                    return self.pronunciation.assess(transcription, duration, audio=processed)
                return await asyncio.to_thread(self.pronunciation.assess, transcription, duration, audio=processed)

        # CPU-bound GOP overlaps the network-bound LLM call instead of adding to it.
        pronunciation = asyncio.create_task(assess_pronunciation())
        pronunciation.add_done_callback(lambda task: task.cancelled() or task.exception())
        answer_id = uuid.uuid4()
        name = f"{uuid.uuid4().hex}/{answer_id}.wav"
        upload = asyncio.create_task(self.blob_service.store(processed, name)) if persist_audio else None
        try:
            with metrics.stage("llm"):
                async with asyncio.timeout(settings.LLM_TIMEOUT_SECONDS):
                    feedback = await self.llm_service.analyze_comprehensive_stage2(question_text, transcript)
            score_values = [float(feedback[criterion]["score"]) for criterion in ("FC", "LR", "GRA")]
            if not all(0 <= score <= 9 for score in score_values):
                raise ValueError("Scores out of range")
        except BaseException as error:
            pronunciation.cancel()
            if upload:
                async def discard_upload():
                    with suppress(Exception):
                        await upload
                        await self.blob_service.delete(name)
                cleanup = asyncio.create_task(discard_upload())
                cleanup.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
            if isinstance(error, TimeoutError):
                raise ProviderError(504, "Linguistic assessment timed out. Please retry.", 1) from None
            if isinstance(error, (KeyError, TypeError, ValueError)):
                raise ProviderError(502, "AI provider returned invalid feedback.") from None
            raise

        diagnostic = await pronunciation
        calibrated = diagnostic.raw_response.get("calibrated", False)
        # Band is shown even before calibration passes; `diagnostic_only` tells the UI it is an estimate.
        pronunciation_band = self.scoring_service.calculate_pronunciation_band(
            diagnostic.accuracy_score, diagnostic.fluency_score, diagnostic.prosody_score,
        )
        scores = BandScores(FC=score_values[0], LR=score_values[1], GRA=score_values[2], PRON=pronunciation_band)
        uploaded = None
        if upload:
            with metrics.stage("blob_wait"):
                uploaded = await upload
        evidence = {
            "accuracy_score": diagnostic.accuracy_score,
            "fluency_score": diagnostic.fluency_score,
            "prosody_score": diagnostic.prosody_score,
            "completeness_score": diagnostic.completeness_score,
            "pronunciation_score": diagnostic.pronunciation_score,
            "provider": transcription.provider,
            "model": transcription.model,
            "diagnostic_only": not calibrated,
            "raw_data": diagnostic.raw_response,
        }
        result = IELTSAssessmentResult(
            id=answer_id if persist_audio else None, question_id=question_uuid, user_id=user_id,
            student_transcript=transcript, is_relevant=True, relevance_score=relevance_score,
            azure_pronunciation=evidence, speech_evidence=evidence, feedback_json=feedback,
            band_scores=scores, overall_band=self.scoring_service.calculate_overall_band(scores),
            color_coded_transcript=color_words(diagnostic.words), thought_process=feedback.get("thought_process"),
            content_errors=feedback.get("content_errors"), upgrader=feedback.get("upgrader"),
            audio_status=("stored" if uploaded else "pending") if persist_audio else None,
            audio_url=self.blob_service.get_signed_url(uploaded) if uploaded else None,
            request_id=request_id.get(), provider=metrics.provider, model=metrics.model,
        )
        if persist_audio:
            result._audio = (name, None if uploaded else processed)
        return result
