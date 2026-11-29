"""Per-target analysis. The browser trainer knows WHERE each target is, so the
measures are taken against the real target (in aimscope, the KovaaK's target was
estimated).

Coordinates: (yaw, pitch) in degrees. For directions and projections we use the
local tangent plane, with yaw shrunk by the cosine of the target's pitch; for
scalar distances, the true angular separation.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from scipy.signal import find_peaks

from .kinematics import Kinematics
from .measures import sparc
from .segments import HI_DEG_S, LO_DEG_S, Bout

# From the target on screen to the muscle takes ~100 ms at least. Movement
# toward the target that starts earlier is not a reaction: it is a guess
# (anticipation). In the 1st real session, 55 of 80 flicks left before 100 ms
# toward the CENTER of the wall, not toward the target.
ANTICIPATION_MS = 100
ONSET_FRACTION = 0.10  # the onset is where the speed toward the target exceeds 10% of the peak
ONSET_FLOOR_DEG_S = 2.0  # ... and from there it walks down the ramp to its foot, above tremor
DIRECTION_WINDOW_MS = 40
REALIGN_MAX_MS = 600
REALIGN_MIN_SPEED = 10.0  # deg/s


def target_angles(x: float, y: float, z: float) -> tuple[float, float]:
    yaw = math.degrees(math.atan2(x, z))
    pitch = math.degrees(math.atan2(y, math.hypot(x, z)))
    return yaw, pitch


def angular_radius(x: float, y: float, z: float, r: float) -> float:
    return math.degrees(math.asin(min(1.0, r / math.sqrt(x * x + y * y + z * z))))


def great_circle(yaw1, pitch1, yaw2, pitch2):
    """Angular separation (degrees); accepts arrays."""
    y1, p1, y2, p2 = map(np.radians, (yaw1, pitch1, yaw2, pitch2))
    c = np.sin(p1) * np.sin(p2) + np.cos(p1) * np.cos(p2) * np.cos(y1 - y2)
    return np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))


# ------------------------------------------------------------------- flick


@dataclass
class FlickTrial:
    id: int
    killed: bool
    distance_deg: float
    target_radius_deg: float
    reaction_ms: float | None
    anticipated: bool
    time_to_kill_ms: float | None
    direction_error_deg: float | None
    overshoot_deg: float | None
    overshot_edge: bool
    undershot: bool
    primary_end_error_deg: float | None
    corrections: int
    misses: int
    efficiency: float | None
    sparc: float | None


def _onset(kin: Kinematics, i_s: int, i_e: int, u: np.ndarray, cosk: float) -> int | None:
    """Onset of the movement TOWARD THE TARGET after the spawn.

    The hand is almost never still when the target spawns: in a fast flick it
    is still sliding from the previous kill. So the onset is measured on the
    velocity component in the target's direction (moving away or across does
    not count), starting from the main flick (50% of the peak) and walking back
    to 10% of the peak. If the hand was already heading to the target at the
    spawn, the onset is the spawn itself (anticipation).
    """
    vu = kin.vyaw[i_s : i_e + 1] * cosk * u[0] + kin.vpitch[i_s : i_e + 1] * u[1]
    peak = float(np.max(vu)) if len(vu) else 0.0
    if peak < HI_DEG_S:
        return None
    level = max(LO_DEG_S, ONSET_FRACTION * peak)
    k = int(np.nonzero(vu >= 0.5 * peak)[0][0])
    while k > 0 and vu[k - 1] > level:
        k -= 1
    # 10% of a 230°/s flick is still 23°/s: walk down the ramp to its foot
    while k > 0 and ONSET_FLOOR_DEG_S < vu[k - 1] < vu[k]:
        k -= 1
    return i_s + k


# A correction is a submovement that really MOVES the crosshair. Tremor makes
# the speed oscillate (±4 counts give 7°/s peaks), but it moves hundredths of a
# degree; the correction of a flick that overshot the target moves degrees.
SUBMOVE_MIN_DEG_S = 3.0
SUBMOVE_PROMINENCE_DEG_S = 2.0
# A real submovement rises from near zero (prominence ≈ height); the tremor
# ripple on top of a 25°/s correction has a prominence of 2–4°/s.
SUBMOVE_RELATIVE_PROMINENCE = 0.3
SUBMOVE_MIN_GAP_MS = 20
CORRECTION_MIN_DEG = 0.2


def _corrections(kin: Kinematics, onset: int, i_e: int, cosk: float) -> int:
    """Submovements after the first one, from movement onset to the kill.

    The speed profile is cut at the minima between peaks; each piece is a
    submovement. It counts the ones that move the crosshair (NET displacement,
    from the start to the end of the piece) at least CORRECTION_MIN_DEG: the
    back-and-forth of tremor adds path length but goes nowhere.
    """
    seg = kin.speed[onset : i_e + 1]
    if len(seg) < 3:
        return 0
    peaks, props = find_peaks(
        seg,
        height=SUBMOVE_MIN_DEG_S,
        prominence=SUBMOVE_PROMINENCE_DEG_S,
        distance=max(1, int(SUBMOVE_MIN_GAP_MS * kin.fs / 1000.0)),
    )
    keep = props["prominences"] >= SUBMOVE_RELATIVE_PROMINENCE * props["peak_heights"]
    peaks = peaks[keep]
    if len(peaks) == 0:
        return 0
    cuts = [0]
    for a, b in zip(peaks[:-1], peaks[1:]):
        cuts.append(int(a + np.argmin(seg[a:b])))
    cuts.append(len(seg))
    x = kin.yaw[onset : i_e + 1] * cosk
    y = kin.pitch[onset : i_e + 1]
    moved = [
        math.hypot(x[cuts[k + 1] - 1] - x[cuts[k]], y[cuts[k + 1] - 1] - y[cuts[k]]) for k in range(len(peaks))
    ]
    return max(0, sum(m >= CORRECTION_MIN_DEG for m in moved) - 1)


def flick_trial(kin: Kinematics, bouts: list[Bout], target: dict, clicks: list) -> FlickTrial:
    s = float(target["spawn_ms"])
    e = float(target["end_ms"]) if target.get("end_ms") is not None else float(kin.t[-1])
    killed = bool(target.get("killed"))
    ty, tp = target_angles(target["x"], target["y"], target["z"])
    r_ang = angular_radius(target["x"], target["y"], target["z"], target["r"])
    i_s, i_e = kin.index(s), kin.index(e)
    i_e = max(i_e, i_s + 1)

    cosk = math.cos(math.radians(tp))
    px = kin.yaw[i_s : i_e + 1] * cosk
    py = kin.pitch[i_s : i_e + 1]
    tx, tyy = ty * cosk, tp
    d_vec = np.array([tx - px[0], tyy - py[0]])
    d_plane = float(np.hypot(*d_vec))
    distance = float(great_circle(kin.yaw[i_s], kin.pitch[i_s], ty, tp))
    misses = sum(1 for c in clicks if c[1] == "down" and c[2] == -1 and s < c[0] <= e)

    base = dict(
        id=int(target["id"]),
        killed=killed,
        distance_deg=distance,
        target_radius_deg=r_ang,
        time_to_kill_ms=(e - s) if killed else None,
        misses=misses,
    )
    if d_plane < 1e-6:
        return FlickTrial(**base, reaction_ms=None, anticipated=False, direction_error_deg=None,
                          overshoot_deg=None, overshot_edge=False, undershot=False,
                          primary_end_error_deg=None, corrections=0, efficiency=None, sparc=None)

    u = d_vec / d_plane
    proj = (px - px[0]) * u[0] + (py - py[0]) * u[1]
    overshoot = max(0.0, float(np.max(proj)) - d_plane)
    path = float(np.sum(np.hypot(np.diff(px), np.diff(py))))
    efficiency = min(1.0, d_plane / path) if path > 0 else None

    onset = _onset(kin, i_s, i_e, u, cosk)
    reaction = anticipated = None
    direction_err = primary_end = spc = None
    undershot = False
    corrections = 0
    if onset is not None:
        reaction = (onset - i_s) * 1000.0 / kin.fs
        anticipated = reaction < ANTICIPATION_MS
        j2 = min(onset + int(DIRECTION_WINDOW_MS * kin.fs / 1000.0), i_e)
        mv = np.array([kin.yaw[j2] - kin.yaw[onset], kin.pitch[j2] - kin.pitch[onset]]) * [cosk, 1.0]
        if np.hypot(*mv) > 1e-6:
            cosang = float(np.dot(mv, u) / np.hypot(*mv))
            direction_err = math.degrees(math.acos(max(-1.0, min(1.0, cosang))))

        window = [b for b in bouts if b.i1 > onset and b.i0 <= i_e]
        primary = next((b for b in window if b.i0 <= onset < b.i1), window[0] if window else None)
        if primary is not None:
            k = min(primary.i1 - 1, i_e)
            end_xy = np.array([kin.yaw[k] * cosk, kin.pitch[k]])
            primary_end = float(np.hypot(*(end_xy - [tx, tyy])))
            undershot = float(proj[k - i_s]) < d_plane - r_ang
            spc = sparc(kin.speed[primary.i0 : primary.i1], kin.fs)
        corrections = _corrections(kin, onset, i_e, cosk)

    return FlickTrial(
        **base,
        reaction_ms=reaction,
        anticipated=bool(anticipated),
        direction_error_deg=direction_err,
        overshoot_deg=overshoot,
        overshot_edge=bool(np.max(proj) > d_plane + r_ang),
        undershot=undershot,
        primary_end_error_deg=primary_end,
        corrections=corrections,
        efficiency=efficiency,
        sparc=spc,
    )


def distance_bin(d: float) -> str:
    if d < 10:
        return "perto (< 10°)"
    if d < 25:
        return "médio (10–25°)"
    return "longe (> 25°)"


def trial_dict(t: FlickTrial) -> dict:
    return {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in asdict(t).items()}


# ---------------------------------------------------------------- tracking


@dataclass
class Tracking:
    on_target_ratio: float
    error_deg: np.ndarray  # error per grid sample, within the session
    lead_deg: np.ndarray  # signed yaw error: + ahead of the target, − behind
    reversal_lags_ms: list[float]
    reversals: int
    lost_reversals: int  # realigned after 350 ms or never realigned


REVERSAL_SIDE_MS = 40
REVERSAL_MIN_SPEED = 12.0  # deg/s on both sides: below this it is a curve, not a jolt


def _reversals(vt: np.ndarray, fs: float, min_speed: float = REVERSAL_MIN_SPEED) -> np.ndarray:
    """SHARP target reversals: fast one way 40 ms before and fast the other way
    40 ms after. On a smooth curve the target slows down to a stop (there is no
    jolt to realign to). And it does not depend on the peak landing on a sample:
    with the speed computed as exactly zero at the peak, the old rule (sign
    change without zeros) missed half the reversals."""
    k = max(1, int(REVERSAL_SIDE_MS * fs / 1000.0))
    if len(vt) <= 2 * k:
        return np.array([], dtype=int)
    before, after = vt[:-2 * k], vt[2 * k :]
    sharp = (np.abs(before) >= min_speed) & (np.abs(after) >= min_speed) & (
        np.sign(before) != np.sign(after)
    )
    idx = np.nonzero(sharp)[0] + k  # the center of the window
    out: list[int] = []
    for i in idx:
        if out and i - out[-1] <= 2 * k:
            # the same reversal seen by several windows: keep the point where the speed crosses zero
            continue
        seg = vt[i - k : i + k + 1]
        cross = np.nonzero(np.sign(seg[1:]) != np.sign(seg[:-1]))[0]
        out.append(int(i - k + (cross[0] + 1 if len(cross) else k)))
    return np.array(out, dtype=int)


def tracking(kin: Kinematics, target: dict, path: np.ndarray, duration_ms: float) -> Tracking:
    """path: (n, 4) matrix of [t_ms, id, x, y] on the wall z = target['z']."""
    z = float(target["z"])
    ty = np.degrees(np.arctan2(path[:, 2], z))
    tp = np.degrees(np.arctan2(path[:, 3], np.hypot(path[:, 2], z)))
    sel = (kin.t >= path[0, 0]) & (kin.t <= min(path[-1, 0], duration_ms))
    t = kin.t[sel]
    yaw_t = np.interp(t, path[:, 0], ty)
    pitch_t = np.interp(t, path[:, 0], tp)
    r_ang = angular_radius(0.0, 0.0, z, float(target["r"]))

    err = great_circle(kin.yaw[sel], kin.pitch[sel], yaw_t, pitch_t)
    on = float(np.mean(err <= r_ang)) if len(err) else 0.0

    # target speed from its own recorded path
    vt = np.gradient(yaw_t, 1.0 / kin.fs)
    lead = (kin.yaw[sel] - yaw_t) * np.sign(vt)

    flips = _reversals(vt, kin.fs)
    sign = np.sign(vt)
    lags: list[float] = []
    lost = 0
    vcam = kin.vyaw[sel]
    max_k = int(REALIGN_MAX_MS * kin.fs / 1000.0)
    side = int(REVERSAL_SIDE_MS * kin.fs / 1000.0)
    for f in flips:
        # the new direction is read after the reversal: at the crossing the speed may be 0
        new_dir = sign[min(f + side, len(sign) - 1)]
        seg = vcam[f : f + max_k] * new_dir
        ok = np.nonzero(seg >= REALIGN_MIN_SPEED)[0]
        if len(ok) == 0:
            lost += 1
            continue
        lag = float(ok[0]) * 1000.0 / kin.fs
        lags.append(lag)
        if lag > 350:
            lost += 1
    return Tracking(
        on_target_ratio=on,
        error_deg=err,
        lead_deg=lead,
        reversal_lags_ms=lags,
        reversals=len(flips),
        lost_reversals=lost,
    )
