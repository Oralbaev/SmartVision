import ast
import asyncio
import math
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import Field, ValidationError
from tzlocal import get_localzone

from .agent import Contract, Reply, ToolCall, ToolResult
from .tool_replies import spoken_result, time_date

MAX_TIMERS = 16
MAX_NUMBER = 1e100
OPERATIONS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
NUMBER = r"(?<![\w.])(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"


class ToolFailure(Exception):
    pass


def calculate(expression: str) -> int | float:
    if not expression.strip() or len(expression) > 160:
        raise ToolFailure("invalid_expression")
    source = expression.strip().translate(str.maketrans({"×": "*", "÷": "/", "−": "-", "^": "**"}))
    source = re.sub(rf"({NUMBER})\s*%\s*of\s+", r"(\1/100)*", source, flags=re.IGNORECASE)
    source = re.sub(rf"({NUMBER})\s*%", r"(\1/100)", source)

    def evaluate(node: ast.AST) -> int | float:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = node.value
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand)
            if isinstance(node.op, ast.USub):
                value = -value
        elif isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 10:
                raise ToolFailure("number_out_of_range")
            value = OPERATIONS[type(node.op)](left, right)
        else:
            raise ToolFailure("invalid_expression")
        if type(value) not in (int, float) or abs(value) > MAX_NUMBER or not math.isfinite(value):
            raise ToolFailure("number_out_of_range")
        return value

    try:
        return evaluate(ast.parse(source, mode="eval").body)
    except ZeroDivisionError as exc:
        raise ToolFailure("division_by_zero") from exc
    except (SyntaxError, ValueError, RecursionError, OverflowError) as exc:
        raise ToolFailure("invalid_expression") from exc


@dataclass(frozen=True)
class Timer:
    id: str
    label: str
    language: str
    due_at: float


