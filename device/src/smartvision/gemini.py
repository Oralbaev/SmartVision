"""Gemini Developer API adapter for the existing SmartVision agent."""

import asyncio
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from time import perf_counter

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from .agent import (
    AgentRequest,
    Argument,
    Decision,
    ProviderDecision,
    ProviderError,
    ToolCall,
    bounded_history,
)
from .config import Settings
from .performance import current, ms

REPLY_OPTION = "smartvision_reply"
LANGUAGE_OPTION = "smartvision_language"
LANGUAGES = ("ru", "en", "kk")
GEMINI_PROTOCOL = """Reply in the user's language. Prefix ordinary final text with [ru], [en],
or [kk] for Russian, English, or Kazakh. For an answer in another language omit the prefix.
Use native function calls for actions and current facts. On each call set smartvision_language
to the user's language when it is Russian, English or Kazakh. Set smartvision_reply to local
only when one tool's result fully satisfies the request as a brief standard reply. Use continue
for explanations, additional content, or multiple actions, including requests that need other
tools after the result. Never send a function call and a spoken answer together. When tool
results are returned, answer using the actual results or ask for clarification. If an
action is unavailable or fails, say so and do not repeatedly call it."""


@dataclass(frozen=True)
class ToolRound:
    model_content: types.Content
    call_ids: tuple[str, ...]


def declaration(tool: dict) -> types.FunctionDeclaration:
    original = tool["arguments"]
    properties = {
        name: {key: value for key, value in prop.items() if key not in {"title", "default"}}
        for name, prop in original.get("properties", {}).items()
    }
    properties.update(
        {
            REPLY_OPTION: {"type": "string", "enum": ["local", "continue"]},
            LANGUAGE_OPTION: {"type": "string", "enum": list(LANGUAGES)},
        }
    )
    return types.FunctionDeclaration(
        name=tool["name"],
        description=tool["description"],
        parameters_json_schema={
            "type": "object",
            "properties": properties,
            "required": [*original.get("required", []), REPLY_OPTION, LANGUAGE_OPTION],
            "additionalProperties": False,
        },
    )


def text_content(role: str, text: str) -> types.Content:
    return types.Content(role=role, parts=[types.Part(text=text)])


def contents_for(request: AgentRequest, context_bytes: int, rounds: tuple[ToolRound, ...]):
    contents = []
    history = bounded_history(request.history, context_bytes)
    for exchange in history:
        contents.append(text_content("user", exchange["u"]))
        parts = [types.Part(text=exchange["a"])]
        if "results" in exchange:
            results = json.dumps(exchange["results"], ensure_ascii=False, separators=(",", ":"))
            parts.append(types.Part(text=f"Prior verified local tool results: {results}"))
        contents.append(types.Content(role="model", parts=parts))
    contents.append(text_content("user", request.user))
    results = {step.call.id: step.result for step in request.steps}
    for tool_round in rounds:
        model_calls = [
            part.function_call
            for part in tool_round.model_content.parts or ()
            if part.function_call is not None
        ]
        responses = []
        for model_call, call_id in zip(model_calls, tool_round.call_ids, strict=True):
            result = results[call_id]
            outcome = (
                {"ok": True, "result": result.data}
                if result.ok
                else {"ok": False, "error": result.error}
            )
            responses.append(
                types.Part(
                    function_response=types.FunctionResponse(
                        name=model_call.name, id=model_call.id, response=outcome
                    )
                )
            )
        contents.extend([tool_round.model_content, types.Content(role="user", parts=responses)])
    return contents


@dataclass(frozen=True)
class Failure:
    error: ProviderError
    retry_after: float | None = None


