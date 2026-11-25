"""Fit pronunciation parameters on speechocean762 train and evaluate on test."""
import argparse
import asyncio
import json
import subprocess
import sys
import tarfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np
from scipy.optimize import least_squares, nnls
from scipy.special import expit

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.integrations.pronunciation import DiagnosticEvaluator, create_evaluator
from app.integrations.pronunciation.evaluator import GopEvaluator, match_reference
from app.integrations.pronunciation.fluency import DEFAULTS, weighted
from app.integrations.stt.local import LocalWhisperService

DATA_URL = "https://www.openslr.org/resources/101/speechocean762.tar.gz"
CONFIG = BACKEND / "app/integrations/pronunciation/calibration.json"
DOC = BACKEND.parent / "docs/pronunciation-scoring.md"
FEATURES = ("fluency", "prosody")
TARGET = {"accuracy": "accuracy", "fluency": "fluency", "prosody": "prosodic", "total": "total"}


def corpus(directory):
    directory.mkdir(parents=True, exist_ok=True)
    root = directory / "speechocean762"
    if not (root / "resource/scores.json").exists():
        archive = directory / "speechocean762.tar.gz"
        if not archive.exists():
            temporary = archive.with_suffix(".part")
            urlretrieve(DATA_URL, temporary)
            temporary.replace(archive)
        with tarfile.open(archive) as source:
            source.extractall(directory, filter="data")
    return root


async def collect(root, split, evaluator, recognizer, limit):
    labels = json.loads((root / "resource/scores.json").read_text())
    entries = [line.split(maxsplit=1) for line in (root / split / "wav.scp").read_text().splitlines()]
    if limit:
        indices = np.random.default_rng(762).choice(len(entries), min(limit, len(entries)), replace=False)
        entries = [entries[index] for index in sorted(indices)]
    results = []
    for index, (key, filename) in enumerate(entries, 1):
        audio = (root / filename).read_bytes()
        gold = labels[key]
        transcription = await recognizer.transcribe(audio)
        estimate = await asyncio.to_thread(evaluator.assess, transcription, transcription.duration, audio, gold["text"])
        legacy = DiagnosticEvaluator.assess(transcription, transcription.duration)
        raw = estimate.raw_response
        ref = [word["text"] for word in gold["words"]]
        alignment = match_reference(legacy.words, ref)
        by_word = {entry["index"]: entry["phonemes"] for entry in raw["gop"]}
        words = []
        for expected, observed in alignment.items():
            word = gold["words"][expected]
            predicted = by_word.get(observed, [])
            phones = []
            if [p["phoneme"] for p in predicted] == [p.rstrip("012") for p in word["phones"]]:
                phones = [(p["gop"], label) for p, label in zip(predicted, word["phones-accuracy"])]
            words.append(dict(phones=phones, margins=[p["gop"] for p in predicted],
                              accuracy=word["accuracy"], stress=word["stress"],
                              predicted_stress=raw["word_stress"].get(observed),
                              baseline=legacy.words[observed].accuracy_score))
        results.append(dict(words=words, model=raw["phoneme_model"],
                            margins=[p["gop"] for item in raw["gop"] for p in item["phonemes"]],
                            targets={key: gold[value] for key, value in TARGET.items()},
                            components={name: raw[f"{name}_features"].get("scores", {}) for name in FEATURES},
                            baseline=dict(accuracy=legacy.accuracy_score, fluency=legacy.fluency_score,
                                          prosody=legacy.prosody_score, total=legacy.pronunciation_score)))
        if index % 25 == 0 or index == len(entries):
            print(f"{split}: {index}/{len(entries)}", flush=True)
    return results


def fit(train):
    config = dict(DEFAULTS)
    pairs = [pair for row in train for word in row["words"] for pair in word["phones"]]
    if not pairs:
        raise ValueError("Training data contains no matched canonical phoneme scores")
    margin, gold = np.array(pairs).T
    slope, offset = least_squares(lambda ab: expit(margin * ab[0] + ab[1]) - gold / 2,
                                  config["gop_sigmoid"], bounds=([0, -np.inf], [np.inf, np.inf])).x
    config["gop_sigmoid"] = [float(slope), float(offset)]
    scores = 100 * expit(margin * slope + offset)
    positive = gold == 0
    if positive.any():
        order = np.argsort(scores)
        ordered_scores = scores[order]
        # A strict threshold can only include or exclude a group of tied scores together.
        cuts = np.r_[np.flatnonzero(np.diff(ordered_scores) > 0) + 1, len(scores)]
        true_positives = np.cumsum(positive[order])[cuts - 1]
        best = cuts[np.argmax(2 * true_positives / (positive.sum() + cuts))]
        config["phone_error"] = float(np.nextafter(ordered_scores[best - 1], np.inf))
    for name in FEATURES:
        keys = list(config[f"{name}_weights"])
        rows = [row for row in train if all(row["components"][name].get(k) is not None for k in keys)]
        if rows:
            data = [[row["components"][name][k] for k in keys] for row in rows]
            coefficients, _ = nnls(data, [row["targets"][name] * 10 for row in rows])
            if coefficients.sum():
                config[f"{name}_weights"] = dict(zip(keys, (coefficients / coefficients.sum()).tolist()))
    return config


