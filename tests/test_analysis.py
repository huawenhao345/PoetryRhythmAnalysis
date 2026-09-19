import pytest
from pydantic import ValidationError

from poetry_rhythm_analysis.analysis import analyze, derive
from poetry_rhythm_analysis.domain import AnalysisOptions, Annotations, Boundary
from poetry_rhythm_analysis.providers import RuleBoundaries
from poetry_rhythm_analysis.text import parse_document


def metric(result, key):
    return next(m.value for m in result.metrics if m.key == key)


def test_unicode_coordinates_preserve_layout():
    text = "\r\n风 😀 𠀀A，\r\n  \r\n夜来\n"
    doc = parse_document(text)
    assert doc.text == "\n风 😀 𠀀A，\n  \n夜来\n"
    assert len(doc.stanza_ids) == 2
    assert [line.text for line in doc.lines] == ["风 😀 𠀀A，", "夜来"]
    assert [c.text for c in doc.characters if c.han_index] == ["风", "𠀀", "夜", "来"]
    for c in doc.characters:
        assert doc.text[c.offset] == c.text
        assert c.id == f"c{c.offset}"
    result = analyze(doc)
    assert metric(result, "han_count") == 4


def test_example_skeleton_and_immutable_manual_override():
    auto = analyze(parse_document("黑夜从大地上升起\n遮住了光明的天空"))
    assert auto.lines[0].rhythm == "--/------"
    assert auto.lines[1].lengths == [3, 5]
    changed = derive(
        auto.document, auto.predictions, Annotations(boundaries={"c1": 0, "c2": 2}), auto.options
    )
    assert changed.lines[0].lengths == [3, 5]
    assert auto.lines[0].lengths == [2, 6]
    assert changed.predictions == auto.predictions
    assert (
        next(b for b in changed.effective_boundaries if b.character_id == "c2").source == "manual"
    )


@pytest.mark.parametrize(
    "text",
    ["明月照山间\n清风过长河", "今夜月色照山河\n一叶轻舟过远桥", "我在这里等着\n那尚未到来的消息"],
)
def test_line_ends_are_not_forced_strong_boundaries(text):
    doc = parse_document(text)
    predictions = RuleBoundaries().predict(doc)
    ends = {line.character_ids[-1] for line in doc.lines}
    assert not any(b.character_id in ends and b.level >= 2 for b in predictions)


def test_short_line_and_punctuation_boundaries():
    result = analyze(parse_document("黑夜从山来\n山，河。"))
    assert any(
        b.level == 2
        for b in result.effective_boundaries
        if b.character_id in result.lines[0].character_ids
    )
    assert sum(result.lines[1].lengths) == 2
    assert any(b.utterance_end for b in result.effective_boundaries)


def test_four_isolated_finals_have_zero_rhyme_coverage():
    result = analyze(parse_document("天\n光\n水\n书"))
    assert metric(result, "rhyme_coverage") == 0
    assert not result.rhyme_groups
    assert all(line.rhyme_label == "x" for line in result.lines)


def test_alternate_rhyme_skip_punctuation_and_scope():
    result = analyze(parse_document("天边光！\n河中水。\n你的窗，\n\n远方霜。"))
    assert metric(result, "rhyme_coverage") == 0.5
    assert result.lines[0].rhyme_label == result.lines[2].rhyme_label != "x"
    assert result.lines[3].rhyme_label == "x"
    whole = derive(
        result.document,
        result.predictions,
        Annotations(),
        result.options.model_copy(update={"rhyme_scope": "poem"}),
    )
    assert metric(whole, "rhyme_coverage") == 0.75
    assert whole.rhyme_groups[0].same_character is False


def test_pronunciation_override_updates_rhyme_and_tone():
    result = analyze(parse_document("银行\n远方"))
    assert metric(result, "rhyme_coverage") == 1
    changed = derive(
        result.document,
        result.predictions,
        Annotations(pronunciations={"c1": "xing2"}),
        result.options,
    )
    assert metric(changed, "rhyme_coverage") == 0
    assert changed.effective_pronunciations[1].final == "ing"
    assert result.effective_pronunciations[1].pinyin == "hang2"


def test_unknown_tail_does_not_borrow_previous_character():
    result = analyze(parse_document("光𠀀\n窗"))
    unknown = result.predictions.model_copy(deep=True)
    p = next(p for p in unknown.pronunciations if p.character_id == "c1")
    p.pinyin = p.tone = p.final = p.surface_tone = None
    result = derive(result.document, unknown, Annotations(), result.options)
    assert result.lines[0].tail_id is None
    assert metric(result, "rhyme_coverage") == 0


def test_neutral_and_sandhi_preserve_lexical_tone():
    result = analyze(parse_document("你好\n不去\n一天\n的"))
    pron = {
        c.text: p
        for c in result.document.characters
        for p in result.effective_pronunciations
        if c.id == p.character_id
    }
    assert pron["你"].tone == 3 and pron["你"].surface_tone == 2
    assert pron["不"].tone == 4 and pron["不"].surface_tone == 2
    assert pron["一"].tone == 1 and pron["一"].surface_tone == 4
    assert pron["的"].tone == 5
    changed = derive(
        result.document, result.predictions, Annotations(boundaries={"c0": 2}), result.options
    )
    assert changed.effective_pronunciations[0].surface_tone == 3


def test_invalid_annotations_and_prediction_mapping_rejected():
    result = analyze(parse_document("风，夜"))
    for ann in (
        Annotations(boundaries={"c1": 2}),
        Annotations(boundaries={"c999": 0}),
        Annotations(pronunciations={"c0": "invalid9"}),
    ):
        with pytest.raises(ValueError):
            derive(result.document, result.predictions, ann, result.options)
    with pytest.raises(ValidationError):
        Annotations(boundaries={"c0": True})
    wrong = result.predictions.model_copy(deep=True)
    wrong.boundaries.append(Boundary(character_id="c999", level=2, source="test"))
    with pytest.raises(ValueError):
        derive(result.document, wrong, Annotations(), result.options)


def test_no_quality_score_and_classical_limit():
    result = analyze(parse_document("床前明月光"), AnalysisOptions(reading_mode="classical"))
    assert "score" not in result.model_dump()
    assert any("普通话" in warning for warning in result.predictions.warnings)
