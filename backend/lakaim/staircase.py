"""Python mirror of the staircase in web/src/trainer/staircase.ts.

The analysis uses it to rebuild the reversals from the recorded trace and
estimate the equilibrium point; the harness uses it to simulate whole sessions.
The two implementations must agree (test_staircase.py checks)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Config:
    start: float
    min: float
    max: float
    harder_is: str  # "up" | "down"
    step: float
    fine_step: float
    fine_after: int
    up_after: int

    @classmethod
    def from_spec(cls, ad: dict) -> "Config":
        return cls(
            start=float(ad["start"]),
            min=float(ad["min"]),
            max=float(ad["max"]),
            harder_is=ad["harderIs"],
            step=float(ad["step"]),
            fine_step=float(ad["fineStep"]),
            fine_after=int(ad["fineAfter"]),
            up_after=int(ad["upAfter"]),
        )


@dataclass
class State:
    value: float
    streak: int = 0
    last_dir: int = 0
    reversals: list[float] = field(default_factory=list)
    trials: int = 0


def start(c: Config) -> State:
    return State(value=min(c.max, max(c.min, c.start)))


def step(c: Config, s: State, success: bool) -> State:
    n = State(value=s.value, streak=s.streak, last_dir=s.last_dir, reversals=list(s.reversals), trials=s.trials + 1)
    direction = 0
    if success:
        n.streak = s.streak + 1
        if n.streak >= c.up_after:
            direction, n.streak = 1, 0
    else:
        n.streak, direction = 0, -1
    if direction == 0:
        return n
    if s.last_dir != 0 and direction != s.last_dir:
        n.reversals.append(s.value)
    n.last_dir = direction
    f = c.fine_step if len(n.reversals) >= c.fine_after else c.step
    harder = s.value * f if c.harder_is == "up" else s.value / f
    easier = s.value / f if c.harder_is == "up" else s.value * f
    n.value = min(c.max, max(c.min, harder if direction == 1 else easier))
    return n


def equilibrium(reversals: list[float], discard: int = 2, min_used: int = 4) -> float | None:
    """Geometric mean of the last reversals (up to 8), discarding the first ones."""
    used = reversals[discard:]
    if len(used) < min_used:
        return None
    last = used[-8:]
    return math.exp(sum(math.log(v) for v in last) / len(last))


def replay(c: Config, outcomes: list[bool]) -> State:
    s = start(c)
    for ok in outcomes:
        s = step(c, s, ok)
    return s
