from dataclasses import dataclass
from typing import Protocol

from .audio import Audio
from .language import visible_language
from .speech import FasterWhisper, WakePhrases


@dataclass(frozen=True)
class Detection:
    transcript: str
    language: str
    command: str | None


class WakeDetector(Protocol):
    async def detect(self, audio: Audio) -> Detection: ...


class WhisperWakeDetector:
    def __init__(self, recognizer: FasterWhisper, phrases: WakePhrases) -> None:
        self.recognizer = recognizer
        self.phrases = phrases

    async def detect(self, audio: Audio) -> Detection:
        transcript = await self.recognizer.transcribe(audio, wake=True)
        command = self.phrases.match(transcript.text)
        script_language = visible_language(command or "")
        language = (
            script_language if script_language in {"kk", "unsupported"} else transcript.language
        )
        return Detection(transcript.text, language, command)
