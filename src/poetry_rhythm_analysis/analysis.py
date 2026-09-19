from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from importlib.metadata import version

from .domain import (
    AnalysisOptions,
    AnalysisResult,
    Annotations,
    Boundary,
    Document,
    Metric,
    Predictions,
    Repetition,
    RhymeGroup,
    RhythmLine,
)
from .providers import DictionaryPronunciation, ProviderSet, RuleBoundaries, pronunciation

TONGYUN_VERSION = "GF0020-2019-appmap-1"
TONGYUN_SOURCE = "https://hudong.moe.gov.cn/jyb_sjzl/ziliao/A19/202111/t20211118_580734.html"
TONGYUN = {
    "一啊": "a ia ua",
    "二喔": "o uo",
    "三鹅": "e ie ve üe",
    "四衣": "i -i",
    "五乌": "u",
    "六迂": "v ü",
    "七哀": "ai uai",
    "八欸": "ei ui uei",
    "九熬": "ao iao",
    "十欧": "ou iu iou",
    "十一安": "an ian uan van üan",
    "十二恩": "en in un uen vn ün",
    "十三昂": "ang iang uang",
    "十四英": "eng ing ueng",
    "十五雍": "ong iong",
    "十六儿": "er",
}
FINAL_GROUP = {final: group for group, values in TONGYUN.items() for final in values.split()}
COLORS = ["#bd593f", "#36799a", "#628747", "#956cb0", "#b68b28", "#319080"]


def analyze(
    document: Document, options: AnalysisOptions | None = None, providers: ProviderSet | None = None
) -> AnalysisResult:
    options = options or AnalysisOptions()
    if providers is None:
        if options.boundary_provider != "rules" or options.pronunciation_provider != "dictionary":
            raise ValueError("请求的模型必须由应用服务显式加载")
        providers = ProviderSet(RuleBoundaries(), DictionaryPronunciation())
    predictions = Predictions(
        boundaries=providers.boundaries.predict(document),
        pronunciations=providers.pronunciation.predict(document),
        provenance={
            "boundary_provider": providers.boundaries.name,
            "boundary_version": providers.boundaries.version,
            "pronunciation_provider": providers.pronunciation.name,
            "pronunciation_version": providers.pronunciation.version,
        },
        warnings=["声调图为文字推导的示意，不是实测音高。"],
        token_windows=getattr(providers.boundaries, "token_windows", []),
    )
    if options.boundary_provider == "rules":
        predictions.warnings.append("停顿来自可解释规则，未使用预训练模型。")
    predictions.provenance["jieba_version"] = version("jieba")
    predictions.provenance["dictionary_version"] = version("pypinyin")
    for name, provider in (
        ("boundary", providers.boundaries),
        ("pronunciation", providers.pronunciation),
    ):
        manifest = getattr(provider, "manifest", None)
        if manifest:
            predictions.provenance[f"{name}_manifest_sha256"] = hashlib.sha256(
                json.dumps(manifest.model_dump(), sort_keys=True).encode()
            ).hexdigest()
            predictions.provenance[f"{name}_model_source"] = manifest.source
            predictions.provenance[f"{name}_runtime"] = manifest.runtime
    if options.reading_mode == "classical":
        predictions.warnings.append("古诗模式使用普通话今音，不提供历史平仄或格律合规结论。")
    return derive(document, predictions, Annotations(), options)


def validate_annotations(document: Document, annotations: Annotations) -> None:
    ids = {c.id for c in document.characters if c.han_index is not None}
    for cid, level in annotations.boundaries.items():
        if cid not in ids or isinstance(level, bool) or level not in range(4):
            raise ValueError(f"无效边界：{cid}")
    valid_finals = set(FINAL_GROUP) | {"m", "n", "ng", "ê"}
    for cid, value in annotations.pronunciations.items():
        p = pronunciation(cid, value, "manual")
        if cid not in ids or not p.pinyin or p.final not in valid_finals:
            raise ValueError(f"无效读音：{cid}，请填写带调号的拼音，例如 qi3")


