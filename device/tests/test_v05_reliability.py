import asyncio
import json
from io import StringIO

import pytest

from smartvision.agent import Agent, Decision, FakeLlmProvider, ProviderError
from smartvision.config import Settings
from smartvision.performance import current, measure
from smartvision.terminal import Terminal, performance_line
from smartvision.tools import AudioSettings, Registry, Timers, local_call


def decisions(*calls):
    return Decision(kind="tools", text="", language="en", calls=list(calls))


def agent_for(provider, timeout=0.5):
    timers = Timers()
    audio = AudioSettings(0.75, 1)
    registry = Registry(
        timers,
        audio,
        audio_available=True,
        status=dict,
        last_reply=lambda: None,
        stop_speaking=lambda: False,
    )
    agent = Agent(provider, registry, "test", timeout=timeout, max_iterations=4, context_turns=4)
    return agent, timers, audio


async def test_timeout_after_success_and_partial_failure_leaves_truthful_reply():
    class Provider:
        async def decide(self, request):
            if request.steps:
                await asyncio.Future()
            return decisions(
                local_call("create_timer", seconds=60, label="Tea"),
                local_call("set_speech_rate", multiplier=10).model_copy(update={"id": "rate"}),
            )

    agent, timers, audio = agent_for(Provider(), timeout=0.05)
    try:
        async with measure("test", lambda _: None):
            reply = await agent.turn("Start my timer and change the speech rate.", "en")
            perf = current.get()
        assert (
            "Started timer Tea" in reply.text
            and "Some actions could not be completed." in reply.text
        )
        assert "10" not in reply.text and audio.rate == 1
        assert len(timers.list()) == 1
        assert perf.data["local_confirmation"] and perf.data["response_failure"] == "timeout"
        assert len(perf.data["tool_interaction"]) == 32
        assert [step.result.ok for step in agent.history[-1].steps] == [True, False]
    finally:
        await timers.close()


async def test_provider_retry_cannot_repeat_a_successful_write_but_next_turn_can():
    class Provider:
        async def decide(self, request):
            if not request.steps:
                return decisions(local_call("create_timer", seconds=60, label="Tea"))
            if len(request.steps) == 1:
                # A different provider event ID for the same write is also a duplicate.
                call = local_call("create_timer", seconds=60, label="Tea")
                return decisions(call.model_copy(update={"id": "retry-2"}))
            raise ProviderError("timeout", "No confirmation")

    agent, timers, _ = agent_for(Provider())
    try:
        identifiers = []
        for _ in range(2):
            async with measure("test", lambda _: None):
                reply = await agent.turn("Start a Tea timer.", "en")
                identifiers.append(current.get().data["tool_interaction"])
            assert reply.text.count("Started timer") == 1
            assert agent.history[-1].steps[1].result.error == "duplicate_tool_call"
        assert len(timers.list()) == 2 and identifiers[0] != identifiers[1]
    finally:
        await timers.close()


async def test_timeout_before_any_action_cannot_confirm_success():
    class Provider:
        async def decide(self, _request):
            await asyncio.Future()

    agent, timers, _ = agent_for(Provider(), timeout=0.02)
    try:
        with pytest.raises(ProviderError) as error:
            await agent.turn("Start a timer.", "en")
        assert error.value.code == "timeout" and not timers.list() and not agent.history
    finally:
        await timers.close()


async def test_user_cancel_during_execution_does_not_synthesize_confirmation():
    provider = FakeLlmProvider(decisions(local_call("create_timer", seconds=1, label="Tea")))
    agent, timers, _ = agent_for(provider)
    started = asyncio.Event()

    async def before_commit(_call, _language):
        started.set()
        await asyncio.Future()

    agent.tools.execute = before_commit
    try:
        task = asyncio.create_task(agent.turn("Start a timer.", "en"))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not timers.list() and not agent.history
    finally:
        await timers.close()


def test_plain_and_json_are_valid_without_terminal_controls():
    output = StringIO()
    plain = Terminal(Settings(), stream=output, interactive=False)
    plain.startup()
    plain.message("assistant", "Сәлем!")
    assert output.getvalue() == "Сәлем!\n"
    output = StringIO()
    ui = Terminal(Settings(ui_mode="json"), stream=output)
    ui.startup()
    ui.change_state("waiting")
    ui.partial("Сәлем")
    ui.message("assistant", "Сәлем!\x1b[2J")
    ui.tool("calculate", False, 3.2)
    ui.emit('Performance {"total_ms":20}')
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [row["event"] for row in rows] == [
        "startup",
        "state",
        "partial",
        "assistant",
        "tool",
        "performance",
    ]
    assert "\x1b" not in rows[3]["text"] and rows[4]["status"] == "failed"


def test_privacy_hides_transcript_input_and_voice_reply_but_keeps_status():
    stream = StringIO()
    ui = Terminal(Settings(ui_mode="json", ui_show_transcripts=False), stream=stream)
    ui.startup()
    ui.change_state("listening")
    ui.edit("secret 123")
    ui.partial("secret 123")
    ui.message("user", "secret 123")
    ui.message("assistant", "secret 123")
    ui.emit("Wake transcript 'secret 123'")
    ui.emit('Performance {"total_ms":20}')
    assert "secret" not in stream.getvalue() and "secret" not in ui.input_text
    assert "listening" in stream.getvalue() and "total_ms" in stream.getvalue()


def test_terminal_narrow_width_uses_ascii_meter_when_unicode_is_unsupported(monkeypatch):
    monkeypatch.delenv("TERM", raising=False)
    from rich.console import Console

    class ASCIIStream(StringIO):
        encoding = "ascii"

    stream = ASCIIStream()
    ui = Terminal(Settings(), stream=stream, interactive=True)
    ui.console = Console(file=stream, width=18, force_terminal=False)
    ui.change_state("listening")
    ui.update_level(0.05)
    assert "#" in ui.render().plain
    assert ui.render().plain.startswith("Listening")
    ui._rich(ui.render())
    assert max(map(len, stream.getvalue().splitlines())) <= 18
    line = performance_line({"first_audible_reply_ms": 1200.2, "total_ms": 2400, "llm_requests": 1})
    assert line == "First audio est. 1200 ms  |  Total 2400 ms  |  1 LLM request"
