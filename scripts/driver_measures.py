"""Read scenario measures from the repository's authoritative Drivers."""
from pathlib import Path
import re

DRIVERS = Path(__file__).resolve().parents[1] / "ARCHITECTURE_DRIVERS.md"


def scenario(key):
    match = re.search(rf"^#### Kịch bản {re.escape(key)}:.*?\n(.*?)(?=^#### |^---|\Z)",
                      DRIVERS.read_text(), re.M | re.S)
    if not match:
        raise ValueError(f"Scenario {key} is missing in {DRIVERS.name}")
    return match[1]


def measure(key):
    return next(line.split("**Response Measure:**", 1)[1].strip()
                for line in scenario(key).splitlines() if "**Response Measure:**" in line)


def numbers(key):
    return [float(value) for value in re.findall(r"\d+(?:\.\d+)?", measure(key))]


def peak_concurrency():
    stimulus = next(line for line in scenario("QA-02.2").splitlines() if "**Stimulus:**" in line)
    return int(re.search(r"(\d+) yêu cầu", stimulus)[1])


def standard_audio_seconds():
    stimulus = next(line for line in scenario("QA-02.1").splitlines() if "**Stimulus:**" in line)
    return int(re.search(r"(\d+) giây", stimulus)[1])
