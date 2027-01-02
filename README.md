# ReliabilityPilot

**When a payment slows down, which team should investigate first?**

This local SRE lab measures a synthetic payment at three points. A delayed proxy and a slow ledger can produce similar end-to-end latency. Compare the caller's dependency timer with the ledger's own timer before paging the database or network team.

```mermaid
flowchart LR
    C[Probe] --> P[Payment]
    P --> R[Relay]
    R --> L[Ledger]
```

## Run locally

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

## Run across containers

With Docker Compose v2 and Make on Linux, run `make split`. The first run needs access to the Python image. Four containers communicate by service name on an internal network with no published ports. Only the two Python source files are mounted, both read-only. The probe prints a report to stdout, checks all four diagnoses and unique request IDs, then exits. The Make target removes this run's containers and network on exit.

The default `make test` also exercises three independent Python server processes on loopback without Docker. This covers HTTP propagation separately from container DNS. The original single-container command above remains available.

## What to look for

The drill opens three ephemeral loopback HTTP servers in one Python process. Six sequential requests per phase carry unique request IDs. The relay waits an additional 150 ms, then the same delay moves to the ledger. The last phase removes the delay. No money moves and no host network settings change.

* Open `results/report.md` to compare the candidate with the known injection. The classifier only reads timing fields.
* Inspect `results/traces.jsonl` for individual measurements in milliseconds and completion timestamps in Unix seconds. Each run replaces both files.
* The lab objective is 99% of completed requests within 100 ms. Burn equals the fraction over 100 ms divided by 0.01. With six samples the nearest-rank p95 is the maximum. These small windows demonstrate failure modes and cannot establish monthly compliance. Transport failures abort the drill.

## Verify distributed traces

Use a separate virtual environment for the optional OpenTelemetry profile.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-trace.txt
make trace
```

Three local server processes propagate W3C Trace Context through the payment chain. Each exports OTLP/HTTP protobuf to a temporary loopback receiver. Two synthetic payments per phase produce eight independent trace IDs and 40 spans. The verifier checks the service order, parent links and request correlation regardless of export order. See [trace triage](RUNBOOK.md#inspect-a-payment-trace).

The trace profile uses synchronous export for deterministic checks. Its timings include exporter overhead. Use the original uninstrumented drill for latency comparisons.

## SkyWalking integration status

The offline adapter accepts a JSON array based on the [Apache SkyWalking webhook format](https://skywalking.apache.org/docs/main/latest/en/setup/backend/backend-alarm/). It groups alarms by UUID, entity name, rule and start time within one batch, keeping the latest recovery. The included synthetic fixture should yield one closed 30-second incident. This fixture is separate from the HTTP drill. Live SkyWalking OAP ingestion and query verification remain pending. The local OTLP receiver only validates the exported spans.

## Contributing

Include a synthetic reproducer and a regression test with each change. Never submit production traces, credentials or customer records. Run the tests before opening a pull request. Licensed under [Apache-2.0](LICENSE).

## Run on local Kubernetes

On Linux with Bash, Make, Python 3.10+, local Docker Engine, Kind and kubectl on PATH, run `make kind`. Allow space and network access for the Kind node and Python images. This creates a disposable single-node cluster with a temporary kubeconfig. It does not use your current Kubernetes context.

Three Deployments run the same Python modules as Compose. The probe Job calls `payment:8080` and the payment and relay services resolve `relay` and `ledger` via cluster DNS. All services are ClusterIP only. The probe prints four rows of measurements, checks unique request IDs and expected diagnoses, and exits. The runner removes the cluster on exit. See the [runbook](RUNBOOK.md) for failure handling.

## Replay a multiwindow latency error-budget alert

Run `make slo` to generate a deterministic seven-hour synthetic request history
and replay it during an incident and after recovery. The offline analyzer consumes
the same three fields as the normal drill (`trace`, `timestamp` in Unix seconds,
`total_ms`). See [the SLO replay guide](examples/slo_replay.md) for the window
semantics, evidence gates, limits and worked example. No monitoring backend,
credentials, network traffic or paging service is required.
