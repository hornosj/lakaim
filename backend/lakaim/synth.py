"""Synthetic sessions with KNOWN properties, to prove that each measure
recovers what was injected (the same discipline as the aimscope sensor)."""

from __future__ import annotations

import math

import numpy as np

WALL_Z = 20.0


def _min_jerk(n: int) -> np.ndarray:
    s = np.linspace(0.0, 1.0, n)
    return 10 * s**3 - 15 * s**4 + 6 * s**5


def _hand_noise(n: int, amplitude_counts: float, rng: np.random.Generator) -> np.ndarray:
    """Hand tremor in counts: slow noise that flips the count back and forth,
    like a still hand on an 800 DPI sensor."""
    if amplitude_counts <= 0:
        return np.zeros(n)
    raw = rng.uniform(-1.0, 1.0, n + 40)
    smooth = np.convolve(raw, np.ones(40) / 40, mode="valid")[:n]
    return smooth / np.max(np.abs(smooth)) * amplitude_counts


def _to_mouse(
    yaw: np.ndarray,
    pitch: np.ndarray,
    dpc: float,
    jitter_ms: float = 0.0,
    seed: int = 0,
    hand_noise_counts: float = 0.0,
) -> list:
    """1 kHz camera trace → [t, dx, dy] events in integer counts."""
    rng = np.random.default_rng(seed)
    cx = np.round(yaw / dpc + _hand_noise(len(yaw), hand_noise_counts, rng))
    cy = np.round(-pitch / dpc + _hand_noise(len(pitch), hand_noise_counts, rng))
    dx = np.diff(cx)
    dy = np.diff(cy)
    out = []
    for i in range(len(dx)):
        if dx[i] == 0 and dy[i] == 0:
            continue
        t = float(i + 1) + (rng.uniform(-jitter_ms, jitter_ms) if jitter_ms else 0.0)
        out.append([round(t, 3), int(dx[i]), int(dy[i])])
    return out


def _target(id_: int, yaw: float, pitch: float, radius_deg: float, spawn: float, end: float) -> dict:
    x = WALL_Z * math.tan(math.radians(yaw))
    y = math.hypot(x, WALL_Z) * math.tan(math.radians(pitch))
    dist = math.sqrt(x * x + y * y + WALL_Z * WALL_Z)
    return {
        "id": id_,
        "spawn_ms": spawn,
        "end_ms": end,
        "killed": True,
        "x": x,
        "y": y,
        "z": WALL_Z,
        "r": dist * math.sin(math.radians(radius_deg)),
    }


def _settings(dpc: float) -> dict:
    return {"dpi": 800, "game": "cm360", "sens": 0, "deg_per_count": dpc, "fov_h": 103, "cm_per_360": 0}


def _client() -> dict:
    return {
        "user_agent": "synth",
        "input_event": "pointerrawupdate",
        "unadjusted_movement": True,
        "screen": [1920, 1080],
        "device_pixel_ratio": 1,
        "frames": 0,
    }


def _at(v, i: int):
    """One parameter per target: a scalar applies to all; a sequence, one per target."""
    return v[i % len(v)] if isinstance(v, (list, tuple)) else v


