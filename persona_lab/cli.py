"""Commands for the local registry, health checks and browser lab."""

import sys
from argparse import SUPPRESS, ArgumentParser, Namespace
from pathlib import Path
from typing import TypeVar, cast

from .callbacks import load_callback
from .health import PersonaChecker, check_personas, check_proxies, synthetic_persona_check
from .profiles import COLOR_SCHEMES, PROFILE_PRESETS, generate_profiles, load_profiles, serialize_profiles
from .registry import PersonaRecord, Registry, RegistryError, RouteRecord, open_registry

Record = TypeVar("Record", PersonaRecord, RouteRecord)


def add_browser_channel(parser: ArgumentParser, default: str | None = None) -> None:
    parser.add_argument(
        "--channel",
        choices=("chrome",),
        default=default,
        help="Use an installed Google Chrome instead of Playwright's Chromium.",
    )


def make_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Manage browser personas and local HTTP proxies.")
    parser.add_argument(
        "--db", type=Path, default=Path(".persona-lab/registry.sqlite3"),
        help="SQLite registry path (default: .persona-lab/registry.sqlite3).",
    )
    parser.add_argument(
        "--checker", metavar="MODULE:FUNCTION",
        help="Use an application checker for persona check and api serve.",
    )
    add_browser_channel(parser)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("init", help="Create a registry with two example bindings.")
    add_browser_channel(commands.add_parser("demo", help="Run the standalone browser demo."), SUPPRESS)

    proxies = commands.add_parser("proxy", help="Manage and check local proxy routes.")
    proxy_actions = proxies.add_subparsers(dest="action", required=True)
    proxy_actions.add_parser("list", help="List configured routes.")
    proxy_actions.add_parser("check", help="Check the peer IP through each selected route.").add_argument(
        "name", nargs="?", help="Limit the check to one route."
    )
    proxy_add = proxy_actions.add_parser("add", help="Register a new loopback route.")
    proxy_add.add_argument("name")
    proxy_add.add_argument("source_ip")
    proxy_actions.add_parser("remove", help="Remove an unassigned route.").add_argument("name")

    personas = commands.add_parser("persona", help="Manage personas and route assignments.")
    persona_actions = personas.add_subparsers(dest="action", required=True)
    persona_actions.add_parser("list", help="List personas and assigned routes.")
    persona_actions.add_parser("check", help="Run the configured persona check.").add_argument(
        "name", nargs="?", help="Limit the check to one persona."
    )
    persona_actions.add_parser("add", help="Register a synthetic persona.").add_argument("name")
    persona_actions.add_parser("remove", help="Remove a persona and its assignment.").add_argument("name")
    bind = persona_actions.add_parser("bind", help="Assign an available route to a persona.")
    bind.add_argument("name")
    bind.add_argument("route")
    persona_actions.add_parser("unbind", help="Release a persona's route.").add_argument("name")

    profiles = commands.add_parser("profile", help="Generate reusable browser test settings.")
    profile_actions = profiles.add_subparsers(dest="action", required=True)
    generate = profile_actions.add_parser("generate", help="Write a named browser profile catalog to stdout.")
    generate.add_argument("names", nargs="+", metavar="PERSONA")
    generate.add_argument("--preset", choices=PROFILE_PRESETS, default="desktop")
    generate.add_argument("--locale", default="en-US", help="Browser locale (default: en-US).")
    generate.add_argument("--timezone", default="UTC", help="IANA timezone (default: UTC).")
    generate.add_argument("--color-scheme", choices=COLOR_SCHEMES, default="light")

    sessions = commands.add_parser("sessions", help="Open browser sessions from the registry.")
    session_actions = sessions.add_subparsers(dest="action", required=True)
    run = session_actions.add_parser("run", help="Open separate contexts and verify their routes.")
    run.add_argument("names", nargs="+", metavar="PERSONA")
    add_browser_channel(run, SUPPRESS)
    run.add_argument("--profiles", type=Path, help="Use a JSON browser profile catalog for this run.")
    run.add_argument("--headed", action="store_true", help="Keep the browser open until Enter.")
    run.add_argument(
        "--workflow", metavar="MODULE:FUNCTION",
        help="Run an application workflow in each verified context.",
    )

    api = commands.add_parser("api", help="Serve registry and health data over local HTTP.")
    api_actions = api.add_subparsers(dest="action", required=True)
    serve = api_actions.add_parser("serve", help="Run the read-only API on 127.0.0.1.")
    serve.add_argument("--port", type=int, default=8765, help="Listen port (default: 8765).")
    return parser


