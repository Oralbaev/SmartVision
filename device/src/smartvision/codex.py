import asyncio
import json
import os
import platform
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from time import perf_counter

from pydantic import ValidationError

from .agent import AgentRequest, Decision, ProviderError, bounded_history
from .config import Settings, resource
from .performance import current, ms

CODEX_PROTOCOL = """Return the structured schema. Final and clarification replies must contain
spoken text without placeholders and with no calls. For one tool that fully answers the
request, set text to exactly {result}. For a clock-only answer a brief {time} template is
also supported. Use distinct IDs and leave text empty when the request needs explanation,
additional actions or dependent tools. In history, u is user and a is assistant. A null
schema means the tool takes no arguments. If tools are disabled, answer from the results supplied."""
MAX_OUTPUT_BYTES = 512 * 1024
DISABLED_FEATURES = (
    "shell_tool",
    "shell_snapshot",
    "plugins",
    "hooks",
    "apps",
    "browser_use",
    "browser_use_external",
    "in_app_browser",
    "computer_use",
    "image_generation",
    "multi_agent",
    "multi_agent_v2",
    "request_permissions_tool",
    "view_image",
    "memories",
    "goals",
    "tool_suggest",
    "skill_search",
    "daemon_auto_start",
    "sleep_tool",
    "code_mode",
    "standalone_web_search",
    "in_app_local_automation",
    "workspace_dependencies",
    "remote_control",
)
ENVIRONMENT = {
    "PATH",
    "PATHEXT",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "SYSTEMDRIVE",
    "PROGRAMDATA",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "COMMONPROGRAMFILES",
    "APPDATA",
    "LOCALAPPDATA",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "HOME",
    "USER",
    "LOGNAME",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_RUNTIME_DIR",
    "DBUS_SESSION_BUS_ADDRESS",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "TZ",
    "CODEX_HOME",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
}


def resolve_codex(configured: str) -> Path:
    path = Path(configured).expanduser()
    if not path.is_file():
        located = shutil.which(configured)
        if located:
            path = Path(located)
    if os.name != "nt":
        if path.is_file() and os.access(path, os.X_OK):
            return path.resolve()
    elif path.is_file() and path.suffix.lower() == ".exe":
        return path.resolve()
    elif path.is_file() and path.stem.lower() == "codex":
        # npm shims delegate to the native platform binary. Launch it directly so
        # there is no cmd.exe interpolation, Node wrapper, or wrapper orphan.
        architecture = platform.machine().lower()
        variants = (
            ("arm64", "aarch64") if architecture in {"arm64", "aarch64"} else ("x64", "x86_64"),
            ("x64", "x86_64"),
        )
        npm = path.parent / "node_modules" / "@openai"
        for arch, target in dict.fromkeys(variants):
            package = f"codex-win32-{arch}"
            binary = Path(f"vendor/{target}-pc-windows-msvc/bin/codex.exe")
            for vendor in (
                npm / "codex" / "node_modules" / "@openai" / package,
                npm / package,
                npm / "codex",
            ):
                if (vendor / binary).is_file():
                    return (vendor / binary).resolve()
    if os.name == "nt" and configured.lower() in {"codex", "codex.exe"}:
        native = shutil.which("codex.exe")
        if native:
            return Path(native).resolve()
    raise ProviderError(
        "setup",
        "Codex CLI executable was not found. Install Codex or configure its native path.",
    )


def parse_codex_output(stdout: bytes) -> Decision:
    last_message = None
    completed = False
    errors = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ProviderError("invalid_response", "Codex emitted invalid JSON events.") from exc
        if not isinstance(event, dict):
            raise ProviderError("invalid_response", "Codex emitted an invalid JSON event.")
        kind = event.get("type")
        if kind == "turn.completed":
            completed = True
        elif kind in {"turn.failed", "error"}:
            errors.append(str(event.get("error") or event.get("message") or ""))
        elif kind in {"item.started", "item.updated", "item.completed"}:
            item = event.get("item")
            if not isinstance(item, dict):
                raise ProviderError("invalid_response", "Codex returned an invalid event.")
            if kind == "item.completed" and item.get("type") == "agent_message":
                last_message = item.get("text")
            elif item.get("type") == "error":
                errors.append(str(item.get("message", "")))
            elif item.get("type") not in {"reasoning", "agent_message", "todo_list"}:
                raise ProviderError("isolation", "Codex attempted an unexpected built-in action.")
    if not completed or not isinstance(last_message, str):
        raise classify_error(" ".join(errors))
    try:
        return Decision.model_validate_json(last_message)
    except ValidationError as exc:
        raise ProviderError("invalid_response", "Codex returned an invalid answer.") from exc


