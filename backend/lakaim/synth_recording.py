"""Gravações sintéticas de Valorant no MESMO formato do gravador Rust (os
parquets e o manifest), com duelos de propriedades conhecidas, para provar a
extração. Inclui as armadilhas que a primeira gravação real mostrou: uma faixa
vermelha larga (como a da área de trabalho) e um elemento de HUD vermelho fixo
na tela.

Também reproduz as falhas da primeira partida REAL (25/11/2026): a captura de
tela que para no meio (`screen_until_ms`), o gravador antigo (`app_version`),
o modo de tela do jogo, a cor escolhida e o censo de cor (`stats_extra`)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

QPC_FREQ = 10_000_000
QPC_START = 1_771_531_518_013
W, H = 1920, 1080
FOV = 103.0


@dataclass
class SynthDuel:
    appear_ms: float
    world_yaw: float  # centro do corpo, no mundo (graus)
    world_pitch: float
    body_deg: float = 4.0  # altura do corpo na tela, em graus (≈ distância)
    speed: float = 0.0  # strafe do inimigo, graus/s (sinal = sentido)
    reversal_ms: float = 0.0  # inverte o strafe a cada N ms (0 = nunca)
    visible_ms: float = 900.0
    reaction_ms: float = 200.0
    move_ms: float = 180.0
    overshoot_deg: float = 0.0
    shoot: bool = True
    early_shot: bool = False  # o primeiro tiro sai no meio do flick, antes de chegar no corpo


def _min_jerk(n: int) -> np.ndarray:
    s = np.linspace(0.0, 1.0, max(2, n))
    return 10 * s**3 - 15 * s**4 + 6 * s**5


def _focal(width: int = W) -> float:
    return (width / 2.0) / math.tan(math.radians(FOV / 2.0))


def write(folder: Path, duels: list[SynthDuel], sens: float = 0.4, total_ms: float | None = None,
          hud: bool = True, desktop_strip: bool = True, enemies: bool = True, screen_until_ms: float | None = None,
          enemy_color: str = "red", app_version: str = "synth", game_window_mode: str | None = None,
          stats_extra: dict | None = None, width: int = W, stats_width: int | None = None) -> Path:
    """`enemies=False`: os duelos existem (o mouse se mexe), mas nenhuma caixa da
    cor sai na tela. `screen_until_ms`: a tela para de ser capturada aí (o mouse
    segue). `width`: a largura da tela dos quadros (coluna `sw`); `stats_width`, a
    do screen_stats.json (o gravador antigo só tinha essa)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    dpc = 0.07 * sens
    total = total_ms or (max(d.appear_ms + d.visible_ms for d in duels) + 800.0)
    n = int(total) + 1
    yaw = np.zeros(n)
    pitch = np.zeros(n)
    clicks: list[float] = []

    def enemy_pos(d: SynthDuel, t: float) -> tuple[float, float]:
        dt = (t - d.appear_ms) / 1000.0
        if d.speed and d.reversal_ms:
            period = d.reversal_ms / 1000.0
            k = int(dt // period)
            frac = dt - k * period
            # vaivém: cada trecho anda `speed * period` para um lado e volta
            pos = (frac if k % 2 == 0 else period - frac) * d.speed
        else:
            pos = d.speed * dt
        return d.world_yaw + pos, d.world_pitch

    # a câmera: parada, reage, faz o flick até a cabeça (com overshoot), segue o inimigo e atira
    cam_y = cam_p = 0.0
    t_cursor = 0
    for d in sorted(duels, key=lambda x: x.appear_ms):
        start = int(d.appear_ms + d.reaction_ms)
        yaw[t_cursor:start] = cam_y
        pitch[t_cursor:start] = cam_p
        end = start + int(d.move_ms)
        hy, hp = enemy_pos(d, end)
        hp += d.body_deg * (0.5 - 0.09)  # do centro do corpo à cabeça
        dist = math.hypot(hy - cam_y, hp - cam_p)
        ux, uy = ((hy - cam_y) / dist, (hp - cam_p) / dist) if dist > 1e-9 else (0.0, 0.0)
        aim_y, aim_p = hy + ux * d.overshoot_deg, hp + uy * d.overshoot_deg
        s = _min_jerk(end - start)
        yaw[start:end] = cam_y + (aim_y - cam_y) * s
        pitch[start:end] = cam_p + (aim_p - cam_p) * s
        cam_y, cam_p = aim_y, aim_p
        if d.overshoot_deg:
            s2 = _min_jerk(120)
            yaw[end:end + 120] = cam_y + (hy - cam_y) * s2
            pitch[end:end + 120] = cam_p + (hp - cam_p) * s2
            cam_y, cam_p, end = hy, hp, end + 120
        # acompanha o inimigo até ele sumir
        stop = int(d.appear_ms + d.visible_ms)
        for t in range(end, min(stop, n)):
            ey, ep = enemy_pos(d, t)
            yaw[t], pitch[t] = ey, ep + d.body_deg * 0.41
        if stop > end:
            cam_y, cam_p = yaw[min(stop, n) - 1], pitch[min(stop, n) - 1]
        if d.early_shot:
            clicks.append(float(start + int(d.move_ms * 0.35)))
        if d.shoot:
            clicks.append(float(end + 15))
        t_cursor = min(stop, n)
    yaw[t_cursor:] = cam_y
    pitch[t_cursor:] = cam_p
    # depois do último duelo a mira segue passeando devagar até o fim (como numa
    # partida de verdade): o mouse cobre a gravação inteira, mesmo sem inimigos
    if n - t_cursor > 1000:
        tail = np.arange(n - t_cursor)
        yaw[t_cursor:] += 0.6 * np.sin(2 * np.pi * tail / 2000.0)

    # mouse: 1 kHz, counts inteiros; cliques como eventos com button_flags = LEFT_DOWN
    cx = np.round(yaw / dpc)
    cy = np.round(-pitch / dpc)
    ts, dxs, dys, bfs = [], [], [], []
    click_set = {int(c) for c in clicks}
    for i in range(1, n):
        dx, dy = int(cx[i] - cx[i - 1]), int(cy[i] - cy[i - 1])
        if dx or dy or i in click_set:
            ts.append(QPC_START + i * QPC_FREQ // 1000)
            dxs.append(dx)
            dys.append(dy)
            bfs.append(0x0001 if i in click_set else 0)
    pq.write_table(
        pa.table({
            "ts_qpc": pa.array(ts, pa.int64()),
            "dx": pa.array(dxs, pa.int32()),
            "dy": pa.array(dys, pa.int32()),
            "button_flags": pa.array(bfs, pa.uint16()),
            "button_data": pa.array([0] * len(ts), pa.int16()),
            "device_flags": pa.array([0] * len(ts), pa.uint16()),
        }),
        folder / "mouse.parquet",
    )

    # tela a 144 Hz e as caixas: inimigos visíveis, HUD fixo e a faixa larga
    f = _focal(width)
    frames = np.arange(0.0, min(total, screen_until_ms or total), 1000.0 / 144.0)
    e = {k: [] for k in ("ts_qpc", "k", "cx", "cy", "w", "h", "top", "cells")}

    def push(t, k, x, y, w, h):
        e["ts_qpc"].append(QPC_START + int(t * QPC_FREQ / 1000))
        e["k"].append(k)
        e["cx"].append(float(x))
        e["cy"].append(float(y))
        e["w"].append(float(w))
        e["h"].append(float(h))
        e["top"].append(float(y - h / 2))
        e["cells"].append(int(w * h / 81))

    for t in frames:
        i = min(int(t), n - 1)
        k = 0
        for d in duels if enemies else []:
            if not (d.appear_ms <= t < d.appear_ms + d.visible_ms):
                continue
            ey, ep = enemy_pos(d, t)
            ax, ay = ey - yaw[i], ep - pitch[i]
            if abs(ax) > 45 or abs(ay) > 30:
                continue
            px = f * math.tan(math.radians(ax))
            py = -f * math.tan(math.radians(ay))
            hpx = f * (math.tan(math.radians(ay + d.body_deg / 2)) - math.tan(math.radians(ay - d.body_deg / 2)))
            push(t, k, px, py, hpx / 3.2, hpx)
            k += 1
        if hud:  # um ícone vermelho do HUD, sempre no mesmo lugar da tela
            push(t, k, 300.0, 380.0, 24.0, 40.0)
            k += 1
        if desktop_strip and t < 600:  # a faixa larga da área de trabalho
            push(t, k, -90.0, 280.0, 400.0, 30.0)
    pq.write_table(
        pa.table({
            "ts_qpc": pa.array(e["ts_qpc"], pa.int64()),
            "k": pa.array(e["k"], pa.int32()),
            "cx": pa.array(e["cx"], pa.float32()),
            "cy": pa.array(e["cy"], pa.float32()),
            "w": pa.array(e["w"], pa.float32()),
            "h": pa.array(e["h"], pa.float32()),
            "top": pa.array(e["top"], pa.float32()),
            "cells": pa.array(e["cells"], pa.int32()),
            "sw": pa.array([width] * len(e["ts_qpc"]), pa.int32()),
            "sh": pa.array([H] * len(e["ts_qpc"]), pa.int32()),
        }),
        folder / "enemies.parquet",
    )
    pq.write_table(pa.table({"ts_qpc": pa.array([QPC_START + int(t * QPC_FREQ / 1000) for t in frames], pa.int64())}),
                   folder / "screen.parquet")
    (folder / "screen_stats.json").write_text(json.dumps(
        {"frames": len(frames), "width": stats_width or width, "height": H, **(stats_extra or {})}))
    (folder / "manifest.json").write_text(json.dumps({
        "schema_version": 1, "app_version": app_version, "game": "valorant", "created_local": "synth",
        "unix_ns_at_start": 0, "qpc_at_start": QPC_START, "qpc_frequency": QPC_FREQ,
        "dpi": 800.0, "sens": sens, "sens_scale": "valorant", "cm_per_360": None, "notes": None,
        "enemy_color": enemy_color, "fov_h": FOV, "game_window_mode": game_window_mode,
    }))
    return folder
