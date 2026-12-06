import statistics
import time
import wave
from pathlib import Path
from threading import Event

import numpy as np

from .audio import Audio, SoundDeviceAudio
from .cloud_tts import GeminiSpeech
from .config import Settings
from .errors import AudioError, SpeechError
from .speech import LocalVoices
from .spoken_text import normalize_speech
from .voice_catalog import VOICES

SAMPLES = {
    "kk": (
        "Сәлеметсіз бе! Менің атым Смарт Вижен. Сізге қалай көмектесе аламын?",
        "Қазір сағат он төрттен он тоғыз минут кетті. Бүгін екінші желтоқсан.",
        "Таймер жиырма секундқа орнатылды. Алдыңызда кедергі болуы мүмкін. Абай болыңыз.",
        "Алматы қаласына қош келдіңіз. Әсем ән, шағын ауыл, көңілді үн, құстар және қаһарман.",
    ),
    "ru": (
        "Здравствуйте! Я голосовой помощник Смарт Вижен. Чем могу помочь?",
        "Сейчас 14:19. Таймер запущен на 20 секунд.",
        "Результат 15% от 4500 равен 675. Вход открыт, а выход закрыт.",
    ),
    "en": (
        "Hello! My name is SmartVision. How can I help?",
        "It is 14:19. Your timer was set for 20 seconds.",
        "15% of 4500 equals 675. The entrance is open, and the exit is closed.",
    ),
}


def write_wav(path: Path, audio: Audio) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, audio.rate, 0, "NONE", "not compressed"))
        output.writeframes(np.rint(np.clip(audio.samples, -1, 1) * 32767).astype("<i2").tobytes())


def benchmark(settings: Settings, directory: Path | None, selected_language: str | None) -> int:
    try:
        import psutil
    except ImportError as exc:
        raise SpeechError("Install the dev dependencies to measure process memory.") from exc
    process = psutil.Process()
    failed = False
    print("voice size_MiB load_ms RSS_delta_MiB first_chunk_ms median_RTF avg_CPU_one_core_pct")
    for voice in VOICES.values():
        language = voice.language
        if selected_language and language != selected_language:
            continue
        local = LocalVoices(settings)
        stop = Event()
        try:
            local.select(language, voice.id)
        except ValueError:
            failed = True
            print(f"{voice.id} unavailable")
            continue
        baseline = process.memory_info().rss
        started = time.perf_counter()
        local._load(stop, language)
        load_ms = (time.perf_counter() - started) * 1000
        for speaker in range(voice.speakers):
            voice_id = f"{voice.id}:{speaker}" if voice.speakers > 1 else voice.id
            local.select(language, voice_id)
            elapsed_total = cpu_total = 0.0
            chunks, factors, blocks = [], [], []
            for phrase in SAMPLES[language]:
                started = time.perf_counter()
                cpu = time.process_time()
                audio = local._synthesize(stop, normalize_speech(phrase, language), language, 1)
                cpu_total += time.process_time() - cpu
                elapsed = time.perf_counter() - started
                elapsed_total += elapsed
                factors.append(elapsed * audio.rate / max(1, audio.samples.size))
                chunks.append(local.first_chunk_ms or 0)
                blocks.extend([audio.samples, np.zeros(audio.rate // 3, dtype=np.float32)])
            memory = (process.memory_info().rss - baseline) / (1024**2)
            size = local.paths[language].stat().st_size / (1024**2)
            print(
                f"{voice_id} {size:.1f} {load_ms:.0f} {memory:.1f} "
                f"{statistics.median(chunks):.0f} {statistics.median(factors):.3f} "
                f"{cpu_total / elapsed_total * 100:.0f}",
                flush=True,
            )
            if directory:
                write_wav(
                    directory / f"{voice_id.replace(':', '-speaker-')}.wav",
                    Audio(np.concatenate(blocks), audio.rate),
                )
        local.piper.clear()
    return int(failed)


async def tts_command(args, settings: Settings) -> int:
    if args.action == "benchmark":
        return benchmark(settings, args.output, args.language)
    local = LocalVoices(settings)
    language = args.language or settings.default_language
    if args.action == "voices":
        for voice in local.list_voices():
            if args.language and voice["language"] != args.language:
                continue
            print(
                f"{voice['id']}  {voice['speakers']} speaker(s)  {voice['rate_hz']} Hz  "
                f"{voice['license']}  {'installed' if voice['installed'] else 'missing'}"
            )
        return 0
    await local.prepare()
    if args.voice:
        local.select(language, args.voice)
    phrase = args.text or " ".join(SAMPLES[language])
    started = time.perf_counter()
    if args.cloud:
        if not settings.allow_cloud_tts:
            raise SpeechError(
                "Explicitly enable SMARTVISION_ALLOW_CLOUD_TTS before a cloud preview."
            )
        if args.text:
            raise SpeechError("Cloud diagnostics use only the bundled public sample.")
        cloud = GeminiSpeech(settings)
        try:
            audio = await cloud.synthesize(phrase, language)
        finally:
            await cloud.close()
        voice_id = settings.gemini_tts_voice
    else:
        audio = await local.synthesize(
            normalize_speech(phrase, language), language, settings.speech_rate
        )
        voice_id = local.voice_id(language)
    print(
        f"{language.upper()} {voice_id}  {(time.perf_counter() - started) * 1000:.0f} ms  "
        f"{len(audio.samples) / audio.rate:.2f}s at {audio.rate} Hz"
    )
    if args.output:
        write_wav(args.output, audio)
    if not args.no_play:
        await SoundDeviceAudio(settings).play(audio, settings.volume)
    return 0


def audio_check(settings: Settings) -> int:
    audio = SoundDeviceAudio(settings)
    status = 0
    for role in ("input", "output"):
        try:
            device = audio.device_info(role)
        except AudioError as exc:
            print(f"{role}: {exc}")
            status = 1
        else:
            print(f"{role}: {device['name']}  {device['rate']} Hz  {device['channels']} ch")
    print("Half-duplex playback with microphone gate. AEC and voice barge-in are off.")
    print(f"Playback cooldown {settings.playback_cooldown:.2f}s. Escape or /stop cancels.")
    return status
