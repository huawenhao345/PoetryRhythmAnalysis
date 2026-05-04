from __future__ import annotations

import statistics

from .models import PoemAnalysis, PoemScore


def score_poem(analysis: PoemAnalysis) -> PoemScore:
    rhythm = _score_rhythm(analysis)
    tone_var = _score_tone_variation(analysis)
    rhyme_qual = _score_rhyme_quality(analysis)
    structure = _score_structure(analysis)

    overall = round(
        rhythm * 25 + tone_var * 30 + rhyme_qual * 25 + structure * 20, 1
    )

    return PoemScore(
        rhythm=round(rhythm * 100, 1),
        tone_variation=round(tone_var * 100, 1),
        rhyme_quality=round(rhyme_qual * 100, 1),
        structure=round(structure * 100, 1),
        overall=overall,
    )


def _score_rhythm(analysis: PoemAnalysis) -> float:
    segment_lengths: list[int] = []

    for stanza in analysis.stanzas:
        for line in stanza.line_analyses:
            for segment in line.segments:
                visible = sum(1 for ch in segment if "\u4e00" <= ch <= "\u9fff")
                if visible > 0:
                    segment_lengths.append(visible)

    if len(segment_lengths) < 2:
        return 0.5

    try:
        cv = statistics.stdev(segment_lengths) / statistics.mean(segment_lengths)
    except statistics.StatisticsError:
        return 0.5

    score = max(0.0, 1.0 - cv * 1.5)
    return min(1.0, score)


def _score_tone_variation(analysis: PoemAnalysis) -> float:
    points = analysis.all_tone_points
    if len(points) < 2:
        return 0.5

    transitions = 0
    for i in range(1, len(points)):
        if points[i].trend_label != points[i - 1].trend_label:
            transitions += 1

    ratio = transitions / (len(points) - 1)
    return max(0.2, min(1.0, ratio * 1.5))


def _score_rhyme_quality(analysis: PoemAnalysis) -> float:
    rhyme_groups: dict[str, int] = {}
    for stanza in analysis.stanzas:
        for line in stanza.line_analyses:
            key = line.rhyme_key
            if key:
                rhyme_groups[key] = rhyme_groups.get(key, 0) + 1

    if not rhyme_groups:
        return 0.3

    max_count = max(rhyme_groups.values())
    total_rhymed = sum(rhyme_groups.values())

    total_lines = sum(
        len(stanza.line_analyses) for stanza in analysis.stanzas
    )
    if total_lines == 0:
        return 0.3

    coverage = total_rhymed / total_lines
    density = max_count / total_lines if total_lines > 0 else 0

    return min(1.0, coverage * 0.6 + density * 3.0)


def _score_structure(analysis: PoemAnalysis) -> float:
    stanzas = analysis.stanzas
    if not stanzas:
        return 0.4

    lengths = [len(s.line_analyses) for s in stanzas]
    if len(lengths) == 1:
        return 0.8

    try:
        cv = statistics.stdev(lengths) / statistics.mean(lengths)
    except statistics.StatisticsError:
        return 0.7

    return max(0.3, 1.0 - cv)
