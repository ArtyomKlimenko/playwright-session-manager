# Сохранение и восстановление браузерных сессий

[English version](session-state.md) · [Запуск проекта](../README.ru.md) · [Архитектура](architecture.ru.md)

В режиме сохранения каждый тестовый профиль сохраняет свои куки и `localStorage` локального сайта. Следующий запуск открывает новый контекст Playwright и восстанавливает данные этого профиля. В примере используются тестовая кука и счётчик визитов. [Браузерный сценарий](../examples/persistent_session/workflow.py)

## Проверить перезапуск браузера

С новым реестром выполните команды из корня репозитория. Когда браузер закроется, повторите команду `sessions run`. Для Chromium, установленного Playwright, опустите `--channel chrome`.

```bash
python -m persona_lab init
python -m persona_lab sessions run persona-a persona-b --persist --fixture-port 8766 \
  --channel chrome --workflow examples.persistent_session.workflow:run
```

При первом запуске сценарий создаёт куку и счётчик. При втором он проверяет принадлежность обоих значений профилю и увеличивает счётчик. При каждом запуске команда подтверждает назначенные маршруты и сверяет оба значения после перезагрузки страницы. Вот строки из вывода команд.

```text
Первый запуск
persona-a  route-a  peer=127.0.0.2  snapshot=fresh
persona-b  route-b  peer=127.0.0.3  snapshot=fresh
persistent-session  persona-a  state=created visits=1
persistent-session  persona-b  state=created visits=1

Второй запуск
persona-a  route-a  peer=127.0.0.2  snapshot=restored
persona-b  route-b  peer=127.0.0.3  snapshot=restored
persistent-session  persona-a  state=restored visits=2
persistent-session  persona-b  state=restored visits=2
```

![Тестовый сайт после перезапуска браузера показывает восстановленную сессию и два визита](assets/persisted-session.png)

Добавьте `--headed`, чтобы увидеть результат и счётчик на странице. Нажмите Enter, чтобы сохранить состояние и закрыть браузер. Параметр `--persist` включает сохранение. При обычном запуске контексты создаются заново, и состояние остаётся в памяти. [Менеджер сессий](../persona_lab/sessions.py)

## Адрес стенда и состояние профилей

В режиме сохранения стенд по умолчанию использует `http://127.0.0.1:8766`. Повторяйте запуск с тем же `--fixture-port`, потому что номер порта входит в origin, к которому привязан `localStorage`. Если снимок уже есть, команда завершится с ошибкой при смене порта. Чтобы выбрать другой порт, укажите его при первом запуске или явно очистите сохранённое состояние нужного профиля.

Состояние лежит рядом с файлом реестра в каталоге `<имя файла реестра>.sessions`, по умолчанию `.persona-lab/registry.sqlite3.sessions`. Этот локальный каталог игнорируется Git. У каждого профиля свой файл с правами `0600` и блокировка на время запуска. После успешной проверки маршрутов и выполнения сценария менеджер атомарно заменяет каждый снимок. Ошибка проверки, ошибка сценария или прерывание до сохранения оставляет предыдущий снимок. [Хранилище состояния](../persona_lab/state.py)

Снимок куки и `localStorage` делает Playwright через `storage_state`. Срок действия куки продолжает учитываться. [Сохранение состояния в Playwright](https://playwright.dev/python/docs/auth#reusing-signed-in-state)

```bash
python -m persona_lab sessions status
python -m persona_lab sessions status persona-a
python -m persona_lab state list
```

`sessions status` показывает зарегистрированные профили, их маршруты и сведения о снимке. В `state list` видны и снимки профилей, удалённых из реестра. Доступный только для чтения API возвращает метаданные сессий по `GET /v1/sessions` и `GET /v1/sessions/{name}`. В ответе есть адрес стенда, количество куки и число origin с сохранёнными данными. [Чтение статуса](../persona_lab/status.py) · [Локальный API](../persona_lab/api.py)

Чтобы проверить один профиль через API, запустите сервер в отдельном терминале.

```bash
python -m persona_lab api serve --port 8765
```

```bash
curl -sS http://127.0.0.1:8765/v1/sessions/persona-a
```

Чтобы снова начать с первого визита, очистите локальный снимок нужного профиля. Запись в реестре и маршрут сохранятся.

```bash
python -m persona_lab state clear persona-a
```

## История запусков

Журнал содержит запуски с `--persist`. В нём видны время начала по UTC, длительность, имена профилей и результат: выполнение, ошибка или прерывание. История доступна через CLI и локальный эндпоинт `GET /v1/runs`.

```bash
python -m persona_lab sessions history --limit 20
curl -sS http://127.0.0.1:8765/v1/runs
```
