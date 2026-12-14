"""
MetaFlash's usage stories: what is moving in a format's ladder this month.

Usage history lives in data/json/usage_history.json as {format id: {"YYYY-MM": [[name, usage %], ...]}},
top 100 per month. A format that only ranks (Champions Ranked, the game's own ladder) keeps weekly snapshots
instead, {"YYYY-MM-DD": [[name, rank], ...]}: its editions are weeks, and its movers are measured in places climbed. scripts/backfill_usage_history.py fills past months and scripts/update_meta.py
appends each new one. Cards are picked by fixed rules from that history plus the current chaos
file, and every headline is a template, so nothing here needs an LLM.
"""
import json
import re
from functools import lru_cache

from metamatch import config
from metamatch.engine.dex import dex_for_format, get_dex, to_id

HISTORY_PATH = config.JSON_DIR / "usage_history.json"
MANIFEST_PATH = config.STATS_DIR / "manifest.json"
KEEP_TOP = 100
SPARK_MONTHS = 6
FEATURE_MONTHS = 12   # the featured story's chart
RISER_FLOOR = 3.0      # usage % a riser must have now (a faller had last month), so tiny tiers can't headline
NEWCOMER_TOP = 30
RANK_RISE = 10         # places a rank format's riser must climb in a week (or a faller drop), so noise can't headline
RANK_POOL = 50         # ...and where it must stand now (a faller: stood last week)
FASTEST_POOL = 20
SPRITE_ROOT = "https://play.pokemonshowdown.com/sprites/home-centered/"

_ROW = re.compile(r"^\s*\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([\d.]+)%")


def parse_usage_text(text, top_n=KEEP_TOP):
    """[(name, usage %)] in rank order from a Smogon usage .txt table."""
    rows = []
    for line in text.splitlines():
        m = _ROW.match(line)
        if m:
            rows.append((m.group(2), round(float(m.group(3)), 3)))
    return rows[:top_n] if top_n else rows


def load_history(path=HISTORY_PATH):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def write_json(path, data, **dump_args):
    """Writes through a temp file and swaps it in, retrying briefly: on Windows a reader (the app, a virus
    scan) can hold the file for a moment, and a half written history would lose months."""
    import os
    import time
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, **dump_args)
    for attempt in range(10):
        try:
            os.replace(tmp, path)
            return
        except OSError:
            if attempt == 9:
                raise
            time.sleep(0.3)


def save_history(history, path=HISTORY_PATH):
    ordered = {fid: dict(sorted(months.items())) for fid, months in sorted(history.items())}
    write_json(path, ordered, indent=1)


def record_month(history, format_id, month, rows):
    """Stores one month of [(name, usage %)] for a format (replacing any earlier copy of that month)."""
    history.setdefault(format_id, {})[month] = [[n, u] for n, u in rows[:KEEP_TOP]]
    return history


def record_local_stats(history, month):
    """Adds `month` for every format from the usage .txt files currently in data/stats."""
    for fid, fmt in config.smogon_formats().items():
        path = config.STATS_DIR / (fmt["stats"] + ".txt")
        if path.exists():
            rows = parse_usage_text(path.read_text(encoding="utf-8"))
            if rows:
                record_month(history, fid, month, rows)
    return history


def rank_only(format_id):
    return config.usage_kind(format_id) == "rank"


def current_edition(format_id):
    """The edition MetaFlash shows by default: this month's Smogon stats, or a rank format's latest weekly snapshot."""
    if rank_only(format_id):
        weeks = sorted(load_history().get(format_id, {}))
        return weeks[-1] if weeks else None
    return current_month()


def edition_label(format_id, edition):
    """'October 2026' for a month, 'Week of Dec 9' for a rank format's snapshot."""
    if rank_only(format_id) and edition and len(edition) == 10:
        names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        try:
            _, mon, day = edition.split("-")
            return f"Week of {names[int(mon) - 1]} {int(day)}"
        except (ValueError, IndexError):
            return edition
    return month_label(edition)


def current_month():
    try:
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            return json.load(f).get("month")
    except (OSError, json.JSONDecodeError):
        return None


