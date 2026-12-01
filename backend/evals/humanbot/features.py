"""Technique features from what the recorder captures.

Tier A — the mouse alone: raw counts with their timestamps, the clicks, and the
player's DPI and sensitivity (so counts become centimetres on the pad and
degrees in the game). No knowledge of where the targets are.

Tier B — tier A plus where the targets were (the trainer knows it exactly; in a
Valorant match it comes from the detected enemy boxes).

Every feature is a number per session; NaN when the session has nothing to
measure it on. Thresholds follow Boudaoud et al. (submovements: start above
8°/s, end below 4°/s, at least 80 ms, after a 7 Hz low-pass).
"""

from __future__ import annotations

import math

import numpy as np
from scipy.signal import butter, sosfiltfilt, welch

START_DEG_S = 8.0
END_DEG_S = 4.0
MIN_SUB_MS = 80


def _series(s: dict):
    T = int(s["duration_ms"]) + 1
    dpc = s["settings"]["deg_per_count"]
    cpcm = s["settings"]["dpi"] / 2.54
    m = np.array(s["mouse"], dtype=float) if s["mouse"] else np.zeros((0, 3))
    cx = np.zeros(T)
    cy = np.zeros(T)
    if len(m):
        np.add.at(cx, m[:, 0].astype(int).clip(0, T - 1), m[:, 1])
        np.add.at(cy, m[:, 0].astype(int).clip(0, T - 1), m[:, 2])
    return cx, cy, dpc, cpcm


def _submovements(speed_f: np.ndarray) -> list[tuple[int, int]]:
    subs = []
    i = 0
    n = len(speed_f)
    while i < n:
        if speed_f[i] > START_DEG_S:
            j = i
            while j < n and speed_f[j] > END_DEG_S:
                j += 1
            k = i
            while k > 0 and speed_f[k - 1] > END_DEG_S and speed_f[k - 1] < speed_f[k]:
                k -= 1
            if j - k >= MIN_SUB_MS:
                subs.append((k, j))
            i = j + 1
        else:
            i += 1
    return subs


def _nan(x):
    return float(x) if x is not None and np.isfinite(x) else float("nan")


