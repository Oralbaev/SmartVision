"""Reproducible STT replay and explicitly retained local speech collection."""

import argparse
import asyncio
import json
import math
import re
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from statistics import median

from .config import Settings, resource


def add_commands(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="stt_command", required=True)
    record = commands.add_parser(
        "record", help="Collect a retained local WAV dataset by reading prompts."
    )
    record.add_argument("--output", type=Path, required=True)
    record.add_argument("--device")
    record.add_argument("--seconds", type=float, default=7)
    record.add_argument("--limit", type=int, default=40)
    record.add_argument(
        "--wake-only", action="store_true", help="Collect tagged wake and negative examples."
    )
    bench = commands.add_parser(
        "benchmark", help="Measure a local manifest without submitting commands."
    )
    bench.add_argument("--manifest", type=Path, required=True)
    bench.add_argument(
        "--providers", choices=["whisper", "gemini", "gemini-live"], nargs="+", default=["whisper"]
    )
    bench.add_argument("--models", nargs="+")
    bench.add_argument("--beams", type=int, nargs="+")
    bench.add_argument("--language", choices=["auto", "reference", "ru", "kk", "en"])
    bench.add_argument("--segmentation", choices=["raw", "rms", "silero"], default="raw")
    bench.add_argument("--internal-vad", action=argparse.BooleanOptionalAction, default=None)
    bench.add_argument(
        "--cloud-audio", action="store_true", help="Allow sending these selected clips to Gemini."
    )
    bench.add_argument("--limit", type=int, default=40)
    bench.add_argument(
        "--show-text", action="store_true", help="Print reference and hypothesis text."
    )
    bench.add_argument(
        "--realtime", action="store_true", help="Pace Gemini Live replay as microphone audio."
    )
    bench.add_argument("--compute-device", choices=["cpu", "cuda"])
    bench.add_argument("--compute-type")