MIN_STORY_TEAMS = 300   # teams a Pokemon needs behind it at the rating cutoff before its moves or set changes make a story
SMALL_SAMPLE = 3000     # fewer teams than this at the cutoff: only Pokemon on 10%+ of teams clear MIN_STORY_TEAMS
_BATTLES = re.compile(rb'"number of battles"\s*:\s*(\d+)')
_TEAMS_CACHE = {}


def effective_teams(format_id):
    """
    About how many teams this month's stats at the format's rating cutoff (1825+, 1760+) rest on, or None.

    "number of battles" counts every battle in the format, at any rating. The cutoff's numbers instead weight each
    team by how likely its player's rating is above the cutoff (a 1300 player's team counts about 0, a settled 1900
    player's about 1), so the sample behind them is the sum of those weights. Smogon writes usage as a Pokemon's
    weighted count over that sum / 6 (six slots a team; the usage column adds up to 6), and every team lists each
    member's ability, so sum(Abilities) is a Pokemon's weighted count and the total over all Pokemon / 6 is the
    weighted team count. It matches battles x 2 x the usage table's "Avg. weight/team" (rounded there to 3 places, so
    too coarse to use). A player who plays many games counts once per game, so this is team appearances: an upper
    bound on how many different players are behind the numbers. Cached by file version; rank only formats have no
    weights (None).
    """
    if rank_only(format_id):
        return None
    import os
    from metamatch.auditor import load_chaos_data
    path = config.STATS_DIR / (config.format_info(format_id)["stats"] + ".json")
    try:
        key = (str(path), os.path.getmtime(path))
    except OSError:
        return None
    if key not in _TEAMS_CACHE:
        _TEAMS_CACHE[key] = weighted_teams(load_chaos_data(format_id) or {})
    return _TEAMS_CACHE[key]


def weighted_teams(data):
    """The weighted team count of a chaos file's "data" block (see effective_teams), or None when it has none."""
    total = sum(sum((entry.get("Abilities") or {}).values()) for entry in data.values())
    return total / 6 if total > 0 else None


def teams_label(teams):
    """'7,800' for 7,808 weighted teams: rounded, since the count is an estimate (to 10 below 1,000)."""
    step = 100 if teams >= 1000 else 10
    return f"{max(int(round(teams / step)) * step, step):,}"


def pts(delta, plus=False):
    """A change between two percentages, in percentage points: 18.2% to 24.6% is '6.4 pts' (not 6.4%, which would
    mean 6.4% of 18.2). Always the size of the change; the caller says which way with an arrow or a word, since a
    minus sign would read as a dash. plus: '+6.4 pts' for a gain."""
    return ("+" if plus and delta > 0 else "") + f"{abs(delta):.1f} pts"


def battles(format_id):
    """How many battles this month's stats come from, read from the head of the chaos file (its info block comes
    first, so the 7 to 9 MB file is never parsed for one number), or None."""
    path = config.STATS_DIR / (config.format_info(format_id)["stats"] + ".json")
    try:
        with open(path, "rb") as f:
            m = _BATTLES.search(f.read(600))
    except OSError:
        return None
    return int(m.group(1)) if m else None


def month_label(month):
    """'2026-10' -> 'October 2026'."""
    names = ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]
    try:
        year, mon = month.split("-")
        return f"{names[int(mon) - 1]} {year}"
    except (AttributeError, ValueError, IndexError):
        return month or ""


@lru_cache(maxsize=1)
def _base_species():
    """Forme name -> base species name, from the dexes' otherFormes lists."""
    base = {}
    for game in ("sv", "champions"):
        dex = get_dex(game)
        if not dex:
            continue
        for name, entry in dex.species_data.items():
            for forme in entry.get("otherFormes", []) or []:
                base.setdefault(forme, name)
    return base


def sprite_urls(name):
    """(forme sprite, base species sprite) URLs on Showdown's static sprite server."""
    base = _base_species().get(name)
    if base and name.startswith(base + "-"):
        forme_id = f"{to_id(base)}-{to_id(name[len(base) + 1:])}"
    else:
        forme_id = to_id(name)
    return SPRITE_ROOT + forme_id + ".png", SPRITE_ROOT + to_id(base or name) + ".png"


