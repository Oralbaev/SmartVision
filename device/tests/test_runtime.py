import asyncio
import json
from collections import deque
from time import perf_counter

import numpy as np
import pytest

from smartvision.agent import Decision, FakeLlmProvider, ProviderError
from smartvision.audio import Audio, worker
from smartvision.config import Settings
from smartvision.console import ConsoleEvent
from smartvision.errors import SpeechError
from smartvision.main import interactive
from smartvision.performance import current
from smartvision.runtime import Runtime, State
from smartvision.speech import Transcript, WakePhrases
from smartvision.tools import local_call


class Line:
    def __init__(self):
        self.in_use = False
        self.events = []

    async def use(self, label):
        assert not self.in_use, f"Overlapping operation {label}"
        self.in_use = True
        self.events.append(label)
        try:
            await asyncio.sleep(0)
        finally:
            self.in_use = False


class FakeAudio:
    def __init__(self, line):
        self.line = line

    def start_input(self):
        pass

    def close_input(self):
        pass

    def begin_command(self):
        pass

    async def cue(self, name, volume):
        await self.line.use(f"cue:{name}")

    async def capture(self, wait, maximum, silence, *, wake=False):
        await self.line.use("capture")
        return Audio(np.zeros(480, dtype=np.float32), 16000)

    async def play(self, audio, volume):
        await self.line.use("play")


class FakeSpeech:
    def __init__(self, line, transcripts=()):
        self.line = line
        self.transcripts = deque(transcripts)
        self.fail_synthesis = False

    async def prepare(self):
        pass

    async def warm_up(self, *args):
        pass

    async def transcribe(self, audio, *, wake=False):
        await self.line.use("stt")
        result = self.transcripts.popleft()
        if isinstance(result, Exception):
            raise result
        return result

    def languages(self):
        return ("ru", "en")

    async def synthesize(self, text, language, rate):
        await self.line.use("tts")
        if self.fail_synthesis:
            raise SpeechError("Synthesis failed.")
        return Audio(np.zeros(480, dtype=np.float32), 22050)


def reply(text="The answer.", language="en"):
    return Decision(kind="final", text=text, language=language, calls=[])


def setup(provider, *transcripts):
    line = Line()
    speech = FakeSpeech(line, transcripts)
    messages = []
    settings = Settings(playback_cooldown=0)
    runtime = Runtime(
        settings,
        provider,
        audio=FakeAudio(line),
        stt=speech,
        tts=speech,
        emit=messages.append,
    )
    return runtime, line, messages


async def test_voice_turn_timer_and_state_transitions():
    states = []

    class StateRuntime(Runtime):
        def transition(self, state):
            states.append(state)
            super().transition(state)

    line = Line()
    speech = FakeSpeech(line, [Transcript("What time is it?", "en")])
    tools = Decision(
        kind="tools",
        text="",
        language="en",
        calls=[local_call("get_current_datetime")],
    )
    messages = []
    runtime = StateRuntime(
        Settings(playback_cooldown=0),
        FakeLlmProvider(tools, reply()),
        audio=FakeAudio(line),
        stt=speech,
        tts=speech,
        emit=messages.append,
    )
    await runtime.prepare()
    try:
        runtime.timers.create(0.001, "Tea", "en")
        await runtime.voice_step()
        await asyncio.sleep(0.03)
        assert states[:6] == [
            State.LISTENING,
            State.TRANSCRIBING,
            State.THINKING,
            State.EXECUTING_TOOL,
            State.THINKING,
            State.SPEAKING,
        ]
        assert line.events[:6] == [
            "cue:listening",
            "capture",
            "cue:endpoint",
            "stt",
            "tts",
            "play",
        ]
        assert "Time is up. Tea." in messages
        assert line.events.count("play") == 2
        assert runtime.state == State.IDLE
    finally:
        await runtime.close()
    assert runtime.state == State.STOPPED


async def test_wake_filters_ambient_speech_before_provider_and_listens_for_follow_up():
    provider = FakeLlmProvider(reply(), reply("Follow-up."))
    rt, _, _ = setup(
        provider,
        Transcript("Background speech.", "en"),
        Transcript("Hello, SmartVision, how are you?", "en"),
        Transcript("And now?", "en"),
    )
    await rt.prepare()
    try:
        assert not await rt.voice_step(wake=True)
        assert provider.requests == []
        assert await rt.voice_step(wake=True)
        assert provider.requests[0].user == "how are you?"
        assert await rt.voice_step(follow_up=True)
        assert provider.requests[1].history[0].reply.text == "The answer."
    finally:
        await rt.close()


