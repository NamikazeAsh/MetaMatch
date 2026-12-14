import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from metamatch import meta_trends, since_visit as sv, storage


def report(answered, open_=(), names=None, total=12):
    names = list(names) if names is not None else list(open_) + [f"A{i}" for i in range(total - len(open_))]
    return {"answered": answered, "total": total, "open": list(open_), "names": names}


class TestEditions(unittest.TestCase):
    def test_newer_compares_month_and_week_editions(self):
        self.assertTrue(sv.is_newer("2026-12", "2026-11"))
        self.assertTrue(sv.is_newer("2027-01", "2026-12"))
        self.assertTrue(sv.is_newer("2026-12-16", "2026-12-09"))
        self.assertFalse(sv.is_newer("2026-12-09", "2026-12-09"))
        self.assertFalse(sv.is_newer("2026-11", "2026-12"))
        self.assertTrue(sv.is_newer("2026-12", None))      # nothing seen yet
        self.assertFalse(sv.is_newer(None, "2026-11"))     # no data for the format

    def test_latest_edition_matches_metaflash(self):
        history = {"gen9ou": {"2026-10": [], "2026-11": []}, "championsranked": {"2026-12-02": [], "2026-12-09": []}}
        with patch.object(sv.meta_pulse, "current_month", return_value="2026-12"):
            self.assertEqual(sv.latest_edition("gen9ou", history), "2026-12")        # the stats month leads
            self.assertEqual(sv.latest_edition("championsranked", history), "2026-12-09")  # weekly snapshot
            self.assertIsNone(sv.latest_edition("gen9uu", history))
        with patch.object(sv.meta_pulse, "current_month", return_value=None):
            self.assertEqual(sv.latest_edition("gen9ou", history), "2026-11")

    def test_due_takes_newest_saved_teams_with_new_data(self):
        teams = [{"id": "a", "format": "gen9ou"}, {"id": "b", "format": "championsranked"},
                 {"id": "c", "format": "gen9uu"}, {"id": "d", "format": "gen9ou"}, {"id": "e", "format": "gen9ou"}]
        eds = {"gen9ou": "2026-12", "championsranked": "2026-12-16", "gen9uu": "2026-11"}
        seen = {"gen9ou": "2026-11", "championsranked": "2026-12-16", "gen9uu": "2026-11"}
        self.assertEqual([t["id"] for t in sv.due(teams, seen, eds)], ["a", "d", "e"])
        self.assertEqual([t["id"] for t in sv.due(teams, seen, eds, limit=2)], ["a", "d"])
        seen["championsranked"] = "2026-12-09"
        self.assertEqual([t["id"] for t in sv.due(teams, seen, eds)], ["a", "b", "d"])
        self.assertEqual(sv.due(teams, dict(eds), eds), [])   # everything seen

    def test_first_seen_only_for_formats_without_saved_teams(self):
        eds = {"gen9ou": "2026-12", "gen9uu": "2026-12", "championsranked": None, "gen9natdex": "2026-12"}
        teams = [{"id": "a", "format": "gen9ou"}]
        quiet = sv.first_seen({"gen9natdex": "2026-11"}, eds, teams)
        # gen9ou has a team saved before this existed: it gets a card; natdex was seen; no data: skipped
        self.assertEqual(quiet, {"gen9uu": "2026-12"})


