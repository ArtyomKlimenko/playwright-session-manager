"""Run the browser checks against the local fixture."""

from argparse import ArgumentParser
from contextlib import ExitStack

from playwright.sync_api import Page, sync_playwright

from .lab import open_lab
from .sessions import Persona, Route, open_session


def load_fixture(page: Page, destination: str | None = None) -> None:
    if destination is None:
        response = page.reload()
    else:
        response = page.goto(destination)
    if response is None or not response.ok:
        status = response.status if response else "no response"
        raise RuntimeError(f"Could not load the lab page ({status})")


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


def check_route(persona: Persona, page: Page) -> str:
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


def main() -> None:
    parser = ArgumentParser(description="Verify two browser sessions and local routes.")
    parser.add_argument(
        "--channel",
        choices=("chrome",),
        help="Use an installed Google Chrome instead of Playwright's Chromium.",
    )
    options = parser.parse_args()

    with open_lab() as lab, sync_playwright() as playwright, ExitStack() as cleanup:
        browser = playwright.chromium.launch(channel=options.channel)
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
                ip = check_route(persona, page)
                print(
                    f"{persona.label}  {persona.route.label}  peer={ip}  "
                    f"cookie={color}  localStorage={color}"
                )

        with open_session(browser, persona_a) as fresh_context:
            page = fresh_context.new_page()
            load_fixture(page, f"{lab.origin}/")
            if read_state(page) != {"cookie": None, "localStorage": None}:
                raise RuntimeError("persona-a: a newly opened context inherited browser state")
            ip = check_route(persona_a, page)
            print(
                f"{persona_a.label}  {persona_a.route.label}  peer={ip}  "
                "new context has empty state"
            )

        print("PASS: isolated state and distinct loopback routes")


if __name__ == "__main__":
    main()
