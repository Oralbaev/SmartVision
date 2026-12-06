import json
import locale
import re
import sys
import time
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from threading import Event

import numpy as np

from .audio import SAMPLE_RATE, Audio, worker
from .capture import SPEECH_END_RMS
from .config import Settings
from .errors import SpeechError
from .stt import SpeechRecognizer, Transcript, prepare_audio
from .voice_catalog import DEFAULT_VOICES, VOICES

# Measured wake-only clips fit in this window including pre-roll and tail.
# Longer clips can contain a command and decode without the vocabulary hint.
WAKE_HINT_SECONDS = 2.2


class FasterWhisper(SpeechRecognizer):
    def __init__(self, settings: Settings, trace: Callable[[str], None] | None = None) -> None:
        self.settings = settings
        self.trace = trace
        self.path = settings.model_dir / "whisper" / settings.whisper_model
        self.model = None

    def ready(self) -> bool:
        return all(
            (self.path / name).is_file()
            for name in (
                "model.bin",
                "config.json",
                "tokenizer.json",
            )
        )

    async def warm_up(self) -> None:
        await worker(self._load)

    async def close(self) -> None:
        self.model = None

    def _load(self, stop: Event) -> None:
        if self.model is not None or stop.is_set():
            return
        if not self.ready():
            raise SpeechError("Whisper model files are missing. Run scripts/download_models.py.")
        from faster_whisper import WhisperModel

        try:
            self.model = WhisperModel(
                str(self.path),
                device=self.settings.whisper_device,
                compute_type=self.settings.whisper_compute_type,
                cpu_threads=self.settings.whisper_threads,
                num_workers=1,
                local_files_only=True,
            )
        except Exception as exc:
            raise SpeechError("Whisper could not load the configured model.") from exc
        if not self.model.model.is_multilingual:
            self.model = None
            raise SpeechError("Configure a multilingual Whisper model such as small or base.")

    async def transcribe(
        self,
        audio: Audio,
        *,
        vad_filter: bool | None = None,
        wake: bool = False,
    ) -> Transcript:
        from dataclasses import replace

        started = time.perf_counter()
        if vad_filter is None:
            vad_filter = self.settings.whisper_internal_vad and not wake
        result = await worker(self._transcribe, audio, vad_filter, wake)
        result = replace(
            result,
            model=self.settings.whisper_model,
            audio_seconds=len(audio.samples) / audio.rate,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
        if self.trace:
            probability = (
                f" ({result.language_probability:.2f})"
                if result.language_probability is not None
                else ""
            )
            self.trace(
                f"Whisper language {result.language}{probability}, "
                f"latency {time.perf_counter() - started:.2f}s. Text {result.text!r}."
            )
        return result

    def _transcribe(
        self,
        stop: Event,
        audio: Audio,
        vad_filter: bool,
        wake: bool = False,
    ) -> Transcript:
        self._load(stop)
        if stop.is_set():
            return Transcript("", self.settings.default_language)
        language = "auto" if wake else self.settings.speech_language
        prepared = prepare_audio(audio, self.settings.whisper_max_gain)
        samples = prepared.normalized.samples
        raw = prepared.resampled.samples
        blocks = raw[: len(raw) // 480 * 480].reshape(-1, 480)
        if np.count_nonzero(np.std(blocks, axis=1) > SPEECH_END_RMS) < 3:
            return Transcript("", self.settings.default_language)
        gain = prepared.gain
        if self.trace:
            self.trace(
                f"Whisper input {len(samples)} mono frames at {SAMPLE_RATE} Hz "
                f"({len(samples) / SAMPLE_RATE:.2f}s), gain {gain:.1f}x, "
                f"requested language {language}, internal VAD {'on' if vad_filter else 'off'}."
            )
        hint = (
            wake
            and self.settings.wake_vocab_bias
            and len(samples) <= WAKE_HINT_SECONDS * SAMPLE_RATE
        )
        try:
            segments, info = self.model.transcribe(
                samples,
                language=None if language == "auto" else language,
                beam_size=(
                    self.settings.whisper_wake_beam_size
                    if wake
                    else self.settings.whisper_beam_size
                ),
                hotwords=(
                    self.settings.wake_hotwords
                    if hint
                    else self.settings.whisper_hotwords
                    if not wake
                    else ""
                )
                or None,
                initial_prompt=(self.settings.whisper_initial_prompt or None) if not wake else None,
                condition_on_previous_text=self.settings.whisper_previous_text and not wake,
                without_timestamps=True,
                vad_filter=vad_filter,
                temperature=0.0,
                max_new_tokens=160,
            )
            text = []
            for segment in segments:
                if stop.is_set():
                    break
                text.append(segment.text.strip())
            return Transcript(
                " ".join(part for part in text if part), info.language, info.language_probability
            )
        except Exception as exc:
            raise SpeechError(
                "Local speech recognition failed. Please try speaking again."
            ) from exc


def voice_language(path: Path) -> str:
    config = json.loads(Path(f"{path}.json").read_text(encoding="utf-8-sig"))
    return config["language"]["code"].replace("-", "_").split("_")[0].lower()


class WindowsVoices:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled and sys.platform == "win32"
        self.ids: dict[str, str] = {}

    def discover(self, _stop: Event) -> None:
        if not self.enabled:
            return
        import pythoncom
        from win32com.client import Dispatch

        pythoncom.CoInitialize()
        try:
            voice = Dispatch("SAPI.SpVoice")
            found = {}
            for token in voice.GetVoices():
                for part in token.GetAttribute("Language").split(";"):
                    try:
                        installed = locale.windows_locale.get(int(part, 16), "").split("_")[0]
                    except ValueError:
                        continue
                    if installed:
                        found.setdefault(installed, token.Id)
            self.ids = found
        except Exception as exc:
            raise SpeechError("Could not enumerate Windows speech voices.") from exc
        finally:
            pythoncom.CoUninitialize()

    def synthesize(self, stop: Event, text: str, language: str, rate: float) -> Audio:
        import pythoncom
        from win32com.client import Dispatch

        # SAPI audio format 22 is 22.05 kHz, 16-bit, mono.
        pythoncom.CoInitialize()
        try:
            voice = Dispatch("SAPI.SpVoice")
            voice.Voice = voice.GetVoices().Item(
                next(
                    i for i, token in enumerate(voice.GetVoices()) if token.Id == self.ids[language]
                )
            )
            stream = Dispatch("SAPI.SpMemoryStream")
            fmt = Dispatch("SAPI.SpAudioFormat")
            fmt.Type = 22
            stream.Format = fmt
            voice.AudioOutputStream = stream
            voice.Rate = max(-10, min(10, round(10 * np.log2(rate))))
            voice.Speak(text, 1 | 16)
            while not voice.WaitUntilDone(35):
                if stop.is_set():
                    voice.Speak("", 2)
                    break
            samples = np.frombuffer(bytes(stream.GetData()), dtype="<i2").astype(np.float32) / 32768
            return Audio(samples, 22050)
        except Exception as exc:
            raise SpeechError("Windows voice synthesis failed.") from exc
        finally:
            pythoncom.CoUninitialize()


class LocalVoices:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.paths = settings.voice_paths()
        self.selected = dict(settings.selected_voices)
        self.piper = OrderedDict()
        self.unusable: set[Path] = set()
        for language, voice_id in DEFAULT_VOICES.items():
            if language in self.selected and not self.piper_available(language):
                self.paths[language] = settings.model_dir / "piper" / f"{voice_id}.onnx"
                self.selected.pop(language)
        self.first_chunk_ms = None
        self.windows = WindowsVoices(settings.windows_voice_fallback)

    def piper_available(self, language: str) -> bool:
        path = self.paths.get(language)
        return self._available(path, language)

    def _available(self, path: Path | None, language: str) -> bool:
        if path in self.unusable or not path or not path.is_file():
            return False
        try:
            return voice_language(path) == language
        except (AttributeError, KeyError, OSError, TypeError, ValueError):
            return False

    def languages(self) -> tuple[str, ...]:
        supported = dict.fromkeys([*self.paths, *self.windows.ids])
        return tuple(
            lang for lang in supported if self.piper_available(lang) or lang in self.windows.ids
        )

    def list_voices(self) -> list[dict]:
        entries = []
        for voice in VOICES.values():
            path = self.settings.model_dir / "piper" / f"{voice.id}.onnx"
            entries.append(
                {
                    "id": voice.id,
                    "language": voice.language,
                    "speakers": voice.speakers,
                    "rate_hz": voice.sample_rate,
                    "license": voice.license,
                    "installed": self._available(path, voice.language),
                    "selected": self.paths.get(voice.language) == path,
                }
            )
        return entries

    def voice_id(self, language: str) -> str:
        if self.piper_available(language):
            speaker = self.selected.get(language, "").partition(":")[2]
            stem = self.paths[language].stem
            return f"{stem}:{speaker}" if speaker and stem in VOICES else stem
        return "Windows SAPI" if language in self.windows.ids else "unavailable"

    def select(self, language: str, voice_id: str) -> None:
        voice_id = DEFAULT_VOICES[language] if voice_id == "default" else voice_id
        selection, separator, speaker = voice_id.partition(":")
        voice = VOICES.get(selection)
        path = self.settings.model_dir / "piper" / f"{selection}.onnx"
        if not voice or voice.language != language or not self._available(path, language):
            raise ValueError("That voice is unavailable for the selected language.")
        if separator and (
            not speaker.isascii()
            or not speaker.isdecimal()
            or len(speaker) > 2
            or int(speaker) >= voice.speakers
        ):
            raise ValueError("The speaker ID is invalid for this voice.")
        self.paths[language] = path
        self.selected[language] = voice_id

    async def prepare(self) -> None:
        try:
            await worker(self.windows.discover)
        except (ImportError, SpeechError):
            self.windows.ids.clear()
            print("Windows voice fallback is temporarily unavailable.")

    async def warm_up(self, language: str) -> None:
        await worker(self._load, language)

    def _load(self, stop: Event, language: str):
        if stop.is_set() or not self.piper_available(language):
            return None
        path = self.paths[language]
        if path not in self.piper:
            try:
                from piper import PiperVoice

                while len(self.piper) >= self.settings.voice_cache_size:
                    self.piper.popitem(last=False)
                self.piper[path] = PiperVoice.load(path, download_dir=path.parent)
            except Exception as exc:
                self.unusable.add(path)
                if language not in self.windows.ids:
                    raise SpeechError("Piper could not load the selected voice model.") from exc
                print(f"Piper {language} failed to load. Using the matched Windows voice.")
        if path in self.piper:
            self.piper.move_to_end(path)
        return self.piper.get(path)

    async def close(self) -> None:
        self.piper.clear()

    async def synthesize(self, text: str, language: str, rate: float) -> Audio:
        return await worker(self._synthesize, text, language, rate)

    def stream(self, stop: Event, send: Callable[[Audio], None], text, language, rate) -> None:
        self._synthesize(stop, text, language, rate, send)

    def _synthesize(
        self,
        stop: Event,
        text: str,
        language: str,
        rate: float,
        send: Callable[[Audio], None] | None = None,
    ) -> Audio:
        self.first_chunk_ms = None
        started = time.perf_counter()
        voice = self._load(stop, language)
        if stop.is_set():
            return Audio(np.empty(0, dtype=np.float32), 22050)
        if voice is None:
            if language in self.windows.ids:
                audio = self.windows.synthesize(stop, text, language, rate)
                if send is not None:
                    send(audio)
                return audio
            raise SpeechError(f"No compatible local voice for language '{language}'.")
        from piper import SynthesisConfig

        blocks = []
        chosen = self.selected.get(language, "").split(":")
        speaker = None
        if len(chosen) == 2 and chosen[0] == self.paths[language].stem and chosen[1].isdigit():
            speaker = min(int(chosen[1]), voice.config.num_speakers - 1)
        synthesis = SynthesisConfig(length_scale=1 / rate, speaker_id=speaker)
        sample_rate = voice.config.sample_rate
        total = 0
        # Treat generated text as text, including Piper's raw-phoneme delimiters.
        text = text.replace("[", " ").replace("]", " ")
        try:
            for chunk in voice.synthesize(text, synthesis):
                if self.first_chunk_ms is None:
                    self.first_chunk_ms = (time.perf_counter() - started) * 1000
                if stop.is_set():
                    break
                total += chunk.audio_float_array.size
                if total > sample_rate * 180:
                    raise SpeechError("The synthesized reply was too long.")
                if send is not None:
                    send(Audio(chunk.audio_float_array, sample_rate))
                else:
                    blocks.append(chunk.audio_float_array)
        except SpeechError:
            raise
        except Exception as exc:
            raise SpeechError("Local Piper speech synthesis failed.") from exc
        if not total and not stop.is_set():
            raise SpeechError("The local voice produced no audio.")
        return Audio(np.concatenate(blocks) if blocks else np.empty(0, np.float32), sample_rate)


class WakePhrases:
    BRAND_FORMS = (
        "smartvision",
        "smartvizion",
        "smartvison",
        "смартvision",
        "smartвижен",
        "смартвижн",
        "смартвижен",
        "смартвижин",
        "смартвишн",
        "смартвишен",
        "смартвишин",
        "смартвизион",
    )

    def __init__(self, configured: str) -> None:
        self.phrases: set[str] = set()
        self.standalone_mishears: set[str] = set()
        for part in configured.split("|"):
            phrase = "".join(self.words(part))
            if not phrase:
                continue
            self.phrases.add(phrase)
            for brand in self.BRAND_FORMS:
                if phrase.endswith(brand):
                    prefix = phrase[: -len(brand)]
                    self.phrases.update(prefix + form for form in self.BRAND_FORMS)
                    self.standalone_mishears.add(prefix + "smartiren")
                    break
        if not self.phrases:
            raise ValueError("Provide at least one SmartVision wake phrase.")
        self.maximum = max(map(len, self.phrases))

    @staticmethod
    def words(text: str) -> list[str]:
        return re.findall(r"[^\W_]+", text.casefold())

    def match(self, text: str) -> str | None:
        prefix = ""
        matched = None
        for span in re.finditer(r"[^\W_]+", text):
            prefix += span.group().casefold()
            if len(prefix) > self.maximum:
                break
            if prefix in self.phrases:
                matched = span.end()
        if matched is not None:
            tail = text[matched:].lstrip(' ,.!?:;—-«»"…–()[]')
            cleaned = "".join(self.words(tail))
            return tail if cleaned and cleaned not in self.phrases else ""
        if "".join(self.words(text)) in self.standalone_mishears:
            return ""
        return None
