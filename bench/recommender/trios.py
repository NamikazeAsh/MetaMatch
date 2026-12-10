"""
Popular trios: do the game's teammate lists and Showdown's same-rules replays agree, and can MetaMatch tell from an
opponent's six (team preview) which three they'll bring?

  python bench/recommender/trios.py                 # championsranked

1. Agreement: how many of the top 20 cores from the game's teammate lists (engine/trios.ingame_cores) are trios
   players actually brought together on Showdown, and how often.
2. Prediction: replays split by time (the newest 20% are tested, never counted). For each tested side that sent out
   all three, rank the 20 trios inside its six and see where the real one lands: likely_brought (cores, replay counts
   and popularity) against random, the three most used, the game's cores alone and the replay counts alone.
"""
import argparse
import math
import random
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from metamatch.engine import team_neighbors as tn  # noqa: E402
from metamatch.engine import trios  # noqa: E402


def permutation_p(a, b, rounds=5000):
    diffs = [x - y for x, y in zip(a, b)]
    observed, rng = abs(sum(diffs)), random.Random(0)
    hits = sum(abs(sum(d if rng.random() < 0.5 else -d for d in diffs)) >= observed for _ in range(rounds))
    return sum(diffs) / max(1, len(diffs)), (hits + 1) / (rounds + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", default="championsranked")
    args = ap.parse_args()
    fmt = args.format
    rows = sorted((tn._corpus_file().get("formats") or {}).get(fmt) or [], key=lambda r: r["time"])
    full = [r for r in rows if len(r.get("brought") or []) == 3 and len(r.get("team") or []) == 6]
    print(f"{fmt}: {len(rows)} sides from replays, {len(full)} with all three sent out")
    if len(full) < 50:
        print("Too few replays to test.")
        return

    # 1. Agreement, on every replay
    trios.clear_caches()
    counts, _ = trios.replay_trios(fmt)
    cores = trios.ingame_cores(fmt, n=20)
    seen = [counts.get(c["species"], 0) for c in cores]
    top_counts = counts.most_common(20)
    print(f"  top 20 game cores brought together at least once: {sum(1 for s in seen if s)} of 20, "
          f"twice or more: {sum(1 for s in seen if s >= 2)}")
    print(f"  games for the top 20 cores: {sum(seen)}; for the 20 most brought trios: {sum(c for _, c in top_counts)}")
    core_keys = {c["species"] for c in trios.ingame_cores(fmt, n=60)}
    print(f"  of the 20 most brought trios, {sum(1 for t, _ in top_counts if t in core_keys)} are among the game's top 60 cores")

    # 2. Prediction on the newest 20%
    cut = int(len(full) * 0.8)
    train_ids = {(r["id"], r["side"]) for r in full[:cut]}
    train = [r for r in rows if (r["id"], r["side"]) in train_ids]
    test = full[cut:]
    sp = lambda n: trios._species(n, fmt)
    with mock.patch.object(tn, "_corpus_file", lambda: {"formats": {fmt: train}}):
        trios.clear_caches()
        _, lists = trios._lists(fmt)
        ranks = trios._ranks(fmt)
        train_counts, _ = trios.replay_trios(fmt)
        ranked = {m: [] for m in ("likely", "game cores", "replay counts", "most used", "random")}
        rng = random.Random(3)
        for r in test:
            six, real = r["team"], frozenset(sp(n) for n in r["brought"])
            options = list(combinations(six, 3))
            key = lambda t: frozenset(sp(n) for n in t)
            orders = {
                "likely": [t for t, _ in trios.likely_brought(six, fmt, n=20)],
                "game cores": sorted(options, key=lambda t: -trios.core_strength(tuple(key(t)), lists, ranks)[0]),
                "replay counts": sorted(options, key=lambda t: -train_counts.get(key(t), 0)),
                "most used": sorted(options, key=lambda t: -sum(math.log(max(trios._usage(n, fmt), 1e-5)) for n in t)),
                "random": rng.sample(options, len(options)),
            }
            for m, order in orders.items():
                pos = next((i + 1 for i, t in enumerate(order) if key(t) == real), 21)
                ranked[m].append(pos)
    trios.clear_caches()
    print(f"  prediction on {len(test)} held out sides (of 20 possible trios each):")
    for m, pos in ranked.items():
        n = len(pos)
        print(f"    {m:14} top 1 {sum(p == 1 for p in pos) / n:.3f}  top 3 {sum(p <= 3 for p in pos) / n:.3f}  "
              f"mean rank {sum(pos) / n:.1f}")
    for other in ("most used", "replay counts", "game cores", "random"):
        diff, p = permutation_p([float(x <= 3) for x in ranked["likely"]], [float(x <= 3) for x in ranked[other]])
        print(f"    likely vs {other}: top 3 {diff:+.3f} (p = {p:.4f})")


if __name__ == "__main__":
    main()