def derive(
    document: Document, predictions: Predictions, annotations: Annotations, options: AnalysisOptions
) -> AnalysisResult:
    validate_annotations(document, annotations)
    characters = {c.id: c for c in document.characters}
    han = [c for c in document.characters if c.han_index is not None]
    han_ids = {c.id for c in han}
    for items in (predictions.boundaries, predictions.pronunciations):
        ids = [item.character_id for item in items]
        if len(ids) != len(set(ids)) or not set(ids) <= han_ids:
            raise ValueError("预测中的字符标识重复或不属于当前原文")
    if {p.character_id for p in predictions.pronunciations} != han_ids:
        raise ValueError("注音结果必须逐字覆盖原文汉字；无法注音时需明确标记未知")
    boundaries = {b.character_id: b.model_copy(deep=True) for b in predictions.boundaries}
    for cid, level in annotations.boundaries.items():
        boundaries[cid] = Boundary(character_id=cid, level=level, source="manual")
    pronunciations = {p.character_id: p.model_copy(deep=True) for p in predictions.pronunciations}
    for cid, value in annotations.pronunciations.items():
        pronunciations[cid] = pronunciation(cid, value, "manual")
    # Conservative, explicitly named sandhi rules, scoped to adjacent Han without B2+.
    for p in pronunciations.values():
        p.surface_tone, p.sandhi_rule = p.tone, None
    for i, c in enumerate(han[:-1]):
        nxt = han[i + 1]
        p, q = pronunciations.get(c.id), pronunciations.get(nxt.id)
        if not p or not q or nxt.offset != c.offset + 1:
            continue
        if c.id in boundaries and boundaries[c.id].level >= 2:
            continue
        if p.tone == 3 and q.tone == 3:
            prev_three = (
                i > 0
                and han[i - 1].offset == c.offset - 1
                and pronunciations[han[i - 1].id].tone == 3
            )
            next_three = (
                i + 2 < len(han)
                and han[i + 2].offset == nxt.offset + 1
                and pronunciations[han[i + 2].id].tone == 3
            )
            if not prev_three and not next_three:
                p.surface_tone, p.sandhi_rule = 2, "双音节三声变调"
        elif c.text == "不" and p.tone == 4 and q.tone == 4:
            p.surface_tone, p.sandhi_rule = 2, "不在四声前变二声"
        elif c.text == "一" and p.tone == 1 and q.tone in (1, 2, 3, 4):
            if c.offset == 0 or document.text[c.offset - 1] != "第":
                p.surface_tone, p.sandhi_rule = (2 if q.tone == 4 else 4), "一的连读变调"
    lines = []
    groups = defaultdict(list)
    for line in document.lines:
        ids = [cid for cid in line.character_ids if characters[cid].han_index]
        lengths, count, segmented = [], 0, ""
        for cid in line.character_ids:
            c = characters[cid]
            segmented += c.text
            if c.han_index is not None:
                count += 1
                b = boundaries.get(cid)
                if b and b.level >= options.boundary_level and cid != (ids[-1] if ids else None):
                    if count:
                        lengths.append(count)
                    count = 0
                    segmented += "//" if b.level == 3 else "/"
        if count:
            lengths.append(count)
        # Unknown final Han must not silently move the rhyme foot to an earlier character.
        tail = ids[-1] if ids and pronunciations[ids[-1]].final else None
        final = pronunciations[tail].final if tail else None
        key = FINAL_GROUP.get(final) if options.rhyme_system == "tongyun" else final
        rl = RhythmLine(
            line_id=line.id,
            stanza_id=line.stanza_id,
            text=line.text,
            segmented_text=segmented,
            rhythm="/".join("-" * n for n in lengths),
            lengths=lengths,
            character_ids=ids,
            tail_id=tail,
            rhyme_key=key,
        )
        lines.append(rl)
        if key:
            groups[(line.stanza_id if options.rhyme_scope == "stanza" else "poem", key)].append(rl)
    rhyme_groups = []
    for (scope, key), members in groups.items():
        if len(members) < 2:
            continue
        index = len(rhyme_groups)
        label = _letters(index)
        color = COLORS[index % len(COLORS)]
        for member in members:
            member.rhyme_label, member.rhyme_color = label, color
        tails = [m.tail_id for m in members]
        rhyme_groups.append(
            RhymeGroup(
                id=f"{scope}:{key}",
                key=key,
                label=label,
                color=color,
                character_ids=tails,
                line_ids=[m.line_id for m in members],
                same_character=len({characters[cid].text for cid in tails}) == 1,
            )
        )
    repetitions = _repetitions(document, lines)
    line_lengths = [len(line.character_ids) for line in lines]
    group_lengths = [n for line in lines for n in line.lengths]
    rhymed = sum(len(g.line_ids) for g in rhyme_groups)
    same_tail_pairs = 0
    different_tail_pairs = 0
    for group in rhyme_groups:
        counts = Counter(characters[cid].text for cid in group.character_ids)
        same = sum(count * (count - 1) // 2 for count in counts.values())
        same_tail_pairs += same
        different_tail_pairs += len(group.line_ids) * (len(group.line_ids) - 1) // 2 - same
    eligible = sum(bool(line.tail_id) for line in lines)
    tone_counts = Counter(
        str(p.surface_tone if options.tone_mode == "sandhi" else p.tone) if p.tone else "unknown"
        for p in pronunciations.values()
    )
    effective = [b for b in boundaries.values() if b.level >= options.boundary_level]
    metrics = [
        Metric(
            key="same_tail_pairs",
            label="同字韵脚复现",
            value=same_tail_pairs,
            unit="对",
            definition="重复韵组内，韵脚汉字相同的诗行对数。",
            character_ids=[cid for g in rhyme_groups for cid in g.character_ids],
        ),
        Metric(
            key="different_tail_pairs",
            label="不同字同韵",
            value=different_tail_pairs,
            unit="对",
            definition="重复韵组内，韵脚汉字不同但归入同韵的诗行对数。",
            character_ids=[cid for g in rhyme_groups for cid in g.character_ids],
        ),
        Metric(
            key="han_count",
            label="汉字数",
            value=len(han),
            unit="字",
            definition="原文中汉字的数量；标点、空白和其他文字不计入。",
            character_ids=[c.id for c in han],
        ),
        Metric(
            key="line_lengths",
            label="行长分布",
            value=line_lengths,
            unit="字",
            definition="各诗行的汉字数，保留原诗行顺序。",
            character_ids=[c.id for c in han],
        ),
        Metric(
            key="group_lengths",
            label="节奏组长度",
            value=group_lengths,
            unit="字",
            definition="按当前显示边界等级划分的各组汉字数。",
            character_ids=[c.id for c in han],
        ),
        Metric(
            key="boundary_density",
            label="边界密度",
            value=round(len(effective) / len(han), 4) if han else 0,
            unit="边界/字",
            definition="达到所选等级的边界数除以汉字数，包含句末边界。",
            character_ids=[b.character_id for b in effective],
        ),
        Metric(
            key="rhyme_coverage",
            label="重复韵组覆盖率",
            value=round(rhymed / eligible, 4) if eligible else 0,
            unit="比例",
            definition="属于至少两行同韵组的行数，除以可识别尾音的行数；孤立韵脚不算重复押韵。",
            character_ids=[cid for g in rhyme_groups for cid in g.character_ids],
        ),
        Metric(
            key="tone_distribution",
            label="声调分布",
            value=dict(tone_counts),
            unit="字",
            definition="当前声调模式的调类计数；5 是轻声，unknown 是无法识别。",
            character_ids=[c.id for c in han],
        ),
        Metric(
            key="rhythm_recurrence",
            label="节奏复现行数",
            value=sum(len(r.occurrences) for r in repetitions if r.kind == "rhythm"),
            unit="行",
            definition="与至少另一行具有完全相同节奏组长度序列的行数。",
            character_ids=[
                cid
                for r in repetitions
                if r.kind == "rhythm"
                for occurrence in r.occurrences
                for cid in occurrence
            ],
        ),
    ]
    return AnalysisResult(
        document=document,
        options=options,
        predictions=predictions,
        annotations=annotations,
        effective_boundaries=sorted(
            boundaries.values(), key=lambda b: characters[b.character_id].offset
        ),
        effective_pronunciations=list(pronunciations.values()),
        lines=lines,
        rhyme_groups=rhyme_groups,
        repetitions=repetitions,
        metrics=metrics,
        provenance={
            **predictions.provenance,
            "engine": "2.0",
            "rhyme_table": TONGYUN_VERSION,
            "rhyme_source": TONGYUN_SOURCE,
            "sandhi_rules": "conservative-1",
        },
    )


def _letters(index: int) -> str:
    result = ""
    while True:
        index, remainder = divmod(index, 26)
        result = chr(65 + remainder) + result
        if index == 0:
            return result
        index -= 1


def _repetitions(document: Document, lines: list[RhythmLine]) -> list[Repetition]:
    chars = {c.id: c for c in document.characters}
    result = []
    patterns = defaultdict(list)
    texts = defaultdict(list)
    starts, ends = defaultdict(list), defaultdict(list)
    for line in lines:
        ids = line.character_ids
        if ids:
            patterns[tuple(line.lengths)].append(ids)
        if len(ids) >= 2:
            starts["".join(chars[c].text for c in ids[:2])].append(ids[:2])
            ends["".join(chars[c].text for c in ids[-2:])].append(ids[-2:])
        for size in range(2, min(8, len(ids)) + 1):
            for pos in range(len(ids) - size + 1):
                group = ids[pos : pos + size]
                if chars[group[-1]].offset - chars[group[0]].offset == size - 1:
                    texts["".join(chars[c].text for c in group)].append(group)
    for pattern, occurrences in patterns.items():
        if len(occurrences) > 1:
            result.append(
                Repetition(
                    kind="rhythm", value="+".join(map(str, pattern)), occurrences=occurrences
                )
            )
    for kind, groups in (("line_start", starts), ("line_end", ends)):
        result.extend(
            Repetition(kind=kind, value=v, occurrences=o) for v, o in groups.items() if len(o) > 1
        )
    selected: list[list[str]] = []
    for value, occurrences in sorted(texts.items(), key=lambda x: (-len(x[0]), x[0])):
        if len(occurrences) < 2:
            continue
        if all(any(set(o) <= set(existing) for existing in selected) for o in occurrences):
            continue
        result.append(Repetition(kind="text", value=value, occurrences=occurrences))
        selected.extend(occurrences)
        if sum(r.kind == "text" for r in result) >= 30:
            break
    return result