def _months(history, format_id, month):
    """Months on record for a format up to and including `month`, oldest first."""
    months = sorted(m for m in history.get(format_id, {}) if not month or m <= month)
    return months


def _table(history, format_id, month):
    """{name: (rank, usage %)} for one month; a rank format's rows are [name, rank] and have no usage (None)."""
    rows = history.get(format_id, {}).get(month, [])
    if rank_only(format_id):
        from metamatch.ingame import display_name
        out = {}
        for n, r in rows:
            out.setdefault(display_name(n, format_id), (r, None))
        return out
    return {n: (i + 1, u) for i, (n, u) in enumerate(rows)}


def _past_set(name, format_id, month):
    """A past month's standard set from the stored moveset history (no Speed: spreads aren't kept)."""
    from metamatch.meta_trends import sets_history
    entry = (sets_history().get(format_id, {}).get(month) or {}).get(name)
    dex = dex_for_format(format_id)
    species = dex.species(name) if dex else None
    if not entry:
        return {"types": species["types"] if species else []}
    top = lambda key: entry[key][0][0] if entry.get(key) else None
    return {
        "item": top("items"), "ability": top("abilities"),
        "tera": top("tera") if config.has_tera(format_id) else None,
        "moves": [m for m, _ in entry.get("moves", [])[:4]],
        "teammates": [m for m, _ in entry.get("teammates", [])[:3]],
        "speed": None, "types": species["types"] if species else [],
    }


def _set_summary(name, format_id, month=None):
    """Standard set, teammates and common speed from the current chaos file, or {} without data.
    For an earlier month the set comes from that month's stored moveset history instead."""
    if month and month != current_edition(format_id):
        return _past_set(name, format_id, month)
    from metamatch.engine.sets import chaos_entry, likely_set
    s = likely_set(name, format_id)
    if not s:
        return {}
    _, entry = chaos_entry(name, format_id)
    mates = sorted((entry or {}).get("Teammates", {}).items(), key=lambda x: x[1], reverse=True)
    dex = dex_for_format(format_id)
    species = dex.species(name) if dex else None
    return {
        "item": s["item"],
        "ability": s["ability"],
        "tera": s["tera"][0] if s.get("tera") and config.has_tera(format_id) else None,
        "moves": [m for m, _ in s["moves"]],
        "teammates": [m for m, _ in mates[:3]],
        "speed": s["speeds"][0][0] if s.get("speeds") else None,
        "types": species["types"] if species else [],
    }


def _partner(name, format_id, now, month=None):
    """What a partner hover card shows: types, this month's rank and usage, and its most common item."""
    from metamatch.engine.sets import likely_set
    dex = dex_for_format(format_id)
    species = dex.species(name) if dex else None
    s = (_past_set(name, format_id, month) if month and month != current_edition(format_id) else likely_set(name, format_id)) or {}
    rank, usage = now.get(name, (None, None))
    return {"name": name, "types": species["types"] if species else [], "rank": rank, "usage": usage,
            "item": s.get("item"), "ability": s.get("ability")}


def _headline(card, label, period="month"):
    """One line of news under the card's name, so it never repeats the name. `period`: "month", or "week" for a
    rank format's weekly snapshots."""
    rank, prev_rank, kind = card["rank"], card["prev_rank"], card["kind"]
    if period == "week" and kind in ("riser", "faller") and prev_rank and rank:
        moved = abs(prev_rank - rank)
        return (f"Climbs {moved} places to #{rank} this week" if kind == "riser"
                else f"Slides {moved} places to #{rank} this week")
    if kind == "top":
        streak = card.get("streak", 1)
        if streak >= 3:
            return f"#1 for a {_ordinal(streak)} straight {period}"
        if streak == 2:
            return "Holds onto the #1 spot"
        return "Takes the #1 spot" if prev_rank else f"Most used Pokémon in {label}"
    if kind == "riser":
        if prev_rank and prev_rank - rank >= 3:
            return f"Climbs {prev_rank - rank} ranks to #{rank}"
        return f"Usage up {pts(card['delta'])} since last month"
    if kind == "faller":
        if prev_rank and rank and rank - prev_rank >= 3:
            return f"Slides {rank - prev_rank} ranks to #{rank}"
        return f"Usage down {pts(card['delta'])} since last month"
    if kind == "newcomer":
        return f"Breaks into the top {NEWCOMER_TOP}" + (f", up from #{prev_rank}" if prev_rank else "")
    if kind == "fastest":
        return f"Fastest of the top {FASTEST_POOL}, at {card['speed']} Speed"
    return f"Top {label} staple"


