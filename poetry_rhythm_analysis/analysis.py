from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from pypinyin import Style, lazy_pinyin

from .models import CharacterTone, LineAnalysis, PoemAnalysis, StanzaAnalysis


_PAUSE_PUNCTUATION = set("，,。.?？；;：:！!、")
_FUNCTION_WORDS = set("的地得了着过而与和并从向在对把被为让将又却但若如因")
_PREFIX_HINTS = (
    "从",
    "在",
    "向",
    "把",
    "被",
    "与",
    "和",
    "而",
    "但",
    "却",
    "并",
    "为",
    "让",
    "将",
    "又",
)
_RHYME_COLORS = [
    "#c0392b",
    "#2980b9",
    "#27ae60",
    "#8e44ad",
    "#d35400",
    "#16a085",
    "#2c3e50",
    "#7f8c8d",
    "#f39c12",
    "#c2185b",
]


def analyze_poem(text: str) -> PoemAnalysis:
    stanzas_raw = split_stanzas(text)
    stanzas: list[StanzaAnalysis] = []
    all_tone_points: list[CharacterTone] = []
    stanza_start_positions: list[int] = []

    global_index = 0
    for stanza_index, stanza_lines in enumerate(stanzas_raw, start=1):
        line_analyses: list[LineAnalysis] = []
        stanza_start_added = False

        for raw_line in stanza_lines:
            line_analysis, line_tones = analyze_line(raw_line, global_index)
            if line_tones:
                global_index = line_tones[-1].global_index + 1
                if not stanza_start_added:
                    stanza_start_positions.append(line_tones[0].global_index + 1)
                    stanza_start_added = True
            line_analyses.append(line_analysis)
            all_tone_points.extend(line_tones)

        stanzas.append(
            StanzaAnalysis(
                index=stanza_index,
                raw_lines=stanza_lines,
                line_analyses=line_analyses,
            )
        )

    rhyme_colors = build_rhyme_colors(stanzas)
    for stanza in stanzas:
        for line in stanza.line_analyses:
            if line.rhyme_key:
                line.rhyme_color = rhyme_colors[line.rhyme_key]

    return PoemAnalysis(
        original_text=text,
        stanzas=stanzas,
        all_tone_points=all_tone_points,
        rhyme_colors=rhyme_colors,
        stanza_start_positions=stanza_start_positions,
    )


def split_stanzas(text: str) -> list[list[str]]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    stanzas: list[list[str]] = []
    for block in re.split(r"\n\s*\n", normalized.strip()):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if lines:
            stanzas.append(lines)
    return stanzas


def analyze_line(
    raw_line: str, global_index_start: int
) -> tuple[LineAnalysis, list[CharacterTone]]:
    cleaned_line = raw_line.strip()
    if not cleaned_line:
        return (
            LineAnalysis(
                raw_text=raw_line, segments=[], segmented_text="", rhythm_text=""
            ),
            [],
        )

    segments = segment_line(cleaned_line)
    segmented_text = "/".join(segments)
    rhythm_text = "/".join(
        "".join("-" for ch in segment if is_visible_character(ch))
        for segment in segments
    )

    tone_points: list[CharacterTone] = []
    cumulative_score = 0.0
    global_index = global_index_start
    chinese_characters = [char for char in cleaned_line if is_visible_character(char)]

    for character in chinese_characters:
        pinyin = lazy_pinyin(character, style=Style.NORMAL, errors="ignore")
        pinyin_text = pinyin[0] if pinyin else character
        tone_number = get_tone_number(character)
        tone_score = tone_to_score(tone_number)
        cumulative_score += tone_score
        tone_points.append(
            CharacterTone(
                character=character,
                pinyin=pinyin_text,
                tone_number=tone_number,
                tone_label=tone_to_label(tone_number),
                tone_score=tone_score,
                cumulative_score=cumulative_score,
                global_index=global_index,
            )
        )
        global_index += 1

    rhyme_key = get_rhyme_key(cleaned_line)
    analysis = LineAnalysis(
        raw_text=cleaned_line,
        segments=segments,
        segmented_text=segmented_text,
        rhythm_text=rhythm_text,
        tone_points=tone_points,
        rhyme_key=rhyme_key,
    )
    return analysis, tone_points


