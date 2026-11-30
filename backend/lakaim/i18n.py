"""The interface language on the server side (English or Brazilian Portuguese).

The site sends x-lakaim-lang with every request; the server sets LANG for that
request (and copies the context into background threads), and the texts the
server writes for the player (quests, achievements, the composer's phase names
and rules) read it through t("English", "Português"). The coach reads it too
and writes in that language (coach/agent.py).
"""

from __future__ import annotations

import contextvars

LANG: contextvars.ContextVar[str] = contextvars.ContextVar("lakaim_lang", default="en")


def from_header(value: str | None) -> str:
    return "pt" if (value or "").lower().startswith("pt") else "en"


def t(en: str, pt: str) -> str:
    return pt if LANG.get() == "pt" else en
