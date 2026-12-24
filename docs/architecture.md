# Architecture and integration guide

[Русская версия](architecture.ru.md) · [Run the project](../README.md) · [Task template](agent-task.md)

The reference implementation manages named test profiles, assigns each one an HTTP route, and opens an isolated Chromium context per profile. Its loopback fixture makes routing and browser isolation verifiable on a single machine. App-specific profile checks plug into the CLI and HTTP API. A browser workflow can run in each verified context.

## Components and ownership

```mermaid
flowchart LR
    CLI[CLI] --> REG[(SQLite registry)]
    API[Local read-only API] --> REG
    CLI --> HEALTH[Health checks]
    API --> HEALTH
    HEALTH --> CHECKER[Profile checker]
    HEALTH --> PROBE[HTTP route probe]
    CLI --> SESSIONS[Browser session runner]
    SESSIONS -->|After route verification| WORKFLOW[Browser workflow]
    PROBE --> PROXY[Loopback HTTP proxy]
    SESSIONS --> PROXY
    PROXY --> FIXTURE[Fixture reads TCP peer IP]
```

| Component | Contract |
| --- | --- |
| [Registry](../persona_lab/registry.py) | Persists `PersonaRecord(name, route_name)` and `RouteRecord(name, source_ip)` in `.persona-lab/registry.sqlite3` by default. Names are unique within each table, source IPs are unique, and assignments are one-to-one. |
| [Lab](../persona_lab/lab.py) | Starts one fixture and a proxy per selected route on ports assigned by the OS. Each proxy forwards the fixture's `/` and `/whoami` paths and binds its upstream TCP connection to the configured source IP. |
| [Browser session runner](../persona_lab/sessions.py) | Converts a registered route to a runtime `Route(label, proxy_url, expected_peer_ip)`. Uses one Chromium instance with a fresh Playwright context and per-context proxy for each selected persona. |
| [Browser profiles](browser-profiles.md) | Generate and load a separate JSON catalog keyed by persona name. A run can apply viewport, locale, time zone and color scheme to each new context before opening the fixture. The catalog is independent of route assignments and browser storage. |
| [Health checks](../persona_lab/health.py) and [route probe](../persona_lab/probes.py) | Check profile state and network reachability independently. The route probe compares the fixture's socket peer IP with the configured source IP. |
| [State store](../persona_lab/state.py), [status](../persona_lab/status.py) and [run journal](../persona_lab/runs.py) | Store opt-in snapshots per persona and fixture origin, enforce write locks and expose metadata without storage values. The journal tracks persistent run outcomes independently of the registry schema. |
| [CLI](../persona_lab/cli.py) and [HTTP API](../persona_lab/api.py) | The CLI changes assignments and runs sessions. Both entry points call the health layer. The read-only API binds to `127.0.0.1`. |

## Assignment and runtime lifecycle

1. `init` seeds two profiles and routes on first creation. SQLite constraints and a write transaction enforce route ownership. `persona rebind` switches to a free route atomically. A bound route can be removed after its assignment is released.
2. `sessions run` resolves the selected assignments from a single registry query before opening the browser. When `--persist` is enabled, it locks the selected personas and loads their snapshots for the fixed fixture origin. The runner then starts the fixture and proxies and opens one context per persona with the assigned proxy. Existing runs use the assignment read at startup.
3. Each browser context requests `/whoami` through its proxy. The fixture derives the IP from the TCP socket. An unexpected peer IP stops the run, including a direct connection that bypasses its assigned proxy. Once all requested routes pass, the runner invokes the selected workflow for each context.
4. After the route checks and workflow pass, a persistent run saves cookies and `localStorage` before closing the contexts, browser, proxies and fixture. Snapshots and route assignments are stored separately. A run without `--persist` keeps browser storage in memory. The standalone demo checks isolation on fresh contexts, and the [persistence walkthrough](session-state.md) checks recovery after a browser restart.

`proxy check` runs the HTTP probe without a browser. In the reference lab, the proxy and fixture have loopback listeners and the reported peer is a loopback source address. If an owned staging integration requires distinct public egress IPs, specify the authorized route endpoints and the controlled destination that will observe egress. Separate proxy endpoints can share a public IP through NAT.

