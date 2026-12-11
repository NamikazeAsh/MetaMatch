"""Edits to the open team: swapping a member, giving one a new spread, the team card editor."""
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


NICK = """Goldy (Gholdengo) @ Choice Scarf
Ability: Good as Gold
Level: 100
Shiny: Yes
Tera Type: Steel
EVs: 252 SpA / 4 SpD / 252 Spe
Timid Nature
IVs: 0 Atk
- Make It Rain
- Shadow Ball

Great Tusk @ Booster Energy
Ability: Protosynthesis
EVs: 252 Atk / 4 SpD / 252 Spe
Jolly Nature
- Headlong Rush
- Rapid Spin"""
CHAMPIONS = """Raichu @ Raichunite Y
Ability: Static
Level: 50
EVs: 32 SpA / 32 Spe / 2 HP
Timid Nature
- Thunderbolt

Torkoal @ Charcoal
Ability: Drought
Level: 50
EVs: 32 HP / 32 SpA
Modest Nature
- Overheat"""
CTEAM = {"0": {"Pokemon": "Raichu", "Item": "Raichunite Y"}, "1": {"Pokemon": "Torkoal", "Item": "Charcoal"}}


def _fields(species, **kw):
    return {"species": species, "item": "", "ability": "", "tera": "", "nature": "Serious",
            "evs": {}, "moves": [], **kw}


class TestEditor(unittest.TestCase):
    def test_edit_keeps_nickname_and_lines_the_form_skips(self):
        f = _fields("Gholdengo", item="Air Balloon", ability="Good as Gold", tera="Fairy", nature="Modest",
                    evs={"hp": 252, "spa": 252, "spe": 4}, moves=["Nasty Plot", "Make It Rain", None, None])
        out = team_edit.member_paste(NICK, TEAM, "Gholdengo", f, "gen9ou")
        gh, tusk = out.split("\n\n")
        self.assertEqual(gh, "Goldy (Gholdengo) @ Air Balloon\nAbility: Good as Gold\nLevel: 100\nShiny: Yes\n"
                             "Tera Type: Fairy\nEVs: 252 HP / 252 SpA / 4 Spe\nModest Nature\nIVs: 0 Atk\n"
                             "- Nasty Plot\n- Make It Rain")
        self.assertEqual(tusk, NICK.split("\n\n")[1])

    def test_new_species_drops_the_old_members_extras(self):
        f = _fields("Kingambit", item="Leftovers", ability="Supreme Overlord", moves=["Kowtow Cleave"])
        gh = team_edit.member_paste(NICK, TEAM, "Gholdengo", f, "gen9ou").split("\n\n")[0]
        self.assertTrue(gh.startswith("Kingambit @ Leftovers\nAbility: Supreme Overlord\nLevel: 100\n"))
        self.assertNotIn("Goldy", gh)
        self.assertNotIn("Shiny", gh)
        self.assertNotIn("IVs", gh)

    def test_champions_keeps_level_50_and_stat_points(self):
        f = _fields("Raichu", item="Raichunite X", ability="Static", nature="Jolly",
                    evs={"atk": 32, "spe": 32, "hp": 2}, moves=["Close Combat"])
        raichu = team_edit.member_paste(CHAMPIONS, CTEAM, "Raichu", f, "championsranked").split("\n\n")[0]
        self.assertEqual(raichu, "Raichu @ Raichunite X\nAbility: Static\nLevel: 50\nEVs: 32 Atk / 32 Spe / 2 HP\n"
                                 "Jolly Nature\n- Close Combat")
        self.assertNotIn("Tera", raichu)

    def test_add_and_remove(self):
        added = team_edit.member_paste(CHAMPIONS, CTEAM, None, _fields("Venusaur", item="Life Orb", moves=["Giga Drain"]),
                                       "championsranked")
        self.assertTrue(added.split("\n\n")[2].startswith("Venusaur @ Life Orb\nLevel: 50"))
        removed = team_edit.remove_paste(CHAMPIONS, CTEAM, "Raichu")
        self.assertEqual(removed, CHAMPIONS.split("\n\n")[1])
        self.assertIsNone(team_edit.remove_paste(removed, {"0": {"Pokemon": "Torkoal"}}, "Torkoal"))

    def test_full_team_takes_no_new_member(self):
        six = "\n\n".join(f"Mon{i}\n- Tackle" for i in range(6))
        self.assertIsNone(team_edit.member_paste(six, {}, None, _fields("Pikachu"), "gen9ou"))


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


@unittest.skipUnless(load_chaos_data("championsranked"), "needs usage stats")
class TestEditorOptions(unittest.TestCase):
    def test_champions_options(self):
        from metamatch.tabs import edit_member
        species = edit_member.species_options("championsranked")
        self.assertIn("Raichu", species)
        self.assertFalse([n for n in species if "-Mega" in n])
        items = edit_member.item_options("Raichu", "championsranked")
        self.assertIn("Raichunite X", items)
        self.assertIn("Raichunite Y", items)
        self.assertNotIn("Charizardite X", items)
        self.assertIn("Fake Out", edit_member.move_options("Raichu", "championsranked"))

    def test_no_mega_stones_in_ou(self):
        from metamatch.tabs import edit_member
        self.assertFalse([i for i in edit_member.item_options("Garchomp", "gen9ou") if i.endswith("ite")
                          and i not in ("Eviolite",)])
