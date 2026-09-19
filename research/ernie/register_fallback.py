"""Explicitly validate and register the isolated Paddle runtime after conversion fails."""

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import paddle
from export_model import load_model
from paddlenlp.transformers import ErnieTokenizer

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--checkpoint-dir", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
checkpoint = next(args.checkpoint_dir.rglob("*.pdz"))
model = load_model(checkpoint)
tokenizer = ErnieTokenizer.from_pretrained("ernie-1.0")
tokenizer.save_pretrained(str(args.output))
ids = tokenizer(list("黑夜从大地上升起"), is_split_into_words=True)["input_ids"]
with paddle.no_grad():
    result = np.asarray(model(paddle.to_tensor([ids]), paddle.zeros([1, len(ids)], dtype="int64")))
assert result.shape == (1, len(ids), 5) and np.isfinite(result).all()
shutil.copy2(checkpoint, args.output / "checkpoint.pdz")
(args.output / "runtime.json").write_text(
    json.dumps(
        {"python": sys.executable, "bridge": str(Path(__file__).with_name("bridge.py").resolve())}
    ),
    "utf-8",
)
files = {}
for name in ("checkpoint.pdz", "vocab.txt", "runtime.json"):
    with (args.output / name).open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        files[name] = digest.hexdigest()
(args.output / "manifest.json").write_text(
    json.dumps(
        {
            "id": "ernie",
            "name": "ERNIE isolated Paddle",
            "version": "ernie-1.0_aishellcsmsc_ckpt_1.3.0",
            "source": "https://github.com/PaddlePaddle/PaddleSpeech/tree/develop/examples/other/rhy",
            "runtime": "paddle-subprocess",
            "files": files,
            "max_tokens": 100,
            "labels": {"0": 0, "1": 1, "2": 2, "3": 3, "4": 3},
            "notes": "Original Paddle CPU smoke check passed. ONNX parity not certified; requires the isolated tool environment.",
        },
        indent=2,
    ),
    "utf-8",
)
print("Registered verified Paddle fallback")
