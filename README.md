# Browser Session and Routing Lab

[Русская версия](README.ru.md)

A local Playwright lab for running two independent browser sessions against the same web app. Each session has its own cookies and page storage, plus a fixed HTTP route. The demo checks the browser state and confirms the network path using the source IP the app sees on its TCP connection.

Use the pattern to test your own web app from two roles at once, reproduce state leaks between sessions, or verify that requests from your test workers reach a staging service through the intended route. A *persona* in this project is a named test role with a route assigned to it. The lab uses synthetic values and requires only a local browser.

## Run the demo

The reference environment is Linux with Python 3.11 or later and IPv4 loopback.

```bash
git clone https://github.com/ArtyomKlimenko/multi_curl_persona_core.git
cd multi_curl_persona_core
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install --only-shell chromium
python -m persona_lab
```

If Google Chrome is already installed, you can skip the browser download and run `python -m persona_lab --channel chrome` after installing the Python requirements.

If `python3 -m venv` reports that `ensurepip` is unavailable on Debian or Ubuntu, install `python3-venv` for the system Python and retry. If Chromium reports missing system libraries, run `python -m playwright install --with-deps --only-shell chromium` on a supported Linux distribution. [Playwright browser installation](https://playwright.dev/python/docs/browsers#install-system-dependencies)

The demo exits successfully when all three checks pass. An unexpected address or storage value causes a nonzero exit.

| Browser context | Route | TCP peer IP seen by the app | Cookie and `localStorage` |
| --- | --- | --- | --- |
| `persona-a` | `route-a` | `127.0.0.2` | `teal` |
| `persona-b` | `route-b` | `127.0.0.3` | `amber` |
| Fresh context for `persona-a` | `route-a` | `127.0.0.2` | Both empty |

## Architecture

```mermaid
flowchart LR
    subgraph browser["One Chromium instance"]
        A["Context A · persona-a"]
        B["Context B · persona-b"]
    end
    A --> RA["route-a · local HTTP relay"]
    B --> RB["route-b · local HTTP relay"]
    RA -->|"TCP from 127.0.0.2"| APP["One test app · 127.0.0.1"]
    RB -->|"TCP from 127.0.0.3"| APP
```

1. **Start the app and routes.** The app and both relays listen on loopback with ports assigned by the operating system. Each relay accepts only `GET /` and `GET /whoami` for the built-in app and binds its outgoing connection to its assigned source address. The app reads the peer IP directly from the socket. [`persona_lab/lab.py`](persona_lab/lab.py)
2. **Open both contexts.** The session manager creates an independent Playwright `BrowserContext` for each persona and applies the persona's HTTP route to it. The context owns the test's cookies and storage. The route determines which source address connects to the app. [`persona_lab/sessions.py`](persona_lab/sessions.py), [Playwright browser contexts](https://playwright.dev/python/docs/browser-contexts)
3. **Check the isolation.** The demo visits the same origin in both contexts and writes different values under the same cookie and storage keys. It reads them back in each browser after reloads and checks each observed IP. The cookie holds a sample color purely to test isolation. A fresh context for `persona-a` then verifies that its storage is empty and its assigned route is still `route-a`. [`persona_lab/__main__.py`](persona_lab/__main__.py)

The context lifetime and the route assignment are independent. Tabs on the same origin in one context share its cookies and `localStorage`. Reopening a context from the same persona gives it fresh state while reusing the route. Both source addresses belong to the machine's loopback network. For a staging deployment you control, measure public egress at a server you control as well. Two proxy endpoints can share an outbound IP behind the same NAT.

## What this pattern helps you test

| In an app you control | What to check |
| --- | --- |
| Two people use a dashboard at once | A preference change in one session leaves the other session's preferences intact. |
| A worker opens a new test session | It starts with empty browser storage and uses its assigned network route. |
| A route goes down on staging | Work assigned to that route reports a failure. A separate route can still reach the service. |

For a larger test suite, keep route assignments in test configuration and give each job its own context. Limit how many contexts the worker opens at a time and close each one when its job ends, including on failure. Record the test role, route label, observed IP and outcome so a failed run can be reproduced without collecting browser state.

## Applying the pattern to a Twitch integration

For a dashboard you own, model the broadcaster and moderator as two synthetic roles in the browser lab. Drive the dashboard with recorded or synthetic API responses and events so you can test role-specific UI, session expiry, and one user's actions reaching the correct screen. For the live integration, use Twitch OAuth for authorization, its REST API (Helix) for supported operations, and EventSub for event notifications. [Twitch authentication](https://dev.twitch.tv/docs/authentication/), [Twitch API](https://dev.twitch.tv/docs/api/), [EventSub](https://dev.twitch.tv/docs/eventsub/)
