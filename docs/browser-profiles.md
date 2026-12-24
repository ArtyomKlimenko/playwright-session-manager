# Browser profiles for test runs

[Русская версия](browser-profiles.ru.md) · [Run the project](../README.md) · [Architecture](architecture.md)

A browser profile configures the viewport, locale, time zone and color scheme of a Playwright context. Save the settings by persona name so another run can reproduce the same browser conditions in your local test app.

## Generate and use a catalog

From the repository root, initialize the registry and generate browser profiles for its two example personas.

```bash
python -m persona_lab init
python -m persona_lab profile generate persona-a persona-b > .persona-lab/browser-profiles.json
python -m persona_lab sessions run persona-a persona-b \
  --profiles .persona-lab/browser-profiles.json --channel chrome
```

`profile generate` writes the JSON to standard output. The defaults are the `desktop` preset at 1280 × 800, locale `en-US`, time zone `UTC` and a light color scheme. For a compact layout with different language, time and theme settings, run this command.

```bash
python -m persona_lab profile generate persona-a \
  --preset compact --locale en-GB --timezone Europe/London --color-scheme dark
```

The `compact` preset uses 960 × 720. A single generation command gives each named persona the selected settings. To test two sets of conditions in one run, generate a catalog containing both names and edit the relevant entries separately.

## Catalog format

```json
{
  "version": 1,
  "profiles": {
    "persona-a": {
      "viewport": {"width": 1280, "height": 800},
      "locale": "en-US",
      "timezone_id": "UTC",
      "color_scheme": "light"
    }
  }
}
```

The supported color schemes are `light`, `dark` and `no-preference`. An entry with no `color_scheme` uses `light`.

When `--profiles` is supplied, every persona named in `sessions run` must have a valid entry. The command checks the catalog before launching the browser. The registry still provides each persona's route assignment. A fresh context gets the saved browser settings on each run and holds its cookies and page storage only for that session. The catalog contains only the supplied persona labels and test settings.

Chromium supplies the request headers, and `locale` affects the browser-generated `Accept-Language` header. The local relay forwards the method and path, so check the locale in the browser with `navigator.language` when using this fixture. [Playwright context locale](https://playwright.dev/python/docs/api/class-browser#browser-new-context-option-locale)

Use the same catalog with `--headed` or with a `--workflow` callback, such as the [owned dashboard example](../examples/owned_dashboard/README.md). Omit `--channel chrome` to use Playwright's installed Chromium.
