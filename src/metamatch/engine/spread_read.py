"""
Reading a spread backwards: what a member's EVs (Champions stat points) and nature buy against this month's meta,
and the smallest respread that turns a close Threat Board loss into a win.

  * speed:   the fastest common ladder Speed it outspeeds that it would not outspeed without Speed investment
  * survive: hits from the top threats it always lives that an unbulky spread might not
  * ko:      knockouts its attacking investment guarantees
  * waste:   investment that changes nothing: a remainder that adds no stat point, Speed past the last benchmark it
             needs, an attacking stat no move uses, budget left unspent

Fixes: for each Threat Board loss that is one step from a win (it nearly outspeeds, nearly lives one more hit, or
nearly needs one hit fewer), the least investment moved into one stat (same nature, or a nature that raises it) that
wins that matchup, taken from unspent budget or one other stat. A fix is kept only when the member's whole row is
rerun and nothing it beats or trades evenly with gets worse.
"""
from dataclasses import dataclass, field

from metamatch import config
from metamatch.engine import mechanics
from metamatch.engine.briefing import _verdict, exchange
from metamatch.engine.dex import dex_for_format
from metamatch.engine.sets import NATURE_EFFECT, _parse_spread, calc_spec, likely_set, speed_spreads
from metamatch.engine.solvers import user_spec
from metamatch.engine.spread_lab import LABELS, NATURES, NEUTRAL, STATS, _budget, _first_ok

N_SPEED = 25          # Pokemon whose common Speeds count as benchmarks
N_HITS = 12           # top threats whose hits and bulk are read (the Threat Board's rows)
MIN_SPEED_SHARE = 0.1  # a Speed counts as common once this share of a Pokemon's sets run it
NOT_ATTACK = {"Body Press", "Foul Play"}   # physical moves whose damage doesn't come from the user's Attack
WORDS = {"hp": "HP", "atk": "Attack", "def": "Defense", "spa": "Sp. Atk", "spd": "Sp. Def", "spe": "Speed"}
MAX_FIX_LOSSES = 4    # close losses tried per member, most used threat first


@dataclass
class Line:
    kind: str           # "speed", "survive", "ko" or "waste"
    text: str           # "Outspeeds Jolly Garchomp"
    detail: str = ""    # "333 vs 332 Speed"
    target: str = ""    # the other Pokemon, for its sprite
    weight: float = 0.0


@dataclass
class Fix:
    member: str
    threat: str
    nature: str
    evs: dict                         # the full new spread, calc stat keys
    old_nature: str
    old_evs: dict
    stat: str                         # the stat that gains
    amount: int                       # investment moved into it
    source: str = ""                  # "free", a stat key, or "" for a nature swap alone
    also: list = field(default_factory=list)   # other threats it now beats
    text: str = ""


def unit(game, n=2):
    if game == "champions":
        return "stat point" if n == 1 else "stat points"
    return "EV" if n == 1 else "EVs"


def _step(game):
    return 1 if game == "champions" else 4


def _neutral_for(nature, stats):
    """`nature` unless it raises one of `stats`, then a neutral one: the same set without that investment."""
    up = NATURE_EFFECT.get(nature or "", (None, None))[0]
    return NEUTRAL if up in stats else (nature or NEUTRAL)


def _without(spec, stats):
    """The spec with no investment in `stats` and no nature boost to them."""
    out = dict(spec)
    out["evs"] = {k: (0 if k in stats else v) for k, v in (spec.get("evs") or {}).items()}
    out["nature"] = _neutral_for(spec.get("nature"), stats)
    return out


def _damaging(moves, dex):
    return [m for m in moves if (dex.move(m) or {}).get("category") in ("Physical", "Special")]


def _uses(p, dex):
    """{'atk', 'spa'}: the attacking stats the member's moves draw on."""
    out = set()
    for m in p.get("Moves", []):
        cat = (dex.move(m["name"]) or {}).get("category") or m.get("category")
        if cat == "Physical" and m["name"] not in NOT_ATTACK:
            out.add("atk")
        elif cat == "Special":
            out.add("spa")
    return out


def _any_move(p, dex):
    return next((dex.move_name(m["name"]) for m in p.get("Moves", []) if dex.move_name(m["name"])), None) \
        or next(iter(dex.move_data))


# Speed benchmarks