def flick_session(
    targets_yaw: list[float],
    reaction_ms: float | list[float] = 180.0,
    move_ms: float | list[float] = 220.0,
    overshoot_deg: float | list[float] = 0.0,
    correction_ms: float = 140.0,
    dpc: float = 0.01,
    jitter_ms: float = 0.0,
    residual_deg_s: float = 0.0,
    hand_noise_counts: float = 0.0,
    wrong_start: list[bool] | None = None,
) -> dict:
    """residual_deg_s: the hand is still sliding at the spawn, MOVING AWAY from
    the new target, and brakes within ~80 ms (the worst case for finding the
    reaction onset).
    hand_noise_counts: hand tremor in counts, always on.
    reaction_ms, move_ms and overshoot_deg accept one value per target (human
    variation). wrong_start[i]: flick i goes ~3° the WRONG way for 70 ms before
    turning (the guess that gets the direction wrong)."""
    yaw_trace: list[float] = []
    cur = 0.0
    t = 0
    targets = []
    clicks = []

    def hold(ms: int):
        yaw_trace.extend([cur] * ms)

    for i, ty in enumerate(targets_yaw):
        spawn = t
        wait = int(_at(reaction_ms, i))
        if residual_deg_s > 0 and i > 0:
            away = -1.0 if ty > cur else 1.0
            k = np.arange(min(80, wait))
            drift = np.cumsum(residual_deg_s / 1000.0 * np.exp(-k / 25.0)) * away
            yaw_trace.extend(list(cur + drift))
            cur = cur + float(drift[-1])
            wait -= len(k)
        hold(wait)
        direction = 1.0 if ty > cur else -1.0
        if wrong_start and _at(wrong_start, i):
            off = cur - direction * 3.0
            yaw_trace.extend(list(cur + (off - cur) * _min_jerk(70)))
            cur = off
        over = _at(overshoot_deg, i)
        aim = ty + direction * over
        n = int(_at(move_ms, i))
        yaw_trace.extend(list(cur + (aim - cur) * _min_jerk(n)))
        cur = aim
        if over > 0:
            n2 = int(correction_ms)
            yaw_trace.extend(list(cur + (ty - cur) * _min_jerk(n2)))
            cur = ty
        hold(120)
        t = len(yaw_trace)
        targets.append(_target(i + 1, ty, 0.0, 1.5, float(spawn), float(t)))
        clicks.append([float(t), "down", i + 1])
        clicks.append([float(t + 30), "up", -1])
    hold(500)
    yaw = np.array(yaw_trace)
    duration = float(len(yaw))
    return {
        "schema": 1,
        "scenario": "flick",
        "started_at": "2026-11-24T00:00:00Z",
        "duration_ms": duration,
        "settings": _settings(dpc),
        "client": _client(),
        "mouse": _to_mouse(yaw, np.zeros_like(yaw), dpc, jitter_ms, hand_noise_counts=hand_noise_counts),
        "clicks": clicks,
        "targets": targets,
        "target_path": [],
    }


def _spec(interaction: str, kind: str, radius: float, hp: float = 0.0, name: str = "test") -> dict:
    return {
        "id": f"{name}-novato",
        "family": name,
        "name": name,
        "category": {"click": "clicking", "track": "tracking", "hold-kill": "switching"}[interaction],
        "subcategory": "test",
        "tier": "novato",
        "durationMs": 0,
        "interaction": interaction,
        "targets": 3,
        "radiusDeg": radius,
        "hpMs": hp,
        "box": {"yaw": 40, "pitch": 15},
        "minSpawnSepDeg": 8,
        "motion": {"kind": kind},
        "voltaic": [],
        "blurb": "",
    }


def grid_click_session(
    yaws: list[float],
    reaction_ms: float = 180.0,
    move_ms: float = 200.0,
    overshoot_deg: float = 0.0,
    on_screen: int = 3,
    dpc: float = 0.01,
) -> dict:
    """Static clicking with several targets on screen: the k-th target spawns at
    the kill of the (k - on_screen)-th, and the player kills them in order."""
    cam, trace, kills, targets, clicks = 0.0, [], [], [], []
    for i, ty in enumerate(yaws):
        trace.extend([cam] * int(reaction_ms))
        aim = ty + (overshoot_deg if ty > cam else -overshoot_deg)
        trace.extend(list(cam + (aim - cam) * _min_jerk(int(move_ms))))
        cam = aim
        if overshoot_deg:
            trace.extend(list(cam + (ty - cam) * _min_jerk(140)))
            cam = ty
        trace.extend([cam] * 100)
        t = float(len(trace))
        kills.append(t)
        spawn = 0.0 if i < on_screen else kills[i - on_screen]
        targets.append(_target(i + 1, ty, 0.0, 1.5, spawn, t))
        clicks += [[t, "down", i + 1], [t + 30, "up", -1]]
    trace.extend([cam] * 400)
    yaw = np.array(trace)
    return {
        "schema": 1,
        "trainer_version": 3,
        "scenario": "grade-novato",
        "spec": _spec("click", "static", 1.5, name="grade"),
        "started_at": "2026-11-24T00:00:00Z",
        "duration_ms": float(len(yaw)),
        "settings": _settings(dpc),
        "client": _client(),
        "mouse": _to_mouse(yaw, np.zeros_like(yaw), dpc),
        "clicks": clicks,
        "targets": targets,
        "target_path": [],
    }


