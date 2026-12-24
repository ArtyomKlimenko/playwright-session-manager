"""Exercise role-specific browser state in the locally hosted dashboard fixture."""

from playwright.sync_api import Page

from persona_lab.sessions import Persona, load_fixture

from .checker import load_profile


def run(persona: Persona, page: Page) -> None:
    profile = load_profile(persona.label)
    role = profile.role if profile is not None else "unregistered"
    view = f"{role}-overview" if profile is not None and profile.can_read_dashboard else None

    page.evaluate(
        """view => {
            if (view === null) {
                localStorage.removeItem('dashboard_view');
            } else {
                localStorage.setItem('dashboard_view', view);
            }
        }""",
        view,
    )
    load_fixture(page)
    actual = page.evaluate(
        """() => ({
            persona: localStorage.getItem('lab_persona'),
            view: localStorage.getItem('dashboard_view'),
        })"""
    )
    if actual != {"persona": persona.label, "view": view}:
        raise RuntimeError(f"Unexpected dashboard state after reload for {persona.label}: {actual}")

    result = view if view is not None else "unavailable"
    page.evaluate(
        """result => {
            const summary = document.createElement('p');
            summary.textContent = `Dashboard fixture: ${result}`;
            document.body.append(summary);
        }""",
        result,
    )
    print(f"owned-dashboard  {persona.label}  role={role}  view={result}", flush=True)
