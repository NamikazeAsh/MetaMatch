"""Building toward a team style. Every registered style runs through the same checks, so a new entry in
team_style.STYLES is tested without writing new tests."""
import unittest

from metamatch.auditor import load_chaos_data
from metamatch.engine import team_fill, team_style as ts
from metamatch.recommender import is_mega

FMT = "gen9ou"
HAS_STATS = bool(load_chaos_data(FMT))


class TestRegistry(unittest.TestCase):
    def test_every_style_is_complete(self):
        for key, s in ts.STYLES.items():
            self.assertEqual(s.key, key)
            self.assertTrue(s.label and s.words and s.reqs and s.icon and s.blurb, key)
            self.assertTrue(ts.color(key).startswith("#"), key)
            self.assertTrue(any(r.required for r in s.reqs), f"{key} needs a required piece")
            for r in s.reqs:
                self.assertIn(r.check, ts.CHECKS, f"{key}: unknown check {r.check}")

    def test_every_word_names_its_style(self):
        for key, s in ts.STYLES.items():
            for w in s.words:
                self.assertEqual(ts.style_of(f"build me a {w} team"), key, w)

    def test_requests(self):
        self.assertEqual(ts.style_of("rain team with barraskewda"), "rain")
        self.assertEqual(ts.style_of("TR"), "trick_room")
        self.assertEqual(ts.style_of("something balanced"), "balance")
        self.assertIsNone(ts.style_of("hello"))
        self.assertIsNone(ts.style_of("sandy shocks, gholdengo"))   # a name, not sand
        self.assertIsNone(ts.style_of("strain"))                     # whole words only

    def test_requests_reach_the_builder(self):
        self.assertTrue(team_fill.looks_like_request("rain team"))
        self.assertTrue(team_fill.looks_like_request("stall"))
        self.assertFalse(team_fill.looks_like_request("Pelipper @ Damp Rock\nAbility: Drizzle"))


@unittest.skipUnless(HAS_STATS, "needs this month's stats")
class TestChecks(unittest.TestCase):
    def test_weather(self):
        self.assertIn("Drizzle", ts.reason("Pelipper", "rain", FMT))
        self.assertIn("Swift Swim", ts.reason("Barraskewda", "rain", FMT))
        # Weather Ball works in any weather; it doesn't make Venusaur a rain Pokemon
        self.assertFalse(any(r.check == "weather_user" for r, _ in ts.fits("Venusaur", "rain", FMT)))

    def test_walls(self):
        self.assertTrue(ts.reason("Toxapex", "stall", FMT).startswith("Wall"))
        self.assertIsNone(ts.reason("Gholdengo", "stall", FMT))

    def test_checklist_reports_what_is_missing(self):
        missing = ts.unmet(["Pelipper"], "rain", FMT)
        self.assertEqual([r.check for r in missing], ["weather_user"])
        self.assertFalse(ts.complete(["Pelipper"], "rain", FMT))
        self.assertTrue(ts.complete(["Pelipper", "Barraskewda", "Kingdra"], "rain", FMT))

    def test_starters_lead_with_the_setter(self):
        cards = ts.starters("rain", FMT)
        self.assertEqual(cards[0]["name"], "Pelipper")
        self.assertTrue(cards[0]["setter"])


@unittest.skipUnless(HAS_STATS, "needs this month's stats")
class TestStyleFill(unittest.TestCase):
    def check_team(self, team, core):
        self.assertEqual(len(team), 6)
        self.assertEqual(team[:len(core)], core)
        self.assertEqual(len({team_fill.species(n, FMT) for n in team}), 6)
        self.assertLessEqual(sum(is_mega(n) for n in team), 1)

    def test_every_style_fills_to_a_legal_team_that_completes_it(self):
        for key in ts.STYLES:
            team, filled = team_fill.fill([], FMT, style=key)
            self.check_team(team, [])
            self.assertTrue(ts.complete(team, key, FMT), f"{key}: {team}")
            self.assertEqual(filled, team)

    def test_a_core_is_kept_and_built_around(self):
        team, _ = team_fill.fill(["Barraskewda"], FMT, style="rain")
        self.check_team(team, ["Barraskewda"])
        self.assertTrue(any(ts.meets(n, FMT, ts.STYLES["rain"].reqs[0]) for n in team))   # a rain setter joined

    def test_partners_lead_with_what_is_missing(self):
        first = team_fill.style_partners(["Pelipper"], FMT, "rain", n=8)[0]
        self.assertTrue(ts.meets(first, FMT, ts.STYLES["rain"].reqs[1]), first)

    def test_no_style_is_unchanged(self):
        self.assertEqual(team_fill.fill(["Gholdengo"], FMT), team_fill.fill(["Gholdengo"], FMT, style=None))


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAS_STATS and load_chaos_data("gen9championsou"), "needs usage stats")
class TestClashes(unittest.TestCase):
    """Fill the rest never adds what works against the style, and the checklist names what does."""

    def test_rival_weather_setter_flagged_and_skipped(self):
        team, _ = team_fill.fill(["Torkoal"], FMT, style="rain")
        self.assertEqual([n for n, _ in ts.clashes(team, "rain", FMT)], ["Torkoal"])
        team, _ = team_fill.fill(["Greninja"], "gen9championsou", style="rain")
        self.assertEqual(ts.clashes(team, "rain", "gen9championsou"), [])

    def test_trick_room_fill_stays_slow(self):
        team, filled = team_fill.fill(["Reuniclus"], FMT, style="trick_room")
        self.assertEqual(len(team), 6)
        self.assertEqual(ts.clashes(filled, "trick_room", FMT), [])
        self.assertTrue(ts.clash("Dragapult", "trick_room", FMT))

    def test_rare_setter_starts_a_style(self):
        cards = ts.starters("snow", "gen9championsou")
        self.assertTrue(cards and cards[0]["setter"])

    def test_roster_order_is_stable(self):
        shares = [s for _, s in ts.roster("rain", FMT)]
        self.assertEqual(shares, sorted(shares, reverse=True))
        same = [n for n, s in ts.roster("rain", FMT) if s == shares[-1]]
        self.assertEqual(same, sorted(same))
