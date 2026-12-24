import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from persona_lab.profiles import (
    BrowserProfile,
    ProfileError,
    generate_profiles,
    load_profiles,
    serialize_profiles,
)


class BrowserProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "browser-profiles.json"

    def test_generation_produces_a_stable_versioned_catalog(self) -> None:
        profiles = generate_profiles(["persona-b", "persona-a"])
        catalog = serialize_profiles(profiles)
        default_options = {
            "viewport": {"width": 1280, "height": 800},
            "locale": "en-US",
            "timezone_id": "UTC",
            "color_scheme": "light",
        }

        self.assertEqual(
            json.loads(catalog),
            {"version": 1, "profiles": {"persona-a": default_options, "persona-b": default_options}},
        )
        self.assertTrue(catalog.endswith("\n"))
        self.assertEqual(catalog, serialize_profiles(generate_profiles(["persona-a", "persona-b"])))
        self.path.write_text(catalog, encoding="utf-8")
        self.assertEqual(load_profiles(self.path), profiles)

    def test_compact_preset_respects_explicit_qa_settings(self) -> None:
        profiles = generate_profiles(
            ["persona-a"],
            preset="compact",
            locale="fr-FR",
            timezone_id="Europe/Paris",
            color_scheme="dark",
        )
        self.assertEqual(profiles, {"persona-a": BrowserProfile(960, 720, "fr-FR", "Europe/Paris", "dark")})

    def test_generator_rejects_bad_names_and_unknown_preset(self) -> None:
        with self.assertRaisesRegex(ProfileError, "Duplicate profile name"):
            generate_profiles(["persona-a", "persona-a"])
        with self.assertRaisesRegex(ProfileError, "Invalid profile name"):
            generate_profiles(["Persona A"])
        with self.assertRaisesRegex(ProfileError, "Unknown browser profile preset"):
            generate_profiles(["persona-a"], preset="missing")

    def test_loading_allows_omitting_color_scheme(self) -> None:
        catalog = json.loads(serialize_profiles(generate_profiles(["persona-a"])))
        del catalog["profiles"]["persona-a"]["color_scheme"]
        self.path.write_text(json.dumps(catalog), encoding="utf-8")

        self.assertEqual(load_profiles(self.path), {"persona-a": BrowserProfile(1280, 800, "en-US", "UTC")})

    def test_loading_rejects_unsupported_or_repeated_fields(self) -> None:
        profiles = generate_profiles(["persona-a"])
        config = json.loads(serialize_profiles(profiles))
        config["profiles"]["persona-a"]["extra_option"] = True
        self.path.write_text(json.dumps(config), encoding="utf-8")
        with self.assertRaisesRegex(ProfileError, "Profile 'persona-a'"):
            load_profiles(self.path)

        self.path.write_text('{"version":1,"version":1,"profiles":{}}', encoding="utf-8")
        with self.assertRaisesRegex(ProfileError, "Duplicate JSON key"):
            load_profiles(self.path)

        self.path.write_text('{"version":true,"profiles":{}}', encoding="utf-8")
        with self.assertRaisesRegex(ProfileError, "Unsupported browser profile version"):
            load_profiles(self.path)

    def test_loading_rejects_invalid_setting_values(self) -> None:
        cases = (
            ({"viewport": {"width": True, "height": 800}}, "must be integers"),
            ({"viewport": {"width": 0, "height": 800}}, "must be positive"),
            ({"locale": "bad locale"}, "locale tag"),
            ({"timezone_id": "Missing/Zone"}, "Unknown IANA time zone"),
            ({"color_scheme": "invalid"}, "Color scheme"),
        )
        for options, message in cases:
            with self.subTest(options=options):
                catalog = json.loads(serialize_profiles(generate_profiles(["persona-a"])))
                catalog["profiles"]["persona-a"].update(options)
                self.path.write_text(json.dumps(catalog), encoding="utf-8")
                with self.assertRaisesRegex(ProfileError, message):
                    load_profiles(self.path)
