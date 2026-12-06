import asyncio
from threading import Event

import numpy as np
import pytest

from smartvision.agent import Decision, FakeLlmProvider
from smartvision.audio import Audio, SoundDeviceAudio
from smartvision.cloud_stt import language_hint
from smartvision.config import Settings
from smartvision.errors import AudioError, SpeechError
from smartvision.preferences import load_preferences, save_preferences
from smartvision.runtime import Runtime, State
from smartvision.spoken_text import normalize_speech
from smartvision.tools import local_call
from smartvision.tts import SpeechOutput


@pytest.mark.parametrize(
    ("source", "language", "expected"),
    [
        ("15% of 4500", "en", "fifteen percent of four thousand five hundred"),
        ("−4.500", "en", "minus four point five zero zero"),
        ("4,500 ₸", "kk", "төрт үтір бес нөл нөл теңге"),
        ("2 км", "ru", "два километра"),
        ("14:19", "kk", "он төрт, он тоғыз"),
        ("02.12.2026", "ru", "два декабря две тысячи двадцать шесть"),
        ("**5 × 2 = 10**", "en", "five times two equals ten"),
        ("5 * 2 / 10", "en", "five times two divided by ten"),
    ],
)
def test_spoken_text_preserves_numeric_values(source, language, expected):
    assert normalize_speech(source, language) == expected


def test_preferences_merge_precedence_and_ignore_sensitive_keys(tmp_path):
    config = tmp_path / ".env"
    config.write_text("SMARTVISION_SPEECH_LANGUAGE=ru", encoding="utf-8")
    path = tmp_path / ".runtime" / "preferences.json"
    path.parent.mkdir()
    path.write_text(
        '{"version":1,"speech_language":"kk","gemini_api_key":"ignored","allow_cloud_tts":true}',
        encoding="utf-8",
    )
    save_preferences(path, {"speech_rate": 1.2})
    assert not {"gemini_api_key", "allow_cloud_tts"} & load_preferences(path).keys()
    assert "ignored" not in path.read_text(encoding="utf-8")
    assert Settings.load(config, {}).speech_language == "ru"
    assert Settings.load(config, {"SMARTVISION_SPEECH_LANGUAGE": "en"}).speech_language == "en"
    assert Settings.load(config, {}).speech_rate == 1.2
    path.write_text("{", encoding="utf-8")
    assert Settings.load(config, {}).speech_rate == 1


async def test_unsupported_speech_does_not_run_tools():
    provider = FakeLlmProvider()
    runtime = Runtime(Settings(), provider)
    try:
        assert not await runtime._operation(lambda: runtime._respond("Salom", "uz"))
        assert not await runtime.submit("नमस्ते")
        assert not runtime.agent.history
        assert runtime.state == State.IDLE
    finally:
        await runtime.close()


async def test_language_switch_persists_and_auto_reply_is_spoken_in_known_language(tmp_path):
    path = tmp_path / "preferences.json"
    runtime = Runtime(Settings(preferences_path=path), FakeLlmProvider())
    try:
        first = await runtime.registry.execute(
            local_call("set_assistant_language", language="kk"), "ru"
        )
        assert first.ok and first.data["language"] == "kk"
        assert load_preferences(path)["speech_language"] == "kk"
        second = await runtime.registry.execute(
            local_call("set_assistant_language", language="auto"), "kk"
        )
        assert second.ok and second.data["language"] == "kk"
        assert load_preferences(path)["speech_language"] == "auto"
        assert runtime.registry.render_reply("{result}", second, "kk") == "Сөйлесу тілі өзгертілді."
    finally:
        await runtime.close()


async def test_fixed_language_refuses_wrong_conversational_reply_and_recovers():
    provider = FakeLlmProvider(
        Decision(kind="final", text="Hi!", language="en", calls=[]),
        Decision(kind="final", text="Сәлем!", language="kk", calls=[]),
    )
    runtime = Runtime(Settings(speech_language="kk"), provider)
    try:
        assert not await runtime.submit("Сәлем")
        assert runtime.last_reply is None
        assert not runtime.agent.history
        assert await runtime.submit("Сәлем")
        assert runtime.language == "kk"
    finally:
        await runtime.close()


def test_cloud_stt_hints_cover_supported_languages():
    assert language_hint(Settings()) == ["ru-RU", "en-US", "kk-KZ"]
    assert language_hint(Settings(speech_language="kk")) == ["kk-KZ"]


class Local:
    first_chunk_ms = 20

    def __init__(self):
        self.calls = []

    async def synthesize(self, text, language, rate):
        self.calls.append((text, language, rate))
        return Audio(np.zeros(20, np.float32), 16000)

    def voice_id(self, _language):
        return "some-model"


