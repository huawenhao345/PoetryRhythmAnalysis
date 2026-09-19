import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from poetry_rhythm_analysis.domain import ModelManifest
from poetry_rhythm_analysis.providers import ErnieBoundaries, load_manifest
from poetry_rhythm_analysis.text import parse_document


class FakeSession:
    def get_inputs(self):
        return [SimpleNamespace(name="input_ids"), SimpleNamespace(name="token_type_ids")]

    def run(self, _, feed):
        ids = feed["input_ids"]
        assert ids.shape[1] <= 10
        logits = np.zeros((1, ids.shape[1], 5), dtype=np.float32)
        logits[:, :, 2] = 3
        logits[:, -2, 4] = 8
        return [logits]


def test_ernie_window_mapping_covers_long_input_without_truncation():
    predictor = object.__new__(ErnieBoundaries)
    predictor.manifest = ModelManifest(
        id="ernie",
        name="fixture",
        version="test",
        source="test",
        runtime="onnx",
        files={"model.onnx": "test"},
        max_tokens=10,
        labels={str(i): min(i, 3) for i in range(5)},
    )
    predictor.vocab = {"[CLS]": 0, "[SEP]": 1, "[UNK]": 2, "风": 3, "a": 4, "1": 5}
    predictor.session = FakeSession()
    doc = parse_document("风" * 101 + "\n😀A1𠀀，风\n\n风")
    prediction = predictor.predict(doc)
    ids = {c.id for c in doc.characters if c.han_index}
    assert {b.character_id for b in prediction} == ids
    assert len(prediction) == len(ids)
    assert len(predictor.token_windows) > 10
    assert any(b.utterance_end and b.raw_label == "4" for b in prediction)
    assert any(b.source == "ernie-unsupported" for b in prediction)
    for window in predictor.token_windows:
        assert len(window["input_ids"]) == len(window["character_ids"])


def test_model_integrity_and_directory_traversal(tmp_path):
    (tmp_path / "model.onnx").write_bytes(b"fixture")
    manifest = ModelManifest(
        id="ernie",
        name="test",
        version="test",
        source="test",
        runtime="onnx",
        files={"model.onnx": hashlib.sha256(b"fixture").hexdigest()},
    )
    (tmp_path / "manifest.json").write_text(manifest.model_dump_json(), "utf-8")
    assert load_manifest(tmp_path).version == "test"
    (tmp_path / "model.onnx").write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="校验"):
        load_manifest(tmp_path)
    data = manifest.model_dump()
    data["files"] = {"../outside": "digest"}
    (tmp_path / "manifest.json").write_text(json.dumps(data), "utf-8")
    with pytest.raises(ValueError, match="路径"):
        load_manifest(tmp_path)
