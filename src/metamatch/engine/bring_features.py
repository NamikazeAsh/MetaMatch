"""
Features of each of your 20 threes against one opposing six, for the learned bring 3 ranking (engine/bring,
scripts/train_bring.py). Training and the app build them with these same functions, so a model trained on the
bench's games scores the app's threes the same way.

Per three: the hand score (worst case and expected value, engine/bring), how much of their six it answers, answers
twice, loses to twice and can switch into, its Megas, its weather or terrain pair, its jobs, and how often strong
players bring its members (habits).
"""
from collections import Counter
from itertools import combinations

NAMES = ("worst", "expected", "cover", "cover2", "threats2", "switchins", "one_mega", "no_mega", "two_megas",
         "weather_pair", "user_alone", "setter_alone", "hazards", "removal", "pivot",
         "habit_sum", "habit_min", "habit_max")
# Tried and left out (2026-12-11): a screens setter, and screens with a setup user. Screens setters are on 12% of
# strong teams and brought 58% of the time, but the habit features already carry that, and top 3 agreement on the
# newest games went down slightly (0.357 to 0.342 at 1200+, 0.376 to 0.361 at 1300+)


def habits(sides):
    """{species: smoothed share of strong players' games it's brought in when on the team}, from (six species,
    brought species, weight) triples. Smoothed toward 1/3 so a rare Pokemon isn't 0 or 1."""
    on, brought = Counter(), Counter()
    for six, real, w in sides:
        for sp in set(six):
            on[sp] += w
            brought[sp] += w * (sp in real)
    return {sp: (brought[sp] + 1) / (on[sp] + 3) for sp in on}


def habit(name, table, fmt):
    from metamatch.engine import trios
    return table.get(trios._species(name, fmt), 1 / 3)


def _per_three(b, t, mega, member_habit):
    """What a three's features need, worked out once per three and Mega choice (the same for every opponent): how
    many of its members beat, lose to and switch into each name, and its fixed features (Megas, weather pair, jobs,
    habits)."""
    from metamatch.engine import bring
    memo = b.__dict__.setdefault("_feat_memo", {})
    key = (t, mega, id(member_habit))
    hit = memo.get(key)
    if hit is None:
        win, lose, ins = bring._wl(b, t, mega)
        wins, loses, safe = Counter(), Counter(), set()
        for m in t:
            wins.update(win[m])
            loses.update(lose[m])
            safe |= set(ins.get(m, ()))
        st = set(t)
        megas = len(st & b.megas)
        pr = [member_habit[m] for m in t]
        fixed = [float(megas == 1), float(megas == 0), float(megas >= 2),
                 float(any(st & e.setters and st & e.users for e in b.engines)),
                 float(any(m in e.users and not st & e.setters for e in b.engines for m in st)),
                 float(any(st & e.setters and not st & e.users for e in b.engines)),
                 *[float(any(b.roles.get(m, {}).get(j) for m in t)) for j in ("hazards", "removal", "pivot")],
                 sum(pr), min(pr), max(pr)]
        hit = memo[key] = (wins, loses, safe, fixed)
    return hit


def trio_features(b, theirs, likely, table, fmt, ranked=None):
    """(threes, rows): the threes best_three ranks (two Mega threes left out when it does) and one feature row each,
    in NAMES order. `ranked`: best_three's output when it's already worked out."""
    from metamatch.engine import bring
    theirs = [t for t in theirs if t]
    ranked = bring.best_three(b, theirs, likely, hand=True) if ranked is None else ranked
    threes, rows = [], []
    habit_key = ("_habits", id(table), fmt)
    member_habit = b.__dict__.get(habit_key)
    if member_habit is None:
        member_habit = b.__dict__[habit_key] = {m: habit(m, table, fmt) for m in b.members}
    n = len(theirs) or 1
    for x in ranked:
        t = tuple(x["trio"])
        wins, loses, safe, fixed = _per_three(b, t, x.get("mega"), member_habit)
        rows.append([
            x["worst"], x["expected"],
            sum(wins[o] >= 1 for o in theirs) / n,
            sum(wins[o] >= 2 for o in theirs) / n,
            sum(loses[o] >= 2 for o in theirs) / n,
            sum(o in safe for o in theirs) / n,
            *fixed])
        threes.append(t)
    return threes, rows


def every_three(members):
    return list(combinations(members, 3))
