import json
import unittest
from pathlib import Path
from alarms import incidents
from lab import summarize, experiment


class Drill(unittest.TestCase):
    def test_http(self):
        rows = list(experiment(2))
        self.assertEqual(len({r["trace"] for r in rows}), 8)
        for phase, hint in [("baseline", "healthy"), ("relay_delay", "path or proxy"),
                            ("ledger_delay", "ledger"), ("recovery", "healthy")]:
            self.assertEqual(summarize([r for r in rows if r["phase"] == phase])["candidate"], hint)

    def test_no_data(self):
        with self.assertRaises(ValueError):
            summarize([])

    def test_threshold(self):
        good = dict(total_ms=100, ledger_ms=80, dependency_ms=90)
        result = summarize([good]*99 + [dict(good, total_ms=101)])
        self.assertEqual(result["p95_ms"], 100)
        self.assertAlmostEqual(result["burn"], 1)
        self.assertEqual(result["candidate"], "inconclusive")

    def test_mixed(self):
        row = dict(total_ms=330, ledger_ms=150, dependency_ms=320)
        self.assertEqual(summarize([row])["candidate"], "inconclusive")


class Webhook(unittest.TestCase):
    events = json.loads(Path("webhook.json").read_text())

    def test_replay(self):
        result = incidents(self.events[::-1] + self.events)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["duration_ms"], 30000)

    def test_open(self):
        self.assertEqual(incidents(self.events[:1])[0]["state"], "open")

    def test_bad_time(self):
        with self.assertRaises(ValueError):
            incidents([dict(self.events[0], recoveryTime=1)])

    def test_bad_identity(self):
        with self.assertRaises(ValueError):
            incidents([{}])
