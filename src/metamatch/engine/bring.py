"""
Bring 3 of 6 (Champions Ranked): which three of your six to bring, against one opponent's six or across the ladder.

A trio's value against one of their trios comes from the one on one verdicts (engine/threat_board): each of their
three you have an answer to is worth 1, a second answer adds 0.25, and one of theirs that beats two of yours costs
0.5 (a full 1 when it beats all three). Against a known six, your trios are ranked by the worst case over all 20 of
theirs plus the value against what they're likely to bring (trios.likely_brought). Rules from the game: only one
Pokemon Mega Evolves per battle, so a trio never carries two Megas when it can avoid it, and a weather, terrain or
Trick Room setter brought without anything that uses it is marked down.

Across the ladder (meta_threes), the same pick runs against every opposing six in the replay corpus: the trio picked
most often is the main bring, the next ones are counterpicks for the teams they're picked against, and a member that
rarely makes the cut is a slot worth rethinking. bench/recommender/bring.py checks the picks against real games.
"""
from collections import Counter, namedtuple
from dataclasses import dataclass, field
from itertools import combinations

from metamatch import config

ANSWER, SECOND, THREAT = 1.0, 0.25, 0.5
SETTER_ALONE = 0.25      # penalty for a setter brought without anything that uses it
USER_ALONE = 1.0         # a sweeper brought without the setter it depends on (Chlorophyll without sun): as bad as losing an answer

# A team engine: its label, setters, the members it powers up most, and its key in synergy.CONDITIONS (weather or
# terrain, whose field the matchups are worked out under when a setter is brought)
Eng = namedtuple("Eng", "label setters users key", defaults=(None,))
MODE_SHARE = 0.10        # a counterpick three is shown when it's the pick against this share of teams
RARE_CUT = 0.10          # a member in the pick against fewer teams than this is a slot to rethink


@dataclass
class Board:
    """Win and loss sets per member, and what the team brings to the table, worked out once per team."""
    members: list
    win: dict                 # member -> {their names it beats}
    lose: dict                # member -> {their names that beat it}
    megas: set = field(default_factory=set)
    engines: list = field(default_factory=list)   # [Eng]
    modes: dict = field(default_factory=dict)     # engine key -> (win, lose) with its weather or terrain up
    base: dict = field(default_factory=dict)      # engine key or None -> (win, lose) for stone holders in base form
    roles: dict = field(default_factory=dict)     # member -> {"hazards", "pivot"}
    team: dict = field(default_factory=dict)
    memo: dict = field(default_factory=dict)      # (trio, evolved, their name) -> value, shared across opponents


def _win_lose(rows, members):
    win = {m: {r.name for r in rows if r.cells.get(m) and r.cells[m].verdict == "win"} for m in members}
    lose = {m: {r.name for r in rows if r.cells.get(m) and r.cells[m].verdict == "lose"} for m in members}
    return win, lose


def board(team, rows, fmt, engines=None, field_rows=None, base_rows=None):
    """A Board from the team (readTeam output) and matchup rows (threat_board / preview rows). `field_rows`:
    {engine key: rows worked out with that weather or terrain up} (field_rows_for). `base_rows`: {engine key or
    None: rows for the stone holders in base form} (base_rows_for), so a three with two of them can play one as its
    Mega and the other in base form."""
    from metamatch.engine import moves as mv
    from metamatch.recommender import holds_mega_stone, is_mega
    members = [p["Pokemon"] for p in team.values()]
    win, lose = _win_lose(rows, members)
    megas = {p["Pokemon"] for p in team.values() if is_mega(p["Pokemon"]) or holds_mega_stone(p.get("Item") or "")}
    if engines is None:
        engines = _engines(team, fmt)
    engines = [e if isinstance(e, Eng) else Eng(*e) for e in engines]
    roles = {}
    for p in team.values():
        names = {m["name"] for m in p.get("Moves", [])}
        roles[p["Pokemon"]] = {"hazards": bool(names & set(mv.HAZARDS)), "pivot": bool(names & set(mv.PIVOTS))}
    modes = {k: _win_lose(r, members) for k, r in (field_rows or {}).items() if r}
    held = sorted(megas)
    base = {k: _win_lose(r, held) for k, r in (base_rows or {}).items() if r}
    return Board(members, win, lose, megas=megas, engines=engines, modes=modes, base=base, roles=roles, team=team)


