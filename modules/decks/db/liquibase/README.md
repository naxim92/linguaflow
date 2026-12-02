# Decks: миграции Liquibase

Миграции схемы PostgreSQL для модуля Decks по [`docs/modules/decks/database-schema.md`](../../../../docs/modules/decks/database-schema.md).
Проверено на PostgreSQL 17 и образе `liquibase/liquibase:4.31.1`. Нужен PostgreSQL 13+ (используется встроенная `gen_random_uuid()`).

## Структура

```
modules/decks/db/liquibase/
  bootstrap.properties              # настройки bootstrap-запуска (без секретов)
  bootstrap/bootstrap.sql           # роли, схемы, права — от суперпользователя
  liquibase.properties              # настройки обычных миграций (без секретов)
  changelog/db.changelog-master.yaml
  changelog/decks/0001-initial-schema.sql
```

## Роли и схемы

| Объект | Назначение |
|---|---|
| `decks_migrator` | LOGIN, без SUPERUSER/CREATEDB/CREATEROLE. Владелец схем `decks` и `liquibase`; выполняет все миграции после bootstrap. |
| `decks_app` | LOGIN для backend: `SELECT/INSERT/UPDATE` на таблицы `decks` (через default privileges), без DDL, без `DELETE`, без доступа к `liquibase`. |
| схема `decks` | Таблицы модуля. |
| схема `liquibase` | `databasechangelog`/`databasechangeloglock` основных миграций. Отделена от `decks`, чтобы права приложения на неё не распространялись. |
| `public.bootstrap_databasechangelog` | История bootstrap-запусков (владелец — суперпользователь). |

Bootstrap также отзывает у `PUBLIC` доступ к базе и `CREATE` на схеме `public`, задаёт ролям `search_path = decks`, `lock_timeout` мигратору и `idle_in_transaction_session_timeout` приложению.

## Запуск

Секреты передаются только через переменные окружения; в properties-файлах их нет. Каталог `modules/decks/db/liquibase` монтируется в контейнер как `/liquibase/changelog`.

### 1. Bootstrap — один раз, от суперпользователя

```sh
docker run --rm \
  -v "$PWD/modules/decks/db/liquibase:/liquibase/changelog:ro" \
  -e LIQUIBASE_COMMAND_URL=jdbc:postgresql://<host>:5432/<db> \
  -e LIQUIBASE_COMMAND_USERNAME=postgres \
  -e LIQUIBASE_COMMAND_PASSWORD \
  -e decks_migrator_password \
  -e decks_app_password \
  liquibase/liquibase:4.31.1 \
  --defaults-file=/liquibase/changelog/bootstrap.properties update
```

`decks_migrator_password` и `decks_app_password` — параметры changelog, берутся из окружения. Создание ролей идемпотентно (роли общие для кластера). Changeset'ы паролей выполняются при каждом запуске bootstrap — повторный запуск с новыми значениями ротирует пароли. Пароли не попадают в таблицу истории.

### 2. Миграции — всегда от `decks_migrator`

```sh
docker run --rm \
  -v "$PWD/modules/decks/db/liquibase:/liquibase/changelog:ro" \
  -e LIQUIBASE_COMMAND_URL=jdbc:postgresql://<host>:5432/<db> \
  -e LIQUIBASE_COMMAND_USERNAME=decks_migrator \
  -e LIQUIBASE_COMMAND_PASSWORD \
  liquibase/liquibase:4.31.1 \
  --defaults-file=/liquibase/changelog/liquibase.properties update
```

Повторный запуск на актуальной базе ничего не применяет. Перед выкаткой полезно посмотреть SQL: `update-sql` вместо `update`. Откат: `rollback-count --count=<n>`.

Для локального CLI без Docker переопределите `--search-path=<путь к modules/decks/db/liquibase>`.

## Правила для новых миграций

- Новый файл `changelog/decks/NNNN-<описание>.sql`, явное подключение в `db.changelog-master.yaml` (без `includeAll`).
- Применённый changeset не редактировать — только новый changeset.
- Один changeset — одно логическое изменение; у каждого есть `--rollback` (или `--rollback empty`, если откат невозможен/не нужен).
- Явные имена ограничений и индексов: `<table>_<cols>_{pk,fk,uq,ck,ix}`.
- Новые таблицы в `decks`, созданные `decks_migrator`, автоматически получают права `decks_app`; иные права — явным changeset'ом.
- Начальные настройки (`decks_settings`) и тестовые словари в эти changelog'и не входят: по документу схемы они загружаются отдельно от миграций структуры.
