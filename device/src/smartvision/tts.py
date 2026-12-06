import re

from .audio import Audio
from .cloud_tts import GeminiSpeech
from .config import Settings
from .errors import SpeechError
from .speech import LocalVoices

PROTECTED_TEXT = re.compile(
    r"\d|\b(?:no|not|never|cannot|don't|can't|without|не|нет|нельзя|без|жоқ|емес|болмайды|"
    r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"(?:thir|four|fif|six|seven|eigh|nine)teen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|"
    r"один|одна|два|две|три|четыре|пять|шесть|семь|восемь|девять|десять|сто|"
    r"\w+надцать|\w+дцать|сорок|\w+десят|\w+сот|тысяч\w*|миллион\w*|"
    r"бір|екі|үш|төрт|бес|алты|жеті|сегіз|тоғыз|он|жиырма|отыз|қырық|елу|"
    r"алпыс|жетпіс|сексен|тоқсан|жүз|мың|пайыз)\b",
    re.IGNORECASE,
)


class SpeechOutput:
    def __init__(self, settings: Settings, local: LocalVoices) -> None:
        self.settings = settings
        self.local = local
        self.cloud = (
            GeminiSpeech(settings)
            if (
                settings.allow_cloud_tts
                and settings.tts_provider in {"auto", "gemini"}
                and settings.provider != "offline"
            )
            else None
        )
        self.route = ""
        self.voice = ""
        self.first_chunk_ms = None
        self.fallback = False

    def languages(self) -> tuple[str, ...]:
        return self.local.languages()

    async def prepare(self) -> None:
        await self.local.prepare()

    async def warm_up(self, language: str) -> None:
        await self.local.warm_up(language)

    def cloud_eligible(self, text: str, rate: float, local_only: bool) -> bool:
        return bool(self.cloud and rate == 1 and not local_only and not PROTECTED_TEXT.search(text))

    async def synthesize(
        self, text: str, language: str, rate: float, *, local_only: bool = False
    ) -> Audio:
        self.fallback = False
        self.first_chunk_ms = None
        if self.cloud and self.cloud_eligible(text, rate, local_only):
            try:
                audio = await self.cloud.synthesize(text, language)
            except SpeechError:
                self.fallback = True
            else:
                self.route = "gemini"
                self.voice = self.settings.gemini_tts_voice
                self.first_chunk_ms = self.cloud.latency_ms
                return audio
        audio = await self.local.synthesize(text, language, rate)
        self.voice = self.local.voice_id(language)
        self.route = "sapi" if self.voice == "Windows SAPI" else "piper"
        self.first_chunk_ms = self.local.first_chunk_ms
        return audio

    async def close(self) -> None:
        try:
            if self.cloud:
                await self.cloud.close()
        finally:
            await self.local.close()
