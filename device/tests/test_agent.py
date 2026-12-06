import asyncio
import json

import pytest
from pydantic import ValidationError

from smartvision.agent import (
    Agent,
    AgentRequest,
    Decision,
    Exchange,
    FakeLlmProvider,
    ProviderError,
    Reply,
)
from smartvision.codex import classify_error, parse_codex_output, request_payload
from smartvision.config import Settings
from smartvision.tools import AudioSettings, Registry, Timers, local_call


def final(text="Done.", kind="final"):
    return Decision(kind=kind, text=text, language="en", calls=[])


def calls(*values):
    return Decision(kind="tools", text="", language="en", calls=list(values))


def make_agent(provider, **overrides):
    timers = Timers()
    registry = Registry(
        timers,
        AudioSettings(0.75, 1),
        audio_available=False,
        status=dict,
        last_reply=lambda: None,
        stop_speaking=lambda: False,
    )
    config = {"max_iterations": 4, "context_turns": 3, "timeout": 2} | overrides
    return Agent(provider, registry, "Test prompt.", **config), timers


def test_parse_codex_output():
    decision = calls(local_call("calculate", expression="15% of 4500"))
    events = [
        {"type": "thread.started", "thread_id": "test"},
        {"type": "item.completed", "item": {"type": "error", "message": "startup warning"}},
        {"type": "turn.started"},
        {
            "type": "item.completed",
            "item": {"type": "agent_message", "text": decision.model_dump_json()},
        },
        {"type": "turn.completed"},
    ]
    encoded = "\n".join(json.dumps(event) for event in events).encode()
    assert parse_codex_output(encoded) == decision


@pytest.mark.parametrize(
    "data,code",
    [
        (b"truncated", "invalid_response"),
        (b'{"type":"turn.failed","error":{"message":"HTTP 429"}}', "rate_limit"),
        (b'{"type":"item.started","item":{"type":"command_execution"}}', "isolation"),
        (b'{"type":"item.completed","item":{"type":"mcp_tool_call"}}', "isolation"),
        (
            b'{"type":"item.completed","item":{"type":"agent_message","text":"hello"}}\n'
            + b'{"type":"turn.completed"}',
            "invalid_response",
        ),
    ],
)
def test_parse_errors(data, code):
    with pytest.raises(ProviderError) as error:
        parse_codex_output(data)
    assert error.value.code == code


@pytest.mark.parametrize(
    "kind,text,tools",
    [
        ("final", "", []),
        ("tools", "", []),
        ("clarification", "Question?", [local_call("get_current_datetime")]),
    ],
)
def test_invalid_decision(kind, text, tools):
    with pytest.raises(ValidationError):
        Decision(kind=kind, text=text, language="ru", calls=tools)


def test_errors_are_classified_without_diagnostic_echo():
    error = classify_error("401 Unauthorized after private prompt")
    assert error.code == "auth"
    assert "private prompt" not in str(error)
    assert classify_error("error sending request").code == "offline"


async def test_tools_and_dependent_follow_up():
    first = local_call("create_timer", seconds=40).model_copy(update={"id": "first"})
    second = local_call("calculate", expression="15% of 4500").model_copy(update={"id": "second"})
    third = local_call("cancel_timer", timer_id="t1").model_copy(update={"id": "third"})
    provider = FakeLlmProvider(calls(first, second), calls(third), final("675. Timer cancelled."))
    agent, timers = make_agent(provider)
    try:
        reply = await agent.turn("Calculate it. Start a timer and then cancel it.", "en")
        assert reply.text == "675. Timer cancelled."
        assert provider.requests[1].steps[0].result.data["timer_id"] == "t1"
        assert provider.requests[1].steps[1].result.data == {"value": 675}
        assert provider.requests[2].steps[-1].result.data["cancelled"]
        assert len(agent.history[0].steps) == 3
        assert timers.list() == []
    finally:
        await timers.close()


async def test_calculator_template_uses_executed_value_without_a_second_request():
    provider = FakeLlmProvider(
        Decision(
            kind="tools",
            text="The result is {value}.",
            language="en",
            calls=[local_call("calculate", expression="15% of 4500")],
        )
    )
    agent, _ = make_agent(provider)
    reply = await agent.turn("What is 15 percent of 4500?", "en")
    assert reply.text == "The result is 675."
    assert len(provider.requests) == 1
    assert agent.history[-1].steps[0].result.data == {"value": 675}


@pytest.mark.parametrize(
    "expression,template",
    [
        ("1/0", "The result is {value}."),
        ("1+1", "The result is {name}."),
        ("1+1", "The result is {value} {clock.time}."),
    ],
)
async def test_invalid_template_or_tool_failure_uses_normal_result_round(expression, template):
    provider = FakeLlmProvider(
        Decision(
            kind="tools",
            text=template,
            language="en",
            calls=[local_call("calculate", expression=expression)],
        ),
        final("A validated final reply."),
    )
    agent, _ = make_agent(provider)
    reply = await agent.turn("Calculate it.", "en")
    assert reply.text == "A validated final reply."
    assert len(provider.requests) == 2
    assert provider.requests[-1].steps[0].call.name == "calculate"


