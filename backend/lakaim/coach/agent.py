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
CHAT_HISTORY = 12  # teto de mensagens anteriores que voltam ao modelo
CHAT_HISTORY_STEP = 4  # a janela anda de 4 em 4 (ver _history_start)
ASK_FINAL = (
    "Escreva agora a resposta final para o jogador, completa e no formato pedido. "
    "O que você escreveu antes ou entre as ferramentas não chega até ele."
)


@dataclass
class Result:
    text: str
    turns: int
    tool_calls: list[str] = field(default_factory=list)
    input_tokens: int = 0  # entrada sem cache (preço cheio)
    output_tokens: int = 0  # inclui o thinking
    cache_write_tokens: int = 0  # entrada gravada no cache (1,25×)
    cache_read_tokens: int = 0  # entrada lida do cache (0,05× no Sonnet 5.5)
    usd: float = 0.0
    per_turn: list[dict] = field(default_factory=list)  # o usage de cada ida
    stop_reason: str | None = None

    def add_usage(self, model: str, usage) -> None:
        u = {k: getattr(usage, k, 0) or 0 for k in
             ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
        self.input_tokens += u["input_tokens"]
        self.output_tokens += u["output_tokens"]
        self.cache_write_tokens += u["cache_creation_input_tokens"]
        self.cache_read_tokens += u["cache_read_input_tokens"]
        w1h = getattr(getattr(usage, "cache_creation", None), "ephemeral_1h_input_tokens", 0) or 0
        self.usd += llm.cost_usd(model, u["input_tokens"], u["output_tokens"],
                                 u["cache_creation_input_tokens"], u["cache_read_input_tokens"], w1h)
        self.per_turn.append(u)

    def usage_line(self) -> str:
        return (f"{self.turns} idas, {self.tool_calls}, entrada {self.input_tokens} + cache "
                f"{self.cache_write_tokens} gravados/{self.cache_read_tokens} lidos, saída {self.output_tokens}, "
                f"US$ {self.usd:.4f}")


class CoachUnavailable(RuntimeError):
    pass


def _system(text: str | None = None) -> list[dict]:
    # As ferramentas vêm antes do system na ordem do prompt: este breakpoint guarda as
    # duas coisas (~11 mil tokens no coach). LAKAIM_CACHE_TTL=1h troca os 5 min padrão
    # por 1 hora: a gravação custa 2× em vez de 1,25×, e compensa quando os pedidos
    # chegam com intervalos de 5 a 60 min (ver ADR 0012).
    cc = {"type": "ephemeral"}
    if os.environ.get("LAKAIM_CACHE_TTL") == "1h":
        cc["ttl"] = "1h"
    return [{"type": "text", "text": text or prompts.SYSTEM, "cache_control": cc}]


def _with_tail_cache(messages: list[dict]) -> list[dict]:
    """O que vai ao modelo: o histórico com um breakpoint de cache MÓVEL no último
    bloco da última mensagem. Assim cada ida do laço lê do cache tudo o que a ida
    anterior mandou e paga preço cheio só no que é novo (o resultado da ferramenta).
    É uma cópia: o marcador não fica no histórico (no máximo 4 breakpoints por pedido)."""
    if not messages:
        return messages
    last = messages[-1]
    content = last["content"]
    blocks = [{"type": "text", "text": content}] if isinstance(content, str) else list(content)
    if not blocks or not isinstance(blocks[-1], dict):
        return messages
    blocks[-1] = {**blocks[-1], "cache_control": {"type": "ephemeral"}}
    return [*messages[:-1], {**last, "content": blocks}]


def run(store: Store, messages: list[dict], client=None, *, model: str | None = None,
        tools: list[dict] | None = None, system: str | None = None, effort: str | None = None) -> Result:
    """O laço. Por padrão é o coach de análise (llm.MODEL, prompt e ferramentas do
    coach); o agente gerador de mapas passa o próprio modelo, prompt e ferramentas."""
    client = client if client is not None else llm.make_client()
    if client is None:
        raise CoachUnavailable("coach desligado: sem connector nem chave")
    res = Result(text="", turns=0)
    said = ""  # o último texto que o modelo escreveu, mesmo junto de uma ferramenta
    asked_again = False
    m = model or llm.MODEL
    for _ in range(MAX_TURNS):
        res.turns += 1
        resp = client.messages.create(
            model=m,
            max_tokens=MAX_TOKENS,
            system=_system(system),
            thinking={"type": "adaptive"},
            output_config={"effort": effort or EFFORT},  # lido a cada ida (os evals trocam)
            tools=TOOLS if tools is None else tools,
            messages=_with_tail_cache(messages),
        )
        usage = getattr(resp, "usage", None)
        if usage is not None:
            res.add_usage(m, usage)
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


def _history_start(n: int) -> int:
    """De onde a janela do histórico começa. Ela anda de CHAT_HISTORY_STEP em
    CHAT_HISTORY_STEP mensagens, não de uma em uma: assim o começo do histórico
    fica igual entre um pedido e o seguinte e o cache o reaproveita (guarda de
    CHAT_HISTORY - STEP + 1 a CHAT_HISTORY mensagens)."""
    if n <= CHAT_HISTORY:
        return 0
    return -(-(n - CHAT_HISTORY) // CHAT_HISTORY_STEP) * CHAT_HISTORY_STEP


def chat(store: Store, text: str, session_id: str | None = None, client=None) -> Result:
    full = store.chat_history()
    history = full[_history_start(len(full)):]
    messages: list[dict] = []
    for h in history:
        role = "assistant" if h["role"] == "coach" else "user"
        said = names.modernize(h["text"])  # conversas antigas usam os nomes de antes do ADR 0010
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"][-1]["text"] += "\n\n" + said
        else:
            messages.append({"role": role, "content": [{"type": "text", "text": said}]})
    if messages and messages[0]["role"] != "user":
        messages.pop(0)
    if messages:
        # breakpoint no fim do histórico: o próximo pedido (com o histórico igual até
        # aqui) lê esse trecho do cache em vez de pagá-lo cheio de novo
        messages[-1]["content"][-1]["cache_control"] = {"type": "ephemeral"}
    context = prompts.CHAT_TASK
    if session_id:
        context += f"\nEle está olhando o resultado da sessão {session_id}."
    new = {"type": "text", "text": f"{context}\n\nMensagem do jogador: {text}"}
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"].append(new)
    else:
        messages.append({"role": "user", "content": [new]})
    # LAKAIM_CHAT_EFFORT=low corta ~22% da saída do chat (evals de 25/11, ver docs/design-custo.md);
    # fica desligado enquanto a nota do mapa no chat não for confirmada com mais rodadas
    res = run(store, messages, client, effort=os.environ.get("LAKAIM_CHAT_EFFORT") or None)
    log.info("chat: %s", res.usage_line())
    store.add_chat("player", text)
    store.add_chat("coach", res.text)
    return res


def safe_coach_session(store: Store, session_id: str, client=None) -> None:
    """Roda a leitura em segundo plano e grava o resultado (ou o erro) no disco."""
    store.set_coach(session_id, "pending")
    try:
        res = coach_session(store, session_id, client)
        store.set_coach(session_id, "done", text=res.text)
        log.info("coach %s: %s", session_id, res.usage_line())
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
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    usd: float = 0.0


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
    log.info("gerador %s: %s", recording_id, res.usage_line())
    return MapResult(text=res.text, spec=spec, model=m, turns=res.turns, tool_calls=res.tool_calls,
                     input_tokens=res.input_tokens, output_tokens=res.output_tokens,
                     cache_write_tokens=res.cache_write_tokens, cache_read_tokens=res.cache_read_tokens,
                     usd=res.usd)
