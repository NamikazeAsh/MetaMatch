"""
"How do I play against rain / sun / sand / stall / hazard stacking": the user's own one on ones against the real
archetype roster (data/json/archetypes.json, built from ladder teammate data by scripts/build_archetypes.py), never
general type advice. Weather rosters are scored with the weather up, and again after the user's own weather setter
replaces it. Stall is judged by whether a member's first hit takes over half of each wall (walls heal half), and
Unaware walls are flagged for setup sweepers. Hazard stacking has no stable roster, so it is answered from the team's
own removal, Heavy-Duty Boots and Stealth Rock weaknesses, plus how the team does against the top hazard setters.
"""
import json
import re
from functools import lru_cache

from metamatch import config
from metamatch.engine.packet import Fact, cap, join, mon
from metamatch.engine.sets import chaos_entry, likely_set
from metamatch.engine.solvers import Verdict

FILE = config.DATA_DIR / "json" / "archetypes.json"
ARCHETYPE_WORDS = {"rain": "rain", "sun": "sun", "sand": "sand", "sandstorm": "sand", "stall": "stall",
                   "hazard stack": "hazards", "hazard stacking": "hazards", "hazard stacks": "hazards",
                   "spikes stacking": "hazards", "hazards teams": "hazards", "hazard teams": "hazards"}
WEATHER_SETTER = {"Drizzle": "Rain", "Drought": "Sun", "Sand Stream": "Sand", "Snow Warning": "Snow"}
WEATHER_WORD = {"Rain": "rain", "Sun": "sun", "Sand": "sand", "Snow": "snow"}
ROSTER_SIZE = 6
# A playstyle is offered on the Threat Board once its roster has this many Pokemon
MIN_ROSTER = 3
STYLES = ("rain", "sun", "sand", "stall")


@lru_cache(maxsize=1)
def _data():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def archetype_of(text):
    low = text.lower()
    for words, key in sorted(ARCHETYPE_WORDS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(words)}\b", low):
            return key
    return None


def available(key, format_id):
    data = _data().get(format_id, {})
    return key == "hazards" or key in data


def _own_weather(team):
    for p in team.values():
        w = WEATHER_SETTER.get(p.get("Mega Ability") or p.get("Ability") or "")
        if w:
            return p["Pokemon"], w
    return None, None


def solve_archetype(plan, dex, game):
    key = plan.archetype
    if key == "hazards":
        return _hazards(plan, dex)
    data = _data().get(plan.format_id, {}).get(key)
    if not data:
        return None
    if key == "stall":
        return _stall(plan, data)
    return _weather(plan, key, data)


def _rows(team, names, format_id, field=None, what_ifs=()):
    """Threat Board rows (threat_board.ThreatRow) for `names`' most common sets, with `field` up."""
    from metamatch.engine.threat_board import row_for_set
    out = []
    for n in names:
        s = likely_set(n, format_id)
        row = row_for_set(team, s, format_id, field=field, what_ifs=what_ifs) if s else None
        if row:
            out.append(row)
    return out


def roster(key, format_id):
    """([(name, note)], field) for a playstyle's usual Pokemon: a weather's two main setters and their partners with
    the weather up, or stall's walls. ([], None) without data."""
    data = _data().get(format_id, {}).get(key)
    if not data:
        return [], None
    if key == "stall":
        return [(w[0], "Stall wall") for w in data.get("walls", [])[:ROSTER_SIZE + 1]], None
    word = WEATHER_WORD.get(data["weather"], key)
    names = [(s[0], f"Sets {word}") for s in data.get("setters", [])[:2]]
    names += [(p[0], f"On {round(p[1] * 100)}% of {word} teams") for p in data.get("partners", [])]
    seen, out = set(), []
    for n, note in names:
        if n not in seen:
            seen.add(n)
            out.append((n, note))
    return out[:ROSTER_SIZE], {"weather": data["weather"]}


def styles(format_id):
    """The playstyles the format has a roster for (rain, sun, sand, stall), in that order."""
    return [k for k in STYLES if len(roster(k, format_id)[0]) >= MIN_ROSTER]


def style_rows(team, key, format_id, what_ifs=()):
    """(rows, notes) for the team against a playstyle's roster with its weather up: Threat Board rows and
    {name: 'Sets rain' style note}."""
    names, field = roster(key, format_id)
    return _rows(team, [n for n, _ in names], format_id, field, what_ifs), dict(names)


