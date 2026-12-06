import asyncio
import json
from dataclasses import replace
from threading import Event
from unittest.mock import AsyncMock, Mock

import httpx2
import pytest
from google.genai import errors, types

from smartvision.agent import (
    Agent,
    AgentRequest,
    Decision,
    Exchange,
    ProviderError,
    Reply,
)
from smartvision.codex import CodexCliProvider
from smartvision.config import Settings
from smartvision.gemini import GeminiProvider
from smartvision.main import parser
from smartvision.performance import current, measure
from smartvision.providers import CodexFallback, make_provider
from smartvision.tools import AudioSettings, Registry, Timers

REQUEST = AgentRequest("Instructions", "Hello.", "en", (), (), (), ())
SECRET = "test-only-key-not-for-network"


def model(*parts, finish=types.FinishReason.STOP):
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(role="model", parts=list(parts)),
                finish_reason=finish,
            )
        ],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=101,
            candidates_token_count=10,
            thoughts_token_count=3,
        ),
    )


def text(value):
    return model(types.Part(text=value))


def function(
    name, arguments=None, *, native_id=None, signature=None, follow_up=False, language="en"
):
    return types.Part(
        function_call=types.FunctionCall(
            name=name,
            id=native_id,
            args=(arguments or {})
            | {
                "smartvision_reply": "continue" if follow_up else "local",
                "smartvision_language": language,
            },
        ),
        thought_signature=signature,
    )


def provider_for(*responses, generate=None, **settings):
    client = Mock()
    client.aio = Mock()
    client.aio.models.generate_content = AsyncMock(side_effect=generate or responses)
    client.aio.aclose = AsyncMock()
    factory = Mock(return_value=client)
    provider = GeminiProvider(Settings(gemini_api_key=SECRET, **settings), factory)
    return provider, client, factory


def make_agent(provider, *, audio_available=False, iterations=4, turns=2):
    timers = Timers()
    audio = AudioSettings(0.75, 1)
    registry = Registry(
        timers,
        audio,
        audio_available=audio_available,
        status=lambda: {"provider": "gemini", "timer_count": len(timers.list()), "mode": "text"},
        last_reply=lambda: Reply(text="Exact original.", language="en"),
        stop_speaking=lambda: False,
    )
    agent = Agent(
        provider,
        registry,
        "Instructions",
        max_iterations=iterations,
        context_turns=turns,
        timeout=2,
    )
    return agent, timers


def test_configuration_reads_local_key_without_serializing_it(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"GEMINI_API_KEY={SECRET}\nLLM_PROVIDER=codex\n"
        "GEMINI_MODEL=gemini-3.1-flash-lite\nGEMINI_THINKING_LEVEL=low\n"
        "GEMINI_TIMEOUT_SECONDS=13\nGEMINI_MAX_OUTPUT_TOKENS=256\n",
        encoding="utf-8",
    )
    settings = Settings.load(env_file, env={})
    assert settings.provider == "codex"
    assert settings.gemini_api_key.get_secret_value() == SECRET
    assert settings.gemini_thinking_level == "low"
    assert settings.gemini_timeout_seconds == 13
    assert settings.gemini_max_output_tokens == 256
    assert SECRET not in repr(settings)
    assert "gemini_api_key" not in settings.model_dump()
    override = Settings.load(
        env_file, env={"LLM_PROVIDER": "gemini", "GEMINI_THINKING_LEVEL": "minimal"}
    )
    assert override.provider == "gemini"
    assert override.gemini_thinking_level == "minimal"
    assert override.gemini_api_key.get_secret_value() == SECRET
    assert env_file.read_text(encoding="utf-8").startswith("GEMINI_API_KEY=")


def test_provider_selection_is_gemini_by_default_and_fallback_is_explicit():
    assert isinstance(make_provider(Settings()), GeminiProvider)
    assert isinstance(make_provider(Settings(provider="codex")), CodexCliProvider)
    assert isinstance(make_provider(Settings(codex_fallback=True)), CodexFallback)
    assert parser().parse_args(["--provider", "codex", "text"]).provider == "codex"


async def test_missing_key_creates_no_client():
    factory = Mock()
    provider = GeminiProvider(Settings(), factory)
    with pytest.raises(ProviderError, match="Set GEMINI_API_KEY") as error:
        await provider.decide(REQUEST)
    assert error.value.code == "missing_key"
    factory.assert_not_called()
    await provider.close()


