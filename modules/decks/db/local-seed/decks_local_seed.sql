-- Local development seed for Decks (docs/modules/decks/local-seed-handoff.md).
--
-- NOT production content, NOT a Liquibase changelog (D-013) and NOT the
-- rollback-only pytest fixture (modules/decks/tests/fixtures/postgres/decks_test_seed.sql).
-- Applied by load_local_seed.py in one transaction to an already migrated
-- database, as the runtime role decks_app (SELECT/INSERT/UPDATE, no DELETE).
--
-- Re-runnable: every row has a stable identifier (tags additionally the
-- natural key (learning_language, tag_key)); re-running upserts the same
-- values and rewrites rows that drifted from this file. Unchanged rows are
-- not touched, so updated_at stays stable.
--
-- Content: learning languages "en" and "tr", CEFR A1, five verbs and five
-- nouns each, accepted answers in interface locale "ru-RU", every item tagged
-- "basic" (one tag per learning language).

------------------------------------------------------------------------------
-- Settings: the single decks_settings row required by GET /health/ready.
------------------------------------------------------------------------------

INSERT INTO decks.decks_settings AS s (
    id, daily_word_limit, near_threshold_percent,
    mastery_weight, difficulty_weight, recency_weight,
    exploration_probability, policy_version
) VALUES (1, 10, 20.00, 0.7000, 0.3000, 0.0000, 0.0000, 'local-seed-v1')
ON CONFLICT (id) DO UPDATE SET
    daily_word_limit        = EXCLUDED.daily_word_limit,
    near_threshold_percent  = EXCLUDED.near_threshold_percent,
    mastery_weight          = EXCLUDED.mastery_weight,
    difficulty_weight       = EXCLUDED.difficulty_weight,
    recency_weight          = EXCLUDED.recency_weight,
    exploration_probability = EXCLUDED.exploration_probability,
    policy_version          = EXCLUDED.policy_version,
    updated_at              = now()
WHERE (s.daily_word_limit, s.near_threshold_percent, s.mastery_weight, s.difficulty_weight,
       s.recency_weight, s.exploration_probability, s.policy_version)
      IS DISTINCT FROM
      (EXCLUDED.daily_word_limit, EXCLUDED.near_threshold_percent, EXCLUDED.mastery_weight,
       EXCLUDED.difficulty_weight, EXCLUDED.recency_weight, EXCLUDED.exploration_probability,
       EXCLUDED.policy_version);

------------------------------------------------------------------------------
-- Tags: "basic" per learning language. Conflicts resolve on the natural key,
-- so an existing (language, "basic") tag is reused whatever its id.
------------------------------------------------------------------------------

INSERT INTO decks.vocabulary_tag AS t (id, learning_language, tag_key, display_name) VALUES
    ('d0000000-0000-4000-8000-000000000101', 'en', 'basic', 'Basic'),
    ('d0000000-0000-4000-8000-000000000102', 'tr', 'basic', 'Basic')
ON CONFLICT ON CONSTRAINT vocabulary_tag_language_key_uq DO UPDATE SET
    display_name = EXCLUDED.display_name
WHERE t.display_name IS DISTINCT FROM EXCLUDED.display_name;

------------------------------------------------------------------------------
-- Vocabulary items.
------------------------------------------------------------------------------

