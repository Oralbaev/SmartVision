from dataclasses import dataclass


@dataclass(frozen=True)
class Voice:
    locale: str
    name: str
    quality: str
    speakers: int
    sample_rate: int
    license: str
    revision: str = "670c4b326e8dfbdbbe6c14a9c5f56d4bb93dcd05"

    @property
    def id(self) -> str:
        return f"{self.locale}-{self.name}-{self.quality}"

    @property
    def language(self) -> str:
        return self.locale.split("_")[0]

    @property
    def folder(self) -> str:
        return f"{self.language}/{self.locale}/{self.name}/{self.quality}"


VOICES = {
    voice.id: voice
    for voice in (
        Voice("ru_RU", "ruslan", "medium", 1, 22050, "see card", "v1.0.0"),
        Voice("en_US", "lessac", "medium", 1, 22050, "see card", "v1.0.0"),
        Voice("kk_KZ", "iseke", "x_low", 1, 16000, "CC BY 4.0 (dataset)"),
        Voice("kk_KZ", "raya", "x_low", 1, 16000, "CC BY 4.0 (dataset)"),
        Voice("kk_KZ", "issai", "high", 6, 22050, "CC BY 4.0 (dataset)"),
        Voice("ru_RU", "dmitri", "medium", 1, 22050, "CC0 (dataset)"),
        Voice("en_US", "ryan", "medium", 1, 22050, "CC BY-NC-SA 4.0 (dataset)"),
    )
}
DEFAULT_VOICES = {
    "ru": "ru_RU-ruslan-medium",
    "en": "en_US-lessac-medium",
    "kk": "kk_KZ-iseke-x_low",
}
