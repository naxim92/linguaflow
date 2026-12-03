--liquibase formatted sql

-- Initial Decks schema, derived from docs/modules/decks/database-schema.md.
-- Objects are created in the role's default schema ("decks"); the schema is
-- created by the bootstrap changelog and owned by decks_migrator.
-- All practice/history foreign keys use ON DELETE RESTRICT: history is never
-- removed together with content.

------------------------------------------------------------------------------
-- Vocabulary content
------------------------------------------------------------------------------

--changeset decks:0001-01-create-vocabulary-item
CREATE TABLE vocabulary_item (
    id                UUID        NOT NULL DEFAULT gen_random_uuid(),
    learning_language TEXT        NOT NULL,
    cefr_level        TEXT        NOT NULL,
    lemma             TEXT        NOT NULL,
    part_of_speech    TEXT        NOT NULL,
    is_active         BOOLEAN     NOT NULL DEFAULT true,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT vocabulary_item_pk PRIMARY KEY (id),
    CONSTRAINT vocabulary_item_cefr_level_ck
        CHECK (cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')),
    CONSTRAINT vocabulary_item_lemma_not_blank_ck CHECK (lemma <> '')
);
COMMENT ON TABLE vocabulary_item IS 'Word to practice. No uniqueness on lemma: homonyms and different parts of speech are separate items.';
COMMENT ON COLUMN vocabulary_item.learning_language IS 'BCP 47 language tag, e.g. en, sr-Latn.';
COMMENT ON COLUMN vocabulary_item.part_of_speech IS 'Code from an extensible dictionary (noun, verb, ...); intentionally not a PostgreSQL ENUM.';
COMMENT ON COLUMN vocabulary_item.is_active IS 'Content is deactivated, never deleted, so practice history stays intact.';
CREATE INDEX vocabulary_item_selection_ix
    ON vocabulary_item (learning_language, cefr_level, is_active, part_of_speech);
--rollback DROP TABLE vocabulary_item;

--changeset decks:0001-02-create-accepted-answer
CREATE TABLE accepted_answer (
    id                 UUID        NOT NULL DEFAULT gen_random_uuid(),
    vocabulary_item_id UUID        NOT NULL,
    interface_locale   TEXT        NOT NULL,
    answer_text        TEXT        NOT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT accepted_answer_pk PRIMARY KEY (id),
    CONSTRAINT accepted_answer_vocabulary_item_fk FOREIGN KEY (vocabulary_item_id)
        REFERENCES vocabulary_item (id) ON DELETE RESTRICT,
    CONSTRAINT accepted_answer_text_not_blank_ck CHECK (answer_text <> '')
);
COMMENT ON TABLE accepted_answer IS 'Accepted translations of a vocabulary item per interface locale; several variants per item/locale are allowed.';
CREATE INDEX accepted_answer_item_locale_ix
    ON accepted_answer (vocabulary_item_id, interface_locale);
--rollback DROP TABLE accepted_answer;

--changeset decks:0001-03-create-vocabulary-tag
CREATE TABLE vocabulary_tag (
    id                UUID NOT NULL DEFAULT gen_random_uuid(),
    learning_language TEXT NOT NULL,
    tag_key           TEXT NOT NULL,
    display_name      TEXT NOT NULL,
    CONSTRAINT vocabulary_tag_pk PRIMARY KEY (id),
    CONSTRAINT vocabulary_tag_language_key_uq UNIQUE (learning_language, tag_key)
);
--rollback DROP TABLE vocabulary_tag;

--changeset decks:0001-04-create-vocabulary-item-tag
CREATE TABLE vocabulary_item_tag (
    vocabulary_item_id UUID NOT NULL,
    tag_id             UUID NOT NULL,
    CONSTRAINT vocabulary_item_tag_pk PRIMARY KEY (vocabulary_item_id, tag_id),
    CONSTRAINT vocabulary_item_tag_item_fk FOREIGN KEY (vocabulary_item_id)
        REFERENCES vocabulary_item (id) ON DELETE RESTRICT,
    CONSTRAINT vocabulary_item_tag_tag_fk FOREIGN KEY (tag_id)
        REFERENCES vocabulary_tag (id) ON DELETE RESTRICT
);
CREATE INDEX vocabulary_item_tag_tag_ix ON vocabulary_item_tag (tag_id, vocabulary_item_id);
--rollback DROP TABLE vocabulary_item_tag;

------------------------------------------------------------------------------
-- Settings
------------------------------------------------------------------------------

--changeset decks:0001-05-create-decks-settings
CREATE TABLE decks_settings (
    id                      SMALLINT     NOT NULL DEFAULT 1,
    daily_word_limit        INTEGER      NOT NULL,
    near_threshold_percent  NUMERIC(5,2) NOT NULL,
    mastery_weight          NUMERIC(5,4) NOT NULL,
    difficulty_weight       NUMERIC(5,4) NOT NULL,
    recency_weight          NUMERIC(5,4) NOT NULL,
    exploration_probability NUMERIC(5,4) NOT NULL,
    policy_version          TEXT         NOT NULL,
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT decks_settings_pk PRIMARY KEY (id),
    CONSTRAINT decks_settings_singleton_ck CHECK (id = 1),
    CONSTRAINT decks_settings_daily_word_limit_ck CHECK (daily_word_limit > 0),
    CONSTRAINT decks_settings_near_threshold_ck
        CHECK (near_threshold_percent BETWEEN 0 AND 100),
    CONSTRAINT decks_settings_mastery_weight_ck CHECK (mastery_weight BETWEEN 0 AND 1),
    CONSTRAINT decks_settings_difficulty_weight_ck CHECK (difficulty_weight BETWEEN 0 AND 1),
    CONSTRAINT decks_settings_recency_weight_ck CHECK (recency_weight BETWEEN 0 AND 1),
    CONSTRAINT decks_settings_weights_sum_ck
        CHECK (mastery_weight + difficulty_weight + recency_weight = 1),
    CONSTRAINT decks_settings_exploration_probability_ck
        CHECK (exploration_probability BETWEEN 0 AND 1)
);
COMMENT ON TABLE decks_settings IS 'Single-row module policy. Values are loaded separately from schema migrations.';
--rollback DROP TABLE decks_settings;

------------------------------------------------------------------------------
-- Practice and history
------------------------------------------------------------------------------

--changeset decks:0001-06-create-daily-batch
CREATE TABLE daily_batch (
    id                  UUID        NOT NULL DEFAULT gen_random_uuid(),
    user_id             TEXT        NOT NULL,
    learning_language   TEXT        NOT NULL,
    local_date          DATE        NOT NULL,
    timezone            TEXT        NOT NULL,
    cefr_level          TEXT        NOT NULL,
    word_limit_snapshot INTEGER     NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT daily_batch_pk PRIMARY KEY (id),
    CONSTRAINT daily_batch_user_language_date_uq
        UNIQUE (user_id, learning_language, local_date),
    CONSTRAINT daily_batch_cefr_level_ck
        CHECK (cefr_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')),
    CONSTRAINT daily_batch_word_limit_snapshot_ck CHECK (word_limit_snapshot > 0)
);
COMMENT ON TABLE daily_batch IS 'Daily unique-word quota per (user, learning language, local date). CEFR level and limit are frozen at creation.';
COMMENT ON COLUMN daily_batch.user_id IS 'Trusted external user identifier from the host application.';
COMMENT ON COLUMN daily_batch.timezone IS 'IANA time zone used to compute local_date.';
--rollback DROP TABLE daily_batch;

--changeset decks:0001-07-create-practice-session
CREATE TABLE practice_session (
    id               UUID        NOT NULL DEFAULT gen_random_uuid(),
    daily_batch_id   UUID        NOT NULL,
    interface_locale TEXT        NOT NULL,
    status           TEXT        NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at     TIMESTAMPTZ,
    CONSTRAINT practice_session_pk PRIMARY KEY (id),
    -- Target for the composite FK from card_presentation (session belongs to the batch).
    CONSTRAINT practice_session_id_batch_uq UNIQUE (id, daily_batch_id),
    CONSTRAINT practice_session_daily_batch_fk FOREIGN KEY (daily_batch_id)
        REFERENCES daily_batch (id) ON DELETE RESTRICT,
    CONSTRAINT practice_session_status_ck
        CHECK (status IN ('active', 'complete', 'abandoned'))
);
CREATE INDEX practice_session_batch_created_ix
    ON practice_session (daily_batch_id, created_at DESC);
--rollback DROP TABLE practice_session;

--changeset decks:0001-08-create-session-tag-filter
CREATE TABLE session_tag_filter (
    session_id UUID NOT NULL,
    tag_id     UUID NOT NULL,
    CONSTRAINT session_tag_filter_pk PRIMARY KEY (session_id, tag_id),
    CONSTRAINT session_tag_filter_session_fk FOREIGN KEY (session_id)
        REFERENCES practice_session (id) ON DELETE RESTRICT,
    CONSTRAINT session_tag_filter_tag_fk FOREIGN KEY (tag_id)
        REFERENCES vocabulary_tag (id) ON DELETE RESTRICT
);
COMMENT ON TABLE session_tag_filter IS 'Tag filter of a session; no rows means no tag filter.';
--rollback DROP TABLE session_tag_filter;

--changeset decks:0001-09-create-session-pos-filter
CREATE TABLE session_pos_filter (
    session_id     UUID NOT NULL,
    part_of_speech TEXT NOT NULL,
    CONSTRAINT session_pos_filter_pk PRIMARY KEY (session_id, part_of_speech),
    CONSTRAINT session_pos_filter_session_fk FOREIGN KEY (session_id)
        REFERENCES practice_session (id) ON DELETE RESTRICT
);
COMMENT ON TABLE session_pos_filter IS 'Part-of-speech filter of a session; no rows means no part-of-speech filter.';
--rollback DROP TABLE session_pos_filter;

--changeset decks:0001-10-create-card-presentation
CREATE TABLE card_presentation (
    id                 UUID        NOT NULL DEFAULT gen_random_uuid(),
    daily_batch_id     UUID        NOT NULL,
    session_id         UUID        NOT NULL,
    vocabulary_item_id UUID        NOT NULL,
    ordinal            INTEGER     NOT NULL,
    presented_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT card_presentation_pk PRIMARY KEY (id),
    CONSTRAINT card_presentation_batch_item_uq UNIQUE (daily_batch_id, vocabulary_item_id),
    CONSTRAINT card_presentation_session_ordinal_uq UNIQUE (session_id, ordinal),
    CONSTRAINT card_presentation_daily_batch_fk FOREIGN KEY (daily_batch_id)
        REFERENCES daily_batch (id) ON DELETE RESTRICT,
    -- Composite FK guarantees the session belongs to the same daily batch.
    CONSTRAINT card_presentation_session_fk FOREIGN KEY (session_id, daily_batch_id)
        REFERENCES practice_session (id, daily_batch_id) ON DELETE RESTRICT,
    CONSTRAINT card_presentation_vocabulary_item_fk FOREIGN KEY (vocabulary_item_id)
        REFERENCES vocabulary_item (id) ON DELETE RESTRICT,
    CONSTRAINT card_presentation_ordinal_ck CHECK (ordinal > 0)
);
COMMENT ON TABLE card_presentation IS 'A row consumes one slot of the daily quota, even before an answer is submitted. Source of truth for quota usage.';
CREATE INDEX card_presentation_batch_presented_ix
    ON card_presentation (daily_batch_id, presented_at);
CREATE INDEX card_presentation_vocabulary_item_ix
    ON card_presentation (vocabulary_item_id);
--rollback DROP TABLE card_presentation;

--changeset decks:0001-11-create-answer-assessment
CREATE TABLE answer_assessment (
    id                        UUID         NOT NULL DEFAULT gen_random_uuid(),
    card_presentation_id      UUID         NOT NULL,
    idempotency_key           TEXT         NOT NULL,
    request_hash              TEXT         NOT NULL,
    submitted_answer          TEXT         NOT NULL,
    outcome                   TEXT         NOT NULL,
    edit_distance             INTEGER      NOT NULL,
    error_percent             NUMERIC(7,4) NOT NULL,
    accepted_answer_id        UUID,
    canonical_answer_snapshot TEXT         NOT NULL,
    threshold_snapshot        NUMERIC(5,2) NOT NULL,
    assessed_at               TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT answer_assessment_pk PRIMARY KEY (id),
    CONSTRAINT answer_assessment_card_presentation_uq UNIQUE (card_presentation_id),
    CONSTRAINT answer_assessment_idempotency_key_uq UNIQUE (idempotency_key),
    CONSTRAINT answer_assessment_card_presentation_fk FOREIGN KEY (card_presentation_id)
        REFERENCES card_presentation (id) ON DELETE RESTRICT,
    CONSTRAINT answer_assessment_accepted_answer_fk FOREIGN KEY (accepted_answer_id)
        REFERENCES accepted_answer (id) ON DELETE RESTRICT,
    CONSTRAINT answer_assessment_outcome_ck
        CHECK (outcome IN ('exact', 'near', 'incorrect')),
    CONSTRAINT answer_assessment_edit_distance_ck CHECK (edit_distance >= 0),
    CONSTRAINT answer_assessment_error_percent_ck CHECK (error_percent >= 0)
);
COMMENT ON TABLE answer_assessment IS 'At most one assessment per card. Snapshots keep history stable when content or settings change.';
COMMENT ON COLUMN answer_assessment.idempotency_key IS 'Globally unique; a replay is accepted only with the same request_hash.';
CREATE INDEX answer_assessment_assessed_at_ix ON answer_assessment (assessed_at);
--rollback DROP TABLE answer_assessment;

--changeset decks:0001-12-create-difficulty-rating
CREATE TABLE difficulty_rating (
    id                   UUID        NOT NULL DEFAULT gen_random_uuid(),
    answer_assessment_id UUID        NOT NULL,
    value                SMALLINT    NOT NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT difficulty_rating_pk PRIMARY KEY (id),
    -- The unique constraint also serves lookups by answer_assessment_id.
    CONSTRAINT difficulty_rating_answer_assessment_uq UNIQUE (answer_assessment_id),
    CONSTRAINT difficulty_rating_answer_assessment_fk FOREIGN KEY (answer_assessment_id)
        REFERENCES answer_assessment (id) ON DELETE RESTRICT,
    CONSTRAINT difficulty_rating_value_ck CHECK (value BETWEEN 1 AND 5)
);
COMMENT ON TABLE difficulty_rating IS 'Optional 1..5 rating, allowed only after an assessment exists; at most one per assessment.';
--rollback DROP TABLE difficulty_rating;
