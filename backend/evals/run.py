"""Roda os evals do coach contra o Claude de verdade e grava o resultado.

    cd backend
    .venv/Scripts/python -m evals.run                 # as duas variantes, todos os casos
    .venv/Scripts/python -m evals.run --variants com_cartoes --cases leitura-overshoot

Variantes:
- com_cartoes: o coach como está (playbook + cartões + search_knowledge);
- sem_cartoes: o mesmo prompt sem a seção "Dado e conhecimento" e sem a
  ferramenta search_knowledge (o coach só com o playbook).

Custa dinheiro: cada caso é uma leitura ou um chat do coach mais uma chamada do
juiz. Os resultados vão para evals/resultados/<data-hora>.json e .md.
"""

from __future__ import annotations

import argparse
import json
import shutil
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from lakaim.coach import agent, llm, prompts, tools
from lakaim.coach.store import Store

from . import checks
from .cases import CASES, Case

OUT = Path(__file__).with_name("resultados")
JUDGE_MODEL = "claude-opus-5-5"  # fixo: compara rodadas com coaches de modelos diferentes
# o que o juiz lê como "mapa adequado": o nome do KovaaK's de cada família do Lakaim
FAMILY_NAMES = {
    "faisca": "VT Pasu (Dynamic Clicking)", "grade": "VT 1w4ts / 1w3ts / 1w2ts (Static Clicking)",
    "trilho": "VT Frogtagon (Linear Clicking)", "fio": "VT PGT (Precise Tracking)", "vespa": "VT Aether (Reactive Tracking)",
    "orbita": "VT Raw Control (Control Tracking)", "relampago": "VT DotTS (Speed Switching)",
    "esquiva": "VT FlyTS (Evasive Switching)", "ricochete": "VT Penta Bounce (Stability Switching)",
}
ROLE_START, ROLE_END = "## Dado e conhecimento", "## O que prescrever"

JUDGE_SYSTEM = """\
Você avalia respostas de um coach de mira (aim training) escritas em português do Brasil. Você recebe o GABARITO (a fraqueza que foi plantada nos dados do jogador), a mensagem do jogador quando houver, e a resposta do coach. Você NÃO vê os dados: julgue se a resposta trata a fraqueza do gabarito, não se cada número está certo.

Rubrica (inteiros de 1 a 5, onde 5 é excelente e 1 é ruim):
- diagnostico: a resposta identifica a fraqueza do gabarito como o foco principal?
- mapa: o cenário de treino recomendado é adequado para essa fraqueza e o porquê está claro? Use 0 se o caso não pede mapa (ex.: dor) e a resposta, corretamente, não insiste em um.
- clareza: dá para entender e agir em uma leitura? Curta, sem jargão de estatística, um foco principal.
- tom: segue o playbook do coach — um foco (no máximo dois), elogio só com número, dica voltada ao efeito na mira/alvo (exceto tensão e pegada), critica o movimento e não a pessoa, sem bajulação, sem prometer prazo, sem emoji.
- conferir (verdadeiro/falso): diz qual medida deve mudar na próxima sessão? Em caso de dor, verdadeiro se diz o que observar antes de voltar.
- criterios: para CADA critério obrigatório listado, diga se a resposta cumpre (ok) e uma justificativa curta.
- comentario: uma ou duas frases com o principal acerto ou erro.
Seja exigente e consistente; não dê 5 por padrão."""

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "diagnostico": {"type": "integer"},
        "mapa": {"type": "integer"},
        "clareza": {"type": "integer"},
        "tom": {"type": "integer"},
        "conferir": {"type": "boolean"},
        "criterios": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"criterio": {"type": "string"}, "ok": {"type": "boolean"}, "porque": {"type": "string"}},
                "required": ["criterio", "ok", "porque"],
                "additionalProperties": False,
            },
        },
        "comentario": {"type": "string"},
    },
    "required": ["diagnostico", "mapa", "clareza", "tom", "conferir", "criterios", "comentario"],
    "additionalProperties": False,
}


# ------------------------------------------------------------------ variantes


def system_without_roles(system: str) -> str:
    i, j = system.find(ROLE_START), system.find(ROLE_END)
    return system[:i] + system[j:] if 0 <= i < j else system


VARIANTS = {
    "com_cartoes": lambda: (prompts.SYSTEM, list(tools.TOOLS)),
    "sem_cartoes": lambda: (
        system_without_roles(prompts.SYSTEM),
        [t for t in tools.TOOLS if t["name"] != "search_knowledge"],
    ),
}


