"""Read session inventory without exposing browser storage values."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .registry import open_registry
from .state import StateError, StateInfo, StateStore

StateStatus = Literal["fresh", "saved", "invalid"]


@dataclass(frozen=True)
class SessionStatus:
    name: str
    route_name: str | None
    source_ip: str | None
    state: StateStatus
    snapshot: StateInfo | None


def read_session_status(path: Path) -> list[SessionStatus]:
    with open_registry(path) as registry:
        assignments = registry.persona_routes()

    store = StateStore(path)
    results = []
    for persona, route in assignments:
        try:
            snapshot = store.info(persona.name)
        except StateError:
            snapshot = None
            state: StateStatus = "invalid"
        else:
            state = "saved" if snapshot is not None else "fresh"
        results.append(
            SessionStatus(
                persona.name,
                persona.route_name,
                route.source_ip if route is not None else None,
                state,
                snapshot,
            )
        )
    return results
