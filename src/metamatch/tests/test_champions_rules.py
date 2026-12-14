"""Champions rules in the damage calc and in rule text: Toxic Boost 2x, the new Mega abilities, Reg MD items, and the
status and move rule overlay (paralysis 1 in 8, Salt Cure at half, Protect's PP). Calc tests skip without Node."""
import sys
import unittest
from pathlib import Path

from metamatch.engine import calc, rules

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import build_rules_text  # noqa: E402


def _calc_ready():
    try:
        return calc.available()
    except calc.CalcUnavailable:
        return False


def _hit(game, attacker, defender, move, field=None):
    req = {"game": game, "attacker": attacker, "defender": defender, "move": move}
    if field:
        req["field"] = field
    r = calc.calculate(req)
    assert r is not None, req
    return r


def _ratio(a, b):
    return a["range"][1] / b["range"][1]


@unittest.skipUnless(_calc_ready(), "damage calc unavailable")
class TestChampionsCalc(unittest.TestCase):
    def test_toxic_boost_is_2x_in_champions_and_1_5x_in_sv(self):
        for game, evs, want in (("champions", {"atk": 32}, 2.0), ("sv", {"atk": 252}, 1.5)):
            boosted = _hit(game, {"name": "Zangoose", "ability": "Toxic Boost", "status": "tox", "evs": evs},
                           {"name": "Garchomp"}, "Close Combat")
            plain = _hit(game, {"name": "Zangoose", "ability": "Immunity", "status": "tox", "evs": evs},
                         {"name": "Garchomp"}, "Close Combat")
            self.assertAlmostEqual(_ratio(boosted, plain), want, delta=0.03, msg=game)
            self.assertIn("Toxic Boost", boosted["desc"])
        healthy = _hit("champions", {"name": "Zangoose", "ability": "Toxic Boost"}, {"name": "Garchomp"}, "Close Combat")
        plain = _hit("champions", {"name": "Zangoose", "ability": "Immunity"}, {"name": "Garchomp"}, "Close Combat")
        self.assertEqual(healthy["range"], plain["range"])      # no boost without poison

    def test_dragonize_makes_normal_moves_dragon_with_1_2x(self):
        on = _hit("champions", {"name": "Feraligatr-Mega"}, {"name": "Swampert"}, "Double-Edge")
        off = _hit("champions", {"name": "Feraligatr-Mega", "ability": "Run Away"}, {"name": "Swampert"}, "Double-Edge")
        self.assertAlmostEqual(_ratio(on, off), 1.8, delta=0.04)        # Dragon STAB 1.5 and the 1.2 boost
        self.assertIn("Dragonize", on["desc"])
        fairy = _hit("champions", {"name": "Feraligatr-Mega"}, {"name": "Clefable"}, "Double-Edge")
        self.assertEqual(fairy["range"], [0, 0])                         # now a Dragon move: Fairy is immune

    def test_mega_sol_moves_see_sun_under_any_weather(self):
        mega = {"name": "Meganium-Mega"}
        ball = _hit("champions", mega, {"name": "Garchomp"}, "Weather Ball")
        self.assertIn("Fire", ball["desc"])
        sunny = _hit("champions", mega, {"name": "Garchomp"}, "Solar Beam")
        rain = _hit("champions", mega, {"name": "Garchomp"}, "Solar Beam", {"weather": "Rain"})
        self.assertEqual(rain["range"], sunny["range"])                  # rain doesn't halve its Solar Beam
        sand = _hit("champions", mega, {"name": "Tyranitar"}, "Energy Ball", {"weather": "Sand"})
        clear = _hit("champions", mega, {"name": "Tyranitar"}, "Energy Ball")
        self.assertEqual(sand["range"], clear["range"])                  # no sand Sp. Def boost against it
        other = _hit("champions", {"name": "Meganium-Mega", "ability": "Run Away"}, {"name": "Tyranitar"}, "Energy Ball",
                     {"weather": "Sand"})
        self.assertLess(other["range"][1], sand["range"][1])

    def test_piercing_drill_hits_through_protect_for_a_quarter(self):
        drill = {"name": "Excadrill-Mega"}
        open_hit = _hit("champions", drill, {"name": "Garchomp"}, "Iron Head")
        protected = _hit("champions", drill, {"name": "Garchomp"}, "Iron Head", {"defenderSide": {"isProtected": True}})
        self.assertAlmostEqual(_ratio(protected, open_hit), 0.25, delta=0.02)
        quake = _hit("champions", drill, {"name": "Garchomp"}, "Earthquake", {"defenderSide": {"isProtected": True}})
        self.assertEqual(quake["range"], [0, 0])                          # contact moves only

    def test_fire_mane_boosts_fire_moves(self):
        on = _hit("champions", {"name": "Pyroar-Mega"}, {"name": "Garchomp"}, "Flamethrower")
        off = _hit("champions", {"name": "Pyroar-Mega", "ability": "Run Away"}, {"name": "Garchomp"}, "Flamethrower")
        self.assertAlmostEqual(_ratio(on, off), 1.5, delta=0.03)

    def test_aura_guard_halves_contact_and_mold_breaker_ignores_it(self):
        guard = {"name": "Lucario-Mega-Z"}
        plain = _hit("champions", {"name": "Ampharos-Mega", "ability": "Static"}, guard, "Thunder Punch")
        no_guard = _hit("champions", {"name": "Ampharos-Mega", "ability": "Static"}, dict(guard, ability="Run Away"),
                        "Thunder Punch")
        breaker = _hit("champions", {"name": "Ampharos-Mega", "ability": "Mold Breaker"}, guard, "Thunder Punch")
        self.assertAlmostEqual(_ratio(plain, no_guard), 0.5, delta=0.03)
        self.assertEqual(breaker["range"], no_guard["range"])

    def test_eelevate_is_immune_to_ground(self):
        self.assertEqual(_hit("champions", {"name": "Garchomp"}, {"name": "Eelektross-Mega"}, "Earthquake")["range"], [0, 0])

    def test_special_order_raises_sp_atk_on_entry(self):
        on = _hit("champions", {"name": "Tatsugiri-Curly-Mega"}, {"name": "Garchomp"}, "Draco Meteor")
        off = _hit("champions", {"name": "Tatsugiri-Curly-Mega", "ability": "Run Away"}, {"name": "Garchomp"}, "Draco Meteor")
        self.assertAlmostEqual(_ratio(on, off), 1.5, delta=0.03)

    def test_reg_md_items_work(self):
        def latios(item=None):
            spec = {"name": "Latios", "evs": {"spa": 32}}
            return dict(spec, item=item) if item else spec
        specs = _hit("champions", latios("Choice Specs"), {"name": "Garchomp"}, "Draco Meteor")
        self.assertAlmostEqual(_ratio(specs, _hit("champions", latios(), {"name": "Garchomp"}, "Draco Meteor")), 1.5, delta=0.03)
        band = _hit("champions", {"name": "Dragonite", "item": "Choice Band"}, {"name": "Garchomp"}, "Extreme Speed")
        plain = _hit("champions", {"name": "Dragonite"}, {"name": "Garchomp"}, "Extreme Speed")
        self.assertAlmostEqual(_ratio(band, plain), 1.5, delta=0.04)
        vest = _hit("champions", {"name": "Primarina"}, {"name": "Latios", "item": "Assault Vest"}, "Moonblast")
        bare = _hit("champions", {"name": "Primarina"}, {"name": "Latios"}, "Moonblast")
        self.assertAlmostEqual(_ratio(vest, bare), 1 / 1.5, delta=0.03)


