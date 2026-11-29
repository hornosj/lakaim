"""The ruler's REAL anchor: the Voltaic S5 benchmarks on KovaaK's.

The Lakaim ruler (ruler.py) is provisional: it was born from simulated players.
Whoever links their Steam account brings their OFFICIAL energy on the Voltaic
benches, and each skill's energy in Lakaim starts from there (see `calibrate`).

The API is the kovaaks.com webapp's: open, undocumented, the same one aimscope
already used (verified again on 2026-11-24):

    GET https://kovaaks.com/webapp-backend/benchmarks/player-progress-rank-benchmark
        ?benchmarkId=<432|431|427>&steamId=<steamID64>

    {overall_rank, ranks: [{name: "No Rank"}, {name: "PLATINUM"}, ...],
     categories: {"Dynamic Clicking": {category_rank, scenarios: {
         "VT Pasu Intermediate S5": {score: ×100, scenario_rank, rank_maxes: [4 thresholds]}}}}}

Energy like Voltaic's: each threshold is worth the rank's energy (Iron 100 …
Celestial 1200); between thresholds, linear interpolation; the subcategory is
worth its best scenario, and the skill is worth the best of the three benches.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from typing import Callable

from .ruler import FAMILIES, RANKS

BASE = "https://kovaaks.com/webapp-backend"
BENCHMARKS = {"novato": 432, "intermediario": 431, "avancado": 427}  # Voltaic S5 Novice / Intermediate / Advanced
UA = "lakaim/0.1 (personal aim training)"
TTL_S = 3600
MAX_OFFSET = 300.0  # the anchor never shifts the ruler by more than 3 ranks

# Voltaic subcategory -> catalog family (the same order as catalog.ts)
CATEGORY_FAMILY = {
    "Dynamic Clicking": "faisca", "Static Clicking": "grade", "Linear Clicking": "trilho",
    "Precise Tracking": "fio", "Reactive Tracking": "vespa", "Control Tracking": "orbita",
    "Speed Switching": "relampago", "Evasive Switching": "esquiva", "Stability Switching": "ricochete",
}
_RANK_INDEX = {n.upper(): i for i, n in enumerate(RANKS)}

Fetch = Callable[[str, dict], dict | None]
_cache: dict[str, tuple[float, dict]] = {}


def _http_json(url: str, params: dict) -> dict | None:
    q = url + "?" + urllib.parse.urlencode(params)
    hit = _cache.get(q)
    if hit and time.time() - hit[0] < TTL_S:
        return hit[1]
    try:
        req = urllib.request.Request(q, headers={"user-agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.load(r)
    except Exception:  # noqa: BLE001 — offline or API down: carry on without an anchor
        return hit[1] if hit else None
    _cache[q] = (time.time(), body)
    return body


def resolve_steam_id(text: str, fetch_text: Callable[[str], str | None] | None = None) -> str | None:
    """Raw steamID64, /profiles/<id> URL, /id/<vanity> URL or the bare vanity name."""
    s = (text or "").strip()
    if re.fullmatch(r"\d{17}", s):
        return s
    m = re.search(r"steamcommunity\.com/profiles/(\d{17})", s)
    if m:
        return m.group(1)
    m = re.search(r"steamcommunity\.com/id/([^/?\s]+)", s)
    vanity = m.group(1) if m else (s if s and "/" not in s and re.fullmatch(r"[\w-]{2,64}", s) else None)
    if not vanity:
        return None
    get = fetch_text or _steam_xml
    body = get(vanity) or ""
    m = re.search(r"<steamID64>(\d{17})</steamID64>", body)
    return m.group(1) if m else None


def _steam_xml(vanity: str) -> str | None:
    try:
        url = f"https://steamcommunity.com/id/{urllib.parse.quote(vanity)}/?xml=1"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": UA}), timeout=15) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None


def scenario_energy(score: float | None, thresholds: list[float], rank_energies: list[float]) -> float | None:
    """Score (already in game units) -> energy, like the Voltaic spreadsheet."""
    if not score or score <= 0 or len(thresholds) < 2:
        return None
    t, e = thresholds, rank_energies
    if score < t[0]:
        step = t[1] - t[0]
        return max(e[0] - 100.0, e[0] - 100.0 * (t[0] - score) / step)
    for i in range(len(t) - 1):
        if score < t[i + 1]:
            return e[i] + (e[i + 1] - e[i]) * (score - t[i]) / (t[i + 1] - t[i])
    step = t[-1] - t[-2]
    return min(e[-1] + 100.0, e[-1] + 100.0 * (score - t[-1]) / step)


def shape(body: dict) -> dict[str, dict]:
    """A benchmark response -> {family: {energy, scenarios: [...]}}."""
    names = [r.get("name", "").upper() for r in (body.get("ranks") or [])[1:]]
    rank_energies = [100.0 * (_RANK_INDEX[n] + 1) for n in names if n in _RANK_INDEX]
    out: dict[str, dict] = {}
    for cat, c in (body.get("categories") or {}).items():
        fam = CATEGORY_FAMILY.get(cat)
        if not fam:
            continue
        rows = []
        for name, s in (c.get("scenarios") or {}).items():
            score = (s.get("score") or 0) / 100.0
            en = scenario_energy(score, [float(x) for x in s.get("rank_maxes") or []], rank_energies)
            rows.append({"scenario": name, "score": score or None, "energy": None if en is None else round(en, 1)})
        played = [r["energy"] for r in rows if r["energy"] is not None]
        out[fam] = {"category": cat, "energy": max(played) if played else None, "scenarios": rows}
    return out


def fetch_bench(steam_id: str, fetch: Fetch | None = None) -> dict:
    """The three Voltaic S5 benches -> energy per family (the best among them)."""
    get = fetch or _http_json
    benches, energies = {}, {f: None for f in FAMILIES}
    for tier, bid in BENCHMARKS.items():
        body = get(BASE + "/benchmarks/player-progress-rank-benchmark", {"benchmarkId": bid, "steamId": steam_id})
        if not body or "categories" not in body:
            continue
        shaped = shape(body)
        benches[tier] = shaped
        for fam, row in shaped.items():
            if row["energy"] is not None and (energies[fam] is None or row["energy"] > energies[fam]):
                energies[fam] = row["energy"]
    return {"steam_id": steam_id, "energies": energies, "benches": benches,
            "played": sum(1 for v in energies.values() if v is not None), "fetched_at": time.time()}


def calibrate(lakaim: dict[str, float | None], bench: dict[str, float | None]) -> dict[str, float]:
    """Offset per skill: bench energy − energy measured in Lakaim at the same
    time (clamped to ±300). Added to the following measurements, it makes the
    progress in Lakaim start from the player's official ruler."""
    out = {}
    for f in FAMILIES:
        a, b = lakaim.get(f), bench.get(f)
        if a is not None and b is not None:
            out[f] = float(max(-MAX_OFFSET, min(MAX_OFFSET, b - a)))
    return out