async def test_text_language_tokens_and_client_lifecycle():
    provider, client, factory = provider_for(
        model(
            types.Part(text="Secret model thought", thought=True), types.Part(text="[kk] Сәлем!")
        ),
        text("[en] Hello again."),
    )
    messages = []
    try:
        async with measure("test", messages.append):
            current.get().rounds.append({})
            assert await provider.decide(REQUEST) == Decision(
                kind="final", text="Сәлем!", language="kk", calls=[]
            )
        assert (await provider.decide(REQUEST)).text == "Hello again."
        factory.assert_called_once()
        assert factory.call_args.kwargs["vertexai"] is False
        assert factory.call_args.kwargs["http_options"].retry_options.attempts == 1
        capture = client.aio.models.generate_content.await_args.kwargs
        assert capture["model"] == "gemini-3.1-flash-lite"
        assert capture["config"].thinking_config.thinking_level == types.ThinkingLevel.MINIMAL
        assert capture["config"].max_output_tokens == 512
        assert capture["config"].automatic_function_calling.disable
        assert capture["config"].tools is None
        metrics = json.loads(messages[0].removeprefix("Performance "))
        assert metrics["llm"][0]["tokens"]["thinking_tokens"] == 3
        assert metrics["provider_requests"] == 1
        assert "Secret model thought" not in messages[0]
        assert SECRET not in messages[0]
    finally:
        await provider.close()
        await provider.close()
    client.aio.aclose.assert_awaited_once()
    client.close.assert_called_once()


@pytest.mark.parametrize(
    "name,arguments,expected",
    [
        ("get_current_datetime", {}, "It's "),
        ("calculate", {"expression": "15% of 4500"}, "675"),
        ("create_timer", {"seconds": 30, "label": "tea"}, "tea"),
        ("cancel_timer", {"timer_id": "t1"}, "cancelled"),
        ("list_timers", {}, "Running timers"),
        ("set_assistant_volume", {"percent": 60}, "60 percent"),
        ("adjust_assistant_volume", {"delta_percent": 5}, "80 percent"),
        ("set_speech_rate", {"multiplier": 1.2}, "1.2 times"),
        ("adjust_speech_rate", {"delta": -0.1}, "0.9 times"),
        ("get_assistant_capabilities", {}, "answer general questions"),
        ("get_assistant_status", {}, "Running timers 1"),
        ("repeat_last_response", {}, "Exact original."),
        ("stop_speaking", {}, "Nothing is playing"),
    ],
)
async def test_local_reply_uses_validated_result_in_one_gemini_request(name, arguments, expected):
    provider, client, _ = provider_for(
        model(types.Part(text="Unverified claim."), function(name, arguments))
    )
    agent, timers = make_agent(provider, audio_available=True)
    timers.create(30, "tea", "en")
    try:
        reply = await agent.turn("Use the appropriate function.", "en")
        assert expected in reply.text
        assert "Unverified" not in reply.text
        assert agent.history[-1].steps[0].result.ok
        assert client.aio.models.generate_content.await_count == 1
        declarations = client.aio.models.generate_content.await_args.kwargs["config"].tools[0]
        native = next(item for item in declarations.function_declarations if item.name == name)
        assert "smartvision_language" in native.parameters_json_schema["required"]
        assert "smartvision_reply" in native.parameters_json_schema["required"]
        assert native.parameters_json_schema["additionalProperties"] is False
        assert "smartvision_reply" not in [
            arg.name for arg in agent.history[-1].steps[0].call.arguments
        ]
    finally:
        await timers.close()
        await provider.close()


async def test_native_parallel_and_dependent_calls_keep_original_metadata():
    first = model(
        function("list_timers", native_id="alpha", signature=b"preserve-signature", follow_up=True),
        function("calculate", {"expression": "2+2"}, native_id="beta", follow_up=True),
    )
    second = model(
        function(
            "cancel_timer",
            {"timer_id": "t1"},
            native_id="gamma",
            signature=b"sig-2",
            follow_up=True,
        )
    )
    provider, client, _ = provider_for(
        first, second, text("[en] Tea cancelled and the result is 4.")
    )
    agent, timers = make_agent(provider)
    timers.create(200, "tea", "en")
    try:
        assert (
            "Tea cancelled"
            in (await agent.turn("Cancel tea and calculate two plus two.", "en")).text
        )
        assert not timers.list()
        calls = client.aio.models.generate_content.await_args_list
        second_request = calls[1].kwargs["contents"]
        third_request = calls[2].kwargs["contents"]
        assert second_request[-2] is first.candidates[0].content
        assert third_request[-4] is first.candidates[0].content
        assert third_request[-2] is second.candidates[0].content
        assert second_request[-2].parts[0].thought_signature == b"preserve-signature"
        outcomes = [part.function_response for part in second_request[-1].parts]
        assert [outcome.id for outcome in outcomes] == ["alpha", "beta"]
        assert outcomes[1].response == {"ok": True, "result": {"value": 4}}
        assert third_request[-1].parts[0].function_response.id == "gamma"
        assert len(agent.history[-1].steps) == 3
    finally:
        await timers.close()
        await provider.close()


