import json
from threading import Lock

import numpy as np
import onnxruntime as ort
from scipy.special import log_softmax

from .prosody import SAMPLE_RATE

FRAME_SECONDS = .02
IPA = dict(zip(
    "AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH".split(),
    "ɑː æ ʌ ɔː aʊ aɪ b tʃ d ð ɛ ɚ eɪ f ɡ h ɪ iː dʒ k l m n ŋ oʊ ɔɪ p ɹ s ʃ t θ ʊ uː v w j z ʒ".split(),
    strict=True,
))
_lock = Lock()
_models = {}


def phone_mapping(vocab):
    if "[PAD]" in vocab:
        return {p: vocab[p.lower()] for p in IPA}, vocab["[PAD]"]
    return {p: vocab[token] for p, token in IPA.items()}, vocab["<pad>"]


def load_model(directory):
    with _lock:
        if directory not in _models:
            _models[directory] = AcousticModel(directory)
        return _models[directory]


class AcousticModel:
    def __init__(self, directory):
        vocab = json.loads((directory / "vocab.json").read_text())
        self.phones, self.blank = phone_mapping(vocab)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(directory / "model.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        self.name = self.session.get_modelmeta().custom_metadata_map.get(
            "source_model", "TIMIT wav2vec2" if "[PAD]" in vocab else "facebook/wav2vec2-lv-60-espeak-cv-ft")
        self.input = self.session.get_inputs()[0]
        self._run_lock = Lock()

    def infer(self, samples):
        if samples.size < 400 or not np.any(samples):
            return np.empty((0, 0))
        samples = (samples - samples.mean()) / np.sqrt(samples.var() + 1e-7)
        window = 20 * SAMPLE_RATE
        overlap = SAMPLE_RATE
        hop = window - overlap
        chunks = []
        for start in range(0, len(samples), hop):
            end = len(samples) if len(samples) <= 30 * SAMPLE_RATE else min(start + window, len(samples))
            batch = samples[None, start:end]
            if self.input.type == "tensor(float16)":
                batch = batch.astype(np.float16)
            with self._run_lock:
                logits = self.session.run(None, {self.input.name: batch})[0][0]
            logits = logits.astype(np.float32)
            left = round(.5 / FRAME_SECONDS) if start else 0
            # Wav2vec2 emits one fewer frame than 20 ms bins at an exact window boundary.
            right = round(window / SAMPLE_RATE / FRAME_SECONDS) - round(.5 / FRAME_SECONDS)
            chunks.append(logits[left:right] if end < len(samples) else logits[left:])
            if end == len(samples):
                break
        return log_softmax(np.concatenate(chunks), axis=1)
