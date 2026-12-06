from collections.abc import Mapping
from importlib.resources import files
from os import environ
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr

from .preferences import ResponseStyle, load_preferences
from .voice_catalog import DEFAULT_VOICES, VOICES


def resource(name: str) -> str:
    return files("smartvision.resources").joinpath(name).read_text(encoding="utf-8")


ProviderName = Literal["gemini", "codex", "offline"]
ThinkingLevel = Literal["minimal", "low", "medium", "high", "default"]
SETTING_ALIASES = {
    "provider": ("LLM_PROVIDER",),
    "gemini_api_key": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "gemini_model": ("GEMINI_MODEL",),
    "gemini_thinking_level": ("GEMINI_THINKING_LEVEL",),
    "gemini_timeout_seconds": ("GEMINI_TIMEOUT_SECONDS",),
    "gemini_max_output_tokens": ("GEMINI_MAX_OUTPUT_TOKENS",),
    "stt_provider": ("STT_PROVIDER",),
    "speech_language": ("STT_LANGUAGE",),
    "allow_cloud_audio": ("ALLOW_CLOUD_AUDIO",),
    "gemini_stt_model": ("GEMINI_STT_MODEL",),
    "gemini_streaming_stt_model": ("GEMINI_STREAMING_STT_MODEL",),
    "ui_mode": ("UI_MODE",),
}


