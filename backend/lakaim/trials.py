"""Análise por alvo. O trainer do navegador sabe ONDE está cada alvo, então as
medidas são contra o alvo real (no aimscope, o alvo do KovaaK's era estimado).

Coordenadas: (yaw, pitch) em graus. Para direções e projeções usamos o plano
tangente local, com o yaw encolhido pelo cos do pitch do alvo; para distâncias
escalares, a separação angular de verdade.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from scipy.signal import find_peaks

from .kinematics import Kinematics
from .measures import sparc
from .segments import HI_DEG_S, LO_DEG_S, Bout

# Do alvo na tela ao músculo leva ~100 ms no mínimo. Movimento rumo ao alvo que
# começa antes disso não é reação: é aposta (antecipação). Na 1ª sessão real,
# 55 de 80 flicks saíram antes de 100 ms rumo ao CENTRO da parede, e não ao alvo.
ANTICIPATION_MS = 100
ONSET_FRACTION = 0.10  # o início é onde a velocidade rumo ao alvo passa de 10% do pico
ONSET_FLOOR_DEG_S = 2.0  # ... e dali desce a rampa até o pé, acima do tremor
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
    """Separação angular (graus), aceita arrays."""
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
    """Início do movimento RUMO AO ALVO depois do spawn.

    A mão quase nunca está parada quando o alvo nasce: num flick rápido ela
    ainda escorrega do abate anterior. Por isso o início é medido na componente
    da velocidade na direção do alvo (o que afasta ou cruza não conta), a partir
    do flick principal (50% do pico) andando para trás até 10% do pico. Se a
    mão já ia rumo ao alvo no spawn, o início é o próprio spawn (antecipação).
    """
    vu = kin.vyaw[i_s : i_e + 1] * cosk * u[0] + kin.vpitch[i_s : i_e + 1] * u[1]
    peak = float(np.max(vu)) if len(vu) else 0.0
    if peak < HI_DEG_S:
        return None
    level = max(LO_DEG_S, ONSET_FRACTION * peak)
    k = int(np.nonzero(vu >= 0.5 * peak)[0][0])
    while k > 0 and vu[k - 1] > level:
        k -= 1
    # 10% de um flick de 230°/s ainda é 23°/s: desce a rampa até o pé dela
    while k > 0 and ONSET_FLOOR_DEG_S < vu[k - 1] < vu[k]:
        k -= 1
    return i_s + k


# Uma correção é um submovimento que MOVE a mira de verdade. O tremor faz a
# velocidade oscilar (±4 counts dão picos de 7°/s), mas desloca centésimos de
# grau; a correção de um flick que passou do alvo desloca graus.
SUBMOVE_MIN_DEG_S = 3.0
SUBMOVE_PROMINENCE_DEG_S = 2.0
# Um submovimento de verdade sobe de perto do zero (proeminência ≈ altura); a
# ondulação do tremor sobre uma correção de 25°/s tem proeminência de 2–4°/s.
SUBMOVE_RELATIVE_PROMINENCE = 0.3
SUBMOVE_MIN_GAP_MS = 20
CORRECTION_MIN_DEG = 0.2


def _corrections(kin: Kinematics, onset: int, i_e: int, cosk: float) -> int:
    """Submovimentos depois do primeiro, do início do movimento até o abate.

    O perfil de velocidade é cortado nos mínimos entre picos; cada pedaço é um
    submovimento. Conta o que desloca a mira (deslocamento LÍQUIDO, do começo
    ao fim do pedaço) pelo menos CORRECTION_MIN_DEG: o vaivém do tremor soma
    caminho, mas não sai do lugar.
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
    error_deg: np.ndarray  # erro por amostra da grade, dentro da sessão
    lead_deg: np.ndarray  # erro de yaw com sinal: + à frente do alvo, − atrás
    reversal_lags_ms: list[float]
    reversals: int
    lost_reversals: int  # realinhou depois de 350 ms ou não realinhou


REVERSAL_SIDE_MS = 40
REVERSAL_MIN_SPEED = 12.0  # deg/s dos dois lados: abaixo disso é curva, não tranco


def _reversals(vt: np.ndarray, fs: float, min_speed: float = REVERSAL_MIN_SPEED) -> np.ndarray:
    """Inversões BRUSCAS do alvo: rápido para um lado 40 ms antes e rápido para o
    outro 40 ms depois. Numa curva suave o alvo desacelera até parar (não há
    tranco para realinhar). E não depende de o pico cair numa amostra: com a
    velocidade calculada exatamente zero no pico, a regra antiga (troca de sinal
    sem zeros) perdia metade das inversões."""
    k = max(1, int(REVERSAL_SIDE_MS * fs / 1000.0))
    if len(vt) <= 2 * k:
        return np.array([], dtype=int)
    before, after = vt[:-2 * k], vt[2 * k :]
    sharp = (np.abs(before) >= min_speed) & (np.abs(after) >= min_speed) & (
        np.sign(before) != np.sign(after)
    )
    idx = np.nonzero(sharp)[0] + k  # o centro da janela
    out: list[int] = []
    for i in idx:
        if out and i - out[-1] <= 2 * k:
            # mesma inversão vista por várias janelas: fica o ponto onde a velocidade cruza o zero
            continue
        seg = vt[i - k : i + k + 1]
        cross = np.nonzero(np.sign(seg[1:]) != np.sign(seg[:-1]))[0]
        out.append(int(i - k + (cross[0] + 1 if len(cross) else k)))
    return np.array(out, dtype=int)


def tracking(kin: Kinematics, target: dict, path: np.ndarray, duration_ms: float) -> Tracking:
    """path: matriz (n, 4) de [t_ms, id, x, y] na parede z = target['z']."""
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

    # velocidade do alvo pela própria trajetória gravada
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
        # o sentido novo é lido depois da inversão: no cruzamento a velocidade pode ser 0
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
