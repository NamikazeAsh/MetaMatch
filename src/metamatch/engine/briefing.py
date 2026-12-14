"""
One on one exchanges between a team member and an opposing set, from the damage calc: the best hits each way, the
hits to KO (Sturdy, Sash and Disguise aware), the finishing priority and who wins. The chat solvers, Threat Board,
Team Completer and build answers all read them from here, along with the team's shared weaknesses.
"""
import math

from metamatch.engine import calc, mechanics
from metamatch.engine.sets import calc_spec
from metamatch.engine.solvers import user_spec
from metamatch.type_chart import TYPE_CHART


def _mult(x):
    return f"{x:g}x"


def team_weaknesses(team):
    """Attack types that hit at least two members super effectively and more members than resist them."""
    lines = []
    for atk_type in TYPE_CHART:
        weak, resist = [], []
        for p in team.values():
            mult = p.get("Damage From", {}).get(atk_type.lower(), 1.0)
            if mult >= 2.0:
                weak.append(f"{p['Pokemon']} ({_mult(mult)})")
            elif mult <= 0.5:
                resist.append(f"{p['Pokemon']} ({'immune' if mult == 0 else _mult(mult)})")
        if len(weak) >= 2 and len(weak) > len(resist):
            lines.append(f"{atk_type}: weak {', '.join(weak)}; resisted by {', '.join(resist) or 'nobody'}.")
    return lines


