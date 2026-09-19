import pytest

from poetry_rhythm_analysis.online import Suggestion, validate_suggestion
from poetry_rhythm_analysis.text import parse_document


def test_online_evidence_must_match_source():
    doc = parse_document("风从远处来")
    suggestion = Suggestion(
        boundaries={"c1": 2},
        commentary="一种停顿",
        evidence=[{"quote": "风从", "character_ids": ["c0", "c1"]}],
    )
    validate_suggestion(doc, suggestion)
    for evidence in (
        [{"quote": "风来", "character_ids": ["c0", "c4"]}],
        [{"quote": "改字", "character_ids": ["c0", "c1"]}],
        [],
    ):
        with pytest.raises(ValueError):
            validate_suggestion(
                doc,
                suggestion.model_copy(
                    update={"evidence": [type(suggestion.evidence[0])(**e) for e in evidence]}
                ),
            )
    with pytest.raises(ValueError):
        validate_suggestion(doc, suggestion.model_copy(update={"boundaries": {"c100": 2}}))
