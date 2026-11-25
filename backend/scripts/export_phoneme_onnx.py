"""Export a CPU phoneme model. Optional held-out WAV/reference data gates INT8."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoModelForCTC
from transformers.utils.hub import cached_file

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.integrations.pronunciation.prosody import waveform

MODEL = "excalibur12/wav2vec2-large-lv60_phoneme-timit_english_timit-4k"


class Export(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, waveform):
        return self.model(waveform).logits


def distance(expected, predicted):
    previous = list(range(len(predicted) + 1))
    for i, phone in enumerate(expected, 1):
        row = [i]
        for j, candidate in enumerate(predicted, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (phone != candidate)))
        previous = row
    return previous[-1]


def per(path, manifest, vocab):
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    inverse = {value: key for key, value in vocab.items()}
    errors = count = 0
    for line in manifest.read_text().splitlines():
        row = json.loads(line)
        samples = waveform((manifest.parent / row["audio"]).read_bytes())
        samples = (samples - samples.mean()) / np.sqrt(samples.var() + 1e-7)
        tokens = session.run(None, {"waveform": samples[None]})[0][0].argmax(axis=-1)
        collapsed = tokens[np.r_[True, tokens[1:] != tokens[:-1]]]
        output = [inverse[token] for token in collapsed if inverse[token] not in {"[PAD]", "<pad>", "|"}]
        expected = row["phonemes"]
        errors += distance(expected, output)
        count += len(expected)
    if not count:
        raise ValueError("PER manifest needs at least one reference phoneme")
    return errors / count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "models/phoneme")
    parser.add_argument("--per-manifest", type=Path, help="JSONL with audio path and model-token phonemes")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    model = AutoModelForCTC.from_pretrained(args.model, attn_implementation="eager").eval()
    vocab = json.loads(Path(cached_file(args.model, "vocab.json")).read_text())
    output = args.output / "model.onnx"
    with torch.inference_mode():
        torch.onnx.export(Export(model), (torch.randn(1, 16000),), str(output),
                          input_names=["waveform"], output_names=["logits"],
                          dynamic_axes={"waveform": {1: "samples"}, "logits": {1: "frames"}},
                          opset_version=17, dynamo=False)
    graph = onnx.load(str(output))
    onnx.helper.set_model_props(graph, {"source_model": args.model})
    onnx.save(graph, str(output))
    if args.per_manifest:
        quantized = output.with_name("candidate.int8.onnx")
        quantize_dynamic(output, quantized, weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul", "Gemm"])
        original_per = per(output, args.per_manifest, vocab)
        int8_per = per(quantized, args.per_manifest, vocab)
        print(f"FP32 PER {original_per:.2%}, INT8 PER {int8_per:.2%}")
        if int8_per <= original_per + .01:
            quantized.replace(output)
        else:
            quantized.unlink()
    (args.output / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False))


if __name__ == "__main__":
    main()
