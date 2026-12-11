"""Popular trios for bring 3 singles: cores from the game's teammate lists, trios counted from replays."""
import unittest
from collections import namedtuple
from unittest import mock

from metamatch.engine import preview, trios

LISTS = {"A": ["B", "C", "D"], "B": ["A", "C"], "C": ["A", "B"], "D": ["A"], "E": ["F"], "F": []}
RANKS = {"A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6}


class TestCoreStrength(unittest.TestCase):
    def test_a_linked_triangle_scores(self):
        score, evidence = trios.core_strength(("A", "B", "C"), LISTS, RANKS)
        self.assertGreater(score, 0)
        self.assertEqual(len(evidence), 3)

    def test_an_unlinked_third_scores_nothing(self):
        # D links to A only; B and D are never on each other's lists
        self.assertEqual(trios.core_strength(("A", "B", "D"), LISTS, RANKS)[0], 0)
        self.assertEqual(trios.core_strength(("A", "E", "F"), LISTS, RANKS)[0], 0)

    def test_a_lower_ranked_mate_high_on_a_list_says_more(self):
        # Being A's #1 teammate means more for the #6 Pokemon than for the #2
        lists = {"A": ["F", "B"]}
        self.assertGreater(trios._link("A", "F", lists, RANKS)[0], trios._link("A", "B", lists, RANKS)[0])


class TestReplayTrios(unittest.TestCase):
    ROWS = [{"brought": ["Garchomp", "Primarina", "Heatran"], "lead": "Garchomp"},
            {"brought": ["Primarina", "Heatran", "Garchomp"], "lead": "Primarina"},
            {"brought": ["Garchomp", "Primarina"], "lead": "Garchomp"}]

    def test_only_full_brings_count(self):
        trios.clear_caches()
        with mock.patch.object(trios, "_species", lambda n, f: n), \
                mock.patch("metamatch.engine.team_neighbors._corpus_file", lambda: {"formats": {"x": self.ROWS}}):
            counts, leads = trios.replay_trios("x")
        trios.clear_caches()
        key = frozenset(("Garchomp", "Primarina", "Heatran"))
        self.assertEqual(counts[key], 2)
        self.assertEqual(sum(counts.values()), 2)
        self.assertEqual(leads[key]["Garchomp"], 1)


class TestLikelyBrought(unittest.TestCase):
    def test_weights_and_the_known_core(self):
        six = ["A", "B", "C", "D", "E", "F"]
        with mock.patch.object(trios, "_lists", lambda f: ({}, LISTS)), \
                mock.patch.object(trios, "_ranks", lambda f: RANKS), \
                mock.patch.object(trios, "replay_trios", lambda f: ({}, {})), \
                mock.patch.object(trios, "_species", lambda n, f: n), \
                mock.patch.object(trios, "_usage", lambda n, f: 0.1):
            ranked = trios.likely_brought(six, "x", n=20)
        self.assertEqual(len(ranked), 20)
        self.assertAlmostEqual(sum(w for _, w in ranked), 1.0)
        self.assertEqual(set(ranked[0][0]), {"A", "B", "C"})


Cell = namedtuple("Cell", "verdict")
Row = namedtuple("Row", "name cells")


class TestBringThreeWeights(unittest.TestCase):
    def rows(self):
        # x1 beats t1, x2 beats t2, x3 beats t3, x4 beats t1 and t4
        wins = {"x1": {"t1"}, "x2": {"t2"}, "x3": {"t3"}, "x4": {"t1", "t4"}}
        return [Row(t, {m: Cell("win" if t in w else "lose") for m, w in wins.items()}) for t in ("t1", "t2", "t3", "t4")]

    def test_worst_case_still_first(self):
        rows, members = self.rows(), ["x1", "x2", "x3", "x4"]
        plain = preview.bring_three(rows, members)
        likely = {frozenset(("t1", "t2", "t3")): 1.0}
        weighted = preview.bring_three(rows, members, likely=likely)
        self.assertEqual([w for _, w, _ in plain], [w for _, w, _ in weighted])
        self.assertEqual(preview.answered(rows, weighted[0][0], ("t1", "t2", "t3")), 3)


if __name__ == "__main__":
    unittest.main()


class TestPreviousRegulation(unittest.TestCase):
    """Games from the previous regulation count half, and only teams still legal now count at all."""

    def setUp(self):
        trios.clear_caches()
        self.now = [{"team": ["A", "B", "C", "D", "E", "F"], "brought": ["A", "B", "C"], "lead": "A"}]
        self.prev = [{"team": ["A", "B", "C", "D", "E", "F"], "brought": ["A", "B", "C"], "lead": "B"},
                     {"team": ["A", "B", "C", "D", "E", "Gone"], "brought": ["A", "B", "Gone"], "lead": "Gone"}]
        rows = {"fmt": self.now, "fmt_prev": self.prev}
        self.patches = [
            mock.patch.object(trios, "_corpus_rows", side_effect=lambda f: rows.get(f, [])),
            mock.patch.object(trios, "_species", side_effect=lambda n, f: n),
            mock.patch("metamatch.engine.team_fill._known", return_value={}),
            mock.patch("metamatch.engine.team_fill._as_listed", side_effect=lambda n, f, k: None if n == "Gone" else n),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        trios.clear_caches()

    def test_half_weight_and_legal_only(self):
        counts, leads = trios.replay_trios("fmt")
        self.assertEqual(counts[frozenset("ABC")], 1 + trios.PREV_WEIGHT)
        self.assertNotIn(frozenset(["A", "B", "Gone"]), counts)
        self.assertEqual(trios.replay_games("fmt")[frozenset("ABC")], 2)

    def test_lead_rates_weighted(self):
        rates = trios.bring_rates("fmt", min_teams=1)
        self.assertEqual(rates["A"]["teams"], 2)
        self.assertAlmostEqual(rates["A"]["lead"], 1 / (1 + trios.PREV_WEIGHT))
