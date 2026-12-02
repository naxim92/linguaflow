# Decks: схема базы данных

**Статус:** `PROPOSED`

## Область и принципы

Схема предназначена для PostgreSQL и модуля практики слов Decks. Она хранит словарь и переводы, настройки правил, дневные квоты, сессии, показанные карточки, оценки ответов и оценки сложности. Идентификация и глобальные настройки пользователя принадлежат хост-приложению; Decks получает доверенный идентификатор пользователя и контекст языка, локали, уровня CEFR и часового пояса.

Идентификаторы сущностей — `UUID`. Внешний `user_id` предлагается хранить как `TEXT`, чтобы не связывать схему с ещё не определённым форматом идентификатора хост-приложения. Временные отметки хранятся в `TIMESTAMPTZ` в UTC. Коды языка и локали — строки BCP 47, например `en` и `sr-Latn`; часовой пояс — IANA, например `Europe/Belgrade`.

## Сущности и поля

### Словарный контент

| Таблица | Поля и ограничения |
|---|---|
| `vocabulary_item` | `id UUID PK`; `learning_language TEXT NOT NULL`; `cefr_level TEXT NOT NULL CHECK (A1…C2)`; `lemma TEXT NOT NULL`; `part_of_speech TEXT NOT NULL`; `is_active BOOLEAN NOT NULL DEFAULT true`; `created_at`, `updated_at TIMESTAMPTZ NOT NULL`. Индекс для выборки `(learning_language, cefr_level, is_active)`. Не вводить уникальность по лемме: омонимы и одинаковые слова разных частей речи могут быть разными элементами. |
| `accepted_answer` | `id UUID PK`; `vocabulary_item_id UUID FK`; `interface_locale TEXT NOT NULL`; `answer_text TEXT NOT NULL CHECK (answer_text <> '')`; `created_at TIMESTAMPTZ NOT NULL`. Индекс `(vocabulary_item_id, interface_locale)`. Допускается несколько вариантов ответа для одной пары слова и локали. |
| `vocabulary_tag` | `id UUID PK`; `learning_language TEXT NOT NULL`; `tag_key TEXT NOT NULL`; `display_name TEXT NOT NULL`; `UNIQUE (learning_language, tag_key)`. |
| `vocabulary_item_tag` | `vocabulary_item_id UUID FK`; `tag_id UUID FK`; составной `PRIMARY KEY (vocabulary_item_id, tag_id)`. |

`part_of_speech` хранится как ограниченный справочником код (например, `noun`, `verb`), но не как PostgreSQL `ENUM`: список может расширяться без миграции типа. Формат кода следует согласовать с API-контрактом до реализации.

### Настройки

| Таблица | Поля и ограничения |
|---|---|
| `decks_settings` | `id SMALLINT PK CHECK (id = 1)`; `daily_word_limit INTEGER NOT NULL CHECK (> 0)`; `near_threshold_percent NUMERIC(5,2) NOT NULL CHECK (0…100)`; `mastery_weight`, `difficulty_weight`, `recency_weight NUMERIC(5,4) NOT NULL CHECK (0…1)`; `exploration_probability NUMERIC(5,4) NOT NULL CHECK (0…1)`; `policy_version TEXT NOT NULL`; `updated_at TIMESTAMPTZ NOT NULL`. Для трёх весов при записи проверять сумму `= 1`. |

Начальные значения: порог ответа `20%`; веса приоритета `0.50 / 0.30 / 0.20`; вероятность случайного выбора `0.20`; лимит слов задаётся владельцем продукта. Версия настроек помогает понимать, какая политика действовала. При создании дневной партии её лимит фиксируется в самой партии; при оценке ответа фиксируется использованный порог.

### Практика и история

