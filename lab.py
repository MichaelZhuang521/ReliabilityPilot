"""A loopback payment experiment. No credentials, real accounts or external traffic."""
import json
import math
import statistics
import time
import uuid
from contextlib import contextmanager, nullcontext
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

LIMIT_MS = 100
TARGET = 0.99


PHASES = ("baseline", "relay_delay", "ledger_delay", "recovery")


def call(address, path, trace, phase, telemetry=None):
    headers = {"X-Request-ID": trace, "X-Drill-Phase": phase}
    span = telemetry.client(path, headers) if telemetry else nullcontext()
    with span:
        return request(address, path, trace, headers)


def request(address, path, trace, headers):
    connection = HTTPConnection(*address, timeout=3)
    try:
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        data = json.loads(response.read())
        if response.status != 200 or data["trace"] != trace:
            raise RuntimeError("Unreliable observation")
        return data
    finally:
        connection.close()


@contextmanager
def serve(role, downstream=None, bind=("127.0.0.1", 0), telemetry=None):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                self.send_response(204)
                self.end_headers()
                return
            phase = self.headers.get("X-Drill-Phase")
            trace = self.headers.get("X-Request-ID")
            if self.path != "/" + role or not trace or phase not in PHASES:
                self.send_error(404)
                return
            span = telemetry.server(role, self.headers) if telemetry else nullcontext()
            with span:
                body = json.dumps(dispatch(role, downstream, trace, phase, telemetry)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(bind, Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        try:
            yield server.server_address
        finally:
            server.shutdown()
            thread.join()


def measure(fn, *args):
    start = time.perf_counter()
    result = fn(*args)
    return result, (time.perf_counter() - start) * 1000


def dispatch(role, downstream, trace, phase, telemetry=None):
    # Delay belongs to one request. Concurrent drills never share fault state.
    if role == "ledger":
        _, elapsed = measure(time.sleep, .155 if phase == "ledger_delay" else .005)
        return dict(trace=trace, ledger_ms=elapsed)
    if role == "relay":
        if phase == "relay_delay":
            time.sleep(.15)
        return call(downstream, "/ledger", trace, phase, telemetry)
    if role == "payment":
        row, elapsed = measure(call, downstream, "/relay", trace, phase, telemetry)
        row["dependency_ms"] = elapsed
        return row
    raise ValueError("Unknown service")


def probe(address, samples=6):
    if samples < 1:
        raise ValueError("Positive sample count required")
    for phase in PHASES:
        for _ in range(samples):
            row, elapsed = measure(call, address, "/payment", uuid.uuid4().hex, phase)
            yield dict(row, phase=phase, total_ms=elapsed, timestamp=time.time())


def experiment(samples=6):
    with serve("ledger") as ledger, serve("relay", ledger) as relay, serve("payment", relay) as payment:
        yield from probe(payment, samples)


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


def write_report(rows, out):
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
    write_report(list(experiment()), Path("results"))
