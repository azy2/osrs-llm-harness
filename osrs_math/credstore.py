"""OS-native secret storage for harness credentials.

Secrets (the groupiron.men API token) must never live in the repo, in plain
config files, or in an LLM conversation. This module keeps them in the
operating system's credential store instead:

- **Windows** — Credential Manager generic credentials, via the Win32
  ``CredReadW``/``CredWriteW``/``CredDeleteW`` API (ctypes, no third-party
  packages).
- **Linux** — the freedesktop Secret Service (gnome-keyring / KWallet) via
  the ``secret-tool`` CLI from libsecret.

:class:`SecretStore` is the abstract seam (same pattern as
``osrsdps._platform.SidecarChannel``); :func:`default_store` picks the
implementation for the current OS.

``scripts/gim_onboard.py`` is the interactive front door: it prompts the
user directly in their terminal (token input is not echoed) and writes
through this module, so the secret is never printed or persisted in plain
text. Code reads credentials back via :func:`load_gim_credentials`.

Secrets are single-line UTF-8 strings (``secret-tool store`` reads one line
from stdin; the GIM blob is compact JSON, which satisfies this).
"""

from __future__ import annotations

import abc
import json
import os
import shutil
import subprocess


class SecretStoreError(Exception):
    """The platform secret store is unavailable or rejected the operation."""


class SecretStore(abc.ABC):
    """One UTF-8 string secret per ``(service, account)`` pair."""

    name: str = "secret store"

    @abc.abstractmethod
    def get(self, service: str, account: str) -> str | None:
        """Return the stored secret, or ``None`` if no entry exists."""

    @abc.abstractmethod
    def set(self, service: str, account: str, secret: str, label: str) -> None:
        """Store (or overwrite) the secret. ``label`` is the human-readable
        name shown in the OS's credential UI."""

    @abc.abstractmethod
    def delete(self, service: str, account: str) -> bool:
        """Remove the entry. Returns ``True`` if one existed."""


class WindowsCredentialStore(SecretStore):
    """Windows Credential Manager (generic credentials).

    Entries appear in ``Control Panel → Credential Manager → Windows
    Credentials → Generic Credentials`` under ``<service>:<account>``.
    The blob is stored as UTF-8 (readable back only through this class;
    PowerShell interop tools that assume UTF-16 will show mojibake).
    """

    name = "Windows Credential Manager"

    _CRED_TYPE_GENERIC = 1
    _CRED_PERSIST_LOCAL_MACHINE = 2
    _ERROR_NOT_FOUND = 1168

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        class CREDENTIALW(ctypes.Structure):
            _fields_ = [
                ("Flags", wintypes.DWORD),
                ("Type", wintypes.DWORD),
                ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR),
                ("LastWritten", wintypes.FILETIME),
                ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_byte)),
                ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD),
                ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR),
            ]

        self._ctypes = ctypes
        self._CREDENTIALW = CREDENTIALW
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        adv.CredReadW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(CREDENTIALW)),
        ]
        adv.CredReadW.restype = wintypes.BOOL
        adv.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
        adv.CredWriteW.restype = wintypes.BOOL
        adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        adv.CredDeleteW.restype = wintypes.BOOL
        adv.CredFree.argtypes = [ctypes.c_void_p]
        adv.CredFree.restype = None
        self._adv = adv

    @staticmethod
    def _target(service: str, account: str) -> str:
        return f"{service}:{account}"

    def get(self, service: str, account: str) -> str | None:
        ctypes = self._ctypes
        pcred = ctypes.POINTER(self._CREDENTIALW)()
        ok = self._adv.CredReadW(
            self._target(service, account), self._CRED_TYPE_GENERIC, 0,
            ctypes.byref(pcred),
        )
        if not ok:
            err = ctypes.get_last_error()
            if err == self._ERROR_NOT_FOUND:
                return None
            raise SecretStoreError(f"CredReadW failed (Win32 error {err})")
        try:
            cred = pcred.contents
            if cred.CredentialBlobSize == 0:
                return ""
            raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
            return raw.decode("utf-8")
        finally:
            self._adv.CredFree(pcred)

    def set(self, service: str, account: str, secret: str, label: str) -> None:
        ctypes = self._ctypes
        blob = secret.encode("utf-8")
        buf = ctypes.create_string_buffer(blob, len(blob))
        cred = self._CREDENTIALW()
        cred.Type = self._CRED_TYPE_GENERIC
        cred.TargetName = self._target(service, account)
        cred.Comment = label
        cred.CredentialBlobSize = len(blob)
        cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))
        cred.Persist = self._CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = account
        if not self._adv.CredWriteW(ctypes.byref(cred), 0):
            raise SecretStoreError(
                f"CredWriteW failed (Win32 error {ctypes.get_last_error()})"
            )

    def delete(self, service: str, account: str) -> bool:
        ok = self._adv.CredDeleteW(
            self._target(service, account), self._CRED_TYPE_GENERIC, 0
        )
        if not ok:
            err = self._ctypes.get_last_error()
            if err == self._ERROR_NOT_FOUND:
                return False
            raise SecretStoreError(f"CredDeleteW failed (Win32 error {err})")
        return True


