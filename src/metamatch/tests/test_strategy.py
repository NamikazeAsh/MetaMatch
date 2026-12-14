"""One on one verdicts and the team's shared weaknesses (engine/briefing.py)."""
import unittest

from metamatch.engine.briefing import _verdict, team_weaknesses
from metamatch.team import readTeam, detectRole

TEAM = """Dragapult @ Choice Specs
Ability: Infiltrator
Tera Type: Ghost
EVs: 252 SpA / 4 SpD / 252 Spe
Timid Nature
- Draco Meteor
- Shadow Ball
- Flamethrower
- U-turn

Corviknight @ Rocky Helmet
Ability: Pressure
Tera Type: Dragon
EVs: 248 HP / 252 Def / 8 SpD
Impish Nature
- Brave Bird
- Body Press
- Iron Defense
- Roost

Garchomp @ Loaded Dice
Ability: Rough Skin
Tera Type: Fire
EVs: 252 Atk / 4 SpD / 252 Spe
Jolly Nature
- Swords Dance
- Scale Shot
- Earthquake
- Fire Fang"""


def _x(name, to_ko, to_be_koed, outspeeds=1.0):
    return {"name": name, "outspeeds": outspeeds, "to_ko": to_ko, "to_be_koed": to_be_koed,
            "dealt": None, "taken": ("Sucker Punch", {"percent": [104.1, 123]}) if to_be_koed == 1 else None}


class TestVerdicts(unittest.TestCase):
    def test_fewer_hits_wins(self):
        self.assertEqual(_verdict(_x("A", 2, 3, outspeeds=0)), "win")

    def test_speed_breaks_even_trades(self):
        self.assertEqual(_verdict(_x("A", 2, 2, outspeeds=1)), "win")
        self.assertEqual(_verdict(_x("A", 2, 2, outspeeds=0)), "lose")

    def test_getting_ohkoed_loses_even_when_faster(self):
        self.assertEqual(_verdict(_x("A", 2, 1, outspeeds=1)), "lose")

    def test_no_damage_either_way_is_even(self):
        self.assertEqual(_verdict(_x("A", None, None)), "even")


class TestSharedWeaknesses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.team, _ = readTeam(TEAM)
        detectRole(cls.team)

    def test_shared_weaknesses(self):
        weak = team_weaknesses(self.team)
        self.assertTrue(any(w.startswith("Dragon:") for w in weak), weak)
        self.assertTrue(any(w.startswith("Ice:") for w in weak), weak)


if __name__ == "__main__":
    unittest.main()