def classify_error(diagnostic: str) -> ProviderError:
    diagnostic = diagnostic.lower()
    if any(
        mark in diagnostic
        for mark in (
            "429",
            "rate limit",
            "usage limit",
            "quota",
            "too many requests",
        )
    ):
        return ProviderError("rate_limit", "Codex usage limit reached. Try again later.")
    if any(
        mark in diagnostic for mark in ("401", "403", "unauthorized", "authentication", "login")
    ):
        return ProviderError("auth", "Codex could not use ChatGPT sign-in. Run codex login.")
    if any(
        mark in diagnostic
        for mark in (
            "connection",
            "network",
            "dns",
            "stream disconnected",
            "error sending request",
            "timeout",
        )
    ):
        return ProviderError("offline", "The online assistant could not connect to Codex.")
    if any(
        mark in diagnostic
        for mark in (
            "unexpected argument",
            "unknown feature",
            "unknown variant",
            "invalid config",
            "invalid schema",
            "sandbox setup",
            "model is not supported",
        )
    ):
        return ProviderError(
            "setup", "Check the Codex version, model, and SmartVision configuration."
        )
    return ProviderError("provider", "Codex did not return a usable answer. Try again.")


def encode(value) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def request_payload(request: AgentRequest, context_bytes: int) -> bytes:
    history = bounded_history(request.history, context_bytes)

    tools = []
    for tool in request.tools:
        schema = {key: value for key, value in tool["arguments"].items() if key != "title"}
        schema["properties"] = {
            name: {key: value for key, value in prop.items() if key != "title"}
            for name, prop in schema.get("properties", {}).items()
        }
        tools.append(tool | {"arguments": schema if schema["properties"] else None})

    return encode(
        {
            "user": request.user,
            "input_language": request.language,
            "speech_languages": request.speech_languages,
            "history": history,
            "tool_steps": [
                {
                    "id": step.call.id,
                    "name": step.call.name,
                    "args": {arg.name: arg.value for arg in step.call.arguments},
                    **(
                        {"result": step.result.data}
                        if step.result.ok
                        else {"error": step.result.error}
                    ),
                }
                for step in request.steps
            ],
            "available_tools": tools,
        }
    )


class CliEvents:
    def __init__(self, started: float, stats: dict) -> None:
        self.started = started
        self.stats = stats
        self.completed_at: float | None = None
        self.thread_at: float | None = None
        self.turn_at: float | None = None

    def observe(self, line: bytes) -> bool:
        now = perf_counter()
        try:
            event = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            return False
        if not isinstance(event, dict):
            return False
        kind = event.get("type")
        if kind == "thread.started":
            self.thread_at = now
            self.stats["cli_ready_ms"] = ms(now - self.started)
        elif kind == "turn.started":
            self.turn_at = now
            if self.thread_at is not None:
                self.stats["session_to_turn_ms"] = ms(now - self.thread_at)
        elif kind == "turn.completed":
            self.completed_at = now
            if self.turn_at is not None:
                self.stats["turn_ms"] = ms(now - self.turn_at)
            if isinstance(usage := event.get("usage"), dict):
                self.stats["tokens"] = {
                    key: value for key, value in usage.items() if isinstance(value, int)
                }
        elif kind in {"item.started", "item.updated", "item.completed"}:
            item = event.get("item")
            if self.turn_at is not None and isinstance(item, dict):
                if item.get("type") in {"reasoning", "agent_message"}:
                    self.stats.setdefault("first_model_event_ms", ms(now - self.turn_at))
                if kind == "item.completed" and item.get("type") == "agent_message":
                    self.stats["answer_event_ms"] = ms(now - self.turn_at)
        return kind == "turn.completed"


