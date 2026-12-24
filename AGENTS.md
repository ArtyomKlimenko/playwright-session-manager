# Working on this repository

This repository is a runnable Python and Playwright foundation for an application you control. It manages named test profiles, binds each profile to a route, opens isolated browser contexts, and exposes route and profile checks through a CLI and a local JSON API.

Read the [English README](README.md) or [Russian README](README.ru.md) to start the project. See the [architecture in English](docs/architecture.md) or [in Russian](docs/architecture.ru.md) for the runtime flow and module contracts. Use the [English task template](docs/agent-task.md) or [Russian task template](docs/agent-task.ru.md) to define the target application and acceptance criteria.

## Code map

| Files | Responsibility |
| --- | --- |
| `persona_lab/cli.py`, `persona_lab/registry.py` | Commands and SQLite inventory. Route names and source addresses are unique, and route assignments are one to one. |
| `persona_lab/lab.py`, `persona_lab/probes.py` | Local test app, loopback-only relays, and verification of the TCP peer address seen by the app. |
| `persona_lab/sessions.py`, `persona_lab/demo.py` | Fresh Playwright contexts on assigned routes and a repeatable browser isolation check. |
| `persona_lab/state.py`, `persona_lab/status.py`, `persona_lab/runs.py` | Opt-in snapshot restore, per-persona locks, metadata views and run history. The [persistence walkthrough](docs/session-state.md) verifies two separate browser runs. |
| `persona_lab/profiles.py` | Validates named JSON profiles for the viewport, locale, time zone and color scheme. See the [browser profiles guide](docs/browser-profiles.md). |
| `persona_lab/health.py`, `persona_lab/api.py` | Shared status checks and a read-only JSON API bound to loopback. |
| `examples/owned_dashboard/` | A runnable profile checker and browser workflow backed by synthetic dashboard data. |

## Adapting the project

1. Turn the brief into an observable workflow. Identify the roles, the actions each role can take, and the expected result for each action. Build the workflow on owned fixtures first, using their state to test the application logic.
2. Put application-specific checks in an adapter. A synchronous `PersonaChecker` receives a `PersonaRecord` and returns `ready`, `unavailable`, or `unknown`. Select the same checker for the CLI and API with the global option `--checker package.module:check` before either command. Decide what evidence each status represents in the target application. Keep the profile result independent from route reachability.
3. Keep route assignment, probing, and the browser lifecycle in their existing layers. Add application-specific browser steps as a `SessionWorkflow` callable that receives a `Persona` and its Playwright `Page`. Select it with `sessions run ... --workflow package.module:run`. The session manager verifies the observed peer IP before running the workflow and closes contexts after completion or failure. The built-in relay only serves the local test fixture. For separate staging infrastructure, specify the authorized target, route provider, and how the destination verifies the peer before implementing that backend.
4. For a live integration, use the provider's documented API and authorization flow for the owner's approved roles and scopes. Store tokens and account material in the application's local secret configuration. Keep committed fixtures synthetic and SQLite runtime data outside version control.
5. Implement the requested behavior through its normal entry points. Preserve the existing CLI and JSON contract where the task leaves it intact. Verify the workflow with the target roles and fixtures, including an expected failure, and report how to reproduce it.

## Verification

Run these commands from the repository root in the environment set up in the README.

```bash
python -m unittest discover -s tests -v
python -m persona_lab init
python -m persona_lab proxy check
python -m persona_lab --checker examples.owned_dashboard.checker:check persona check
python -m persona_lab sessions run persona-a persona-b --workflow examples.owned_dashboard.workflow:run
```

Use `--channel chrome` on the browser command when testing with installed Google Chrome. For an isolated registry, pass `--db PATH` before each command. For an API change, start `python -m persona_lab api serve --port 8765` and verify the corresponding request against `http://127.0.0.1:8765`. Give `api serve` the same `--checker` selection when verifying custom statuses.
