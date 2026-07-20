#!/usr/bin/env python3
"""Cross-platform GIM onboarding launcher — safe for humans AND LLM agents to run.

Opens ``scripts/gim_onboard.py`` in a **new terminal window** on the user's
desktop, where they enter their groupiron.men credentials interactively
(token input hidden). The secret goes straight from the user's keyboard to
the OS credential store — it never passes through the shell that ran this
script, so an agent may run ``python setup.py`` without the token ever
entering its context.

(Not a setuptools ``setup.py`` — this project isn't a pip package; this is
the onboarding entry point named per project convention.)

Usage:
    python setup.py            # open onboarding in a new terminal window
    python setup.py --force    # even if credentials are already stored
"""

from __future__ import annotations

import abc
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ONBOARD = ROOT / "scripts" / "gim_onboard.py"
sys.path.insert(0, str(ROOT))

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


class LaunchError(Exception):
    """No way to open a terminal window on this platform/session."""


class TerminalLauncher(abc.ABC):
    """Opens a command in a fresh interactive terminal window (the OS seam —
    same ABC pattern as ``osrsdps._platform`` and ``osrs_math.credstore``)."""

    name: str = "terminal window"

    @abc.abstractmethod
    def launch(self, argv: list[str], cwd: Path) -> None:
        """Spawn ``argv`` in a new terminal window and return immediately."""


class WindowsTerminalLauncher(TerminalLauncher):
    name = "new console window"

    def launch(self, argv: list[str], cwd: Path) -> None:
        subprocess.Popen(
            argv, cwd=str(cwd), creationflags=subprocess.CREATE_NEW_CONSOLE
        )


class LinuxTerminalLauncher(TerminalLauncher):
    """Tries the user's $TERMINAL, then common emulators, with each one's
    exec-arguments convention."""

    name = "terminal emulator window"

    _CANDIDATES: list[tuple[str | None, list[str]]] = [
        # $TERMINAL is an explicit user override; xdg-terminal-exec respects
        # the desktop's configured default terminal (the "correct" way to
        # honor the user's choice on a freedesktop session).
        (os.environ.get("TERMINAL"), ["-e"]),
        ("xdg-terminal-exec", []),
        ("x-terminal-emulator", ["-e"]),
        ("ghostty", ["-e"]),
        ("gnome-terminal", ["--"]),
        ("konsole", ["-e"]),
        ("xfce4-terminal", ["-x"]),
        ("kitty", []),
        ("alacritty", ["-e"]),
        ("xterm", ["-e"]),
    ]

    def launch(self, argv: list[str], cwd: Path) -> None:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            raise LaunchError(
                "no graphical session (DISPLAY/WAYLAND_DISPLAY unset), so a "
                "terminal window can't be opened"
            )
        failures: list[str] = []
        found_any = False
        for term, exec_args in self._CANDIDATES:
            if not term or not shutil.which(term):
                continue
            found_any = True
            proc = subprocess.Popen(
                [term, *exec_args, *argv], cwd=str(cwd), start_new_session=True
            )
            # Some emulators (gnome-terminal) hand off to a server process and
            # exit 0 immediately — that's a successful launch. A fast NON-zero
            # exit means the emulator rejected its arguments (exec-flag
            # conventions differ, e.g. a $TERMINAL that dislikes -e) — fall
            # through to the next candidate instead of claiming success.
            time.sleep(1.0)
            rc = proc.poll()
            if rc is None or rc == 0:
                return
            failures.append(f"{term} (exit {rc})")
        if failures:
            raise LaunchError("terminal emulator(s) failed to launch: "
                              + ", ".join(failures))
        if not found_any:
            tried = ", ".join(t for t, _ in self._CANDIDATES if t)
            raise LaunchError(f"no known terminal emulator found (tried: {tried})")
        raise LaunchError("could not launch a terminal emulator")


def default_launcher() -> TerminalLauncher:
    if os.name == "nt":
        return WindowsTerminalLauncher()
    if sys.platform == "darwin":
        raise LaunchError(
            "macOS has no credential-store backend yet — set the GIM_GROUP / "
            "GIM_TOKEN / GIM_PLAYER env vars instead (see SETUP.md step 3)"
        )
    return LinuxTerminalLauncher()


def main() -> int:
    if "--force" not in sys.argv[1:]:
        # Credentials may exist in either source (env vars / OS store) and
        # may be stale (typo'd token, or one rotated on groupiron.men since)
        # — only a live fetch proves they work. If they don't, fall through
        # and open the onboarding window.
        from osrs_math import GIMClient, MissingCredentialsError
        try:
            data = GIMClient().fetch()
            print("✓ GIM credentials already configured and working "
                  f"(player '{data['username']}').")
            print("  Re-run with --force to replace them.")
            return 0
        except MissingCredentialsError:
            pass  # fresh machine — straight to onboarding
        except Exception as e:
            print(f"⚠ Existing credentials failed live verification: {e}")
            print("  Re-opening the onboarding window so they can be re-entered.")

    argv = [sys.executable, str(ONBOARD), "--hold"]
    try:
        launcher = default_launcher()
        launcher.launch(argv, ROOT)
    except LaunchError as e:
        print(f"✗ Could not open a terminal window: {e}", file=sys.stderr)
        print("  Fallback — run the onboarding yourself in any terminal:\n"
              f"    python {ONBOARD.relative_to(ROOT)}"
              "      (Windows: py scripts\\gim_onboard.py)", file=sys.stderr)
        return 1

    print(f"✓ Opened the GIM onboarding in a {launcher.name}.")
    print("  USER: complete the three prompts there — group name, player RSN, "
          "and API token (input hidden).")
    print("  Afterwards, verify with: python scripts/check_setup.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
