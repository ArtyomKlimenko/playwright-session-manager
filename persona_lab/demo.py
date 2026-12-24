"""Run the browser checks against the local fixture."""

from contextlib import ExitStack

from playwright.sync_api import Page, sync_playwright

from .lab import open_lab
from .sessions import Persona, Route, check_browser_route, load_fixture, open_session


def read_state(page: Page) -> dict[str, str | None]:
    return page.evaluate(
        """() => {
            const prefix = 'lab_color=';
            const cookie = document.cookie.split('; ')
                .find(entry => entry.startsWith(prefix));
            return {
                cookie: cookie?.slice(prefix.length) ?? null,
                localStorage: localStorage.getItem('lab_color'),
            };
        }"""
    )


def run_demo(channel: str | None = None) -> None:
    with open_lab() as lab, sync_playwright() as playwright, ExitStack() as cleanup:
        browser = playwright.chromium.launch(channel=channel)
        cleanup.callback(browser.close)
        route_a, route_b = (Route(*entry) for entry in lab.routes)
        persona_a = Persona("persona-a", route_a)
        persona_b = Persona("persona-b", route_b)
        scenarios = ((persona_a, "teal"), (persona_b, "amber"))
        if route_a.expected_peer_ip == route_b.expected_peer_ip:
            raise RuntimeError("The lab requires distinct peer IPs")

        with ExitStack() as sessions:
            pages = []
            for persona, color in scenarios:
                context = sessions.enter_context(open_session(browser, persona))
                page = context.new_page()
                load_fixture(page, f"{lab.origin}/")
                page.evaluate(
                    """color => {
                        document.cookie = `lab_color=${color}; Path=/; SameSite=Lax`;
                        localStorage.setItem('lab_color', color);
                    }""",
                    color,
                )
                pages.append((persona, color, page))

            # Read both pages after both writes, so shared storage would fail the check.
            for persona, color, page in pages:
                load_fixture(page)
                if read_state(page) != {"cookie": color, "localStorage": color}:
                    raise RuntimeError(
                        f"{persona.label}: cookie or localStorage did not stay isolated"
                    )
                ip = check_browser_route(persona, page)
                print(
                    f"{persona.label}  {persona.route.label}  peer={ip}  "
                    f"cookie={color}  localStorage={color}"
                )

        with open_session(browser, persona_a) as fresh_context:
            page = fresh_context.new_page()
            load_fixture(page, f"{lab.origin}/")
            if read_state(page) != {"cookie": None, "localStorage": None}:
                raise RuntimeError("persona-a: a newly opened context inherited browser state")
            ip = check_browser_route(persona_a, page)
            print(
                f"{persona_a.label}  {persona_a.route.label}  peer={ip}  "
                "new context has empty state"
            )

        print("PASS: isolated state and distinct loopback routes")