def _speed_label(name, raw, spe, cap):
    """'Jolly Garchomp' for a Speed nature at full Speed, 'max Speed Adamant Garchomp', 'uninvested Garchomp'..."""
    nature, evs = _parse_spread(raw)
    up, down = NATURE_EFFECT.get(nature, (None, None))
    if evs["spe"] >= cap and up == "spe":
        return f"{nature} {name}"
    if evs["spe"] >= cap and down != "spe":
        return f"max Speed {nature} {name}"
    if evs["spe"] == 0 and down == "spe":
        return f"min Speed {name}"
    if evs["spe"] == 0 and up != "spe":
        return f"uninvested {name}"
    return f"{name} at {spe} Speed"


def speed_marks(format_id, n=N_SPEED):
    """[(speed, label, name, weight)] for every common Speed among the format's top `n`, plus the usual Speed with
    Choice Scarf for a Pokemon that often holds one."""
    from metamatch.engine.threat_board import top_threats
    _, cap = _budget(config.format_game(format_id))
    out = []
    for name, usage in top_threats(format_id, n=n):
        groups = speed_spreads(name, format_id)
        for spe, spreads in groups.items():
            share = sum(s for _, s in spreads)
            if share >= MIN_SPEED_SHARE:
                raw = max(spreads, key=lambda x: x[1])[0]
                out.append((spe, _speed_label(name, raw, spe, cap), name, usage * share))
        s = likely_set(name, format_id) if groups else None
        if s and s.get("scarf_share", 0) >= MIN_SPEED_SHARE and s.get("speeds"):
            out.append((int(s["speeds"][0][0] * 1.5), f"Choice Scarf {s['name']}", s["name"], usage * s["scarf_share"]))
    return out


def speed_floor(speed, marks):
    """The least Speed that still clears (or ties) every benchmark `speed` clears or ties."""
    return max([m[0] + 1 for m in marks if m[0] < speed] + [speed for m in marks if m[0] == speed], default=0)


def _speed_lines(p, spec, game, dex, marks, format_id):
    from metamatch.engine.speed_board import speed_curve
    move = _any_move(p, dex)
    mine = mechanics.final_speed(spec, game, move)
    plain = mechanics.final_speed(_without(spec, {"spe"}), game, move)
    if not mine or not plain or mine <= plain:
        return []
    gained = [m for m in marks if plain <= m[0] < mine]
    ties = [m for m in marks if m[0] == mine]
    lines = []
    if gained:
        top = max(gained, key=lambda m: (m[0], m[3]))
        others = len({m[2] for m in gained}) - 1
        more = f", and {others} more of the top {N_SPEED} it would not outspeed uninvested" if others > 0 else ""
        lines.append(Line("speed", f"Outspeeds {top[1]}", f"{mine} vs {top[0]} Speed{more}", top[2], 1.0 + top[3]))
    # Speed investment past what the benchmarks need: the least that still clears every one it clears now
    invested = (spec.get("evs") or {}).get("spe", 0)
    if invested <= 0:
        return lines
    need = max([m[0] + 1 for m in gained] + [mine for m in ties if plain < m[0]], default=0)
    curve = speed_curve(p, format_id)
    own = (curve or {}).get("own") or []
    least = next((v for v, s in own if s >= need), None) if need else 0
    if least is None:
        return lines
    spare = invested - least
    if spare >= 2 * _step(game):
        top = max(gained, key=lambda m: m[0])[1] if gained else ""
        why = (f"With {least} it still outspeeds {top}" if gained and least
               else f"Its {spec.get('nature')} nature alone outspeeds {top}" if gained
               else f"No common Speed sits between {plain} and {mine}")
        lines.append(Line("waste", f"{spare} Speed {unit(game, spare)} do nothing", why, weight=0.5))
    return lines


# Hits it lives and knockouts it secures

def _hits(result, attacker, defender, move, game, roll):
    return mechanics.hits_to_ko(result, attacker, defender, move, game=game, roll=roll) if result else None


def _times(n):
    return {1: "", 2: " twice", 3: " three times"}.get(n, f" {n} times")


