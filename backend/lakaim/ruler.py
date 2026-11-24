"""A régua do Lakaim: o resultado de um cenário → ENERGIA na escala da Voltaic
(100 a 1200, 12 ranks de 100), por habilidade (as 9 famílias do catálogo).

Régua PROVISÓRIA (v1): não há população real ainda. Os quatro jogadores
simulados do harness (web/scripts/harness.ts) jogaram as 9 famílias nos 3
níveis, e cada um foi ancorado num rank da Voltaic:

    iniciante 250 (Bronze) · médio 450 (Gold) · bom 650 (Diamond) · elite 900 (Grandmaster)

Para cada família × nível, a medida principal de cada um vira um ponto da curva
medida → energia, e o resultado do jogador é interpolado nela. Quem liga a
conta do KovaaK's ganha uma âncora REAL (bench.py): a energia dos benchmarks da
Voltaic dele, e o Lakaim passa a medir o progresso a partir dali.

    python -m lakaim.ruler build <pasta com as sessões do harness --ruler>
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

RULER_FILE = Path(__file__).with_name("ruler_v1.json")
PERSONA_ENERGY = {"iniciante": 250.0, "medio": 450.0, "bom": 650.0, "elite": 900.0}
RANKS = ["Iron", "Bronze", "Silver", "Gold", "Platinum", "Diamond", "Jade", "Master", "Grandmaster", "Nova", "Astra",
         "Celestial"]
RANKS_PT = ["Ferro", "Bronze", "Prata", "Ouro", "Platina", "Diamante", "Jade", "Mestre", "Grão-mestre", "Nova", "Astra",
            "Celeste"]
MIN_ENERGY, MAX_ENERGY = 50.0, 1200.0

# a medida principal de cada interação (maior = melhor)
PRIMARY = {"click": "abates_por_minuto", "track": "tempo_na_mira", "hold-kill": "abates_por_minuto"}
FAMILIES = ["faisca", "grade", "trilho", "fio", "vespa", "orbita", "relampago", "esquiva", "ricochete"]
SKILL_NAMES = {
    "faisca": "Clicking dinâmico", "grade": "Clicking estático", "trilho": "Clicking linear",
    "fio": "Tracking preciso", "vespa": "Tracking reativo", "orbita": "Tracking de controle",
    "relampago": "Switching de velocidade", "esquiva": "Switching evasivo", "ricochete": "Switching de estabilidade",
}


def rank_of(energy: float | None) -> dict | None:
    if energy is None:
        return None
    i = int(max(0, min(len(RANKS) - 1, energy // 100 - 1)))
    nxt = (i + 2) * 100 if i < len(RANKS) - 1 else None
    return {"index": i, "name": RANKS_PT[i], "voltaic": RANKS[i], "next_at": nxt}


def primary_metric(analysis: dict) -> float | None:
    spec = analysis.get("spec") or {}
    key = PRIMARY.get(spec.get("interaction"))
    v = (analysis.get("score") or {}).get(key) if key else None
    return float(v) if isinstance(v, (int, float)) else None


def build(sessions_dir: Path) -> dict:
    from .analyze import analyze

    by = defaultdict(lambda: defaultdict(list))
    for p in sorted(Path(sessions_dir).glob("*.json")):
        family, tier, persona, _seed = p.stem.split("-")
        v = primary_metric(analyze(json.loads(p.read_text(encoding="utf-8"))))
        if v is not None:
            by[f"{family}-{tier}"][persona].append(v)
    table = {}
    for key, personas in by.items():
        pts = sorted((float(np.median(vs)), PERSONA_ENERGY[name]) for name, vs in personas.items())
        # monotonia: energia tem de crescer com a medida (o jogador melhor nunca vale menos)
        metrics, energies = [], []
        for m, e in pts:
            if energies and e <= energies[-1]:
                continue
            metrics.append(round(m, 4))
            energies.append(e)
        table[key] = {"metric": PRIMARY_KEY_OF.get(key.split("-")[0]), "points": [list(x) for x in zip(metrics, energies)]}
    return {"version": 1, "provisional": True, "anchors": PERSONA_ENERGY, "table": table}


# medida por família (para documentar na tabela)
PRIMARY_KEY_OF = {
    "faisca": "abates_por_minuto", "grade": "abates_por_minuto", "trilho": "abates_por_minuto",
    "fio": "tempo_na_mira", "vespa": "tempo_na_mira", "orbita": "tempo_na_mira",
    "relampago": "abates_por_minuto", "esquiva": "abates_por_minuto", "ricochete": "abates_por_minuto",
}

_cache: dict | None = None


def load() -> dict:
    global _cache
    if _cache is None:
        _cache = json.loads(RULER_FILE.read_text(encoding="utf-8"))
    return _cache


def energy(family: str, tier: str, metric: float | None) -> float | None:
    """Interpolação na curva da família × nível; fora dela, extrapola pela
    inclinação da ponta e limita a 50–1200."""
    if metric is None:
        return None
    row = load()["table"].get(f"{family}-{tier}")
    if not row or not row["points"]:
        return None
    pts = row["points"]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if len(pts) == 1:
        e = ys[0] * (metric / xs[0]) if xs[0] > 0 else ys[0]
    elif metric <= xs[0]:
        slope = (ys[1] - ys[0]) / max(xs[1] - xs[0], 1e-9)
        e = ys[0] - (xs[0] - metric) * slope
    elif metric >= xs[-1]:
        slope = (ys[-1] - ys[-2]) / max(xs[-1] - xs[-2], 1e-9)
        e = ys[-1] + (metric - xs[-1]) * slope
    else:
        e = float(np.interp(metric, xs, ys))
    return float(np.clip(e, MIN_ENERGY, MAX_ENERGY))


def score(energies: dict[str, float | None]) -> float | None:
    """Lakaim Score: média harmônica das 9 energias (como o rank geral da
    Voltaic): uma habilidade fraca puxa o total, não dá para subir ignorando-a.
    None enquanto alguma das 9 não foi medida."""
    vals = [energies.get(f) for f in FAMILIES]
    if any(v is None or v <= 0 for v in vals):
        return None
    return float(len(vals) / sum(1.0 / v for v in vals))


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "build":
        out = build(Path(sys.argv[2]))
        RULER_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        for k in sorted(out["table"]):
            print(f"{k:24s} {out['table'][k]['metric']:18s} {out['table'][k]['points']}")