## Adapt it to an application

| Need | Where to implement it |
| --- | --- |
| Determine whether an application profile is usable | Write a checker in the application package and select it with `--checker package.module:check`. Keep provider lookups, status mapping and timeouts in that module. |
| Exercise a workflow inside a browser context | Add a `SessionWorkflow` and select it with `sessions run ... --workflow package.module:run`. Define the allowed target and expected observations. For fixture-based tests, extend the fixture alongside the corresponding assertions. |
| Use managed egress in an owned environment | Introduce an application-specific route provider and an authorized probe. Preserve unique assignments, explicit proxy binding and comparison against the expected peer. Keep the loopback implementation as the offline test provider. |
| Integrate with an official service API | Keep API authorization, request policy and application operations in the service adapter. Leave browser session setup and SQLite assignments in the core. Pass credentials at runtime through the application's configuration. |

### Profile checker interface

The checker is a synchronous callable with signature `PersonaRecord -> PersonaStatus`. It receives a name and optional route label. Define how the target maps its own results to `ready`, `unavailable` or `unknown`. A literal `unknown` is a valid result. An exception or an invalid return value is a checker failure. A failing checker produces a nonzero CLI exit and a generic HTTP 500 response for the profile health request.

The [`owned_dashboard` example](../examples/owned_dashboard/checker.py) shows how a target can supply a checker backed by [synthetic profile data](../examples/owned_dashboard/profiles.example.json). Global options go before the command. From the repository root, initialize the registry and run the same checker through both entry points.

```bash
python -m persona_lab init
python -m persona_lab --checker examples.owned_dashboard.checker:check persona check
python -m persona_lab --checker examples.owned_dashboard.checker:check api serve --port 8765
```

In a second terminal, call `curl -sS http://127.0.0.1:8765/v1/health/personas` and compare the statuses and route labels with `persona check`. The example reports `unavailable` for `persona-a`, a viewer without dashboard permission, and `ready` for `persona-b`, a moderator with permission. The checker implementation is loaded when the command starts. Application modules selected at startup should come from the project you are running. `/healthz` reports API and registry readiness. Profile readiness and proxy reachability have their own endpoints.

### Browser workflow interface

`SessionWorkflow` takes a runtime `Persona` and its Playwright `Page`. The runner invokes it after verifying all requested routes and setting `lab_persona` in each page's `localStorage`. The workflow returns `None` when its checks pass and raises on failure. The runner owns context cleanup.

```bash
python -m persona_lab sessions run persona-a persona-b --channel chrome \
  --workflow examples.owned_dashboard.workflow:run
```

The [dashboard workflow](../examples/owned_dashboard/workflow.py) checks that the viewer's page has no dashboard preference and that the moderator's preference persists after reload. It runs on the fixture page and demonstrates where to add application behavior.

## Verify the handoff

1. From a clean checkout, run `python -m unittest discover -s tests -v`. The suite covers SQLite assignments, actual loopback proxy requests and the checker contract.
2. Run `python -m persona_lab demo` or use `python -m persona_lab demo --channel chrome` with installed Google Chrome. Expect distinct peer IPs and independent cookie and storage values.
3. Run the new checker through the CLI and the local API against the same registry. Test all three defined statuses and a checker failure. Verify that profile checks leave route assignments intact.
4. Run the new workflow against at least two profiles. Verify that every route passes before the workflow begins and that its observations are isolated to the given context. For a target integration, demonstrate one success path and one failure path using controlled test data. Report the commands, observed results and setup required to reproduce them.

| Symptom | Check |
| --- | --- |
| Registry missing or API returns 503 | Run `init`. Verify `--db` points to the same registry for the CLI and API process. |
| A profile cannot start a context | Use `persona list` to check the assignment, then `proxy check ROUTE` to test the route independently of Chromium. |
| `peer_ip` differs from the expected route | Check the proxy binding and loopback bypass behavior. `127.0.0.1` is the fixture listener address and is reserved as a source in this lab. |
| Browser executable missing | Install Chromium through Playwright, or select `--channel chrome` if Google Chrome is installed. See the [run instructions](../README.md#run-the-demo). |
