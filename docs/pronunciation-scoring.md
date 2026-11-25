# Local pronunciation scoring

```text
16 kHz mono PCM16 WAV
  ├─ Whisper → recognized words, timestamps and punctuation → fluency and breaks
  ├─ CMUdict + phoneme CTC ONNX → Viterbi spans → sequence GOP and vowel durations
  └─ Praat → voiced F0 and intensity → intonation and word stress
```

Auto mode uses GOP when both `model.onnx` and `vocab.json` are present.
`PHONEME_MODEL_DIR` defaults to `backend/models/phoneme` relative to the repository.
A missing artifact logs a warning and selects the original diagnostic evaluator.
Set `PRONUNCIATION_EVALUATOR=diagnostic` to select the diagnostic evaluator explicitly.
Direct `GopEvaluator()` calls without a model use Whisper confidence with the new timing
and pitch features. The API uses free speech mode. Scripted calls accept `reference_text`
and match normalized words in order, reporting missing reference words as omissions.
Completeness is 100 times the number of matched words divided by the reference word count.

## Acoustic model

The exporter defaults to [excalibur12's TIMIT wav2vec2-large-lv60 checkpoint](https://huggingface.co/excalibur12/wav2vec2-large-lv60_phoneme-timit_english_timit-4k).
Its English phone inventory directly covers all 39 base CMUdict phones. The model card
lists Apache 2.0. The source checkpoint is about 1.2 GiB. The multilingual alternative is
[Meta's eSpeak CTC model](https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft),
also Apache 2.0. A 606 MiB FP16 ONNX export from
[sadda-speech](https://huggingface.co/sadda-speech/wav2vec2-espeak-ctc) was used for initial CPU measurements.
The `IPA` table in `acoustic.py` lists all 39 mappings, including single eSpeak tokens
for diphthongs, such as AY → aɪ and AW → aʊ. AH maps to ʌ for all stress levels,
so a reduced schwa realization can lower the score.

From `backend/`, install the export requirements in a development environment and run
`python scripts/export_phoneme_onnx.py`. Runtime uses ONNX Runtime CPU inference.
To evaluate dynamic INT8, pass `--per-manifest` with held-out JSONL rows containing
`audio` (relative WAV path) and `phonemes` (a list of tokens in the model vocabulary).
The exporter keeps INT8 if PER increases by at most one percentage point. On eight
held-out speechocean762 recordings with reference CMU-style tokens, the TIMIT
export measured 56.92% PER in FP32 and 58.46% in INT8. The increase of 1.54 percentage
points exceeded the tolerance. The selected local export is FP32 (about 1.18 GiB).

Waveform normalization uses zero mean and unit variance. Inference above 30 seconds
uses 20-second windows with a 1-second midpoint-trimmed overlap. Log-softmax posteriors
feed CTC Viterbi alignment with 20 ms frames. Interior blank frames are assigned to
the closest phoneme. OOV words retain their Whisper timings and have no phoneme score.

## Scoring

| Component | Formula and defaults |
|---|---|
| Articulation rate | Syllables ÷ (speech span − pauses ≥ 0.25 s). The score peaks at 3.5–5.5 syllables/s and falls linearly to zero at 1.5 and 8. |
| Run length | Mean syllables between pauses, scaled to 100 at 10 syllables. |
| Mid-clause pauses | Count of unpunctuated pauses ≥ 0.3 s per 10 words. Score falls from 100 to zero at 2. |
| Disfluency | Clamp 100 − 8 × long pauses (≥ 1 s) − 4 × fillers and repetitions per 100 words. |
| Fluency | Articulation rate, run length, mid-clause pauses and disfluency weighted 0.3 / 0.3 / 0.2 / 0.2. Requires three timed words. |
| Breaks | 100 × (1 − wrong breaks ÷ timed boundaries). An unpunctuated gap ≥ 0.3 s or a sentence boundary gap < 0.05 s flags the next word. |
| Intonation | Voiced F0 in semitones relative to the speaker median. Pitch SD scales from 0 to 100 over 1–3.5 semitones, with ≥ 50 voiced frames. SD below 2 flags Monotone. Pitch and intensity use a 10 ms step with a 75–500 Hz pitch range. |
| Rhythm | nPVI is 100 × mean of adjacent duration differences divided by their pairwise means, within runs. The score scales over 35–60. Aligned vowel rhythm also weights stressed-to-unstressed vowel duration ratio at 0.4, scaled over 1–1.4. |
| Stress | Within each multisyllabic word, sum z-scored log-relative vowel duration, mean dB and voiced F0 when present. Duration uses the same vowel's utterance mean after three observations. Softmax probability of primary stress × 100 is the score. A different peak and score < 50 flags an error. |
| Prosody | Stress, intonation, rhythm and breaks weighted 0.4 / 0.25 / 0.2 / 0.15. Available weights are renormalized. |
| GOP | CTC log-likelihood of the canonical word, minus the best likelihood across single-phone substitutions and deletion at that position. Word windows are padded by three frames. Score is 100 × sigmoid(GOP + 1). Scores < 60 flag deletion or substitution. |
| Accuracy | Mean of the phone scores, equivalent to a phone-count-weighted mean of word scores. Word scores < 60 flag mispronunciation ahead of break errors. |
| Pronunciation | 0.6 × accuracy + 0.2 × fluency + 0.2 × prosody. Requires all three scores. |

## CPU latency

Apple M1 Pro arm64, ONNX Runtime CPU, four intra-op threads. Audio was built
by repeating and trimming the golden speech fixture. Timings exclude Whisper
and use the fixture transcript for complete repetitions. Cold timings include
session initialization.

| Model | Audio | Evaluator | ONNX inference | Alignment | GOP |
|---|---|---:|---:|---:|---:|
| TIMIT FP32 | 30 s (cold) | 27.94 s | 11.95 s | 0.81 s | 0.12 s |
| TIMIT FP32 | 60 s (warm) | 19.65 s | 19.26 s | 0.13 s | 0.17 s |
| eSpeak FP16 | 30 s (cold) | 11.96 s | 8.82 s | 0.29 s | 0.20 s |
| eSpeak FP16 | 60 s (warm) | 23.62 s | 22.98 s | 0.12 s | 0.45 s |

The 6 s goal is unmet. Inference accounts for about 98% of the warm TIMIT
measurement. For audio over 30 seconds, GOP limits substitutions to the
confusion groups in `calibration.json`. The eSpeak rows record the initial
all-substitutions measurements.

## Calibration and limitations

Run `venv/bin/python scripts/calibrate_pronunciation.py --data-dir /path/outside/git`
from `backend/` with local Whisper weights and an ONNX phoneme model. The script
downloads [speechocean762 from OpenSLR](https://www.openslr.org/101/), fits on its train
split, and compares held-out predictions with the diagnostic baseline. Word PCC
uses matched words. Phone PCC uses matched words whose base CMUdict sequence
agrees with the annotated sequence. The report includes the number of pairs
available for each correlation. The band
requires test PCC ≥ 0.45 for phones, ≥ 0.50 for word accuracy, and ≥ 0.60 for
sentence total. Pilot runs leave the runtime parameters and band gate unchanged.

Whisper can replace heavily mispronounced words. Scripted mode uses the reference
as the canonical text for matched words. Phoneme insertions are outside the scoring
model. Intonation is measured at sentence-response level. The calibration corpus
contains Mandarin L1 speakers. A follow-up of about 200 manually rated Vietnamese
L1 readings would help measure transfer.

## Pilot PCC

Train utterances 5. Test utterances 5. Model `excalibur12/wav2vec2-large-lv60_phoneme-timit_english_timit-4k`.
Whisper model `Systran/faster-whisper-tiny.en`, CPU INT8. The official split lists
were sampled with seed 762 via `--limit 5`. The pilot verifies the scoring and reporting
path. Full calibration of all 5,000 utterances is pending. The band gate remains closed.

| Metric | GOP PCC (n) | Diagnostic PCC (n) |
|---|---:|---:|
| phone | -0.088 (34) | — (0) |
| sentence_accuracy | -0.026 (5) | 0.430 (5) |
| sentence_fluency | 0.399 (5) | 0.250 (5) |
| sentence_prosody | -0.350 (5) | 0.535 (5) |
| sentence_total | -0.356 (5) | 0.585 (5) |
| word_accuracy | — (18) | — (18) |
| word_stress | -0.500 (3) | — (0) |

Fitted parameters

```json
{
  "gop_sigmoid": [
    0.15787111415297403,
    4.321692529746296
  ],
  "phone_error": 60,
  "fluency_weights": {
    "ar": 0.2017332605717638,
    "mlr": 0.025782046720327145,
    "midclause": 0.7724846927079091,
    "disfluency": 0.0
  },
  "prosody_weights": {
    "stress": 0.0,
    "intonation": 0.0,
    "rhythm": 0.18574098004886933,
    "break": 0.8142590199511306
  }
}
```
