"""体验回归使用临时 SQLite、ASGI 和模拟模型。"""
import asyncio
import json
import sqlite3
from contextlib import asynccontextmanager
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from fastapi import HTTPException
from test_experience_capabilities import authenticate, client, file_sandbox, sandbox, seed

__all__ = ["client", "file_sandbox", "sandbox"]


@pytest.mark.parametrize("legacy", [False, True])
async def test_redacted_filename_storage_suffix_read_upload_delete(sandbox, client, legacy):
    exp = sandbox.exp
    record = seed(sandbox, allow_chat_attachments=True)
    authenticate(client, record)

    async def parse(path, name, timeout, check):
        await check()
        return path.read_text(encoding="utf-8")

    sandbox.monkeypatch.setattr(exp, "parse_attachment", parse)
    response = await client.post("/api/experience/attachments", content=b"first body",
                                 headers={"x-experience-filename": quote("alice@example.com.txt")})
    assert response.status_code == 200, response.text
    item = response.json()
    assert "alice" not in item["name"] and not item["name"].endswith(".txt")
    path = sandbox.files.attachment_path(record.key, item["id"], ".txt")
    assert path.read_bytes() == b"first body"
    with exp.database() as db:
        row = db.execute("SELECT * FROM ephemeral.attachments WHERE id=?", (item["id"],)).fetchone()
        assert row["storage_suffix"] == ".txt"
        if legacy:
            db.execute("UPDATE ephemeral.attachments SET storage_suffix='' WHERE id=?", (item["id"],))
        state = exp.session_state(db, record.token)
        assert "first body" in exp.attachment_text(db, state, [item["id"]])
        assert db.execute("SELECT storage_suffix FROM ephemeral.attachments WHERE id=?", (item["id"],)).fetchone()[0] == ".txt"
        if legacy:
            db.execute("UPDATE ephemeral.attachments SET storage_suffix='' WHERE id=?", (item["id"],))
    second = await client.post("/api/experience/attachments", content=b"second body",
                               headers={"x-experience-filename": "next.txt"})
    assert second.status_code == 200, second.text
    if legacy:
        with exp.database() as db:
            db.execute("UPDATE ephemeral.attachments SET storage_suffix='' WHERE id=?", (item["id"],))
    deleted = await client.delete("/api/experience/attachments/" + item["id"])
    assert deleted.status_code == 200, deleted.text
    assert not path.exists()
    assert [r["id"] for r in (await client.get("/api/experience/attachments")).json()] == [second.json()["id"]]


async def test_legacy_ambiguous_suffix_does_not_delete_arbitrary_file(sandbox):
    exp = sandbox.exp
    record = seed(sandbox, allow_chat_attachments=True)
    key = "attachment:" + "a" * 32
    paths = [sandbox.files.attachment_path(record.key, key, suffix) for suffix in (".txt", ".pdf")]
    paths[0].parent.mkdir(parents=True)
    for path in paths:
        path.write_bytes(b"synthetic")
    with exp.database() as db:
        db.execute("INSERT INTO ephemeral.attachments (id,session_id,expires,name,content) VALUES (?,?,?,?,?)",
                   (key, record.key, record.grant["expires"], exp.redact("alice@example.com.txt"), "body"))
        with pytest.raises(HTTPException) as error:
            exp.attachment_text(db, exp.session_state(db, record.token), [key])
        assert error.value.status_code == 409
    assert all(path.exists() for path in paths)


async def test_old_attachment_table_migrates_without_losing_metadata(sandbox):
    exp = sandbox.exp
    # 仅重建 sandbox 的临时表，模拟升级前的五列结构。
    with sqlite3.connect(sandbox.settings.runtime_path(sandbox.settings.experience_content_root) / "ephemeral.sqlite") as db:
        db.execute("DROP TABLE attachments")
        db.execute("CREATE TABLE attachments (id TEXT PRIMARY KEY, session_id TEXT NOT NULL, expires REAL NOT NULL, name TEXT NOT NULL, content TEXT NOT NULL)")
        db.execute("INSERT INTO attachments VALUES (?,?,?,?,?)", ("legacy-id", "legacy-session", 123, "hidden", "body"))
    for _ in range(2):
        with exp.database() as db:
            row = db.execute("SELECT * FROM ephemeral.attachments WHERE id='legacy-id'").fetchone()
            assert dict(row) == {"id": "legacy-id", "session_id": "legacy-session", "expires": 123,
                                 "name": "hidden", "content": "body", "storage_suffix": ""}