INSERT INTO decks.vocabulary_item AS i (id, learning_language, cefr_level, lemma, part_of_speech, is_active) VALUES
    -- en verbs
    ('d0000000-0000-4000-8000-000000000201', 'en', 'A1', 'be',     'verb', true),
    ('d0000000-0000-4000-8000-000000000202', 'en', 'A1', 'have',   'verb', true),
    ('d0000000-0000-4000-8000-000000000203', 'en', 'A1', 'do',     'verb', true),
    ('d0000000-0000-4000-8000-000000000204', 'en', 'A1', 'go',     'verb', true),
    ('d0000000-0000-4000-8000-000000000205', 'en', 'A1', 'come',   'verb', true),
    -- en nouns
    ('d0000000-0000-4000-8000-000000000206', 'en', 'A1', 'person', 'noun', true),
    ('d0000000-0000-4000-8000-000000000207', 'en', 'A1', 'day',    'noun', true),
    ('d0000000-0000-4000-8000-000000000208', 'en', 'A1', 'water',  'noun', true),
    ('d0000000-0000-4000-8000-000000000209', 'en', 'A1', 'house',  'noun', true),
    ('d0000000-0000-4000-8000-000000000210', 'en', 'A1', 'book',   'noun', true),
    -- tr verbs
    ('d0000000-0000-4000-8000-000000000301', 'tr', 'A1', 'olmak',  'verb', true),
    ('d0000000-0000-4000-8000-000000000302', 'tr', 'A1', 'yapmak', 'verb', true),
    ('d0000000-0000-4000-8000-000000000303', 'tr', 'A1', 'gitmek', 'verb', true),
    ('d0000000-0000-4000-8000-000000000304', 'tr', 'A1', 'gelmek', 'verb', true),
    ('d0000000-0000-4000-8000-000000000305', 'tr', 'A1', 'yemek',  'verb', true),
    -- tr nouns
    ('d0000000-0000-4000-8000-000000000306', 'tr', 'A1', 'kişi',   'noun', true),
    ('d0000000-0000-4000-8000-000000000307', 'tr', 'A1', 'gün',    'noun', true),
    ('d0000000-0000-4000-8000-000000000308', 'tr', 'A1', 'su',     'noun', true),
    ('d0000000-0000-4000-8000-000000000309', 'tr', 'A1', 'ev',     'noun', true),
    ('d0000000-0000-4000-8000-000000000310', 'tr', 'A1', 'kitap',  'noun', true)
ON CONFLICT (id) DO UPDATE SET
    learning_language = EXCLUDED.learning_language,
    cefr_level        = EXCLUDED.cefr_level,
    lemma             = EXCLUDED.lemma,
    part_of_speech    = EXCLUDED.part_of_speech,
    is_active         = EXCLUDED.is_active,
    updated_at        = now()
WHERE (i.learning_language, i.cefr_level, i.lemma, i.part_of_speech, i.is_active)
      IS DISTINCT FROM
      (EXCLUDED.learning_language, EXCLUDED.cefr_level, EXCLUDED.lemma, EXCLUDED.part_of_speech,
       EXCLUDED.is_active);

------------------------------------------------------------------------------
-- Item ↔ "basic" tag links; the tag is looked up by its natural key.
------------------------------------------------------------------------------

INSERT INTO decks.vocabulary_item_tag (vocabulary_item_id, tag_id)
SELECT i.id, t.id
FROM decks.vocabulary_item i
JOIN decks.vocabulary_tag t
  ON t.learning_language = i.learning_language AND t.tag_key = 'basic'
WHERE i.id IN (
    'd0000000-0000-4000-8000-000000000201', 'd0000000-0000-4000-8000-000000000202',
    'd0000000-0000-4000-8000-000000000203', 'd0000000-0000-4000-8000-000000000204',
    'd0000000-0000-4000-8000-000000000205', 'd0000000-0000-4000-8000-000000000206',
    'd0000000-0000-4000-8000-000000000207', 'd0000000-0000-4000-8000-000000000208',
    'd0000000-0000-4000-8000-000000000209', 'd0000000-0000-4000-8000-000000000210',
    'd0000000-0000-4000-8000-000000000301', 'd0000000-0000-4000-8000-000000000302',
    'd0000000-0000-4000-8000-000000000303', 'd0000000-0000-4000-8000-000000000304',
    'd0000000-0000-4000-8000-000000000305', 'd0000000-0000-4000-8000-000000000306',
    'd0000000-0000-4000-8000-000000000307', 'd0000000-0000-4000-8000-000000000308',
    'd0000000-0000-4000-8000-000000000309', 'd0000000-0000-4000-8000-000000000310'
)
ON CONFLICT ON CONSTRAINT vocabulary_item_tag_pk DO NOTHING;

------------------------------------------------------------------------------
-- Accepted answers, interface locale ru-RU. Answer id = item number + variant.
------------------------------------------------------------------------------

