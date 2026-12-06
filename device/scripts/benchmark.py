"""Measure VAD, wake matching, local ASR and optional signed-in Codex turns."""

import argparse
import asyncio
import json
import re
from pathlib import Path
from statistics import median
from time import perf_counter

import av
import numpy as np

from smartvision.audio import Audio
from smartvision.capture import CaptureBuffer, VoiceCapture
from smartvision.config import Settings
from smartvision.speech import FasterWhisper, LocalVoices, WakePhrases

RATE = 16000
PROMPTS = (
    "Привет!",
    "Почему небо синее?",
    "Объясни это проще одним предложением.",
    "Сколько будет 15 процентов от 4500?",
    "Который час?",
    "Что ты умеешь?",
)
WAKE_CASES = (
    ("wake_only", "Смарт Вижен."),
    ("wake_with_greeting", "Привет, Смарт Вижен."),
    ("wake_and_clock", "Смарт Вижен, сколько сейчас времени?"),
    ("wake_and_question", "Привет, Смарт Вижен, расскажи мне про космос."),
    ("similar_greeting", "Привет, Ирина."),
    ("unrelated_speech", "Сегодня хорошая погода."),
)


def output(kind: str, **values) -> None:
    print(json.dumps({"case": kind, **values}, ensure_ascii=False), flush=True)


def pulse(frames: int, amplitude: float, rate: int = RATE) -> np.ndarray:
    return (amplitude * np.sin(2 * np.pi * 310 * np.arange(frames) / rate)).astype(np.float32)


def windows_tail(seconds: int, rate: int = RATE) -> np.ndarray:
    data = np.zeros(rate * seconds, np.float32)
    for start in range(0, len(data), round(0.45 * rate)):
        size = min(round(0.03 * rate), len(data) - start)
        data[start : start + size] = pulse(size, 0.0001, rate)
    return data


def voice_settings(settings, *, wake=False):
    return VoiceCapture(
        min(4, settings.listen_timeout) if wake else settings.listen_timeout,
        settings.wake_silence_timeout if wake else settings.silence_timeout,
        settings.pre_roll_seconds,
        settings.vad_min_rms,
        settings.vad_min_speech_seconds,
        None if wake else settings.short_silence_timeout,
        None if wake else settings.long_silence_timeout,
    )


def endpoint(data, rate, maximum, voice, detector=None):
    capture = CaptureBuffer(rate, 1, maximum, voice, detector)
    block = round(rate * 0.03)
    for start in range(0, len(data), block):
        if capture.push(data[start : start + block, None]) is not None:
            break
    return capture