def select_records(records: list[Record], name: str | None) -> list[Record]:
    if name is None:
        return records
    selected = [record for record in records if record.name == name]
    if not selected:
        raise RegistryError(f"Unknown name: {name}")
    return selected


def select_checker(reference: str | None) -> PersonaChecker:
    if reference is None:
        return synthetic_persona_check
    return cast(PersonaChecker, load_callback(reference))


def proxy_command(registry: Registry, options: Namespace) -> int:
    if options.action == "add":
        registry.add_route(options.name, options.source_ip)
        print(f"Added proxy {options.name}")
    elif options.action == "remove":
        registry.remove_route(options.name)
        print(f"Removed proxy {options.name}")
    elif options.action == "list":
        for route in registry.list_routes():
            print(f"{route.name}  source={route.source_ip}")
    elif options.action == "check":
        routes = select_records(registry.list_routes(), options.name)
        checks = check_proxies(routes)
        for check in checks:
            detail = f"  {check.detail}" if check.detail else ""
            peer = check.observed_peer_ip or "-"
            print(f"{check.name}  {check.status}  expected={check.expected_peer_ip}  peer={peer}{detail}")
        return int(any(check.status != "ready" for check in checks))
    return 0


def persona_command(registry: Registry, options: Namespace) -> int:
    if options.action == "add":
        registry.add_persona(options.name)
        print(f"Added persona {options.name}")
    elif options.action == "remove":
        registry.remove_persona(options.name)
        print(f"Removed persona {options.name}")
    elif options.action == "bind":
        registry.bind(options.name, options.route)
        print(f"Assigned {options.route} to {options.name}")
    elif options.action == "unbind":
        registry.unbind(options.name)
        print(f"Released route for {options.name}")
    elif options.action == "list":
        for persona in registry.list_personas():
            print(f"{persona.name}  route={persona.route_name or '-'}")
    elif options.action == "check":
        personas = select_records(registry.list_personas(), options.name)
        source = options.checker or "synthetic"
        for check in check_personas(personas, select_checker(options.checker)):
            print(f"{check.name}  {check.status}  route={check.route_name or '-'}  source={source}")
    return 0


def resolve_assignments(registry: Registry, names: list[str]) -> list[tuple[PersonaRecord, RouteRecord]]:
    if len(set(names)) != len(names):
        raise RegistryError("Select each persona only once")
    by_name = {persona.name: (persona, route) for persona, route in registry.persona_routes()}
    assignments = []
    for name in names:
        if name not in by_name:
            raise RegistryError(f"Unknown persona: {name}")
        persona, route = by_name[name]
        if route is None:
            raise RegistryError(f"Assign a route to {name} before opening a session")
        assignments.append((persona, route))
    return assignments


def dispatch(options: Namespace) -> int:
    if options.command in (None, "demo"):
        from .demo import run_demo

        run_demo(options.channel)
        return 0
    if options.command == "profile":
        profiles = generate_profiles(
            options.names,
            preset=options.preset,
            locale=options.locale,
            timezone_id=options.timezone,
            color_scheme=options.color_scheme,
        )
        sys.stdout.write(serialize_profiles(profiles))
        return 0
    if options.command == "api":
        from .api import serve_api

        serve_api(options.db, options.port, checker=select_checker(options.checker))
        return 0

    with open_registry(options.db, initialize=options.command == "init") as registry:
        if options.command == "init":
            print(f"Registry ready at {options.db}")
            return 0
        if options.command == "proxy":
            return proxy_command(registry, options)
        if options.command == "persona":
            return persona_command(registry, options)
        assignments = resolve_assignments(registry, options.names)

    from .sessions import SessionWorkflow, run_sessions

    workflow = (
        cast(SessionWorkflow, load_callback(options.workflow))
        if options.workflow is not None else None
    )
    profiles = load_profiles(options.profiles) if options.profiles is not None else None
    run_sessions(
        assignments,
        channel=options.channel,
        headed=options.headed,
        workflow=workflow,
        profiles=profiles,
    )
    return 0


def main() -> int:
    options = make_parser().parse_args()
    try:
        return dispatch(options)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