def own_weather_wins(team, key, format_id, base, what_ifs=()):
    """Losses under a playstyle's weather that the team's own weather turns into wins, once its setter brings it
    back: {'setter', 'weather', 'wins': [(member, threat)]}, or None when the team sets no other weather.
    `base` is {threat: {member: verdict}} with the style's weather up."""
    names, field = roster(key, format_id)
    setter, own = _own_weather(team)
    if not field or not own or own == field["weather"]:
        return None
    wins = []
    for r in _rows(team, [n for n, _ in names if n in base], format_id, {"weather": own}, what_ifs):
        for m, c in r.cells.items():
            if c.verdict == "win" and base.get(r.name, {}).get(m) == "lose":
                wins.append((m, r.name))
    return {"setter": setter, "weather": WEATHER_WORD[own], "wins": wins}


def _weather(plan, key, data):
    team, fmt = plan.team or {}, plan.format_id
    weather = data["weather"]
    roster_names = [n for n, _ in roster(key, fmt)[0]]
    rows = _rows(team, roster_names, fmt, {"weather": weather})
    if not rows:
        return None
    setter, own = _own_weather(team)
    reset = _rows(team, roster_names, fmt, {"weather": own}) if own and own != weather else []
    typed = []
    lead = data["setters"][0]
    partners = ", ".join(f"{p[0]} ({round(p[1] * 100)}% of its teams)" for p in data["partners"][:4])
    typed.append(Fact("usage", f"{lead[0]} sets {key} on {lead[1]:g}% of ladder teams; its usual partners are {partners}.",
                      {"setter": lead[0], "usage": lead[1]}))
    unanswered, answered = [], 0
    for r in rows:
        if r.answers:
            answered += 1
            typed.append(Fact("matchup", f"With {key} up, {join(mon(a, True) for a in r.answers)} "
                                         f"{'beats' if len(r.answers) == 1 else 'beat'} {mon(r.name, False)} one on one.",
                              {"opponent": r.name, "answers": r.answers, "weather": weather}, role="why"))
        else:
            unanswered.append(r.name)
            typed.append(Fact("matchup", f"With {key} up, nobody on your team beats {mon(r.name, False)} one on one.",
                              {"opponent": r.name, "answers": [], "weather": weather}, role="why"))
    fixed = []
    for r in reset:
        if r.name in unanswered and r.answers:
            fixed.append(r.name)
            typed.append(Fact("matchup", f"Once your {setter} brings {WEATHER_WORD[own]} back, {join(mon(a, True) for a in r.answers)} "
                                         f"{'beats' if len(r.answers) == 1 else 'beat'} {mon(r.name, False)} one on one.",
                              {"opponent": r.name, "answers": r.answers, "weather": own}, role="why"))
    if setter and own and own != weather:
        typed.append(Fact("rule", f"Your {setter}'s ability replaces {key} with {WEATHER_WORD[own]} whenever it switches in.",
                          {"setter": setter}))
    said = (f"With {key} up, your team beats {answered} of the {len(rows)} usual {key} Pokemon one on one"
            + (f"; nobody beats {join(mon(n, False) for n in unanswered)}" if unanswered else "") + ".")
    if fixed:
        said += f" Once your {setter} brings {WEATHER_WORD[own]} back, you also beat {join(mon(n, False) for n in fixed)}."
    # Keep the why facts to the unanswered and fixed matchups when there are any
    for f in typed:
        if f.role == "why" and unanswered and f.data.get("opponent") not in unanswered:
            f.role = "context"
    facts = [f.text for f in typed]
    return Verdict("archetype", f"{answered}/{len(rows)}", said, facts, persona="strategy", plain=said, typed=typed)


