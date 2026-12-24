"""Keep completion metadata for persistent local session runs."""

import json
import math
import os
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from .registry import RegistryError, validate_name
from .state import StateStore

RunOutcome = Literal["completed", "failed", "interrupted"]
OUTCOMES = ("completed", "failed", "interrupted")


class RunJournalError(ValueError):
    """The local run journal could not be used."""


@dataclass(frozen=True)
class RunRecord:
    id: int
    started_at: str
    duration_seconds: float
    outcome: RunOutcome
    personas: tuple[str, ...]


def _validate_metadata(
    started_at: str, duration_seconds: float, outcome: str, personas: tuple[str, ...]
) -> None:
    try:
        if datetime.fromisoformat(started_at).utcoffset() is None:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise RunJournalError("Run start must be an ISO timestamp with a time zone") from exc
    try:
        valid_duration = (
            type(duration_seconds) in (int, float)
            and math.isfinite(duration_seconds)
            and duration_seconds >= 0
        )
    except OverflowError:
        valid_duration = False
    if not valid_duration:
        raise RunJournalError("Run duration must be finite and nonnegative")
    if outcome not in OUTCOMES:
        raise RunJournalError("Invalid run outcome")
    if not isinstance(personas, tuple):
        raise RunJournalError("Invalid personas in run metadata")
    try:
        for name in personas:
            validate_name(name)
    except (RegistryError, TypeError) as exc:
        raise RunJournalError("Invalid persona name in run metadata") from exc


class RunJournal:
    def __init__(self, db_path: Path) -> None:
        self.path = StateStore(db_path).directory / "runs.sqlite3"

    def _exists(self) -> bool:
        if self.path.parent.is_symlink():
            raise RunJournalError("The run journal directory must be local")
        try:
            mode = self.path.lstat().st_mode
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(mode):
            raise RunJournalError("The run journal must be a regular file")
        return True

    def append(
        self,
        *,
        started_at: str,
        duration_seconds: float,
        outcome: RunOutcome,
        personas: tuple[str, ...],
    ) -> None:
        _validate_metadata(started_at, duration_seconds, outcome, personas)

        try:
            if not self._exists():
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                try:
                    fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                except FileExistsError:
                    self._exists()
                else:
                    os.close(fd)
            with closing(sqlite3.connect(f"{self.path.as_uri()}?mode=rw", uri=True)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    """CREATE TABLE IF NOT EXISTS runs (
                        id INTEGER PRIMARY KEY,
                        started_at TEXT NOT NULL,
                        duration_seconds REAL NOT NULL,
                        outcome TEXT NOT NULL,
                        personas TEXT NOT NULL
                    )"""
                )
                db.execute(
                    """INSERT INTO runs (started_at, duration_seconds, outcome, personas)
                       VALUES (?, ?, ?, ?)""",
                    (started_at, duration_seconds, outcome, json.dumps(personas)),
                )
        except (OSError, sqlite3.Error) as exc:
            raise RunJournalError("Could not append to the run journal") from exc

    def list(self, limit: int = 20) -> list[RunRecord]:
        """Return the most recently recorded runs first."""
        if type(limit) is not int or limit <= 0:
            raise RunJournalError("Run history limit must be a positive integer")
        try:
            if not self._exists():
                return []
            with closing(sqlite3.connect(f"{self.path.as_uri()}?mode=ro", uri=True)) as db:
                # Another process can read the file before its initial transaction commits.
                if db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'runs' AND type = 'table'").fetchone() is None:
                    return []
                records = db.execute(
                    """SELECT id, started_at, duration_seconds, outcome, personas
                       FROM runs ORDER BY id DESC LIMIT ?""",
                    (limit,),
                )
                results = []
                for run_id, started_at, duration, outcome, encoded_personas in records:
                    names = json.loads(encoded_personas)
                    if not isinstance(names, list):
                        raise RunJournalError("Invalid personas in run journal")
                    personas = tuple(names)
                    _validate_metadata(started_at, duration, outcome, personas)
                    results.append(RunRecord(run_id, started_at, duration, outcome, personas))
                return results
        except (OSError, sqlite3.Error, OverflowError, TypeError, json.JSONDecodeError) as exc:
            raise RunJournalError("Could not read the run journal") from exc
