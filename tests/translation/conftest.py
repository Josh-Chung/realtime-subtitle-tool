"""Shared by the translation tests: a local HTTP server that plays a provider."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest


class StubServer:
    """Records each POST (path, query, headers -- case-insensitive, as in HTTP -- and JSON body); answers as respond(record) says."""

    def __init__(self, respond, keep_alive: bool = False):
        self.records = []
        self.connections = 0  # connections accepted
        server_self = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1" if keep_alive else "HTTP/1.0"  # 1.1 keeps a connection open between requests

            def setup(self):  # once per connection
                server_self.connections += 1
                super().setup()

            def do_POST(self):
                url = urlparse(self.path)
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                record = {"path": url.path, "query": parse_qs(url.query), "headers": self.headers,
                          "body": json.loads(raw.decode("utf-8"))}
                server_self.records.append(record)
                status, headers, body = server_self.respond(record)
                data = json.dumps(body, ensure_ascii=False).encode("utf-8") if not isinstance(body, bytes) else body
                try:
                    self.send_response(status)
                    for name, value in {"Content-Type": "application/json; charset=utf-8", **headers}.items():
                        self.send_header(name, value)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass  # the client gave up first

            def log_message(self, *args):
                pass

        self.respond = respond
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def stub_server():
    """start(respond, keep_alive=False) -> a StubServer on 127.0.0.1; respond(record) -> (status, headers, JSON
    body or bytes). With keep_alive, it answers in HTTP/1.1, so a client may send more requests on one connection."""
    servers = []

    def start(respond, keep_alive=False):
        servers.append(StubServer(respond, keep_alive))
        return servers[-1]

    yield start
    for server in servers:
        server.close()
