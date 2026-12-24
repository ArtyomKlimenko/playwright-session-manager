# Save and restore browser sessions

[Русская версия](session-state.ru.md) · [Run the project](../README.md) · [Architecture](architecture.md)

Persistent mode saves each persona's cookies and `localStorage` from the local test site. A later run opens a new Playwright context and restores that persona's saved data. The example uses a synthetic cookie and a visit counter. [Browser workflow](../examples/persistent_session/workflow.py)

## Verify a browser restart

On a fresh registry, run these commands from the repository root. Once the browser exits, repeat the `sessions run` command. Omit `--channel chrome` to use Playwright's installed Chromium.

```bash
python -m persona_lab init
python -m persona_lab sessions run persona-a persona-b --persist --fixture-port 8766 \
  --channel chrome --workflow examples.persistent_session.workflow:run
```

On the first run, the workflow creates the cookie and counter. On the second run, it reads both for the same persona and increments the counter. Each run verifies the assigned routes and checks both values after reloading the actual page. The relevant output looks like this.

```text
First run
persona-a  route-a  peer=127.0.0.2  snapshot=fresh
persona-b  route-b  peer=127.0.0.3  snapshot=fresh
persistent-session  persona-a  state=created visits=1
persistent-session  persona-b  state=created visits=1

Second run
persona-a  route-a  peer=127.0.0.2  snapshot=restored
persona-b  route-b  peer=127.0.0.3  snapshot=restored
persistent-session  persona-a  state=restored visits=2
persistent-session  persona-b  state=restored visits=2
```

![The test site after a browser restart showing restored state and two visits](assets/persisted-session.png)

Add `--headed` to see the result and count on the page. Press Enter to save the state and close the browser. `--persist` enables saving explicitly. Regular runs continue to use fresh contexts with state held in memory. [Session runner](../persona_lab/sessions.py)

## Choose the fixture origin and inspect stored state

Persistent runs use `http://127.0.0.1:8766` by default. Keep the same `--fixture-port` on later runs, because the port is part of the origin used by `localStorage`. A different port produces an error when the command finds an existing snapshot. To use a different port, choose it on the first run or explicitly clear the affected state first.

Snapshots live beside the registry in `<db filename>.sessions`, which defaults to `.persona-lab/registry.sqlite3.sessions`. Git ignores this local directory. Each persona has its own file with `0600` permissions and a lock for the duration of a persistent run. After successful route checks and workflow steps, the runner replaces each snapshot atomically. A failed check, workflow error or interruption before saving preserves the prior snapshot. [State store](../persona_lab/state.py)

The runner captures cookies and `localStorage` with Playwright's storage-state interface. Cookie expiry still applies. [Playwright storage state](https://playwright.dev/python/docs/auth#reusing-signed-in-state)

```bash
python -m persona_lab sessions status
python -m persona_lab sessions status persona-a
python -m persona_lab state list
```

`sessions status` reports registered personas and their routes alongside snapshot status, origin and counts. `state list` includes snapshots for personas that have been removed from the registry. The API exposes read-only session metadata at `GET /v1/sessions` and `GET /v1/sessions/{name}`. Status responses include the origin and counts of cookies and stored origins. [Status reader](../persona_lab/status.py) · [Local API](../persona_lab/api.py)

Start the local API in a separate terminal to inspect one persona.

```bash
python -m persona_lab api serve --port 8765
```

```bash
curl -sS http://127.0.0.1:8765/v1/sessions/persona-a
```

To restart the example from visit 1, clear the chosen persona's local snapshot. Its registry entry and route stay in place.

```bash
python -m persona_lab state clear persona-a
```

## Review recent runs

The journal records runs that use `--persist`. It shows their UTC start time, duration, persona names, and whether they completed, failed or were interrupted. Read the history from the CLI or query `GET /v1/runs` on the local API.

```bash
python -m persona_lab sessions history --limit 20
curl -sS http://127.0.0.1:8765/v1/runs
```
