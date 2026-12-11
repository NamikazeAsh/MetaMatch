"""Bring 3 of 6: the pick against one six, the rules it keeps, and the pick across the ladder."""
import unittest
from collections import namedtuple
from unittest import mock

from metamatch import config
from metamatch.engine import bring, preview

Cell = namedtuple("Cell", "verdict")
Row = namedtuple("Row", "name cells")


def _team(names, items=None):
    items = items or {}
    return {str(i): {"Pokemon": n, "Item": items.get(n, ""), "Moves": [], "Type": ["Normal"]} for i, n in enumerate(names)}


def _rows(wins, losses, theirs):
    """Rows where wins[m] / losses[m] are the names member m beats / loses to; anything else is even."""
    members = set(wins) | set(losses)
    return [Row(t, {m: Cell("win" if t in wins.get(m, ()) else "lose" if t in losses.get(m, ()) else "even")
                    for m in members}) for t in theirs]


THEIRS = ["t1", "t2", "t3", "t4", "t5", "t6"]

# These tests check the rules and the hand score; the learned ranking has its own (test_bring_model.py)
_no_model = mock.patch.object(bring, "model", return_value=None)


def setUpModule():
    _no_model.start()


def tearDownModule():
    _no_model.stop()


class TestPayoff(unittest.TestCase):
    def setUp(self):
        self.team = _team(["a", "b", "c", "d"])
        rows = _rows({"a": {"t1"}, "b": {"t1", "t2"}}, {"c": {"t3"}, "d": {"t3"}}, THEIRS)
        self.b = bring.board(self.team, rows, "championsranked", engines=[], prior={})

    def test_answers_and_second_answers(self):
        self.assertEqual(bring.payoff(self.b, ("a", "b", "c"), ("t1", "t4", "t5")), 1.25)
        self.assertEqual(bring.payoff(self.b, ("a", "b", "c"), ("t2", "t4", "t5")), 1.0)

    def test_a_pokemon_beating_two_costs(self):
        self.assertEqual(bring.payoff(self.b, ("a", "c", "d"), ("t3", "t4", "t5")), -0.5)


class TestPick(unittest.TestCase):
    def test_trio_that_answers_everything_wins(self):
        wins = {"a": {"t1", "t2"}, "b": {"t3", "t4"}, "c": {"t5", "t6"}, "d": {"t1"}, "e": set(), "f": set()}
        rows = _rows(wins, {}, THEIRS)
        b = bring.board(_team(list(wins)), rows, "championsranked", engines=[], prior={})
        best = bring.best_three(b, THEIRS)[0]
        self.assertEqual(set(best["trio"]), {"a", "b", "c"})

    def test_two_megas_are_kept_apart(self):
        wins = {"Charizard-Mega-Y": set(THEIRS[:3]), "Garchomp-Mega": set(THEIRS[3:]), "c": {"t1"}, "d": {"t4"}}
        rows = _rows(wins, {}, THEIRS)
        b = bring.board(_team(list(wins)), rows, "championsranked", engines=[], prior={})
        for r in bring.best_three(b, THEIRS):
            self.assertLessEqual(len(set(r["trio"]) & b.megas), 1)

    def test_held_stone_counts_as_a_mega(self):
        b = bring.board(_team(["Golisopod", "x", "y"], {"Golisopod": "Golisopite"}), _rows({}, {}, THEIRS),
                        "championsranked", engines=[], prior={})
        self.assertIn("Golisopod", b.megas)

    def test_setter_without_its_user_is_flagged(self):
        wins = {"Pelipper": set(THEIRS), "Barraskewda": set(), "c": set(THEIRS), "d": set(THEIRS)}
        rows = _rows(wins, {}, THEIRS)
        b = bring.board(_team(list(wins)), rows, "championsranked",
                        engines=[("Rain", {"Pelipper"}, {"Barraskewda"})], prior={})
        notes = bring.warnings(b, ("Pelipper", "c", "d"), THEIRS, {}, "championsranked")
        self.assertTrue(any("Pelipper sets rain" in n for n in notes))
        best = bring.best_three(b, THEIRS)[0]["trio"]
        self.assertTrue("Pelipper" not in best or "Barraskewda" in best)