async def test_web_sources_persist_restore_and_stay_out_of_model_history(sandbox, client):
    from eic.ai import providers, search
    from eic.models import AIModel

    exp = sandbox.exp
    record = seed(sandbox, allow_web_search=True, tokens=3000000)
    authenticate(client, record)
    values = {column.name: None for column in AIModel.__table__.columns}
    values.update(id=101, tenant_id=1, enabled=True, model_type="chat", model_name="synthetic-model",
                  endpoint="https://model.invalid/v1", secret_encrypted=None,
                  max_input_tokens=131072, max_output_tokens=1024, search_mode="independent")
    model = SimpleNamespace(**values, __table__=AIModel.__table__)

    @asynccontextmanager
    async def session():
        async def rollback():
            pass
        yield SimpleNamespace(rollback=rollback)

    async def validate(grant, session):
        return [model], [], []

    async def independent(query, settings, *, tenant_id):
        assert tenant_id == 1
        return "synthetic search context", [
            {"title": "Safe reference", "content": "Synthetic excerpt", "url": "https://reference.invalid/article"},
            {"title": "Blocked", "url": "https://model.invalid/private"},
            {"title": "Blocked token", "url": "https://reference.invalid/?api_key=private"},
        ]

    seen = []

    async def stream(model, prompt, *, messages, usage_sink, native_search, citation_sink):
        seen.append(messages)
        usage_sink["total_tokens"] = 12
        yield "Synthetic answer"

    sandbox.monkeypatch.setattr(exp, "SessionLocal", session)
    sandbox.monkeypatch.setattr(exp, "validate_resources", validate)
    sandbox.monkeypatch.setattr(search, "validate_mode", lambda model, settings: "independent")
    sandbox.monkeypatch.setattr(search, "independent_search", independent)
    sandbox.monkeypatch.setattr(providers, "stream_chat_completion", stream)
    response = await client.post("/api/experience/chat", json={"message": "first", "modelId": "101", "web_search": True})
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines()]
    done = next(event for event in events if event["type"] == "done")
    assert [s["url"] for s in done["webSources"]] == ["https://reference.invalid/article"]
    with exp.database() as db:
        saved = json.loads(db.execute("SELECT data FROM ephemeral.content WHERE id=?", (record.key,)).fetchone()[0])
        assert saved[-1]["content"] == "Synthetic answer"
        assert saved[-1]["webSources"] == done["webSources"]
    for _ in range(2):
        restored = (await client.get("/api/experience/session")).json()["messages"][-1]
        assert restored["content"].count("https://reference.invalid/article") == 1
        assert restored["webSources"] == done["webSources"]
        assert "api_key" not in json.dumps(restored)
    second = await client.post("/api/experience/chat", json={"message": "second", "modelId": "101"})
    assert any(json.loads(line)["type"] == "done" for line in second.text.splitlines())
    assert seen[1][2] == {"role": "assistant", "content": "Synthetic answer"}
    restored = (await client.get("/api/experience/session")).json()["messages"]
    assert restored[1]["webSources"] == done["webSources"]
    assert restored[-1]["webSources"] == []


async def test_old_history_without_sources_restores_unchanged(sandbox, client):
    record = seed(sandbox)
    authenticate(client, record)
    messages = [{"role": "user", "content": "old"}, {"role": "assistant", "content": "old answer"}]
    with sandbox.exp.database() as db:
        db.execute("INSERT INTO ephemeral.content VALUES (?,?,?)", (record.key, record.grant["expires"], json.dumps(messages)))
    assert (await client.get("/api/experience/session")).json()["messages"] == messages


@pytest.fixture
def turn_model(sandbox):
    from eic.ai import providers
    from eic.models import AIModel

    model = AIModel(id=101, tenant_id=1, enabled=True, model_type="chat",
                    model_name="synthetic-model", max_input_tokens=512, max_output_tokens=128)
    messages_seen = []

    @asynccontextmanager
    async def session():
        async def rollback():
            pass

        yield SimpleNamespace(rollback=rollback)

    async def validate(grant, session):
        return [model], [], []

    async def stream(model, prompt, *, messages, usage_sink, native_search, citation_sink):
        messages_seen.append(messages)
        yield "Synthetic answer"

    sandbox.monkeypatch.setattr(sandbox.exp, "SessionLocal", session)
    sandbox.monkeypatch.setattr(sandbox.exp, "validate_resources", validate)
    sandbox.monkeypatch.setattr(providers, "stream_chat_completion", stream)
    return model, messages_seen


