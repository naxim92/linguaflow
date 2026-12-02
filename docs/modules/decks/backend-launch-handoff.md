# Decks — локальный запуск backend

**Статус:** `DONE`

## Область и основание

Пользователь поручил закончить инфраструктурные пункты для запуска существующего Decks backend. Реализация должна дать рабочий локальный путь через Docker Compose и прямой ASGI запуск. Существующий API, OpenAPI-контракт, PostgreSQL-схема, pytest test seed и уже реализованный [local seed](./local-seed-handoff.md) сохраняются.

Frontend в репозитории отсутствует. В этой задаче не создавать заглушку web-контейнера; подготовить backend-only Compose. Обновить локальные инструкции/Compose-требования так, чтобы они честно описывали текущий backend-only запуск, а web-сервис был отложен до появления frontend.

## Работы

1. **Runtime settings:** загружать настройки приложения из окружения, в том числе `DECKS_DATABASE_URL`, dev-context defaults и `DECKS_LOG_LEVEL`. Секреты не хранить в git. Добавить `.env.example`; игнорировать `.env`, не удаляя и не перезаписывая существующие пользовательские изменения.
2. **ASGI server:** добавить Uvicorn и исполняемую app entry point для `create_app`, например `decks_api.main:app`; документировать локальный запуск без Docker. При отсутствии DSN приложение может запуститься для liveness, а readiness должен оставаться `503`.
3. **Backend-only Compose:** из корня `docker compose up --build` поднимает PostgreSQL 17 с именованным volume и healthcheck, Liquibase bootstrap, schema migrations, локальный seed и API в порядке готовности. Ошибка bootstrap/migration/seed должна препятствовать старту API и быть видна в Compose. PostgreSQL не публиковать на host по умолчанию; API публиковать только на `127.0.0.1:${DECKS_API_PORT}`. Поддержать переопределение порта API и параметров БД через `.env`. Добавить Dockerfile и нужные ignore-файлы, не копируя `.env`, `.venv`, `.git` и тестовые данные в образ.
4. **Local seed:** использовать существующие `modules/decks/db/local-seed/decks_local_seed.sql` и `load_local_seed.py` после миграций. Seed должен оставаться локальным, повторяемым и отдельным от Liquibase schema changelog и pytest seed.
5. **Standalone identity/context:** добавить явно включаемый dev-only context adapter. В Compose он задаёт фиксированный user ID (`local-dev-user` по умолчанию), learning language `en`, interface locale `ru-RU`, CEFR `A1`, timezone `Europe/Moscow`; local date вычисляется для этого timezone. Не принимать присланный `X-User-Id` как способ смены dev identity. Остальные контекстные заголовки можно переопределить явными значениями запроса. Вне явного dev-mode обязательные context headers продолжают валидироваться как сейчас.
6. **Structured logs:** писать JSON-логи в stdout/stderr с timestamp, level, logger/module, message и request ID; включить HTTP method/path/status/duration для запросов и корреляцию Problem Details с тем же request ID. Не логировать тело запроса, ответы пользователя, DSN или секреты. Уровень задаётся env-переменной.
7. **Runbook:** описать в README создание `.env`, запуск и просмотр логов, остановку с сохранением данных (`down`), полный сброс dev volume (`down -v`), URL API/OpenAPI/health probes, локальный seed и прямой запуск Uvicorn. Явно указать, что web URL пока нет и Compose запускает только backend.

## Предлагаемые локальные defaults

Использовать dev database `decks_api_dev`; API port `8000`; фиксированную identity и контекст из пункта 5; `DECKS_LOAD_DEV_SEED=true` для локального профиля. Безопасные локальные примеры секретов в `.env.example` допустимы только если README подчёркивает, что это development-only значения. Runtime app подключается как `decks_app`; Liquibase bootstrap — от отдельной локальной admin/superuser учётной записи, schema migration — от `decks_migrator`. Credentials передаются контейнерам через окружение, а не baked into image.

## Приёмка

