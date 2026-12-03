"""Match recording from the Rust recorder (recorder/) → duels.

A recording is the folder that `lakaim-recorder` writes:

    manifest.json     sens, DPI, FOV, outline color, QPC ↔ clock anchor
    mouse.parquet     Raw Input: ts_qpc, dx, dy, button_flags (1000 Hz or more)
    screen.parquet    one row per screen frame (ts_qpc, ...)
    enemies.parquet   boxes of the outline color: ts_qpc, k, cx, cy, w, h, top, cells
                      (pixels relative to the screen center, +y DOWN)

Everything on the same QPC clock, so the crosshair (the mouse) and the enemy
(the screen) line up by construction. From boxes to duels:

0. Valorant's HUD: fixed parts of the screen (kill feed, minimap, the weapon in
   hand, the kill banner) are cut, and so are frames flooded with the color
   (the scoreboard, full-screen effects). Pieces of the same outline (head and
   torso apart from the legs) are joined into one box.
1. Shape: an enemy is taller than wide and doesn't take half the screen. Cuts
   strips, bars and red text.
2. Tracks: boxes are linked frame to frame in WORLD space (camera angle + the
   box's angle on screen): an enemy standing still in the world stays right
   there when the camera turns.
3. HUD: whatever stays still on the SCREEN while the camera turns is interface,
   not an enemy. Two layers: spots of the screen that keep showing the color
   while the camera turns are masked for the whole match (kill feed, health,
   the weapon in hand: they break a world-space track into short pieces that
   would slip past a per-track check), then the per-track check.
4. Sightings: a track that reappears close to where another vanished, shortly
   after (behind cover, an outline that flickered), is the same enemy, not a
   new duel.
5. Persistence: a duel lasts at least a few frames.
6. Engagement: a duel is an enemy the player reacted to: the crosshair came
   close to its body within the window. Red scenery, the death cam and enemies
   that only crossed the edge of the screen are not duels.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from .kinematics import Kinematics, from_mouse
from .trials import ANTICIPATION_MS, _corrections, _onset, _reversals

LEFT_DOWN = 0x0001
VALORANT_YAW = 0.07  # degrees per count at sens 1

MIN_ASPECT = 1.0  # height / width
MAX_WIDTH_FRAC = 0.25  # of the screen width
LINK_DEG = 3.0  # maximum world jump between neighboring frames of the same track
LINK_GAP_MS = 150.0  # maximum gap in a track (short occlusion, frame without detection)
MIN_TRACK_MS = 80.0
HUD_SCREEN_DEG = 0.6  # a track that moves less than this on screen...
HUD_CAMERA_DEG = 4.0  # ...while the camera turns more than this is HUD
HEAD_FROM_TOP = 0.09  # the head center sits ~9% of the box height down from the top
HEAD_RADIUS = 0.065  # head radius ≈ 6.5% of the body height
WINDOW_MS = 1500.0  # how long after appearing we look at the player's response
OVERSHOOT_AFTER_REACH_MS = 300.0  # overshoot is searched for up to this long after reaching the head
# Static-HUD mask, learned per match (see _static_mask)
STATIC_CELLS_X = 80  # the screen is split into 80 columns (24 px at 1920) and square rows
STATIC_CAMERA_DEG_S = 40.0  # "the camera is turning": faster than this
STATIC_OCCUPANCY = 0.005  # a cell lit in more than 0.5% of the turning frames is HUD
STATIC_KEEP_CENTER = 110.0 / 1920.0  # never mask around the crosshair (tracking keeps the enemy there), fraction of width
STATIC_MIN_FRAMES = 200  # turning frames needed to learn the mask at all
STATIC_MIN_HITS = 60  # ...and at least this many of them (~0.3 s): short recordings have few turning frames

# Valorant's HUD at any resolution, as fractions of the screen (x0, y0, x1, y1), from the
# debug frames of real matches: boxes whose center falls in them are not enemies
VALORANT_HUD = (
    (0.70, 0.00, 1.00, 0.32),  # kill feed (enemy names in red)
    (0.00, 0.00, 0.22, 0.36),  # minimap (enemies are red dots)
    (0.55, 0.60, 1.00, 1.00),  # the weapon in hand (red skins), ammo
    (0.00, 0.80, 1.00, 1.00),  # bottom bar: health, abilities, "SINGLE KILL"
    (0.40, 0.68, 0.60, 0.80),  # the kill banner's skull icon
)
BUSY_FRAME_CELLS = 300  # more color cells than this outside the HUD in one frame: scoreboard (Tab) or a flash
MERGE_GAP_W = 0.35  # pieces of one outline: horizontal gap up to 35% of the wider piece...
MERGE_GAP_H = 0.5  # ...and vertical gap up to 50% of the taller one
SIDES_OVERLAP = 0.6  # side by side: overlapping 60% of the shorter height...
SIDES_GAP_H = 0.6  # ...and apart by up to 60% of the taller height
REJOIN_MS = 600.0  # a track starting this soon after another ended...
REJOIN_DEG = 6.0  # ...this close to where it ended (world) is the same sighting
ENGAGE_MIN_DEG = 1.0  # engaged: the crosshair came within max(this, ...
ENGAGE_BODY_FRAC = 0.5  # ...this fraction of the body height) of the body's center

Progress = Callable[[str, float], None]  # (stage, 0..1 of the whole extraction)


@dataclass
class Recording:
    manifest: dict
    mouse: np.ndarray  # (n, 4): t_ms, dx, dy, button_flags
    frames_ms: np.ndarray  # frame timestamps
    enemies: np.ndarray  # (m, 9): t_ms, k, cx, cy, w, h, top, cells, sw (screen width in that frame)
    width: int
    height: int
    screen_stats: dict = field(default_factory=dict)  # the recorder's screen_stats.json (capture health, color census)


def _qpc_to_ms(ts, manifest: dict) -> np.ndarray:
    return (np.asarray(ts, dtype=np.float64) - manifest["qpc_at_start"]) / manifest["qpc_frequency"] * 1000.0


def load(folder: Path) -> Recording:
    import pyarrow.parquet as pq

    folder = Path(folder)
    man = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    m = pq.read_table(folder / "mouse.parquet").to_pydict()
    mouse = np.column_stack(
        [_qpc_to_ms(m["ts_qpc"], man), m["dx"], m["dy"], m.get("button_flags", [0] * len(m["dx"]))]
    ).astype(float)
    frames = np.array([])
    if (folder / "screen.parquet").exists():
        frames = _qpc_to_ms(pq.read_table(folder / "screen.parquet", columns=["ts_qpc"]).to_pydict()["ts_qpc"], man)
    stats = {}
    if (folder / "screen_stats.json").exists():
        stats = json.loads((folder / "screen_stats.json").read_text(encoding="utf-8"))
    width = int(stats.get("width") or 1920)
    enemies = np.zeros((0, 9))
    if (folder / "enemies.parquet").exists():
        e = pq.read_table(folder / "enemies.parquet").to_pydict()
        if e["ts_qpc"]:
            # since recorder 0.3.0 each box carries the frame's screen width (the
            # monitor can change mid-match); before that, the one in screen_stats
            sw = e.get("sw") or [width] * len(e["ts_qpc"])
            enemies = np.column_stack(
                [_qpc_to_ms(e["ts_qpc"], man), e["k"], e["cx"], e["cy"], e["w"], e["h"], e["top"], e["cells"], sw]
            ).astype(float)
    return Recording(man, mouse, frames, enemies, width, int(stats.get("height") or 1080), stats)


# ------------------------------------------------------------------ duels


@dataclass
class Duel:
    t_appear_ms: float
    duration_ms: float
    # where the enemy appeared relative to the crosshair (degrees; +x right, +y UP)
    offset_yaw: float
    offset_pitch: float
    head_offset_pitch: float  # head height minus crosshair height: the placement error
    flick_deg: float  # distance from the crosshair to the head at the moment it appeared
    head_radius_deg: float
    body_height_deg: float
    enemy_speed_deg_s: float  # the enemy's angular speed in the WORLD (camera motion removed)
    enemy_reversals: int
    reaction_ms: float | None
    anticipated: bool
    reach_ms: float | None  # from appearing until the crosshair reaches the head
    first_shot_ms: float | None
    first_shot_on_body: bool | None
    overshoot_deg: float | None
    likely_kill: bool  # the enemy disappears within 400 ms of a shot on them
    closest_deg: float = float("nan")  # closest the crosshair came to the body's center in the window
    # HOW the hand moved (technique), not only the outcome. See techniques.py for what each one diagnoses.
    peak_speed_deg_s: float | None = None  # peak crosshair speed toward the head (the ballistic phase)
    direction_error_deg: float | None = None  # angle between the first 40 ms of movement and the head
    landing_along_deg: float | None = None  # where the first movement stopped, along the flick: + past the head, − short
    landing_pitch_deg: float | None = None  # ...and its height error: + above the head, − below
    corrections: int | None = None  # submovements after the first one, until the crosshair settles
    settle_ms: float | None = None  # from appearing until the crosshair STAYS on the head (80 ms)
    shot_error_deg: float | None = None  # crosshair to head at the first shot
    shot_pitch_deg: float | None = None  # ...its height part: + crosshair above the head
    shot_rel_speed_deg_s: float | None = None  # crosshair speed relative to the head at the first shot
    shot_before_reach: bool | None = None  # fired before the crosshair ever reached the head
    follow_error_deg: float | None = None  # median crosshair-to-head gap after reaching it, on a moving enemy


@dataclass
class DuelReport:
    duels: list[Duel] = field(default_factory=list)
    candidates: int = 0  # boxes that passed the shape check
    boxes: int = 0  # boxes of the outline color, before any filter
    dropped_shape: int = 0
    dropped_static: int = 0  # boxes on screen spots masked as HUD for this match (fixed zones + learned)
    dropped_busy: int = 0  # boxes in frames flooded with the color (scoreboard, flashes)
    rejoined: int = 0  # tracks joined to an earlier sighting of the same enemy
    dropped_unengaged: int = 0  # sightings the crosshair never came close to (scenery, death cam, edge of screen)
    dropped_hud: int = 0
    dropped_short: int = 0
    quality: dict = field(default_factory=dict)
    # what prevented (or hindered) finding duels, most serious first:
    # [{"code": ..., "message": ...}], human-readable, for the screen
    problems: list[dict] = field(default_factory=list)
    # the hand while HOLDING an angle (still windows of the whole match): tremor and jitter
    hold: dict = field(default_factory=dict)
    # the body read (body.py): body part by move size, reaction, tension hints, clicks
    body: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        from .techniques import diagnose

        d = asdict(self)
        d["summary"] = summarize(self.duels)
        d["technique"] = diagnose(d["duels"], self.hold)
        return d


def _deg_per_count(man: dict) -> float:
    scale = (man.get("sens_scale") or "valorant").lower()
    base = {"valorant": VALORANT_YAW, "cs2": 0.022, "cs": 0.022, "overwatch": 0.0066}.get(scale, VALORANT_YAW)
    return base * float(man.get("sens") or 1.0)


def _pixel_to_deg(px: np.ndarray, width: int, fov_h: float) -> np.ndarray:
    focal = (width / 2.0) / math.tan(math.radians(fov_h / 2.0))
    return np.degrees(np.arctan(px / focal))


def _static_mask(t: np.ndarray, x: np.ndarray, y: np.ndarray, sw: np.ndarray, cam_speed: np.ndarray) -> np.ndarray:
    """Which boxes sit on a screen spot that is HUD in this match.

    A real enemy moves on screen when the camera turns; interface (kill feed,
    health, ability icons, a red weapon skin in hand) stays put. So we count, per
    screen cell, in how many camera-turning frames it held a box; cells above
    STATIC_OCCUPANCY (and their neighbors) are masked. The crosshair area is never
    masked: while tracking, the enemy stays right there as the camera turns.
    `x`, `y` are pixels relative to the screen center; returns True = drop."""
    turning = cam_speed > STATIC_CAMERA_DEG_S
    n_turning = len(np.unique(t[turning]))
    if n_turning < STATIC_MIN_FRAMES:
        return np.zeros(len(t), bool)
    cell = sw / STATIC_CELLS_X
    gx = np.floor(x / cell).astype(np.int64)
    gy = np.floor(y / cell).astype(np.int64)
    span = STATIC_CELLS_X  # enough for any aspect ratio, both signs
    key = (gy + span) * (4 * span) + (gx + 2 * span)
    # each (frame, cell) counted once
    frame_cell = np.unique(np.stack([t[turning], key[turning].astype(float)], 1), axis=0)
    cells, counts = np.unique(frame_cell[:, 1].astype(np.int64), return_counts=True)
    hot = set(cells[counts > max(STATIC_OCCUPANCY * n_turning, STATIC_MIN_HITS)].tolist())
    if not hot:
        return np.zeros(len(t), bool)
    hot |= {c + dy * (4 * span) + dx for c in hot for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
    near_crosshair = np.hypot(x, y) < STATIC_KEEP_CENTER * sw
    return np.isin(key, np.fromiter(hot, np.int64)) & ~near_crosshair


def _hud_and_busy(e: np.ndarray, height_over_width: float) -> tuple[np.ndarray, np.ndarray]:
    """(in a fixed Valorant HUD zone, in a frame flooded with the color), per box."""
    sw = e[:, 8]
    sh = sw * height_over_width
    fx = (e[:, 2] + sw / 2) / sw
    fy = (e[:, 3] + sh / 2) / sh
    hud = np.zeros(len(e), bool)
    for x0, y0, x1, y1 in VALORANT_HUD:
        hud |= (fx >= x0) & (fx <= x1) & (fy >= y0) & (fy <= y1)
    _, inv = np.unique(e[:, 0], return_inverse=True)
    busy = np.bincount(inv, weights=e[:, 7] * ~hud)[inv] > BUSY_FRAME_CELLS
    return hud, busy


def _merge_pieces(e: np.ndarray) -> np.ndarray:
    """Joins, frame by frame, boxes that are pieces of one outline (the detector
    splits an enemy where the outline thins out: head and torso, legs). Without
    this, one enemy becomes two or three tracks and two or three "duels"."""
    if len(e) < 2:
        return e
    e = e[np.argsort(e[:, 0], kind="stable")]
    cut = np.r_[0, np.nonzero(np.diff(e[:, 0]))[0] + 1, len(e)]
    out = []
    for a, b in zip(cut[:-1], cut[1:]):
        if b - a == 1:
            out.append(e[a])
            continue
        boxes = [r.copy() for r in e[a:b]]
        joined = True
        while joined:
            joined = False
            for i in range(len(boxes)):
                for j in range(i + 1, len(boxes)):
                    if _pieces(boxes[i], boxes[j]):
                        boxes[i] = _union(boxes[i], boxes[j])
                        del boxes[j]
                        joined = True
                        break
                if joined:
                    break
        out.extend(boxes)
    return np.array(out)


def _pieces(p: np.ndarray, q: np.ndarray) -> bool:
    # columns: t, k, cx, cy, w, h, top, cells, sw
    gap_x = abs(p[2] - q[2]) - (p[4] + q[4]) / 2
    gap_y = abs(p[3] - q[3]) - (p[5] + q[5]) / 2
    if gap_x <= MERGE_GAP_W * max(p[4], q[4]) and gap_y <= MERGE_GAP_H * max(p[5], q[5]):
        return True  # stacked: head and torso over the legs
    # side by side: the two sides of a thin outline (its 1 px top and bottom fall between
    # the recorder's sampled rows), same height, closer than half a body height
    overlap = min(p[3] + p[5] / 2, q[3] + q[5] / 2) - max(p[3] - p[5] / 2, q[3] - q[5] / 2)
    return overlap >= SIDES_OVERLAP * min(p[5], q[5]) and gap_x <= SIDES_GAP_H * max(p[5], q[5])


def _union(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    x0 = min(p[2] - p[4] / 2, q[2] - q[4] / 2)
    x1 = max(p[2] + p[4] / 2, q[2] + q[4] / 2)
    y0 = min(p[3] - p[5] / 2, q[3] - q[5] / 2)
    y1 = max(p[3] + p[5] / 2, q[3] + q[5] / 2)
    r = p.copy()
    r[1] = min(p[1], q[1])
    r[2], r[3], r[4], r[5] = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    r[6] = y0
    r[7] = p[7] + q[7]
    return r


def _link(rows: np.ndarray) -> list[np.ndarray]:
    """Joins boxes into tracks in WORLD space (columns 6, 7), frame to frame.

    `rows` sorted by time. Only tracks seen in the last LINK_GAP_MS are
    candidates, so the cost follows the boxes on screen, not the whole match."""
    tracks: list[list[int]] = []
    last_t: list[float] = []
    active: list[int] = []
    t, wy, wp = rows[:, 0], rows[:, 6], rows[:, 7]
    for i in range(len(rows)):
        ti = t[i]
        active = [a for a in active if ti - last_t[a] <= LINK_GAP_MS]
        best, best_d = -1, LINK_DEG
        for a in active:
            j = tracks[a][-1]
            if ti <= t[j]:
                continue
            d = math.hypot(wy[i] - wy[j], wp[i] - wp[j])
            if d < best_d:
                best, best_d = a, d
        if best < 0:
            tracks.append([i])
            last_t.append(ti)
            active.append(len(tracks) - 1)
        else:
            tracks[best].append(i)
            last_t[best] = ti
    return [rows[idx] for idx in tracks]


def _filter_boxes(rec: Recording, kin: Kinematics, rep: DuelReport) -> np.ndarray:
    """The boxes that may be enemies (rows of rec.enemies), counting what each filter dropped."""
    e = rec.enemies
    rep.boxes = int(len(e))
    if not len(e):
        return e
    if (rec.manifest.get("game") or "valorant") == "valorant":
        hud, busy = _hud_and_busy(e, rec.height / rec.width)
        rep.dropped_static = int(hud.sum())
        rep.dropped_busy = int((busy & ~hud).sum())
        e = _merge_pieces(e[~hud & ~busy])
    if not len(e):
        return e
    cam_speed = np.interp(e[:, 0], kin.t, kin.speed)
    static = _static_mask(e[:, 0], e[:, 2], e[:, 3], e[:, 8], cam_speed)
    shape = (e[:, 5] >= MIN_ASPECT * e[:, 4]) & (e[:, 4] <= MAX_WIDTH_FRAC * e[:, 8])
    rep.candidates = int(shape.sum())
    rep.dropped_shape = len(e) - rep.candidates
    rep.dropped_static += int((shape & static).sum())
    return e[shape & ~static]


def _to_world(e: np.ndarray, kin: Kinematics, fov: float) -> np.ndarray:
    """Boxes → rows (t, ax, ay, ahead, hdeg, wdeg, world_yaw, world_pitch), sorted by time.

    Everything in degrees: the box's angle on screen and its position in the world,
    with the camera AT THE INSTANT of the frame: in a 200°/s flick, a 1 ms mismatch
    already shifts the enemy half a degree in the world and invents a side switch."""
    if not len(e):
        return np.zeros((0, 8))
    t, cx, cy, w, h, top, sw = e[:, 0], e[:, 2], e[:, 3], e[:, 4], e[:, 5], e[:, 6], e[:, 8]
    cam_y = np.interp(t, kin.t, kin.yaw)
    cam_p = np.interp(t, kin.t, kin.pitch)
    focal = (sw / 2.0) / math.tan(math.radians(fov / 2.0))

    def deg(px: np.ndarray) -> np.ndarray:
        return np.degrees(np.arctan(px / focal))

    ax = deg(cx)
    ay = -deg(cy)  # screen: +y down
    ahead = -deg(top + HEAD_FROM_TOP * h)
    hdeg = deg(cy + h / 2) - deg(cy - h / 2)
    wdeg = deg(cx + w / 2) - deg(cx - w / 2)
    rows = np.column_stack([t, ax, ay, ahead, hdeg, wdeg, cam_y + ax, cam_p + ay])
    return rows[np.lexsort(rows.T[::-1])]


def _sightings(tracks: list[np.ndarray], rep: DuelReport) -> list[np.ndarray]:
    """Joins tracks of the same enemy: one that starts up to REJOIN_MS after another
    ended, within REJOIN_DEG (world) of where it ended, continues that sighting."""
    out: list[np.ndarray] = []
    for tr in sorted(tracks, key=lambda r: r[0, 0]):
        best, best_d = -1, REJOIN_DEG
        for i in range(len(out) - 1, -1, -1):
            last = out[i][-1]
            if tr[0, 0] - last[0] > REJOIN_MS:
                if tr[0, 0] - out[i][0, 0] > 60_000:
                    break  # sorted by start: nothing further back can be recent
                continue
            if tr[0, 0] <= last[0]:
                continue  # overlaps in time: two things on screen at once
            d = math.hypot(tr[0, 6] - last[6], tr[0, 7] - last[7])
            if d < best_d:
                best, best_d = i, d
        if best < 0:
            out.append(tr)
        else:
            out[best] = np.concatenate([out[best], tr])
            rep.rejoined += 1
    return out


def _engaged(d: Duel) -> bool:
    return bool(np.isfinite(d.closest_deg)) and d.closest_deg <= max(ENGAGE_MIN_DEG, ENGAGE_BODY_FRAC * d.body_height_deg)


def _keep_track(tr: np.ndarray, kin: Kinematics, rep: DuelReport) -> bool:
    """Whether a track is a duel; counts why not."""
    dur = tr[-1, 0] - tr[0, 0]
    if dur < MIN_TRACK_MS:
        rep.dropped_short += 1
        return False
    i0, i1 = kin.index(tr[0, 0]), kin.index(tr[-1, 0])
    cam_moved = float(np.hypot(np.ptp(kin.yaw[i0 : i1 + 1]), np.ptp(kin.pitch[i0 : i1 + 1])))
    screen_moved = float(np.hypot(np.ptp(tr[:, 1]), np.ptp(tr[:, 2])))
    if cam_moved > HUD_CAMERA_DEG and screen_moved < HUD_SCREEN_DEG:
        rep.dropped_hud += 1
        return False
    return True


def extract(rec: Recording, progress: Progress | None = None) -> DuelReport:
    say = progress or (lambda stage, frac: None)
    say("reading the mouse", 0.02)
    man = rec.manifest
    dpc = _deg_per_count(man)
    fov = float(man.get("fov_h") or 103.0)
    rep = DuelReport()
    if len(rec.mouse) < 10:
        rep.quality = {"error": "the recording has almost no mouse movement"}
        rep.problems = [{"code": "no_mouse", "message": "The recording has almost no mouse movement: was the recorder "
                         "open during the match?"}]
        rep.quality["problems"] = rep.problems
        return rep
    duration = float(max(rec.mouse[-1, 0], rec.frames_ms[-1] if len(rec.frames_ms) else 0.0)) + 1.0
    kin = from_mouse(rec.mouse[:, :3], dpc, duration)
    clicks = rec.mouse[(rec.mouse[:, 3].astype(int) & LEFT_DOWN) != 0, 0]

    say("finding the HUD", 0.1)
    e = _filter_boxes(rec, kin, rep)
    say("placing the boxes in the world", 0.2)
    rows = _to_world(e, kin, fov)
    say("following each enemy", 0.3)
    tracks = _sightings(_link(rows), rep)

    say("measuring your reactions", 0.6)
    for n, tr in enumerate(tracks):
        if n % 200 == 0:
            say("measuring your reactions", 0.6 + 0.35 * n / max(1, len(tracks)))
        if _keep_track(tr, kin, rep):
            d = _duel([tuple(float(v) for v in r) for r in tr], kin, clicks)
            if _engaged(d):
                rep.duels.append(d)
            else:
                rep.dropped_unengaged += 1

    rep.duels.sort(key=lambda d: d.t_appear_ms)
    say("reading your hand at rest", 0.96)
    rep.hold = hold_stats(kin, rec.mouse)
    from . import body
    from .segments import movement_bouts

    rep.body = body.match_read(kin, movement_bouts(kin), rec.mouse[:, :3], clicks, [asdict(d) for d in rep.duels],
                               rep.hold, {"dpi": man.get("dpi"), "deg_per_count": dpc}, float(kin.t[-1]))
    rep.quality = {
        "mouse_events": int(len(rec.mouse)),
        "frames": int(len(rec.frames_ms)),
        "screen": [rec.width, rec.height],
        "fov_h": fov,
        "deg_per_count": dpc,
        "enemy_color": man.get("enemy_color"),
        "recorder_version": man.get("app_version"),
        **_screen_coverage(rec),
    }
    say("checking the recording", 0.97)
    rep.problems = diagnose(rec, rep)
    rep.quality["problems"] = rep.problems
    say("done", 1.0)
    return rep


# ------------------------------------------------------------- diagnosis

SCREEN_GAP_MS = 1000.0  # no frame for longer than this = the screen was not being captured
# the recorder's same hue range (recorder/crates/vision), for old recordings
HUE_RANGE = {"red": (345.0, 12.0), "purple": (268.0, 305.0), "yellow": (48.0, 66.0)}
HUE_NEAR_DEG = 20.0  # "near the color": up to 20° outside the accepted range
RECORDER_REOPENS = (0, 3, 0)  # from this version on the recorder reopens the screen capture by itself
WHERE_COLOR = "Valorant Settings → General → Accessibility → Enemy Highlight Color"
WHERE_WINDOW = "Valorant Settings → Video → Display Mode → Windowed Fullscreen"


def _version(v) -> tuple[int, ...] | None:
    try:
        return tuple(int(x) for x in str(v).split(".")[:3])
    except ValueError:
        return None  # "synth" and the like


def _screen_coverage(rec: Recording) -> dict:
    """How much of the recording had an image: the screen capture can drop midway
    (screen mode switch) while the mouse keeps recording on its own."""
    f = rec.frames_ms
    end = max(float(rec.mouse[-1, 0]) if len(rec.mouse) else 0.0, float(f[-1]) if len(f) else 0.0)
    if len(f) < 2:
        return {"recording_s": end / 1000.0, "screen_s": 0.0, "screen_last_s": float(f[-1]) / 1000.0 if len(f) else None,
                "screen_coverage": 0.0}
    d = np.diff(f)
    covered = float(d[d <= SCREEN_GAP_MS].sum()) / 1000.0
    return {
        "recording_s": end / 1000.0,
        "screen_s": covered,
        "screen_last_s": float(f[-1]) / 1000.0,
        "screen_coverage": covered / (end / 1000.0) if end > 0 else 0.0,
    }


def _in_hue(h: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return (h >= lo) | (h <= hi) if lo > hi else (h >= lo) & (h <= hi)


def _census_hint(stats: dict, color: str, shade: str) -> str:
    """The recorder's color census (0.3.0+): vivid-color pixels per 10° hue band.
    Tells "the color set in the game is a different one" apart from "the range needs tuning"."""
    hist = np.asarray(stats.get("hue_hist") or [], float)
    check = f" Check the outline color ({WHERE_COLOR}) and the borderless window mode ({WHERE_WINDOW})."
    if len(hist) != 36 or hist.sum() <= 0:
        return check
    lo, hi = stats.get("enemy_hue_range") or HUE_RANGE.get(color, (0.0, 0.0))
    centers = np.arange(36) * 10.0 + 5.0
    inside = _in_hue(centers, lo, hi)
    near = _in_hue(centers, (lo - HUE_NEAR_DEG) % 360, (hi + HUE_NEAR_DEG) % 360) & ~inside
    total, n_in, n_near = hist.sum(), hist[inside].sum(), hist[near].sum()
    if n_near > max(2 * n_in, 0.02 * total):
        peak = int(centers[near][np.argmax(hist[near])])
        return (f" But the screen had plenty of vivid color near {shade} (hue around {peak}°), just outside the range the "
                f"recorder accepts ({lo:.0f}°–{hi:.0f}°): it may be the color calibration. Let Lakaim know, with this recording.")
    if n_in > 0.01 * total:
        return (f" The screen had vivid {shade}, but in patches too small for an outline (fewer than 4 cells of 9 px)."
                f" The enemies were very far away, or the {shade} was part of the map.")
    return f" The screen had almost no vivid {shade}: are the enemy outlines a different color?" + check


def diagnose(rec: Recording, rep: DuelReport) -> list[dict]:
    """Why the recording yielded few (or no) duels, most serious first, in
    sentences the player understands and can act on."""
    from .generator import MIN_DUELS

    out: list[dict] = []
    q, st, man = rep.quality, rec.screen_stats, rec.manifest
    color = man.get("enemy_color")
    shade = color or "?"
    ver = _version(man.get("app_version"))
    old = ver is not None and ver < RECORDER_REOPENS
    total, screen_s, last = q["recording_s"], q["screen_s"], q["screen_last_s"]
    exclusive = man.get("game_window_mode") == "fullscreen"
    fix_mode = (f" Your Valorant was in exclusive fullscreen: switch to a borderless window ({WHERE_WINDOW})."
                if exclusive else f" Play in a borderless window ({WHERE_WINDOW}).")

    if not color:
        out.append({"code": "no_color", "message": "The recording was made without enemy detection (no outline color). "
                    "Record again from the Recorder tab, choosing the color."})
        return out
    if not len(rec.frames_ms):
        err = f" The recorder said: {st['last_error']}." if st.get("last_error") else ""
        out.append({"code": "no_screen", "message": "The screen was not captured: no frames." + err + fix_mode})
        return out
    if total >= 30 and q["screen_coverage"] < 0.5:
        if last is not None and last < 0.5 * total and (old or "reopens" not in st):
            msg = (f"Screen capture stopped at {last:.0f} s of {total:.0f} s of recording, and the rest of the match had no "
                   "image: the mouse recorded on its own. Windows interrupts the capture when the game switches screen mode "
                   "(when opening in fullscreen or on alt-tab)")
            msg += (f", and recorder {man.get('app_version')} gave up the first time. Download the new recorder on this page: "
                    "since 0.3.0 it reopens the capture by itself." if old else ".")
            out.append({"code": "screen_stopped", "message": msg + fix_mode})
        else:
            err = f" Last recorder error: {st['last_error']}." if st.get("last_error") else ""
            out.append({"code": "screen_gaps", "message": (
                f"The screen was only captured for {screen_s:.0f} s of {total:.0f} s of recording.{err} Exclusive "
                "fullscreen may not deliver frames to the recorder." + fix_mode)})

    if rep.boxes == 0:
        out.append({"code": "no_color_seen", "message": f"No {shade} outline seen in {screen_s:.0f} s of screen."
                    + _census_hint(st, color, shade)})
    elif rep.candidates == 0:
        out.append({"code": "no_person_shape", "message": (
            f"We saw {rep.boxes} {shade} boxes, but none shaped like a person (taller than wide): they look like HUD or "
            f"map elements. Check that the enemy outline really is {shade} ({WHERE_COLOR}).")})
    elif not rep.duels:
        out.append({"code": "no_tracks", "message": (
            f"We saw {rep.candidates} person-shaped {shade} boxes, but none became a duel: {rep.dropped_short} "
            f"vanished in under {MIN_TRACK_MS:.0f} ms and {rep.dropped_hud} stayed still on screen while the camera "
            "turned (HUD).")})
    if 0 < len(rep.duels) < MIN_DUELS:
        out.append({"code": "few_duels", "message": (
            f"Only {len(rep.duels)} duel(s) in the match; the generator needs at least {MIN_DUELS}. Record a longer "
            "match (a deathmatch works).")})
    return out


def hold_stats(kin: Kinematics, mouse: np.ndarray) -> dict:
    """The hand while holding an angle: the still windows of the whole match.

    `jitter_deg` is how much the crosshair wanders with the hand "still" (the
    angle minus its own slow drift, RMS); `tremor_ratio` is the 8–12 Hz share of
    that motion, the physiological tremor that a tense grip amplifies. Neither
    measures grip force, but both rise with it. Needs a mouse polling ≥ 500 Hz:
    below that the tremor band is too close to Nyquist and the ratio is withheld."""
    from .measures import tremor
    from .segments import movement_bouts, quiet_windows

    out: dict = {}
    dt = np.diff(mouse[:, 0]) if len(mouse) > 1 else np.array([])
    dt = dt[(dt > 0) & (dt < 50)]
    hz = float(1000.0 / np.median(dt)) if len(dt) else None
    out["mouse_hz"] = hz
    quiet = quiet_windows(kin, movement_bouts(kin))
    long = [q for q in quiet if q.i1 - q.i0 >= int(0.5 * kin.fs)]
    out["still_s"] = float(sum(q.i1 - q.i0 for q in long) / kin.fs)
    if not long:
        return out
    rms = []
    for q in long:
        x = np.arange(q.i1 - q.i0, dtype=float)
        for comp in (kin.yaw[q.slice()], kin.pitch[q.slice()]):
            res = comp - np.polyval(np.polyfit(x, comp, 1), x)
            rms.append(float(np.sqrt(np.mean(res ** 2))))
    out["jitter_deg"] = float(np.median(rms))
    if hz and hz >= 500:
        tr = tremor(kin, long)
        if tr is not None:
            out["tremor_ratio"] = tr.band_power_ratio
            out["tremor_peak_hz"] = tr.peak_freq_hz
    return out


def _duel(tr: list[tuple], kin: Kinematics, clicks: np.ndarray) -> Duel:
    t0 = tr[0][0]
    t_end = tr[-1][0]
    _, ax, ay, ahead, hdeg, wdeg, wy, wp = tr[0]
    i_s = kin.index(t0)
    i_e = kin.index(min(t_end, t0 + WINDOW_MS))
    # direction of the head from the crosshair
    d = np.array([ax, ahead])
    flick = float(np.hypot(*d))
    react = None
    anticipated = False
    if flick > 0.3 and i_e > i_s + 5:
        onset = _onset(kin, i_s, i_e, d / flick, 1.0)
        if onset is not None:
            react = float((onset - i_s) * 1000.0 / kin.fs)
            anticipated = bool(react < ANTICIPATION_MS)
    # when the crosshair reached the head (head position following the track)
    reach = None
    over = None
    head_r = HEAD_RADIUS * hdeg
    track_t = np.array([p[0] for p in tr])
    head_world_yaw = np.array([p[6] for p in tr])
    head_world_pitch = np.array([p[7] - p[2] + p[3] for p in tr])  # the head in world space
    tt_all = kin.t[i_s : i_e + 1]
    gap = np.hypot(kin.yaw[i_s : i_e + 1] - np.interp(tt_all, track_t, head_world_yaw),
                   kin.pitch[i_s : i_e + 1] - np.interp(tt_all, track_t, head_world_pitch))
    hit = np.nonzero(gap <= max(head_r, 0.25))[0]
    if len(hit):
        reach = float(tt_all[hit[0]] - t0)
    body_gap = np.hypot(kin.yaw[i_s : i_e + 1] - np.interp(tt_all, track_t, head_world_yaw),
                        kin.pitch[i_s : i_e + 1] - np.interp(tt_all, track_t, np.array([p[7] for p in tr])))
    closest = float(np.min(body_gap)) if len(body_gap) else float("nan")
    if flick > 0.3 and reach is not None:
        # overshoot: how far the crosshair went past the head IN THE FLICK DIRECTION, measured
        # against the head at that instant (following a strafing enemy is not going past it),
        # from appearing until 300 ms after reaching it (after that it is already tracking)
        u = d / flick
        j_end = min(i_e, kin.index(t0 + reach + OVERSHOOT_AFTER_REACH_MS))
        tt = kin.t[i_s : j_end + 1]
        hy = np.interp(tt, track_t, head_world_yaw)
        hp = np.interp(tt, track_t, head_world_pitch)
        past = (kin.yaw[i_s : j_end + 1] - hy) * u[0] + (kin.pitch[i_s : j_end + 1] - hp) * u[1]
        over = max(0.0, float(np.max(past))) if len(past) else None
    shots = clicks[(clicks >= t0) & (clicks <= t0 + WINDOW_MS)]
    first_shot = on_body = None
    likely_kill = False
    if len(shots):
        ts = float(shots[0])
        first_shot = ts - t0
        j = kin.index(ts)
        by = np.interp(ts, track_t, head_world_yaw)
        bp = np.interp(ts, track_t, np.array([p[7] for p in tr]))
        on_body = bool(abs(kin.yaw[j] - by) <= wdeg / 2 and abs(kin.pitch[j] - bp) <= hdeg / 2)
        likely_kill = bool(on_body and t_end - ts <= 400)
    speed, reversals = _enemy_motion(track_t, np.array([p[6] for p in tr]))
    tech = _technique(kin, i_s, i_e, t0, t_end, d, flick, reach, head_r, track_t, head_world_yaw,
                      head_world_pitch, first_shot, speed)
    return Duel(
        t_appear_ms=t0,
        duration_ms=t_end - t0,
        offset_yaw=ax,
        offset_pitch=ay,
        head_offset_pitch=ahead,
        flick_deg=flick,
        head_radius_deg=head_r,
        body_height_deg=hdeg,
        enemy_speed_deg_s=speed,
        enemy_reversals=reversals,
        reaction_ms=react,
        anticipated=anticipated,
        reach_ms=reach,
        first_shot_ms=first_shot,
        first_shot_on_body=on_body,
        overshoot_deg=over,
        likely_kill=likely_kill,
        closest_deg=closest,
        **tech,
    )


LANDING_LOW_DEG_S = 8.0  # the first movement ends when the speed drops below this (segments.LO_DEG_S)
SETTLE_HOLD_MS = 80.0
SETTLE_NEAR_DEG = 0.5  # the head comes from the box top (±0.2–0.3° of noise): "on the head" needs some slack
FOLLOW_MIN_SPEED = 4.0  # °/s: below this the enemy is standing still and there is nothing to follow
FOLLOW_SPAN_MS = 600.0


def _technique(kin: Kinematics, i_s: int, i_e: int, t0: float, t_end: float, d: np.ndarray, flick: float,
               reach: float | None, head_r: float, track_t: np.ndarray, hy_w: np.ndarray, hp_w: np.ndarray,
               first_shot: float | None, enemy_speed: float) -> dict:
    """The mouse technique inside a duel, measured against the head as it moves.

    The outcome measures above (reaction, reach, overshoot, first shot) say WHAT
    happened; these say HOW the hand did it: a ballistic first movement that lands
    short or long, how many corrections followed, whether the crosshair stopped on
    the head, whether the shot left while the crosshair was still sliding. The
    same definitions the trainer uses against its own targets (trials.py)."""
    out: dict = {}
    if i_e <= i_s + 5:
        return out
    tt = kin.t[i_s : i_e + 1]
    hy = np.interp(tt, track_t, hy_w)
    hp = np.interp(tt, track_t, hp_w)
    gy = kin.yaw[i_s : i_e + 1] - hy
    gp = kin.pitch[i_s : i_e + 1] - hp
    gap = np.hypot(gy, gp)
    near = max(2.0 * head_r, SETTLE_NEAR_DEG)

    if flick > 0.3:
        u = d / flick
        onset = _onset(kin, i_s, i_e, u, 1.0)
        if onset is not None:
            k0 = onset - i_s
            j2 = min(onset + int(40 * kin.fs / 1000.0), i_e)
            mv = np.array([kin.yaw[j2] - kin.yaw[onset], kin.pitch[j2] - kin.pitch[onset]])
            if np.hypot(*mv) > 1e-6:
                c = float(np.dot(mv, u) / np.hypot(*mv))
                out["direction_error_deg"] = math.degrees(math.acos(max(-1.0, min(1.0, c))))
            sp = kin.speed[onset : i_e + 1]
            # the ballistic peak: the main movement toward the head (the same 50%-of-peak anchor as the onset),
            # not whatever the hand did later in the window
            vu = kin.vyaw[onset : i_e + 1] * u[0] + kin.vpitch[onset : i_e + 1] * u[1]
            k50 = int(np.nonzero(vu >= 0.5 * float(np.max(vu)))[0][0])
            peak_k = k50 + int(np.argmax(vu[k50 : k50 + int(150 * kin.fs / 1000.0) + 1]))
            out["peak_speed_deg_s"] = float(vu[peak_k])
            below = np.nonzero(sp[peak_k:] < LANDING_LOW_DEG_S)[0]
            k_land = k0 + peak_k + (int(below[0]) if len(below) else len(sp) - 1 - peak_k)
            k_land = min(k_land, len(gy) - 1)
            # error at the landing: + along the flick = past the head (u points from the crosshair to the head,
            # and the gap is crosshair − head, so going past makes it positive along u)
            out["landing_along_deg"] = float(gy[k_land] * u[0] + gp[k_land] * u[1])
            out["landing_pitch_deg"] = float(gp[k_land])
            settle_end = i_e
            # settled: the crosshair stays near the head for 100 ms
            hold = int(SETTLE_HOLD_MS * kin.fs / 1000.0)
            ok = gap <= near
            run = 0
            for k in range(k0, len(ok)):
                run = run + 1 if ok[k] else 0
                if run >= hold:
                    out["settle_ms"] = float(tt[k - hold + 1] - t0)
                    settle_end = i_s + k - hold + 1
                    break
            out["corrections"] = _corrections(kin, onset, max(onset + 3, settle_end), 1.0)

    if first_shot is not None:
        ts = t0 + first_shot
        j = kin.index(ts)
        k = int(np.clip(j - i_s, 0, len(gy) - 1))
        out["shot_error_deg"] = float(gap[k])
        out["shot_pitch_deg"] = float(gp[k])
        vhy = np.gradient(hy, 1.0 / kin.fs) if len(hy) > 1 else np.zeros_like(hy)
        vhp = np.gradient(hp, 1.0 / kin.fs) if len(hp) > 1 else np.zeros_like(hp)
        out["shot_rel_speed_deg_s"] = float(np.hypot(kin.vyaw[j] - vhy[k], kin.vpitch[j] - vhp[k]))
        out["shot_before_reach"] = bool(reach is None or first_shot < reach)

    if reach is not None and enemy_speed >= FOLLOW_MIN_SPEED:
        a = int(reach * kin.fs / 1000.0)
        b = min(len(gap), a + int(FOLLOW_SPAN_MS * kin.fs / 1000.0), int((t_end - t0) * kin.fs / 1000.0))
        if b - a >= int(150 * kin.fs / 1000.0):
            out["follow_error_deg"] = float(np.median(gap[a:b]))
    return out


ENEMY_GRID_HZ = 200.0
ENEMY_SMOOTH_MS = 40.0


def _enemy_motion(t_ms: np.ndarray, world_yaw: np.ndarray) -> tuple[float, int]:
    """The enemy's speed in the world and how many times they switched direction.

    The track is resampled on a uniform grid and smoothed (40 ms mean): the world
    position adds the crosshair, quantized in counts, to the box, quantized in
    pixels, and that jaggedness at 144 Hz turns into several °/s of speed noise.
    The direction switch uses the same rule as tracking: fast before and after,
    opposite directions, with the threshold relative to the enemy's own speed."""
    if len(t_ms) < 3 or t_ms[-1] <= t_ms[0]:
        return 0.0, 0
    grid = np.arange(t_ms[0], t_ms[-1], 1000.0 / ENEMY_GRID_HZ)
    if len(grid) < 5:
        return 0.0, 0
    y = np.interp(grid, t_ms, world_yaw)
    k = max(1, int(ENEMY_SMOOTH_MS * ENEMY_GRID_HZ / 1000.0))
    ys = np.convolve(np.pad(y, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, mode="valid")
    v = np.gradient(ys, 1.0 / ENEMY_GRID_HZ)
    speed = float(np.median(np.abs(v)))
    flips = _reversals(v, ENEMY_GRID_HZ, min_speed=max(3.0, 0.4 * speed))
    return speed, int(len(flips))


def _med(values) -> float | None:
    v = [x for x in values if x is not None and np.isfinite(x)]
    return float(np.median(v)) if v else None


def summarize(duels: list[Duel]) -> dict:
    if not duels:
        return {"duels": 0}
    return {
        "duels": len(duels),
        "flick_deg": _med(d.flick_deg for d in duels),
        "head_offset_pitch": _med(d.head_offset_pitch for d in duels),  # + = head above the crosshair
        "head_radius_deg": _med(d.head_radius_deg for d in duels),
        "enemy_speed_deg_s": _med(d.enemy_speed_deg_s for d in duels),
        "reaction_ms": _med(d.reaction_ms for d in duels if not d.anticipated),
        "anticipated_rate": float(np.mean([d.anticipated for d in duels])),
        "reach_ms": _med(d.reach_ms for d in duels),
        "first_shot_ms": _med(d.first_shot_ms for d in duels),
        "first_shot_on_body_rate": float(np.mean([d.first_shot_on_body for d in duels if d.first_shot_on_body is not None]))
        if any(d.first_shot_on_body is not None for d in duels)
        else None,
        "overshoot_deg": _med(d.overshoot_deg for d in duels),
        "likely_kill_rate": float(np.mean([d.likely_kill for d in duels])),
        "side_right_rate": float(np.mean([d.offset_yaw > 0 for d in duels])),
    }