async def test_oversized_input_does_not_consume_chat_quota(sandbox, client, turn_model):
    record = seed(sandbox, calls=1)
    authenticate(client, record)
    _, messages_seen = turn_model

    rejected = await client.post("/api/experience/chat", json={"message": "a" * 600, "modelId": "101"})
    assert rejected.status_code == 422
    assert "超出体验模型上下文范围" in rejected.text
    assert not messages_seen
    with sandbox.exp.database() as db:
        grant = sandbox.exp.load(db, record.grant_id)
        assert (grant["usedCalls"], grant["usedTokens"]) == (0, 0)
        assert sandbox.exp.load(db, "usage") is None

    valid = await client.post("/api/experience/chat", json={"message": "hello", "modelId": "101"})
    assert any(json.loads(line)["type"] == "done" for line in valid.text.splitlines())
    assert len(messages_seen) == 1


async def test_oversized_search_material_refunds_chat_but_keeps_search_quota(sandbox, client, turn_model):
    from eic.ai import search

    record = seed(sandbox, allow_web_search=True, calls=2, tokens=1000000)
    authenticate(client, record)
    _, messages_seen = turn_model
    searches = []

    async def independent(query, settings, *, tenant_id):
        searches.append(query)
        return "a" * 600, []

    sandbox.monkeypatch.setattr(search, "validate_mode", lambda model, settings: "independent")
    sandbox.monkeypatch.setattr(search, "independent_search", independent)
    response = await client.post("/api/experience/chat", json={
        "message": "find this", "modelId": "101", "web_search": True,
    })
    assert response.status_code == 200
    assert json.loads(response.text.splitlines()[-1])["type"] == "error"
    assert searches == ["find this"]
    assert not messages_seen
    with sandbox.exp.database() as db:
        grant = sandbox.exp.load(db, record.grant_id)
        assert (grant["usedCalls"], grant["usedTokens"]) == (1, 600000)
        assert sandbox.exp.load(db, "usage") == {"calls": 1, "tokens": 600000}

    valid = await client.post("/api/experience/chat", json={"message": "hello", "modelId": "101"})
    assert any(json.loads(line)["type"] == "done" for line in valid.text.splitlines())


async def test_real_turn_uses_history_current_at_reservation(sandbox, client, turn_model):
    record = seed(sandbox)
    authenticate(client, record)
    model, messages_seen = turn_model
    model.max_input_tokens = 4096
    waiting, resume = asyncio.Event(), asyncio.Event()

    async def validate(grant, session):
        if not waiting.is_set():
            waiting.set()
            await resume.wait()
        return [model], [], []

    sandbox.monkeypatch.setattr(sandbox.exp, "validate_resources", validate)
    async with asyncio.TaskGroup() as requests:
        later = requests.create_task(client.post("/api/experience/chat", json={
            "message": "follow up", "modelId": "101",
        }))
        try:
            await asyncio.wait_for(waiting.wait(), timeout=5)
            first = await client.post("/api/experience/chat", json={
                "message": "first turn", "modelId": "101",
            })
        finally:
            resume.set()

    for response in (first, later.result()):
        assert response.status_code == 200
        assert any(json.loads(line)["type"] == "done" for line in response.text.splitlines())
    assert messages_seen[1][1:] == [
        {"role": "user", "content": "first turn"},
        {"role": "assistant", "content": "Synthetic answer"},
        {"role": "user", "content": "follow up"},
    ]


@pytest.mark.parametrize("disconnect_on", ["http.response.start", "http.response.body"])
async def test_disconnected_stream_releases_unstarted_chat(sandbox, turn_model, disconnect_on):
    record = seed(sandbox, calls=1)
    _, messages_seen = turn_model
    body = json.dumps({"message": "hello", "modelId": "101"}).encode()
    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1", "method": "POST", "scheme": "http",
        "path": "/api/experience/chat", "query_string": b"",
        "headers": [(b"host", b"experience.test"), (b"content-type", b"application/json"),
                    (b"x-eic-experience", b"1"), (b"cookie", f"eic_experience={record.token}".encode())],
    }
    request_received = False

    async def receive():
        nonlocal request_received
        if request_received:
            await asyncio.Event().wait()
        request_received = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        if message["type"] == disconnect_on:
            raise OSError("peer disconnected")

    with pytest.raises(OSError, match="peer disconnected"):
        await sandbox.app(scope, receive, send)
    assert not messages_seen
    with sandbox.exp.database() as db:
        grant = sandbox.exp.load(db, record.grant_id)
        assert (grant["usedCalls"], grant["usedTokens"], grant["busyUntil"]) == (0, 0, 0)
        assert sandbox.exp.load(db, "usage") == {"calls": 0, "tokens": 0}
