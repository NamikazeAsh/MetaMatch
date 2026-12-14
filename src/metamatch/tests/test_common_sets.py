"""common_sets: the ways a species is run, its plain entry and its Megas, each with its own set."""
import unittest
from unittest.mock import patch

from metamatch.engine.dex import mega_label
from metamatch.engine.sets import common_sets


def _entry(usage, item, mega_of=None):
    e = {"usage": usage, "Abilities": {"innerfocus": 100}, "Items": {item: 100}, "Spreads": {"Jolly:0/32/0/0/2/32": 100},
         "Moves": {"closecombat": 90, "extremespeed": 60}}
    if mega_of:
        e["mega_of"] = mega_of
    return e


DATA = {
    "Lucario-Mega-Z": _entry(0.06, "lucarionitez", "Lucario"),
    "Lucario-Mega": _entry(0.04, "lucarionite", "Lucario"),
    "Garchomp": _entry(0.30, "focussash"),
    "Garchomp-Mega-Z": _entry(0.03, "garchompitez", "Garchomp"),
    "Rotom": _entry(0.05, "choicescarf"),
    "Rotom-Wash": _entry(0.20, "leftovers"),
}


@patch("metamatch.engine.sets.load_all_ratings", return_value={})
@patch("metamatch.engine.sets.load_chaos_data", return_value=DATA)
class TestCommonSets(unittest.TestCase):
    def test_megas_split_with_shares(self, *_):
        out = common_sets("Lucario", "championsranked")
        self.assertEqual([f for f, _, _ in out], ["Lucario-Mega-Z", "Lucario-Mega"])
        self.assertAlmostEqual(sum(sh for _, sh, _ in out), 1.0)
        self.assertEqual(out[0][2]["item"], "Lucarionite Z")

    def test_a_rare_variant_is_left_out(self, *_):
        self.assertEqual([f for f, _, _ in common_sets("Garchomp", "championsranked")], ["Garchomp"])

    def test_other_formes_are_other_pokemon(self, *_):
        self.assertEqual([f for f, _, _ in common_sets("Rotom", "championsranked")], ["Rotom"])

    def test_no_data(self, *_):
        self.assertEqual(common_sets("Pikachu", "championsranked"), [])


class TestMegaLabel(unittest.TestCase):
    def test_names(self):
        self.assertEqual(mega_label("Lucario-Mega-Z"), "Mega Lucario Z")
        self.assertEqual(mega_label("Salamence-Mega"), "Mega Salamence")
        self.assertEqual(mega_label("Garchomp"), "Garchomp")


if __name__ == "__main__":
    unittest.main()
