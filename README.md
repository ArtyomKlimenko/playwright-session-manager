# Playwright Session Manager

[Русская версия](README.ru.md)

A local Playwright lab for managing isolated browser sessions and their HTTP routes. The CLI keeps a registry of named proxies, test personas and their assignments. It can verify a proxy without opening a browser, or launch multiple contexts together and check the route from each one. A local HTTP API exposes the inventory and the same health checks in JSON.

Use the pattern to test your own web app from two roles at once, reproduce state leaks between sessions, or verify that requests from test workers use the intended route. A *persona* here is a named test role with an optional route assignment. The built-in app and proxies use IPv4 loopback, and all browser state in the demo is synthetic.

## Build your application on this core

Give your coding agent this repository and a filled [task template](docs/agent-task.md). [AGENTS.md](AGENTS.md) gives it the verification commands and starting files. The [architecture guide](docs/architecture.md) covers the stored data, request flow and the points where an application supplies its own behavior.

The [owned dashboard example](examples/owned_dashboard/README.md) exposes a custom persona check through the CLI and HTTP API and runs a browser workflow through the CLI. Its example roles and expected results make a baseline for a new integration.

Use the [browser profiles guide](docs/browser-profiles.md) to generate reusable viewport, locale, time zone and color scheme settings for each test persona.

The [session persistence walkthrough](docs/session-state.md) runs the same test personas in two separate browser processes. It shows cookies and `localStorage` surviving the restart, keeps the state local, and gives commands to inspect, clear and audit it.

## Run the demo

The reference environment is Linux with Python 3.11 or later and IPv4 loopback.

```bash
git clone https://github.com/ArtyomKlimenko/playwright-session-manager.git
cd playwright-session-manager
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install --only-shell chromium
python -m persona_lab
```

If Google Chrome is already installed, you can skip the browser download and run `python -m persona_lab --channel chrome` after installing the Python requirements.