def best_hits(user_pokemon, opp_set, game, dex, n=2, field=None, mine_extra=None):
    """
    (dealt, taken): the user's and the opponent's n strongest damaging moves as (move, calc result)
    pairs, strongest first. None when the calc is unavailable. `field`: calc field such as {"weather": "Rain"}.
    `mine_extra`: calc options laid over the member's spec, such as {"hpPercent": 87.5} after Stealth Rock.
    """
    mine = {**user_spec(user_pokemon, game), **(mine_extra or {})}
    opp_spec = calc_spec(opp_set)
    user_moves = [m['name'] for m in user_pokemon.get('Moves', []) if m.get('category') not in (None, 'Status')]
    opp_moves = [m for m, _ in opp_set['moves'] if (dex.move(m) or {}).get('category') not in (None, 'Status')]

    extra = {"field": field} if field else {}
    requests = ([{"game": game, "attacker": mine, "defender": opp_spec, "move": m, **extra} for m in user_moves]
                + [{"game": game, "attacker": opp_spec, "defender": mine, "move": m, **extra} for m in opp_moves])
    results = calc.calculate_many(requests)
    if not any(results):
        return None

    def best(pairs, defender_name):
        pairs = list(pairs)
        hits = [(m, r) for m, r in pairs if r and r['range'][1] > 0]
        # The calc can't run moves that take half the target's HP (Ruination, Super Fang, Nature's Madness): add them
        # as chip worth half of full HP, using the defender's HP from any other result in the same direction
        stats = next((r for _, r in pairs if r and r.get("defender_stats")), None)
        for m, r in pairs:
            if m in HALF_HP_MOVES and stats and not (r and r['range'][1] > 0) and _half_hp_lands(m, defender_name, dex):
                hp = stats["defender_stats"]["hp"]
                hits.append((m, {"range": [hp // 2, hp // 2], "percent": [50.0, 50.0], "ko": "",
                                 "desc": f"{m} takes half of the target's current HP", "half_hp": True,
                                 "defender_stats": stats["defender_stats"], "attacker_speed": stats.get("attacker_speed")}))
        return sorted(hits, key=lambda x: x[1]['percent'][1], reverse=True)[:n]

    return (best(zip(user_moves, results[:len(user_moves)]), opp_spec["name"]),
            best(zip(opp_moves, results[len(user_moves):]), mine["name"]))


HALF_HP_MOVES = {"Ruination", "Super Fang", "Nature's Madness"}


def _half_hp_lands(move, defender_name, dex):
    """Super Fang is a Normal move, so Ghosts are immune; Ruination and Nature's Madness hit everything."""
    if move != "Super Fang":
        return True
    species = dex.species(defender_name) if dex else None
    return "Ghost" not in (species or {}).get("types", [])


def _hits_to_ko(result):
    """Hits needed at the lowest roll, or None when the move does no damage."""
    lo = result["percent"][0] if result else 0
    return math.ceil(100 / lo) if lo > 0 else None


def _kill_priority(pairs, k, attacker, defender, dex):
    """(priority, move) of the strongest priority bracket that can land the k-th, killing hit."""
    if not pairs or k is None:
        return 0, None
    best = pairs[0][1]
    hp = best.get("defender_cur_hp") or best["defender_stats"]["hp"]
    effect = mechanics.survival_effect(best, attacker, defender, pairs[0][0], full_hp=hp >= best["defender_stats"]["hp"])
    before = mechanics._total(best, k - 1, effect)[0] if k > 1 else 0
    top = (0, None)
    for move, r in pairs:
        pri = mechanics.move_priority(move, dex, attacker, turn=k)
        first_hit = mechanics._total(r, 1, effect if k == 1 else None)[0]
        if pri > top[0] and before + first_hit >= hp:
            top = (pri, move)
    return top


WEATHER_SPEED = {("Swift Swim", "Rain"): True, ("Chlorophyll", "Sun"): True, ("Sand Rush", "Sand"): True,
                 ("Slush Rush", "Snow"): True}


def _race(pairs, attacker, defender, game, roll=0, field=None):
    """Hits for the attacker's best plain attack to KO from full HP, at the lowest roll (roll=0, guaranteed) or the
    highest (roll=1). A half HP move (Ruination) can open: one use, then the plain attack only needs the other half,
    which counts when that is quicker. None when nothing can KO."""
    plain = _plain(pairs)
    if not plain:
        return None
    move, best = plain
    n = mechanics.hits_to_ko(best, attacker, defender, move, game=game, roll=roll, field=field)
    if any(r.get("half_hp") for _, r in pairs) and best["range"][roll] > 0:
        hp = best.get("defender_cur_hp") or best["defender_stats"]["hp"]
        combo = 1 + math.ceil((hp - hp // 2) / best["range"][roll])
        n = min(n, combo) if n else combo
    return n


def _plain(pairs):
    """The strongest attack that is not a half HP move: the one a knockout count is built on."""
    return next(((m, r) for m, r in pairs or [] if not r.get("half_hp")), None)


def exchange(p, opp_set, game, dex, field=None, mine_extra=None):
    """
    One on one numbers for a team member vs an opponent set: speed share (Choice Scarf mixed in at its
    usage share), best hit each way, hits to KO each way (Sturdy, Sash and Disguise aware) and the
    priority each side can finish with. None when the calc is unavailable.
    """
    hits = best_hits(p, opp_set, game, dex, n=4, field=field, mine_extra=mine_extra)
    if hits is None:
        return None
    dealt, taken = hits
    mine, theirs = {**user_spec(p, game), **(mine_extra or {})}, calc_spec(opp_set)
    speeds = opp_set.get("speeds") or []
    # A weather Speed ability (Swift Swim in rain, Chlorophyll in sun...) doubles the opponent's Speed under its weather
    if field and WEATHER_SPEED.get((opp_set.get("ability") or "", (field or {}).get("weather"))):
        speeds = [(s * 2, share) for s, share in speeds]
    # Final Speed from the same calc call the damage came from, so it matches the chat speed solver
    user_speed = next((r.get("attacker_speed") for _, r in dealt), None) or p.get("Speed", 0)
    to_ko = _race(dealt, mine, theirs, game, field=field)
    to_be_koed = _race(taken, theirs, mine, game, field=field)
    return {
        "name": p["Pokemon"],
        "speed": user_speed,
        "outspeeds": mechanics.scarf_adjusted_share(user_speed, speeds, opp_set.get("scarf_share", 0.0),
                                                     opp_set.get("booster_share", 0.0)),
        "ties": mechanics.scarf_adjusted_tie(user_speed, speeds, opp_set.get("scarf_share", 0.0),
                                             opp_set.get("booster_share", 0.0)),
        "dealt": dealt[0] if dealt else None,
        "taken": taken[0] if taken else None,
        "taken_all": taken,   # every damaging hit of the opponent's set on the member, strongest first
        "to_ko": to_ko,
        "to_be_koed": to_be_koed,
        # Best case counts (highest roll) and the attacks they rest on, for "in 3 or 4 hits" in the chat's facts
        "to_ko_best": _race(dealt, mine, theirs, game, roll=1, field=field),
        "to_be_koed_best": _race(taken, theirs, mine, game, roll=1, field=field),
        "dealt_ko_move": _plain(dealt),
        "taken_ko_move": _plain(taken),
        "half_hp": [m for m, r in taken if r.get("half_hp")],
        "half_hp_mine": [m for m, r in dealt if r.get("half_hp")],
        "priority": _kill_priority(dealt, to_ko, mine, theirs, dex),
        "opp_priority": _kill_priority(taken, to_be_koed, theirs, mine, dex),
    }


def _verdict(x):
    """'win', 'lose' or 'even' for a one on one exchange, ignoring switching and setup."""
    mine, theirs = x["to_ko"], x["to_be_koed"]
    if mine is None:
        return "lose" if theirs else "even"
    if theirs is None:
        return "win"
    # On the turn both would land the KO, the higher priority finisher moves first, then Speed
    pri, opp_pri = x.get("priority", (0, None))[0], x.get("opp_priority", (0, None))[0]
    faster = pri > opp_pri or (pri == opp_pri and x["outspeeds"] >= 0.5)
    if mine < theirs or (mine == theirs and faster):
        return "win"
    if theirs == 1 or mine > theirs or (mine == theirs and not faster):
        return "lose"
    return "even"


def _hko(n):
    return "OHKO" if n == 1 else f"{n}HKO" if n else "no KO"


def _hit(pair):
    move, r = pair
    lo, hi = r["percent"]
    return f"{move} {lo:g}-{hi:g}%"


def _reason(x):
    """'faster; Earthquake 69-82% (2HKO); takes Iron Head 43-51% (3HKO)'"""
    share = x["outspeeds"]
    speed = ("speed tie" if x.get("ties", 0) >= 0.95 else "faster" if share >= 0.95 else "slower" if share + x.get("ties", 0) <= 0.05
             else f"faster than {share * 100:.0f}% of sets")
    if x.get("priority", (0, None))[1] and x["to_ko"] == x["to_be_koed"]:
        speed += f", finishes first with {x['priority'][1]}"
    if x.get("opp_priority", (0, None))[1] and x["to_ko"] == x["to_be_koed"]:
        speed += f", but it finishes with {x['opp_priority'][1]}"
    dealt = f"{_hit(x['dealt'])} ({_hko(x['to_ko'])})" if x["dealt"] else "no damaging move"
    taken = f"takes {_hit(x['taken'])} ({_hko(x['to_be_koed'])})" if x["taken"] else "takes no damage"
    return f"{speed}; {dealt}; {taken}"
