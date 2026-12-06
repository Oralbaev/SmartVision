import argparse
import asyncio
import sys
import time
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from .agent import AgentRequest, ProviderError
from .codex import CodexCliProvider, resolve_codex
from .config import Settings
from .console import Console
from .errors import AudioError, SpeechError
from .gemini import GeminiProvider
from .providers import make_provider
from .runtime import HELP, Runtime, State
from .terminal import Terminal

VOICES = {
    "ru": "Здравствуйте. Это проверка голоса Смарт Вижен.",
    "en": "Hello. This is a SmartVision voice preview.",
    "kk": "Сәлем. Бұл Смарт Вижен дауысының сынағы.",
}


def ui_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--ui",
        choices=["pretty", "plain", "verbose", "json", "headless"],
        default=argparse.SUPPRESS,
    )
    command.add_argument(
        "--privacy",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Hide conversation text and echo.",
    )


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="SmartVision desktop voice assistant")
    cli.add_argument("--config", type=Path, default=Path(".env"), help="Path to local settings.")
    cli.add_argument(
        "--provider", choices=["gemini", "codex", "offline"], help="Override the LLM provider."
    )
    cli.add_argument("--metrics", action="store_true", help="Print timings for voice stages.")
    cli.add_argument("--verbose", action="store_true", help="Show microphone and Whisper details.")
    ui_arguments(cli)
    commands = cli.add_subparsers(dest="command")
    run = commands.add_parser("run", help="Start a voice session (default).")
    run.add_argument("--mode", choices=["enter", "wake"], help="Override activation mode.")
    run.add_argument("--device", help="Microphone index or name.")
    run.add_argument("--stt-provider", choices=["whisper", "gemini", "gemini-live"])
    run.add_argument(
        "--cloud-audio",
        default=None,
        action=argparse.BooleanOptionalAction,
        help="Explicitly allow transmitting audio after local speech onset.",
    )
    ui_arguments(run)
    run.add_argument(
        "--language", choices=["auto", *VOICES], help="Conversation and recognition language."
    )
    run.add_argument(
        "--verbose",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Show microphone and Whisper details.",
    )
    text = commands.add_parser("text", help="Use a terminal without audio devices.")
    text.add_argument("--ask", help="Submit one request and exit.")
    text.add_argument("--language", choices=VOICES)
    ui_arguments(text)
    mic = commands.add_parser("mic", help="Diagnose local microphone input and Whisper.")
    mic.add_argument("--list", action="store_true", help="List input devices without recording.")
    mic.add_argument("--device", help="Microphone index or name.")
    mic.add_argument("--language", choices=["auto", *VOICES], help="Whisper input language.")
    mic.add_argument("--vad", action="store_true", help="Use SmartVision's utterance capture.")
    mic.add_argument(
        "--compare-vad",
        action="store_true",
        help="Also run Whisper with its internal VAD enabled on the same audio.",
    )
    mic.add_argument(
        "--play", action="store_true", help="Play back the captured microphone channel."
    )
    mic.add_argument(
        "--keep-wav", action="store_true", help="Keep the WAV in the system temp directory."
    )
    mic.add_argument(
        "--temp-wav",
        action="store_true",
        help="Write a temporary diagnostic WAV and delete it at exit.",
    )
    mic.add_argument(
        "--stages",
        action="store_true",
        help="Show original, segmented and Whisper input audio levels.",
    )
    mic.add_argument(
        "--play-stage",
        action="append",
        choices=["original", "segmented", "resampled", "normalized", "recognizer"],
        help="Play one in-memory audio stage. Can be repeated.",
    )
    stt = commands.add_parser("stt", help="Collect a local dataset and benchmark recognition.")
    from .stt_benchmark import add_commands

    add_commands(stt)
    preview = commands.add_parser("tts", help="Inspect, preview or benchmark speech voices.")
    preview.add_argument(
        "action", nargs="?", default="preview", choices=["voices", "preview", "benchmark"]
    )
    preview.add_argument("--language", choices=VOICES)
    preview.add_argument("--voice", help="Voice ID, optionally followed by :speaker_id.")
    preview.add_argument("--text")
    preview.add_argument("--cloud", action="store_true", help="Use the public cloud sample.")
    preview.add_argument("--output", type=Path, help="Explicit WAV file or benchmark directory.")
    preview.add_argument("--no-play", action="store_true")
    audio = commands.add_parser("audio", help="Inspect audio devices and echo cancellation mode.")
    audio.add_argument("action", choices=["check"])
    commands.add_parser("devices", help="Show PortAudio input and output device indices.")
    diagnostics = commands.add_parser(
        "check", help="Check audio, models, and provider configuration."
    )
    diagnostics.add_argument(
        "--live", action="store_true", help="Send one fixed greeting to verify Gemini access."
    )
    return cli


