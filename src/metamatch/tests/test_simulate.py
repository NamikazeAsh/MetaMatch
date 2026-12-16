"""Bring 3 simulator: the game solver, the model and rounds on a fake simulator, and the sidecar when it's installed."""
import math
import random
import unittest
from itertools import combinations

import numpy as np

from metamatch.engine import preview, sim, sim_sets, simulate
from metamatch.team import readTeam

FMT = "championsranked"
THEIRS = "Garchomp, Charizard, Aegislash, Golisopod, Primarina, Kingambit"


def _sample_team():
    import json
    from metamatch import config
    teams = json.loads((config.JSON_DIR / "sample_teams.json").read_text(encoding="utf-8"))
    text = next(t["team"] for t in teams if t["format"] == FMT)
    return readTeam(text, FMT)[0]


class TestZeroSum(unittest.TestCase):
    def test_rock_paper_scissors_is_a_third_each(self):
        A = np.array([[0.5, 0.0, 1.0], [1.0, 0.5, 0.0], [0.0, 1.0, 0.5]])
        p, q, value = simulate.solve_zero_sum(A)
        np.testing.assert_allclose(p, [1 / 3] * 3, atol=0.02)
        np.testing.assert_allclose(q, [1 / 3] * 3, atol=0.02)
        self.assertAlmostEqual(value, 0.5, places=2)

    def test_a_dominated_row_gets_no_weight(self):
        A = np.array([[0.7, 0.6], [0.4, 0.3], [0.6, 0.65]])
        p, _, _ = simulate.solve_zero_sum(A)
        self.assertLess(p[1], 0.01)

    def test_answers_from_a_matrix(self):
        A = np.array([[0.9, 0.1], [0.6, 0.55]])
        res = simulate.answers(A, np.array([0.8, 0.2]))
        self.assertEqual(res["best"], 0)       # 0.74 against their likely picks
        self.assertEqual(res["safest"], 1)     # 0.55 against their best reply, against 0.1
        p, q, value = res["mix"]
        self.assertAlmostEqual(value, float((p @ A).min()))


class TestModel(unittest.TestCase):
    def test_recovers_a_planted_matchup(self):
        """Member 0 beats their member 0 hard; the fit should find that pair term."""
        rng = np.random.default_rng(1)
        trios = list(combinations(range(6), 3))
        mine, theirs, y = [], [], []
        for _ in range(4000):
            a, b = trios[rng.integers(20)], trios[rng.integers(20)]
            p = 0.8 if (0 in a and 0 in b) else 0.5
            mine.append(a), theirs.append(b), y.append(float(rng.random() < p))
        n = len(y)
        X = simulate.features(mine, [t[0] for t in mine], [-1] * n, theirs, [t[0] for t in theirs])
        w = simulate.fit(X, np.array(y), lam=2.0)
        both = simulate.features([(0, 1, 2)], [1], [-1], [(0, 3, 4)], [3])
        neither = simulate.features([(1, 2, 3)], [1], [-1], [(1, 3, 4)], [3])
        self.assertGreater(float(simulate._sigmoid(both @ w)[0]), 0.7)
        self.assertLess(abs(float(simulate._sigmoid(neither @ w)[0]) - 0.5), 0.08)

    def test_draws_count_as_half(self):
        X = simulate.features([(0, 1, 2)] * 40, [0] * 40, [-1] * 40, [(0, 1, 2)] * 40, [0] * 40)
        w = simulate.fit(X, np.full(40, 0.5), lam=1.0)
        self.assertAlmostEqual(float(simulate._sigmoid(X[:1] @ w)[0]), 0.5, places=3)

    def test_rows_split_by_lead_and_mega(self):
        sets = [[{"item": "Salamencite"}], [{"item": "Garchompite Z"}], [{"item": ""}], [{"item": ""}],
                [{"item": ""}], [{"item": ""}]]
        rows = simulate.rows_for(sets)
        # 20 threes x 3 leads, and the 4 threes holding both stones once more for the other Mega
        self.assertEqual(len(rows), 20 * 3 + 4 * 3)
        both = [r for r in rows if set(r.trio) >= {0, 1}]
        self.assertEqual({r.mega for r in both}, {0, 1})


def _fake_play(strength):
    """A simulator where a three's strength decides the odds; deterministic per seed."""
    def play(teams, jobs):
        out = []
        for j in jobs:
            s = sum(strength[m] for m in j["a"]) - sum(strength.get(("b", m), 0) for m in j["b"])
            p = 1 / (1 + math.exp(-s))
            r = random.Random(f'{j["seed"]}|{sorted(j["a"])}|{sorted(j["b"])}|{j["a"][0]}|{j["b"][0]}').random()
            out.append({"winner": "a" if r < p else "b", "turns": 10})
        return out
    return play


