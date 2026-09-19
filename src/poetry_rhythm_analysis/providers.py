from __future__ import annotations

import hashlib
import logging
import re
from importlib.metadata import version
from pathlib import Path
from typing import Protocol

import jieba
import jieba.posseg
from pypinyin import Style, lazy_pinyin
from pypinyin.contrib.tone_convert import to_finals

from .domain import Boundary, Document, ModelManifest, Pronunciation

jieba.setLogLevel(logging.ERROR)


class BoundaryPredictor(Protocol):
    name: str
    version: str

    def predict(self, document: Document) -> list[Boundary]: ...


class PronunciationProvider(Protocol):
    name: str
    version: str

    def predict(self, document: Document) -> list[Pronunciation]: ...


def pronunciation(cid: str, value: str, source: str) -> Pronunciation:
    value = value.lower().replace("ü", "v").strip()
    if not re.fullmatch(r"[a-zv]+[1-5]", value):
        return Pronunciation(character_id=cid, source=source)
    final = to_finals(value, strict=True)
    if not final:
        return Pronunciation(character_id=cid, source=source)
    return Pronunciation(
        character_id=cid,
        pinyin=value,
        tone=int(value[-1]),
        final=final,
        surface_tone=int(value[-1]),
        source=source,
    )


class DictionaryPronunciation:
    name, version = "pypinyin-context", version("pypinyin")

    def predict(self, document: Document) -> list[Pronunciation]:
        chars = {c.id: c for c in document.characters}
        result = []
        for line in document.lines:
            values = lazy_pinyin(
                line.text, style=Style.TONE3, neutral_tone_with_five=True, errors=lambda s: list(s)
            )
            if len(values) != len(line.character_ids):
                raise ValueError("注音长度与原文不一致，已停止以避免错位")
            for cid, value in zip(line.character_ids, values, strict=True):
                if chars[cid].han_index is not None:
                    result.append(pronunciation(cid, value, self.name))
        return result


class RuleBoundaries:
    name, version = "rules", "2.0"

    def predict(self, document: Document) -> list[Boundary]:
        chars = {c.id: c for c in document.characters}
        result: dict[str, Boundary] = {}
        for line in document.lines:
            words = list(jieba.posseg.cut(line.text))
            total_han = sum(chars[cid].han_index is not None for cid in line.character_ids)
            position, previous_break, seen_han = 0, 0, 0
            for index, word in enumerate(words):
                seen_han += sum(
                    chars[f"c{line.start + position + j}"].han_index is not None
                    for j in range(len(word.word))
                )
                position += len(word.word)
                cid = f"c{line.start + position - 1}"
                if cid not in chars or chars[cid].han_index is None:
                    continue
                if index == len(words) - 1:
                    continue  # A visual line ending is not an acoustic boundary.
                right = words[index + 1]
                level = 1
                remaining = total_han - seen_han
                enough = seen_han - previous_break >= 2 and remaining >= 2
                semantic = (
                    right.word in {"从", "向", "在", "却", "但是", "而", "于是", "把", "被"}
                    or (word.flag.startswith(("n", "r")) and right.flag.startswith(("v", "p")))
                    or word.word.endswith(("之后", "以后", "之前", "后", "了"))
                )
                if enough and (semantic or seen_han - previous_break >= 5):
                    level, previous_break = 2, seen_han
                result[cid] = Boundary(character_id=cid, level=level, source=self.name)
            previous_han = None
            for cid in line.character_ids:
                c = chars[cid]
                if c.han_index is not None:
                    previous_han = cid
                elif c.text in "，,；;：:。！？!?" and previous_han:
                    strong = c.text in "。！？!?"
                    result[previous_han] = Boundary(
                        character_id=previous_han,
                        level=3 if strong else 2,
                        utterance_end=strong,
                        source=self.name,
                    )
        return list(result.values())


def load_manifest(directory: Path) -> ModelManifest:
    manifest = ModelManifest.model_validate_json((directory / "manifest.json").read_text("utf-8"))
    if not manifest.files:
        raise ValueError("模型清单没有校验文件")
    root = directory.resolve()
    for filename, expected in manifest.files.items():
        path = (root / filename).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"模型文件缺失或路径无效：{filename}")
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"模型文件校验失败：{filename}")
    return manifest


