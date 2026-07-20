"""OS credential store round-trip (osrs_math.credstore).

Uses a throwaway service name so it never touches real GIM credentials.
Skips cleanly where no secret store is usable (headless Linux, CI runners
without a keyring daemon, macOS until a Keychain backend exists).
"""

import pytest

from osrs_math import credstore

SERVICE = "osrs-harness-test"
ACCOUNT = "roundtrip"


def test_store_roundtrip():
    try:
        store = credstore.default_store()
        store.set(SERVICE, ACCOUNT, "s3cret-value", "OSRS Harness test entry")
    except credstore.SecretStoreError as e:
        pytest.skip(f"no usable OS secret store: {e}")
    try:
        assert store.get(SERVICE, ACCOUNT) == "s3cret-value"
        # Overwrite in place
        store.set(SERVICE, ACCOUNT, "overwritten", "OSRS Harness test entry")
        assert store.get(SERVICE, ACCOUNT) == "overwritten"
    finally:
        assert store.delete(SERVICE, ACCOUNT) is True
    assert store.get(SERVICE, ACCOUNT) is None
    assert store.delete(SERVICE, ACCOUNT) is False


def test_missing_credentials_error_points_at_onboarding(monkeypatch):
    """With no args, env, or stored blob, GIMClient names the onboarding script."""
    from osrs_math import groupiron

    for var in ("GIM_GROUP", "GIM_TOKEN", "GIM_PLAYER"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(credstore, "load_gim_credentials", lambda: None)
    with pytest.raises(groupiron.MissingCredentialsError, match="setup.py"):
        groupiron.GIMClient()