def base_team(team):
    """The stone holders in base form: no Mega forme, their own ability, and a stone that does nothing."""
    from metamatch.recommender import holds_mega_stone
    out = {}
    for k, p in team.items():
        if p.get("Forme") and "-Mega" in p["Forme"] or holds_mega_stone(p.get("Item") or ""):
            q = dict(p, Forme=None, Item="")
            q.pop("Mega Ability", None)
            out[k] = q
    return out


def base_rows_for(team, sets, fmt, engines=None):
    """{None: rows for the stone holders in base form, engine key: the same with its field up}, or {} without any."""
    from metamatch.engine import preview
    from metamatch.engine.synergy import CONDITIONS
    held = base_team(team)
    if not held:
        return {}
    out = {None: preview.preview(held, sets, fmt)}
    for e in (_engines(team, fmt) if engines is None else engines):
        e = e if isinstance(e, Eng) else Eng(*e)
        fld = (CONDITIONS.get(e.key) or {}).get("field") if e.key else None
        if fld and e.key not in out:
            out[e.key] = preview.preview(held, sets, fmt, field=fld)
    return out


def _engines(team, fmt):
    """[Eng] for the team's complete weather, terrain and Trick Room cores."""
    from metamatch.engine import synergy
    try:
        found = synergy.team_engines(team, fmt, measure=False)
    except Exception:
        return []
    return [Eng(e.label, {s["name"] for s in e.setters}, {u.name for u in e.users if u.major}, e.key)
            for e in found if e.complete]


def field_rows_for(team, sets, fmt, engines=None):
    """{engine key: matchup rows with that weather or terrain up}, for each of the team's weather and terrain cores,
    so a three that brings the setter is judged with its field in play."""
    from metamatch.engine import preview
    from metamatch.engine.synergy import CONDITIONS
    engines = _engines(team, fmt) if engines is None else engines
    out = {}
    for e in engines:
        e = e if isinstance(e, Eng) else Eng(*e)
        fld = (CONDITIONS.get(e.key) or {}).get("field") if e.key else None
        if fld and e.key not in out:
            out[e.key] = preview.preview(team, sets, fmt, field=fld)
    return out


def _wl(b, trio, evolved=None):
    """(win, lose) sets for a three: under its field when it brings a setter, else in clear conditions; a stone
    holder other than `evolved` plays in base form when its base results are known."""
    mode = _mode(b, trio)
    win, lose = b.modes[mode] if mode else (b.win, b.lose)
    held = [m for m in trio if m in b.megas and m != evolved]
    base = b.base.get(mode) or b.base.get(None)
    if not held or not base:
        return win, lose
    win, lose = dict(win), dict(lose)
    for m in held:
        if m in base[0]:
            win[m], lose[m] = base[0][m], base[1][m]
    return win, lose


def _mode(b, trio):
    """The weather or terrain a three plays under: the field of the first core whose setter it brings."""
    s = set(trio)
    return next((e.key for e in b.engines if e.key in b.modes and s & e.setters), None)


def _evolutions(b, trio):
    """Which member could Mega Evolve: each stone holder in the three (the others stay in base form). One holder
    always evolves; without base form results every holder counts as its Mega."""
    held = [m for m in trio if m in b.megas]
    return held if held and b.base else [None]


def _unit(b, mine, evolved, t):
    """Your trio's value against one Pokemon of theirs: an answer, a second answer, and whether it beats two or
    three of yours."""
    key = (mine, evolved, t)
    v = b.memo.get(key)
    if v is None:
        win, lose = _wl(b, mine, evolved)
        answers = sum(t in win[m] for m in mine)
        beaten = sum(t in lose[m] for m in mine)
        v = ((ANSWER if answers else 0) + (SECOND if answers >= 2 else 0)
             - THREAT * (beaten >= 2) - THREAT * (beaten >= 3))
        b.memo[key] = v
    return v


