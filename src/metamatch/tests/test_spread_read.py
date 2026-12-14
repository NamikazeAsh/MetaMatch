"""Reading a spread backwards (engine/spread_read.py): Speed benchmarks, hits it lives, knockouts, wasted investment,
and one click respreads for close Threat Board losses."""
import re
import unittest

from metamatch.engine import calc
from metamatch.engine import spread_read as sr
from metamatch.team import readTeam

TEAM = """Gholdengo @ Choice Scarf
Ability: Good as Gold
EVs: 252 SpA / 4 SpD / 252 Spe
Timid Nature
- Make It Rain
- Shadow Ball
- Trick
- Focus Blast

Great Tusk @ Booster Energy
Ability: Protosynthesis
EVs: 252 Atk / 4 SpD / 252 Spe
Jolly Nature
- Headlong Rush
- Ice Spinner
- Rapid Spin
- Knock Off

Corviknight @ Leftovers
Ability: Pressure
EVs: 252 HP / 168 Def / 88 SpD
Impish Nature
- Body Press
- Brave Bird
- Roost
- Defog"""

DASH = re.compile("[-‐-―]")


def _no_dash(text):
    """Player copy never uses dashes; Pokemon names (Ogerpon-Wellspring) and move names (U-turn) are names."""
    return not DASH.search(re.sub(r"[A-Z][a-z]+-[A-Z][a-z]+|U-turn|[A-Za-z]+-[A-Z][a-z]+", "", text))


class TestSpreadWords(unittest.TestCase):
    def test_speed_labels(self):
        self.assertEqual(sr._speed_label("Garchomp", "Jolly:0/252/0/0/4/252", 333, 252), "Jolly Garchomp")
        self.assertEqual(sr._speed_label("Garchomp", "Adamant:0/252/0/0/4/252", 303, 252), "max Speed Adamant Garchomp")
        self.assertEqual(sr._speed_label("Corviknight", "Impish:252/0/168/0/88/0", 170, 252), "uninvested Corviknight")
        self.assertEqual(sr._speed_label("Ting-Lu", "Sassy:252/0/4/0/252/0", 106, 252), "min Speed Ting-Lu")
        self.assertEqual(sr._speed_label("Kingambit", "Adamant:252/252/0/0/0/4", 151, 252), "Kingambit at 151 Speed")
        self.assertEqual(sr._speed_label("Garchomp", "Jolly:0/32/0/0/2/32", 169, 32), "Jolly Garchomp")

    def test_speed_floor_keeps_every_benchmark_and_tie(self):
        marks = [(200, "a", "A", 1), (250, "b", "B", 1), (300, "c", "C", 1)]
        self.assertEqual(sr.speed_floor(280, marks), 251)
        self.assertEqual(sr.speed_floor(250, marks), 250)   # a tie it has now is kept
        self.assertEqual(sr.speed_floor(150, marks), 0)

    def test_without_drops_investment_and_its_nature(self):
        spec = {"name": "Corviknight", "nature": "Impish", "evs": {"hp": 252, "def": 168, "spd": 88, "atk": 0}}
        bare = sr._without(spec, {"hp", "def", "spd"})
        self.assertEqual(bare["nature"], "Serious")
        self.assertEqual(bare["evs"], {"hp": 0, "def": 0, "spd": 0, "atk": 0})
        # A nature that raises an untouched stat stays
        self.assertEqual(sr._without({"nature": "Jolly", "evs": {"atk": 252}}, {"atk"})["nature"], "Jolly")

    def test_respec_writes_the_right_field(self):
        p = {"Pokemon": "Garchomp", "Nature": "Jolly", "EVs": {"Atk": 252, "Spe": 252}, "SP": {}}
        sv = sr.respec(p, "sv", "Adamant", {"hp": 4, "atk": 252, "def": 0, "spa": 0, "spd": 0, "spe": 252})
        self.assertEqual((sv["Nature"], sv["EVs"]), ("Adamant", {"HP": 4, "Atk": 252, "Spe": 252}))
        self.assertEqual(p["Nature"], "Jolly")   # the original member is untouched
        ch = sr.respec(p, "champions", "Jolly", {"hp": 2, "atk": 32, "spe": 32})
        self.assertEqual(ch["SP"], {"HP": 2, "Atk": 32, "Spe": 32})

    def test_pick_keeps_at_most_four_with_a_waste_slot(self):
        lines = ([sr.Line("speed", "s", weight=1)] + [sr.Line("ko", f"k{i}", weight=i) for i in range(4)]
                 + [sr.Line("survive", f"v{i}", weight=i + .5) for i in range(3)] + [sr.Line("waste", "w", weight=.4)])
        picked = sr._pick(lines)
        self.assertEqual(len(picked), 4)
        self.assertEqual(picked[0].kind, "speed")
        self.assertEqual(picked[-1].kind, "waste")
        self.assertLessEqual(sum(1 for l in picked if l.kind == "ko"), 2)

    def test_fix_wording(self):
        f = sr.Fix(member="Garchomp", threat="Dragapult", nature="Jolly", evs={}, old_nature="Jolly", old_evs={},
                   stat="spe", amount=12, source="hp")
        self.assertEqual(sr.fix_text(f, "sv"), "Move 12 EVs from HP to Speed: Garchomp beats Dragapult too. "
                                               "Nothing it beats now loses.")
        f.also = ["Kingambit"]
        f.source, f.nature, f.old_nature = "free", "Jolly", "Adamant"
        self.assertEqual(sr.fix_how(f, "sv"), "Swap to Jolly and put 12 unspent EVs into Speed")
        self.assertIn("beats Dragapult and Kingambit too", sr.fix_text(f, "sv"))
        f.amount, f.nature = 0, "Impish"
        self.assertEqual(sr.fix_how(f, "sv"), "Swap to an Impish nature")
        f.amount, f.source, f.nature, f.old_nature = 1, "spd", "Calm", "Calm"
        self.assertEqual(sr.fix_how(f, "champions"), "Move 1 stat point from Sp. Def to Speed")

    def test_levers_need_one_step(self):
        p = {"Moves": [{"name": "Earthquake", "category": "Physical"}]}
        from metamatch.engine.dex import dex_for_format
        dex = dex_for_format("gen9ou")
        # Same hits each way, slower: Speed flips it
        self.assertIn("spe", sr._levers({"to_ko": 2, "to_be_koed": 2, "outspeeds": 0.0, "hits": []}, p, dex))
        # Faster but KOed a hit sooner: one more hit of bulk or one hit fewer to KO both flip it
        lev = sr._levers({"to_ko": 3, "to_be_koed": 2, "outspeeds": 1.0, "hits": [["Moonblast", 40, 48, "Special"]]}, p, dex)
        self.assertEqual(lev, ["hp", "spd", "atk"])
        # Two hits behind: nothing small flips it
        self.assertEqual(sr._levers({"to_ko": 4, "to_be_koed": 1, "outspeeds": 0.0, "hits": []}, p, dex), [])
        self.assertEqual(sr._levers({"to_ko": None, "to_be_koed": 2, "outspeeds": 0.0}, p, dex), [])


