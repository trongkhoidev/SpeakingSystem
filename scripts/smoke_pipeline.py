"""Run an offline audio check, or explicitly opt in to paid provider smoke testing."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.domain.assessment import AssessmentService
from app.infra.assessment_metrics import AssessmentMetrics, current_metrics
from app.integrations.audio import AudioPreprocessor
from app.integrations.stt.local import LocalWhisperService


async def smoke(args):
    data = args.audio.read_bytes()
    if not args.live and not args.local_transcript:
        normalised, duration, format_name = await AudioPreprocessor.prepare(data)
        print(json.dumps({"mode": "offline", "seconds": duration, "input_format": format_name, "wav_bytes": len(normalised)}))
        return
    if args.transcript_only or args.local_transcript:
        normalised, _, _ = await AudioPreprocessor.prepare(data)
        transcriber = LocalWhisperService() if args.local_transcript else AssessmentService().whisper_service
        result = await transcriber.transcribe(normalised, context=args.question)
        print(json.dumps({"audio": args.audio.name, "hypothesis": result.transcript}, ensure_ascii=False))
        return
    metrics = AssessmentMetrics()
    token = current_metrics.set(metrics)
    try:
        result = await AssessmentService().run_assessment_pipeline(data, args.audio.name, args.question, "smoke", str(uuid4()))
        print(result.model_dump_json(indent=2))
        print(json.dumps({"latency_ms": metrics.measures, "cost_usd": float(metrics.cost_usd)}))
    finally:
        current_metrics.reset(token)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("--question", default="Describe a trip to a place you enjoyed.")
    parser.add_argument("--live", action="store_true", help="Enable configured external AI providers and charges")
    parser.add_argument("--local-transcript", action="store_true", help="Use already-cached faster-whisper weights without network")
    parser.add_argument("--transcript-only", action="store_true", help="Write one golden hypothesis JSONL row with --live")
    asyncio.run(smoke(parser.parse_args()))
