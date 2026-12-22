"""Regras dos golos: python -m unittest discover tests"""
import unittest
from datetime import datetime, timezone

from pipeline import history
from pipeline.models import markets as mk
from pipeline.predict import build_alerts, match_goals

LAM = (1.5, 1.2)


def entry(entries, key):
    return next(e for e in entries if e["key"] == key)


class Markets(unittest.TestCase):
    def test_settle(self):
        self.assertEqual(mk.settle("ou", "over", 2.5, 2, 1), 1)
        self.assertEqual(mk.settle("ou", "over", 2.75, 2, 1), 0.5)
        self.assertEqual(mk.settle("ou", "under", 2.25, 1, 1), 0.5)
        self.assertEqual(mk.settle("ou", "over", 2.25, 1, 1), -0.5)
        self.assertEqual(mk.settle("ou", "over", 3.0, 2, 1), 0)
        self.assertEqual(mk.settle("btts", "nao", None, 2, 0), 1)
        self.assertEqual(mk.settle("ah", "home", -0.75, 1, 0), 0.5)
        self.assertEqual(mk.settle("dc", "1X", None, 1, 1), 1)

    def test_anchor_reproduces_price(self):
        for line in (2.0, 2.25, 2.5, 2.75, 3.0, 3.5):
            for p in (0.35, 0.5, 0.62):
                o = mk.total_outcome(mk.goals_pmf(mk.anchor(line, p)), line, "over")
                self.assertAlmostEqual(1 / mk.fair_odds(o), p, places=4)


class Alerts(unittest.TestCase):
    def test_exact_line(self):
        books = {"pinnacle": {2.5: (1.95, 1.95)}, "unibet_nl": {2.5: (2.05, 1.75)}, "betsson": {2.5: (2.03, 1.8)}}
        info, es = match_goals(books, LAM)
        over = entry(es, "ou|2.5|over")
        self.assertEqual((over["fair"], over["min_odd"], over["exact"]), (2.0, 2.04, True))
        self.assertTrue(over["value"])
        self.assertEqual(over["best"], {"book": "Unibet", "odd": 2.05})
        self.assertFalse(entry(es, "ou|2.5|under")["value"])
        self.assertAlmostEqual(sum(info["dist"]), 1, places=3)

    def test_near_line_needs_more_margin(self):
        info, es = match_goals({"pinnacle": {2.75: (1.95, 1.95)}, "coolbet": {2.5: (1.5, 2.6)}}, LAM)
        u = entry(es, "ou|2.5|under")
        self.assertFalse(u["exact"])
        self.assertGreaterEqual(u["min_odd"], round(u["fair"] * 1.03, 2) - 0.005)
        self.assertTrue(u["value"])

    def test_far_line_never_alerts(self):
        _, es = match_goals({"pinnacle": {2.5: (1.95, 1.95)}, "coolbet": {3.5: (3.2, 3.2)}}, LAM)
        self.assertIsNotNone(entry(es, "ou|3.5|over")["min_odd"])
        self.assertFalse(any(e["value"] for e in es))

    def test_no_pinnacle_means_no_min_odd(self):
        info, es = match_goals({"unibet_nl": {2.5: (3.0, 3.0)}}, LAM)
        self.assertEqual(info["source"], "modelo")
        self.assertTrue(all(e["min_odd"] is None and not e["value"] for e in es))

    def test_odds_band_and_unknown_teams(self):
        _, es = match_goals({"pinnacle": {2.5: (3.6, 1.3)}, "coolbet": {2.5: (4.5, 1.2)}}, None)
        self.assertFalse(any(e["value"] for e in es))
        self.assertFalse(any(e["market"] == "btts" for e in es))
        self.assertEqual(match_goals({}, None), ({"source": None}, []))

    def test_one_alert_per_side_and_history(self):
        books = {"pinnacle": {2.5: (1.95, 1.95), 2.75: (2.2, 1.72)}, "coolbet": {2.5: (2.2, 1.7), 2.75: (2.6, 1.5)}}
        _, es = match_goals(books, LAM)
        m = {"id": "x", "comp": "POR1", "kickoff": "2030-01-02T20:00:00Z", "home": "A", "away": "B", "odds_at": None, "entries": es}
        al = build_alerts([m])
        self.assertEqual([a["side"] for a in al], ["over"])
        now, hist = datetime(2030, 1, 1, tzinfo=timezone.utc), []
        self.assertEqual(history.record(hist, al, {"x": m}, now), 1)
        self.assertEqual(history.record(hist, al, {"x": m}, now), 0)
        self.assertEqual(history.summary(hist)["pending"], 1)


if __name__ == "__main__":
    unittest.main()
