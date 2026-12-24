"""Exercise persisted synthetic state on the loopback browser fixture."""

from playwright.sync_api import Page

from persona_lab.sessions import Persona, load_fixture

STATE_KEY = "persona_lab_persistence"


def read_state(page: Page) -> dict[str, object]:
    return page.evaluate(
        """key => {
            const prefix = `${key}=`;
            const cookie = document.cookie.split('; ')
                .find(item => item.startsWith(prefix));
            return {
                cookie: cookie === undefined ? null : decodeURIComponent(cookie.slice(prefix.length)),
                record: JSON.parse(localStorage.getItem(key)),
            };
        }""",
        STATE_KEY,
    )


def run(persona: Persona, page: Page) -> None:
    """Create or restore a synthetic marker and increment the visit count."""
    state = read_state(page)
    cookie, record = state["cookie"], state["record"]
    if cookie is None and record is None:
        outcome, visits = "created", 1
    else:
        if (
            cookie != persona.label
            or not isinstance(record, dict)
            or record.get("name") != persona.label
            or type(record.get("visits")) is not int
            or record["visits"] < 1
        ):
            raise RuntimeError("The restored test cookie and local storage must match this persona")
        outcome, visits = "restored", record["visits"] + 1

    record = {"name": persona.label, "visits": visits}
    page.evaluate(
        """({key, record}) => {
            document.cookie = `${key}=${encodeURIComponent(record.name)}; Path=/; SameSite=Lax`;
            localStorage.setItem(key, JSON.stringify(record));
        }""",
        {"key": STATE_KEY, "record": record},
    )
    load_fixture(page)
    if read_state(page) != {"cookie": persona.label, "record": record}:
        raise RuntimeError("The synthetic cookie and local storage did not survive reloading the fixture")

    page.evaluate(
        """({name, route, outcome, visits}) => {
            document.title = `Session persistence · ${name}`;
            document.querySelector('h1').textContent = 'Session persistence';
            document.querySelector('p').textContent =
                'The test cookie and local storage survived the page reload.';

            const details = document.createElement('dl');
            for (const [label, value] of Object.entries({
                Persona: name, Route: route, State: outcome, Visits: visits,
            })) {
                const term = document.createElement('dt');
                const description = document.createElement('dd');
                term.textContent = label;
                description.textContent = String(value);
                details.append(term, description);
            }
            document.body.append(details);
        }""",
        {"name": persona.label, "route": persona.route.label, "outcome": outcome, "visits": visits},
    )
    print(f"persistent-session  {persona.label}  state={outcome} visits={visits}", flush=True)
