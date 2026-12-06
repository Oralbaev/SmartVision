import asyncio
import json
from time import perf_counter

import pytest

from smartvision.agent import AgentRequest, ProviderError
from smartvision.codex import CliEvents, CodexCliProvider, read_bounded
from smartvision.config import Settings
from smartvision.performance import current, measure

REQUEST = AgentRequest("instructions", "hello", "en", (), (), (), ())


def complete(extra: tuple[dict, ...] = ()) -> bytes:
    return (
        b"\n".join(
            json.dumps(event).encode()
            for event in (
                *extra,
                {
                    "type": "item.completed",
                    "item": {
                        "type": "agent_message",
                        "text": '{"kind":"final","text":"Hi.","language":"en","calls":[]}',
                    },
                },
                {"type": "turn.completed"},
            )
        )
        + b"\n"
    )


async def test_reply_returns_after_validation_before_cleanup(monkeypatch):
    provider = CodexCliProvider(Settings())
    released = asyncio.Event()
    reaped = asyncio.Event()
    starts = []

    async def job(request, completion):
        starts.append(request.user)
        completion.set_result(complete())
        await released.wait()
        reaped.set()
        return 0, complete(), b""

    monkeypatch.setattr(provider, "_exec_request", job)
    result = await asyncio.wait_for(provider.decide(REQUEST), 0.5)
    assert result.text == "Hi."
    assert not reaped.is_set()

    next_turn = asyncio.create_task(provider.decide(REQUEST))
    await asyncio.sleep(0.01)
    assert starts == ["hello"]
    released.set()
    assert (await next_turn).text == "Hi."
    await provider.close()
    assert reaped.is_set()
    assert starts == ["hello", "hello"]


async def test_cleanup_reports_even_after_interaction_metrics(monkeypatch):
    provider = CodexCliProvider(Settings())
    released = asyncio.Event()
    messages = []

    async def job(request, completion):
        completion.set_result(complete())
        await released.wait()
        return 0, complete(), b""

    monkeypatch.setattr(provider, "_exec_request", job)
    async with measure("test", messages.append):
        current.get().rounds.append({})
        await provider.decide(REQUEST)
    assert len(messages) == 1
    released.set()
    await provider.close()
    assert len(messages) == 2
    assert messages[1].startswith("PerformanceCleanup ")
    initial, cleanup = [json.loads(message.split(" ", 1)[1]) for message in messages]
    assert initial["interaction_id"] == cleanup["interaction_id"]
    assert cleanup["background_cleanup_ms"] >= 0


async def test_early_completion_cannot_skip_isolation_event(monkeypatch):
    provider = CodexCliProvider(Settings())
    cancelled = asyncio.Event()
    event = {"type": "item.started", "item": {"type": "command_execution"}}

    async def job(request, completion):
        completion.set_result(complete((event,)))
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    monkeypatch.setattr(provider, "_exec_request", job)
    with pytest.raises(ProviderError, match="unexpected"):
        await provider.decide(REQUEST)
    assert cancelled.is_set()


async def test_json_line_reader_waits_for_completion_marker():
    stream = asyncio.StreamReader()
    event = asyncio.get_running_loop().create_future()
    read = asyncio.create_task(read_bounded(stream, CliEvents(perf_counter(), {}).observe, event))
    first, marker = complete().strip().rsplit(b"\n", 1)
    stream.feed_data(first + b"\n")
    await asyncio.sleep(0)
    assert not event.done()
    stream.feed_data(marker[:7])
    await asyncio.sleep(0)
    assert not event.done()
    stream.feed_data(marker[7:] + b"\n")
    assert await event == complete()
    stream.feed_eof()
    assert await read == complete()