def _stall(plan, data):
    team, fmt = plan.team or {}, plan.format_id
    rows = _rows(team, [n for n, _ in roster("stall", fmt)[0]], fmt)
    if not rows:
        return None
    typed, unbroken, breakers = [], [], set()
    for r in rows:
        heavy = []
        for m, c in r.cells.items():
            x = c.exchange or {}
            if x.get("dealt") and not x["dealt"][1].get("half_hp") and x["dealt"][1]["percent"][0] > 50:
                heavy.append((m, x["dealt"][0], x["dealt"][1]["percent"]))
        if heavy:
            breakers |= {m for m, _, _ in heavy}
            m, move, (lo, hi) = max(heavy, key=lambda h: h[2][0])
            typed.append(Fact("damage", f"Your {m}'s {move} does {round(lo)} to {round(hi)}% of {mon(r.name, False)}'s HP, "
                                        "more than its recovery heals in one turn.", {"wall": r.name, "member": m}, role="why"))
        else:
            unbroken.append(r.name)
            typed.append(Fact("damage", f"Nothing on your team does over half of {mon(r.name, False)}'s HP in one hit, so "
                                        "it can heal off your attacks.", {"wall": r.name}, role="why"))
        s = likely_set(r.name, fmt)
        if s and s.get("ability") == "Unaware":
            typed.append(Fact("rule", f"{cap(mon(r.name, False))} has Unaware, so it ignores your stat boosts from moves "
                                      "like Swords Dance.", {"wall": r.name}))
    said = (f"Against stall, {join(mon(b, True) for b in sorted(breakers))} {'breaks' if len(breakers) == 1 else 'break'} "
            f"through {len(rows) - len(unbroken)} of the {len(rows)} common walls with one hit over half their HP"
            if breakers else f"Against stall, nothing on your team does over half of any common wall's HP in one hit")
    said += (f"; nothing does that to {join(mon(n, False) for n in unbroken)}." if unbroken and breakers else ".")
    for f in typed:
        if f.role == "why" and unbroken and f.data.get("wall") not in unbroken:
            f.role = "context"
    return Verdict("archetype", f"{len(rows) - len(unbroken)}/{len(rows)}", said, [f.text for f in typed],
                   persona="strategy", plain=said, typed=typed)


def _hazards(plan, dex):
    """Hazard stacking: the team's own removal, Boots and Stealth Rock damage, and the top hazard setters' matchups."""
    team, fmt = plan.team or {}, plan.format_id
    from metamatch.engine.moves import REMOVAL
    removers = [p["Pokemon"] for p in team.values() if {m["name"] for m in p.get("Moves", [])} & set(REMOVAL)]
    boots = [p["Pokemon"] for p in team.values() if p.get("Item") == "Heavy-Duty Boots"]
    typed = [Fact("set", f"Hazard removal on your team: {join(mon(n, True) for n in removers) or 'none'}.",
                  {"removers": removers}, role="why"),
             Fact("set", f"Holding Heavy-Duty Boots: {join(mon(n, True) for n in boots) or 'none'}.", {"boots": boots})]
    # The same numbers as the Coach Guide's hazard plan (Boots and Magic Guard take nothing)
    from metamatch.engine.hazards import member_hazards
    for m in (member_hazards(p) for p in team.values()):
        if m["rocks"] >= 25:
            typed.append(Fact("damage", f"Stealth Rock takes {m['rocks']:g}% of your {m['name']}'s HP "
                                        "each time it switches in.", {"member": m["name"]}, role="why"))
    from metamatch.engine.threat_board import top_threats
    setters = []
    for name, _ in top_threats(fmt, n=30):
        _, entry = chaos_entry(name, fmt)
        total = sum((entry or {}).get("Abilities", {}).values()) or 1
        if entry and (entry["Moves"].get("stealthrock", 0) + entry["Moves"].get("spikes", 0)) / total >= 0.5:
            setters.append(name)
        if len(setters) == 4:
            break
    for r in _rows(team, setters, fmt):
        typed.append(Fact("matchup", f"{cap(join(mon(a, True) for a in r.answers))} "
                                     f"{'beats' if len(r.answers) == 1 else 'beat'} {mon(r.name, False)}, a common hazard "
                                     "setter, one on one." if r.answers else
                                     f"Nobody on your team beats {mon(r.name, False)}, a common hazard setter, one on one.",
                          {"opponent": r.name, "answers": r.answers}))
    said = (f"Against hazard stacking, your hazard removal is {join(mon(n, True) for n in removers)}" if removers
            else "Against hazard stacking, your team has no hazard removal")
    said += f", and {len(boots)} of your Pokemon hold Heavy-Duty Boots."
    return Verdict("archetype", "hazards", said, [f.text for f in typed], persona="strategy", plain=said, typed=typed)


