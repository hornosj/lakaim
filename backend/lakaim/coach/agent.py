"""The agent loop: the model asks for tools, Lakaim runs them and hands back the
results, until it writes the answer. A manual loop over the Messages API (no
beta), because the Sprite gateway only forwards the Messages API."""

from __future__ import annotations

import contextvars
import json
import logging
import os
import re
from dataclasses import dataclass, field

import anthropic

from .. import names
from . import llm, prompts
from .store import Store
from .tools import TOOLS, run_tool

log = logging.getLogger("lakaim.coach")

MAX_TURNS = 10  # cap on round trips to the model per request (cost and time)
GEN_MAX_TURNS = 18  # the generator: gaps, drafts, previews, compose and the explanation
MAX_TOKENS = 16000
EFFORT = os.environ.get("LAKAIM_EFFORT", "medium")
CHAT_HISTORY = 12  # cap on previous messages sent back to the model
CHAT_HISTORY_STEP = 4  # the window moves 4 at a time (see _history_start)
ASK_FINAL = (
    "Now write the final answer for the player, complete and in the requested format. "
    "What you wrote before or between the tools never reaches them."
)
ASK_PLAIN = (
    "Rewrite that answer for the player with the same content and length, with NO degrees: nobody measures aim "
    "in degrees. Say it the way a player would: centimetres of mouse, 'a head above', 'small/medium/big moves', "
    "seconds, counts, which part of the arm. Only the rewritten answer, no preamble."
)
# a number of degrees in the text the player reads ("2,34°", "12 graus", "3 degrees")
_DEGREES = re.compile(r"\d\s*°|\d\s*(?:graus?|degrees?)(?![a-z])", re.IGNORECASE)


def has_degrees(text: str) -> bool:
    return bool(_DEGREES.search(text or ""))


@dataclass
class Result:
    text: str
    turns: int
    tool_calls: list[str] = field(default_factory=list)
    input_tokens: int = 0  # uncached input (full price)
    output_tokens: int = 0  # includes thinking
    cache_write_tokens: int = 0  # input written to the cache (1.25×)
    cache_read_tokens: int = 0  # input read from the cache (0.05× on Sonnet 5.5)
    usd: float = 0.0
    per_turn: list[dict] = field(default_factory=list)  # the usage of each round trip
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
        return (f"{self.turns} turns, {self.tool_calls}, input {self.input_tokens} + cache "
                f"{self.cache_write_tokens} written/{self.cache_read_tokens} read, output {self.output_tokens}, "
                f"US$ {self.usd:.4f}")


class CoachUnavailable(RuntimeError):
    pass


# The interface language (x-lakaim-lang, set per request by the server): the coach
# writes in it. It goes in a short block AFTER the cached one, so the cached prefix is
# the same in both languages.
from ..i18n import LANG  # noqa: E402  (the request's interface language)
LANG_NOTE = {
    "pt": "Language: write every message to the player in Brazilian Portuguese, with correct accents "
          "(\u00e1, \u00e7, \u00e3...). Keep KovaaK's map names, Lakaim scenario names and units as they are. "
          "Tool outputs are in English; translate what you quote from them.",
}


def _system(text: str | None = None) -> list[dict]:
    # The tools come before the system prompt in the prompt order: this breakpoint caches
    # both (~11k tokens for the coach). LAKAIM_CACHE_TTL=1h swaps the default 5 min
    # for 1 hour: the write costs 2× instead of 1.25×, and it pays off when requests
    # arrive 5 to 60 min apart (see ADR 0012).
    cc = {"type": "ephemeral"}
    if os.environ.get("LAKAIM_CACHE_TTL") == "1h":
        cc["ttl"] = "1h"
    blocks = [{"type": "text", "text": text or prompts.SYSTEM, "cache_control": cc}]
    note = LANG_NOTE.get(LANG.get())
    if note:
        blocks.append({"type": "text", "text": note})
    return blocks


