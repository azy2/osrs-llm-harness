#osrsdps._platform — OS-specific transport for the DPS-calc sidecar.

from __future__ import annotations

import abc
import json
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path


class DpsError(Exception):
    """A request failed on the sidecar (bad input, unknown item, etc.)."""


def _build_hint() -> str:
    """OS-appropriate command to (re)build the sidecar bundle."""
    return "python dps_calc\\build.py" if os.name == "nt" else "dps_calc/build.sh"


def _node_missing_hint(name: str) -> str:
    if os.name == "nt":
        return "Install Node.js (nodejs.org) and make sure it is on PATH."
    return "Enter the dev shell (direnv/nix develop) — flake.nix provides nodejs_22."


class SidecarChannel(abc.ABC):
    # Abstract transport to one Node sidecar process.

    def __init__(self, bundle: Path, node: str, idle_ms: int):
        self._bundle = bundle
        self._node = node
        self._idle_ms = idle_ms
        self._proc: subprocess.Popen | None = None

    # ── shared process management ────────────────────────────────────

    def spawn(self) -> None:
        """Start the sidecar, killing any previous process first.

        Raises :class:`DpsError` if the bundle is missing or ``node`` is not on
        PATH."""
        self.kill()
        if not self._bundle.exists():
            raise DpsError(
                f"Sidecar bundle not found at {self._bundle}. Build it with "
                f"{_build_hint()} (requires vendor/osrs-dps-calc — see AGENTS.md)."
            )
        node = shutil.which(self._node)
        if not node:
            raise DpsError(
                f"'{self._node}' not found on PATH. {_node_missing_hint(self._node)}"
            )
        self._proc = subprocess.Popen(
            [node, str(self._bundle)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env={**os.environ, "DPS_SIDECAR_IDLE_MS": str(self._idle_ms)},
        )
        self._on_spawned()

    def send(self, request: dict) -> None:
        """Write one JSON request line to the sidecar's stdin."""
        assert self._proc is not None and self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(request) + "\n")
        self._proc.stdin.flush()

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def kill(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
            except Exception:
                pass
            # Kill first, then run subclass teardown: closing the process's stdout
            # is what lets a Windows reader thread see EOF and exit promptly.
            self._on_kill()
            self._proc = None

    # ── template-method hooks (default no-ops) ───────────────────────

    def _on_spawned(self) -> None:
        # Called right after the process is spawned. POSIX: nothing to do.
        pass

    def _on_kill(self) -> None:
        # Called right after the process is killed. POSIX: nothing to do.
        pass

    # ── OS-specific operations (the only abstract seams) ─────────────

    @abc.abstractmethod
    def read_line(self, timeout: float) -> str | None:
        """Wait up to ``timeout`` seconds for one response line.

        Returns the line (a trailing newline is fine — the caller ``json.loads``
        it), or ``None`` if the sidecar closed stdout (EOF). Raises
        :class:`TimeoutError` if no line arrives within ``timeout``.
        """

    @staticmethod
    @abc.abstractmethod
    def pid_alive(pid: int) -> bool:
        """True if a process with ``pid`` is currently running."""


class PosixChannel(SidecarChannel):
    """POSIX transport: wait on ``select`` over the stdout pipe file descriptor.

    This is a line-for-line preservation of the original select-based path, so
    behaviour on Linux/macOS is unchanged.
    """

    def read_line(self, timeout: float) -> str | None:
        import select

        assert self._proc is not None and self._proc.stdout is not None
        ready, _, _ = select.select([self._proc.stdout.fileno()], [], [], timeout)
        if not ready:
            raise TimeoutError
        # readline() returns '' only on EOF; '' or None -> None.
        return self._proc.stdout.readline() or None

    @staticmethod
    def pid_alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True  # exists, just not ours to signal
        return True


class WindowsChannel(SidecarChannel):
    """Windows transport: ``select`` cannot watch pipe fds, so a daemon thread
    drains stdout into a queue and :meth:`read_line` waits on the queue.
    """

    _EOF = object()  # sentinel enqueued when the sidecar closes stdout

    def __init__(self, bundle: Path, node: str, idle_ms: int):
        super().__init__(bundle, node, idle_ms)
        self._queue: "queue.Queue[object]" = queue.Queue()
        self._reader: threading.Thread | None = None

    def _on_spawned(self) -> None:
        # Fresh queue per process so a respawn never sees a previous process's
        # buffered lines.
        self._queue = queue.Queue()
        stdout = self._proc.stdout  # type: ignore[union-attr]
        assert stdout is not None
        q = self._queue
        eof = self._EOF

        def drain() -> None:
            try:
                while True:
                    line = stdout.readline()
                    if line == "":  # EOF
                        break
                    q.put(line)
            finally:
                q.put(eof)

        self._reader = threading.Thread(target=drain, daemon=True)
        self._reader.start()

    def _on_kill(self) -> None:
        # The process is already dead by the time this runs, so its stdout is
        # closed and the drain loop hits EOF; join briefly so the thread doesn't
        # linger.
        if self._reader is not None:
            self._reader.join(timeout=1.0)
            self._reader = None

    def read_line(self, timeout: float) -> str | None:
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError
        return None if item is self._EOF else item  # type: ignore[return-value]

    @staticmethod
    def pid_alive(pid: int) -> bool:
        import ctypes
        from ctypes import wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)


def _channel_cls() -> type[SidecarChannel]:
    return WindowsChannel if os.name == "nt" else PosixChannel


def make_channel(bundle: Path, node: str, idle_ms: int) -> SidecarChannel:
    # Construct the :class:`SidecarChannel` for the current OS.
    return _channel_cls()(bundle, node, idle_ms)


def pid_alive(pid: int) -> bool:
    # True if ``pid`` is running.
    return _channel_cls().pid_alive(pid)