def segment_line(line: str) -> list[str]:
    if any(punct in line for punct in _PAUSE_PUNCTUATION):
        parts = [
            part.strip()
            for part in re.split(r"[，,。.?？；;：:！!、]+", line)
            if part.strip()
        ]
        if len(parts) > 1:
            return parts

    visible_chars = [char for char in line if is_visible_character(char)]
    if len(visible_chars) <= 4:
        return ["".join(visible_chars)]

    cut_index = choose_best_cut_index(visible_chars)
    if cut_index is None:
        return ["".join(visible_chars)]

    first = "".join(visible_chars[:cut_index])
    second = "".join(visible_chars[cut_index:])
    if not first or not second:
        return ["".join(visible_chars)]
    return [first, second]


def choose_best_cut_index(chars: list[str]) -> int | None:
    length = len(chars)
    best_index: int | None = None
    best_score = float("-inf")
    target = max(2.0, length * 0.36)

    for index in range(1, length):
        left_length = index
        right_length = length - index
        if left_length < 2 or right_length < 2:
            continue

        score = -abs(index - target)
        left_char = chars[index - 1]
        right_char = chars[index]

        if left_char in _FUNCTION_WORDS:
            score += 1.5
        if right_char in _FUNCTION_WORDS:
            score += 0.8
        if right_char in _PREFIX_HINTS:
            score += 2.8
        if left_char in _PREFIX_HINTS:
            score -= 0.8
        if left_char in {"了", "着", "过", "的", "地", "得"}:
            score += 1.2
        if index in {2, 3, 4}:
            score += 0.6
        if length >= 8 and left_length in {2, 3, 4}:
            score += 0.9

        if score > best_score:
            best_score = score
            best_index = index

    return best_index


def is_visible_character(character: str) -> bool:
    return not character.isspace() and unicodedata.category(character)[0] not in {
        "P",
        "S",
    }


def get_tone_number(character: str) -> int:
    tone_text = lazy_pinyin(character, style=Style.TONE3, errors="ignore")
    if not tone_text:
        return 5
    matched = re.search(r"([1-5])$", tone_text[0])
    return int(matched.group(1)) if matched else 5


def tone_to_score(tone_number: int) -> float:
    if tone_number == 1:
        return 0.0
    if tone_number == 2:
        return 1.0
    if tone_number == 3:
        return -0.6
    if tone_number == 4:
        return -1.0
    return 0.0


def tone_to_label(tone_number: int) -> str:
    if tone_number == 1:
        return "平"
    if tone_number == 2:
        return "上"
    if tone_number in {3, 4}:
        return "下"
    return "平"


def get_rhyme_key(line: str) -> str:
    last_character = next(
        (char for char in reversed(line) if is_visible_character(char)), ""
    )
    if not last_character:
        return ""
    finals = lazy_pinyin(last_character, style=Style.FINALS, errors="ignore")
    rhyme = finals[0] if finals else ""
    if not rhyme:
        return last_character
    return rhyme.lower()


def build_rhyme_colors(stanzas: Iterable[StanzaAnalysis]) -> dict[str, str]:
    rhyme_keys: list[str] = []
    for stanza in stanzas:
        for line in stanza.line_analyses:
            if line.rhyme_key and line.rhyme_key not in rhyme_keys:
                rhyme_keys.append(line.rhyme_key)

    color_map: dict[str, str] = {}
    for index, rhyme_key in enumerate(rhyme_keys):
        color_map[rhyme_key] = _RHYME_COLORS[index % len(_RHYME_COLORS)]
    return color_map


def format_analysis_summary(analysis: PoemAnalysis) -> str:
    lines: list[str] = []
    for stanza in analysis.stanzas:
        lines.append(f"【诗节 {stanza.index}】")
        for line in stanza.line_analyses:
            if not line.raw_text:
                continue
            lines.append(f"原句：{line.raw_text}")
            lines.append(f"断句：{line.segmented_text}")
            lines.append(f"节奏：{line.rhythm_text}")
            tone_summary = "".join(
                f"{item.character}({item.tone_label})" for item in line.tone_points
            )
            if tone_summary:
                lines.append(f"平仄：{tone_summary}")
            if line.rhyme_key:
                lines.append(f"尾韵：{line.rhyme_key}")
            lines.append("")
        lines.append("─" * 32)
    return "\n".join(lines).strip()


def build_rhyme_legend(analysis: PoemAnalysis) -> str:
    if not analysis.rhyme_colors:
        return "暂无可识别的尾韵。"

    lines = ["尾韵映射："]
    for rhyme_key, color in analysis.rhyme_colors.items():
        lines.append(f"{rhyme_key} -> {color}")
    return "\n".join(lines)
