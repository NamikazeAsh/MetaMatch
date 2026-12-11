"""The learned bring 3 ranking: the pure Python tree evaluator matches LightGBM, the app falls back to the hand score
without a model, and the game's rules still filter what a model can pick."""
import unittest
from unittest import mock

from metamatch.engine import bring
from metamatch.tests.test_bring import THEIRS, _rows, _team

try:
    import lightgbm  # noqa: F401
    import numpy as np
    HAVE_LGB = True
except ImportError:
    HAVE_LGB = False


@unittest.skipUnless(HAVE_LGB, "needs lightgbm (training only)")
class TestEvaluator(unittest.TestCase):
    def test_matches_lightgbm(self):
        import lightgbm as lgb
        rng = np.random.default_rng(0)
        X = rng.normal(size=(400, 5))
        y = (X[:, 0] + 0.5 * X[:, 1] > 0).astype(int)
        m = lgb.LGBMRanker(n_estimators=30, num_leaves=7, min_child_samples=5, verbose=-1)
        m.fit(X, y, group=[20] * 20)
        dumped = {"trees": [{"tree_structure": t["tree_structure"]} for t in m.booster_.dump_model()["tree_info"]]}
        test = rng.normal(size=(50, 5))
        ours = np.array([bring.model_score(dumped, list(x)) for x in test])
        self.assertLess(float(np.max(np.abs(ours - m.predict(test)))), 1e-6)


class TestScoring(unittest.TestCase):
    def setUp(self):
        wins = {"a": {"t1", "t2"}, "b": {"t3", "t4"}, "c": {"t5", "t6"}, "d": {"t1"}, "e": set(), "f": set()}
        self.b = bring.board(_team(list(wins)), _rows(wins, {}, THEIRS), "championsranked", engines=[], prior={})

    def test_no_model_uses_the_hand_score(self):
        with mock.patch.object(bring, "model", return_value=None):
            best = bring.best_three(self.b, THEIRS)[0]
        self.assertEqual(set(best["trio"]), {"a", "b", "c"})

    def test_a_model_decides_the_order(self):
        # One tree: threes with no answer to their six (cover feature at index 2 low) score highest
        tree = {"split_feature": 2, "threshold": 0.4, "default_left": True,
                "left_child": {"leaf_value": 5.0}, "right_child": {"leaf_value": 0.0}}
        fake = {"trees": [{"tree_structure": tree}], "habits": {}, "features": []}
        with mock.patch.object(bring, "model", return_value=fake):
            best = bring.best_three(self.b, THEIRS)[0]
        self.assertEqual(best["score"], 5.0)
        self.assertNotEqual(set(best["trio"]), {"a", "b", "c"})   # the hand score's best covers all six

    def test_rules_still_filter_with_a_model(self):
        team = _team(["Charizard-Mega-Y", "Garchomp-Mega", "c", "d"])
        b = bring.board(team, _rows({}, {}, THEIRS), "championsranked", engines=[], prior={})
        fake = {"trees": [{"tree_structure": {"leaf_value": 1.0}}], "habits": {}, "features": []}
        with mock.patch.object(bring, "model", return_value=fake):
            for r in bring.best_three(b, THEIRS):
                self.assertLessEqual(len(set(r["trio"]) & b.megas), 1)


if __name__ == "__main__":
    unittest.main()
