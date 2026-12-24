"""Persist isolated Playwright storage state for the local fixture."""

import fcntl
import json
import math
import os
import re
import stat
import sys
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from .registry import RegistryError, validate_name

STATE_VERSION = 1
ORIGIN_PATTERN = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})")
COOKIE_KEYS = {"name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite"}


class StateError(ValueError):
    """Saved browser state could not be used."""


@dataclass(frozen=True)
class StateInfo:
    origin: str
    cookies: int
    origins: int


def _validate_origin(origin: object) -> str:
    if isinstance(origin, str):
        match = ORIGIN_PATTERN.fullmatch(origin)
        if match is not None and int(match.group(1)) <= 65535:
            return origin
    raise StateError("Session state requires a loopback fixture origin with an explicit port")


def _validate_storage(storage: object, origin: str) -> dict[str, Any]:
    if not isinstance(storage, dict) or set(storage) != {"cookies", "origins"}:
        raise StateError("Invalid browser storage state")
    cookies, origins = storage["cookies"], storage["origins"]
    if not isinstance(cookies, list) or not isinstance(origins, list):
        raise StateError("Invalid browser storage state")

    for cookie in cookies:
        if not isinstance(cookie, dict) or set(cookie) != COOKIE_KEYS:
            raise StateError("Invalid cookie in browser storage state")
        if cookie["domain"] != "127.0.0.1":
            raise StateError("Saved cookies must belong to the loopback fixture")
        if (
            not all(isinstance(cookie[key], str) for key in ("name", "value", "path"))
            or type(cookie["expires"]) not in (int, float)
            or abs(cookie["expires"]) > sys.float_info.max
            or not math.isfinite(cookie["expires"])
            or not isinstance(cookie["httpOnly"], bool)
            or not isinstance(cookie["secure"], bool)
            or cookie["sameSite"] not in ("Strict", "Lax", "None")
        ):
            raise StateError("Invalid cookie in browser storage state")

    for entry in origins:
        if not isinstance(entry, dict) or set(entry) != {"origin", "localStorage"}:
            raise StateError("Invalid origin in browser storage state")
        if entry["origin"] != origin:
            raise StateError("Saved localStorage must belong to the selected fixture origin")
        items = entry["localStorage"]
        if not isinstance(items, list) or any(
            not isinstance(item, dict)
            or set(item) != {"name", "value"}
            or not all(isinstance(item[key], str) for key in ("name", "value"))
            for item in items
        ):
            raise StateError("Invalid localStorage in browser storage state")
    return storage


class StateStore:
    """Read and atomically replace per-persona snapshots beside a registry."""

    def __init__(self, db_path: Path) -> None:
        registry = db_path.expanduser().resolve()
        self.directory = registry.with_name(f"{registry.name}.sessions")

    def _path(self, name: str, suffix: str) -> Path:
        try:
            validate_name(name)
        except RegistryError as exc:
            raise StateError(str(exc)) from exc
        self._check_directory()
        return self.directory / f"{name}.{suffix}"

    def _check_directory(self) -> None:
        try:
            if self.directory.is_symlink():
                raise StateError("The browser state directory must be a local directory")
        except OSError as exc:
            raise StateError("Could not inspect the browser state directory") from exc

    def _make_directory(self) -> None:
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)

    @contextmanager
    def locked(self, names: Iterable[str]) -> Iterator[None]:
        """Hold exclusive nonblocking leases for a run or state change."""
        paths = [(name, self._path(name, "lock")) for name in sorted(set(names))]
        with ExitStack() as locks:
            try:
                if paths:
                    self._make_directory()
                for name, path in paths:
                    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                    locks.callback(os.close, fd)
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        raise StateError(f"Invalid browser state lock for {name}")
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError as exc:
                        raise StateError(f"Browser state for {name} is already in use") from exc
            except OSError as exc:
                raise StateError("Could not acquire browser state locks") from exc
            yield

    def _read(self, name: str) -> tuple[str, dict[str, Any]] | None:
        path = self._path(name, "json")
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise StateError(f"Could not open browser state for {name}") from exc

        try:
            with os.fdopen(fd, encoding="utf-8") as file:
                if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                    raise StateError(f"Invalid browser state file for {name}")
                envelope = json.load(file)
        except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise StateError(f"Could not read browser state for {name}") from exc

        if (
            not isinstance(envelope, dict)
            or set(envelope) != {"version", "origin", "storage_state"}
            or type(envelope["version"]) is not int
            or envelope["version"] != STATE_VERSION
        ):
            raise StateError(f"Unsupported browser state format for {name}")
        origin = _validate_origin(envelope["origin"])
        return origin, _validate_storage(envelope["storage_state"], origin)

    def load(self, name: str, origin: str) -> dict[str, Any] | None:
        """Load a snapshot while the caller holds this persona's lock."""
        _validate_origin(origin)
        saved = self._read(name)
        if saved is None:
            return None
        saved_origin, storage = saved
        if saved_origin != origin:
            raise StateError(
                f"Saved browser state for {name} uses {saved_origin}. "
                "Use that fixture port or clear the state."
            )
        return storage

    def save(self, name: str, origin: str, storage_state: dict[str, Any]) -> None:
        """Replace a snapshot while the caller holds this persona's lock."""
        path = self._path(name, "json")
        _validate_origin(origin)
        _validate_storage(storage_state, origin)
        payload = {"version": STATE_VERSION, "origin": origin, "storage_state": storage_state}
        temporary_path: Path | None = None
        try:
            self._make_directory()
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.directory, delete=False) as file:
                temporary_path = Path(file.name)
                json.dump(payload, file, allow_nan=False)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_path, path)
        except OSError as exc:
            raise StateError(f"Could not save browser state for {name}") from exc
        finally:
            if temporary_path is not None:
                with suppress(OSError):
                    temporary_path.unlink(missing_ok=True)

    def saved_names(self) -> list[str]:
        """List snapshot names, including personas removed from the registry."""
        self._check_directory()
        names = []
        try:
            with os.scandir(self.directory) as entries:
                for entry in entries:
                    if not entry.name.endswith(".json") or not entry.is_file(follow_symlinks=False):
                        continue
                    name = entry.name.removesuffix(".json")
                    try:
                        validate_name(name)
                    except RegistryError:
                        continue
                    names.append(name)
        except FileNotFoundError:
            return []
        except OSError as exc:
            raise StateError("Could not list saved browser states") from exc
        return sorted(names)

    def info(self, name: str) -> StateInfo | None:
        """Return the origin and item counts without exposing storage values."""
        saved = self._read(name)
        if saved is None:
            return None
        origin, storage = saved
        return StateInfo(origin, len(storage["cookies"]), len(storage["origins"]))

    def clear(self, name: str) -> bool:
        """Remove a snapshot while the caller holds this persona's lock."""
        path = self._path(name, "json")
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise StateError(f"Could not clear browser state for {name}") from exc
        return True
