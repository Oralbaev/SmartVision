import asyncio
import json
import re
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from itertools import groupby
from time import perf_counter
from typing import Annotated, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .performance import current, ms

Scalar = str | int | float | bool | None
Identifier = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")]
MAX_USER_TEXT = 3000
MAX_REPLY_TEXT = 2000


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, frozen=True)


class Argument(Contract):
    name: Identifier
    value: Annotated[str, Field(max_length=300)] | int | float | bool | None


class ToolCall(Contract):
    id: Identifier
    name: Identifier
    arguments: list[Argument] = Field(max_length=8)


class ToolResult(Contract):
    call_id: str
    name: str
    ok: bool
    data: dict = Field(default_factory=dict)
    error: str | None = None


class Step(Contract):
    call: ToolCall
    result: ToolResult


class Decision(Contract):
    kind: Literal["final", "clarification", "tools"]
    text: str = Field(max_length=MAX_REPLY_TEXT)
    language: str = Field(pattern=r"^[a-z]{2,3}$")
    calls: list[ToolCall] = Field(max_length=4)

    @model_validator(mode="after")
    def matches_kind(self) -> "Decision":
        if any(
            ord(char) < 32 and char not in "\n\t" or 127 <= ord(char) < 160 for char in self.text
        ):
            raise ValueError("Reply contains control characters.")
        if self.kind == "tools":
            if not self.calls:
                raise ValueError("Tool decisions need calls.")
            if self.text and (len(self.calls) != 1 or not re.search(r"\{[a-z]+\}", self.text)):
                raise ValueError("A tool reply template needs one call and a result placeholder.")
        elif not self.text.strip() or self.calls:
            raise ValueError("A reply needs non-empty text and no calls.")
        return self


class Reply(Contract):
    text: str
    language: str
    clarification: bool = False


class Exchange(Contract):
    user: str
    reply: Reply
    steps: tuple[Step, ...] = ()


@dataclass(frozen=True)
class AgentRequest:
    instructions: str
    user: str
    language: str
    speech_languages: tuple[str, ...]
    history: tuple[Exchange, ...]
    steps: tuple[Step, ...]
    tools: tuple[dict, ...]
    continuation: object | None = None


@dataclass(frozen=True)
class ProviderDecision:
    decision: Decision
    continuation: object


def bounded_history(history: tuple[Exchange, ...], context_bytes: int) -> list[dict]:
    entries = []
    for exchange in reversed(history):
        entry = {"u": exchange.user, "a": exchange.reply.text}
        if exchange.steps:
            results = []
            for step in exchange.steps:
                result = step.result
                data = result.data if result.ok else result.error
                if result.ok and result.name == "get_assistant_capabilities":
                    data = [tool["name"] for tool in result.data["tools"]]
                results.append({result.name: data})
            entry["results"] = results
        size = len(json.dumps(entry, separators=(",", ":"), ensure_ascii=False).encode()) + 1
        if context_bytes < size:
            break
        context_bytes -= size
        entries.append(entry)
    return entries[::-1]


class ProviderError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class LlmProvider(Protocol):
    async def decide(self, request: AgentRequest) -> Decision | ProviderDecision: ...


class ToolExecutor(Protocol):
    def catalog(self) -> tuple[dict, ...]: ...
    async def execute(self, call: ToolCall, language: str) -> ToolResult: ...
    def parallel_read(self, call: ToolCall) -> bool: ...
    def render_reply(self, template: str, result: ToolResult, language: str) -> str | None: ...


class FakeLlmProvider:
    """Deterministic provider for testing complete turns without a network."""

    def __init__(self, *decisions: Decision) -> None:
        self.decisions = deque(decisions)
        self.requests: list[AgentRequest] = []

    async def decide(self, request: AgentRequest) -> Decision:
        self.requests.append(request)
        if not self.decisions:
            raise AssertionError("No fake decision was configured for this step.")
        return self.decisions.popleft()


