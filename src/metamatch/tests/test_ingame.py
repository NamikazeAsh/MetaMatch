"""Champions Ranked: the game's own ranked singles data, converted to the shape the engine reads, shown as ranks."""
import json
import unittest
from pathlib import Path
from unittest import mock

from metamatch import config, ingame, meta_pulse, usage_text
from metamatch.engine.dex import dex_for_format

SAMPLE = json.loads((Path(__file__).parent / "data" / "meta_singles_sample.json").read_text(encoding="utf-8"))
FMT = ingame.FORMAT_ID
DEX = dex_for_format(FMT)
HAVE_DATA = (config.STATS_DIR / "championsranked.json").exists()


class TestNames(unittest.TestCase):
    def test_every_name_matches_the_dex(self):
        missing = [n for n in SAMPLE["all_names"] if not ingame.showdown_name(n, DEX)]
        self.assertEqual(missing, [])

    def test_forme_filed_names(self):
        self.assertEqual(ingame.showdown_name("Aegislash", DEX), "Aegislash")


class TestConversion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chaos, cls.unresolved = ingame.convert(SAMPLE, DEX)
        cls.data = cls.chaos["data"]

    def test_shape(self):
        self.assertEqual(self.unresolved, [])
        self.assertEqual(self.chaos["info"]["attribution"], ingame.ATTRIBUTION)
        e = self.data["Primarina"]
        self.assertEqual(e["rank"], 1)
        self.assertTrue(e["usage_estimated"])
        self.assertAlmostEqual(sum(e["Abilities"].values()), 100, delta=2)

    def test_spreads_are_stat_points(self):
        from metamatch.engine.sets import _parse_spread
        for name, e in self.data.items():
            for key in e["Spreads"]:
                nature, sp = _parse_spread(key)
                self.assertLessEqual(sum(sp.values()), config.CHAMPIONS_SP_TOTAL, (name, key))
                self.assertLessEqual(max(sp.values()), config.CHAMPIONS_SP_MAX, (name, key))

    def test_natures_suit_their_spreads(self):
        self.assertEqual(ingame.nature_for([2, 32, 0, 0, 0, 32], [["Timid", 50], ["Jolly", 30]]), "Jolly")
        self.assertEqual(ingame.nature_for([2, 0, 0, 32, 0, 32], [["Jolly", 50], ["Timid", 30]]), "Timid")
        self.assertEqual(ingame.nature_for([32, 0, 32, 0, 2, 0], [["Adamant", 60], ["Impish", 20]]), "Impish")

    def test_megas_are_their_own_entries(self):
        mega = self.data.get("Garchomp-Mega-Z")
        self.assertIsNotNone(mega)
        self.assertEqual(list(mega["Items"]), ["garchompitez"])
        self.assertEqual(mega["rank"], self.data["Garchomp"]["rank"])
        self.assertNotIn("garchompitez", self.data["Garchomp"]["Items"])

    def test_usage_estimate_falls_with_rank(self):
        values = [ingame.usage_for_rank(r) for r in range(1, 300)]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertTrue(all(v > 0 for v in values))


class TestShownAsRanks(unittest.TestCase):
    def test_phrases(self):
        with mock.patch.object(usage_text, "rank", lambda f, n: 2):
            self.assertEqual(usage_text.share_phrase(FMT, "Garchomp", 20.1), "#2 in ranked")
            self.assertEqual(usage_text.usage_label(FMT, "Garchomp", 20.1), "#2")
        self.assertEqual(usage_text.share_phrase("gen9ou", "Gholdengo", 31.5), "on 31.5% of teams")
        self.assertNotIn("%", usage_text.rank_phrase(FMT, "Garchomp"))


@unittest.skipUnless(HAVE_DATA, "needs data/stats/championsranked.json")
class TestItemClause(unittest.TestCase):
    def test_no_item_twice(self):
        from metamatch.engine import builder
        sets = builder.team_sets([(n, None) for n in ("Primarina", "Goodra-Hisui", "Garchomp", "Heatran")], FMT)
        items = [s["item"] for s in sets if s and s.get("item")]
        self.assertEqual(len(items), len(set(items)))
        self.assertTrue(any(s.get("item_swapped_from") for s in sets if s))

    def test_other_formats_unchanged(self):
        from metamatch.engine import builder
        a = builder.team_sets([(n, None) for n in ("Gholdengo", "Great Tusk")], "gen9ou")
        b = [builder.member_set(n, "gen9ou") for n in ("Gholdengo", "Great Tusk")]
        self.assertEqual(a, b)


class TestWeeklyMovers(unittest.TestCase):
    HISTORY = {FMT: {"2026-12-02": [["Primarina", 1], ["Garchomp", 2], ["Hippowdon", 25]],
                     "2026-12-09": [["Primarina", 1], ["Garchomp", 2], ["Hippowdon", 9]]}}

    def test_rank_climbs_headline(self):
        with mock.patch.object(meta_pulse, "load_history", lambda path=None: self.HISTORY):
            cards = meta_pulse.pulse(FMT, n=4, history=self.HISTORY, with_sets=False)
        riser = next(c for c in cards if c["kind"] == "riser")
        self.assertEqual(riser["name"], "Hippowdon")
        self.assertEqual(riser["headline"], "Climbs 16 places to #9 this week")
        self.assertIsNone(riser["usage"])
        self.assertEqual(riser["delta"], 16)

    def test_edition_label(self):
        self.assertEqual(meta_pulse.edition_label(FMT, "2026-12-09"), "Week of Dec 9")
        self.assertEqual(meta_pulse.edition_label("gen9ou", "2026-11"), "November 2026")


if __name__ == "__main__":
    unittest.main()
