from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Character(Record):
    id: str
    offset: int
    text: str
    line_id: str
    stanza_id: str
    han_index: int | None = None


class PoemLine(Record):
    id: str
    stanza_id: str
    start: int
    end: int
    text: str
    character_ids: list[str]


class Document(Record):
    text: str
    content_hash: str
    characters: list[Character]
    lines: list[PoemLine]
    stanza_ids: list[str]


class AnalysisOptions(Record):
    boundary_provider: Literal["rules", "ernie"] = "rules"
    pronunciation_provider: Literal["dictionary", "g2pw"] = "dictionary"
    boundary_level: Literal[1, 2, 3] = 2
    rhyme_system: Literal["tongyun", "strict"] = "tongyun"
    rhyme_scope: Literal["stanza", "poem"] = "stanza"
    tone_mode: Literal["lexical", "sandhi"] = "lexical"
    reading_mode: Literal["modern", "classical"] = "modern"


class Boundary(Record):
    character_id: str
    level: int = Field(ge=0, le=3)
    utterance_end: bool = False
    source: str
    raw_label: str | None = None
    probability: float | None = None


class Pronunciation(Record):
    character_id: str
    pinyin: str | None = None
    tone: int | None = Field(default=None, ge=1, le=5)
    final: str | None = None
    surface_tone: int | None = Field(default=None, ge=1, le=5)
    sandhi_rule: str | None = None
    source: str


class Predictions(Record):
    boundaries: list[Boundary]
    pronunciations: list[Pronunciation]
    provenance: dict[str, str]
    warnings: list[str] = Field(default_factory=list)
    token_windows: list[dict] = Field(default_factory=list)


class Annotations(Record):
    # Presence is meaningful: 0 explicitly removes an automatic boundary.
    boundaries: dict[str, StrictInt] = Field(default_factory=dict)
    pronunciations: dict[str, str] = Field(default_factory=dict)


class RhythmLine(Record):
    line_id: str
    stanza_id: str
    text: str
    segmented_text: str
    rhythm: str
    lengths: list[int]
    character_ids: list[str]
    tail_id: str | None = None
    rhyme_key: str | None = None
    rhyme_label: str = "x"
    rhyme_color: str = "#89918b"


class RhymeGroup(Record):
    id: str
    key: str
    label: str
    color: str
    character_ids: list[str]
    line_ids: list[str]
    same_character: bool


class Repetition(Record):
    kind: Literal["text", "rhythm", "line_start", "line_end"]
    value: str
    occurrences: list[list[str]]


class Metric(Record):
    key: str
    label: str
    value: float | int | list[int] | dict[str, int]
    unit: str
    definition: str
    character_ids: list[str] = Field(default_factory=list)


class AnalysisResult(Record):
    schema_version: int = 1
    document: Document
    options: AnalysisOptions
    predictions: Predictions
    annotations: Annotations
    effective_boundaries: list[Boundary]
    effective_pronunciations: list[Pronunciation]
    lines: list[RhythmLine]
    rhyme_groups: list[RhymeGroup]
    repetitions: list[Repetition]
    metrics: list[Metric]
    provenance: dict[str, str]


class ModelManifest(Record):
    id: str
    name: str
    version: str
    source: str
    runtime: Literal["onnx", "paddle-subprocess", "g2pw"]
    files: dict[str, str]  # relative filename -> SHA256
    labels: dict[str, int] = Field(default_factory=dict)
    max_tokens: int = Field(default=100, ge=8, le=512)
    notes: str = ""
