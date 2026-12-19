import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from test_id_generation_safety import fixture_db


def test_stream_releases_authentication_connection_before_first_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from eic.api import chat_stream
    from eic.core.authentication import Principal
    from eic.core.runtime_bindings import RuntimeBindings

    engine = create_async_engine(
        "sqlite+aiosqlite:///" + (tmp_path / "stream.db").as_posix(), pool_size=1, max_overflow=0, pool_timeout=1,
    )
    sessions = async_sessionmaker(engine)
    app = FastAPI()
    trace: list[str] = []

    @event.listens_for(engine.sync_engine, "checkout")
    def checkout(*_: object) -> None:
        trace.append("checkout")

    @event.listens_for(engine.sync_engine, "checkin")
    def checkin(*_: object) -> None:
        trace.append("checkin")

    async def identity() -> Principal:
        return Principal(11, 1, "fixture", False)

    async def request_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    async def resolve_identity(_: object, session: AsyncSession) -> Principal:
        await session.execute(text("SELECT 1"))
        return await identity()

    async def allowed(*_: object) -> None:
        pass

    async def events(*_: object) -> AsyncIterator[str]:
        trace.append("stream")
        async with sessions() as session:
            await session.execute(text("SELECT 1"))
        yield "data: fixture\n\n"

    monkeypatch.setattr(chat_stream, "decode_access_token", lambda _: {})
    monkeypatch.setattr(chat_stream, "resolve_identity", resolve_identity)
    app.dependency_overrides[chat_stream.get_session] = request_session

    def unavailable() -> None:
        return None

    runtime = RuntimeBindings(unavailable, lambda: sessions, lambda: engine, unavailable, unavailable,
                              lambda: tmp_path, lambda: tmp_path, unavailable)
    dependencies = chat_stream.Dependencies(allowed, allowed, allowed, allowed, allowed, events)
    chat_stream.bind_routes(app, dependencies=dependencies, runtime=runtime, current_principal=identity)

    with TestClient(app) as client:
        assert client.portal is not None
        try:
            response = client.get("/api/AIChatHistorys/Stream?requestId=fixture", headers={"Authorization": "Bearer fixture"})
        finally:
            client.portal.call(engine.dispose)
    assert response.status_code == 200
    assert response.text == "data: fixture\n\n"
    assert trace == ["checkout", "checkin", "stream", "checkout", "checkin"]


def test_disconnect_reconnect_only_one_producer(monkeypatch, tmp_path):
    from eic import main
    from eic.core import generation
    from eic.models import AIModel, ChatMessage, ChatEvent
    calls, closes = [], []
    async def run():
        ready, release = asyncio.Event(), asyncio.Event()
        async def provider(model, question, **kwargs):
            calls.append(model.id)
            try:
                yield "PART"
                ready.set()
                await release.wait()
                yield "FINAL"
            finally:
                closes.append(model.id)
        monkeypatch.setattr(main, "stream_chat_completion", provider)
        async with fixture_db(monkeypatch, tmp_path, is_super_admin=True) as sessions:
            async with sessions() as s:
                s.add(AIModel(id=201, tenant_id=1, model_type="chat", provider="openai",
                              model_name="A", endpoint="http://fixture.invalid", enabled=True))
                await s.commit()
            principal = main.Principal(11, 1, "fixture", True)
            source = main.sse_events("fixture", principal)
            await anext(source)
            await asyncio.wait_for(ready.wait(), 3)
            await source.aclose()
            async with sessions() as s:
                assert (await s.get(ChatMessage,301)).status == "generating"
            assert calls == [201] and not closes
            subscribers = [asyncio.create_task(collect(main.sse_events("fixture",principal))) for _ in range(2)]
            release.set()
            outputs = await asyncio.gather(*subscribers)
            assert calls == [201] and closes == [201]
            assert all(sum("event: done\n" in c for c in chunks) == 1 for chunks in outputs)
            async with sessions() as s:
                assert (await s.get(ChatMessage,301)).status == "completed"
                events = list(await s.scalars(select(ChatEvent).order_by(ChatEvent.sequence)))
                assert sum(e.event_type == "done" for e in events) == 1
                assert "".join(json.loads(e.payload)["text"] for e in events if e.event_type=="aimsg") == "PARTFINAL"
                cursor = next(e.sequence for e in events if e.event_type == "aimsg")
            resumed = await collect(main.sse_events("fixture",principal,cursor))
            assert not any('\"text\": \"PART\"' in c for c in resumed)
            assert any('\"text\": \"FINAL\"' in c for c in resumed)
            await asyncio.sleep(0)
            assert not generation.PRODUCERS
    asyncio.run(run())