def _hit_lines(p, spec, game, dex, threats):
    """Survive and knockout lines against the top threats' most common sets, in one batch of calcs."""
    from metamatch.engine import calc
    bulk = _without(spec, {"hp", "def", "spd"})
    used = _uses(p, dex)
    offense = {"Physical": _without(spec, {"atk"}), "Special": _without(spec, {"spa"})}
    mine_moves = _damaging([m["name"] for m in p.get("Moves", [])], dex)
    reqs, keys = [], []
    for name, usage, s in threats:
        theirs = calc_spec(s)
        for move in _damaging([m for m, _ in s["moves"]], dex):
            for variant, d in (("now", spec), ("bare", bulk)):
                reqs.append({"game": game, "attacker": theirs, "defender": d, "move": move})
                keys.append(("in", name, move, variant))
        for move in mine_moves:
            cat = (dex.move(move) or {}).get("category")
            if (cat == "Physical" and "atk" not in used) or move in NOT_ATTACK:
                continue
            for variant, a in (("now", spec), ("bare", offense[cat])):
                reqs.append({"game": game, "attacker": a, "defender": theirs, "move": move})
                keys.append(("out", name, move, variant))
    got = dict(zip(keys, calc.calculate_many(reqs))) if reqs else {}
    lines = []
    for name, usage, s in threats:
        theirs = calc_spec(s)
        best_in, best_out = None, None
        for move in _damaging([m for m, _ in s["moves"]], dex):
            now, bare = got.get(("in", name, move, "now")), got.get(("in", name, move, "bare"))
            if not now or not bare:
                continue
            # Lives k hits for sure when even the highest rolls need more than k
            k_now, k_bare = _hits(now, theirs, spec, move, game, 1), _hits(bare, theirs, bulk, move, game, 1)
            if k_bare and k_bare <= 2 and (k_now is None or k_now > k_bare):
                if not best_in or now["percent"][1] > best_in[1]["percent"][1]:
                    best_in = (move, now, k_bare, bare)
        for move in mine_moves:
            now, bare = got.get(("out", name, move, "now")), got.get(("out", name, move, "bare"))
            if not now or not bare:
                continue
            cat = (dex.move(move) or {}).get("category")
            k_now, k_bare = _hits(now, spec, theirs, move, game, 0), _hits(bare, offense[cat], theirs, move, game, 0)
            if k_now and k_now <= 2 and (k_bare is None or k_bare > k_now):
                if not best_out or k_now < best_out[2] or (k_now == best_out[2] and now["percent"][0] > best_out[1]["percent"][0]):
                    best_out = (move, now, k_now)
        if best_in:
            move, r, k, bare = best_in
            lines.append(Line("survive", f"Survives {name}'s {move}{_times(k)}",
                              f"Takes {r['percent'][0]:g} to {r['percent'][1]:g}%, up to {bare['percent'][1]:g}% without bulk",
                              name, usage * (1.0 if k == 1 else 0.6)))
        if best_out:
            move, r, k = best_out
            lines.append(Line("ko", f"{'OHKOs' if k == 1 else '2HKOs'} {name} with {move}",
                              f"{r['percent'][0]:g} to {r['percent'][1]:g}% every time", name, usage * (1.1 if k == 1 else 0.8)))
    return lines


# Investment that does nothing

def _waste_lines(p, spec, game, dex):
    evs = spec.get("evs") or {}
    budget, _ = _budget(game)
    lines = []
    if game != "champions":
        odd = {k: v % 4 for k, v in evs.items() if v % 4}
        if odd:
            n = sum(odd.values())
            k, r = next(iter(odd.items()))
            lines.append(Line("waste", f"{n} {unit(game, n)} add no stat point",
                              f"{evs[k]} {LABELS[k]} gives the same stat as {evs[k] - r}", weight=0.4))
    used = _uses(p, dex)
    for stat, word in (("atk", "physical"), ("spa", "special")):
        if evs.get(stat, 0) > 0 and stat not in used:
            n = evs[stat]
            lines.append(Line("waste", f"{n} {LABELS[stat]} {unit(game, n)} do nothing",
                              f"No {word} move draws on {WORDS[stat]}", weight=0.9))
    spent = sum(v - (v % 4 if game != "champions" else 0) for v in evs.values())
    free = budget - spent
    if free >= _step(game):
        lines.append(Line("waste", f"{free} {unit(game, free)} unspent", f"{spent} of {budget} in use", weight=0.8))
    return lines


def _pick(lines, n=4):
    """The 2 to 4 lines that say the most: the Speed benchmark, the strongest hits, then what does nothing."""
    speed = [l for l in lines if l.kind == "speed"]
    # At most two of a kind, so a bulky member's card isn't four lines of hits it lives
    gains = sorted([l for kind in ("survive", "ko") for l in sorted((l for l in lines if l.kind == kind),
                                                                    key=lambda l: -l.weight)[:2]], key=lambda l: -l.weight)
    waste = sorted((l for l in lines if l.kind == "waste"), key=lambda l: -l.weight)
    keep = speed[:1] + gains[:max(1, n - len(speed[:1]) - min(1, len(waste)))]
    keep += waste[:n - len(keep)]
    return keep[:n]


