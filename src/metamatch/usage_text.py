"""
How a Pokemon's popularity reads in the app. Smogon formats know each Pokemon's share of teams ("on 12% of teams");
Champions Ranked knows only the game's own ranking ("#3 in ranked"), so its estimated shares, which the maths needs,
are never shown. Every place that shows popularity goes through these, so a rank format never prints a percentage
it doesn't have. Item, move and spread shares are real in both and stay percentages.
"""
from metamatch import config


def ranked(format_id):
    return config.usage_kind(format_id) == "rank"


def rank(format_id, name):
    """The game's rank for a Pokemon in a rank format (a Mega shares its base's), or None."""
    from metamatch.ingame import rank_of
    return rank_of(name, format_id) if ranked(format_id) else None


def share_phrase(format_id, name, pct, digits=None):
    """'on 12% of teams', or '#3 in ranked'. `pct` is a share of teams in percent (0 to 100)."""
    if ranked(format_id):
        r = rank(format_id, name)
        return f"#{r} in ranked" if r else "ranked"
    value = f"{pct:.{digits}f}" if digits is not None else f"{pct:g}"
    return f"on {value}% of teams"


def rank_phrase(format_id, name):
    """'#3 on the game's ranked ladder' for a rank format (callers keep their own wording for share formats)."""
    r = rank(format_id, name)
    return f"#{r} on the game's ranked ladder" if r else "on the game's ranked ladder"


def usage_label(format_id, name, pct, digits=1):
    """'12.4%', or '#3': a short label for a chip or a table cell."""
    if ranked(format_id):
        r = rank(format_id, name)
        return f"#{r}" if r else "–"
    return f"{pct:.{digits}f}%"


def usage_heading(format_id):
    """The column or legend name for popularity: 'Usage' or 'Rank'."""
    return "Rank" if ranked(format_id) else "Usage"


def teammate_position(format_id, of, mate):
    """Where `mate` (or its species) sits among `of`'s most common teammates in the game's data (1 is the most
    common), or None."""
    from metamatch.auditor import load_chaos_data
    from metamatch.engine.team_fill import species
    mates = list(((load_chaos_data(format_id) or {}).get(of) or {}).get("Teammates", {}))
    if mate in mates:
        return mates.index(mate) + 1
    # The list names one forme per species (Salamence-Mega); a card may show the other
    want = species(mate, format_id)
    return next((i + 1 for i, m in enumerate(mates) if species(m, format_id) == want), None)


def pair_phrase(format_id, mate, of, share):
    """'On 40% of teams with Primarina', or "Primarina's #2 teammate in ranked". `share` is 0 to 1."""
    if ranked(format_id):
        pos = teammate_position(format_id, of, mate)
        return f"{of}'s #{pos} teammate in ranked" if pos else f"Pairs with {of} in ranked"
    return f"On {share * 100:.0f}% of teams with {of}"


def teammate_chip(format_id, name, members):
    """For a rank format's partner cards: (css class, chip text, [(member, position)]) from where `name` sits on
    each member's teammate list in the game's data, or None when no member lists it. Its top 3 is a strong pairing
    (green), 4 to 10 a common one (grey). Lift isn't used: a rank format's shares are estimates."""
    spots = [(m, teammate_position(format_id, m, name)) for m in members]
    spots = sorted(((m, p) for m, p in spots if p), key=lambda x: x[1])
    if not spots:
        return None
    best, pos = spots[0]
    if pos <= 3:
        return "pair", f"{best}'s #{pos} teammate", spots
    return "flat", f"In {best}'s top 10 teammates", spots


def source_line(format_id):
    """Where a format's numbers come from, for captions."""
    if config.source(format_id) == "ingame":
        from metamatch.ingame import ATTRIBUTION
        return f"From the game's ranked Battle Data. {ATTRIBUTION}."
    return "From Smogon's monthly Showdown ladder stats."
