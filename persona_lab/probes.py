"""Verify what the local fixture sees through a configured proxy route."""

import json
from contextlib import closing
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
from urllib.parse import urlsplit

from .lab import LOOPBACK, TIMEOUT_SECONDS, validate_source_ip

MAX_BODY_BYTES = 1024


class ProbeError(ValueError):
    """A route could not reach the fixture or used the wrong source address."""

    def __init__(self, message: str, *, observed_peer_ip: str | None = None) -> None:
        super().__init__(message)
        self.observed_peer_ip = observed_peer_ip


def _local_http_port(url: str) -> int:
    try:
        port = urlsplit(url).port
    except ValueError as error:
        raise ProbeError("Invalid local HTTP URL") from error
    if not port or url != f"http://{LOOPBACK}:{port}":
        raise ProbeError(f"Use a local HTTP URL of the form http://{LOOPBACK}:PORT")
    return port


def probe_route(origin: str, proxy_url: str, expected_peer_ip: str) -> str:
    """Check a single route using the fixture's observed TCP peer address."""
    _local_http_port(origin)
    proxy_port = _local_http_port(proxy_url)
    try:
        expected = validate_source_ip(expected_peer_ip)
    except ValueError as error:
        raise ProbeError("Invalid expected loopback source IP") from error

    with closing(HTTPConnection(LOOPBACK, proxy_port, timeout=TIMEOUT_SECONDS)) as connection:
        try:
            connection.request("GET", f"{origin}/whoami")
            response = connection.getresponse()
            if response.status != HTTPStatus.OK:
                raise ProbeError(f"Fixture probe returned HTTP {response.status}")
            if response.headers.get_content_type() != "application/json":
                raise ProbeError("Fixture probe did not return JSON")
            body = response.read(MAX_BODY_BYTES + 1)
        except (OSError, HTTPException) as error:
            raise ProbeError(
                f"Could not reach the local fixture through its proxy: {error}"
            ) from error

    if len(body) > MAX_BODY_BYTES:
        raise ProbeError("Fixture probe response exceeded the size limit")
    try:
        payload = json.loads(body)
        observed = payload.get("peer_ip") if isinstance(payload, dict) else None
        if not isinstance(observed, str):
            raise ValueError("Missing peer_ip string")
        actual = str(IPv4Address(observed))
    except ValueError as error:
        raise ProbeError("Fixture probe did not return a valid IPv4 peer_ip") from error

    if actual != expected:
        raise ProbeError(
            f"Expected peer {expected}, observed {actual}",
            observed_peer_ip=actual,
        )
    return actual
