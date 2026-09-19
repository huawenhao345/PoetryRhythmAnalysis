from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .analysis import derive
from .domain import AnalysisOptions, AnalysisResult, Annotations, ModelManifest, Record
from .exports import figure_svg, metric_csv
from .jobs import Jobs
from .online import HTTPChatProvider
from .storage import Store
from .text import parse_document


class PoemInput(Record):
    title: str = Field(default="未命名诗歌", max_length=200)
    author: str = Field(default="", max_length=200)
    text: str = Field(max_length=100_000)


class RevisionInput(Record):
    text: str = Field(max_length=100_000)


class RunInput(Record):
    revision_id: str
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)


class ReadingInput(Record):
    run_id: str
    name: str = Field(default="人工读法", max_length=200)
    notes: str = Field(default="", max_length=12000)
    annotations: Annotations = Field(default_factory=Annotations)
    options: AnalysisOptions | None = None


class PreviewInput(Record):
    run_id: str
    annotations: Annotations
    options: AnalysisOptions | None = None


class Preferences(Record):
    online_enabled: bool = False
    online_base_url: str = Field(default="", max_length=1000)
    online_model: str = Field(default="", max_length=200)


def create_app(data_dir: Path | None = None, inline_jobs: bool = False) -> FastAPI:
    directory = data_dir or Path(os.environ.get("POETRY_DATA_DIR", ".poetry-rhythm"))

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(directory)
        app.state.jobs = Jobs(app.state.store, inline_jobs)
        app.state.jobs.start()
        yield
        await app.state.jobs.close()
        app.state.store.dispose()

    app = FastAPI(title="诗律 · 中文现代诗韵律研究工作台", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(KeyError)
    async def missing(_, exc):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def invalid(_, exc):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    def store() -> Store:
        return app.state.store

    def completed_run(id: str) -> tuple[dict, AnalysisResult]:
        run = store().get("runs", id)
        if run["status"] != "completed":
            raise HTTPException(409, "分析尚未完成")
        return run, AnalysisResult.model_validate(run["result"])

    def edited(input: PreviewInput | ReadingInput):
        run, result = completed_run(input.run_id)
        options = input.options or result.options
        if (
            options.boundary_provider != result.options.boundary_provider
            or options.pronunciation_provider != result.options.pronunciation_provider
        ):
            raise ValueError("切换模型需要重新分析，不能改变已有预测的来源")
        return run, derive(result.document, result.predictions, input.annotations, options)

    def bundle(kind: str, id: str):
        row = store().get("readings" if kind == "reading" else "runs", id)
        if not row.get("result"):
            raise HTTPException(409, "结果不可用")
        revision = store().get("revisions", row["revision_id"])
        poem = store().get("poems", revision["poem_id"])
        return {
            "schema_version": 1,
            "poem": poem,
            "revision": revision,
            "run_id": row["run_id"] if kind == "reading" else row["id"],
            "reading_id": row["id"] if kind == "reading" else None,
            "reading_name": row.get("name"),
            "notes": row.get("notes", ""),
            "result": row["result"],
        }

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok", "version": "0.2.0"}

    @app.get("/api/v1/poems")
    def list_poems():
        result = []
        for poem in store().list("poems"):
            versions = store().list("revisions", poem_id=poem["id"])
            result.append(
                {
                    **poem,
                    "latest_revision": versions[0] if versions else None,
                    "revision_count": len(versions),
                }
            )
        return result

    @app.post("/api/v1/poems", status_code=201)
    def add_poem(input: PoemInput):
        document = parse_document(input.text)
        if not document.lines:
            raise ValueError("请输入诗歌文本")
        poem = store().insert(
            "poems", title=input.title.strip() or "未命名诗歌", author=input.author
        )
        revision = store().insert(
            "revisions", poem_id=poem["id"], text=document.text, content_hash=document.content_hash
        )
        return {"poem": poem, "revision": revision}

    @app.post("/api/v1/imports/texts")
    def import_texts(inputs: list[PoemInput]):
        if not inputs or len(inputs) > 200:
            raise ValueError("每次导入 1–200 首诗歌")
        if any(not parse_document(item.text).lines for item in inputs):
            raise ValueError("批次包含空文本，请修正后重新导入")
        return [add_poem(item) for item in inputs]

    @app.get("/api/v1/poems/{id}/revisions")
    def list_revisions(id: str):
        store().get("poems", id)
        return store().list("revisions", poem_id=id)

    @app.post("/api/v1/poems/{id}/revisions", status_code=201)
    def add_revision(id: str, input: RevisionInput):
        store().get("poems", id)
        doc = parse_document(input.text)
        if not doc.lines:
            raise ValueError("请输入诗歌文本")
        return store().insert("revisions", poem_id=id, text=doc.text, content_hash=doc.content_hash)

    @app.get("/api/v1/revisions/{id}")
    def get_revision(id: str):
        return store().get("revisions", id)

    @app.post("/api/v1/runs", status_code=202)
    async def submit_run(input: RunInput):
        revision = store().get("revisions", input.revision_id)
        if not any(c.han_index for c in parse_document(revision["text"]).characters):
            raise ValueError("文本中没有可分析的汉字")
        return app.state.jobs.submit(input.revision_id, input.options)

    @app.post("/api/v1/batches", status_code=202)
    async def submit_batch(inputs: list[RunInput]):
        if not inputs or len(inputs) > 200:
            raise ValueError("每批分析 1–200 首诗歌")
        for item in inputs:
            revision = store().get("revisions", item.revision_id)
            if not any(c.han_index for c in parse_document(revision["text"]).characters):
                raise ValueError("批次包含没有汉字的文本")
        return [await submit_run(item) for item in inputs]

    @app.get("/api/v1/runs")
    def list_runs(revision_id: str | None = None):
        rows = store().list("runs", **({"revision_id": revision_id} if revision_id else {}))
        return [{k: v for k, v in row.items() if k != "result"} for row in rows]

    @app.get("/api/v1/runs/{id}")
    def get_run(id: str):
        return store().get("runs", id)

    @app.post("/api/v1/runs/{id}/cancel")
    def cancel_run(id: str):
        return app.state.jobs.cancel(id)

    @app.get("/api/v1/runs/{id}/events")
    async def events(id: str, request: Request):
        store().get("runs", id)

        async def stream():
            previous = None
            while not await request.is_disconnected():
                row = store().get("runs", id)
                data = {k: row[k] for k in ("id", "revision_id", "status", "stage", "error")}
                if data != previous:
                    yield "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"
                    previous = data
                if row["status"] not in ("queued", "running"):
                    break
                await asyncio.sleep(0.3)

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
        )

    @app.post("/api/v1/preview")
    def preview(input: PreviewInput):
        return edited(input)[1]

    @app.post("/api/v1/readings", status_code=201)
    def add_reading(input: ReadingInput):
        run, result = edited(input)
        return store().insert(
            "readings",
            revision_id=run["revision_id"],
            run_id=run["id"],
            name=input.name,
            notes=input.notes,
            result=result.model_dump(mode="json"),
        )

    @app.get("/api/v1/readings")
    def list_readings(revision_id: str):
        rows = store().list("readings", revision_id=revision_id)
        return [{k: v for k, v in r.items() if k != "result"} for r in rows]

    @app.get("/api/v1/readings/{id}")
    def get_reading(id: str):
        return store().get("readings", id)

    @app.get("/api/v1/compare")
    def compare(
        left_kind: Literal["run", "reading"],
        left_id: str,
        right_kind: Literal["run", "reading"],
        right_id: str,
    ):
        left, right = bundle(left_kind, left_id), bundle(right_kind, right_id)
        if left["revision"]["id"] != right["revision"]["id"]:
            raise HTTPException(409, "请选择同一文本版本的两个结果进行比较")
        a, b = left["result"], right["result"]

        def boundaries(r):
            return {x["character_id"]: x["level"] for x in r["effective_boundaries"]}

        ba, bb = boundaries(a), boundaries(b)

        def pronunciations(r):
            return {x["character_id"]: x["pinyin"] for x in r["effective_pronunciations"]}

        pa, pb = pronunciations(a), pronunciations(b)
        return {
            "left": left,
            "right": right,
            "boundary_changes": [
                {"character_id": cid, "before": ba.get(cid, 0), "after": bb.get(cid, 0)}
                for cid in sorted(ba.keys() | bb.keys())
                if ba.get(cid, 0) != bb.get(cid, 0)
            ],
            "pronunciation_changes": [
                {"character_id": cid, "before": pa.get(cid), "after": pb.get(cid)}
                for cid in sorted(pa.keys() | pb.keys())
                if pa.get(cid) != pb.get(cid)
            ],
        }

    @app.post("/api/v1/imports/annotations", status_code=201)
    def import_annotations(input: ReadingInput):
        return add_reading(input)

    @app.get("/api/v1/exports/{kind}/{id}")
    def export(
        kind: Literal["run", "reading"],
        id: str,
        format: Literal["json", "jsonl", "csv", "svg"] = "json",
    ):
        data = bundle(kind, id)
        if format == "csv":
            content, media = metric_csv(data), "text/csv"
        elif format == "svg":
            content, media = figure_svg(data), "image/svg+xml"
        else:
            content = json.dumps(data, ensure_ascii=False, indent=2 if format == "json" else None)
            content += "\n"
            media = "application/json" if format == "json" else "application/x-ndjson"
        return Response(
            content,
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="poetry-{id[:8]}.{format}"'},
        )

    @app.get("/api/v1/settings")
    def get_settings():
        return {
            **store().preferences(),
            "data_dir": str(store().directory),
            "api_key_configured": bool(os.environ.get("POETRY_LLM_API_KEY")),
        }

    @app.put("/api/v1/settings")
    def put_settings(input: Preferences):
        store().save_preferences(input.model_dump())
        return get_settings()

    @app.get("/api/v1/models")
    def models():
        result = []
        for id, name in (("ernie", "ERNIE 韵律边界模型"), ("g2pw", "g2pW 语境注音")):
            path = store().directory / "models" / id / "manifest.json"
            try:
                manifest = ModelManifest.model_validate_json(path.read_text("utf-8"))
                result.append(
                    {"id": id, "name": name, "available": True, "manifest": manifest.model_dump()}
                )
            except (OSError, ValueError):
                result.append({"id": id, "name": name, "available": False, "manifest": None})
        return result

    @app.post("/api/v1/runs/{id}/suggest")
    async def suggest(id: str):
        _, result = completed_run(id)
        prefs = store().preferences()
        if not prefs["online_enabled"]:
            raise HTTPException(409, "在线模型未启用")
        try:
            suggestion = await HTTPChatProvider(
                prefs["online_base_url"], prefs["online_model"]
            ).suggest(result.document)
            return {
                "run_id": id,
                "content_hash": result.document.content_hash,
                "provider": prefs["online_model"],
                "suggestion": suggestion.model_dump(),
            }
        except Exception as exc:
            raise HTTPException(
                502, f"在线建议未能完成：{type(exc).__name__}。请检查服务配置；本地结果仍保留。"
            ) from exc

    static = Path(__file__).parent / "static"
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="web")
    else:

        @app.get("/")
        def missing_frontend():
            return JSONResponse(
                status_code=503, content={"detail": "请先在 web 目录运行 npm ci 和 npm run build"}
            )

    return app
