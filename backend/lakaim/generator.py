"""Gerador de cenários: os duelos da partida (recording.py) + a pontuação no
Lakaim → uma ScenarioSpec nova, no mesmo formato do catálogo
(web/src/trainer/catalog.ts), que o motor do navegador roda direto.

As regras são determinísticas e explicadas no próprio cenário (`source.rules`):
o agente escolhe o FOCO e o nome, mas os números vêm dos duelos medidos.

- De onde nasce: os ângulos dos duelos em relação à mira (até a CABEÇA, então o
  erro de altura do posicionamento entra junto), espelhados na horizontal para
  o lado não ficar previsível.
- Tamanho: o raio de cabeça mediano nas distâncias em que ele lutou.
- Movimento: strafe com a velocidade e as trocas de lado medidas nos inimigos,
  limitado a 85% do equilíbrio da Faísca adaptativa (se houver).
- Foco: os duelos do foco pesam em dobro na amostragem.
"""

from __future__ import annotations

import hashlib
import json
import time

import numpy as np

FOCUSES = {
    "todos": "todos os duelos",
    "lentos": "os duelos em que a mira demorou mais a chegar na cabeça",
    "primeiro_tiro": "os duelos em que o primeiro tiro saiu fora do corpo",
    "overshoot": "os duelos em que a mira passou da cabeça",
}
SHORT = {"todos": "todos", "lentos": "os lentos", "primeiro_tiro": "primeiro tiro", "overshoot": "passou da cabeça"}
MIN_DUELS = 4
RADIUS_RANGE = (0.35, 2.2)
SPEED_STATIC = 4.0  # abaixo disto (°/s), os inimigos estavam praticamente parados
SPEED_CAP = 0.85  # fração do equilíbrio da Faísca adaptativa


class NotEnoughDuels(ValueError):
    pass


def _focus_mask(duels: list[dict], focus: str) -> list[bool]:
    if focus == "lentos":
        reach = [d["reach_ms"] for d in duels if d.get("reach_ms") is not None]
        if not reach:
            return [False] * len(duels)
        cut = float(np.median(reach))
        return [d.get("reach_ms") is not None and d["reach_ms"] > cut for d in duels]
    if focus == "primeiro_tiro":
        return [d.get("first_shot_on_body") is False for d in duels]
    if focus == "overshoot":
        over = [d["overshoot_deg"] for d in duels if d.get("overshoot_deg") is not None]
        cut = max(0.5, float(np.median(over))) if over else 0.5
        return [(d.get("overshoot_deg") or 0) >= cut for d in duels]
    return [False] * len(duels)


