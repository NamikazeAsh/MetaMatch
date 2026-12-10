"""
Team styles a player can build toward: rain, sun, sand and snow, Trick Room, and the playstyles Hyper Offense,
Balance and Stall.

A style is one entry in STYLES: a label, the words that name it, how it looks (a type's colour or an icon) and its
requirements. A requirement is a named check from CHECKS, an optional argument, and how many members must pass it
("two Pokemon rain powers up", "four walls or tanks"). The weather checks restate synergy.CONDITIONS (Showdown's
mechanics text); the role counts match guide.playstyle's, so a team built toward Stall also reads as Stall on the
Team Dashboard. The same requirements label the real ladder teams, so the builder learns from the rain teams players
actually run, and Quick Match's style pills, Home's style words and the checklist all read this registry.

Adding a style
  * Usually data only: a Style(...) in STYLES, from the generic checks ("move" runs one of these moves, "ability"
    has one of these abilities, "role" has one of these roles) or the existing ones. Tailwind, say:
        Style("tailwind", "Tailwind", ("tailwind",), type="Flying", icon="air", blurb="Tailwind doubles your side's Speed for four turns.",
              reqs=(Req("move", "Tailwind setter", arg=("Tailwind",)), Req("offense", "Sweepers and breakers", 3)))
  * A new kind of test: a function decorated with @check("name") taking (member, format_id, arg) and returning
    the reason it passes ("Sets rain on entry with Drizzle") or None.
  * tests/test_team_style.py runs every registered style through the same checks (words, fills that complete it).
"""
import re
from dataclasses import dataclass
from functools import lru_cache

from metamatch import config


@dataclass(frozen=True)
class Req:
    check: str            # a name in CHECKS
    label: str            # "Rain setter", "Walls or tanks"
    count: int = 1
    required: bool = True  # optional ones show on the checklist but don't decide whether the style is complete
    arg: object = None     # passed to the check: the weather key, a tuple of moves or roles


@dataclass(frozen=True)
class Style:
    key: str
    label: str
    words: tuple           # what names it in a request, longest match wins ("trick room" beats "tr")
    reqs: tuple
    type: str | None = None    # a type whose colour it takes (Water for rain)
    icon: str = "auto_awesome"  # a Material icon for its pill
    color: str | None = None
    group: str = "field"       # "field" (weather, Trick Room) or "play" (playstyles); the pills are split by it
    blurb: str = ""            # what the style is, in one plain line, for the start screen
    avoid: tuple = ()          # Reqs a member clashes with the style by passing (a rival weather setter)


# Checks: (member, format_id, arg) -> why it passes, or None
CHECKS = {}


def check(name):
    def register(fn):
        CHECKS[name] = fn
        return fn
    return register


def _moves(p):
    return [m["name"] for m in p.get("Moves", [])]


def _attacks(p):
    ev = p.get("EVs") or {}
    return ev.get("Atk", 0) >= 100 or ev.get("SpA", 0) >= 100


@check("weather_setter")
def _weather_setter(p, fmt, weather):
    from metamatch.engine.synergy import CONDITIONS
    cond, word = CONDITIONS[weather], CONDITIONS[weather]["label"].lower()
    if p.get("Ability") in cond["ability_setters"]:
        return f"Sets {word} on entry with {p['Ability']}"
    hit = next((m for m in _moves(p) if m in cond["move_setters"]), None)
    return f"Sets {word} with {hit}" if hit else None


@check("weather_user")
def _weather_user(p, fmt, weather):
    from metamatch.engine import synergy
    cond, word = synergy.CONDITIONS[weather], synergy.CONDITIONS[weather]["label"].lower()
    # Rules that work in any weather (Weather Ball, Protosynthesis) don't make it a rain or sun Pokemon
    rules = [r for r in synergy._uses(p, weather, cond) if not r.generic]
    major = next((r for r in rules if r.major), None)
    if major:
        return major.text[0].upper() + major.text[1:] + f" in {word}"
    # An invested attacker whose moves the weather powers up (Water moves in rain) counts too
    hit = next((r for r in rules if r.kind == "damage"), None)
    return (hit.text[0].upper() + hit.text[1:]) if hit and _attacks(p) else None


@lru_cache(maxsize=16)
def _tr_meta(fmt):
    from metamatch.engine import speed_board
    return tuple(speed_board.meta_speeds(fmt, n=25))


