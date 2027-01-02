"""Offline latency SLI and two-window error-budget burn replay."""
import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

from lab import LIMIT_MS, TARGET

BUDGET = 1 - Fraction(str(TARGET))
RULES = (("fast", 3600, 300, Fraction("14.4")),
         ("slow", 21600, 1800, Fraction("6")))


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate(rows):
    """Reject ambiguous duplicate IDs, nonnumeric times, and negative latency."""
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected an object")
        trace, ts, latency = (row.get(k) for k in ("trace", "timestamp", "total_ms"))
        if not isinstance(trace, str) or not trace.strip() or trace in ids:
            raise ValueError("Missing or repeated trace ID")
        if not finite(ts) or ts < 0 or not finite(latency) or latency < 0:
            raise ValueError("Invalid timestamp or latency")
        ids.add(trace)
    return sorted(rows, key=lambda r: r["timestamp"])


def window(rows, as_of, seconds, max_gap_seconds, min_samples):
    """Count completed requests in the half-open interval (start, as_of]."""
    start = as_of - seconds
    samples = [r for r in rows if start < r["timestamp"] <= as_of]
    timeline = [start] + [r["timestamp"] for r in samples] + [as_of]
    gap = max(b - a for a, b in zip(timeline, timeline[1:]))
    bad = sum(r["total_ms"] > LIMIT_MS for r in samples)
    enough = len(samples) >= min_samples and gap <= max_gap_seconds
    burn = Fraction(bad, len(samples)) / BUDGET if enough else None
    return dict(seconds=seconds, total=len(samples), slow=bad, max_gap_seconds=gap,
                burn=burn, evidence="sufficient" if enough else "insufficient")


def evaluate(rows, as_of, max_gap_seconds=120, min_samples=5):
    if not finite(as_of) or as_of < 0:
        raise ValueError("Invalid evaluation timestamp")
    if not finite(max_gap_seconds) or max_gap_seconds <= 0 or type(min_samples) is not int or min_samples < 1:
        raise ValueError("Positive coverage controls required")
    ordered = validate(list(rows))
    windows = {s: window(ordered, as_of, s, max_gap_seconds, min_samples)
               for s in sorted({r[1] for r in RULES} | {r[2] for r in RULES})}
    results = []
    for name, long, short, threshold in RULES:
        a, b = windows[long]["burn"], windows[short]["burn"]
        state = ("UNKNOWN" if a is None or b is None else
                 "PAGE" if a > threshold and b > threshold else "CLEAR")
        results.append(dict(rule=name, threshold=float(threshold), long=long,
                            short=short, state=state))
    states = {r["state"] for r in results}
    overall = "PAGE" if "PAGE" in states else "UNKNOWN" if "UNKNOWN" in states else "CLEAR"
    for data in windows.values():
        if data["burn"] is not None:
            data["burn"] = float(data["burn"])
    return dict(as_of=as_of, latency_limit_ms=LIMIT_MS, target=TARGET,
                min_samples=min_samples, coverage_max_gap_seconds=max_gap_seconds,
                windows=windows, rules=results, state=overall)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path, help="Local JSONL with trace, timestamp and total_ms")
    parser.add_argument("--as-of", type=float, required=True, help="Unix seconds; no future observations included")
    parser.add_argument("--max-gap-seconds", type=float, default=120)
    parser.add_argument("--min-samples", type=int, default=5)
    args = parser.parse_args()
    try:
        with args.traces.open() as stream:
            rows = [json.loads(line) for line in stream if line.strip()]
        report = evaluate(rows, args.as_of, args.max_gap_seconds, args.min_samples)
    except (ValueError, OSError, OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
