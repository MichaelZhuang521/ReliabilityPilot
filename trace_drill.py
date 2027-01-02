"""Verify synthetic payment traces over loopback OTLP/HTTP."""
import json
import multiprocessing
import os
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import requests
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import SpanKind
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from lab import probe, serve


class Telemetry:
    def __init__(self, role, port):
        self.context = TraceContextTextMapPropagator()
        self.provider = TracerProvider(resource=Resource({"service.name": role}))
        session = requests.Session()
        session.trust_env = False
        exporter = OTLPSpanExporter(endpoint=f"http://127.0.0.1:{port}/v1/traces",
                                    session=session, timeout=2)
        self.provider.add_span_processor(SimpleSpanProcessor(exporter))
        self.tracer = self.provider.get_tracer("reliabilitypilot")

    def server(self, role, headers):
        return self.tracer.start_as_current_span(
            "GET /" + role, kind=SpanKind.SERVER, context=self.context.extract(headers),
            attributes={"drill.request": headers["X-Request-ID"], "drill.phase": headers["X-Drill-Phase"]})

    @contextmanager
    def client(self, path, headers):
        with self.tracer.start_as_current_span("GET " + path, kind=SpanKind.CLIENT):
            self.context.inject(headers)
            yield


def worker(role, downstream, port, pipe):
    for name in list(os.environ):
        if name.startswith("OTEL_"):
            del os.environ[name]
    telemetry = Telemetry(role, port)
    try:
        with serve(role, downstream, telemetry=telemetry) as address:
            pipe.send(address)
            pipe.recv()
    finally:
        telemetry.provider.shutdown()
        pipe.close()


@contextmanager
def service(role, downstream, port):
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    process = ctx.Process(target=worker, args=(role, downstream, port, child))
    process.start()
    child.close()
    try:
        if not parent.poll(15):
            raise TimeoutError(role)
        yield parent.recv()
    finally:
        try:
            parent.send("stop")
        except BrokenPipeError:
            pass
        parent.close()
        process.join(5)
        if process.is_alive():
            process.terminate()
            process.join()


def strings(attributes):
    return {a.key: a.value.string_value for a in attributes}


def decode(payload):
    message = ExportTraceServiceRequest.FromString(payload)
    for resource in message.resource_spans:
        role = strings(resource.resource.attributes)["service.name"]
        for scope in resource.scope_spans:
            for span in scope.spans:
                tags = strings(span.attributes)
                yield dict(service=role, name=span.name, kind=span.SpanKind.Name(span.kind),
                           trace_id=span.trace_id.hex(), span_id=span.span_id.hex(),
                           parent=span.parent_span_id.hex(), request=tags.get("drill.request"),
                           phase=tags.get("drill.phase"), duration_ms=(span.end_time_unix_nano -
                                                                     span.start_time_unix_nano) / 1e6)


@contextmanager
def receiver():
    spans = []

    class Endpoint(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            if self.path != "/v1/traces" or not 0 < size <= 65536:
                self.send_error(400)
                return
            spans.extend(decode(self.rfile.read(size)))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Endpoint) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        try:
            yield server.server_port, spans
        finally:
            server.shutdown()
            thread.join()


CHAIN = [("payment", "SERVER", "/payment"), ("payment", "CLIENT", "/relay"),
         ("relay", "SERVER", "/relay"), ("relay", "CLIENT", "/ledger"),
         ("ledger", "SERVER", "/ledger")]


def verify(rows, spans):
    groups = {}
    for span in spans:
        groups.setdefault(span["trace_id"], []).append(span)
    expected = {row["trace"]: row["phase"] for row in rows}
    if not rows or len(expected) != len(rows) or len(groups) != len(rows):
        raise ValueError("Expected one trace per payment")
    for trace_id, group in groups.items():
        if not int(trace_id, 16) or len(group) != len(CHAIN) or len({s["span_id"] for s in group}) != len(CHAIN):
            raise ValueError("Invalid trace or span count")
        parent = ""
        for role, kind, path in CHAIN:
            children = [s for s in group if s["parent"] == parent]
            if len(children) != 1:
                raise ValueError("Broken parent link")
            span = children[0]
            if (span["service"], span["kind"], span["name"]) != (role, "SPAN_KIND_" + kind, "GET " + path):
                raise ValueError("Unexpected service edge")
            if not parent:
                request = span["request"]
                if request not in expected:
                    raise ValueError("Unmatched payment")
                phase = expected.pop(request)
            if kind == "SERVER" and (span["request"], span["phase"]) != (request, phase):
                raise ValueError("Mixed payment context")
            parent = span["span_id"]


def main():
    with receiver() as (port, spans), ExitStack() as stack:
        address = None
        for role in ("ledger", "relay", "payment"):
            address = stack.enter_context(service(role, address, port))
        rows = list(probe(address, samples=2))
    verify(rows, spans)
    path = Path("results/otel.jsonl")
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(json.dumps(span) + "\n" for span in spans))
    print(f"Verified {len(rows)} payment traces and {len(spans)} spans across three processes")


if __name__ == "__main__":
    main()