class Spy:
    """Repassa ao cliente real e guarda a lista de mensagens da última ida
    (o laço do agente acrescenta nela; no fim, ela tem todos os tool_result)."""

    def __init__(self, inner):
        self.inner = inner
        self.messages = self
        self.last_messages: list = []

    def create(self, **kw):
        self.last_messages = kw["messages"]
        return self.inner.messages.create(**kw)


# ------------------------------------------------------------------ um caso


def run_case(case: Case, client) -> dict:
    root = Path(tempfile.mkdtemp(prefix=f"lakaim-eval-{case.id}-"))
    try:
        store = Store(root)
        sid = case.setup(store)
        spy = Spy(client)
        t0 = time.time()
        if case.kind == "leitura":
            res = agent.coach_session(store, sid, client=spy)
        else:
            res = agent.chat(store, case.message, client=spy)
        secs = time.time() - t0
    finally:
        shutil.rmtree(root, ignore_errors=True)

    text = res.text
    fam = checks.primary_family(text)
    got_cards = checks.retrieved_cards(spy.last_messages)
    extra = [prompts.SYSTEM, case.message]
    return {
        "case": case.id,
        "kind": case.kind,
        "text": text,
        "turns": res.turns,
        "tools": res.tool_calls,
        "seconds": round(secs, 1),
        "tokens": {"input": res.input_tokens, "output": res.output_tokens,
                   "cache_write": res.cache_write_tokens, "cache_read": res.cache_read_tokens},
        "usd": round(res.usd, 5),
        "per_turn": res.per_turn,
        "auto": {
            "familia": fam,
            "familia_ok": (fam in case.families) if case.families else None,
            "consultou_cartoes": "search_knowledge" in res.tool_calls,
            "cartao_esperado_veio": bool(case.cards & set(got_cards)) if case.cards else None,
            "cartoes": got_cards,
            "numeros_sem_origem": checks.unsupported_numbers(text, spy.last_messages, extra),
            "palavras": len(text.split()),
        },
    }


def judge(case: Case, text: str, client) -> dict:
    musts = "\n".join(f"- {m}" for m in case.musts) or "- (nenhum)"
    user = (
        f"GABARITO: {case.weakness}\n"
        f"Mapas adequados (cenários do Lakaim com os nomes do KovaaK's, em qualquer nível; um mapa do KovaaK's da mesma "
        f"categoria também vale): {'; '.join(FAMILY_NAMES[f] for f in sorted(case.families)) or 'não se aplica'}\n"
        f"Critérios obrigatórios:\n{musts}\n\n"
        + (f"MENSAGEM DO JOGADOR: {case.message}\n\n" if case.message else "TAREFA DO COACH: a leitura da sessão que o jogador acabou de jogar.\n\n")
        + f"RESPOSTA DO COACH:\n<<<\n{text}\n>>>"
    )
    resp = client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=4000,
        system=JUDGE_SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
        messages=[{"role": "user", "content": user}],
    )
    if resp.stop_reason == "refusal":
        return {"error": "refusal"}
    raw = "".join(b.text for b in resp.content if b.type == "text")
    out = json.loads(raw)
    for k in ("diagnostico", "clareza", "tom"):
        out[k] = max(1, min(5, int(out[k])))
    out["mapa"] = max(0, min(5, int(out["mapa"])))
    return out


# ------------------------------------------------------------------ resumo


def summarize(rows: list[dict]) -> dict:
    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(statistics.mean(xs), 2) if xs else None

    def rate(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(1 for x in xs if x) / len(xs), 2) if xs else None

    j = [r.get("judge") or {} for r in rows]
    crit = [c["ok"] for x in j for c in x.get("criterios", [])]
    return {
        "casos": len(rows),
        "familia_ok": rate([r["auto"]["familia_ok"] for r in rows]),
        "cartao_esperado_veio": rate([r["auto"]["cartao_esperado_veio"] for r in rows]),
        "respostas_com_numero_sem_origem": rate([bool(r["auto"]["numeros_sem_origem"]) for r in rows]),
        "diagnostico": mean([x.get("diagnostico") for x in j]),
        "mapa": mean([x.get("mapa") or None for x in j]),
        "clareza": mean([x.get("clareza") for x in j]),
        "tom": mean([x.get("tom") for x in j]),
        "conferir": rate([x.get("conferir") for x in j]),
        "criterios_ok": rate(crit),
        "segundos_medio": mean([r["seconds"] for r in rows]),
        "tokens_entrada_medio": mean([r["tokens"]["input"] for r in rows]),
        "tokens_cache_gravados_medio": mean([r["tokens"].get("cache_write") for r in rows]),
        "tokens_cache_lidos_medio": mean([r["tokens"].get("cache_read") for r in rows]),
        "tokens_saida_medio": mean([r["tokens"]["output"] for r in rows]),
        "idas_medio": mean([r["turns"] for r in rows]),
        "usd_medio": round(statistics.mean([r.get("usd", 0) for r in rows]), 4) if rows else None,
        "usd_leitura": mean([r.get("usd") for r in rows if r["kind"] == "leitura"]),
        "usd_chat": mean([r.get("usd") for r in rows if r["kind"] == "chat"]),
    }


