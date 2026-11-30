"""Lakaim's gamification, inspired by Duolingo (placement → trail → habit).

Everything here is DERIVED from the saved sessions (event sourcing): no counter
that drifts. The only state of its own is the profile (`progress.json`): daily
goal and the KovaaK's anchor.

- Energy per skill (9 families, Voltaic scale 100–1200): the ruler (ruler.py)
  applied to the family's last 3 measurements, plus the bench anchor's offset,
  if any.
- Lakaim Score: harmonic mean of the 9 energies (one weak skill drags it down).
- Placement: all 9 families measured at least once. Before that there is no Score.
- XP: 10 per minute played, +5 per personal best, bonus for lesson, test
  ("prova") and placement. After 45 min in a day, XP is halved (long sessions
  pay off less; rest is training too).
- Streak: consecutive days with training; one day off per week doesn't break it.
- Fatigue: on the same day, the family's last measurement far below the day's best.
- Daily quests: 3, drawn by the date, with progress from today's sessions.
- Achievements: technique milestones (read from the measurements), streak and rank.
- Generated maps: stars by the equilibrium radius versus the real head.
- Trail: the 9 skills as units; the coach SUGGESTS the order (weakest first),
  the player chooses freely.
"""

from __future__ import annotations

from .i18n import t
import datetime as dt
import hashlib
import json
import math
import os
import re
import time
from pathlib import Path

from . import bench, ruler

TIERS = ("novato", "intermediario", "avancado")
KINDS = ("placement", "lesson", "prova", "livre")
PLACEMENT_MS = 40000
DAY_SOFT_CAP_MIN = 45
GOALS = (10, 20, 30)
LESSONS_PER_PROVA = 3
TZ_NAME = os.environ.get("LAKAIM_TZ", "America/Sao_Paulo")
SKILL_GROUPS = {
    "clicking": ("faisca", "grade", "trilho"),
    "tracking": ("fio", "vespa", "orbita"),
    "switching": ("relampago", "esquiva", "ricochete"),
}
GROUP_OF = {f: g for g, fs in SKILL_GROUPS.items() for f in fs}
# the KovaaK's names (Voltaic S5 benchmark); the family's internal id doesn't change
FAMILY_LABEL = {"faisca": "VT Pasu", "grade": "VT 1w4ts", "trilho": "VT Frogtagon", "fio": "VT PGT", "vespa": "VT Aether",
                "orbita": "VT Raw Control", "relampago": "VT DotTS", "esquiva": "VT FlyTS", "ricochete": "VT Penta Bounce"}
TIER_NAMES = {"novato": "Novice", "intermediario": "Intermediate", "avancado": "Advanced"}

try:
    from zoneinfo import ZoneInfo

    _TZ = ZoneInfo(TZ_NAME)
except Exception:  # noqa: BLE001 — no time zone database: fixed Brasília offset
    _TZ = dt.timezone(dt.timedelta(hours=-3))


def local_day(ts: float) -> dt.date:
    return dt.datetime.fromtimestamp(ts, _TZ).date()


# ------------------------------------------------------------------ records

SID_RE = re.compile(r"^(\d{8})-(\d{6})-")


def _ts_from_sid(sid: str) -> float:
    m = SID_RE.match(sid)
    if not m:
        return 0.0
    # old ids: the server's local time (UTC on the Sprite)
    d = dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc)
    return d.timestamp()


def record(sid: str, analysis: dict) -> dict | None:
    """An analyzed session -> the record the game uses."""
    spec = analysis.get("spec") or {}
    family = spec.get("family")
    tier = spec.get("tier")
    ctx = analysis.get("context") or {}
    kind = ctx.get("kind") if ctx.get("kind") in KINDS else "livre"
    metric = ruler.primary_metric(analysis)
    raw = ruler.energy(family, tier, metric) if family in ruler.FAMILIES and tier in TIERS else None
    duration_s = float(spec.get("durationMs") or analysis.get("duration_ms") or 60000) / 1000.0
    ad = analysis.get("adaptive") or {}
    radius = spec.get("radiusDeg")
    # a composed scenario: the stars come from its adaptive phase (the transfer one, real head as the goal)
    for i, ph in enumerate(analysis.get("phases") or []):
        if (ph.get("adaptive") or {}).get("equilibrium") is not None:
            ad, radius = ph["adaptive"], (spec.get("phases") or [{}] * (i + 1))[i].get("radiusDeg", radius)
    return {
        "sid": sid,
        "at": float(analysis.get("played_at") or _ts_from_sid(sid)),
        "scenario": analysis.get("scenario"),
        "family": family,
        "tier": tier,
        "kind": kind,
        "metric": metric,
        "raw_energy": raw,
        "duration_s": duration_s,
        "radius_deg": radius,
        "equilibrium": ad.get("equilibrium"),
        "score": analysis.get("score") or {},
        "summary": analysis.get("summary") or {},
        "rates": analysis.get("rates") or {},
    }


