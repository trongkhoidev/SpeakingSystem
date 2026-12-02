"""Timeout, bounded retries and circuit state for calls to external services."""

import asyncio
import logging
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TypeVar

from fastapi import HTTPException

logger = logging.getLogger(__name__)
T = TypeVar("T")


class ProviderError(HTTPException):
    def __init__(self, status: int = 502, detail: str = "AI provider could not process the request.", retry_after: int | None = None):
        super().__init__(status, detail, {"Retry-After": str(retry_after)} if retry_after else None)


@dataclass
class Circuit:
    slots: asyncio.Semaphore
    failures: deque[float] = field(default_factory=deque)
    reopen_at: float = 0
    probing: bool = False


class ResilientCall:
    def __init__(self, concurrency: int, queue_timeout: float, *, cooldown: float = 30):
        self.concurrency = concurrency
        self.queue_timeout = queue_timeout
        self.cooldown = cooldown
        self.circuits: dict[str, Circuit] = {}

    def degraded(self, provider: str) -> bool:
        circuit = self.circuits.get(provider)
        return bool(circuit and circuit.reopen_at)

    async def run(self, provider: str, operation: Callable[[], Awaitable[T]], *, timeout: float, retries: int = 2) -> T:
        circuit = self.circuits.setdefault(provider, Circuit(asyncio.Semaphore(self.concurrency)))
        if circuit.reopen_at > time.monotonic() or circuit.probing:
            raise ProviderError(503, "AI provider is temporarily unavailable.", int(self.cooldown) or 1)
        try:
            await asyncio.wait_for(circuit.slots.acquire(), timeout=self.queue_timeout)
        except TimeoutError:
            raise ProviderError(429, "Provider queue is full. Please try again.", 1) from None
        probe = False
        try:
            now = time.monotonic()
            if circuit.reopen_at:
                if circuit.reopen_at > now or circuit.probing:
                    raise ProviderError(503, "AI provider is temporarily unavailable.", int(self.cooldown) or 1)
                circuit.probing = probe = True
            deadline = now + timeout
            for attempt in range(retries + 1):
                try:
                    async with asyncio.timeout_at(asyncio.get_running_loop().time() + max(0, deadline - time.monotonic())):
                        value = await operation()
                    if probe:
                        circuit.failures.clear()
                        circuit.reopen_at = 0
                    return value
                except ProviderError:
                    raise
                except Exception as error:
                    status = getattr(error, "status_code", None) or getattr(error, "code", None)
                    timed_out = isinstance(error, TimeoutError) or type(error).__name__ in {"APITimeoutError", "ReadTimeout", "ConnectTimeout"}
                    # Exhausted credit also arrives as 429 but never recovers by retrying.
                    quota = status == 402 or bool({getattr(error, "code", None), getattr(error, "type", None)}
                                                  & {"insufficient_quota", "credit_balance_exhausted"})
                    temporary = not quota and (timed_out or status == 429 or isinstance(status, int) and 500 <= status <= 599)
                    now = time.monotonic()
                    circuit.failures.append(now)
                    while circuit.failures and circuit.failures[0] < now - 60:
                        circuit.failures.popleft()
                    if probe or quota or len(circuit.failures) >= 5:
                        circuit.reopen_at = now + self.cooldown
                        logger.warning("provider_circuit_open", extra={"provider": provider})
                    logger.warning("provider_call_failed", extra={"provider": provider, "error_type": type(error).__name__, "upstream_status": status, "attempt": attempt + 1})
                    if timed_out and now >= deadline:
                        raise ProviderError(504, "AI processing timed out. Please retry.", 1) from None
                    if circuit.reopen_at and (temporary or quota):
                        raise ProviderError(503, "AI provider is temporarily unavailable.", int(self.cooldown) or 1) from None
                    if not temporary or attempt == retries:
                        code = 504 if timed_out else 503 if temporary else 502
                        raise ProviderError(code, retry_after=1 if temporary else None) from None
                    await asyncio.sleep(min(max(0, deadline - now), 0.25 * 2 ** attempt + random.uniform(0, 0.15)))
        finally:
            if probe:
                circuit.probing = False
            circuit.slots.release()


from app.infra.config import settings

external_call = ResilientCall(settings.PROVIDER_CONCURRENCY, settings.PROVIDER_QUEUE_TIMEOUT_SECONDS)
