--liquibase formatted sql

-- Bootstrap changelog for the Decks database.
-- Run ONCE per database as a PostgreSQL superuser (or a role with CREATEROLE
-- and ownership of the target database). It creates the login roles and
-- schemas that all later migrations rely on. Re-running it is safe: role
-- creation is idempotent and only the password changesets run again.
--
-- Roles:
--   decks_migrator - LOGIN, owns schemas "decks" and "liquibase"; runs all
--                    schema migrations after bootstrap. No superuser rights.
--   decks_app      - LOGIN, runtime role for the backend; DML only, cannot
--                    create, alter or drop objects.
--
-- Required changelog parameters (pass as environment variables or -D):
--   decks_migrator_password, decks_app_password

--changeset decks:bootstrap-001-create-migrator-role splitStatements:false
--comment: Migration role; owns Decks schema objects. Idempotent because roles are cluster-wide.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'decks_migrator') THEN
        CREATE ROLE decks_migrator
            LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS INHERIT;
    END IF;
END
$$;
--rollback DROP ROLE IF EXISTS decks_migrator;

--changeset decks:bootstrap-002-create-app-role splitStatements:false
--comment: Runtime role for the backend; data access only.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'decks_app') THEN
        CREATE ROLE decks_app
            LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS INHERIT;
    END IF;
END
$$;
--rollback DROP ROLE IF EXISTS decks_app;

--changeset decks:bootstrap-003-set-migrator-password runAlways:true runOnChange:true
--comment: Re-applied on every bootstrap run so the password can be rotated by re-running bootstrap.
ALTER ROLE decks_migrator WITH PASSWORD $pwd$${decks_migrator_password}$pwd$;
--rollback empty

--changeset decks:bootstrap-004-set-app-password runAlways:true runOnChange:true
ALTER ROLE decks_app WITH PASSWORD $pwd$${decks_app_password}$pwd$;
--rollback empty

--changeset decks:bootstrap-005-database-privileges splitStatements:false
--comment: Only the Decks roles (and superusers) may connect to this database.
DO $$
BEGIN
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO decks_migrator', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO decks_app', current_database());
END
$$;
--rollback DO $$ BEGIN EXECUTE format('REVOKE ALL ON DATABASE %I FROM decks_migrator, decks_app', current_database()); EXECUTE format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO PUBLIC', current_database()); END $$;

--changeset decks:bootstrap-006-lock-down-public-schema
--comment: PostgreSQL < 15 lets every role create objects in "public"; remove that everywhere.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
--rollback empty

--changeset decks:bootstrap-007-create-schemas
--comment: "decks" holds application tables; "liquibase" holds migration tracking tables, kept apart so app grants never reach them.
CREATE SCHEMA IF NOT EXISTS decks AUTHORIZATION decks_migrator;
CREATE SCHEMA IF NOT EXISTS liquibase AUTHORIZATION decks_migrator;
REVOKE ALL ON SCHEMA decks FROM PUBLIC;
REVOKE ALL ON SCHEMA liquibase FROM PUBLIC;
--rollback DROP SCHEMA IF EXISTS liquibase;
--rollback DROP SCHEMA IF EXISTS decks;

--changeset decks:bootstrap-008-app-privileges
--comment: decks_app gets DML on every table decks_migrator creates in "decks". No DELETE: content is deactivated via is_active and practice history is never deleted by the app.
GRANT USAGE ON SCHEMA decks TO decks_app;
ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks
    GRANT SELECT, INSERT, UPDATE ON TABLES TO decks_app;
ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks
    GRANT USAGE, SELECT ON SEQUENCES TO decks_app;
ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks
    GRANT EXECUTE ON FUNCTIONS TO decks_app;
--rollback ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks REVOKE EXECUTE ON FUNCTIONS FROM decks_app;
--rollback ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks GRANT EXECUTE ON FUNCTIONS TO PUBLIC;
--rollback ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks REVOKE USAGE, SELECT ON SEQUENCES FROM decks_app;
--rollback ALTER DEFAULT PRIVILEGES FOR ROLE decks_migrator IN SCHEMA decks REVOKE SELECT, INSERT, UPDATE ON TABLES FROM decks_app;
--rollback REVOKE USAGE ON SCHEMA decks FROM decks_app;

--changeset decks:bootstrap-009-role-defaults
--comment: Resolve unqualified names to "decks"; bound runaway statements and idle transactions for the app.
ALTER ROLE decks_migrator SET search_path = decks;
ALTER ROLE decks_app SET search_path = decks;
ALTER ROLE decks_app SET idle_in_transaction_session_timeout = '60s';
ALTER ROLE decks_migrator SET lock_timeout = '10s';
--rollback ALTER ROLE decks_migrator RESET lock_timeout;
--rollback ALTER ROLE decks_app RESET idle_in_transaction_session_timeout;
--rollback ALTER ROLE decks_app RESET search_path;
--rollback ALTER ROLE decks_migrator RESET search_path;
