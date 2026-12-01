# Coach playbook: how it talks

Status: **in the prompt** since 2026-11-24 (`backend/lakaim/coach/playbook.py`),
proven with a real before-and-after reading. Deployed to the Sprite `lakaim-joao` on 2026-11-24. The knowledge cards came later: [design-knowledge](design-knowledge.md).

This is the first step of the coach's "RAG" stage. The decision to separate
language (distilled into the prompt) from searchable knowledge (map cards,
later on) is in [ADR 0009](adr/0009-distilled-language-in-prompt-knowledge-via-tools.md).

## Revision of 2026-12-01 (ADR 0020)

The owner: "nobody measures a flick in degrees; be direct and clear; give human tips: body parts,
reaction, tension". The playbook now has 13 principles. What changed:
- **Plain words.** No degrees, °/s, medians or ids to the player: moves are small/medium/big (fingers,
  wrist, arm) or centimetres on the pad; errors are counts ("7 of 10"); reaction is seconds.
- **The body first, then a cue on the effect.** Which part of the arm fails comes from the body read;
  the execution cue still points at the crosshair (external focus).
- **Tension is a hint and a question**, never a verdict.
- **Real progress, from the player's own past** ("last time 6 of 10, today 3 of 10").
- A section on what the body read means, with the tip for each finding, and new examples.

The session reading follows one card: what I saw, **since last time**, **your hand**, **what to do**,
**you'll know it worked when**. The sections below describe the first version (2026-11-24).

## What the playbook says

`prompts.SYSTEM` is the sum of two texts: the rules and the measures, plus the
playbook at the end. The playbook has 11 principles, the vocabulary bridge and
the hand cues.

The 11 principles:

1. One main focus and, at most, a second one.
2. The cue points to the effect on the crosshair and the target, not to the
   muscle. Posture and tension are the exception.
3. Start with what works, with the number. No empty praise.
4. Criticize the movement, never the person.
5. One session is not a trend. A plateau is a weak skill dragging the rest
   down.
6. Difficulty at the right point, around 70% hits. The assessment is the
   test; training is something else.
7. The player chooses. In chat, when context is missing, one short question.
8. Every prescription says which measure should move. No promised timelines.
9. Rest is part of it. Pain is a reason to stop, and the coach doesn't
   diagnose.
10. Don't change sens because of one bad session.
11. Tone: English the way gamers talk, direct, no flattery or emoji.

The **vocabulary bridge** links the community term to the Lakaim measure:

| Community term | Lakaim measure |
|---|---|
| overflick | overshoot |
| micro-adjustments | corrections |
| guessing | anticipation |
| crosshair placement | `head_offset_pitch` |

The **hand cues** give one cue per weakness, always focused on the effect of
the movement.

The examples include a bad reading, a good reading and a reply to a
frustrated player. Their numbers are marked as **fictitious**, and rule 1
("every number comes from a tool") still applies.

## Curation sources

What went in is the point where the sources agree, rewritten. No text was
copied.

