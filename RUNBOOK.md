# Triage a slow payment

1. Check baseline and recovery first. If either misses the 100 ms threshold, check local CPU contention and repeat on an idle machine. The integration test uses wall time and may fail under load.
2. Pick a slow request ID in the JSONL file. Compare total time, the payment service's dependency call, and ledger processing. Timers use a monotonic clock. The ledger timer covers the simulated work only.
3. Compute residual per request as dependency time minus ledger time. A median above 100 ms with ledger below 50 ms points to the path or proxy. Look for proxy queues and scheduling delays. Check TCP retransmission and RTT independently before attributing a network fault.
4. If ledger exceeds 100 ms while residual stays below 50 ms, inspect ledger-side waits. If both are high, or only a single outlier is slow, collect more samples. The classifier can return inconclusive.
5. Recovery requires a clean final phase. The experiment removes its own injected waits on schedule. Exit closes all sockets. There is no automatic production remediation.

## Isolate a failed Compose drill

Check the first service that fails its health check in the attached logs. Startup follows ledger, relay, payment, then probe. A 204 on `/health` checks only the local HTTP listener. The probe exercises the complete dependency chain. A missing or unknown `X-Drill-Phase` is rejected on business routes. Only the four named phases are accepted and each applies to a single request.

If a clean phase exceeds the threshold, compare the printed report with `make demo` on the same machine. Inspect CPU scheduling and container DNS before diagnosing a path issue. The injected proxy wait simulates latency without altering the network. Keep the instrumentation on an isolated lab network.