class TestWaste(unittest.TestCase):
    def test_remainders_unused_attack_and_unspent(self):
        from metamatch.engine.dex import dex_for_format
        dex = dex_for_format("gen9ou")
        p = {"Moves": [{"name": "Moonblast", "category": "Special"}]}
        lines = sr._waste_lines(p, {"evs": {"hp": 250, "atk": 12, "spa": 200}}, "sv", dex)
        texts = [l.text for l in lines]
        self.assertIn("2 EVs add no stat point", texts)
        self.assertIn("12 Atk EVs do nothing", texts)
        self.assertIn("48 EVs unspent", texts)
        # Body Press doesn't use Attack, so Attack investment on a Body Press set still does nothing
        bp = {"Moves": [{"name": "Body Press", "category": "Physical"}]}
        self.assertIn("4 Atk EVs do nothing", [l.text for l in sr._waste_lines(bp, {"evs": {"atk": 4}}, "sv", dex)])
        # Champions stat points have no remainder
        champ = sr._waste_lines(p, {"evs": {"hp": 32, "spa": 32, "spe": 2}}, "champions", dex_for_format("gen9championsou"))
        self.assertEqual([l.text for l in champ], [])


@unittest.skipUnless(calc.available(), "Node or @smogon/calc not installed")
class TestReadTeam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.team, _ = readTeam(TEAM, "gen9ou")
        cls.reads = sr.read_team(cls.team, "gen9ou")

    def test_two_to_four_lines_in_player_words(self):
        if not sr.team_threats(self.team, "gen9ou"):
            self.skipTest("No OU usage stats downloaded")
        for name, lines in self.reads.items():
            self.assertLessEqual(len(lines), 4, name)
            for l in lines:
                self.assertIn(l.kind, ("speed", "survive", "ko", "waste"))
                self.assertTrue(_no_dash(l.text) and _no_dash(l.detail), l.text + " / " + l.detail)

    def test_bulky_member_lives_hits_it_would_not_uninvested(self):
        if not sr.team_threats(self.team, "gen9ou"):
            self.skipTest("No OU usage stats downloaded")
        corv = self.reads["Corviknight"]
        self.assertTrue(any(l.kind == "survive" for l in corv))
        self.assertFalse(any(l.kind == "speed" for l in corv))   # no Speed investment, no Speed line

    def test_speed_line_beats_its_benchmark(self):
        marks = sr.speed_marks("gen9ou")
        if not marks:
            self.skipTest("No OU usage stats downloaded")
        for line in (l for lines in self.reads.values() for l in lines if l.kind == "speed"):
            mine, theirs = map(int, re.match(r"(\d+) vs (\d+)", line.detail).groups())
            self.assertGreater(mine, theirs)


