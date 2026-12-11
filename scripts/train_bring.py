"""
Trains the learned bring 3 ranking (engine/bring.best_three) on what strong players bring, and writes
data/json/bring_model.json for the app.

  python scripts/train_bring.py                       # judge on a time split, then train on everything and export
  python scripts/train_bring.py --no-export           # judge only
  python scripts/train_bring.py --train-rating 1100   # learn from games rated 1100+, still judged on 1200+ and 1300+

Each side of a game is scored on the current ranked sets (bench/recommender/bring.build_sides): its 20 threes get the
features in engine/bring_features, and the label is the three the player brought. A LightGBM lambdarank model learns
to put that three first. The time split trains on the older 75% of games and judges on the newest 25%, reporting how
often the real three is the top pick or in the top 3, against the hand score; "followed the pick" (does the side that
brought a top 3 pick win more when the other didn't) is a sanity check only. Habits (how often strong players bring
each Pokemon) come from the training games alone, so nothing is judged on games it learned from.

The exported model is LightGBM's own tree dump, evaluated in pure Python by engine/bring.model_score, so the app
needs no LightGBM. Building the boards runs the damage calc for every game (about 30 to 60 minutes the first time);
they're cached in data/cache/.
"""
import argparse
import itertools
import json
import math
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "bench" / "recommender"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

import bring as bench  # noqa: E402  (bench/recommender/bring.py)
from metamatch.engine import bring, team_fill, trios  # noqa: E402
from metamatch.engine.bring_features import NAMES, habits, trio_features  # noqa: E402

FMT = "championsranked"
CACHE = ROOT / "data" / "cache"
MONOTONE = {"worst": 1, "expected": 1, "cover": 1, "cover2": 1, "threats2": -1, "switchins": 1,
            "habit_sum": 1, "habit_min": 1, "habit_max": 1}
GRID = {"num_leaves": (7, 15, 31), "n_estimators": (150, 300), "min_child_samples": (20, 40)}


def load_sides(corpus, min_rating):
    """Sides of every cached game rated min_rating or more, built once and cached."""
    path = CACHE / f"bring_sides_{corpus}_{min_rating}.pkl"
    if path.exists():
        games, sides = pickle.loads(path.read_bytes())
        print(f"{corpus}: {len(sides)} sides from the cache", flush=True)
        return games, sides
    games = {g: v for g, v in bench.load_games(corpus, 10 ** 6).items() if (v["p1"].get("rating") or 0) >= min_rating}
    print(f"{corpus}: building {len(games)} games rated {min_rating}+", flush=True)
    sides, skipped = bench.build_sides(games)
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps((games, sides)))
    print(f"{corpus}: {len(sides)} sides ({skipped} skipped)", flush=True)
    return games, sides


def species(n):
    return team_fill.species(n, FMT)


def habit_table(sides, min_rating):
    return habits(([species(m) for m in s.members], {species(m) for m in s.real}, 1.0)
                  for s in sides.values() if s.rating >= min_rating)


def featurize(sides, likelies, table):
    """{key: (threes, X, label index or None)}."""
    out = {}
    for k, s in sides.items():
        ranked = bring.best_three(s.b, s.names, likelies[k], hand=True)
        threes, rows = trio_features(s.b, s.names, likelies[k], table, FMT, ranked=ranked)
        real = tuple(m for m in s.members if m in s.real)
        out[k] = (threes, np.array(rows, float), threes.index(real) if real in threes else None)
    return out


def ranks(data, keys, score):
    r = []
    for k in keys:
        threes, X, y = data[k]
        if y is None:
            r.append(21)
            continue
        order = np.argsort(-score(X), kind="stable")
        r.append(int(np.where(order == y)[0][0]) + 1)
    return r


def summary(r):
    n = len(r) or 1
    return sum(x == 1 for x in r) / n, sum(x <= 3 for x in r) / n


def followed(data, sides, keys, score):
    """Games where exactly one side brought one of the method's top 3: how often that side won."""
    keys = set(keys)
    wins = n = 0
    for k in keys:
        gid, side = k
        o = (gid, "p2")
        if side != "p1" or o not in keys or sides[k].won is None:
            continue
        top = lambda key: data[key][2] is not None and data[key][2] in np.argsort(-score(data[key][1]), kind="stable")[:3]
        a, b = top(k), top(o)
        if a != b:
            n += 1
            wins += (a and sides[k].won) or (b and not sides[k].won)
    return wins, n