class TestLog(unittest.TestCase):
    def test_first_record_has_no_previous(self):
        log, changed = sv.record({}, "t1", sv.summary(report(9, ["Kingambit"]), "2026-11"))
        self.assertTrue(changed)
        self.assertIsNone(log["t1"]["prev"])
        c = sv.change(log["t1"])
        self.assertTrue(c["first"])
        self.assertEqual(sv.tone(c), "new")
        self.assertEqual(sv.headline(c), "Beats 9 of the new top 12")

    def test_new_edition_moves_last_summary_into_prev(self):
        log, _ = sv.record({}, "t1", sv.summary(report(11, ["Gholdengo"]), "2026-11"))
        now = report(9, ["Gholdengo", "Kingambit", "Ogerpon"])
        log, changed = sv.record(log, "t1", sv.summary(now, "2026-12"))
        self.assertTrue(changed)
        self.assertEqual(log["t1"]["prev"], {"edition": "2026-11", "answered": 11, "total": 12, "open": ["Gholdengo"]})
        c = sv.change(log["t1"])
        self.assertEqual((c["answered"], c["was"]), (9, 11))
        self.assertEqual(c["new_threats"], ["Kingambit", "Ogerpon"])
        self.assertEqual(sv.tone(c), "down")
        self.assertEqual(sv.headline(c), "Beats 9 of the top 12, down from 11")

    def test_same_edition_keeps_prev_and_older_edition_changes_nothing(self):
        log, _ = sv.record({}, "t1", sv.summary(report(11), "2026-11"))
        log, _ = sv.record(log, "t1", sv.summary(report(9), "2026-12"))
        again, changed = sv.record(log, "t1", sv.summary(report(9), "2026-12"))
        self.assertFalse(changed)                      # a rerun of the same edition: no write
        self.assertEqual(again["t1"]["prev"]["answered"], 11)
        old, changed = sv.record(log, "t1", sv.summary(report(5), "2026-10"))   # a past month's run
        self.assertFalse(changed)
        self.assertEqual(old["t1"]["answered"], 9)

    def test_handled_ignores_threats_that_left_the_top_list(self):
        log, _ = sv.record({}, "t1", sv.summary(report(9, ["Kingambit", "Zamazenta", "Ogerpon"]), "2026-11"))
        names = ["Kingambit", "Zamazenta", "Great Tusk"] + [f"A{i}" for i in range(9)]   # Ogerpon dropped out
        log, _ = sv.record(log, "t1", sv.summary(report(11, ["Kingambit"], names), "2026-12"))
        c = sv.change(log["t1"])
        self.assertEqual(c["handled"], ["Zamazenta"])
        self.assertEqual(c["new_threats"], [])
        self.assertEqual(sv.tone(c), "up")
        self.assertEqual(sv.headline(c), "Beats 11 of the top 12, up from 9")

    def test_same_count_reads_as_same(self):
        log, _ = sv.record({}, "t1", sv.summary(report(10, ["X", "Y"]), "2026-11"))
        log, _ = sv.record(log, "t1", sv.summary(report(10, ["X", "Z"]), "2026-12"))
        c = sv.change(log["t1"])
        self.assertEqual((sv.tone(c), c["new_threats"]), ("same", ["Z"]))
        self.assertEqual(sv.headline(c), "Beats 10 of the top 12, same as last time")

    def test_log_is_trimmed_oldest_first(self):
        log = {}
        for i in range(5):
            log, _ = sv.record(log, f"t{i}", sv.summary(report(i), "2026-11"), keep=3)
        self.assertEqual(list(log), ["t2", "t3", "t4"])

    def test_copy_has_no_dashes(self):
        log, _ = sv.record({}, "t1", sv.summary(report(11), "2026-11"))
        for n in (9, 11, 12):
            entry = sv.record(log, "t1", sv.summary(report(n), "2026-12"))[0]["t1"]
            line = sv.headline(sv.change(entry))
            self.assertFalse(any(d in line for d in "-‐‑‒–—―"), line)


class TestPrefs(unittest.TestCase):
    """The log and seen editions survive as prefs in the local store."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [patch.object(storage, "DB_PATH", root / "test.db"),
                        patch.object(storage, "LEGACY_JSON", root / "default.json"),
                        patch.object(storage.config, "LOCAL_MODE", True),
                        patch.object(storage.config, "BROWSER_SAVE", False)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_remember_writes_the_baseline_and_reads_back(self):
        from metamatch.tabs import tab_since_visit
        teams = [{"id": "t1"}, {"id": "t2"}]
        tab_since_visit.remember(teams, [report(11, ["Gholdengo"]), None], ["2026-11", "2026-11"])
        tab_since_visit.remember(teams[:1], [report(9, ["Gholdengo", "Kingambit"])], ["2026-12"])
        log = storage.get_pref(sv.LOG_KEY)
        self.assertEqual(list(log), ["t1"])            # a failed run stores nothing
        c = sv.change(log["t1"])
        self.assertEqual((c["answered"], c["was"], c["new_threats"]), (9, 11, ["Kingambit"]))

    def test_dismiss_marks_editions_seen(self):
        from metamatch.tabs import tab_since_visit
        storage.set_pref(sv.SEEN_KEY, {"gen9uu": "2026-11"})
        tab_since_visit._dismiss({"gen9ou": "2026-12"})
        self.assertEqual(storage.get_pref(sv.SEEN_KEY), {"gen9uu": "2026-11", "gen9ou": "2026-12"})


class TestGauntletJob(unittest.TestCase):
    def test_calc_down_is_not_swallowed(self):
        from metamatch.engine.calc import CalcUnavailable
        with patch.object(sv.meta_trends, "team_report", side_effect=CalcUnavailable("down")):
            with self.assertRaises(CalcUnavailable):
                sv._run("Great Tusk\n- Earthquake", "gen9ou", "2026-11")

    def test_other_failures_skip_the_card(self):
        with patch.object(sv.meta_trends, "team_report", side_effect=ValueError("bad")), \
                self.assertLogs(level="ERROR"):
            self.assertIsNone(sv._run("Great Tusk\n- Earthquake", "gen9ou", "2026-11"))

    def test_team_report_lists_open_threats_in_board_order(self):
        usage = {"gen9ou": {"2026-10": [[f"T{i}", 20.0 - i] for i in range(12)],
                            "2026-11": [[f"T{i}", 20.0 - i] for i in range(12)]}}
        rows = [{"name": "T0", "answers": [], "losses": ["M"]}, {"name": "T1", "answers": ["M"], "losses": []},
                {"name": "T2", "answers": [], "losses": ["M"]}]
        r = meta_trends.team_report({}, "gen9ou", "2026-11", rows=rows, usage=usage)
        self.assertEqual((r["names"], r["open"]), (["T0", "T1", "T2"], ["T0", "T2"]))
        self.assertEqual(r["info"]["T1"]["answers"], ["M"])
        self.assertEqual(sv.summary(r, "2026-11")["answered"], 1)


if __name__ == "__main__":
    unittest.main()
