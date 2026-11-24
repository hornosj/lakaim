"""Sessões sintéticas com propriedades CONHECIDAS, para provar que cada medida
recupera o que foi injetado (a mesma disciplina do sensor do aimscope)."""

from __future__ import annotations

import math

import numpy as np

WALL_Z = 20.0


def _min_jerk(n: int) -> np.ndarray:
    s = np.linspace(0.0, 1.0, n)
    return 10 * s**3 - 15 * s**4 + 6 * s**5


def _hand_noise(n: int, amplitude_counts: float, rng: np.random.Generator) -> np.ndarray:
    """Tremor de mão em counts: ruído lento que faz o count virar para lá e
    para cá, como uma mão parada sobre um sensor de 800 DPI."""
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
    """Trace de câmera a 1 kHz → eventos [t, dx, dy] em counts inteiros."""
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


def flick_session(
    targets_yaw: list[float],
    reaction_ms: float = 180.0,
    move_ms: float = 220.0,
    overshoot_deg: float = 0.0,
    correction_ms: float = 140.0,
    dpc: float = 0.01,
    jitter_ms: float = 0.0,
    residual_deg_s: float = 0.0,
    hand_noise_counts: float = 0.0,
) -> dict:
    """residual_deg_s: a mão ainda escorrega no spawn, AFASTANDO-SE do alvo
    novo, e freia em ~80 ms (o pior caso para achar o início da reação).
    hand_noise_counts: tremor de mão em counts, sempre ligado."""
    yaw_trace: list[float] = []
    cur = 0.0
    t = 0
    targets = []
    clicks = []

    def hold(ms: int):
        yaw_trace.extend([cur] * ms)

    for i, ty in enumerate(targets_yaw):
        spawn = t
        wait = int(reaction_ms)
        if residual_deg_s > 0 and i > 0:
            away = -1.0 if ty > cur else 1.0
            k = np.arange(min(80, wait))
            drift = np.cumsum(residual_deg_s / 1000.0 * np.exp(-k / 25.0)) * away
            yaw_trace.extend(list(cur + drift))
            cur = cur + float(drift[-1])
            wait -= len(k)
        hold(wait)
        direction = 1.0 if ty > cur else -1.0
        aim = ty + direction * overshoot_deg
        n = int(move_ms)
        yaw_trace.extend(list(cur + (aim - cur) * _min_jerk(n)))
        cur = aim
        if overshoot_deg > 0:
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


def tracking_session(
    lag_ms: float = 120.0,
    speed_deg_s: float = 40.0,
    segment_ms: int = 800,
    segments: int = 12,
    dpc: float = 0.01,
) -> dict:
    """Alvo em vaivém de velocidade constante; a câmera segue com atraso fixo."""
    n = segment_ms * segments
    v = np.empty(n)
    for k in range(segments):
        v[k * segment_ms : (k + 1) * segment_ms] = speed_deg_s * (1 if k % 2 == 0 else -1)
    target_yaw = np.concatenate([[0.0], np.cumsum(v / 1000.0)])[:n]
    lag = int(lag_ms)
    cam_yaw = np.concatenate([np.zeros(lag), target_yaw[: n - lag]])
    path = []
    for i in range(0, n, 8):  # ~120 Hz, como um monitor rápido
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
