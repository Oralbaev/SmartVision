import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
from time import perf_counter, perf_counter_ns


def ms(seconds: float) -> float:
    return round(seconds * 1000, 1)


class Interaction:
    def __init__(self, mode: str, emit: Callable[[str], None]) -> None:
        self.started = perf_counter()
        self._emit = emit
        self._reported = False
        self.last_speech_at: float | None = None
        self.processing_started: float | None = None
        self.data: dict = {"mode": mode, "interaction_id": perf_counter_ns()}
        self.rounds: list[dict] = []
        self.tools: list[dict] = []
        self.peak_rss = 0

    async def sample_memory(self) -> None:
        try:
            import psutil
        except ImportError:
            return
        process = psutil.Process()
        while True:
            rss = 0
            for child in [process, *process.children(recursive=True)]:
                with suppress(psutil.Error):
                    rss += child.memory_info().rss
            self.peak_rss = max(self.peak_rss, rss)
            await asyncio.sleep(0.1)

    def report(self) -> None:
        fields = self.data | {
            "total_ms": ms(perf_counter() - self.started),
            "llm_requests": len(self.rounds),
            "provider_requests": sum(
                row.get("api_requests", 1) + row.get("fallback_from", {}).get("api_requests", 0)
                for row in self.rounds
            ),
        }
        if self.rounds:
            fields["llm"] = self.rounds
        if self.tools:
            fields["tools"] = self.tools
        if self.peak_rss:
            fields["sampled_peak_rss_mib"] = round(self.peak_rss / 2**20, 1)
        self._reported = True
        self._emit(f"Performance {json.dumps(fields, separators=(',', ':'), ensure_ascii=False)}")

    def report_late_cleanup(self, stats: dict) -> None:
        if self._reported:
            fields = {
                "interaction_id": self.data["interaction_id"],
                "background_cleanup_ms": stats["background_cleanup_ms"],
            }
            for name in ("process_ms", "shutdown_ms", "cleanup_error"):
                if name in stats:
                    fields[name] = stats[name]
            self._emit(f"PerformanceCleanup {json.dumps(fields, separators=(',', ':'))}")


current: ContextVar[Interaction | None] = ContextVar("smartvision_performance", default=None)


@asynccontextmanager
async def measure(mode: str, emit: Callable[[str], None] | None) -> AsyncIterator[None]:
    if emit is None:
        yield
        return
    interaction = Interaction(mode, emit)
    token = current.set(interaction)
    memory = asyncio.create_task(interaction.sample_memory())
    try:
        yield
    finally:
        memory.cancel()
        await asyncio.gather(memory, return_exceptions=True)
        current.reset(token)
        interaction.report()
