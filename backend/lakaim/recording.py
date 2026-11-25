"""Gravação de partida do gravador Rust (recorder/) → duelos.

Uma gravação é a pasta que o `lakaim-recorder` escreve:

    manifest.json     sens, DPI, FOV, cor do contorno, âncora QPC ↔ relógio
    mouse.parquet     Raw Input: ts_qpc, dx, dy, button_flags (1000 Hz ou mais)
    screen.parquet    um registro por quadro da tela (ts_qpc, ...)
    enemies.parquet   caixas da cor do contorno: ts_qpc, k, cx, cy, w, h, top, cells
                      (pixels relativos ao centro da tela, +y PARA BAIXO)

Tudo no mesmo relógio QPC, então a mira (o mouse) e o inimigo (a tela) se
casam por construção. Das caixas aos duelos:

1. Forma: inimigo é mais alto que largo e não ocupa meia tela. Corta faixas,
   barras e textos vermelhos.
2. Trilhas: as caixas são ligadas quadro a quadro no espaço do MUNDO (ângulo da
   câmera + ângulo da caixa na tela): um inimigo parado no mundo fica parado
   ali mesmo quando a câmera gira.
3. HUD: o que fica parado na TELA enquanto a câmera gira é interface, não
   inimigo.
4. Persistência: um duelo dura pelo menos alguns quadros.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .kinematics import Kinematics, from_mouse
from .trials import ANTICIPATION_MS, _onset, _reversals

LEFT_DOWN = 0x0001
VALORANT_YAW = 0.07  # graus por count com sens 1

MIN_ASPECT = 1.0  # altura / largura
MAX_WIDTH_FRAC = 0.25  # da largura da tela
LINK_DEG = 3.0  # salto máximo no mundo entre quadros vizinhos da mesma trilha
LINK_GAP_MS = 150.0  # buraco máximo na trilha (oclusão curta, quadro sem detecção)
MIN_TRACK_MS = 80.0
HUD_SCREEN_DEG = 0.6  # trilha que mexe menos que isto na tela...
HUD_CAMERA_DEG = 4.0  # ...enquanto a câmera gira mais que isto é HUD
HEAD_FROM_TOP = 0.09  # o centro da cabeça fica a ~9% da altura da caixa, a partir do topo
HEAD_RADIUS = 0.065  # raio da cabeça ≈ 6,5% da altura do corpo
WINDOW_MS = 1500.0  # quanto tempo depois de aparecer olhamos a resposta do jogador
OVERSHOOT_AFTER_REACH_MS = 300.0  # o overshoot é procurado até este tempo depois de chegar na cabeça


@dataclass
class Recording:
    manifest: dict
    mouse: np.ndarray  # (n, 4): t_ms, dx, dy, button_flags
    frames_ms: np.ndarray  # instantes dos quadros
    enemies: np.ndarray  # (m, 9): t_ms, k, cx, cy, w, h, top, cells, sw (largura da tela no quadro)
    width: int
    height: int
    screen_stats: dict = field(default_factory=dict)  # screen_stats.json do gravador (saúde da captura, censo de cor)


def _qpc_to_ms(ts, manifest: dict) -> np.ndarray:
    return (np.asarray(ts, dtype=np.float64) - manifest["qpc_at_start"]) / manifest["qpc_frequency"] * 1000.0


def load(folder: Path) -> Recording:
    import pyarrow.parquet as pq

    folder = Path(folder)
    man = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    m = pq.read_table(folder / "mouse.parquet").to_pydict()
    mouse = np.column_stack(
        [_qpc_to_ms(m["ts_qpc"], man), m["dx"], m["dy"], m.get("button_flags", [0] * len(m["dx"]))]
    ).astype(float)
    frames = np.array([])
    if (folder / "screen.parquet").exists():
        frames = _qpc_to_ms(pq.read_table(folder / "screen.parquet", columns=["ts_qpc"]).to_pydict()["ts_qpc"], man)
    stats = {}
    if (folder / "screen_stats.json").exists():
        stats = json.loads((folder / "screen_stats.json").read_text(encoding="utf-8"))
    width = int(stats.get("width") or 1920)
    enemies = np.zeros((0, 9))
    if (folder / "enemies.parquet").exists():
        e = pq.read_table(folder / "enemies.parquet").to_pydict()
        if e["ts_qpc"]:
            # desde o gravador 0.3.0 cada caixa traz a largura da tela do quadro (o
            # monitor pode mudar no meio da partida); antes, a do screen_stats
            sw = e.get("sw") or [width] * len(e["ts_qpc"])
            enemies = np.column_stack(
                [_qpc_to_ms(e["ts_qpc"], man), e["k"], e["cx"], e["cy"], e["w"], e["h"], e["top"], e["cells"], sw]
            ).astype(float)
    return Recording(man, mouse, frames, enemies, width, int(stats.get("height") or 1080), stats)


# ------------------------------------------------------------------ duelos


@dataclass
class Duel:
    t_appear_ms: float
    duration_ms: float
    # onde o inimigo apareceu em relação à mira (graus; +x direita, +y CIMA)
    offset_yaw: float
    offset_pitch: float
    head_offset_pitch: float  # altura da cabeça menos a altura da mira: o erro de posicionamento
    flick_deg: float  # distância da mira até a cabeça no instante em que apareceu
    head_radius_deg: float
    body_height_deg: float
    enemy_speed_deg_s: float  # velocidade angular do inimigo no MUNDO (descontada a câmera)
    enemy_reversals: int
    reaction_ms: float | None
    anticipated: bool
    reach_ms: float | None  # do aparecer até a mira chegar na cabeça
    first_shot_ms: float | None
    first_shot_on_body: bool | None
    overshoot_deg: float | None
    likely_kill: bool  # o inimigo some até 400 ms depois de um tiro em cima dele


@dataclass
class DuelReport:
    duels: list[Duel] = field(default_factory=list)
    candidates: int = 0  # caixas que passaram na forma
    boxes: int = 0  # caixas da cor do contorno, antes de qualquer filtro
    dropped_shape: int = 0
    dropped_hud: int = 0
    dropped_short: int = 0
    quality: dict = field(default_factory=dict)
    # o que impediu (ou atrapalhou) achar duelos, do mais grave para o menos:
    # [{"code": ..., "message": ...}], em português, para a tela
    problems: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["summary"] = summarize(self.duels)
        return d


def _deg_per_count(man: dict) -> float:
    scale = (man.get("sens_scale") or "valorant").lower()
    base = {"valorant": VALORANT_YAW, "cs2": 0.022, "cs": 0.022, "overwatch": 0.0066}.get(scale, VALORANT_YAW)
    return base * float(man.get("sens") or 1.0)


def _pixel_to_deg(px: np.ndarray, width: int, fov_h: float) -> np.ndarray:
    focal = (width / 2.0) / math.tan(math.radians(fov_h / 2.0))
    return np.degrees(np.arctan(px / focal))


def extract(rec: Recording) -> DuelReport:
    man = rec.manifest
    dpc = _deg_per_count(man)
    fov = float(man.get("fov_h") or 103.0)
    rep = DuelReport()
    if len(rec.mouse) < 10:
        rep.quality = {"error": "a gravação quase não tem movimento de mouse"}
        rep.problems = [{"code": "no_mouse", "message": "A gravação quase não tem movimento de mouse: o gravador "
                         "estava aberto durante a partida?"}]
        rep.quality["problems"] = rep.problems
        return rep
    duration = float(max(rec.mouse[-1, 0], rec.frames_ms[-1] if len(rec.frames_ms) else 0.0)) + 1.0
    kin = from_mouse(rec.mouse[:, :3], dpc, duration)
    clicks = rec.mouse[(rec.mouse[:, 3].astype(int) & LEFT_DOWN) != 0, 0]

    e = rec.enemies
    rep.boxes = int(len(e))
    shape = (e[:, 5] >= MIN_ASPECT * e[:, 4]) & (e[:, 4] <= MAX_WIDTH_FRAC * e[:, 8]) if len(e) else np.array([], bool)
    e = e[shape] if len(e) else e
    rep.candidates = int(len(e))
    rep.dropped_shape = rep.boxes - rep.candidates

    # tudo em graus: o ângulo da caixa na tela e a posição dela no mundo
    rows = []
    for t, _k, cx, cy, w, h, top, _cells, sw in e:
        # a câmera NO INSTANTE do quadro: num flick de 200°/s, 1 ms de desencontro já
        # desloca o inimigo meio grau no mundo e inventa troca de lado
        cam_y = float(np.interp(t, kin.t, kin.yaw))
        cam_p = float(np.interp(t, kin.t, kin.pitch))

        def deg(px: float) -> float:
            return float(_pixel_to_deg(np.array([px]), int(sw), fov)[0])

        ax = deg(cx)
        ay = -deg(cy)  # tela: +y para baixo
        head_y = top + HEAD_FROM_TOP * h
        ahead = -deg(head_y)
        hdeg = deg(cy + h / 2) - deg(cy - h / 2)
        wdeg = deg(cx + w / 2) - deg(cx - w / 2)
        rows.append((t, ax, ay, ahead, hdeg, wdeg, cam_y + ax, cam_p + ay))

    tracks: list[list[tuple]] = []
    for r in sorted(rows):
        best, best_d = None, LINK_DEG
        for tr in tracks:
            last = tr[-1]
            if r[0] - last[0] > LINK_GAP_MS or r[0] <= last[0]:
                continue
            d = math.hypot(r[6] - last[6], r[7] - last[7])
            if d < best_d:
                best, best_d = tr, d
        if best is None:
            tracks.append([r])
        else:
            best.append(r)

    for tr in tracks:
        dur = tr[-1][0] - tr[0][0]
        if dur < MIN_TRACK_MS:
            rep.dropped_short += 1
            continue
        ax = np.array([p[1] for p in tr])
        ay = np.array([p[2] for p in tr])
        i0, i1 = kin.index(tr[0][0]), kin.index(tr[-1][0])
        cam_moved = float(np.hypot(np.ptp(kin.yaw[i0 : i1 + 1]), np.ptp(kin.pitch[i0 : i1 + 1])))
        screen_moved = float(np.hypot(np.ptp(ax), np.ptp(ay)))
        if cam_moved > HUD_CAMERA_DEG and screen_moved < HUD_SCREEN_DEG:
            rep.dropped_hud += 1
            continue
        rep.duels.append(_duel(tr, kin, clicks))

    rep.duels.sort(key=lambda d: d.t_appear_ms)
    rep.quality = {
        "mouse_events": int(len(rec.mouse)),
        "frames": int(len(rec.frames_ms)),
        "screen": [rec.width, rec.height],
        "fov_h": fov,
        "deg_per_count": dpc,
        "enemy_color": man.get("enemy_color"),
        "recorder_version": man.get("app_version"),
        **_screen_coverage(rec),
    }
    rep.problems = diagnose(rec, rep)
    rep.quality["problems"] = rep.problems
    return rep


# ------------------------------------------------------------- diagnóstico

SCREEN_GAP_MS = 1000.0  # sem quadro por mais que isto = a tela não estava sendo capturada
COLOR_PT = {"red": "vermelho", "purple": "roxo", "yellow": "amarelo"}
# a mesma faixa de matiz do gravador (recorder/crates/vision), para gravações antigas
HUE_RANGE = {"red": (345.0, 12.0), "purple": (268.0, 305.0), "yellow": (48.0, 66.0)}
HUE_NEAR_DEG = 20.0  # "perto da cor": até 20° fora da faixa aceita
RECORDER_REOPENS = (0, 3, 0)  # a partir desta versão o gravador reabre a captura de tela sozinho
WHERE_COLOR = "Configurações do Valorant → Geral → Acessibilidade → cor de destaque dos inimigos"
WHERE_WINDOW = "Configurações do Valorant → Vídeo → Modo de exibição → Janela sem bordas"


def _version(v) -> tuple[int, ...] | None:
    try:
        return tuple(int(x) for x in str(v).split(".")[:3])
    except ValueError:
        return None  # "synth" e afins


def _screen_coverage(rec: Recording) -> dict:
    """Quanto da gravação teve imagem: a captura de tela pode cair no meio
    (troca de modo de tela) e o mouse seguir gravando sozinho."""
    f = rec.frames_ms
    end = max(float(rec.mouse[-1, 0]) if len(rec.mouse) else 0.0, float(f[-1]) if len(f) else 0.0)
    if len(f) < 2:
        return {"recording_s": end / 1000.0, "screen_s": 0.0, "screen_last_s": float(f[-1]) / 1000.0 if len(f) else None,
                "screen_coverage": 0.0}
    d = np.diff(f)
    covered = float(d[d <= SCREEN_GAP_MS].sum()) / 1000.0
    return {
        "recording_s": end / 1000.0,
        "screen_s": covered,
        "screen_last_s": float(f[-1]) / 1000.0,
        "screen_coverage": covered / (end / 1000.0) if end > 0 else 0.0,
    }


def _in_hue(h: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return (h >= lo) | (h <= hi) if lo > hi else (h >= lo) & (h <= hi)


def _census_hint(stats: dict, color: str, cor: str) -> str:
    """O censo de cor do gravador (0.3.0+): pixels de cor viva por faixa de 10° de
    matiz. Separa "a cor configurada no jogo é outra" de "a faixa precisa de ajuste"."""
    hist = np.asarray(stats.get("hue_hist") or [], float)
    check = f" Confira a cor do contorno ({WHERE_COLOR}) e o modo de janela sem borda ({WHERE_WINDOW})."
    if len(hist) != 36 or hist.sum() <= 0:
        return check
    lo, hi = stats.get("enemy_hue_range") or HUE_RANGE.get(color, (0.0, 0.0))
    centers = np.arange(36) * 10.0 + 5.0
    inside = _in_hue(centers, lo, hi)
    near = _in_hue(centers, (lo - HUE_NEAR_DEG) % 360, (hi + HUE_NEAR_DEG) % 360) & ~inside
    total, n_in, n_near = hist.sum(), hist[inside].sum(), hist[near].sum()
    if n_near > max(2 * n_in, 0.02 * total):
        peak = int(centers[near][np.argmax(hist[near])])
        return (f" Mas a tela teve bastante cor viva perto do {cor} (matiz por volta de {peak}°), logo fora da faixa que o "
                f"gravador aceita ({lo:.0f}°–{hi:.0f}°): pode ser a calibração da cor. Avise o Lakaim com esta gravação.")
    if n_in > 0.01 * total:
        return (f" A tela teve {cor} vivo, mas em manchas pequenas demais para um contorno (menos de 4 células de 9 px)."
                f" Os inimigos estavam muito longe, ou o {cor} era do cenário.")
    return f" A tela quase não teve {cor} vivo: o contorno dos inimigos está noutra cor?" + check


def diagnose(rec: Recording, rep: DuelReport) -> list[dict]:
    """Por que a gravação deu poucos (ou nenhum) duelos, do mais grave para o
    menos, em frases que o jogador entende e consegue corrigir."""
    from .generator import MIN_DUELS

    out: list[dict] = []
    q, st, man = rep.quality, rec.screen_stats, rec.manifest
    color = man.get("enemy_color")
    cor = COLOR_PT.get(color or "", color or "?")
    ver = _version(man.get("app_version"))
    old = ver is not None and ver < RECORDER_REOPENS
    total, screen_s, last = q["recording_s"], q["screen_s"], q["screen_last_s"]
    exclusive = man.get("game_window_mode") == "fullscreen"
    fix_mode = (f" O seu Valorant estava em tela cheia exclusiva: troque para janela sem borda ({WHERE_WINDOW})."
                if exclusive else f" Jogue em janela sem borda ({WHERE_WINDOW}).")

    if not color:
        out.append({"code": "no_color", "message": "A gravação foi feita sem detecção de inimigos (sem cor de contorno). "
                    "Grave de novo pela aba Gravador, escolhendo a cor."})
        return out
    if not len(rec.frames_ms):
        err = f" O gravador disse: {st['last_error']}." if st.get("last_error") else ""
        out.append({"code": "no_screen", "message": "A tela não foi capturada: nenhum quadro." + err + fix_mode})
        return out
    if total >= 30 and q["screen_coverage"] < 0.5:
        if last is not None and last < 0.5 * total and (old or "reopens" not in st):
            msg = (f"A captura de tela parou aos {last:.0f} s de {total:.0f} s de gravação, e o resto da partida ficou sem "
                   "imagem: o mouse gravou sozinho. O Windows interrompe a captura quando o jogo troca o modo de tela "
                   "(ao abrir em tela cheia ou no alt-tab)")
            msg += (f", e o gravador {man.get('app_version')} desistia na primeira vez. Baixe o gravador novo nesta página: "
                    "a partir da 0.3.0 ele reabre a captura sozinho." if old else ".")
            out.append({"code": "screen_stopped", "message": msg + fix_mode})
        else:
            err = f" Último erro do gravador: {st['last_error']}." if st.get("last_error") else ""
            out.append({"code": "screen_gaps", "message": (
                f"A tela só foi capturada em {screen_s:.0f} s de {total:.0f} s de gravação.{err} A tela cheia exclusiva "
                "pode não entregar quadros ao gravador." + fix_mode)})

    if rep.boxes == 0:
        out.append({"code": "no_color_seen", "message": f"Nenhum contorno {cor} visto em {screen_s:.0f} s de tela."
                    + _census_hint(st, color, cor)})
    elif rep.candidates == 0:
        out.append({"code": "no_person_shape", "message": (
            f"Vimos {rep.boxes} caixas {cor}, mas nenhuma com forma de pessoa (mais alta que larga): parecem HUD ou "
            f"cenário. Confira se o contorno dos inimigos é mesmo {cor} ({WHERE_COLOR}).")})
    elif not rep.duels:
        out.append({"code": "no_tracks", "message": (
            f"Vimos {rep.candidates} caixas {cor} com forma de pessoa, mas nenhuma virou duelo: {rep.dropped_short} "
            f"sumiram em menos de {MIN_TRACK_MS:.0f} ms e {rep.dropped_hud} ficaram paradas na tela enquanto a câmera "
            "girava (HUD).")})
    if 0 < len(rep.duels) < MIN_DUELS:
        out.append({"code": "few_duels", "message": (
            f"Só {len(rep.duels)} duelo(s) na partida; o gerador precisa de pelo menos {MIN_DUELS}. Grave uma partida "
            "mais longa (um mata-mata serve).")})
    return out


def _duel(tr: list[tuple], kin: Kinematics, clicks: np.ndarray) -> Duel:
    t0 = tr[0][0]
    t_end = tr[-1][0]
    _, ax, ay, ahead, hdeg, wdeg, wy, wp = tr[0]
    i_s = kin.index(t0)
    i_e = kin.index(min(t_end, t0 + WINDOW_MS))
    # direção da cabeça a partir da mira
    d = np.array([ax, ahead])
    flick = float(np.hypot(*d))
    react = None
    anticipated = False
    if flick > 0.3 and i_e > i_s + 5:
        onset = _onset(kin, i_s, i_e, d / flick, 1.0)
        if onset is not None:
            react = float((onset - i_s) * 1000.0 / kin.fs)
            anticipated = bool(react < ANTICIPATION_MS)
    # quando a mira chegou na cabeça (posição da cabeça acompanhando a trilha)
    reach = None
    over = None
    head_r = HEAD_RADIUS * hdeg
    track_t = np.array([p[0] for p in tr])
    head_world_yaw = np.array([p[6] for p in tr])
    head_world_pitch = np.array([p[7] - p[2] + p[3] for p in tr])  # mundo da cabeça
    for j in range(i_s, i_e + 1):
        t = kin.t[j]
        hy = np.interp(t, track_t, head_world_yaw)
        hp = np.interp(t, track_t, head_world_pitch)
        if math.hypot(kin.yaw[j] - hy, kin.pitch[j] - hp) <= max(head_r, 0.25):
            reach = t - t0
            break
    if flick > 0.3 and reach is not None:
        # overshoot: quanto a mira passou da cabeça NA DIREÇÃO DO FLICK, medido contra a
        # cabeça naquele instante (acompanhar um inimigo em strafe não é passar dela), do
        # aparecer até 300 ms depois de chegar nela (depois disso já é tracking)
        u = d / flick
        j_end = min(i_e, kin.index(t0 + reach + OVERSHOOT_AFTER_REACH_MS))
        tt = kin.t[i_s : j_end + 1]
        hy = np.interp(tt, track_t, head_world_yaw)
        hp = np.interp(tt, track_t, head_world_pitch)
        past = (kin.yaw[i_s : j_end + 1] - hy) * u[0] + (kin.pitch[i_s : j_end + 1] - hp) * u[1]
        over = max(0.0, float(np.max(past))) if len(past) else None
    shots = clicks[(clicks >= t0) & (clicks <= t0 + WINDOW_MS)]
    first_shot = on_body = None
    likely_kill = False
    if len(shots):
        ts = float(shots[0])
        first_shot = ts - t0
        j = kin.index(ts)
        by = np.interp(ts, track_t, head_world_yaw)
        bp = np.interp(ts, track_t, np.array([p[7] for p in tr]))
        on_body = bool(abs(kin.yaw[j] - by) <= wdeg / 2 and abs(kin.pitch[j] - bp) <= hdeg / 2)
        likely_kill = bool(on_body and t_end - ts <= 400)
    speed, reversals = _enemy_motion(track_t, np.array([p[6] for p in tr]))
    return Duel(
        t_appear_ms=t0,
        duration_ms=t_end - t0,
        offset_yaw=ax,
        offset_pitch=ay,
        head_offset_pitch=ahead,
        flick_deg=flick,
        head_radius_deg=head_r,
        body_height_deg=hdeg,
        enemy_speed_deg_s=speed,
        enemy_reversals=reversals,
        reaction_ms=react,
        anticipated=anticipated,
        reach_ms=reach,
        first_shot_ms=first_shot,
        first_shot_on_body=on_body,
        overshoot_deg=over,
        likely_kill=likely_kill,
    )


ENEMY_GRID_HZ = 200.0
ENEMY_SMOOTH_MS = 40.0


def _enemy_motion(t_ms: np.ndarray, world_yaw: np.ndarray) -> tuple[float, int]:
    """Velocidade do inimigo no mundo e quantas vezes ele trocou de lado.

    A trilha é reamostrada numa grade uniforme e suavizada (média de 40 ms): a
    posição no mundo soma a mira quantizada em counts com a caixa quantizada em
    pixel, e esse serrilhado a 144 Hz vira vários °/s de ruído na velocidade. A
    troca de lado usa a mesma regra do tracking: rápido antes e depois, sentidos
    opostos, com o limiar relativo à velocidade do próprio inimigo."""
    if len(t_ms) < 3 or t_ms[-1] <= t_ms[0]:
        return 0.0, 0
    grid = np.arange(t_ms[0], t_ms[-1], 1000.0 / ENEMY_GRID_HZ)
    if len(grid) < 5:
        return 0.0, 0
    y = np.interp(grid, t_ms, world_yaw)
    k = max(1, int(ENEMY_SMOOTH_MS * ENEMY_GRID_HZ / 1000.0))
    ys = np.convolve(np.pad(y, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, mode="valid")
    v = np.gradient(ys, 1.0 / ENEMY_GRID_HZ)
    speed = float(np.median(np.abs(v)))
    flips = _reversals(v, ENEMY_GRID_HZ, min_speed=max(3.0, 0.4 * speed))
    return speed, int(len(flips))


def _med(values) -> float | None:
    v = [x for x in values if x is not None and np.isfinite(x)]
    return float(np.median(v)) if v else None


def summarize(duels: list[Duel]) -> dict:
    if not duels:
        return {"duels": 0}
    return {
        "duels": len(duels),
        "flick_deg": _med(d.flick_deg for d in duels),
        "head_offset_pitch": _med(d.head_offset_pitch for d in duels),  # + = cabeça acima da mira
        "head_radius_deg": _med(d.head_radius_deg for d in duels),
        "enemy_speed_deg_s": _med(d.enemy_speed_deg_s for d in duels),
        "reaction_ms": _med(d.reaction_ms for d in duels if not d.anticipated),
        "anticipated_rate": float(np.mean([d.anticipated for d in duels])),
        "reach_ms": _med(d.reach_ms for d in duels),
        "first_shot_ms": _med(d.first_shot_ms for d in duels),
        "first_shot_on_body_rate": float(np.mean([d.first_shot_on_body for d in duels if d.first_shot_on_body is not None]))
        if any(d.first_shot_on_body is not None for d in duels)
        else None,
        "overshoot_deg": _med(d.overshoot_deg for d in duels),
        "likely_kill_rate": float(np.mean([d.likely_kill for d in duels])),
        "side_right_rate": float(np.mean([d.offset_yaw > 0 for d in duels])),
    }
