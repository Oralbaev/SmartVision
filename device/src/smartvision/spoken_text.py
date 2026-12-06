import re
from datetime import date

DIGITS = {
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"],
    "ru": ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"],
    "kk": ["нөл", "бір", "екі", "үш", "төрт", "бес", "алты", "жеті", "сегіз", "тоғыз"],
}
TENS = {
    "en": ["-", "-", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"],
    "ru": [
        "-",
        "-",
        "двадцать",
        "тридцать",
        "сорок",
        "пятьдесят",
        "шестьдесят",
        "семьдесят",
        "восемьдесят",
        "девяносто",
    ],
    "kk": ["-", "он", "жиырма", "отыз", "қырық", "елу", "алпыс", "жетпіс", "сексен", "тоқсан"],
}
TEENS = {
    "en": [
        "ten",
        "eleven",
        "twelve",
        "thirteen",
        "fourteen",
        "fifteen",
        "sixteen",
        "seventeen",
        "eighteen",
        "nineteen",
    ],
    "ru": [
        "десять",
        "одиннадцать",
        "двенадцать",
        "тринадцать",
        "четырнадцать",
        "пятнадцать",
        "шестнадцать",
        "семнадцать",
        "восемнадцать",
        "девятнадцать",
    ],
}
HUNDREDS_RU = [
    "-",
    "сто",
    "двести",
    "триста",
    "четыреста",
    "пятьсот",
    "шестьсот",
    "семьсот",
    "восемьсот",
    "девятьсот",
]
MONTHS = {
    "en": "January February March April May June July August September October November December",
    "ru": "января февраля марта апреля мая июня июля августа сентября октября ноября декабря",
    "kk": "қаңтар ақпан наурыз сәуір мамыр маусым шілде тамыз қыркүйек қазан қараша желтоқсан",
}
MONTHS = {language: names.split() for language, names in MONTHS.items()}
WORDS = {
    "en": (
        "minus",
        "plus",
        "point",
        "comma",
        "percent",
        "dollars",
        "tenge",
        "rubles",
        "hours",
        "minutes",
        "seconds",
        "kilometers",
        "kilograms",
        "times",
        "equals",
    ),
    "ru": (
        "минус",
        "плюс",
        "точка",
        "запятая",
        "процентов",
        "долларов",
        "тенге",
        "рублей",
        "часов",
        "минут",
        "секунд",
        "километров",
        "килограммов",
        "умножить",
        "равно",
    ),
    "kk": (
        "минус",
        "плюс",
        "нүкте",
        "үтір",
        "пайыз",
        "доллар",
        "теңге",
        "рубль",
        "сағат",
        "минут",
        "секунд",
        "километр",
        "килограмм",
        "көбейту",
        "тең",
    ),
}


def _integer(raw: str, language: str) -> str:
    digits = DIGITS[language]
    if len(raw) > 6 or raw.startswith("0") and len(raw) > 1:
        return " ".join(digits[int(c)] for c in raw)
    value = int(raw)
    if value < 10:
        return digits[value]
    if value < 20 and language in TEENS:
        return TEENS[language][value - 10]
    if value < 100:
        high, rest = divmod(value, 10)
        label = TENS[language][high]
    elif value < 1000:
        high, rest = divmod(value, 100)
        label = (
            HUNDREDS_RU[high]
            if language == "ru"
            else (
                f"{digits[high]} hundred"
                if language == "en"
                else "жүз"
                if high == 1
                else f"{digits[high]} жүз"
            )
        )
    else:
        high, rest = divmod(value, 1000)
        if language == "ru":
            count = _integer(str(high), language)
            if high % 100 not in range(11, 15):
                if high % 10 in {1, 2}:
                    before, _, _ = count.rpartition(" ")
                    count = f"{before} {'одна' if high % 10 == 1 else 'две'}".strip()
                noun = {1: "тысяча", 2: "тысячи", 3: "тысячи", 4: "тысячи"}.get(high % 10, "тысяч")
            else:
                noun = "тысяч"
            label = f"{count} {noun}"
        elif language == "kk" and high == 1:
            label = "мың"
        else:
            label = f"{_integer(str(high), language)} {'мың' if language == 'kk' else 'thousand'}"
    return f"{label} {_integer(str(rest), language)}" if rest else label


def _russian_plural(value: int, forms: tuple[str, str, str]) -> str:
    index = 2
    if not 11 <= value % 100 <= 14:
        suffix = value % 10
        if suffix == 1:
            index = 0
        elif suffix in {2, 3, 4}:
            index = 1
    return forms[index]


def normalize_speech(text: str, language: str) -> str:
    if language not in DIGITS:
        return text
    words = WORDS[language]
    if language in {"ru", "kk"}:
        brand = "Смарт Вижн" if language == "ru" else "Смарт Вижен"
        text = re.sub(r"\bsmart\s?vision\b", brand, text, flags=re.IGNORECASE)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", text)
    text = re.sub(
        r"https?://[^\s<>]+",
        lambda m: m[0].partition("://")[2].replace(".", f" {words[2]} ").replace("/", " / "),
        text,
    )
    text = re.sub(r"(?m)^\s*(?:#{1,6}\s+|[-*]\s+)", "", text)
    text = re.sub(r"(\*\*\*?|__)(.+?)\1", r"\2", text)
    text = re.sub(r"(?<!\w)(\*|_)(\S[^\n]*?\S|\S)\1(?!\w)", r"\2", text)
    text = text.replace("`", "")
    text = re.sub(r"\b(?:API|GPS|USB|AI|TTS|STT)\b", lambda m: " ".join(m[0]), text)

    def say_date(match: re.Match) -> str:
        fields = match[0].replace(".", "-").split("-")
        if len(fields[0]) == 4:
            year, month, day = map(int, fields)
        else:
            day, month, year = map(int, fields)
        try:
            date(year, month, day)
        except ValueError:
            return match[0]
        return (
            f"{_integer(str(day), language)} {MONTHS[language][month - 1]} "
            f"{_integer(str(year), language)}"
        )

    text = re.sub(
        r"\b(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}\.[0-9]{2}\.[0-9]{4})\b", say_date, text
    )

    def say_time(match: re.Match) -> str:
        hour, minute = map(int, match.groups())
        hours = _integer(str(hour), language)
        minutes = _integer(str(minute), language)
        if language == "ru":
            hours += " " + _russian_plural(hour, ("час", "часа", "часов"))
            minutes = re.sub(r"\bодин$", "одна", minutes)
            minutes = re.sub(r"\bдва$", "две", minutes)
            minutes += " " + _russian_plural(minute, ("минута", "минуты", "минут"))
            return f"{hours} {minutes}"
        if language == "en" and minute < 10:
            minutes = f"oh {minutes}" if minute else "o'clock"
        return f"{hours}, {minutes}" if language == "kk" else f"{hours} {minutes}"

    text = re.sub(r"\b([01]?[0-9]|2[0-3]):([0-5][0-9])\b", say_time, text)
    units = dict(
        zip(
            ("%", "$", "₸", "₽", "s", "сек.", "км", "km", "кг", "kg"),
            (
                words[4],
                words[5],
                words[6],
                words[7],
                words[10],
                words[10],
                words[11],
                words[11],
                words[12],
                words[12],
            ),
        )
    )
    text = re.sub(r"([$₸₽])([+-]?[0-9]+(?:[.,][0-9]+)?)", r"\2 \1", text)
    russian_units = {
        "%": ("процент", "процента", "процентов"),
        "$": ("доллар", "доллара", "долларов"),
        "₽": ("рубль", "рубля", "рублей"),
        "км": ("километр", "километра", "километров"),
        "km": ("километр", "километра", "километров"),
        "кг": ("килограмм", "килограмма", "килограммов"),
        "kg": ("килограмм", "килограмма", "килограммов"),
        "сек.": ("секунда", "секунды", "секунд"),
        "s": ("секунда", "секунды", "секунд"),
    }

    def say_unit(match: re.Match) -> str:
        quantity, unit = match.groups()
        noun = units[unit]
        if language == "ru" and unit in russian_units:
            if quantity.isdecimal() and len(quantity) < 7:
                noun = _russian_plural(int(quantity), russian_units[unit])
            elif re.search(r"[.,]", quantity):
                noun = russian_units[unit][1]
        return f"{quantity} {noun}"

    text = re.sub(
        r"([0-9]+(?:[.,][0-9]+)?)\s*(%|[$₸₽]|(?:s|км|km|кг|kg)\b|сек\.(?=\s|$))", say_unit, text
    )
    division = {"en": "divided by", "ru": "делить на", "kk": "бөлу"}[language]
    operators = dict(
        zip(
            "×*=+−-/÷",
            (words[13], words[13], words[14], words[1], words[0], words[0], division, division),
        )
    )
    text = re.sub(
        r"(?<=[0-9])\s*([×*=+−/÷])\s*(?=[0-9])|(?<=[0-9])\s+(-)\s+(?=[0-9])",
        lambda m: f" {operators[m[1] or m[2]]} ",
        text,
    )

    def say_number(match: re.Match) -> str:
        sign, whole, separator, fraction = match.groups()
        label = _integer(whole, language)
        if fraction:
            label += f" {words[2 if separator == '.' else 3]} " + " ".join(
                DIGITS[language][int(digit)] for digit in fraction
            )
        return f"{words[0 if sign in '-−' else 1]} {label}" if sign else label

    return re.sub(r"(?<!\w)([+−-]?)([0-9]+)(?:([.,])([0-9]+))?(?!\w)", say_number, text)