class OfflineProvider:
    async def decide(self, request: AgentRequest) -> Decision:
        raise ProviderError("offline", "General AI conversation is unavailable in offline mode.")


class Agent:
    def __init__(
        self,
        provider: LlmProvider,
        tools: ToolExecutor,
        instructions: str,
        *,
        max_iterations: int,
        context_turns: int,
        timeout: float,
    ) -> None:
        self.provider = provider
        self.tools = tools
        self.instructions = instructions
        self.max_iterations = max_iterations
        self.timeout = timeout
        self.history: deque[Exchange] = deque(maxlen=context_turns)
        self._active = asyncio.Lock()

    def clear(self) -> None:
        self.history.clear()

    async def turn(
        self,
        user: str,
        language: str,
        speech_languages: tuple[str, ...] = (),
        on_phase: Callable[[Literal["thinking", "executing_tool"]], None] = lambda _: None,
        on_tool: Callable[[str, bool, float], None] = lambda *_: None,
    ) -> Reply:
        if not user.strip() or len(user) > MAX_USER_TEXT:
            raise ProviderError("input", "Enter between 1 and 3000 characters.")
        if self._active.locked():
            raise ProviderError("busy", "A conversation turn is already running.")
        async with self._active:
            steps: list[Step] = []
            interaction = uuid4().hex
            if perf := current.get():
                perf.data["tool_interaction"] = interaction
            try:
                async with asyncio.timeout(self.timeout):
                    return await self._run_turn(
                        user, language, speech_languages, on_phase, on_tool, steps
                    )
            except (TimeoutError, ProviderError) as exc:
                code = "timeout" if isinstance(exc, TimeoutError) else exc.code
                recoverable = code in {
                    "timeout",
                    "offline",
                    "unavailable",
                    "rate_limit",
                    "quota",
                    "invalid_reply",
                    "invalid_response",
                    "provider",
                }
                if recoverable and (reply := self._recover_reply(user, language, steps)):
                    if perf:
                        perf.data["local_confirmation"] = True
                        perf.data["response_failure"] = code
                    return reply
                if isinstance(exc, TimeoutError):
                    raise ProviderError("timeout", "The conversation turn timed out.") from exc
                raise

    def _recover_reply(self, user: str, language: str, steps: list[Step]) -> Reply | None:
        if not any(step.result.ok for step in steps):
            return None
        outcomes = []
        incomplete = False
        for step in steps:
            rendered = self.tools.render_reply("{result}", step.result, language)
            if rendered:
                outcomes.append(rendered)
            elif not step.result.ok and step.result.error not in {
                "duplicate_call_id",
                "duplicate_tool_call",
            }:
                incomplete = True
        if not outcomes:
            return None
        final_notice = {
            "ru": ("Полный ответ недоступен.", "Некоторые действия не выполнены."),
            "en": ("The full answer is unavailable.", "Some actions could not be completed."),
            "kk": ("Толық жауап қолжетімсіз.", "Кейбір әрекеттер орындалмады."),
        }.get(language, ("The full answer is unavailable.", "Some actions could not be completed."))
        reply = Reply(text=" ".join([*outcomes, final_notice[incomplete]]), language=language)
        self.history.append(Exchange(user=user, reply=reply, steps=tuple(steps)))
        return reply

    async def _run_turn(self, user, language, speech_languages, on_phase, on_tool, steps) -> Reply:
        ids: set[str] = set()
        read_signatures: set[tuple[str, str]] = set()
        write_signatures: set[tuple[str, str]] = set()
        history = tuple(self.history)
        tools = self.tools.catalog()
        known_tools = {tool["name"]: tool.get("arguments", {}) for tool in tools}
        perf = current.get()
        continuation = None
        for iteration in range(self.max_iterations + 1):
            allow_tools = iteration < self.max_iterations
            on_phase("thinking")
            round_stats: dict = {}
            if perf:
                perf.rounds.append(round_stats)
            started = perf_counter()
            try:
                response = await self.provider.decide(
                    AgentRequest(
                        self.instructions,
                        user,
                        language,
                        speech_languages,
                        history,
                        tuple(steps),
                        tools if allow_tools else (),
                        continuation,
                    )
                )
            finally:
                if perf:
                    round_stats["round_ms"] = ms(perf_counter() - started)
            if isinstance(response, ProviderDecision):
                decision, continuation = response.decision, response.continuation
            else:
                decision = response
            if decision.kind != "tools":
                if re.fullmatch(r"\s*\{(?:result|time|value|date)\}[.!?]?\s*", decision.text):
                    raise ProviderError(
                        "invalid_reply", "The model returned an unresolved tool template."
                    )
                reply = Reply(
                    text=decision.text.strip(),
                    language=decision.language,
                    clarification=decision.kind == "clarification",
                )
                successes = [step.result for step in steps if step.result.ok]
                if len(successes) == 1 and successes[0].name == "repeat_last_response":
                    repeated = successes[0].data
                    if len(steps) == 1:
                        reply = Reply(text=repeated["text"], language=repeated["language"])
                self.history.append(Exchange(user=user, reply=reply, steps=tuple(steps)))
                return reply
            if not allow_tools:
                break
            on_phase("executing_tool")
            if perf:
                perf.data.setdefault("tool_followup_rounds", 0)

            async def execute_call(call: ToolCall, language: str) -> Step:
                read_only = self.tools.parallel_read(call)
                signatures = read_signatures if read_only else write_signatures
                properties = known_tools.get(call.name, {}).get("properties", {})
                defaults = {
                    name: schema["default"]
                    for name, schema in properties.items()
                    if "default" in schema and all(arg.name != name for arg in call.arguments)
                }
                values = [*defaults.items(), *((arg.name, arg.value) for arg in call.arguments)]
                canonical = [
                    (name, int(value) if isinstance(value, float) and value.is_integer() else value)
                    for name, value in values
                ]
                signature = (call.name, json.dumps(sorted(canonical, key=lambda arg: arg[0])))
                error = None
                if call.id in ids:
                    error = "duplicate_call_id"
                elif signature in signatures:
                    error = "duplicate_tool_call"
                ids.add(call.id)
                signatures.add(signature)
                started = perf_counter()
                if error:
                    result = ToolResult(call_id=call.id, name=call.name, ok=False, error=error)
                else:
                    result = await self.tools.execute(call, language)
                    if not read_only and result.ok:
                        # A mutation can make previously read state obsolete.
                        read_signatures.clear()
                elapsed = ms(perf_counter() - started)
                name = call.name if call.name in known_tools else "unknown"
                if perf:
                    perf.tools.append({"name": name, "ms": elapsed, "ok": result.ok})
                try:
                    on_tool(name, result.ok, elapsed)
                except Exception:  # noqa: BLE001 - Presentation cannot invalidate executed actions.
                    if perf:
                        perf.data["tool_presentation_error"] = True
                return Step(call=call, result=result)

            for parallel, calls in groupby(decision.calls, self.tools.parallel_read):
                if parallel:
                    steps.extend(
                        await asyncio.gather(
                            *(execute_call(call, decision.language) for call in calls)
                        )
                    )
                else:
                    for call in calls:
                        steps.append(await execute_call(call, decision.language))

            if decision.text and len(steps) == 1:
                outcome = steps[0].result
                rendered = self.tools.render_reply(decision.text, outcome, decision.language)
                if rendered:
                    language = outcome.data.get("language", decision.language)
                    reply = Reply(text=rendered, language=language)
                    self.history.append(Exchange(user=user, reply=reply, steps=tuple(steps)))
                    return reply
            if perf and iteration + 1 <= self.max_iterations:
                perf.data["tool_followup_rounds"] = perf.data.get("tool_followup_rounds", 0) + 1
        raise ProviderError("iteration_limit", "The assistant reached its tool limit.")