class Settings(BaseModel):
    provider: ProviderName = "gemini"
    codex_fallback: bool = False
    gemini_api_key: SecretStr | None = Field(None, exclude=True, repr=False)
    gemini_model: str = Field("gemini-3.1-flash-lite", pattern=r"^[a-zA-Z0-9._-]{1,100}$")
    gemini_thinking_level: ThinkingLevel = "minimal"
    gemini_timeout_seconds: float = Field(15, ge=0.1, le=120)
    gemini_retry_min_budget: float = Field(0.5, ge=0, le=10)
    gemini_max_output_tokens: int = Field(512, ge=64, le=8192)
    codex_executable: str = "codex"
    codex_model: str = ""
    reasoning_effort: Literal["", "minimal", "low", "medium", "high", "xhigh"] = "low"
    codex_auth_store: Literal["file", "keyring", "auto"] = "file"
    request_timeout: float = Field(90, ge=1, le=300)
    tool_iterations: int = Field(4, ge=1, le=8)
    context_turns: int = Field(8, ge=1, le=20)
    context_bytes: int = Field(8000, ge=2000, le=64000)
    system_prompt: Path | None = None
    model_dir: Path = Path("models")
    stt_provider: Literal["whisper", "gemini", "gemini-live"] = "whisper"
    allow_cloud_audio: bool = False
    stt_fallback: bool = False
    stt_timeout: float = Field(12, ge=1, le=60)
    stt_connect_timeout: float = Field(5, ge=1, le=30)
    gemini_stt_model: Literal["gemini-3.5-transcribe"] = "gemini-3.5-transcribe"
    gemini_streaming_stt_model: Literal["gemini-3.5-transcribe-live"] = "gemini-3.5-transcribe-live"
    stt_vocabulary: str = Field("", max_length=300)
    whisper_model: str = "small"
    whisper_wake_model: str = ""
    whisper_max_gain: float = Field(12, ge=1, le=20)
    whisper_internal_vad: bool = False
    whisper_previous_text: bool = False
    whisper_initial_prompt: str = Field("", max_length=300)
    whisper_hotwords: str = Field("", max_length=300)
    ui_mode: Literal["pretty", "plain", "verbose", "json", "headless"] = "pretty"
    ui_show_metrics: bool = True
    ui_show_waveform: bool = True
    ui_show_partial_transcript: bool = True
    ui_show_transcripts: bool = True
    whisper_device: Literal["cpu", "cuda"] = "cpu"
    whisper_compute_type: str = "int8"
    whisper_threads: int = Field(4, ge=1, le=16)
    whisper_beam_size: int = Field(5, ge=1, le=8)
    whisper_wake_beam_size: int = Field(5, ge=1, le=5)
    speech_language: Literal["auto", "ru", "kk", "en"] = "auto"
    default_language: Literal["ru", "en", "kk"] = "ru"
    voice_ru: Path | None = None
    voice_en: Path | None = None
    voice_kk: Path | None = None
    windows_voice_fallback: bool = False
    tts_provider: Literal["piper", "gemini", "auto"] = "piper"
    allow_cloud_tts: bool = False
    gemini_tts_voice: str = Field("Kore", pattern=r"^[A-Za-z]{2,30}$")
    tts_timeout: float = Field(6, ge=0.5, le=30)
    voice_cache_size: int = Field(2, ge=1, le=3)
    piper_streaming: bool = False
    timer_priority: bool = True
    interaction_timeout: float = Field(20, ge=2, le=90)
    response_style: ResponseStyle = "balanced"
    preferences_path: Path | None = None
    selected_voices: dict[str, str] = Field(default_factory=dict)
    speech_rate: float = Field(1, ge=0.5, le=2)
    volume: float = Field(0.75, ge=0, le=1)
    input_device: str | None = None
    output_device: str | None = None
    wake_word: bool = False
    wake_phrases: str = (
        "SmartVision|Привет, SmartVision|Hello, SmartVision|"
        "Smart Vision|Привет, Smart Vision|Hello, Smart Vision|"
        "смарт вижн|привет смарт вижн|смарт вижен|привет смарт вижен"
    )
    silence_timeout: float = Field(0.62, ge=0.25, le=3)
    listen_timeout: float = Field(5, ge=0.5, le=30)
    wake_silence_timeout: float = Field(0.42, ge=0.25, le=2)
    wake_max_record_seconds: float = Field(7, ge=2, le=10)
    vad_min_speech_seconds: float = Field(0.12, ge=0.06, le=0.5)
    short_silence_timeout: float = Field(0.48, ge=0.25, le=2)
    long_silence_timeout: float = Field(0.85, ge=0.3, le=3)
    follow_up_timeout: float = Field(12, ge=0, le=30)
    spoken_activation: bool = False
    slow_feedback_seconds: float = Field(5, ge=0, le=60)
    wake_vocab_bias: bool = True
    wake_hotwords: str = "SmartVision Smart Vision Смарт Вижен Смарт Вижн"
    vad_backend: Literal["rms", "silero"] = "rms"
    max_record_seconds: float = Field(20, ge=2, le=30)
    pre_roll_seconds: float = Field(0.9, ge=0.3, le=1)
    vad_min_rms: float | None = Field(None, ge=0.00003, le=0.2)
    playback_cooldown: float = Field(0.18, ge=0, le=3)

    @classmethod
    def load(cls, path: Path = Path(".env"), env: Mapping[str, str] = environ) -> "Settings":
        local = dotenv_values(path, interpolate=False, encoding="utf-8-sig")
        directory = path.resolve().parent
        preference_keys = ("SMARTVISION_PREFERENCES_PATH",)
        preference_setting = next(
            (source[key] for source in (env, local) for key in preference_keys if source.get(key)),
            ".runtime/preferences.json",
        )
        preference_path = directory / Path(preference_setting).expanduser()
        values = {**load_preferences(preference_path), "preferences_path": preference_path}
        for field in cls.model_fields:
            if field in {"preferences_path", "selected_voices"}:
                continue
            keys = (f"SMARTVISION_{field.upper()}", *SETTING_ALIASES.get(field, ()))
            for source in (env, local):
                value = next((source[key] for key in keys if source.get(key)), None)
                if value is not None:
                    values[field] = value
                    break
        for field in ("model_dir", "voice_ru", "voice_en", "voice_kk", "system_prompt"):
            if field in values:
                candidate = Path(values[field]).expanduser()
                values[field] = path.resolve().parent / candidate
        if "model_dir" not in values:
            values["model_dir"] = path.resolve().parent / "models"
        for language in DEFAULT_VOICES:
            if f"voice_{language}" in values:
                values.get("selected_voices", {}).pop(language, None)
        return cls.model_validate(values)

    def prompt(self) -> str:
        if self.system_prompt:
            return self.system_prompt.read_text(encoding="utf-8-sig")
        return resource("system_prompt.md")

    def voice_paths(self) -> dict[str, Path]:
        paths = {}
        for language, default in DEFAULT_VOICES.items():
            selection = self.selected_voices.get(language, default).partition(":")[0]
            voice = VOICES.get(selection)
            if voice is None or voice.language != language:
                selection = default
            paths[language] = getattr(self, f"voice_{language}") or (
                self.model_dir / "piper" / f"{selection}.onnx"
            )
        return paths

    @staticmethod
    def device(selection: str | None) -> str | int | None:
        return int(selection) if selection and selection.isdecimal() else selection
