"""O laço do agente: o modelo pede ferramentas, o Lakaim executa e devolve, até
ele escrever a resposta. Laço manual sobre a Messages API (sem beta), porque o
gateway do Sprite só repassa a Messages API."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field

import anthropic

from .. import names
from . import llm, prompts
from .store import Store
from .tools import TOOLS, run_tool

log = logging.getLogger("lakaim.coach")

MAX_TURNS = 10  # teto de idas ao modelo por pedido (custo e tempo)
MAX_TOKENS = 16000
EFFORT = os.environ.get("LAKAIM_EFFORT", "medium")
CHAT_HISTORY = 12  # mensagens anteriores que voltam ao modelo
ASK_FINAL = (
    "Escreva agora a resposta final para o jogador, completa e no formato pedido. "
    "O que você escreveu antes ou entre as ferramentas não chega até ele."
)


@dataclass
class Result:
    text: str
    turns: int
    tool_calls: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str | None = None


class CoachUnavailable(RuntimeError):
    pass


def _system(text: str | None = None) -> list[dict]:
    return [{"type": "text", "text": text or prompts.SYSTEM, "cache_control": {"type": "ephemeral"}}]


def run(store: Store, messages: list[dict], client=None, *, model: str | None = None,
        tools: list[dict] | None = None, system: str | None = None) -> Result:
    """O laço. Por padrão é o coach de análise (llm.MODEL, prompt e ferramentas do
    coach); o agente gerador de mapas passa o próprio modelo, prompt e ferramentas."""
    client = client if client is not None else llm.make_client()
    if client is None:
        raise CoachUnavailable("coach desligado: sem connector nem chave")
    res = Result(text="", turns=0)
    said = ""  # o último texto que o modelo escreveu, mesmo junto de uma ferramenta
    asked_again = False
    for _ in range(MAX_TURNS):
        res.turns += 1
        resp = client.messages.create(
            model=model or llm.MODEL,
            max_tokens=MAX_TOKENS,
            system=_system(system),
            thinking={"type": "adaptive"},
            output_config={"effort": EFFORT},  # lido a cada ida (os evals trocam)
            tools=TOOLS if tools is None else tools,
            messages=messages,
        )
        usage = getattr(resp, "usage", None)
        if usage is not None:
            res.input_tokens += getattr(usage, "input_tokens", 0) or 0
            res.output_tokens += getattr(usage, "output_tokens", 0) or 0
        res.stop_reason = resp.stop_reason

        if resp.stop_reason == "refusal":
            res.text = "O coach não conseguiu responder a este pedido."
            return res
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue

        text = "\n".join(b.text for b in resp.content if b.type == "text").strip()
        said = text or said
        calls = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason == "tool_use" and calls:
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for c in calls:
                content, is_error = run_tool(store, c.name, dict(c.input or {}), client=client)
                res.tool_calls.append(c.name)
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": content, "is_error": is_error})
            messages.append({"role": "user", "content": results})
            continue

        # No Opus 5.5, o texto escrito ENTRE ferramentas volta como bloco de
        # thinking (vazio por padrão): se o modelo redigiu a resposta e depois
        # chamou `remember`, a última ida chega sem texto. Pede a resposta uma
        # vez, só acrescentando ao histórico (o thinking preservado exige isso).
        if not text and not said and not asked_again and res.turns < MAX_TURNS:
            asked_again = True
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": ASK_FINAL})
            continue
        res.text = text or said or "O coach não conseguiu escrever a resposta. Tente de novo."
        return res

    res.text = res.text or "O coach estourou o limite de passos desta resposta. Tente perguntar de forma mais direta."
    return res


def coach_session(store: Store, session_id: str, client=None) -> Result:
    msg = prompts.SESSION_TASK.format(session_id=session_id)
    return run(store, [{"role": "user", "content": msg}], client)


def chat(store: Store, text: str, session_id: str | None = None, client=None) -> Result:
    history = store.chat_history()[-CHAT_HISTORY:]
    messages: list[dict] = []
    for h in history:
        role = "assistant" if h["role"] == "coach" else "user"
        said = names.modernize(h["text"])  # conversas antigas usam os nomes de antes do ADR 0010
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"] += "\n\n" + said
        else:
            messages.append({"role": role, "content": said})
    if messages and messages[0]["role"] != "user":
        messages.pop(0)
    context = prompts.CHAT_TASK
    if session_id:
        context += f"\nEle está olhando o resultado da sessão {session_id}."
    new = f"{context}\n\nMensagem do jogador: {text}"
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"] += "\n\n" + new
    else:
        messages.append({"role": "user", "content": new})
    res = run(store, messages, client)
    store.add_chat("player", text)
    store.add_chat("coach", res.text)
    return res


def safe_coach_session(store: Store, session_id: str, client=None) -> None:
    """Roda a leitura em segundo plano e grava o resultado (ou o erro) no disco."""
    store.set_coach(session_id, "pending")
    try:
        res = coach_session(store, session_id, client)
        store.set_coach(session_id, "done", text=res.text)
        log.info("coach %s: %d idas, %s, %d/%d tokens", session_id, res.turns, res.tool_calls, res.input_tokens, res.output_tokens)
    except CoachUnavailable as e:
        store.set_coach(session_id, "off", error=str(e))
    except anthropic.APIError as e:
        log.exception("coach %s falhou", session_id)
        store.set_coach(session_id, "error", error=f"{type(e).__name__}: {getattr(e, 'message', e)}")


# ------------------------------------------------------------ gerador de mapas


@dataclass
class MapResult:
    text: str
    spec: dict | None
    model: str
    turns: int
    tool_calls: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


def generate_map(store: Store, recording_id: str, request: str = "", client=None, model: str | None = None) -> MapResult:
    """O agente gerador (llm.GEN_MODEL): lê os duelos da partida, escolhe o foco
    pelos números, cria o cenário e explica. O coach de análise o chama pela
    ferramenta generate_scenario; o benchmark (evals/gen_bench.py) o chama direto."""
    from .tools import GEN_TOOLS

    m = model or llm.GEN_MODEL
    task = prompts.GEN_TASK.format(recording_id=recording_id, request=request.strip() or "(nenhum pedido específico)")
    msgs: list[dict] = [{"role": "user", "content": task}]
    res = run(store, msgs, client, model=m, tools=GEN_TOOLS, system=prompts.GEN_SYSTEM)
    created = [b for msg in msgs if msg["role"] == "user" and isinstance(msg["content"], list)
               for b in msg["content"] if isinstance(b, dict) and b.get("type") == "tool_result"]
    spec = None
    for b in created:
        try:
            out = json.loads(b["content"])
        except (TypeError, ValueError):
            continue
        if isinstance(out, dict) and out.get("created"):
            spec = out["created"]
    return MapResult(text=res.text, spec=spec, model=m, turns=res.turns, tool_calls=res.tool_calls,
                     input_tokens=res.input_tokens, output_tokens=res.output_tokens)
