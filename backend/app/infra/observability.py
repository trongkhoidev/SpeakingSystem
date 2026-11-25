"""Request-scoped correlation identifier shared by audit and telemetry."""
from contextvars import ContextVar

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