@pytest.mark.parametrize(
    "phrase",
    [
        "SmartVision…",
        "Привет, Смарт Вижен.",
        "Смарт Вижен. Смарт Вижен!",
    ],
)
async def test_wake_only_uses_one_cue_and_no_model_or_speech(phrase):
    provider = FakeLlmProvider()
    rt, line, _ = setup(provider, Transcript(phrase, "ru"))
    original_capture = rt.audio.capture

    async def capture(wait, maximum, silence, *, wake=False):
        if wake:
            return await original_capture(wait, maximum, silence, wake=True)
        await line.use("capture")
        return None

    rt.audio.capture = capture
    await rt.prepare()
    try:
        assert not await rt.voice_step(wake=True)
        assert not provider.requests
        assert line.events == ["capture", "stt", "cue:activation", "capture"]
    finally:
        await rt.close()


async def test_duration_limited_command_cannot_execute_tools():
    provider = FakeLlmProvider()
    rt, line, messages = setup(provider)

    async def limited(*_args):
        await line.use("capture")
        return Audio(np.zeros(1600, dtype=np.float32), 16000, truncated=True)

    rt.audio.capture = limited
    await rt.prepare()
    try:
        assert not await rt.voice_step()
        assert rt.last_error == "recognition"
        assert not provider.requests
        assert any("duration limit" in text for text in messages)
    finally:
        await rt.close()


async def test_idle_wake_and_combined_local_result_never_send_cloud_audio():
    class CloudStub:
        def __init__(self):
            self.calls = 0

        async def warm_up(self):
            pass

        async def transcribe(self, _audio):
            self.calls += 1
            raise AssertionError("Idle audio reached remote STT")

    provider = FakeLlmProvider(Decision(kind="final", text="Yes.", language="en", calls=[]))
    rt, _, _ = setup(
        provider,
        Transcript("ambient speech", "en"),
        Transcript("SmartVision, what time is it?", "en"),
    )
    cloud = CloudStub()
    rt.stt = cloud
    await rt.prepare()
    try:
        assert not await rt.voice_step(wake=True)
        assert not provider.requests
        assert await rt.voice_step(wake=True)
        assert provider.requests[0].user == "what time is it?"
        assert cloud.calls == 0
    finally:
        await rt.close()


async def test_partial_does_not_reach_agent_before_final_transcript():
    from smartvision.stt import StreamingSpeechRecognizer

    class StreamingStub(StreamingSpeechRecognizer):
        async def transcribe_stream(self, frames, show_partial):
            async for _ in frames:
                show_partial("Start ten timers.")
                ready.set()
            await finalize.wait()
            return Transcript("What time is it?", "en", provider="gemini-live")

    ready = asyncio.Event()
    finalize = asyncio.Event()
    provider = FakeLlmProvider(Decision(kind="final", text="Hello.", language="en", calls=[]))
    rt, line, _ = setup(provider)
    rt.stt = StreamingStub()

    async def capture(*_args, feed):
        await line.use("capture")
        chunk = Audio(np.zeros(1600, dtype=np.float32), 16000)
        feed.push(chunk)
        return chunk

    rt.audio.capture = capture
    await rt.prepare()
    task = asyncio.create_task(rt.voice_step())
    try:
        await asyncio.wait_for(ready.wait(), 1)
        assert not provider.requests
        finalize.set()
        await task
        assert [request.user for request in provider.requests] == ["What time is it?"]
    finally:
        await rt.close()


async def test_active_recognition_failure_offers_one_short_retry():
    provider = FakeLlmProvider()
    rt, _, _ = setup(
        provider, SpeechError("No final transcript"), SpeechError("No final transcript")
    )
    await rt.prepare()
    try:
        assert await rt.voice_step(follow_up=True)
        assert not await rt.voice_step(follow_up=True)
        assert not provider.requests
    finally:
        await rt.close()


