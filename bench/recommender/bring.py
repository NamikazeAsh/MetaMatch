"""
Bring 3 of 6: does MetaMatch's pick (engine/bring) look like what strong players bring, and does its matchup measure
mean anything?

  python bench/recommender/bring.py                                  # current regulation (championsranked)
  python bench/recommender/bring.py --corpus championsranked_prev    # previous regulation: more, higher rated games
  python bench/recommender/bring.py --corpus championsranked_prev --grid   # also tune the weights

Games come straight from the cached replays (data/replays/ladder/<corpus>/), both sides of each. Every side is
played on the current ranked sets (likely_set on championsranked); a side with a Pokemon the current data doesn't
have is skipped. Checks, per rating band:
1. Agreement: rank of the side's real three among its 20 by bring.best_three, the old preview.bring_three, the three
   most used, and random. Low rated players are a weak target; the 1300+ band is the one to watch.
2. Verdicts: how often your brought member knocked out their brought one, by the one on one verdict.
3. Matchup: in games where both sides sent out three, does the side whose three had the better matchup (bring.payoff
   against the other's three) win more than half? A check on the measure only; the app never shows win chances.
   Followed the pick: in games where exactly one side brought one of MetaMatch's top 3, does that side win more?
4. Weights (--grid): a small grid over bring's weights, chosen on the older half of the games by agreement with the
   strongest band, then compared with the current weights on the newer half.
"""
import argparse
import itertools
import json
import math
import random
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from fetch_ladder_teams import records  # noqa: E402
from metamatch.engine import bring, builder, preview, team_fill, trios  # noqa: E402
from metamatch.team import readTeam  # noqa: E402

FMT = "championsranked"
BANDS = (0, 1200, 1300)
GRID = {"SECOND": (0.0, 0.25, 0.5), "THREAT": (0.0, 0.5, 1.0), "SETTER_ALONE": (0.0, 0.25, 0.5)}