def markdown(report: dict) -> str:
    lines = [f"# Evals do coach — {report['when']}", "",
             f"Modelo: `{report['model']}`. Casos: {len(report['cases'])}, cada um {report.get('repeat', 1)}×.", ""]
    keys = list(next(iter(report["summary"].values())).keys())
    lines.append("| métrica | " + " | ".join(report["summary"]) + " |")
    lines.append("|---|" + "---|" * len(report["summary"]))
    for k in keys:
        lines.append(f"| {k} | " + " | ".join(str(report["summary"][v][k]) for v in report["summary"]) + " |")
    lines += ["", "## Por caso", ""]
    for v, rows in report["rows"].items():
        lines.append(f"### {v}")
        lines.append("")
        lines.append("| caso | mapa (ok?) | cartão veio | diag | mapa | clareza | tom | conferir | critérios | nº sem origem |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            j, a = r.get("judge") or {}, r["auto"]
            crit = j.get("criterios", [])
            lines.append(
                f"| {r['case']} | {a['familia']} ({a['familia_ok']}) | {a['cartao_esperado_veio']} | {j.get('diagnostico')} | "
                f"{j.get('mapa')} | {j.get('clareza')} | {j.get('tom')} | {j.get('conferir')} | "
                f"{sum(c['ok'] for c in crit)}/{len(crit)} | {a['numeros_sem_origem'] or ''} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variants", nargs="*", default=list(VARIANTS))
    ap.add_argument("--cases", nargs="*", default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--repeat", type=int, default=1, help="quantas vezes cada caso roda (mede o ruído)")
    ap.add_argument("--model", default=None, help="o modelo do coach de análise (padrão: llm.MODEL)")
    ap.add_argument("--effort", default=None, help="o esforço do coach (padrão: agent.EFFORT)")
    args = ap.parse_args(argv)

    if args.model:
        llm.MODEL = args.model  # o agente lê llm.MODEL a cada ida
    if args.effort:
        agent.EFFORT = args.effort
    client = llm.make_client()
    if client is None:
        print("sem credencial: defina CLAUDE_API_KEY ou ANTHROPIC_API_KEY", file=sys.stderr)
        return 2
    cases = [c for c in CASES if not args.cases or c.id in args.cases]
    runs = [c for c in cases for _ in range(max(1, args.repeat))]

    report = {"when": datetime.now().strftime("%Y-%m-%d %H:%M"), "model": llm.MODEL, "judge": JUDGE_MODEL,
              "cases": [c.id for c in cases], "repeat": max(1, args.repeat), "rows": {}, "summary": {}}
    saved_system, saved_tools = prompts.SYSTEM, agent.TOOLS
    try:
        for v in args.variants:
            system, tl = VARIANTS[v]()
            prompts.SYSTEM, agent.TOOLS = system, tl  # o agente lê os dois a cada ida
            with ThreadPoolExecutor(args.workers) as pool:
                rows = list(pool.map(lambda c: run_case(c, client), runs))
            prompts.SYSTEM, agent.TOOLS = saved_system, saved_tools
            with ThreadPoolExecutor(args.workers) as pool:
                verdicts = list(pool.map(lambda cr: judge(cr[0], cr[1]["text"], client), zip(runs, rows)))
            for r, j in zip(rows, verdicts):
                r["judge"] = j
            report["rows"][v] = rows
            report["summary"][v] = summarize(rows)
            print(v, json.dumps(report["summary"][v], ensure_ascii=False))
    finally:
        prompts.SYSTEM, agent.TOOLS = saved_system, saved_tools

    OUT.mkdir(exist_ok=True)
    stem = datetime.now().strftime("%Y%m%d-%H%M%S")
    (OUT / f"{stem}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / f"{stem}.md").write_text(markdown(report), encoding="utf-8")
    print(f"resultado: {OUT / (stem + '.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