def voice_adapters(settings: Settings, trace: Callable[[str], None] | None = None):
    try:
        from .audio import SoundDeviceAudio
        from .speech import FasterWhisper, LocalVoices
    except ImportError as exc:
        raise SpeechError("Install SmartVision with the voice dependencies.") from exc
    return (
        SoundDeviceAudio(settings, trace=trace),
        FasterWhisper(settings, trace=trace),
        LocalVoices(settings),
    )


async def check(settings: Settings, *, live: bool = False) -> int:
    print(f"Python {sys.version.split()[0]}")
    failures = 0
    if settings.provider == "codex":
        try:
            print(f"Codex executable {resolve_codex(settings.codex_executable)}")
            await CodexCliProvider(settings).check_login()
            print("Codex login uses ChatGPT.")
        except ProviderError as exc:
            failures += 1
            print(exc)
    elif settings.provider == "gemini":
        print(f"Gemini model {settings.gemini_model}, thinking {settings.gemini_thinking_level}.")
        key = settings.gemini_api_key
        if not key or not key.get_secret_value().strip():
            print("Set GEMINI_API_KEY in the local .env file.")
            failures += 1
        elif live:
            provider = GeminiProvider(settings)
            try:
                await provider.decide(
                    AgentRequest(settings.prompt(), "Hello.", "en", (), (), (), ())
                )
                print("Gemini Developer API access verified.")
            except ProviderError as exc:
                print(exc)
                failures += 1
            finally:
                await provider.close()
        else:
            print("Gemini key configured. Run check --live to verify API access.")
    else:
        print("Local-only mode is selected.")
    try:
        audio, whisper, voices = voice_adapters(settings)
    except SpeechError as exc:
        print(exc)
        return 1
    for kind in ("input", "output"):
        try:
            device = audio.device_info(kind)
            print(f"Audio {kind} {device['name']} ({device['rate']} Hz, {device['channels']} ch)")
        except AudioError as exc:
            failures += 1
            print(exc)
    model = whisper.ready()
    if not model:
        failures += 1
    print(f"Whisper {settings.whisper_model} files {'present' if model else 'missing'}")
    await voices.prepare()
    languages = ", ".join(voices.languages()) or "none"
    print(f"Configured speech languages {languages}")
    if settings.default_language not in voices.languages():
        failures += 1
        print(f"Local voice for {settings.default_language} is missing.")
    return int(failures != 0)


async def interactive(runtime: Runtime, mode: str) -> None:
    ui = getattr(runtime, "presentation", None)
    hide_echo = ui and (
        ui.mode in {"pretty", "json", "headless"} or not ui.settings.ui_show_transcripts
    )
    console = Console(edit=ui.edit) if hide_echo else Console()
    output = ui.emit if ui else print
    if not console.available and mode != "wake":
        raise SpeechError("Open this mode in a terminal or use text --ask.")
    active: asyncio.Task | None = None
    automatic = False
    follow_up = False
    retry_at = 0.0
    runtime.voice_mode = mode
    try:
        if hasattr(console, "start"):
            console.start()
        if mode == "text":
            output(HELP)
        elif mode == "enter":
            output("Press Enter to speak, type text to debug, or press Escape to cancel.")
            await runtime.ready()
        else:
            output("Listening locally for the configured wake phrase. Press Ctrl+C to quit.")
            await runtime.ready()
        while True:
            if active and active.done():
                handled = await active
                follow_up = handled and automatic
                was_automatic = automatic
                active = None
                if was_automatic and not follow_up and runtime.last_error is not None:
                    retry_at = time.monotonic() + 4
            event = console.poll()
            if event:
                line = event.line.strip()
                if event.eof or line == "/quit":
                    return
                if line == "/end":
                    runtime.cancel(silent=True)
                    follow_up = False
                elif event.cancel or line == "/stop":
                    runtime.cancel()
                elif line or mode == "enter":
                    if (
                        active
                        and automatic
                        and runtime.state
                        in {
                            State.IDLE,
                            State.AWAITING_FOLLOW_UP,
                        }
                    ):
                        runtime.cancel(silent=True)
                        await active
                        active = None
                    if active:
                        output("SmartVision is busy. Press Escape or enter /stop to cancel.")
                    else:
                        active = asyncio.create_task(
                            runtime.submit(line) if line else runtime.voice_step(),
                        )
                        automatic = False
                        follow_up = False
            if active is None and mode == "wake" and time.monotonic() >= retry_at:
                active = asyncio.create_task(
                    runtime.voice_step(
                        wake=not follow_up,
                        follow_up=follow_up,
                    )
                )
                automatic = True
            await asyncio.sleep(0.035)
    finally:
        if active and not active.done():
            if not active.cancelling():
                active.cancel()
            await asyncio.gather(active, return_exceptions=True)
        if hasattr(console, "close"):
            console.close()


