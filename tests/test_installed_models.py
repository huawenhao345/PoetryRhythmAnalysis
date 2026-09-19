"""Opt-in integration check with the actual installed weights in a spawned worker."""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor

import pytest

from poetry_rhythm_analysis.domain import AnalysisOptions, AnalysisResult
from poetry_rhythm_analysis.jobs import execute_analysis


@pytest.mark.skipif(
    not os.environ.get("POETRY_TEST_MODEL_DIR"),
    reason="Set POETRY_TEST_MODEL_DIR to test installed weights",
)
def test_pretrained_models_in_real_worker(monkeypatch):
    monkeypatch.setenv("PYTHONUTF8", "1")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    text = "风" * 120 + " 😀 𠀀\n银行正在行走\n\n音乐让人快乐"
    options = AnalysisOptions(boundary_provider="ernie", pronunciation_provider="g2pw")
    with ProcessPoolExecutor(
        max_workers=1, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        future = pool.submit(
            execute_analysis, text, options.model_dump(), os.environ["POETRY_TEST_MODEL_DIR"]
        )
        result = AnalysisResult.model_validate(future.result(timeout=120))
    assert result.document.text == text
    assert result.provenance["boundary_runtime"] == "onnx"
    assert result.provenance["pronunciation_provider"] == "g2pw"
    assert len(result.predictions.token_windows) >= 3
    chars = {c.id for c in result.document.characters if c.han_index}
    assert {p.character_id for p in result.effective_pronunciations} == chars
    assert {b.character_id for b in result.effective_boundaries} == chars
    assert any(b.source == "ernie-unsupported" for b in result.effective_boundaries)
