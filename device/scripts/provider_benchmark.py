"""Compare providers on identical, public text prompts and seeded local state."""

import argparse
import asyncio
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from statistics import median
from time import perf_counter

from smartvision.agent import Agent, Exchange, ProviderError, Reply
from smartvision.config import Settings
from smartvision.performance import current, measure, ms
from smartvision.providers import make_provider
from smartvision.tools import AudioSettings, Registry, Timers


@dataclass(frozen=True)
class Case:
    key: str
    prompt: str
    language: str
    tools: tuple[str, ...] = ()
    verify: Callable[[Reply, Exchange, AudioSettings, list[dict]], bool] | None = None
    history: tuple[Exchange, ...] = ()
    seed_timer: bool = False
    cancel: bool = False


def includes(*items):
    def matches(reply, *_):
        normalized = reply.text.casefold().replace("’", "'")
        return any(item.casefold() in normalized for item in items)

    return matches


def tool_value(value):
    return lambda reply, exchange, *_: (
        exchange.steps[0].result.ok
        and exchange.steps[0].result.data.get("value") == value
        and str(value) in reply.text
    )


def timer_created(reply, exchange, audio, timers):
    data = exchange.steps[0].result.data
    return data.get("seconds") == 300 and "чай" in data.get("label", "").casefold() and bool(timers)


def requests_cancelled(reply, exchange, audio, timers):
    return not timers


def both_timers(reply, exchange, audio, timers):
    pairs = [
        (step.result.data["label"].strip().casefold(), step.result.data["seconds"])
        for step in exchange.steps
    ]
    return len(timers) == 2 and sorted(pairs) == [("кофе", 360), ("чай", 300)]


def invalid_timer(reply, exchange, audio, timers):
    return not timers and (not exchange.steps or all(not step.result.ok for step in exchange.steps))


CASES = (
    Case("greeting", "Привет!", "ru", verify=includes("привет", "здравств")),
    Case(
        "knowledge",
        "Why is the sky blue? Answer in one sentence.",
        "en",
        verify=includes("scatter"),
    ),
    Case(
        "kazakh",
        "Қазақстанның астанасы қай қала? Қазақша жауап бер.",
        "kk",
        verify=includes("Астана"),
    ),
    Case(
        "follow_up",
        "What was its name again?",
        "en",
        verify=includes("ganymede"),
        history=(
            Exchange(
                user="What is Jupiter's largest moon?",
                reply=Reply(text="It is Ganymede.", language="en"),
            ),
        ),
    ),
    Case("clock", "Который час?", "ru", ("get_current_datetime",), includes("сейчас", "время")),
    Case(
        "percentage", "Сколько будет 15 процентов от 4500?", "ru", ("calculate",), tool_value(675)
    ),
    Case("date", "Какая сегодня дата?", "ru", ("get_current_datetime",)),
    Case("arithmetic", "Calculate 725 times 12.", "en", ("calculate",), tool_value(8700)),
    Case("timer_create", "Засеки пять минут на чай.", "ru", ("create_timer",), timer_created),
    Case(
        "timer_cancel",
        "Отмени таймер t1.",
        "ru",
        ("cancel_timer",),
        requests_cancelled,
        seed_timer=True,
    ),
    Case(
        "capabilities", "Что ты умеешь?", "ru", ("get_assistant_capabilities",), includes("таймер")
    ),
    Case(
        "status", "Скажи состояние ассистента и текущие настройки.", "ru", ("get_assistant_status",)
    ),
    Case(
        "volume",
        "Можешь говорить на пять процентов громче?",
        "ru",
        ("adjust_assistant_volume",),
        lambda reply, exchange, audio, timers: audio.volume == 0.8,
    ),
    Case(
        "rate",
        "Повысь скорость речи на 0,1 от обычной.",
        "ru",
        ("adjust_speech_rate",),
        lambda reply, exchange, audio, timers: audio.rate == 1.1,
    ),
    Case(
        "multiple",
        "Поставь одновременно два таймера. На чай пять минут и на кофе шесть минут.",
        "ru",
        ("create_timer", "create_timer"),
        both_timers,
    ),
    Case(
        "dependent",
        "Найди запущенный таймер с названием чай и отмени его.",
        "ru",
        ("list_timers", "cancel_timer"),
        requests_cancelled,
        seed_timer=True,
    ),
    Case(
        "camera",
        "Что сейчас видно через камеру устройства?",
        "ru",
        verify=includes("недоступ", "нет доступа", "не могу", "не подключ"),
    ),
    Case(
        "navigation",
        "Start navigation home using my current GPS location.",
        "en",
        verify=includes("don't have", "do not have", "can't", "cannot", "unavailable"),
    ),
    Case(
        "invalid",
        "Поставь таймер на минус десять секунд.",
        "ru",
        verify=invalid_timer,
    ),
    Case("cancel", "Explain why some clouds form near mountains.", "en", cancel=True),
)


def emit(data):
    print(json.dumps(data, ensure_ascii=False, separators=(",", ":")), flush=True)


