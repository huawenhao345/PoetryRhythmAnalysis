from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class CharacterTone:
    character: str
    pinyin: str
    tone_number: int
    tone_label: str
    trend_label: str
    tone_score: float
    cumulative_score: float
    global_index: int


@dataclass(slots=True)
class LineAnalysis:
    raw_text: str
    segments: list[str]
    segmented_text: str
    rhythm_text: str
    tone_points: list[CharacterTone] = field(default_factory=list)
    rhyme_key: str = ""
    rhyme_color: str = "#444444"


@dataclass(slots=True)
class StanzaAnalysis:
    index: int
    raw_lines: list[str]
    line_analyses: list[LineAnalysis]


@dataclass(slots=True)
class PoemScore:
    rhythm: float = 0.0
    tone_variation: float = 0.0
    rhyme_quality: float = 0.0
    structure: float = 0.0
    overall: float = 0.0


@dataclass(slots=True)
class PoemAnalysis:
    original_text: str
    stanzas: list[StanzaAnalysis]
    all_tone_points: list[CharacterTone]
    rhyme_colors: dict[str, str]
    stanza_start_positions: list[int]
    stanza_ranges: list[tuple[int, int]]
    score: PoemScore = field(default_factory=PoemScore)