@check("slow")
def _slow(p, fmt, share=0.6):
    """An attacker that moves first under Trick Room against most of the top 25's ladder sets."""
    from metamatch.engine import speed_board
    meta, speed = _tr_meta(fmt), p.get("Speed") or 0
    if not meta or not speed or not _attacks(p):
        return None
    normal = sum(speed_board.outspeed_share(speed, m) for m in meta) / len(meta)
    tie = sum(speed_board.tie_share(speed, m) for m in meta) / len(meta)
    first = 1 - normal - tie
    return f"Moves first under Trick Room against {first * 100:.0f}% of the top 25" if first >= (share or 0.6) else None


WEATHERS = ("rain", "sun", "sand", "snow")


@check("rival_weather")
def _rival_weather(p, fmt, weather):
    """A setter of another weather, which replaces this one when it comes in."""
    from metamatch.engine.synergy import CONDITIONS
    for other in WEATHERS:
        if other != weather and (why := _weather_setter(p, fmt, other)):
            return f"{why}, which replaces {CONDITIONS[weather]['label'].lower()}"
    return None


@check("fast_for_tr")
def _fast_for_tr(p, fmt, share=0.5):
    """Fast enough that Trick Room makes it move after most of the top 25."""
    from metamatch.engine import speed_board
    if p.get("Item") == "Choice Scarf":
        return "Choice Scarf: Trick Room makes it move last"
    meta, speed = _tr_meta(fmt), p.get("Speed") or 0
    if not meta or not speed:
        return None
    normal = sum(speed_board.outspeed_share(speed, m) for m in meta) / len(meta)
    return f"Outspeeds {normal * 100:.0f}% of the top 25, so it moves after them under Trick Room" if normal >= (share or 0.5) else None


@check("move")
def _move(p, fmt, names):
    hit = next((m for m in _moves(p) if m in names), None)
    return f"Runs {hit}" if hit else None


@check("ability")
def _ability(p, fmt, names):
    return f"Has {p['Ability']}" if p.get("Ability") in names else None


@check("role")
def _role(p, fmt, names):
    return next((r for r in p.get("Roles", []) if r in names), None)


@check("offense")
def _offense(p, fmt, _):
    return next((r for r in p.get("Roles", []) if "Sweeper" in r or "Breaker" in r), None)


@check("fast")
def _fast(p, fmt, _):
    if "Fast Sweeper" in p.get("Roles", []):
        return "Fast sweeper"
    return "Choice Scarf for speed" if p.get("Item") == "Choice Scarf" else None


@check("defense")
def _defense(p, fmt, _):
    from metamatch.engine import moves as move_lists
    roles = p.get("Roles", [])
    if "Wall" in roles:
        heal = next((m for m in _moves(p) if m in move_lists.RECOVERY), None)
        return f"Wall: heals with {heal}" if heal else "Wall: recovers and runs bulk"
    return "Tank: built to take hits" if "Tank" in roles else None


@check("hazards")
def _hazards(p, fmt, _):
    from metamatch.engine import moves as move_lists
    hit = next((m for m in _moves(p) if m in move_lists.HAZARDS), None)
    return f"Sets {hit}" if hit else None


@check("removal")
def _removal(p, fmt, _):
    from metamatch.engine import moves as move_lists
    hit = next((m for m in _moves(p) if m in move_lists.REMOVAL), None)
    return f"Removes hazards with {hit}" if hit else None


@check("pivot")
def _pivot(p, fmt, _):
    from metamatch.engine import moves as move_lists
    hit = next((m for m in _moves(p) if m in move_lists.PIVOTS), None)
    return f"Pivots with {hit}" if hit else None


def weather(key, label, type_, icon, words, blurb):
    """A weather style: its setter, and two Pokemon it powers up."""
    return Style(key, label, words, type=type_, icon=icon, blurb=blurb, reqs=(
        Req("weather_setter", f"{label} setter", arg=key),
        Req("weather_user", f"Powered by {label.lower()}", 2, arg=key)),
        avoid=(Req("rival_weather", "Clashing weather", arg=key),))