def _ordinal(n):
    """'third' ... 'sixth', then '7th', '11th', '21st', '22nd', '23rd'."""
    words = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}
    if n in words:
        return words[n]
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


BADGES = {
    "top": ("👑", "#1"),
    "riser": ("🔥", "Rising"),
    "faller": ("📉", "Falling"),
    "newcomer": ("🆕", "Newcomer"),
    "fastest": ("⚡", "Fastest"),
    "staple": ("📌", "Staple"),
}


def solid(usages, teams):
    """True when a story about a Pokemon rests on at least MIN_STORY_TEAMS teams: `usages` are its usage % in the
    months the story compares (None for a month it was unlisted), `teams` the format's effective_teams (None:
    unknown, so nothing is held back). Past months use the current file's count: the ladder's size changes little
    from one month to the next, and the stats files of earlier months aren't kept."""
    if not teams:
        return True
    return max((u or 0.0) for u in usages) * teams / 100 >= MIN_STORY_TEAMS


def pulse(format_id, n=8, history=None, month=None, with_sets=True, teams=None):
    """
    Story cards for MetaFlash, most newsworthy first. Each card is a dict with name, kind,
    badge, rank, usage, prev_rank, prev_usage, delta (usage points vs last month, None without
    history), series [(month, usage %)] for the sparkline, headline, and the standard set fields.
    teams: the effective team count that holds back movers on too few teams (default: this month's file; 0 for none).
    A mover counts once either month has MIN_STORY_TEAMS behind it: a jump from 230 to 1,800 teams is no fluke,
    one from 40 to 150 can be a couple of players.
    """
    history = load_history() if history is None else history
    teams = effective_teams(format_id) if teams is None else teams
    month = month or current_edition(format_id)
    months = _months(history, format_id, month)
    if not months:
        return []
    now_month = months[-1]
    by_rank = rank_only(format_id)
    now = _table(history, format_id, now_month)
    prev = _table(history, format_id, months[-2]) if len(months) >= 2 else {}
    ranked = sorted(now, key=lambda x: now[x][0])
    picks = []

    def add(name, kind):
        if name in now and name not in [p[0] for p in picks]:
            picks.append((name, kind))

    if ranked:
        add(ranked[0], "top")
    if prev and by_rank:
        # The game's ladder ranks without shares: movers are measured in places, and only big moves near the top count
        climbs = {nm: prev[nm][0] - now[nm][0] for nm in now if nm in prev}
        prev_top = {nm for nm, (r, _) in prev.items() if r <= NEWCOMER_TOP}
        newcomers = [nm for nm in ranked[:NEWCOMER_TOP] if nm not in prev_top]
        risers = sorted((nm for nm in climbs if climbs[nm] >= RANK_RISE and now[nm][0] <= RANK_POOL and nm not in newcomers),
                        key=lambda nm: climbs[nm], reverse=True)
        for nm in risers[:2]:
            add(nm, "riser")
        fallers = sorted((nm for nm in climbs if -climbs[nm] >= RANK_RISE and prev[nm][0] <= RANK_POOL),
                         key=lambda nm: climbs[nm])
        for nm in fallers[:1]:
            add(nm, "faller")
        for nm in newcomers[:2]:
            add(nm, "newcomer")
    elif prev:
        deltas = {nm: now[nm][1] - prev[nm][1] for nm in now if nm in prev}
        # A Pokemon that just entered the top 30 is a newcomer, not a riser, so riser slots go to established names
        prev_top = {nm for nm, (r, _) in prev.items() if r <= NEWCOMER_TOP}
        ok = lambda nm: solid((now[nm][1], prev.get(nm, (None, None))[1]), teams)
        newcomers = [nm for nm in ranked[:NEWCOMER_TOP] if nm not in prev_top]
        risers = sorted((nm for nm in deltas if deltas[nm] > 0 and now[nm][1] >= RISER_FLOOR and nm not in newcomers
                         and ok(nm)), key=lambda nm: deltas[nm], reverse=True)
        newcomers = [nm for nm in newcomers if ok(nm)]
        for nm in risers[:2]:
            add(nm, "riser")
        fallers = sorted((nm for nm in deltas if deltas[nm] < 0 and prev[nm][1] >= RISER_FLOOR and ok(nm)),
                         key=lambda nm: deltas[nm])
        for nm in fallers[:1]:
            add(nm, "faller")
        for nm in newcomers[:2]:
            add(nm, "newcomer")

    sets = {}
    if with_sets:
        pool = ranked[:FASTEST_POOL]
        for nm in pool:
            sets[nm] = _set_summary(nm, format_id, now_month)
        shown = {p[0] for p in picks}
        speeds = sorted(((sets[nm].get("speed") or 0, nm) for nm in pool if nm not in shown), reverse=True)
        if speeds and speeds[0][0]:
            add(speeds[0][1], "fastest")

    for nm in ranked:
        if len(picks) >= n:
            break
        add(nm, "staple")

    label = config.format_info(format_id)["label"]
    cards = []
    for name, kind in picks[:n]:
        rank, usage = now[name]
        prev_rank, prev_usage = prev.get(name, (None, None))
        long_series = [(m, (_table(history, format_id, m).get(name) or (None, None))[1]) for m in months[-FEATURE_MONTHS:]]
        series = long_series[-SPARK_MONTHS:]
        rank_series = [(m, (_table(history, format_id, m).get(name) or (None,))[0]) for m in months[-SPARK_MONTHS:]]
        best = None
        for m in months:
            row = _table(history, format_id, m).get(name)
            if row and (best is None or row[0] < best[0]):
                best = (row[0], m)
        streak = 0
        for m in reversed(months):
            t = _table(history, format_id, m)
            if t.get(name, (None,))[0] == 1:
                streak += 1
            else:
                break
        card = {
            "name": name, "kind": kind, "badge": BADGES[kind], "rank": rank, "usage": usage,
            "prev_rank": prev_rank, "prev_usage": prev_usage,
            "delta": (round(usage - prev_usage, 2) if usage is not None and prev_usage is not None else
                      (prev_rank - rank) if by_rank and prev_rank and rank else None),
            "series": series, "long_series": long_series, "rank_series": rank_series, "streak": streak, "peak": best,
        }
        if with_sets:
            card.update(sets.get(name) or _set_summary(name, format_id, now_month))
            card["partners"] = [_partner(m, format_id, now, now_month) for m in card.get("teammates") or []]
        card["headline"] = _headline(card, label, "week" if by_rank else "month")
        cards.append(card)
    return cards


