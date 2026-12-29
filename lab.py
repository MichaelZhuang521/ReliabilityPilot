"""A loopback payment experiment. No credentials, real accounts or external traffic."""
import json
import math
import statistics
import time
import uuid
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

LIMIT_MS = 100
TARGET = 0.99


def call(port, path, trace):
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", path, headers={"X-Request-ID": trace})
        response = connection.getresponse()
        data = json.loads(response.read())
        if response.status != 200 or data["trace"] != trace:
            raise RuntimeError("Unreliable observation")
        return data
    finally:
        connection.close()


@contextmanager
def serve(route):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            trace = self.headers.get("X-Request-ID")
            if self.path != "/" + route.__name__ or not trace:
                self.send_error(404)
                return
            body = json.dumps(route(trace)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def measure(fn, *args):
    start = time.perf_counter()
    result = fn(*args)
    return result, (time.perf_counter() - start) * 1000


def experiment(samples=6):
    if samples < 1:
        raise ValueError("Positive sample count required")

    def ledger(trace):
        _, elapsed = measure(time.sleep, ledger_delay)
        return dict(trace=trace, ledger_ms=elapsed)

    def relay(trace):
        time.sleep(path_delay)
        return call(ledger_port, "/ledger", trace)

    def payment(trace):
        row, elapsed = measure(call, relay_port, "/relay", trace)
        row["dependency_ms"] = elapsed
        return row

    with serve(ledger) as ledger_port, serve(relay) as relay_port, serve(payment) as port:
        for phase, ledger_delay, path_delay in [
            ("baseline", .005, 0), ("relay_delay", .005, .15),
            ("ledger_delay", .155, 0), ("recovery", .005, 0)
        ]:
            for _ in range(samples):
                row, elapsed = measure(call, port, "/payment", uuid.uuid4().hex)
                yield dict(row, phase=phase, total_ms=elapsed, timestamp=time.time())


def summarize(rows):
    if not rows:
        raise ValueError("No observations")
    total = sorted(r["total_ms"] for r in rows)
    bad = sum(t > LIMIT_MS for t in total)
    ledger = statistics.median(r["ledger_ms"] for r in rows)
    residual = statistics.median(r["dependency_ms"] - r["ledger_ms"] for r in rows)
    candidate = "healthy"
    if bad:
        candidate = "inconclusive"
        if ledger > LIMIT_MS and residual < LIMIT_MS / 2:
            candidate = "ledger"
        elif residual > LIMIT_MS and ledger < LIMIT_MS / 2:
            candidate = "path or proxy"
    return dict(count=len(rows), slow=bad, p95_ms=total[math.ceil(.95 * len(rows))-1],
                ledger_ms=ledger, residual_ms=residual, candidate=candidate,
                burn=bad / len(rows) / (1 - TARGET))


def run():
    rows = list(experiment())
    out = Path("results")
    out.mkdir(exist_ok=True)
    (out / "traces.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows))
    report = ["# Payment latency drill", "", "99% within 100 ms per phase. Synthetic traffic.",
              "", "| Injection | Slow / total | p95 ms | Ledger median ms | Residual median ms | Burn | Candidate |",
              "|---|---:|---:|---:|---:|---:|---|"]
    for phase in dict.fromkeys(r["phase"] for r in rows):
        s = summarize([r for r in rows if r["phase"] == phase])
        report.append(("| " + phase + " | {slow}/{count} | {p95_ms:.1f} | {ledger_ms:.1f} | "
                       "{residual_ms:.1f} | {burn:.1f}x | {candidate} |").format(**s))
    report.extend(["", "Residual includes proxy, scheduling and HTTP overhead. "
                   "Inspect independent network evidence before changing routes."])
    result = "\n".join(report) + "\n"
    (out / "report.md").write_text(result)
    print(result)


if __name__ == "__main__":
    run()