@unittest.skipUnless(calc.available(), "Node or @smogon/calc not installed")
class TestFixes(unittest.TestCase):
    def _rows(self, team, fmt):
        from metamatch.engine import threat_board as tb
        return [{"name": r.name, "usage": r.usage,
                 "cells": {m: {"verdict": c.verdict, "n": tb.cell_numbers(c.exchange)} for m, c in r.cells.items()}}
                for r in tb.threat_board(team, n=12, format_id=fmt)]

    def _check(self, team, fmt):
        from metamatch import config
        from metamatch.engine.briefing import _verdict, exchange
        from metamatch.engine.dex import dex_for_format
        from metamatch.engine.sets import likely_set
        from metamatch.engine.spread_lab import _budget
        rows = self._rows(team, fmt)
        if not rows:
            self.skipTest("No usage stats downloaded")
        game, dex = config.format_game(fmt), dex_for_format(fmt)
        budget, cap = _budget(game)
        fixes = sr.find_fixes(team, fmt, rows)
        members = {p["Pokemon"]: p for p in team.values()}
        for name, fix in fixes.items():
            self.assertTrue(all(0 <= v <= cap for v in fix.evs.values()), fix)
            self.assertLessEqual(sum(fix.evs.values()), budget + (2 if game != "champions" else 0))
            q = sr.respec(members[name], game, fix.nature, fix.evs)
            for r in rows:
                was = r["cells"].get(name, {}).get("verdict")
                now = _verdict(exchange(q, likely_set(r["name"], fmt), game, dex))
                if r["name"] == fix.threat or r["name"] in fix.also:
                    self.assertEqual(now, "win", (name, r["name"]))
                elif was == "win":
                    self.assertEqual(now, "win", (name, r["name"], "a win was lost"))
            self.assertTrue(_no_dash(fix_text := sr.fix_text(fix, game)), fix_text)
        return fixes

    def test_fixes_win_the_loss_and_keep_every_win(self):
        team, _ = readTeam(TEAM, "gen9ou")
        self._check(team, "gen9ou")

    def test_champions_fixes_move_stat_points(self):
        paste = """Heatran @ Leftovers
Ability: Flash Fire
Level: 50
EVs: 32 HP / 17 SpD / 17 Spe
Calm Nature
- Magma Storm
- Taunt
- Protect
- Earth Power

Corviknight @ Rocky Helmet
Ability: Pressure
Level: 50
EVs: 32 HP / 31 Def / 3 Spe
Impish Nature
- Roost
- Defog
- Body Press
- Iron Defense"""
        team, _ = readTeam(paste, "gen9championsou")
        for fix in self._check(team, "gen9championsou").values():
            self.assertLessEqual(fix.amount, 8)

    def test_applied_fix_parses_back(self):
        from metamatch import team_edit
        team, _ = readTeam(TEAM, "gen9ou")
        fix = sr.Fix(member="Great Tusk", threat="X", nature="Adamant", old_nature="Jolly", old_evs={}, stat="hp",
                     amount=8, evs={"hp": 8, "atk": 252, "def": 0, "spa": 0, "spd": 0, "spe": 244})
        paste = team_edit.spread_paste(TEAM, team, fix.member, fix.nature, fix.evs)
        new, _ = readTeam(paste, "gen9ou")
        tusk = next(p for p in new.values() if p["Pokemon"] == "Great Tusk")
        self.assertEqual((tusk["Nature"], tusk["EVs"]), ("Adamant", {"HP": 8, "Atk": 252, "Spe": 244}))


if __name__ == "__main__":
    unittest.main()
