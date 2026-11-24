"""Medidas de sinal herdadas do aimscope: suavidade, submovimentos e tremor.

Referências:
- SPARC e LDLJ: Balasubramanian et al. 2015, "On the analysis of movement smoothness".
- Submovimentos corretivos: Meyer et al. 1988.
- Tremor fisiológico: banda de 8 a 12 Hz (Elble & Koller 1990).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks, welch

from .kinematics import Kinematics
from .segments import Bout

TREMOR_BAND = (8.0, 12.0)
TREMOR_TOTAL_BAND = (2.0, 20.0)


def sparc(speed: np.ndarray, fs: float, padlevel: int = 4, fc: float = 10.0, amp_th: float = 0.05) -> float:
    """Spectral Arc Length. Mais perto de 0 = mais suave."""
    n = len(speed)
    if n < 8 or np.max(speed) <= 0:
        return float("nan")
    nfft = int(2 ** np.ceil(np.log2(n) + padlevel))
    f = np.fft.rfftfreq(nfft, 1.0 / fs)
    mag = np.abs(np.fft.rfft(speed, nfft))
    mag = mag / np.max(mag)
    sel = f <= fc
    f_sel, m_sel = f[sel], mag[sel]
    above = np.where(m_sel >= amp_th)[0]
    if len(above) < 2:
        return float("nan")
    f_sel = f_sel[above[0] : above[-1] + 1]
    m_sel = m_sel[above[0] : above[-1] + 1]
    df = np.diff(f_sel) / (f_sel[-1] - f_sel[0])
    dm = np.diff(m_sel)
    return float(-np.sum(np.sqrt(df**2 + dm**2)))


def submovements(speed: np.ndarray) -> int:
    """Picos proeminentes no perfil de velocidade; 1 = balístico puro."""
    if len(speed) == 0:
        return 0
    peak = float(np.max(speed))
    if peak <= 0:
        return 0
    peaks, _ = find_peaks(speed, prominence=0.10 * peak, height=0.05 * peak)
    return max(1, len(peaks))


@dataclass
class Tremor:
    band_power_ratio: float  # potência 8–12 Hz / potência 2–20 Hz
    peak_freq_hz: float
    total_quiet_s: float


def tremor(kin: Kinematics, quiet: list[Bout]) -> Tremor | None:
    segs = [q for q in quiet if q.i1 - q.i0 >= int(0.5 * kin.fs)]
    if not segs:
        return None
    nper = min(1024, min(q.i1 - q.i0 for q in segs))
    psds = []
    total_s = 0.0
    f = None
    for q in segs:
        for comp in (kin.vyaw[q.slice()], kin.vpitch[q.slice()]):
            f, p = welch(comp - np.mean(comp), fs=kin.fs, nperseg=nper)
            psds.append(p)
        total_s += (q.i1 - q.i0) / kin.fs
    psd = np.mean(psds, axis=0)

    def band(lo: float, hi: float) -> float:
        m = (f >= lo) & (f <= hi)
        return float(np.trapezoid(psd[m], f[m])) if np.any(m) else 0.0

    p_band = band(*TREMOR_BAND)
    p_total = band(*TREMOR_TOTAL_BAND)
    m_total = (f >= TREMOR_TOTAL_BAND[0]) & (f <= TREMOR_TOTAL_BAND[1])
    peak_f = float(f[m_total][np.argmax(psd[m_total])]) if np.any(m_total) else float("nan")
    return Tremor(
        band_power_ratio=p_band / p_total if p_total > 0 else 0.0,
        peak_freq_hz=peak_f,
        total_quiet_s=total_s,
    )


def summary(values: list[float | None]) -> dict:
    v = np.array([x for x in values if x is not None and np.isfinite(x)], dtype=float)
    if len(v) == 0:
        return {"n": 0}
    return {
        "n": int(len(v)),
        "median": float(np.median(v)),
        "p25": float(np.percentile(v, 25)),
        "p75": float(np.percentile(v, 75)),
        "mean": float(np.mean(v)),
    }