def leaderboard(format_id, n=10, history=None, month=None):
    """Top `n` by usage this month: [{name, rank, usage, prev_rank, types}] (prev_rank None if new or unknown)."""
    history = load_history() if history is None else history
    months = _months(history, format_id, month or current_edition(format_id))
    if not months:
        return []
    now = _table(history, format_id, months[-1])
    prev = _table(history, format_id, months[-2]) if len(months) >= 2 else None
    dex = dex_for_format(format_id)
    rows = []
    for name in sorted(now, key=lambda x: now[x][0])[:n]:
        species = dex.species(name) if dex else None
        rows.append({
            "name": name, "rank": now[name][0], "usage": now[name][1],
            "prev_rank": prev.get(name, (None,))[0] if prev is not None else None,
            "has_prev": prev is not None,
            "types": species["types"] if species else [],
            # What its hover card shows: types, rank, usage, usual item and ability
            "info": _partner(name, format_id, now, months[-1]),
        })
    return rows


def featured_index(cards):
    """Which card leads the section: the biggest riser inside the top 10, else the #1."""
    risers = [i for i, c in enumerate(cards) if c["kind"] == "riser" and c["rank"] <= 10]
    if risers:
        return max(risers, key=lambda i: cards[i]["delta"] or 0)
    return next((i for i, c in enumerate(cards) if c["kind"] == "top"), 0)
