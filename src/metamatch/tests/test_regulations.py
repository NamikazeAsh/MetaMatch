"""Champions regulations: the hand kept file against the repo's Champions data, which regulation is live, item
legality with the closest legal swap, the ladder arrivals since a regulation began, and what it means for a team."""
import json
import unittest
from unittest import mock

from metamatch import config, regulations
from metamatch.engine.dex import dex_for_format
from metamatch.engine.team_check import check, convert_paste
from metamatch.team import readTeam

FMT = "championsranked"


class TestRegulationFile(unittest.TestCase):
    def test_every_name_is_in_the_champions_data(self):
        dex = dex_for_format(FMT)
        legal = regulations.legal_items(regulations.current("2026-12-14"))
        for reg in regulations.all_regulations():
            for name in regulations.added(reg):
                self.assertTrue(dex.species(name), f"{reg['id']}: {name}")
            for item in reg["items_added"] + [m["stone"] for m in reg["megas_added"]]:
                self.assertIn(item, legal, f"{reg['id']}: {item}")
            self.assertTrue(reg["sources"])
            self.assertLess(reg["start"], reg["end"])

    def test_legal_items_are_champions_items(self):
        dex_items = set(json.loads((config.JSON_DIR / "dex_champions.json").read_text(encoding="utf-8"))["items"])
        self.assertLessEqual(regulations.legal_items(regulations.current("2026-12-14")), dex_items)

    def test_reg_md_matches_what_the_calc_had_to_borrow(self):
        """The weekly update lists what the newest regulation added that the calc lacked: Reg MD's items and stones."""
        borrowed = json.loads((config.JSON_DIR / "champions_additions.json").read_text(encoding="utf-8"))
        md = regulations.current("2026-12-14")
        # A subset, so a later regulation's additions in that file don't break this
        self.assertLessEqual(set(md["items_added"]) | {m["stone"] for m in md["megas_added"]}, set(borrowed["items"]))
        self.assertLessEqual({m["mega"] for m in md["megas_added"]}, set(borrowed["species"]))

    def test_patch_copy_has_no_dashes(self):
        for reg in regulations.all_regulations():
            for p in reg["patch"]:
                for text in (p["label"], p["text"]):
                    self.assertFalse(set(text) & set("-–—"), text)


class TestCurrent(unittest.TestCase):
    def test_dates_pick_the_live_regulation(self):
        self.assertEqual(regulations.current("2026-12-14")["name"], "Reg MD")
        self.assertEqual(regulations.current("2026-12-02")["id"], "M-D")
        self.assertEqual(regulations.current("2026-12-01")["id"], "M-C")
        # Past the last end date the newest one stays, so a late file update never blanks the feature
        self.assertEqual(regulations.current("2027-06-01")["id"], "M-D")
        self.assertIsNone(regulations.current("2020-01-01"))
        self.assertEqual(regulations.previous(regulations.current("2026-12-14"))["id"], "M-C")


class TestItemSwaps(unittest.TestCase):
    def setUp(self):
        self.legal = regulations.legal_items(regulations.current("2026-12-14"))

    def test_closest_item_keeps_the_category(self):
        cases = {"Heavy-Duty Boots": "Leftovers", "Flame Plate": "Charcoal", "Fairy Gem": "Fairy Feather",
                 "Fire Gem": "Charcoal", "Sea Incense": "Mystic Water", "Salac Berry": "Sitrus Berry",
                 "Eject Pack": "Eject Button", "Clear Amulet": "White Herb", "Mewtwonite X": None}
        for item, want in cases.items():
            got = regulations.closest_item(item, self.legal)
            self.assertEqual(got, want, item)

    def test_swap_falls_back_when_the_first_pick_is_banned(self):
        self.assertEqual(regulations.closest_item("Covert Cloak", self.legal - {"Lum Berry"}), "Leftovers")
        self.assertEqual(regulations.closest_item("Choice Band", self.legal - {"Choice Band"}), "Life Orb")

    def test_team_check_flags_an_illegal_item_with_the_swap(self):
        team, _ = readTeam("Garchomp @ Heavy-Duty Boots\nAbility: Rough Skin\n- Earthquake\n- Dragon Claw\n\n"
                           "Primarina @ Leftovers\nAbility: Torrent\n- Moonblast\n- Surf\n\n"
                           "Corviknight @ Rocky Helmet\nAbility: Pressure\n- Roost\n- Brave Bird", FMT)
        fixes = [msg for level, msg in check(team, FMT) if level == "fix"]
        line = next(m for m in fixes if "Heavy-Duty Boots" in m)
        self.assertIn("isn't allowed in Reg MD", line)
        self.assertIn("Leftovers", line)
        self.assertEqual(regulations.item_problems(team), [("Garchomp", "Heavy-Duty Boots", "Leftovers")])

    def test_sv_to_champions_conversion_swaps_items_champions_lacks(self):
        out = convert_paste("Garchomp @ Heavy-Duty Boots\nEVs: 252 Atk / 4 SpD / 252 Spe\n\n"
                            "Kingambit @ Leftovers\nEVs: 252 Atk / 252 Spe", to_champions=True)
        self.assertIn("Garchomp @ Leftovers", out)
        self.assertIn("Kingambit @ Leftovers", out)
        # Back to SV nothing is swapped
        self.assertIn("@ Heavy-Duty Boots", convert_paste("Garchomp @ Heavy-Duty Boots", to_champions=False))


