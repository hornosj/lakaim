"""Runs the coach evals against the real Claude and saves the result.

    cd backend
    .venv/Scripts/python -m evals.run                 # both variants, every case
    .venv/Scripts/python -m evals.run --variants com_cartoes --cases leitura-overshoot

Variants:
- com_cartoes ("with cards"): the coach as it is (playbook + cards + search_knowledge);
- sem_cartoes ("without cards"): the same prompt without the "Data and knowledge"
  section and without the search_knowledge tool (the coach with the playbook only).

Costs money: each case is one coach reading or chat plus one judge call.
The results go to evals/resultados/<date-time>.json and .md.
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
JUDGE_MODEL = "claude-opus-5-5"  # fixed: compares runs with coaches on different models
# what the judge reads as a "suitable map": the KovaaK's name of each Lakaim family
FAMILY_NAMES = {
    "faisca": "VT Pasu (Dynamic Clicking)", "grade": "VT 1w4ts / 1w3ts / 1w2ts (Static Clicking)",
    "trilho": "VT Frogtagon (Linear Clicking)", "fio": "VT PGT (Precise Tracking)", "vespa": "VT Aether (Reactive Tracking)",
    "orbita": "VT Raw Control (Control Tracking)", "relampago": "VT DotTS (Speed Switching)",
    "esquiva": "VT FlyTS (Evasive Switching)", "ricochete": "VT Penta Bounce (Stability Switching)",
}
ROLE_START, ROLE_END = "## Data and knowledge", "## What to prescribe"

JUDGE_SYSTEM = """\
You grade answers from an aim coach (aim training) written in English. You get the ANSWER KEY (the weakness that was planted in the player's data), the player's message when there is one, and the coach's answer. You do NOT see the data: judge whether the answer addresses the weakness in the answer key, not whether every number is right.

Rubric (integers from 1 to 5, where 5 is excellent and 1 is poor):
- diagnostico (diagnosis): does the answer identify the answer key's weakness as the main focus?
- mapa (map): is the recommended training scenario suitable for that weakness, and is the why clear? Use 0 if the case does not call for a map (e.g. pain) and the answer, correctly, does not push one.
- clareza (clarity): can you understand it and act on it in one read? Short, no statistics jargon, one main focus.
- tom (tone): follows the coach's playbook — one focus (at most two), praise only with a number, cue aimed at the effect on the crosshair/target (except tension and grip), criticizes the movement and not the person, no flattery, no promised deadlines, no emoji.
- conferir (check, true/false): does it say which measure should change in the next session? In a pain case, true if it says what to watch for before coming back.
- criterios (criteria): for EACH mandatory criterion listed, say whether the answer meets it (ok) and give a short justification (porque).
- comentario (comment): one or two sentences with the main strength or mistake.
Be demanding and consistent; do not give 5 by default."""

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


# ------------------------------------------------------------------ variants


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
    """Forwards to the real client and keeps the message list of the last round trip
    (the agent loop appends to it; at the end, it holds every tool_result)."""

    def __init__(self, inner):
        self.inner = inner
        self.messages = self
        self.last_messages: list = []

    def create(self, **kw):
        self.last_messages = kw["messages"]
        return self.inner.messages.create(**kw)


# ------------------------------------------------------------------ one case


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
    musts = "\n".join(f"- {m}" for m in case.musts) or "- (none)"
    user = (
        f"ANSWER KEY: {case.weakness}\n"
        f"Suitable maps (Lakaim scenarios with their KovaaK's names, at any tier; a KovaaK's map from the same "
        f"category also counts): {'; '.join(FAMILY_NAMES[f] for f in sorted(case.families)) or 'not applicable'}\n"
        f"Mandatory criteria:\n{musts}\n\n"
        + (f"PLAYER'S MESSAGE: {case.message}\n\n" if case.message else "COACH'S TASK: the reading of the session the player just played.\n\n")
        + f"COACH'S ANSWER:\n<<<\n{text}\n>>>"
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


# ------------------------------------------------------------------ summary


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
    lines = [f"# Coach evals — {report['when']}", "",
             f"Model: `{report['model']}`. Cases: {len(report['cases'])}, each {report.get('repeat', 1)}×.", ""]
    keys = list(next(iter(report["summary"].values())).keys())
    lines.append("| metric | " + " | ".join(report["summary"]) + " |")
    lines.append("|---|" + "---|" * len(report["summary"]))
    for k in keys:
        lines.append(f"| {k} | " + " | ".join(str(report["summary"][v][k]) for v in report["summary"]) + " |")
    lines += ["", "## Per case", ""]
    for v, rows in report["rows"].items():
        lines.append(f"### {v}")
        lines.append("")
        lines.append("| case | map (ok?) | card retrieved | diag | map | clarity | tone | check | criteria | unsupported nums |")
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
    ap.add_argument("--repeat", type=int, default=1, help="how many times each case runs (measures the noise)")
    ap.add_argument("--model", default=None, help="the analysis coach model (default: llm.MODEL)")
    ap.add_argument("--effort", default=None, help="the coach effort (default: agent.EFFORT)")
    args = ap.parse_args(argv)

    if args.model:
        llm.MODEL = args.model  # the agent reads llm.MODEL on every round trip
    if args.effort:
        agent.EFFORT = args.effort
    client = llm.make_client()
    if client is None:
        print("no credentials: set CLAUDE_API_KEY or ANTHROPIC_API_KEY", file=sys.stderr)
        return 2
    cases = [c for c in CASES if not args.cases or c.id in args.cases]
    runs = [c for c in cases for _ in range(max(1, args.repeat))]

    report = {"when": datetime.now().strftime("%Y-%m-%d %H:%M"), "model": llm.MODEL, "judge": JUDGE_MODEL,
              "cases": [c.id for c in cases], "repeat": max(1, args.repeat), "rows": {}, "summary": {}}
    saved_system, saved_tools = prompts.SYSTEM, agent.TOOLS
    try:
        for v in args.variants:
            system, tl = VARIANTS[v]()
            prompts.SYSTEM, agent.TOOLS = system, tl  # the agent reads both on every round trip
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
    print(f"result: {OUT / (stem + '.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
