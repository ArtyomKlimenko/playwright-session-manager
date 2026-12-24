"""Evaluate access to a sample dashboard using local fixture data."""

import json
from dataclasses import dataclass
from pathlib import Path

from persona_lab.health import PersonaStatus
from persona_lab.registry import PersonaRecord

FIXTURE_PATH = Path(__file__).with_name("profiles.example.json")


@dataclass(frozen=True)
class DashboardProfile:
    role: str
    active: bool
    permissions: tuple[str, ...]

    @property
    def can_read_dashboard(self) -> bool:
        return self.active and "dashboard:read" in self.permissions


def load_profile(name: str) -> DashboardProfile | None:
    profiles = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    if not isinstance(profiles, dict):
        raise ValueError("Dashboard profile fixture must be a JSON object")
    if name not in profiles:
        return None

    profile = profiles[name]
    if not isinstance(profile, dict):
        raise ValueError(f"Dashboard profile must be an object: {name}")
    role = profile.get("role")
    active = profile.get("active")
    permissions = profile.get("permissions")
    if not (
        isinstance(role, str)
        and isinstance(active, bool)
        and isinstance(permissions, list)
        and all(isinstance(permission, str) for permission in permissions)
    ):
        raise ValueError(f"Invalid dashboard profile fields: {name}")
    return DashboardProfile(role, active, tuple(permissions))


def check(persona: PersonaRecord) -> PersonaStatus:
    profile = load_profile(persona.name)
    if profile is None:
        return "unknown"
    return "ready" if profile.can_read_dashboard else "unavailable"
