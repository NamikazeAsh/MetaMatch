"""Champions Ranked fixes: the calc's Gen 9 mechanics over Champions data, names that only exist as Megas or under a
forme, nature pairing, teammate formes, legality and the game's own rank order."""
import unittest

from metamatch import ingame
from metamatch.engine import calc
from metamatch.engine.dex import dex_for_format
from metamatch.engine.sets import chaos_entry
from metamatch.engine.team_check import check, convert_paste, sp_to_ev
from metamatch.engine.threat_board import top_threats
from metamatch.team import readTeam

FMT = "championsranked"
LATIOS = {"name": "Latios", "nature": "Timid", "evs": {"hp": 2, "spa": 32, "spe": 32}}
GARCHOMP = {"name": "Garchomp", "nature": "Jolly", "evs": {"hp": 2, "atk": 32, "spe": 32}}


def _calc(attacker, defender, move):
    return calc.calculate({"game": "champions", "attacker": attacker, "defender": defender, "move": move})


@unittest.skipUnless(calc.available(), "needs Node and the calc package")
class TestChampionsCalc(unittest.TestCase):
    def test_stats_follow_the_games_formula(self):
        r = _calc(LATIOS, GARCHOMP, "Draco Meteor")
        # HP = base + SP + 75; others floor(nature * (base + SP + 20))
        self.assertEqual(r["attacker_stats"]["hp"], 80 + 2 + 75)
        self.assertEqual(r["attacker_stats"]["spa"], 130 + 32 + 20)
        self.assertEqual(r["attacker_stats"]["spe"], int(1.1 * (110 + 32 + 20)))

    def test_choice_specs_and_assault_vest_count(self):
        plain = _calc(LATIOS, GARCHOMP, "Draco Meteor")["range"]
        specs = _calc({**LATIOS, "item": "Choice Specs"}, GARCHOMP, "Draco Meteor")["range"]
        self.assertGreater(specs[1], plain[1] * 1.4)
        heatran = {"name": "Heatran", "nature": "Modest", "evs": {"spa": 32}}
        bare = _calc(heatran, {"name": "Primarina", "evs": {"hp": 32}}, "Flash Cannon")["range"]
        vest = _calc(heatran, {"name": "Primarina", "item": "Assault Vest", "evs": {"hp": 32}}, "Flash Cannon")["range"]
        self.assertLess(vest[1], bare[1])

    def test_moves_the_data_left_typeless_do_damage(self):
        r = _calc({"name": "Golisopod-Mega", "item": "Golisopite", "evs": {"atk": 32}}, {"name": "Primarina"}, "Anchor Shot")
        self.assertGreater(r["range"][1], 0)


class TestNames(unittest.TestCase):
    def test_team_preview_names_find_their_mega(self):
        self.assertEqual(chaos_entry("Golisopod", FMT)[0], "Golisopod-Mega")
        self.assertEqual(chaos_entry("Palafin-Hero", FMT)[0], chaos_entry("Palafin", FMT)[0])

    def test_aegislash_by_its_plain_name(self):
        self.assertEqual(dex_for_format(FMT).species("Aegislash")["name"], "Aegislash-Shield")
        self.assertIsNotNone(chaos_entry("Aegislash", FMT)[0])


class TestConversion(unittest.TestCase):
    def test_natures_keep_their_shares(self):
        spreads = [[60, [2, 32, 0, 0, 0, 32]], [40, [32, 32, 0, 0, 2, 0]]]
        natures = [["Jolly", 50], ["Adamant", 50]]
        pairs = ingame.pair_natures(spreads, natures)
        jolly = sum(v for (n, _), v in pairs.items() if n == "Jolly")
        self.assertAlmostEqual(sum(pairs.values()), 100, delta=0.5)
        self.assertGreater(jolly, 30)  # the most common nature no longer takes every spread it suits

    def test_teammates_point_at_the_common_forme(self):
        data = ingame.convert({"pokemon": [
            {"name": "Primarina", "position": 1, "abilities": [["Torrent", 100]], "items": [["Leftovers", 100]],
             "teammates": ["Salamence"]},
            {"name": "Salamence", "position": 2, "abilities": [["Intimidate", 100]],
             "items": [["Salamencite", 90], ["Choice Scarf", 10]], "teammates": ["Primarina"]},
        ]}, dex_for_format(FMT))[0]["data"]
        self.assertIn("Salamence-Mega", data["Primarina"]["Teammates"])
        self.assertAlmostEqual(sum(data["Salamence"]["Items"].values()), 100, delta=0.5)


class TestLegality(unittest.TestCase):
    PASTE = """Garchomp @ Choice Scarf
Ability: Rough Skin
EVs: 2 HP / 32 Atk / 32 Spe
Jolly Nature
- Spore
- Earthquake

Palafin-Hero @ Choice Scarf
Ability: Zero to Hero
EVs: 32 Atk / 32 Spe
Jolly Nature
- Jet Punch

Primarina @ Assault Vest
Ability: Torrent
EVs: 32 HP / 32 SpA / 2 SpD
Modest Nature
- Moonblast
"""

    def test_catches_moves_formes_and_items(self):
        team, _ = readTeam(self.PASTE, FMT)
        fixes = " ".join(m for level, m in check(team, FMT) if level == "fix")
        self.assertIn("can't learn Spore", fixes)
        self.assertIn("mid battle", fixes)
        self.assertIn("one of each item", fixes)

    def test_conversions_stay_legal(self):
        self.assertEqual((sp_to_ev(0), sp_to_ev(1), sp_to_ev(32)), (0, 4, 252))
        evs = convert_paste("EVs: 32 HP / 32 Atk / 2 Def", False)
        self.assertLessEqual(sum(int(x.split()[0]) for x in evs[5:].split(" / ")), 510)
        out = convert_paste("EVs: 100 HP / 100 Atk / 100 Def / 100 SpA / 100 SpD / 10 Spe", True)
        self.assertLessEqual(sum(int(x.split()[0]) for x in out[5:].split(" / ")), 66)


class TestRankOrder(unittest.TestCase):
    def test_threats_follow_the_games_rank(self):
        ranks = [ingame.rank_of(n) for n, _ in top_threats(FMT, n=12)]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(len(set(ranks)), len(ranks))


if __name__ == "__main__":
    unittest.main()
