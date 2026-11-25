"""Assessment orchestration service — runs the full AI pipeline."""

import asyncio
import logging
import json
import uuid
from fastapi import HTTPException
from app.models.assessment import IELTSAssessmentResult, BandScores
from app.services.transcription import create_transcriber
from app.services.acoustic_service import AcousticService
from app.services.llm_service import LLMService
from app.resilience import ProviderError
from app.services.scoring_service import ScoringService
from app.services.gatekeeper_service import GatekeeperService
from app.services.audio_preprocessor import AudioPreprocessor
from app.services.blob_service import BlobService
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.services.dashboard_service import DashboardService
from app.models.sqlalchemy_models import PracticeSession
from app.models.sqlalchemy_models import PracticeAnswer, TestAnswer, TestSession
from uuid import UUID

logger = logging.getLogger(__name__)

# Audio validation constants (from requirements edge cases)
MIN_AUDIO_DURATION_SECONDS = 1.0
MAX_AUDIO_DURATION_SECONDS = 600.0  # 10 minutes


class AssessmentService:
    def __init__(self):
        self.whisper_service = create_transcriber()
        self.llm_service = LLMService()
        self.scoring_service = ScoringService()
        self.gatekeeper_service = GatekeeperService()
        self.blob_service = BlobService()

    async def run_assessment_pipeline(
        self,
        audio_data: bytes,
        audio_filename: str,
        question_text: str,
        user_id: str,
        question_id: str,
        session_id: str | None = None,
        custom_question_id: str | None = None,
        db: Session | None = None
    ) -> IELTSAssessmentResult:
        """Runs the full AI pipeline and optionally persists to DB."""
        
        # 0. Audio validation (M12)
        duration = await AudioPreprocessor.get_audio_duration(audio_data)
        if duration < MIN_AUDIO_DURATION_SECONDS:
            raise HTTPException(status_code=400, detail="Recording too short. Please record at least 1 second.")
        if duration > MAX_AUDIO_DURATION_SECONDS:
            raise HTTPException(status_code=400, detail="Recording too long. Maximum is 10 minutes.")

        # 1. Preprocess audio to 16kHz WAV
        processed_audio = AudioPreprocessor.process_to_wav(audio_data)

        # 2. Transcription (needed by all subsequent stages)
        transcription_result = await self.whisper_service.transcribe(
            audio_data=processed_audio,
            audio_filename="recording.wav",
            language="en",
            context=question_text,
        )
        transcript = transcription_result.transcript
        
        if not transcript or len(transcript.strip()) < 5:
            raise HTTPException(status_code=400, detail="No speech detected. Please try again with clearer audio.")

        # 3. Stage 0: Gatekeeper (Sequential to save cost)
        is_relevant, relevance_score = await self.gatekeeper_service.check_relevance(
            question_text, transcript
        )
        
        # If not relevant, we stop early to save costs (Azure + LLM Stage 2).
        if not is_relevant:
            # Return early with a mock/empty result for the expensive parts
            return IELTSAssessmentResult(
                question_id=UUID(question_id),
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
                band_scores=BandScores(FC=0, LR=0, GRA=0, PRON=0),
                overall_band=0.0,
                color_coded_transcript=[],
                thought_process="Nội dung không liên quan đến câu hỏi.",
                upgrader={
                    "vocabulary": [],
                    "improved_sample_answer": "N/A"
                },
                audio_url=None
            )

        # 4. Low-cost diagnostics from the normalized transcription response.
        # This deliberately does not claim phoneme-level pronunciation accuracy.
        speech_evidence = AcousticService.assess(transcription_result, duration)

        # 5. Stage 2: LLM analysis (needs Azure brief for context)
        acoustic_brief = {
            "clarity_proxy": speech_evidence.accuracy_score,
            "fluency_proxy": speech_evidence.fluency_score,
            "prosody_proxy": speech_evidence.prosody_score,
            "diagnostic_only": True,
        }
        
        logger.info("Starting LLM Stage 2 Analysis...")
        feedback_json = await self.llm_service.analyze_comprehensive_stage2(
            question_text, transcript, acoustic_brief
        )
        logger.info(f"LLM Stage 2 Analysis Complete. Keys returned: {list(feedback_json.keys())}")
        
        # 5. Scoring
        logger.info("Calculating final band scores...")
        pron_band = self.scoring_service.calculate_pronunciation_band(
            speech_evidence.accuracy_score,
            speech_evidence.fluency_score,
            speech_evidence.prosody_score,
        )
        
        try:
            fc_score, lr_score, gra_score = (
                float(feedback_json[criterion]["score"]) for criterion in ("FC", "LR", "GRA")
            )
            if not all(0 <= score <= 9 for score in (fc_score, lr_score, gra_score)):
                raise ValueError("Scores out of range")
        except (KeyError, TypeError, ValueError):
            raise ProviderError(502, "AI provider returned invalid scores.") from None

        if pron_band is not None:  # None = no timing/confidence evidence; never invent a band
            pron_band = max(1.0, min(9.0, pron_band))
        
        band_scores = BandScores(
            FC=fc_score,
            LR=lr_score,
            GRA=gra_score,
            PRON=pron_band
        )
        
        overall_band = self.scoring_service.calculate_overall_band(band_scores)
        logger.info(f"Final Overall Band: {overall_band}")

        # 6. Color-coded transcript tokens
        colored_tokens = self._generate_color_coded_transcript(speech_evidence.words)

        # 7. Persistence and Audio Upload
        audio_url = None
        if db:
            # Generate a unique name for the audio file
            audio_name = f"{user_id}/{uuid.uuid4()}.wav"
            uploaded_name = self.blob_service.upload_audio(processed_audio, audio_name)
            # The DB keeps the blob name; the response carries a playable signed URL.
            audio_url = self.blob_service.get_signed_url(uploaded_name) if uploaded_name else None
            
            is_custom = custom_question_id is not None
            
            # Check if this is a Test Session or Practice Session
            is_test_session = db.query(TestSession).filter(TestSession.id == session_id).first() is not None
            
            if is_test_session:
                answer = TestAnswer(
                    test_session_id=session_id,
                    question_id=question_id,
                    student_transcript=transcript,
                    audio_blob_url=uploaded_name,
                    azure_result=json.dumps(speech_evidence.raw_response),
                    llm_result=json.dumps(feedback_json),
                    accuracy_score=speech_evidence.accuracy_score,
                    fluency_score=speech_evidence.fluency_score,
                    completeness_score=speech_evidence.completeness_score,
                    prosody_score=speech_evidence.prosody_score,
                    fc_band=band_scores.fluency_coherence,
                    lr_band=band_scores.lexical_resource,
                    gra_band=band_scores.grammatical_accuracy,
                    pronunciation_band=band_scores.pronunciation,
                    overall_band=overall_band,
                    word_details=json.dumps(colored_tokens)
                )
            else:
                answer = PracticeAnswer(
                    session_id=session_id,
                    question_id=None if is_custom else question_id,
                    custom_question_id=custom_question_id,
                    student_transcript=transcript,
                    audio_blob_url=uploaded_name,
                    duration_seconds=duration,
                    azure_result=json.dumps(speech_evidence.raw_response),
                    llm_result=json.dumps(feedback_json),
                    accuracy_score=speech_evidence.accuracy_score,
                    fluency_score=speech_evidence.fluency_score,
                    completeness_score=speech_evidence.completeness_score,
                    prosody_score=speech_evidence.prosody_score,
                    fc_band=band_scores.fluency_coherence,
                    lr_band=band_scores.lexical_resource,
                    gra_band=band_scores.grammatical_accuracy,
                    pronunciation_band=band_scores.pronunciation,
                    overall_band=overall_band,
                    word_details=json.dumps(colored_tokens)
                )
            db.add(answer)
            db.flush()
            if not is_test_session:
                average = db.query(func.avg(PracticeAnswer.overall_band)).join(PracticeSession).filter(
                    PracticeSession.user_id == user_id,
                ).scalar()
                DashboardService.record_progress(db, user_id, self.scoring_service._round_ielts(float(average)))
            db.commit()
            db.refresh(answer)

        return IELTSAssessmentResult(
            question_id=UUID(question_id),
            user_id=user_id,
            student_transcript=transcript,
            is_relevant=is_relevant,
            relevance_score=relevance_score,
            azure_pronunciation={
                "accuracy_score": speech_evidence.accuracy_score,
                "fluency_score": speech_evidence.fluency_score,
                "prosody_score": speech_evidence.prosody_score,
                "pronunciation_score": speech_evidence.pronunciation_score,
                "completeness_score": speech_evidence.completeness_score,
                "provider": "openai_transcription_diagnostic",
                "diagnostic_only": True,
                "raw_data": speech_evidence.raw_response,
            },
            feedback_json=feedback_json,
            band_scores=band_scores,
            overall_band=overall_band,
            color_coded_transcript=colored_tokens,
            thought_process=feedback_json.get("thought_process"),
            content_errors=feedback_json.get("content_errors"),
            upgrader=feedback_json.get("upgrader"),
            audio_url=audio_url
        )

    def _generate_color_coded_transcript(self, word_details: list) -> list:
        """Generate color-coded word tokens per design (Green ≥80 / Amber ≥60 / Red <60)."""
        colored_tokens = []
        for wd in word_details:
            score = wd.accuracy_score
            if score is None:  # no evidence for this word: do not colour it as an error
                color = "neutral"
            else:
                color = "green" if score >= 80 else "amber" if score >= 60 else "red"
            colored_tokens.append({
                "word": wd.word,
                "color": color,
                "accuracy_score": score,
                "error_type": wd.error_type,
                "phonemes": [
                    {
                        "phoneme": ph.phoneme, 
                        "accuracy_score": ph.accuracy_score, 
                        "error_type": ph.errortype
                    } 
                    for ph in wd.phonemes
                ]
            })
        return colored_tokens
