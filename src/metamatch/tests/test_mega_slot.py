"""Mega slot advisor: the format's Megas tried in a Champions team's Mega slot with the other five fixed."""
import json
import unittest

from metamatch import config
from metamatch.engine import calc, mega_slot
from metamatch.engine.builder import paste_species
from metamatch.team import readTeam

FMT = "championsranked"


def _sample(n=0):
    teams = json.loads((config.JSON_DIR / "sample_teams.json").read_text(encoding="utf-8"))
    return [t["team"] for t in teams if t["format"] == FMT][n]


class TestHolders(unittest.TestCase):
    def test_stone_holders_in_team_order(self):
        team = {"0": {"Pokemon": "Salamence", "Item": "Salamencite", "Forme": "Salamence-Mega"},
                "1": {"Pokemon": "Hippowdon", "Item": "Rocky Helmet"},
                "2": {"Pokemon": "Lucario", "Item": "Lucarionite Z"},
                "3": {"Pokemon": "Corviknight", "Item": "Eviolite"}}
        self.assertEqual(mega_slot.holders(team), ["Salamence", "Lucario"])

    def test_options_are_megas_most_used_first(self):
        opts = mega_slot.options(FMT)
        if not opts:
            self.skipTest("No Champions Ranked stats")
        self.assertTrue(all("-Mega" in n for n in opts))
        from metamatch.auditor import load_chaos_data
        data = load_chaos_data(FMT)
        usage = [data[n]["usage"] for n in opts]
        self.assertEqual(usage, sorted(usage, reverse=True))

    def test_non_champions_formats_get_nothing(self):
        self.assertFalse(mega_slot.applies("gen9ou"))


class TestPasteSpecies(unittest.TestCase):
    def test_mega_formes_paste_as_their_species(self):
        self.assertEqual(paste_species("Charizard-Mega-Y"), "Charizard")
        self.assertEqual(paste_species("Garchomp-Mega-Z"), "Garchomp")
        self.assertEqual(paste_species("Gholdengo"), "Gholdengo")

    def test_default_forme_megas_paste_as_the_plain_species(self):
        from metamatch.engine.dex import get_dex
        if not (get_dex("champions") or {}) or not get_dex("champions").species("Tatsugiri-Curly-Mega"):
            self.skipTest("Champions dex without Mega Tatsugiri")
        # Curly is Tatsugiri's default forme: a paste writes it as plain Tatsugiri
        self.assertEqual(paste_species("Tatsugiri-Curly-Mega"), "Tatsugiri")
        self.assertEqual(paste_species("Tatsugiri-Droopy-Mega"), "Tatsugiri-Droopy")


class TestEvolveShares(unittest.TestCase):
    TEAM = {"0": {"Pokemon": "Salamence", "Item": "Salamencite"}, "1": {"Pokemon": "Lucario", "Item": "Lucarionite Z"},
            "2": {"Pokemon": "Hippowdon", "Item": "Leftovers"}}

    def test_tally_from_the_result(self):
        r = {"megas": {"Salamence": 0.4}, "main": {"mega": "Salamence", "share": 0.3}, "modes": []}
        self.assertEqual(mega_slot.evolve_shares(r, self.TEAM), {"Salamence": 0.4, "Lucario": 0.0})

    def test_older_results_fall_back_to_the_listed_picks(self):
        r = {"main": {"mega": "Lucario", "share": 0.5}, "modes": [{"mega": "Salamence", "share": 0.2},
                                                                   {"mega": "Lucario", "share": 0.1}]}
        shares = mega_slot.evolve_shares(r, self.TEAM)
        self.assertAlmostEqual(shares["Lucario"], 0.6)
        self.assertAlmostEqual(shares["Salamence"], 0.2)

    def test_no_result(self):
        self.assertIsNone(mega_slot.evolve_shares(None, self.TEAM))


@unittest.skipUnless(calc.available(), "Node or @smogon/calc not installed")
class TestAdvise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not mega_slot.options(FMT):
            raise unittest.SkipTest("No Champions Ranked stats")
        cls.team, _ = readTeam(_sample(0), FMT)
        cls.slot = mega_slot.holders(cls.team)[0]
        cls.r = mega_slot.advise(cls.team, cls.slot, FMT, n_threats=8, top_n=5)

    def test_options_skip_the_current_mega_and_the_other_five(self):
        r = self.r
        self.assertTrue(r["options"])
        rest = {mega_slot._species(mega_slot.forme(p)) for p in self.team.values() if p["Pokemon"] != self.slot}
        current = r["current"]["name"]
        for o in r["options"]:
            self.assertIn("-Mega", o["name"])
            self.assertNotEqual(o["name"], current)
            self.assertNotIn(mega_slot._species(o["name"]), rest)
            self.assertTrue(o["stone"])

    def test_options_are_ranked_and_compared_with_the_current_mega(self):
        opts = self.r["options"]
        self.assertEqual([o["score"] for o in opts], sorted((o["score"] for o in opts), reverse=True))
        for o in opts:
            self.assertEqual(o["n"], 8)
            self.assertTrue(set(o["beats"]) <= set(o["answered"]))
            # Answers gained and lost account for the whole change against the current member
            self.assertEqual(len(o["answered"]) - o["before"], len(o["gained"]) - len(o["lost"]))
            self.assertFalse(set(o["gained"]) & set(o["lost"]))
            self.assertTrue(0 <= o["gain"] <= 1)

    def test_a_swap_gives_the_mega_its_stone(self):
        from metamatch import team_edit
        o = self.r["options"][0]
        paste = team_edit.swap_paste(_sample(0), self.team, self.slot, o["name"], FMT)
        team, _ = readTeam(paste, FMT)
        new = [p for p in team.values() if p.get("Forme") == o["name"]]
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["Item"], o["stone"])
        self.assertNotIn(self.slot, [p["Pokemon"] for p in team.values()])

    def test_open_slot_has_no_current(self):
        rest = {k: p for k, p in self.team.items() if p["Pokemon"] != self.slot}
        r = mega_slot.advise(rest, None, FMT, n_threats=6, top_n=3)
        self.assertIsNone(r["current"])
        for o in r["options"]:
            self.assertEqual(o["lost"], [])


if __name__ == "__main__":
    unittest.main()
