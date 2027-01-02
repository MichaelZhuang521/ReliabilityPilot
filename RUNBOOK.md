# Triage a slow payment

1. Check baseline and recovery first. If either misses the 100 ms threshold, check local CPU contention and repeat on an idle machine. The integration test uses wall time and may fail under load.
2. Pick a slow request ID in the JSONL file. Compare total time, the payment service's dependency call, and ledger processing. Timers use a monotonic clock. The ledger timer covers the simulated work only.
3. Compute residual per request as dependency time minus ledger time. A median above 100 ms with ledger below 50 ms points to the path or proxy. Look for proxy queues and scheduling delays. Check TCP retransmission and RTT independently before attributing a network fault.
4. If ledger exceeds 100 ms while residual stays below 50 ms, inspect ledger-side waits. If both are high, or only a single outlier is slow, collect more samples. The classifier can return inconclusive.
5. Recovery requires a clean final phase. The experiment removes its own injected waits on schedule. Exit closes all sockets. There is no automatic production remediation.

## Isolate a failed Compose drill

Check the first service that fails its health check in the attached logs. Startup follows ledger, relay, payment, then probe. A 204 on `/health` checks only the local HTTP listener. The probe exercises the complete dependency chain. A missing or unknown `X-Drill-Phase` is rejected on business routes. Only the four named phases are accepted and each applies to a single request.

If a clean phase exceeds the threshold, compare the printed report with `make demo` on the same machine. Inspect CPU scheduling and container DNS before diagnosing a path issue. The injected proxy wait simulates latency without altering the network. Keep the instrumentation on an isolated lab network.

## Investigate a failed Kind run

Run `make kind` from the project root on a disposable local Docker host. The script prints a random cluster name and uses a private kubeconfig. Workloads use a dedicated namespace, read-only roots and no mounted service account credentials. Python sources arrive via a ConfigMap. This setup does not enforce an egress policy. Use only synthetic data.

1. Check node creation and image loading first. Pods require a preloaded Python image. A missing image prevents startup.
2. Check the server rollouts and CoreDNS. Readiness checks require two consecutive successes against the local listener and, where applicable, the next service by DNS name. Only the Job exercises all DNS lookups and downstream calls.
3. For a failed probe, inspect the printed EndpointSlices, Pod status and Job logs. Compare with `make split` to separate service discovery problems from timing noise. No Job retries are allowed.
4. After an abrupt host interruption, use `kind get clusters` and match the exact generated name in the run log before deleting that lab with `kind delete cluster --name <generated-name>`.

### Separate startup latency from steady-state samples

Compose and Kind send one end-to-end preflight request before starting the 24 measured requests. Its ID and latency appear separately in the log. A transport error aborts the drill. Investigate slow preflight requests even when the measured baseline passes. The four phases still include every measured sample and retain the 100 ms threshold. An isolated slow request cannot establish a DNS or scheduling fault.

## Inspect a payment trace

Run `make trace` after installing the optional dependencies. Each successful run replaces `results/otel.jsonl` with decoded spans. The synthetic request ID identifies the payment and the SDK trace ID groups its spans. Client spans carry linkage through parent IDs. Do not infer service order from file order.

1. Find a ledger server span with phase `ledger_delay`. Match its trace ID across all five records. Follow parents back through the relay client and server, then the payment client and root server.
2. Compare with `relay_delay`. The relay waits before opening the ledger call. A long relay server span with a short ledger client span is consistent with the simulated proxy wait. Real network attribution requires independent evidence.
3. Missing spans can indicate export failure. A new trace at a downstream service suggests missing propagation. A request mismatch across server spans invalidates the trace even if every parent exists.

The receiver is ephemeral and accepts loopback traffic only. Service workers ignore inherited OTEL settings and bypass HTTP proxies. No payloads or full HTTP headers are written to the trace file. Use only synthetic requests.
