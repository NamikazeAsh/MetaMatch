"""
Does the simulator predict who wins real games? (docs/research/sim_plan_2026_12_16.md, Phase 4)

For every Showdown BSS replay where both sides' three and lead are on record (data/json/ladder_teams.json,
championsranked and championsranked_prev), simulate the three each side brought, led as they led, with sets drawn
from ladder usage (the replay names Megas that evolved, so those stay Megas), and score the simulated win rate
against who won:
  log loss and Brier against a coin flip, AUC, how often the simulator's favourite won, calibration bins, and a
  rating baseline (Elo odds from the two ladder ratings, where both are known).
Bot temperature is tuned on the older half by log loss, then judged on the newer half once. Intervals: bootstrap
over games.

  python bench/sim/validate.py [--games 100] [--temps 0.01,0.03,0.1] [--out docs/research/sim_2026_12/report.md]
"""
import argparse
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from metamatch import config  # noqa: E402
from metamatch.engine import sim, sim_sets  # noqa: E402
from metamatch.engine.sets import likely_set  # noqa: E402

FMT = "championsranked"
K = 8


def paired_games():
    """[(p1 side, p2 side)] for games where both sides brought three with a lead, from both regulations."""
    data = json.loads((config.JSON_DIR / "ladder_teams.json").read_text(encoding="utf-8"))["formats"]
    out = []
    for fmt in (FMT, FMT + "_prev"):
        by = defaultdict(list)
        for r in data.get(fmt) or []:
            by[r["id"]].append(r)
        for sides in by.values():
            if len(sides) != 2 or sides[0].get("won") == sides[1].get("won"):
                continue
            if not all(len(s.get("brought") or []) == 3 and s.get("lead") in (s.get("brought") or []) for s in sides):
                continue
            a, b = sorted(sides, key=lambda s: s["side"])
            out.append((a, b, fmt))
    out.sort(key=lambda g: g[0].get("time") or 0)
    return out


def side_sets(side, seed):
    """(sim team: [[set] x K] for the three brought, lead first; or None when a member has no usage data)."""
    order = [side["lead"]] + [m for m in side["brought"] if m != side["lead"]]
    sets = []
    for name in order:
        s = likely_set(name, FMT)
        if not s:
            return None
        s = dict(s, name=name)
        sets.append(s)
    return sim_sets.opponent_variants(sets, FMT, k=K, seed=seed, exact=True)


def simulate_game(a, b, n, temperature, seed):
    """Share of n simulated games side a wins (draws count half), or None without data."""
    ta, tb = side_sets(a, seed), side_sets(b, seed + 1)
    if not ta or not tb:
        return None
    jobs = [{"a": [0, 1, 2], "va": [g % K] * 3, "b": [0, 1, 2], "vb": [(g * 3 + 1) % K] * 3, "mega_a": None,
             "mega_b": None, "seed": seed * 1000 + g + 1} for g in range(n)]
    res = sim.play({"a": ta, "b": tb}, jobs, {"temperature": temperature})
    ok = [r for r in res if not r.get("error")]
    if len(ok) < n * 0.8:
        return None
    return sum(1.0 if r["winner"] == "a" else 0.5 if r["winner"] is None else 0.0 for r in ok) / len(ok)


def logloss(y, p):
    p = np.clip(p, 0.02, 0.98)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def auc(y, p):
    pos, neg = p[y == 1], p[y == 0]
    if not len(pos) or not len(neg):
        return float("nan")
    wins = sum((x > z) + 0.5 * (x == z) for x in pos for z in neg)
    return wins / (len(pos) * len(neg))


def boot_ci(y, p, stat, n=1000, seed=0):
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        vals.append(stat(y[i], p[i]))
    return float(np.nanpercentile(vals, 2.5)), float(np.nanpercentile(vals, 97.5))


def logit(p):
    p = np.clip(np.asarray(p, float), 0.02, 0.98)
    return np.log(p / (1 - p))