def _with_tail_cache(messages: list[dict]) -> list[dict]:
    """What goes to the model: the history with a MOVING cache breakpoint on the last
    block of the last message. That way each round trip of the loop reads from the cache
    everything the previous one sent and pays full price only for what is new (the tool
    result). It is a copy: the marker does not stay in the history (at most 4 breakpoints
    per request)."""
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
        tools: list[dict] | None = None, system: str | None = None, effort: str | None = None,
        max_turns: int | None = None, plain: bool = False) -> Result:
    """The loop. By default it is the analysis coach (llm.MODEL, the coach's prompt and
    tools); the map generator agent passes its own model, prompt and tools."""
    client = client if client is not None else llm.make_client()
    if client is None:
        raise CoachUnavailable("coach off: no connector and no key")
    res = Result(text="", turns=0)
    said = ""  # the last text the model wrote, even alongside a tool call
    asked_again = False
    asked_plain = False  # plain=True: a final text with degrees is sent back once to be rewritten (ADR 0020)
    m = model or llm.MODEL
    max_turns = max_turns or MAX_TURNS  # read at call time (tests patch MAX_TURNS)
    for _ in range(max_turns):
        res.turns += 1
        resp = client.messages.create(
            model=m,
            max_tokens=MAX_TOKENS,
            system=_system(system),
            thinking={"type": "adaptive"},
            output_config={"effort": effort or EFFORT},  # read on every round trip (the evals swap it)
            tools=TOOLS if tools is None else tools,
            messages=_with_tail_cache(messages),
        )
        usage = getattr(resp, "usage", None)
        if usage is not None:
            res.add_usage(m, usage)
        res.stop_reason = resp.stop_reason

        if resp.stop_reason == "refusal":
            res.text = "The coach couldn't answer this request."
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

        # On Opus 5.5, text written BETWEEN tools comes back as a thinking block
        # (empty by default): if the model drafted the answer and then called
        # `remember`, the last round trip arrives with no text. Ask for the answer
        # once, only appending to the history (preserved thinking requires that).
        if not text and not said and not asked_again and res.turns < max_turns:
            asked_again = True
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": ASK_FINAL})
            continue
        if plain and text and has_degrees(text) and not asked_plain and res.turns < max_turns:
            asked_plain = True
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": ASK_PLAIN})
            continue
        res.text = text or said or "The coach couldn't write the answer. Try again."
        return res

    res.text = res.text or "The coach hit the step limit for this answer. Try asking more directly."
    return res


def coach_session(store: Store, session_id: str, client=None) -> Result:
    msg = prompts.SESSION_TASK.format(session_id=session_id)
    return run(store, [{"role": "user", "content": msg}], client, plain=True)


