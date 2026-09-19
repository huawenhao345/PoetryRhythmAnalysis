import importlib.util
from pathlib import Path

import pytest

from poetry_rhythm_analysis.analysis import analyze, derive
from poetry_rhythm_analysis.domain import Annotations
from poetry_rhythm_analysis.text import parse_document

spec = importlib.util.spec_from_file_location(
    "evaluate", Path(__file__).parents[1] / "research/evaluate.py"
)
evaluation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluation)


def test_hierarchical_metrics_and_required_edits():
    auto = analyze(parse_document("黑夜从大地上升起"))
    gold = derive(auto.document, auto.predictions, Annotations(boundaries={"c1": 3}), auto.options)
    key = auto.document.content_hash

    def bundle(result):
        return {"poem": {"id": "same-poem"}, "result": result.model_dump()}

    report = evaluation.evaluate({key: bundle(gold)}, {key: bundle(auto)})
    assert report["boundary_edits_required"] == 1
    assert report["boundary_metrics"]["at_least"]["B2"]["f1"] == 1
    assert report["boundary_metrics"]["exact"]["B3"]["recall"] == 0
    assert evaluation.poem_split(bundle(auto)) == evaluation.poem_split(bundle(gold))
    with pytest.raises(ValueError):
        evaluation.evaluate({key: bundle(gold)}, {})
