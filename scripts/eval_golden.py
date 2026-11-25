"""Score an offline JSONL manifest of references and captured STT transcripts."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import unicodedata

from driver_measures import numbers


def tokens(text):
    return re.findall(r"[\w]+(?:['’][\w]+)?", unicodedata.normalize("NFC", text).casefold())


def edit_distance(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for i, expected in enumerate(reference, 1):
        current = [i]
        for j, observed in enumerate(hypothesis, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (expected != observed)))
        previous = current
    return previous[-1]


def occurrences(sequence, pattern):
    return sum(sequence[i:i + len(pattern)] == pattern for i in range(len(sequence) - len(pattern) + 1)) if pattern else 0


def count_preserved(reference, hypothesis, phrases):
    found = total = 0
    for phrase in set(phrases):
        pattern = tokens(phrase)
        expected = occurrences(reference, pattern)
        if not expected:
            raise ValueError(f"Reference does not contain the annotated phrase {phrase!r}")
        found += min(expected, occurrences(hypothesis, pattern))
        total += expected
    return found, total


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def evaluate(manifest, hypotheses):
    results = defaultdict(lambda: defaultdict(int))
    for sample in read_jsonl(manifest):
        audio = sample["audio"]
        if not (manifest.parent / audio).is_file():
            raise ValueError(f"Missing manifest audio: {audio}")
        text = hypotheses.get(audio, sample.get("hypothesis"))
        if text is None:
            raise ValueError(f"No transcript supplied for {audio}")
        groups = sample.get("scenarios") or ["QA-01.2"]
        reference, hypothesis = tokens(sample["reference"]), tokens(text)
        entity_hits, entities = count_preserved(reference, hypothesis, sample["entities"])
        retained, disfluencies = count_preserved(reference, hypothesis, sample.get("disfluencies", []))
        corrections = sample.get("autocorrect", [])
        corrections_found = 0
        for item in corrections:
            spoken, corrected = tokens(item["spoken"]), tokens(item["corrected"])
            if not occurrences(reference, spoken):
                raise ValueError(f"Autocorrect annotation is absent from reference for {audio}")
            lost = max(0, occurrences(reference, spoken) - occurrences(hypothesis, spoken))
            added = max(0, occurrences(hypothesis, corrected) - occurrences(reference, corrected))
            corrections_found += min(lost, added)
        sentences = sample.get("sentences", [])
        # Sentence omission is annotated per sample with a distinctive anchor phrase.
        missing = sum(not occurrences(hypothesis, tokens(anchor)) for anchor in sentences)
        for group in groups:
            row = results[group]
            row["samples"] += 1
            row["word_errors"] += edit_distance(reference, hypothesis)
            row["reference_words"] += len(reference)
            row["entities_found"] += entity_hits
            row["entities_total"] += entities
            row["disfluencies_retained"] += retained
            row["disfluencies_total"] += disfluencies
            row["autocorrections"] += corrections_found
            row["autocorrect_opportunities"] += sum(occurrences(reference, tokens(item["spoken"])) for item in corrections)
            row["sentences_missing"] += missing
            row["sentences_annotated"] += len(sentences)
            row["silent_samples"] += not reference
            row["hallucinations_in_silence"] += int(not reference and bool(hypothesis))
    return dict(results)


def summarise(results):
    def percentage(a, b):
        return 100 * a / b if b else None

    for scenario, row in sorted(results.items()):
        thresholds = numbers(scenario)
        row["wer_pct"] = percentage(row["word_errors"], row["reference_words"])
        row["entity_recall_pct"] = percentage(row["entities_found"], row["entities_total"])
        row["autocorrect_pct"] = percentage(row["autocorrections"], row["autocorrect_opportunities"])
        row["disfluency_retention_pct"] = percentage(row["disfluencies_retained"], row["disfluencies_total"])
        if scenario == "QA-01.3":
            row["thresholds"] = {"autocorrect_pct_max": thresholds[0], "disfluency_retention_pct_min": thresholds[1],
                                 "hallucinations_in_silence_max": 0}
            checks = [row["autocorrect_pct"] is not None and row["autocorrect_pct"] <= thresholds[0],
                      row["disfluency_retention_pct"] == thresholds[1],
                      row["silent_samples"] > 0 and row["hallucinations_in_silence"] == 0]
        else:
            row["thresholds"] = {"wer_pct_max": thresholds[0], "entity_recall_pct_min": thresholds[1]}
            checks = [row["wer_pct"] is not None and row["wer_pct"] <= thresholds[0],
                      row["entity_recall_pct"] is not None and row["entity_recall_pct"] >= thresholds[1]]
            if scenario == "QA-01.1":
                checks.append(row["sentences_annotated"] > 0 and row["sentences_missing"] == 0)
        row["passes_measures"] = all(checks)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Directory with manifest.jsonl or path to manifest")
    parser.add_argument("--hypotheses", type=Path, help="JSONL with audio and hypothesis fields")
    parser.add_argument("--baseline", type=Path, help="Previous release hypothesis JSONL for the WER regression check")
    parser.add_argument("--gate", action="store_true", help="Fail unless all three scenarios and 100 samples pass")
    args = parser.parse_args()
    manifest = args.dataset / "manifest.jsonl" if args.dataset.is_dir() else args.dataset
    hypotheses = {item["audio"]: item["hypothesis"] for item in read_jsonl(args.hypotheses)} if args.hypotheses else {}
    report = summarise(evaluate(manifest, hypotheses))
    samples = len(read_jsonl(manifest))
    regression = None
    if args.baseline:
        previous = {item["audio"]: item["hypothesis"] for item in read_jsonl(args.baseline)}
        current_audio = [row["audio"] for row in read_jsonl(manifest)]
        if any(audio not in previous for audio in current_audio):
            raise ValueError("Previous release hypotheses must cover the whole corpus")
        previous_report = summarise(evaluate(manifest, previous))
        regression = {
            group: round(row["wer_pct"] - previous_report[group]["wer_pct"], 4)
            for group, row in report.items() if row["wer_pct"] is not None
        }
    print(json.dumps({"samples": samples, "scenarios": report, "wer_regression_percentage_points": regression},
                     indent=2, ensure_ascii=False))
    if args.gate and (samples < 100 or len(report) != 3 or not all(row["passes_measures"] for row in report.values())
                      or regression is None or any(value > 2 for value in regression.values())):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
