import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from enum import StrEnum
from functools import partial
from typing import TYPE_CHECKING

from .agent import Agent, LlmProvider, ProviderError, Reply
from .config import Settings
from .errors import AudioError, SpeechError
from .language import SUPPORTED, visible_language
from .performance import current, measure, ms
from .preferences import Preferences, load_preferences, save_preferences
from .spoken_text import normalize_speech
from .tools import (
    AudioSettings,
    LanguageSelection,
    NoArguments,
    Registry,
    StyleSelection,
    Timer,
    Timers,
    Tool,
    ToolFailure,
    VoiceSelection,
    local_call,
)

if TYPE_CHECKING:
    from .audio import SoundDeviceAudio
    from .speech import LocalVoices
    from .stt import SpeechRecognizer, Transcript
    from .terminal import Terminal
    from .wake import WakeDetector


class State(StrEnum):
    IDLE = "idle"
    ACTIVATED = "activated"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    THINKING = "thinking"
    EXECUTING_TOOL = "executing_tool"
    SPEAKING = "speaking"
    AWAITING_FOLLOW_UP = "awaiting_follow_up"
    ERROR = "error"
    STOPPED = "stopped"


TRANSITIONS = {
    State.IDLE: {
        State.ACTIVATED,
        State.LISTENING,
        State.AWAITING_FOLLOW_UP,
        State.THINKING,
        State.SPEAKING,
    },
    State.ACTIVATED: {State.LISTENING, State.TRANSCRIBING, State.SPEAKING},
    State.LISTENING: {State.TRANSCRIBING},
    State.TRANSCRIBING: {State.LISTENING, State.THINKING, State.SPEAKING},
    State.THINKING: {State.EXECUTING_TOOL, State.SPEAKING},
    State.EXECUTING_TOOL: {State.THINKING, State.SPEAKING},
    State.SPEAKING: {State.LISTENING},
    State.AWAITING_FOLLOW_UP: {State.LISTENING},
    State.ERROR: {State.SPEAKING},
    State.STOPPED: set(),
}
MESSAGES = {
    "ru": {
        "ready": "Смарт Вижен готов.",
        "activated": "Слушаю.",
        "offline": "Разговор с ИИ временно недоступен. Локальные таймеры продолжают работать.",
        "auth": "Для разговора с ИИ нужно войти в Кодекс через аккаунт Чат Джи Пи Ти.",
        "gemini_auth": "Проверьте ключ Gemini в настройках Смарт Вижен.",
        "quota": "Лимит запросов исчерпан. Локальные команды доступны.",
        "unavailable": "Модель сейчас недоступна. Попробуйте позже.",
        "safety": "Не могу ответить на этот запрос.",
        "rate_limit": "Достигнут лимит Кодекса. Попробуйте позже.",
        "timeout": "Время ожидания ответа истекло. Попробуйте ещё раз.",
        "provider": "Не удалось получить ответ. Попробуйте ещё раз.",
        "recognition": "Не удалось распознать речь. Попробуйте ещё раз.",
        "playback": "Не удалось озвучить ответ.",
        "audio": "Не удалось использовать микрофон или динамик.",
        "voice_missing": "Для языка ответа нет установленного голоса. Ответ доступен в тексте.",
        "new": "Начат новый разговор.",
        "empty": "Предыдущего ответа пока нет.",
        "timer": "Время вышло",
    },
    "en": {
        "ready": "SmartVision is ready.",
        "activated": "Listening.",
        "offline": "AI conversation is temporarily unavailable. Local timers are still running.",
        "auth": "Sign in to the Codex CLI with ChatGPT to use AI conversation.",
        "gemini_auth": "Check the Gemini key in SmartVision settings.",
        "quota": "The request limit has been reached. Local commands are still available.",
        "unavailable": "The model is unavailable. Please try again later.",
        "safety": "I can't answer that request.",
        "rate_limit": "The Codex usage limit was reached. Try again later.",
        "timeout": "The assistant timed out. Please try again.",
        "provider": "I couldn't get an answer. Please try again.",
        "recognition": "I couldn't recognize that. Please try speaking again.",
        "playback": "I couldn't play the spoken answer.",
        "audio": "I couldn't use the microphone or speaker.",
        "voice_missing": "The reply is available as text. There is no installed voice for its language.",
        "new": "A new conversation has started.",
        "empty": "There is no previous answer yet.",
        "timer": "Time is up",
    },
    "kk": {
        "ready": "Смарт Вижен дайын.",
        "activated": "Тыңдап тұрмын.",
        "offline": "Жасанды интеллект уақытша қолжетімсіз. Таймерлер жұмыс істеп тұр.",
        "auth": "Сөйлесу үшін Кодекске Чат Джи Пи Ти арқылы кіріңіз.",
        "gemini_auth": "Смарт Вижен баптауларындағы Gemini кілтін тексеріңіз.",
        "quota": "Сұрау лимиті аяқталды. Жергілікті командалар қолжетімді.",
        "unavailable": "Модель қолжетімсіз. Кейінірек қайталап көріңіз.",
        "safety": "Бұл сұрауға жауап бере алмаймын.",
        "rate_limit": "Кодекс лимитіне жеттіңіз. Кейінірек қайталап көріңіз.",
        "timeout": "Жауап күту уақыты аяқталды. Қайталап көріңіз.",
        "provider": "Жауап алу мүмкін болмады. Қайталап көріңіз.",
        "recognition": "Сөзіңізді тану мүмкін болмады. Қайта айтып көріңіз.",
        "playback": "Жауапты дыбыстау мүмкін болмады.",
        "audio": "Микрофонды немесе динамикті пайдалану мүмкін болмады.",
        "voice_missing": "Жауап мәтін түрінде берілді. Бұл тілге арналған дауыс орнатылмаған.",
        "new": "Жаңа әңгіме басталды.",
        "empty": "Алдыңғы жауап жоқ.",
        "timer": "Уақыт аяқталды",
    },
}
NEW_CONVERSATION = {"новый разговор", "new conversation", "жаңа әңгіме"}
STOP_CONTROL = {
    "остановись",
    "стоп",
    "подожди",
    "хватит",
    "stop speaking",
    "stop",
    "wait",
    "тоқта",
    "күте тұр",
    "жетеді",
}
STYLES = {
    "short": "Answer in one short sentence when possible.",
    "balanced": "Prefer one to three natural spoken sentences.",
    "detailed": "Give a direct answer first, then the useful detail and context.",
}
LANGUAGE_NUDGE = {
    "ru": "Я поддерживаю русский, казахский и английский. Повторите на одном из них.",
    "kk": "Қазақша, орысша немесе ағылшынша қайта айтып көріңіз.",
    "en": "Please try again in English, Kazakh, or Russian.",
}
END_CONVERSATION = {
    "закончи разговор",
    "закончим разговор",
    "end conversation",
    "that's all",
    "әңгімені аяқта",
}
LOCAL_COMMANDS = {
    "/time": ("get_current_datetime", None),
    "/calc": ("calculate", "expression"),
    "/timer": ("create_timer", "seconds"),
    "/timers": ("list_timers", None),
    "/cancel-timer": ("cancel_timer", "timer_id"),
    "/volume": ("set_assistant_volume", "percent"),
    "/rate": ("set_speech_rate", "multiplier"),
    "/status": ("get_assistant_status", None),
    "/language": ("set_assistant_language", "language"),
    "/style": ("set_response_style", "style"),
    "/voices": ("get_available_voices", None),
    "/reset-preferences": ("reset_preferences", None),
    "/capabilities": ("get_assistant_capabilities", None),
}
HELP = (
    "Commands: /time, /calc EXPRESSION, /timer SECONDS [LABEL], /timers, /cancel-timer ID, "
    "/volume PERCENT, /rate MULTIPLIER, /language auto|ru|kk|en, "
    "/style short|balanced|detailed, /voices, /reset-preferences, "
    "/status, /capabilities, /repeat, /new, /end, /stop, /quit"
)


