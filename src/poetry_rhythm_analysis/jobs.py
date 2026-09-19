from __future__ import annotations

import asyncio
import hashlib
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

from .analysis import analyze
from .domain import AnalysisOptions
from .providers import (
    DictionaryPronunciation,
    ErnieBoundaries,
    G2PWPronunciation,
    ProviderSet,
    RuleBoundaries,
)
from .storage import Store
from .text import parse_document

_providers = {}


def execute_analysis(text: str, options: dict, model_dir: str) -> dict:
    options = AnalysisOptions.model_validate(options)
    root = Path(model_dir)

    def key(provider: str):
        path = root / provider / "manifest.json"
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "none"
        return f"{root}:{provider}:{digest}"

    keys = (key(options.boundary_provider), key(options.pronunciation_provider))
    if keys[0] not in _providers:
        _providers[keys[0]] = (
            RuleBoundaries()
            if options.boundary_provider == "rules"
            else ErnieBoundaries(root / "ernie")
        )
    if keys[1] not in _providers:
        _providers[keys[1]] = (
            DictionaryPronunciation()
            if options.pronunciation_provider == "dictionary"
            else G2PWPronunciation(root / "g2pw")
        )
    return analyze(
        parse_document(text), options, ProviderSet(_providers[keys[0]], _providers[keys[1]])
    ).model_dump(mode="json")


class Jobs:
    def __init__(self, store: Store, inline=False):
        self.store, self.inline = store, inline
        os.environ["PYTHONUTF8"] = "1"
        self.pool = (
            None
            if inline
            else ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"))
        )
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.consumer: asyncio.Task | None = None

    def start(self):
        self.store.interrupt_runs()
        self.consumer = asyncio.create_task(self._consume())

    def submit(self, revision_id: str, options: AnalysisOptions) -> dict:
        self.store.get("revisions", revision_id)
        run = self.store.insert(
            "runs",
            revision_id=revision_id,
            options=options.model_dump(),
            status="queued",
            stage="排队等待分析",
            error=None,
            result=None,
        )
        self.queue.put_nowait(run["id"])
        return run

    async def _consume(self):
        while True:
            id = await self.queue.get()
            try:
                run = self.store.get("runs", id)
                if run["status"] == "cancelled":
                    continue
                revision = self.store.get("revisions", run["revision_id"])
                self.store.finish_run(id, status="running", stage="正在分析：边界、注音和派生特征")
                args = (revision["text"], run["options"], str(self.store.directory / "models"))
                if self.inline:
                    result = execute_analysis(*args)
                else:
                    result = await asyncio.get_running_loop().run_in_executor(
                        self.pool, execute_analysis, *args
                    )
                self.store.finish_run(id, result=result, status="completed", stage="分析完成")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if isinstance(exc, BrokenProcessPool) and self.pool:
                    self.pool.shutdown(wait=False, cancel_futures=True)
                    self.pool = ProcessPoolExecutor(
                        max_workers=1, mp_context=multiprocessing.get_context("spawn")
                    )
                self.store.finish_run(
                    id, status="failed", stage="分析失败", error=f"{type(exc).__name__}: {exc}"
                )
            finally:
                self.queue.task_done()

    async def close(self):
        if self.consumer:
            self.consumer.cancel()
            try:
                await self.consumer
            except asyncio.CancelledError:
                pass
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)

    def cancel(self, id: str) -> dict:
        run = self.store.get("runs", id)
        if run["status"] in ("queued", "running"):
            self.store.finish_run(
                id, status="cancelled", stage="已取消；正在执行的计算结果将被丢弃"
            )
        return self.store.get("runs", id)
