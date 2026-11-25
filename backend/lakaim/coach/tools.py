"""As ferramentas do coach. Cada uma devolve JSON compacto com números REAIS,
tirados das análises guardadas; é a única fonte de número que o modelo tem."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Callable

from .. import names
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


def _keys(a: dict) -> list[str]:
    if a["scenario"] == "flick":
        return FLICK_KEYS
    if a["scenario"] == "tracking":
        return TRACKING_KEYS
    return list(a.get("summary", {}).keys())  # cenário do catálogo: o que a análise mediu


def _headline(sid: str, a: dict) -> dict:
    med = {k: a["summary"].get(k, {}).get("median") for k in _keys(a)}
    out = {
        "session_id": sid,
        "scenario": a["scenario"],
        "scenario_name": _scenario_name(a),
        "category": a.get("category") or "diagnostico",
        "trainer_version": a.get("trainer_version") or 1,
        "score": a["score"],
        "medians": med,
    }
    if a.get("rates"):
        out["rates"] = a["rates"]
    if a.get("adaptive"):
        out["adaptive"] = _adaptive_brief(a["adaptive"])
    return _round(out)


def _scenario_name(a: dict) -> str:
    """O nome do KovaaK's, também nas sessões gravadas antes do ADR 0010 (que
    guardaram 'Faísca Intermediário' e afins)."""
    return names.scenario_name(a.get("scenario")) or names.modernize(a.get("scenario_name") or a.get("scenario") or "")


def _adaptive_brief(ad: dict) -> dict:
    """O adaptativo sem o traço inteiro (o modelo não precisa de cada teste)."""
    return {k: v for k, v in ad.items() if k not in ("trace", "replay_ok")}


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


def _drop_mean(summary: Any) -> Any:
    """O resumo sem a média: o coach fala em mediana (e p25/p75 quando precisa)."""
    if not isinstance(summary, dict):
        return summary
    return {k: ({s: x for s, x in v.items() if s != "mean"} if isinstance(v, dict) else v) for k, v in summary.items()}


def _medians_by_bin(by_distance: Any) -> Any:
    """Por faixa de distância, só o n e as medianas (era o maior pedaço do get_session:
    p25, p75 e média de cada medida em cada faixa, que o coach não usa)."""
    if not isinstance(by_distance, dict):
        return by_distance
    out = {}
    for b, measures in by_distance.items():
        if not isinstance(measures, dict):
            out[b] = measures
            continue
        ns = [v.get("n") for v in measures.values() if isinstance(v, dict) and v.get("n") is not None]
        out[b] = {"n": max(ns) if ns else None,
                  "medians": {k: (v.get("median") if isinstance(v, dict) else v) for k, v in measures.items()}}
    return out


def get_session(store: Store, session_id: str) -> dict:
    a = store.analysis(session_id)
    if a is None:
        return {"error": f"sessão {session_id} não existe"}
    keep = {
        k: a.get(k)
        for k in (
            "scenario",
            "scenario_name",
            "category",
            "spec",
            "trainer_version",
            "score",
            "summary",
            "rates",
            "by_distance",
            "quality",
            "tremor",
        )
    }
    keep["trainer_version"] = keep["trainer_version"] or 1
    keep["summary"] = _drop_mean(keep.get("summary"))
    keep["by_distance"] = _medians_by_bin(keep.get("by_distance"))
    keep["scenario_name"] = _scenario_name(a)
    if isinstance(keep.get("spec"), dict):
        keep["spec"] = {**keep["spec"], "name": keep["scenario_name"]}
    if a.get("adaptive"):
        keep["adaptive"] = _adaptive_brief(a["adaptive"])
    keep["settings"] = {k: a["settings"].get(k) for k in ("dpi", "game", "sens", "cm_per_360", "fov_h")}
    keep["session_id"] = session_id
    return _round(keep)


def get_trials(store: Store, session_id: str, distance_bin: str | None = None, limit: int = 40) -> dict:
    a = store.analysis(session_id)
    if a is None:
        return {"error": f"sessão {session_id} não existe"}
    if a["scenario"] != "flick":
        return {"error": "só o Flick de diagnóstico tem alvos individuais; nos outros, use get_session"}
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
    keys = _keys(b)
    delta = {}
    for k in keys:
        x = a["summary"].get(k, {}).get("median")
        y = b["summary"].get(k, {}).get("median")
        delta[k] = {"antes": x, "depois": y, "diferenca": (y - x) if x is not None and y is not None else None}
    score = {k: {"antes": a["score"].get(k), "depois": b["score"].get(k)} for k in b["score"]}
    out = {"scenario": a["scenario"], "scenario_name": _scenario_name(b), "medians": delta, "score": score}
    if a.get("adaptive") and b.get("adaptive"):
        x, y = a["adaptive"].get("equilibrium"), b["adaptive"].get("equilibrium")
        out["equilibrium"] = {
            "param": b["adaptive"]["param"],
            "antes": x,
            "depois": y,
            "variacao_pct": ((y / x - 1) * 100) if x and y else None,
        }
    return _round(out)


def list_recordings(store: Store, limit: int = 10) -> dict:
    out = []
    for rid in store.recording_ids()[:limit]:
        duels = store.duels(rid)
        out.append({"recording_id": rid, "processed": duels is not None, "summary": duels["summary"] if duels else None})
    return _round({"recordings": out, "note": "partidas de Valorant gravadas pelo gravador do Lakaim, da mais nova"})


def get_duels(store: Store, recording_id: str, limit: int = 30) -> dict:
    duels = store.duels(recording_id)
    if duels is None:
        return {"error": f"gravação {recording_id} não existe ou não foi processada"}
    keep = ["t_appear_ms", "offset_yaw", "head_offset_pitch", "flick_deg", "enemy_speed_deg_s", "reaction_ms",
            "anticipated", "reach_ms", "first_shot_ms", "first_shot_on_body", "overshoot_deg", "likely_kill"]
    # em colunas: os nomes dos campos vão uma vez, não em cada duelo (metade dos tokens)
    rows = [[d.get(k) for k in keep] for d in duels["duels"][:limit]]
    return _round({
        "recording_id": recording_id,
        "summary": duels["summary"],
        "dropped_hud": duels.get("dropped_hud"),
        "total": len(duels["duels"]),
        "columns": keep,
        "duels": rows,
        "note": "cada duelo é uma linha, com os valores na ordem de 'columns'",
    }, 2)


def create_scenario(store: Store, recording_id: str, focus: str = "todos", name: str | None = None) -> dict:
    """A ferramenta do AGENTE GERADOR: cria o cenário com o foco escolhido."""
    from .. import generator

    duels = store.duels(recording_id)
    if duels is None:
        return {"error": f"gravação {recording_id} não existe ou não foi processada"}
    try:
        spec = generator.generate(
            duels["duels"],
            focus=focus,
            scores={
                "faisca_equilibrium": store.faisca_equilibrium(),
                "first_shot_on_body_rate": duels["summary"].get("first_shot_on_body_rate"),
            },
            name=name,
            recording_ids=[recording_id],
        )
    except ValueError as e:
        return {"error": str(e)}
    problems = generator.validate(spec)
    if problems:
        return {"error": "o cenário foi reprovado na validação: " + "; ".join(problems)}
    store.save_generated(spec)
    return _round({
        "created": {"id": spec["id"], "name": spec["name"], "focus": focus},
        "scenario_id": spec["id"],
        "name": spec["name"],
        "rules": spec["source"]["rules"],
        "head_radius_deg": spec["radiusDeg"],
        "start_radius_deg": spec["adaptive"]["start"],
        "motion": spec["motion"],
        "note": "o cenário já aparece para o jogador em Cenários → Gerados para você",
    })



def generate_scenario(store: Store, recording_id: str, request: str = "", client=None) -> dict:
    """A ferramenta do COACH DE ANÁLISE: delega a geração ao agente gerador (outro
    modelo, llm.GEN_MODEL), que lê os duelos, escolhe o foco, cria e explica."""
    from . import agent

    if store.duels(recording_id) is None:
        return {"error": f"gravação {recording_id} não existe ou não foi processada"}
    res = agent.generate_map(store, recording_id, request, client=client)
    if res.spec is None:
        return {"error": "o gerador não criou o cenário", "gerador": res.text}
    return {"cenario": res.spec, "explicacao_do_gerador": res.text, "modelo": res.model,
            "note": "repasse ao jogador a explicação, com as suas palavras; o cenário já está em Cenários → Gerados para você"}

def get_progress(store: Store) -> dict:
    """O placar da gamificação (game.py): energia das 9 habilidades, Lakaim
    Score, ofensiva, meta do dia, cansaço, evolução da semana e a trilha."""
    from .. import game

    recs = game.records_from_store(store)
    prof = game.load_profile(store.root)
    p = game.progress(recs, prof, generated=store.generated())
    t = game.trail(recs, game.energies(recs, prof))
    return {
        "score": p["score"], "rank": (p["rank"] or {}).get("name"), "provisional_ruler": p["provisional"],
        "skills": {s["family"]: {"kovaaks": names.FAMILY.get(s["family"]), "name": s["name"], "energy": s["energy"],
                                 "rank": (s["rank"] or {}).get("name")}
                   for s in p["skills"]},
        "placement": p["placement"], "first_score": p["first_score"], "week": p["week"],
        "streak_days": p["streak"]["days"], "daily_goal": p["daily_goal"], "fatigue": p["fatigue"],
        "suggested_order": t["suggested"],
        "suggested_order_names": [names.FAMILY.get(f, f) for f in t["suggested"]],
        "units": [{k: u[k] for k in ("family", "tier", "lessons_done", "prova_ready", "crowns", "plays")}
                  for u in t["units"]],
        "generated_maps": [{k: c[k] for k in ("id", "stars", "plays", "head_deg", "best_equilibrium")}
                           for c in p["collection"]],
        "achievements_unlocked": [a["name"] for a in p["achievements"] if a["unlocked"]],
    }


def read_memory(store: Store) -> dict:
    # notas antigas podem trazer os nomes de antes do ADR 0010 (Faísca, Grade…)
    return {"notes": [{**n, "text": names.modernize(n.get("text", ""))} if isinstance(n, dict) else n
                      for n in store.notes()]}


def remember(store: Store, note: str) -> dict:
    note = (note or "").strip()
    if not note:
        return {"error": "nota vazia"}
    if len(note) > 600:
        return {"error": "nota longa demais (máx. 600 caracteres): guarde o essencial"}
    return {"saved": store.add_note(note)}



VARIANT_LIMITS = {"radius_scale": (0.5, 1.6), "speed_scale": (0.5, 1.6), "targets": (1, 6), "duration_s": (30, 120)}


def create_map_variant(store: Store, map: str, name: str | None = None, radius_scale: float = 1.0,
                       speed_scale: float = 1.0, targets: int | None = None, duration_s: int = 60,
                       why: str = "") -> dict:
    """Uma versão ajustada de um mapa do KovaaK's das playlists (alvo, velocidade,
    quantidade, duração). Guarda a RECEITA; o site monta o cenário a partir do mapa
    (web/src/trainer/kvkMaps.ts), do mesmo jeito que monta o mapa original."""
    from . import knowledge

    m = knowledge.find_map(map)
    if m is None:
        return {"error": f"mapa não encontrado: {map!r}. Use o nome exato (kovaaks_name) que veio do search_knowledge."}
    vals = {"radius_scale": float(radius_scale), "speed_scale": float(speed_scale),
            "targets": None if targets in (None, 0) else int(targets), "duration_s": int(duration_s)}
    problems = [f"{k} fora da faixa {lo}–{hi}: {vals[k]}" for k, (lo, hi) in VARIANT_LIMITS.items()
                if vals[k] is not None and not (lo <= vals[k] <= hi)]
    if m["category"] == "Tracking" and vals["targets"] not in (None, 1):
        problems.append("tracking roda com um alvo só no motor do Lakaim")
    if problems:
        return {"error": "variação reprovada: " + "; ".join(problems)}
    if vals == {"radius_scale": 1.0, "speed_scale": 1.0, "targets": None, "duration_s": 60}:
        return {"error": "a variação não muda nada: o mapa original já roda na aba Mapas"}
    digest = hashlib.sha1(json.dumps([m["id"], vals], sort_keys=True).encode()).hexdigest()[:8]
    vid = f"v{digest}"
    known = next((v for v in store.variants() if v["id"] == vid), None)
    item = known or {
        "id": vid,
        "map_id": m["id"],
        "name": (name or "").strip()[:60] or f"{m['name']} · ajustado",
        **vals,
        "why": (why or "").strip()[:200],
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    if not known:
        store.add_variant(item)
    return {
        "created": item,
        "base": {"name": m["name"], "subcategory": m["subcategory"], "difficulty": m["difficulty"],
                 "target": m.get("target")},
        "note": "a variação já aparece para o jogador em Mapas → Criados pelo coach, com o botão Jogar"
        + (" (já existia, nada mudou)" if known else ""),
    }


def search_knowledge(store: Store, query: str = "", kind: str | None = None, family: str | None = None,
                     measure: str | None = None, weakness: str | None = None, limit: int = 4) -> dict:
    """Os cartões curados (que cenário cura que fraqueza, como conduzir o treino) e
    os mapas do KovaaK's das playlists do jogador. Não depende do jogador (o
    `store` só existe pela assinatura comum)."""
    from . import knowledge

    return knowledge.search(query, kind=kind, family=family, measure=measure, weakness=weakness, limit=limit)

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
                "scenario": {
                    "type": "string",
                    "description": "id do cenário: 'flick', 'tracking' ou '<família>-<nível>' (ex.: 'grade-novato')",
                },
            },
            [],
        ),
    },
    {
        "name": "get_session",
        "description": "Todas as medidas agregadas de UMA sessão: placar, resumo (mediana, p25, p75, n), taxas, "
        "medianas por distância do alvo, qualidade da captura e a sensibilidade usada.",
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
        "name": "list_recordings",
        "description": "Lista as partidas de Valorant gravadas pelo gravador do Lakaim, com o resumo dos duelos "
        "(reação, flick, altura da cabeça em relação à mira, primeiro tiro no corpo, overshoot, velocidade dos inimigos).",
        "input_schema": _schema({"limit": {"type": "integer"}}, []),
    },
    {
        "name": "get_duels",
        "description": "Os duelos de uma partida gravada, um por linha: onde o inimigo apareceu em relação à mira, "
        "quanto a mira levou para chegar na cabeça, o primeiro tiro, overshoot e se provavelmente matou.",
        "input_schema": _schema(
            {"recording_id": {"type": "string"}, "limit": {"type": "integer"}}, ["recording_id"]
        ),
    },
    {
        "name": "generate_scenario",
        "description": "Gera um cenário de treino a partir de uma partida gravada e publica para o jogador. Quem gera "
        "é o agente gerador de mapas: ele lê os duelos, escolhe o foco pelos números e devolve o cenário e a "
        "explicação. Passe a gravação e, se o jogador pediu algo específico, o pedido dele.",
        "input_schema": _schema(
            {
                "recording_id": {"type": "string"},
                "request": {"type": "string", "description": "o que o jogador pediu, nas palavras dele (opcional)"},
            },
            ["recording_id"],
        ),
    },
]

# A ferramenta do AGENTE GERADOR (fora da lista do coach de análise)
CREATE_SCHEMA: dict = {
        "name": "create_scenario",
        "description": "Gera um cenário de treino a partir dos duelos de uma partida e publica para o jogador. "
        "Os alvos nascem nos ângulos dos duelos, com o movimento dos inimigos medidos, e o tamanho se adapta "
        "até a cabeça real. Escolha o FOCO pelos números dos duelos: 'lentos' (a mira demora a chegar), "
        "'primeiro_tiro' (primeiro tiro fora do corpo), 'overshoot' (passa da cabeça) ou 'todos'.",
        "input_schema": _schema(
            {
                "recording_id": {"type": "string"},
                "focus": {"type": "string", "enum": ["todos", "lentos", "primeiro_tiro", "overshoot"]},
                "name": {"type": "string", "description": "nome curto do cenário (opcional)"},
            },
            ["recording_id", "focus"],
        ),
}

TOOLS += [
    {
        "name": "get_progress",
        "description": "O progresso do jogador na gamificação: energia (100–1200, escala da Voltaic) de cada "
        "uma das 9 habilidades, Lakaim Score, se a avaliação está completa, ofensiva, meta diária, cansaço do "
        "dia, evolução do Score na semana, a ordem sugerida da trilha e as estrelas dos mapas gerados.",
        "input_schema": _schema({}, []),
    },
    {
        "name": "search_knowledge",
        "description": "Busca nos cartões de conhecimento curados (com fonte e data): o que cada cenário do "
        "Lakaim treina e seus equivalentes no KovaaK's, que cenário cura cada fraqueza (com a dica de mão e a "
        "medida a conferir) e como conduzir o treino (subir de nível, platô, descanso, sensibilidade). "
        "Consulte ANTES de prescrever um cenário. Pesquise pela fraqueza que os números mostram (ex.: "
        "'overshoot alvos longos', 'atraso ao realinhar') ou filtre por medida/família. Diz COMO treinar; "
        "nunca é fonte de número do jogador.",
        "input_schema": _schema(
            {
                "query": {"type": "string", "description": "a fraqueza, a pergunta ou o termo (pode ser o da comunidade)"},
                "kind": {"type": "string", "enum": ["cenario", "fraqueza", "metodo", "mapa"],
                         "description": "'mapa' = os mapas do KovaaK's das playlists do jogador (fora da busca padrão)"},
                "weakness": {"type": "string", "description": "id da fraqueza (ex.: 'overshoot', 'realinhar', 'troca-lenta'): devolve o cartão dela e os mapas do KovaaK's que a tratam"},
                "family": {"type": "string", "description": "família do catálogo (ex.: 'grade', 'vespa'), 'flick', 'tracking' ou 'gerado'"},
                "measure": {"type": "string", "description": "nome exato da medida (ex.: 'overshoot_deg', 'reversal_lag_ms', 'switch_ms')"},
                "limit": {"type": "integer", "description": "quantos cartões (1 a 6, padrão 4)"},
            },
            [],
        ),
    },
    {
        "name": "create_map_variant",
        "description": "Cria uma versão ajustada de um mapa do KovaaK's das playlists do jogador, que ele joga no "
        "site (aba Mapas → Criados pelo coach). Use quando o mapa certo para a fraqueza existe mas o nível não "
        "serve: alvo maior ou menor, mais lento ou mais rápido, menos ou mais alvos, sessão mais curta. O mapa "
        "vem do search_knowledge (kovaaks_name). Ajuste pelos números do jogador, não no chute: diga em 'why' o "
        "porquê. Escalas: 1 = como o mapa; 0,8 = 20% menor/mais lento.",
        "input_schema": _schema(
            {
                "map": {"type": "string", "description": "o nome exato do mapa (kovaaks_name) ou o id 'mapa:<slug>'"},
                "name": {"type": "string", "description": "nome curto da variação (até 60 caracteres)"},
                "radius_scale": {"type": "number", "description": "tamanho do alvo, 0,5 a 1,6 (padrão 1)"},
                "speed_scale": {"type": "number", "description": "velocidade dos alvos, 0,5 a 1,6 (padrão 1)"},
                "targets": {"type": "integer", "description": "alvos ao mesmo tempo, 1 a 6 (tracking: só 1)"},
                "duration_s": {"type": "integer", "description": "duração em segundos, 30 a 120 (padrão 60)"},
                "why": {"type": "string", "description": "o porquê, em uma frase, com o número que levou ao ajuste"},
            },
            ["map", "why"],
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

# o agente gerador de mapas: só lê partidas e cria o cenário
GEN_TOOLS: list[dict] = [t for t in TOOLS if t["name"] in ("list_recordings", "get_duels")] + [CREATE_SCHEMA]

HANDLERS: dict[str, Callable[..., dict]] = {
    "list_sessions": list_sessions,
    "get_session": get_session,
    "get_trials": get_trials,
    "compare_sessions": compare_sessions,
    "list_recordings": list_recordings,
    "get_duels": get_duels,
    "generate_scenario": generate_scenario,
    "create_scenario": create_scenario,
    "get_progress": get_progress,
    "search_knowledge": search_knowledge,
    "create_map_variant": create_map_variant,
    "read_memory": read_memory,
    "remember": remember,
}


def run_tool(store: Store, name: str, args: dict, client=None) -> tuple[str, bool]:
    """Executa a ferramenta; devolve (conteúdo JSON, é_erro)."""
    fn = HANDLERS.get(name)
    if fn is None:
        return json.dumps({"error": f"ferramenta desconhecida: {name}"}), True
    try:
        if name in ("list_sessions", "list_recordings", "get_duels") and "limit" in args:
            args = {**args, "limit": max(1, min(30, int(args["limit"])))}
        out = fn(store, **args, client=client) if name == "generate_scenario" else fn(store, **args)
    except TypeError as e:
        return json.dumps({"error": f"argumentos inválidos: {e}"}), True
    return json.dumps(out, ensure_ascii=False), "error" in out
