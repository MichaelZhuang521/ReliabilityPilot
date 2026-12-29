# Triage a slow payment

1. Check baseline and recovery first. If either misses the 100 ms threshold, check local CPU contention and repeat on an idle machine. The integration test uses wall time and may fail under load.
2. Pick a slow request ID in the JSONL file. Compare total time, the payment service's dependency call, and ledger processing. Timers use a monotonic clock. The ledger timer covers the simulated work only.
3. Compute residual per request as dependency time minus ledger time. A median above 100 ms with ledger below 50 ms points to the path or proxy. Look for proxy queues and scheduling delays. Check TCP retransmission and RTT independently before attributing a network fault.
4. If ledger exceeds 100 ms while residual stays below 50 ms, inspect ledger-side waits. If both are high, or only a single outlier is slow, collect more samples. The classifier can return inconclusive.
5. Recovery requires a clean final phase. The experiment removes its own injected waits on schedule. Exit closes all sockets. There is no automatic production remediation.
