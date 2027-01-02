# Multiwindow latency error-budget alerts

The per-phase latency drill can localize a delay; this independent offline
exercise answers whether a *sustained* breach should page an operator. It uses
the same 99%-within-100-ms completed-request latency objective. A request
exactly 100 ms is good; a request exceeding it is slow. SLI = good / total;
burn = slow / total / 0.01. A burn of 6 means the observed fraction of slow
requests is six times the allowed fraction, not six times the latency.

Run:

```sh
make slo
# Or replay the deterministic fixture explicitly:
mkdir -p results
python3 examples/generate_slo_fixture.py > results/slo_fixture.jsonl
python3 slo_replay.py results/slo_fixture.jsonl --as-of 1700023400
python3 slo_replay.py results/slo_fixture.jsonl --as-of 1700025200
```

The fixture samples once per minute for seven hours. Minutes 331–390
are slow (150 ms), then recover to 10 ms. The first evaluation at minute
390 reports 60/60 slow in the 1-hour window, 5/5 in the 5-minute window,
and 60/360 slow in 6 hours: both fast and slow rules PAGE. The 30-minute
window is 30/30 slow. At minute 420 the 1-hour tail still has 30/60 slow,
and the 6-hour window 60/360, but the last 5 and 30 minutes each contain
zero slow observations: both rules CLEAR. A long historical window does
not by itself keep a page active.

| Rule | Long window | Short window | Both must exceed |
|---|---|---|---:|
| Fast | 1 hour | 5 minutes | 14.4x |
| Slow | 6 hours | 30 minutes | 6x |

The illustrative thresholds follow the [Google SRE Workbook multiwindow
pattern](https://sre.google/workbook/alerting-on-slos/). They are not calibrated
to any real payment system. There is no ticket rule or notifier.

Each window includes completions in (as-of minus duration, as-of], with
observations after the checkpoint ignored. IDs must be unique; invalid or
nonfinite values fail closed. Fraction comparisons make exact thresholds
CLEAR (strictly greater is required). Each window needs at least five
observations and no gap greater than 120 seconds, including boundaries;
adjust via `--min-samples` and `--max-gap-seconds` for an explicitly chosen
synthetic cadence. Insufficient windows produce null burn and UNKNOWN, never
a healthy zero. If either complete rule pages, overall PAGE; otherwise an
unknown rule yields UNKNOWN and only two clear rules yield CLEAR.

The cadence gate is an evidence heuristic, not proof of complete telemetry.
A quiet real service might legitimately have sparse traffic. Sampling bias,
missing completions, transport errors and telemetry loss can distort the
SLI. In particular this analyzer does not count failed/aborted requests that
never produced trace rows. The default short live drill lacks hours of
coverage; replaying it returns UNKNOWN rather than certifying reliability.
No monthly compliance, production paging, automatic remediation or fault
attribution follows from this replay. Real alerting needs a separately
defined availability SLI, complete metric ingestion and operational tuning.