HISTORY = {FMT: {
    "2026-11-25": [["Garchomp", 1], ["Primarina", 2]],
    "2026-12-02": [["Garchomp", 1], ["Heatran", 3], ["Latios", 5], ["Zangoose", 36], ["Primarina", 2]],
    "2026-12-09": [["Primarina", 1], ["Garchomp", 2], ["Heatran", 4], ["Latios", 5], ["Zangoose", 25]],
}}


class TestLadderArrivals(unittest.TestCase):
    def test_new_pokemon_ranked_with_movement_inside_the_regulation(self):
        with mock.patch("metamatch.meta_pulse.load_history", return_value=HISTORY):
            rows = regulations.ladder_arrivals(FMT, regulations.current("2026-12-14"))
        self.assertEqual([r["name"] for r in rows], ["Heatran", "Latios", "Zangoose"])
        self.assertEqual({r["name"]: r["change"] for r in rows}, {"Heatran": -1, "Latios": 0, "Zangoose": 11})
        self.assertEqual(rows[0]["start"], "2026-12-02")   # compared from the regulation's first week, not before

    def test_one_week_in_has_no_movement(self):
        one = {FMT: {k: v for k, v in HISTORY[FMT].items() if k <= "2026-12-02"}}
        with mock.patch("metamatch.meta_pulse.load_history", return_value=one):
            rows = regulations.ladder_arrivals(FMT, regulations.current("2026-12-14"))
        self.assertTrue(rows)
        self.assertTrue(all(r["change"] is None for r in rows))

    def test_formes_count_with_their_base(self):
        md = regulations.current("2026-12-14")
        self.assertTrue(regulations.is_new("Latios-Mega", md))
        self.assertTrue(regulations.is_new("Tatsugiri-Droopy-Mega", md))
        self.assertTrue(regulations.is_new("Greninja-Bond", md))
        self.assertFalse(regulations.is_new("Greninja", md))
        self.assertFalse(regulations.is_new("Garchomp", md))


class TestTeamNote(unittest.TestCase):
    TEAM = {"a": {"Pokemon": "Kingambit"}, "b": {"Pokemon": "Garchomp"}, "c": {"Pokemon": "Primarina"}}

    def _note(self, rows):
        with mock.patch("metamatch.regulations.current", return_value=regulations.all_regulations()[-1]):
            return regulations.team_note(self.TEAM, FMT, rows)

    def test_the_worst_answered_newcomer_is_named(self):
        rows = [{"name": "Garchomp", "answers": []}, {"name": "Heatran", "answers": ["Garchomp", "Primarina"]},
                {"name": "Latios", "answers": ["Kingambit"]}]
        note = self._note(rows)
        self.assertEqual(note["name"], "Latios")
        self.assertEqual(note["answers"], ["Kingambit"])
        self.assertEqual(note["reg"], "Reg MD")
        self.assertEqual([o["name"] for o in note["others"]], ["Heatran"])

    def test_nothing_when_every_newcomer_is_well_answered(self):
        self.assertIsNone(self._note([{"name": "Heatran", "answers": ["Garchomp", "Primarina", "Kingambit"]}]))
        self.assertIsNone(self._note([{"name": "Garchomp", "answers": []}]))

    def test_other_games_get_nothing(self):
        self.assertIsNone(regulations.team_note(self.TEAM, "gen9ou", [{"name": "Latios", "answers": []}]))


class TestRendering(unittest.TestCase):
    def test_metaflash_section_shows_the_regulation(self):
        from metamatch.tabs import reg_brief
        md = regulations.all_regulations()[-1]
        with mock.patch("metamatch.regulations.current", return_value=md), \
                mock.patch("metamatch.meta_pulse.load_history", return_value=HISTORY):
            reg_brief._data.clear()
            html = reg_brief.section(FMT, "2026-12-09", {})
            self.assertEqual(reg_brief.section("gen9ou", "2026-12", {}), "")
            self.assertEqual(reg_brief.section(FMT, "2026-11-25", {}), "")   # an edition before the regulation
        reg_brief._data.clear()
        for want in ("New in Reg MD", "Dec 2 to Mar 3", "Choice Specs", "Latiosite", "Toxic Boost 2x", "Zangoose", "▲11"):
            self.assertIn(want, html)

    def test_banner_chip_reads_like_a_player(self):
        from metamatch.tabs import reg_brief
        note = {"reg": "Reg MD", "name": "Latios", "rank": 5, "item": "Choice Specs", "answers": ["Kingambit"],
                "others": [{"name": "Heatran", "rank": 4, "answers": []}]}
        with mock.patch("metamatch.regulations.team_note", return_value=note):
            html = reg_brief.banner_chip({}, FMT, [])
        self.assertIn("Specs Latios is #5", html)
        self.assertIn("your answer: Kingambit", html)
        self.assertIn("no answer on your team", html)
        with mock.patch("metamatch.regulations.team_note", return_value=None):
            self.assertEqual(reg_brief.banner_chip({}, FMT, []), "")


if __name__ == "__main__":
    unittest.main()