def fit_shrink(rows):
    """The slope a in P(win) = sigmoid(a * logit(simulated)), by log loss over a grid: a near 0 means the simulated
    odds carry no signal, 1 means they're right as they are."""
    y = np.array([r["y"] for r in rows], float)
    z = logit([r["p"] for r in rows])
    grid = np.linspace(0, 1.5, 151)
    losses = [logloss(y, 1 / (1 + np.exp(-a * z))) for a in grid]
    return float(grid[int(np.argmin(losses))])


def shrunk(rows, a):
    return [dict(r, p=float(1 / (1 + np.exp(-a * logit(r["p"]))))) for r in rows]


def elo(a, b):
    ra, rb = a.get("rating") or 0, b.get("rating") or 0
    if not ra or not rb:
        return None
    return 1 / (1 + 10 ** ((rb - ra) / 400))


def score(rows, label):
    y = np.array([r["y"] for r in rows], float)
    p = np.array([r["p"] for r in rows], float)
    out = {"label": label, "games": len(rows)}
    if len(rows) < 10:
        return out
    out["logloss"] = logloss(y, p)
    out["logloss_coin"] = math.log(2)
    out["logloss_gain_ci"] = boot_ci(y, p, lambda yy, pp: math.log(2) - logloss(yy, pp))
    out["brier"] = float(np.mean((p - y) ** 2))
    out["auc"] = auc(y, p)
    out["auc_ci"] = boot_ci(y, p, auc)
    fav = p != 0.5
    out["favourite_won"] = float(np.mean((p[fav] > 0.5) == (y[fav] == 1))) if fav.any() else float("nan")
    out["favourite_won_ci"] = boot_ci(y[fav], p[fav], lambda yy, pp: float(np.mean((pp > 0.5) == (yy == 1))))
    bins = []
    for lo, hi in ((0, .35), (.35, .45), (.45, .55), (.55, .65), (.65, 1.01)):
        m = (p >= lo) & (p < hi)
        if m.any():
            bins.append({"bin": f"{lo:.2f} to {min(hi, 1):.2f}", "games": int(m.sum()), "sim": float(p[m].mean()),
                         "won": float(y[m].mean())})
    out["calibration"] = bins
    rated = [r for r in rows if r.get("elo") is not None]
    if len(rated) >= 20:
        yr = np.array([r["y"] for r in rated], float)
        out["elo_games"] = len(rated)
        out["elo_logloss"] = logloss(yr, np.array([r["elo"] for r in rated]))
        out["sim_logloss_on_rated"] = logloss(yr, np.array([r["p"] for r in rated]))
        out["elo_auc"] = auc(yr, np.array([r["elo"] for r in rated]))
    return out