def team_threats(team, format_id, n=N_HITS):
    """(name, usage, likely set) for the board's top threats (members left out)."""
    from metamatch.engine.threat_board import member_names, top_threats
    exclude = member_names(team) + [p.get("Forme") for p in team.values()]
    out = []
    for name, usage in top_threats(format_id, exclude=exclude, n=n):
        s = likely_set(name, format_id)
        if s:
            out.append((s["name"], usage, s))
    return out


def read_member(p, format_id, threats, marks):
    """The 2 to 4 most telling lines about one member's spread ([] without the calc or dex)."""
    dex = dex_for_format(format_id)
    if not dex:
        return []
    game = config.format_game(format_id)
    spec = user_spec(p, game)
    lines = _speed_lines(p, spec, game, dex, marks, format_id) + _hit_lines(p, spec, game, dex, threats)
    lines += _waste_lines(p, spec, game, dex)
    return _pick(lines)


def read_team(team, format_id):
    """{member: [Line]} for every member."""
    threats = team_threats(team, format_id)
    marks = speed_marks(format_id)
    return {p["Pokemon"]: read_member(p, format_id, threats, marks) for p in team.values()}


# One click fixes

def respec(p, game, nature, evs):
    """A copy of team member `p` with a new nature and spread (calc stat keys)."""
    out = dict(p)
    out["Nature"] = nature
    spread = {LABELS[k]: v for k, v in evs.items() if v}
    if game == "champions":
        out["SP"] = spread
    else:
        out["EVs"] = spread
    return out


def _levers(n, p, dex):
    """Stats where a little more investment could flip this loss, cheapest guess first."""
    k1, k2, fast = n.get("to_ko"), n.get("to_be_koed"), (n.get("outspeeds") or 0) >= 0.5
    if not k1 or not k2:
        return []
    out = []
    if k1 == k2 and not fast:
        out.append("spe")
    if k2 + 1 > k1 or (k2 + 1 == k1 and fast):
        hits = n.get("hits") or []
        cat = hits[0][3] if hits else None
        out += ["hp"] + (["def"] if cat == "Physical" else ["spd"] if cat == "Special" else [])
    if k1 >= 2 and (k1 - 1 < k2 or (k1 - 1 == k2 and fast)):
        out += sorted(_uses(p, dex))
    return list(dict.fromkeys(out))


def _natures(nature, stat, p, dex):
    """The member's nature, then natures raising `stat` (keeping its lowered stat, or lowering an unused attack)."""
    out = [nature]
    if stat == "hp":
        return out
    up, down = NATURE_EFFECT.get(nature, (None, None))
    if up == stat:
        return out
    dumps = ([down] if down and down != stat else []) + [s for s in ("atk", "spa") if s not in _uses(p, dex)]
    for minus in dumps:
        if minus != stat and (stat, minus) in NATURES:
            out.append(NATURES[(stat, minus)])
    return list(dict.fromkeys(out))