def vad_cases(settings):
    voice = voice_settings(settings)
    first = np.zeros(RATE // 2, np.float32)
    spoken = np.concatenate(
        [pulse(RATE // 2, 0.004), np.zeros(RATE // 3, np.float32), pulse(RATE // 3, 0.004)]
    )
    cases = [
        ("silence", np.zeros(RATE * 25, np.float32), None),
        ("quiet_background", pulse(RATE * 25, 0.0003), None),
        (
            "short_clean",
            np.concatenate([first, spoken, np.zeros(RATE * 23, np.float32)]),
            len(first) + len(spoken),
        ),
        (
            "short_suppressed",
            np.concatenate([first, spoken, windows_tail(23)]),
            len(first) + len(spoken),
        ),
        ("continuous", np.concatenate([first, pulse(RATE * 23, 0.004)]), None),
    ]
    for name, audio, last_word in cases:
        result = endpoint(audio, RATE, settings.max_record_seconds, voice)
        output(
            name,
            reason=result.reason,
            received_s=round(result.total_frames / RATE, 3),
            retained_s=round(len(result.samples()) / RATE, 3),
            endpoint_s=(round((result.total_frames - last_word) / RATE, 3) if last_word else None),
        )


def decode(path: Path) -> Audio:
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE)
    with av.open(str(path)) as source:
        frames = [
            chunk.to_ndarray().ravel()
            for frame in source.decode(audio=0)
            for chunk in resampler.resample(frame)
        ]
    frames += [chunk.to_ndarray().ravel() for chunk in resampler.resample(None)]
    return Audio(np.concatenate(frames), RATE)


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold().replace("ё", "е"))


def edits(reference: list[str], predicted: list[str]) -> int:
    row = list(range(len(predicted) + 1))
    for i, left in enumerate(reference, 1):
        previous, row = row, [i]
        for j, right in enumerate(predicted, 1):
            row.append(min(previous[j] + 1, row[-1] + 1, previous[j - 1] + (left != right)))
    return row[-1]


async def speech_cases(settings, manifest: Path, models: list[str], beams: list[int]):
    cases = [
        (sample, decode(Path(sample["path"])))
        for sample in json.loads(manifest.read_text(encoding="utf-8"))
    ]
    for model in models:
        recognizer = FasterWhisper(
            settings.model_copy(
                update={
                    "whisper_model": model,
                    "speech_language": "ru",
                }
            )
        )
        if not recognizer.ready():
            raise ValueError(f"Whisper model {model} is missing. Run scripts/download_models.py.")
        await recognizer.warm_up()
        for beam in beams:
            recognizer.settings = recognizer.settings.model_copy(update={"whisper_beam_size": beam})
            elapsed = []
            wrong = total = 0
            for sample, audio in cases:
                start = perf_counter()
                result = await recognizer.transcribe(audio)
                elapsed.append(perf_counter() - start)
                expected = words(sample["text"])
                wrong += edits(expected, words(result.text))
                total += len(expected)
            output(
                "speech",
                dataset=cases[0][0].get("dataset"),
                model=model,
                beam=beam,
                samples=len(cases),
                median_s=round(median(elapsed), 3),
                mean_s=round(sum(elapsed) / len(elapsed), 3),
                word_errors=wrong,
                reference_words=total,
                wer_pct=round(100 * wrong / total, 1),
            )


async def compare_vad(settings, manifest):
    from smartvision.silero import SileroVad

    voice = voice_settings(settings)
    recognizer = FasterWhisper(settings)
    await recognizer.warm_up()
    sources = json.loads(manifest.read_text(encoding="utf-8"))
    clips = {"clean": [], "quiet": []}
    block = round(0.03 * RATE)
    for index, sample in enumerate(sources):
        source = decode(Path(sample["path"])).samples
        frames = source[: len(source) // block * block].reshape(-1, block)
        audible = np.flatnonzero(
            np.std(frames, axis=1) > max(0.001, 0.012 * np.max(np.abs(source)))
        )
        data = source[: (audible[-1] + 1) * block] if len(audible) else source
        level = np.sqrt(np.mean(data**2))
        if not level:
            raise ValueError(f"Recorded speech is empty in {sample['path']}.")
        first_word = round(0.4 * RATE)
        last_word = first_word + len(data)
        size = last_word + RATE * 2
        clean = np.zeros(size, np.float32)
        quiet = np.random.default_rng(17 + index).normal(0, 0.00021, size).astype(np.float32)
        clean[first_word:last_word] = data
        quiet[first_word:last_word] += data * (0.0017 / level)
        reference = words(sample["text"])
        clips["clean"].append((clean, reference, last_word))
        clips["quiet"].append((quiet, reference, last_word))

    for backend in ("rms", "silero"):
        for quality, samples in clips.items():
            ends, processing = [], []
            errors = total = 0
            for signal, reference, last_word in samples:
                detector = SileroVad(RATE, voice) if backend == "silero" else None
                start = perf_counter()
                result = endpoint(signal, RATE, settings.max_record_seconds, voice, detector)
                processing.append(perf_counter() - start)
                recognized = []
                if result.speech_detected:
                    audio = Audio(retained_samples(result, RATE), RATE)
                    recognized = words((await recognizer.transcribe(audio)).text)
                    ends.append((result.total_frames - last_word) / RATE)
                errors += edits(reference, recognized)
                total += len(reference)
            output(
                "vad_compare",
                backend=backend,
                quality=quality,
                detected=len(ends),
                samples=len(samples),
                word_errors=errors,
                reference_words=total,
                endpoint_median_s=round(median(ends), 3) if ends else None,
                processing_median_ms=round(1000 * median(processing), 2) if processing else None,
            )


def retained_samples(result, rate):
    samples = result.samples()[:, 0]
    tail = max(0, result.trailing_frames - round(0.20 * rate))
    return samples[: len(samples) - tail]


async def wake_cases(settings, models):
    voices = LocalVoices(settings)
    wake = WakePhrases(settings.wake_phrases)
    voice = voice_settings(settings, wake=True)
    clips = [(case, await voices.synthesize(text, "ru", 1)) for case, text in WAKE_CASES]
    for model in models:
        recognizer = FasterWhisper(
            settings.model_copy(update={"whisper_model": model, "speech_language": "ru"})
        )
        await recognizer.warm_up()
        for case, spoken in clips:
            rate = spoken.rate
            first_word = round(0.45 * rate)
            last_word = first_word + len(spoken.samples)
            signal = np.concatenate(
                [
                    np.zeros(first_word, np.float32),
                    spoken.samples * 0.25,
                    np.zeros(2 * rate, np.float32),
                ]
            )
            result = endpoint(signal, rate, settings.wake_max_record_seconds, voice)
            if not result.speech_detected:
                output(case, model=model, reason=result.reason, matched=False)
                continue
            audio = Audio(retained_samples(result, rate), rate)
            start = perf_counter()
            transcript = await recognizer.transcribe(audio, wake=True)
            latency = perf_counter() - start
            remainder = wake.match(transcript.text)
            output(
                case,
                model=model,
                reason=result.reason,
                capture_s=round(result.total_frames / rate, 3),
                decode_s=round(latency, 3),
                endpoint_s=round((result.total_frames - last_word) / rate, 3),
                matched=remainder is not None,
                remaining_words=words(remainder or ""),
            )


async def codex_cases(settings):
    from smartvision.codex import CodexCliProvider
    from smartvision.runtime import Runtime

    rt = Runtime(
        settings,
        CodexCliProvider(settings),
        metrics=True,
        emit=lambda line: print(line, flush=True),
    )
    await rt.prepare()
    try:
        for number, prompt in enumerate(PROMPTS, 1):
            start = perf_counter()
            ok = await rt.submit(prompt)
            steps = rt.agent.history[-1].steps if ok else ()
            output(
                "codex_turn",
                prompt_number=number,
                duration_s=round(perf_counter() - start, 3),
                ok=ok,
                tools=[step.result.name for step in steps],
                error=rt.last_error,
            )
    finally:
        await rt.close()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", action="store_true", help="Run the signed-in remote benchmark.")
    parser.add_argument("--wake", action="store_true", help="Test synthetic local wake fixtures.")
    parser.add_argument(
        "--wake-models", nargs="+", help="Compare wake decoders on identical audio."
    )
    parser.add_argument("--vad-compare", type=Path, help="Compare RMS and ONNX on recorded clips.")
    parser.add_argument(
        "--language", help="Override the recognition language for the VAD comparison."
    )
    parser.add_argument(
        "--samples", type=Path, help="JSON list of local audio paths and references."
    )
    parser.add_argument("--models", nargs="+", default=["small", "base"])
    parser.add_argument("--beams", nargs="+", type=int, default=[1, 5])
    args = parser.parse_args()
    settings = Settings.load()
    if args.language:
        settings.speech_language = args.language
    vad_cases(settings)
    if args.samples:
        await speech_cases(settings, args.samples, args.models, args.beams)
    if args.vad_compare:
        await compare_vad(settings, args.vad_compare)
    if args.wake or args.wake_models:
        await wake_cases(settings, args.wake_models or [settings.whisper_model])
    if args.codex:
        await codex_cases(settings)


if __name__ == "__main__":
    asyncio.run(main())
