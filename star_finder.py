#!/usr/bin/env python3
"""Recommend crowdsourced shooting stars with minimal OSRSPortal traffic."""

from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, Iterable
import urllib.error
import urllib.request

from osrs_math import GIMClient
from osrswiki import Wiki

STARS_URL = "https://osrsportal.com/activestars-foxtrot"
STARS_REFERER = "https://osrsportal.com/shooting-stars-tracker"
CACHE_TTL_SECONDS = 60
MAX_STALE_SECONDS = 30 * 60
MAX_BACKOFF_SECONDS = 15 * 60


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


# Canonical feed names plus common shorthand/spelling variants.
LOCATION_GROUPS = {
    "fast, free": [
        ("Shilo Village gem mine",),
        ("Theatre of Blood bank", "ToB bank"),
        ("Ardougne Monastery", "Ardougne Monestary"),
        ("Prifddinas Zalcano entrance", "Priffdinnas Zulcano Entrance"),
        ("Lletya", "Lleyta"),
        ("West of Grand Tree", "West of Gnome Stronghold"),
    ],
    "fast": [
        ("Catherby bank",),
        ("Yanille bank",),
        ("Varlamore colosseum entrance bank",),
        ("Taverley house portal",),
        ("Gnome Stronghold spirit tree",),
        ("Draynor Village", "Draynor"),
        ("Al Kharid bank",),
        ("North of Al Kharid PvP Arena", "North of PvP Arena"),
        ("Champions' Guild mine", "Champion's Guild mine"),
        ("Miscellania mine (cip fairy ring)", "Miscellania mine"),
        ("Feldip Hills (aks fairy ring)", "Feldip Hills"),
    ],
    "slow": [
        ("Varrock east bank", "Varrock East Bank"),
        ("East Falador bank", "Falador East Bank"),
        ("West Falador mine",),
        ("Port Piscarilius mine in Kourend", "Port Piscarilius mine"),
        ("Shayzien mine south of Kourend Castle", "Mine southwest of Kourend Castle"),
    ],
}
GROUP_RANK = {
    "current location": 0,
    "fast, free": 1,
    "fast": 2,
    "slow": 3,
    "other": 4,
}
# Travel inconvenience expressed in minutes of expected star lifetime. A tier
# is worth seven minutes, so higher tiers can readily outweigh slower travel.
ROUTE_PENALTY = {"fast, free": 0, "fast": 3, "slow": 7, "other": 35}
LOCATION_PRIORITY: dict[str, tuple[int, str]] = {}
for group, alias_groups in LOCATION_GROUPS.items():
    for aliases in alias_groups:
        for alias in aliases:
            LOCATION_PRIORITY[_key(alias)] = (GROUP_RANK[group], group)


