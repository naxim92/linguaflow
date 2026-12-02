-- Controlled, test-only Decks data (D-013). NOT production content and NOT a
-- Liquibase changelog: it is loaded by the pytest fixture `decks_test_data`
-- inside the per-test transaction, which is always rolled back, so every test
-- starts from exactly this state.
--
-- Plain INSERTs on purpose: a duplicate-key error means the test database is
-- not in its freshly migrated state (someone committed data) and must be
-- recreated. Runs as decks_app (INSERT privilege only).
--
-- Keep the identifiers and values in sync with DecksTestData in
-- modules/decks/tests/conftest.py.
--
-- Context of the default test headers: learning language "ru", interface
-- locale "en-US", CEFR "B1".

INSERT INTO decks.decks_settings (
    id, daily_word_limit, near_threshold_percent,
    mastery_weight, difficulty_weight, recency_weight,
    exploration_probability, policy_version
) VALUES (1, 3, 20.00, 0.7000, 0.3000, 0.0000, 0.0000, 'test-policy-v1');

INSERT INTO decks.vocabulary_tag (id, learning_language, tag_key, display_name) VALUES
    ('00000000-0000-4000-a000-000000000101', 'ru', 'home',   'Home'),
    ('00000000-0000-4000-a000-000000000102', 'ru', 'travel', 'Travel'),
    ('00000000-0000-4000-a000-000000000103', 'sr-Latn', 'home', 'Home');

-- Eligible for the default context: four active B1 "ru" items (two nouns,
-- two verbs) across two tags; more than the daily limit of 3.
-- Not eligible: an A2 item, an inactive B1 item, and a B1 item in "sr-Latn".
INSERT INTO decks.vocabulary_item (id, learning_language, cefr_level, lemma, part_of_speech, is_active) VALUES
    ('00000000-0000-4000-a000-000000000201', 'ru',      'B1', 'дом',      'noun', true),
    ('00000000-0000-4000-a000-000000000202', 'ru',      'B1', 'поезд',    'noun', true),
    ('00000000-0000-4000-a000-000000000203', 'ru',      'B1', 'читать',   'verb', true),
    ('00000000-0000-4000-a000-000000000204', 'ru',      'B1', 'ехать',    'verb', true),
    ('00000000-0000-4000-a000-000000000205', 'ru',      'A2', 'кошка',    'noun', true),
    ('00000000-0000-4000-a000-000000000206', 'ru',      'B1', 'вокзал',   'noun', false),
    ('00000000-0000-4000-a000-000000000207', 'sr-Latn', 'B1', 'kuća',     'noun', true);

INSERT INTO decks.vocabulary_item_tag (vocabulary_item_id, tag_id) VALUES
    ('00000000-0000-4000-a000-000000000201', '00000000-0000-4000-a000-000000000101'),
    ('00000000-0000-4000-a000-000000000203', '00000000-0000-4000-a000-000000000101'),
    ('00000000-0000-4000-a000-000000000202', '00000000-0000-4000-a000-000000000102'),
    ('00000000-0000-4000-a000-000000000204', '00000000-0000-4000-a000-000000000102'),
    ('00000000-0000-4000-a000-000000000206', '00000000-0000-4000-a000-000000000102'),
    ('00000000-0000-4000-a000-000000000207', '00000000-0000-4000-a000-000000000103');

-- Non-empty canonical answers; several items have multiple accepted answers.
INSERT INTO decks.accepted_answer (id, vocabulary_item_id, interface_locale, answer_text) VALUES
    ('00000000-0000-4000-a000-000000000301', '00000000-0000-4000-a000-000000000201', 'en-US', 'house'),
    ('00000000-0000-4000-a000-000000000302', '00000000-0000-4000-a000-000000000201', 'en-US', 'home'),
    ('00000000-0000-4000-a000-000000000303', '00000000-0000-4000-a000-000000000202', 'en-US', 'train'),
    ('00000000-0000-4000-a000-000000000304', '00000000-0000-4000-a000-000000000203', 'en-US', 'to read'),
    ('00000000-0000-4000-a000-000000000305', '00000000-0000-4000-a000-000000000203', 'en-US', 'read'),
    ('00000000-0000-4000-a000-000000000306', '00000000-0000-4000-a000-000000000204', 'en-US', 'to go'),
    ('00000000-0000-4000-a000-000000000307', '00000000-0000-4000-a000-000000000204', 'en-US', 'to ride'),
    ('00000000-0000-4000-a000-000000000308', '00000000-0000-4000-a000-000000000205', 'en-US', 'cat'),
    ('00000000-0000-4000-a000-000000000309', '00000000-0000-4000-a000-000000000206', 'en-US', 'railway station'),
    ('00000000-0000-4000-a000-000000000310', '00000000-0000-4000-a000-000000000207', 'en-US', 'house');
