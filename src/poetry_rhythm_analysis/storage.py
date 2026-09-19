from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from filelock import FileLock, Timeout
from sqlalchemy import (
    JSON,
    Column,
    ForeignKey,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    event,
    select,
)

metadata = MetaData()
poems = Table(
    "poems",
    metadata,
    Column("id", String, primary_key=True),
    Column("title", String, nullable=False),
    Column("author", String, nullable=False),
    Column("created_at", String, nullable=False),
)
revisions = Table(
    "revisions",
    metadata,
    Column("id", String, primary_key=True),
    Column("poem_id", ForeignKey("poems.id"), nullable=False),
    Column("text", Text, nullable=False),
    Column("content_hash", String, nullable=False),
    Column("created_at", String, nullable=False),
)
runs = Table(
    "runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("revision_id", ForeignKey("revisions.id"), nullable=False),
    Column("options", JSON, nullable=False),
    Column("status", String, nullable=False),
    Column("stage", String, nullable=False),
    Column("error", Text),
    Column("result", JSON),
    Column("created_at", String, nullable=False),
)
readings = Table(
    "readings",
    metadata,
    Column("id", String, primary_key=True),
    Column("revision_id", ForeignKey("revisions.id"), nullable=False),
    Column("run_id", ForeignKey("runs.id"), nullable=False),
    Column("name", String, nullable=False),
    Column("notes", Text, nullable=False),
    Column("result", JSON, nullable=False),
    Column("created_at", String, nullable=False),
)
settings = Table(
    "settings",
    metadata,
    Column("id", String, primary_key=True),
    Column("value", JSON, nullable=False),
)
TABLES = {t.name: t for t in (poems, revisions, runs, readings, settings)}


def identity() -> str:
    return uuid4().hex


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, directory: Path):
        self.directory = directory.resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = FileLock(self.directory / ".server.lock")
        try:
            self.lock.acquire(timeout=0)
        except Timeout as exc:
            raise ValueError(
                "此数据目录已由另一个工作台服务打开，请复用该服务或选择其他目录"
            ) from exc
        self.engine = create_engine(
            f"sqlite:///{(self.directory / 'workbench.sqlite3').as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(self.engine, "connect")
        def pragmas(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")

        config = Config()
        config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
        with self.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

    def insert(self, name: str, /, **values) -> dict:
        values.setdefault("id", identity())
        if "created_at" in TABLES[name].c:
            values.setdefault("created_at", now())
        with self.engine.begin() as conn:
            conn.execute(TABLES[name].insert().values(**values))
        return self.get(name, values["id"])

    def get(self, name: str, id: str) -> dict:
        table = TABLES[name]
        with self.engine.connect() as conn:
            row = conn.execute(select(table).where(table.c.id == id)).mappings().first()
        if row is None:
            raise KeyError(f"找不到{name}记录")
        return dict(row)

    def list(self, name: str, **filters) -> list[dict]:
        table = TABLES[name]
        statement = select(table)
        for key, value in filters.items():
            statement = statement.where(table.c[key] == value)
        if "created_at" in table.c:
            statement = statement.order_by(table.c.created_at.desc())
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(statement).mappings()]

    def update(self, name: str, id: str, **values) -> dict:
        self.get(name, id)
        table = TABLES[name]
        with self.engine.begin() as conn:
            conn.execute(table.update().where(table.c.id == id).values(**values))
        return self.get(name, id)

    def finish_run(self, id: str, **values) -> None:
        # A late worker response must not resurrect a cancelled task.
        with self.engine.begin() as conn:
            conn.execute(
                runs.update()
                .where(runs.c.id == id, runs.c.status.in_(["queued", "running"]))
                .values(**values)
            )

    def interrupt_runs(self):
        with self.engine.begin() as conn:
            conn.execute(
                runs.update()
                .where(runs.c.status.in_(["queued", "running"]))
                .values(status="interrupted", stage="已中断", error="服务已重启，请显式重新运行")
            )

    def preferences(self) -> dict:
        try:
            return self.get("settings", "preferences")["value"]
        except KeyError:
            return {"online_enabled": False, "online_base_url": "", "online_model": ""}

    def save_preferences(self, value: dict):
        try:
            self.update("settings", "preferences", value=value)
        except KeyError:
            self.insert("settings", id="preferences", value=value)

    def dispose(self):
        self.engine.dispose()
        self.lock.release()
