# Owned dashboard example

[Русская версия](README.ru.md)

This example checks role-based access for an app you control. The local fixture in [profiles.example.json](profiles.example.json) supplies each persona's role, activity flag and permissions. An active profile with `dashboard:read` is ready. A profile absent from the fixture has unknown status.

| Persona | Example profile | Checker status |
| --- | --- | --- |
| `persona-a` | Active viewer with stream access | `unavailable` |
| `persona-b` | Active moderator with dashboard access | `ready` |
| `persona-suspended` | Suspended owner with dashboard access | `unavailable` |
| A name absent from the fixture | Unregistered in the dashboard | `unknown` |

Run the commands from the repository root. The registry seeds `persona-a` and `persona-b` on first initialization. Use `persona add` to exercise the other cases.

```bash
python -m persona_lab init
python -m persona_lab --checker examples.owned_dashboard.checker:check persona check
```

Run the same policy through the local JSON API. Start the server in one terminal and query it from another.

```bash
python -m persona_lab --checker examples.owned_dashboard.checker:check api serve --port 8765
```

```bash
curl -sS http://127.0.0.1:8765/v1/health/personas
```

Run the [browser workflow](workflow.py) with the two seeded personas to exercise local page state. It reloads each page and verifies that the moderator keeps a `moderator-overview` preference and the viewer has no dashboard preference. `--channel chrome` uses an installed Chrome. Omit it to use the Playwright browser from the [main README](../../README.md).

```bash
python -m persona_lab sessions run persona-a persona-b --channel chrome --workflow examples.owned_dashboard.workflow:run
```

The role check and browser view use synthetic fixture data. In an owned app, use application-side authorization for dashboard access and adapt the browser workflow to verify the resulting UI.
