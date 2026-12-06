"""Spoken replies for validated, fully determined tool outcomes."""

from datetime import datetime

from .agent import ToolResult

PHRASES = {
    "ru": {
        "result": "Получается {value}.",
        "datetime": "Сейчас {time}, дата {date}.",
        "created": "Таймер{label} запущен на {seconds} сек.",
        "cancelled": "Таймер {id} отменён.",
        "empty_timers": "Активных таймеров нет.",
        "timer": "{label}, осталось {seconds} сек.",
        "timers": "Активные таймеры. {items}",
        "volume": "Громкость {percent} процентов.",
        "rate": "Скорость речи {rate} от обычной.",
        "no_repeat": "Предыдущего ответа пока нет.",
        "no_timer": "Такого активного таймера нет.",
        "stopped": "Озвучивание остановлено.",
        "already_quiet": "Сейчас ничего не озвучивается.",
        "capabilities": "Я могу {items}.",
        "status": "Режим {mode}. Активных таймеров {timers}.",
        "audio_status": " Громкость {percent} процентов, скорость речи {rate} от обычной.",
        "wake": "с голосовой активацией",
        "enter": "с запуском по клавише",
        "text": "текстовый",
        "conversation_cap": "отвечать на общие вопросы",
        "time_cap": "назвать время и дату",
        "calc_cap": "посчитать",
        "timer_cap": "управлять таймерами",
        "audio_cap": "настроить громкость и скорость речи",
        "repeat_cap": "повторить ответ",
        "status_cap": "сообщить текущие настройки",
    },
    "en": {
        "result": "The result is {value}.",
        "datetime": "It's {time}, on {date}.",
        "created": "Started timer{label} for {seconds} seconds.",
        "cancelled": "Timer {id} is cancelled.",
        "empty_timers": "There are no running timers.",
        "timer": "{label}, {seconds} seconds left.",
        "timers": "Running timers. {items}",
        "volume": "Volume is {percent} percent.",
        "rate": "Speaking rate is {rate} times normal.",
        "no_repeat": "There is no previous answer yet.",
        "no_timer": "That timer is no longer running.",
        "stopped": "Playback stopped.",
        "already_quiet": "Nothing is playing right now.",
        "capabilities": "I can {items}.",
        "status": "{mode} mode. Running timers {timers}.",
        "audio_status": " Volume is {percent} percent and speaking rate is {rate} times normal.",
        "wake": "Voice activation",
        "enter": "Keyboard activation",
        "text": "Text",
        "conversation_cap": "answer general questions",
        "time_cap": "tell the time and date",
        "calc_cap": "calculate",
        "timer_cap": "manage timers",
        "audio_cap": "adjust volume and speaking rate",
        "repeat_cap": "repeat an answer",
        "status_cap": "report current settings",
    },
    "kk": {
        "result": "Нәтиже {value}.",
        "datetime": "Қазір сағат {time}, бүгінгі күн {date}.",
        "created": "{seconds} секундқа таймер{label} қосылды.",
        "cancelled": "{id} таймері тоқтатылды.",
        "empty_timers": "Жұмыс істеп тұрған таймер жоқ.",
        "timer": "{label}, {seconds} секунд қалды.",
        "timers": "Жұмыс істеп тұрған таймерлер. {items}",
        "volume": "Дыбыс деңгейі {percent} пайыз.",
        "rate": "Сөйлеу жылдамдығы қалыптыдан {rate} есе.",
        "no_repeat": "Алдыңғы жауап жоқ.",
        "no_timer": "Мұндай таймер жұмыс істеп тұрған жоқ.",
        "stopped": "Ойнату тоқтатылды.",
        "already_quiet": "Қазір ештеңе ойнатылып жатқан жоқ.",
        "capabilities": "Мен мына әрекеттерді орындай аламын. {items}.",
        "status": "{mode} режимі. Таймер саны {timers}.",
        "audio_status": " Дыбыс деңгейі {percent} пайыз, сөйлеу жылдамдығы {rate} есе.",
        "wake": "Дауыспен іске қосу",
        "enter": "Пернемен іске қосу",
        "text": "Мәтіндік",
        "conversation_cap": "жалпы сұрақтарға жауап беру",
        "time_cap": "уақыт пен күнді айту",
        "calc_cap": "есептеу",
        "timer_cap": "таймерлерді басқару",
        "audio_cap": "дыбыс пен сөйлеу жылдамдығын реттеу",
        "repeat_cap": "жауапты қайталау",
        "status_cap": "ағымдағы баптауларды айту",
    },
}
PREFERENCE_RESULTS = {
    "ru": {
        "set_assistant_language": "Язык общения изменён.",
        "set_assistant_voice": "Голос изменён.",
        "set_response_style": "Стиль ответа изменён.",
        "reset_preferences": "Настройки сброшены.",
        "voice_unavailable": "Этот голос недоступен. Проверьте список установленных голосов.",
    },
    "kk": {
        "set_assistant_language": "Сөйлесу тілі өзгертілді.",
        "set_assistant_voice": "Дауыс өзгертілді.",
        "set_response_style": "Жауап беру мәнері өзгертілді.",
        "reset_preferences": "Баптаулар қалпына келтірілді.",
        "voice_unavailable": "Бұл дауыс қолжетімсіз. Орнатылған дауыстарды тексеріңіз.",
    },
    "en": {
        "set_assistant_language": "Conversation language updated.",
        "set_assistant_voice": "Voice updated.",
        "set_response_style": "Response style updated.",
        "reset_preferences": "Preferences reset.",
        "voice_unavailable": "That voice is unavailable. Check the installed voices.",
    },
}
CAPABILITIES = {
    "get_current_datetime": "time_cap",
    "calculate": "calc_cap",
    "create_timer": "timer_cap",
    "set_assistant_volume": "audio_cap",
    "repeat_last_response": "repeat_cap",
    "get_assistant_status": "status_cap",
}