# Coordinates emitted by the open-source Star Calling Assist RuneLite plugin.
# These are used only to recognize that the player is already at a star site.
_LOCATION_COORD_TEXT = """
Rimmington mine|2974|3241
Crafting guild|2940|3280
West Falador mine|2906|3355
East Falador bank|3030|3348
North Dwarven Mine entrance|3018|3443
Taverley house portal|2882|3474
Brimhaven northwest gold mine|2736|3221
Southwest of Brimhaven Poh|2742|3143
Nature Altar mine north of Shilo|2845|3037
Shilo Village gem mine|2827|2999
North Crandor|2835|3296
South Crandor|2822|3238
Al Kharid mine|3296|3298
Al Kharid bank|3276|3164
North of Al Kharid PvP Arena|3351|3281
Nw of Uzer (Eagle's Eyrie)|3424|3160
Nardah bank|3434|2889
Agility Pyramid mine|3316|2867
Desert Quarry mine|3171|2910
Corsair Cove bank|2567|2858
Corsair Resource Area|2483|2886
Myths' Guild|2468|2842
Feldip Hills (aks fairy ring)|2571|2964
Rantz cave|2630|2993
Soul Wars south mine|2200|2792
Fossil Island Volcanic Mine entrance|3818|3801
Fossil Island rune rocks|3774|3814
Mos Le'Harmless west bank|3686|2969
Keldagrim entrance mine|2727|3683
Rellekka mine|2683|3699
Jatizso mine entrance|2393|3814
Neitiznot south of rune rock|2375|3832
Miscellania mine (cip fairy ring)|2528|3887
Lunar Isle mine entrance|2139|3938
Yanille bank|2602|3086
Port Khazard mine|2624|3141
Ardougne Monastery|2608|3233
South of Legends' Guild|2705|3333
Catherby bank|2804|3434
Coal Trucks west of Seers'|2589|3478
Hosidius mine|1778|3493
Port Piscarilius mine in Kourend|1769|3709
Shayzien mine south of Kourend Castle|1597|3648
South Lovakengj bank|1534|3747
Lovakite mine|1437|3840
Arceuus dense essence mine|1760|3853
Mount Karuulm bank|1322|3816
Mount Karuulm mine|1279|3817
Kebos Swamp mine|1210|3651
Chambers of Xeric bank|1258|3564
Varrock east bank|3258|3408
Southeast Varrock mine|3290|3353
Champions' Guild mine|3175|3362
Draynor Village|3094|3235
West Lumbridge Swamp mine|3153|3150
East Lumbridge Swamp mine|3230|3155
Darkmeyer ess. mine entrance|3635|3340
Theatre of Blood bank|3650|3214
Canifis bank|3505|3485
Burgh de Rott bank|3500|3219
Abandoned Mine west of Burgh|3451|3233
West of Grand Tree|2444|3490
Gnome Stronghold spirit tree|2448|3436
Piscatoris (akq fairy ring)|2341|3635
Lletya|2329|3163
Isafdar runite rocks|2269|3158
Prifddinas Zalcano entrance|3274|6055
Arandar mine north of Lletya|2318|3269
Mynydd nw of Prifddinas|2173|3409
Mage of Zamorak mine (lvl 7 Wildy)|3108|3569
Skeleton mine (lvl 10 Wildy)|3018|3593
Hobgoblin mine (lvl 30 Wildy)|3093|3756
Lava maze runite mine (lvl 46 Wildy)|3057|3887
Pirates' Hideout (lvl 53 Wildy)|3049|3940
Mage Arena bank (lvl 56 Wildy)|3091|3962
Wilderness Resource Area|3188|3932
Varlamore South East mine|1742|2954
Varlamore colosseum entrance bank|1771|3102
Mine north-west of hunter guild|1486|3089
Salvager Overlook in Varlamore|1625|3275
Aldarin mine in Varlamore|1421|2873
Custodia Mountains mine|1288|3412
"""
COORDS_BY_KEY: dict[str, tuple[int, int]] = {}
for _line in _LOCATION_COORD_TEXT.strip().splitlines():
    _name, _x, _y = _line.rsplit("|", 2)
    COORDS_BY_KEY[_key(_name)] = (int(_x), int(_y))


@dataclass(frozen=True)
class Star:
    world: int
    tier: int
    age: int
    location: str
    region: str = ""
    scout: str = "anonymous"

    @classmethod
    def from_json(cls, value: dict[str, Any]) -> "Star":
        return cls(
            world=int(value["world"]),
            tier=int(value["tier"]),
            age=int(value["time"]),
            location=str(value["loc"]),
            region=str(value.get("region", "")),
            scout=str(value.get("scout", "anonymous")),
        )


@dataclass(frozen=True)
class WorldInfo:
    members: bool
    activity: str
    total_requirement: int = 0
    dangerous: bool = False


@dataclass(frozen=True)
class RankedStar:
    star: Star
    rank: int
    group: str
    distance: float | None
    estimated_minutes: int
    score: int
    waiting_for_t8: bool = False


def parse_worlds(rows: Iterable[dict[str, str]]) -> dict[int, WorldInfo]:
    worlds: dict[int, WorldInfo] = {}
    for row in rows:
        try:
            world = int(row.get("world", ""))
        except (TypeError, ValueError):
            continue
        activity = row.get("activity", "")
        match = re.search(r"(\d+)\s+skill total", activity, re.IGNORECASE)
        activity_key = activity.casefold().strip()
        worlds[world] = WorldInfo(
            members=row.get("m") == "1",
            activity=activity,
            total_requirement=int(match.group(1)) if match else 0,
            # PvP Arena/Bounty Hunter/Wilderness-PK theme worlds are not
            # globally PvP. Wilderness star sites are filtered separately.
            dangerous=activity_key.startswith("pvp world") or "deadman" in activity_key,
        )
    return worlds


