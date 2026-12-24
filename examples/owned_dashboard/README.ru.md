# Пример панели управления

[English version](README.md)

Пример проверяет доступ к панели собственного приложения по ролям. Тестовые [профили](profiles.example.json) задают роль, признак активности и права. Активный профиль с разрешением `dashboard:read` получает статус `ready`. Если профиля нет в тестовых данных, его статус `unknown`.

| Профиль | Тестовые данные | Статус |
| --- | --- | --- |
| `persona-a` | Активный зритель с доступом к трансляции | `unavailable` |
| `persona-b` | Активный модератор с доступом к панели | `ready` |
| `persona-suspended` | Заблокированный владелец с правом доступа к панели | `unavailable` |
| Имя, которого нет в тестовых данных | Профиль отсутствует в панели | `unknown` |

Запускайте команды из корня репозитория. При первом `init` реестр добавит `persona-a` и `persona-b`. Для проверки остальных случаев используйте `persona add`.

```bash
python -m persona_lab init
python -m persona_lab --checker examples.owned_dashboard.checker:check persona check
```

Эту же проверку можно вызвать через локальный JSON API. Запустите сервер в одном терминале и отправьте запрос из другого.

```bash
python -m persona_lab --checker examples.owned_dashboard.checker:check api serve --port 8765
```

```bash
curl -sS http://127.0.0.1:8765/v1/health/personas
```

[Браузерный сценарий](workflow.py) перезагружает страницы в двух контекстах и проверяет состояние. У модератора сохраняется настройка `moderator-overview`, у зрителя настройка панели остаётся пустой. Параметр `--channel chrome` выбирает установленный Chrome. Для Chromium, поставляемого Playwright, следуйте [основной инструкции](../../README.ru.md) и запустите команду без этого параметра.

```bash
python -m persona_lab sessions run persona-a persona-b --channel chrome --workflow examples.owned_dashboard.workflow:run
```

Проверка ролей и состояние браузера используют вымышленные данные. В своём приложении проверяйте права на серверной стороне, а браузерным сценарием проверяйте итоговый интерфейс.