def binomial_p(k, n):
    """Two sided exact binomial p value against a fair coin."""
    tail = sum(math.comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def load_games(corpus, max_games):
    """{id: {side: record}} for games with both sides parsed, highest rated first, at most max_games."""
    games = {}
    for path in (ROOT / "data" / "replays" / "ladder" / corpus).glob("*.json"):
        try:
            recs = records(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
        if len(recs) == 2:
            games[recs[0]["id"]] = {r["side"]: r for r in recs}
    order = sorted(games, key=lambda g: -(games[g]["p1"]["rating"] or 0))[:max_games]
    return {g: games[g] for g in order}


class Side:
    """One side of a game on the current sets: its board against the other's six, and what both brought."""

    def __init__(self, b, members, real, names, rating, time, won, their_real, kos, lead=None):
        self.b, self.members, self.real, self.names = b, members, real, names
        self.rating, self.time, self.won, self.their_real, self.kos = rating, time, won, their_real, kos
        self.lead = lead


def build_sides(games):
    known = team_fill._known(FMT)
    listed = lambda n: team_fill._as_listed(n, FMT, known)
    species = lambda n: team_fill.species(n, FMT)
    sides, skipped = {}, 0
    for i, (gid, game) in enumerate(games.items()):
        if i and i % 200 == 0:
            print(f"  {i} games read, {len(sides)} sides kept", flush=True)
        for side, rec in game.items():
            opp = game["p2" if side == "p1" else "p1"]
            six = [listed(n) for n in rec["team"]]
            theirs = [listed(n) for n in opp["team"]]
            if len(six) != 6 or not all(six) or not all(theirs) or len(rec.get("brought") or []) != 3:
                skipped += 1
                continue
            sets = builder.team_sets([(n, None) for n in six], FMT)
            if not all(sets):
                skipped += 1
                continue
            team, _ = readTeam(builder.team_paste(sets, FMT), FMT)
            members = [p["Pokemon"] for p in team.values()]
            opp_sets = [s for s in (preview.likely_set(n, FMT) for n in theirs) if s]
            rows = preview.preview(team, opp_sets, FMT)
            by_species = {species(m): m for m in members}
            real = [by_species.get(species(n)) for n in rec["brought"]]
            if len(members) != 6 or len(rows) < 3 or not all(real):
                skipped += 1
                continue
            names = [r.name for r in rows]
            their_real = [next((n for n in names if species(n) == species(x)), None) for x in opp.get("brought") or []]
            kos = {(species(k[1]), species(k[2])) for k in rec.get("kos") or []}
            engines = bring._engines(team, FMT)
            b = bring.board(team, rows, FMT, engines=engines, field_rows=bring.field_rows_for(team, opp_sets, FMT, engines),
                            base_rows=bring.base_rows_for(team, opp_sets, FMT, engines))
            sides[(gid, side)] = Side(b, members, frozenset(real), names,
                                      rec.get("rating") or 0, rec.get("time") or 0, rec.get("won"),
                                      [n for n in their_real if n], kos,
                                      by_species.get(species(rec["lead"])) if rec.get("lead") else None)
    return sides, skipped


class _Cell:
    def __init__(self, verdict):
        self.verdict = verdict


class _Row:
    """A board row rebuilt from a Board, for the old bring_three."""

    def __init__(self, name, b):
        self.name = name
        self.cells = {m: _Cell("win" if name in b.win[m] else "lose" if name in b.lose[m] else "even") for m in b.members}


def rank_of(side, method, likely, rng):
    every = [frozenset(t) for t in combinations(side.members, 3)]
    if method == "MetaMatch pick":
        order = [frozenset(x["trio"]) for x in bring.best_three(side.b, side.names, likely)]
    elif method == "old bring_three":
        rows = [_Row(n, side.b) for n in side.names]
        order = [frozenset(t) for t, _, _ in preview.bring_three(rows, side.members, likely=likely)]
    elif method == "three most used":
        usage = team_fill._known(FMT)
        order = [frozenset(t) for t in sorted(combinations(side.members, 3), key=lambda t: -sum(usage.get(m, 0) for m in t))]
    else:
        order = every[:]
        rng.shuffle(order)
    full = order + [t for t in every if t not in order]   # best_three leaves out two Mega trios when it can
    return full.index(side.real) + 1


def agreement(sides, methods, likelies):
    rng = random.Random(0)
    out = {}
    for method in methods:
        ranks = [rank_of(s, method, likelies[k], rng) for k, s in sides.items()]
        n = len(ranks) or 1
        out[method] = (sum(r == 1 for r in ranks) / n, sum(r <= 3 for r in ranks) / n, sum(ranks) / n, len(ranks))
    return out


def matchup(sides):
    better = decided = ties = 0
    for (gid, side), s in sides.items():
        if side != "p1" or (gid, "p2") not in sides or s.won is None:
            continue
        o = sides[(gid, "p2")]
        if len(s.their_real) != 3 or len(o.their_real) != 3:
            continue
        d = bring.payoff(s.b, tuple(s.real), s.their_real) - bring.payoff(o.b, tuple(o.real), o.their_real)
        if abs(d) < 1e-9:
            ties += 1
            continue
        decided += 1
        better += (d > 0) == bool(s.won)
    return better, decided, ties


def followed(sides, likelies, top=3):
    """Games where exactly one side brought one of MetaMatch's top `top` picks against the other's six: how often
    that side won. Ladder games pair players of similar rating, so skill roughly cancels out."""
    wins = n = 0
    for (gid, side), s in sides.items():
        if side != "p1" or (gid, "p2") not in sides or s.won is None:
            continue
        o = sides[(gid, "p2")]
        hit = lambda x, k: x.real in [frozenset(r["trio"]) for r in bring.best_three(x.b, x.names, likelies[k])[:top]]
        a, b = hit(s, (gid, "p1")), hit(o, (gid, "p2"))
        if a == b:
            continue
        n += 1
        wins += (a and s.won) or (b and not s.won)
    return wins, n


def strong_prior(sides, min_rating=1200):
    """{species: {"brought", "lead"}} from these sides only (the tuning half), like trios.strong_bring_rates."""
    from collections import Counter
    species = lambda n: team_fill.species(n, FMT)
    on, brought, led = Counter(), Counter(), Counter()
    for s in sides.values():
        if s.rating < min_rating:
            continue
        real = {species(m) for m in s.real}
        lead = species(s.lead) if s.lead else None
        for m in s.members:
            sp = species(m)
            on[sp] += 1
            if sp in real:
                brought[sp] += 1
                led[sp] += sp == lead
    return {sp: {"brought": brought[sp] / on[sp], "lead": led[sp] / brought[sp] if brought[sp] else 0.0}
            for sp in on if on[sp] >= 15}


def apply_prior(sides, rates):
    species = lambda n: team_fill.species(n, FMT)
    for s in sides.values():
        s.b.prior = {m: rates[species(m)] for m in s.members if species(m) in rates}
        s.b.memo.clear()


def rebuild(sides, games):
    """Tune the rebuilt score on the older half (switch ins, jobs, strong players' habits), judge it on the newer half
    against the current score, the old pick and strong players' usual picks, all with habits from the older half."""
    by_time = sorted(sides, key=lambda k: sides[k].time)
    half = len(by_time) // 2
    older, newer = {k: sides[k] for k in by_time[:half]}, {k: sides[k] for k in by_time[half:]}
    rates = strong_prior(older)
    apply_prior(sides, rates)
    likelies = {k: {frozenset(t): w for t, w in trios.likely_brought(s.names, FMT, n=20)} for k, s in sides.items()}
    species = lambda n: team_fill.species(n, FMT)
    usual = lambda s: [frozenset(t) for t in sorted(combinations(s.members, 3), key=lambda t: -sum(
        (rates.get(species(m)) or {}).get("brought", 0.0) for m in t))]
    ours = lambda s, k: [frozenset(x["trio"]) for x in bring.best_three(s.b, s.names, likelies[k])]

    def score(part, order_fn):
        ranks = []
        for k, s in part.items():
            every = [frozenset(t) for t in combinations(s.members, 3)]
            order = order_fn(s, k)
            ranks.append((order + [t for t in every if t not in order]).index(s.real) + 1)
        n = len(ranks) or 1
        return sum(r == 1 for r in ranks) / n, sum(r <= 3 for r in ranks) / n, sum(ranks) / n

    def follow(part, order_fn):
        wins = n = 0
        for (gid, side), s in part.items():
            if side != "p1" or (gid, "p2") not in part or s.won is None:
                continue
            o = part[(gid, "p2")]
            a, b_ = s.real in order_fn(s, (gid, "p1"))[:3], o.real in order_fn(o, (gid, "p2"))[:3]
            if a != b_:
                n += 1
                wins += (a and s.won) or (b_ and not s.won)
        return wins, n

    def lead_acc(part):
        hit = n = 0
        for k, s in part.items():
            if s.lead and s.lead in s.real:
                n += 1
                hit += bring.lead_for(s.b, tuple(s.real), bring.lead_chances(s.names, FMT)) == s.lead
        return hit / max(n, 1)

    def set_all(w, part):
        for k, v in w.items():
            setattr(bring, k, v)
        for s in part.values():
            s.b.memo.clear()

    current = {"SWITCH": 0.0, "UTIL_SCALE": 0.0, "PRIOR_W": 0.0, "LEAD_PRIOR_W": 0.0}
    base_util = dict(bring.UTIL)

    def weights(w):
        set_all({k: v for k, v in w.items() if k != "UTIL_SCALE"}, sides)
        bring.UTIL = {k: v * w["UTIL_SCALE"] for k, v in base_util.items()}

    strong_old = {k: s for k, s in older.items() if s.rating >= 1300}
    print(f"Tuning on {len(strong_old)} older 1300+ sides, judging on {len(newer)} newer sides", flush=True)
    grid = []
    for sw in (0.0, 0.25, 0.5):
        for us in (0.0, 1.0, 2.0):
            for pw in (0.0, 1.0, 2.0, 4.0):
                w = {"SWITCH": sw, "UTIL_SCALE": us, "PRIOR_W": pw, "LEAD_PRIOR_W": 0.0}
                weights(w)
                t1, t3, mean = score(strong_old, ours)
                grid.append((t3, t1, -mean, w))
    grid.sort(key=lambda g: g[:3], reverse=True)
    best = dict(grid[0][3])
    print(f"  best on the older half: {best} (top 3 {grid[0][0]:.3f})", flush=True)
    for lw in (0.0, 1.0, 2.0, 4.0):
        weights(dict(best, LEAD_PRIOR_W=lw))
        print(f"  lead prior {lw}: lead accuracy on older 1300+ {lead_acc(strong_old):.3f}", flush=True)
    for band in (1200, 1300):
        part = {k: s for k, s in newer.items() if s.rating >= band}
        print(f"\nNewer half, {band}+: {len(part)} sides")
        for label, w in (("current score", current), ("rebuilt score", best)):
            weights(w)
            t1, t3, mean = score(part, ours)
            print(f"  {label:20s} top 1 {t1:.3f}  top 3 {t3:.3f}  mean rank {mean:.1f}  lead {lead_acc(part):.3f}")
        t1, t3, mean = score(part, lambda s, k: usual(s))
        print(f"  {'players usual picks':20s} top 1 {t1:.3f}  top 3 {t3:.3f}  mean rank {mean:.1f}")
        weights(current)
        t1, t3, mean = score(part, lambda s, k: [frozenset(t) for t, _, _ in preview.bring_three(
            [_Row(n, s.b) for n in s.names], s.members, likely=likelies[k])])
        print(f"  {'old bring_three':20s} top 1 {t1:.3f}  top 3 {t3:.3f}  mean rank {mean:.1f}")
    print("\nFollowed the pick, newer half, all ratings:")
    for label, fn in (("current score", None), ("rebuilt score", None), ("players usual picks", "usual")):
        if fn == "usual":
            wins, n = follow(newer, lambda s, k: usual(s))
        else:
            weights(current if label == "current score" else best)
            wins, n = follow(newer, ours)
        print(f"  {label:20s} won {wins}/{n} = {wins / max(n, 1):.1%}, p {binomial_p(wins, n) if n else 1:.3f}")
    weights(current)
    bring.UTIL = base_util


def set_weights(w, sides):
    for k, v in w.items():
        setattr(bring, k, v)
    for s in sides.values():
        s.b.memo.clear()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=FMT, help="cached replay folder: championsranked or championsranked_prev")
    ap.add_argument("--max-games", type=int, default=1500, help="highest rated games to use")
    ap.add_argument("--grid", action="store_true", help="tune the weights on the older half")
    ap.add_argument("--rebuild", action="store_true", help="judge the rebuilt score (switch ins, jobs, habits)")
    ap.add_argument("--cache", help="pickle file for the built sides, reused when it exists")
    args = ap.parse_args()
    import pickle
    if args.cache and Path(args.cache).exists():
        games, sides = pickle.loads(Path(args.cache).read_bytes())
        skipped = 0
        print(f"loaded {len(sides)} sides from {args.cache}", flush=True)
    else:
        games = load_games(args.corpus, args.max_games)
        print(f"{args.corpus}: {len(games)} games with both sides", flush=True)
        sides, skipped = build_sides(games)
        if args.cache:
            Path(args.cache).write_bytes(pickle.dumps((games, sides)))
    print(f"{len(sides)} sides on current sets ({skipped} skipped: a Pokemon not in current data or no full bring)",
          flush=True)
    if args.rebuild:
        rebuild(sides, games)
        return
    likelies = {k: {frozenset(t): w for t, w in trios.likely_brought(s.names, FMT, n=20)} for k, s in sides.items()}
    methods = ("MetaMatch pick", "old bring_three", "three most used", "random")
    base = {k: getattr(bring, k) for k in GRID}

    for band in BANDS:
        part = {k: s for k, s in sides.items() if s.rating >= band}
        if len(part) < 20:
            continue
        print(f"\nRating {band}+: {len(part)} sides")
        for method, (t1, t3, mean, n) in agreement(part, methods, likelies).items():
            print(f"  {method:16s} top 1 {t1:.3f}  top 3 {t3:.3f}  mean rank {mean:.1f}")
        better, decided, ties = matchup(part)
        if decided:
            print(f"  matchup: better side won {better}/{decided} = {better / decided:.1%} ({ties} even), "
                  f"p {binomial_p(better, decided):.3f}")
        wins, n = followed(part, likelies)
        if n:
            print(f"  followed the pick: the side that brought a top 3 pick (the other didn't) won {wins}/{n} = "
                  f"{wins / n:.1%}, p {binomial_p(wins, n):.3f}")

    species = lambda n: team_fill.species(n, FMT)
    tally = {"win": [0, 0], "even": [0, 0], "lose": [0, 0]}
    for s in sides.values():
        for m in s.real:
            for t in s.their_real:
                v = "win" if t in s.b.win[m] else "lose" if t in s.b.lose[m] else "even"
                tally[v][0] += (species(m), species(t)) in s.kos
                tally[v][1] += 1
    print("\nVerdicts: your brought member knocked out their brought one")
    for v, (k, n) in tally.items():
        if n:
            print(f"  {v:5s} {k}/{n} = {k / n:.1%}")

    if not args.grid:
        return
    by_time = sorted(sides, key=lambda k: sides[k].time)
    half = len(by_time) // 2
    older, newer = {k: sides[k] for k in by_time[:half]}, {k: sides[k] for k in by_time[half:]}
    band = next((b for b in reversed(BANDS) if sum(s.rating >= b for s in older.values()) >= 150), 0)
    tune = {k: s for k, s in older.items() if s.rating >= band}
    test = {k: s for k, s in newer.items() if s.rating >= band}
    print(f"\nTuning on {len(tune)} older sides rated {band}+, testing on {len(test)} newer ones")
    scores = []
    for values in itertools.product(*GRID.values()):
        w = dict(zip(GRID, values))
        set_weights(w, tune)
        t1, t3, mean, _ = agreement(tune, ["MetaMatch pick"], likelies)["MetaMatch pick"]
        scores.append((t3, t1, -mean, w))
    scores.sort(key=lambda x: x[:3], reverse=True)
    best = scores[0][3]
    print(f"  best on the older half: {best} (top 3 {scores[0][0]:.3f}); current {base}")
    for label, w in (("current", base), ("tuned", best)):
        set_weights(w, test)
        t1, t3, mean, n = agreement(test, ["MetaMatch pick"], likelies)["MetaMatch pick"]
        better, decided, ties = matchup(test)
        mu = f", matchup {better}/{decided} = {better / decided:.1%}" if decided else ""
        print(f"  {label:8s} newer half: top 1 {t1:.3f}  top 3 {t3:.3f}  mean rank {mean:.1f}{mu}")
    set_weights(base, test)


if __name__ == "__main__":
    main()