def fit(data, keys, params):
    import lightgbm as lgb
    keys = [k for k in keys if data[k][2] is not None]
    X = np.vstack([data[k][1] for k in keys])
    y = np.concatenate([[int(i == data[k][2]) for i in range(len(data[k][0]))] for k in keys])
    # Pokemon sense the trees must keep: a better worst case, expected value, coverage, double coverage, more switch
    # ins and stronger habits can only raise a three's score, and more of theirs beating two of yours only lower it.
    # Without this the trees learned quirks (a three worse on every matchup feature scored ten times higher)
    model = lgb.LGBMRanker(objective="lambdarank", learning_rate=0.05, verbose=-1,
                           monotone_constraints=[MONOTONE.get(n, 0) for n in NAMES], **params)
    model.fit(X, y, group=[len(data[k][0]) for k in keys])
    return model


def _slim(node):
    """A dumped tree node with only what engine/bring._tree reads (LightGBM also stores gains and counts)."""
    if "leaf_value" in node:
        return {"leaf_value": round(node["leaf_value"], 7)}
    return {"split_feature": node["split_feature"], "threshold": node["threshold"],
            "default_left": node.get("default_left", True),
            "left_child": _slim(node["left_child"]), "right_child": _slim(node["right_child"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpora", default="championsranked_prev,championsranked")
    ap.add_argument("--train-rating", type=int, default=1200, help="learn from games rated this high")
    ap.add_argument("--no-export", action="store_true")
    args = ap.parse_args()
    import __main__
    __main__.Side = bench.Side   # the sides pickle refers to the bench's Side class
    sides = {}
    for corpus in args.corpora.split(","):
        _, s = load_sides(corpus, args.train_rating)
        sides.update(s)
    likelies = {k: {frozenset(t): w for t, w in trios.likely_brought(s.names, FMT, n=20)} for k, s in sides.items()}
    order = sorted(sides, key=lambda k: sides[k].time)
    cut = int(len(order) * 0.75)
    train, test = order[:cut], order[cut:]
    table = habit_table({k: sides[k] for k in train}, args.train_rating)
    data = featurize(sides, likelies, table)

    # Pick the model's settings on the last fifth of the training period, then fit on all of it
    inner = int(len(train) * 0.8)
    best, best_t3 = None, -1
    for values in itertools.product(*GRID.values()):
        params = dict(zip(GRID, values))
        m = fit(data, train[:inner], params)
        t1, t3 = summary(ranks(data, [k for k in train[inner:] if sides[k].rating >= 1200], m.predict))
        if t3 > best_t3:
            best, best_t3 = params, t3
    print(f"settings: {best} (validation top 3 {best_t3:.3f})", flush=True)
    model = fit(data, train, best)
    hand = lambda X: X[:, 0] + X[:, 1]
    lines = []
    for band in (1200, 1300):
        keys = [k for k in test if sides[k].rating >= band]
        for label, score in (("hand score", hand), ("learned", model.predict)):
            t1, t3 = summary(ranks(data, keys, score))
            lines.append(f"newest 25%, {band}+ ({len(keys)} sides): {label:10s} top 1 {t1:.3f}  top 3 {t3:.3f}")
    for label, score in (("hand score", hand), ("learned", model.predict)):
        w, n = followed(data, sides, test, score)
        lines.append(f"followed the pick, newest 25%: {label:10s} won {w}/{n} = {w / max(n, 1):.1%}")
    print("\n".join(lines), flush=True)
    imp = sorted(zip(NAMES, model.booster_.feature_importance("gain")), key=lambda x: -x[1])
    print("feature gain:", ", ".join(f"{n} {g:.0f}" for n, g in imp[:8]), flush=True)
    if args.no_export:
        return

    # Export: habits and the model from every game
    table = habit_table(sides, args.train_rating)
    data = featurize(sides, likelies, table)
    final = fit(data, order, best)
    dump = final.booster_.dump_model()
    out = {"trained": time.strftime("%Y-%m-%d"), "monotone": MONOTONE, "regulation": "trained on Reg M-C and M-D games rated "
           f"{args.train_rating}+", "features": list(NAMES), "params": best, "sides": len(order),
           "check": lines, "habits": {k: round(v, 4) for k, v in sorted(table.items())},
           "trees": [{"tree_structure": _slim(t["tree_structure"])} for t in dump["tree_info"]]}
    bring.MODEL_PATH.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    # The pure Python evaluator must agree with LightGBM
    X = np.vstack([data[k][1] for k in order[-50:]])
    gap = float(np.max(np.abs(final.predict(X) - np.array([bring.model_score(out, list(x)) for x in X]))))
    if gap > 1e-4:
        raise SystemExit(f"the exported trees disagree with LightGBM by {gap}")
    print(f"wrote {bring.MODEL_PATH.relative_to(ROOT)} ({bring.MODEL_PATH.stat().st_size // 1024} KB), "
          f"evaluator gap {gap:.2e}", flush=True)


if __name__ == "__main__":
    main()