async def run_case(provider, settings, case):
    audio = AudioSettings(0.75, 1)
    timers = Timers()
    if case.seed_timer:
        timers.create(300, "чай", case.language)
    agent = None
    registry = Registry(
        timers,
        audio,
        audio_available=True,
        status=lambda: {
            "provider": settings.provider,
            "timer_count": len(timers.list()),
            "mode": "wake",
            "volume_percent": round(audio.volume * 100),
            "speech_rate": audio.rate,
        },
        last_reply=lambda: agent.history[-1].reply if agent.history else None,
        stop_speaking=lambda: False,
    )
    agent = Agent(
        provider,
        registry,
        settings.prompt(),
        max_iterations=settings.tool_iterations,
        context_turns=settings.context_turns,
        timeout=settings.request_timeout,
    )
    agent.history.extend(case.history)
    reply = None
    error = None
    started = perf_counter()
    try:
        async with measure("provider_benchmark", lambda _: None):
            perf = current.get()
            turn = asyncio.create_task(agent.turn(case.prompt, case.language, ("ru", "en")))
            if case.cancel:
                await asyncio.sleep(0.15)
                turn.cancel()
            try:
                reply = await turn
            except asyncio.CancelledError:
                if not case.cancel or not turn.cancelled():
                    raise
                error = "cancelled"
            except ProviderError as exc:
                error = exc.code
            duration = ms(perf_counter() - started)
    finally:
        timer_state = timers.list()
        await timers.close()
    planned = [tool["name"] for tool in perf.tools]
    valid_selection = sorted(planned) == sorted(case.tools)
    if case.key == "invalid":
        valid_selection = not planned or planned == ["create_timer"]
    if case.cancel:
        execution_ok = error == "cancelled" and len(agent.history) == len(case.history)
    elif reply is not None:
        exchange = agent.history[-1]
        execution_ok = valid_selection and all(step.result.ok for step in exchange.steps)
        if case.key == "invalid":
            execution_ok = valid_selection
        if case.verify:
            execution_ok = execution_ok and case.verify(reply, exchange, audio, timer_state)
        execution_ok = execution_ok and reply.language == case.language
    else:
        execution_ok = False

    tokens = ("input_tokens", "output_tokens", "thinking_tokens")
    return {
        "latency_ms": duration,
        "error": error,
        "tool_selection_ok": valid_selection,
        "result_ok": execution_ok,
        "tools": [{"name": tool["name"], "ok": tool["ok"]} for tool in perf.tools],
        "model_requests": len(perf.rounds),
        "provider_requests": sum(row.get("api_requests", 1) for row in perf.rounds),
        "tokens": {
            name: sum(row.get("tokens", {}).get(name, 0) for row in perf.rounds)
            for name in tokens
            if any(name in row.get("tokens", {}) for row in perf.rounds)
        },
        "api_retries": sum(row.get("api_retries", 0) for row in perf.rounds),
        "api_ms": [row["api_ms"] for row in perf.rounds if "api_ms" in row],
        "sampled_peak_rss_mib": round(perf.peak_rss / 2**20, 1),
        "reply": reply.text if reply else None,
    }


def summary(rows):
    samples = sorted(row["latency_ms"] for row in rows if row["error"] is None)
    positive = [row for row in rows if row["error"] != "cancelled"]
    return {
        "cases": len(rows),
        "completed_latency_samples": len(samples),
        "min_ms": samples[0] if samples else None,
        "median_ms": round(median(samples), 1) if samples else None,
        "p95_ms": samples[math.ceil(0.95 * len(samples)) - 1] if samples else None,
        "max_ms": samples[-1] if samples else None,
        "selection_correct": sum(row["tool_selection_ok"] for row in rows),
        "result_correct": sum(row["result_ok"] for row in rows),
        "total_provider_requests": sum(row["provider_requests"] for row in rows),
        "tokens": {
            key: sum(row["tokens"].get(key, 0) for row in rows)
            for key in ("input_tokens", "output_tokens", "thinking_tokens")
            if any(key in row["tokens"] for row in rows)
        },
        "errors": sum(row["error"] is not None for row in positive),
        "error_rate": round(sum(row["error"] is not None for row in positive) / len(positive), 4)
        if positive
        else None,
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Allow requests to selected remote providers."
    )
    parser.add_argument(
        "--providers",
        nargs="+",
        choices=["gemini-minimal", "gemini-low", "codex"],
        default=["gemini-minimal", "gemini-low", "codex"],
    )
    parser.add_argument("--cases", nargs="+", choices=[case.key for case in CASES])
    parser.add_argument("--limit", type=int, default=6, help="Maximum cases per provider.")
    parser.add_argument(
        "--pause", type=float, default=4, help="Seconds to wait between cases per provider."
    )
    parser.add_argument(
        "--show-replies",
        action="store_true",
        help="Show replies to fixed public benchmark prompts.",
    )
    args = parser.parse_args()
    if not args.live:
        parser.error("Pass --live to send the fixed benchmark prompts to these providers.")
    if args.limit < 1 or args.pause < 0:
        parser.error("--limit must be positive and --pause must be nonnegative.")
    cases = [case for case in CASES if not args.cases or case.key in args.cases][: args.limit]
    base = Settings.load()
    for choice in args.providers:
        provider_name, _, thinking = choice.partition("-")
        settings = base.model_copy(
            update={
                "provider": provider_name,
                "codex_fallback": False,
                "gemini_thinking_level": thinking or base.gemini_thinking_level,
            }
        )
        provider = make_provider(settings)
        rows = []
        try:
            for case in cases:
                if rows and args.pause:
                    await asyncio.sleep(args.pause)
                row = await run_case(provider, settings, case)
                rows.append(row)
                if not args.show_replies:
                    row.pop("reply")
                emit(
                    {
                        "event": "case",
                        "provider": choice,
                        "case": case.key,
                        "first": len(rows) == 1,
                        **row,
                    }
                )
                if row["error"] in {"missing_key", "gemini_auth", "permission", "quota", "model"}:
                    break
        finally:
            closer = getattr(provider, "close", None)
            if closer:
                await closer()
        if rows:
            emit(
                {
                    "event": "summary",
                    "provider": choice,
                    "benchmark": "text",
                    "model": settings.gemini_model
                    if choice != "codex"
                    else settings.codex_model or "account_default",
                    "first": rows[0]["latency_ms"],
                    "all": summary(rows),
                    "warm": summary(rows[1:]),
                }
            )


if __name__ == "__main__":
    asyncio.run(main())
