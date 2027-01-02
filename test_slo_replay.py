import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from slo_replay import evaluate

START = 1700000000


def series():
    return [dict(trace=str(i), timestamp=START+60*i, total_ms=150 if 330 < i <= 390 else 100)
            for i in range(421)]


class BurnReplay(unittest.TestCase):
    def test_page_and_clear(self):
        page = evaluate(series(), START+390*60)
        self.assertEqual(page["state"], "PAGE")
        self.assertEqual(page["windows"][3600]["burn"], 100.0)
        self.assertEqual(page["windows"][300]["slow"], 5)
        self.assertEqual(evaluate(series(), START+420*60)["state"], "CLEAR")

    def test_historical_replay_excludes_future_and_start(self):
        data = evaluate(series(), START+390*60)
        self.assertEqual(data, evaluate(list(reversed(series()[:391])), START+390*60))
        self.assertEqual(data["windows"][3600]["total"], 60)

    def test_insufficient_history(self):
        data = evaluate(series()[-5:], START+420*60)
        self.assertEqual(data["state"], "UNKNOWN")
        self.assertIsNone(data["windows"][3600]["burn"])
        self.assertEqual(data["windows"][300]["burn"], 0)

    def test_gap_even_when_sample_count_sufficient(self):
        data = evaluate([r for i,r in enumerate(series()) if not 350 <= i <= 359], START+390*60)
        self.assertEqual(data["windows"][3600]["evidence"], "insufficient")
        self.assertIsNone(data["windows"][3600]["burn"])

    def test_minimum_sample_gate(self):
        data = evaluate(series(), START+420*60, min_samples=6)
        self.assertEqual(data["windows"][300]["evidence"], "insufficient")

    def test_strict_threshold_and_latency_boundary(self):
        rows = series()
        for row in rows:
            row["total_ms"] = 100
        # Exactly 6% slow in each slow-window: repeat 50 samples per minute.
        dense = [dict(row, trace=f"{row['trace']}-{j}", total_ms=101 if j < 3 else 100)
                 for row in rows for j in range(50)]
        data = evaluate(dense, START+420*60)
        self.assertEqual(data["windows"][21600]["burn"], 6)
        self.assertEqual(data["rules"][1]["state"], "CLEAR")

    def test_bad_observations(self):
        row = series()[0]
        for invalid in [dict(row, timestamp=float("nan")), dict(row, total_ms=-1),
                        dict(row, timestamp=True), dict(row, trace="")]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                evaluate([invalid], START)
        with self.assertRaises(ValueError):
            evaluate([row, row], START)
        with self.assertRaises(ValueError):
            evaluate([], float("inf"))

    def test_page_even_when_other_rule_unknown(self):
        data = evaluate(series()[330:391], START+390*60)
        self.assertEqual(data["rules"][0]["state"], "PAGE")
        self.assertEqual(data["rules"][1]["state"], "UNKNOWN")
        self.assertEqual(data["state"], "PAGE")

    def test_cli_fixture_roundtrip(self):
        generated = subprocess.check_output([sys.executable, "examples/generate_slo_fixture.py"], text=True)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.jsonl"
            path.write_text(generated)
            out = subprocess.check_output([sys.executable, "slo_replay.py", str(path),
                                           "--as-of", "1700023400"], text=True)
            self.assertEqual(json.loads(out)["state"], "PAGE")
            path.write_text("{}\n")
            bad = subprocess.run([sys.executable, "slo_replay.py", str(path),
                                  "--as-of", "1700023400"], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertIn("trace ID", bad.stderr)
