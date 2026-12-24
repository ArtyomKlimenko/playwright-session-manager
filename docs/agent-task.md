# Give this project to a coding agent

[Русская версия](agent-task.ru.md)

Open the repository as the agent's workspace. Copy the brief below into its chat and replace the bracketed fields. Include the relevant fixtures or source paths. Start with the filled example if you want to build a local dashboard first.

## Copyable brief

```text
Build the following integration in this repository. Read AGENTS.md, README.md, docs/architecture.md, and examples/owned_dashboard/ before editing. Carry the work through implementation and verification.

Target application and environment
- Application and entry point: [name, code path, or URL of a service I operate]
- Environment: [local fixtures, owned staging, or a separately requested live integration]
- User outcome: [what the user can do and what result they should observe]
- Roles and workflow: [list each role, its starting state, the actions it can take, and the expected results]
- Fixture data: [path to synthetic records or events, or concrete examples to create]

Profile health and authorization
- Return ready when [specific observable condition], unavailable when [specific confirmed condition], and unknown when [there is no conclusive evidence]. For timeouts, permission errors, missing data, and unexpected responses, use [explicit mapping or failure behavior].
- Implement the application-specific check as a synchronous PersonaChecker. Run the same checker through the CLI and API using --checker package.module:check. Keep profile status and route reachability independent.
- Live authorization, if requested: [official API operations, authorized roles/scopes, and local secret configuration]. Exercise the same behavior in tests with synthetic responses.

Routes and sessions
- Route environment: [built-in loopback lab or owned staging with authorized egress and a peer-IP probe target].
- Session behavior: [personas to launch together, route assignments, state lifetime, and behavior on failure]. Keep one persona per route and close contexts on completion or failure.
- Put application-specific browser steps in a SessionWorkflow. Run it with sessions run ... --workflow package.module:run after the session manager verifies the routes.

Deliverables and acceptance
- Implement [specific workflow, CLI/API outputs, UI views, or tests to deliver]. Reuse the registry, probe, and context lifecycle where they fit. Put the application-specific behavior in its own module.
- Provide exact setup and run commands. Verify [one successful workflow, one expected failure, role separation, and expected status/output]. Run the existing regression suite and report any checks that need an external dependency or access.
```

## Filled example for an owned moderation dashboard

```text
Build a local QA dashboard for a moderation tool my team owns. Read AGENTS.md and docs/architecture.md. Use examples/owned_dashboard/ as the starting point for the profile checker. Build the workflow and run the acceptance checks.

Run against the loopback lab and local fixtures. Seed a viewer, a moderator, and two pending review items, item-1 and item-2. Use persona-a for the viewer on route-a and persona-b for the moderator on route-b. Open both sessions together. The viewer can see aggregate counts on a read-only summary but cannot open the moderation panel. The moderator can mark item-1 reviewed in the panel. After the moderator acts, the summary should show one pending and one reviewed item.

For health, return ready when the fixture has an active profile with dashboard access, unavailable when the profile is inactive or its dashboard access is absent, and unknown when the fixture has no record for that persona. Surface a malformed fixture as a checker failure. Select the same checker for persona check and api serve. Route checks should still report the address seen by the loopback app independently of the dashboard access result.

Implement the browser steps as a SessionWorkflow and invoke it with sessions run ... --workflow package.module:run. Give each role a separate demo preference and verify that reloading preserves its own value. Close both contexts when the workflow ends and verify a fresh context starts with empty browser storage. Use synthetic moderation events and fixtures for the entire workflow.

Deliver the runnable dashboard, fixture data, startup and verification commands, and tests for the viewer and moderator paths. Verify that the viewer cannot mark an item reviewed, that health statuses match in the CLI and API, and that each route has its expected observed peer IP. Run python -m unittest discover -s tests -v and the documented browser check. Report the commands and actual results.
```