If `python3 -m venv` reports that `ensurepip` is unavailable on Debian or Ubuntu, install `python3-venv` for the system Python and retry. If Chromium reports missing system libraries, run `python -m playwright install --with-deps --only-shell chromium` on a supported Linux distribution. [Playwright browser installation](https://playwright.dev/python/docs/browsers#install-system-dependencies)

The standalone demo uses the two built-in routes. It exits successfully when all three checks pass. An unexpected address or storage value causes a nonzero exit.

| Browser context | Route | TCP peer IP seen by the app | Cookie and `localStorage` |
| --- | --- | --- | --- |
| `persona-a` | `route-a` | `127.0.0.2` | `teal` |
| `persona-b` | `route-b` | `127.0.0.3` | `amber` |
| Fresh context for `persona-a` | `route-a` | `127.0.0.2` | Both empty |

## Use the CLI

### Create a registry and check the proxies

```bash
python -m persona_lab init
python -m persona_lab proxy list
python -m persona_lab proxy check
```

The first `init` creates `.persona-lab/registry.sqlite3` and seeds two assignments. `persona-a` uses `route-a` with source `127.0.0.2`, and `persona-b` uses `route-b` with source `127.0.0.3`. Repeating `init` preserves your edits. For a separate registry, put `--db PATH` before the command, as in `python -m persona_lab --db /tmp/qa.sqlite3 init`.

`proxy list` reads the saved inventory. For each selected route, `proxy check` starts a temporary proxy and app, sends a request through the proxy and compares the TCP peer IP reported by the app with the registry. Run it with a route name to check just that proxy. The health check runs directly over HTTP and works without Chromium. The CLI exits with a nonzero code if any checked proxy is unavailable.

### Add a route and bind a persona

```bash
python -m persona_lab proxy add route-c 127.0.0.4
python -m persona_lab proxy check route-c
python -m persona_lab persona add persona-c
python -m persona_lab persona bind persona-c route-c
python -m persona_lab persona list
```

A route has a unique name and loopback source IP. One route can belong to one persona, and a persona can hold one route. Use `persona rebind NAME ROUTE` to move a persona to a free route in one transaction. If the new route is busy or missing, the current assignment stays in place. Unbind a route before removing it.

Run `python -m persona_lab persona check` to check all synthetic profiles, or add a persona name to check just one. The example checker reports `ready` for `persona-a`, `unavailable` for `persona-b`, and `unknown` for new personas. These fixture responses let you exercise different application states with one registry. Use `proxy check` to verify network reachability independently.

### Run two sessions and release the assignment

```bash
python -m persona_lab sessions run persona-a persona-c --channel chrome
```

The session manager opens both personas in separate browser contexts in one Chromium instance. It reports the route and observed peer IP for each. The command above uses an installed Google Chrome. Omit `--channel chrome` to use Playwright's Chromium. Add `--headed` to inspect the windows and leave them open until you press Enter. Headed mode requires a desktop and a full browser. To use Playwright's full Chromium, install it with `python -m playwright install chromium`.

The registry keeps the route assignments after the command exits. Each run creates fresh browser contexts and closes them on exit. Use `--persist` to restore data for those contexts from the previous successful run. To remove the added persona and route, run these commands.

```bash
python -m persona_lab persona unbind persona-c
python -m persona_lab persona remove persona-c
python -m persona_lab proxy remove route-c
```

### Restore state after Chromium closes

From a freshly initialized registry, run this command twice.

```bash
python -m persona_lab sessions run persona-a persona-b --persist --fixture-port 8766 \
  --channel chrome --workflow examples.persistent_session.workflow:run
```

The first run reports `state=created visits=1`. The next confirms the same test cookie and `localStorage` entry survived and reports `state=restored visits=2`. Use the same port for both runs. Snapshots are scoped to the fixture's exact origin and stored per persona beside the registry.

Run `python -m persona_lab sessions status` for state metadata and `python -m persona_lab sessions history` for recent outcomes. See the [complete walkthrough](docs/session-state.md) for viewing or clearing snapshots and querying the API.

## Read inventory and health over HTTP

Start the API after initializing the registry. It listens on `127.0.0.1` and serves read-only JSON.

```bash
python -m persona_lab api serve --port 8765
```

In a second terminal, query the API with `curl`.

```bash
curl -sS http://127.0.0.1:8765/healthz
curl -sS http://127.0.0.1:8765/v1/personas
curl -sS http://127.0.0.1:8765/v1/health/proxies/route-a
curl -sS http://127.0.0.1:8765/v1/health/personas/persona-b
```

| Endpoint | Returns |
| --- | --- |
| `GET /healthz` | API readiness and access to the registry. |
| `GET /v1/proxies` | Saved proxy inventory. |
| `GET /v1/personas` | Saved personas and their route assignments. |
| `GET /v1/sessions` or `GET /v1/sessions/{name}` | Registered personas, route assignments and saved-state metadata. |
| `GET /v1/runs` | Up to 20 recent persistent runs with start time, duration, persona names and outcome. |
| `GET /v1/health/proxies` or `GET /v1/health/proxies/{name}` | Reachability and socket peer IP for all routes or one route. |
| `GET /v1/health/personas` or `GET /v1/health/personas/{name}` | Simulated profile health for all personas or one persona. |

Use the CLI to edit the registry and the API to observe it. The CLI and API share the health-check functions, so the same test state is available in shell commands, integration tests and a local dashboard.

Collection responses have an `items` array, including when a health request selects one name. A proxy health item includes `expected_peer_ip`, `observed_peer_ip`, `status` and an optional error `detail`. A persona health item includes `name`, `route_name` and `status`.

### Supply a profile checker in a test

`PersonaChecker` takes a `PersonaRecord` and returns `ready`, `unavailable` or `unknown`. A test can set the result independently of the proxy. This example simulates an available profile even when no route has been assigned.

```python
from persona_lab.health import check_personas
from persona_lab.registry import PersonaRecord

profile = PersonaRecord(name="reviewer", route_name=None)
result = check_personas([profile], checker=lambda persona: "ready")
assert result[0].status == "ready"
```

The CLI and API can share an application checker by name. Specify the Python callback before the command.

```bash
python -m persona_lab --checker examples.owned_dashboard.checker:check persona check
python -m persona_lab --checker examples.owned_dashboard.checker:check api serve
```

A custom checker that raises or returns an invalid status causes the CLI to exit unsuccessfully and the API check to return HTTP 500. A completed check can report `unavailable` as a normal result. To run application-specific browser steps, pass `--workflow` to `sessions run`. The workflow runs only after every selected context has passed its route check.

## Architecture

```mermaid
flowchart LR
    CLI["CLI"] --> DB[("SQLite registry")]
    API["Local HTTP API"] --> DB
    CLI --> CHECK["Health checks"]
    API --> CHECK
    CLI --> BROWSER
    subgraph browser["One Chromium instance"]
        BROWSER["Session manager"]
        BROWSER --> A["Context A · persona-a"]
        BROWSER --> B["Context B · persona-b"]
    end
    A --> RA["route-a · local HTTP proxy"]
    B --> RB["route-b · local HTTP proxy"]
    CHECK --> RA
    CHECK --> RB
    RA -->|"TCP from 127.0.0.2"| APP["One test app · 127.0.0.1"]
    RB -->|"TCP from 127.0.0.3"| APP
```

| Component | Responsibility |
| --- | --- |
| [`cli.py`](persona_lab/cli.py) | Runs inventory, assignment, health-check and session commands. |
| [`registry.py`](persona_lab/registry.py) | Persists persona names, loopback source IPs and route assignments. SQLite uniqueness and foreign-key constraints enforce the one-to-one binding and keep assignments valid. |
| [`lab.py`](persona_lab/lab.py) | Starts the fixture and selected local proxies on OS-assigned ports. Each proxy serves `GET /` and `GET /whoami` for the fixture and binds its outgoing TCP connection to the configured source IP. The fixture reads the peer address directly from the socket. |
| [`probes.py`](persona_lab/probes.py) | Sends a request through a specific local proxy and verifies the returned peer address against the route definition. |
| [`health.py`](persona_lab/health.py) | Shares health checks between the CLI and API. The `PersonaChecker` callable allows the synthetic profile checker to be swapped in a test. |
| [`callbacks.py`](persona_lab/callbacks.py) | Loads checker and workflow functions selected by the local CLI operator. |
| [`api.py`](persona_lab/api.py) | Serves the local read-only JSON endpoints. |
| [`sessions.py`](persona_lab/sessions.py) | Creates an independent Playwright `BrowserContext` for each persona and applies its HTTP route. The context owns its cookies and page storage. [Playwright browser contexts](https://playwright.dev/python/docs/browser-contexts) |
| [`state.py`](persona_lab/state.py), [`status.py`](persona_lab/status.py), [`runs.py`](persona_lab/runs.py) | Lock and save per-persona snapshots, read state metadata and record persistent-run outcomes. |
| [`demo.py`](persona_lab/demo.py) | Writes sample colors under the same cookie and storage keys in two contexts, checks isolation after reload, and verifies that a fresh context retains the route assignment with empty browser storage. |

Tabs on the same origin within one context share cookies and `localStorage`. The proxy opens a separate TCP connection to the fixture with the configured source address. That peer IP describes a loopback connection on your machine. On a staging deployment you control, measure public egress on a server you control as well. Two proxy endpoints can share an outbound IP behind the same NAT.

## What this pattern helps you test

| In an app you control | What to check |
| --- | --- |
| Two people use a dashboard at once | A preference change in one session leaves the other session's preferences intact. |
| A worker opens a new test session | It uses its assigned route and starts with either empty storage or the persona's saved snapshot, according to the test. |
| A route goes down on staging | Work assigned to that route reports a failure. A separate route can still reach the service. |

For a larger test suite, keep route assignments in test configuration and give each job its own context. Limit how many contexts the worker opens at a time and close each one when its job ends, including on failure. Record the test role, route label, observed IP and outcome so a failed run can be reproduced without collecting browser state.

## Applying the pattern to a Twitch integration

For a dashboard you own, model the broadcaster and moderator as two synthetic roles in the browser lab. Drive the dashboard with recorded or synthetic API responses and events so you can test role-specific UI, session expiry, and one user's actions reaching the correct screen. For the live integration, use Twitch OAuth for authorization, its REST API (Helix) for supported operations, and EventSub for event notifications. [Twitch authentication](https://dev.twitch.tv/docs/authentication/), [Twitch API](https://dev.twitch.tv/docs/api/), [EventSub](https://dev.twitch.tv/docs/eventsub/)

## Run the regression tests

```bash
python -m unittest discover -s tests -v
```

The test suite uses a temporary registry and loopback sockets. It covers persistent assignments, proxy reachability and the replaceable persona checker. The browser demo checks session isolation separately.