def words(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFC", text).casefold().replace("ё", "е").replace("’", "'")
    return re.findall(r"-?\d+(?:[.,:]\d+)*|[^\W\d_]+(?:'[^\W\d_]+)*", normalized)


def edits(expected, actual) -> int:
    row = list(range(len(actual) + 1))
    for i, left in enumerate(expected, 1):
        previous, row = row, [i]
        for j, right in enumerate(actual, 1):
            row.append(min(previous[j] + 1, row[-1] + 1, previous[j - 1] + (left != right)))
    return row[-1]


NUMBER_VALUES = {
    **dict.fromkeys(("один", "одна", "one", "бір"), 1),
    **dict.fromkeys(("два", "две", "two", "екі"), 2),
    **dict.fromkeys(("три", "three", "үш"), 3),
    **dict.fromkeys(("четыре", "четырех", "four", "төрт"), 4),
    **dict.fromkeys(("пять", "five", "бес"), 5),
    **dict.fromkeys(("десять", "ten", "он"), 10),
    **dict.fromkeys(("пятнадцать", "fifteen"), 15),
    **dict.fromkeys(("двадцать", "twenty", "жиырма"), 20),
    **dict.fromkeys(("тридцать", "thirty", "отыз"), 30),
    **dict.fromkeys(("сорок", "forty", "қырық"), 40),
    **dict.fromkeys(("шестьдесят", "sixty", "алпыс"), 60),
    "пятисот": 500,
    "пятьсот": 500,
}
MULTIPLIERS = {
    **dict.fromkeys(("тысяч", "тысяча", "тысячи", "thousand", "мың"), 1000),
    **dict.fromkeys(("hundred", "сто", "жүз"), 100),
}


def numeric_values(tokens: list[str], language: str | None = None) -> list[int | str]:
    numbers = []
    total = part = 0
    pending = False
    negative = False
    for token in [*tokens, ""]:
        if token in {"минус", "minus", "теріс"}:
            negative = True
        elif token in NUMBER_VALUES and (token != "он" or language == "kk"):
            part += NUMBER_VALUES[token]
            pending = True
        elif token in MULTIPLIERS:
            value = (part or 1) * MULTIPLIERS[token]
            if MULTIPLIERS[token] == 1000:
                total += value
                part = 0
            else:
                part = value
            pending = True
        else:
            if pending:
                numbers.append(-(total + part) if negative else total + part)
                total = part = 0
                pending = False
                negative = False
            if re.fullmatch(r"-?\d+", token):
                numbers.append(-int(token) if negative else int(token))
            elif token and re.fullmatch(r"-?\d+(?:[.,:]\d+)+", token):
                numbers.append(("-" if negative else "") + token.replace(",", "."))
            negative = False
    return numbers


def negated(tokens: list[str]) -> bool:
    return any(
        word in {"не", "нет", "никогда", "not", "no", "don't", "never", "емес", "жоқ", "тоқтатпа"}
        or word.endswith(("n't", "маңыз", "меңіз", "паңыз", "пеңіз"))
        for word in tokens
    )


def compare(row: dict, text: str, wake_matcher) -> dict:
    reference = words(row["text"])
    predicted = words(text)
    joined = " ".join(predicted)
    expected_chars, actual_chars = "".join(reference), "".join(predicted)
    score = {
        "word_errors": edits(reference, predicted),
        "reference_words": len(reference),
        "character_errors": edits(expected_chars, actual_chars),
        "reference_characters": len(expected_chars),
        "exact": reference == predicted,
    }
    if "numbers" in row:
        score["numbers_ok"] = numeric_values(predicted, row.get("language")) == row["numbers"]
    if "negative" in row:
        score["negation_ok"] = negated(predicted) == row["negative"]
    if row.get("anchors"):
        score["intent_ok"] = all(
            any(option in joined for option in anchor.split("|")) for anchor in row["anchors"]
        )
        score["intent_ok"] &= score.get("numbers_ok", True) and score.get("negation_ok", True)
    if "wake" in row:
        score["wake_expected"] = row["wake"]
        score["wake_fired"] = wake_matcher.match(text) is not None
    return score


def emit(output: dict) -> None:
    print(json.dumps(output, ensure_ascii=False, separators=(",", ":")), flush=True)


def summary(items: list[dict]) -> dict:
    successful = sorted(item["latency_ms"] for item in items if not item.get("error"))
    row = {
        "samples": len(items),
        "errors": sum(bool(item.get("error")) for item in items),
        "wer": round(
            sum(item["word_errors"] for item in items)
            / max(1, sum(item["reference_words"] for item in items)),
            4,
        ),
        "cer": round(
            sum(item["character_errors"] for item in items)
            / max(1, sum(item["reference_characters"] for item in items)),
            4,
        ),
        "exact": sum(item["exact"] for item in items),
        "median_ms": round(median(successful), 1) if successful else None,
        "p95_ms": successful[math.ceil(len(successful) * 0.95) - 1] if successful else None,
        "cloud_requests": sum(item["cloud_requests"] for item in items),
        "cloud_audio_s": round(sum(item["cloud_audio_s"] for item in items), 3),
    }
    for name in ("numbers_ok", "negation_ok", "intent_ok"):
        values = [item[name] for item in items if name in item]
        if values:
            row[name] = [sum(values), len(values)]
    for expected, name in ((True, "wake_detected"), (False, "false_wake_clips")):
        clips = [item["wake_fired"] for item in items if item.get("wake_expected") is expected]
        if clips:
            row[name] = [sum(clips), len(clips)]
    for name in ("endpoint_ms", "finalization_ms", "first_partial_ms"):
        values = [item[name] for item in items if item.get(name) is not None]
        if values:
            row[f"median_{name}"] = round(median(values), 1)
    return row


async def timed_stream(recognizer, audio):
    from .audio import Audio

    async def chunks():
        size = audio.rate // 10
        for start in range(0, len(audio.samples), size):
            block = audio.samples[start : start + size]
            yield Audio(block, audio.rate)
            await asyncio.sleep(len(block) / audio.rate)

    return await recognizer.transcribe_stream(chunks(), lambda _: None)


async def benchmark(args, settings: Settings) -> int:
    import numpy as np
    import psutil

    from .audio import decode_audio_file
    from .errors import SpeechError
    from .mic_diagnostic import segment_audio
    from .speech import WakePhrases
    from .stt import make_recognizers

    if not 1 <= args.limit <= 200:
        raise ValueError("Benchmark --limit must be between 1 and 200.")
    if any(provider != "whisper" for provider in args.providers) and not args.cloud_audio:
        raise ValueError("Confirm transmission of the selected files using --cloud-audio.")
    samples = json.loads(args.manifest.read_text(encoding="utf-8-sig"))[: args.limit]
    if not samples:
        raise ValueError("The benchmark manifest contains no recordings.")
    inputs = []
    for row in samples:
        path = Path(row["path"])
        if not path.is_absolute() and not path.is_file():
            path = args.manifest.parent / path
        audio = decode_audio_file(path)
        endpoint = None
        if args.segmentation != "raw":
            padded = np.pad(audio.samples, (0, round(audio.rate * 1.25)))
            recording = segment_audio(padded[:, None], audio.rate, settings, args.segmentation)
            if recording.speech_detected:
                endpoint = recording.trailing_frames / audio.rate * 1000
            audio = recording.utterance()
        inputs.append((row, audio, endpoint))
    matcher = WakePhrases(settings.wake_phrases)
    profiles = []
    for provider in args.providers:
        for model in (args.models or [settings.whisper_model]) if provider == "whisper" else [None]:
            for beam in (
                (args.beams or [settings.whisper_beam_size]) if provider == "whisper" else [None]
            ):
                if beam is not None and not 1 <= beam <= 8:
                    raise ValueError("Whisper beam size must be between 1 and 8.")
                profiles.append((provider, model, beam))

    process = psutil.Process()
    for provider, model, beam in profiles:
        update = {
            "stt_provider": provider,
            "allow_cloud_audio": args.cloud_audio,
            "speech_language": "auto"
            if args.language == "reference"
            else args.language or settings.speech_language,
            "stt_fallback": False,
        }
        if model is not None:
            update.update(
                whisper_model=model,
                whisper_beam_size=beam,
                whisper_device=args.compute_device or settings.whisper_device,
                whisper_compute_type=args.compute_type or settings.whisper_compute_type,
                whisper_internal_vad=settings.whisper_internal_vad
                if args.internal_vad is None
                else args.internal_vad,
            )
        config = settings.model_copy(update=update)
        recognizer, _, _ = make_recognizers(config)
        cases = []
        peak = process.memory_info().rss
        started = time.perf_counter()
        cpu_start = sum(process.cpu_times()[:2])
        try:
            await recognizer.warm_up()
            cold = (time.perf_counter() - started) * 1000
            for index, (reference, audio, endpoint) in enumerate(inputs, 1):
                language = reference.get("language")
                recognizer.settings = (
                    config.model_copy(update={"speech_language": language})
                    if (args.language == "reference" and language in {"ru", "kk", "en"})
                    else config
                )
                prior_requests, prior_audio = recognizer.transfer_usage()
                start = time.perf_counter()
                error = None
                transcript = None
                try:
                    if args.realtime and provider == "gemini-live":
                        transcript = await timed_stream(recognizer, audio)
                    else:
                        transcript = await recognizer.transcribe(audio)
                except SpeechError as exc:
                    error = str(exc)
                latency = round((time.perf_counter() - start) * 1000, 1)
                text = transcript.text if transcript else ""
                requests, transmitted = recognizer.transfer_usage()
                case = {
                    **compare(reference, text, matcher),
                    "index": index,
                    "error": error,
                    "latency_ms": latency,
                    "language": language or "unspecified",
                    "detected_language": transcript.language if transcript else None,
                    "kind": reference.get("kind", "unspecified"),
                    "cloud_requests": requests - prior_requests,
                    "cloud_audio_s": round(transmitted - prior_audio, 3),
                    "endpoint_ms": endpoint,
                    "finalization_ms": transcript.finalization_ms if transcript else None,
                    "first_partial_ms": transcript.first_partial_ms if transcript else None,
                }
                peak = max(peak, process.memory_info().rss)
                if args.show_text:
                    emit(
                        {
                            "event": "clip",
                            "provider": provider,
                            "model": model,
                            **case,
                            "reference": reference["text"],
                            "transcript": text,
                        }
                    )
                cases.append(case)
        finally:
            await recognizer.close()
        groups = defaultdict(list)
        for row in cases:
            groups[f"{row['kind']}:{row['language']}"].append(row)
        duration = time.perf_counter() - started
        emit(
            {
                "event": "summary",
                "provider": provider,
                "model": model
                or (
                    config.gemini_streaming_stt_model
                    if provider == "gemini-live"
                    else config.gemini_stt_model
                ),
                "beam": beam,
                "segmentation": args.segmentation,
                "requested_language": args.language or config.speech_language,
                "model_load_ms": round(cold, 1),
                "first_clip_ms": cases[0]["latency_ms"],
                "sampled_peak_rss_mib": round(peak / 2**20, 1),
                "cpu_s": round(sum(process.cpu_times()[:2]) - cpu_start, 2),
                "wall_s": round(duration, 2),
                "all": summary(cases),
                "groups": {name: summary(items) for name, items in groups.items()},
            }
        )
    return 0


async def record_dataset(args, settings: Settings) -> int:
    from .audio import SoundDeviceAudio
    from .mic_diagnostic import write_wav

    if not 1 <= args.seconds <= 15 or not 1 <= args.limit <= 40:
        raise ValueError("Choose 1–15 seconds and 1–40 phrases.")
    settings = settings.model_copy(update={"input_device": args.device or settings.input_device})
    speaker = SoundDeviceAudio(settings, trace=lambda line: print(line, flush=True))
    args.output.mkdir(parents=True, exist_ok=True)
    destination = args.output / "manifest.json"
    rows = json.loads(destination.read_text(encoding="utf-8")) if destination.is_file() else []
    prompts = json.loads(resource("stt_phrases.json"))
    if args.wake_only:
        prompts = [item for item in prompts if "wake" in item]
    for index, phrase in enumerate(prompts[: args.limit], 1):
        file = args.output / f"utterance-{index:03}.wav"
        if any(row["path"] == file.name for row in rows):
            continue
        print(f"Read this phrase into the microphone. {phrase['text']}")
        choice = await asyncio.to_thread(input, "Enter to record, s to skip, q to finish: ")
        if choice.lower() == "q":
            break
        if choice.lower() == "s":
            continue
        recording = await speaker.record_fixed(args.seconds)
        if not recording.clean:
            print("Capture contained gaps. This phrase was not saved.")
            continue
        if file.exists():
            raise ValueError(f"Recording already exists at {file}. Choose a new directory.")
        write_wav(file, recording)
        rows.append({**phrase, "path": file.name, "kind": "developer-human"})
        destination.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(rows)} recordings to {destination}.")
    return 0


async def execute_stt(args, settings: Settings) -> int:
    if args.stt_command == "record":
        return await record_dataset(args, settings)
    return await benchmark(args, settings)
