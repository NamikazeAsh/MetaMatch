"""Edits to the open team: swapping a member, giving one a new spread."""
import unittest

from metamatch import team_edit
from metamatch.auditor import load_chaos_data

PASTE = """Gholdengo @ Choice Scarf
Ability: Good as Gold
Tera Type: Steel
EVs: 252 SpA / 4 SpD / 252 Spe
Timid Nature
- Make It Rain
- Shadow Ball

Great Tusk @ Booster Energy
Ability: Protosynthesis
EVs: 252 Atk / 4 SpD / 252 Spe
Jolly Nature
- Headlong Rush
- Rapid Spin"""
TEAM = {"0": {"Pokemon": "Gholdengo", "Item": "Choice Scarf"}, "1": {"Pokemon": "Great Tusk", "Item": "Booster Energy"}}


class TestSpread(unittest.TestCase):
    def test_new_spread_replaces_only_that_member(self):
        out = team_edit.spread_paste(PASTE, TEAM, "Great Tusk", "Adamant", {"hp": 252, "atk": 252, "spe": 4})
        tusk = out.split("\n\n")[1]
        self.assertIn("EVs: 252 HP / 252 Atk / 4 Spe\nAdamant Nature\n- Headlong Rush", tusk)
        self.assertNotIn("Jolly", tusk)
        self.assertEqual(out.split("\n\n")[0], PASTE.split("\n\n")[0])

    def test_unknown_member(self):
        self.assertIsNone(team_edit.spread_paste(PASTE, TEAM, "Kingambit", "Adamant", {"atk": 252}))


@unittest.skipUnless(load_chaos_data("gen9ou"), "needs usage stats")
class TestSwap(unittest.TestCase):
    def test_swap_keeps_the_slot_and_the_rest(self):
        out = team_edit.swap_paste(PASTE, TEAM, "Great Tusk", "Kingambit", "gen9ou")
        blocks = out.split("\n\n")
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[0], PASTE.split("\n\n")[0])
        self.assertTrue(blocks[1].startswith("Kingambit"))

    def test_add_to_a_free_slot(self):
        out = team_edit.swap_paste(PASTE, TEAM, None, "Kingambit", "gen9ou")
        self.assertEqual(len(out.split("\n\n")), 3)


class TestRankedLeads(unittest.TestCase):
    def test_ranked_leads_come_from_replays(self):
        from metamatch import meta_trends
        from metamatch.engine import trios
        rates = trios.bring_rates("championsranked")
        if not rates:
            self.skipTest("no ranked replays")
        name = max(rates, key=lambda n: rates[n]["teams"])
        rate, listed = meta_trends.lead_rates("championsranked", [name])[name]
        self.assertTrue(listed)
        self.assertAlmostEqual(rate, rates[name]["lead"])


if __name__ == "__main__":
    unittest.main()