def load_worlds() -> dict[int, WorldInfo]:
    tables = Wiki().tables("World", section="List of worlds")
    if not tables:
        raise RuntimeError("OSRS Wiki returned no world list")
    return parse_worlds(tables[0].to_dicts())


def _is_wilderness(star: Star) -> bool:
    region, location = _key(star.region), _key(star.location)
    return (
        region in {"wildy", "wilderness"}
        or "wildy" in location
        or "wilderness" in location
        or "mage arena" in location
    )


def filter_stars(
    stars: Iterable[Star],
    worlds: dict[int, WorldInfo],
    total_level: int,
    mining_level: int,
    max_age: int,
) -> tuple[list[Star], dict[str, int]]:
    kept: list[Star] = []
    removed = {
        "old": 0,
        "unknown world": 0,
        "free-to-play": 0,
        "dangerous world": 0,
        "total level": 0,
        "mining level": 0,
        "wilderness": 0,
    }
    for star in stars:
        if star.age > max_age:
            removed["old"] += 1
            continue
        world = worlds.get(star.world)
        if world is None:
            removed["unknown world"] += 1
            continue
        if world.dangerous:
            removed["dangerous world"] += 1
            continue
        if not world.members:
            removed["free-to-play"] += 1
            continue
        if world.total_requirement > total_level:
            removed["total level"] += 1
            continue
        waiting_for_t8 = (
            star.tier == 9
            and 80 <= mining_level < 90
            and 6 <= star.age <= 7
        )
        if star.tier * 10 > mining_level and not waiting_for_t8:
            removed["mining level"] += 1
            continue
        if _is_wilderness(star):
            removed["wilderness"] += 1
            continue
        kept.append(star)
    return kept, removed


def rank_stars(
    stars: Iterable[Star],
    position: dict[str, int],
    nearby_radius: int,
    mining_level: int,
) -> list[RankedStar]:
    px, py = position.get("x"), position.get("y")
    ranked: list[RankedStar] = []
    for star in stars:
        key = _key(star.location)
        coords = COORDS_BY_KEY.get(key)
        distance = None
        if coords is not None and px is not None and py is not None:
            distance = math.hypot(px - coords[0], py - coords[1])
        waiting_for_t8 = (
            star.tier == 9
            and 80 <= mining_level < 90
            and 6 <= star.age <= 7
        )
        nearby_override = (
            not waiting_for_t8
            and distance is not None
            and distance <= nearby_radius
            and star.tier >= 3
        )
        if nearby_override:
            rank, group = GROUP_RANK["current location"], "current location"
            penalty = 0
        else:
            rank, group = LOCATION_PRIORITY.get(key, (GROUP_RANK["other"], "other"))
            penalty = ROUTE_PENALTY[group]

        if waiting_for_t8:
            # At six reported minutes, a continuously mined T9 has at most one
            # minute left before becoming a mineable T8.
            wait_minutes = max(0, 7 - star.age)
            estimated_minutes = 8 * 7 - wait_minutes
            display_group = f"wait T8 ({group})"
        else:
            # Each layer lasts seven minutes while mined. Subtracting report
            # age is conservative; an unattended star may have more time left.
            estimated_minutes = max(0, star.tier * 7 - star.age)
            display_group = group
        score = estimated_minutes - penalty
        ranked.append(
            RankedStar(
                star,
                rank,
                display_group,
                distance,
                estimated_minutes,
                score,
                waiting_for_t8,
            )
        )

    def sort_key(item: RankedStar) -> tuple[Any, ...]:
        current = item.group == "current location"
        # Known routes and imminent T8s are always considered before the
        # strongly discouraged catch-all Other category.
        fallback_other = item.rank == GROUP_RANK["other"] and not item.waiting_for_t8
        return (
            0 if current else 2 if fallback_other else 1,
            -item.star.tier if current else -item.score,
            item.star.age if current else -item.star.tier,
            item.rank,
            item.star.age,
            item.star.location.casefold(),
            item.star.world,
        )

    return sorted(ranked, key=sort_key)