def test_legacy_partial_replay_keeps_failed_status(monkeypatch,tmp_path):
    from eic import main
    from eic.models import ChatMessage
    async def run():
        async with fixture_db(monkeypatch,tmp_path,is_super_admin=True) as sessions:
            async with sessions() as s:
                user=await s.get(ChatMessage,301)
                user.status="failed"
                user.token_usage={"partial":True,"status":"completed"}
                s.add(ChatMessage(id=302,tenant_id=1,session_id=user.session_id,role="assistant",
                                  content="OLD_PART",request_id="fixture",status="failed",token_usage={}))
                await s.commit()
            output=await collect(main.sse_events("fixture",main.Principal(11,1,"fixture",True)))
            terminal=next(c for c in output if "event: done\n" in c)
            payload=json.loads(terminal.split("data: ",1)[1])
            assert payload["status"]=="failed" and payload["partial"] is True
            assert any("OLD_PART" in c for c in output)
    asyncio.run(run())


async def collect(source):
    return [c async for c in source]


def test_shutdown_uncertain_is_not_cancelled_or_retried(monkeypatch,tmp_path):
    from eic import main
    from eic.core import generation
    from eic.models import AIModel, ChatMessage
    calls = []
    async def run():
        ready = asyncio.Event()
        async def provider(model,question,**kwargs):
            calls.append(model.id)
            ready.set()
            await asyncio.Event().wait()
            yield "never"
        monkeypatch.setattr(main,"stream_chat_completion",provider)
        async with fixture_db(monkeypatch,tmp_path,is_super_admin=True) as sessions:
            async with sessions() as s:
                s.add(AIModel(id=201,tenant_id=1,model_type="chat",provider="openai",
                              model_name="A",endpoint="http://fixture.invalid",enabled=True))
                await s.commit()
            principal=main.Principal(11,1,"fixture",True)
            subscriber=asyncio.create_task(collect(main.sse_events("fixture",principal)))
            await asyncio.wait_for(ready.wait(),3)
            await generation.stop_producers()
            chunks=await asyncio.wait_for(subscriber,3)
            async with sessions() as s:
                message=await s.get(ChatMessage,301)
                assert message.status=="failed"
                assert message.token_usage["providerOutcome"]=="uncertain"
                assert message.token_usage["automaticRetry"] is False
            assert sum("event: done\n" in c for c in chunks)==1
            await collect(main.sse_events("fixture",principal))
            assert calls==[201] and not generation.PRODUCERS
    asyncio.run(run())


def test_uncertain_error_before_first_token_never_falls_back(monkeypatch,tmp_path):
    from eic import main
    from eic.models import AIModel, ChatMessage
    from eic.ai.providers import ModelProviderError
    calls=[]
    async def run():
        async def provider(model,question,**kwargs):
            calls.append(model.id)
            raise ModelProviderError("SECRET",reason="provider_outcome_uncertain",retryable=False)
            yield "never"
        monkeypatch.setattr(main,"stream_chat_completion",provider)
        async with fixture_db(monkeypatch,tmp_path,is_super_admin=True) as sessions:
            async with sessions() as s:
                for mid in (201,202):
                    s.add(AIModel(id=mid,tenant_id=1,model_type="chat",provider="openai",
                                  model_name=str(mid),endpoint="http://fixture.invalid",enabled=True))
                await s.commit()
            chunks=await collect(main.sse_events("fixture",main.Principal(11,1,"fixture",True)))
            assert len(calls)==1 and "SECRET" not in "".join(chunks)
            async with sessions() as s:
                message=await s.get(ChatMessage,301)
                assert message.status=="failed"
                assert message.token_usage["reason"]=="provider_outcome_uncertain"
    asyncio.run(run())
