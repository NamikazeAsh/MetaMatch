"""
Build a team from a few names: read the names out of free text ("gholdengo, great tusk, kingambit"), then fill
the open slots one at a time with what real teams around them run.

Fill methods (bench/recommender/fill.py compares them on held out ladder teams):
  * popularity: the format's most used Pokemon not already taken
  * pairing: Quick Match's partner ranking for the team so far (completer.core_partners)
  * blend: those partners reordered by the closest real ladder teams (team_neighbors.reorder), what Quick Match shows
  * nearest: the rest of the closest real team that runs every named member, then blend for any gap
Every method keeps Species Clause and one Mega, and refills after each pick, so later slots see earlier ones.
"""
import re
from functools import lru_cache

from metamatch import config
from metamatch.auditor import load_all_ratings, load_chaos_data
from metamatch.engine import team_neighbors as tn
from metamatch.engine.completer import core_partners
from metamatch.engine.names import find_pokemon
from metamatch.recommender import holds_mega_stone, is_mega

TEAM_SIZE = 6
METHODS = ("popularity", "pairing", "blend", "nearest")
# Best slot recall in every format on held out ladder teams (bench/recommender/fill.py, 2026 11 28): OU 0.185 against
# 0.108 for popularity, Champions OU 0.164 against 0.139, National Dex 0.099 against 0.069 (p 0.0002 each), and its
# filled teams leave no more top threats unanswered than the real teams did
BEST = "blend"
PASTE_RE = re.compile(r"^\s*-\s+\S|Ability:|EVs:|@", re.M)


MIN_STYLE_TEAMS = 15   # fewer real teams of a style than this, and its neighbour search is too thin to trust


def looks_like_request(text):
    """True for a few names or a style ("rain team with pelipper") rather than a Showdown paste, a pokepast.es link or
    a MetaMatch share link."""
    from metamatch import share
    from metamatch.engine.team_style import style_of
    from metamatch.utils import is_pokepaste_url
    text = (text or "").strip()
    if not text or is_pokepaste_url(text) or share.code_in(text) or PASTE_RE.search(text):
        return False
    return bool(find_pokemon(text)) or style_of(text) is not None


def parse_request(text, format_id):
    """(names, unknown, style) for a request typed on Home."""
    from metamatch.engine.team_style import style_of
    names, unknown = parse_names(text, format_id)
    return names, unknown, style_of(text)


def species(name, format_id):
    """The species a Pokemon counts as under Species Clause: Sceptile-Mega and Rotom-Heat count as Sceptile and Rotom."""
    from metamatch.engine.dex import dex_for_format
    dex = dex_for_format(format_id)
    s = dex.species(name) if dex else None
    return (s.get("baseSpecies") or s["name"]) if s else name.split("-")[0]


def _stats_stamp(format_id):
    """When the format's stats files last changed, so the caches below refresh after a monthly update."""
    from metamatch.auditor import all_ratings_path
    paths = [config.STATS_DIR / (config.format_info(format_id)["stats"] + ".json"), all_ratings_path(format_id)]
    return tuple(p.stat().st_mtime if p.exists() else 0 for p in paths)


def _known(format_id):
    """{name: usage} for every Pokemon with a set on record in the format, rare picks included. Cached per stats
    file version; callers read it, never change it."""
    return _known_cached(format_id, _stats_stamp(format_id))


@lru_cache(maxsize=16)
def _known_cached(format_id, stamp):
    data = load_chaos_data(format_id) or {}
    rare = load_all_ratings(format_id)
    return {n: e.get("usage", 0) for n, e in {**rare, **data}.items()}


@lru_cache(maxsize=16)
def _forme_index(format_id, stamp):
    """{species: its most used listed forme} for _as_listed, built once per stats version."""
    known = _known_cached(format_id, stamp)
    index = {}
    for n, u in known.items():
        sp = species(n, format_id)
        if sp not in index or u > known[index[sp]]:
            index[sp] = n
    return index


def _as_listed(name, format_id, known):
    """The name as the format's stats list it: as is, or its most used forme when only that is listed
    (Charizard in National Dex is Charizard-Mega-Y). None when the format has no record of it."""
    if name in known:
        return name
    stamp = _stats_stamp(format_id)
    if known is _known_cached(format_id, stamp):
        return _forme_index(format_id, stamp).get(species(name, format_id))
    base = species(name, format_id)
    formes = [n for n in known if species(n, format_id) == base]
    return max(formes, key=known.get) if formes else None


def parse_names(text, format_id):
    """(names, unknown): the Pokemon named in `text` as the format lists them, one per species, one Mega, at most
    six; `unknown` are the ones the format has no record of."""
    known = _known(format_id)
    names, unknown = [], []
    for raw in find_pokemon(text):
        name = _as_listed(raw, format_id, known)
        if not name:
            unknown.append(raw)
        elif len(names) < TEAM_SIZE and _allowed(name, names, format_id, megas=TEAM_SIZE):
            names.append(name)
    return names, unknown


def _allowed(name, team, format_id, megas=1):
    """Species Clause, and at most `megas` Megas: fills add one, while a team someone names keeps every stone they
    picked (several can be registered; only one Mega Evolves per battle)."""
    if name in team or species(name, format_id) in {species(t, format_id) for t in team}:
        return False
    return not (_mega(name, format_id) and sum(_mega(t, format_id) for t in team) >= megas)


