# ReliabilityPilot

**When a payment slows down, which team should investigate first?**

This local SRE lab measures a synthetic payment at three points. A delayed proxy and a slow ledger can produce similar end-to-end latency. Compare the caller's dependency timer with the ledger's own timer before paging the database or network team.

```mermaid
flowchart LR
    C[Probe] --> P[Payment]
    P --> R[Relay]
    R --> L[Ledger]
```

## Run v0.1

Python 3.10+ with the standard library. Run from the project root.

```sh
python3 lab.py
python3 alarms.py < webhook.json
python3 -m unittest -v
```

Or use `make demo replay test`. On Windows use `py lab.py` and `py -m unittest -v`. Optional Docker Compose run on Linux or macOS with a writable results directory:

```sh
mkdir -p results
docker compose run --rm --user "$(id -u):$(id -g)" drill
```

[Measured sample report](example.md) · [Investigation guide](RUNBOOK.md) · [Milestones](ROADMAP.md)

## What to look for

The drill opens three ephemeral loopback HTTP servers in one Python process. Six sequential requests per phase carry unique request IDs. The relay waits an additional 150 ms, then the same delay moves to the ledger. The last phase removes the delay. No money moves and no host network settings change.

* Open `results/report.md` to compare the candidate with the known injection. The classifier only reads timing fields.
* Inspect `results/traces.jsonl` for individual measurements in milliseconds and completion timestamps in Unix seconds. Each run replaces both files.
* The lab objective is 99% of completed requests within 100 ms. Burn equals the fraction over 100 ms divided by 0.01. With six samples the nearest-rank p95 is the maximum. These small windows demonstrate failure modes and cannot establish monthly compliance. Transport failures abort the drill.

## SkyWalking integration status

The offline adapter accepts a JSON array based on the [Apache SkyWalking webhook format](https://skywalking.apache.org/docs/main/latest/en/setup/backend/backend-alarm/). It groups alarms by UUID, entity name, rule and start time within one batch, keeping the latest recovery. The included synthetic fixture should yield one closed 30-second incident. This fixture is separate from the HTTP drill. Live OAP ingestion and distributed tracing are planned.

## Contributing

Include a synthetic reproducer and a regression test with each change. Never submit production traces, credentials or customer records. Run the tests before opening a pull request. Licensed under [Apache-2.0](LICENSE).
