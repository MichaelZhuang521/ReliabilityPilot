"""Run one role per process on a private lab network."""
import argparse
import tempfile
from http.client import HTTPConnection
from pathlib import Path
from threading import Event

from lab import probe, serve, summarize, write_report

NEXT = {"payment": "relay", "relay": "ledger", "ledger": None}
EXPECTED = {"baseline": "healthy", "relay_delay": "path or proxy",
            "ledger_delay": "ledger", "recovery": "healthy"}


def check(rows):
    if len({r["trace"] for r in rows}) != len(rows):
        raise RuntimeError("Duplicate request identifier")
    for phase, expected in EXPECTED.items():
        result = summarize([r for r in rows if r["phase"] == phase])
        if result["candidate"] != expected:
            raise RuntimeError(f"{phase} expected {expected}, observed {result}")


def warmed_probe(address, samples=6):
    # Exercise each service before measuring the steady-state baseline.
    first = next(probe(address, samples=1))
    print(f"Preflight request {first['trace']} took {first['total_ms']:.1f} ms "
          "(reported separately from the drill)", flush=True)
    return list(probe(address, samples=samples))


def health(role=None):
    hosts = ["127.0.0.1"]
    if role and NEXT[role]:
        hosts.append(NEXT[role])
    for host in hosts:
        conn = HTTPConnection(host, 8080, timeout=2)
        try:
            conn.request("GET", "/health")
            if conn.getresponse().status != 204:
                raise SystemExit(1)
        finally:
            conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=[*NEXT, "probe", "health"])
    parser.add_argument("--local", action="store_true", help="Use ephemeral loopback ports")
    parser.add_argument("--next-port", type=int)
    parser.add_argument("--check-role", choices=list(NEXT))
    args = parser.parse_args()
    if args.role == "health":
        health(args.check_role)
        return
    if args.role == "probe":
        rows = warmed_probe(("payment", 8080))
        with tempfile.TemporaryDirectory() as out:
            write_report(rows, Path(out))
        check(rows)
        return
    host = NEXT[args.role]
    bind = ("0.0.0.0", 8080)
    downstream = (host, 8080) if host else None
    if args.local:
        bind = ("127.0.0.1", 0)
        if host and not args.next_port:
            parser.error("Local callers require --next-port")
        downstream = ("127.0.0.1", args.next_port) if host else None
    with serve(args.role, downstream, bind) as address:
        print(address[1], flush=True)
        Event().wait()


if __name__ == "__main__":
    main()