class _Search:
    def __init__(self, team, format_id, rows, max_move=None):
        self.format_id = format_id
        self.game = config.format_game(format_id)
        self.dex = dex_for_format(format_id)
        self.budget, self.cap = _budget(self.game)
        self.step = _step(self.game)
        self.max_move = max_move or (8 if self.game == "champions" else 64)
        self.rows = rows
        self.sets = {r["name"]: likely_set(r["name"], format_id) for r in rows}
        self.marks = speed_marks(format_id)

    def speed(self, p):
        return mechanics.final_speed(user_spec(p, self.game), self.game, _any_move(p, self.dex))

    def verdict(self, p, threat):
        s = self.sets.get(threat)
        x = exchange(p, s, self.game, self.dex) if s else None
        return _verdict(x) if x else None

    def member(self, p):
        name = p["Pokemon"]
        spec = user_spec(p, self.game)
        evs = {k: (spec.get("evs") or {}).get(k, 0) for k in STATS}
        nature = spec.get("nature") or NEUTRAL
        base = {r["name"]: (r["cells"].get(name) or {}).get("verdict") for r in self.rows}
        self.floor = speed_floor(self.speed(p) or 0, self.marks)
        losses = [r for r in self.rows if (r["cells"].get(name) or {}).get("verdict") in ("lose", "even")
                  and (r["cells"][name].get("n"))]
        tried = 0
        for r in sorted(losses, key=lambda r: -r["usage"]):
            levers = _levers(r["cells"][name]["n"], p, self.dex)
            if not levers:
                continue
            tried += 1
            if tried > MAX_FIX_LOSSES:
                break
            for stat in levers:
                fix = self.lever(p, name, r["name"], stat, nature, evs, base)
                if fix:
                    return fix
        return None

    def lever(self, p, name, threat, stat, nature, evs, base):
        limit = min(self.max_move, self.cap - evs[stat])
        for new_nature in _natures(nature, stat, p, self.dex):
            amounts = list(range(0, max(limit, 0) + 1, self.step))
            if not amounts or (new_nature == nature and limit < self.step):
                continue

            def wins(a, new_nature=new_nature):
                trial = dict(evs, **{stat: evs[stat] + a})
                return self.verdict(respec(p, self.game, new_nature, trial), threat) == "win"
            i = _first_ok(amounts, wins)
            if i is None:
                continue
            amount = amounts[i]
            for source, trial in self.sources(p, evs, stat, amount):
                fix = self.check(p, name, threat, new_nature, trial, base)
                if fix:
                    fix.update(stat=stat, amount=amount, source=source if amount else "", nature=new_nature)
                    return Fix(member=name, threat=threat, old_nature=nature, old_evs=evs, evs=trial, **fix)
        return None

    def sources(self, p, evs, stat, amount):
        """(source, spread) for each way to find `amount` more for `stat`: unspent budget first, then one other stat
        (an attacking stat no move uses first, then the biggest)."""
        if amount == 0:
            yield "", dict(evs)
            return
        free = self.budget - sum(v - (v % 4 if self.game != "champions" else 0) for v in evs.values())
        free -= free % self.step
        if free >= amount:
            yield "free", dict(evs, **{stat: evs[stat] + amount})
            return
        need = amount - max(free, 0)
        unused = [s for s in ("atk", "spa") if s not in _uses(p, self.dex)]
        donors = sorted((s for s in STATS if s != stat and evs[s] >= need), key=lambda s: (s not in unused, -evs[s]))
        for s in donors[:4]:
            yield s, dict(evs, **{stat: evs[stat] + amount, s: evs[s] - need})

    def check(self, p, name, threat, nature, trial, base):
        """The fix's details when it wins `threat` and nothing the member beats or ties now gets worse, else None."""
        q = respec(p, self.game, nature, trial)
        if self.verdict(q, threat) != "win":
            return None
        # Every common Speed it outspeeds now, Choice Scarf ones included, it still outspeeds
        if self.floor and (self.speed(q) or 0) < self.floor:
            return None
        also = []
        for other, was in base.items():
            if other == threat or was is None:
                continue
            now = self.verdict(q, other)
            if (was == "win" and now != "win") or (was == "even" and now == "lose"):
                return None
            if was != "win" and now == "win":
                also.append(other)
        return {"also": also}


def fix_how(fix, game):
    """What to change, in words: 'Move 12 EVs from HP to Speed', 'Swap to Jolly and put 8 unspent EVs into Speed'."""
    n, swap = fix.amount, fix.nature != fix.old_nature
    if not n:
        return f"Swap to {'an' if fix.nature[0] in 'AEIOU' else 'a'} {fix.nature} nature"
    where = (f"put {n} unspent {unit(game, n)} into {WORDS[fix.stat]}" if fix.source == "free"
             else f"move {n} {unit(game, n)} from {WORDS[fix.source]} to {WORDS[fix.stat]}")
    return f"Swap to {fix.nature} and {where}" if swap else where[0].upper() + where[1:]


def fix_text(fix, game):
    """'Move 12 EVs from HP to Speed: Garchomp beats Dragapult too. Nothing it beats now loses.'"""
    beats = [fix.threat] + fix.also
    names = beats[0] if len(beats) == 1 else ", ".join(beats[:-1]) + " and " + beats[-1]
    return f"{fix_how(fix, game)}: {fix.member} beats {names} too. Nothing it beats now loses."


def find_fixes(team, format_id, rows, max_move=None):
    """{member: Fix} for members with a close Threat Board loss a small respread wins. `rows`: the Threat Board as
    plain dicts (tabs/tab_threats._board), read only."""
    if not rows or not dex_for_format(format_id):
        return {}
    search = _Search(team, format_id, rows, max_move)
    out = {}
    for p in team.values():
        fix = search.member(p)
        if fix:
            fix.text = fix_text(fix, search.game)
            out[p["Pokemon"]] = fix
    return out


def spread_words(nature, evs, game):
    """'Jolly 252 Atk / 4 SpD / 252 Spe' (stat points end in ' SP')."""
    parts = " / ".join(f"{v} {LABELS[k]}" for k, v in evs.items() if v)
    return f"{nature} {parts}{' SP' if parts and game == 'champions' else ''}" if parts else f"{nature}, no investment"
