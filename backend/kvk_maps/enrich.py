"""Merges the scenarios from the subscribed playlists (playlists.json + misses.tsv)
and enriches each one with the public KovaaK's API: leaderboardId, plays,
description, authors, tags, aim type and date.

usage: python -I kvk_enrich.py <kvk-playlists folder>
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://kovaaks.com/webapp-backend"
UA = "lakaim/0.1 (personal aim training)"
folder = Path(sys.argv[1])

playlists = json.loads((folder / "playlists.json").read_text(encoding="utf-8"))
for line in (folder / "misses.tsv").read_text(encoding="utf-8").splitlines():
    i, names = line.split("\t")
    pl = next(p for p in playlists if p["index"] == int(i))
    pl["scenarios"] = [{"name": n.strip(), "author": None, "aimType": None} for n in names.split("|") if n.strip()]
    pl["from_ui"] = True

by_name = defaultdict(lambda: {"playlists": [], "aimType": None, "author": None})
for p in playlists:
    for s in p["scenarios"]:
        e = by_name[s["name"]]
        if p["name"] not in e["playlists"]:
            e["playlists"].append(p["name"])
        e["aimType"] = e["aimType"] or s.get("aimType")
        e["author"] = e["author"] or s.get("author")


def get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:
            time.sleep(2 + 3 * attempt)
    return None


def enrich(name: str) -> tuple[str, dict]:
    out: dict = {}
    d = get(f"{BASE}/scenario/popular?page=0&max=20&scenarioNameSearch={urllib.parse.quote(name)}")
    hit = next((x for x in (d or {}).get("data") or [] if x and x.get("scenarioName") == name), None)
    if hit:
        sc = hit.get("scenario") or {}
        out.update({
            "leaderboardId": hit.get("leaderboardId"),
            "plays": (hit.get("counts") or {}).get("plays"),
            "entries": (hit.get("counts") or {}).get("entries"),
            "authors": sc.get("authors") or [],
            "description": (sc.get("description") or "").strip()[:600],
        })
        det = get(f"{BASE}/scenario/details?leaderboardId={hit['leaderboardId']}")
        if det:
            out["tags"] = [t for t in det.get("tags") or [] if t]
            out["aimTypeDetail"] = det.get("aimType")
            out["created"] = (det.get("created") or "")[:10]
    return name, out


names = sorted(by_name)
print(f"unique scenarios: {len(names)}", flush=True)
with ThreadPoolExecutor(6) as pool:
    done = 0
    for name, extra in pool.map(enrich, names):
        by_name[name].update(extra)
        done += 1
        if done % 100 == 0:
            print(f"  {done}/{len(names)}", flush=True)

rows = [{"name": n, **by_name[n]} for n in names]
(folder / "scenarios.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
found = sum(1 for r in rows if r.get("leaderboardId"))
print(f"with leaderboard: {found}/{len(rows)}; with description: {sum(1 for r in rows if r.get('description'))}; with tags: {sum(1 for r in rows if r.get('tags'))}")
