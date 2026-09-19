import json
import time
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from poetry_rhythm_analysis.api import create_app
from poetry_rhythm_analysis.domain import AnalysisOptions
from poetry_rhythm_analysis.storage import Store


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, inline_jobs=True)) as client:
        yield client


def create_run(client, text="黑夜从大地上升起\n远方的你", **options):
    saved = client.post("/api/v1/poems", json={"title": "测试诗", "text": text}).json()
    response = client.post(
        "/api/v1/runs", json={"revision_id": saved["revision"]["id"], "options": options}
    )
    assert response.status_code == 202
    id = response.json()["id"]
    for _ in range(100):
        run = client.get(f"/api/v1/runs/{id}").json()
        if run["status"] not in ("queued", "running"):
            return saved, run
        time.sleep(0.01)
    raise AssertionError("run did not complete")


def test_save_compare_export_and_reload(client):
    saved, run = create_run(client)
    assert run["status"] == "completed", run
    response = client.post(
        "/api/v1/readings",
        json={
            "run_id": run["id"],
            "name": "另一读法",
            "annotations": {"boundaries": {"c1": 0, "c2": 2}},
        },
    )
    assert response.status_code == 201, response.text
    reading = response.json()
    assert reading["result"]["lines"][0]["lengths"] == [3, 5]
    comparison = client.get(
        "/api/v1/compare",
        params={
            "left_kind": "run",
            "left_id": run["id"],
            "right_kind": "reading",
            "right_id": reading["id"],
        },
    ).json()
    assert len(comparison["boundary_changes"]) == 2
    assert (
        client.get(f"/api/v1/runs/{run['id']}").json()["result"]["annotations"]["boundaries"] == {}
    )
    for format in ["json", "jsonl", "csv", "svg"]:
        export = client.get(f"/api/v1/exports/reading/{reading['id']}?format={format}")
        assert export.status_code == 200
        assert saved["revision"]["id"] in export.text
    svg = client.get(f"/api/v1/exports/reading/{reading['id']}?format=svg").text
    metadata = ElementTree.fromstring(svg).find("{http://www.w3.org/2000/svg}metadata")
    assert json.loads(metadata.text)["reading_id"] == reading["id"]
    imported = client.post(
        "/api/v1/imports/annotations",
        json={"run_id": run["id"], "annotations": reading["result"]["annotations"]},
    )
    assert imported.status_code == 201
    assert len(client.get(f"/api/v1/readings?revision_id={saved['revision']['id']}").json()) == 2


def test_revisions_do_not_reuse_annotations(client):
    saved, run = create_run(client)
    new = client.post(
        f"/api/v1/poems/{saved['poem']['id']}/revisions", json={"text": "另一首诗"}
    ).json()
    new_run = client.post("/api/v1/runs", json={"revision_id": new["id"]}).json()
    with client.stream("GET", f"/api/v1/runs/{new_run['id']}/events") as response:
        events = [
            json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")
        ]
    assert events[-1]["status"] == "completed"
    assert all(e["revision_id"] == new["id"] for e in events)
    assert (
        client.get(
            "/api/v1/compare",
            params={
                "left_kind": "run",
                "left_id": run["id"],
                "right_kind": "run",
                "right_id": new_run["id"],
            },
        ).status_code
        == 409
    )


def test_missing_model_fails_without_silent_rules_fallback(client):
    _, run = create_run(client, boundary_provider="ernie")
    assert run["status"] == "failed"
    assert run["result"] is None


def test_input_validation_and_disabled_online(client):
    assert client.post("/api/v1/poems", json={"text": " \n "}).status_code == 422
    assert (
        client.post("/api/v1/imports/texts", json=[{"text": "风"}, {"text": ""}]).status_code == 422
    )
    assert client.get("/api/v1/poems").json() == []
    _, run = create_run(client)
    assert client.post(f"/api/v1/runs/{run['id']}/suggest", json={}).status_code == 409
    assert (
        client.post(
            "/api/v1/preview",
            json={"run_id": run["id"], "annotations": {"boundaries": {"c999": 2}}},
        ).status_code
        == 422
    )
    assert client.get("/api/v1/settings").json()["online_enabled"] is False


def test_restart_interrupts_unfinished_and_cancel_is_terminal(tmp_path):
    store = Store(tmp_path)
    poem = store.insert("poems", title="诗", author="")
    revision = store.insert("revisions", poem_id=poem["id"], text="风", content_hash="test")
    run = store.insert(
        "runs",
        revision_id=revision["id"],
        options=AnalysisOptions().model_dump(),
        status="running",
        stage="test",
    )
    cancelled = store.insert(
        "runs", revision_id=revision["id"], options={}, status="cancelled", stage="test"
    )
    store.finish_run(cancelled["id"], status="completed", result={"unexpected": True})
    assert store.get("runs", cancelled["id"])["status"] == "cancelled"
    store.dispose()
    with TestClient(create_app(tmp_path, inline_jobs=True)) as client:
        assert client.get(f"/api/v1/runs/{run['id']}").json()["status"] == "interrupted"
        assert client.get(f"/api/v1/runs/{cancelled['id']}").json()["status"] == "cancelled"


def test_one_server_per_data_directory_and_untrusted_host_rejected(tmp_path):
    store = Store(tmp_path)
    with pytest.raises(ValueError, match="另一个工作台"):
        Store(tmp_path)
    store.dispose()
    with TestClient(create_app(tmp_path, inline_jobs=True)) as client:
        assert (
            client.get("/api/v1/health", headers={"host": "untrusted.example"}).status_code == 400
        )


def test_online_timeout_does_not_change_local_analysis(client, monkeypatch):
    import httpx

    from poetry_rhythm_analysis.online import HTTPChatProvider

    async def timeout(*args):
        raise httpx.ReadTimeout("fixture")

    monkeypatch.setattr(HTTPChatProvider, "suggest", timeout)
    _, run = create_run(client)
    client.put(
        "/api/v1/settings",
        json={
            "online_enabled": True,
            "online_base_url": "https://example.invalid/v1",
            "online_model": "fixture",
        },
    )
    response = client.post(f"/api/v1/runs/{run['id']}/suggest", json={})
    assert response.status_code == 502
    assert client.get(f"/api/v1/runs/{run['id']}").json()["result"] == run["result"]
