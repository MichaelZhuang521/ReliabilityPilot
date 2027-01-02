"""Negative controls for the optional OpenTelemetry profile."""
import unittest

from trace_drill import CHAIN, verify


class TraceChecks(unittest.TestCase):
    def setUp(self):
        self.rows = [{"trace": "demo", "phase": "baseline"}]
        self.spans = [dict(service=role, kind="SPAN_KIND_" + kind, name="GET " + path,
                           trace_id="a"*32, span_id=str(i+1), parent=str(i) if i else "",
                           request="demo", phase="baseline")
                      for i, (role, kind, path) in enumerate(CHAIN)]

    def test_unordered_export(self):
        verify(self.rows, self.spans[::-1])

    def test_broken_parent(self):
        self.spans[-1]["parent"] = "unknown"
        with self.assertRaisesRegex(ValueError, "parent"):
            verify(self.rows, self.spans)

    def test_duplicate_id(self):
        self.spans[2]["span_id"] = self.spans[0]["span_id"]
        with self.assertRaisesRegex(ValueError, "count"):
            verify(self.rows, self.spans)

    def test_mixed_request(self):
        self.spans[-1]["request"] = "other"
        with self.assertRaisesRegex(ValueError, "Mixed"):
            verify(self.rows, self.spans)

    def test_split_trace(self):
        self.spans[-1]["trace_id"] = "b"*32
        with self.assertRaisesRegex(ValueError, "one trace"):
            verify(self.rows, self.spans)

    def test_missing_span(self):
        with self.assertRaisesRegex(ValueError, "count"):
            verify(self.rows, self.spans[:-1])