class Runtime:
    def __init__(
        self,
        settings: Settings,
        provider: LlmProvider,
        *,
        audio: "SoundDeviceAudio | None" = None,
        stt: "SpeechRecognizer | None" = None,
        wake_stt: "SpeechRecognizer | None" = None,
        stt_fallback: "SpeechRecognizer | None" = None,
        presentation: "Terminal | None" = None,
        tts: "LocalVoices | None" = None,
        wake_detector: "WakeDetector | None" = None,
        metrics: bool = False,
        verbose: bool = False,
        emit: Callable[[str], None] = print,
    ) -> None:
        self.settings = settings
        self.audio = audio
        self.stt = stt
        self.wake_stt = wake_stt or stt
        self.stt_fallback = stt_fallback
        self.presentation = presentation
        self._retry_pending = False
        self.tts = tts
        self.metrics = metrics
        self.verbose = verbose
        self.emit = emit
        self.state = State.IDLE
        self.language = (
            settings.speech_language
            if settings.speech_language in SUPPORTED
            else settings.default_language
        )
        self._language_change = False
        self._prompt = settings.prompt()
        self.voice_mode = "enter" if audio else "text"
        self.last_reply: Reply | None = None
        self.last_error: str | None = None
        self.volume = AudioSettings(settings.volume, settings.speech_rate)
        self.timers = Timers()
        self.registry = Registry(
            self.timers,
            self.volume,
            audio_available=bool(audio and tts),
            status=self.status,
            last_reply=lambda: self.last_reply,
            stop_speaking=self.stop_speaking,
            preference_tools=self._preference_tools(),
            save_audio_preference=lambda key, value: self._save({key: value}),
        )
        self.agent = Agent(
            provider,
            self.registry,
            f"{self._prompt}\n\n{STYLES[settings.response_style]}",
            max_iterations=settings.tool_iterations,
            context_turns=settings.context_turns,
            timeout=(
                min(settings.request_timeout, settings.interaction_timeout)
                if settings.provider == "gemini"
                else settings.request_timeout
            ),
        )
        self._gate = asyncio.Lock()
        self._current: asyncio.Task | None = None
        self._user_cancel = False
        self._silent_cancel = False
        self._closing = False
        self._notice_task: asyncio.Task | None = None
        self._timer_pending = False
        self._wake_detector = wake_detector

    def _save(self, changes: dict) -> None:
        if self.settings.preferences_path:
            save_preferences(self.settings.preferences_path, changes)

    def _set_language(self, language: str) -> dict:
        self._save({"speech_language": language})
        self.settings.speech_language = language
        if language in SUPPORTED:
            self.language = language
        self._language_change = True
        return {"language_mode": language, "language": self.language}

    def _set_style(self, style: str) -> dict:
        self._save({"response_style": style})
        self.settings.response_style = style
        self.agent.instructions = f"{self._prompt}\n\n{STYLES[style]}"
        return {"style": style}

    def _set_voice(self, language: str, voice: str) -> dict:
        local = getattr(self.tts, "local", None)
        if local is None:
            raise ToolFailure("tool_unavailable")
        previous = local.paths.copy(), local.selected.copy()
        try:
            local.select(language, voice)
            path = self.settings.preferences_path
            choices = load_preferences(path).get("selected_voices", {}) if path else {}
            choices[language] = local.selected[language]
            self._save({"selected_voices": choices})
        except (OSError, ValueError):
            local.paths, local.selected = previous
            raise ToolFailure("voice_unavailable") from None
        return {"voice_language": language, "voice": local.voice_id(language)}

    def _reset_preferences(self) -> dict:
        defaults = Preferences()
        self._save(defaults.model_dump(exclude={"version"}))
        self.settings.speech_language = defaults.speech_language
        self.settings.response_style = defaults.response_style
        self.agent.instructions = f"{self._prompt}\n\n{STYLES[defaults.response_style]}"
        self.volume.volume, self.volume.rate = defaults.volume, defaults.speech_rate
        self.settings.selected_voices.clear()
        local = getattr(self.tts, "local", None)
        if local is not None:
            local.paths = self.settings.voice_paths()
            local.selected.clear()
        return {"reset": True}

    def _preference_tools(self) -> tuple[Tool, ...]:
        local = getattr(self.tts, "local", None)
        return (
            Tool(
                "set_assistant_language",
                "Set the explicitly requested conversation language or automatic detection.",
                LanguageSelection,
                lambda a, _: self._set_language(a.language),
            ),
            Tool(
                "set_response_style",
                "Set the requested answer length and detail.",
                StyleSelection,
                lambda a, _: self._set_style(a.style),
            ),
            Tool(
                "reset_preferences",
                "Reset language mode, voice, style, volume and speaking rate.",
                NoArguments,
                lambda a, _: self._reset_preferences(),
            ),
            Tool(
                "get_available_voices",
                "List installed and catalogued local speech voices.",
                NoArguments,
                lambda a, _: {"voices": local.list_voices() if local else []},
            ),
            Tool(
                "set_assistant_voice",
                "Select an installed local voice ID, optionally followed by :speaker_id. "
                "List voices first if the ID is unclear. Use default to reset a language.",
                VoiceSelection,
                lambda a, _: self._set_voice(a.language, a.voice),
                True,
            ),
        )

    def status(self) -> dict:
        return {
            "state": self.state.value,
            "provider": self.settings.provider,
            "mode": self.voice_mode,
            "language_mode": self.settings.speech_language,
            "language": self.language,
            "response_style": self.settings.response_style,
            "speech_languages": list(self.tts.languages()) if self.tts else [],
            "timer_count": len(self.timers.list()),
            "volume_percent": round(self.volume.volume * 100, 1),
            "speech_rate": self.volume.rate,
        }

    def transition(self, state: State) -> None:
        if state == self.state:
            return
        if self.state == State.STOPPED or (
            state not in TRANSITIONS[self.state]
            and state not in {State.IDLE, State.ERROR, State.STOPPED}
        ):
            raise RuntimeError(f"Invalid runtime transition {self.state} to {state}.")
        if self.verbose:
            self.emit(f"State {self.state.value} → {state.value}")
        self.state = state
        if self.presentation:
            self.presentation.change_state(
                "waiting" if state == State.IDLE and self.voice_mode == "wake" else state.value
            )

    async def prepare(self) -> None:
        ui = self.presentation
        if ui:
            llm = (
                self.settings.gemini_model
                if self.settings.provider == "gemini"
                else self.settings.provider
            )
            llm_status = (
                "ERROR"
                if self.settings.provider == "gemini" and not self.settings.gemini_api_key
                else "CONFIGURED"
            )
            ui.component("LLM", llm, llm_status)
            ui.component("Mode", self.voice_mode, "READY")
            if self.audio and self.stt:
                ui.component("Microphone", "Selected input", "LOADING")
                ui.component("STT", self.settings.stt_provider, "LOADING")
                ui.component("VAD", self.settings.vad_backend, "CONFIGURED")
            if self.tts:
                ui.component("TTS", "Local voices", "LOADING")
        if self.audio and self.stt:
            try:
                self.audio.start_input()
                if ui:
                    device = self.audio.device_info("input")
                    ui.component("Microphone", f"{device['name']} · {device['rate']} Hz", "READY")
                    ui.component("VAD", self.settings.vad_backend, "CONFIGURED")
            except AudioError as exc:
                self.emit(str(exc))
                if ui:
                    ui.component("Microphone", str(exc), "ERROR")
        if self.tts:
            try:
                await self.tts.prepare()
                await self.tts.warm_up(self.language)
                if not self.tts.languages():
                    raise SpeechError(
                        "No local voice is available. Run scripts/download_models.py."
                    )
            except SpeechError as exc:
                if ui:
                    ui.component("TTS", str(exc), "ERROR")
                raise
            if ui:
                local = getattr(self.tts, "local", None)
                voices = (
                    ", ".join(
                        f"{lang.upper()} {local.voice_id(lang)}" for lang in ("ru", "kk", "en")
                    )
                    if local
                    else ", ".join(self.tts.languages())
                )
                ui.component("TTS", voices, "READY")
                ui.component("Language", self.settings.speech_language, "CONFIGURED")
                route = "Local + Gemini" if getattr(self.tts, "cloud", None) else "Local"
                ui.component("Speech output", route, "CONFIGURED")
                ui.component(
                    "Cloud audio",
                    "Microphone transfer",
                    ("ON" if self.settings.allow_cloud_audio else "OFF"),
                )
                ui.component("AEC / barge-in", "Half-duplex capture", "OFF")
        if self.stt:
            try:
                await self.stt.warm_up()
            except SpeechError as exc:
                if self.stt_fallback is None:
                    if ui:
                        ui.component("STT", str(exc), "ERROR")
                    raise
                await self.stt.close()
                self.stt = self.stt_fallback
                await self.stt.warm_up()
                self.emit("Cloud STT is unavailable. Using the configured local Whisper fallback.")
                if ui:
                    ui.component("STT", f"Whisper {self.settings.whisper_model}", "FALLBACK")
            else:
                if ui:
                    status = "READY" if self.settings.stt_provider == "whisper" else "CONFIGURED"
                    model = {
                        "whisper": self.settings.whisper_model,
                        "gemini": self.settings.gemini_stt_model,
                        "gemini-live": self.settings.gemini_streaming_stt_model,
                    }[self.settings.stt_provider]
                    ui.component("STT", model, status)
            if self.voice_mode == "wake" and self.wake_stt and self.wake_stt is not self.stt:
                await self.wake_stt.warm_up()
            if ui:
                ui.component(
                    "Wake word",
                    "SmartVision · local Whisper",
                    "READY" if self.voice_mode == "wake" else "OFF",
                )
        self._notice_task = asyncio.create_task(self._notifications())
        if ui:
            ui.change_state("waiting" if self.voice_mode == "wake" else "idle")

    def message(self, key: str, language: str | None = None) -> str:
        return MESSAGES.get(language or self.language, MESSAGES[self.settings.default_language])[
            key
        ]

    async def _cue(self, name: str) -> float | None:
        if self.audio:
            try:
                return await self.audio.cue(name, self.volume.volume)
            except AudioError as exc:
                self.emit(str(exc))
        return None

    def _metric(self, label: str, start: float) -> None:
        if perf := current.get():
            perf.data[f"{label}_ms"] = ms(time.perf_counter() - start)

    def _fallback_language(self, supported: tuple[str, ...]) -> str | None:
        return next(
            (
                language
                for language in (self.settings.default_language, "ru", "en", "kk")
                if language in supported
            ),
            None,
        )

    async def _speak(
        self, reply: Reply, *, remember: bool = False, local_only: bool = True
    ) -> None:
        if remember:
            self.last_reply = reply
        if self.presentation:
            self.presentation.message("assistant", reply.text, language=reply.language)
        else:
            self.emit(reply.text)
        if not self.audio or not self.tts:
            return
        report_missing = self.state != State.ERROR
        self.transition(State.SPEAKING)
        language = reply.language
        text = reply.text
        supported = self.tts.languages()
        if language not in supported:
            if report_missing:
                await self._cue("error")
            fallback = self._fallback_language(supported)
            text = self.message("voice_missing", fallback or self.settings.default_language)
            self.emit(text)
            if fallback is None:
                return
            language = fallback
        start = time.perf_counter()
        local = getattr(self.tts, "local", None)
        streamed = False
        if local is not None:
            if self.presentation:
                self.presentation.change_state("synthesizing")
            spoken = normalize_speech(text, language)
            keep_local = (
                local_only
                or not remember
                or text != reply.text
                or any(character.isdecimal() for character in text)
            )
            streamed = (
                self.settings.piper_streaming
                and self.volume.volume > 0
                and local.piper_available(language)
                and not self.tts.cloud_eligible(spoken, self.volume.rate, keep_local)
            )
            if streamed:
                loop = asyncio.get_running_loop()
                rate = self.volume.rate

                def produce(stop, send):
                    def send_chunk(chunk):
                        nonlocal first
                        if first and self.presentation:
                            first = False
                            loop.call_soon_threadsafe(self.presentation.change_state, "speaking")
                        send(chunk)

                    first = True
                    local.stream(stop, send_chunk, spoken, language, rate)

                first_dac, duration = await self.audio.play_chunks(produce, self.volume.volume)
                self._metric("tts_and_playback", start)
                route, voice, fallback = "piper", local.voice_id(language), False
                first_chunk = local.first_chunk_ms
            else:
                audio = await self.tts.synthesize(
                    spoken, language, self.volume.rate, local_only=keep_local
                )
                route, voice = self.tts.route, self.tts.voice
                fallback, first_chunk = self.tts.fallback, self.tts.first_chunk_ms
            if self.presentation:
                self.presentation.speech_route(route, voice, language, fallback)
                if not streamed:
                    self.presentation.change_state("speaking")
            if perf := current.get():
                perf.data["tts"] = {
                    "provider": route,
                    "voice": voice,
                    "language": language,
                    "fallback": fallback,
                    "first_chunk_ms": first_chunk,
                    "streamed": streamed,
                }
        else:
            audio = await self.tts.synthesize(text, language, self.volume.rate)
        if not streamed:
            self._metric("tts", start)
            start = time.perf_counter()
            first_dac = await self.audio.play(audio, self.volume.volume)
            self._metric("playback_call", start)
            duration = audio.samples.size / audio.rate
        if perf := current.get():
            perf.data["spoken_audio_ms"] = ms(duration)
            if first_dac is not None:
                reference = perf.last_speech_at or perf.started
                perf.data["first_audible_reply_ms"] = ms(max(0, first_dac - reference))
                if perf.processing_started is not None:
                    perf.data["processing_to_reply_ms"] = ms(
                        max(0, first_dac - perf.processing_started)
                    )
        await asyncio.sleep(self.settings.playback_cooldown)

    async def _error(self, key: str, detail: str = "") -> None:
        self.last_error = key
        self.transition(State.ERROR)
        if detail:
            self.emit(detail)
        await self._cue("error")
        try:
            await self._speak(Reply(text=self.message(key), language=self.language))
        except (AudioError, SpeechError) as exc:
            self.emit(str(exc))
        await self._cue("idle")

    async def _operation(self, action: Callable[[], Awaitable[bool]]) -> bool:
        async with self._gate:
            if self._closing:
                return False
            self._current = asyncio.current_task()
            self.last_error = None
            self._user_cancel = False
            self._silent_cancel = False
            try:
                return await action()
            except asyncio.CancelledError:
                if not self._user_cancel or self._closing:
                    raise
                if not self._silent_cancel:
                    if self.presentation:
                        self.presentation.change_state("cancelled")
                    await self._cue("cancel")
                    await self._cue("idle")
                return False
            except ProviderError as exc:
                key = {
                    "missing_key": "gemini_auth",
                    "permission": "gemini_auth",
                    "model": "unavailable",
                }.get(exc.code, exc.code)
                if key == "rate_limit" and self.settings.provider == "gemini":
                    key = "quota"
                await self._error(key if key in MESSAGES["en"] else "provider", str(exc))
            except SpeechError as exc:
                key = "recognition" if self.state == State.TRANSCRIBING else "playback"
                await self._error(key, str(exc))
            except AudioError as exc:
                await self._error("audio", str(exc))
            finally:
                self._current = None
                self.transition(State.IDLE)
            return False

    def cancel(self, *, silent: bool = False) -> bool:
        if self._current is None or self._current.done() or self._current.cancelling():
            return False
        self._user_cancel = True
        self._silent_cancel = silent
        self._current.cancel()
        return True

    def stop_speaking(self) -> bool:
        return self.state == State.SPEAKING and self.cancel()

    async def ready(self) -> None:
        async def announce() -> bool:
            await self._cue("ready")
            if self.settings.spoken_activation:
                await self._speak(Reply(text=self.message("ready"), language=self.language))
            return True

        await self._operation(announce)

    async def _notifications(self) -> None:
        while True:
            timer = await self.timers.finished.get()
            self._timer_pending = True
            try:
                await self._operation(partial(self._timer_notice, timer))
            finally:
                self._timer_pending = False
                self.timers.finished.task_done()

    async def _timer_notice(self, timer: Timer) -> bool:
        await self._cue("timer")
        language = timer.language
        label = timer.label
        if self.tts and language not in self.tts.languages():
            language = self._fallback_language(self.tts.languages()) or language
            if language != timer.language:
                if label:
                    self.emit(f"{self.message('timer', timer.language)}. {label}.")
                label = ""
        text = self.message("timer", language)
        if label:
            text += f". {label}"
        await self._speak(Reply(text=f"{text}.", language=language))
        return True

    async def _respond(self, text: str, language: str, *, processing_cue: bool = True) -> bool:
        if text.startswith("/") and self.state == State.IDLE:
            return await self._local_command(text)
        if language not in SUPPORTED or visible_language(text) == "unsupported":
            self.last_error = "recognition"
            await self._speak(Reply(text=LANGUAGE_NUDGE[self.language], language=self.language))
            return False
        if self.settings.speech_language in SUPPORTED:
            language = self.settings.speech_language
        self.language = language
        self._language_change = False
        normalized = text.casefold().strip(" .!?,")
        if normalized in NEW_CONVERSATION:
            await self._reset()
            return False
        if normalized in STOP_CONTROL or normalized in END_CONVERSATION:
            await self._cue("cancel" if normalized in STOP_CONTROL else "idle")
            return False
        if self.audio and processing_cue:
            await self._processing_cue()
        start = time.perf_counter()
        reminder = None
        if (
            self.audio
            and self.settings.slow_feedback_seconds
            and self.settings.provider != "offline"
        ):
            reminder = asyncio.create_task(self._slow_feedback())
        try:
            reply = await self.agent.turn(
                text,
                language,
                self.tts.languages() if self.tts else (),
                lambda phase: self.transition(State(phase)),
                self.presentation.tool if self.presentation else lambda *_: None,
            )
        finally:
            if reminder:
                reminder.cancel()
                await asyncio.gather(reminder, return_exceptions=True)
        self._metric("agent", start)
        fixed = self.settings.speech_language
        steps = self.agent.history[-1].steps
        repeat = any(step.result.name == "repeat_last_response" for step in steps)
        if fixed in SUPPORTED and not repeat and reply.language != fixed:
            if not steps:
                self.agent.history.pop()
                raise ProviderError(
                    "invalid_reply", "Model did not answer in the selected language."
                )
            if len(steps) == 1:
                rendered = self.registry.render_reply("{result}", steps[0].result, fixed)
                if rendered:
                    reply = reply.model_copy(update={"text": rendered, "language": fixed})
                    exchange = self.agent.history[-1]
                    self.agent.history[-1] = exchange.model_copy(update={"reply": reply})
        if not self._language_change and not repeat:
            self.language = reply.language
        await self._speak(reply, remember=True, local_only=bool(steps) or reply.clarification)
        return True

    async def _slow_feedback(self) -> None:
        await asyncio.sleep(self.settings.slow_feedback_seconds)
        if not (self.settings.timer_priority and self._timer_pending):
            await self._cue("slow")

    async def submit(self, text: str) -> bool:
        async with measure("text", self._metrics_sink()):
            if self.presentation:
                self.presentation.message("user", text.strip())
            language = visible_language(text) if self.settings.speech_language == "auto" else None
            if text.startswith("/"):
                language = None
            return await self._operation(
                lambda: self._respond(text.strip(), language or self.language)
            )

    async def _processing_cue(self) -> None:
        first_dac = await self._cue("processing")
        if (perf := current.get()) and first_dac is not None and perf.last_speech_at is not None:
            perf.data["processing_feedback_ms"] = ms(max(0, first_dac - perf.last_speech_at))

    async def _reset(self) -> None:
        self.agent.clear()
        self.last_reply = None
        await self._speak(Reply(text=self.message("new"), language=self.language))

    async def _local_command(self, text: str) -> bool:
        command, _, value = text.partition(" ")
        if command == "/new":
            await self._reset()
        elif command == "/repeat":
            await self._speak(
                self.last_reply
                or Reply(
                    text=self.message("empty"),
                    language=self.language,
                )
            )
        elif command == "/stop":
            await self._cue("cancel")
        elif command == "/help":
            self.emit(HELP)
        elif command in LOCAL_COMMANDS:
            name, parameter = LOCAL_COMMANDS[command]
            try:
                if command == "/timer":
                    seconds, _, label = value.strip().partition(" ")
                    call = local_call(name, seconds=float(seconds), label=label)
                elif command in {"/volume", "/rate"}:
                    call = local_call(name, **{parameter: float(value)})
                elif parameter:
                    call = local_call(name, **{parameter: value.strip()})
                elif value.strip():
                    raise ValueError
                else:
                    call = local_call(name)
            except ValueError:
                self.last_error = "invalid_arguments"
                self.emit(f"Invalid arguments for {command}. Use /help.")
                return False
            started = time.perf_counter()
            result = await self.registry.execute(call, self.language)
            self.last_error = result.error
            ui = self.presentation
            if ui and (
                ui.mode in {"pretty", "json", "headless"} or not self.settings.ui_show_transcripts
            ):
                ui.tool(name, result.ok, ms(time.perf_counter() - started))
                if spoken := self.registry.render_reply("{result}", result, self.language):
                    ui.message("assistant", spoken)
            else:
                self.emit(json.dumps(result.model_dump(exclude_none=True), ensure_ascii=False))
        else:
            self.last_error = "unknown_command"
            self.emit("Unknown local command. Use /help.")
        return False

    async def _endpoint_feedback(self) -> None:
        first_dac = await self._cue("endpoint")
        if (perf := current.get()) and first_dac is not None and perf.last_speech_at is not None:
            perf.data["endpoint_feedback_ms"] = ms(max(0, first_dac - perf.last_speech_at))

    def _metrics_sink(self):
        enabled = (
            self.metrics or self.verbose or (self.presentation and self.presentation.wants_metrics)
        )
        return self.emit if enabled else None

    def _show_partial(self, text: str) -> None:
        if self.presentation:
            self.presentation.partial(text)

    async def _record_command(self, wait: float, *, listening_cue: bool) -> "Transcript | None":
        from .stt import AudioFeed, StreamingSpeechRecognizer

        if listening_cue:
            if self.settings.stt_provider == "whisper":
                self.audio.begin_command()
            else:
                self.audio.discard_input("start of authorized listening")
            await self._cue("listening")
        self.transition(State.LISTENING)
        transfer_usage = getattr(self.stt, "transfer_usage", lambda: (0, 0.0))
        previous_requests, previous_audio = transfer_usage()
        feed = AudioFeed() if isinstance(self.stt, StreamingSpeechRecognizer) else None
        stream = (
            asyncio.create_task(self.stt.transcribe_stream(feed.frames(), self._show_partial))
            if feed
            else None
        )
        try:
            audio = await self.audio.capture(
                wait,
                self.settings.max_record_seconds,
                self.settings.silence_timeout,
                **({"feed": feed} if feed else {}),
            )
            if feed:
                feed.finish()
            if audio is None:
                return None
            perf = current.get()
            if perf:
                perf.processing_started = time.perf_counter()
            self.transition(State.TRANSCRIBING)
            if audio.truncated:
                raise SpeechError(
                    "The recording reached its duration limit. Please repeat a shorter request."
                )
            await self._endpoint_feedback()
            start = time.perf_counter()
            try:
                async with asyncio.timeout(self.settings.stt_timeout):
                    result = await stream if stream else await self.stt.transcribe(audio)
            except (SpeechError, TimeoutError) as exc:
                if self.stt_fallback is None or self.stt is self.stt_fallback:
                    if isinstance(exc, TimeoutError):
                        raise SpeechError("Speech recognition timed out.") from None
                    raise
                self.emit("Cloud STT failed. Using local Whisper for this utterance.")
                if perf:
                    perf.data["stt_fallback"] = True
                result = await self.stt_fallback.transcribe(audio)
            self._metric("stt", start)
            if perf:
                perf.data["stt"] = {
                    "provider": result.provider,
                    "model": result.model,
                    "language": result.language,
                    "language_source": result.language_source,
                    "audio_seconds": result.audio_seconds,
                    "cloud_requests": result.cloud_requests,
                    "recognizer_ms": result.latency_ms,
                    "first_partial_ms": result.first_partial_ms,
                    "finalization_ms": result.finalization_ms,
                }
            if not result.text.strip():
                raise SpeechError("The recognizer returned no speech for this recording.")
            return result
        finally:
            if feed:
                feed.finish()
            if stream:
                stream.cancel()
                await asyncio.gather(stream, return_exceptions=True)
            self._show_partial("")
            requests, audio_seconds = transfer_usage()
            if (perf := current.get()) and requests != previous_requests:
                perf.data["stt_transfer"] = {
                    "requests": requests - previous_requests,
                    "audio_seconds": round(audio_seconds - previous_audio, 3),
                }

    async def voice_step(self, *, wake: bool = False, follow_up: bool = False) -> bool:
        authorized = follow_up
        retrying = follow_up and self._retry_pending
        self._retry_pending = False

        async def listen_and_answer() -> bool:
            nonlocal authorized
            from .speech import Transcript, WakePhrases
            from .wake import WhisperWakeDetector

            transcript = None
            combined = False
            if wake:
                if self._wake_detector is None:
                    self._wake_detector = WhisperWakeDetector(
                        self.wake_stt,
                        WakePhrases(self.settings.wake_phrases),
                    )
                audio = await self.audio.capture(
                    min(4, self.settings.listen_timeout),
                    self.settings.wake_max_record_seconds,
                    self.settings.wake_silence_timeout,
                    wake=True,
                )
                if audio is None:
                    return False
                start = time.perf_counter()
                try:
                    detected = await self._wake_detector.detect(audio)
                except SpeechError:
                    self.transition(State.LISTENING)
                    self.transition(State.TRANSCRIBING)
                    raise
                self._metric("wake_stt", start)
                if self.verbose and self.settings.ui_show_transcripts:
                    self.emit(
                        f"Wake transcript {detected.transcript!r}; command {detected.command!r}"
                    )
                if detected.command is None:
                    return False
                authorized = True
                activated = time.perf_counter()
                perf = current.get()
                if perf and perf.last_speech_at is not None:
                    perf.data["wake_detected_ms"] = ms(activated - perf.last_speech_at)
                self.transition(State.ACTIVATED)
                combined = bool(detected.command)
                if not combined and self.settings.stt_provider != "whisper":
                    self.audio.begin_command()
                if not combined and not self.settings.spoken_activation:
                    self.transition(State.LISTENING)
                    if perf:
                        perf.data["activation_to_listening_ms"] = ms(
                            time.perf_counter() - activated
                        )
                first_dac = await self._cue("activation")
                if perf and first_dac is not None and perf.last_speech_at is not None:
                    perf.data["wake_feedback_ms"] = ms(max(0, first_dac - perf.last_speech_at))
                if combined:
                    self.transition(State.TRANSCRIBING)
                    if audio.truncated:
                        raise SpeechError(
                            "The wake command reached its duration limit. Please repeat the request."
                        )
                    transcript = Transcript(detected.command, detected.language)
                    if perf:
                        perf.processing_started = activated
                    await self._endpoint_feedback()
                elif self.settings.spoken_activation:
                    await self._speak(
                        Reply(
                            text=self.message("activated", detected.language),
                            language=detected.language,
                        )
                    )
                    self.transition(State.LISTENING)
                    if perf:
                        perf.data["activation_to_listening_ms"] = ms(
                            time.perf_counter() - activated
                        )
            if follow_up:
                self.transition(State.AWAITING_FOLLOW_UP)
            if transcript is None:
                transcript = await self._record_command(
                    min(8, self.settings.follow_up_timeout)
                    if retrying
                    else (
                        self.settings.follow_up_timeout
                        if follow_up
                        else self.settings.listen_timeout
                    ),
                    listening_cue=not (wake or follow_up),
                )
            if transcript is None:
                if self.state == State.TRANSCRIBING:
                    await self._cue("error")
                return False
            if self.presentation:
                self.presentation.message("user", transcript.text, language=transcript.language)
            success = await self._respond(
                transcript.text,
                transcript.language,
                processing_cue=False,
            )
            return bool((wake or follow_up) and success and self.settings.follow_up_timeout)

        mode = "wake" if wake else "follow_up" if follow_up else "enter"
        async with measure(mode, self._metrics_sink()):
            success = await self._operation(listen_and_answer)
        if (
            authorized
            and not retrying
            and self.last_error == "recognition"
            and self.settings.follow_up_timeout
        ):
            self._retry_pending = True
            return True
        return success

    async def close(self) -> None:
        self._closing = True
        if self.presentation:
            self.presentation.change_state("shutting_down")
        tasks = {task for task in (self._current, self._notice_task) if task is not None}
        for task in tasks:
            if not task.done() and not task.cancelling():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.timers.close()
        if self.audio and self.stt:
            self.audio.close_input()
        for recognizer in {self.stt, self.wake_stt, self.stt_fallback}:
            close_stt = getattr(recognizer, "close", None)
            if close_stt is not None:
                await close_stt()
        close_tts = getattr(self.tts, "close", None)
        if close_tts is not None:
            await close_tts()
        closer = getattr(self.agent.provider, "close", None)
        if closer is not None:
            await closer()
        self.transition(State.STOPPED)
