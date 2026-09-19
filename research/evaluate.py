"""Evaluate JSONL research bundles against independently reviewed gold readings.

Both files use the app's exported JSONL schema. Join by content_hash, never line order.
Splits are deterministic by poem identity, preventing line-level leakage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def read_bundles(path: Path):
    result = {}
    for line in path.read_text("utf-8-sig").splitlines():
        if not line.strip():
            continue
        data = json.loads(line)
        key = data["result"]["document"]["content_hash"]
        if key in result:
            raise ValueError("同一文本出现多个读法，请为本次评测明确选择一个 gold / prediction")
        result[key] = data
    return result


def poem_split(bundle: dict, seed: str = "poetry-v1") -> str:
    # Stable authored identity keeps revised texts together. Content is used for anonymous poems.
    poem = bundle["poem"]
    identity = poem.get("id") or f"{poem.get('author', '')}:{poem.get('title', '')}"
    value = int(hashlib.sha256((seed + identity).encode()).hexdigest()[:8], 16) % 100
    return "train" if value < 70 else "dev" if value < 85 else "test"


def evaluate(gold: dict, predicted: dict, split: str = "all") -> dict:
    if set(gold) != set(predicted):
        raise ValueError("Gold 与预测的文本集合不一致，不能静默跳过缺失诗篇")
    counts = {mode: {level: [0, 0, 0] for level in (1, 2, 3)} for mode in ("exact", "at_least")}
    modifications = 0
    total_chars = 0
    evaluated = []
    for key, reference in gold.items():
        if split != "all" and poem_split(reference) != split:
            continue
        expected = reference["result"]
        actual = predicted[key]["result"]
        if expected["document"]["text"] != actual["document"]["text"]:
            raise ValueError("匹配的哈希记录包含不同原文")
        ids = {c["id"] for c in expected["document"]["characters"] if c["han_index"] is not None}
        a = {b["character_id"]: b["level"] for b in expected["effective_boundaries"]}
        b = {b["character_id"]: b["level"] for b in actual["effective_boundaries"]}
        if not (a.keys() | b.keys()) <= ids:
            raise ValueError("边界引用无效字符")
        total_chars += len(ids)
        modifications += sum(a.get(cid, 0) != b.get(cid, 0) for cid in ids)
        for mode, levels in counts.items():
            for level, values in levels.items():
                target = {
                    cid
                    for cid in ids
                    if (a.get(cid, 0) == level if mode == "exact" else a.get(cid, 0) >= level)
                }
                output = {
                    cid
                    for cid in ids
                    if (b.get(cid, 0) == level if mode == "exact" else b.get(cid, 0) >= level)
                }
                values[0] += len(target & output)
                values[1] += len(output - target)
                values[2] += len(target - output)
        evaluated.append(
            {
                "content_hash": key,
                "poem_id": reference["poem"].get("id"),
                "split": poem_split(reference),
            }
        )
    report = {}
    for mode, levels in counts.items():
        report[mode] = {}
        for level, (tp, fp, fn) in levels.items():
            p = tp / (tp + fp) if tp + fp else 0
            r = tp / (tp + fn) if tp + fn else 0
            report[mode][f"B{level}"] = {
                "precision": p,
                "recall": r,
                "f1": 2 * p * r / (p + r) if p + r else 0,
                "tp": tp,
                "fp": fp,
                "fn": fn,
            }
    return {
        "poems": evaluated,
        "boundary_metrics": report,
        "character_count": total_chars,
        "boundary_edits_required": modifications,
        "edits_per_100_han": 100 * modifications / total_chars if total_chars else 0,
        "note": "Zero denominators use 0. Results describe only the supplied reviewed corpus; no literary quality score.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--predicted", type=Path, required=True)
    parser.add_argument("--split", choices=["all", "train", "dev", "test"], default="all")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = evaluate(read_bundles(args.gold), read_bundles(args.predicted), args.split)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(f"Evaluated {len(report['poems'])} poems; report: {args.output}")
