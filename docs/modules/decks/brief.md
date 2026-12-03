# Decks — brief

**Status:** `READY FOR CLAUDE`

## User and problem

Language learners need a repeatable way to recall vocabulary, check their answers, and focus future practice on words that are hard to remember.

## Desired outcome

The learner practices words in daily, resumable sessions. The system checks typed translations, records a self-reported difficulty rating, and uses both correctness and difficulty to prioritize future words.

## Initial scope

- One learner can use the module independently with a temporary fixed test identity.
- Learning language, interface locale, and CEFR level are supplied by global application context. For the first dataset the level is A1.
- The same backend serves the web client and can later serve other clients.
- PostgreSQL is the data store. Liquibase is the proposed schema migration tool; reproducible test data is separate from schema migrations.
- Proposed API stack: Python with FastAPI. Proposed web stack: React, TypeScript, and Vite.

## Out of scope

- Authentication, account management, and global user preferences.
- Creating or managing vocabulary content through an administrator UI.
- Importing or publishing production vocabulary datasets.
- Mobile clients and other future clients.
- Application-wide logging infrastructure implementation. Decks will use the shared structured logging interface when one exists.

## Success

The learner can complete and resume daily practice, see an answer assessment, rate recall difficulty, and later review recorded progress. Daily word quotas, comparison tolerance, target language, interface locale, CEFR level, tags, and parts of speech are handled according to the module specification.