def records_from_store(store) -> list[dict]:
    out = []
    for sid in store.session_ids():
        a = store.analysis(sid)
        if a:
            r = record(sid, a)
            if r:
                out.append(r)
    return sorted(out, key=lambda r: r["at"])


# ------------------------------------------------------------------ profile

DEFAULT_PROFILE = {"daily_goal_min": 10, "bench": None}


def load_profile(root: Path) -> dict:
    p = Path(root) / "progress.json"
    prof = dict(DEFAULT_PROFILE)
    if p.exists():
        prof.update(json.loads(p.read_text(encoding="utf-8")))
    return prof


def save_profile(root: Path, prof: dict) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / "progress.json").write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ energy

def _raw_energies(recs: list[dict], until: float | None = None) -> dict[str, float | None]:
    """Mean of each family's last 3 measurements (up to `until`)."""
    by: dict[str, list[float]] = {f: [] for f in ruler.FAMILIES}
    for r in recs:
        if until is not None and r["at"] > until:
            break
        if r["raw_energy"] is not None and r["family"] in by:
            by[r["family"]].append(r["raw_energy"])
    return {f: (sum(v[-3:]) / len(v[-3:]) if v else None) for f, v in by.items()}


def offsets(recs: list[dict], prof: dict) -> dict[str, float]:
    """The bench anchor: offset per family = bench energy − energy measured in
    Lakaim around the time the account was linked (or, if the family had no
    measurement yet, the first measurements after)."""
    b = prof.get("bench") or {}
    be = b.get("energies") or {}
    if not be:
        return {}
    linked = float(b.get("linked_at") or 0)
    before = _raw_energies(recs, until=linked)
    anchor = {}
    for f in ruler.FAMILIES:
        if be.get(f) is None:
            continue
        if before.get(f) is not None:
            anchor[f] = before[f]
        else:
            first = [r["raw_energy"] for r in recs if r["family"] == f and r["raw_energy"] is not None][:3]
            if first:
                anchor[f] = sum(first) / len(first)
    return bench.calibrate(anchor, be)


def energies(recs: list[dict], prof: dict, until: float | None = None) -> dict[str, float | None]:
    raw = _raw_energies(recs, until)
    off = offsets(recs, prof)
    return {f: (None if v is None else float(min(ruler.MAX_ENERGY, max(ruler.MIN_ENERGY, v + off.get(f, 0.0)))))
            for f, v in raw.items()}


def score_card(en: dict[str, float | None]) -> dict:
    s = ruler.score(en)
    return {
        "score": None if s is None else round(s),
        "rank": ruler.rank_of(s),
        "skills": [
            {"family": f, "name": ruler.SKILL_NAMES[f], "group": GROUP_OF[f],
             "energy": None if en.get(f) is None else round(en[f]), "rank": ruler.rank_of(en.get(f))}
            for f in ruler.FAMILIES
        ],
    }


# ------------------------------------------------------------------ XP

