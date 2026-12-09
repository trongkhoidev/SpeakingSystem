"""Exercise the real ASGI routes with generated audio and fake external adapters."""
import argparse
import asyncio
from collections import Counter
from contextlib import ExitStack, contextmanager
import io
import json
import math
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
import time
from unittest import mock
import wave

from driver_measures import numbers, peak_concurrency, standard_audio_seconds

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import httpx
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from main import app
from app.domain import submissions
from app.domain.security import create_access_token
from app.domain.wallet import TokenService
from app.infra.config import settings
from app.infra.db import Base, get_db
from app.infra.db.models import AssessmentAudit, User
from app.infra.observability import configure_logging
from app.integrations.stt.contracts import TranscriptionResponse

FEEDBACK = {name: {"score": 6, "reasoning": "Ví dụ.", "solution": "Practice."} for name in ("FC", "LR", "GRA")}


def percentile(values, percent):
    if not values:
        return None
    return round(sorted(values)[math.ceil(len(values) * percent / 100) - 1], 3)


def audio(seconds):
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x00" * (seconds * 16000))
    return data.getvalue()


@contextmanager
def local_database(sql_server):
    if sql_server:
        from tests.test_sqlserver_integration import SQLServerIntegration

        SQLServerIntegration.setUpClass()
        try:
            yield SQLServerIntegration.engine
        finally:
            SQLServerIntegration.doClassCleanups()
        return

    with TemporaryDirectory(prefix="lexilearn-load-") as directory:
        engine = create_engine(f"sqlite:///{directory}/load.db", connect_args={"timeout": 20})

        @event.listens_for(engine, "connect")
        def sqlite_options(connection, _):
            connection.execute("PRAGMA journal_mode=WAL")

        Base.metadata.create_all(engine)
        try:
            yield engine
        finally:
            engine.dispose()


async def run(args, database):
    session = sessionmaker(bind=database, autoflush=False)
    groups = [("normal", 1, args.normal_samples), ("peak", args.concurrent, args.concurrent)]
    users = {f"{group}-{i}" for group, _, count in groups for i in range(count)}
    with session() as db:
        rows = [User(id=user, email=f"{user}@test.invalid") for user in sorted(users)]
        db.add_all(rows)
        db.flush()
        for user in rows:
            TokenService.lock_wallet(db, user)
        db.commit()

    def fake_db():
        with session() as db:
            yield db

    async def stt(*_, **__):
        await asyncio.sleep(args.stt_delay)
        return TranscriptionResponse(
            transcript="I went to Da Nang and explored the coastline last summer.",
            confidence=0, duration=args.audio_seconds, words=[], provider="fake", model="load-test", raw_response={},
        )

    async def embedding(*_):
        await asyncio.sleep(args.embedding_delay)
        return True, 91

    async def score(*_):
        await asyncio.sleep(args.llm_delay)
        return FEEDBACK

    data = audio(args.audio_seconds)
    service = submissions.assessment_service
    app.dependency_overrides[get_db] = fake_db
    try:
        with ExitStack() as patches:
            patches.enter_context(mock.patch.object(settings, "JWT_SECRET", "offline-load-test-only"))
            patches.enter_context(mock.patch.object(service, "whisper_service", mock.Mock(transcribe=stt)))
            patches.enter_context(mock.patch.object(service.gatekeeper_service, "check_relevance", embedding))
            patches.enter_context(mock.patch.object(service.llm_service, "analyze_comprehensive_stage2", score))
            patches.enter_context(mock.patch.object(service.blob_service, "store", mock.AsyncMock(return_value="fake-audio.wav")))
            patches.enter_context(mock.patch.object(service.blob_service, "get_signed_url", return_value=None))
            patches.enter_context(mock.patch.object(service.blob_service, "delete", mock.AsyncMock()))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local.example") as client:
                async def submit(user):
                    headers = {"Authorization": f"Bearer {create_access_token({'sub': user})}",
                               "Idempotency-Key": user, "X-Request-ID": user}
                    start = time.perf_counter()
                    response = await client.post(
                        "/api/v1/speech/assess", headers=headers,
                        data={"question_id": "3f1c1f2e-0000-4000-8000-000000000001", "question_text": "Describe a trip."},
                        files={"audio_file": ("answer.wav", data, "audio/wav")},
                    )
                    return response.status_code, time.perf_counter() - start

                results = {}
                for name, parallel, count in groups:
                    workloads = []
                    for offset in range(0, count, parallel):
                        workloads.extend(await asyncio.gather(*(
                            submit(f"{name}-{i}") for i in range(offset, min(count, offset + parallel))
                        )))
                    with session() as db:
                        timings = [json.loads(row.latency_ms) for row in db.query(AssessmentAudit).filter(
                            AssessmentAudit.request_id.like(f"{name}-%"),
                        )]
                    durations = [value for status, value in workloads if status == 200]
                    errors = len(workloads) - len(durations)
                    stt_times = [row["stt"] / 1000 for row in timings if "stt" in row]
                    results[name] = {
                        "requests": count, "concurrency": parallel, "audio_seconds": args.audio_seconds,
                        "status_codes": dict(Counter(code for code, _ in workloads)),
                        "error_rate_pct": round(errors * 100 / count, 3),
                        "stt_p50_s": percentile(stt_times, 50), "stt_p95_s": percentile(stt_times, 95),
                        "e2e_p50_s": percentile(durations, 50), "e2e_p95_s": percentile(durations, 95),
                    }
                return results
    finally:
        app.dependency_overrides.pop(get_db, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concurrent", type=int, default=peak_concurrency())
    parser.add_argument("--normal-samples", type=int, default=10)
    parser.add_argument("--audio-seconds", type=int, default=standard_audio_seconds())
    parser.add_argument("--stt-delay", type=float, default=0.10)
    parser.add_argument("--embedding-delay", type=float, default=0.03)
    parser.add_argument("--llm-delay", type=float, default=0.15)
    parser.add_argument("--sql-server", action="store_true", help="Use a temporary database in local SQL Server")
    args = parser.parse_args()
    if min(args.concurrent, args.normal_samples, args.audio_seconds) <= 0 or args.audio_seconds > 600:
        parser.error("Counts must be positive and audio duration must be in [1, 600]")
    configure_logging()
    with local_database(args.sql_server) as database:
        report = asyncio.run(run(args, database))
    normal, peak = numbers("QA-02.1"), numbers("QA-02.2")
    report["normal"]["thresholds"] = {"stt_p95_s": normal[1], "e2e_p95_s": normal[3]}
    report["peak"]["thresholds"] = {"error_rate_pct": 100 - peak[0], "stt_p95_s": peak[2], "e2e_p95_s": peak[4]}
    for group in ("normal", "peak"):
        row = report[group]
        row["passes_measures"] = row["error_rate_pct"] == 0 and all(
            row[key] is not None and row[key] <= limit for key, limit in row["thresholds"].items()
        )
    report["backend_peak_rss_mib"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == "darwin" else 2**10), 2)
    report["fake_provider_delay_s"] = {"stt": args.stt_delay, "embedding": args.embedding_delay, "llm": args.llm_delay}
    report["database"] = "local SQL Server" if args.sql_server else "temporary SQLite"
    print(json.dumps(report, indent=2))
    return 0 if all(report[group]["passes_measures"] for group in ("normal", "peak")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