class TestRounds(unittest.TestCase):
    def test_finds_the_strongest_three_on_a_fake_simulator(self):
        team = _sample_team()
        sets, _ = preview.opponent_sets(THEIRS, FMT)
        strength = {0: 0.0, 1: 0.0, 2: 0.0, 3: 1.2, 4: 1.0, 5: 0.9}   # members 3, 4 and 5 are the strong ones
        res = simulate.simulate(team, sets, FMT, budget_s=600, max_games=6000, play=_fake_play(strength), seed=5, bootstrap=10)
        self.assertIsNotNone(res)
        members = list(p["Pokemon"] for p in team.values())
        strong = {members[3], members[4], members[5]}
        self.assertEqual(set(res["best"]["trio"]), strong)
        self.assertEqual(res["errors"], 0)
        lo, hi = res["best"]["range"]
        self.assertLessEqual(lo, res["best"]["win"])
        self.assertGreaterEqual(hi, res["best"]["win"])
        self.assertAlmostEqual(sum(m["share"] for m in res["mix"]["rows"]), 1.0, delta=0.1)

    def test_progress_and_stop(self):
        team = _sample_team()
        sets, _ = preview.opponent_sets(THEIRS, FMT)
        seen = []
        stop_after = {"n": 0}

        def stop():
            stop_after["n"] += 1
            return bool(seen) and seen[-1]["done"] >= 600
        res = simulate.simulate(team, sets, FMT, budget_s=30, play=_fake_play({i: 0.1 * i for i in range(6)}), seed=2,
                                bootstrap=0, progress=seen.append, stop=stop)
        self.assertIsNotNone(res)
        self.assertLess(res["games"], 2000)            # stopped well before the budget ran out
        self.assertTrue(all(x["done"] <= x["planned"] for x in seen))
        early = simulate.simulate(team, sets, FMT, budget_s=30, play=_fake_play({}), seed=2, bootstrap=0,
                                  stop=lambda: True)
        self.assertIsNone(early)                       # nothing played: nothing to show

    def test_same_seed_same_answer(self):
        team = _sample_team()
        sets, _ = preview.opponent_sets(THEIRS, FMT)
        strength = {0: 0.3, 1: 0.0, 2: 0.6, 3: 0.2, 4: 0.5, 5: 0.1}
        kw = dict(budget_s=600, max_games=3000, play=_fake_play(strength), seed=9, bootstrap=0)
        a, b = simulate.simulate(team, sets, FMT, **kw), simulate.simulate(team, sets, FMT, **kw)
        self.assertEqual(a["best"]["trio"], b["best"]["trio"])
        self.assertEqual(a["matrix"], b["matrix"])


class TestSets(unittest.TestCase):
    def test_draws_keep_the_item_rules(self):
        from metamatch.engine.dex import dex_for_format, to_id
        from metamatch.engine.sets import CHOICE_ITEMS, CHOICE_STATUS_OK
        dex = dex_for_format(FMT)
        sets, _ = preview.opponent_sets(THEIRS, FMT)
        variants = sim_sets.opponent_variants(sets, FMT, k=12, seed=3)
        self.assertEqual(len(variants), 6)
        for v in range(12):
            items = [variants[i][v]["item"] for i in range(6)]
            self.assertEqual(len(set(items)), len(items), f"Item Clause broken: {items}")
        for member in variants:
            for s in member:
                self.assertTrue(1 <= len(s["moves"]) <= 4)
                self.assertEqual(len(set(s["moves"])), len(s["moves"]))
                self.assertNotIn("-Mega", s["species"])   # Megas play as their base Pokemon with the stone
                item = to_id(s["item"])
                for m in s["moves"]:
                    cat = (dex.move(m) or {}).get("category")
                    if item in CHOICE_ITEMS and cat == "Status":
                        self.assertIn(to_id(m), CHOICE_STATUS_OK)
                    if item == "assaultvest":
                        self.assertNotEqual(cat, "Status")

    def test_a_mega_plays_with_its_base_ability(self):
        sets, _ = preview.opponent_sets("Golisopod", FMT)
        s = sim_sets.opponent_variants(sets, FMT, k=1, seed=1)[0][0]
        self.assertEqual(s["species"], "Golisopod")
        self.assertEqual(s["item"], "Golisopite")
        self.assertEqual(s["ability"], "Emergency Exit")

    def test_your_team_plays_as_pasted(self):
        team = _sample_team()
        mine = sim_sets.my_variants(team, FMT)
        first = next(iter(team.values()))
        self.assertEqual(mine[0][0]["species"], first["Pokemon"])
        self.assertEqual(mine[0][0]["moves"], [m["name"] for m in first["Moves"]])
        self.assertEqual(sum(mine[0][0]["evs"].values()), sum(first["SP"].values()))


@unittest.skipUnless(sim.status() == "ready", "the battle simulator isn't installed (npm install in engine/sim)")
class TestSidecar(unittest.TestCase):
    def test_games_finish_without_errors(self):
        team = _sample_team()
        sets, _ = preview.opponent_sets(THEIRS, FMT)
        teams = {"a": sim_sets.my_variants(team, FMT), "b": sim_sets.opponent_variants(sets, FMT, k=2, seed=1)}
        jobs = [{"a": [0, 1, 2], "va": [0, 0, 0], "b": [3, 4, 5], "vb": [g % 2] * 3, "mega_a": 0, "mega_b": None,
                 "seed": g + 1} for g in range(24)]
        res = sim.play(teams, jobs)
        self.assertEqual(len(res), 24)
        self.assertFalse([r for r in res if r.get("error")])
        self.assertTrue(all(r["winner"] in ("a", "b", None) for r in res))
        again = sim.play(teams, jobs[:4])
        self.assertEqual([r["winner"] for r in again], [r["winner"] for r in res[:4]])


if __name__ == "__main__":
    unittest.main()