def retry_after(exc: errors.APIError) -> float | None:
    response = exc.response
    headers = getattr(response, "headers", {})
    value = headers.get("Retry-After")
    if value:
        try:
            return max(0, float(value))
        except ValueError:
            try:
                stamp = parsedate_to_datetime(value)
                return max(0, (stamp - datetime.now(UTC)).total_seconds())
            except (TypeError, ValueError):
                pass
    details = exc.details
    if isinstance(details, dict):
        details = details.get("error", details)
        details = details.get("details", []) if isinstance(details, dict) else []
    for detail in details or ():
        if isinstance(detail, dict):
            delay = detail.get("retryDelay")
            if isinstance(delay, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?s", delay):
                return float(delay[:-1])
    return None


def api_failure(exc: errors.APIError) -> Failure:
    # Google's strings and exceptions can include request metadata. Never display them.
    status = exc.code
    hint = f"{exc.message} {exc.details}".casefold()
    if status == 401 or "api_key_invalid" in hint or "api key not valid" in hint:
        return Failure(
            ProviderError("gemini_auth", "Gemini rejected the API key. Check your local settings.")
        )
    if status == 403:
        return Failure(ProviderError("permission", "This project cannot use the Gemini API."))
    if status == 404:
        return Failure(ProviderError("model", "The selected Gemini model is unavailable."))
    if status == 429:
        daily = (
            re.search(r"""per[ _-]?day|daily|limit:\s*0\b|quota_?value['"]?:\s*['"]?0\b""", hint)
            is not None
        )
        return Failure(
            ProviderError(
                "quota" if daily else "rate_limit", "Gemini's project quota was reached."
            ),
            None if daily else retry_after(exc),
        )
    if status in {408, 425, 500, 502, 503, 504}:
        return Failure(
            ProviderError("unavailable", "Gemini is temporarily unavailable."),
            retry_after(exc) or 0.25,
        )
    if status == 400:
        return Failure(
            ProviderError("configuration", "Gemini rejected the model settings or request format.")
        )
    return Failure(ProviderError("provider", "Gemini could not complete the request."))


class GeminiProvider:
    def __init__(
        self, settings: Settings, client_factory: Callable[..., genai.Client] = genai.Client
    ) -> None:
        self.settings = settings
        self._client_factory = client_factory
        self._opening: asyncio.Task[genai.Client] | None = None
        self._closed = False

    def _open_client(self, key: str) -> genai.Client:
        try:
            return self._client_factory(
                vertexai=False,
                api_key=key,
                http_options=types.HttpOptions(
                    base_url="https://generativelanguage.googleapis.com/",
                    api_version="v1beta",
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        except Exception:  # noqa: BLE001 - Report only safe text from the SDK boundary.
            raise ProviderError(
                "configuration", "Could not initialize the Gemini client."
            ) from None

    async def _get_client(self) -> genai.Client:
        if self._closed:
            raise ProviderError("provider", "The Gemini connection is closed.")
        if self._opening is None:
            key = self.settings.gemini_api_key
            value = key.get_secret_value().strip() if key else ""
            if not value:
                raise ProviderError("missing_key", "Set GEMINI_API_KEY in the local .env file.")
            # TLS setup can block on Windows. Only network operations use the event loop.
            self._opening = asyncio.create_task(asyncio.to_thread(self._open_client, value))
        opening = self._opening
        try:
            return await asyncio.shield(opening)
        except ProviderError:
            if self._opening is opening:
                self._opening = None
            raise

    async def close(self) -> None:
        self._closed = True
        opening, self._opening = self._opening, None
        if opening is None:
            return
        try:
            client = await asyncio.shield(opening)
        except ProviderError:
            return
        try:
            try:
                await client.aio.aclose()
            finally:
                client.close()
        except Exception:  # noqa: BLE001 - SDK cleanup errors can carry connection details.
            raise ProviderError("provider", "Could not close the Gemini client.") from None

    async def _generate(self, contents, config, stats):
        queued = perf_counter()
        deadline = queued + self.settings.gemini_timeout_seconds
        started = None
        try:
            async with asyncio.timeout(self.settings.gemini_timeout_seconds):
                client = await self._get_client()
                started = perf_counter()
                stats["client_wait_ms"] = ms(started - queued)
                for attempt in range(2):
                    stats["api_requests"] += 1
                    try:
                        response = await client.aio.models.generate_content(
                            model=self.settings.gemini_model, contents=contents, config=config
                        )
                        stats["response_complete_ms"] = ms(perf_counter() - started)
                        return response
                    except errors.APIError as exc:
                        failure = api_failure(exc)
                    except httpx2.TimeoutException:
                        failure = Failure(
                            ProviderError("timeout", "Gemini did not answer in time.")
                        )
                    except (httpx2.TransportError, OSError):
                        failure = Failure(
                            ProviderError("offline", "Could not connect to Gemini."), 0.25
                        )
                    except (ValidationError, ValueError, TypeError):
                        failure = Failure(
                            ProviderError("invalid_reply", "Gemini returned an invalid response.")
                        )
                    except Exception:  # noqa: BLE001 - Do not expose unexpected SDK error data.
                        failure = Failure(
                            ProviderError("provider", "Gemini could not complete the request.")
                        )
                    if failure.error.code in {"rate_limit", "quota"}:
                        stats["rate_limit_failures"] = stats.get("rate_limit_failures", 0) + 1
                    delay = failure.retry_after
                    if (
                        attempt
                        or delay is None
                        or not math.isfinite(delay)
                        or perf_counter() + delay + self.settings.gemini_retry_min_budget
                        >= deadline
                    ):
                        raise failure.error from None
                    stats["api_retries"] += 1
                    stats["retry_reason"] = failure.error.code
                    await asyncio.sleep(delay)
        except TimeoutError:
            stats["request_timeout"] = True
            raise ProviderError("timeout", "Gemini did not answer in time.") from None
        finally:
            if started is not None:
                stats["api_ms"] = ms(perf_counter() - started)

    async def decide(self, request: AgentRequest) -> Decision | ProviderDecision:
        perf = current.get()
        stats = perf.rounds[-1] if perf and perf.rounds else {}
        stats.update(provider="gemini", api_retries=0, api_requests=0)
        start = perf_counter()
        rounds = request.continuation or ()
        contents = contents_for(request, self.settings.context_bytes, rounds)
        tools = (
            [types.Tool(function_declarations=[declaration(tool) for tool in request.tools])]
            if request.tools
            else None
        )
        level = self.settings.gemini_thinking_level
        config = types.GenerateContentConfig(
            system_instruction=f"{request.instructions}\n\n{GEMINI_PROTOCOL}",
            max_output_tokens=self.settings.gemini_max_output_tokens,
            candidate_count=1,
            thinking_config=(
                types.ThinkingConfig(thinking_level=level.upper(), include_thoughts=False)
                if level != "default"
                else None
            ),
            tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="AUTO")
            )
            if tools
            else None,
        )
        stats["request_prepare_ms"] = ms(perf_counter() - start)
        response = await self._generate(contents, config, stats)
        if not isinstance(response, types.GenerateContentResponse):
            raise ProviderError("invalid_reply", "Gemini returned an invalid response.")
        if usage := response.usage_metadata:
            stats["tokens"] = {
                key: value
                for key, value in {
                    "input_tokens": usage.prompt_token_count,
                    "output_tokens": usage.candidates_token_count,
                    "thinking_tokens": usage.thoughts_token_count,
                    "total_tokens": usage.total_token_count,
                }.items()
                if value is not None
            }
        start = perf_counter()
        result = parse_response(response, request, rounds)
        stats["response_parse_ms"] = ms(perf_counter() - start)
        if isinstance(result, ProviderDecision):
            stats["function_selection_ms"] = stats["response_complete_ms"]
            stats["function_calls"] = len(result.decision.calls)
        return result


def parse_response(response, request: AgentRequest, rounds: tuple[ToolRound, ...]):
    if response.prompt_feedback and response.prompt_feedback.block_reason not in {
        None,
        types.BlockedReason.BLOCKED_REASON_UNSPECIFIED,
    }:
        raise ProviderError("safety", "Gemini could not answer this request.")
    if not response.candidates:
        raise ProviderError("invalid_reply", "Gemini returned no answer.")
    candidate = response.candidates[0]
    if candidate.finish_reason in {
        types.FinishReason.SAFETY,
        types.FinishReason.BLOCKLIST,
        types.FinishReason.PROHIBITED_CONTENT,
        types.FinishReason.SPII,
        types.FinishReason.RECITATION,
        types.FinishReason.MODEL_ARMOR,
    }:
        raise ProviderError("safety", "Gemini could not answer this request.")
    if candidate.finish_reason != types.FinishReason.STOP or not candidate.content:
        raise ProviderError("invalid_reply", "Gemini returned an incomplete answer.")

    content = candidate.content
    parts = content.parts or []
    if any(part.executable_code or part.code_execution_result for part in parts):
        raise ProviderError("invalid_reply", "Gemini returned an unsupported output part.")
    native_calls = [part.function_call for part in parts if part.function_call is not None]
    try:
        if native_calls:
            if not request.tools or not 1 <= len(native_calls) <= 4 or content.role != "model":
                raise ValueError("Unexpected Gemini tool call batch.")
            calls = []
            local_reply = False
            language = request.language
            for index, native in enumerate(native_calls):
                args = dict(native.args or {})
                reply_option = args.pop(REPLY_OPTION, None)
                reply_language = args.pop(LANGUAGE_OPTION, None)
                if index == 0 and reply_language in LANGUAGES:
                    language = reply_language
                local_reply = len(native_calls) == 1 and reply_option == "local"
                calls.append(
                    ToolCall(
                        id=f"gemini_{len(rounds)}_{index}",
                        name=native.name,
                        arguments=[
                            Argument(name=name, value=value) for name, value in args.items()
                        ],
                    )
                )
            decision = Decision(
                kind="tools", text="{result}" if local_reply else "", calls=calls, language=language
            )
            turn = ToolRound(content, tuple(call.id for call in calls))
            return ProviderDecision(decision, (*rounds, turn))

        text = "".join(part.text or "" for part in parts if not part.thought).strip()
        language_prefix = re.match(r"^\[(ru|en|kk)\]\s*", text)
        language = request.language
        if language_prefix:
            language = language_prefix[1]
            text = text[language_prefix.end() :]
        return Decision(kind="final", text=text, language=language, calls=[])
    except (ValueError, TypeError):
        raise ProviderError(
            "invalid_reply", "Gemini returned an invalid answer or tool call."
        ) from None
