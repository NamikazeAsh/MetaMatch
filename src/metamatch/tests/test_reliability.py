"""Pastes that used to crash the page, and calc failures that used to be cached as answers."""
import threading
import time
import unittest

from metamatch import jobs
from metamatch.engine import calc
from metamatch.team import readTeam


class PasteParsing(unittest.TestCase):
    def test_stray_symbols_in_evs_and_ivs(self):
        team, _ = readTeam("Great Tusk @ Booster Energy\nEVs: 252+ Atk / 4 SpD /252 Spe\nIVs: 0 Atk\n- Earthquake")
        p = team[0]
        self.assertEqual(p["EVs"], {"Atk": 252, "SpD": 4, "Spe": 252})
        self.assertEqual(p["IVs"], {"Atk": 0})

    def test_garbage_ev_piece_is_skipped(self):
        team, _ = readTeam("Gholdengo @ Choice Scarf\nEVs: abc / 252 SpA\n- Make It Rain")
        self.assertEqual(team[0]["EVs"], {"SpA": 252})

    def test_whitespace_only_line_separates_members(self):
        team, _ = readTeam("Gholdengo\n- Make It Rain\n   \nGreat Tusk\n- Earthquake")
        self.assertEqual([p["Pokemon"] for p in team.values()], ["Gholdengo", "Great Tusk"])

    def test_accented_names(self):
        team, _ = readTeam("Flabébé\n- Moonblast")
        self.assertEqual(team[0]["Type"], ["Fairy"])


class CalcFailures(unittest.TestCase):
    REQ = {"game": "sv", "attacker": {"name": "Great Tusk"}, "defender": {"name": "Gholdengo"}, "move": "Headlong Rush"}

    def setUp(self):
        self.client = calc.CalcClient()
        try:
            if not self.client.available():
                self.skipTest("Node or the calc package is missing")
        except calc.CalcUnavailable:
            self.skipTest("the calc package is still installing")

    def tearDown(self):
        self.client.close()

    def test_concurrent_starts_share_one_process(self):
        self.client.close()
        seen = []
        threads = [threading.Thread(target=lambda: (self.client.available(), seen.append(self.client._proc)))
                   for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len({id(p) for p in seen}), 1)

    def test_crash_mid_batch_raises_instead_of_returning_nones(self):
        threading.Timer(0.05, lambda: self.client._proc.kill()).start()
        with self.assertRaises(calc.CalcUnavailable):
            self.client.calculate_many([self.REQ] * 4096)

    def test_repeated_crashes_back_off(self):
        for _ in range(calc.CRASH_LIMIT):
            self.client.available()
            self.client._proc.kill()
            with self.assertRaises(calc.CalcUnavailable):
                self.client.calculate(self.REQ)
        with self.assertRaises(calc.CalcUnavailable):
            self.client.available()


class FailedJobs(unittest.TestCase):
    def test_failed_job_waits_then_runs_again(self):
        key = ("test_failed_job", time.time())

        def boom():
            raise calc.CalcUnavailable("down")
        fut = jobs.submit(key, boom)
        fut.exception()   # wait for it
        self.assertTrue(jobs.failed(fut))
        self.assertIs(jobs.submit(key, lambda: 1), fut)   # within the retry window: kept
        jobs._FAILED_AT[key] -= jobs.RETRY_AFTER
        again = jobs.submit(key, lambda: 1)
        self.assertIsNot(again, fut)
        self.assertEqual(again.result(), 1)


if __name__ == "__main__":
    unittest.main()
