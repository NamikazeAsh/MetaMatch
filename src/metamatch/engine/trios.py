"""
Popular trios for bring 3 of 6 singles (Champions Ranked): which three Pokemon players bring together.

No source publishes brought trios, so two are combined, each said for what it is:
  * cores from the game's own data: each Pokemon's ten most common teammates, in order, from its ranked Battle Data.
    A trio is a core when every pair in it is linked on those lists (Primarina is Garchomp's #1 teammate, and so on)
  * trios counted from Showdown replays under the same rules (Battle Stadium Singles): the three each player sent
    out, from games where all three came in (scripts/fetch_ladder_teams.py records them as `brought`)
popular_trios fuses the two rankings; likely_brought ranks the 20 trios inside an opponent's six.
"""
import math
from collections import Counter
from functools import lru_cache
from itertools import combinations

TOP_TEAMMATES = 10


@lru_cache(maxsize=8192)
def _species(name, fmt):
    from metamatch.engine.team_fill import species
    return species(name, fmt)


@lru_cache(maxsize=8)
def _lists(fmt):
    """({species: the name the format lists it under, its most used entry}, {species: its teammates in order})."""
    from metamatch.auditor import load_chaos_data
    data = load_chaos_data(fmt) or {}
    shown = {}
    for name, e in data.items():
        sp = _species(name, fmt)
        if sp not in shown or e.get("usage", 0) > data[shown[sp]].get("usage", 0):
            shown[sp] = name
    lists = {}
    for sp, name in shown.items():
        mates = [_species(m, fmt) for m in (data[name].get("Teammates") or {})]
        lists[sp] = list(dict.fromkeys(m for m in mates if m != sp))[:TOP_TEAMMATES]
    return shown, lists


def _link(a, b, lists, ranks):
    """How strongly two species are linked on the game's teammate lists, and the evidence line. Like a lift: being a
    Pokemon's #2 teammate says more for the #9 Pokemon on the ladder than for the #1, which tops everyone's list.
    It's the stronger direction of (the mate's ladder rank / its place on the list), 0 if neither lists the other."""
    best = (0.0, None)
    for x, y in ((a, b), (b, a)):
        mates = lists.get(x) or []
        if y in mates:
            pos = mates.index(y) + 1
            value = ranks.get(y, len(ranks)) / pos
            if value > best[0]:
                best = (value, (y, x, pos))
    return best


def core_strength(trio, lists, ranks):
    """(score, evidence) for three species: the weakest link times the mean of the three, so one strong pair can't
    carry an unrelated third. 0 when any pair is unlinked."""
    links = [_link(a, b, lists, ranks) for a, b in combinations(trio, 2)]
    weights = [w for w, _ in links]
    if min(weights) == 0:
        return 0.0, []
    return min(weights) * sum(weights) / 3, [e for _, e in links]


@lru_cache(maxsize=8)
def _ranks(fmt):
    """{species: the game's ladder rank}."""
    from metamatch.auditor import load_chaos_data
    data = load_chaos_data(fmt) or {}
    out = {}
    for name, e in data.items():
        sp = _species(name, fmt)
        if e.get("rank") and (sp not in out or e["rank"] < out[sp]):
            out[sp] = e["rank"]
    return out


@lru_cache(maxsize=8)
def ingame_cores(fmt, n=30):
    """[{trio (names as listed), score, evidence: [(mate, of, position)]}], strongest first. Only for a format
    from the game's own data, whose teammate lists keep the game's order (Smogon's are counts, in no order)."""
    from metamatch import config
    if config.source(fmt) != "ingame":
        return []
    shown, lists = _lists(fmt)
    ranks = _ranks(fmt)
    seen, out = set(), []
    for a, mates in lists.items():
        for b, c in combinations(mates, 2):
            key = frozenset((a, b, c))
            if len(key) < 3 or key in seen:
                continue
            seen.add(key)
            affinity, evidence = core_strength(tuple(key), lists, ranks)
            if affinity:
                # A popular core: how tight it is on the lists, and how common its members are on the ladder
                popularity = math.prod(_usage(shown.get(x, x), fmt) for x in key) ** (1 / 3)
                out.append({"species": key, "score": math.log1p(affinity) * popularity, "affinity": affinity,
                            "evidence": evidence})
    out.sort(key=lambda r: -r["score"])
    for r in out:
        r["trio"] = tuple(sorted((shown.get(s, s) for s in r["species"]), key=lambda x: -_usage(x, fmt)))
    return out[:n]