def evaluate(test, config):
    predicted, baseline = defaultdict(list), defaultdict(list)
    slope, offset = config["gop_sigmoid"]

    def score(margins):
        return float(np.mean(100 * expit(slope * np.asarray(margins) + offset))) if margins else None

    for row in test:
        for word in row["words"]:
            predicted["phone"].extend((score([margin]), label) for margin, label in word["phones"])
            predicted["word_accuracy"].append((score(word["margins"]), word["accuracy"]))
            predicted["word_stress"].append((word["predicted_stress"], word["stress"]))
            baseline["word_accuracy"].append((word["baseline"], word["accuracy"]))
        sentence = {"accuracy": score(row["margins"])}
        for name in FEATURES:
            sentence[name] = weighted(row["components"][name], config[f"{name}_weights"])
        sentence["total"] = (weighted(sentence, config["pronunciation_weights"])
                             if all(value is not None for value in sentence.values()) else None)
        for key, value in sentence.items():
            predicted[f"sentence_{key}"].append((value, row["targets"][key]))
            baseline[f"sentence_{key}"].append((row["baseline"][key], row["targets"][key]))

    def pcc(pairs):
        usable = [(a, b) for a, b in pairs if a is not None and b is not None]
        if len(usable) < 2:
            return None, len(usable)
        x, y = np.asarray(usable).T
        value = float(np.corrcoef(x, y)[0, 1]) if x.std() and y.std() else None
        return value, len(usable)

    return {key: (pcc(pairs), pcc(baseline[key])) for key, pairs in predicted.items()}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--limit", type=int, help="Pilot sample size per split. Cannot enable the band.")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    evaluator = create_evaluator()
    if not isinstance(evaluator, GopEvaluator):
        parser.error("An ONNX phoneme model is required")
    root = corpus(args.data_dir)
    recognizer = LocalWhisperService()
    train = await collect(root, "train", evaluator, recognizer, args.limit)
    test = await collect(root, "test", evaluator, recognizer, args.limit)
    config = fit(train)
    report = evaluate(test, config)
    pcc = {key: score for key, ((score, _), _) in report.items()}
    passed = not args.limit and all(pcc.get(key) is not None and pcc[key] >= cutoff
                                    for key, cutoff in config["pcc_gate"].items())
    config.update(calibrated=bool(passed), date=date.today().isoformat(), pcc=pcc,
                  phoneme_model=next(row["model"] for row in train if row["model"]),
                  stt_model=recognizer.model_name,
                  commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip())
    lines = [f"Train utterances {len(train)}. Test utterances {len(test)}. Model `{config['phoneme_model']}`.",
             f"Whisper model `{recognizer.model_name}`. Band gate {'passed' if passed else 'closed'}.", "",
             "| Metric | GOP PCC (n) | Diagnostic PCC (n) |", "|---|---:|---:|"]
    for key, ((value, n), (legacy, count)) in sorted(report.items()):
        a = "—" if value is None else f"{value:.3f}"
        b = "—" if legacy is None else f"{legacy:.3f}"
        lines.append(f"| {key} | {a} ({n}) | {b} ({count}) |")
    parameters = {key: config[key] for key in ("gop_sigmoid", "phone_error", "fluency_weights", "prosody_weights")}
    lines.extend(["", "Fitted parameters", "", "```json", json.dumps(parameters, indent=2), "```"])
    section = "\n".join(lines) + "\n"
    print(section)
    if not args.limit:
        CONFIG.write_text(json.dumps(config, indent=2, allow_nan=False) + "\n")
    title = "## Pilot PCC" if args.limit else "## Held-out PCC"
    original = DOC.read_text()
    prefix, marker, suffix = original.partition(title + "\n")
    following = suffix.find("\n## ")
    remainder = suffix[following:] if marker and following >= 0 else ""
    DOC.write_text(prefix.rstrip() + "\n\n" + title + "\n\n" + section + remainder)


if __name__ == "__main__":
    asyncio.run(main())