STYLES = {s.key: s for s in (
    weather("rain", "Rain", "Water", "water_drop", ("rain", "drizzle", "rain dance"),
            "Rain makes Water moves 50% stronger and doubles the Speed of Swift Swim users. A setter like Pelipper "
            "brings it in, and fast Water attackers sweep while it lasts."),
    weather("sun", "Sun", "Fire", "sunny", ("sun", "drought", "sunny day"),
            "Sun makes Fire moves 50% stronger, weakens Water moves and doubles the Speed of Chlorophyll users. A "
            "setter like Torkoal or Ninetales brings it in for its sweepers."),
    weather("sand", "Sand", "Rock", "landslide", ("sand", "sandstorm", "sand stream"),
            "Sand chips everything that isn't Rock, Ground or Steel each turn, boosts Rock types' Special Defense and "
            "doubles the Speed of Sand Rush users. Tyranitar or Hippowdon set it."),
    weather("snow", "Snow", "Ice", "ac_unit", ("snow", "hail", "snow warning"),
            "Snow raises Ice types' Defense, lets Aurora Veil go up and doubles the Speed of Slush Rush users. "
            "Ninetales-Alola or Abomasnow set it."),
    Style("trick_room", "Trick Room", ("trick room", "tr"), type="Psychic", icon="hourglass_bottom",
          blurb="For five turns the slowest Pokémon move first. A setter brings it up, then slow, hard hitting "
                "Pokémon knock out the opponent before it wears off.", reqs=(
        Req("move", "Trick Room setter", arg=("Trick Room",)),
        Req("slow", "Slow hitters", 3)),
        avoid=(Req("fast_for_tr", "Too fast for Trick Room"),)),
    # Most ladder teams run four invested attackers; Hyper Offense is also fast
    Style("hyper_offense", "Hyper Offense", ("hyper offense", "hyper offensive", "ho"), icon="bolt",
          color="#ff7a59", group="play",
          blurb="Fast attackers that pressure the opponent from the first turn, usually opening with hazards. Little "
                "bulk, so every switch in has to take a big hit.", reqs=(
              Req("offense", "Sweepers and breakers", 4), Req("fast", "Fast attackers", 3),
              Req("hazards", "Hazard setter", required=False))),
    Style("balance", "Balance", ("balance", "balanced"), icon="balance", color="#7ee0a1", group="play",
          blurb="A mix of walls and attackers that cover each other. Hazards go up on their side and come off yours, "
                "bulky Pokémon switch into threats, and the attackers win once checks are worn down.", reqs=(
        Req("defense", "Walls or tanks", 2), Req("offense", "Sweepers and breakers", 2),
        Req("hazards", "Hazard setter"), Req("removal", "Hazard removal"), Req("pivot", "Pivot", required=False))),
    Style("stall", "Stall", ("stall", "full stall", "semi stall"), icon="shield", color="#9aa8ff", group="play",
          blurb="Walls that heal and outlast the opponent. Hazards, status and recovery wear their team down while "
                "nothing they have gets through.", reqs=(
        Req("defense", "Walls or tanks", 4), Req("hazards", "Hazard setter", required=False),
        Req("removal", "Hazard removal", required=False))),
)}
TYPE_COLORS = {"Water": "#3399FF", "Fire": "#FF4422", "Rock": "#BBAA66", "Ice": "#66CCFF", "Psychic": "#FF5599",
               "Flying": "#8899FF", "Electric": "#FFCC33", "Grass": "#77CC55", "Fairy": "#EE99EE"}


def word(style):
    """The style's name inside a sentence: "a rain team", "a stall team", but "a Trick Room team"."""
    s = STYLES[style]
    return s.label if s.label == "Trick Room" else s.label.lower()


def color(style):
    s = STYLES[style]
    return s.color or TYPE_COLORS.get(s.type, "#00d4ff")


def style_of(text):
    """The style a request names ("rain team with barraskewda" -> rain), or None."""
    low = (text or "").lower()
    words = sorted(((w, s.key) for s in STYLES.values() for w in s.words), key=lambda wk: -len(wk[0]))
    for w, key in words:
        if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", low):
            return key
    return None


@lru_cache(maxsize=8192)
def member(name, fmt):
    """The Pokemon on its usual set, shaped like a pasted team member, with its roles; None without a set."""
    from metamatch.engine.completer import member_from_set
    from metamatch.engine.sets import likely_set
    from metamatch.team import detectRole
    from metamatch.utils import sp_to_ev
    s = likely_set(name, fmt)
    if not s:
        return None
    p = member_from_set(s, fmt)
    if config.format_game(fmt) == "champions":
        # Role rules read EVs; Champions stat points convert the way a pasted team's do
        p["EVs"] = {k: sp_to_ev(v) for k, v in (p.get("SP") or {}).items()}
    p["Roles"] = []
    try:
        detectRole({0: p})
    except (KeyError, TypeError, AttributeError):
        pass
    return p


@lru_cache(maxsize=32768)
def meets(name, fmt, req):
    """Why `name` on its usual set passes requirement `req`, or None."""
    p = member(name, fmt)
    return CHECKS[req.check](p, fmt, req.arg) if p else None


def fits(name, style, fmt):
    """[(Req, reason)] for every requirement of `style` the Pokemon passes on its usual set."""
    return [(r, why) for r in STYLES[style].reqs if (why := meets(name, fmt, r))]