| Таблица | Поля и ограничения |
|---|---|
| `daily_batch` | `id UUID PK`; `user_id TEXT NOT NULL`; `learning_language TEXT NOT NULL`; `local_date DATE NOT NULL`; `timezone TEXT NOT NULL`; `cefr_level TEXT NOT NULL`; `word_limit_snapshot INTEGER NOT NULL CHECK (> 0)`; `created_at TIMESTAMPTZ NOT NULL`; `UNIQUE (user_id, learning_language, local_date)`. Дата вычисляется сервером в переданном доверенном часовом поясе. Уровень CEFR и лимит заморожены при создании партии. |
| `practice_session` | `id UUID PK`; `daily_batch_id UUID FK`; `interface_locale TEXT NOT NULL`; `status TEXT NOT NULL CHECK (active, complete, abandoned)`; `created_at`, `updated_at`, `completed_at TIMESTAMPTZ`. Фильтры сессии задаются отдельными таблицами ниже. |
| `session_tag_filter` | `session_id UUID FK`; `tag_id UUID FK`; составной `PRIMARY KEY (session_id, tag_id)`. Пустой набор означает отсутствие фильтра по тегам. |
| `session_pos_filter` | `session_id UUID FK`; `part_of_speech TEXT NOT NULL`; составной `PRIMARY KEY (session_id, part_of_speech)`. Пустой набор означает отсутствие фильтра по части речи. |
| `card_presentation` | `id UUID PK`; `daily_batch_id UUID FK`; `session_id UUID FK`; `vocabulary_item_id UUID FK`; `ordinal INTEGER NOT NULL CHECK (> 0)`; `presented_at TIMESTAMPTZ NOT NULL`; `UNIQUE (daily_batch_id, vocabulary_item_id)`; `UNIQUE (session_id, ordinal)`. Одна запись означает, что слово заняло место дневной квоты, даже если пользователь ещё не отправил ответ. |
| `answer_assessment` | `id UUID PK`; `card_presentation_id UUID NOT NULL UNIQUE FK`; `idempotency_key TEXT NOT NULL UNIQUE`; `request_hash TEXT NOT NULL`; `submitted_answer TEXT NOT NULL`; `outcome TEXT NOT NULL CHECK (exact, near, incorrect)`; `edit_distance INTEGER NOT NULL CHECK (>= 0)`; `error_percent NUMERIC(7,4) NOT NULL CHECK (>= 0)`; `accepted_answer_id UUID FK`; `canonical_answer_snapshot TEXT NOT NULL`; `threshold_snapshot NUMERIC(5,2) NOT NULL`; `assessed_at TIMESTAMPTZ NOT NULL`. Сохранять снимок канонического ответа, чтобы история не менялась при правке контента. Ключ идемпотентности глобально уникален и повторно принимается только с тем же хешем запроса. |
| `difficulty_rating` | `id UUID PK`; `answer_assessment_id UUID NOT NULL UNIQUE FK`; `value SMALLINT NOT NULL CHECK (value BETWEEN 1 AND 5)`; `created_at TIMESTAMPTZ NOT NULL`. Запись разрешена только после оценки ответа. Повтор того же значения идемпотентен; изменение уже сохранённого значения отклоняется. |

`daily_batch` — идентичность дневной квоты: `(user_id, learning_language, local_date)`. CEFR и локаль намеренно не входят в уникальный ключ. Сессия сохраняет локаль подсказки; партия — CEFR-снимок. Язык интерфейса не разделяет прогресс.

## Связи

```mermaid
erDiagram
    VOCABULARY_ITEM ||--|{ ACCEPTED_ANSWER : has
    VOCABULARY_ITEM ||--o{ VOCABULARY_ITEM_TAG : tagged
    VOCABULARY_TAG ||--o{ VOCABULARY_ITEM_TAG : labels
    DAILY_BATCH ||--|{ PRACTICE_SESSION : contains
    PRACTICE_SESSION ||--o{ SESSION_TAG_FILTER : filters
    PRACTICE_SESSION ||--o{ SESSION_POS_FILTER : filters
    DAILY_BATCH ||--o{ CARD_PRESENTATION : reserves
    PRACTICE_SESSION ||--o{ CARD_PRESENTATION : presents
    VOCABULARY_ITEM ||--o{ CARD_PRESENTATION : practiced
    CARD_PRESENTATION ||--o| ANSWER_ASSESSMENT : assessed
    ANSWER_ASSESSMENT ||--o| DIFFICULTY_RATING : rated
```

## Ключевые транзакции и инварианты