async def test_combined_wake_passes_original_command_without_second_capture():
    provider = FakeLlmProvider(reply())
    rt, line, _ = setup(
        provider,
        Transcript("Привет, Смарт Вижен, расскажи мне про космос.", "ru"),
    )
    await rt.prepare()
    try:
        assert await rt.voice_step(wake=True)
        assert provider.requests[0].user == "расскажи мне про космос."
        assert line.events.count("capture") == 1
    finally:
        await rt.close()


async def test_conversation_expiry_is_silent_and_keeps_history():
    provider = FakeLlmProvider(reply(), reply("Still in context."))
    rt, line, _ = setup(
        provider,
        Transcript("SmartVision, how are you?", "en"),
        Transcript("And you?", "en"),
    )
    await rt.prepare()
    try:
        assert await rt.voice_step(wake=True)
        assert await rt.voice_step(follow_up=True)

        async def no_speech(wait, maximum, silence, *, wake=False):
            assert wait == 12

        rt.audio.capture = no_speech
        before = line.events[:]
        assert not await rt.voice_step(follow_up=True)
        assert line.events == before
        assert len(provider.requests) == 2
        assert len(rt.agent.history) == 2
        assert rt.state == State.IDLE
    finally:
        await rt.close()


async def test_voice_failures_recover():
    rt, line, messages = setup(FakeLlmProvider(reply()), SpeechError("Recognition failed."))
    await rt.prepare()
    try:
        await rt.voice_step()
        assert rt.last_error == "recognition"
        assert "cue:error" in line.events
        rt.tts.fail_synthesis = True
        await rt.submit("Test synthesis.")
        assert rt.last_error == "playback"
        assert "The answer." in messages
        assert rt.state == State.IDLE
    finally:
        await rt.close()


async def test_provider_failure_recovery_and_local_timer():
    class Recovering(FakeLlmProvider):
        async def decide(self, request):
            if not self.requests:
                self.requests.append(request)
                raise ProviderError("offline", "Connection unavailable.")
            return await super().decide(request)

    rt, _, messages = setup(Recovering(reply()))
    await rt.prepare()
    try:
        await rt.submit("Question")
        assert rt.last_error == "offline"
        await rt.submit("/timer 1 Tea")
        assert rt.timers.list()[0]["label"] == "Tea"
        assert await rt.submit("Try again")
        assert rt.last_error is None
        assert "The answer." in messages
    finally:
        await rt.close()


async def test_slow_feedback_plays_once_while_provider_is_pending():
    blocked = asyncio.Event()
    entered = asyncio.Event()

    class Slow(FakeLlmProvider):
        async def decide(self, request):
            entered.set()
            await blocked.wait()
            return await super().decide(request)

    rt, line, _ = setup(Slow(reply()))
    rt.settings.slow_feedback_seconds = 0.01
    cue_played = asyncio.Event()
    cue = rt.audio.cue

    async def listen(name, volume):
        await cue(name, volume)
        if name == "slow":
            cue_played.set()

    rt.audio.cue = listen
    await rt.prepare()
    try:
        turn = asyncio.create_task(rt.submit("A slow question"))
        await asyncio.wait_for(entered.wait(), 1)
        await asyncio.wait_for(cue_played.wait(), 1)
        assert not turn.done()
        blocked.set()
        assert await turn
        assert line.events.count("cue:slow") == 1
        assert line.events.index("cue:slow") < line.events.index("tts")
    finally:
        await rt.close()


async def test_timeout_returns_to_idle_and_next_request_succeeds():
    class Recovering(FakeLlmProvider):
        timed_out = False

        async def decide(self, request):
            if not self.timed_out:
                self.timed_out = True
                await asyncio.Future()
            return await super().decide(request)

    rt, line, _ = setup(Recovering(reply()))
    rt.agent.timeout = 0.02
    await rt.prepare()
    try:
        assert not await rt.submit("Question")
        assert rt.last_error == "timeout"
        assert rt.state == State.IDLE
        assert line.events.count("cue:error") == 1
        assert await rt.submit("Try again")
        assert rt.last_error is None
    finally:
        await rt.close()


