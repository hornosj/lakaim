"""The body read: what the HAND did, in words a player uses.

Nobody measures a flick in degrees. A player knows the size of a move on their
mousepad, which part of the arm made it, whether they were quick to react,
whether their hand was tense, whether they clicked too early or too late. This
module turns a session or a match into those facts, deterministic and testable,
for the results screen and for the coach. The research behind every choice is
in docs/research/technique-biomechanics.md:

- **Body part by movement size.** The map fixes how many degrees a move takes;
  the player's sensitivity turns that into centimetres on the pad, and the
  centimetres decide who can make it: the fingers move the mouse ~1.2 cm
  sideways, the wrist ~5 cm (radial/ulnar deviation at a 7–13 cm lever), beyond
  that it is the forearm/arm. So "where the aim breaks" is read per size band.
  This needs the DPI; without it the parts are not shown.
- **Reaction** in milliseconds, which players do know (200–250 ms is a normal
  visual reaction to a target; under ~180 ms is fast).
- **Tension hints.** No mouse can measure grip force, and the simulation showed
  the signature of tension depends on mechanics nobody has measured on a mouse.
  So these are HINTS, phrased as such: a hand that shakes right after a flick
  stops (Viscose's "lockout" after a tension stop), slow moves that come out in
  steps (pressing the mouse into the pad), extra 8–12 Hz tremor while holding
  still, and the mouse jumping when you click (a grip too loose). Thresholds
  are provisional, like the ruler (ADR 0007).
- **Clicks**: shooting while the crosshair is still sliding versus waiting too
  long once on target (hesitating cost more than shooting through in the
  simulation, and is the most common failure in Warburton et al. 2023).
- **Tracking**: behind the target (chasing where it was) or ahead of it
  (betting on where it will be), and late turns.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .kinematics import Kinematics

FINGER_CM = 1.2  # sideways mouse travel the fingers can make on their own
WRIST_CM = 5.0  # ...and the wrist, before the forearm/arm must take over
PARTS = ("fingers", "wrist", "arm")
MIN_PART_MOVES = 6  # fewer than this in a band: not enough to compare it

REACTION_FAST_MS = 180.0
REACTION_SLOW_MS = 260.0

SHAKE_WINDOW_MS = (30.0, 230.0)  # after a flick stops: the hand should be calm here
SHAKE_REVERSALS = 3  # direction flips (above SHAKE_MIN_DEG_S) in that window = a shaky landing
SHAKE_MIN_DEG_S = 8.0
SHAKE_FLICK_MIN_DEG = 2.0  # only real flicks

STEP_WINDOW_MS = 20
STEP_MIN_RATE = 1.5  # counts/ms: below this, zeros come from the counts' quantization, not from the hand
STEP_MAX_DEG_S = 60.0  # slow moves only

FIX_GAP_MS = 300.0  # a move that starts this soon after a flick is its fix (a correction)
SLIDING_DEG_S = 30.0  # the crosshair still sliding at the click
HESITATE_MS = 250.0  # still on the target this long before clicking

# provisional thresholds for the hints (fractions of the moves/windows/clicks)
HINT_SHAKY = 0.25
HINT_STEPPED = 0.18
HINT_TREMOR = 0.45
HINT_CLICK_PUSH_MM = 0.35
PAST_IS_A_HABIT = 0.35
SHORT_IS_A_HABIT = 0.45  # falling short is the right bias; only a lot of it is a problem


@dataclass
class Move:
    deg: float  # size of the move (distance to the target, or the move's own amplitude)
    past: bool | None  # stopped past the target
    short: bool | None  # stopped before it
    fixes: int | None  # corrections after it
    i_end: int | None = None  # grid index where the first movement ended (for the shake check)


# ------------------------------------------------------------------ units


def deg_per_cm(settings: dict | None) -> float | None:
    """Degrees of camera turn per centimetre of mouse travel, from the DPI and the
    degrees per count. None when the DPI is unknown."""
    if not settings:
        return None
    dpi = settings.get("dpi")
    dpc = settings.get("deg_per_count")
    try:
        dpi = float(dpi)
        dpc = float(dpc)
    except (TypeError, ValueError):
        return None
    if not (dpi > 0 and dpc > 0):
        return None
    return dpc * dpi / 2.54


def cm_per_360(settings: dict | None) -> float | None:
    k = deg_per_cm(settings)
    return 360.0 / k if k else None


def part_of(cm: float) -> str:
    return "fingers" if cm <= FINGER_CM else "wrist" if cm <= WRIST_CM else "arm"


def size_word(cm: float) -> str:
    """How a player would call a move of this size."""
    return "tiny" if cm < 0.5 else "small" if cm <= FINGER_CM else "medium" if cm <= WRIST_CM else "big"


def part_band(part: str, dpcm: float) -> dict:
    """The size band of a body part in cm and, at this sensitivity, in degrees."""
    lo, hi = {"fingers": (0.0, FINGER_CM), "wrist": (FINGER_CM, WRIST_CM), "arm": (WRIST_CM, None)}[part]
    return {"cm": [lo, hi], "deg": [round(lo * dpcm, 1), round(hi * dpcm, 1) if hi else None]}


# ------------------------------------------------------------------ moves


def moves_from_bouts(kin: Kinematics, bouts: list, min_deg: float = 1.0) -> list[Move]:
    """Without targets: each intentional movement is a move; the next one, if it
    starts within 300 ms, is its fix — the opposite way means it went past, the
    same way means it fell short."""
    out: list[Move] = []
    vecs = []
    for b in bouts:
        dy = float(kin.yaw[b.i1 - 1] - kin.yaw[b.i0])
        dp = float(kin.pitch[b.i1 - 1] - kin.pitch[b.i0])
        vecs.append((dy, dp))
    gap = int(FIX_GAP_MS * kin.fs / 1000.0)
    for k, b in enumerate(bouts):
        dy, dp = vecs[k]
        a = math.hypot(dy, dp)
        if a < min_deg:
            continue
        past = short = None
        fixes = 0
        if k + 1 < len(bouts) and bouts[k + 1].i0 - b.i1 <= gap:
            ny, np_ = vecs[k + 1]
            na = math.hypot(ny, np_)
            if na < a:  # a smaller follow-up is a correction (a bigger one is a new flick)
                fixes = 1
                same = (ny * dy + np_ * dp) > 0
                past, short = (not same), same
            else:
                past = short = False
        else:
            past = short = False
        out.append(Move(a, past, short, fixes, landing_index(kin, b)))
    return out


def landing_index(kin: Kinematics, b) -> int:
    """Where the ballistic part of a movement ends: the first moment after its peak
    when the speed falls under 15% of the peak. A wobble at the stop keeps the
    speed up and would otherwise be swallowed into the same movement."""
    sp = kin.speed[b.i0 : b.i1]
    if len(sp) < 3:
        return b.i1
    k = int(np.argmax(sp))
    below = np.nonzero(sp[k:] < max(8.0, 0.15 * float(sp[k])))[0]
    return b.i0 + k + (int(below[0]) if len(below) else len(sp) - 1 - k)


def moves_from_trials(trials: list[dict]) -> list[Move]:
    """Trainer flicks measured against their targets (trials.py)."""
    out = []
    for t in trials:
        if not t.get("killed") or t.get("distance_deg") is None:
            continue
        out.append(Move(float(t["distance_deg"]), bool(t.get("overshot_edge")), bool(t.get("undershot")),
                        int(t.get("corrections") or 0)))
    return out


def moves_from_duels(duels: list[dict]) -> list[Move]:
    """Match duels: the flick to the head, where it landed and the corrections."""
    out = []
    for d in duels:
        deg = d.get("flick_deg")
        if deg is None or not math.isfinite(deg) or deg < 0.5:
            continue
        along = d.get("landing_along_deg")
        r = max(float(d.get("head_radius_deg") or 0.3), 0.2)
        past = None if along is None else along > r
        short = None if along is None else along < -r
        out.append(Move(float(deg), past, short, d.get("corrections")))
    return out


def parts(moves: list[Move], dpcm: float | None) -> dict | None:
    """Per body part (by the move's size on the pad): how many moves, and how
    often each went past, fell short or needed fixing."""
    if not dpcm or not moves:
        return None
    rows = {p: [] for p in PARTS}
    for m in moves:
        rows[part_of(m.deg / dpcm)].append(m)
    out = {}
    for p, ms in rows.items():
        if not ms:
            continue
        known = [m for m in ms if m.past is not None]
        fixed = [m for m in ms if m.fixes is not None]
        out[p] = {
            "moves": len(ms),
            "share": len(ms) / len(moves),
            "band": part_band(p, dpcm),
            "past": sum(m.past for m in known) / len(known) if known else None,
            "short": sum(m.short for m in known) / len(known) if known else None,
            "fixed": sum((m.fixes or 0) > 0 for m in fixed) / len(fixed) if fixed else None,
            "clean": sum((not m.past) and (m.fixes or 0) == 0 for m in known) / len(known) if known else None,
        }
    # the part where the aim breaks: the lowest clean rate among parts with enough moves,
    # if it is clearly worse than the best one
    enough = {p: v for p, v in out.items() if v["moves"] >= MIN_PART_MOVES and v["clean"] is not None}
    weakest = None
    if len(enough) >= 2:
        lo = min(enough, key=lambda p: enough[p]["clean"])
        hi = max(enough, key=lambda p: enough[p]["clean"])
        if enough[hi]["clean"] - enough[lo]["clean"] >= 0.15:
            weakest = lo
    # the part that made most moves, only if it clearly dominates (else the moves were spread)
    main = max(out, key=lambda p: out[p]["moves"])
    if out[main]["share"] < 0.45:
        main = None
    return {"by_part": out, "main": main, "weakest": weakest}


FINGER_CM_S = 1.5  # following slower than this fits in the fingers
WRIST_CM_S = 8.0  # ...faster than this, the arm carries it


def pursuit_parts(kin: Kinematics, dpcm: float | None, min_deg_s: float = 4.0) -> dict | None:
    """Tracking: who carries the following, by how fast the hand has to move on
    the pad (slow pursuit fits in the fingers, medium in the wrist, fast in the arm)."""
    if not dpcm:
        return None
    sp = kin.speed / dpcm  # cm/s on the pad
    moving = kin.speed > min_deg_s
    if moving.sum() < kin.fs:  # less than a second of following
        return None
    s = sp[moving]
    shares = {"fingers": float(np.mean(s <= FINGER_CM_S)), "wrist": float(np.mean((s > FINGER_CM_S) & (s <= WRIST_CM_S))),
              "arm": float(np.mean(s > WRIST_CM_S))}
    return {"by_part": {p: {"share": v, "speed_cm_s": [lo, hi]} for (p, v), (lo, hi) in
                        zip(shares.items(), ((0, FINGER_CM_S), (FINGER_CM_S, WRIST_CM_S), (WRIST_CM_S, None)))},
            "main": max(shares, key=shares.get), "weakest": None, "kind": "pursuit",
            "median_cm_s": float(np.median(s))}


def flick_habits(moves: list[Move]) -> dict | None:
    known = [m for m in moves if m.past is not None]
    if len(known) < MIN_PART_MOVES:
        return None
    past = sum(m.past for m in known) / len(known)
    short = sum(m.short for m in known) / len(known)
    fixes = [m.fixes for m in known if m.fixes is not None]
    two_plus = sum(f >= 2 for f in fixes) / len(fixes) if fixes else None
    habit = "past" if past >= PAST_IS_A_HABIT else "short" if short >= SHORT_IS_A_HABIT else None
    return {"moves": len(known), "past": past, "short": short, "two_plus_fixes": two_plus, "habit": habit}


# ------------------------------------------------------------------ reaction


def reaction(values: list[float]) -> dict | None:
    v = [x for x in values if x is not None and math.isfinite(x)]
    if len(v) < 3:
        return None
    med = float(np.median(v))
    band = "fast" if med < REACTION_FAST_MS else "slow" if med > REACTION_SLOW_MS else "normal"
    return {"median_ms": med, "n": len(v), "band": band}


# ------------------------------------------------------------------ tension hints


def _shaky_landings(kin: Kinematics, moves: list[Move]) -> tuple[float | None, int]:
    a = int(SHAKE_WINDOW_MS[0] * kin.fs / 1000.0)
    b = int(SHAKE_WINDOW_MS[1] * kin.fs / 1000.0)
    flags = []
    for m in moves:
        if m.i_end is None or m.deg < SHAKE_FLICK_MIN_DEG:
            continue
        s = slice(m.i_end + a, min(len(kin.t), m.i_end + b))
        n = 0
        for comp in (kin.vyaw[s], kin.vpitch[s]):
            strong = comp[np.abs(comp) > SHAKE_MIN_DEG_S]
            if len(strong) > 1:
                n += int(np.sum(np.diff(np.sign(strong)) != 0))
        flags.append(n >= SHAKE_REVERSALS)
    if len(flags) < MIN_PART_MOVES:
        return None, len(flags)
    return float(np.mean(flags)), len(flags)


def _stepped(kin: Kinematics, mouse: np.ndarray) -> float | None:
    """Slow moves that come out in steps: windows averaging ≥ 1.5 counts/ms where
    the mouse still reports nothing in some milliseconds (beyond quantization)."""
    if mouse is None or len(mouse) < 100:
        return None
    # the polling rate, from FAST moves only (a mouse reports only when it moves, so slow
    # moves have gaps anyway); needs ~1000 Hz, at 125 Hz every ms between reports is "zero"
    dt_all = np.diff(mouse[:, 0])
    counts = np.abs(mouse[1:, 1]) + np.abs(mouse[1:, 2])
    fast = (dt_all > 0) & (counts / np.maximum(dt_all, 1e-9) >= 5)  # ≥ 5 counts per ms between reports
    dt = dt_all[fast]
    dt = dt[dt < 50]
    if len(dt) < 50 or np.median(dt) > 2.0:
        return None
    T = int(kin.t[-1]) + 1
    raw = np.zeros(T)
    idx = np.clip(mouse[:, 0].astype(int), 0, T - 1)
    np.add.at(raw, idx, np.abs(mouse[:, 1]) + np.abs(mouse[:, 2]))
    W = STEP_WINDOW_MS
    nw = T // W
    if nw < 10:
        return None
    win = raw[: nw * W].reshape(nw, W)
    sp = np.interp(np.arange(nw * W, dtype=float), kin.t, kin.speed)  # speed on the 1 ms grid of the counts
    spw = sp.reshape(nw, W).mean(1)
    ok = (win.sum(1) / W >= STEP_MIN_RATE) & (spw < STEP_MAX_DEG_S)
    if ok.sum() < 20:
        return None
    return float(np.mean(win[ok] == 0))


def _click_push_mm(mouse: np.ndarray, clicks: list, dpi: float | None, duration: float) -> tuple[float | None, int]:
    """How far the mouse moves in the 5–30 ms after a click press, beyond what it
    was already doing (raw counts, so no smoothing leaks the click backwards)."""
    if mouse is None or not dpi or len(mouse) < 100:
        return None, 0
    T = int(duration) + 1
    cx = np.zeros(T)
    cy = np.zeros(T)
    idx = np.clip(mouse[:, 0].astype(int), 0, T - 1)
    np.add.at(cx, idx, mouse[:, 1])
    np.add.at(cy, idx, mouse[:, 2])
    out = []
    for c in clicks:
        if c[1] != "down":
            continue
        t = int(c[0])
        if t < 20 or t + 30 >= T:
            continue
        vx, vy = cx[t - 15 : t].sum() / 15.0, cy[t - 15 : t].sum() / 15.0
        px, py = cx[t + 5 : t + 30].sum() - vx * 25, cy[t + 5 : t + 30].sum() - vy * 25
        out.append(math.hypot(px, py) / (dpi / 25.4))
    if len(out) < MIN_PART_MOVES:
        return None, len(out)
    return float(np.median(out)), len(out)


def tension(kin: Kinematics, moves: list[Move], mouse: np.ndarray | None, clicks: list, settings: dict | None,
            tremor_ratio: float | None, duration: float) -> dict:
    """Hints, not a measurement: each one is a sign that often comes with a tense
    (or too loose) grip, and each has other causes too."""
    signs = []
    shaky, n_sh = _shaky_landings(kin, moves)
    if shaky is not None and shaky >= HINT_SHAKY:
        signs.append({"sign": "shaky_landing", "rate": shaky, "n": n_sh})
    stepped = _stepped(kin, mouse) if mouse is not None else None
    if stepped is not None and stepped >= HINT_STEPPED:
        signs.append({"sign": "stepped_moves", "rate": stepped})
    if tremor_ratio is not None and tremor_ratio >= HINT_TREMOR:
        signs.append({"sign": "tremor_holding", "ratio": tremor_ratio})
    dpi = None
    try:
        dpi = float((settings or {}).get("dpi") or 0) or None
    except (TypeError, ValueError):
        dpi = None
    push, n_push = _click_push_mm(mouse, clicks, dpi, duration) if mouse is not None else (None, 0)
    loose = push is not None and push >= HINT_CLICK_PUSH_MM
    tense_signs = [s for s in signs if s["sign"] != "click_push"]
    level = "none" if not tense_signs else "some" if len(tense_signs) == 1 else "several"
    return {
        "level": level,
        "signs": signs,
        "loose_click": {"mm": push, "n": n_push} if loose else None,
        "checked": {"shaky_landing": shaky, "stepped_moves": stepped, "tremor_holding": tremor_ratio, "click_push_mm": push},
        "note": "hints, not a measurement: a mouse cannot measure grip force",
    }


# ------------------------------------------------------------------ clicks and tracking


def clicks_read(kin: Kinematics, clicks: list, static_targets: bool) -> dict | None:
    """Speed of the crosshair at each click and how long it sat still before it.
    Sliding only means something against still targets (against a moving one a
    moving crosshair can be right), so it is withheld otherwise."""
    downs = [c for c in clicks if c[1] == "down" and c[0] > 20]
    if len(downs) < MIN_PART_MOVES:
        return None
    sliding, waits = [], []
    for c in downs:
        j = kin.index(float(c[0]))
        j0 = max(0, j - int(10 * kin.fs / 1000.0))
        sliding.append(float(np.mean(kin.speed[j0 : j + 1])) > SLIDING_DEG_S)
        k = j
        while k > 0 and kin.speed[k] < 8.0:
            k -= 1
        waits.append((j - k) * 1000.0 / kin.fs)
    out = {"clicks": len(downs), "still_before_ms": float(np.median(waits)),
           "hesitating": float(np.mean(np.array(waits) > HESITATE_MS))}
    if static_targets:
        out["sliding"] = float(np.mean(sliding))
    return out


def duel_clicks(duels: list[dict]) -> dict | None:
    """In a match: first shots that left before the crosshair reached the head."""
    shots = [d for d in duels if d.get("shot_before_reach") is not None]
    if len(shots) < MIN_PART_MOVES:
        return None
    early = float(np.mean([bool(d["shot_before_reach"]) for d in shots]))
    return {"clicks": len(shots), "before_reaching": early}


def tracking_read(lead_deg: list[float] | None, radius_deg: float | None, lags_ms: list[float] | None) -> dict | None:
    if not lead_deg or not radius_deg:
        return None
    lead = float(np.median(lead_deg)) / radius_deg  # in target radii: − behind, + ahead
    pattern = "behind" if lead < -0.5 else "ahead" if lead > 0.5 else "on_it"
    out = {"pattern": pattern, "lead_in_radii": lead}
    if lags_ms:
        out["turn_ms"] = float(np.median(lags_ms))
        out["late_turns"] = float(np.mean(np.array(lags_ms) > 350))
    return out


# ------------------------------------------------------------------ assembly


def read(kin: Kinematics, *, settings: dict | None, moves: list[Move], reactions: list[float] | None = None,
         mouse: np.ndarray | None = None, clicks: list | None = None, tremor_ratio: float | None = None,
         duration: float, clicks_static: bool = False, tracking: dict | None = None,
         duel_shots: dict | None = None, shake_moves: list[Move] | None = None) -> dict:
    """`moves` are measured against targets when possible; `shake_moves` are the
    raw movements (with where each one ended), for the shaky-landing hint."""
    dpcm = deg_per_cm(settings)
    out = {
        "cm_per_360": round(360.0 / dpcm, 1) if dpcm else None,
        "parts": parts(moves, dpcm),
        "flicks": flick_habits(moves),
        "reaction": reaction(reactions or []),
        "tension": tension(kin, shake_moves if shake_moves is not None else moves, mouse, clicks or [], settings,
                           tremor_ratio, duration),
        "clicks": duel_shots if duel_shots is not None else (clicks_read(kin, clicks or [], clicks_static) if clicks else None),
        "tracking": tracking,
    }
    if not dpcm:
        out["missing"] = "dpi"
    return out


def session_read(kin: Kinematics, bouts: list, session: dict, analysis: dict, tremor_ratio: float | None) -> dict:
    """The body read of a trainer session, from what analyze() already measured."""
    settings = session.get("settings") or {}
    mouse = np.asarray(session.get("mouse") or [], dtype=float).reshape(-1, 3)
    clicks = session.get("clicks") or []
    duration = float(session.get("duration_ms") or kin.t[-1])
    spec = session.get("spec") or {}
    inter = spec.get("interaction") if spec else ("click" if session.get("scenario") == "flick" else "track")
    trials = analysis.get("trials") or []
    bout_moves = moves_from_bouts(kin, bouts)
    moves = moves_from_trials(trials) if trials else []
    if not moves:
        moves = bout_moves
    reactions = [t.get("reaction_ms") for t in trials if t.get("killed") and not t.get("anticipated")]
    if not reactions:
        rs = (analysis.get("summary") or {}).get("reaction_ms") or {}
        if rs.get("median") is not None and (rs.get("n") or 0) >= 3:
            reactions = [rs["median"]] * int(rs["n"])
    trk = None
    summ = analysis.get("summary") or {}
    if inter == "track":
        lead = summ.get("lead_deg") or {}
        lag = summ.get("reversal_lag_ms") or {}
        r = float(spec.get("radiusDeg") or 0) or None
        if session.get("scenario") == "tracking" and session.get("targets"):
            tg = session["targets"][0]
            from .trials import angular_radius
            r = angular_radius(tg["x"], tg["y"], tg["z"], tg["r"])
        if lead.get("median") is not None and r:
            trk = {"pattern": "behind" if lead["median"] / r < -0.5 else "ahead" if lead["median"] / r > 0.5 else "on_it",
                   "lead_in_radii": lead["median"] / r}
            if lag.get("median") is not None:
                trk["turn_ms"] = lag["median"]
    static = (spec.get("motion") or {}).get("kind") == "static" if spec else session.get("scenario") == "flick"
    res = read(kin, settings=settings, moves=moves if inter != "track" else [], reactions=reactions, mouse=mouse,
               clicks=clicks if inter == "click" else [], tremor_ratio=tremor_ratio, duration=duration,
               clicks_static=static, tracking=trk, shake_moves=bout_moves if inter != "track" else [])
    if inter == "track":
        res["parts"] = pursuit_parts(kin, deg_per_cm(settings))
    return _clean(res)


def match_read(kin: Kinematics, bouts: list, mouse: np.ndarray, clicks: list, duels: list[dict], hold: dict,
               settings: dict | None, duration: float) -> dict:
    """The body read of a recorded match: the duels give the flicks against the
    heads; the bouts give where each flick ended (for the shake check)."""
    moves = moves_from_duels(duels)
    bout_moves = moves_from_bouts(kin, bouts, min_deg=2.0)
    reactions = [d.get("reaction_ms") for d in duels if not d.get("anticipated")]
    presses = [[float(t), "down", -1] for t in clicks] if clicks is not None else []
    res = read(kin, settings=settings, moves=moves, reactions=reactions, mouse=mouse, clicks=presses,
               tremor_ratio=(hold or {}).get("tremor_ratio"), duration=duration, duel_shots=duel_clicks(duels),
               shake_moves=bout_moves)
    follow = [d.get("follow_error_deg") for d in duels if d.get("follow_error_deg") is not None]
    radii = [d.get("head_radius_deg") for d in duels if d.get("follow_error_deg") is not None]
    if len(follow) >= MIN_PART_MOVES:
        rel = float(np.median(np.array(follow) / np.maximum(np.array(radii, dtype=float), 0.2)))
        res["tracking"] = {"strafe_gap_in_heads": rel / 2.0, "n": len(follow)}
    return _clean(res)


def _clean(v):
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, float):
        return None if not math.isfinite(v) else round(v, 3)
    if isinstance(v, (np.floating,)):
        f = float(v)
        return None if not math.isfinite(f) else round(f, 3)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


# ------------------------------------------------------------------ plain words (for the coach)

PART_WORD = {"fingers": "fingers", "wrist": "wrist", "arm": "arm (forearm and shoulder)"}
PART_SIZE = {"fingers": "small moves (under ~1 cm on the pad)", "wrist": "medium moves (~1-5 cm on the pad)",
             "arm": "big moves (over ~5 cm on the pad)"}


def _of(rate: float | None, n: int) -> str:
    if rate is None or not n:
        return "?"
    return f"{round(rate * n)} of {n}"


def facts(read: dict | None) -> list[str]:
    """The body read as short sentences a player understands: counts instead of
    rates, centimetres on the pad instead of degrees, seconds for reaction. The
    coach rewrites them in its own voice; the numbers come from here."""
    if not read or read.get("error"):
        return []
    out: list[str] = []
    cm = read.get("cm_per_360")
    if cm:
        out.append(f"Sensitivity: {cm:.0f} cm for a full 360 turn.")
    parts_ = read.get("parts")
    if parts_ and parts_.get("kind") == "pursuit":
        bp = parts_["by_part"]
        out.append(f"While following the target the hand moved at ~{parts_.get('median_cm_s', 0):.0f} cm/s on the pad: "
                   f"{round(bp['arm']['share'] * 100)}% of the time at arm speed, {round(bp['wrist']['share'] * 100)}% "
                   f"wrist, {round(bp['fingers']['share'] * 100)}% fingers.")
    elif parts_:
        bp = parts_["by_part"]
        main = parts_.get("main")
        if main:
            out.append(f"Most moves were {PART_SIZE[main]}: at this sensitivity that is work for the {PART_WORD[main]}.")
        else:
            out.append("Moves were spread across small (fingers), medium (wrist) and big (arm) sizes.")
        for p in PARTS:
            v = bp.get(p)
            if not v or v["moves"] < MIN_PART_MOVES:
                continue
            bits = []
            if v.get("past") is not None:
                bits.append(f"{_of(v['past'], v['moves'])} went past the target")
            if v.get("short") is not None:
                bits.append(f"{_of(v['short'], v['moves'])} stopped short")
            if v.get("fixed") is not None:
                bits.append(f"{_of(v['fixed'], v['moves'])} needed a fix")
            out.append(f"{p.capitalize()}-sized moves: " + ", ".join(bits) + ".")
        if parts_.get("weakest"):
            w = parts_["weakest"]
            out.append(f"The aim breaks most on {PART_SIZE[w]}: that is where the {PART_WORD[w]} works.")
    elif read.get("missing") == "dpi":
        out.append("DPI unknown: the body part of each move cannot be read (ask the player for their DPI).")
    fl = read.get("flicks")
    if fl:
        n = fl["moves"]
        if fl.get("habit") == "past":
            out.append(f"Flick habit: going past the target ({_of(fl['past'], n)} flicks).")
        elif fl.get("habit") == "short":
            out.append(f"Flick habit: stopping well short ({_of(fl['short'], n)} flicks); a little short is fine, "
                       "this much costs time.")
        elif fl["past"] < 0.2:
            out.append(f"Flicks land well: {_of(fl['past'], n)} past, {_of(fl['short'], n)} short.")
        else:
            out.append(f"{_of(fl['past'], n)} flicks went past the target, {_of(fl['short'], n)} stopped short.")
        if fl.get("two_plus_fixes") is not None and fl["two_plus_fixes"] >= 0.3:
            out.append(f"{_of(fl['two_plus_fixes'], n)} flicks needed two or more fixes (nervous micro-adjusting).")
    rx = read.get("reaction")
    if rx:
        word = {"fast": "fast", "normal": "normal", "slow": "slower than usual"}[rx["band"]]
        out.append(f"Reaction: {rx['median_ms'] / 1000:.2f} s ({word}; 0.20-0.25 s is a normal reaction, "
                   "under 0.18 s is fast).")
    tn = read.get("tension") or {}
    for s in tn.get("signs", []):
        if s["sign"] == "shaky_landing":
            out.append(f"Tension hint: the hand shook right after {_of(s['rate'], s.get('n') or 0)} flicks stopped "
                       "(often a flick braked by tensing up).")
        elif s["sign"] == "stepped_moves":
            out.append(f"Tension hint: slow moves came out in little steps ({round(s['rate'] * 100)}% of the slow "
                       "moments): often the mouse pressed hard into the pad.")
        elif s["sign"] == "tremor_holding":
            out.append("Tension hint: more shake than usual while holding still (the 8-12 Hz tremor a tight grip amplifies).")
    if tn.get("loose_click"):
        out.append(f"Grip hint: the mouse moved ~{tn['loose_click']['mm']:.1f} mm when you clicked (a grip loose enough "
                   "for the click to push the mouse).")
    if tn.get("signs") or tn.get("loose_click"):
        out.append("These are hints from the mouse alone, not a measurement of grip force: confirm with the player.")
    ck = read.get("clicks")
    if ck:
        n = ck["clicks"]
        if ck.get("sliding") is not None and ck["sliding"] >= 0.3:
            out.append(f"{_of(ck['sliding'], n)} shots left while the crosshair was still sliding.")
        if ck.get("hesitating") is not None and ck["hesitating"] >= 0.3:
            out.append(f"{_of(ck['hesitating'], n)} shots waited over a quarter second on the target before clicking "
                       "(hesitating).")
        if ck.get("before_reaching") is not None and ck["before_reaching"] >= 0.3:
            out.append(f"{_of(ck['before_reaching'], n)} first shots left before the crosshair reached the head.")
    tk = read.get("tracking")
    if tk:
        if tk.get("pattern") == "behind":
            out.append("Tracking: the crosshair trails behind the target (chasing where it was instead of matching its speed).")
        elif tk.get("pattern") == "ahead":
            out.append("Tracking: the crosshair runs ahead of the target (betting on where it will go).")
        elif tk.get("pattern") == "on_it":
            out.append("Tracking: the crosshair stays with the target on average.")
        if tk.get("turn_ms") is not None:
            out.append(f"When the target turns, the crosshair takes {tk['turn_ms'] / 1000:.2f} s to come back with it.")
        if tk.get("strafe_gap_in_heads") is not None:
            out.append(f"On strafing enemies, the crosshair sat about {tk['strafe_gap_in_heads']:.1f} head-widths off the head.")
    return out


# ------------------------------------------------------------------ maps by body part

_SIZES: dict | None = None


def map_sizes() -> dict:
    global _SIZES
    if _SIZES is None:
        import json
        from pathlib import Path

        p = Path(__file__).parent / "coach" / "map_sizes.json"
        _SIZES = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _SIZES


def map_demand(map_id: str, cm360: float | None) -> dict | None:
    """What a map asks of the body AT THIS PLAYER'S sensitivity: its typical move
    (median) and its big ones (p90) in centimetres on the pad, and who makes them."""
    m = map_sizes().get(map_id)
    if not m or m.get("median_deg") is None or not cm360:
        return None
    med = m["median_deg"] * cm360 / 360.0
    big = (m.get("p90_deg") or m["median_deg"]) * cm360 / 360.0
    return {"typical_move_cm": round(med, 1), "big_move_cm": round(big, 1), "trains": part_of(med),
            "big_moves_need": part_of(big), "kind": m["need"]}


# ------------------------------------------------------------------ since last time

def _rate(read: dict | None, *path: str) -> float | None:
    v = read
    for k in path:
        if not isinstance(v, dict):
            return None
        v = v.get(k)
    return v if isinstance(v, (int, float)) else None


def since_last(prev: dict | None, cur: dict) -> dict | None:
    """What changed against the previous session of the same scenario, in the
    player's terms. Only changes bigger than the day-to-day wobble are kept, so
    the screen never celebrates noise."""
    if not prev:
        return None
    pb, cb = prev.get("body") or {}, cur.get("body") or {}
    ps, cs = prev.get("score") or {}, cur.get("score") or {}
    items = []

    def add(key, before, after, higher_is_better, min_change, unit):
        if before is None or after is None:
            return
        if abs(after - before) < min_change:
            return
        better = (after > before) if higher_is_better else (after < before)
        items.append({"key": key, "before": round(before, 3), "after": round(after, 3), "better": better, "unit": unit})

    add("kills_per_minute", ps.get("abates_por_minuto"), cs.get("abates_por_minuto"), True,
        0.08 * max(1.0, ps.get("abates_por_minuto") or 0), "per_min")
    add("accuracy", ps.get("acerto"), cs.get("acerto"), True, 0.05, "%")
    add("time_on_target", ps.get("tempo_na_mira"), cs.get("tempo_na_mira"), True, 0.04, "%")
    add("reaction", _rate(pb, "reaction", "median_ms"), _rate(cb, "reaction", "median_ms"), False, 15.0, "ms")
    add("flicks_past", _rate(pb, "flicks", "past"), _rate(cb, "flicks", "past"), False, 0.1, "%")
    add("two_plus_fixes", _rate(pb, "flicks", "two_plus_fixes"), _rate(cb, "flicks", "two_plus_fixes"), False, 0.1, "%")
    pt = (pb.get("tension") or {}).get("signs")
    ct = (cb.get("tension") or {}).get("signs")
    if pt is not None and ct is not None and len(pt) != len(ct):
        items.append({"key": "tension_signs", "before": len(pt), "after": len(ct), "better": len(ct) < len(pt),
                      "unit": "count"})
    w = (pb.get("parts") or {}).get("weakest")
    if w and (cb.get("parts") or {}).get("by_part", {}).get(w):
        add(f"clean_{w}", _rate(pb, "parts", "by_part", w, "clean"), _rate(cb, "parts", "by_part", w, "clean"), True,
            0.1, "%")
    return {"previous": prev.get("session_id"), "changes": items}
