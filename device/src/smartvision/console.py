import codecs
import os
import select
import sys
from collections.abc import Callable
from dataclasses import dataclass

from .agent import MAX_USER_TEXT


@dataclass(frozen=True)
class ConsoleEvent:
    line: str = ""
    cancel: bool = False
    eof: bool = False


class Console:
    def __init__(self, edit: Callable[[str], None] | None = None) -> None:
        self.available = sys.stdin.isatty()
        self.buffer: list[str] = []
        self.skip_special = False
        self.edit = edit
        self._terminal_settings = None
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._pending = ""

    def start(self) -> None:
        if self.available and os.name != "nt":
            import termios
            import tty

            self._terminal_settings = termios.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin.fileno())

    def close(self) -> None:
        if self._terminal_settings is not None:
            import termios

            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self._terminal_settings)
            self._terminal_settings = None

    def _char(self) -> str | None:
        if os.name == "nt":
            import msvcrt

            return msvcrt.getwch() if msvcrt.kbhit() else None
        if not self._pending:
            if not select.select([sys.stdin], [], [], 0)[0]:
                return None
            data = os.read(sys.stdin.fileno(), 64)
            if not data:
                return "\x04"
            self._pending = self._decoder.decode(data)
            if not self._pending:
                return None
        char, self._pending = self._pending[0], self._pending[1:]
        return char

    def _current(self) -> str:
        return (
            "".join(self.buffer).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
        )

    def _feedback(self, plain: str) -> None:
        if self.edit:
            self.edit(self._current())
        else:
            print(plain, end="", flush=True)

    def poll(self) -> ConsoleEvent | None:
        if not self.available:
            return None
        for _ in range(64):
            char = self._char()
            if char is None:
                return None
            if self.skip_special:
                self.skip_special = False
                continue
            if os.name == "nt" and char in {"\x00", "\xe0"}:
                self.skip_special = True
            elif char in {"\r", "\n"}:
                line = self._current()
                self.buffer.clear()
                self._feedback("\n")
                return ConsoleEvent(line=line)
            elif char == "\x1b":
                if os.name != "nt" and self._pending.startswith("["):
                    # Cursor/action escape sequence. Ignore it without cancelling speech.
                    final = next(
                        (
                            i
                            for i, part in enumerate(self._pending[1:], 1)
                            if part.isalpha() or part == "~"
                        ),
                        None,
                    )
                    if final is not None:
                        self._pending = self._pending[final + 1 :]
                        continue
                self.buffer.clear()
                self._feedback("\n")
                return ConsoleEvent(cancel=True)
            elif char in {"\x1a", "\x04"}:
                return ConsoleEvent(eof=True)
            elif char in {"\b", "\x7f"} and self.buffer:
                self.buffer.pop()
                self._feedback("\b \b")
            elif (char.isprintable() or "\ud800" <= char <= "\udfff") and len(
                self.buffer
            ) < MAX_USER_TEXT:
                self.buffer.append(char)
                # msvcrt emits UTF-16 code units. Draw Unicode only after a complete pair.
                if not "\ud800" <= char <= "\udbff":
                    self._feedback(self._current()[-1:])
        return None