@lru_cache(maxsize=8192)
def _usage(name, fmt):
    from metamatch.auditor import load_chaos_data
    return ((load_chaos_data(fmt) or {}).get(name) or {}).get("usage", 0)


PREV_WEIGHT = 0.5   # a game from the previous regulation counts half as much as one from the current


def _corpus_rows(fmt):
    """The format's Showdown replay sides (ladder_teams.json), [] without any."""
    from metamatch.engine import team_neighbors as tn
    return (tn._corpus_file().get("formats") or {}).get(fmt) or []


@lru_cache(maxsize=8)
def _prev_rows(fmt):
    """The previous regulation's sides whose six are all in the current ranked data (so still legal now)."""
    from metamatch.engine import team_fill
    known = team_fill._known(fmt)
    return tuple(r for r in _corpus_rows(fmt + "_prev")
                 if all(team_fill._as_listed(n, fmt, known) for n in r.get("team") or []))


def weighted_rows(fmt):
    """[(side, weight)]: the current regulation's at 1, the previous regulation's still legal ones at PREV_WEIGHT."""
    return [(r, 1.0) for r in _corpus_rows(fmt)] + [(r, PREV_WEIGHT) for r in _prev_rows(fmt)]


@lru_cache(maxsize=8)
def replay_trios(fmt):
    """(Counter {species trio: weighted games}, {species trio: Counter of leads}) from Showdown replays under the same
    rules, counting only games where all three came in; previous regulation games count PREV_WEIGHT. Empty without
    replays."""
    trios, leads = Counter(), {}
    for r, w in weighted_rows(fmt):
        brought = r.get("brought") or []
        if len(brought) != 3:
            continue
        key = frozenset(_species(n, fmt) for n in brought)
        if len(key) != 3:
            continue
        trios[key] += w
        if r.get("lead"):
            leads.setdefault(key, Counter())[_species(r["lead"], fmt)] += w
    return trios, leads


@lru_cache(maxsize=8)
def replay_games(fmt):
    """Counter {species trio: games brought together}, whole games from both regulations, for display."""
    games = Counter()
    for r, _ in weighted_rows(fmt):
        brought = r.get("brought") or []
        key = frozenset(_species(n, fmt) for n in brought)
        if len(brought) == 3 and len(key) == 3:
            games[key] += 1
    return games


@lru_cache(maxsize=8)
def bring_rates(fmt, min_teams=20):
    """{species: {"teams", "brought", "lead"}} from Showdown replays under the same rules: of the games where a side
    brought three and had this Pokemon in its six, the share that brought it and the share that led with it
    (previous regulation games weigh PREV_WEIGHT). "teams" counts whole sides. Only Pokemon on at least `min_teams`
    such sides; no public source gives these for the game's own ladder."""
    on, brought, led, sides = Counter(), Counter(), Counter(), Counter()
    for r, w in weighted_rows(fmt):
        picked = r.get("brought") or []
        if len(picked) != 3:
            continue
        picked = {_species(n, fmt) for n in picked}
        for name in {_species(n, fmt) for n in r.get("team") or []}:
            on[name] += w
            sides[name] += 1
            brought[name] += w * (name in picked)
        if r.get("lead"):
            led[_species(r["lead"], fmt)] += w
    return {name: {"teams": sides[name], "brought": brought[name] / on[name], "lead": led[name] / on[name]}
            for name in on if sides[name] >= min_teams}


