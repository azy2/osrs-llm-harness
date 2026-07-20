#!/usr/bin/env python3
r"""Interactive GIM credential onboarding — run this yourself, in a real terminal.

Prompts for the three groupiron.men values (group name, API token, player
RSN) and stores them in the OS credential store — Windows Credential Manager
on Windows, the Secret Service keyring (gnome-keyring / KWallet) on Linux.
The token is read with getpass (never echoed) and this script never prints
it or writes it to disk in plain text.

If an LLM agent is onboarding you, the agent must NOT run this script or
collect the token itself — anything typed at the agent lands in its
conversation context, and agent-spawned shells have no interactive stdin
anyway. The agent should run ``python setup.py`` (project root) instead:
it opens THIS script in a new terminal window on your desktop. Or run it
yourself in any terminal:

    python scripts/gim_onboard.py      # Windows: py scripts\gim_onboard.py

Usage:
    python scripts/gim_onboard.py            # prompt, store, verify live
    python scripts/gim_onboard.py --status   # is anything stored? (no secrets shown)
    python scripts/gim_onboard.py --delete   # remove stored credentials
    python scripts/gim_onboard.py --no-verify  # skip the live API check
    (--hold: pause before exiting — used by setup.py so the window stays open)
"""

from __future__ import annotations

import getpass
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from osrs_math import credstore  # noqa: E402

# The check script forces UTF-8 for the same reason (legacy Windows code pages).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I
)


def _env_override_warning() -> None:
    set_vars = [v for v in ("GIM_GROUP", "GIM_TOKEN", "GIM_PLAYER") if os.environ.get(v)]
    if set_vars:
        print(f"⚠ Note: {', '.join(set_vars)} env var(s) are set in this shell and "
              "take precedence over the credential store.")


def _ask(label: str, default: str = "") -> str:
    """``input()`` with a sticky default: shown in brackets, Enter keeps it."""
    suffix = f" [{default}]" if default else ""
    return input(f"{label}{suffix}: ").strip() or default


def cmd_status() -> int:
    creds = credstore.load_gim_credentials()
    if creds is None:
        print("No GIM credentials stored. Run `python scripts/gim_onboard.py` to onboard.")
        return 1
    store = credstore.default_store()
    print(f"GIM credentials present in the {store.name}:")
    print(f"  group:  {creds.get('group', '?')}")
    print(f"  player: {creds.get('player') or '(first group member)'}")
    print("  token:  stored (not shown)")
    _env_override_warning()
    return 0


def cmd_delete() -> int:
    if credstore.delete_gim_credentials():
        print("Stored GIM credentials removed.")
    else:
        print("Nothing to remove — no GIM credentials were stored.")
    return 0


_NOT_INTERACTIVE = (
    "This script is interactive and must be run by a human in a real\n"
    "terminal — it prompts for a secret token that must never pass\n"
    "through an agent's context or a piped stdin.\n"
    "Run `python setup.py` (project root) to open it in a new terminal\n"
    "window, or run this script yourself in your own terminal."
)


def cmd_onboard(verify: bool) -> int:
    # Note: on Windows the NUL device reports isatty() == True, so the EOFError
    # handler around the prompts below is the guard that actually fires when an
    # agent shell runs this with stdin on the null device.
    if not sys.stdin.isatty():
        print(_NOT_INTERACTIVE, file=sys.stderr)
        return 2

    # Fail early (before prompting) if this platform has no secret store.
    try:
        store = credstore.default_store()
    except credstore.SecretStoreError as e:
        print(f"✗ No usable OS credential store: {e}", file=sys.stderr)
        return 1

    print("GIM onboarding — credentials go to the "
          f"{store.name}, nowhere else.")
    print("All three values come from groupiron.men (see SETUP.md step 3).\n")

    # Prompt → verify → store, looping on any bad input so a typo never
    # forces a rerun. Nothing is stored until verification succeeds.
    # Group/RSN pre-fill from any previous entry (e.g. re-onboarding after a
    # token rotation) — only the token must be retyped.
    prior = credstore.load_gim_credentials() or {}
    group = prior.get("group") or ""
    player = prior.get("player") or ""
    while True:
        try:
            group = _ask("Group name (the groupiron.men URL slug)", group)
            if not group:
                print("✗ Group name is required — try again.\n", file=sys.stderr)
                continue
            player = _ask("Player RSN, blank = first group member", player)
            token = getpass.getpass("Group API token (input hidden): ").strip()
        except EOFError:
            print(f"\n{_NOT_INTERACTIVE}", file=sys.stderr)
            return 2
        if not token:
            print("✗ Token is required — try again.\n", file=sys.stderr)
            continue
        if not _UUID_RE.match(token):
            print("⚠ That token doesn't look like the usual UUID format — trying it anyway.")

        if verify:
            print("Verifying with a live groupiron.men fetch...")
            try:
                from osrs_math import GIMClient
                data = GIMClient(group=group, token=token,
                                 player=player or None).fetch()
            except Exception as e:
                print(f"✗ Verification failed: {e}", file=sys.stderr)
                print("  Nothing was stored. Check the values and try again — "
                      "group/RSN are pre-filled, Enter keeps them "
                      "(Ctrl+C to abort).\n", file=sys.stderr)
                continue
            print(f"✓ Verified — resolved player '{data['username']}' "
                  f"in group '{group}'.")

        try:
            credstore.save_gim_credentials(group, token, player)
        except credstore.SecretStoreError as e:
            # E.g. secret-tool present but no keyring daemon (headless, WSL2,
            # SSH session). Fail readably — do not traceback past --hold.
            print(f"✗ Credentials verified OK, but storing them failed: {e}",
                  file=sys.stderr)
            print("  Your OS secret store isn't usable in this session. "
                  "Fallback: set the GIM_GROUP / GIM_TOKEN / GIM_PLAYER env "
                  "vars instead — see SETUP.md step 3.", file=sys.stderr)
            return 1
        print(f"✓ Stored in the {store.name} "
              f"(service '{credstore.GIM_SERVICE}', account '{credstore.GIM_ACCOUNT}').")
        _env_override_warning()
        return 0


def main() -> int:
    args = sys.argv[1:]
    try:
        if "--status" in args:
            return cmd_status()
        if "--delete" in args:
            return cmd_delete()
        return cmd_onboard(verify="--no-verify" not in args)
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    code = main()
    if "--hold" in sys.argv[1:]:
        # Launched in its own window (setup.py) — keep it open so the user
        # can read the result before it closes.
        try:
            input("\nPress Enter to close this window...")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(code)
