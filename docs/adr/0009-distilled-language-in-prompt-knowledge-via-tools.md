# 0009 — The coach's language is distilled into the prompt; map knowledge comes through a tool

Date: 2026-11-24 · Status: accepted; playbook, cards and evals implemented

## Context

The owner wants the coach clearer and more human, and wants it to recommend the
truly ideal maps. The initial idea was a RAG with everything the internet has
on aim training and on how coaches treat their clients, weighing the RAG and
the agent's reasoning half and half.

The initial idea contains two problems of a different nature:

- **Style:** how to talk. It must be the same in every answer.
- **Searchable knowledge:** which map trains which weakness, the prerequisites
  and when to level up. Only part of it is useful in each answer.

## Decision

1. **The language lives in a distilled playbook** (`coach/playbook.py`).
   - It goes at the end of the system prompt, which is stable and cached.
   - It is not retrieved by search: loose snippets on every question would make
     the tone unstable.
2. **Map knowledge will come through a tool.** Structured cards with source and
   date, queried via `search_knowledge` in the loop of
   [ADR 0002](0002-coach-own-tool-loop.md), instead of going into every call.
3. **Roles instead of "50/50".**
   - The player's data diagnoses *what* is wrong, and it comes 100% from the
     tools.
   - The knowledge gives *how* to train.
   - The agent puts the two together and cites both.
   - When they disagree, the agent says so: for the diagnosis the data wins; for
     the method the consensus of the sources wins.
4. **Curation instead of scraping the internet.**
   - The sources are few and good: motor learning, Voltaic's documents and
     Aimlabs' articles.
   - From them we keep the idea and the link, never copied text.
   - The list is in [design-playbook](../design-playbook.md).

## Rationale

- A fixed weight between RAG and agent can't be implemented in an LLM and can't
  be measured. Roles can be audited: every number has a source tool, and every
  method will have a source card.
- Aim training has a lot of folklore (guaranteed timelines, changing sens at
  every plateau). Scraping everything brings noise and terms-of-use problems:
  Discord forbids scraping, Reddit restricts its API and there is paid content
  from coaches.

## Costs

- About 6.5k more characters in the system prompt. They sit in the cached
  prefix, so they weigh mostly on the first call of each cache window.
- The playbook is hand-maintained text. Changing the tone requires editing the
  file and checking it with a real read.

## Implementation

- Playbook: `coach/playbook.py`, see [design-playbook](../design-playbook.md).
- Cards and `search_knowledge`: `coach/cards.json` and `coach/knowledge.py`, see [design-knowledge](../design-knowledge.md).
- Evals: `backend/evals/`, see [design-evals](../design-evals.md). In round 2, the right map came out in 100% of the cases with cards vs. 89% without.
