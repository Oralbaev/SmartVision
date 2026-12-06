import asyncio

import pytest

from smartvision.agent import Reply
from smartvision.tools import AudioSettings, Registry, Timers, ToolFailure, calculate, local_call


@pytest.mark.parametrize(
    "expression,answer",
    [
        ("15% of 4500", 675),
        ("2^3 + (4 × 5)", 28),
        ("18 ÷ 3", 6),
        ("100*(1 + 10%)", 110),
    ],
)
def test_calculator(expression, answer):
    assert calculate(expression) == pytest.approx(answer)


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os')",
        "(1).__class__",
        "True",
        "[1,2]",
        "2**99999",
        "1e200",
        "1/0",
    ],
)
def test_calculator_rejects_unsafe_or_unbounded_input(expression):
    with pytest.raises(ToolFailure):
        calculate(expression)


async def test_timer_creation_expiry_and_cancellation():
    timers = Timers()
    try:
        short = timers.create(0.01, "Tea", "en")
        slow = timers.create(20, "", "en")
        assert timers.list()
        assert timers.cancel(slow["timer_id"])["cancelled"]
        with pytest.raises(ToolFailure, match="timer_not_found"):
            timers.cancel(slow["timer_id"])
        due = await asyncio.wait_for(timers.finished.get(), 1)
        assert (due.id, due.label) == (short["timer_id"], "Tea")
        assert not timers.list()
        assert timers.finished.empty()
    finally:
        await timers.close()


def make_registry(audio, enabled=True):
    return Registry(
        Timers(),
        audio,
        audio_available=enabled,
        status=lambda: {"provider": "offline"},
        last_reply=lambda: Reply(text="Привет.", language="ru"),
        stop_speaking=lambda: False,
    )


async def test_validator_and_relative_audio_controls():
    audio = AudioSettings(0.75, 1)
    registry = make_registry(audio)
    bad_volume = await registry.execute(local_call("set_assistant_volume", percent=110), "en")
    assert bad_volume.error == "invalid_arguments"
    bad_rate = await registry.execute(local_call("set_speech_rate", multiplier="1.2"), "en")
    assert bad_rate.error == "invalid_arguments"
    louder = await registry.execute(local_call("adjust_assistant_volume", delta_percent=50), "en")
    assert louder.data == {"percent": 100}
    slower = await registry.execute(local_call("adjust_speech_rate", delta=-0.2), "en")
    assert slower.data == {"multiplier": 0.8}
    stopped = await registry.execute(local_call("stop_speaking"), "en")
    assert stopped.data == {"interrupted": False}


async def test_invalid_tool_arguments_and_availability():
    registry = make_registry(AudioSettings(0.75, 1), enabled=False)
    catalog = {spec["name"]: spec for spec in registry.catalog()}
    assert "set_assistant_volume" not in catalog
    assert "describe_environment" not in catalog
    assert catalog["create_timer"]["arguments"]["properties"]["seconds"]["maximum"] == 86400
    assert (
        await registry.execute(local_call("describe_environment"), "en")
    ).error == "unknown_tool"
    assert (
        await registry.execute(
            local_call(
                "set_speech_rate",
                multiplier=1.25,
            ),
            "en",
        )
    ).error == "tool_unavailable"
    call = local_call("calculate", expression="1+1")
    duplicate = call.model_copy(update={"arguments": call.arguments * 2})
    assert (await registry.execute(duplicate, "en")).error == "duplicate_argument"
    assert (await registry.execute(local_call("list_timers", unexpected=1), "en")).error == (
        "invalid_arguments"
    )
    assert (await registry.execute(local_call("repeat_last_response"), "en")).data == {
        "text": "Привет.",
        "language": "ru",
    }
