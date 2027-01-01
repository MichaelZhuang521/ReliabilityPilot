import subprocess
import sys
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

from lab import call, probe, serve
from split import check, warmed_probe


class SplitDrill(unittest.TestCase):
    def launch(self, role, downstream=None):
        cmd = [sys.executable, "split.py", role, "--local"]
        if downstream:
            cmd.extend(["--next-port", str(downstream)])
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, timeout=5)
        self.addCleanup(process.terminate)
        return int(process.stdout.readline())

    def test_separate_processes(self):
        port = self.launch("payment", self.launch("relay", self.launch("ledger")))
        rows = list(probe(("127.0.0.1", port), samples=2))
        self.assertEqual(len(rows), 8)
        check(rows)
        rows[-1]["trace"] = rows[0]["trace"]
        with self.assertRaisesRegex(RuntimeError, "Duplicate"):
            check(rows)

    def test_preflight_never_discards_a_measured_outlier(self):
        first = {"trace": "first", "total_ms": 150}
        measured = [{"trace": "second", "total_ms": 160}]
        with patch("split.probe", side_effect=[iter([first]), iter(measured)]) as run:
            self.assertEqual(warmed_probe(("payment", 8080)), measured)
            self.assertEqual(run.call_count, 2)

    def test_preflight_failure_stops_the_drill(self):
        with patch("split.probe", side_effect=ConnectionError) as run:
            with self.assertRaises(ConnectionError):
                warmed_probe(("payment", 8080))
            self.assertEqual(run.call_count, 1)

    def test_health_and_unknown_injection(self):
        with serve("ledger") as address:
            for path, status in [("/health", 204), ("/ledger", 404)]:
                conn = HTTPConnection(*address, timeout=2)
                with self.subTest(path=path):
                    try:
                        conn.request("GET", path, headers={"X-Request-ID": "demo",
                                                           "X-Drill-Phase": "invalid"})
                        self.assertEqual(conn.getresponse().status, status)
                    finally:
                        conn.close()

    def test_request_scoped_delay(self):
        with serve("ledger") as address, patch("lab.time.sleep") as sleep:
            call(address, "/ledger", "a", "ledger_delay")
            call(address, "/ledger", "b", "recovery")
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [.155, .005])