INSERT INTO decks.accepted_answer AS a (id, vocabulary_item_id, interface_locale, answer_text) VALUES
    -- en
    ('d0000000-0000-4000-8000-000000020101', 'd0000000-0000-4000-8000-000000000201', 'ru-RU', 'быть'),
    ('d0000000-0000-4000-8000-000000020201', 'd0000000-0000-4000-8000-000000000202', 'ru-RU', 'иметь'),
    ('d0000000-0000-4000-8000-000000020301', 'd0000000-0000-4000-8000-000000000203', 'ru-RU', 'делать'),
    ('d0000000-0000-4000-8000-000000020401', 'd0000000-0000-4000-8000-000000000204', 'ru-RU', 'идти'),
    ('d0000000-0000-4000-8000-000000020402', 'd0000000-0000-4000-8000-000000000204', 'ru-RU', 'ехать'),
    ('d0000000-0000-4000-8000-000000020501', 'd0000000-0000-4000-8000-000000000205', 'ru-RU', 'приходить'),
    ('d0000000-0000-4000-8000-000000020502', 'd0000000-0000-4000-8000-000000000205', 'ru-RU', 'приезжать'),
    ('d0000000-0000-4000-8000-000000020601', 'd0000000-0000-4000-8000-000000000206', 'ru-RU', 'человек'),
    ('d0000000-0000-4000-8000-000000020701', 'd0000000-0000-4000-8000-000000000207', 'ru-RU', 'день'),
    ('d0000000-0000-4000-8000-000000020801', 'd0000000-0000-4000-8000-000000000208', 'ru-RU', 'вода'),
    ('d0000000-0000-4000-8000-000000020901', 'd0000000-0000-4000-8000-000000000209', 'ru-RU', 'дом'),
    ('d0000000-0000-4000-8000-000000021001', 'd0000000-0000-4000-8000-000000000210', 'ru-RU', 'книга'),
    -- tr
    ('d0000000-0000-4000-8000-000000030101', 'd0000000-0000-4000-8000-000000000301', 'ru-RU', 'быть'),
    ('d0000000-0000-4000-8000-000000030102', 'd0000000-0000-4000-8000-000000000301', 'ru-RU', 'становиться'),
    ('d0000000-0000-4000-8000-000000030201', 'd0000000-0000-4000-8000-000000000302', 'ru-RU', 'делать'),
    ('d0000000-0000-4000-8000-000000030301', 'd0000000-0000-4000-8000-000000000303', 'ru-RU', 'идти'),
    ('d0000000-0000-4000-8000-000000030302', 'd0000000-0000-4000-8000-000000000303', 'ru-RU', 'ехать'),
    ('d0000000-0000-4000-8000-000000030401', 'd0000000-0000-4000-8000-000000000304', 'ru-RU', 'приходить'),
    ('d0000000-0000-4000-8000-000000030402', 'd0000000-0000-4000-8000-000000000304', 'ru-RU', 'приезжать'),
    ('d0000000-0000-4000-8000-000000030501', 'd0000000-0000-4000-8000-000000000305', 'ru-RU', 'есть'),
    ('d0000000-0000-4000-8000-000000030601', 'd0000000-0000-4000-8000-000000000306', 'ru-RU', 'человек'),
    ('d0000000-0000-4000-8000-000000030701', 'd0000000-0000-4000-8000-000000000307', 'ru-RU', 'день'),
    ('d0000000-0000-4000-8000-000000030801', 'd0000000-0000-4000-8000-000000000308', 'ru-RU', 'вода'),
    ('d0000000-0000-4000-8000-000000030901', 'd0000000-0000-4000-8000-000000000309', 'ru-RU', 'дом'),
    ('d0000000-0000-4000-8000-000000031001', 'd0000000-0000-4000-8000-000000000310', 'ru-RU', 'книга')
ON CONFLICT (id) DO UPDATE SET
    vocabulary_item_id = EXCLUDED.vocabulary_item_id,
    interface_locale   = EXCLUDED.interface_locale,
    answer_text        = EXCLUDED.answer_text
WHERE (a.vocabulary_item_id, a.interface_locale, a.answer_text)
      IS DISTINCT FROM
      (EXCLUDED.vocabulary_item_id, EXCLUDED.interface_locale, EXCLUDED.answer_text);
