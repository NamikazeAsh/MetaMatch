"""Share links: a team and its format packed into the link."""
import base64
import unittest
import zlib

from metamatch import config, share

OU = """Goldy (Gholdengo) @ Choice Scarf
Ability: Good as Gold
Shiny: Yes
Tera Type: Fairy
EVs: 252 SpA / 4 SpD / 252 Spe
Timid Nature
IVs: 0 Atk
- Make It Rain
- Shadow Ball
- Trick
- Nasty Plot

Great Tusk @ Booster Energy
Ability: Protosynthesis
EVs: 252 Atk / 4 SpD / 252 Spe
Jolly Nature
- Headlong Rush
- Rapid Spin
- Ice Spinner
- Knock Off"""
CHAMPIONS = """Raichu @ Raichunite Y
Ability: Static
Level: 50
EVs: 2 HP / 32 SpA / 32 Spe
Timid Nature
- Thunderbolt
- Fake Out"""


def _code(text):
    return share.VERSION + base64.urlsafe_b64encode(zlib.compress(text.encode())).decode().rstrip("=")


class TestShare(unittest.TestCase):
    def test_round_trip(self):
        for paste, fmt in ((OU, "gen9ou"), (CHAMPIONS, "championsranked")):
            self.assertEqual(share.decode(share.encode(paste, fmt)), (paste, fmt))

    def test_link_is_on_the_live_site_and_short_enough(self):
        six = "\n\n".join([OU] * 3)
        url = share.link(six, "gen9ou")
        self.assertTrue(url.startswith(config.PUBLIC_URL + "/team?s=1"))
        self.assertLess(len(url), 1000)
        self.assertEqual(share.decode(share.code_in(url)), (six, "gen9ou"))

    def test_broken_links(self):
        good = share.encode(OU, "gen9ou")
        for code in ("", "nonsense", good[:20], "2" + good[1:], _code("gen1ou\n" + OU), _code("gen9ou\n   ")):
            self.assertIsNone(share.decode(code), code[:30])

    def test_a_link_that_would_expand_too_far(self):
        self.assertIsNone(share.decode(_code("gen9ou\n" + "a" * (share.MAX_BYTES * 4))))

    def test_finds_the_code_in_pasted_text(self):
        url = share.link(OU, "gen9ou")
        self.assertEqual(share.code_in(f"  check this out {url} "), share.encode(OU, "gen9ou"))
        self.assertIsNone(share.code_in("https://pokepast.es/abc123"))
        self.assertIsNone(share.code_in("gholdengo, great tusk"))


if __name__ == "__main__":
    unittest.main()