def _history_start(n: int) -> int:
    """Where the history window starts. It moves CHAT_HISTORY_STEP messages at a
    time, not one by one: that way the start of the history stays the same from one
    request to the next and the cache reuses it (it keeps from
    CHAT_HISTORY - STEP + 1 to CHAT_HISTORY messages)."""
    if n <= CHAT_HISTORY:
        return 0
    return -(-(n - CHAT_HISTORY) // CHAT_HISTORY_STEP) * CHAT_HISTORY_STEP


CHAT_MAX_TURNS = 16  # the side coach reads, acts (edit the routine, evaluate it) and answers


def chat(store: Store, text: str, session_id: str | None = None, client=None, page: str | None = None) -> Result:
    full = store.chat_history()
    history = full[_history_start(len(full)):]
    messages: list[dict] = []
    for h in history:
        role = "assistant" if h["role"] == "coach" else "user"
        said = names.modernize(h["text"])  # old chats use the names from before ADR 0010
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"][-1]["text"] += "\n\n" + said
        else:
            messages.append({"role": role, "content": [{"type": "text", "text": said}]})
    if messages and messages[0]["role"] != "user":
        messages.pop(0)
    if messages:
        # breakpoint at the end of the history: the next request (with the same history
        # up to here) reads this part from the cache instead of paying full price again
        messages[-1]["content"][-1]["cache_control"] = {"type": "ephemeral"}
    from .tools import CHAT_TOOLS, player_brief

    context = prompts.CHAT_TASK
    try:
        context += "\n\nWhere the player stands now (read the tools for detail):\n" + player_brief(store)
    except Exception:  # noqa: BLE001 - the brief is a help, never a blocker
        log.exception("player brief")
    if page:
        context += f"\nThe page they have open: {page}."
    if session_id:
        context += f"\nThey are looking at the results of session {session_id}."
    new = {"type": "text", "text": f"{context}\n\nPlayer's message: {text}"}
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"].append(new)
    else:
        messages.append({"role": "user", "content": [new]})
    # LAKAIM_CHAT_EFFORT=low cuts ~22% of the chat output (evals from 11/25, see docs/design-cost.md);
    # it stays off until the map score in the chat is confirmed with more runs
    res = run(store, messages, client, effort=os.environ.get("LAKAIM_CHAT_EFFORT") or None, tools=CHAT_TOOLS,
              max_turns=CHAT_MAX_TURNS, plain=True)
    log.info("chat: %s", res.usage_line())
    store.add_chat("player", text)
    store.add_chat("coach", res.text)
    return res


def safe_coach_session(store: Store, session_id: str, client=None) -> None:
    """Runs the reading in the background and writes the result (or the error) to disk."""
    store.set_coach(session_id, "pending")
    try:
        res = coach_session(store, session_id, client)
        store.set_coach(session_id, "done", text=res.text)
        log.info("coach %s: %s", session_id, res.usage_line())
    except CoachUnavailable as e:
        store.set_coach(session_id, "off", error=str(e))
    except anthropic.APIError as e:
        log.exception("coach %s failed", session_id)
        store.set_coach(session_id, "error", error=f"{type(e).__name__}: {getattr(e, 'message', e)}")


# ------------------------------------------------------------ map generator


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
    """The generator agent (llm.GEN_MODEL): reads the match duels, picks the focus
    from the numbers, creates the scenario and explains it. The analysis coach calls it
    through the generate_scenario tool; the benchmark (evals/gen_bench.py) calls it directly."""
    from .tools import GEN_TOOLS

    m = model or llm.GEN_MODEL
    task = prompts.GEN_TASK.format(recording_id=recording_id, request=request.strip() or "(no specific request)")
    msgs: list[dict] = [{"role": "user", "content": task}]
    # the generator draws and previews its scenes before composing: more round trips than the coach
    res = run(store, msgs, client, model=m, tools=GEN_TOOLS, system=prompts.GEN_SYSTEM, max_turns=GEN_MAX_TURNS,
              plain=True)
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
    log.info("generator %s: %s", recording_id, res.usage_line())
    return MapResult(text=res.text, spec=spec, model=m, turns=res.turns, tool_calls=res.tool_calls,
                     input_tokens=res.input_tokens, output_tokens=res.output_tokens,
                     cache_write_tokens=res.cache_write_tokens, cache_read_tokens=res.cache_read_tokens,
                     usd=res.usd)


# ------------------------------------------------------------ routine (ADR 0022)


def build_routine(store: Store, request: str = "", client=None, model: str | None = None, *,
                  variant: str = "mixed", ids: list[str] | None = None, pair: str | None = None) -> MapResult:
    """The routine agent: reads the dossier (every match together, or the recordings the
    player picked), picks maps (and, in a MIXED routine, generated drills), saves the
    routine and explains it. Runs in its own thread: the scope is a context variable."""
    from .. import dossier
    from .. import routine as R
    from .tools import ROUTINE_TOOLS, ROUTINE_TOOLS_KVK

    variant = variant if variant in R.VARIANTS else "mixed"
    token = R.SCOPE.set({"variant": variant, "ids": ids, "pair": pair})
    try:
        if ids is not None:
            thin = dossier.build(store, ids=ids)["thin"]
            scope = prompts.ROUTINE_SCOPE_PICKED.format(ids=", ".join(ids), thin=prompts.ROUTINE_THIN if thin else "")
        else:
            scope = prompts.ROUTINE_SCOPE_ALL
        m = model or llm.GEN_MODEL
        msgs: list[dict] = [{"role": "user", "content": prompts.ROUTINE_TASK.format(
            variant=variant.upper(), variant_rules=prompts.ROUTINE_VARIANT[variant], scope=scope,
            request=request.strip() or "(no specific request)")}]
        res = run(store, msgs, client, model=m, tools=ROUTINE_TOOLS_KVK if variant == "kovaaks" else ROUTINE_TOOLS,
                  system=prompts.ROUTINE_SYSTEM, max_turns=GEN_MAX_TURNS, plain=True)
    finally:
        R.SCOPE.reset(token)
    saved = None
    for msg in msgs:
        if msg["role"] != "user" or not isinstance(msg["content"], list):
            continue
        for b in msg["content"]:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                try:
                    out = json.loads(b["content"])
                except (TypeError, ValueError):
                    continue
                if isinstance(out, dict) and out.get("saved"):
                    saved = out["saved"]
    log.info("routine %s: %s", variant, res.usage_line())
    return MapResult(text=res.text, spec=saved, model=m, turns=res.turns, tool_calls=res.tool_calls,
                     input_tokens=res.input_tokens, output_tokens=res.output_tokens,
                     cache_write_tokens=res.cache_write_tokens, cache_read_tokens=res.cache_read_tokens,
                     usd=res.usd)


def explain_evaluation(store: Store, routine: dict, evaluation: dict, client=None) -> Result:
    """Puts a routine's evaluation (routine_eval, computed) in the coach's words."""
    msg = prompts.EVAL_TASK.format(
        title=routine.get("title"), variant=routine.get("variant", "mixed"),
        focus=", ".join(f["technique"] for f in routine.get("focus") or []),
        evaluation=json.dumps(evaluation, ensure_ascii=False, default=str)[:12000])
    tools = [t for t in TOOLS if t["name"] == "search_knowledge"]
    return run(store, [{"role": "user", "content": msg}], client, tools=tools, max_turns=3, plain=True)
