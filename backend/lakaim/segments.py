"""Segmentation of the trace into movements (bouts) and still windows.

- bout: intentional movement, detected by speed hysteresis. It is the unit of
  the smoothness and correction metrics.
- quiet: an almost still window outside the bouts, used for tremor.

Every kinematic metric is computed PER SEGMENT, never over the whole session
(mixing navigation, flicks and tremor muddles everything). Inherited from
aimscope.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .kinematics import Kinematics

HI_DEG_S = 25.0
LO_DEG_S = 8.0
QUIET_DEG_S = 12.0
MIN_BOUT_MS = 40
MERGE_GAP_MS = 30
MIN_QUIET_MS = 300


@dataclass
class Bout:
    i0: int  # grid indices [i0, i1)
    i1: int

    def slice(self) -> slice:
        return slice(self.i0, self.i1)


def movement_bouts(kin: Kinematics) -> list[Bout]:
    speed = kin.speed
    n = len(speed)
    min_len = int(MIN_BOUT_MS * kin.fs / 1000.0)
    merge_gap = int(MERGE_GAP_MS * kin.fs / 1000.0)

    bouts: list[Bout] = []
    i = 0
    while i < n:
        if speed[i] >= HI_DEG_S:
            start = i
            while start > 0 and speed[start - 1] >= LO_DEG_S:
                start -= 1
            end = i
            while end < n and speed[end] >= LO_DEG_S:
                end += 1
            bouts.append(Bout(start, end))
            i = end
        else:
            i += 1

    merged: list[Bout] = []
    for b in bouts:
        if merged and b.i0 - merged[-1].i1 <= merge_gap:
            merged[-1] = Bout(merged[-1].i0, b.i1)
        else:
            merged.append(b)
    return [b for b in merged if b.i1 - b.i0 >= min_len]


def quiet_windows(kin: Kinematics, bouts: list[Bout]) -> list[Bout]:
    n = len(kin.speed)
    mask = kin.speed < QUIET_DEG_S
    for b in bouts:
        mask[b.slice()] = False
    min_len = int(MIN_QUIET_MS * kin.fs / 1000.0)
    wins: list[Bout] = []
    i = 0
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            if j - i >= min_len:
                wins.append(Bout(i, j))
            i = j
        else:
            i += 1
    return wins
