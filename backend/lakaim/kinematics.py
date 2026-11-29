"""Mouse trace → camera angle on a uniform grid, with derivatives.

Browser events arrive irregularly (up to ~1000 Hz with jitter). We resample the
accumulated ANGLE onto a 1 kHz grid by linear interpolation and differentiate
with Savitzky-Golay, which smooths without adding lag. Inherited from the
aimscope sensor.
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
    t: np.ndarray  # uniform grid, ms since the session start
    yaw: np.ndarray  # degrees, right is positive
    pitch: np.ndarray  # degrees, up is positive
    vyaw: np.ndarray  # degrees/s
    vpitch: np.ndarray
    speed: np.ndarray  # degrees/s
    fs: float

    def index(self, t_ms: float) -> int:
        return int(np.clip(np.searchsorted(self.t, t_ms), 0, len(self.t) - 1))


def from_mouse(
    mouse: np.ndarray, deg_per_count: float, duration_ms: float, fs: float = FS
) -> Kinematics:
    """mouse: (n, 3) matrix of [t_ms, dx, dy]. The camera starts at (0, 0) at t = 0."""
    if len(mouse) < 10:
        raise ValueError(f"trace too short to analyze ({len(mouse)} events)")
    order = np.argsort(mouse[:, 0], kind="stable")
    m = mouse[order]
    t_raw = np.concatenate([[0.0], m[:, 0]])
    yaw_raw = np.concatenate([[0.0], np.cumsum(m[:, 1])]) * deg_per_count
    # screen y grows downward; pitch grows upward
    pitch_raw = np.clip(np.concatenate([[0.0], -np.cumsum(m[:, 2])]) * deg_per_count, -89, 89)

    step = 1000.0 / fs
    grid = np.arange(0.0, max(duration_ms, t_raw[-1]) + step / 2, step)
    yaw = np.interp(grid, t_raw, yaw_raw)
    pitch = np.interp(grid, t_raw, pitch_raw)

    win = max(5, int(SAVGOL_WINDOW_MS * fs / 1000.0) | 1)
    if len(grid) <= win:
        raise ValueError("trace too short for the derivative filter")
    vyaw = savgol_filter(yaw, win, SAVGOL_POLY, deriv=1, delta=1.0 / fs)
    vpitch = savgol_filter(pitch, win, SAVGOL_POLY, deriv=1, delta=1.0 / fs)
    # true angular speed: yaw counts less away from the horizon
    speed = np.hypot(vyaw * np.cos(np.radians(pitch)), vpitch)
    return Kinematics(t=grid, yaw=yaw, pitch=pitch, vyaw=vyaw, vpitch=vpitch, speed=speed, fs=fs)
