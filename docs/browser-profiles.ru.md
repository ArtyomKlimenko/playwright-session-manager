# Браузерные профили для тестов

[English version](browser-profiles.md) · [Запуск проекта](../README.ru.md) · [Архитектура](architecture.ru.md)

Браузерный профиль задаёт размер области просмотра, локаль, часовой пояс и цветовую схему контекста Playwright. Настройки можно сохранить под именем тестового профиля и использовать повторно, чтобы открыть локальное приложение в тех же условиях.

## Создать и использовать каталог

В корне репозитория создайте реестр и сгенерируйте настройки для двух встроенных тестовых профилей.

```bash
python -m persona_lab init
python -m persona_lab profile generate persona-a persona-b > .persona-lab/browser-profiles.json
python -m persona_lab sessions run persona-a persona-b \
  --profiles .persona-lab/browser-profiles.json --channel chrome
```

Команда `profile generate` пишет JSON в стандартный вывод. По умолчанию используются набор `desktop` с размером 1280 × 800, локаль `en-US`, часовой пояс `UTC` и светлая цветовая схема. Для компактного окна с другими настройками языка, времени и темы запустите следующую команду.

```bash
python -m persona_lab profile generate persona-a \
  --preset compact --locale en-GB --timezone Europe/London --color-scheme dark
```

Набор `compact` задаёт размер 960 × 720. За один вызов генератор записывает выбранные параметры для всех переданных имён. Чтобы проверить две конфигурации в одном запуске, создайте каталог с обоими именами и отредактируйте нужные записи по отдельности.

## Формат каталога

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

Доступны цветовые схемы `light`, `dark` и `no-preference`. Если поле `color_scheme` отсутствует, используется `light`.

Если передан `--profiles`, для каждого имени в `sessions run` нужна корректная запись. Команда проверяет каталог до запуска браузера. Маршрут каждого профиля по-прежнему определяется реестром. При каждом запуске новый контекст получает сохранённые настройки и хранит куки и данные страниц только на время сессии. В каталоге остаются только переданные имена и тестовые параметры.

Заголовки запросов формирует Chromium. Настройка `locale` влияет на заголовок `Accept-Language`. Локальный прокси передаёт метод и путь, поэтому на этом стенде локаль можно проверить в браузере через `navigator.language`. [Локаль контекста Playwright](https://playwright.dev/python/docs/api/class-browser#browser-new-context-option-locale)

Тот же каталог можно использовать с `--headed` или с функцией `--workflow`, например из [примера панели управления](../examples/owned_dashboard/README.ru.md). Чтобы использовать Chromium из Playwright, опустите `--channel chrome`.
