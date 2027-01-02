# Engineering milestones

| Phase | Deliverable | Acceptance evidence |
|---|---|---|
| 1 · v0.1 | Loopback payment drill and offline alarm replay | Distinguish two injected delays, verify recovery and replay duplicated alerts |
| 1 · split | Run payment, relay, ledger and probe as separate Compose services | Run `make split` and verify the four diagnoses through service DNS |
| 1 · Kind | Disposable Kubernetes payment lab | Run `make kind` through ClusterIP service DNS and require the probe Job to complete |
| 2 · tracing | W3C propagation and local OpenTelemetry export | Verify eight independent traces with five linked spans each using `make trace` |
| 2 · next | SkyWalking OAP, UI, BanyanDB and OpenTelemetry | Query one correlated payment trace across services and replay a real lab alert with sensitive fields removed |
| 3 | Prometheus and rolling SLO accounting | Verify multi-window burn alerts, idle traffic and missing data against fixtures |
| 4 | Rover and optional Cilium/Hubble | Compare observed TCP evidence with known proxy delay in an isolated cluster |
| 5 | GraphQL topology and read-only NetOpsPilot fixtures | Evaluate candidate ranking against labeled scenarios including unknown causes |
| 6 | Chaos Mesh, GitOps and recovery verification | Demonstrate bounded rollback in a disposable namespace and publish measured recovery timelines |

After phase 6, maintain regression coverage and reproducible builds. Keep cloud deployment examples optional and offline by default.
