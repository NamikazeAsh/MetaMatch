"""
Bring 3 simulator (Champions Ranked): plays your threes against their threes on Pokemon Showdown's simulator and
turns the results into which three to bring.

Strategies: on your side, a three, its lead, and which stone holder Mega Evolves when it has two (up to about 60
rows); on theirs, their 20 threes, each led by a member drawn from how often it leads on the ladder
(bring.lead_chances). Their sets are drawn from ladder usage (sim_sets), K draws per member shared by every matchup,
and the r-th game of every matchup uses the same draw and the same seed (common random numbers), so differences
between your threes aren't luck.

Each game becomes a row for a logistic model (ridge, fit by IRLS in numpy): which of your six play, which of theirs,
each of yours against each of theirs, both leads, your lead against theirs, and your Mega. Eight games on a matchup
are noisy; the model pools every game that shares members. What the model misses on a matchup is added back in
proportion to how many games it had (empirical Bayes shrinkage). The result is a win rate for every row against
every one of their threes.

Answers:
  best against their likely picks: highest win rate weighted by trios.likely_brought over their 20 threes
  safest: the highest win rate against their best answer to it (the worst column)
  mix: the zero sum equilibrium (regret matching): the bring no choice of theirs can push below its value
Ranges come from refitting on resampled games (bootstrap).

Rounds: every matchup gets a few games first; later rounds go to the rows near the top of any answer and the
threes of theirs that answer them best, until the time budget runs out.
"""
import hashlib
import json
import math
import random
import time
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np

from metamatch import config
from metamatch.engine import sim_sets

K_VARIANTS = 8          # set draws per opposing member
FIRST_ROUND = 6         # games per matchup in the first round (two per lead)
ROUND_GAMES = 4         # games per cell in later rounds
TOP_ROWS = 4            # rows per answer that get later rounds
TOP_COLS = 6            # their threes per candidate row that get later rounds
BUDGET_S = 120.0
MAX_GAMES = 20000
BOOTSTRAP = 60
LAMBDAS = (2.0, 8.0, 32.0)   # ridge strengths tried on held out games (bot games are noisy: strong pooling wins)


@dataclass
class Row:
    trio: tuple        # member indexes into your six
    lead: int
    mega: object       # member index that Mega Evolves, or None


@dataclass
class Games:
    """Every game played so far, as arrays for the model."""
    mine: list = field(default_factory=list)     # trio tuples
    lead: list = field(default_factory=list)
    mega: list = field(default_factory=list)     # -1 for none
    theirs: list = field(default_factory=list)
    their_lead: list = field(default_factory=list)
    y: list = field(default_factory=list)        # 1 won, 0 lost, 0.5 draw
    cell: list = field(default_factory=list)     # (row index, col index)
    errors: int = 0

    def __len__(self):
        return len(self.y)


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def holds_stone(s):
    from metamatch.recommender import holds_mega_stone
    return bool(s.get("item")) and holds_mega_stone(s["item"])


def rows_for(my_sets):
    """Your strategies: every three, each lead, and which stone holder evolves when it carries two or more."""
    holders = {i for i, v in enumerate(my_sets) if holds_stone(v[0])}
    out = []
    for trio in combinations(range(len(my_sets)), 3):
        megas = [m for m in trio if m in holders] or [None]
        for mega in megas:
            for lead in trio:
                out.append(Row(trio, lead, mega))
    return out


def lead_weights(their_names, fmt):
    """{their index: share of games it leads}, from the ladder (bring.lead_chances)."""
    from metamatch.engine import bring
    try:
        chances = bring.lead_chances(their_names, fmt)
    except Exception:
        chances = {}
    return {i: chances.get(n, 1 / len(their_names)) for i, n in enumerate(their_names)}


def likely_weights(their_names, cols, fmt):
    """Weight of each of their threes from trios.likely_brought, uniform without data."""
    from metamatch.engine import trios
    try:
        ranked = trios.likely_brought(their_names, fmt, n=20)
    except Exception:
        ranked = []
    by = {frozenset(t): w for t, w in ranked}
    w = np.array([by.get(frozenset(their_names[i] for i in c), 0.0) for c in cols])
    return w / w.sum() if w.sum() > 0 else np.full(len(cols), 1 / len(cols))