async def test_cancel_active_speech_and_clear_conversation():
    rt, line, messages = setup(FakeLlmProvider(reply()))
    started = asyncio.Event()

    async def blocked(audio, volume):
        line.events.append("play")
        started.set()
        await asyncio.Future()

    rt.audio.play = blocked
    await rt.prepare()
    try:
        request = asyncio.create_task(rt.submit("Question"))
        await started.wait()
        assert rt.stop_speaking()
        assert not await request
        assert line.events[-2:] == ["cue:cancel", "cue:idle"]
        assert rt.last_reply.text == "The answer."
        rt.audio.play = FakeAudio(line).play
        await rt.submit("/repeat")
        assert messages[-1] == "The answer."
        await rt.submit("/new")
        assert rt.last_reply is None
        assert not rt.agent.history
    finally:
        await rt.close()


async def test_worker_cancellation_waits_for_blocking_operation_cleanup():
    ready = asyncio.Event()
    closed = asyncio.Event()
    loop = asyncio.get_running_loop()

    def run(stop):
        loop.call_soon_threadsafe(ready.set)
        assert stop.wait(1)
        loop.call_soon_threadsafe(closed.set)

    task = asyncio.create_task(worker(run))
    await ready.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert closed.is_set()


@pytest.mark.parametrize(
    "mode,expected", [("enter", {}), ("wake", {"wake": True, "follow_up": False})]
)
async def test_interactive_activation_routes_enter_and_wake_separately(monkeypatch, mode, expected):
    calls = []

    class TestConsole:
        available = True
        sent_enter = False

        def poll(self):
            if calls:
                return ConsoleEvent(eof=True)
            if mode == "enter" and not self.sent_enter:
                self.sent_enter = True
                return ConsoleEvent()
            return None

    class TestRuntime:
        last_error = None

        async def ready(self):
            pass

        async def voice_step(self, **kwargs):
            calls.append(kwargs)
            return False

    monkeypatch.setattr("smartvision.main.Console", TestConsole)
    await asyncio.wait_for(interactive(TestRuntime(), mode), timeout=1)
    assert calls == [expected]


async def test_single_round_tool_reply_reaches_speech():
    decision = Decision(
        kind="tools",
        text="The result is {value}.",
        language="en",
        calls=[local_call("calculate", expression="1+1")],
    )
    provider = FakeLlmProvider(decision)
    rt, line, messages = setup(provider, Transcript("What is one plus one?", "en"))
    await rt.prepare()
    try:
        await rt.voice_step()
        assert "The result is 2." in messages
        assert "play" in line.events
        assert len(provider.requests) == 1
    finally:
        await rt.close()


async def test_performance_reports_first_reply_audio_separately_from_full_playback():
    rt, _, messages = setup(
        FakeLlmProvider(reply("Private answer")), Transcript("Private request", "en")
    )
    rt.metrics = True
    original_capture = rt.audio.capture

    async def capture(*args):
        current.get().last_speech_at = perf_counter() - 0.72
        return await original_capture(*args)

    async def play(audio, volume):
        first = perf_counter()
        await asyncio.sleep(0.05)
        return first

    rt.audio.capture = capture
    rt.audio.play = play
    await rt.prepare()
    try:
        await rt.voice_step()
        payload = next(
            value.removeprefix("Performance ")
            for value in messages
            if value.startswith("Performance ")
        )
        assert "Private" not in payload
        timing = json.loads(payload)
        assert timing["llm_requests"] == 1
        assert timing["first_audible_reply_ms"] >= 720
        assert timing["playback_call_ms"] >= 45
        assert timing["processing_to_reply_ms"] < timing["playback_call_ms"]
    finally:
        await rt.close()


def test_wake_word_matching():
    wake = WakePhrases(Settings().wake_phrases)
    assert wake.match("Привет, SmartVision!") == ""
    assert wake.match("Hello SmartVision, what time is it?") == "what time is it?"
    assert wake.match("Привет, Смарт-вишн. Сколько времени?") == "Сколько времени?"
    assert wake.match("Смартвижен!") == ""
    assert wake.match("Смарт Визион, который час?") == "который час?"
    assert wake.match("I said SmartVision yesterday.") is None
    assert wake.match("Smart Visionary") is None
    assert wake.match("Привет! СмартVision") == ""
    assert wake.match("СмартVision Сколько сейчас времени?") == "Сколько сейчас времени?"
    assert wake.match("Привет, SmartIren!") == ""
    assert wake.match("SmartIren что ты видишь?") is None
    assert wake.match("Привет, Ирина!") is None
    assert WakePhrases("Computer").match("SmartVision") is None
