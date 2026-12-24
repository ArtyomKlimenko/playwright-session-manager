"""Expose the local lab registry and health checks as read-only JSON."""

import json
from collections.abc import Callable, Iterable
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TypeVar

from .health import (
    PersonaCheckError,
    PersonaChecker,
    PersonaHealth,
    ProxyHealth,
    check_personas,
    check_proxies,
    synthetic_persona_check,
)
from .registry import PersonaRecord, RegistryError, RouteRecord, open_registry
from .runs import RunJournal, RunJournalError, RunRecord
from .status import SessionStatus, read_session_status

Record = TypeVar("Record", bound=RouteRecord | PersonaRecord | SessionStatus)
HealthRecord = PersonaHealth | ProxyHealth


class RegistryHandler(BaseHTTPRequestHandler):
    registry_path: Path
    persona_checker: PersonaChecker
    timeout = 5

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _accept_host(self) -> bool:
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            allowed.update({"127.0.0.1", "localhost"})
        values = self.headers.get_all("Host", [])
        return len(values) == 1 and values[0].lower() in allowed

    def _send_json(
        self, status: HTTPStatus, body: dict[str, object], *, allow: str | None = None
    ) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if allow is not None:
            self.send_header("Allow", allow)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _send_items(self, items: Iterable[RouteRecord | PersonaRecord | HealthRecord | SessionStatus | RunRecord]) -> None:
        self._send_json(HTTPStatus.OK, {"items": [asdict(item) for item in items]})

    def _select_records_or_404(self, records: list[Record], name: str | None) -> list[Record] | None:
        if name is None:
            return records
        selected = [record for record in records if record.name == name]
        if not selected:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown name: {name}"})
            return None
        return selected

    def _send_health(
        self,
        records: list[Record],
        name: str | None,
        check: Callable[[Iterable[Record]], Iterable[HealthRecord]],
    ) -> None:
        selected = self._select_records_or_404(records, name)
        if selected is not None:
            self._send_items(check(selected))

    def _get(self) -> None:
        path = self.path.partition("?")[0]
        match path.split("/"):
            case ["", "healthz"]:
                with open_registry(self.registry_path):
                    pass
                self._send_json(HTTPStatus.OK, {"status": "ready"})
            case ["", "v1", "proxies"]:
                with open_registry(self.registry_path) as registry:
                    routes = registry.list_routes()
                self._send_items(routes)
            case ["", "v1", "personas"]:
                with open_registry(self.registry_path) as registry:
                    personas = registry.list_personas()
                self._send_items(personas)
            case ["", "v1", "sessions", *names] if len(names) <= 1:
                sessions = read_session_status(self.registry_path)
                selected = self._select_records_or_404(sessions, names[0] if names else None)
                if selected is not None:
                    self._send_items(selected)
            case ["", "v1", "runs"]:
                self._send_items(RunJournal(self.registry_path).list())
            case ["", "v1", "health", "proxies", *names] if len(names) <= 1:
                with open_registry(self.registry_path) as registry:
                    routes = registry.list_routes()
                self._send_health(routes, names[0] if names else None, check_proxies)
            case ["", "v1", "health", "personas", *names] if len(names) <= 1:
                with open_registry(self.registry_path) as registry:
                    personas = registry.list_personas()
                self._send_health(
                    personas,
                    names[0] if names else None,
                    lambda records: check_personas(records, self.persona_checker),
                )
            case _:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})

    def do_GET(self) -> None:
        if not self._accept_host():
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Expected a local Host header"})
            return
        try:
            self._get()
        except RegistryError:
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Registry unavailable"})
        except RunJournalError:
            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Run journal unavailable"})
        except PersonaCheckError:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Persona check failed"})

    do_HEAD = do_GET

    def do_POST(self) -> None:
        if not self._accept_host():
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Expected a local Host header"})
            return
        self._send_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": "The API is read-only"},
            allow="GET, HEAD",
        )

    do_PUT = do_POST
    do_PATCH = do_POST
    do_DELETE = do_POST
    do_OPTIONS = do_POST


def serve_api(
    path: Path,
    port: int,
    *,
    checker: PersonaChecker = synthetic_persona_check,
) -> None:
    """Serve registry snapshots on IPv4 loopback until interrupted."""
    if not 0 <= port <= 65535:
        raise ValueError("API port must be between 0 and 65535")
    with open_registry(path):
        pass

    class Handler(RegistryHandler):
        registry_path = path
        persona_checker = staticmethod(checker)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Listening at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
