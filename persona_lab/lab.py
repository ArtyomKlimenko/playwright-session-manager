"""An HTTP fixture and restricted proxy routes on the loopback interface."""

import json
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from errno import EADDRINUSE
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
from threading import Thread

LOOPBACK = "127.0.0.1"
TIMEOUT_SECONDS = 3
DEFAULT_ROUTES = (("route-a", "127.0.0.2"), ("route-b", "127.0.0.3"))
HOME_PAGE = b"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>Browser Session Lab</title>
<link rel="icon" href="data:,">
<h1>Browser Session Lab</h1>
<p>Open the same page in each isolated browser context.</p>
</html>
"""


@dataclass(frozen=True)
class Lab:
    origin: str
    routes: tuple[tuple[str, str, str], ...]


def validate_source_ip(source_ip: str) -> str:
    address = IPv4Address(source_ip)
    if not address.is_loopback or str(address) in {"127.0.0.0", LOOPBACK, "127.255.255.255"}:
        raise ValueError(f"{address} is outside the usable loopback route addresses")
    return str(address)


class LabHandler(BaseHTTPRequestHandler):
    timeout = TIMEOUT_SECONDS

    def log_message(self, format: str, *args: object) -> None:
        pass

    def send_body(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


class FixtureHandler(LabHandler):
    def do_GET(self) -> None:
        if self.path == "/":
            self.send_body(HTTPStatus.OK, "text/html; charset=utf-8", HOME_PAGE)
        elif self.path == "/whoami":
            body = json.dumps({"peer_ip": self.client_address[0]}).encode()
            self.send_body(HTTPStatus.OK, "application/json", body)
        else:
            self.send_error(HTTPStatus.NOT_FOUND)


def proxy_handler(fixture_port: int, source_ip: str) -> type[LabHandler]:
    origin = f"http://{LOOPBACK}:{fixture_port}"
    allowed_paths = {f"{origin}{path}": path for path in ("/", "/whoami")}

    class ProxyHandler(LabHandler):
        def do_GET(self) -> None:
            path = allowed_paths.get(self.path)
            if path is None:
                self.send_error(HTTPStatus.FORBIDDEN)
                return

            upstream = HTTPConnection(
                LOOPBACK,
                fixture_port,
                timeout=TIMEOUT_SECONDS,
                source_address=(source_ip, 0),
            )
            try:
                upstream.request("GET", path)
                response = upstream.getresponse()
                body = response.read()
            except (OSError, HTTPException):
                self.send_error(HTTPStatus.BAD_GATEWAY, "Loopback fixture unavailable")
                return
            finally:
                upstream.close()

            content_type = response.getheader("Content-Type", "application/octet-stream")
            self.send_body(response.status, content_type, body)

    return ProxyHandler


@contextmanager
def serve(handler: type[LabHandler], port: int = 0) -> Iterator[int]:
    with ThreadingHTTPServer((LOOPBACK, port), handler) as server:
        thread = Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.1},
            daemon=True,
        )
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def open_lab(
    route_specs: Iterable[tuple[str, str]] = DEFAULT_ROUTES, *, fixture_port: int = 0
) -> Iterator[Lab]:
    """Start the fixture and assign each route its own loopback source address."""
    if type(fixture_port) is not int or not 0 <= fixture_port <= 65535:
        raise ValueError("Fixture port must be an integer from 0 to 65535")
    specs = tuple((label, validate_source_ip(source_ip)) for label, source_ip in route_specs)
    if len({label for label, _ in specs}) != len(specs):
        raise ValueError("Route names must be distinct")
    if len({source_ip for _, source_ip in specs}) != len(specs):
        raise ValueError("Each route must have a distinct source IP")

    with ExitStack() as stack:
        try:
            fixture_port = stack.enter_context(serve(FixtureHandler, fixture_port))
        except OSError as exc:
            if fixture_port and exc.errno == EADDRINUSE:
                raise ValueError(f"Fixture port {fixture_port} is already in use on {LOOPBACK}") from exc
            raise
        routes = []
        for label, source_ip in specs:
            proxy_port = stack.enter_context(serve(proxy_handler(fixture_port, source_ip)))
            routes.append((label, f"http://{LOOPBACK}:{proxy_port}", source_ip))
        yield Lab(f"http://{LOOPBACK}:{fixture_port}", tuple(routes))