def generate(duels: list[dict], focus: str = "todos", scores: dict | None = None,
             name: str | None = None, recording_ids: list[str] | None = None) -> dict:
    if focus not in FOCUSES:
        raise ValueError(f"foco desconhecido: {focus} (use {', '.join(FOCUSES)})")
    duels = [d for d in duels if d.get("flick_deg") is not None]
    if len(duels) < MIN_DUELS:
        raise NotEnoughDuels(f"poucos duelos ({len(duels)}); grave uma partida mais longa (mínimo {MIN_DUELS})")
    scores = scores or {}
    rules: list[str] = []

    mask = _focus_mask(duels, focus)
    weighted = [d for d, m in zip(duels, mask) for _ in range(2 if m else 1)]
    n_focus = sum(mask)
    if focus != "todos":
        rules.append(f"foco em {FOCUSES[focus]}: {n_focus} de {len(duels)} duelos pesam em dobro")

    # de onde nascem: a cabeça em relação à mira, espelhada para o lado não ser previsível
    offsets = []
    for d in weighted:
        offsets.append([round(d["offset_yaw"], 2), round(d["head_offset_pitch"], 2)])
        offsets.append([round(-d["offset_yaw"], 2), round(d["head_offset_pitch"], 2)])
    rules.append("os ângulos dos duelos, espelhados na horizontal (o lado do alvo não dá para adivinhar)")

    radius = float(np.median([d["head_radius_deg"] for d in duels]))
    radius = float(np.clip(radius, *RADIUS_RANGE))
    rules.append(f"raio de cabeça mediano nas suas distâncias: {radius:.2f}°")

    speeds = [d["enemy_speed_deg_s"] for d in duels]
    speed = float(np.median(speeds))
    eq = scores.get("faisca_equilibrium")
    if speed < SPEED_STATIC:
        motion = {"kind": "static"}
        rules.append(f"inimigos quase parados (mediana {speed:.1f}°/s): alvo parado")
        family_hint = ["1w4ts", "ww5t"]
    else:
        if eq:
            capped = min(speed, SPEED_CAP * float(eq))
            if capped < speed:
                rules.append(
                    f"strafe de {speed:.0f}°/s limitado a {capped:.0f}°/s (85% do seu equilíbrio na Faísca adaptativa)"
                )
            speed = capped
        # tempo entre trocas: a janela do duelo não termina numa troca, então
        # duração / (trocas + ½) desconta a borda (1400 ms trocando a cada 550 → 2 trocas → 560 ms)
        seg = [d["duration_ms"] / (d["enemy_reversals"] + 0.5) for d in duels if d["enemy_reversals"] > 0]
        mean_ms = float(np.median(seg)) if seg else 1400.0
        motion = {
            "kind": "strafe",
            "speed": round(speed, 1),
            "minMs": int(max(200, mean_ms * 0.6)),
            "maxMs": int(min(2500, mean_ms * 1.4)),
            "bob": 0,
        }
        rules.append(f"strafe a {speed:.0f}°/s, trocando de lado a cada ~{mean_ms:.0f} ms, como os inimigos medidos")
        family_hint = ["Pasu", "Popcorn"]

    max_yaw = max(abs(o[0]) for o in offsets)
    max_pitch = max(abs(o[1]) for o in offsets)
    box = {"yaw": float(np.clip(max_yaw + 8, 20, 70)), "pitch": float(np.clip(max_pitch + 6, 10, 25))}

    accuracy = scores.get("first_shot_on_body_rate")
    if accuracy is not None and accuracy >= 0.8:
        radius = max(RADIUS_RANGE[0], radius * 0.9)
        rules.append("primeiro tiro no corpo em 80% ou mais dos duelos: cabeça 10% menor")

    # A cabeça real é pequena demais para começar (o harness mostrou: com 0,35° e strafe,
    # até o jogador "bom" acerta 8%). O alvo começa em 3× a cabeça e a escada encolhe a
    # cada dois acertos: o resultado é o tamanho de cabeça que ele acerta NESSES duelos,
    # e a meta é chegar na cabeça real (radiusDeg).
    adaptive = {
        "param": "radius",
        "start": round(float(np.clip(radius * 3.0, 0.8, 2.4)), 3),
        "min": round(max(0.2, radius * 0.8), 3),
        "max": 3.5,
        "harderIs": "down",
        "step": 1.15,
        "fineStep": 1.06,
        "fineAfter": 4,
        "upAfter": 2,
        "trialTimeoutMs": 2500,
    }
    rules.append(
        f"o alvo começa em {adaptive['start']:.2f}° e encolhe a cada dois acertos até você estabilizar; "
        f"a meta é a cabeça real ({radius:.2f}°)"
    )

    digest = hashlib.sha1(json.dumps([offsets, radius, motion, focus], sort_keys=True).encode()).hexdigest()[:8]
    sid = f"gerado-{digest}"
    pretty = name or f"Seus duelos · {SHORT[focus]}"
    return {
        "id": sid,
        "family": "gerado",
        "name": pretty,
        "category": "clicking",
        "subcategory": "Gerado dos seus duelos",
        "tier": "gerado",
        "adaptive": adaptive,
        "durationMs": 60000,
        "interaction": "click",
        "targets": 1,
        "radiusDeg": round(radius, 3),
        "hpMs": 0,
        "box": box,
        "minSpawnSepDeg": 0,
        "motion": motion,
        "spawn": {"kind": "offsets", "offsets": offsets, "jitterDeg": 1.5},
        "voltaic": family_hint,
        "blurb": f"Alvos nascendo onde os inimigos apareceram nas suas partidas ({len(duels)} duelos). "
        + ("Foco: " + FOCUSES[focus] + "." if focus != "todos" else ""),
        "source": {
            "recordings": recording_ids or [],
            "duels": len(duels),
            "focus": focus,
            "focus_duels": n_focus,
            "rules": rules,
            "created_at": time.strftime("%Y-%m-%d %H:%M"),
        },
    }


def validate(spec: dict) -> list[str]:
    """Checagens que o harness exige antes de publicar um cenário gerado."""
    problems = []
    r = spec.get("radiusDeg", 0)
    if not (RADIUS_RANGE[0] <= r <= RADIUS_RANGE[1]):
        problems.append(f"raio fora da faixa: {r}")
    offs = spec.get("spawn", {}).get("offsets") or []
    if len(offs) < 2 * MIN_DUELS:
        problems.append("poucos pontos de nascimento")
    box = spec.get("box", {})
    if any(abs(o[0]) > box.get("yaw", 0) or abs(o[1]) > box.get("pitch", 0) for o in offs):
        problems.append("ponto de nascimento fora da área")
    m = spec.get("motion", {})
    if m.get("kind") == "strafe" and not (1 <= m.get("speed", 0) <= 140):
        problems.append(f"velocidade fora da faixa: {m.get('speed')}")
    return problems