def payoff_by(b, mine, theirs):
    """(value, the member to Mega Evolve) for your trio against theirs: the best of your Mega choices."""
    mine = tuple(mine)
    return max(((sum(_unit(b, mine, e, t) for t in theirs), e) for e in _evolutions(b, mine)),
               key=lambda ve: ve[0])


def payoff(b, mine, theirs):
    """Your trio's value against theirs: answers, second answers, and their Pokemon that beat two or three of yours,
    with the better of your Mega choices."""
    return payoff_by(b, mine, theirs)[0]


def _penalty(b, trio):
    """A setter brought without anything it powers up, and a sweeper brought without the setter it depends on."""
    s = set(trio)
    pen = sum(SETTER_ALONE for e in b.engines if s & e.setters and not s & e.users)
    for m in s:
        needs = [e for e in b.engines if m in e.users and m not in e.setters]
        if needs and not any(s & e.setters for e in needs):
            pen += USER_ALONE
    return pen


def _trios(b):
    """Your 20 trios. With base form results a three can carry two stone holders (one Mega Evolves); without them,
    threes with two are left out unless nothing else is possible."""
    every = list(combinations(b.members, 3))
    if b.base:
        return every
    legal = [t for t in every if len(set(t) & b.megas) <= 1]
    return legal or every


def best_three(b, theirs, likely=None):
    """[{trio, worst, expected, wins}] best first, against the names in `theirs`. `likely`: {frozenset(their trio):
    weight}; without it every trio of theirs counts the same."""
    theirs = [t for t in theirs if t]
    if len(b.members) < 3 or len(theirs) < 3:
        return []
    their_trios = list(combinations(theirs, 3))
    weights = likely or {frozenset(t): 1 / len(their_trios) for t in their_trios}
    out = []
    for trio in _trios(b):
        pen = _penalty(b, trio)
        values = {frozenset(t): payoff(b, trio, t) for t in their_trios}
        worst = min(values.values()) - pen
        expected = sum(w * values.get(k, 0.0) for k, w in weights.items()) - pen
        # The Mega to evolve: the choice worth most against what they're likely to bring
        evos = _evolutions(b, trio)
        mega = max(evos, key=lambda e: sum(w * sum(_unit(b, tuple(trio), e, x) for x in k)
                                           for k, w in weights.items())) if evos != [None] else None
        if mega is None:
            mega = next((m for m in trio if m in b.megas), None)
        out.append({"trio": trio, "worst": worst, "expected": expected, "mega": mega,
                    "wins": sum(len(_wl(b, trio, mega)[0][m] & set(theirs)) for m in trio)})
    # Worst case and expected value count together: ranking by the worst case alone let one rare matchup (the only
    # answer to their Primarina) outweigh a three twice as strong on average
    out.sort(key=lambda x: (round(x["worst"] + x["expected"], 6), round(x["worst"], 6), x["wins"]), reverse=True)
    return out


def lead_chances(theirs, fmt):
    """{their name: share of games it leads}, from Showdown games under the same rules, normalised over their six."""
    from metamatch.engine import trios
    rates = trios.bring_rates(fmt) or {}
    raw = {t: (rates.get(trios._species(t, fmt)) or {}).get("lead") for t in theirs}
    known = [v for v in raw.values() if v]
    fill = (sum(known) / len(known)) if known else 1 / 6
    raw = {t: (v if v else fill) for t, v in raw.items()}
    total = sum(raw.values()) or 1
    return {t: v / total for t, v in raw.items()}


