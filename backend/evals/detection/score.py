"""Scores the match-recording pipeline (lakaim.recording) against hand labels.

The labels mark, on the recorder's debug frames (recorder 0.3.1+, "Save debug
frames"), every living enemy actually on screen. This compares them with what
the pipeline keeps at two points:

- boxes after the box filters (Valorant HUD zones, flooded frames, outline
  pieces, shape, the learned HUD mask): what could be an enemy;
- boxes in sightings that became duels (rejoined tracks, persistence,
  engagement): what the generator and the coach use.

    cd backend
    python -m evals.detection.score <session folder> [labels.jsonl] [--stages] [--fp] [--set=NAME=value ...]

<session folder> is the recorder's local session (it has debug/, enemies.parquet,
mouse.parquet...). Without a labels path it uses labels/<session name>.jsonl.
--stages says, for each labeled enemy, at which step it was lost.
--fp lists the false duel boxes. --set overrides a constant of lakaim.recording
(e.g. --set=ENGAGE_MIN_DEG=1.5) to try a variant without editing the code.

A box "is on" an enemy when its center falls inside the labeled box grown by 15%
+ 6 px (labels are by eye on a 1/3-size image). See docs/design-detection.md.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

from lakaim import recording as R
from lakaim.kinematics import from_mouse

HERE = Path(__file__).parent
SCALE = 3  # debug images are 1/3 of the screen (recorder/crates/capture/src/debug.rs)


def load_labels(path: Path) -> dict[str, dict]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            o = json.loads(line)
            out[o["frame"]] = o
    return out


def frame_time(name: str, rec: R.Recording, first_name: int) -> float:
    """The debug image's time on the recording's clock (ms).

    0.3.2+ names files by the frame's QPC timestamp. 0.3.1 named them by ms since
    the capture loop started, which is when the FIRST debug image was written (the
    first frame), so they are anchored on the first screen frame."""
    n = int(Path(name).stem)
    if n > 10**9:  # QPC
        return (n - rec.manifest["qpc_at_start"]) / rec.manifest["qpc_frequency"] * 1000.0
    return rec.frames_ms[0] + (n - first_name)


def main(argv: list[str]) -> None:
    args = [a for a in argv if not a.startswith("--")]
    for a in argv:
        if a.startswith("--set="):
            k, v = a[len("--set="):].split("=")
            setattr(R, k, float(v))
    session = Path(args[0])
    labels = load_labels(Path(args[1]) if len(args) > 1 else HERE / "labels" / f"{session.name}.jsonl")

    rec = R.load(session)
    man = rec.manifest
    kin = from_mouse(rec.mouse[:, :3], R._deg_per_count(man), float(rec.mouse[-1, 0]) + 1)
    fov = float(man.get("fov_h") or 103.0)
    clicks = rec.mouse[(rec.mouse[:, 3].astype(int) & R.LEFT_DOWN) != 0, 0]
    kept = R._filter_boxes(rec, kin, R.DuelReport())
    tracks = R._sightings(R._link(R._to_world(kept, kin, fov)), R.DuelReport())
    duel_tracks = [tr for tr in tracks if R._keep_track(tr, kin, R.DuelReport())
                   and R._engaged(R._duel([tuple(float(v) for v in r) for r in tr], kin, clicks))]
    duel_rows = np.concatenate(duel_tracks) if duel_tracks else np.zeros((0, 8))
    W, H = rec.width, rec.height
    focal = (W / 2.0) / math.tan(math.radians(fov / 2.0))
    first = min(int(p.stem) for p in (session / "debug").iterdir())
    frames = rec.frames_ms

    st = dict(frames=0, frames_enemy=0, enemies=0, box_tp=0, box_fp=0, box_found=0,
              duel_tp=0, duel_fp=0, duel_found=0)
    fps, lost = [], []
    for name, lab in sorted(labels.items()):
        ts = frame_time(name, rec, first)
        tf = frames[np.argmin(np.abs(frames - ts))]
        if abs(tf - ts) > 15:
            continue
        st["frames"] += 1
        alive = [en for en in lab["enemies"] if en.get("state", "alive") == "alive"]
        lb = []
        for en in alive:
            x0, y0, w, h = en["x"] * SCALE - W / 2, en["y"] * SCALE - H / 2, en["w"] * SCALE, en["h"] * SCALE
            gx, gy = 0.15 * w + 6, 0.15 * h + 6
            lb.append((x0 - gx, y0 - gy, x0 + w + gx, y0 + h + gy))
        st["enemies"] += len(lb)
        st["frames_enemy"] += bool(lb)

        def score(xs, ys, key):
            found = [False] * len(lb)
            for x, y in zip(xs, ys):
                hit = [i for i, b in enumerate(lb) if b[0] <= x <= b[2] and b[1] <= y <= b[3]]
                st[key + ("_tp" if hit else "_fp")] += 1
                for i in hit:
                    found[i] = True
                if not hit and key == "duel":
                    fps.append((name, int((x + W / 2) / SCALE), int((y + H / 2) / SCALE), lab.get("other", "")))
            st[key + "_found"] += sum(found)
            return found

        k = kept[np.abs(kept[:, 0] - tf) < 0.5]
        found_box = score(k[:, 2], k[:, 3], "box")
        d = duel_rows[np.abs(duel_rows[:, 0] - tf) < 0.5]
        score(focal * np.tan(np.radians(d[:, 1])), -focal * np.tan(np.radians(d[:, 2])), "duel")
        if "--stages" in argv:
            raw = rec.enemies[np.abs(rec.enemies[:, 0] - tf) < 0.5]
            for i, b in enumerate(lb):
                if found_box[i]:
                    continue
                in_raw = any(b[0] <= r[2] <= b[2] and b[1] <= r[3] <= b[3] for r in raw)
                lost.append((name, int((b[2] - b[0]) / 1.3), "a box filter" if in_raw else "the recorder's detector"))

    def pct(a, b):
        return f"{100 * a / b:.0f}%" if b else "n/a"

    rep = R.extract(rec)
    print(f"labeled frames {st['frames']}, with a living enemy {st['frames_enemy']}, living enemies {st['enemies']}")
    print(f"boxes after the filters: precision {pct(st['box_tp'], st['box_tp'] + st['box_fp'])} "
          f"({st['box_tp']}/{st['box_tp'] + st['box_fp']})  recall {pct(st['box_found'], st['enemies'])}")
    print(f"boxes in duels:          precision {pct(st['duel_tp'], st['duel_tp'] + st['duel_fp'])} "
          f"({st['duel_tp']}/{st['duel_tp'] + st['duel_fp']})  recall {pct(st['duel_found'], st['enemies'])}")
    print(f"duels {len(rep.duels)} in {rec.mouse[-1, 0] / 60000:.1f} min "
          f"(tracks rejoined {rep.rejoined}, sightings without a reaction {rep.dropped_unengaged})")
    for x in lost:
        print("  lost", x)
    if "--fp" in argv:
        for x in fps:
            print("  false duel box", x)


if __name__ == "__main__":
    main(sys.argv[1:])
