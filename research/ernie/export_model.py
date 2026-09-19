"""Export the official PaddleSpeech ERNIE checkpoint and verify CPU parity.

This isolated Python 3.10 environment is never imported by the application.
No pretrained base weights are needed: every tensor comes from the rhythm checkpoint.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import paddle
from paddlenlp.transformers import ErnieConfig, ErnieForTokenClassification, ErnieTokenizer


class ErnieLinear(paddle.nn.Layer):
    def __init__(self):
        super().__init__()
        config = ErnieConfig(**ErnieConfig.pretrained_init_configuration["ernie-1.0"])
        config.num_labels = 5
        config.num_classes = 5
        self.ernie = ErnieForTokenClassification(config)

    def forward(self, input_ids, token_type_ids):
        return self.ernie(input_ids, token_type_ids=token_type_ids)


def load_model(checkpoint: Path):
    paddle.set_device("cpu")
    model = ErnieLinear()
    checkpoint_data = paddle.load(str(checkpoint))
    state = checkpoint_data["main_params"]
    expected = model.state_dict()
    if set(state) != set(expected):
        raise ValueError(
            f"Checkpoint keys differ: missing={set(expected) - set(state)}, extra={set(state) - set(expected)}"
        )
    for key, tensor in expected.items():
        if list(tensor.shape) != list(state[key].shape):
            raise ValueError(f"Checkpoint tensor shape differs: {key}")
    model.set_state_dict(state)
    model.eval()
    return model


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "manifest.json").unlink(missing_ok=True)
    checkpoint = next(args.checkpoint_dir.rglob("*.pdz"))
    started = time.perf_counter()
    model = load_model(checkpoint)
    tokenizer = ErnieTokenizer.from_pretrained("ernie-1.0")
    tokenizer.save_pretrained(str(output))
    specs = [
        paddle.static.InputSpec([1, None], "int64", "input_ids"),
        paddle.static.InputSpec([1, None], "int64", "token_type_ids"),
    ]
    static = paddle.jit.to_static(model, input_spec=specs, full_graph=True)
    paddle.jit.save(static, str(output / "inference"))
    print("Paddle model exported; converting to ONNX", flush=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "paddle2onnx.command",
            "--model_dir",
            str(output),
            "--model_filename",
            "inference.pdmodel",
            "--params_filename",
            "inference.pdiparams",
            "--save_file",
            str(output / "model.onnx"),
            "--opset_version",
            "14",
        ],
        check=True,
    )
    session = ort.InferenceSession(str(output / "model.onnx"), providers=["CPUExecutionProvider"])
    samples = ["风", "黑夜从大地上升起", "银行行走音乐快乐", "AB12在这里", "山" * 50, "风" * 98]
    checks, milliseconds = [], []
    vocab = {
        word.strip(): i
        for i, word in enumerate((output / "vocab.txt").read_text("utf-8").splitlines())
    }
    for text in samples:
        clean = re.sub(r"[^A-Za-z0-9\u4e00-\u9fa5]", "", text.lower())
        encoded = tokenizer(list(clean), is_split_into_words=True)
        ids = np.asarray([encoded["input_ids"]], dtype="int64")
        manual = [vocab["[CLS]"]] + [vocab.get(c, vocab["[UNK]"]) for c in clean] + [vocab["[SEP]"]]
        if manual != encoded["input_ids"]:
            raise ValueError("Application character tokenizer differs from upstream tokenizer")
        types = np.zeros_like(ids)
        with paddle.no_grad():
            reference = np.asarray(model(paddle.to_tensor(ids), paddle.to_tensor(types)))
        tick = time.perf_counter()
        actual = session.run(None, {"input_ids": ids, "token_type_ids": types})[0]
        milliseconds.append((time.perf_counter() - tick) * 1000)
        error = float(np.abs(reference - actual).max())
        equal = bool(np.array_equal(reference.argmax(-1), actual.argmax(-1)))
        checks.append(
            {
                "han_or_ascii_count": len(clean),
                "max_absolute_logit_error": error,
                "labels_identical": equal,
            }
        )
        if not equal or not np.allclose(reference, actual, atol=1e-4, rtol=1e-4):
            raise ValueError(f"Paddle/ONNX parity failed: {checks[-1]}")
    report = {
        "checkpoint": checkpoint.name,
        "paddle": paddle.__version__,
        "onnxruntime": ort.__version__,
        "provider": "CPUExecutionProvider",
        "checks": checks,
        "inference_ms": milliseconds,
        "setup_and_validation_seconds": time.perf_counter() - started,
        "accuracy_claim": "No modern-poetry accuracy estimate; conversion parity only.",
    }
    (output / "validation.json").write_text(json.dumps(report, indent=2), "utf-8")
    # Keep original checkpoint as the reference for reproducibility/fallback, outside the serving bundle.
    files = {}
    for name in ("model.onnx", "vocab.txt", "validation.json"):
        with (output / name).open("rb") as f:
            digest = hashlib.sha256()
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
            files[name] = digest.hexdigest()
    manifest = {
        "id": "ernie",
        "name": "PaddleSpeech ERNIE rhythm",
        "version": "ernie-1.0_aishellcsmsc_ckpt_1.3.0",
        "source": "https://github.com/PaddlePaddle/PaddleSpeech/tree/develop/examples/other/rhy",
        "runtime": "onnx",
        "files": files,
        "max_tokens": 100,
        "labels": {"0": 0, "1": 1, "2": 2, "3": 3, "4": 3},
        "notes": "#4 retained as utterance_end independently of line breaks; CPU parity verified. See validation.json.",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), "utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
