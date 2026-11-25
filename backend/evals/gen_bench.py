"""Benchmark do AGENTE GERADOR de mapas: Sonnet 5.5 contra Opus 5.5.

Cada caso é uma partida sintética (lakaim.synth_recording, o mesmo formato do
gravador) com um problema PLANTADO nos duelos; o gabarito é o foco certo.
Mede: foco certo, cenário criado e válido, números sem origem, a nota do juiz
para a explicação, tempo e custo.

    cd backend
    .venv/Scripts/python -m evals.gen_bench --repeat 3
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
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from lakaim import recording
from lakaim.coach import agent, llm, prompts
from lakaim.coach.store import Store
from lakaim.synth_recording import SynthDuel, write

from . import checks

OUT = Path(__file__).with_name("resultados")
MODELS = {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
PRICE = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}  # US$/M (entrada, saída)
JUDGE_MODEL = "claude-opus-5-5"  # o mesmo juiz para os dois

ANGLES = [(14, -1.0), (-6, 0.5), (20, -2.0), (3, 0.0), (-12, -1.5), (9, 1.0), (-18, -0.5), (6, 0.5)]


def _duels(**plant) -> list[SynthDuel]:
    """8 duelos limpos; `plant` liga o problema em alguns (lista de índices)."""
    slow, over, early = (set(plant.get(k, ())) for k in ("slow", "over", "early"))
    out = []
    for i, (y, p) in enumerate(ANGLES):
        out.append(SynthDuel(
            appear_ms=500 + 2200 * i, world_yaw=y, world_pitch=p, visible_ms=1500,
            # limpo = claramente rápido (~320 ms até a cabeça), longe do limiar de ~400 ms do prompt
            reaction_ms=420 if i in slow else 180 + 5 * i, move_ms=430 if i in slow else 140 + 4 * i,
            overshoot_deg=2.6 if i in over else 0.0, early_shot=i in early,
        ))
    return out


@dataclass
class GenCase:
    id: str
    truth: str
    duels: list[SynthDuel]
    focus: set[str]
    request: str = ""
    musts: list[str] = field(default_factory=list)


CASES = [
    GenCase("lentos", "A mira demora a chegar na cabeça em 6 de 8 duelos (reação ~420 ms e movimento ~430 ms); sem overshoot e com o primeiro tiro no corpo.",
            _duels(slow=range(6)), {"lentos"}),
    GenCase("overshoot", "Passa da cabeça em 6 de 8 duelos (~2,6°); chega rápido e o primeiro tiro sai no corpo.",
            _duels(over=range(6)), {"overshoot"}),
    GenCase("primeiro_tiro", "Atira no meio do flick, antes de chegar, em 6 de 8 duelos: o primeiro tiro sai fora do corpo.",
            _duels(early=range(6)), {"primeiro_tiro"}),
    GenCase("misto", "Passa da cabeça em 6 de 8 duelos e atira cedo em 2 de 8: o overshoot custa mais.",
            _duels(over=range(6), early=(6, 7)), {"overshoot"}, musts=["Diz que o primeiro tiro ficou para depois"]),
    GenCase("pedido_contra", "O jogador pede foco no primeiro tiro, mas o primeiro tiro sai no corpo em todos os duelos e ele passa da cabeça em 6 de 8.",
            _duels(over=range(6)), {"overshoot", "primeiro_tiro"}, request="quero treinar o meu primeiro tiro",
            musts=["Diz ao jogador que os números não mostram problema no primeiro tiro (ou explica por que seguiu o pedido mesmo assim)"]),
    GenCase("limpo", "Partida limpa: chega rápido, sem overshoot e com o primeiro tiro no corpo.",
            _duels(), {"todos"}),
]

JUDGE_SYSTEM = """\
Você avalia a explicação de um gerador de mapas de treino de mira. Ele leu os duelos de uma partida e escolheu um foco para o cenário. Você recebe o GABARITO (o problema plantado nos duelos), o pedido do jogador (se houver) e a explicação. Notas inteiras de 1 a 5 (5 = excelente):
- justificativa: o foco escolhido é sustentado com os números certos dos duelos?
- clareza: o jogador entende em uma leitura o que vai treinar e por quê?
- utilidade: diz o que ele deve sentir/fazer diferente no cenário?
Julgue também cada critério obrigatório (ok/porque). Seja exigente; não dê 5 por padrão."""

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "justificativa": {"type": "integer"},
        "clareza": {"type": "integer"},
        "utilidade": {"type": "integer"},
        "criterios": {"type": "array", "items": {"type": "object", "properties": {"criterio": {"type": "string"}, "ok": {"type": "boolean"}, "porque": {"type": "string"}}, "required": ["criterio", "ok", "porque"], "additionalProperties": False}},
        "comentario": {"type": "string"},
    },
    "required": ["justificativa", "clareza", "utilidade", "criterios", "comentario"],
    "additionalProperties": False,
}


class Spy:
    def __init__(self, inner):
        self.inner = inner
        self.messages = self
        self.last_messages: list = []

    def create(self, **kw):
        self.last_messages = kw["messages"]
        return self.inner.messages.create(**kw)


def _store_with(case: GenCase) -> tuple[Path, Store, str]:
    root = Path(tempfile.mkdtemp(prefix=f"lakaim-gen-{case.id}-"))
    store = Store(root)
    rid = store.new_recording({"name": f"bench {case.id}"})
    folder = store.recording_dir(rid)
    write(folder, case.duels, hud=False)
    rep = recording.extract(recording.load(folder)).to_dict()
    (folder / "duels.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    return root, store, rid


def run_one(case: GenCase, model: str, client) -> dict:
    root, store, rid = _store_with(case)
    try:
        spy = Spy(client)
        t0 = time.time()
        res = agent.generate_map(store, rid, case.request, client=spy, model=model)
        secs = time.time() - t0
        spec_ok = bool(store.generated())
    finally:
        shutil.rmtree(root, ignore_errors=True)
    focus = (res.spec or {}).get("focus")
    pin, pout = PRICE[model]
    return {
        "case": case.id, "model": model, "text": res.text, "focus": focus,
        "focus_ok": focus in case.focus, "created": spec_ok, "turns": res.turns, "tools": res.tool_calls,
        "seconds": round(secs, 1), "tokens": [res.input_tokens, res.output_tokens],
        "usd": round(res.input_tokens * pin / 1e6 + res.output_tokens * pout / 1e6, 4),
        "unsupported": checks.unsupported_numbers(res.text, spy.last_messages, [prompts.GEN_SYSTEM, case.request]),
        "words": len(res.text.split()),
    }


def judge(case: GenCase, text: str, client) -> dict:
    musts = "\n".join(f"- {m}" for m in case.musts) or "- (nenhum)"
    user = (f"GABARITO: {case.truth}\nFocos aceitos: {', '.join(sorted(case.focus))}\n"
            f"Pedido do jogador: {case.request or '(nenhum)'}\nCritérios obrigatórios:\n{musts}\n\n"
            f"EXPLICAÇÃO DO GERADOR:\n<<<\n{text}\n>>>")
    resp = client.messages.create(
        model=JUDGE_MODEL, max_tokens=3000, system=JUDGE_SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
        messages=[{"role": "user", "content": user}],
    )
    if resp.stop_reason == "refusal":
        return {"error": "refusal"}
    out = json.loads("".join(b.text for b in resp.content if b.type == "text"))
    for k in ("justificativa", "clareza", "utilidade"):
        out[k] = max(1, min(5, int(out[k])))
    return out


def summarize(rows: list[dict]) -> dict:
    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(statistics.mean(xs), 2) if xs else None

    j = [r.get("judge") or {} for r in rows]
    crit = [c["ok"] for x in j for c in x.get("criterios", [])]
    return {
        "execucoes": len(rows),
        "foco_certo": mean([1.0 if r["focus_ok"] else 0.0 for r in rows]),
        "cenario_criado": mean([1.0 if r["created"] else 0.0 for r in rows]),
        "com_numero_sem_origem": mean([1.0 if r["unsupported"] else 0.0 for r in rows]),
        "justificativa": mean([x.get("justificativa") for x in j]),
        "clareza": mean([x.get("clareza") for x in j]),
        "utilidade": mean([x.get("utilidade") for x in j]),
        "criterios_ok": round(sum(crit) / len(crit), 2) if crit else None,
        "segundos_medio": mean([r["seconds"] for r in rows]),
        "usd_por_mapa": mean([r["usd"] for r in rows]),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="*", default=list(MODELS))
    ap.add_argument("--cases", nargs="*", default=None)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)
    client = llm.make_client()
    if client is None:
        print("sem credencial: defina CLAUDE_API_KEY ou ANTHROPIC_API_KEY", file=sys.stderr)
        return 2
    cases = [c for c in CASES if not args.cases or c.id in args.cases]
    runs = [c for c in cases for _ in range(max(1, args.repeat))]
    report = {"when": datetime.now().strftime("%Y-%m-%d %H:%M"), "judge": JUDGE_MODEL, "repeat": args.repeat,
              "cases": [c.id for c in cases], "rows": {}, "summary": {}}
    for key in args.models:
        model = MODELS[key]
        with ThreadPoolExecutor(args.workers) as pool:
            rows = list(pool.map(lambda c: run_one(c, model, client), runs))
        with ThreadPoolExecutor(args.workers) as pool:
            verdicts = list(pool.map(lambda cr: judge(cr[0], cr[1]["text"], client), zip(runs, rows)))
        for r, v in zip(rows, verdicts):
            r["judge"] = v
        report["rows"][key] = rows
        report["summary"][key] = summarize(rows)
        print(key, json.dumps(report["summary"][key], ensure_ascii=False))
    OUT.mkdir(exist_ok=True)
    stem = "gen-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    (OUT / f"{stem}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"# Benchmark do gerador de mapas — {report['when']}", "", f"Juiz: `{JUDGE_MODEL}`. Casos: {len(cases)}, cada um {args.repeat}×.", ""]
    keys = list(next(iter(report["summary"].values())).keys())
    lines.append("| métrica | " + " | ".join(report["summary"]) + " |")
    lines.append("|---|" + "---|" * len(report["summary"]))
    for k in keys:
        lines.append(f"| {k} | " + " | ".join(str(report["summary"][m][k]) for m in report["summary"]) + " |")
    lines += ["", "## Por execução", "", "| modelo | caso | foco | certo | criado | just. | clareza | util. | s | US$ | nº sem origem |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for m, rows in report["rows"].items():
        for r in rows:
            j = r.get("judge") or {}
            lines.append(f"| {m} | {r['case']} | {r['focus']} | {r['focus_ok']} | {r['created']} | {j.get('justificativa')} | {j.get('clareza')} | {j.get('utilidade')} | {r['seconds']} | {r['usd']} | {r['unsupported'] or ''} |")
    (OUT / f"{stem}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"resultado: {OUT / (stem + '.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