@pytest.mark.parametrize(
    "name,args,error",
    [
        ("create_timer", {"seconds": 0}, "invalid_arguments"),
        ("set_assistant_volume", {"percent": 50}, "tool_unavailable"),
        ("missing_function", {}, "unknown_tool"),
    ],
)
async def test_registry_tool_failures_are_sent_back_with_native_id(name, args, error):
    provider, client, _ = provider_for(
        model(function(name, args, native_id="failure")),
        text("[en] That request could not be completed."),
    )
    agent, timers = make_agent(provider)
    try:
        await agent.turn("Perform the action.", "en")
        response = (
            client.aio.models.generate_content.await_args.kwargs["contents"][-1]
            .parts[0]
            .function_response
        )
        assert response.id == "failure"
        assert response.response == {"ok": False, "error": error}
        assert not timers.list()
    finally:
        await timers.close()
        await provider.close()


async def test_context_contains_verified_results_once_and_clear_removes_previous_turns():
    provider, client, _ = provider_for(
        model(function("calculate", {"expression": "2+2"})),
        text("[en] The result was four."),
        text("[en] Hello."),
    )
    agent, timers = make_agent(provider)
    try:
        await agent.turn("Calculate two plus two.", "en")
        await agent.turn("What did it equal?", "en")
        call = client.aio.models.generate_content.await_args.kwargs
        assert [item.role for item in call["contents"]] == ["user", "model", "user"]
        assert call["contents"][1].parts[0].text == "The result is 4."
        assert '"value":4' in call["contents"][1].parts[1].text
        agent.clear()
        await agent.turn("Hello.", "en")
        assert len(client.aio.models.generate_content.await_args.kwargs["contents"]) == 1
    finally:
        await timers.close()
        await provider.close()


async def test_history_byte_limit_retains_only_recent_exchanges():
    history = (
        Exchange(user="x" * 3000, reply=Reply(text="old answer", language="en")),
        Exchange(user="recent question", reply=Reply(text="recent answer", language="en")),
    )
    provider, client, _ = provider_for(text("[en] Answer."), context_bytes=2000)
    try:
        await provider.decide(replace(REQUEST, history=history))
        assert [
            item.parts[0].text
            for item in client.aio.models.generate_content.await_args.kwargs["contents"]
        ] == ["recent question", "recent answer", "Hello."]
    finally:
        await provider.close()


def api_error(code, message, *, headers=None, details=None):
    return errors.APIError(
        code,
        {"error": {"code": code, "message": message, "details": details or []}},
        httpx2.Response(code, headers=headers),
    )


@pytest.mark.parametrize(
    "response,code",
    [
        (api_error(400, "API key not valid test-only-key-not-for-network"), "gemini_auth"),
        (api_error(400, "Invalid thinking level"), "configuration"),
        (api_error(403, "Permission denied"), "permission"),
        (api_error(404, "Model not found"), "model"),
        (api_error(429, "RequestsPerDay exhausted", headers={"Retry-After": "0"}), "quota"),
        (api_error(429, "Quota exhausted"), "rate_limit"),
        (types.GenerateContentResponse(), "invalid_reply"),
        (None, "invalid_reply"),
        (
            model(types.Part(text="A partial sentence"), finish=types.FinishReason.MAX_TOKENS),
            "invalid_reply",
        ),
        (model(types.Part(text="Unsafe"), finish=types.FinishReason.SAFETY), "safety"),
        (text("[en] "), "invalid_reply"),
    ],
)
async def test_permanent_failures_are_sanitized_and_not_retried(response, code):
    provider, client, _ = provider_for(response)
    try:
        with pytest.raises(ProviderError) as failed:
            await provider.decide(REQUEST)
        assert failed.value.code == code
        assert SECRET not in str(failed.value)
        assert client.aio.models.generate_content.await_count == 1
    finally:
        await provider.close()