def track_spec_session(lag_ms: float = 120.0, hold: bool = True) -> dict:
    """The tracking_session back-and-forth as a catalog scenario, holding the click."""
    s = tracking_session(lag_ms=lag_ms)
    s["scenario"] = "vespa-novato"
    s["trainer_version"] = 3
    s["spec"] = _spec("track", "erratic", 2.2, name="vespa")
    s["clicks"] = [[0.0, "down", -1], [s["duration_ms"], "up", -1]] if hold else []
    return s


def switching_session(
    yaws: list[float],
    hp_ms: float = 300.0,
    reaction_ms: float = 150.0,
    move_ms: float = 200.0,
    dpc: float = 0.01,
) -> dict:
    """Switching with static targets: holds the click for the whole session, goes
    to each target and stays on it until its health runs out."""
    cam, trace, targets, kills = 0.0, [], [], []
    for i, ty in enumerate(yaws):
        trace.extend([cam] * int(reaction_ms))
        trace.extend(list(cam + (ty - cam) * _min_jerk(int(move_ms))))
        cam = ty
        trace.extend([cam] * int(hp_ms))
        t = float(len(trace))
        spawn = 0.0 if i < 3 else kills[i - 3]
        kills.append(t)
        targets.append(_target(i + 1, ty, 0.0, 1.5, spawn, t))
    trace.extend([cam] * 300)
    yaw = np.array(trace)
    return {
        "schema": 1,
        "trainer_version": 3,
        "scenario": "relampago-novato",
        "spec": _spec("hold-kill", "static", 1.5, hp=hp_ms, name="relampago"),
        "started_at": "2026-11-24T00:00:00Z",
        "duration_ms": float(len(yaw)),
        "settings": _settings(dpc),
        "client": _client(),
        "mouse": _to_mouse(yaw, np.zeros_like(yaw), dpc),
        "clicks": [[0.0, "down", -1], [float(len(yaw)), "up", -1]],
        "targets": targets,
        "target_path": [],
    }


def tracking_session(
    lag_ms: float = 120.0,
    speed_deg_s: float = 40.0,
    segment_ms: int = 800,
    segments: int = 12,
    dpc: float = 0.01,
    shape: str = "zigzag",
) -> dict:
    """Target going back and forth at constant speed (sharp reversals) or on a
    smooth sine ("sine": the target slows down to a stop, no jolt); the camera
    follows with a fixed lag."""
    n = segment_ms * segments
    if shape == "sine":
        t = np.arange(n) / 1000.0
        w = math.pi / (segment_ms / 1000.0)  # half a cycle per segment
        target_yaw = (speed_deg_s / w) * np.sin(w * t)
    else:
        v = np.empty(n)
        for k in range(segments):
            v[k * segment_ms : (k + 1) * segment_ms] = speed_deg_s * (1 if k % 2 == 0 else -1)
        target_yaw = np.concatenate([[0.0], np.cumsum(v / 1000.0)])[:n]
    lag = int(lag_ms)
    cam_yaw = np.concatenate([np.zeros(lag), target_yaw[: n - lag]])
    path = []
    for i in range(0, n, 8):  # ~120 Hz, like a fast monitor
        x = WALL_Z * math.tan(math.radians(target_yaw[i]))
        path.append([float(i), 1, x, 0.0])
    target = _target(1, 0.0, 0.0, 2.2, 0.0, float(n))
    target["killed"] = False
    return {
        "schema": 1,
        "scenario": "tracking",
        "started_at": "2026-11-24T00:00:00Z",
        "duration_ms": float(n),
        "settings": _settings(dpc),
        "client": _client(),
        "mouse": _to_mouse(cam_yaw, np.zeros_like(cam_yaw), dpc),
        "clicks": [],
        "targets": [target],
        "target_path": path,
    }