class TestTwoMegaOptions(unittest.TestCase):
    """Two stone holders can come together: one Mega Evolves, the other plays in base form, whichever is better."""

    def test_both_holders_brought_and_the_better_one_evolves(self):
        team = _team(["Raichu", "Staraptor", "c", "d", "e", "f"], {"Raichu": "Raichunite Y", "Staraptor": "Staraptite"})
        mega = {"Raichu": {"t1", "t2", "t3"}, "Staraptor": {"t4", "t5", "t6"}, "c": set(), "d": set()}
        base = {"Raichu": {"t1"}, "Staraptor": {"t4", "t5"}}
        b = bring.board(team, _rows(mega, {}, THEIRS), "championsranked", engines=[],
                        base_rows={None: _rows(base, {}, THEIRS)}, prior={})
        self.assertEqual(bring.payoff_by(b, ("Raichu", "Staraptor", "c"), ("t1", "t2", "t3"))[1], "Raichu")
        self.assertEqual(bring.payoff_by(b, ("Raichu", "Staraptor", "c"), ("t4", "t5", "t6"))[1], "Staraptor")
        # Raichu evolving still leaves base Staraptor beating t4 and t5: worth more than either holder alone
        self.assertEqual(bring.payoff(b, ("Raichu", "Staraptor", "c"), ("t1", "t4", "t5")), 3.0)
        best = bring.best_three(b, THEIRS)[0]
        self.assertEqual({"Raichu", "Staraptor"} <= set(best["trio"]), True)
        self.assertIn(best["mega"], ("Raichu", "Staraptor"))


class TestWeather(unittest.TestCase):
    """A sweeper that needs a setter's weather comes with it, and a three that brings the setter is judged with the
    weather up."""

    def setUp(self):
        wins = {"Torkoal": set(), "Venusaur": {"t1", "t2"}, "c": {"t3"}, "d": {"t4"}, "e": set(), "f": set()}
        sun = dict(wins, Venusaur={"t1", "t2", "t3", "t4", "t5", "t6"})
        self.b = bring.board(_team(list(wins)), _rows(wins, {}, THEIRS), "championsranked",
                             engines=[bring.Eng("Sun", {"Torkoal"}, {"Venusaur"}, "sun")],
                             field_rows={"sun": _rows(sun, {}, THEIRS)}, prior={})

    def test_user_without_its_setter_is_marked_down_and_flagged(self):
        for r in bring.best_three(self.b, THEIRS)[:3]:
            self.assertTrue("Venusaur" not in r["trio"] or "Torkoal" in r["trio"])
        notes = bring.warnings(self.b, ("Venusaur", "c", "d"), THEIRS, {}, "championsranked")
        self.assertTrue(any("Venusaur needs Torkoal" in n for n in notes))

    def test_the_setter_brings_its_field(self):
        best = bring.best_three(self.b, THEIRS)[0]["trio"]
        self.assertIn("Torkoal", best)
        self.assertIn("Venusaur", best)
        self.assertEqual(bring.lead_for(self.b, best, {}), "Torkoal")


class TestLeadPrior(unittest.TestCase):
    def test_strong_players_lead_breaks_an_even_matchup(self):
        wins = {"a": {"t1"}, "b": {"t1"}, "c": set(), "d": set()}
        b = bring.board(_team(list(wins)), _rows(wins, {}, THEIRS), "championsranked", engines=[],
                        prior={"b": {"brought": 0.5, "lead": 0.6}, "a": {"brought": 0.5, "lead": 0.05}})
        self.assertEqual(bring.lead_for(b, ("a", "b", "c"), {"t1": 1.0}), "b")


class TestBringCount(unittest.TestCase):
    def test_only_the_ranked_ladder_brings_three(self):
        self.assertTrue(preview.is_bring_three("championsranked"))
        self.assertFalse(preview.is_bring_three("gen9championsou"))
        self.assertEqual(config.bring_count("gen9ou"), 6)


class TestMeta(unittest.TestCase):
    def test_main_bring_is_the_most_chosen(self):
        wins = {"a": {"p", "q", "r"}, "b": {"s", "u", "v"}, "c": {"w", "x", "y"}, "d": {"p"}, "e": set(), "f": set()}
        theirs = sorted({n for w in wins.values() for n in w} | {"z"})
        rows = _rows(wins, {}, theirs)
        corpus = [{"team": ["p", "q", "s", "w", "x", "z"]}, {"team": ["p", "r", "u", "y", "w", "z"]},
                  {"team": ["q", "r", "s", "v", "x", "y"]}]
        with mock.patch.object(bring, "_engines", return_value=[]), \
                mock.patch("metamatch.engine.trios.likely_brought", return_value=[]), \
                mock.patch.object(bring, "lead_chances", return_value={}), \
                mock.patch.object(bring, "_answers", return_value={"beats": [], "struggles": []}), \
                mock.patch("metamatch.engine.team_fill._known", return_value={}), \
                mock.patch("metamatch.engine.team_fill._as_listed", side_effect=lambda n, f, k: n):
            m = bring.meta_threes(_team(list(wins)), "championsranked", rows=rows, corpus=corpus)
        self.assertEqual(set(m["main"]["trio"]), {"a", "b", "c"})
        self.assertAlmostEqual(m["main"]["share"], 1.0)
        self.assertLess(m["cut"]["e"], bring.RARE_CUT)


if __name__ == "__main__":
    unittest.main()