class TestChampionsRuleText(unittest.TestCase):
    def test_overlay_gives_the_champions_value(self):
        self.assertIn("1.5", rules.text_line("ability", "Toxic Boost"))
        self.assertIn("2", rules.text_line("ability", "Toxic Boost", game="champions"))
        self.assertNotIn("1.5", rules.text_line("ability", "Toxic Boost", game="champions"))
        self.assertIn("1/8 max HP", rules.text_line("move", "Salt Cure"))
        self.assertIn("1/16", rules.text_line("move", "Salt Cure", game="champions"))
        self.assertEqual(rules.entry("move", "Dragon Hammer", "champions")["basePower"], 100)
        self.assertEqual(rules.entry("move", "Dragon Hammer")["basePower"], 90)

    def test_conditions_and_pp(self):
        self.assertIn("1 in 4", rules.condition_line("par"))
        self.assertIn("1 in 8", rules.condition_line("par", "champions"))
        self.assertIn("third", rules.condition_line("frz", "champions"))
        self.assertEqual((rules.move_pp("Protect"), rules.move_pp("Protect", "champions")), (16, 8))
        self.assertEqual(rules.move_pp("Earthquake", "champions"), 12)
        self.assertIn("8 PP in Champions", rules.text_line("move", "Protect", game="champions"))
        self.assertNotIn("PP", rules.text_line("move", "Protect"))

    def test_notes_name_what_the_team_relies_on(self):
        team = {"a": {"Pokemon": "Raichu", "Ability": "Static",
                      "Moves": [{"name": "Thunder Wave"}, {"name": "Thunderbolt"}, {"name": "Protect"}]},
                "b": {"Pokemon": "Garganacl", "Ability": "Purifying Salt", "Moves": [{"name": "Salt Cure"}]}}
        notes = {n["key"]: n for n in rules.champions_notes(team)}
        self.assertEqual(set(notes), {"par", "Salt Cure", "Protect"})     # Thunderbolt's 10% doesn't count
        self.assertEqual(notes["par"]["sources"], ["Raichu's Thunder Wave"])
        lines = rules.team_rules(team, game="champions")
        self.assertTrue(any("1 in 8" in line for line in lines), lines)
        self.assertFalse(any("1 in 8" in line for line in rules.team_rules(team)))

    def test_build_reads_champions_text_and_move_changes(self):
        texts = {
            "data/text/abilities.ts": ('\ttoxicboost: {\n\t\tname: "Toxic Boost",\n\t\tshortDesc: "1.5x.",\n'
                                       '\t\tchampions: {\n\t\t\tshortDesc: "2x.",\n\t\t},\n\t\tgen4: {\n\t\t\tshortDesc: "Old.",\n'
                                       '\t\t},\n\t},\n'),
            "data/text/items.ts": "", "data/abilities.ts": "",
            "data/text/moves.ts": '\tprotect: {\n\t\tname: "Protect",\n\t\tshortDesc: "Protects.",\n\t},\n',
            "data/moves.ts": '\tprotect: {\n\t\tpp: 10,\n\t\tname: "Protect",\n\t\ttype: "Normal",\n\t},\n',
            "data/mods/champions/moves.ts": '\tprotect: {\n\t\tinherit: true,\n\t\tpp: 5,\n\t},\n',
        }
        data = build_rules_text.build(texts)
        self.assertEqual(data["abilities"]["Toxic Boost"]["short"], "1.5x.")
        self.assertEqual(data["abilities"]["Toxic Boost"]["champions"], {"short": "2x."})
        self.assertEqual(data["moves"]["Protect"]["pp"], 10)
        self.assertEqual(data["moves"]["Protect"]["champions"], {"pp": 5})
        self.assertIn("1 in 8", data["conditions"]["par"]["champions"]["short"])


if __name__ == "__main__":
    unittest.main()
