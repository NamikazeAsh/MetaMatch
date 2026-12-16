"""
Sets for the battle simulator (engine/simulate.py): your team as pasted, and draws of the opponent's sets from ladder
usage, since team preview only shows their six names.

Each draw picks a forme by usage (Charizard as Mega Y or Mega X, Garchomp plain or Mega Z), then an item, the
ability, a spread and four moves from that forme's shares, under the same rules as sets.likely_set (a Choice item
keeps only attacks, Trick and Switcheroo; Assault Vest keeps no status move). The shares are separate lists, so the
moves follow the spread drawn: with an Atk spread, special attacks are OFF_STYLE times as likely, and the other way. A Mega forme plays as its base Pokemon holding the stone,
with the base Pokemon's own ability, so it Mega Evolves in battle. Item Clause: no two of their six share an item.

A sim set: {"species", "item", "ability", "nature", "evs": {hp..spe stat points}, "moves": [names], "share"}.
"""
import random

from metamatch import config
from metamatch.engine.dex import dex_for_format, to_id
from metamatch.engine.sets import CHOICE_ITEMS, CHOICE_STATUS_OK, _parse_spread, chaos_entry, common_sets

STATS = ("hp", "atk", "def", "spa", "spd", "spe")
LABELS = {"HP": "hp", "Atk": "atk", "Def": "def", "SpA": "spa", "SpD": "spd", "Spe": "spe"}
MIN_FORME_SHARE = 0.05
MIN_SHARE = 0.5          # percent: an item, move or spread used by fewer is never drawn
OFF_STYLE = 0.15         # weight of an attack whose category the spread doesn't invest in


def from_member(p, format_id):
    """A sim set from a parsed team member (team.readTeam): played exactly as written."""
    champions = config.format_game(format_id) == "champions"
    spread = (p.get("SP") if champions else p.get("EVs")) or {}
    return {"species": p["Pokemon"], "item": p.get("Item") or "", "ability": p.get("Ability") or "",
            "nature": p.get("Nature") or "Serious",
            "evs": {LABELS[k]: int(v) for k, v in spread.items() if k in LABELS},
            "moves": [m["name"] for m in p.get("Moves", [])][:4], "share": 1.0}


def from_stated(s, format_id):
    """A sim set from a pasted opponent set (preview._set_from_member shape)."""
    dex = dex_for_format(format_id)
    species, ability = _base(s["name"], s.get("ability"), dex)
    return {"species": species, "item": s.get("item") or "", "ability": ability or "", "nature": s.get("nature") or "Serious",
            "evs": dict(s.get("evs") or {}), "moves": [m for m, _ in s.get("moves", [])][:4], "share": 1.0}


def _base(name, ability, dex):
    """(species to put in the team, its ability): a Mega forme plays as its base Pokemon with the base ability."""
    sp = (dex.species(name) if dex else None) or {}
    if "-Mega" in name and sp.get("baseSpecies"):
        base = dex.species(sp["baseSpecies"]) or {}
        return sp["baseSpecies"], (base.get("abilities") or [ability])[0]
    return name, ability


def _shares(counts):
    """[(key, share)] from a usage field, rarer than MIN_SHARE percent left out."""
    total = sum(counts.values()) or 1
    out = [(k, v / total) for k, v in counts.items() if v / total * 100 >= MIN_SHARE and k not in ("", "nothing")]
    return out or [(k, v / total) for k, v in counts.items()][:1]


def _draw(pairs, rng, exclude=()):
    pairs = [(k, w) for k, w in pairs if k not in exclude]
    if not pairs:
        return None
    total = sum(w for _, w in pairs)
    r = rng.random() * total
    for k, w in pairs:
        r -= w
        if r <= 0:
            return k
    return pairs[-1][0]


