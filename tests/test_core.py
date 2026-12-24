import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from persona_lab.callbacks import load_callback
from persona_lab.health import (
    PersonaCheckError,
    PersonaChecker,
    PersonaHealth,
    check_personas,
    check_proxies,
)
from persona_lab.lab import open_lab
from persona_lab.probes import ProbeError, probe_route
from persona_lab.registry import PersonaRecord, RegistryError, RouteRecord, open_registry


class RegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "lab.sqlite3"

    def test_reinitializing_does_not_restore_removed_examples(self) -> None:
        with open_registry(self.path, initialize=True) as registry:
            registry.remove_persona("persona-a")
            registry.remove_route("route-a")
            registry.add_route("custom-route", "127.0.0.4")

        with open_registry(self.path, initialize=True) as registry:
            self.assertEqual(registry.list_personas(), [PersonaRecord("persona-b", "route-b")])
            self.assertEqual(
                registry.list_routes(),
                [RouteRecord("custom-route", "127.0.0.4"), RouteRecord("route-b", "127.0.0.3")],
            )

    def test_bindings_are_exclusive_and_persist_across_connections(self) -> None:
        with open_registry(self.path, initialize=True) as registry:
            registry.add_persona("extra")
            registry.add_route("free-route", "127.0.0.4")
            with open_registry(self.path) as second:
                with self.assertRaises(RegistryError):
                    second.bind("extra", "route-a")
                with self.assertRaises(RegistryError):
                    second.bind("persona-a", "free-route")
                with self.assertRaises(RegistryError):
                    second.remove_route("route-a")
                with self.assertRaises(RegistryError):
                    second.add_route("duplicate-ip", "127.0.0.4")

                registry.unbind("persona-a")
                second.bind("extra", "route-a")

        with open_registry(self.path) as fresh:
            self.assertEqual(
                fresh.list_personas(),
                [
                    PersonaRecord("extra", "route-a"),
                    PersonaRecord("persona-a", None),
                    PersonaRecord("persona-b", "route-b"),
                ],
            )

    def test_rebind_retains_the_original_route_until_the_new_route_is_available(self) -> None:
        with open_registry(self.path, initialize=True) as registry:
            with self.assertRaises(RegistryError):
                registry.rebind("persona-a", "route-b")
            with self.assertRaises(RegistryError):
                registry.rebind("persona-a", "missing")
            self.assertEqual(registry.list_personas()[0], PersonaRecord("persona-a", "route-a"))

            registry.add_route("route-c", "127.0.0.4")
            registry.rebind("persona-a", "route-c")
            registry.bind("persona-a", "route-c")
            registry.add_persona("extra")
            registry.bind("extra", "route-a")
            self.assertEqual(registry.list_personas()[1], PersonaRecord("persona-a", "route-c"))


class RouteTests(unittest.TestCase):
    def test_proxy_reports_peer_and_only_forwards_to_its_own_fixture(self) -> None:
        with open_lab([("custom", "127.0.0.4")]) as lab:
            _, proxy_url, expected = lab.routes[0]
            self.assertEqual(probe_route(lab.origin, proxy_url, expected), "127.0.0.4")

            with self.assertRaises(ProbeError) as mismatch:
                probe_route(lab.origin, proxy_url, "127.0.0.5")
            self.assertEqual(mismatch.exception.observed_peer_ip, "127.0.0.4")

            with open_lab([]) as other_lab, self.assertRaises(ProbeError):
                probe_route(other_lab.origin, proxy_url, expected)

    def test_health_returns_one_result_per_route_even_on_failure(self) -> None:
        routes = [
            RouteRecord("first", "127.0.0.4"),
            RouteRecord("reserved", "127.0.0.1"),
            RouteRecord("second", "127.0.0.5"),
        ]
        results = check_proxies(routes)

        self.assertEqual(
            [(result.name, result.status, result.observed_peer_ip) for result in results],
            [
                ("first", "ready", "127.0.0.4"),
                ("reserved", "unavailable", None),
                ("second", "ready", "127.0.0.5"),
            ],
        )
        self.assertTrue(results[1].detail)


class PersonaHealthTests(unittest.TestCase):
    def test_sample_statuses_and_custom_checker(self) -> None:
        personas = [
            PersonaRecord("persona-a", None),
            PersonaRecord("persona-b", "route-b"),
            PersonaRecord("custom", "route-a"),
        ]
        self.assertEqual(
            check_personas(personas),
            [
                PersonaHealth("persona-a", None, "ready"),
                PersonaHealth("persona-b", "route-b", "unavailable"),
                PersonaHealth("custom", "route-a", "unknown"),
            ],
        )
        self.assertEqual(
            check_personas(personas[:1], checker=lambda _: "unknown"),
            [PersonaHealth("persona-a", None, "unknown")],
        )

    def test_application_checker_has_its_own_policy(self) -> None:
        checker = cast(PersonaChecker, load_callback("examples.owned_dashboard.checker:check"))
        personas = [
            PersonaRecord("persona-a", "route-a"),
            PersonaRecord("persona-b", "route-b"),
            PersonaRecord("persona-suspended", None),
            PersonaRecord("missing", None),
        ]
        self.assertEqual(
            [result.status for result in check_personas(personas, checker)],
            ["unavailable", "ready", "unavailable", "unknown"],
        )

    def test_invalid_callback_and_status_fail_explicitly(self) -> None:
        with self.assertRaisesRegex(ValueError, "package.module:function"):
            load_callback("examples/owned_dashboard/checker.py")
        with self.assertRaisesRegex(ValueError, "synchronous callable"):
            load_callback("examples.owned_dashboard.checker:FIXTURE_PATH")

        invalid_checker = cast(PersonaChecker, lambda _: "unexpected")
        with self.assertRaisesRegex(PersonaCheckError, "invalid status"):
            check_personas([PersonaRecord("persona-a", None)], invalid_checker)
