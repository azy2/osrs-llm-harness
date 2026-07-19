"""HTTP client and file-based cache for the OSRS Wiki MediaWiki API.

Uses only the Python standard library. All API responses are cached to
disk with a TTL so repeated lookups during a session are instant and
so tests can run offline against cached fixtures.

Design rules:

- **API error responses are never cached.** The MediaWiki API returns
  HTTP 200 with an ``{"error": {...}}`` body for most failures (missing
  pages, bad sections, invalid bucket queries). Caching those poisons
  the cache for the whole TTL, so :class:`WikiError` is raised instead.
- **Redirects are followed** (``redirects=1`` is injected into every
  query/parse request) so aliases like "D scim" resolve to their
  canonical page transparently.
- Responses are fetched gzip-compressed when the server offers it.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_BASE = "https://oldschool.runescape.wiki/api.php"
USER_AGENT = "osrs-wiki-client/2.0 (osrs project; contact: azy)"

#: Default cache lifetime in seconds (1 hour). Wiki data is stable but
#: not static — drop rates get rebalanced and new content ships weekly,
#: so long-lived caches are a correctness hazard. Pass a larger
#: ``cache_ttl`` to :class:`ApiClient`/:class:`Wiki` for offline use.
DEFAULT_CACHE_TTL = 3600

#: Requests that fail with a transient network/HTTP error are retried
#: this many times before :class:`WikiError` is raised.
_MAX_ATTEMPTS = 3
_RETRY_BACKOFF = 1.0  # seconds, doubled per attempt


class WikiError(Exception):
    """Base class for wiki client errors."""


class PageNotFound(WikiError):
    """Raised when a page title does not exist."""


class ApiError(WikiError):
    """Raised when the MediaWiki API returns an ``{"error": ...}`` body.

    ``code`` is the API error code (e.g. ``"missingtitle"``,
    ``"nosuchsection"``); ``info`` is the human-readable message.
    """

    def __init__(self, code: str, info: str) -> None:
        self.code = code
        self.info = info
        super().__init__(f"API error {code}: {info}")


class ApiClient:
    """Low-level MediaWiki API client with on-disk JSON caching.

    Every successful ``get`` result is cached. The cache key is derived
    from the sorted request parameters, so identical queries are free on
    repeat. Error responses are raised, not cached.
    """

    def __init__(
        self,
        cache_dir: str | Path | None = None,
        cache_ttl: float = DEFAULT_CACHE_TTL,
        user_agent: str = USER_AGENT,
        api_base: str = API_BASE,
    ) -> None:
        if cache_dir is None:
            cache_dir = Path(__file__).resolve().parent.parent / "wiki_cache"
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_ttl = cache_ttl
        self.user_agent = user_agent
        self.api_base = api_base

    # ── HTTP ───────────────────────────────────────────────────

    def _build_url(self, params: dict[str, Any]) -> str:
        clean = {k: str(v) for k, v in params.items() if v is not None}
        clean["format"] = "json"
        return self.api_base + "?" + urllib.parse.urlencode(clean)

    def _http_get_once(self, params: dict[str, Any]) -> Any:
        url = self._build_url(params)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept-Encoding": "gzip",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return json.loads(raw.decode("utf-8"))

    def _http_get(self, params: dict[str, Any]) -> Any:
        last_err: Exception | None = None
        for attempt in range(_MAX_ATTEMPTS):
            try:
                return self._http_get_once(params)
            except urllib.error.HTTPError as e:
                # 4xx (except 429) is a client error — not worth retrying.
                if 400 <= e.code < 500 and e.code != 429:
                    raise WikiError(f"HTTP {e.code}: {e.reason}") from e
                last_err = WikiError(f"HTTP {e.code}: {e.reason}")
            except urllib.error.URLError as e:
                last_err = WikiError(f"Network error: {e.reason}")
            except (TimeoutError, json.JSONDecodeError) as e:
                last_err = WikiError(f"Bad response: {e}")
            if attempt < _MAX_ATTEMPTS - 1:
                time.sleep(_RETRY_BACKOFF * (2**attempt))
        assert last_err is not None
        raise last_err

    # ── Cache ──────────────────────────────────────────────────

    def _cache_key(self, params: dict[str, Any]) -> str:
        # Sort params for stable keys, drop format (always json).
        stable = {k: str(v) for k, v in sorted(params.items()) if v is not None}
        raw = json.dumps(stable, sort_keys=True, ensure_ascii=False)
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def _cache_path(self, key: str) -> Path:
        return self.cache_dir / f"api_{key}.json"

    def _cache_read(self, key: str) -> Any | None:
        path = self._cache_path(key)
        if not path.exists():
            return None
        age = time.time() - path.stat().st_mtime
        if age > self.cache_ttl:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None

    def _cache_write(self, key: str, data: Any) -> None:
        path = self._cache_path(key)
        try:
            path.write_text(
                json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
        except OSError:
            pass

    def clear_cache(self) -> int:
        """Delete all cached API responses. Returns the number of files removed."""
        count = 0
        for p in self.cache_dir.glob("api_*.json"):
            try:
                p.unlink()
                count += 1
            except OSError:
                pass
        return count

    # ── Public API ─────────────────────────────────────────────

    @staticmethod
    def _check_error(data: Any) -> None:
        """Raise on an API-level error body (HTTP 200 + ``{"error": ...}``).

        Two shapes exist: the standard ``{"error": {"code":..., "info":...}}``
        and the Bucket extension's ``{"bucketQuery":..., "error": "msg"}``
        where the error is a plain string.
        """
        if isinstance(data, dict) and "error" in data:
            err = data["error"]
            if isinstance(err, dict):
                raise ApiError(str(err.get("code", "unknown")), str(err.get("info", err)))
            raise ApiError("bucket", str(err))

    def get(self, params: dict[str, Any], *, cached: bool = True) -> Any:
        """Make a cached MediaWiki API GET request.

        Args:
            params: API query parameters (without ``format``).
            cached: If True, return a cached response when available.

        Raises:
            ApiError: the API returned an ``{"error": ...}`` body. Error
                responses are never written to the cache.
            WikiError: network/HTTP failure after retries.
        """
        key = self._cache_key(params)
        if cached:
            hit = self._cache_read(key)
            if hit is not None:
                self._check_error(hit)
                return hit
        data = self._http_get(params)
        self._check_error(data)
        self._cache_write(key, data)
        return data
