"""Bind a test persona to a fresh browser context and a fixed lab route."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from .lab import open_lab
from .profiles import BrowserProfile, ProfileError
from .registry import PersonaRecord, RouteRecord


@dataclass(frozen=True)
class Route:
    label: str
    proxy_url: str
    expected_peer_ip: str


@dataclass(frozen=True)
class Persona:
    label: str
    route: Route


SessionWorkflow = Callable[[Persona, Page], None]


@contextmanager
def open_session(
    browser: Browser, persona: Persona, *, profile: BrowserProfile | None = None
) -> Iterator[BrowserContext]:
    profile_options = profile.context_options() if profile is not None else {}
    context = browser.new_context(
        proxy={
            "server": persona.route.proxy_url,
            # Chromium ordinarily goes directly to loopback addresses.
            "bypass": "<-loopback>",
        },
        **profile_options,
    )
    try:
        yield context
    finally:
        context.close()


def load_fixture(page: Page, destination: str | None = None) -> None:
    response = page.reload() if destination is None else page.goto(destination)
    if response is None or not response.ok:
        status = response.status if response is not None else "no response"
        raise RuntimeError(f"Could not load the lab page ({status})")


def check_browser_route(persona: Persona, page: Page) -> str:
    observed_ip = page.evaluate(
        """async () => {
            const response = await fetch('/whoami');
            if (!response.ok) throw new Error(`Route check returned ${response.status}`);
            return (await response.json()).peer_ip;
        }"""
    )
    if observed_ip != persona.route.expected_peer_ip:
        raise RuntimeError(
            f"{persona.label}: expected peer {persona.route.expected_peer_ip}, "
            f"observed {observed_ip}"
        )
    return observed_ip


def run_sessions(
    assignments: Sequence[tuple[PersonaRecord, RouteRecord]],
    *,
    channel: str | None,
    headed: bool,
    workflow: SessionWorkflow | None = None,
    profiles: Mapping[str, BrowserProfile] | None = None,
) -> None:
    if profiles is not None:
        missing = [persona.name for persona, _ in assignments if persona.name not in profiles]
        if missing:
            raise ProfileError(f"Browser profile catalog is missing: {', '.join(missing)}")
    route_specs = [(route.name, route.source_ip) for _, route in assignments]
    with open_lab(route_specs) as lab, sync_playwright() as playwright, ExitStack() as cleanup:
        browser = playwright.chromium.launch(channel=channel, headless=not headed)
        cleanup.callback(browser.close)
        routes = {entry[0]: Route(*entry) for entry in lab.routes}
        verified_sessions: list[tuple[Persona, Page]] = []
        for persona_record, route_record in assignments:
            persona = Persona(persona_record.name, routes[route_record.name])
            browser_profile = profiles[persona.label] if profiles is not None else None
            context = cleanup.enter_context(open_session(browser, persona, profile=browser_profile))
            page = context.new_page()
            load_fixture(page, f"{lab.origin}/")
            ip = check_browser_route(persona, page)
            page.evaluate(
                """name => {
                    document.title = `Browser Session Lab · ${name}`;
                    document.querySelector('h1').textContent = document.title;
                    localStorage.setItem('lab_persona', name);
                }""",
                persona.label,
            )
            print(f"{persona.label}  {persona.route.label}  peer={ip}", flush=True)
            verified_sessions.append((persona, page))

        if workflow is not None:
            for persona, page in verified_sessions:
                try:
                    workflow(persona, page)
                except Exception as exc:
                    raise RuntimeError(f"Browser workflow failed for {persona.label}") from exc
                print(f"{persona.label}  workflow=passed", flush=True)

        if headed:
            try:
                input("Press Enter to close the browser sessions. ")
            except EOFError:
                pass