async def test_reads_can_refresh_after_a_state_change():
    check = local_call("list_timers")
    create = local_call("create_timer", seconds=55).model_copy(update={"id": "new"})
    refreshed = check.model_copy(update={"id": "refreshed"})
    provider = FakeLlmProvider(calls(check, create, refreshed), final())
    agent, timers = make_agent(provider)
    try:
        await agent.turn("List timers, create one, and list again.", "en")
        results = provider.requests[-1].steps
        assert results[0].result.data["timers"] == []
        assert results[2].result.data["timers"][0]["timer_id"] == "t1"
    finally:
        await timers.close()


async def test_same_tool_arguments_with_a_fresh_id_do_not_repeat_an_action():
    timer = local_call("create_timer", seconds=55)
    renamed = timer.model_copy(update={"id": "another-id"})
    provider = FakeLlmProvider(calls(timer), calls(renamed), final())
    agent, timers = make_agent(provider)
    try:
        await agent.turn("Start a timer.", "en")
        assert len(timers.list()) == 1
        assert provider.requests[-1].steps[-1].result.error == "duplicate_tool_call"
    finally:
        await timers.close()


def test_compact_context_keeps_the_newest_exchange_and_tool_validation():
    exchanges = (
        Exchange(user="old" * 100, reply=Reply(text="Old reply", language="en")),
        Exchange(user="recent", reply=Reply(text="Recent reply", language="en")),
    )
    request = AgentRequest(
        "prompt",
        "follow up",
        "en",
        (),
        exchanges,
        (),
        (
            {
                "name": "calculate",
                "description": "Math",
                "arguments": {
                    "title": "Calculate",
                    "required": ["expression"],
                    "additionalProperties": False,
                    "properties": {"expression": {"type": "string", "title": "Expression"}},
                },
            },
        ),
    )
    payload = json.loads(request_payload(request, 70))
    assert payload["history"] == [{"u": "recent", "a": "Recent reply"}]
    arguments = payload["available_tools"][0]["arguments"]
    assert arguments["required"] == ["expression"]
    assert arguments["additionalProperties"] is False
    assert arguments["properties"]["expression"]["type"] == "string"
    assert "title" not in arguments


async def test_duplicate_call_ids_cannot_execute_again():
    timer = local_call("create_timer", seconds=50)
    provider = FakeLlmProvider(calls(timer, timer), final())
    agent, timers = make_agent(provider)
    try:
        await agent.turn("Start a timer.", "en")
        assert len(timers.list()) == 1
        assert provider.requests[1].steps[1].result.error == "duplicate_call_id"
    finally:
        await timers.close()


async def test_context_and_reset_are_bounded():
    provider = FakeLlmProvider(
        final("Mars"), final("Seven months"), final("Where?", "clarification")
    )
    agent, _ = make_agent(provider, context_turns=1)
    await agent.turn("Tell me about Mars.", "en")
    await agent.turn("How long to get there?", "en")
    assert provider.requests[1].history[0].reply.text == "Mars"
    assert [turn.reply.text for turn in agent.history] == ["Seven months"]
    agent.clear()
    assert (await agent.turn("How long to get there?", "en")).clarification
    assert provider.requests[2].history == ()


async def test_iteration_bound_and_final_tool_free_step():
    provider = FakeLlmProvider(
        calls(local_call("get_current_datetime")), calls(local_call("get_current_datetime"))
    )
    agent, _ = make_agent(provider, max_iterations=1)
    with pytest.raises(ProviderError) as error:
        await agent.turn("Think.", "en")
    assert error.value.code == "iteration_limit"
    assert len(provider.requests) == 2
    assert provider.requests[-1].tools == ()
    assert not agent.history


async def test_cancellation_and_busy_turn():
    class WaitingProvider:
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def decide(self, request):
            self.started.set()
            try:
                await asyncio.Future()
            finally:
                self.stopped.set()

    provider = WaitingProvider()
    agent, _ = make_agent(provider)
    wait = asyncio.create_task(agent.turn("Question", "en"))
    await provider.started.wait()
    with pytest.raises(ProviderError, match="already running"):
        await agent.turn("Another question", "en")
    wait.cancel()
    with pytest.raises(asyncio.CancelledError):
        await wait
    assert provider.stopped.is_set()
    assert not agent.history
    agent.provider = FakeLlmProvider(final())
    assert await agent.turn("Recovered", "en")


async def test_timeout_cancels_provider():
    class Slow:
        cleaned = False

        async def decide(self, request):
            try:
                await asyncio.Future()
            finally:
                self.cleaned = True

    provider = Slow()
    agent, _ = make_agent(provider, timeout=0.01)
    with pytest.raises(ProviderError) as error:
        await agent.turn("Question", "en")
    assert error.value.code == "timeout"
    assert provider.cleaned


def test_settings_from_file_and_environment(tmp_path):
    path = tmp_path / "test.env"
    path.write_text("SMARTVISION_VOLUME=.4\nSMARTVISION_MODEL_DIR=assets\n")
    settings = Settings.load(path, {"SMARTVISION_VOLUME": ".8", "OPENAI_API_KEY": "unused"})
    assert settings.volume == 0.8
    assert settings.model_dir == tmp_path / "assets"