def tier_a(s: dict) -> dict:
    cx, cy, dpc, cpcm = _series(s)
    yaw = np.cumsum(cx) * dpc
    pit = -np.cumsum(cy) * dpc
    sos = butter(2, 7, fs=1000, output="sos")
    vy = np.gradient(sosfiltfilt(sos, yaw)) * 1000
    vp = np.gradient(sosfiltfilt(sos, pit)) * 1000
    speed = np.hypot(vy, vp)
    subs = _submovements(speed)
    f: dict[str, float] = {}
    deg_per_cm = dpc * cpcm
    # --- submovements: amplitude (cm on the pad), peak speed, straightness, vertical leak
    amp_cm, peak, straight, leak, dur = [], [], [], [], []
    for a, b in subs:
        dyaw = yaw[b - 1] - yaw[a]
        dpit = pit[b - 1] - pit[a]
        net = math.hypot(dyaw, dpit)
        path = np.hypot(np.diff(yaw[a:b]), np.diff(pit[a:b])).sum() + 1e-9
        amp_cm.append(net / deg_per_cm)
        peak.append(speed[a:b].max() / deg_per_cm)
        straight.append(net / path)
        leak.append(abs(dpit) / (abs(dyaw) + 1e-9) if abs(dyaw) > 3 * abs(dpit) else np.nan)
        dur.append(b - a)
    amp_cm = np.array(amp_cm)
    f["subs_per_s"] = len(subs) / (len(cx) / 1000)
    f["sub_amp_cm_med"] = _nan(np.median(amp_cm)) if len(amp_cm) else np.nan
    for lo, hi, tag in ((0, 0.4, "lt04"), (0.4, 2.5, "04_25"), (2.5, 99, "gt25")):
        f[f"sub_frac_{tag}"] = float(np.mean((amp_cm >= lo) & (amp_cm < hi))) if len(amp_cm) else np.nan
    f["peak_cm_s_med"] = _nan(np.median(peak)) if peak else np.nan
    f["straight_med"] = _nan(np.median(straight)) if straight else np.nan
    f["vert_leak_med"] = _nan(np.nanmedian(leak)) if np.any(np.isfinite(leak)) else np.nan
    f["sub_dur_med"] = _nan(np.median(dur)) if dur else np.nan
    # Fitts-like slope: log peak speed vs log amplitude
    if len(amp_cm) > 10:
        ok = amp_cm > 0.02
        f["peak_amp_slope"] = float(np.polyfit(np.log(amp_cm[ok]), np.log(np.array(peak)[ok]), 1)[0])
    else:
        f["peak_amp_slope"] = np.nan
    # --- vertical share of the whole movement
    f["vert_share"] = float(np.abs(cy).sum() / max(1.0, np.abs(cx).sum() + np.abs(cy).sum()))
    # --- clicks: the movement around each shot
    downs = [int(c[0]) for c in s["clicks"] if c[1] == "down" and 20 < c[0] < len(cx) - 60]
    shot_v, dwell, click_disp, nsub_shot, rev_first, gain = [], [], [], [], [], []
    sub_starts = np.array([a for a, _ in subs]) if subs else np.zeros(0, int)
    prev = 0
    for t in downs:
        # causal: raw counts of the 10 ms before the press (the low-pass would leak the click in)
        shot_v.append(np.hypot(cx[t - 10 : t].sum(), cy[t - 10 : t].sum()) * dpc * 100)
        k = t
        while k > prev and speed[k] < END_DEG_S:
            k -= 1
        dwell.append(t - k)
        # click-induced displacement: movement 5–40 ms after the press beyond the pre-click drift (raw counts)
        pre = np.array([cx[t - 20 : t].sum(), cy[t - 20 : t].sum()]) / 20.0
        post = np.array([cx[t + 5 : t + 40].sum(), cy[t + 5 : t + 40].sum()]) - pre * 35
        click_disp.append(np.hypot(*post) / cpcm * 10)  # mm
        # the submovements between the previous shot and this one
        idx = [i for i, (a, b) in enumerate(subs) if a >= prev and b <= t + 5]
        if idx:
            nsub_shot.append(len(idx))
            a0, b0 = subs[idx[0]]
            p = np.array([yaw[b0 - 1] - yaw[a0], pit[b0 - 1] - pit[a0]])
            tot = np.array([yaw[t] - yaw[a0], pit[t] - pit[a0]])
            if np.linalg.norm(p) > 0.5:
                u = p / np.linalg.norm(p)
                gain.append(float(np.linalg.norm(p) / max(1e-6, tot @ u)))
                if len(idx) > 1:
                    a1, b1 = subs[idx[1]]
                    q = np.array([yaw[b1 - 1] - yaw[a1], pit[b1 - 1] - pit[a1]])
                    rev_first.append(float(q @ u < 0))
        prev = t
    f["shot_speed_med"] = _nan(np.median(shot_v)) if shot_v else np.nan
    f["shot_dwell_med"] = _nan(np.median(dwell)) if dwell else np.nan
    f["click_disp_mm_med"] = _nan(np.median(click_disp)) if click_disp else np.nan
    f["subs_per_shot"] = _nan(np.median(nsub_shot)) if nsub_shot else np.nan
    f["first_corr_reverse"] = _nan(np.mean(rev_first)) if rev_first else np.nan
    f["primary_gain_med"] = _nan(np.median(gain)) if gain else np.nan
    f["primary_gain_iqr"] = _nan(np.subtract(*np.percentile(gain, [75, 25]))) if len(gain) > 4 else np.nan
    # --- slow movement: steppedness (stick-slip) beyond what quantization explains:
    # only 20 ms windows that average ≥ 1.5 counts/ms, where a smooth hand gives few zeros
    raw = np.abs(cx) + np.abs(cy)
    W = 20
    nw = len(raw) // W
    win = raw[: nw * W].reshape(nw, W)
    spw = speed[: nw * W].reshape(nw, W).mean(1)
    rate = win.sum(1) / W
    okw = (rate >= 1.5) & (spw < 60)
    f["slow_zero_frac"] = float(np.mean(win[okw] == 0)) if okw.sum() > 20 else np.nan
    # velocity spectrum on CONTIGUOUS stretches of slow movement (≥ 256 ms), per axis,
    # Hann-windowed and zero-padded so the 6–16 Hz band has fine bins
    slow = (speed > 2) & (speed < 40)
    vx = np.diff(yaw) * 1000
    vz = np.diff(pit) * 1000
    psd = None
    i = 0
    n = len(slow) - 1
    while i < n:
        if slow[i]:
            j = i
            while j < n and slow[j]:
                j += 1
            for a in range(i, j - 255, 256):
                for comp in (vx, vz):
                    x = comp[a : a + 256]
                    x = (x - x.mean()) * np.hanning(256)
                    p = np.abs(np.fft.rfft(x, 2048)) ** 2
                    psd = p if psd is None else psd + p
            i = j
        i += 1
    if psd is not None:
        fr = np.fft.rfftfreq(2048, 1 / 1000)
        band = (fr >= 6) & (fr <= 16)
        low = (fr >= 1) & (fr <= 3)
        broad = (fr >= 1) & (fr <= 30)
        tot = max(1e-12, psd[broad].sum())
        f["tremor_share"] = float(psd[band].sum() / tot)
        f["tremor_peak_hz"] = float((fr[band] * psd[band]).sum() / max(1e-12, psd[band].sum()))  # band centroid
        f["wobble_share"] = float(psd[low].sum() / tot)
    else:
        f["tremor_share"] = f["tremor_peak_hz"] = f["wobble_share"] = np.nan
    # pursuit smoothness: velocity peaks per second while moving steadily
    mov = speed > 8
    f["moving_frac"] = float(mov.mean())
    if mov.sum() > 500:
        vv = speed.copy()
        pk = (vv[1:-1] > vv[:-2]) & (vv[1:-1] > vv[2:]) & mov[1:-1]
        f["vel_peaks_per_s"] = float(pk.sum() / (mov.sum() / 1000))
        f["speed_cv"] = float(vv[mov].std() / vv[mov].mean())
    else:
        f["vel_peaks_per_s"] = np.nan
        f["speed_cv"] = np.nan
    # direction reversals per second (horizontal), while moving
    sgn = np.sign(vy[mov]) if mov.sum() else np.zeros(0)
    f["reversals_per_s"] = float((np.diff(sgn) != 0).sum() / max(1e-3, mov.sum() / 1000)) if len(sgn) > 2 else np.nan
    f["path_cm_per_min"] = float(np.hypot(cx, cy).sum() / cpcm / (len(cx) / 60000))
    return f


