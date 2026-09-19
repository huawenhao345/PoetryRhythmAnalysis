"""Isolated fallback runtime; Paddle is never imported into the API process."""

from __future__ import annotations

import atexit
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np


class PaddleSession:
    def __init__(self, directory: Path):
        config = json.loads((directory / "runtime.json").read_text("utf-8"))
        self.log = (directory / "paddle-runtime.log").open("ab")
        self.process = subprocess.Popen(
            [config["python"], "-X", "utf8", config["bridge"], str(directory / "checkpoint.pdz")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            text=True,
            encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        atexit.register(self.close)
        if not self._read().get("ready"):
            raise ValueError("Paddle 运行时初始化失败")

    def _read(self):
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Paddle 子进程已退出，请查看模型目录下的日志")
        data = json.loads(line)
        if data.get("error"):
            raise RuntimeError(data["error"])
        return data

    def get_inputs(self):
        return [SimpleNamespace(name="input_ids"), SimpleNamespace(name="token_type_ids")]

    def run(self, _, feed):
        self.process.stdin.write(
            json.dumps({key: value.tolist() for key, value in feed.items()}) + "\n"
        )
        self.process.stdin.flush()
        return [np.asarray(self._read()["logits"], dtype=np.float32)]

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.log.close()