def lead_for(b, trio, leads, mega=None):
    """The member to lead with: beats what they're likely to lead with, sets the three's weather or terrain, then
    sets hazards or pivots."""
    win, lose = _wl(b, trio, mega)
    # A three playing under its weather or terrain leads with the setter, so the field is up from turn 1
    mode = _mode(b, trio)
    setters = set().union(*(e.setters for e in b.engines if e.key == mode)) if mode else set()

    def score(m):
        hit = sum(p * ((t in win[m]) - 0.5 * (t in lose[m])) for t, p in leads.items())
        return hit + 0.15 * b.roles[m]["hazards"] + 0.1 * b.roles[m]["pivot"] + 0.3 * (m in setters)
    return max(trio, key=score)


def warnings(b, trio, theirs, leads, fmt, mega=None):
    """Short notes on a pick: two Megas, a setter without its user, a weakness all three share against their STAB
    types, nothing that beats their likeliest lead."""
    out = []
    s = set(trio)
    if len(s & b.megas) >= 2 and not b.base:
        out.append("Two Megas: only one can Mega Evolve")
    for e in b.engines:
        for setter in s & e.setters:
            if not s & e.users:
                out.append(f"{setter} sets {e.label.lower()} but nothing here uses it")
    for m in s:
        needs = [e for e in b.engines if m in e.users and m not in e.setters]
        if needs and not any(s & e.setters for e in needs):
            e = needs[0]
            out.append(f"{m} needs {sorted(e.setters)[0]}'s {e.label.lower()}")
    shared = _shared_weakness(b, trio, theirs, fmt)
    if shared:
        out.append(f"All three are weak to {shared}")
    if leads:
        top = max(leads, key=leads.get)
        if not any(top in _wl(b, trio, mega)[0][m] for m in trio):
            out.append(f"Nothing here beats {top}, their likeliest lead")
    return out


def _shared_weakness(b, trio, theirs, fmt):
    """A type all three take super effective damage from that two or more of their six attack with as a STAB."""
    from metamatch.engine.dex import dex_for_format
    from metamatch.engine.team_score import _taken
    dex = dex_for_format(fmt)
    if not dex:
        return None
    by_name = {p["Pokemon"]: p for p in b.team.values()}
    stab = Counter(t for name in theirs for t in ((dex.species(name) or {}).get("types") or []))
    for t, n in stab.most_common():
        if n < 2:
            break
        if all(_taken(by_name[m], t, dex) >= 2 for m in trio if m in by_name):
            return t
    return None


def pick(b, theirs, fmt, likely=None):
    """The pick against one six: {trio, lead, worst, expected, warnings, alternatives}."""
    ranked = best_three(b, theirs, likely)
    if not ranked:
        return None
    leads = lead_chances(theirs, fmt)
    top = ranked[0]
    return dict(top, lead=lead_for(b, top["trio"], leads, top["mega"]),
                warnings=warnings(b, top["trio"], theirs, leads, fmt, top["mega"]),
                alternatives=[r["trio"] for r in ranked[1:3]])


PREV_MIN_RATING = 1200   # previous regulation teams join the pool only from games rated this high