def _formes(name, format_id, dex, exact=False):
    """[(forme, share)] for the ways a species is run (plain and Megas), or [(name, 1)]. `exact`: a forme seen in
    battle (a replay's Scizor-Mega) is that forme."""
    sp = (dex.species(name) if dex else None) or {}
    if exact and chaos_entry(name, format_id)[1]:
        return [(name, 1.0)]
    base = sp.get("baseSpecies") if "-Mega" in name else name
    found = common_sets(base or name, format_id, n=4, min_share=MIN_FORME_SHARE)
    if not found:
        return [(name, 1.0)]
    total = sum(s for _, s, _ in found)
    return [(f, s / total) for f, s, _ in found]


def _category(move, dex):
    m = dex.move(move) or {}
    return m.get("category")


def draw_set(name, format_id, rng, taken_items=(), exact=False):
    """One draw of `name`'s set from ladder usage, avoiding items in `taken_items` when it can. None without data.
    `exact`: keep the forme as named instead of mixing in the species' other ways of being run."""
    dex = dex_for_format(format_id)
    if not dex:
        return None
    forme = _draw(_formes(name, format_id, dex, exact), rng)
    key, entry = chaos_entry(forme, format_id)
    if not entry:
        return None
    items = _shares(entry.get("Items") or {})
    mega = "-Mega" in key
    # A Mega entry always holds its stone; otherwise the item follows usage, skipping one a teammate already holds
    item_id = items[0][0] if mega else (_draw(items, rng, exclude={to_id(i) for i in taken_items}) or _draw(items, rng))
    item = (dex.item_name(item_id) or item_id) if item_id else ""
    ability_id = _draw(_shares(entry.get("Abilities") or {}), rng)
    ability = (dex.ability_name(ability_id) or ability_id) if ability_id else ""
    allowed_status = CHOICE_STATUS_OK if to_id(item) in CHOICE_ITEMS else set() if to_id(item) == "assaultvest" else None
    nature, evs = _spread(entry, rng)
    style = "Physical" if evs.get("atk", 0) > evs.get("spa", 0) else "Special" if evs.get("spa", 0) > evs.get("atk", 0) else None
    off = {"Physical": "Special", "Special": "Physical"}.get(style)
    pool = []
    for mv, w in _shares(entry.get("Moves") or {}):
        display = dex.move_name(mv)
        if not display:
            continue
        cat = _category(display, dex)
        if allowed_status is not None and cat == "Status" and to_id(display) not in allowed_status:
            continue
        pool.append((display, w * (OFF_STYLE if cat == off else 1.0)))
    moves = []
    while len(moves) < 4:
        mv = _draw(pool, rng, exclude=set(moves))
        if mv is None:
            break
        moves.append(mv)
    species, ability = _base(key, ability, dex)
    return {"species": species, "item": item, "ability": ability or "", "nature": nature, "evs": evs, "moves": moves,
            "forme": key, "share": 1.0}


def _spread(entry, rng):
    """(nature, stat points) drawn from usage."""
    spreads = []
    for raw, w in _shares(entry.get("Spreads") or {}):
        try:
            spreads.append((_parse_spread(raw), w))
        except (ValueError, IndexError):
            continue
    if not spreads:
        return "Serious", {s: 0 for s in STATS}
    i = _draw([(i, w) for i, (_, w) in enumerate(spreads)], rng)
    nature, evs = spreads[i][0]
    return nature, dict(evs)


def opponent_variants(sets, format_id, k=8, seed=0, exact=False):
    """[[sim set] x k] per opposing member, drawn once and shared by every matchup (common random numbers). A set
    from a paste plays as written in every variant; a name gets k draws from usage, with Item Clause across the six
    kept for each variant index."""
    rng = random.Random(seed)
    out = [[] for _ in sets]
    for v in range(k):
        taken = []
        for i, s in enumerate(sets):
            if s.get("stated"):
                drawn = from_stated(s, format_id)
            else:
                drawn = draw_set(s["name"], format_id, rng, taken_items=taken, exact=exact) or from_stated(s, format_id)
            taken.append(drawn["item"])
            out[i].append(drawn)
    for variants in out:
        for d in variants:
            d["share"] = 1.0 / len(variants)
    return out


def my_variants(team, format_id):
    """[[sim set]] per member of your team, played as pasted."""
    return [[from_member(p, format_id)] for p in team.values()]
