"""Fetches the owner's subscribed playlists from the public KovaaK's webapp API
(names and ids read from the logged-in page) and stores each one's scenarios.

usage: python -I kvk_fetch_playlists.py <folder with names.tsv and ids.txt>
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://kovaaks.com/webapp-backend"
UA = "lakaim/0.1 (personal aim training)"
folder = Path(sys.argv[1])

ids = {}
for part in (folder / "ids.txt").read_text(encoding="utf-8").strip().split(","):
    i, pid = part.split(":")
    ids[int(i)] = int(pid)

rows = []
for line in (folder / "names.tsv").read_text(encoding="utf-8").splitlines():
    i, name, subs = line.split("\t")
    rows.append((int(i), name, int(subs)))


def get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:
            time.sleep(2 + attempt * 3)
    return None


def one(row):
    i, name, subs = row
    want = ids.get(i)
    for q in (name.lower(), name.lower().replace("?", "")):
        d = get(f"{BASE}/playlist/playlists?page=0&max=50&search={urllib.parse.quote(q)}")
        for p in (d or {}).get("data") or []:
            if not p:
                continue
            if (want and p.get("playlistId") == want) or (not want and p.get("playlistName") == name and p.get("subscribers") == subs):
                return i, p
    return i, None


with ThreadPoolExecutor(8) as pool:
    found = dict(pool.map(one, rows))

out = []
for i, name, subs in rows:
    p = found.get(i)
    out.append({
        "index": i,
        "name": name,
        "subscribers": subs,
        "playlistId": p.get("playlistId") if p else ids.get(i),
        "playlistCode": p.get("playlistCode") if p else None,
        "author": (p or {}).get("authorName"),
        "scenarios": [
            {"name": s.get("scenarioName"), "author": s.get("author"), "aimType": s.get("aimType")}
            for s in ((p or {}).get("scenarioList") or [])
        ],
    })
(folder / "playlists.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
ok = sum(1 for o in out if o["scenarios"])
uniq = {s["name"] for o in out for s in o["scenarios"]}
print(f"playlists with scenarios: {ok}/{len(out)}; unique scenarios: {len(uniq)}")
print("no data:", [o["index"] for o in out if not o["scenarios"]])