def xp_events(recs: list[dict]) -> list[dict]:
    best: dict[str, float] = {}
    day_min: dict[dt.date, float] = {}
    out = []
    for r in recs:
        day = local_day(r["at"])
        minutes = r["duration_s"] / 60.0
        before = day_min.get(day, 0.0)
        day_min[day] = before + minutes
        base = max(1, round(10 * minutes))
        pb = False
        if r["metric"] is not None and r["scenario"]:
            prev = best.get(r["scenario"])
            pb = prev is not None and r["metric"] > prev
            best[r["scenario"]] = max(prev or r["metric"], r["metric"])
        bonus = {"lesson": 5, "prova": 15, "placement": 10}.get(r["kind"], 0) + (5 if pb else 0)
        xp = base + bonus
        tired = before >= DAY_SOFT_CAP_MIN
        if tired:
            xp = max(1, xp // 2)
        out.append({"sid": r["sid"], "day": day.isoformat(), "xp": xp, "pb": pb, "tired": tired})
    return out


# ------------------------------------------------------------------ streak

def streak(days_played: set[dt.date], today: dt.date) -> dict:
    """Consecutive days with training. One day off per (ISO) week is rest and
    doesn't break it; two days in a row without training break it. No training
    today doesn't break it yet (the day isn't over)."""
    d = today if today in days_played else today - dt.timedelta(days=1)
    count, rests, gap_run = 0, set(), 0
    rest_used: set[tuple[int, int]] = set()
    while True:
        if d in days_played:
            count += 1
            gap_run = 0
        else:
            week = d.isocalendar()[:2]
            if gap_run == 0 and week not in rest_used:
                rest_used.add(week)
                rests.add(d)
                gap_run = 1
            else:
                break
        d -= dt.timedelta(days=1)
    # a rest day at the oldest end (right after the break) doesn't count
    oldest = d + dt.timedelta(days=1)
    if oldest in rests:
        rests.discard(oldest)
        rest_used.discard(oldest.isocalendar()[:2])
    week_now = today.isocalendar()[:2]
    return {
        "days": count,
        "today_done": today in days_played,
        "rest_days": sorted(x.isoformat() for x in rests),
        "rest_available": week_now not in rest_used,
    }


# ------------------------------------------------------------------ fatigue

def fatigue(today_recs: list[dict]) -> dict:
    """0 = rested, 1 = performing well below the player's own level today."""
    by: dict[str, list[float]] = {}
    for r in today_recs:
        if r["raw_energy"] is not None:
            by.setdefault(r["family"], []).append(r["raw_energy"])
    drop = 0.0
    for vs in by.values():
        if len(vs) >= 2:
            best = max(vs[:-1])
            if best > 0:
                drop = max(drop, (best - vs[-1]) / best)
    minutes = sum(r["duration_s"] for r in today_recs) / 60.0
    level = min(1.0, max(drop / 0.2, max(0.0, (minutes - DAY_SOFT_CAP_MIN) / 45.0)))
    if level >= 0.75:
        msg = "Your performance dropped a lot today. Stop for now: rest is training too."
    elif level >= 0.4:
        msg = "It's starting to drop. One or two more scenarios and call it a day."
    else:
        msg = "Performing well."
    return {"level": round(level, 2), "energy_bar": round(1.0 - level, 2), "minutes_today": round(minutes, 1),
            "message": msg}


# ------------------------------------------------------------------ quests

QUESTS = [
    {"id": "tracking2", "text": "Play 2 tracking scenarios", "pt": "Jogue 2 cenários de tracking", "need": 2,
     "count": lambda rs, ev: sum(GROUP_OF.get(r["family"]) == "tracking" for r in rs)},
    {"id": "switching2", "text": "Play 2 switching scenarios", "pt": "Jogue 2 cenários de switching", "need": 2,
     "count": lambda rs, ev: sum(GROUP_OF.get(r["family"]) == "switching" for r in rs)},
    {"id": "clicking2", "text": "Play 2 clicking scenarios", "pt": "Jogue 2 cenários de clicking", "need": 2,
     "count": lambda rs, ev: sum(GROUP_OF.get(r["family"]) == "clicking" for r in rs)},
    {"id": "pb", "text": "Beat a personal best", "pt": "Bata um recorde pessoal", "need": 1, "count": lambda rs, ev: sum(e["pb"] for e in ev)},
    {"id": "lesson2", "text": "Complete 2 trail lessons", "pt": "Conclua 2 lições da trilha", "need": 2,
     "count": lambda rs, ev: sum(r["kind"] in ("lesson", "prova") for r in rs)},
    {"id": "variety", "text": "Train 3 different skills", "pt": "Treine 3 habilidades diferentes", "need": 3,
     "count": lambda rs, ev: len({r["family"] for r in rs if r["family"]})},
    {"id": "xp50", "text": "Earn 50 XP", "pt": "Ganhe 50 XP", "need": 50, "count": lambda rs, ev: sum(e["xp"] for e in ev)},
    {"id": "generated", "text": "Play a map generated from your matches", "pt": "Jogue um mapa gerado das suas partidas", "need": 1,
     "count": lambda rs, ev: sum(r["tier"] == "gerado" for r in rs)},
]


def quests(today: dt.date, today_recs: list[dict], today_ev: list[dict], has_generated: bool) -> list[dict]:
    pool = [q for q in QUESTS if has_generated or q["id"] != "generated"]
    seed = int(hashlib.sha1(today.isoformat().encode()).hexdigest(), 16)
    picked = []
    for i in range(3):
        q = pool[(seed >> (8 * i)) % len(pool)]
        while q in picked:
            q = pool[(pool.index(q) + 1) % len(pool)]
        picked.append(q)
    out = []
    for q in picked:
        n = int(q["count"](today_recs, today_ev))
        out.append({"id": q["id"], "text": t(q["text"], q.get("pt", q["text"])), "progress": min(n, q["need"]), "need": q["need"],
                    "done": n >= q["need"]})
    return out


# ------------------------------------------------------------------ generated maps

def stars(radius_deg: float | None, equilibrium: float | None) -> int:
    """Adaptive radius equilibrium versus the real head from your matches:
    ≤2× ★, ≤1.5× ★★, ≤1× ★★★ (hits the real-size head)."""
    if not radius_deg or not equilibrium:
        return 0
    ratio = equilibrium / radius_deg
    return 3 if ratio <= 1.0 else 2 if ratio <= 1.5 else 1 if ratio <= 2.0 else 0


def collection(recs: list[dict], generated: list[dict]) -> list[dict]:
    out = []
    for spec in generated:
        plays = [r for r in recs if r["scenario"] == spec.get("id")]
        best = max((stars(r["radius_deg"], r["equilibrium"]) for r in plays), default=0)
        eqs = [r["equilibrium"] for r in plays if r["equilibrium"]]
        out.append({
            "id": spec.get("id"), "name": spec.get("name"), "focus": (spec.get("source") or {}).get("focus"),
            "created_at": (spec.get("source") or {}).get("created_at"), "plays": len(plays), "stars": best,
            "head_deg": spec.get("radiusDeg"), "best_equilibrium": min(eqs) if eqs else None,
        })
    return out


def transferred(recs: list[dict], generated: list[dict], recordings: list[dict]) -> list[dict]:
    """'Transferred': after playing a generated map (≥2 times), the NEXT
    recorded match shows better duels than the match that generated the map
    (reaching the head ≥5% faster or ≥10% less overshoot)."""
    recs_by_id = {r["id"]: r for r in recordings}
    out = []
    for spec in generated:
        src = (spec.get("source") or {}).get("recordings") or []
        base = recs_by_id.get(src[-1]) if src else None
        plays = [r for r in recs if r["scenario"] == spec.get("id")]
        if not base or len(plays) < 2:
            continue
        after_ts = plays[1]["at"]
        later = [x for x in recordings if x.get("at", 0) > after_ts and x["id"] not in src]
        if not later:
            continue
        nxt = later[0]
        b, n = base.get("summary") or {}, nxt.get("summary") or {}
        faster = b.get("reach_ms") and n.get("reach_ms") and n["reach_ms"] <= 0.95 * b["reach_ms"]
        cleaner = b.get("overshoot_deg") and n.get("overshoot_deg") and n["overshoot_deg"] <= 0.9 * b["overshoot_deg"]
        if faster or cleaner:
            out.append({"generated": spec.get("id"), "from": base["id"], "to": nxt["id"],
                        "reach_ms": [b.get("reach_ms"), n.get("reach_ms")],
                        "overshoot_deg": [b.get("overshoot_deg"), n.get("overshoot_deg")]})
    return out


# ------------------------------------------------------------------ achievements

def _median(r: dict, key: str) -> float | None:
    return (r["summary"].get(key) or {}).get("median")


ACHIEVEMENTS = [
    ("primeira", "First shot", "Played your first session.", lambda r: True),
    ("freio", "Handbrake", "In a static clicking session with 10+ kills, went past the target's edge on at most 10% of flicks.",
     lambda r: r["family"] == "grade" and (r["score"].get("abates") or 0) >= 10
     and r["rates"].get("overshoot_past_edge") is not None and r["rates"]["overshoot_past_edge"] <= 0.10),
    ("sem_apostas", "No guessing", "15+ kills without a single anticipated movement (before 100 ms).",
     lambda r: (r["score"].get("abates") or 0) >= 15 and r["rates"].get("anticipated") == 0),
    ("reflexo", "Reflex", "Median reaction under 200 ms in a session with 10+ kills.",
     lambda r: (r["score"].get("abates") or 0) >= 10 and (_median(r, "reaction_ms") or 1e9) < 200),
    ("colado", "Glued on", "70% time on target in an intermediate or harder tracking scenario.",
     lambda r: r["tier"] in ("intermediario", "avancado") and (r["score"].get("tempo_na_mira") or 0) >= 0.70),
]


# Portuguese names and descriptions, by achievement id (the score ranks are added below)
ACH_PT = {
    "primeira": ("Primeiro tiro", "Jogou a primeira sessão."),
    "freio": ("Freio de mão", "Numa sessão de clicking estático com 10+ abates, passou da borda do alvo em no máximo 10% dos flicks."),
    "sem_apostas": ("Sem chute", "15+ abates sem nenhum movimento antecipado (antes de 100 ms)."),
    "reflexo": ("Reflexo", "Reação mediana abaixo de 200 ms numa sessão com 10+ abates."),
    "colado": ("Colado", "70% do tempo na mira num cenário de tracking intermediário ou mais difícil."),
    "avaliado": ("Avaliado", "Concluiu a avaliação das 9 habilidades."),
    "recordista": ("Recordista", "Bateu 10 recordes pessoais."),
    "ofensiva3": ("Esquentando", "Ofensiva de 3 dias."),
    "ofensiva7": ("Semana cheia", "Ofensiva de 7 dias."),
    "ofensiva30": ("Hábito", "Ofensiva de 30 dias."),
    "cabeca_real": ("Cabeça real", "3 estrelas num mapa gerado: acertou uma cabeça do tamanho real."),
    "transferiu": ("Transferiu", "A partida depois de treinar num mapa gerado foi melhor nos duelos."),
}


def achievements(recs: list[dict], ev: list[dict], streak_days: int, best_score: float | None,
                 placement_at: float | None, coll: list[dict], transfers: list[dict]) -> list[dict]:
    got: dict[str, str] = {}
    for r in recs:
        for aid, _n, _d, test in ACHIEVEMENTS:
            if aid not in got:
                try:
                    if test(r):
                        got[aid] = local_day(r["at"]).isoformat()
                except (TypeError, KeyError):
                    pass
    out = [{"id": aid, "name": t(n, ACH_PT.get(aid, (n, d))[0]), "desc": t(d, ACH_PT.get(aid, (n, d))[1]),
            "unlocked": aid in got, "at": got.get(aid)} for aid, n, d, _ in ACHIEVEMENTS]
    extra = [
        ("avaliado", "Placed", "Completed the placement of all 9 skills.", placement_at is not None),
        ("recordista", "Record breaker", "Beat 10 personal bests.", sum(e["pb"] for e in ev) >= 10),
        ("ofensiva3", "Warming up", "3-day streak.", streak_days >= 3),
        ("ofensiva7", "Full week", "7-day streak.", streak_days >= 7),
        ("ofensiva30", "Habit", "30-day streak.", streak_days >= 30),
        ("cabeca_real", "Real head", "3 stars on a generated map: hit a real-size head.",
         any(c["stars"] >= 3 for c in coll)),
        ("transferiu", "Transferred", "The match after training on a generated map went better in the duels.",
         bool(transfers)),
    ]
    for rank_at in (400, 500, 600, 700, 800):
        nm = ruler.rank_of(rank_at)["name"]
        ACH_PT.setdefault(f"score{rank_at}", (f"Score {nm}", f"O Lakaim Score chegou a {nm} ({rank_at})."))
        extra.append((f"score{rank_at}", f"Score {nm}", f"Lakaim Score reached {nm} ({rank_at}).",
                      best_score is not None and best_score >= rank_at))
    out += [{"id": a, "name": t(n, ACH_PT.get(a, (n, d))[0]), "desc": t(d, ACH_PT.get(a, (n, d))[1]),
             "unlocked": bool(ok), "at": None} for a, n, d, ok in extra]
    return out


# ------------------------------------------------------------------ trail

def recommended_tier(energy: float | None) -> str:
    if energy is None or energy < 400:
        return "novato"
    return "intermediario" if energy < 700 else "avancado"


def trail(recs: list[dict], en: dict[str, float | None]) -> dict:
    """Units = the 9 skills. The SUGGESTED order goes from weakest to strongest
    (the weakest drags the Score the most); the player picks whichever they want."""
    units = []
    for f in ruler.FAMILIES:
        fam = [r for r in recs if r["family"] == f]
        provas = [r for r in fam if r["kind"] == "prova"]
        last_prova_at = provas[-1]["at"] if provas else 0
        lessons_since = sum(1 for r in fam if r["kind"] == "lesson" and r["at"] > last_prova_at)
        crowns = 0
        prev_e = None
        for p in provas:  # a test ("prova") earns a crown when it keeps or raises the energy
            if p["raw_energy"] is not None and (prev_e is None or p["raw_energy"] >= prev_e - 10):
                crowns += 1
            prev_e = p["raw_energy"] if p["raw_energy"] is not None else prev_e
        tier = recommended_tier(en.get(f))
        units.append({
            "family": f, "name": ruler.SKILL_NAMES[f], "group": GROUP_OF[f],
            "energy": None if en.get(f) is None else round(en[f]), "rank": ruler.rank_of(en.get(f)),
            "tier": tier, "lessons_done": min(lessons_since, LESSONS_PER_PROVA),
            "lessons_needed": LESSONS_PER_PROVA, "prova_ready": lessons_since >= LESSONS_PER_PROVA,
            "crowns": min(crowns, 5), "plays": len(fam),
        })
    order = sorted(units, key=lambda u: (u["energy"] is not None, u["energy"] or 0))
    for i, u in enumerate(order):
        u["suggested_rank"] = i + 1
    first = order[0]
    label = f"{FAMILY_LABEL[first['family']]} ({first['name']})"
    note = (f"Coach's suggestion: start with {label}: it's your weakest skill and the one dragging your "
            f"Score down the most. Following this order tends to pay off more, but the choice is yours: any unit counts.")
    return {"units": units, "suggested": [u["family"] for u in order], "note": note}


# ------------------------------------------------------------------ all together

def score_history(recs: list[dict], prof: dict) -> list[dict]:
    """The Score at the end of each training day (as long as all 9 are measured)."""
    out = []
    days = sorted({local_day(r["at"]) for r in recs})
    for d in days:
        end = max(r["at"] for r in recs if local_day(r["at"]) == d)
        s = ruler.score(energies(recs, prof, until=end))
        if s is not None:
            out.append({"day": d.isoformat(), "score": round(s), "at": end})
    return out


def placement_at(recs: list[dict]) -> float | None:
    seen = set()
    for r in recs:
        if r["raw_energy"] is not None:
            seen.add(r["family"])
            if len(seen) == len(ruler.FAMILIES):
                return r["at"]
    return None


def week_start(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def weekly_evolution(recs: list[dict], prof: dict, today: dt.date) -> dict:
    """Score progress this week (Monday to Sunday), in %. The baseline is the
    Score at the end of last week; whoever did the placement this week starts
    from the placement."""
    hist = score_history(recs, prof)
    ws = week_start(today)
    before = [h for h in hist if dt.date.fromisoformat(h["day"]) < ws]
    during = [h for h in hist if dt.date.fromisoformat(h["day"]) >= ws]
    base = before[-1]["score"] if before else (during[0]["score"] if during else None)
    now = hist[-1]["score"] if hist else None
    pct = ((now - base) / base * 100.0) if base and now is not None else None
    return {"base": base, "now": now, "pct": None if pct is None else round(pct, 1)}


def progress(recs: list[dict], prof: dict, *, now: float | None = None, generated: list[dict] | None = None,
             recordings: list[dict] | None = None) -> dict:
    now = now or time.time()
    today = local_day(now)
    generated = generated or []
    en = energies(recs, prof)
    card = score_card(en)
    ev = xp_events(recs)
    today_recs = [r for r in recs if local_day(r["at"]) == today]
    today_ids = {r["sid"] for r in today_recs}
    today_ev = [e for e in ev if e["sid"] in today_ids]
    days = {local_day(r["at"]) for r in recs}
    st = streak(days, today)
    hist = score_history(recs, prof)
    p_at = placement_at(recs)
    coll = collection(recs, generated)
    trans = transferred(recs, generated, recordings or [])
    goal = int(prof.get("daily_goal_min") or 10)
    minutes_today = sum(r["duration_s"] for r in today_recs) / 60.0
    ws = week_start(today)
    week_xp = sum(e["xp"] for e in ev if dt.date.fromisoformat(e["day"]) >= ws)
    measured = sum(1 for f in ruler.FAMILIES if en.get(f) is not None)
    b = prof.get("bench") or None
    return {
        **card,
        "provisional": not bool(b),
        "placement": {"done": p_at is not None, "at": p_at, "measured": measured, "total": len(ruler.FAMILIES),
                      "missing": [f for f in ruler.FAMILIES if en.get(f) is None]},
        "first_score": hist[0] if hist else None,
        "first_skills": None if p_at is None else {f: (None if v is None else round(v))
                                                   for f, v in energies(recs, prof, until=p_at).items()},
        "history": hist[-60:],
        "xp": {"total": sum(e["xp"] for e in ev), "today": sum(e["xp"] for e in today_ev), "week": week_xp},
        "daily_goal": {"minutes": goal, "done_minutes": round(minutes_today, 1), "met": minutes_today >= goal,
                       "options": list(GOALS)},
        "streak": st,
        "fatigue": fatigue(today_recs),
        "quests": quests(today, today_recs, today_ev, bool(generated)),
        "achievements": achievements(recs, ev, st["days"], max((h["score"] for h in hist), default=None), p_at,
                                     coll, trans),
        "collection": coll,
        "transfers": trans,
        "week": weekly_evolution(recs, prof, today),
        "bench": None if not b else {"steam_id": b.get("steam_id"), "linked_at": b.get("linked_at"),
                                     "energies": b.get("energies"), "played": b.get("played")},
        "sessions": len(recs),
    }


def league(players: list[tuple[str, str, list[dict], dict]], me: str | None, now: float | None = None) -> dict:
    """Friends league: sorted by the week's Score PROGRESS (%), not by the
    Score: someone who just started competes on equal terms with someone who
    already aims well. Tie-break: the week's XP."""
    now = now or time.time()
    today = local_day(now)
    ws = week_start(today)
    rows = []
    for pid, name, recs, prof in players:
        wk = weekly_evolution(recs, prof, today)
        ev = xp_events(recs)
        week_xp = sum(e["xp"] for e in ev if dt.date.fromisoformat(e["day"]) >= ws)
        rows.append({"id": pid, "name": name, "pct": wk["pct"], "score": wk["now"], "week_xp": week_xp,
                     "me": pid == me})
    rows.sort(key=lambda r: (-(r["pct"] if r["pct"] is not None else -math.inf), -r["week_xp"]))
    for i, r in enumerate(rows):
        r["position"] = i + 1
    ends = ws + dt.timedelta(days=7)
    return {"week_start": ws.isoformat(), "ends": ends.isoformat(), "rows": rows}


def rewards(before: dict, after: dict, sid: str) -> dict:
    """What the session that just came in earned (the end-of-session screen)."""
    was = {a["id"] for a in before["achievements"] if a["unlocked"]}
    new_ach = [a for a in after["achievements"] if a["unlocked"] and a["id"] not in was]
    q_was = {q["id"] for q in before["quests"] if q["done"]}
    rank_b = (before.get("rank") or {}).get("index")
    rank_a = (after.get("rank") or {}).get("index")
    return {
        "xp": after["xp"]["total"] - before["xp"]["total"],
        "xp_today": after["xp"]["today"],
        "score_before": before["score"],
        "score_after": after["score"],
        "rank_up": rank_a is not None and rank_b is not None and rank_a > rank_b,
        "rank": after.get("rank"),
        "placement_done_now": after["placement"]["done"] and not before["placement"]["done"],
        "goal_met_now": after["daily_goal"]["met"] and not before["daily_goal"]["met"],
        "daily_goal": after["daily_goal"],
        "streak": after["streak"],
        "fatigue": after["fatigue"],
        "quests_done_now": [q for q in after["quests"] if q["done"] and q["id"] not in q_was],
        "achievements_new": new_ach,
    }