STRONG_RATING = 1200   # strong players' habits come from games rated this high


@lru_cache(maxsize=8)
def strong_bring_rates(fmt, min_rating=STRONG_RATING, min_teams=15):
    """{species: {"brought", "lead"}} from games rated `min_rating` or more (previous regulation at PREV_WEIGHT): the
    share of sides with it in their six that brought it, and the share of the sides that brought it that led with
    it. Only Pokemon on at least `min_teams` such sides."""
    on, brought, led, sides = Counter(), Counter(), Counter(), Counter()
    for r, w in weighted_rows(fmt):
        picked = r.get("brought") or []
        if len(picked) != 3 or (r.get("rating") or 0) < min_rating:
            continue
        picked = {_species(n, fmt) for n in picked}
        lead = _species(r["lead"], fmt) if r.get("lead") else None
        for name in {_species(n, fmt) for n in r.get("team") or []}:
            on[name] += w
            sides[name] += 1
            if name in picked:
                brought[name] += w
                led[name] += w * (name == lead)
    return {name: {"brought": brought[name] / on[name], "lead": led[name] / brought[name] if brought[name] else 0.0}
            for name in on if sides[name] >= min_teams}


def popular_trios(fmt, n=12):
    """[{trio, core_rank, evidence, games, lead}], the game's cores and the replay counts fused by reciprocal rank;
    the in-game cores alone when there are no replays."""
    from metamatch import config
    if config.source(fmt) != "ingame":
        return []
    shown, _ = _lists(fmt)
    cores = ingame_cores(fmt, n=60)
    counts, leads = replay_trios(fmt)
    by_core = {c["species"]: i for i, c in enumerate(cores)}
    by_games = {t: i for i, (t, c) in enumerate(counts.most_common()) if c >= 2}
    score = Counter()
    for ranking in (by_core, by_games):
        for key, rank in ranking.items():
            score[key] += 1 / (10 + rank + 1)
    out = []
    for key, _ in score.most_common(n):
        core = cores[by_core[key]] if key in by_core else None
        lead = leads.get(key, Counter()).most_common(1)
        out.append({
            "trio": tuple(sorted((shown.get(s, s) for s in key), key=lambda x: -_usage(x, fmt))),
            "core_rank": by_core[key] + 1 if key in by_core else None,
            "evidence": [(shown.get(m, m), shown.get(of, of), pos) for m, of, pos in (core["evidence"] if core else [])],
            "games": replay_games(fmt).get(key) or None,
            "lead": shown.get(lead[0][0], lead[0][0]) if lead else None,
        })
    return out


def likely_brought(six, fmt, n=3):
    """[(trio, weight)] for the opponent's most likely three out of the six seen at team preview, weights summing to
    1 over all 20: how strong a core each trio is in the game's data, how often replays show it brought, and how
    popular its members are."""
    _, lists = _lists(fmt)
    ranks = _ranks(fmt)
    counts, _ = replay_trios(fmt)
    names = list(dict.fromkeys(six))[:6]
    if len(names) < 3:
        return []
    scored = []
    for trio in combinations(names, 3):
        key = frozenset(_species(x, fmt) for x in trio)
        affinity, _ = core_strength(tuple(key), lists, ranks)
        popularity = (math.prod(max(_usage(x, fmt), 1e-4) for x in trio)) ** (1 / 3)
        scored.append((trio, (1 + math.log1p(affinity)) * (1 + counts.get(key, 0)) * popularity))
    total = sum(s for _, s in scored) or 1
    scored.sort(key=lambda x: -x[1])
    return [(trio, s / total) for trio, s in scored[:n]]


def clear_caches():
    for f in (_lists, _ranks, ingame_cores, replay_trios, replay_games, bring_rates, strong_bring_rates, _prev_rows,
              _species, _usage):
        f.cache_clear()
