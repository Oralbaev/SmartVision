"""Optional terminal presentation for SmartVision runtime events."""

import json
import math
import os
import sys
from importlib.metadata import PackageNotFoundError, version
from typing import TextIO

from .config import Settings

STATE_LABELS = {
    "initializing": "Initializing",
    "idle": "Ready",
    "waiting": "Waiting for SmartVision",
    "activated": "Activated",
    "listening": "Listening",
    "transcribing": "Transcribing",
    "thinking": "Processing",
    "executing_tool": "Executing tool",
    "speaking": "Speaking",
    "synthesizing": "Preparing speech",
    "awaiting_follow_up": "Waiting for follow-up",
    "cancelled": "Cancelled",
    "error": "Error",
    "shutting_down": "Shutting down",
    "stopped": "Shut down",
}
STATE_STYLES = {
    "listening": "bold bright_cyan",
    "transcribing": "bold cyan",
    "speaking": "bold green",
    "thinking": "bold yellow",
    "executing_tool": "bold yellow",
    "error": "bold red",
}


def application_version() -> str:
    try:
        return version("smartvision-device")
    except PackageNotFoundError:
        return "development"


def printable(text: str) -> str:
    return "".join(char if char in "\n\t" or char.isprintable() else " " for char in text)


def performance_line(data: dict) -> str:
    recording = (data.get("recordings") or [{}])[-1]
    parts = []
    stt = data.get("stt") or {}
    rounds = data.get("llm", [])
    llm_name = next(
        (item.get("provider") for item in reversed(rounds) if item.get("provider")), "LLM"
    )
    labels = (
        ("Endpoint", recording.get("endpoint_ms")),
        (f"STT {stt.get('provider', '')}".strip(), data.get("stt_ms", data.get("wake_stt_ms"))),
        (llm_name, data.get("agent_ms")),
        ("Tools", sum(item["ms"] for item in data.get("tools", ())) if data.get("tools") else None),
        ("TTS", data.get("tts_ms")),
        ("First audio est.", data.get("first_audible_reply_ms")),
        ("Total", data.get("total_ms")),
    )
    for label, value in labels:
        if isinstance(value, (int, float)) and math.isfinite(value):
            parts.append(f"{label} {value:.0f} ms")
    count = data.get("llm_requests")
    if count:
        parts.append(f"{count} LLM request{'s' if count != 1 else ''}")
    if memory := data.get("sampled_peak_rss_mib"):
        parts.append(f"RAM {memory:.0f} MiB")
    return "  |  ".join(parts)