- **Motor learning**
  - Wulf and colleagues on the external focus of attention and feedback
    frequency
    ([Frontiers in Psychology, 2010](https://www.frontiersin.org/articles/10.3389/fpsyg.2010.00190/full);
    [Shea and Wulf, 1999](https://gwulf.faculty.unlv.edu/wp-content/uploads/2014/05/Shea-and-Wulf-HMS-1999.pdf);
    [review on PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC3153799)).
    This is the basis for principles 2 and 8.
  - The challenge point (Guadagnoli and Lee, 2004, *Journal of Motor Behavior*
    36(2)) is the basis for principle 6, which lines up with the adaptive
    mode's ~70% staircase.
  - Practice performance is not the same as learning; that comes from the
    same literature and is the basis for principle 5.
- **Coach feedback**
  - [Firearms instructors](https://www.police1.com/police-products/training-products/articles/how-to-give-your-trainees-feedback-that-matters-vZL9PqjF0BgUBsIG):
    few points per session, attention on the skill and not the person.
  - [Hattie summary (FIFA)](https://www.fifatrainingcentre.com/en/environment/science-explained/high-performance/train/john-hattie-feedback.php):
    lots of feedback and little retention.
  - [Scottish Athletics](https://www.scottishathletics.org.uk/wp-content/uploads/2014/04/intervention_strategies.pdf):
    questions that make the athlete analyze their own performance.
  - These sources are the basis for principles 1, 4 and 7.
- **Aim training**
  - Aimlabs' articles on
    [plateaus](https://aimlabs.com/articles/aimlabs/when-your-aim-training-hits-a-plateau/)
    and [rest](https://aimlabs.com/articles/aimlabs/rest-is-part-of-the-aim-training-routine/).
  - Voltaic's documents:
    - [benchmarks](https://docs.google.com/document/d/1vHiQRZMBJlmI69-SgHm3i0eS5ALfq2hEu-ZPyvC6ycE/mobilebasic);
    - [fundamental routines](https://docs.google.com/document/d/1BPiDxbaqQVxInKwFfdr_AJdJDYVGKbUBGHJDKOeUy-Q/mobilebasic);
    - [VDIM](https://docs.google.com/document/u/0/d/1vtimJhaK-SEPdThND85qAfotWKp66RyJa9MJ8XiPEyw/mobilebasic),
      which is community-made and not official.
  - Three ideas came from these sources: the benchmark is the test, not the
    training; a plateau is a weak skill; rest is part of training. They are
    the basis for principles 5, 6 and 9.
- **Left out**: blogs that promise a timeline ("30 days and you rank up") and
  the advice to change sens at every plateau. The first is folklore; the
  second became principle 10, which says the opposite.

## Proof: real reading before and after (2026-11-24)

**How it was done**
- A scratchpad script, with the same model, the same real session from the
  owner (`20261124-153201-1e8b58`, Flick v1, 82 targets) and a copy of the
  data.
- The old prompt came from `HEAD` and the new one has the playbook.

**Session reading**
- Both versions found the same problem: 69% anticipation. The new version:
  - opened with what works (483 ms, 121.5 kills/min);
  - kept one main focus and marked the second as **"Later"**, instead of a
    list of two equal items;
  - used the playbook's hand cues ("honest reaction gets faster, guessing
    doesn't"; "set the crosshair down as if the target were fragile").
- The playbook (~6.5k characters) goes into the cached prefix. The reported
  `input_tokens` (14.1k before, 14.4k after) doesn't count the part read from
  the cache, so it can't be used to measure that cost.

**Chat** ("been training for a few days and I'm not getting anywhere, is it my sens?")
- In all 3 repetitions, the coach showed with the numbers where the progress
  is and ruled out the sens with the measure (94% accuracy, 0.72° overshoot).
- On a fourth attempt, the answer came back **empty**. It didn't happen
  again, but it exposed a weak spot in the loop: if the model writes the
  answer alongside the last tool call, the last turn comes back with no text.
- Fixed in `agent.py`: the loop keeps the last text written and never returns
  a blank answer. The case has a test.
- **Update (smoke eval, same day):** the real cause is different. On Opus
  5.5, text written *between* tool calls comes back as a thinking block,
  empty by default. The coach drafted the reading, called `remember`, and the
  reading vanished. The fix has two parts:
  - prompt rule 6 asks for all tools before the answer;
  - the loop asks for the final answer once (`agent.ASK_FINAL`), only
    appending to the history.

  See [design-evals](design-evals.md).

## Next steps

1. **Scenario cards and the `search_knowledge` tool.** This is the searchable
   knowledge: the right map for each weakness, with source and date.
2. **Evals with the simulated players.** The judge uses a rubric:
   - recommended the right map;
   - was clear;
   - had this playbook's tone;
   - didn't make up a number.
3. **Hybrid search**, only if the evals show that text search isn't enough.
