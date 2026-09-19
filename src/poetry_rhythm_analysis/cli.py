from __future__ import annotations

import argparse
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="诗律 · 本地现代诗韵律研究工作台")
    subparsers = parser.add_subparsers(dest="command")
    serve = subparsers.add_parser("serve", help="启动本地浏览器工作台")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--data-dir", type=Path, default=None)
    args = parser.parse_args()
    if args.command not in (None, "serve"):
        parser.error("未知命令")
    if getattr(args, "data_dir", None):
        os.environ["POETRY_DATA_DIR"] = str(args.data_dir.resolve())
    import uvicorn

    from .api import create_app

    port = getattr(args, "port", 8765)
    print(f"诗律工作台：http://127.0.0.1:{port}")
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
