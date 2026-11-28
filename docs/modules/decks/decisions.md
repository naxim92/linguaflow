# Decks — decisions

**Status:** `DRAFT`

| ID | Decision | Rationale |
| --- | --- | --- |
| D-001 | Name the module and top-level domain model `Decks`. | Explicit user instruction. This does not mandate a physical table name. |
| D-002 | Keep authentication and global settings outside Decks; pass user identity, learning language, interface locale, and CEFR as application context. | Supports independent module operation now and shared application services later. |
| D-003 | Use a fixed temporary test identity for standalone development. | Allows a working single-user setup without implementing module-specific authentication. |
| D-004 | Keep one daily batch per user and learning language. | Interface locale and level must not create another daily allowance. |
| D-005 | Daily batch size is a shared quota of unique words across multiple sessions; filters are selected per session and default to none. | Supports session-level tuning while preventing additional quota from being gained by starting another session. |
| D-006 | Do not present a word more than once in the same user's daily batch. | Prevents duplicate exposure when starting another session that day. |
| D-007 | Freeze CEFR level in the daily batch at creation. | A global level change should affect future batches, not alter ongoing practice. |
| D-008 | Use interface locale for translation prompts; it is independent of learning language and may change. | Aligns prompts with the globally selected UI locale and supports multiple locales. |
| D-009 | Answer comparison ignores case only; whitespace, punctuation, and other characters remain significant. | Matches the agreed comma example and makes comparison predictable. |
| D-010 | Use configurable Levenshtein error percentage for yellow results; propose 20% initially, stored in PostgreSQL. | Gives a clear, replaceable typo policy adjustable without user settings. |
| D-011 | Both answer correctness and 1–5 learner difficulty rating affect future word priority. | Uses objective and self-reported recall signals together. |
| D-012 | Use Python/FastAPI for the proposed backend and React/TypeScript/Vite for web. | User approved these choices for the design. |
| D-013 | Use PostgreSQL; Liquibase is the proposed migration mechanism, with reproducible test-data loading kept separate from production content. | Makes schema changes controlled and test datasets reproducible. |
| D-014 | Use shared structured logging with multiple configurable destinations; Decks does not own sink configuration. | Makes logging uniform across future modules and avoids coupling to Elasticsearch or disk. |

## Open decisions

- Exact scheduling formula and the weights for correctness and difficulty.
- Which application-level timezone defines the calendar date for a daily batch.
- Whether an existing session may switch interface locale after a global locale change; current proposal is to keep its locale snapshot.
- Final API routes, payload schemas, and error codes.