WEATHER_KEYS = ("rain", "sun", "sand", "snow")
# Synergy rule texts are written about one member ("Slush Rush doubles its Speed"); on their own they need a subject
HOLDER_RE = re.compile(r"\bits\b")


def solve_weather(plan, dex, game):
    """"How do I use weather on my team": the team's own weather from the same synergy read the Coach Guide uses
    (setters, the members that gain and by how much, drawbacks), or, when it runs none, the setters it has with
    nothing to gain from them, and what ladder teams of the asked weather pair together."""
    from metamatch.engine import calc, synergy
    team = plan.team
    asked = plan.archetype if plan.archetype in WEATHER_KEYS else None
    engines = [e for e in synergy.team_engines(team, plan.format_id, measure=calc.available())
               if e.key in WEATHER_KEYS and (asked is None or e.key == asked)]
    typed = []
    full = [e for e in engines if e.setters and any(u.major for u in e.users)]
    half = [e for e in engines if not e.setters]
    if full:
        said = f"Your team is built around {join(e.label.lower() for e in full)}: " + \
            join(synergy.describe(e) for e in full) + "."
        for e in full:
            for u in e.users:
                if u.major:
                    line = synergy.headline(e, u)
                    line = (line.replace(", it ", f", {mon(u.name, True)} ", 1) if ", it " in line
                            else f"{cap(mon(u.name, True))}: {line[:1].lower()}{line[1:]}")
                    typed.append(Fact("synergy", f"{line}.",
                                      {"engine": e.key, "user": u.name}, role="why"))
            typed += [Fact("synergy", d.rstrip(".") + ".", {"engine": e.key}) for d in e.drawbacks[:2]]
            if e.ladder:
                typed.append(Fact("usage", e.ladder + ".", {"engine": e.key}))
    elif half:
        said = cap(join(synergy.describe(e) for e in half)) + "."
        for e in half:
            if e.partners:
                typed.append(Fact("usage", f"Ladder players set {e.label.lower()} for it with {join(e.partners)}.",
                                  {"engine": e.key, "partners": e.partners}, role="why"))
    else:
        found = []
        for key in WEATHER_KEYS:
            if asked and key != asked:
                continue
            for s in synergy._setters(team, synergy.CONDITIONS[key], users_present=True):
                found.append((key, s))
        if found:
            setters = join(f"{mon(s['name'], True)} sets {key} with {join(s['how'])}" for key, s in found)
            said = f"Your team doesn't build around weather: {setters}, but nothing on your team gains from it."
        else:
            said = f"Your team runs no {asked or 'weather'}: nothing on it sets {asked or 'any weather'}."
        ladder = _data().get(plan.format_id, {})
        if not asked and not found:
            kinds = [(k, ladder[k]) for k in WEATHER_KEYS if ladder.get(k, {}).get("setters")]
            if kinds:
                typed.append(Fact("usage", "Ladder weather teams here run " + join(
                    f"{k} ({join(n for n, _ in r['setters'][:2])})" for k, r in kinds) + ".",
                    {"weathers": [k for k, _ in kinds]}, role="why"))
        roster = ladder.get(asked) if asked else None
        if roster:
            setters = join(n for n, _ in roster["setters"][:2])
            partners = join(n for n, *_ in roster["partners"][:4])
            typed.append(Fact("usage", f"Ladder {asked} teams pair {setters} with {partners}.",
                              {"setters": roster["setters"], "partners": roster["partners"]}, role="why"))
        for key in ([asked] if asked else sorted({k for k, _ in found})):
            rules = [HOLDER_RE.sub("the holder's", r.text) for r in synergy.CONDITIONS[key]["abilities"].values()
                     if r.major and not r.generic][:2]
            rules += [r.text for r in synergy.CONDITIONS[key]["moves"].values() if r.major and not r.generic][:1]
            if rules:
                typed.append(Fact("rule", f"In {key}: {join(rules)}.", {"weather": key}, role="why"))
    facts = [f.text for f in typed]
    return Verdict("weather", "yes" if full else "no", said, facts, persona="strategy", plain=said, typed=typed)


SOLVERS = {"archetype": solve_archetype, "weather": solve_weather}
