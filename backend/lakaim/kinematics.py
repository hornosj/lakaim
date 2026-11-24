"""Trace do mouse → ângulo da câmera numa grade uniforme, com derivadas.

O evento do navegador chega irregular (até ~1000 Hz com jitter). Reamostramos o
ÂNGULO acumulado numa grade de 1 kHz por interpolação linear e derivamos com
Savitzky-Golay, que suaviza sem atrasar. Herdado do sensor do aimscope.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import savgol_filter

FS = 1000.0
SAVGOL_WINDOW_MS = 21
SAVGOL_POLY = 3


@dataclass
class Kinematics:
    t: np.ndarray  # grade uniforme, ms desde o início da sessão
    yaw: np.ndarray  # graus, direita positiva
    pitch: np.ndarray  # graus, cima positiva
    vyaw: np.ndarray  # graus/s
    vpitch: np.ndarray
    speed: np.ndarray  # graus/s
    fs: float

    def index(self, t_ms: float) -> int:
        return int(np.clip(np.searchsorted(self.t, t_ms), 0, len(self.t) - 1))


def from_mouse(
    mouse: np.ndarray, deg_per_count: float, duration_ms: float, fs: float = FS
) -> Kinematics:
    """mouse: matriz (n, 3) de [t_ms, dx, dy]. A câmera começa em (0, 0) no t = 0."""
    if len(mouse) < 10:
        raise ValueError(f"trace curto demais para análise ({len(mouse)} eventos)")
    order = np.argsort(mouse[:, 0], kind="stable")
    m = mouse[order]
    t_raw = np.concatenate([[0.0], m[:, 0]])
    yaw_raw = np.concatenate([[0.0], np.cumsum(m[:, 1])]) * deg_per_count
    # o y da tela cresce para baixo; o pitch cresce para cima
    pitch_raw = np.clip(np.concatenate([[0.0], -np.cumsum(m[:, 2])]) * deg_per_count, -89, 89)

    step = 1000.0 / fs
    grid = np.arange(0.0, max(duration_ms, t_raw[-1]) + step / 2, step)
    yaw = np.interp(grid, t_raw, yaw_raw)
    pitch = np.interp(grid, t_raw, pitch_raw)

    win = max(5, int(SAVGOL_WINDOW_MS * fs / 1000.0) | 1)
    if len(grid) <= win:
        raise ValueError("trace curto demais para o filtro de derivada")
    vyaw = savgol_filter(yaw, win, SAVGOL_POLY, deriv=1, delta=1.0 / fs)
    vpitch = savgol_filter(pitch, win, SAVGOL_POLY, deriv=1, delta=1.0 / fs)
    # velocidade angular real: o yaw pesa menos longe do horizonte
    speed = np.hypot(vyaw * np.cos(np.radians(pitch)), vpitch)
    return Kinematics(t=grid, yaw=yaw, pitch=pitch, vyaw=vyaw, vpitch=vpitch, speed=speed, fs=fs)