def recommendation_count(requested: int, ranked: list[RankedStar]) -> int:
    """Expand to ten when either leading option uses an Other route."""
    leading_has_other = any(
        item.rank == GROUP_RANK["other"] for item in ranked[:2]
    )
    return max(requested, 10) if leading_has_other else requested


def result_payload(
    account: dict[str, Any],
    stars: list[Star],
    eligible: list[Star],
    removed: dict[str, int],
    ranked: list[RankedStar],
    requested_count: int,
    warning: str | None,
) -> dict[str, Any]:
    """Build the stable JSON interface consumed by the Plasma widget."""
    total = sum(skill["level"] for skill in account["skills"].values())
    mining = account["skills"]["Mining"]["level"]
    count = recommendation_count(requested_count, ranked)
    return {
        "account": {
            "username": account["username"],
            "total_level": total,
            "mining_level": mining,
            "position": account["position"],
            "last_updated": account.get("last_updated"),
        },
        "report_count": len(stars),
        "eligible_count": len(eligible),
        "filtered": {name: value for name, value in removed.items() if value},
        "warning": warning,
        "expanded": count > requested_count,
        "stars": [
            {
                "world": item.star.world,
                "tier": item.star.tier,
                "age": item.star.age,
                "estimated_minutes": item.estimated_minutes,
                "score": item.score,
                "route": item.group,
                "location": item.star.location,
                "distance": round(item.distance, 1) if item.distance is not None else None,
                "waiting_for_t8": item.waiting_for_t8,
            }
            for item in ranked[:count]
        ],
    }


def _cache_root() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "osrs-star-finder"


def _read_cache(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("stars"), list):
            return value
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return None


def _write_cache(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


@contextmanager
def _cache_lock(cache_dir: Path):
    lock = cache_dir / "request.lock"
    cache_dir.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 5
    while True:
        try:
            lock.mkdir()
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 30:
                    lock.rmdir()
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() >= deadline:
                raise TimeoutError("another star-finder process holds the request lock")
            time.sleep(0.1)
    try:
        yield
    finally:
        try:
            lock.rmdir()
        except FileNotFoundError:
            pass


def _token(now: float) -> str:
    def encode(value: dict[str, Any]) -> str:
        raw = json.dumps(value, separators=(",", ":")).encode()
        return base64.b64encode(raw).decode()

    return ".".join(
        [
            encode({"alg": "none", "typ": "JWT"}),
            encode({"data": "osrs_stars", "exp": int(now) + 300}),
            "",
        ]
    )


def _request_stars(now: float, opener: Callable[..., Any]) -> list[dict[str, Any]]:
    request = urllib.request.Request(
        STARS_URL,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {_token(now)}",
            "Content-Type": "application/json",
            "Referer": STARS_REFERER,
            "User-Agent": "osrs-star-finder/0.1 (personal utility; max 1 request/minute)",
        },
    )
    with opener(request, timeout=15) as response:
        value = json.loads(response.read())
    if not isinstance(value, list):
        raise RuntimeError("OSRSPortal returned an unexpected response")
    return value


