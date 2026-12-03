"""The player's KovaaK's runs (ADR 0023): the `Stats.csv` KovaaK's writes after every run.

The routine is played inside KovaaK's, not on the site, so the site reads what
KovaaK's itself keeps: one file per run in
`steamapps/common/FPSAimTrainer/FPSAimTrainer/stats`, named
`<scenario> - Challenge - 2026.11.22-19.14.41 Stats.csv`. A file has three parts:

- one row per kill (time to kill, shots, hits, overshots);
- the weapon line (shots and hits in all);
- `Key:,value` lines: score, kills, hit and miss counts, average TTK, overshots,
  the sensitivity (scale and value), FOV and the game version.

The date in the name is the player's own clock, so the browser sends its offset
from UTC and every run gets an absolute time (`ts`), the same clock as the
recordings and the routines.
"""

from __future__ import annotations

import calendar
import re
import statistics
import time

from .coach.store import Store

FILE = "kovaaks_runs.jsonl"
NAME_RE = re.compile(r"^(?P<scenario>.+?) - (?P<kind>[^-]+?) - (?P<date>\d{4}\.\d{2}\.\d{2}-\d{2}\.\d{2}\.\d{2}) Stats\.csv$")
MAX_FILES = 60  # per request (the browser sends the folder in batches)
MAX_FILE_BYTES = 400_000


class StatsError(ValueError):
    pass


def _num(v: str | None) -> float | None:
    if v is None:
        return None
    v = v.strip().rstrip("s")
    try:
        return float(v)
    except ValueError:
        return None


def parse(name: str, text: str, tz_offset_min: int = 0) -> dict:
    """One Stats.csv → one run. tz_offset_min is JavaScript's getTimezoneOffset()
    (minutes from local to UTC: 180 in Brasília)."""
    m = NAME_RE.match(name.strip().replace("\\", "/").rsplit("/", 1)[-1])
    if not m:
        raise StatsError(f"{name!r} is not a KovaaK's Stats.csv")
    local = time.strptime(m["date"], "%Y.%m.%d-%H.%M.%S")
    ts = calendar.timegm(local) + int(tz_offset_min) * 60

    kills: list[dict] = []
    weapon: dict = {}
    kv: dict[str, str] = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("Kill #"):
            head = [h.strip() for h in line.split(",")]
            i += 1
            while i < len(lines) and lines[i].strip():
                row = dict(zip(head, (c.strip() for c in lines[i].split(","))))
                kills.append({"ttk": _num(row.get("TTK")), "shots": _num(row.get("Shots")),
                              "hits": _num(row.get("Hits")), "overshots": _num(row.get("OverShots"))})
                i += 1
            continue
        if line.startswith("Weapon,"):
            head = [h.strip() for h in line.split(",")]
            if i + 1 < len(lines):
                row = dict(zip(head, (c.strip() for c in lines[i + 1].split(","))))
                weapon = {"shots": _num(row.get("Shots")), "hits": _num(row.get("Hits"))}
            i += 2
            continue
        if ":," in line:
            k, v = line.split(":,", 1)
            kv[k.strip()] = v.strip()
        i += 1

    if "Score" not in kv:
        raise StatsError(f"{name!r} has no score: not a finished run")
    hits = _num(kv.get("Hit Count")) or weapon.get("hits") or 0.0
    misses = _num(kv.get("Miss Count"))
    shots = (hits + misses) if misses is not None else (weapon.get("shots") or 0.0)
    n_kills = int(_num(kv.get("Kills")) or len(kills))
    ttks = [k["ttk"] for k in kills if k["ttk"] is not None]
    overs = _num(kv.get("Total Overshots"))
    scenario = kv.get("Scenario") or m["scenario"]
    run = {
        "scenario": scenario.strip(),
        "kind": m["kind"].strip(),
        "played_at": time.strftime("%Y-%m-%d %H:%M:%S", local),  # the player's clock
        "ts": ts,
        "score": _num(kv.get("Score")),
        "kills": n_kills,
        "accuracy": round(hits / shots, 4) if shots else None,
        "shots": int(shots),
        "avg_ttk": _num(kv.get("Avg TTK")),
        "median_ttk": round(statistics.median(ttks), 3) if ttks else None,
        "overshots_per_kill": round(overs / n_kills, 2) if overs is not None and n_kills else None,
        "fight_time": _num(kv.get("Fight Time")),
        "sens": {"scale": kv.get("Sens Scale"), "horizontal": _num(kv.get("Horiz Sens")), "fov": _num(kv.get("FOV"))},
        "game_version": kv.get("Game Version"),
        "hash": kv.get("Hash"),
    }
    from .coach import knowledge

    mp = knowledge.find_map(run["scenario"])
    if mp is not None:
        run["map_id"] = mp["id"]
        tech = mp.get("technique_top3")
        run["techniques"] = tech if isinstance(tech, list) else None
    return run


