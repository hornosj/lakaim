"""As ferramentas do coach. Cada uma devolve JSON compacto com números REAIS,
tirados das análises guardadas; é a única fonte de número que o modelo tem."""

from __future__ import annotations

import json
from typing import Any, Callable

from .store import Store

# medidas principais por cenário (mediana), na ordem em que o coach lê
FLICK_KEYS = [
    "reaction_ms",
    "time_to_kill_ms",
    "direction_error_deg",
    "overshoot_deg",
    "primary_end_error_deg",
    "corrections",
    "efficiency",
]
TRACKING_KEYS = ["error_deg", "lead_deg", "reversal_lag_ms"]


def _round(v: Any, nd: int = 3) -> Any:
    if isinstance(v, float):
        return round(v, nd)
    if isinstance(v, dict):
        return {k: _round(x, nd) for k, x in v.items()}
    if isinstance(v, list):
        return [_round(x, nd) for x in v]
    return v


def _headline(sid: str, a: dict) -> dict:
    keys = FLICK_KEYS if a["scenario"] == "flick" else TRACKING_KEYS
    med = {k: a["summary"].get(k, {}).get("median") for k in keys}
    out = {
        "session_id": sid,
        "scenario": a["scenario"],
        "trainer_version": a.get("trainer_version") or 1,
        "score": a["score"],
        "medians": med,
    }
    if a.get("rates"):
        out["rates"] = a["rates"]
    return _round(out)


def list_sessions(store: Store, limit: int = 10, scenario: str | None = None) -> dict:
    rows = []
    for sid in store.session_ids():
        a = store.analysis(sid)
        if a is None or (scenario and a["scenario"] != scenario):
            continue
        rows.append(_headline(sid, a))
        if len(rows) >= limit:
            break
    return {"sessions": rows, "note": "do mais novo para o mais velho; o id começa com a data AAAAMMDD-HHMMSS"}


def get_session(store: Store, session_id: str) -> dict:
    a = store.analysis(session_id)
    if a is None:
        return {"error": f"sessão {session_id} não existe"}
    keep = {
        k: a.get(k)
        for k in ("scenario", "trainer_version", "score", "summary", "rates", "by_distance", "quality", "tremor")
    }
    keep["trainer_version"] = keep["trainer_version"] or 1
    keep["settings"] = {k: a["settings"].get(k) for k in ("dpi", "game", "sens", "cm_per_360", "fov_h")}
    keep["session_id"] = session_id
    return _round(keep)


def get_trials(store: Store, session_id: str, distance_bin: str | None = None, limit: int = 40) -> dict:
    a = store.analysis(session_id)
    if a is None:
        return {"error": f"sessão {session_id} não existe"}
    if a["scenario"] != "flick":
        return {"error": "só o flick tem alvos individuais"}
    trials = [t for t in a.get("trials", []) if t.get("killed")]
    if distance_bin:
        from ..trials import distance_bin as bin_of

        trials = [t for t in trials if bin_of(t["distance_deg"]) == distance_bin]
    fields = [
        "id",
        "distance_deg",
        "reaction_ms",
        "anticipated",
        "direction_error_deg",
        "overshoot_deg",
        "overshot_edge",
        "undershot",
        "corrections",
        "time_to_kill_ms",
        "misses",
    ]
    rows = [{f: t.get(f) for f in fields} for t in trials[:limit]]
    return _round({"session_id": session_id, "total": len(trials), "trials": rows}, 2)


def compare_sessions(store: Store, older_id: str, newer_id: str) -> dict:
    a, b = store.analysis(older_id), store.analysis(newer_id)
    if a is None or b is None:
        return {"error": "uma das sessões não existe"}
    if a["scenario"] != b["scenario"]:
        return {"error": "sessões de cenários diferentes não se comparam"}
    keys = FLICK_KEYS if a["scenario"] == "flick" else TRACKING_KEYS
    delta = {}
    for k in keys:
        x = a["summary"].get(k, {}).get("median")
        y = b["summary"].get(k, {}).get("median")
        delta[k] = {"antes": x, "depois": y, "diferenca": (y - x) if x is not None and y is not None else None}
    score = {k: {"antes": a["score"].get(k), "depois": b["score"].get(k)} for k in b["score"]}
    return _round({"scenario": a["scenario"], "medians": delta, "score": score})