1. `docker compose config` проходит после копирования `.env.example` в `.env`; `.env` игнорируется Git.
2. `docker compose up --build` на чистом состоянии создаёт DB, выполняет bootstrap и schema migration, загружает локальные данные, затем запускает API. API healthcheck проходит только при готовой БД и наличии settings.
3. Повторный `up` с volume сохраняет данные и не ломает bootstrap/migrations/seed.
4. Ошибка миграции блокирует API startup. Контейнеры не публикуют PostgreSQL на host; API слушает host loopback на настроенном порту.
5. Локальный API доступен по `http://localhost:${DECKS_API_PORT}`; указаны `/docs`, `/openapi.json`, `/health/live`, `/health/ready`. Запросы без learner context работают в dev-mode с фиксированным user ID, а без dev-mode прежняя проверка заголовков сохраняется.
6. Логи stdout валидны как JSON, содержат request ID и HTTP-атрибуты, не содержат пользовательские ответы или DSN.
7. README описывает команды запуска, остановки/очистки и прямого Uvicorn запуска; не обещает несуществующий frontend.
8. Claude сообщает точные проверки и результаты: существующий pytest suite по правилам проекта, Compose config, Docker build и end-to-end Compose launch/health/readiness, повторный запуск с volume, и миграционный failure gate.

## Ограничения

- Не реализовывать frontend или placeholder web service.
- Не добавлять reverse proxy, Redis, broker, auth service или external logging stack.
- Не менять OpenAPI или доменную семантику API.
- Не использовать `compose.test.yaml` для локальной разработки; сохранить его изолированным и с test-only credentials.
- Не включать dev identity adapter вне явно включённого локального режима.

## Результат реализации

**Статус:** `DONE`

- Settings: `modules/decks/backend/decks_api/settings.py` (`Settings.from_env`: `DECKS_DATABASE_URL`, `DECKS_LOG_LEVEL`, `DECKS_DEV_CONTEXT`, `DECKS_DEV_*`; DSN скрыт из `repr`; неверные значения останавливают старт). `.env.example` в корне, `.env` в `.gitignore`.
- ASGI: `decks_api.main:app` (Uvicorn добавлен в `modules/decks/backend/requirements.txt`). Без DSN liveness `200`, readiness `503`.
- Compose: корневой `compose.yaml` (проект `decks-dev`): `db` (PostgreSQL 17, volume `decks-dev-pgdata`, healthcheck, без host-порта), `bootstrap`, `migrate` (Liquibase 4.31.1), `seed` (существующий `load_local_seed.py` из read-only bind mount, флаг `DECKS_LOAD_DEV_SEED`), `api` (`127.0.0.1:${DECKS_API_PORT}`, healthcheck по `/health/ready`). Dockerfile и `.dockerignore` в `modules/decks/backend` (контекст сборки — только `requirements.txt` и `decks_api`, non-root пользователь). `compose.test.yaml` не изменён.
- Dev context: `decks_api/context.py` — при `Settings.dev_context` недостающие заголовки берутся из настроек, `X-User-Id` из запроса игнорируется, local date вычисляется из эффективного timezone и app clock; явные заголовки переопределяют и валидируются. Без dev-mode поведение прежнее.
- Логи: `decks_api/logging_config.py` — JSON в stdout, `RequestLoggingMiddleware` (request ID, method/path/status/duration, `problem_code`); Problem Details используют тот же `request_id`. Uvicorn access log отключён.
- Тесты: `modules/decks/tests/runtime/test_settings.py`, `modules/decks/tests/runtime/test_logging.py`, `modules/decks/tests/runtime/test_entrypoint.py`, `modules/decks/tests/api/test_dev_context.py`.
- Примечание: при `DECKS_LOAD_DEV_SEED != true` сервис `seed` завершается успешно без загрузки, а readiness остаётся `503` до загрузки настроек.

## Результат проверки

- Claude сообщил: полный `pytest` с тестовой PostgreSQL — 332 passed; `pytest -m contract` — 153 passed. Дополнительная проверка двух файлов timezone после последнего уточнения — 35 passed; полный suite повторно — 332 passed.
- Docker Compose config/build и end-to-end запуск проверены Claude: чистый запуск завершил bootstrap/migrate/seed/API и показал healthy; повторный запуск сохранил volume и применил 0 новых changesets; отдельная конфигурация с намеренно сломанной миграцией завершилась ошибкой и не запустила API. PostgreSQL не публикуется на host, API опубликован только на `127.0.0.1:8000`.
- HTTP `/docs`, `/openapi.json`, `/health/live` и `/health/ready` проверены; прямой Uvicorn запуск без DSN возвращает liveness `200`, readiness `503`. JSON-логи проверены на request ID и отсутствие DSN/текста ответа.
- Конкретные timezone значения в конфигурации, примерах и тестовых overrides — `Europe/Moscow`; общий IANA timezone validation сохранён. `git diff --check` прошёл; обзор diff не выявил блокирующих замечаний.
- Локальный `.env` создан из development-only примера и игнорируется Git; dev volume удалён после E2E проверки, чтобы следующая команда старта создала чистую БД.
