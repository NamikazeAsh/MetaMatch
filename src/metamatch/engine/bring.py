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
import json
import math
from collections import Counter, namedtuple
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations

from metamatch import config
from metamatch.engine.calc import CalcUnavailable

ANSWER, SECOND, THREAT = 1.0, 0.25, 0.5
# Weights below were judged on the newer half of 1,500 high rated Reg M-C games after tuning on the older half
# (bench/recommender/bring.py --rebuild; docs/research/bring_2026_12_10). Only the lead prior held up:
SWITCH = 0.0             # a member that switches into one of theirs safely: no gain in matching strong players' threes
SETTER_ALONE = 0.25      # penalty for a setter brought without anything that uses it
USER_ALONE = 1.0         # a sweeper brought without the setter it depends on (Chlorophyll without sun): as bad as losing an answer
# The three's own jobs (hazards, removal, a pivot): +1 to 2 points matching strong players' threes, but sides that
# followed the pick won 43% against 47% without it (198 games, within noise), so off until more games settle it
UTIL = {"hazards": 0.0, "removal": 0.0, "pivot": 0.0}
# How often strong players bring each member (trios.strong_bring_rates), against the average of the six: what
# one on one matchups miss, like a Hippowdon or Corviknight brought for its jobs rather than its matchups
PRIOR_W = 0.0            # same story as the jobs: +1 point top 1, 44% against 47% followed the pick, so off
# How often strong players lead with a member when they bring it: lead accuracy 37% to about 42% on unseen games
LEAD_PRIOR_W = 2.0
# A three playing under its weather or terrain leads with the setter: strong players do 46% of the time, and this
# took lead accuracy on those threes from 33% to 42% (the rest is threes with two setters)
SETTER_LEAD = 3.0

# A team engine: its label, setters, the members it powers up most, and its key in synergy.CONDITIONS (weather or
# terrain, whose field the matchups are worked out under when a setter is brought)
Eng = namedtuple("Eng", "label setters users key", defaults=(None,))
MODE_SHARE = 0.10        # a counterpick three is shown when it's the pick against this share of teams
RARE_CUT = 0.10          # a member in the pick against fewer teams than this, and
RARE_CHANCE = 0.25       # brought less often than this, is a slot to rethink


@dataclass
class Board:
    """Win and loss sets per member, and what the team brings to the table, worked out once per team."""
    members: list
    win: dict                 # member -> {their names it beats}
    lose: dict                # member -> {their names that beat it}
    megas: set = field(default_factory=set)
    engines: list = field(default_factory=list)   # [Eng]
    ins: dict = field(default_factory=dict)       # member -> {their names it switches into safely}
    modes: dict = field(default_factory=dict)     # engine key -> (win, lose, ins) with its weather or terrain up
    base: dict = field(default_factory=dict)      # engine key or None -> (win, lose, ins) for stone holders in base form
    roles: dict = field(default_factory=dict)     # member -> {"hazards", "removal", "pivot"}
    prior: dict = field(default_factory=dict)     # member -> {"brought", "lead"} from strong players' games
    fmt: str = "championsranked"
    team: dict = field(default_factory=dict)
    memo: dict = field(default_factory=dict)      # (trio, evolved, their name) -> value, shared across opponents


def _safe(cell):
    """Takes the opponent's strongest hit for under half its HP (the Threat Board's switch in rule)."""
    from metamatch.engine.threat_board import cell_numbers, safe_switch
    ex = getattr(cell, "exchange", None)
    try:
        return bool(ex) and safe_switch(cell_numbers(ex))
    except CalcUnavailable:
        raise   # a passing calc outage: fail the whole section so nothing half done is cached
    except Exception:
        return False


def _win_lose(rows, members):
    win = {m: {r.name for r in rows if r.cells.get(m) and r.cells[m].verdict == "win"} for m in members}
    lose = {m: {r.name for r in rows if r.cells.get(m) and r.cells[m].verdict == "lose"} for m in members}
    ins = {m: {r.name for r in rows if r.cells.get(m) and _safe(r.cells[m])} for m in members}
    return win, lose, ins


