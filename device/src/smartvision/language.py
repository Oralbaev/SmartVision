import re

SUPPORTED = {"ru", "kk", "en"}
KAZAKH = re.compile(r"[әіңғүұқөһäğñöūüı]", re.IGNORECASE)
CYRILLIC = re.compile(r"[а-яё]", re.IGNORECASE)
LATIN = re.compile(r"[a-z]", re.IGNORECASE)
UNSUPPORTED_SCRIPT = re.compile(
    r"[\u0600-\u06ff\u0900-\u097f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]"
)


def visible_language(text: str) -> str | None:
    if UNSUPPORTED_SCRIPT.search(text):
        return "unsupported"
    if KAZAKH.search(text):
        return "kk"
    if CYRILLIC.search(text):
        return "ru"
    if LATIN.search(text):
        return "en"
    return None
