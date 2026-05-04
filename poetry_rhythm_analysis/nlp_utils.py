from __future__ import annotations

import logging
from typing import Callable

import jieba
import jieba.posseg as pseg

logger = logging.getLogger(__name__)

_JIEBA_INITIALIZED = False


def ensure_jieba() -> None:
    global _JIEBA_INITIALIZED
    if not _JIEBA_INITIALIZED:
        jieba.setLogLevel(logging.WARNING)
        jieba.initialize()
        _JIEBA_INITIALIZED = True


def cut_words(text: str) -> list[str]:
    ensure_jieba()
    return list(jieba.cut(text))


def cut_with_pos(text: str) -> list[tuple[str, str]]:
    ensure_jieba()
    return list(pseg.cut(text))


def get_word_boundaries(line: str) -> set[int]:
    """Return set of character offsets where jieba word boundaries fall.

    Only boundaries at positions 2..len-2 are returned (edges excluded).
    """
    words = cut_words(line)
    boundaries: set[int] = set()
    pos = 0
    total = len(line)
    for word in words:
        pos += len(word)
        if 2 <= pos <= total - 2:
            boundaries.add(pos)
    return boundaries


def get_pos_map(line: str) -> dict[int, str]:
    """Return a dict mapping word-end character index → POS tag.

    Keys are 1-based for alignment with cut-index logic.
    """
    tagged = cut_with_pos(line)
    pos_map: dict[int, str] = {}
    idx = 0
    for word, tag in tagged:
        idx += len(word)
        pos_map[idx] = tag
    return pos_map


def build_boundary_scores(
    line: str, word_boundaries: set[int], pos_map: dict[int, str]
) -> dict[int, float]:
    """Score each potential break position (index i) based on NLP features."""
    scores: dict[int, float] = {}
    total = len(line)

    for i in range(2, total - 1):
        score = 0.0

        if i in word_boundaries:
            score += 3.0

        left_tag = pos_map.get(i, "")
        right_tag = pos_map.get(i + 1, "")

        if left_tag and right_tag and left_tag != right_tag:
            score += 1.0

        if left_tag and left_tag.startswith(("n", "r")):
            score += 1.2
        if left_tag in ("uj", "ul", "uz"):  # 的/地/得 → good break before
            pass
        if right_tag and right_tag.startswith(("v", "p", "d")):
            score += 1.0
        if right_tag and right_tag.startswith("n"):
            score -= 0.3

        scores[i] = score

    return scores


SegmentFunc = Callable[[str], list[str]]


def build_llm_segmenter(model_name: str = "") -> SegmentFunc | None:
    """Attempt to build a small-transformer based segmenter.

    Returns None if transformers / torch are unavailable.
    This is a hook for future LLM integration — currently returns None.
    """
    del model_name
    try:
        import torch  # noqa: F401
        from transformers import pipeline  # noqa: F401
    except ImportError:
        logger.debug("transformers/torch not available — using NLP fallback")
        return None

    logger.debug("LLM segmenter not yet wired — using NLP fallback")
    return None