def _key(r: dict) -> str:
    return f"{r['scenario'].lower()}|{r['played_at']}"


def runs(store: Store) -> list[dict]:
    """Every imported run, oldest first."""
    return sorted(store._read(FILE), key=lambda r: r.get("ts") or 0)


def import_files(store: Store, files: list[dict], tz_offset_min: int = 0) -> dict:
    if len(files) > MAX_FILES:
        raise StatsError(f"at most {MAX_FILES} files per request")
    have = {_key(r) for r in store._read(FILE)}
    added, skipped, errors = [], 0, []
    for f in files:
        name, text = str(f.get("name") or ""), f.get("text")
        if not isinstance(text, str) or len(text) > MAX_FILE_BYTES:
            errors.append(f"{name}: empty or too big")
            continue
        try:
            run = parse(name, text, tz_offset_min)
        except StatsError as e:
            errors.append(str(e))
            continue
        k = _key(run)
        if k in have:
            skipped += 1
            continue
        have.add(k)
        store.root.mkdir(parents=True, exist_ok=True)
        store._append(FILE, run)
        added.append(run)
    return {"added": len(added), "skipped": skipped, "errors": errors[:10], "total": len(have)}


def by_scenario(rs: list[dict]) -> list[dict]:
    """Per scenario: how many runs, the first, best and latest score, and the change from
    the first three runs to the latest three (the honest "am I getting better here")."""
    groups: dict[str, list[dict]] = {}
    for r in rs:
        groups.setdefault(r["scenario"], []).append(r)
    out = []
    for name, xs in groups.items():
        xs.sort(key=lambda r: r["ts"])
        scores = [r["score"] for r in xs if r.get("score") is not None]
        if not scores:
            continue
        k = min(3, len(scores) // 2) or 1
        first, last = statistics.mean(scores[:k]), statistics.mean(scores[-k:])
        out.append({
            "scenario": name, "map_id": xs[-1].get("map_id"), "techniques": xs[-1].get("techniques"),
            "runs": len(xs), "first_ts": xs[0]["ts"], "last_ts": xs[-1]["ts"],
            "first": scores[0], "best": max(scores), "last": scores[-1],
            "change": round((last - first) / abs(first), 3) if len(scores) >= 2 and first else None,
            "accuracy_last": xs[-1].get("accuracy"),
            "series": [{"ts": r["ts"], "score": r["score"], "accuracy": r.get("accuracy")} for r in xs],
        })
    out.sort(key=lambda s: (-s["runs"], -s["last_ts"]))
    return out


def in_window(rs: list[dict], start: float | None, end: float | None) -> list[dict]:
    return [r for r in rs if (start is None or r["ts"] >= start) and (end is None or r["ts"] <= end)]


def map_progress(rs: list[dict], scenario: str, start: float | None, end: float | None) -> dict | None:
    """How one map went inside a window (a routine): runs, first, best, latest, change."""
    xs = [r for r in in_window(rs, start, end) if r["scenario"].lower() == scenario.lower().strip()
          and r.get("score") is not None]
    if not xs:
        return None
    first, last, best = xs[0]["score"], xs[-1]["score"], max(r["score"] for r in xs)
    return {"scenario": xs[0]["scenario"], "runs": len(xs), "first": first, "best": best, "last": last,
            "change": round((best - first) / abs(first), 3) if len(xs) >= 2 and first else None,
            "accuracy_first": xs[0].get("accuracy"), "accuracy_last": xs[-1].get("accuracy")}
