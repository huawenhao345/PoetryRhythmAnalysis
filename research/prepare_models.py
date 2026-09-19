"""Explicit model installation; inference never downloads model assets.

Run with uv run python research/prepare_models.py g2pw|ernie.
ERNIE export is delegated to the isolated research/ernie environment.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URLS = {
    "ernie": "https://paddlespeech.cdn.bcebos.com/Parakeet/released_models/rhy_predict/ernie-1.0_aishellcsmsc_ckpt_1.3.0.zip",
    "g2pw": "https://storage.googleapis.com/esun-ai/g2pW/G2PWModel-v2-onnx.zip",
}


def download(url: str, target: Path):
    if target.is_file():
        print(f"Using cached {target.name}", flush=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".partial")
    print(f"Downloading {url}", flush=True)
    with urllib.request.urlopen(url, timeout=90) as response, partial.open("wb") as stream:
        shutil.copyfileobj(response, stream, length=1024 * 1024)
    partial.replace(target)


def extract(archive: Path, target: Path):
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if not (target / info.filename).resolve().is_relative_to(target.resolve()):
                raise ValueError("Unsafe archive path")
        z.extractall(target)


def register(directory: Path, id: str, source: str, version: str, runtime: str, **extra):
    files = {}
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.name != "manifest.json" and "__pycache__" not in path.parts:
            with path.open("rb") as stream:
                files[path.relative_to(directory).as_posix()] = hashlib.file_digest(
                    stream, "sha256"
                ).hexdigest()
    data = dict(
        id=id, name=id, source=source, version=version, runtime=runtime, files=files, **extra
    )
    (directory / "manifest.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), "utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=URLS)
    parser.add_argument("--data-dir", type=Path, default=ROOT / ".poetry-rhythm")
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument(
        "--paddle-fallback",
        action="store_true",
        help="Explicitly install isolated Paddle runtime instead of ONNX",
    )
    args = parser.parse_args()
    cache = ROOT / ".model-build" / args.model
    archive = cache / "upstream.zip"
    download(URLS[args.model], archive)
    extract(archive, cache / "extracted")
    if args.download_only:
        print(f"Downloaded and extracted to {cache}")
        return
    target = args.data_dir.resolve() / "models" / args.model
    target.mkdir(parents=True, exist_ok=True)
    if args.model == "g2pw":
        model_file = next(
            p for p in (cache / "extracted").rglob("*.onnx") if p.name.lower() == "g2pw.onnx"
        )
        shutil.copytree(model_file.parent, target / "model", dirs_exist_ok=True)
        for name in ("config.json", "tokenizer_config.json", "vocab.txt"):
            download(
                f"https://huggingface.co/google-bert/bert-base-chinese/resolve/main/{name}",
                target / "bert" / name,
            )
        register(
            target,
            "g2pw",
            "https://github.com/GitYCC/g2pW",
            "G2PWModel-v2-onnx",
            "g2pw",
            notes="Official ONNX checkpoint. Install optional runtime: uv sync --extra g2pw.",
        )
        # Only register as a validated installation after a successful local smoke check.
        from poetry_rhythm_analysis.providers import G2PWPronunciation
        from poetry_rhythm_analysis.text import parse_document

        try:
            model = G2PWPronunciation(target)
            results = model.predict(parse_document("银行正在行走\n音乐让人快乐"))
        except Exception:
            (target / "manifest.json").unlink(missing_ok=True)
            raise
        print(json.dumps([r.model_dump() for r in results], ensure_ascii=False), flush=True)
    else:
        command = [
            "uv",
            "run",
            "--directory",
            str(ROOT / "research" / "ernie"),
            "python",
            "register_fallback.py" if args.paddle_fallback else "export_model.py",
            "--checkpoint-dir",
            str(cache / "extracted"),
            "--output",
            str(target),
        ]
        print("Running isolated ERNIE conversion and parity verification", flush=True)
        subprocess.run(command, check=True)
    print(f"Model installed: {target}", flush=True)


if __name__ == "__main__":
    if not sys.flags.utf8_mode:
        raise SystemExit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, StopIteration) as exc:
        print(f"Model installation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