class ErnieBoundaries:
    name = "ernie"

    def __init__(self, directory: Path):
        import onnxruntime as ort

        self.manifest = load_manifest(directory)
        if self.manifest.runtime not in ("onnx", "paddle-subprocess"):
            raise ValueError("该模型包不是支持的 ERNIE 模型")
        self.version = self.manifest.version
        self.vocab = {
            word.strip(): i
            for i, word in enumerate((directory / "vocab.txt").read_text("utf-8").splitlines())
        }
        if self.manifest.runtime == "onnx":
            self.session = ort.InferenceSession(
                str(directory / "model.onnx"), providers=["CPUExecutionProvider"]
            )
        else:
            from .paddle_bridge import PaddleSession

            self.session = PaddleSession(directory)

    def predict(self, document: Document) -> list[Boundary]:
        import numpy as np

        result = []
        self.token_windows = []
        # Upstream clean_text retains ASCII letters/digits and U+4E00..U+9FA5.
        # One character is supplied per word; ASCII is lowercased. Other codepoints
        # remain in the source document, with explicit B0 for unsupported Han.
        for sid in document.stanza_ids:
            stanza = [c for c in document.characters if c.stanza_id == sid]
            chars = [c for c in stanza if re.fullmatch(r"[A-Za-z0-9\u4e00-\u9fa5]", c.text)]
            unsupported = [c for c in stanza if c.han_index and c not in chars]
            result.extend(
                Boundary(character_id=c.id, level=0, source="ernie-unsupported", raw_label=None)
                for c in unsupported
            )
            capacity = self.manifest.max_tokens - 2
            overlap = min(32, capacity // 3)
            scores: dict[int, tuple[int, object]] = {}
            for start in range(0, len(chars), capacity - overlap):
                window = chars[start : start + capacity]
                ids = (
                    [self.vocab["[CLS]"]]
                    + [self.vocab.get(c.text.lower(), self.vocab["[UNK]"]) for c in window]
                    + [self.vocab["[SEP]"]]
                )
                self.token_windows.append(
                    {
                        "stanza_id": sid,
                        "input_ids": ids,
                        "character_ids": [None] + [c.id for c in window] + [None],
                    }
                )
                x = np.array([ids], dtype=np.int64)
                feed = {}
                for inp in self.session.get_inputs():
                    if inp.name == "input_ids":
                        feed[inp.name] = x
                    elif inp.name == "attention_mask":
                        feed[inp.name] = np.ones_like(x)
                    elif inp.name == "position_ids":
                        feed[inp.name] = np.arange(len(ids), dtype=np.int64)[None, :]
                    else:
                        feed[inp.name] = np.zeros_like(x)
                logits = np.asarray(self.session.run(None, feed)[0]).reshape(len(ids), -1)
                for j in range(len(window)):
                    centrality = min(j + 1, len(window) - j)
                    if start + j not in scores or centrality > scores[start + j][0]:
                        scores[start + j] = (centrality, logits[j + 1])
                if start + len(window) == len(chars):
                    break
            for index, (_, logits) in sorted(scores.items()):
                if not chars[index].han_index:
                    continue
                raw = int(np.argmax(logits))
                probs = np.exp(logits - np.max(logits))
                probs /= probs.sum()
                level = self.manifest.labels.get(str(raw))
                if level is None:
                    raise ValueError(f"缺少模型标签映射：{raw}")
                result.append(
                    Boundary(
                        character_id=chars[index].id,
                        level=level,
                        utterance_end=raw == 4,
                        source=self.name,
                        raw_label=str(raw),
                        probability=float(probs[raw]),
                    )
                )
        return result


class G2PWPronunciation:
    name = "g2pw"

    def __init__(self, directory: Path):
        self.manifest = load_manifest(directory)
        self.version = self.manifest.version
        # All assets must be local; transformers must never auto-download at inference.
        import os

        os.environ["HF_HUB_OFFLINE"] = "1"
        from g2pw import G2PWConverter

        if not (directory / "model" / "version").is_file():
            raise ValueError("g2pW 模型包缺少 version 文件，请重新安装；推理不会自动下载")
        self.converter = G2PWConverter(
            model_dir=str(directory / "model"),
            model_source=str(directory / "bert"),
            style="pinyin",
            enable_non_tradional_chinese=True,
        )
        self.converter.num_workers = 0  # Keep all model work in the single model process.
        self.converter.batch_size = 8

    def predict(self, document: Document) -> list[Pronunciation]:
        result = []
        fallback = {p.character_id: p for p in DictionaryPronunciation().predict(document)}
        for sid in document.stanza_ids:
            stanza_chars = [c for c in document.characters if c.stanza_id == sid]
            start, end = stanza_chars[0].offset, stanza_chars[-1].offset + 1
            values = self.converter(document.text[start:end])[0]
            if len(values) != end - start:
                raise ValueError("g2pW 输出与原文长度不一致")
            for c in stanza_chars:
                if c.han_index is not None:
                    value = values[c.offset - start]
                    p = pronunciation(c.id, value or "", self.name)
                    result.append(p if p.pinyin else fallback[c.id])
        return result


class ProviderSet:
    def __init__(self, boundaries: BoundaryPredictor, pronunciation: PronunciationProvider):
        self.boundaries = boundaries
        self.pronunciation = pronunciation