def board(team, rows, fmt, engines=None, field_rows=None, base_rows=None, prior=None):
    """A Board from the team (readTeam output) and matchup rows (threat_board / preview rows). `field_rows`:
    {engine key: rows worked out with that weather or terrain up} (field_rows_for). `base_rows`: {engine key or
    None: rows for the stone holders in base form} (base_rows_for), so a three with two of them can play one as its
    Mega and the other in base form."""
    from metamatch.engine import moves as mv
    from metamatch.recommender import holds_mega_stone, is_mega
    members = [p["Pokemon"] for p in team.values()]
    win, lose, ins = _win_lose(rows, members)
    megas = {p["Pokemon"] for p in team.values() if is_mega(p["Pokemon"]) or holds_mega_stone(p.get("Item") or "")}
    if engines is None:
        engines = _engines(team, fmt)
    engines = [e if isinstance(e, Eng) else Eng(*e) for e in engines]
    roles = {}
    for p in team.values():
        names = {m["name"] for m in p.get("Moves", [])}
        roles[p["Pokemon"]] = {"hazards": bool(names & set(mv.HAZARDS)), "removal": bool(names & set(mv.REMOVAL)),
                               "pivot": bool(names & set(mv.PIVOTS))}
    modes = {k: _win_lose(r, members) for k, r in (field_rows or {}).items() if r}
    held = sorted(megas)
    base = {k: _win_lose(r, held) for k, r in (base_rows or {}).items() if r}
    if prior is None:
        prior = _prior(members, fmt)
    return Board(members, win, lose, ins=ins, megas=megas, engines=engines, modes=modes, base=base, roles=roles,
                 team=team, prior=prior, fmt=fmt)


