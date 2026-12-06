import pytest

from smartvision.agent import Agent, Decision, FakeLlmProvider, ProviderError, Reply
from smartvision.tools import AudioSettings, Registry, Timers, local_call


@pytest.mark.parametrize(
    "name,args,expected",
    [
        ("get_assistant_capabilities", {}, "посчитать"),
        ("get_assistant_status", {}, "Активных таймеров 1"),
        ("get_current_datetime", {}, "Сейчас "),
        ("calculate", {"expression": "15% of 4500"}, "675"),
        ("create_timer", {"seconds": 300, "label": "чай"}, "чай"),
        ("cancel_timer", {"timer_id": "t1"}, "отменён"),
        ("list_timers", {}, "первый"),
        ("set_assistant_volume", {"percent": 70}, "70"),
        ("adjust_assistant_volume", {"delta_percent": 5}, "80"),
        ("set_speech_rate", {"multiplier": 1.2}, "1.2"),
        ("adjust_speech_rate", {"delta": 0.1}, "1.1"),
        ("repeat_last_response", {}, "Exact earlier reply."),
        ("stop_speaking", {}, "Сейчас ничего не озвучивается."),
    ],
)
async def test_simple_tool_speaks_actual_outcome_in_one_request(name, args, expected):
    timers = Timers()
    timers.create(300, "первый", "ru")
    audio = AudioSettings(0.75, 1)
    registry = Registry(
        timers,
        audio,
        audio_available=True,
        status=lambda: {
            "provider": "codex",
            "timer_count": len(timers.list()),
            "mode": "wake",
            "volume_percent": 75,
            "speech_rate": 1,
        },
        last_reply=lambda: Reply(text="Exact earlier reply.", language="en"),
        stop_speaking=lambda: False,
    )
    provider = FakeLlmProvider(
        Decision(
            kind="tools",
            text="{result}",
            language="ru",
            calls=[local_call(name, **args)],
        )
    )
    agent = Agent(provider, registry, "Test prompt", max_iterations=4, context_turns=8, timeout=1)
    try:
        reply = await agent.turn("естественный запрос", "ru")
        assert expected in reply.text
        assert len(provider.requests) == 1
        assert agent.history[-1].steps[0].result.ok
        if name == "repeat_last_response":
            assert reply.language == "en"
    finally:
        await timers.close()


async def test_unresolved_tool_marker_never_becomes_an_answer():
    timers = Timers()
    registry = Registry(
        timers,
        AudioSettings(0.75, 1),
        audio_available=False,
        status=dict,
        last_reply=lambda: None,
        stop_speaking=lambda: False,
    )
    provider = FakeLlmProvider(Decision(kind="final", text="{time}", language="ru", calls=[]))
    agent = Agent(provider, registry, "Test prompt", max_iterations=4, context_turns=8, timeout=1)
    try:
        with pytest.raises(ProviderError, match="unresolved tool template"):
            await agent.turn("Который час?", "ru")
        assert not agent.history
    finally:
        await timers.close()