def meta_threes(team, fmt, rows=None, corpus=None, prev=None, min_known=5):
    """Your pick against every opposing six in the replay corpus. {n, main, modes, cut, answers}:
    main and modes are {trio, lead, share, versus (names that mark the teams it's picked against)}; cut is each
    member's share of picks it's in. `rows` and `corpus` can be given (tests); by default rows cover every species
    the corpus runs, each on its most common set."""
    from metamatch.engine import team_fill, trios
    if corpus is None:
        corpus = trios._corpus_rows(fmt)
        prev = [r for r in trios._prev_rows(fmt) if (r.get("rating") or 0) >= PREV_MIN_RATING] if prev is None else prev
    known = team_fill._known(fmt)
    listed = lambda n: team_fill._as_listed(n, fmt, known) or n
    # Opposing sixes and their weight: the current regulation's at 1, the previous one's (high rated) at half
    pool = {}
    for rows_, w in ((corpus, 1.0), (prev or [], trios.PREV_WEIGHT)):
        for r in rows_:
            six = tuple(sorted(listed(n) for n in r.get("team") or []))
            if len(six) == 6:
                pool[six] = max(pool.get(six, 0.0), w)
    sixes = list(pool)
    if rows is None:
        # Pokemon on one or two ladder teams barely move the picks: calc the ones on three or more (175 of 282 on the
        # 2026-12-10 corpus, still covering five of six on 587 of 616 teams)
        on = Counter(n for s in sixes for n in s)
        rows, field_rows, base_rows = _rows_for(team, sorted(n for n, c in on.items() if c >= 3), fmt)
    else:
        field_rows = base_rows = None
    have = {r.name for r in rows}
    b = board(team, rows, fmt, field_rows=field_rows, base_rows=base_rows)
    picks, leads_by, versus, megas_by = Counter(), {}, {}, {}
    seen = Counter()
    used, teams = 0.0, 0
    for six in sixes:
        w = pool[six]
        theirs = [n for n in six if n in have]
        if len(theirs) < min_known:
            continue
        likely = {frozenset(t): w for t, w in trios.likely_brought(theirs, fmt, n=20)}
        ranked = best_three(b, theirs, likely)
        if not ranked:
            continue
        trio = frozenset(ranked[0]["trio"])
        picks[trio] += w
        lead = lead_for(b, ranked[0]["trio"], lead_chances(theirs, fmt), ranked[0]["mega"])
        leads_by.setdefault(trio, Counter())[lead] += w
        if ranked[0]["mega"]:
            megas_by.setdefault(trio, Counter())[ranked[0]["mega"]] += w
        versus.setdefault(trio, Counter()).update({t: w for t in set(theirs)})
        seen.update({t: w for t in set(theirs)})
        used += w
        teams += 1
    if not used:
        return None
    order = [p for p, _ in picks.most_common()]

    def entry(trio):
        n = picks[trio]
        mega = (megas_by.get(trio) or Counter()).most_common(1)
        return {"trio": tuple(m for m in b.members if m in trio), "lead": leads_by[trio].most_common(1)[0][0],
                "mega": mega[0][0] if mega else None,
                "share": n / used, "count": n, "versus": _marks(versus[trio], n, seen, used)}
    main = entry(order[0])
    modes = [entry(t) for t in order[1:] if picks[t] / used >= MODE_SHARE][:2]
    cut = {m: sum(c for t, c in picks.items() if m in t) / used for m in b.members}
    return {"n": teams, "main": main, "modes": modes, "cut": cut,
            "answers": _answers(b, main["trio"], fmt, main["mega"])}


def _marks(counts, n, seen, total, k=2):
    """The opposing Pokemon that most set apart the teams a three is picked against: on a good share of them and
    much more often than across all teams."""
    if n < 3:
        return []
    lift = {name: (c / n) / (seen[name] / total) for name, c in counts.items()
            if c >= max(3, 0.25 * n) and seen[name]}
    return [name for name, x in sorted(lift.items(), key=lambda kv: -kv[1]) if x >= 1.3][:k]


def _answers(b, trio, fmt, mega=None, n=12):
    """{beats: [...], struggles: [...]}: the format's most used Pokemon this three answers, and the ones it doesn't."""
    from metamatch.engine.threat_board import top_threats
    top = [name for name, _ in top_threats(fmt, n=n)]
    win = _wl(b, trio, mega)[0]
    covered = set().union(*(win[m] for m in trio))
    return {"beats": [t for t in top if t in covered], "struggles": [t for t in top if t not in covered]}


def _rows_for(team, names, fmt):
    """(rows, {engine key: rows with its field up}, base form rows for stone holders) for `names` on their most
    common sets."""
    from metamatch.engine import preview
    from metamatch.engine.sets import likely_set
    sets = [s for s in (likely_set(n, fmt) for n in names) if s]
    engines = _engines(team, fmt)
    return (preview.preview(team, sets, fmt), field_rows_for(team, sets, fmt, engines),
            base_rows_for(team, sets, fmt, engines))


def applies(fmt):
    return config.bring_count(fmt) == 3
