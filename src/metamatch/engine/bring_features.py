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


def trio_features(b, theirs, likely, table, fmt, ranked=None):
    """(threes, rows): the threes best_three ranks (two Mega threes left out when it does) and one feature row each,
    in NAMES order. `ranked`: best_three's output when it's already worked out."""
    from metamatch.engine import bring
    theirs = [t for t in theirs if t]
    ranked = bring.best_three(b, theirs, likely, hand=True) if ranked is None else ranked
    threes, rows = [], []
    member_habit = {m: habit(m, table, fmt) for m in b.members}
    for x in ranked:
        t = tuple(x["trio"])
        win, lose, ins = bring._wl(b, t, x.get("mega"))
        st = set(t)
        megas = len(st & b.megas)
        pr = [member_habit[m] for m in t]
        n = len(theirs) or 1
        rows.append([
            x["worst"], x["expected"],
            sum(any(o in win[m] for m in t) for o in theirs) / n,
            sum(sum(o in win[m] for m in t) >= 2 for o in theirs) / n,
            sum(sum(o in lose[m] for m in t) >= 2 for o in theirs) / n,
            sum(any(o in ins.get(m, ()) for m in t) for o in theirs) / n,
            float(megas == 1), float(megas == 0), float(megas >= 2),
            float(any(st & e.setters and st & e.users for e in b.engines)),
            float(any(m in e.users and not st & e.setters for e in b.engines for m in st)),
            float(any(st & e.setters and not st & e.users for e in b.engines)),
            *[float(any(b.roles.get(m, {}).get(j) for m in t)) for j in ("hazards", "removal", "pivot")],
            sum(pr), min(pr), max(pr)])
        threes.append(t)
    return threes, rows


def every_three(members):
    return list(combinations(members, 3))
