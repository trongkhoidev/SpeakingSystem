"""Validate uploads before normalizing them with isolated FFmpeg subprocesses."""

import asyncio
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

from fastapi import HTTPException

from app.infra.config import settings

MIN_AUDIO_SECONDS = 1
MAX_AUDIO_SECONDS = 600


def _format_for(data: bytes) -> str:
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "matroska"
    if data.startswith(b"OggS"):
        return "ogg"
    if data[4:8] == b"ftyp":
        return "mov"
    raise HTTPException(415, "Unsupported audio format. Upload WebM, WAV, MP4, or Ogg.")


async def _run(program: str, *args: str, timeout: float) -> bytes:
    process = await asyncio.create_subprocess_exec(
        program, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout)
    except (TimeoutError, asyncio.CancelledError):
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        await process.communicate()
        raise
    if process.returncode:
        raise HTTPException(400, "Invalid or damaged audio file.")
    return output


def _duration_guard(duration: float) -> None:
    if not MIN_AUDIO_SECONDS <= duration <= MAX_AUDIO_SECONDS:
        raise HTTPException(400, "Audio must be between 1 and 600 seconds.")


async def _probe(path: str, format_name: str) -> float:
    args = ("-v", "error", "-protocol_whitelist", "file,pipe", "-f", format_name, "-select_streams", "a:0")
    raw = await _run(
        "ffprobe", *args, "-show_entries", "format=format_name,duration:stream=codec_type,duration",
        "-of", "json", path, timeout=settings.FFPROBE_TIMEOUT_SECONDS,
    )
    info = json.loads(raw)
    if not info.get("streams"):
        raise HTTPException(400, "The recording contains no audio stream.")
    for duration in (info["streams"][0].get("duration"), info.get("format", {}).get("duration")):
        if duration and duration != "N/A":
            return float(duration)

    # Browser MediaRecorder WebM may omit the duration header.
    raw = await _run(
        "ffprobe", *args, "-read_intervals", "%+601", "-show_entries", "packet=pts_time,duration_time",
        "-of", "csv=p=0", path, timeout=settings.FFPROBE_TIMEOUT_SECONDS,
    )
    ends = []
    first = None
    for line in raw.decode().splitlines():
        columns = line.split(",")
        if len(columns) >= 2 and columns[0] not in {"N/A", ""}:
            start = float(columns[0])
            first = start if first is None else min(first, start)
            ends.append(start + (float(columns[1]) if columns[1] not in {"N/A", ""} else 0))
    return max(ends) - first if ends else 0


class IngestGuard:
    identify = staticmethod(_format_for)

    @staticmethod
    async def inspect(path: str, format_name: str) -> float:
        duration = await _probe(path, format_name)
        _duration_guard(duration)
        return duration


class AudioPreprocessor:
    @staticmethod
    async def get_audio_duration(audio_data: bytes) -> float:
        return (await AudioPreprocessor.prepare(audio_data, transcode=False))[1]

    @staticmethod
    async def prepare(audio_data: bytes, *, transcode: bool = True) -> tuple[bytes, float, str]:
        format_name = IngestGuard.identify(audio_data)
        with TemporaryDirectory(prefix="lexilearn-audio-") as directory:
            source = Path(directory) / "input"
            await asyncio.to_thread(source.write_bytes, audio_data)
            try:
                duration = await IngestGuard.inspect(str(source), format_name)
                if not transcode:
                    return b"", duration, format_name
                pcm = await _run(
                    "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
                    "-f", format_name, "-i", str(source), "-map", "0:a:0", "-ac", "1", "-ar", "16000",
                    "-af", "highpass=f=60", "-t", "601", "-f", "s16le", "pipe:1",
                    timeout=settings.FFMPEG_TIMEOUT_SECONDS,
                )
                actual_duration = len(pcm) / 32000
                _duration_guard(actual_duration)
            except TimeoutError:
                raise HTTPException(400, "Audio validation or conversion timed out.") from None
            except (ValueError, KeyError):
                raise HTTPException(400, "Invalid or damaged audio file.") from None

        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(pcm)
        return output.getvalue(), actual_duration, format_name