def tier_b(s: dict) -> dict:
    """Needs the targets: where they were each frame (`tpath`: t, id, yaw, pitch, rDeg)."""
    f = tier_a(s)
    cx, cy, dpc, _ = _series(s)
    yaw = np.cumsum(cx) * dpc
    pit = -np.cumsum(cy) * dpc
    tp = np.array(s["tpath"], dtype=float) if s.get("tpath") else np.zeros((0, 5))
    if not len(tp):
        return f
    sos = butter(2, 7, fs=1000, output="sos")
    speed = np.hypot(np.gradient(sosfiltfilt(sos, yaw)), np.gradient(sosfiltfilt(sos, pit))) * 1000
    # reaction: first appearance of each target → movement onset toward it
    rts, land_along, land_perp, land_vert, err_track, lag_sign = [], [], [], [], [], []
    first = {}
    for row in tp:
        first.setdefault(int(row[1]), row)
    for tid, row in first.items():
        t0 = int(row[0])
        if t0 < 50 or t0 > len(yaw) - 600:
            continue
        e0 = np.array([row[2] - yaw[t0], row[3] - pit[t0]])
        if np.linalg.norm(e0) < 3 * row[4]:
            continue
        if speed[t0] > START_DEG_S:
            continue  # already moving when it appeared: no clean reaction to read
        on = np.argmax(speed[t0 : t0 + 600] > START_DEG_S)
        if on == 0:
            continue
        rts.append(on)
        a = t0 + on
        b = a
        while b < len(speed) - 1 and speed[b] > END_DEG_S:
            b += 1
        q = tp[(tp[:, 1] == tid) & (tp[:, 0] <= b)]
        if not len(q):
            continue
        tgt = q[-1]
        e = np.array([tgt[2] - yaw[b], tgt[3] - pit[b]])
        u = e0 / np.linalg.norm(e0)
        land_along.append(-(e @ u) / tgt[4])  # + past the target, in radii
        land_perp.append(abs(e[0] * -u[1] + e[1] * u[0]) / tgt[4])
        land_vert.append(abs(e[1]) / tgt[4])
    f["rt_med"] = _nan(np.median(rts)) if rts else np.nan
    f["land_along_med"] = _nan(np.median(land_along)) if land_along else np.nan
    f["land_past_rate"] = _nan(np.mean(np.array(land_along) > 0)) if land_along else np.nan
    f["land_perp_med"] = _nan(np.median(land_perp)) if land_perp else np.nan
    f["land_vert_med"] = _nan(np.median(land_vert)) if land_vert else np.nan
    # tracking error and lag: is the crosshair behind (−) or ahead (+) of the target's motion
    ids = np.unique(tp[:, 1])
    for tid in ids:
        q = tp[tp[:, 1] == tid]
        if len(q) < 30:
            continue
        t = q[:, 0].astype(int).clip(0, len(yaw) - 1)
        e = np.stack([q[:, 2] - yaw[t], q[:, 3] - pit[t]], 1)
        v = np.gradient(q[:, 2:4], q[:, 0], axis=0)
        sp = np.linalg.norm(v, axis=1)
        near = np.linalg.norm(e, axis=1) < 4 * q[:, 4]
        mv = near & (sp > 0.004)
        if mv.sum() > 10:
            err_track.append(np.median(np.linalg.norm(e[mv], axis=1) / q[mv, 4]))
            lag_sign.append(np.median(-(e[mv] * v[mv]).sum(1) / sp[mv] / q[mv, 4]))
    f["track_err_med"] = _nan(np.median(err_track)) if err_track else np.nan
    f["track_lead_med"] = _nan(np.median(lag_sign)) if lag_sign else np.nan
    return f
