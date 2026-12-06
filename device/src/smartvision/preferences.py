import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, Field

LanguageMode = Literal["auto", "ru", "kk", "en"]
ResponseStyle = Literal["short", "balanced", "detailed"]


class Preferences(BaseModel):
    version: Literal[1] = 1
    speech_language: LanguageMode = "auto"
    response_style: ResponseStyle = "balanced"
    volume: float = Field(0.75, ge=0, le=1)
    speech_rate: float = Field(1, ge=0.5, le=2)
    selected_voices: dict[Literal["ru", "kk", "en"], str] = Field(default_factory=dict)


def load_preferences(path: Path) -> dict:
    try:
        if path.stat().st_size > 8192:
            return {}
        return Preferences.model_validate_json(path.read_bytes()).model_dump(
            exclude={"version"}, exclude_unset=True
        )
    except (OSError, ValueError):
        return {}


def save_preferences(path: Path, changes: dict) -> None:
    data = Preferences.model_validate({**load_preferences(path), **changes})
    fields = data.model_dump(exclude_unset=True)
    fields["version"] = data.version
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            dir=path.parent, suffix=".tmp", delete=False, mode="w", encoding="utf-8"
        ) as target:
            temporary = Path(target.name)
            json.dump(fields, target, ensure_ascii=False, indent=2)
        temporary.replace(path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