@pytest.mark.parametrize(
    "error",
    [
        api_error(429, "Per minute rate limit", headers={"Retry-After": "0"}),
        api_error(429, "Per minute rate limit", details=[{"retryDelay": "0.01s"}]),
        api_error(503, "Temporarily unavailable", headers={"Retry-After": "0.01"}),
        httpx2.ConnectError(SECRET),
    ],
)
async def test_transient_failure_retries_at_most_once(error):
    provider, client, _ = provider_for(error, text("[en] Recovered."))
    try:
        assert (await provider.decide(REQUEST)).text == "Recovered."
        assert client.aio.models.generate_content.await_count == 2
    finally:
        await provider.close()


async def test_retry_after_outside_deadline_is_not_attempted():
    provider, client, _ = provider_for(
        api_error(429, "Per minute rate limit", headers={"Retry-After": "60"}),
        gemini_timeout_seconds=0.2,
    )
    try:
        with pytest.raises(ProviderError) as failed:
            await provider.decide(REQUEST)
        assert failed.value.code == "rate_limit"
        assert client.aio.models.generate_content.await_count == 1
    finally:
        await provider.close()


async def test_timeout_and_cancellation_leave_no_history_or_retry():
    started = asyncio.Event()

    async def wait_indefinitely(**kwargs):
        started.set()
        await asyncio.Future()

    provider, client, _ = provider_for(generate=wait_indefinitely, gemini_timeout_seconds=0.1)
    agent, timers = make_agent(provider)
    try:
        with pytest.raises(ProviderError) as failed:
            await agent.turn("Time out.", "en")
        assert failed.value.code == "timeout"
        started.clear()
        turn = asyncio.create_task(agent.turn("Cancel me.", "en"))
        await asyncio.wait_for(started.wait(), 1)
        turn.cancel()
        with pytest.raises(asyncio.CancelledError):
            await turn
        assert not agent.history
        assert client.aio.models.generate_content.await_count == 2
    finally:
        await timers.close()
        await provider.close()


async def test_cancelled_cold_start_reuses_client_and_closes_once():
    provider, client, factory = provider_for(text("[en] Ready."))
    initializing = asyncio.Event()
    finish = Event()
    loop = asyncio.get_running_loop()

    def initialize(**kwargs):
        loop.call_soon_threadsafe(initializing.set)
        assert finish.wait(2)
        return client

    factory.side_effect = initialize
    try:
        turn = asyncio.create_task(provider.decide(REQUEST))
        await asyncio.wait_for(initializing.wait(), 1)
        turn.cancel()
        with pytest.raises(asyncio.CancelledError):
            await turn
        client.aio.models.generate_content.assert_not_called()
        finish.set()
        assert (await provider.decide(REQUEST)).text == "Ready."
        factory.assert_called_once()
    finally:
        finish.set()
        await provider.close()
    client.aio.aclose.assert_awaited_once()


async def test_fallback_marks_entire_tool_turn_and_does_not_reenter_gemini():
    primary = Mock()
    primary.decide = AsyncMock(side_effect=ProviderError("offline", "offline"))
    fallback = Mock()
    fallback.decide = AsyncMock(
        side_effect=[
            Decision(
                kind="tools",
                text="",
                language="en",
                calls=[
                    {
                        "id": "id",
                        "name": "calculate",
                        "arguments": [{"name": "expression", "value": "2+2"}],
                    }
                ],
            ),
            Decision(kind="final", text="It is four.", language="en", calls=[]),
        ]
    )
    agent, timers = make_agent(CodexFallback(primary, fallback))
    try:
        assert (await agent.turn("Calculate it and explain.", "en")).text == "It is four."
        assert primary.decide.await_count == 1
        assert fallback.decide.await_count == 2
        assert fallback.decide.await_args.args[0].continuation is None
    finally:
        await timers.close()


async def test_fallback_never_switches_after_tool_or_on_auth_failure():
    primary = Mock()
    fallback = Mock()
    fallback.decide = AsyncMock()
    provider = CodexFallback(primary, fallback)
    for request, name in [
        (REQUEST, "gemini_auth"),
        (replace(REQUEST, continuation=(1,)), "offline"),
    ]:
        primary.decide = AsyncMock(side_effect=ProviderError(name, name))
        with pytest.raises(ProviderError) as error:
            await provider.decide(request)
        assert error.value.code == name
    fallback.decide.assert_not_awaited()


async def test_reject_native_calls_when_tool_round_limit_is_reached():
    provider, client, _ = provider_for(model(function("calculate", {"expression": "2+2"})))
    try:
        with pytest.raises(ProviderError, match="invalid answer or tool call"):
            await provider.decide(REQUEST)
        assert client.aio.models.generate_content.await_count == 1
    finally:
        await provider.close()
