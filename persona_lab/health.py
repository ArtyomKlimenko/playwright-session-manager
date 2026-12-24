"""Check local proxy routes and demonstrate a replaceable persona status check."""

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Literal

from .lab import open_lab
from .probes import ProbeError, probe_route
from .registry import PersonaRecord, RouteRecord

ProxyStatus = Literal["ready", "unavailable"]
PersonaStatus = Literal["ready", "unavailable", "unknown"]
PersonaChecker = Callable[[PersonaRecord], PersonaStatus]

SYNTHETIC_PERSONA_STATUSES: dict[str, PersonaStatus] = {
    "persona-a": "ready",
    "persona-b": "unavailable",
}


class PersonaCheckError(RuntimeError):
    """The configured checker failed to produce a valid health status."""


@dataclass(frozen=True)
class ProxyHealth:
    name: str
    expected_peer_ip: str
    observed_peer_ip: str | None
    status: ProxyStatus
    detail: str | None


@dataclass(frozen=True)
class PersonaHealth:
    name: str
    route_name: str | None
    status: PersonaStatus


def _check_proxy(route: RouteRecord) -> ProxyHealth:
    try:
        with open_lab([(route.name, route.source_ip)]) as lab:
            _, proxy_url, expected = lab.routes[0]
            observed = probe_route(lab.origin, proxy_url, expected)
    except (OSError, ValueError) as error:
        observed = error.observed_peer_ip if isinstance(error, ProbeError) else None
        return ProxyHealth(route.name, route.source_ip, observed, "unavailable", str(error))

    return ProxyHealth(route.name, route.source_ip, observed, "ready", None)


def check_proxies(routes: Iterable[RouteRecord]) -> list[ProxyHealth]:
    """Probe each route independently and retain the input order."""
    with ThreadPoolExecutor(max_workers=4) as executor:
        return list(executor.map(_check_proxy, routes))


def synthetic_persona_check(persona: PersonaRecord) -> PersonaStatus:
    """Return seeded test statuses without contacting an account provider."""
    return SYNTHETIC_PERSONA_STATUSES.get(persona.name, "unknown")


def check_personas(
    personas: Iterable[PersonaRecord],
    checker: PersonaChecker = synthetic_persona_check,
) -> list[PersonaHealth]:
    """Attach a checker result to each persona's registry record."""
    results = []
    for persona in personas:
        try:
            status = checker(persona)
        except Exception as exc:
            raise PersonaCheckError(f"Persona checker failed for {persona.name}") from exc
        if status not in ("ready", "unavailable", "unknown"):
            raise PersonaCheckError(f"Persona checker returned an invalid status for {persona.name}")
        results.append(PersonaHealth(persona.name, persona.route_name, status))
    return results
