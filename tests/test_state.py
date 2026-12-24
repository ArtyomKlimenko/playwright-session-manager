"""Exercise local browser state persistence without real account material."""

import json
import stat
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from persona_lab.state import StateError, StateInfo, StateStore

ORIGIN = "http://127.0.0.1:8766"
STORAGE = {
    "cookies": [
        {
            "name": "fixture_cookie",
            "value": "synthetic-cookie-value",
            "domain": "127.0.0.1",
            "path": "/",
            "expires": -1,
            "httpOnly": False,
            "secure": False,
            "sameSite": "Lax",
        }
    ],
    "origins": [
        {
            "origin": ORIGIN,
            "localStorage": [{"name": "fixture_preference", "value": "synthetic-preference-value"}],
        }
    ],
}


class StateStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.db_path = directory / "registry.sqlite3"
        self.store = StateStore(self.db_path)

    def test_reads_do_not_create_state(self) -> None:
        self.assertIsNone(self.store.load("persona-a", ORIGIN))
        self.assertIsNone(self.store.info("persona-a"))
        self.assertEqual(self.store.saved_names(), [])
        self.assertFalse(self.store.directory.exists())

    def test_round_trip_and_private_permissions(self) -> None:
        with self.store.locked(["persona-a"]):
            self.store.save("persona-a", ORIGIN, STORAGE)

        reopened = StateStore(self.db_path)
        with reopened.locked(["persona-a"]):
            self.assertEqual(reopened.load("persona-a", ORIGIN), STORAGE)
            self.assertIsNone(reopened.load("persona-b", ORIGIN))
        self.assertEqual(reopened.info("persona-a"), StateInfo(ORIGIN, 1, 1))

        self.assertEqual(stat.S_IMODE(reopened.directory.stat().st_mode), 0o700)
        for path in reopened.directory.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_saved_origin_must_match_exactly(self) -> None:
        with self.store.locked(["persona-a"]):
            self.store.save("persona-a", ORIGIN, STORAGE)
            with self.assertRaisesRegex(StateError, "Use that fixture port"):
                self.store.load("persona-a", "http://127.0.0.1:8767")
            with self.assertRaisesRegex(StateError, "requires a loopback fixture origin"):
                self.store.load("persona-a", "http://example.test:8766")
        self.assertEqual(self.store.info("persona-a"), StateInfo(ORIGIN, 1, 1))

    def test_rejects_nonfixture_cookie_and_local_storage(self) -> None:
        foreign_cookie = deepcopy(STORAGE)
        foreign_cookie["cookies"][0]["domain"] = "example.test"
        foreign_origin = deepcopy(STORAGE)
        foreign_origin["origins"][0]["origin"] = "http://127.0.0.1:8767"

        with self.store.locked(["persona-a"]):
            self.store.save("persona-a", ORIGIN, STORAGE)
            for invalid in (foreign_cookie, foreign_origin, {"cookies": []}):
                with self.assertRaises(StateError) as error:
                    self.store.save("persona-a", ORIGIN, invalid)
                self.assertNotIn("synthetic-cookie-value", str(error.exception))
            self.assertEqual(self.store.load("persona-a", ORIGIN), STORAGE)

    def test_info_rejects_malformed_file_without_exposing_values(self) -> None:
        with self.store.locked(["persona-a"]):
            self.store.save("persona-a", ORIGIN, STORAGE)
            path = self.store.directory / "persona-a.json"
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["storage_state"]["cookies"][0]["expires"] = 10**400
            path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(StateError, "Invalid cookie") as error:
            self.store.info("persona-a")
        self.assertNotIn("synthetic-cookie-value", str(error.exception))

    def test_conflicting_lock_releases_earlier_acquisitions(self) -> None:
        second = StateStore(self.db_path)
        with self.store.locked(["persona-b"]):
            with self.assertRaisesRegex(StateError, "persona-b is already in use"):
                with second.locked(["persona-b", "persona-a"]):
                    self.fail("expected locked state to fail")
            with self.store.locked(["persona-a"]):
                pass
        with second.locked(["persona-b", "persona-a"]):
            pass

    def test_failed_replace_preserves_preceding_snapshot(self) -> None:
        updated = deepcopy(STORAGE)
        updated["cookies"][0]["value"] = "updated-synthetic-cookie-value"
        with self.store.locked(["persona-a"]):
            self.store.save("persona-a", ORIGIN, STORAGE)
            with patch("persona_lab.state.os.replace", side_effect=OSError):
                with self.assertRaisesRegex(StateError, "Could not save browser state"):
                    self.store.save("persona-a", ORIGIN, updated)
            self.assertEqual(self.store.load("persona-a", ORIGIN), STORAGE)
            self.assertEqual(
                sorted(path.name for path in self.store.directory.iterdir()),
                ["persona-a.json", "persona-a.lock"],
            )

    def test_listing_ignores_nonstate_files_and_clear_retains_the_lock(self) -> None:
        with self.store.locked(["zeta", "alpha"]):
            self.store.save("zeta", ORIGIN, STORAGE)
            self.store.save("alpha", ORIGIN, STORAGE)
            (self.store.directory / "UPPER.json").touch()
            (self.store.directory / "temporary").touch()
            (self.store.directory / "some-dir.json").mkdir()
            (self.store.directory / "alias.json").symlink_to(self.store.directory / "alpha.json")
            self.assertEqual(self.store.saved_names(), ["alpha", "zeta"])
            self.assertTrue(self.store.clear("alpha"))
            self.assertFalse(self.store.clear("alpha"))
            self.assertTrue((self.store.directory / "alpha.lock").exists())
            self.assertEqual(self.store.saved_names(), ["zeta"])