def run(games, n, temperature, tag):
    rows = []
    t0 = time.monotonic()
    for i, (a, b, fmt) in enumerate(games):
        seed = abs(hash(a["id"])) % 100000 if False else int(a["id"].split("-")[-1]) % 100000
        p = simulate_game(a, b, n, temperature, seed)
        if p is None:
            continue
        rows.append({"id": a["id"], "fmt": fmt, "y": 1.0 if a.get("won") else 0.0, "p": p, "elo": elo(a, b),
                     "rating": min(a.get("rating") or 0, b.get("rating") or 0), "time": a.get("time")})
        if (i + 1) % 25 == 0:
            print(f"  [{tag} T={temperature}] {i + 1}/{len(games)} games, {len(rows)} usable, "
                  f"{time.monotonic() - t0:.0f}s", flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=100, help="simulated games per replay")
    ap.add_argument("--temps", default="0.01,0.03,0.1")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "docs" / "research" / "sim_2026_12" / "report.md"))
    args = ap.parse_args()
    if sim.status() != "ready":
        sys.exit(f"simulator not ready: {sim.status()}")
    games = paired_games()
    if args.limit:
        games = games[:args.limit]
    half = len(games) // 2
    older, newer = games[:half], games[half:]
    temps = [float(t) for t in args.temps.split(",")]
    print(f"{len(games)} paired games: tuning on {len(older)} older, judging on {len(newer)} newer")
    tuning = {}
    for t in temps:
        rows = run(older, args.games, t, "older")
        tuning[t] = (score(rows, f"older half, T={t}"), rows)
        print(f"  T={t}: log loss {tuning[t][0].get('logloss'):.4f} (coin {math.log(2):.4f}), "
              f"AUC {tuning[t][0].get('auc'):.3f}")
    best_t = min(tuning, key=lambda t: tuning[t][0].get("logloss", 9))
    a = fit_shrink(tuning[best_t][1])
    newer_rows = run(newer, args.games, best_t, "newer")
    judged = score(newer_rows, f"newer half, T={best_t}, raw simulated odds (judged once)")
    calibrated = score(shrunk(newer_rows, a), f"newer half, odds shrunk with slope {a:.2f} fit on the older half")
    hi = score([r for r in shrunk(newer_rows, a) if r["rating"] >= 1200], "newer half, both sides rated 1200+, shrunk")
    allrows = tuning[best_t][1] + newer_rows
    overall = score(allrows, f"all games, T={best_t}, raw")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.parent / "validate_rows.json").write_text(json.dumps(allrows), encoding="utf-8")
    report = render(len(games), args.games, temps, tuning, best_t, [judged, calibrated, hi, overall], a)
    out.write_text(report, encoding="utf-8")
    print(report)


def fmt_ci(ci):
    return f"{ci[0]:.3f} to {ci[1]:.3f}"


def render(n_games, n_sims, temps, tuning, best_t, sections, a):
    lines = [f"# Simulator validation ({time.strftime('%Y-%m-%d')})", "",
             f"Run: `python bench/sim/validate.py --games {n_sims}`. {n_games} Showdown BSS games (Reg M-C and M-D) "
             "where both sides' three and lead are on record; each simulated "
             f"{n_sims} times with the three each side brought, sets drawn from current ladder usage.", "",
             "## Tuning (older half)", "", "| Temperature | Games | Log loss (coin 0.693) | AUC |", "|---|---|---|---|"]
    for t in temps:
        s = tuning[t][0]
        lines.append(f"| {t} | {s['games']} | {s.get('logloss', float('nan')):.4f} | {s.get('auc', float('nan')):.3f} |")
    lines += ["", f"Picked T = {best_t}. Shrink slope fit on the older half: {a:.2f} (0 = no signal, 1 = take the odds "
              "as they are).", ""]
    for s in sections:
        lines += [f"## {s['label']}", ""]
        if "logloss" not in s:
            lines += [f"{s['games']} games: too few to score.", ""]
            continue
        lines += [f"* Games: {s['games']}",
                  f"* Log loss {s['logloss']:.4f} against a coin's 0.6931; gain {math.log(2) - s['logloss']:+.4f} "
                  f"(95% CI {fmt_ci(s['logloss_gain_ci'])})",
                  f"* AUC {s['auc']:.3f} (95% CI {fmt_ci(s['auc_ci'])})",
                  f"* The simulator's favourite won {s['favourite_won']:.1%} (95% CI {fmt_ci(s['favourite_won_ci'])})",
                  f"* Brier {s['brier']:.4f} (coin 0.25)"]
        if "elo_games" in s:
            lines.append(f"* Rated games ({s['elo_games']}): rating odds log loss {s['elo_logloss']:.4f}, AUC "
                         f"{s['elo_auc']:.3f}; simulator on the same games {s['sim_logloss_on_rated']:.4f}")
        lines += ["", "| Simulated win rate | Games | Mean simulated | Won |", "|---|---|---|---|"]
        lines += [f"| {b['bin']} | {b['games']} | {b['sim']:.3f} | {b['won']:.3f} |" for b in s["calibration"]]
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