def fetch_stars(
    cache_dir: Path | None = None,
    *,
    now: float | None = None,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> tuple[list[Star], str | None]:
    """Fetch at most once/minute and return reports with cache age applied."""
    current = time.time() if now is None else now
    cache_dir = cache_dir or _cache_root()
    path = cache_dir / "active-stars.json"

    with _cache_lock(cache_dir):
        cached = _read_cache(path)  # Re-read after taking the process lock.
        fetched_at = float(cached.get("fetched_at", 0)) if cached else 0
        next_attempt = float(cached.get("next_attempt", 0)) if cached else 0
        warning = None

        should_fetch = not cached or (
            current - fetched_at >= CACHE_TTL_SECONDS and current >= next_attempt
        )
        if should_fetch:
            try:
                raw_stars = _request_stars(current, opener)
                cached = {
                    "fetched_at": current,
                    "stars": raw_stars,
                    "failures": 0,
                    "next_attempt": 0,
                }
                _write_cache(path, cached)
                fetched_at = current
            except Exception as error:
                if not cached or current - fetched_at > MAX_STALE_SECONDS:
                    raise RuntimeError(f"could not fetch active stars: {error}") from error
                failures = int(cached.get("failures", 0)) + 1
                delay = min(CACHE_TTL_SECONDS * (2 ** (failures - 1)), MAX_BACKOFF_SECONDS)
                if isinstance(error, urllib.error.HTTPError) and error.code == 429:
                    try:
                        delay = max(delay, int(error.headers.get("Retry-After", delay)))
                    except (TypeError, ValueError):
                        pass
                cached["failures"] = failures
                cached["next_attempt"] = current + delay
                _write_cache(path, cached)
                warning = f"using cached stars after fetch failed ({error}); retry in {delay}s"
        elif current - fetched_at >= CACHE_TTL_SECONDS:
            wait = max(0, round(next_attempt - current))
            warning = f"using cached stars during request backoff; retry in {wait}s"

    assert cached is not None
    cache_minutes = max(0, int((current - fetched_at) // 60))
    stars = []
    for value in cached["stars"]:
        adjusted = dict(value)
        adjusted["time"] = int(adjusted["time"]) + cache_minutes
        try:
            stars.append(Star.from_json(adjusted))
        except (KeyError, TypeError, ValueError):
            continue
    return stars, warning


def _format_updated(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        updated = datetime.fromisoformat(value.replace("Z", "+00:00"))
        minutes = int((datetime.now(timezone.utc) - updated).total_seconds() // 60)
        return f"{max(0, minutes)}m ago"
    except ValueError:
        return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recommend active shooting stars")
    parser.add_argument(
        "--max-age",
        type=int,
        default=12,
        help="discard reports older than this many minutes (default: 12)",
    )
    parser.add_argument("--count", type=int, default=3, help="recommendations (default: 3)")
    parser.add_argument(
        "--nearby-radius",
        type=int,
        default=64,
        help="tiles from a star site considered current (default: 64)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit machine-readable recommendations for integrations",
    )
    args = parser.parse_args(argv)
    if args.max_age < 0 or args.count < 1 or args.nearby_radius < 0:
        parser.error("max-age/radius must be non-negative and count must be positive")

    account = GIMClient().fetch()  # One call supplies total level and position.
    total = sum(skill["level"] for skill in account["skills"].values())
    mining = account["skills"]["Mining"]["level"]
    stars, warning = fetch_stars()
    worlds = load_worlds()
    eligible, removed = filter_stars(stars, worlds, total, mining, args.max_age)
    ranked = rank_stars(
        eligible, account["position"], args.nearby_radius, mining
    )

    if args.json:
        print(json.dumps(result_payload(
            account, stars, eligible, removed, ranked, args.count, warning
        )))
        return 0

    position = account["position"]
    updated = _format_updated(account.get("last_updated"))
    print(
        f"{account['username']}: total {total}; Mining {mining}; position "
        f"({position.get('x')}, {position.get('y')}, plane {position.get('plane')})"
        + (f" [{updated}]" if updated else "")
    )
    if warning:
        print(f"Warning: {warning}")
    removed_text = ", ".join(
        f"{name} {count}" for name, count in removed.items() if count
    )
    print(
        f"Eligible reports: {len(eligible)}/{len(stars)}"
        + (f" (filtered: {removed_text})" if removed_text else "")
    )

    if not ranked:
        print("No eligible recent stars found.")
        return 1

    display_count = recommendation_count(args.count, ranked)
    if display_count > args.count:
        print("Showing 10 options because an Other route is in the top two.")
    print()
    print(
        f"{'#':>2}  {'World':>5}  {'Tier':>4}  {'Age':>5}  {'Est.':>5}  "
        f"{'Score':>5}  {'Route':<16}  Location"
    )
    for index, item in enumerate(ranked[:display_count], 1):
        distance = ""
        if item.group == "current location" and item.distance is not None:
            distance = f" ({item.distance:.0f} tiles)"
        print(
            f"{index:>2}  {item.star.world:>5}  T{item.star.tier:<3}  "
            f"{item.star.age:>3}m  {item.estimated_minutes:>3}m  "
            f"{item.score:>5}  {item.group:<16}  {item.star.location}{distance}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
