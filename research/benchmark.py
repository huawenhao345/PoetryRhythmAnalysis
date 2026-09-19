"""Run installed providers offline; record CPU wall time and process RSS, not accuracy."""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import subprocess
import sys
import time
from pathlib import Path

import psutil

from poetry_rhythm_analysis.domain import AnalysisOptions
from poetry_rhythm_analysis.jobs import execute_analysis


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["ernie", "g2pw", "both", "rules"], required=True)
    parser.add_argument("--data-dir", type=Path, default=Path(".poetry-rhythm"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    options = AnalysisOptions(
        boundary_provider="ernie" if args.model in ("ernie", "both") else "rules",
        pronunciation_provider="g2pw" if args.model in ("g2pw", "both") else "dictionary",
    )
    os.environ["HF_HUB_OFFLINE"] = "1"

    # A real offline smoke check: fail any attempt to open a network socket.
    def offline(*_, **__):
        raise RuntimeError("Network attempted during offline inference")

    socket.socket.connect = offline
    sample = "黑夜从大地上升起\n遮住了光明的天空\n\n银行边的人正在行走\n音乐让人快乐"
    start = time.perf_counter()
    first = execute_analysis(sample, options.model_dump(), str(args.data_dir / "models"))
    cold = time.perf_counter() - start
    durations = []
    for _ in range(3):
        tick = time.perf_counter()
        result = execute_analysis(sample, options.model_dump(), str(args.data_dir / "models"))
        durations.append(time.perf_counter() - tick)
        assert result == first
    report = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "logical_cpu_count": os.cpu_count(),
        "model": args.model,
        "characters": len(sample),
        "cold_seconds": cold,
        "warm_seconds": durations,
        "process_rss_mib": psutil.Process().memory_info().rss / 1024**2,
        "network_blocked": True,
        "provenance": first["provenance"],
        "note": "Single-host smoke benchmark, not a performance guarantee or accuracy evaluation.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if not sys.flags.utf8_mode:
        raise SystemExit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
    main()
