"""HTTP service exposing health and migration endpoints.

The server is the standard library ThreadingHTTPServer bound to a
real TCP port. Business behaviour arrives through injected callbacks
supplied by the main entrypoint, and the migration callback resolves
the engine at call time, so the service always runs the current
application code rather than a captured copy.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .errors import error_payload
from .health import check_health, health_status_code
from .serialization import canonical_json


def _read_body(handler):
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    return json.loads(raw.decode("utf-8"))


def make_handler(migrate_callback, settings=None, store=None, cache=None):
    """Build a request handler class bound to the given callbacks."""

    class SettlementHandler(BaseHTTPRequestHandler):
        server_version = "ChainSandbox/3.0"
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            pass

        def _send_json(self, status, payload):
            body = canonical_json(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                if self.path == "/health":
                    health = check_health(settings, store, cache)
                    self._send_json(health_status_code(health), health)
                elif self.path == "/summary":
                    summary = None
                    if cache is not None:
                        summary = cache.latest_summary()
                    self._send_json(200, {"summary": summary})
                else:
                    self._send_json(404, {"error": "not_found",
                                          "path": self.path})
            except Exception as exc:
                self._send_json(500, error_payload(exc))

        def do_POST(self):
            try:
                if self.path != "/migrate":
                    self._send_json(404, {"error": "not_found",
                                          "path": self.path})
                    return
                payload = _read_body(self)
                if isinstance(payload, dict):
                    records = payload.get("records", [])
                    config = payload.get("config")
                else:
                    records = payload
                    config = None
                result = migrate_callback(records, config)
                self._send_json(200, result)
            except ValueError as exc:
                self._send_json(400, error_payload(exc))
            except Exception as exc:
                self._send_json(500, error_payload(exc))

    return SettlementHandler


def build_server(host, port, migrate_callback, settings=None,
                 store=None, cache=None):
    handler = make_handler(migrate_callback, settings, store, cache)
    return ThreadingHTTPServer((host, port), handler)


def serve(host, port, migrate_callback, settings=None, store=None,
          cache=None):
    server = build_server(host, port, migrate_callback, settings,
                          store, cache)
    try:
        server.serve_forever()
    finally:
        server.server_close()
