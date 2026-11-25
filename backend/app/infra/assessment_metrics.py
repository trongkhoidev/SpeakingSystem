"""Telemetry collected for an assessment, including provider failures."""
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import Decimal
import logging
from contextlib import contextmanager
import time

from app.infra.config import settings


logger = logging.getLogger(__name__)


def stt_cost(seconds: float, provider: str) -> Decimal:
    if provider in {"local", "faster-whisper"}:
        return Decimal(0)
    rate = Decimal(str(settings.STT_PRICE_USD_PER_MINUTE))
    if rate * 60 > Decimal("0.30"):
        logger.warning("stt_hourly_cost_limit_exceeded", extra={"hourly_usd": float(rate * 60), "provider": provider})
    return (Decimal(str(seconds)) * rate / 60).quantize(Decimal("0.00000001"))


@dataclass
class AssessmentMetrics:
    provider: str | None = None
    model: str | None = None
    audio_seconds: float | None = None
    cost_usd: Decimal = Decimal(0)
    measures: dict = field(default_factory=dict)

    @contextmanager
    def stage(self, name):
        started = time.perf_counter()
        try:
            yield
        finally:
            self.measures[name] = round((time.perf_counter() - started) * 1000, 2)


current_metrics: ContextVar[AssessmentMetrics | None] = ContextVar("assessment_metrics", default=None)



def record_llm_usage(provider, model, input_tokens, output_tokens):
    if metrics := current_metrics.get():
        label = f"{provider}:{model}"
        entries = metrics.measures.setdefault("llm_usage", {})
        totals = entries.setdefault(label, {"input_tokens": 0, "output_tokens": 0})
        totals["input_tokens"] += input_tokens or 0
        totals["output_tokens"] += output_tokens or 0
        if rates := settings.LLM_PRICES_USD_PER_MTOKENS.get(label):
            cost = (input_tokens or 0) * Decimal(str(rates[0])) + (output_tokens or 0) * Decimal(str(rates[1]))
            metrics.cost_usd += (cost / 1_000_000).quantize(Decimal("0.00000001"))
