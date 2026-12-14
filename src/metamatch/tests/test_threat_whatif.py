"""Threat Board what ifs (+1, Stealth Rock, Tera), the second item marker, and playstyle rosters."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from metamatch import config
from metamatch.engine import archetypes, calc, mechanics
from metamatch.engine import threat_board as tb
from metamatch.engine.dex import get_dex
from metamatch.team import readTeam

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"

ENTRY = {"usage": 0.2, "Abilities": {"roughskin": 100.0},
         "Items": {"rockyhelmet": 50.0, "choicescarf": 31.0, "nothing": 19.0, "loadeddice": 0.0}}

ARCH = {"gen9ou": {
    "rain": {"weather": "Rain", "setters": [["Pelipper", 3.4]],
             "partners": [["Barraskewda", 0.49, 27.3], ["Kingdra", 0.18, 24.7]]},
    "sand": {"weather": "Sand", "setters": [["Tyranitar", 3.2]], "partners": []},
    "stall": {"walls": [["Blissey", 3, 3], ["Toxapex", 3, 2], ["Dondozo", 4, 2], ["Clodsire", 3, 2]]}}}


class TestWhatIfSets(unittest.TestCase):
    def setUp(self):
        self.dex = get_dex("sv")

    def test_attack_stat_follows_the_sets_attacks(self):
        physical = {"name": "Great Tusk", "moves": [("Headlong Rush", 0.9), ("Ice Spinner", 0.8), ("Rapid Spin", 0.9)]}
        special = {"name": "Gholdengo", "moves": [("Make It Rain", 0.9), ("Shadow Ball", 0.8), ("Close Combat", 0.1)]}
        self.assertEqual(tb.attack_stat(physical, self.dex), "atk")
        self.assertEqual(tb.attack_stat(special, self.dex), "spa")

    def test_boost_and_tera_land_on_the_calc_spec(self):
        s = {"name": "Dragonite", "moves": [("Extreme Speed", 0.9)], "tera": ("Normal", 0.6), "nature": "Adamant", "evs": {}}
        out = tb.with_what_ifs(s, ("boost", "tera"), "gen9ou", self.dex)
        self.assertEqual(out["boosts"], {"atk": 1})
        self.assertEqual(out["teraType"], "Normal")
        self.assertNotIn("boosts", s)   # the cached likely set is never changed

    def test_no_tera_where_the_format_bans_it(self):
        s = {"name": "Dragonite", "moves": [], "tera": ("Normal", 0.6)}
        self.assertNotIn("teraType", tb.with_what_ifs(s, ("tera",), "gen9championsou", self.dex))
        self.assertFalse(tb.tera_allowed("gen9championsou"))
        self.assertTrue(tb.tera_allowed("gen9ou"))

    def test_rocks_chip_by_rock_weakness_and_boots(self):
        weak = {"Pokemon": "Volcarona", "Damage From": {"rock": 4.0}, "Moves": []}
        boots = dict(weak, Item="Heavy-Duty Boots")
        self.assertEqual(tb.rocks_chip(weak), {"hpPercent": 50.0})
        self.assertIsNone(tb.rocks_chip(boots))


class TestChippedKO(unittest.TestCase):
    def test_hits_to_ko_counts_from_current_hp(self):
        r = {"range": [120, 130], "percent": [30, 32.5], "defender_stats": {"hp": 400}}
        self.assertEqual(mechanics.hits_to_ko(r, {}, {}, "Tackle"), 4)
        self.assertEqual(mechanics.hits_to_ko(dict(r, defender_cur_hp=350), {}, {}, "Tackle"), 3)

    def test_chip_breaks_focus_sash(self):
        r = {"range": [500, 520], "percent": [120, 125], "defender_stats": {"hp": 400}}
        sash = {"item": "Focus Sash"}
        self.assertEqual(mechanics.hits_to_ko(r, {}, sash, "Tackle"), 2)
        self.assertEqual(mechanics.hits_to_ko(dict(r, defender_cur_hp=350), {}, sash, "Tackle"), 1)


class TestAlternateItem(unittest.TestCase):
    def test_second_item_over_the_share(self):
        with patch.object(tb, "chaos_entry", return_value=("Garchomp", ENTRY)):
            item, share = tb.alternate_item("Garchomp", "gen9ou")
        self.assertEqual(item, "Choice Scarf")
        self.assertAlmostEqual(share, 0.31)

    def test_rare_second_item_is_left_out(self):
        rare = dict(ENTRY, Items={"rockyhelmet": 85.0, "choicescarf": 15.0})
        with patch.object(tb, "chaos_entry", return_value=("Garchomp", rare)):
            self.assertIsNone(tb.alternate_item("Garchomp", "gen9ou"))

    def test_flips_list_only_changed_cells(self):
        class Row:
            cells = {"Gholdengo": type("C", (), {"verdict": "lose"})(), "Kingambit": type("C", (), {"verdict": "win"})()}
        base = {"Garchomp": {"Gholdengo": "win", "Kingambit": "win"}}
        with patch.object(tb, "alternate_item", return_value=("Choice Scarf", 0.31)), \
                patch.object(tb, "likely_set", return_value={"name": "Garchomp"}) as ls, \
                patch.object(tb, "row_for_set", return_value=Row()):
            out = tb.item_flips({}, "gen9ou", base)
        self.assertEqual(out, {"Garchomp": {"item": "Choice Scarf", "share": 0.31, "cells": {"Gholdengo": "lose"}}})
        self.assertEqual(ls.call_args.kwargs["known"], {"item": "Choice Scarf"})


class TestPlaystyles(unittest.TestCase):
    def test_rosters_and_hidden_styles(self):
        with patch.object(archetypes, "_data", return_value=ARCH):
            names, field = archetypes.roster("rain", "gen9ou")
            self.assertEqual(field, {"weather": "Rain"})
            self.assertEqual(names[0], ("Pelipper", "Sets rain"))
            self.assertEqual(names[1], ("Barraskewda", "On 49% of rain teams"))
            # Sand has one Pokemon here, too few to show; formats without data show none
            self.assertEqual(archetypes.styles("gen9ou"), ["rain", "stall"])
            self.assertEqual(archetypes.styles("gen9uu"), [])

    def test_own_weather_turns_losses_into_wins(self):
        class Cell:
            def __init__(self, v):
                self.verdict = v
        row = type("R", (), {"name": "Barraskewda", "cells": {"Tyranitar": Cell("win"), "Excadrill": Cell("lose")}})()
        team = {"1": {"Pokemon": "Tyranitar", "Ability": "Sand Stream"}}
        base = {"Barraskewda": {"Tyranitar": "lose", "Excadrill": "lose"}}
        with patch.object(archetypes, "_data", return_value=ARCH), patch.object(archetypes, "_rows", return_value=[row]) as rows:
            out = archetypes.own_weather_wins(team, "rain", "gen9ou", base)
        self.assertEqual(out, {"setter": "Tyranitar", "weather": "sand", "wins": [("Tyranitar", "Barraskewda")]})
        self.assertEqual(rows.call_args.args[3], {"weather": "Sand"})
        with patch.object(archetypes, "_data", return_value=ARCH):
            self.assertIsNone(archetypes.own_weather_wins({"1": {"Pokemon": "Gholdengo"}}, "rain", "gen9ou", base))

    def test_shipped_rosters_cover_every_format_with_data(self):
        archetypes._data.cache_clear()
        data = archetypes._data()
        for fid in config.FORMATS:
            self.assertIn(fid, data, fid)
            self.assertTrue(archetypes.styles(fid), fid)


class TestBuilder(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(SCRIPTS))
        import build_archetypes
        self.b = build_archetypes

    def test_every_format_has_a_source(self):
        self.assertEqual(self.b.sources("gen9ou"), ["gen9ou-1500"])
        self.assertEqual(self.b.sources("gen9natdex"), ["gen9nationaldex-1500"])
        self.assertEqual(self.b.sources("championsranked"),
                         ["gen9championsbssregmd-1500", "gen9championsbssregmc-1500"])

    def test_other_weathers_setters_are_not_partners(self):
        def mon(usage, ability, mates):
            return {"usage": usage, "Abilities": {ability: 100.0}, "Teammates": mates, "Moves": {}, "Spreads": {}}
        d = {"Pelipper": mon(0.05, "drizzle", {"Torkoal": 60.0, "Barraskewda": 50.0}),
             "Torkoal": mon(0.05, "drought", {"Pelipper": 60.0}),
             "Barraskewda": mon(0.02, "swiftswim", {"Pelipper": 50.0})}
        out = self.b.build(d, "gen9uu")
        self.assertEqual([p[0] for p in out["rain"]["partners"]], ["Barraskewda"])


@unittest.skipUnless(calc.available(), "Node or @smogon/calc not installed")
class TestWhatIfBoard(unittest.TestCase):
    def test_boost_and_rocks_only_ever_hurt_the_team(self):
        team, _ = readTeam("Volcarona @ Leftovers\nAbility: Flame Body\nEVs: 252 HP / 252 SpA / 4 Spe\nModest Nature\n"
                           "- Fiery Dance\n- Bug Buzz\n- Quiver Dance\n- Giga Drain", "gen9ou")
        plain = tb.threat_row(team, "Great Tusk", "gen9ou")
        hurt = tb.threat_row(team, "Great Tusk", "gen9ou", what_ifs=("boost", "rocks"))
        if not plain or not hurt:
            self.skipTest("no usage data for Great Tusk")
        a, b = plain.cells["Volcarona"].exchange, hurt.cells["Volcarona"].exchange
        self.assertLessEqual(b["to_be_koed"] or 99, a["to_be_koed"] or 99)
        self.assertGreater(b["taken"][1]["percent"][1], a["taken"][1]["percent"][1])


if __name__ == "__main__":
    unittest.main()