class Cloud:
    latency_ms = 40

    def __init__(self):
        self.calls = []
        self.fail = False

    async def synthesize(self, text, language):
        self.calls.append((text, language))
        if self.fail:
            raise SpeechError("temporary disconnect")
        return Audio(np.ones(20, np.float32), 24000)


async def test_tts_cloud_consent_and_local_only_for_tools_or_negation():
    local = Local()
    disabled = SpeechOutput(Settings(tts_provider="gemini"), local)
    assert disabled.cloud is None
    output = SpeechOutput(Settings(tts_provider="auto", allow_cloud_tts=True), local)
    cloud = output.cloud = Cloud()
    assert (await output.synthesize("Hello!", "en", 1)).rate == 24000
    for phrase, local_only in (
        ("You are ready", True),
        ("Do not change that", False),
        ("It is 15", False),
        ("You have twenty seconds", False),
        ("Жиырма секунд қалды", False),
    ):
        assert (await output.synthesize(phrase, "en", 1, local_only=local_only)).rate == 16000
    assert len(cloud.calls) == 1
    cloud.fail = True
    assert (await output.synthesize("Good morning", "en", 1)).rate == 16000
    assert output.fallback and output.route == "piper"


async def test_tts_failure_keeps_completed_timer_and_next_turn_can_repeat():
    decision = Decision(
        kind="tools",
        text="{result}",
        language="kk",
        calls=[local_call("create_timer", seconds=20)],
    )

    class AudioPort:
        async def cue(self, *_):
            return None

        async def play(self, *_):
            return None

    class VoicePort:
        attempts = 0

        def languages(self):
            return ("kk",)

        async def synthesize(self, *_):
            self.attempts += 1
            if self.attempts == 1:
                raise SpeechError("test synthesis failure")
            return Audio(np.zeros(16, np.float32), 16000)

    runtime = Runtime(
        Settings(speech_language="kk", playback_cooldown=0),
        FakeLlmProvider(decision, decision),
        audio=AudioPort(),
        tts=VoicePort(),
    )
    try:
        assert not await runtime.submit("Жиырма секундқа таймер қой.")
        assert runtime.last_error == "playback"
        assert len(runtime.timers.list()) == 1
        assert runtime.agent.history[-1].steps[0].result.ok
        assert await runtime.submit("Жиырма секундқа таймер қой.")
        assert len(runtime.timers.list()) == 2
        assert runtime.state == State.IDLE
    finally:
        await runtime.close()


async def test_unplugged_speaker_during_error_feedback_returns_to_idle():
    class Output:
        async def cue(self, *_):
            raise AudioError("test speaker unavailable")

        async def play(self, *_):
            raise AudioError("test speaker unavailable")

    class Voice:
        def languages(self):
            return ("ru",)

        async def synthesize(self, *_):
            return Audio(np.zeros(16, np.float32), 16000)

    reply = Decision(kind="final", text="Привет!", language="ru", calls=[])
    runtime = Runtime(Settings(), FakeLlmProvider(reply), audio=Output(), tts=Voice())
    try:
        assert not await runtime.submit("Привет")
        assert runtime.last_error == "audio"
        assert runtime.last_reply.text == reply.text
        assert runtime.state == State.IDLE
    finally:
        await runtime.close()


async def test_stream_queue_preserves_order_and_closes_on_cancellation():
    audio = object.__new__(SoundDeviceAudio)
    audio._ring = None
    audio.settings = Settings()
    seen = []

    def play(stop, queue, finished, _volume):
        while not stop.is_set() and (not finished.is_set() or not queue.empty()):
            if queue.empty():
                stop.wait(0.005)
                continue
            seen.append(int(queue.get_nowait().samples[0]))
        return None, len(seen)

    audio._play_chunks = play

    def produce(_stop, send):
        for value in range(20):
            send(Audio(np.array([value]), 16000))

    assert await audio.play_chunks(produce, 1) == (None, 20)
    assert seen == list(range(20))
    player_started, player_exited = Event(), Event()
    producer_started, producer_exited = Event(), Event()

    def blocked_play(stop, *_):
        player_started.set()
        stop.wait(2)
        player_exited.set()
        return None, 0

    def blocked_produce(stop, send):
        producer_started.set()
        while not stop.is_set():
            send(Audio(np.zeros(160, np.float32), 16000))
        producer_exited.set()

    audio._play_chunks = blocked_play
    task = asyncio.create_task(audio.play_chunks(blocked_produce, 1))
    assert await asyncio.to_thread(player_started.wait, 2)
    assert await asyncio.to_thread(producer_started.wait, 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert player_exited.is_set() and producer_exited.is_set()