# ---- the model ------------------------------------------------------------------------------------------------

N_MINE = N_THEIRS = 6


def features(mine, lead, mega, theirs, their_lead):
    """Design matrix: intercept, your members, theirs, yours x theirs, leads, lead x lead, your Mega."""
    n = len(mine)
    A = np.zeros((n, N_MINE))
    B = np.zeros((n, N_THEIRS))
    for k, t in enumerate(mine):
        A[k, list(t)] = 1
    for k, t in enumerate(theirs):
        B[k, list(t)] = 1
    L = np.zeros((n, N_MINE))
    L[np.arange(n), lead] = 1
    M = np.zeros((n, N_THEIRS))
    M[np.arange(n), their_lead] = 1
    G = np.zeros((n, N_MINE))
    mega = np.asarray(mega)
    has = mega >= 0
    G[np.arange(n)[has], mega[has]] = 1
    pair = (A[:, :, None] * B[:, None, :]).reshape(n, -1)
    lpair = (L[:, :, None] * M[:, None, :]).reshape(n, -1)
    return np.hstack([np.ones((n, 1)), A, B, pair, L, M, lpair, G])


def _penalty(lam, d):
    """Ridge on everything; main effects get a lighter touch than the interactions, and the intercept almost none
    (a small one keeps it from trading off against the member terms, which always sum to three)."""
    pen = np.full(d, lam)
    pen[0] = 1e-3
    pen[1:1 + N_MINE + N_THEIRS] = lam / 4
    return pen


def _objective(X, y, w, pen):
    z = np.clip(X @ w, -30, 30)
    return float(np.sum(y * z - np.logaddexp(0, z)) - 0.5 * np.sum(pen * w * w))


def fit(X, y, lam, w0=None, iters=30):
    """Ridge logistic regression by Newton steps (IRLS) with step halving; y may hold 0.5 for draws."""
    d = X.shape[1]
    pen = _penalty(lam, d)
    w = np.zeros(d) if w0 is None else w0.copy()
    obj = _objective(X, y, w, pen)
    for _ in range(iters):
        p = _sigmoid(X @ w)
        W = np.maximum(p * (1 - p), 1e-6)
        grad = X.T @ (y - p) - pen * w
        H = (X * W[:, None]).T @ X + np.diag(pen)
        step = np.linalg.solve(H, grad)
        t = 1.0
        while t > 1e-4:
            cand = w + t * step
            new = _objective(X, y, cand, pen)
            if new >= obj - 1e-9:
                break
            t /= 2
        w, gain, obj = cand, new - obj, new
        if np.max(np.abs(t * step)) < 1e-6 or abs(gain) < 1e-8:
            break
    return w