def read_memory(store: Store) -> dict:
    return {"notes": store.notes()}


def remember(store: Store, note: str) -> dict:
    note = (note or "").strip()
    if not note:
        return {"error": "nota vazia"}
    if len(note) > 600:
        return {"error": "nota longa demais (máx. 600 caracteres): guarde o essencial"}
    return {"saved": store.add_note(note)}


# --------------------------------------------------------------- schemas


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


TOOLS: list[dict] = [
    {
        "name": "list_sessions",
        "description": "Lista as sessões do jogador, da mais nova para a mais velha, com placar, medianas e taxas. "
        "Use para ver o histórico e achar a sessão anterior do mesmo cenário.",
        "input_schema": _schema(
            {
                "limit": {"type": "integer", "description": "quantas sessões (1 a 30)"},
                "scenario": {"type": "string", "enum": ["flick", "tracking"]},
            },
            [],
        ),
    },
    {
        "name": "get_session",
        "description": "Todas as medidas agregadas de UMA sessão: placar, resumo (mediana, p25, p75, n), taxas, "
        "medidas por distância do alvo, qualidade da captura e a sensibilidade usada.",
        "input_schema": _schema({"session_id": {"type": "string"}}, ["session_id"]),
    },
    {
        "name": "get_trials",
        "description": "Os alvos individuais de uma sessão de flick (abatidos), para ver padrões que a mediana "
        "esconde. Pode filtrar por faixa de distância.",
        "input_schema": _schema(
            {
                "session_id": {"type": "string"},
                "distance_bin": {"type": "string", "enum": ["perto (< 10°)", "médio (10–25°)", "longe (> 25°)"]},
                "limit": {"type": "integer"},
            },
            ["session_id"],
        ),
    },
    {
        "name": "compare_sessions",
        "description": "Compara as medianas e o placar de duas sessões do mesmo cenário (antes, depois, diferença).",
        "input_schema": _schema(
            {"older_id": {"type": "string"}, "newer_id": {"type": "string"}}, ["older_id", "newer_id"]
        ),
    },
    {
        "name": "read_memory",
        "description": "Lê as notas duráveis que você guardou sobre este jogador em conversas anteriores.",
        "input_schema": _schema({}, []),
    },
    {
        "name": "remember",
        "description": "Guarda uma nota durável sobre o jogador (padrão estável, objetivo, preferência, o que "
        "foi prescrito). Só o que vale para as próximas sessões; nada de número que já está nas análises.",
        "input_schema": _schema({"note": {"type": "string"}}, ["note"]),
    },
]

HANDLERS: dict[str, Callable[..., dict]] = {
    "list_sessions": list_sessions,
    "get_session": get_session,
    "get_trials": get_trials,
    "compare_sessions": compare_sessions,
    "read_memory": read_memory,
    "remember": remember,
}


def run_tool(store: Store, name: str, args: dict) -> tuple[str, bool]:
    """Executa a ferramenta; devolve (conteúdo JSON, é_erro)."""
    fn = HANDLERS.get(name)
    if fn is None:
        return json.dumps({"error": f"ferramenta desconhecida: {name}"}), True
    try:
        if name == "list_sessions" and "limit" in args:
            args = {**args, "limit": max(1, min(30, int(args["limit"])))}
        out = fn(store, **args)
    except TypeError as e:
        return json.dumps({"error": f"argumentos inválidos: {e}"}), True
    return json.dumps(out, ensure_ascii=False), "error" in out