def reason(name, style, fmt):
    """One short line on why it suits the style, or None."""
    got = fits(name, style, fmt)
    return got[0][1] if got else None


CLASH_OK_SHARE = 0.15   # real teams of the style run it this often anyway (Mega Charizard Y beside Pelipper)


def clash(name, style, fmt):
    """Why `name` works against the style (a rival weather setter, a fast Pokemon on Trick Room), or None. A Pokemon
    the style's real teams often run anyway doesn't count."""
    s = STYLES[style]
    why = next((w for r in s.avoid if (w := meets(name, fmt, r))), None)
    if why and dict(roster(style, fmt)).get(name, 0) >= CLASH_OK_SHARE:
        return None
    return why


def clashes(names, style, fmt):
    """[(name, why)] for the members that work against the style."""
    return [(n, why) for n in names if (why := clash(n, style, fmt))]


def checklist(names, style, fmt):
    """[{req, have: [names], met}] for each requirement, in order."""
    out = []
    for r in STYLES[style].reqs:
        have = [n for n in names if meets(n, fmt, r)]
        out.append({"req": r, "have": have, "met": len(have) >= r.count})
    return out


def complete(names, style, fmt):
    return all(c["met"] for c in checklist(names, style, fmt) if c["req"].required)


def unmet(names, style, fmt):
    """Required requirements still short, in order (setter before users)."""
    return [c["req"] for c in checklist(names, style, fmt) if c["req"].required and not c["met"]]


def styles_of(names, fmt):
    """Every style the team completes."""
    return {s for s in STYLES if complete(names, s, fmt)}


@lru_cache(maxsize=16)
def corpus_styles(fmt):
    """{corpus team key: styles}: the real ladder teams, labelled by the styles they complete."""
    from metamatch.engine import team_fill, team_neighbors as tn
    known = team_fill._known(fmt)
    return {key: styles_of(tuple(team_fill._as_listed(n, fmt, known) or n for n in sorted(key)), fmt)
            for key in tn.corpus(fmt)}


def style_teams(style, fmt):
    """Corpus keys of the real teams that complete `style`."""
    return frozenset(k for k, s in corpus_styles(fmt).items() if style in s)


@lru_cache(maxsize=64)
def roster(style, fmt):
    """[(name, share of the style's real teams that run it)], most common first, as the format's stats list them."""
    from collections import Counter
    from metamatch.engine import team_fill
    teams = style_teams(style, fmt)
    known = team_fill._known(fmt)
    counts = Counter(n for key in teams for n in key)
    # Ties broken by name: the teams are sets, whose order changes between runs
    return [(listed, c / len(teams)) for n, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
            if (listed := team_fill._as_listed(n, fmt, known))]


def starters(style, fmt, n=8):
    """Cards to start a style from: what passes its first requirement (the setter), then members that pass its
    other required ones. [{name, share (of the style's real teams), usage, reason, setter}]."""
    from metamatch.auditor import load_all_ratings, load_chaos_data
    from metamatch.engine.team_fill import species
    data = load_chaos_data(fmt) or {}
    # Rare picks too: the format's only snow setter can be one the top of the ladder seldom brings
    rare = {n: e for n, e in load_all_ratings(fmt).items() if n not in data}
    reqs = STYLES[style].reqs
    first = reqs[0]
    is_setter = "setter" in first.label.lower()
    shares = dict(roster(style, fmt))
    usage = lambda x: data.get(x, {}).get("usage", 0)
    rank = lambda x: (-shares.get(x, 0), -usage(x))
    pool = list(dict.fromkeys([x for x, _ in roster(style, fmt)] + sorted(data, key=usage, reverse=True)[:150]
                              + sorted(rare, key=lambda x: -rare[x].get("usage", 0))))
    leads = sorted((x for x in pool if meets(x, fmt, first)), key=rank)
    others = [r for r in reqs[1:] if r.required]
    rest = sorted((x for x in pool if x not in leads and any(meets(x, fmt, r) for r in others)), key=rank)
    # A setter style leads with a few setters; for a playstyle the first requirement is most of what it needs
    picks = (leads[:max(3, n // 2)] if is_setter else leads) + rest
    seen, out = set(), []
    for x in picks:
        sp = species(x, fmt)
        if sp in seen:
            continue
        seen.add(sp)
        out.append({"name": x, "share": shares.get(x, 0.0), "usage": round(usage(x) * 100, 1),
                    "reason": reason(x, style, fmt), "setter": is_setter and x in leads})
        if len(out) >= n:
            break
    return out