class Terminal:
    def __init__(
        self,
        settings: Settings,
        *,
        metrics: bool = False,
        verbose: bool = False,
        stream: TextIO | None = None,
        interactive: bool | None = None,
    ) -> None:
        self.settings = settings
        self.stream = stream if stream is not None else sys.stdout
        self.mode = settings.ui_mode
        supported = self.stream.isatty() if interactive is None else interactive
        if self.mode == "pretty" and (not supported or os.environ.get("TERM") == "dumb"):
            self.mode = "plain"
        self.verbose = (verbose or self.mode == "verbose") and settings.ui_show_transcripts
        self.raw_metrics = metrics
        self.state = "initializing"
        self.partial_text = ""
        self.input_text = ""
        self.signal = 0.0
        self._components = {}
        self.console = None
        self.live = None
        if self.mode == "pretty":
            try:
                from rich.console import Console

                self.console = Console(file=self.stream, no_color="NO_COLOR" in os.environ)
            except Exception:  # noqa: BLE001 - Presentation failures must not stop the assistant.
                self.mode = "plain"

    @property
    def wants_metrics(self) -> bool:
        return self.raw_metrics or (
            self.settings.ui_show_metrics and self.mode in {"json", "pretty", "verbose", "headless"}
        )

    @property
    def meter_enabled(self) -> bool:
        return self.mode == "pretty" and self.settings.ui_show_waveform

    def _plain(self, text: str) -> None:
        encoding = self.stream.encoding or "utf-8"
        safe = text.encode(encoding, "backslashreplace").decode(encoding)
        try:
            print(safe, file=self.stream, flush=True)
        except (OSError, ValueError):
            pass

    def _rich(self, content) -> None:
        try:
            self.console.print(content)
        except Exception:  # noqa: BLE001 - Fall back after any terminal rendering failure.
            self.stop()
            self.mode = "plain"
            self._plain(str(content))

    def event(self, kind: str, **fields) -> None:
        if self.mode == "json":
            self._plain(
                json.dumps({"event": kind, **fields}, ensure_ascii=True, separators=(",", ":"))
            )

    def emit(self, line: str) -> None:
        if line.startswith(("Performance ", "PerformanceCleanup ")):
            header, _, payload = line.partition(" ")
            data = json.loads(payload)
            if self.mode == "json":
                self.event("performance" if header == "Performance" else "cleanup", **data)
                return
            if self.mode == "pretty" and header == "Performance":
                if (
                    not self.raw_metrics
                    and data.get("mode") == "wake"
                    and not (data.get("wake_detected_ms") or data.get("llm_requests"))
                ):
                    return
                line = line if self.raw_metrics else performance_line(data)
            elif not self.raw_metrics and self.mode in {"verbose", "headless"}:
                line = performance_line(data)
            elif not self.raw_metrics:
                return
        line = printable(line)
        if not self.settings.ui_show_transcripts and line.startswith(
            ("Wake transcript", "Whisper language")
        ):
            return
        if self.mode == "json":
            self.event("message", text=line)
        elif self.mode == "pretty":
            from rich.text import Text

            if line:
                self._rich(Text(line, style="dim" if line.startswith("Performance") else None))
        elif line:
            self._plain(line)

    def message(self, role: str, text: str, *, language: str | None = None) -> None:
        if not self.settings.ui_show_transcripts or self.mode == "headless":
            return
        text = printable(text)
        if self.mode == "json":
            self.event(role, text=text, **({"language": language} if language else {}))
        elif self.mode == "pretty":
            from rich.text import Text

            label, color = ("You", "bright_cyan") if role == "user" else ("SmartVision", "green")
            badge = f" [{language.upper()}]" if language else ""
            out = Text(f"{label}{badge}  ", style=f"bold {color}")
            out.append(text)
            self._rich(out)
        elif role == "assistant":
            self._plain(text)

    def speech_route(self, provider: str, voice: str, language: str, fallback: bool) -> None:
        self.event("tts", provider=provider, voice=voice, language=language, fallback=fallback)
        if self.mode in {"pretty", "verbose"}:
            suffix = " · local fallback" if fallback else ""
            self.emit(f"[{language.upper()}] {provider} · {voice}{suffix}")

    def tool(self, name: str, succeeded: bool, duration_ms: float) -> None:
        status = "completed" if succeeded else "failed"
        if self.mode == "json":
            self.event("tool", name=name, status=status, duration_ms=duration_ms)
        elif self.mode == "pretty":
            from rich.text import Text

            line = Text(f"Tool {name}  ·  ", style="dim")
            line.append(status, style="green" if succeeded else "red")
            line.append(f"  ·  {duration_ms:.1f} ms", style="dim")
            self._rich(line)
        elif self.mode == "verbose":
            self.emit(f"Tool {name}  ·  {status}  ·  {duration_ms:.1f} ms")

    def component(self, name: str, label: str, status: str) -> None:
        self._components[name] = (label, status)
        self.event("component", name=name, label=label, status=status)

    def startup(self) -> None:
        self._components = {}
        if self.mode == "json":
            self.event("startup", version=application_version())
        elif self.mode == "pretty":
            from rich.text import Text

            self._rich(
                Text(
                    f"SMARTVISION  /  Voice assistant  /  v{application_version()}",
                    style="bold bright_cyan",
                )
            )

    def ready(self) -> None:
        if self.mode != "pretty":
            return
        from rich.table import Table
        from rich.text import Text

        table = Table.grid(padding=(0, 2))
        table.add_column(style="bold bright_cyan", no_wrap=True)
        table.add_column()
        table.add_column(justify="right")
        for name, (label, status) in self._components.items():
            style = {"READY": "green", "ERROR": "red", "FALLBACK": "yellow"}.get(status, "dim")
            table.add_row(Text(name), Text(label, overflow="ellipsis"), Text(status, style=style))
        self._rich(table)

    def change_state(self, state: str) -> None:
        if self.state != state:
            self.state = state
            if state != "listening":
                self.signal = 0
            if state not in {"listening", "transcribing"}:
                self.partial_text = ""
            self.event("state", state=state, label=STATE_LABELS.get(state, state))

    def update_level(self, rms: float) -> None:
        self.signal = rms if math.isfinite(rms) else 0.0

    def partial(self, text: str) -> None:
        if self.settings.ui_show_partial_transcript and self.settings.ui_show_transcripts:
            self.partial_text = printable(text)
            if text:
                self.event("partial", text=self.partial_text)

    def edit(self, value: str) -> None:
        self.input_text = value if self.settings.ui_show_transcripts else "*" * len(value)

    def render(self):
        from rich.text import Text

        label = STATE_LABELS.get(self.state, self.state)
        content = Text(label, style=STATE_STYLES.get(self.state, "dim"), overflow="ellipsis")
        if self.state == "initializing":
            loading = [
                name for name, (_, status) in tuple(self._components.items()) if status == "LOADING"
            ]
            if loading:
                content.append("  " + " · ".join(loading), style="cyan")
        if self.state == "listening" and self.meter_enabled:
            scale = min(8, max(0, round((20 * math.log10(max(self.signal, 1e-7)) + 65) / 7)))
            encoding = self.stream.encoding or "utf-8"
            try:
                "▮▯".encode(encoding)
                on, off = "▮", "▯"
            except UnicodeEncodeError:
                on, off = "#", "-"
            content.append(f"  [{on * scale}{off * (8 - scale)}]", style="cyan")
        if self.partial_text:
            content.append(f"  {self.partial_text}", style="dim")
        if self.input_text:
            content.append(f"\n> {self.input_text}")
        return content

    def start(self) -> None:
        if self.mode != "pretty":
            return
        try:
            from rich.live import Live

            self.live = Live(
                self.render(),
                console=self.console,
                refresh_per_second=8,
                get_renderable=self.render,
                transient=True,
                redirect_stderr=False,
                redirect_stdout=False,
            )
            self.live.start()
        except Exception:  # noqa: BLE001 - Degrade gracefully on unsupported consoles.
            self.stop()
            self.mode = "plain"

    def stop(self) -> None:
        live, self.live = self.live, None
        if live:
            try:
                live.stop()
            except Exception:  # noqa: BLE001, S110 - Terminal teardown must not interrupt shutdown.
                pass
