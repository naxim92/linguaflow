# Decks — implementation plan

**Status:** `DRAFT`

This packet records design only. The user requested documentation, not application implementation. Do not start implementation from this plan.

## Repository findings

- The repository currently contains project/workflow Markdown documentation and no application source tree or established runtime/build commands.
- `CLAUDE.md` and `docs/ai-workflow/README.md` define a design packet and explicit user review gate before implementation.
- The proposed Python/FastAPI backend, React/TypeScript/Vite frontend, PostgreSQL, Liquibase, and Docker packaging are design choices; they are not existing repository conventions.

## Documentation deliverables

- [x] `brief.md` records user problem, intended outcome, scope, and exclusions.
- [x] `spec.md` records behavior, boundaries, data, comparison, daily quota, progress, acceptance criteria, and open decisions.
- [x] `backend.md` records API/backend responsibilities, persistence, migrations, configuration, and observability.
- [x] `frontend.md` records the web interaction, API boundary, state behavior, and accessibility expectations.
- [x] `decisions.md` records agreed product and architecture decisions.

## Future implementation planning tasks

These tasks are placeholders for a later approved implementation plan, not authorization to implement now.

1. Resolve the open decisions in `decisions.md`, particularly scheduling weights and daily timezone.
2. Inspect and agree on the initial repository layout and local Docker Compose experience.
3. Design the versioned API schemas and PostgreSQL data model against `spec.md`.
4. Implement migrations, reproducible development seed data, and the backend API.
5. Implement the separate web client against the API contract.
6. Define agreed checks for the acceptance criteria and package backend/frontend images.

## Handoff gate

**Current state:** `DRAFT` — documentation is available for review. No implementation approval is implied. After review and closure of blocking decisions, update this packet to `READY FOR REVIEW`; only after explicit user approval may the implementation plan become `READY FOR CLAUDE`.