class Timers:
    def __init__(self) -> None:
        self._active: dict[str, tuple[Timer, asyncio.Task]] = {}
        self._serial = 0
        self.finished: asyncio.Queue[Timer] = asyncio.Queue(maxsize=MAX_TIMERS)

    def create(self, seconds: float, label: str, language: str) -> dict:
        if len(self._active) >= MAX_TIMERS:
            raise ToolFailure("timer_limit")
        self._serial += 1
        timer = Timer(
            f"t{self._serial}",
            label.strip(),
            language,
            (asyncio.get_running_loop().time() + seconds),
        )
        self._active[timer.id] = timer, asyncio.create_task(self._wait(timer))
        return {"timer_id": timer.id, "seconds": seconds, "label": timer.label}

    async def _wait(self, timer: Timer) -> None:
        try:
            await asyncio.sleep(max(0, timer.due_at - asyncio.get_running_loop().time()))
            await self.finished.put(timer)
        finally:
            self._active.pop(timer.id, None)

    def list(self) -> list[dict]:
        now = asyncio.get_running_loop().time()
        return [
            {
                "timer_id": timer.id,
                "label": timer.label,
                "seconds_remaining": max(0, math.ceil(timer.due_at - now)),
            }
            for timer, _ in self._active.values()
            if timer.due_at > now
        ]

    def cancel(self, timer_id: str) -> dict:
        entry = self._active.get(timer_id)
        if entry is None or entry[0].due_at <= asyncio.get_running_loop().time():
            raise ToolFailure("timer_not_found")
        self._active.pop(timer_id)
        entry[1].cancel()
        return {"timer_id": timer_id, "cancelled": True}

    async def close(self) -> None:
        tasks = [task for _, task in self._active.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._active.clear()


@dataclass
class AudioSettings:
    volume: float
    rate: float

    def set_volume(self, percent: float) -> dict:
        self.volume = round(percent / 100, 3)
        return {"percent": self.volume * 100}

    def adjust_volume(self, delta: float) -> dict:
        return self.set_volume(min(100, max(0, self.volume * 100 + delta)))

    def set_rate(self, multiplier: float) -> dict:
        self.rate = round(multiplier, 3)
        return {"multiplier": self.rate}

    def adjust_rate(self, delta: float) -> dict:
        return self.set_rate(min(2, max(0.5, self.rate + delta)))


class LanguageSelection(Contract):
    language: Literal["auto", "ru", "kk", "en"]


class VoiceSelection(Contract):
    language: Literal["ru", "kk", "en"]
    voice: str = Field(pattern=r"^[a-zA-Z0-9_:-]{1,70}$")


class StyleSelection(Contract):
    style: Literal["short", "balanced", "detailed"]


class NoArguments(Contract):
    pass


class Calculation(Contract):
    expression: str = Field(min_length=1, max_length=160)


class TimerInput(Contract):
    seconds: float = Field(ge=1, le=86400)
    label: str = Field(default="", max_length=60, pattern=r"^[^\p{Cc}]*$")


class TimerId(Contract):
    timer_id: str = Field(pattern=r"^t[1-9][0-9]{0,19}$")


class Volume(Contract):
    percent: float = Field(ge=0, le=100)


class VolumeDelta(Contract):
    delta_percent: float = Field(ge=-100, le=100)


class Rate(Contract):
    multiplier: float = Field(ge=0.5, le=2)


class RateDelta(Contract):
    delta: float = Field(ge=-1.5, le=1.5)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    arguments: type[Contract]
    handler: Callable[[Contract, str], dict]
    requires_audio: bool = False


def local_datetime() -> dict:
    zone = get_localzone()
    now = datetime.now(zone)
    return {"local_datetime": now.isoformat(timespec="seconds"), "timezone": str(zone)}


class Registry:
    def __init__(
        self,
        timers: Timers,
        audio: AudioSettings,
        *,
        audio_available: bool,
        status: Callable[[], dict],
        last_reply: Callable[[], Reply | None],
        stop_speaking: Callable[[], bool],
        preference_tools: tuple[Tool, ...] = (),
        save_audio_preference: Callable[[str, float], None] = lambda *_: None,
    ) -> None:
        self.audio_available = audio_available

        def repeat() -> dict:
            reply = last_reply()
            if reply is None:
                raise ToolFailure("no_previous_response")
            return {"text": reply.text, "language": reply.language}

        def audio_setting(key: str, action, value: float) -> dict:
            previous = audio.volume, audio.rate
            data = action(value)
            try:
                save_audio_preference(key, audio.volume if key == "volume" else audio.rate)
            except (OSError, ValueError):
                audio.volume, audio.rate = previous
                raise
            return data

        tools = [
            Tool(
                "get_current_datetime",
                "Read local date, time and timezone.",
                NoArguments,
                lambda _a, _lang: local_datetime(),
            ),
            Tool(
                "calculate",
                "Safely calculate arithmetic. Use e.g. 15% of 4500.",
                Calculation,
                lambda a, _lang: {"value": calculate(a.expression)},
            ),
            Tool(
                "create_timer",
                "Start a timer in seconds. Optional short label.",
                TimerInput,
                lambda a, lang: timers.create(a.seconds, a.label, lang),
            ),
            Tool(
                "list_timers",
                "List running timers with IDs and remaining seconds.",
                NoArguments,
                lambda _a, _lang: {"timers": timers.list()},
            ),
            Tool(
                "cancel_timer",
                "Cancel a running timer by ID. List timers if needed.",
                TimerId,
                lambda a, _lang: timers.cancel(a.timer_id),
            ),
            Tool(
                "set_assistant_volume",
                "Set SmartVision-only volume in percent.",
                Volume,
                lambda a, _lang: audio_setting("volume", audio.set_volume, a.percent),
                True,
            ),
            Tool(
                "adjust_assistant_volume",
                "Change volume by signed percentage points.",
                VolumeDelta,
                lambda a, _lang: audio_setting("volume", audio.adjust_volume, a.delta_percent),
                True,
            ),
            Tool(
                "set_speech_rate",
                "Set speaking speed multiplier, 1 is normal.",
                Rate,
                lambda a, _lang: audio_setting("speech_rate", audio.set_rate, a.multiplier),
                True,
            ),
            Tool(
                "adjust_speech_rate",
                "Change the speaking speed multiplier by a signed delta.",
                RateDelta,
                lambda a, _lang: audio_setting("speech_rate", audio.adjust_rate, a.delta),
                True,
            ),
            Tool(
                "repeat_last_response",
                "Retrieve the previous answer for exact repetition.",
                NoArguments,
                lambda _a, _lang: repeat(),
            ),
            Tool(
                "stop_speaking",
                "Stop active assistant playback if any.",
                NoArguments,
                lambda _a, _lang: {"interrupted": stop_speaking()},
                True,
            ),
            Tool(
                "get_assistant_capabilities",
                "List currently available SmartVision tools.",
                NoArguments,
                lambda _a, _lang: {
                    "conversation": status().get("provider") in {"codex", "gemini"},
                    "tools": [
                        {"name": t.name, "description": t.description}
                        for t in self.tools.values()
                        if self.available(t)
                    ],
                },
            ),
            Tool(
                "get_assistant_status",
                "Read actual runtime and audio settings.",
                NoArguments,
                lambda _a, _lang: status(),
            ),
        ]
        tools.extend(preference_tools)
        self.tools = {tool.name: tool for tool in tools}
        if len(self.tools) != len(tools):
            raise ValueError("Tool names must be unique.")

    def available(self, tool: Tool) -> bool:
        return not tool.requires_audio or self.audio_available

    def parallel_read(self, call: ToolCall) -> bool:
        return call.name in {
            "calculate",
            "get_current_datetime",
            "list_timers",
            "get_assistant_capabilities",
            "get_assistant_status",
            "get_available_voices",
            "repeat_last_response",
        }

    def render_reply(self, template: str, result: ToolResult, language: str) -> str | None:
        if template.strip() == "{result}":
            return spoken_result(result, language)
        if not result.ok:
            return None
        values = {}
        if result.name == "calculate":
            number = result.data.get("value")
            if type(number) in (int, float):
                values["value"] = str(number).removesuffix(".0")
        elif result.name == "get_current_datetime":
            values = time_date(result.data)

        slots = re.findall(r"\{([a-z]+)\}", template)
        literal = re.sub(r"\{[a-z]+\}", "", template)
        if (
            not slots
            or any(slot not in values for slot in slots)
            or "{" in literal
            or "}" in literal
        ):
            return None
        return re.sub(r"\{([a-z]+)\}", lambda match: values[match[1]], template).strip()

    def catalog(self) -> tuple[dict, ...]:
        return tuple(
            {
                "name": tool.name,
                "description": tool.description,
                "arguments": tool.arguments.model_json_schema(),
            }
            for tool in self.tools.values()
            if self.available(tool)
        )

    async def execute(self, call: ToolCall, language: str) -> ToolResult:
        data: dict = {}
        error = None
        tool = self.tools.get(call.name)
        if tool is None:
            error = "unknown_tool"
        elif not self.available(tool):
            error = "tool_unavailable"
        else:
            arguments = {arg.name: arg.value for arg in call.arguments}
            try:
                if len(arguments) != len(call.arguments):
                    raise ToolFailure("duplicate_argument")
                validated = tool.arguments.model_validate(arguments)
                data = tool.handler(validated, language)
            except ValidationError:
                error = "invalid_arguments"
            except ToolFailure as exc:
                error = str(exc)
            except (OSError, RuntimeError, ValueError):
                error = "tool_failed"
        return ToolResult(call_id=call.id, name=call.name, ok=error is None, data=data, error=error)


def local_call(name: str, **arguments: str | float) -> ToolCall:
    return ToolCall.model_validate(
        {
            "id": "local",
            "name": name,
            "arguments": [{"name": key, "value": value} for key, value in arguments.items()],
        }
    )