class SecretServiceStore(SecretStore):
    """Linux Secret Service (gnome-keyring / KWallet) via ``secret-tool``.

    Needs the libsecret CLI (``apt install libsecret-tools`` /
    ``nix: libsecret``) and a running keyring daemon (present on any desktop
    session; headless boxes should use env vars instead — see
    ``osrs_math/groupiron.py``).
    """

    name = "Secret Service (libsecret)"

    def __init__(self) -> None:
        tool = shutil.which("secret-tool")
        if not tool:
            raise SecretStoreError(
                "secret-tool not on PATH — enter the dev shell (`nix develop`; "
                "flake.nix provides libsecret) or install it directly "
                "(Debian/Ubuntu: `apt install libsecret-tools`). "
                "Headless machines can use the GIM_* env vars instead."
            )
        self._tool = tool

    def _run(self, args: list[str], input_: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [self._tool, *args], input=input_, capture_output=True, text=True
        )

    def get(self, service: str, account: str) -> str | None:
        p = self._run(["lookup", "service", service, "account", account])
        if p.returncode != 0:
            # Not-found exits non-zero with empty stderr; real failures
            # (no keyring daemon, locked collection) say why on stderr.
            if not p.stderr.strip():
                return None
            raise SecretStoreError(f"secret-tool lookup failed: {p.stderr.strip()}")
        # `secret-tool store` reads one line from stdin, so `set()` appends a
        # trailing "\n"; `lookup` prints the stored secret followed by a
        # newline. Strip exactly one so get() returns what was handed to set().
        out = p.stdout
        return out[:-1] if out.endswith("\n") else out

    def set(self, service: str, account: str, secret: str, label: str) -> None:
        p = self._run(
            ["store", "--label", label, "service", service, "account", account],
            input_=secret + "\n",
        )
        if p.returncode != 0:
            raise SecretStoreError(f"secret-tool store failed: {p.stderr.strip()}")

    def delete(self, service: str, account: str) -> bool:
        # `secret-tool clear`'s exit code doesn't distinguish "removed" from
        # "nothing matched" across versions, so probe first.
        existed = self.get(service, account) is not None
        p = self._run(["clear", "service", service, "account", account])
        if p.returncode != 0 and p.stderr.strip():
            raise SecretStoreError(f"secret-tool clear failed: {p.stderr.strip()}")
        return existed


def default_store() -> SecretStore:
    """The :class:`SecretStore` for the current OS.

    Raises :class:`SecretStoreError` if this platform has no backend (or the
    backend's prerequisites are missing).
    """
    import sys

    if os.name == "nt":
        return WindowsCredentialStore()
    if sys.platform == "darwin":
        raise SecretStoreError(
            "macOS Keychain backend not implemented yet — "
            "use the GIM_* env vars (see osrs_math/groupiron.py)."
        )
    return SecretServiceStore()


# ── GIM credentials (group / token / player) ─────────────────────────
# Stored as one compact-JSON secret so the keyring holds a single entry and
# reads are atomic.

GIM_SERVICE = "osrs-harness"
GIM_ACCOUNT = "gim"
_GIM_LABEL = "OSRS Harness — groupiron.men (GIM) credentials"


def load_gim_credentials() -> dict[str, str] | None:
    """``{"group", "token", "player"}`` from the OS store, or ``None`` if the
    store is unavailable or holds no (valid) entry."""
    try:
        blob = default_store().get(GIM_SERVICE, GIM_ACCOUNT)
    except SecretStoreError:
        return None
    if not blob:
        return None
    try:
        data = json.loads(blob)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def save_gim_credentials(group: str, token: str, player: str) -> SecretStore:
    """Write the GIM credential blob; returns the store written to (so
    callers can name it in output)."""
    store = default_store()
    blob = json.dumps({"group": group, "token": token, "player": player})
    store.set(GIM_SERVICE, GIM_ACCOUNT, blob, _GIM_LABEL)
    return store


def delete_gim_credentials() -> bool:
    """Remove the stored GIM credentials. Returns ``True`` if any existed."""
    return default_store().delete(GIM_SERVICE, GIM_ACCOUNT)
