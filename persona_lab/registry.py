"""Persist local proxy routes and their exclusive persona bindings."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from ipaddress import AddressValueError, IPv4Address
from pathlib import Path

APPLICATION_ID = 0x50455253  # PERS
SCHEMA_VERSION = 1
NAME_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
RESERVED_LOOPBACK_IPS = {"127.0.0.0", "127.0.0.1", "127.255.255.255"}


class RegistryError(ValueError):
    """The registry could not complete a command."""


@dataclass(frozen=True)
class RouteRecord:
    name: str
    source_ip: str


@dataclass(frozen=True)
class PersonaRecord:
    name: str
    route_name: str | None


def validate_name(name: str) -> None:
    if len(name) > 40 or NAME_PATTERN.fullmatch(name) is None:
        raise RegistryError(
            "Names must start with a lowercase letter and use up to 40 "
            "lowercase letters, digits, or single hyphens between words"
        )


def _validate_source_ip(source_ip: str) -> str:
    try:
        address = IPv4Address(source_ip)
    except AddressValueError as exc:
        raise RegistryError(f"Invalid IPv4 address: {source_ip}") from exc
    if not address.is_loopback or str(address) in RESERVED_LOOPBACK_IPS:
        raise RegistryError(f"Use an available loopback source address, such as 127.0.0.4: {address}")
    return str(address)


class Registry:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def list_routes(self) -> list[RouteRecord]:
        rows = self._connection.execute("SELECT name, source_ip FROM routes ORDER BY name")
        return [RouteRecord(*row) for row in rows]

    def add_route(self, name: str, source_ip: str) -> None:
        validate_name(name)
        source_ip = _validate_source_ip(source_ip)
        try:
            with self._connection:
                self._connection.execute(
                    "INSERT INTO routes (name, source_ip) VALUES (?, ?)", (name, source_ip)
                )
        except sqlite3.IntegrityError as exc:
            raise RegistryError(f"Route name {name!r} or IP {source_ip} is already registered") from exc

    def remove_route(self, name: str) -> None:
        try:
            with self._connection:
                result = self._connection.execute("DELETE FROM routes WHERE name = ?", (name,))
                if result.rowcount == 0:
                    raise RegistryError(f"Unknown route: {name}")
        except sqlite3.IntegrityError as exc:
            raise RegistryError(f"Route {name!r} is bound to a persona. Unbind it first.") from exc

    def list_personas(self) -> list[PersonaRecord]:
        rows = self._connection.execute("SELECT name, route_name FROM personas ORDER BY name")
        return [PersonaRecord(*row) for row in rows]

    def persona_routes(self) -> list[tuple[PersonaRecord, RouteRecord | None]]:
        rows = self._connection.execute(
            """SELECT personas.name, personas.route_name, routes.source_ip
               FROM personas LEFT JOIN routes ON personas.route_name = routes.name
               ORDER BY personas.name"""
        )
        return [
            (PersonaRecord(name, route), RouteRecord(route, ip) if ip is not None else None)
            for name, route, ip in rows
        ]

    def add_persona(self, name: str) -> None:
        validate_name(name)
        try:
            with self._connection:
                self._connection.execute("INSERT INTO personas (name) VALUES (?)", (name,))
        except sqlite3.IntegrityError as exc:
            raise RegistryError(f"Persona {name!r} is already registered") from exc

    def remove_persona(self, name: str) -> None:
        with self._connection:
            result = self._connection.execute("DELETE FROM personas WHERE name = ?", (name,))
            if result.rowcount == 0:
                raise RegistryError(f"Unknown persona: {name}")

    def bind(self, persona_name: str, route_name: str) -> None:
        self._assign_route(persona_name, route_name, replace=False)

    def rebind(self, persona_name: str, route_name: str) -> None:
        self._assign_route(persona_name, route_name, replace=True)

    def _assign_route(self, persona_name: str, route_name: str, *, replace: bool) -> None:
        with self._connection:
            # Lock writes before checking the binding, so a second CLI process
            # cannot claim the route between this read and the update.
            self._connection.execute("BEGIN IMMEDIATE")
            persona = self._connection.execute(
                "SELECT route_name FROM personas WHERE name = ?", (persona_name,)
            ).fetchone()
            if persona is None:
                raise RegistryError(f"Unknown persona: {persona_name}")
            current_route = persona[0]
            if current_route == route_name:
                return
            if current_route is not None and not replace:
                raise RegistryError(
                    f"Persona {persona_name!r} is already bound to {current_route!r}. Use rebind to move it."
                )
            if self._connection.execute(
                "SELECT 1 FROM routes WHERE name = ?", (route_name,)
            ).fetchone() is None:
                raise RegistryError(f"Unknown route: {route_name}")
            owner = self._connection.execute(
                "SELECT name FROM personas WHERE route_name = ?", (route_name,)
            ).fetchone()
            if owner is not None:
                raise RegistryError(f"Route {route_name!r} is already bound to {owner[0]!r}")
            self._connection.execute(
                "UPDATE personas SET route_name = ? WHERE name = ?", (route_name, persona_name)
            )

    def unbind(self, persona_name: str) -> None:
        with self._connection:
            result = self._connection.execute(
                "UPDATE personas SET route_name = NULL WHERE name = ?", (persona_name,)
            )
            if result.rowcount == 0:
                raise RegistryError(f"Unknown persona: {persona_name}")


def _check_schema(connection: sqlite3.Connection) -> None:
    application_id = connection.execute("PRAGMA application_id").fetchone()[0]
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if application_id != APPLICATION_ID or version != SCHEMA_VERSION:
        raise RegistryError("This file is not a supported persona lab registry")


def _initialize(connection: sqlite3.Connection) -> None:
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        application_id = connection.execute("PRAGMA application_id").fetchone()[0]
        if application_id != 0:
            _check_schema(connection)
            return

        schema_entry = connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone()
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if schema_entry is not None or version != 0:
            raise RegistryError("This file is not a supported persona lab registry")

        connection.execute(
            """CREATE TABLE routes (
                name TEXT PRIMARY KEY NOT NULL,
                source_ip TEXT NOT NULL UNIQUE
            )"""
        )
        connection.execute(
            """CREATE TABLE personas (
                name TEXT PRIMARY KEY NOT NULL,
                route_name TEXT UNIQUE REFERENCES routes(name) ON DELETE RESTRICT
            )"""
        )
        connection.executemany(
            "INSERT INTO routes (name, source_ip) VALUES (?, ?)",
            [("route-a", "127.0.0.2"), ("route-b", "127.0.0.3")],
        )
        connection.executemany(
            "INSERT INTO personas (name, route_name) VALUES (?, ?)",
            [("persona-a", "route-a"), ("persona-b", "route-b")],
        )
        connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


@contextmanager
def open_registry(path: Path, *, initialize: bool = False) -> Iterator[Registry]:
    """Open a registry for one CLI invocation and close it on every exit path."""
    path = path.expanduser().resolve()
    if not initialize and not path.is_file():
        raise RegistryError(f"Registry does not exist: {path}. Run init first.")
    mode = "rwc" if initialize else "rw"
    try:
        if initialize:
            path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            if initialize:
                _initialize(connection)
            else:
                _check_schema(connection)
            yield Registry(connection)
    except (OSError, sqlite3.Error) as exc:
        raise RegistryError(f"Registry {path}: {exc}") from exc
