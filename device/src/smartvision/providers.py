import asyncio
from dataclasses import replace

from .agent import (
    AgentRequest,
    Decision,
    LlmProvider,
    OfflineProvider,
    ProviderDecision,
    ProviderError,
)
from .codex import CodexCliProvider
from .config import Settings
from .gemini import GeminiProvider
from .performance import current

CODEX_CONTINUATION = object()
FALLBACK_ERRORS = frozenset({"offline", "unavailable", "timeout", "rate_limit", "quota", "model"})


class CodexFallback:
    """Opt-in provider switch before any local tool has run in the current turn."""

    def __init__(self, primary: GeminiProvider, fallback: CodexCliProvider) -> None:
        self.primary = primary
        self.fallback = fallback

    async def decide(self, request: AgentRequest) -> Decision | ProviderDecision:
        if request.continuation is not CODEX_CONTINUATION:
            try:
                return await self.primary.decide(request)
            except ProviderError as exc:
                if (
                    request.steps
                    or request.continuation is not None
                    or exc.code not in FALLBACK_ERRORS
                ):
                    raise
                perf = current.get()
                if perf and perf.rounds:
                    stats = perf.rounds[-1]
                    previous = stats.copy()
                    stats.clear()
                    stats["fallback_from"] = previous | {"error": exc.code}
        decision = await self.fallback.decide(replace(request, continuation=None))
        if decision.kind == "tools":
            return ProviderDecision(decision, CODEX_CONTINUATION)
        return decision

    async def close(self) -> None:
        await asyncio.gather(self.primary.close(), self.fallback.close())


def make_provider(settings: Settings) -> LlmProvider:
    if settings.provider == "offline":
        return OfflineProvider()
    if settings.provider == "codex":
        return CodexCliProvider(settings)
    primary = GeminiProvider(settings)
    return (
        CodexFallback(primary, CodexCliProvider(settings)) if settings.codex_fallback else primary
    )
