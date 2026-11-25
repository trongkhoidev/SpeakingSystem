"""Linguistic evaluation prompts and response contract."""

from typing import Any, Dict
from pydantic import BaseModel, ConfigDict, Field
from app.integrations.llm import generate_json


class CriterionFeedback(BaseModel):
    model_config = ConfigDict(extra="allow")

    score: float = Field(ge=0, le=9, allow_inf_nan=False)
    reasoning: str = Field(min_length=1)
    solution: str = Field(min_length=1)


class LinguisticFeedback(BaseModel):
    model_config = ConfigDict(extra="allow")

    FC: CriterionFeedback
    LR: CriterionFeedback
    GRA: CriterionFeedback
    thought_process: str | None = None
    content_errors: str | None = None
    overall_advice: str | None = None
    upgrader: dict | None = None


class LLMService:
    async def analyze_comprehensive_stage2(
        self,
        question: str,
        transcript: str,
        azure_brief: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Stage 2: Comprehensive IELTS Assessment."""

        # IELTS Knowledge Base (Detailed Band Descriptors)
        band_descriptors_detailed = """
        IELTS SPEAKING BAND DESCRIPTORS (Summary):
        - Fluency & Coherence (FC):
          9: Speaks fluently with only rare repetition; content is fully developed.
          7: Speaks at length without effort; uses range of connectives/markers.
          5: Maintains flow but uses repetition/self-correction; over-uses certain markers.
        - Lexical Resource (LR):
          9: Uses vocabulary with full flexibility and precision; idiomatic.
          7: Uses less common and idiomatic vocabulary; shows some style/collocation.
          5: Manages to talk about familiar topics; limited range for unfamiliar ones.
        - Grammatical Range & Accuracy (GRA):
          9: Uses full range of structures naturally and appropriately; rare errors.
          7: Uses a range of complex structures; frequently error-free.
          5: Produces basic sentence forms with reasonable accuracy; limited range.
        """

        prompt = f"""
        System: You are a STRICT and UNBIASED Senior IELTS Examiner. Your goal is to provide a transparent, accurate, and professional assessment.
        DO NOT default to Band 5.0. If the student performs poorly, give 4.0 or lower. If they perform exceptionally, give 8.0+.

        {band_descriptors_detailed}

        Evaluation Strategy:
        1. BE RIGOROUS: Analyze every word. Identify pauses, repetitions, and filler words.
        2. CONTENT MATTERS: Check if the answer actually makes sense and addresses the question. Point out semantic errors (sai lệch ngữ nghĩa) or logical gaps.
        3. TRANSPARENCY: In the "reasoning" fields (VIETNAMESE), you MUST mention specific criteria from the band descriptors above to justify the score.
        4. FEEDBACK DEPTH: Explain EXACTLY why the user is at their current band. E.g., "Bạn đạt 5.0 vì lặp từ 'think' 4 lần và không dùng được câu phức nào."
        5. UPGRADER: Provide an "improved_sample_answer" that is approximately 1.5 bands higher. The sample answer must be natural and demonstrate high-level collocations.

        LANGUAGE RULES:
        - Evaluation fields ("thought_process", "reasoning", "content_errors"): Use VIETNAMESE.
        - Suggestion/Instruction fields ("solution", "overall_advice", "usage"): Use ENGLISH.
        - Sample Answer field ("improved_sample_answer"): Use ENGLISH.
        - Dictionary fields ("meaning"): Use VIETNAMESE.

        Task: Grade this transcript: "{transcript}" for question: "{question}".

        Output JSON ONLY:
        {{
            "thought_process": "Phân tích tổng quan về phong độ, lỗi nội dung và tiềm năng (Tiếng Việt).",
            "content_errors": "Chỉ ra các lỗi sai về mặt nội dung, logic hoặc dùng sai từ làm lệch ngữ nghĩa (Tiếng Việt).",
            "FC": {{
                "score": <float>,
                "reasoning": "Dẫn chứng cụ thể từ bài nói so với band descriptors (Tiếng Việt).",
                "solution": "Specific techniques to improve fluency (English)."
            }},
            "LR": {{
                "score": <float>,
                "reasoning": "Phân tích độ rộng và độ chính xác của từ vựng (Tiếng Việt).",
                "solution": "Key vocabulary areas to focus on (English)."
            }},
            "GRA": {{
                "score": <float>,
                "reasoning": "Phân tích cấu trúc câu và lỗi sai (Tiếng Việt).",
                "solution": "Grammar structures to master for the next level (English)."
            }},
            "upgrader": {{
                "target_band": <float>,
                "topic_vocabulary": [{{ "phrase": "English Phrase", "meaning": "Nghĩa tiếng Việt", "usage": "English usage example" }}],
                "collocations": [{{ "phrase": "English Collocation", "meaning": "Nghĩa tiếng Việt" }}],
                "idioms": [{{ "phrase": "English Idiom", "meaning": "Nghĩa tiếng Việt" }}],
                "improved_sample_answer": "A high-level professional response (English)."
            }},
            "overall_advice": "Clear roadmap for the student (English)"
        }}
        """

        return await self._generate_json(prompt, LinguisticFeedback)

    async def explain_more(self, criterion: str, original_reasoning: str, transcript: str) -> Dict[str, Any]:
        """Explain one criterion's score in depth: Vietnamese explanation, English examples."""
        prompt = f"""
        You are a strict IELTS Speaking examiner. A learner's answer was graded for the criterion "{criterion}" with this reasoning:
        "{original_reasoning}"

        Learner transcript:
        "{transcript}"

        Explain in depth WHY this score was given, quoting the transcript where possible, and what the learner must change to reach the next band.
        Output JSON ONLY with exactly these keys:
        {{
            "detailed_explanation": "Giải thích chi tiết bằng tiếng Việt, dẫn chứng cụ thể từ bài nói.",
            "examples": ["2-3 short English sentences the learner could use instead"]
        }}
        """
        raw = await self._generate_json(prompt)
        explanation = str(raw.get("detailed_explanation") or "").strip()
        if not explanation:
            raise ValueError("Model returned an empty explanation")
        examples = [str(e).strip() for e in (raw.get("examples") or []) if str(e).strip()]
        return {"detailed_explanation": explanation, "examples": examples[:5]}

    async def _generate_json(self, prompt: str, schema=None) -> dict:
        return await generate_json(prompt, schema)
