from __future__ import annotations

import csv
import io
import json
from xml.etree.ElementTree import Element, SubElement, tostring

CONTOURS = {1: [5, 5], 2: [3, 5], 3: [2, 1, 4], 4: [5, 1]}


def metric_csv(bundle: dict) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "poem",
            "revision_id",
            "run_id",
            "reading_id",
            "metric",
            "value",
            "unit",
            "definition",
            "configuration",
            "provenance",
        ]
    )
    title = bundle["poem"]["title"]
    if title.startswith(("=", "+", "-", "@")):
        title = "'" + title
    for metric in bundle["result"]["metrics"]:
        writer.writerow(
            [
                title,
                bundle["revision"]["id"],
                bundle["run_id"],
                bundle.get("reading_id", ""),
                metric["key"],
                json.dumps(metric["value"], ensure_ascii=False),
                metric["unit"],
                metric["definition"],
                json.dumps(bundle["result"]["options"], ensure_ascii=False),
                json.dumps(bundle["result"]["provenance"], ensure_ascii=False),
            ]
        )
    return "\ufeff" + stream.getvalue()


def figure_svg(bundle: dict) -> str:
    result = bundle["result"]
    chars = {c["id"]: c for c in result["document"]["characters"]}
    tones = {p["character_id"]: p for p in result["effective_pronunciations"]}
    boundaries = {b["character_id"]: b for b in result["effective_boundaries"]}
    width = max(
        900, max((len(line["character_ids"]) for line in result["lines"]), default=0) * 30 + 180
    )
    height = 130 + len(result["lines"]) * 115
    root = Element(
        "svg",
        xmlns="http://www.w3.org/2000/svg",
        width=str(width),
        height=str(height),
        viewBox=f"0 0 {width} {height}",
    )
    SubElement(root, "metadata").text = json.dumps(bundle, ensure_ascii=False)
    SubElement(root, "rect", width="100%", height="100%", fill="#faf9f5")

    def text(x, y, value, size=16, color="#283c32"):
        node = SubElement(
            root,
            "text",
            x=str(x),
            y=str(y),
            fill=color,
            attrib={
                "font-family": "Microsoft YaHei, Noto Sans CJK SC, sans-serif",
                "font-size": str(size),
            },
        )
        node.text = value

    text(36, 40, bundle["poem"]["title"], 25)
    text(36, 68, "声调示意 · 非实测音高 | " + result["provenance"]["boundary_provider"], 13)
    previous = None
    for row, line in enumerate(result["lines"]):
        y = 115 + row * 115
        if previous != line["stanza_id"]:
            SubElement(
                root,
                "line",
                x1="36",
                x2=str(width - 36),
                y1=str(y - 24),
                y2=str(y - 24),
                stroke="#d9dfd7",
            )
        previous = line["stanza_id"]
        text(36, y, str(row + 1), 13, "#849184")
        for j, cid in enumerate(line["character_ids"]):
            x = 74 + j * 30
            text(
                x,
                y,
                chars[cid]["text"],
                18,
                line["rhyme_color"] if cid == line["tail_id"] else "#283c32",
            )
            p = tones.get(cid, {})
            tone = (
                p.get("surface_tone")
                if result["options"]["tone_mode"] == "sandhi"
                else p.get("tone")
            )
            contour = CONTOURS.get(tone)
            if contour:
                points = " ".join(
                    f"{x + k * 20 / (len(contour) - 1)},{y + 50 - v * 6}"
                    for k, v in enumerate(contour)
                )
                SubElement(
                    root,
                    "polyline",
                    points=points,
                    fill="none",
                    stroke="#3f7563",
                    attrib={"stroke-width": "2"},
                )
            else:
                text(x + 5, y + 32, "·" if tone == 5 else "?", 12)
            if boundaries.get(cid, {}).get("level", 0) >= result["options"]["boundary_level"]:
                SubElement(
                    root,
                    "line",
                    x1=str(x + 25),
                    x2=str(x + 25),
                    y1=str(y - 15),
                    y2=str(y + 40),
                    stroke="#b99455",
                    attrib={"stroke-dasharray": "3 3"},
                )
        text(74, y + 72, line["rhythm"] + "    韵组 " + line["rhyme_label"], 13, "#778577")
    text(
        36,
        height - 14,
        f"文本版本 {bundle['revision']['id'][:8]} · 分析 {bundle['run_id'][:8]}",
        11,
    )
    return tostring(root, encoding="unicode")