def _logloss(y, p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def choose_lambda(X, y, split):
    """The ridge strength with the lowest log loss on held out games (games with odd index in their matchup)."""
    tr, te = ~split, split
    if te.sum() < 50 or tr.sum() < 50:
        return LAMBDAS[1], {}
    scores = {}
    for lam in LAMBDAS:
        w = fit(X[tr], y[tr], lam)
        scores[lam] = _logloss(y[te], _sigmoid(X[te] @ w))
    return min(scores, key=scores.get), scores


def residual_shrink(games, p_hat, n_rows, n_cols, tau2=None):
    """Per matchup (row, col) correction: the model's average miss there, shrunk by how many games it had. The
    between matchup spread of misses (beyond coin noise) is estimated from the data (method of moments) unless
    given (the bootstrap reuses the main fit's: resampled duplicates would inflate it)."""
    y = np.asarray(games.y)
    cells = np.asarray(games.cell)
    resid = np.zeros((n_rows, n_cols))
    count = np.zeros((n_rows, n_cols))
    noise = np.zeros((n_rows, n_cols))
    np.add.at(resid, (cells[:, 0], cells[:, 1]), y - p_hat)
    np.add.at(count, (cells[:, 0], cells[:, 1]), 1)
    np.add.at(noise, (cells[:, 0], cells[:, 1]), p_hat * (1 - p_hat))
    seen = count > 0
    mean = np.where(seen, resid / np.maximum(count, 1), 0.0)
    var_noise = np.where(seen, noise / np.maximum(count, 1) ** 2, 0.0)
    if tau2 is None:
        tau2 = max(0.0, float(np.mean(mean[seen] ** 2) - np.mean(var_noise[seen]))) if seen.any() else 0.0
    shrink = np.where(seen, tau2 / (tau2 + var_noise + 1e-12), 0.0)
    return shrink * mean, tau2


class Matchups:
    """Rows, columns and the cell layout shared by fitting and prediction."""

    def __init__(self, rows, cols, leads):
        self.rows, self.cols, self.leads = rows, cols, leads
        # Prediction grid: every row against every column under each of their three leads
        grid = [(r, c, m) for r in range(len(rows)) for c in range(len(cols)) for m in cols[c]]
        self.grid_rc = np.array([(r, c) for r, c, _ in grid])
        self.grid_w = np.array([leads[m] / sum(leads[x] for x in cols[c]) for _, c, m in grid])
        self.X_grid = features([rows[r].trio for r, _, _ in grid], [rows[r].lead for r, _, _ in grid],
                               [rows[r].mega if rows[r].mega is not None else -1 for r, _, _ in grid],
                               [cols[c] for _, c, _ in grid], [m for _, _, m in grid])

    def matrix(self, w):
        p = _sigmoid(self.X_grid @ w) * self.grid_w
        A = np.zeros((len(self.rows), len(self.cols)))
        np.add.at(A, (self.grid_rc[:, 0], self.grid_rc[:, 1]), p)
        return A


def estimate(mu, games, lam, w0=None):
    """(win rate matrix rows x cols, weights, shrink spread) from the games so far."""
    X = features(games.mine, games.lead, games.mega, games.theirs, games.their_lead)
    y = np.asarray(games.y, float)
    w = fit(X, y, lam, w0)
    adj, tau2 = residual_shrink(games, _sigmoid(X @ w), len(mu.rows), len(mu.cols))
    # A matchup's correction applies to every lead of the same three and Mega: spread it over those rows
    return np.clip(mu.matrix(w) + adj, 0.001, 0.999), w, tau2


# ---- answers --------------------------------------------------------------------------------------------------

def solve_zero_sum(A, iters=4000):
    """(row mix, column mix, value) of the zero sum game where rows maximise A, by regret matching+ with averaging."""
    n, m = A.shape
    Rr, Rc = np.zeros(n), np.zeros(m)
    sp, sq = np.zeros(n), np.zeros(m)
    for t in range(1, iters + 1):
        p = np.maximum(Rr, 0)
        p = p / p.sum() if p.sum() > 0 else np.full(n, 1 / n)
        q = np.maximum(Rc, 0)
        q = q / q.sum() if q.sum() > 0 else np.full(m, 1 / m)
        u_rows = A @ q
        u_cols = -(p @ A)
        Rr = np.maximum(Rr + u_rows - p @ u_rows, 0)
        Rc = np.maximum(Rc + u_cols - q @ u_cols, 0)
        sp += t * p
        sq += t * q
    p, q = sp / sp.sum(), sq / sq.sum()
    return p, q, float(p @ A @ q)


def answers(A, q_likely):
    """The three answers from a win rate matrix."""
    best = int(np.argmax(A @ q_likely))
    safest = int(np.argmax(A.min(axis=1)))
    p, q, _ = solve_zero_sum(A)
    # The mix's value as what it guarantees: its win rate against their best reply (the bootstrap uses the same)
    return {"best": best, "safest": safest, "mix": (p, q, float((p @ A).min())), "A": A}


# ---- running --------------------------------------------------------------------------------------------------

def _seed_of(*parts):
    h = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()
    return int(h[:8], 16)


class Runner:
    """Plans games, plays them on the simulator (engine/sim.py, or any `play(teams, jobs)`), and keeps the record."""

    def __init__(self, teams, rows, cols, leads, base_seed, play):
        self.teams, self.rows, self.cols, self.leads = teams, rows, cols, leads
        self.base_seed = base_seed
        self.play = play
        self.games = Games()
        self.next_g = {}   # (row index, col index) -> games played there (the r of common random numbers)
        self.rng = random.Random(base_seed)

    def _their_lead(self, c, g):
        """Their lead in the g-th game of a column: drawn by ladder lead share, the same for every row."""
        trio = self.cols[c]
        r = random.Random(_seed_of(self.base_seed, "lead", c, g)).random() * sum(self.leads[m] for m in trio)
        for m in trio:
            r -= self.leads[m]
            if r <= 0:
                return m
        return trio[-1]

    def plan(self, cells, n):
        """n more games on each (row, col) cell."""
        jobs, meta = [], []
        for r, c in cells:
            row = self.rows[r]
            for _ in range(n):
                g = self.next_g.get((r, c), 0)
                self.next_g[(r, c)] = g + 1
                lead_b = self._their_lead(c, g)
                mine = [row.lead] + [m for m in row.trio if m != row.lead]
                theirs = [lead_b] + [m for m in self.cols[c] if m != lead_b]
                v = g % K_VARIANTS
                jobs.append({"a": mine, "va": [0, 0, 0], "b": theirs, "vb": [v, v, v],
                             "mega_a": row.mega, "mega_b": None, "seed": (self.base_seed + g * 7919) % 2**31 + 1})
                meta.append((r, c, lead_b))
        return jobs, meta

    def run(self, jobs, meta, progress=None, chunk=240, stop=None):
        for start in range(0, len(jobs), chunk):
            if stop and stop():
                return
            res = self.play(self.teams, jobs[start:start + chunk])
            for (r, c, lead_b), out in zip(meta[start:start + chunk], res):
                if out.get("error"):
                    self.games.errors += 1
                    continue
                row = self.rows[r]
                self.games.mine.append(row.trio)
                self.games.lead.append(row.lead)
                self.games.mega.append(row.mega if row.mega is not None else -1)
                self.games.theirs.append(self.cols[c])
                self.games.their_lead.append(lead_b)
                self.games.y.append(1.0 if out["winner"] == "a" else 0.0 if out["winner"] == "b" else 0.5)
                self.games.cell.append((r, c))
            if progress:
                progress(len(self.games) + self.games.errors)


def _cells_first_round(rows, cols):
    """Every three against every one of theirs, two games per lead (rows already split by lead)."""
    return [(r, c) for r in range(len(rows)) for c in range(len(cols))]


def _focus(A, q_likely, mix):
    """Rows near the top of any answer, and the columns that answer them best or that they're likely to bring."""
    p, q, _ = mix
    by_best = list(np.argsort(-(A @ q_likely))[:TOP_ROWS])
    by_safe = list(np.argsort(-A.min(axis=1))[:TOP_ROWS])
    by_mix = [i for i in np.argsort(-p) if p[i] >= 0.05][:TOP_ROWS]
    rows = list(dict.fromkeys(int(i) for i in by_best + by_safe + by_mix))
    cells = []
    likely_cols = [int(i) for i in np.argsort(-q_likely)[:3]]
    mix_cols = [int(i) for i in np.argsort(-q) if q[i] >= 0.05]
    for r in rows:
        worst = [int(i) for i in np.argsort(A[r])[:TOP_COLS]]
        for c in dict.fromkeys(worst + likely_cols + mix_cols):
            cells.append((r, c))
    return cells


MIN_GAMES = 300   # a run stopped before this many games has nothing worth showing


def simulate(team, their_sets, fmt, budget_s=BUDGET_S, max_games=MAX_GAMES, play=None, progress=None, seed=None,
             bootstrap=BOOTSTRAP, stop=None):
    """Simulates your team (readTeam output) against their sets (preview.opponent_sets) and returns the answers,
    ready for the UI and the cache (see summarize). `progress(info)` gets {done, planned, elapsed, leading} as games
    finish; `stop()` returning True ends the run early with what has been played (None under MIN_GAMES)."""
    if play is None:
        from metamatch.engine import sim
        play = sim.play
    t0 = time.monotonic()
    my_sets = sim_sets.my_variants(team, fmt)
    their_names = [s["name"] for s in their_sets][:6]
    their_sets = their_sets[:6]
    if len(my_sets) < 3 or len(their_sets) < 3:
        return None
    base_seed = seed if seed is not None else _seed_of([m[0] for m in my_sets], their_sets)
    teams = {"a": my_sets, "b": sim_sets.opponent_variants(their_sets, fmt, k=K_VARIANTS, seed=base_seed)}
    rows = rows_for(my_sets)
    cols = list(combinations(range(len(their_sets)), 3))
    leads = lead_weights(their_names, fmt)
    q_likely = likely_weights(their_names, cols, fmt)
    mu = Matchups(rows, cols, leads)
    runner = Runner(teams, rows, cols, leads, base_seed, play)

    first = _cells_first_round(rows, cols)
    per_cell = max(1, FIRST_ROUND // 3)   # rows are per lead: two games each makes six per three and matchup
    state = {"leading": None, "planned": len(first) * per_cell}
    members = [p["Pokemon"] for p in team.values()]

    def report(done):
        if progress:
            # The rate so far sets how many games the time budget holds
            elapsed = time.monotonic() - t0
            rate = done / elapsed if elapsed > 1 and done else 0
            expect = max(state["planned"], min(max_games, int(rate * budget_s * 0.85))) if rate else state["planned"]
            progress({"done": done, "planned": max(expect, done), "elapsed": elapsed, "budget": budget_s,
                      "leading": state["leading"]})

    jobs, meta = runner.plan(first, per_cell)
    runner.run(jobs, meta, report, stop=stop)
    if len(runner.games) < MIN_GAMES:
        return None
    lam = LAMBDAS[1]
    w = None
    A, w, _ = estimate(mu, runner.games, lam)
    rounds = 0

    def lead_names(A):
        r = rows[int(np.argmax(A @ q_likely))]
        return [members[r.lead]] + [members[m] for m in r.trio if m != r.lead]
    state["leading"] = lead_names(A)
    while time.monotonic() - t0 < budget_s * 0.85 and len(runner.games) < max_games and not (stop and stop()):
        res = answers(A, q_likely)
        cells = _focus(A, q_likely, res["mix"])
        if not cells:
            break
        jobs, meta = runner.plan(cells, ROUND_GAMES)
        # Fit the remaining time: a round only goes out whole if it should finish inside the budget
        rate = (len(runner.games) + runner.games.errors) / max(1e-3, time.monotonic() - t0)
        left = budget_s * 0.85 - (time.monotonic() - t0)
        if len(jobs) / max(rate, 1) > left:
            keep = max(0, int(left * rate))
            jobs, meta = jobs[:keep], meta[:keep]
            if not jobs:
                break
        runner.run(jobs, meta, report, stop=stop)
        A, w, _ = estimate(mu, runner.games, lam, w)
        state["leading"] = lead_names(A)
        rounds += 1
    # Final fit: the ridge strength chosen on held out games, then bootstrap ranges
    X = features(runner.games.mine, runner.games.lead, runner.games.mega, runner.games.theirs, runner.games.their_lead)
    y = np.asarray(runner.games.y, float)
    split = np.array([(i % 2 == 1) for i in range(len(y))])
    lam, lam_scores = choose_lambda(X, y, split)
    A, w, tau2 = estimate(mu, runner.games, lam)
    smoothing = _smoothing_check(runner.games, mu, lam, split)
    res = answers(A, q_likely)
    boot = _bootstrap(mu, runner.games, lam, w, q_likely, res, bootstrap, base_seed, tau2)
    return summarize(team, their_names, rows, cols, A, q_likely, res, boot, runner.games, mu,
                     seconds=time.monotonic() - t0, rounds=rounds, lam=lam, lam_scores=lam_scores, tau2=tau2,
                     smoothing=smoothing)


def _smoothing_check(games, mu, lam, split):
    """Held out log loss of raw matchup rates against the model (fit on the other half): the model should win."""
    if split.sum() < 50:
        return {}
    idx_tr, idx_te = np.where(~split)[0], np.where(split)[0]
    sub = lambda idx: Games(*[[getattr(games, f)[i] for i in idx] for f in ("mine", "lead", "mega", "theirs",
                                                                         "their_lead", "y", "cell")])
    tr, te = sub(idx_tr), sub(idx_te)
    A_model, w, _ = estimate(mu, tr, lam)
    X_te = features(te.mine, te.lead, te.mega, te.theirs, te.their_lead)
    y_te = np.asarray(te.y, float)
    # Raw: the training games' own rate on the same matchup (any lead), with a +1/+2 prior
    wins, count = {}, {}
    for (r, c), yy in zip(tr.cell, tr.y):
        key = (mu.rows[r].trio, mu.rows[r].mega, c)
        wins[key] = wins.get(key, 0) + yy
        count[key] = count.get(key, 0) + 1
    raw = np.array([(wins.get((mu.rows[r].trio, mu.rows[r].mega, c), 0) + 1) /
                    (count.get((mu.rows[r].trio, mu.rows[r].mega, c), 0) + 2) for r, c in te.cell])
    model = _sigmoid(X_te @ w)
    return {"raw": _logloss(y_te, raw), "model": _logloss(y_te, model), "coin": _logloss(y_te, np.full(len(y_te), 0.5)),
            "games": int(len(y_te))}


def _bootstrap(mu, games, lam, w, q_likely, res, n, seed, tau2=0.0):
    """Resampled refits: each answer's win rate under each, how often each pick stays the pick, and every cell's
    range."""
    if n <= 0 or len(games) < 30:
        return None
    rng = np.random.default_rng(seed)
    X = features(games.mine, games.lead, games.mega, games.theirs, games.their_lead)
    y = np.asarray(games.y, float)
    cells = np.asarray(games.cell)
    best_r, safe_r = res["best"], res["safest"]
    p_mix = res["mix"][0]
    vals = {"best": [], "safest": [], "mix": []}
    same = {"best": 0, "safest": 0}
    mats = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        wb = fit(X[idx], y[idx], lam, w, iters=12)
        sub = Games(cell=[tuple(c) for c in cells[idx]], y=list(y[idx]))
        adj, _ = residual_shrink(sub, _sigmoid(X[idx] @ wb), len(mu.rows), len(mu.cols), tau2=tau2)
        A = np.clip(mu.matrix(wb) + adj, 0.001, 0.999)
        mats.append(A)
        vals["best"].append(float(A[best_r] @ q_likely))
        vals["safest"].append(float(A[safe_r].min()))
        vals["mix"].append(float((p_mix @ A).min()))   # the mix's guaranteed rate under this refit
        same["best"] += int(np.argmax(A @ q_likely) == best_r)
        same["safest"] += int(np.argmax(A.min(axis=1)) == safe_r)
    mats = np.array(mats)
    # Basic bootstrap (2 x estimate minus the percentiles): a worst case over columns is biased low under
    # resampling, and this interval corrects for it where plain percentiles don't
    A0 = res["A"]
    point = {"best": float(A0[best_r] @ q_likely), "safest": float(A0[safe_r].min()), "mix": float((p_mix @ A0).min())}
    rng_of = lambda k: [float(np.clip(2 * point[k] - np.percentile(vals[k], 97.5), 0, 1)),
                        float(np.clip(2 * point[k] - np.percentile(vals[k], 2.5), 0, 1))]
    return {"best": rng_of("best"), "safest": rng_of("safest"), "mix": rng_of("mix"),
            "stable": {k: v / n for k, v in same.items()},
            "cell_lo": np.percentile(mats, 2.5, axis=0), "cell_hi": np.percentile(mats, 97.5, axis=0)}


def summarize(team, their_names, rows, cols, A, q_likely, res, boot, games, mu, **info):
    """A plain dict for the UI and the cache: names instead of indexes."""
    members = [p["Pokemon"] for p in team.values()]
    mega_name = {}
    for i, p in enumerate(team.values()):
        mega_name[i] = p.get("Forme") if p.get("Forme") and "-Mega" in p["Forme"] else None

    def row_info(r):
        row = rows[r]
        return {"trio": [members[i] for i in [row.lead] + [m for m in row.trio if m != row.lead]],
                "lead": members[row.lead], "mega": members[row.mega] if row.mega is not None else None,
                "mega_forme": mega_name.get(row.mega) if row.mega is not None else None}

    col_names = [[their_names[i] for i in c] for c in cols]
    p, q, value = res["mix"]
    # Each three's best lead (and Mega): the row that does best against their likely picks
    by_trio = {}
    for r, row in enumerate(rows):
        key = (row.trio, row.mega)
        v = float(A[r] @ q_likely)
        if key not in by_trio or v > by_trio[key][1]:
            by_trio[key] = (r, v)
    trio_rows = sorted((r for r, _ in by_trio.values()), key=lambda r: -float(A[r] @ q_likely))
    leads_of = lambda r: [{"lead": members[rows[x].lead], "win": float(A[x] @ q_likely)}
                          for x in range(len(rows)) if rows[x].trio == rows[r].trio and rows[x].mega == rows[r].mega]
    games_in = np.zeros(A.shape)
    for r, c in games.cell:
        games_in[r, c] += 1
    out = {
        "version": __import__("metamatch.engine.sim", fromlist=["VERSION"]).VERSION,
        "games": len(games), "errors": games.errors, "seconds": round(info.get("seconds", 0), 1),
        "rounds": info.get("rounds", 0),
        "members": members, "their": their_names,
        "rows": [row_info(r) for r in range(len(rows))], "cols": col_names,
        "matrix": A.round(4).tolist(), "likely": q_likely.round(4).tolist(),
        "games_in": games_in.astype(int).tolist(),
        "best": dict(row=res["best"], win=float(A[res["best"]] @ q_likely), **row_info(res["best"]),
                     leads=leads_of(res["best"])),
        "safest": dict(row=res["safest"], win=float(A[res["safest"]].min()),
                       worst=col_names[int(np.argmin(A[res["safest"]]))], **row_info(res["safest"]),
                       leads=leads_of(res["safest"])),
        "mix": {"value": value,
                "rows": [dict(row=int(i), share=float(p[i]), **row_info(int(i))) for i in np.argsort(-p) if p[i] >= 0.05],
                "threats": [{"trio": col_names[int(i)], "share": float(q[i])} for i in np.argsort(-q) if q[i] >= 0.05]},
        "trio_rows": [int(r) for r in trio_rows],
        "model": {"lambda": info.get("lam"), "lambda_scores": {str(k): v for k, v in (info.get("lam_scores") or {}).items()},
                  "tau2": info.get("tau2"), "heldout": info.get("smoothing")},
    }
    if boot:
        out["best"]["range"] = boot["best"]
        out["safest"]["range"] = boot["safest"]
        out["mix"]["range"] = boot["mix"]
        out["best"]["stable"] = boot["stable"]["best"]
        out["safest"]["stable"] = boot["stable"]["safest"]
        out["cell_lo"] = boot["cell_lo"].round(4).tolist()
        out["cell_hi"] = boot["cell_hi"].round(4).tolist()
    return out


# ---- cache ----------------------------------------------------------------------------------------------------

def cache_key(team, their_sets, fmt, budget_s):
    from metamatch.engine import sim
    my = [m[0] for m in sim_sets.my_variants(team, fmt)]
    return hashlib.sha256(json.dumps([sim.VERSION, fmt, my, their_sets, budget_s], sort_keys=True,
                                     default=str).encode()).hexdigest()[:20]


def _cache_dir():
    return config.JSON_DIR.parent / "cache" / "sim"


def cached(key):
    try:
        return json.loads((_cache_dir() / f"{key}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def store(key, result):
    try:
        d = _cache_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{key}.json").write_text(json.dumps(result), encoding="utf-8")
    except OSError:
        pass
