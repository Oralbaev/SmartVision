import argparse
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

from smartvision.config import Settings
from smartvision.voice_catalog import DEFAULT_VOICES, VOICES


def download_voice(language: str, model_dir: Path) -> None:
    from huggingface_hub import hf_hub_download

    entry = VOICES[DEFAULT_VOICES.get(language, language)]
    folder, voice = entry.folder, entry.id
    target = model_dir / "piper"
    target.mkdir(parents=True, exist_ok=True)
    for asset, destination in (
        (f"{voice}.onnx", f"{voice}.onnx"),
        (f"{voice}.onnx.json", f"{voice}.onnx.json"),
        ("MODEL_CARD", f"{voice}.MODEL_CARD"),
    ):
        final = target / destination
        if final.is_file() and final.stat().st_size:
            continue
        source = hf_hub_download(
            "rhasspy/piper-voices",
            filename=f"{folder}/{asset}",
            revision=entry.revision,
            cache_dir=model_dir / "downloads",
            token=False,
        )
        with NamedTemporaryFile(dir=target, suffix=".part", delete=False) as file:
            temporary = Path(file.name)
        try:
            shutil.copyfile(source, temporary)
            temporary.replace(final)
        finally:
            temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download official SmartVision voice models.")
    parser.add_argument("--whisper", help="Override the configured multilingual Whisper model.")
    parser.add_argument("--skip-whisper", action="store_true")
    parser.add_argument(
        "--voices", nargs="*", choices=[*DEFAULT_VOICES, *VOICES], default=list(DEFAULT_VOICES)
    )
    args = parser.parse_args()
    settings = Settings.load()
    os.environ.setdefault("HF_HOME", str(settings.model_dir / "downloads"))
    if not args.skip_whisper:
        from faster_whisper.utils import download_model

        model = args.whisper or settings.whisper_model
        print(f"Downloading Faster Whisper {model}…", flush=True)
        download_model(
            model,
            output_dir=str(settings.model_dir / "whisper" / model),
            use_auth_token=False,
        )
    for language in args.voices:
        print(f"Downloading the {language} Piper voice…", flush=True)
        download_voice(language, settings.model_dir)
    print(f"Models ready under {settings.model_dir}")


if __name__ == "__main__":
    main()
