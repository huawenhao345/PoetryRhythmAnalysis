"""Persistent JSONL bridge used only if validated ONNX conversion is unavailable."""

import contextlib
import json
import sys
from pathlib import Path

with contextlib.redirect_stdout(sys.stderr):
    import numpy as np
    import paddle
    from export_model import load_model

    model = load_model(Path(sys.argv[1]))

print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    try:
        request = json.loads(line)
        with contextlib.redirect_stdout(sys.stderr), paddle.no_grad():
            logits = model(
                paddle.to_tensor(request["input_ids"], dtype="int64"),
                paddle.to_tensor(request["token_type_ids"], dtype="int64"),
            )
        print(json.dumps({"logits": np.asarray(logits).tolist()}), flush=True)
    except Exception as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}), flush=True)