async def read_bounded(
    stream: asyncio.StreamReader,
    observe: Callable[[bytes], bool] | None = None,
    completed: asyncio.Future[bytes] | None = None,
) -> bytes:
    output = bytearray()
    offset = 0
    while chunk := await stream.read(16384):
        output.extend(chunk)
        if len(output) > MAX_OUTPUT_BYTES:
            raise ProviderError("invalid_response", "Codex exceeded its output limit.")
        if observe:
            while (newline := output.find(b"\n", offset)) != -1:
                is_complete = observe(bytes(output[offset:newline]))
                offset = newline + 1
                if is_complete and completed is not None and not completed.done():
                    completed.set_result(bytes(output[:offset]))
    if observe and offset < len(output):
        is_complete = observe(bytes(output[offset:]))
        if is_complete and completed is not None and not completed.done():
            completed.set_result(bytes(output))
    return bytes(output)


async def send_input(writer: asyncio.StreamWriter, data: bytes) -> None:
    try:
        writer.write(data)
        await writer.drain()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        writer.close()


class CodexCliProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = asyncio.Lock()
        self._authenticated = False
        self._executable: Path | None = None
        self._schema = resource("agent_response.schema.json")
        self._pending_exit: asyncio.Task | None = None
        self._env = {key: val for key, val in os.environ.items() if key.upper() in ENVIRONMENT}
        self.auth_config = (
            "-c",
            'forced_login_method="chatgpt"',
            "-c",
            f'cli_auth_credentials_store="{settings.codex_auth_store}"',
        )

    async def _process(
        self,
        args: list[str],
        cwd: Path,
        payload: bytes = b"",
        completed: asyncio.Future[bytes] | None = None,
    ) -> tuple[int, bytes, bytes]:
        if self._executable is None:
            self._executable = resolve_codex(self.settings.codex_executable)
        perf = current.get()
        stats = perf.rounds[-1] if perf and perf.rounds and "exec" in args else None
        started = perf_counter()
        events = (
            CliEvents(started, stats if stats is not None else {})
            if completed is not None
            else None
        )
        process_options = (
            {"creationflags": subprocess.CREATE_NO_WINDOW}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        spawning = asyncio.create_task(
            asyncio.create_subprocess_exec(
                str(self._executable),
                *args,
                cwd=cwd,
                env=self._env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **process_options,
            )
        )
        process = None
        io_tasks = []
        try:
            process = await asyncio.shield(spawning)
            if events:
                events.stats["spawn_ms"] = ms(perf_counter() - started)
            io_tasks = [
                asyncio.create_task(
                    read_bounded(process.stdout, events.observe if events else None, completed)
                ),
                asyncio.create_task(read_bounded(process.stderr)),
                asyncio.create_task(send_input(process.stdin, payload)),
            ]
            stdout, stderr, _ = await asyncio.gather(*io_tasks)
            code = await process.wait()
            if events:
                finished = perf_counter()
                events.stats["process_ms"] = ms(finished - started)
                if events.completed_at is not None:
                    events.stats["shutdown_ms"] = ms(finished - events.completed_at)
            elif perf and args[-2:] == ["login", "status"]:
                perf.data["auth_check_ms"] = ms(perf_counter() - started)
            return code, stdout, stderr
        except OSError as exc:
            raise ProviderError("setup", "Could not launch the Codex CLI executable.") from exc
        finally:
            try:
                if process is None and not spawning.cancelled():
                    try:
                        process = await spawning
                    except OSError:
                        pass
                if process is not None and process.returncode is None:
                    try:
                        if os.name == "nt":
                            process.kill()
                        else:
                            os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
            finally:
                # Drain pipes before waiting for exit; Windows wait can stall on open transports.
                for task in io_tasks:
                    task.cancel()
                if io_tasks:
                    await asyncio.gather(*io_tasks, return_exceptions=True)
                if process is not None and process.returncode is None:
                    await process.communicate()

    async def _check_login(self, cwd: Path) -> None:
        code, stdout, stderr = await self._process([*self.auth_config, "login", "status"], cwd)
        if code or b"logged in using chatgpt" not in (stdout + stderr).lower():
            raise ProviderError(
                "auth",
                "ChatGPT sign-in required. Run codex login and choose ChatGPT.",
            )
        self._authenticated = True

    async def check_login(self) -> None:
        if self._lock.locked():
            raise ProviderError("busy", "Codex is already processing a request.")
        async with self._lock:
            try:
                async with asyncio.timeout(min(12, self.settings.request_timeout)):
                    await self.close()
                    with tempfile.TemporaryDirectory(prefix="smartvision-codex-") as directory:
                        await self._check_login(Path(directory))
            except TimeoutError as exc:
                raise ProviderError("timeout", "Codex login status timed out.") from exc

    async def decide(self, request: AgentRequest) -> Decision:
        if self._lock.locked():
            raise ProviderError("busy", "Codex is already processing a request.")
        async with self._lock:
            try:
                async with asyncio.timeout(self.settings.request_timeout):
                    return await self._decide(request)
            except TimeoutError as exc:
                raise ProviderError("timeout", "Codex did not answer before the timeout.") from exc
            except ProviderError as exc:
                if exc.code == "auth":
                    self._authenticated = False
                raise

    async def close(self) -> None:
        if self._pending_exit is not None:
            task = self._pending_exit
            await asyncio.shield(task)
            self._pending_exit = None

    @staticmethod
    async def _reap(task: asyncio.Task, stats: dict | None) -> None:
        start = perf_counter()
        try:
            async with asyncio.timeout(5):
                code, _, _ = await task
            if code and stats is not None:
                stats["cleanup_error"] = True
        except (TimeoutError, ProviderError, OSError):
            if stats is not None:
                stats["cleanup_error"] = True
        finally:
            if stats is not None:
                stats["background_cleanup_ms"] = ms(perf_counter() - start)
                if perf := current.get():
                    perf.report_late_cleanup(stats)

    async def _decide(self, request: AgentRequest) -> Decision:
        await self.close()
        perf = current.get()
        stats = perf.rounds[-1] if perf and perf.rounds else None
        completed = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(self._exec_request(request, completed))
        handed_off = False
        try:
            done, _ = await asyncio.wait((task, completed), return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                code, stdout, stderr = task.result()
                if code:
                    raise classify_error((stderr + stdout).decode("utf-8", errors="replace"))
            else:
                stdout = completed.result()
            started = perf_counter()
            decision = parse_codex_output(stdout)
            if stats is not None:
                stats["parse_ms"] = ms(perf_counter() - started)
            if not task.done():
                handed_off = True
                self._pending_exit = asyncio.create_task(self._reap(task, stats))
            return decision
        finally:
            if not completed.done():
                completed.cancel()
            if not handed_off:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def _exec_request(
        self,
        request: AgentRequest,
        completed: asyncio.Future[bytes],
    ) -> tuple[int, bytes, bytes]:
        with tempfile.TemporaryDirectory(prefix="smartvision-codex-") as directory:
            cwd = Path(directory)
            if not self._authenticated:
                await self._check_login(cwd)
            (cwd / "schema.json").write_text(self._schema, encoding="utf-8")
            instructions = f"{request.instructions}\n\n{CODEX_PROTOCOL}"
            (cwd / "instructions.md").write_text(instructions, encoding="utf-8")
            args = [
                "-a",
                "never",
                *self.auth_config,
                "exec",
                "--ignore-user-config",
                "--ignore-rules",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--color",
                "never",
                "--json",
                "--output-schema",
                "schema.json",
                "-c",
                'model_provider="openai"',
                "-c",
                'model_reasoning_summary="none"',
                "-c",
                'model_verbosity="low"',
                "-c",
                'history.persistence="none"',
                "-c",
                'web_search="disabled"',
                "-c",
                "project_doc_max_bytes=0",
                "-c",
                "suppress_unstable_features_warning=true",
                "-c",
                "mcp_servers={}",
                "-c",
                'model_instructions_file="instructions.md"',
                "--enable",
                "skip_host_skill_discovery",
                "--enable",
                "omit_skill_descriptions",
            ]
            for feature in DISABLED_FEATURES:
                args.extend(("--disable", feature))
            if self.settings.codex_model:
                args.extend(("--model", self.settings.codex_model))
            if self.settings.reasoning_effort:
                args.extend(("-c", f'model_reasoning_effort="{self.settings.reasoning_effort}"'))
            payload = request_payload(request, self.settings.context_bytes)
            perf = current.get()
            stats = perf.rounds[-1] if perf and perf.rounds else None
            if stats is not None:
                stats["request_bytes"] = len(payload)
                stats["provider"] = "codex"
                stats["api_requests"] = 1
                stats["instructions_bytes"] = len(instructions.encode("utf-8"))
                stats["output_schema_bytes"] = len(self._schema.encode("utf-8"))
                decoded = json.loads(payload)
                for part in ("history", "available_tools", "tool_steps"):
                    stats[f"{part}_bytes"] = len(encode(decoded[part]))
            return await self._process([*args, "-"], cwd, payload, completed)
