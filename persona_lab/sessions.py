"""Bind a test persona to a fresh browser context and a fixed lab route."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from playwright.sync_api import Browser, BrowserContext


@dataclass(frozen=True)
class Route:
    label: str
    proxy_url: str
    expected_peer_ip: str


@dataclass(frozen=True)
class Persona:
    label: str
    route: Route


@contextmanager
def open_session(browser: Browser, persona: Persona) -> Iterator[BrowserContext]:
    context = browser.new_context(
        proxy={
            "server": persona.route.proxy_url,
            # Chromium ordinarily goes directly to loopback addresses.
            "bypass": "<-loopback>",
        }
    )
    try:
        yield context
    finally:
        context.close()
