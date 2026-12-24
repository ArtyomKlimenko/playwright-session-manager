import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from persona_lab.registry import open_registry
from persona_lab.runs import RunJournal, RunJournalError, RunRecord

STARTED_AT = "2026-01-01T10:00:00+00:00"


class RunJournalTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.registry_path = Path(directory) / "registry.sqlite3"

    def test_empty_history_does_not_create_storage(self) -> None:
        journal = RunJournal(self.registry_path)
        self.assertEqual(journal.list(), [])
        self.assertFalse(journal.path.parent.exists())

    def test_history_is_limited_and_keeps_registry_compatible(self) -> None:
        with open_registry(self.registry_path, initialize=True):
            pass
        journal = RunJournal(self.registry_path)
        journal.append(started_at=STARTED_AT, duration_seconds=1.5, outcome="completed", personas=("persona-a",))
        journal.append(started_at=STARTED_AT, duration_seconds=0.5, outcome="failed", personas=("persona-b",))

        fresh = RunJournal(self.registry_path)
        self.assertEqual(fresh.list(1), [RunRecord(2, STARTED_AT, 0.5, "failed", ("persona-b",))])
        self.assertEqual([entry.outcome for entry in fresh.list()], ["failed", "completed"])
        with open_registry(self.registry_path) as registry:
            self.assertEqual([record.name for record in registry.list_personas()], ["persona-a", "persona-b"])
        with self.assertRaises(RunJournalError):
            fresh.list(0)

    def test_edited_journal_cannot_return_non_metadata(self) -> None:
        journal = RunJournal(self.registry_path)
        journal.append(started_at=STARTED_AT, duration_seconds=0, outcome="interrupted", personas=("persona-a",))
        with closing(sqlite3.connect(journal.path)) as db, db:
            db.execute("UPDATE runs SET personas = ?", ('["synthetic snapshot payload"]',))
        with self.assertRaisesRegex(RunJournalError, "Invalid persona name"):
            journal.list()