def number(value: float) -> str:
    return str(value).removesuffix(".0")


def time_date(data: dict) -> dict:
    moment = datetime.fromisoformat(data["local_datetime"])
    return {"time": moment.strftime("%H:%M"), "date": moment.strftime("%d.%m.%Y")}


def spoken_result(result: ToolResult, language: str) -> str | None:
    phrases = PHRASES.get(language)
    if phrases is None:
        return None
    if not result.ok:
        if result.error == "voice_unavailable":
            return PREFERENCE_RESULTS[language]["voice_unavailable"]
        key = {"timer_not_found": "no_timer", "no_previous_response": "no_repeat"}.get(result.error)
        return phrases[key] if key else None
    data = result.data
    if result.name in PREFERENCE_RESULTS[language]:
        target = data.get("language") if result.name == "set_assistant_language" else language
        return PREFERENCE_RESULTS.get(target, PREFERENCE_RESULTS[language])[result.name]
    match result.name:
        case "calculate":
            return phrases["result"].format(value=number(data["value"]))
        case "get_current_datetime":
            return phrases["datetime"].format(**time_date(data))
        case "create_timer":
            label = f" {data['label']}" if data["label"] else ""
            return phrases["created"].format(label=label, seconds=number(data["seconds"]))
        case "cancel_timer":
            return phrases["cancelled"].format(id=data["timer_id"]) if data["cancelled"] else None
        case "list_timers":
            if not data["timers"]:
                return phrases["empty_timers"]
            items = " ".join(
                phrases["timer"].format(
                    label=timer["label"] or timer["timer_id"],
                    seconds=timer["seconds_remaining"],
                )
                for timer in data["timers"]
            )
            return phrases["timers"].format(items=items)
        case "set_assistant_volume" | "adjust_assistant_volume":
            return phrases["volume"].format(percent=number(round(data["percent"], 1)))
        case "set_speech_rate" | "adjust_speech_rate":
            return phrases["rate"].format(rate=number(data["multiplier"]))
        case "repeat_last_response":
            return data["text"]
        case "stop_speaking":
            return phrases["stopped" if data["interrupted"] else "already_quiet"]
        case "get_assistant_capabilities":
            names = {tool["name"] for tool in data["tools"]}
            labels = ["conversation_cap"] if data.get("conversation") else []
            labels.extend(label for name, label in CAPABILITIES.items() if name in names)
            items = ", ".join(phrases[label] for label in labels)
            return phrases["capabilities"].format(items=items) if items else None
        case "get_assistant_status":
            mode = data.get("mode")
            if mode not in {"wake", "enter", "text"} or "timer_count" not in data:
                return None
            text = phrases["status"].format(mode=phrases[mode], timers=data["timer_count"])
            if mode != "text":
                text += phrases["audio_status"].format(
                    percent=number(data["volume_percent"]),
                    rate=number(data["speech_rate"]),
                )
            return text
        case _:
            return None