async def execute(args: argparse.Namespace, settings: Settings) -> int:
    mode = args.command or "run"
    if args.provider:
        settings = settings.model_copy(update={"provider": args.provider})
    presentation = {
        key: value
        for key, value in (
            ("ui_mode", getattr(args, "ui", None)),
            ("ui_show_transcripts", False if getattr(args, "privacy", False) else None),
            ("stt_provider", getattr(args, "stt_provider", None)),
            ("allow_cloud_audio", getattr(args, "cloud_audio", None)),
        )
        if value is not None
    }
    if presentation:
        settings = settings.model_copy(update=presentation)
    if mode in {"mic", "run"}:
        overrides = {
            key: value
            for key, value in (
                ("input_device", getattr(args, "device", None)),
                ("speech_language", getattr(args, "language", None)),
            )
            if value is not None
        }
        settings = settings.model_copy(update=overrides)
    if mode == "check":
        return await check(settings, live=args.live)
    if mode == "stt":
        from .stt_benchmark import execute_stt

        return await execute_stt(args, settings)
    if mode == "devices":
        try:
            import sounddevice
        except ImportError as exc:
            raise SpeechError("Install SmartVision with the voice dependencies.") from exc
        print(sounddevice.query_devices())
        return 0
    if mode == "mic":
        try:
            from .mic_diagnostic import diagnose_microphone
        except ImportError as exc:
            raise SpeechError("Install SmartVision with the voice dependencies.") from exc
        return await diagnose_microphone(args, settings)
    if mode in {"tts", "audio"}:
        from .tts_diagnostic import audio_check, tts_command

        if mode == "audio":
            return audio_check(settings)
        return await tts_command(args, settings)

    if mode == "text" and args.language:
        settings = settings.model_copy(update={"speech_language": args.language})

    provider = make_provider(settings)

    ui = Terminal(settings, metrics=args.metrics, verbose=args.verbose)
    ui.startup()
    audio = stt = tts = wake_stt = fallback = None
    activation = getattr(args, "mode", None) or ("wake" if settings.wake_word else "enter")
    if mode == "run":
        from .stt import make_recognizers

        trace = ui.emit if ui.verbose else None
        from .tts import SpeechOutput

        audio, _, local = voice_adapters(settings, trace)
        tts = SpeechOutput(settings, local)
        stt, wake_stt, fallback = make_recognizers(settings, trace)
        if ui.meter_enabled:
            audio.level = ui.update_level
    runtime = Runtime(
        settings,
        provider,
        audio=audio,
        stt=stt,
        wake_stt=wake_stt,
        stt_fallback=fallback,
        tts=tts,
        metrics=args.metrics,
        verbose=ui.verbose,
        presentation=ui,
        emit=ui.emit,
    )
    runtime.voice_mode = activation if mode == "run" else "text"
    try:
        ui.start()
        try:
            await runtime.prepare()
        finally:
            ui.ready()
        if mode == "text" and args.ask is not None:
            await runtime.submit(args.ask)
            return int(runtime.last_error is not None)
        await interactive(runtime, runtime.voice_mode)
    finally:
        try:
            await runtime.close()
        finally:
            ui.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return asyncio.run(execute(args, Settings.load(args.config)))
    except KeyboardInterrupt:
        return 130
    except ValidationError as exc:
        for error in exc.errors(include_input=False, include_url=False):
            setting = "_".join(str(part).upper() for part in error["loc"])
            print(f"SMARTVISION_{setting} {error['msg']}", file=sys.stderr)
        return 2
    except (AudioError, SpeechError, ProviderError, OSError, ValueError) as exc:
        print(f"SmartVision: {exc}", file=sys.stderr)
        return 1
