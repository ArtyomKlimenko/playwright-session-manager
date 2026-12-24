"""Generate and validate named browser settings for repeatable QA runs."""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .registry import RegistryError, validate_name

PROFILE_PRESETS = {"desktop": (1280, 800), "compact": (960, 720)}
COLOR_SCHEMES = ("light", "dark", "no-preference")
LOCALE_TAG = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*")
SCHEMA_VERSION = 1
ColorScheme = Literal["light", "dark", "no-preference"]


class ProfileError(ValueError):
    """The browser profile or its configuration could not be used."""


class ViewportOptions(TypedDict):
    width: int
    height: int


class BrowserContextOptions(TypedDict):
    viewport: ViewportOptions
    locale: str
    timezone_id: str
    color_scheme: ColorScheme


@dataclass(frozen=True)
class BrowserProfile:
    width: int
    height: int
    locale: str
    timezone_id: str
    color_scheme: ColorScheme = "light"

    def __post_init__(self) -> None:
        if type(self.width) is not int or type(self.height) is not int:
            raise ProfileError("Viewport width and height must be integers")
        if self.width <= 0 or self.height <= 0:
            raise ProfileError("Viewport width and height must be positive")
        if not isinstance(self.locale, str) or LOCALE_TAG.fullmatch(self.locale) is None:
            raise ProfileError("Use a locale tag such as en-US or fr-FR")
        if not isinstance(self.timezone_id, str) or not self.timezone_id:
            raise ProfileError("Use an IANA time zone such as UTC or Europe/Paris")
        if self.timezone_id != "UTC":
            try:
                ZoneInfo(self.timezone_id)
            except (ValueError, ZoneInfoNotFoundError) as exc:
                raise ProfileError(f"Unknown IANA time zone: {self.timezone_id!r}") from exc
        if self.color_scheme not in COLOR_SCHEMES:
            raise ProfileError("Color scheme must be light, dark or no-preference")

    def context_options(self) -> BrowserContextOptions:
        """Return the settings to apply when opening a fresh browser context."""
        return {
            "viewport": {"width": self.width, "height": self.height},
            "locale": self.locale,
            "timezone_id": self.timezone_id,
            "color_scheme": self.color_scheme,
        }


def _validate_profile_name(name: str) -> None:
    if not isinstance(name, str):
        raise ProfileError("Profile names must be strings")
    try:
        validate_name(name)
    except RegistryError as exc:
        raise ProfileError(f"Invalid profile name {name!r}: {exc}") from exc


def generate_profiles(
    names: Iterable[str],
    *,
    preset: str = "desktop",
    locale: str = "en-US",
    timezone_id: str = "UTC",
    color_scheme: ColorScheme = "light",
) -> dict[str, BrowserProfile]:
    """Create the selected QA settings under each supplied persona name."""
    try:
        width, height = PROFILE_PRESETS[preset]
    except KeyError as exc:
        raise ProfileError(f"Unknown browser profile preset: {preset!r}") from exc

    profile = BrowserProfile(width, height, locale, timezone_id, color_scheme)
    profiles = {}
    for name in names:
        _validate_profile_name(name)
        if name in profiles:
            raise ProfileError(f"Duplicate profile name: {name!r}")
        profiles[name] = profile
    return profiles


def serialize_profiles(profiles: Mapping[str, BrowserProfile]) -> str:
    """Render profiles as a versioned JSON configuration."""
    settings = {name: profiles[name].context_options() for name in sorted(profiles)}
    return json.dumps({"version": SCHEMA_VERSION, "profiles": settings}, indent=2) + "\n"


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProfileError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def load_profiles(path: Path) -> dict[str, BrowserProfile]:
    """Read and validate a browser profile catalog from JSON."""
    try:
        raw = path.expanduser().read_text(encoding="utf-8")
        data = json.loads(raw, object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProfileError(f"Could not read browser profiles from {path}: {exc}") from exc

    if not isinstance(data, dict) or data.keys() != {"version", "profiles"}:
        raise ProfileError("The profile catalog must contain version and profiles")
    if type(data["version"]) is not int or data["version"] != SCHEMA_VERSION:
        raise ProfileError(f"Unsupported browser profile version: {data['version']!r}")
    if not isinstance(data["profiles"], dict):
        raise ProfileError("The profiles field must be an object keyed by persona name")

    profiles = {}
    required = {"viewport", "locale", "timezone_id"}
    for name, options in data["profiles"].items():
        _validate_profile_name(name)
        if not isinstance(options, dict) or options.keys() - {"color_scheme"} != required:
            raise ProfileError(
                f"Profile {name!r} must contain viewport, locale and timezone_id, "
                "with optional color_scheme"
            )
        viewport = options["viewport"]
        if not isinstance(viewport, dict) or viewport.keys() != {"width", "height"}:
            raise ProfileError(f"Profile {name!r} viewport must contain width and height")
        try:
            profiles[name] = BrowserProfile(
                width=viewport["width"],
                height=viewport["height"],
                locale=options["locale"],
                timezone_id=options["timezone_id"],
                color_scheme=options.get("color_scheme", "light"),
            )
        except ProfileError as exc:
            raise ProfileError(f"Profile {name!r}: {exc}") from exc
    return profiles
