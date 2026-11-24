"""O laço do agente: o modelo pede ferramentas, o Lakaim executa e devolve, até
ele escrever a resposta. Laço manual sobre a Messages API (sem beta), porque o
gateway do Sprite só repassa a Messages API."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import anthropic

from . import llm, prompts
from .store import Store
from .tools import TOOLS, run_tool

log = logging.getLogger("lakaim.coach")

MAX_TURNS = 10  # teto de idas ao modelo por pedido (custo e tempo)
MAX_TOKENS = 16000
EFFORT = "medium"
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


def _system() -> list[dict]:
    return [{"type": "text", "text": prompts.SYSTEM, "cache_control": {"type": "ephemeral"}}]


def run(store: Store, messages: list[dict], client=None) -> Result:
    client = client if client is not None else llm.make_client()
    if client is None:
        raise CoachUnavailable("coach desligado: sem connector nem chave")
    res = Result(text="", turns=0)
    said = ""  # o último texto que o modelo escreveu, mesmo junto de uma ferramenta
    asked_again = False
    for _ in range(MAX_TURNS):
        res.turns += 1
        resp = client.messages.create(
            model=llm.MODEL,
            max_tokens=MAX_TOKENS,
            system=_system(),
            thinking={"type": "adaptive"},
            output_config={"effort": EFFORT},
            tools=TOOLS,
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
                content, is_error = run_tool(store, c.name, dict(c.input or {}))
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
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"] += "\n\n" + h["text"]
        else:
            messages.append({"role": role, "content": h["text"]})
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