def _prior(members, fmt):
    """{member: {"brought", "lead"}} from strong players' games under the same rules, {} without them."""
    from metamatch.engine import trios
    try:
        rates = trios.strong_bring_rates(fmt)
    except Exception:
        return {}
    return {m: rates[sp] for m in members if (sp := trios._species(m, fmt)) in rates}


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
    holder other than `evolved` plays in base form when its base results are known. Worked out once per three and
    Mega choice (the same for every opponent); callers only read the sets."""
    memo = b.__dict__.setdefault("_wl_memo", {})
    key = (tuple(trio), evolved)
    hit = memo.get(key)
    if hit is None:
        hit = memo[key] = _wl_uncached(b, trio, evolved)
    return hit


def _wl_uncached(b, trio, evolved=None):
    mode = _mode(b, trio)
    win, lose, ins = b.modes[mode] if mode else (b.win, b.lose, b.ins)
    held = [m for m in trio if m in b.megas and m != evolved]
    base = b.base.get(mode) or b.base.get(None)
    if not held or not base:
        return win, lose, ins
    win, lose, ins = dict(win), dict(lose), dict(ins)
    for m in held:
        if m in base[0]:
            win[m], lose[m], ins[m] = base[0][m], base[1][m], base[2][m]
    return win, lose, ins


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
        win, lose, ins = _wl(b, mine, evolved)
        answers = sum(t in win[m] for m in mine)
        beaten = sum(t in lose[m] for m in mine)
        safe = any(t in ins.get(m, ()) for m in mine)
        v = ((ANSWER if answers else 0) + (SECOND if answers >= 2 else 0) + (SWITCH if safe else 0)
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


def _extras(b, trio):
    """What a three brings whoever it faces: its jobs (hazards, removal, a pivot), and how much more often strong
    players bring its members than the rest of the six."""
    s = set(trio)
    util = sum(w for job, w in UTIL.items() if any(b.roles.get(m, {}).get(job) for m in s))
    rates = [b.prior[m]["brought"] for m in b.members if m in b.prior]
    mean = sum(rates) / len(rates) if rates else 0.0
    prior = sum(b.prior[m]["brought"] - mean for m in s if m in b.prior)
    return util + PRIOR_W * prior


def _trios(b):
    """Your 20 trios. With base form results a three can carry two stone holders (one Mega Evolves); without them,
    threes with two are left out unless nothing else is possible."""
    every = list(combinations(b.members, 3))
    if b.base:
        return every
    legal = [t for t in every if len(set(t) & b.megas) <= 1]
    return legal or every


MODEL_PATH = config.JSON_DIR / "bring_model.json"


@lru_cache(maxsize=1)
def model():
    """The learned ranking (scripts/train_bring.py): {features, trees, habits, ...}, or None without the file."""
    try:
        return json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _tree(node, x):
    """One LightGBM tree, as dumped by Booster.dump_model: numerical splits, value <= threshold goes left."""
    while "leaf_value" not in node:
        v = x[node["split_feature"]]
        if v is None or (isinstance(v, float) and math.isnan(v)):
            left = node.get("default_left", True)
        else:
            left = v <= node["threshold"]
        node = node["left_child"] if left else node["right_child"]
    return node["leaf_value"]


def model_score(m, x):
    """The learned score of one feature row: the sum of its trees."""
    return sum(_tree(t["tree_structure"], x) for t in m["trees"])


_FLAT = {}


def _flat(m):
    """A model's trees as numpy arrays (split feature, threshold, children, leaf value), for scoring many rows at
    once: [(feature, threshold, left, right, value, depth)]. Leaves have feature -1. Built once per model."""
    import numpy as np
    hit = _FLAT.get(id(m))
    if hit and hit[0] is m:
        return hit[1]
    out = []
    for t in (m or {}).get("trees", []):
        feat, thr, left, right, val = [], [], [], [], []

        def add(node, depth=0):
            i = len(feat)
            feat.append(-1), thr.append(0.0), left.append(i), right.append(i), val.append(0.0)
            if "leaf_value" in node:
                val[i] = node["leaf_value"]
                return i, depth
            feat[i], thr[i] = node["split_feature"], node["threshold"]
            left[i], dl = add(node["left_child"], depth + 1)
            right[i], dr = add(node["right_child"], depth + 1)
            return i, max(dl, dr)
        _, depth = add(t["tree_structure"])
        out.append((np.array(feat), np.array(thr), np.array(left), np.array(right), np.array(val), depth))
    _FLAT[id(m)] = (m, out)
    return out


def model_scores(rows, m=None):
    """Learned scores for many feature rows at once (numpy), the same as model_score row by row."""
    import numpy as np
    m = m or model()
    X = np.asarray(rows, float)
    total = np.zeros(len(X))
    if not len(X):
        return total
    idx = np.arange(len(X))
    for feat, thr, left, right, val, depth in _flat(m):
        node = np.zeros(len(X), int)
        for _ in range(depth):
            f = feat[node]
            leaf = f < 0
            go_left = X[idx, np.where(leaf, 0, f)] <= thr[node]
            node = np.where(leaf, node, np.where(go_left, left[node], right[node]))
        total += val[node]
    return total


def _trio_cost(b, trio):
    """The penalty minus the extras for a three: the same against every opponent, so worked out once."""
    memo = b.__dict__.setdefault("_cost_memo", {})
    if trio not in memo:
        memo[trio] = _penalty(b, trio) - _extras(b, trio)
    return memo[trio]


def best_three(b, theirs, likely=None, hand=False):
    """[{trio, worst, expected, wins, score}] best first, against the names in `theirs`. `likely`: {frozenset(their
    trio): weight}; without it every trio of theirs counts the same. With a learned model (bring_model.json) the
    threes are ranked by it, trained on what strong players bring (bench/recommender, scripts/train_bring.py);
    `hand` or no model ranks them by the hand score, worst case plus expected value."""
    theirs = [t for t in theirs if t]
    if len(b.members) < 3 or len(theirs) < 3:
        return []
    import numpy as np
    their_trios = list(combinations(theirs, 3))
    weights = likely or {frozenset(t): 1 / len(their_trios) for t in their_trios}
    # Their threes as rows over their six (1 where the Pokemon is in it), and each one's weight; a weighted three of
    # Pokemon outside their six (never the case for likely_brought) still counts in the Mega choice below
    col = {t: i for i, t in enumerate(dict.fromkeys(theirs))}
    their_keys = [frozenset(t) for t in their_trios]
    inc = np.zeros((len(their_trios), len(col)))
    for i, t in enumerate(their_trios):
        for x in t:
            inc[i, col[x]] += 1
    w_of = np.array([weights.get(k, 0.0) for k in their_keys])
    others = [(k, w) for k, w in weights.items() if k not in set(their_keys)]
    seen = set(their_keys)
    if len(seen) < len(their_keys):   # a name twice in their six: count each distinct three's weight once
        w_of = np.array([weights.get(k, 0.0) if their_keys.index(k) == i else 0.0 for i, k in enumerate(their_keys)])
    out = []
    names = list(col)
    for trio in _trios(b):
        pen = _trio_cost(b, trio)
        mine = tuple(trio)
        evos = _evolutions(b, trio)
        # Value of each Mega choice against each of their six, then against each of their threes
        unit = np.array([[_unit(b, mine, e, x) for x in names] for e in evos])
        per_three = unit @ inc.T                      # (Mega choice, their three)
        best = per_three.max(axis=0)                  # the better Mega choice against each three
        worst = float(best.min()) - pen
        expected = float(best @ w_of) - pen
        # The Mega to evolve: the choice worth most against what they're likely to bring
        if evos != [None]:
            pull = per_three @ w_of + np.array([sum(w * sum(_unit(b, mine, e, x) for x in k) for k, w in others)
                                                for e in evos])
            mega = evos[int(np.argmax(pull))]
        else:
            mega = next((m for m in trio if m in b.megas), None)
        win = _wl(b, trio, mega)[0]
        out.append({"trio": trio, "worst": worst, "expected": expected, "mega": mega,
                    "wins": sum(len(win[m] & set(theirs)) for m in trio)})
    # Worst case and expected value count together: ranking by the worst case alone let one rare matchup (the only
    # answer to their Primarina) outweigh a three twice as strong on average
    out.sort(key=lambda x: (round(x["worst"] + x["expected"], 6), round(x["worst"], 6), x["wins"]), reverse=True)
    for x in out:
        x["score"] = x["worst"] + x["expected"]
    m = None if hand else model()
    if m and out:
        from metamatch.engine.bring_features import trio_features
        threes, rows = trio_features(b, theirs, likely, m["habits"], b.fmt, ranked=out)
        for x, score in zip(out, model_scores(rows, m)):
            x["score"] = float(score)
        out.sort(key=lambda x: (x["score"], x["worst"] + x["expected"]), reverse=True)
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
    win, lose, _ = _wl(b, trio, mega)
    # A three playing under its weather or terrain leads with the setter, so the field is up from turn 1
    mode = _mode(b, trio)
    setters = set().union(*(e.setters for e in b.engines if e.key == mode)) if mode else set()

    def score(m):
        hit = sum(p * ((t in win[m]) - 0.5 * (t in lose[m])) for t, p in leads.items())
        return (hit + 0.15 * b.roles[m]["hazards"] + 0.1 * b.roles[m]["pivot"] + SETTER_LEAD * (m in setters)
                + LEAD_PRIOR_W * (b.prior.get(m) or {}).get("lead", 0.0))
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
    chance, instead = Counter(), {}
    seen = Counter()
    used, teams = 0.0, 0
    batch = []
    for six in sixes:
        w = pool[six]
        theirs = [n for n in six if n in have]
        if len(theirs) < min_known:
            continue
        likely = {frozenset(t): w for t, w in trios.likely_brought(theirs, fmt, n=20)}
        ranked = best_three(b, theirs, likely, hand=True)
        if not ranked:
            continue
        batch.append((six, w, theirs, likely, ranked))
    # The learned ranking scores every three against every opponent in one go
    m = model()
    if m and batch:
        from metamatch.engine.bring_features import trio_features
        feats = [trio_features(b, theirs, likely, m["habits"], fmt, ranked=ranked)[1]
                 for _, _, theirs, likely, ranked in batch]
        scores = model_scores([row for f in feats for row in f], m)
        at = 0
        for (_, _, _, _, ranked), f in zip(batch, feats):
            for x, sc in zip(ranked, scores[at:at + len(f)]):
                x["score"] = float(sc)
            at += len(f)
            ranked.sort(key=lambda x: (x["score"], x["worst"] + x["expected"]), reverse=True)
    for six, w, theirs, likely, ranked in batch:
        trio = frozenset(ranked[0]["trio"])
        picks[trio] += w
        lead = lead_for(b, ranked[0]["trio"], lead_chances(theirs, fmt), ranked[0]["mega"])
        leads_by.setdefault(trio, Counter())[lead] += w
        if ranked[0]["mega"]:
            megas_by.setdefault(trio, Counter())[ranked[0]["mega"]] += w
        versus.setdefault(trio, Counter()).update({t: w for t in set(theirs)})
        seen.update({t: w for t in set(theirs)})
        # How likely each member is brought: the scores of all its threes as a softmax, not just the top one
        top = max(x["score"] for x in ranked)
        weights = [math.exp(x["score"] - top) for x in ranked]
        total = sum(weights) or 1
        for x, wt in zip(ranked, weights):
            for m in x["trio"]:
                chance[m] += w * wt / total
        # Who takes a member's slot when it's left out: what the best three runs that its own best three doesn't
        for m in b.members:
            if m in trio:
                continue
            own = next((set(x["trio"]) for x in ranked if m in x["trio"]), None)
            if own:
                instead.setdefault(m, Counter()).update({o: w for o in trio - own})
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
    members = {m: {"chance": chance[m] / used,
                   "instead": (instead.get(m) or Counter()).most_common(1)[0][0] if instead.get(m) else None,
                   "beats": [t for t in _top_names(fmt) if t in b.win[m]]} for m in b.members}
    # How often each stone holder is the one to Mega Evolve, over every pick (the Mega slot advisor reads it)
    megas = Counter()
    for c in megas_by.values():
        megas.update(c)
    return {"n": teams, "main": main, "modes": modes, "cut": cut, "members": members,
            "megas": {m: c / used for m, c in megas.items()},
            "answers": _answers(b, main["trio"], fmt, main["mega"])}


def _top_names(fmt, n=12):
    from metamatch.engine.threat_board import top_threats
    return [name for name, _ in top_threats(fmt, n=n)]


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
