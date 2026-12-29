# Payment latency drill

99% within 100 ms per phase. Synthetic traffic.

| Injection | Slow / total | p95 ms | Ledger median ms | Residual median ms | Burn | Candidate |
|---|---:|---:|---:|---:|---:|---|
| baseline | 0/6 | 12.6 | 5.1 | 3.7 | 0.0x | healthy |
| relay_delay | 6/6 | 162.4 | 5.1 | 154.4 | 100.0x | path or proxy |
| ledger_delay | 6/6 | 243.8 | 155.4 | 6.3 | 100.0x | ledger |
| recovery | 0/6 | 17.4 | 5.1 | 4.9 | 0.0x | healthy |

Residual includes proxy, scheduling and HTTP overhead. Inspect independent network evidence before changing routes.