1. **Создание сессии:** получить или создать партию по уникальному ключу. При гонке использовать `INSERT … ON CONFLICT` и повторное чтение; настройки лимита и CEFR для уже существующей партии не обновлять.
2. **Выдача карточки:** заблокировать строку партии (`SELECT … FOR UPDATE`), посчитать уже созданные `card_presentation`, проверить лимит и выбрать подходящее активное слово с учётом снимка CEFR, фильтров и ранее показанных слов. Вставить показ и увеличить порядковый номер в той же транзакции. Уникальность `(daily_batch_id, vocabulary_item_id)` защищает от гонки между сессиями. Вставка карточки, а не отдельный счётчик, является источником истины о расходе квоты.
3. **Оценка ответа:** проверить владельца партии через цепочку FK; получить разрешённые ответы для локали сессии; вычислить case folding и расстояние Левенштейна на сервере; атомарно сохранить ответ, результат, порог и выбранный ответ. `UNIQUE (card_presentation_id)` запрещает вторую оценку карточки. При повторе ключа и совпадающем хеше вернуть сохранённый результат; конфликт ключа/тела вернуть `409`.
4. **Оценка сложности:** вставить только после существующей оценки; уникальный FK на `answer_assessment_id` гарантирует не более одной оценки сложности.
5. **Права доступа:** каждый запрос чтения и изменения практики фильтруется по доверенному `user_id` и `learning_language`; идентификатор из запроса клиента не должен подменять контекст аутентификации.

Все внешние ключи практики должны иметь `ON DELETE RESTRICT` либо поведение по умолчанию без каскадного удаления истории. Словарный контент деактивируется через `is_active`; пользовательские попытки не удаляются вместе с ним.

## Индексы для основных запросов

- `daily_batch (user_id, learning_language, local_date)` — уникальный индекс уже покрывает поиск партии.
- `practice_session (daily_batch_id, created_at DESC)` — список сессий дня.
- `card_presentation (daily_batch_id, presented_at)` и уникальный `(daily_batch_id, vocabulary_item_id)` — использованная квота и исключение повторов.
- `answer_assessment (assessed_at)` и `difficulty_rating (answer_assessment_id)` — история и агрегации.
- `card_presentation (vocabulary_item_id)` плюс FK к партии/сессии — прогресс по слову и выборка попыток пользователя по языку/CEFR через партию.
- `vocabulary_item (learning_language, cefr_level, is_active, part_of_speech)` — выдача контента; `vocabulary_item_tag (tag_id, vocabulary_item_id)` — фильтры по тегу.

Окончательный набор индексов следует проверить на реальных запросах и объёме данных; не добавлять индексы на каждое поле заранее.

## Расчёт прогресса и хранение истории

Источником прогресса служат `answer_assessment` и, для среднего уровня сложности, связанные `difficulty_rating`. За успешную попытку считаются `exact` и `near`; неуспешная — `incorrect`. Периоды day/week/month вычисляются по часовому поясу приложения, а границы переводятся в UTC для фильтрации `assessed_at`. Для истории сохранять попытки, а не изменяемые сводные счётчики; материализованные представления можно добавить при доказанной необходимости.

Идентичность прогресса по слову: пользователь, язык обучения, CEFR уровня партии и слово. Текущая формула приоритета (Beta(1,1), веса `0.50/0.30/0.20`, окно давности 7 дней и исследовательский выбор `0.20`) описана в политике оценки. Сводные значения можно вычислять из попыток; не принимать их от клиента. В будущем таблица агрегатов допускается как производная проекция с возможностью полного пересчёта.

## Миграции и открытые решения

Миграции схемы вести через Liquibase. Начальные настройки и тестовые словари загружать отдельно от миграций структуры; тестовые данные должны быть повторяемыми. Хранить идентификаторы внешнего пользователя в типе, совместимом с контрактом хост-приложения.

Перед реализацией остаётся согласовать: формат `user_id`; словарь допустимых кодов части речи; авторитетный источник часового пояса и допустимость его изменения между запросами одного дня; сроки хранения и удаление пользовательской истории; ведётся ли отдельный audit trail для административных изменений настроек. При смене часового пояса в течение календарного дня правила выбора `local_date` должны быть зафиксированы хост-приложением.