@lru_cache(maxsize=8192)
def _mega(name, format_id):
    """A Mega by name, or one whose usual set holds a stone (Greninja-Bond on Greninjite in Champions)."""
    if is_mega(name):
        return True
    from metamatch.engine.sets import likely_set
    s = likely_set(name, format_id)
    return bool(s and holds_mega_stone(s.get("item") or ""))


def _popular(format_id):
    """The format's Pokemon, most used first, the rarely used ones from the all ratings stats last."""
    data = load_chaos_data(format_id) or {}
    rare = {n: e for n, e in load_all_ratings(format_id).items() if n not in data}
    by_usage = lambda d: [n for n, _ in sorted(d.items(), key=lambda kv: -kv[1].get("usage", 0))]
    return by_usage(data) + by_usage(rare)


def _ranked(team, format_id, method):
    """Candidates for the next slot, best first."""
    if method == "popularity":
        return _popular(format_id)
    partners = core_partners(team, format_id, n=40, min_usage=0.005)
    if method == "pairing":
        return [p["name"] for p in partners]
    return [p["name"] for p in tn.reorder(team, format_id, partners)]


def _nearest(core, format_id, known):
    """The rest of the closest real ladder team that runs every named member, as the format lists them."""
    near = tn.neighbors(core, format_id, k=1, min_shared=len({tn.base(n) for n in core}))
    if not near:
        return []
    return [n for n in (_as_listed(x, format_id, known) for x in near[0]["extra"]) if n]


def _rrf(*rankings, k=10):
    score = {}
    for ranking in rankings:
        for rank, name in enumerate(ranking):
            score[name] = score.get(name, 0) + 1 / (k + rank + 1)
    return sorted(score, key=score.get, reverse=True)


def _style_ranked(team, format_id, style):
    """Candidates for a style, best first: the blend ranking reordered by the closest real teams of that style,
    fused with how often the style's real teams run each Pokemon, then the rest of the format by usage."""
    from metamatch.engine import team_style
    keys = team_style.style_teams(style, format_id)
    keys = keys if len(keys) >= MIN_STYLE_TEAMS else None
    partners = core_partners(team, format_id, n=40, min_usage=0.005) if team else []
    blend = [p["name"] for p in tn.reorder(team, format_id, partners, keys=keys)] if partners else []
    roster = [n for n, _ in team_style.roster(style, format_id)] if keys else []
    return list(dict.fromkeys(_rrf(blend, roster) + _popular(format_id)))


def _style_pick(team, format_id, style, ok):
    """The next member for a style: while a required piece is missing (the setter, then its users, then role
    counts), the best candidate that supplies it; after that, the best candidate overall. Nothing that clashes with
    the style (a rival weather setter, a fast Pokemon on Trick Room) unless nothing else is left."""
    from metamatch.engine import team_style
    ranked = _style_ranked(team, format_id, style)
    clean = lambda n: not team_style.clash(n, style, format_id)
    for req in team_style.unmet(team, style, format_id):
        supplies = lambda n: ok(n) and team_style.meets(n, format_id, req)
        pick = next((n for n in ranked if supplies(n) and clean(n)), None) or next(filter(supplies, ranked), None)
        if pick:
            return pick
    return next((n for n in ranked if ok(n) and clean(n)), None) or next(filter(ok, ranked), None)


def style_partners(team, format_id, style, n=16):
    """Quick Match's partner cards for a style: what supplies a missing piece first (rain users while the team has
    too few), then the best of the rest, Species Clause and one Mega kept."""
    from metamatch.engine import team_style
    ranked = [x for x in _style_ranked(team, format_id, style)
              if _allowed(x, team, format_id) and not team_style.clash(x, style, format_id)]
    needs = team_style.unmet(team, style, format_id)
    first = [x for x in ranked if any(team_style.meets(x, format_id, r) for r in needs)][:n // 2] if needs else []
    return list(dict.fromkeys(first + ranked))[:n]


def fill(core, format_id, method=BEST, has_set=None, style=None):
    """(six names, filled names): `core` kept in order, the open slots filled by `method`. `has_set(name)` can veto
    a pick (the app passes one so every member gets a set); fewer than six only when nothing is left to add.
    `style` (a team_style key) fills toward that style instead: its missing pieces first, then glue."""
    team = list(dict.fromkeys(core))[:TEAM_SIZE]
    known = _known(format_id)
    ok = lambda n: _allowed(n, team, format_id) and (has_set is None or has_set(n))
    if style:
        while len(team) < TEAM_SIZE:
            pick = _style_pick(team, format_id, style, ok)
            if not pick:
                break
            team.append(pick)
        return team, [n for n in team if n not in core]
    if method == "nearest" and team:
        for name in _nearest(team, format_id, known):
            if len(team) < TEAM_SIZE and ok(name):
                team.append(name)
        method = "blend"
    while len(team) < TEAM_SIZE:
        ranked = _ranked(team, format_id, method) if team else []
        pick = next((n for n in ranked if ok(n)), None) or next((n for n in _popular(format_id) if ok(n)), None)
        if not pick:
            break
        team.append(pick)
    return team, [n for n in team if n not in core]
