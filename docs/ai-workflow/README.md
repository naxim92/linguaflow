# AI-assisted module workflow

Use this same process for every functional module. The process is reusable; the module packet is specific to one functionality.

## Roles

- **Codex + user:** clarify the intended behavior, inspect the repository, make and record design decisions, and prepare an implementation-ready packet.
- **Claude Code:** implement the approved packet, run its agreed checks, and report evidence. It does not invent missing product behavior.
- **User:** makes product decisions, approves the design handoff, reviews the result, and decides when changes are ready to merge or release.

## Create a packet for a module

For each module, create `docs/modules/<module-slug>/` by copying the four files in `docs/ai-workflow/templates/`:

- `brief.md` — user, problem, desired outcome, and scope.
- `spec.md` — agreed behavior, boundaries, interfaces, data, failure cases, and acceptance criteria.
- `implementation-plan.md` — repository findings, ordered tasks, checks, and handoff gate.
- `decisions.md` — decisions affecting behavior or architecture, with rationale.

Use a short, stable slug for the functionality. Do not number modules. These files are the handoff source of truth; chat history is not a substitute for writing down accepted decisions.

## Working cycle

### 1. Discover and design in a Codex chat

Start from `new-chat-prompt.md`. Codex inspects the repository, then interviews the user about the desired functionality. Keep the discussion focused on a useful scope. Do not write application code during discovery/design.

### 2. Close design gaps

Before handoff, the packet should capture:

1. The user/problem and intended workflow.
2. In-scope and explicitly out-of-scope behavior.
3. Inputs, outputs, state/data ownership, and integrations.
4. Validation, authorization, and failure behavior where relevant.
5. Observable, verifiable acceptance criteria.
6. Open decisions, with a clear statement that none block implementation.
7. Small implementation tasks, each with a completion check.

Choose an in-process module or separately deployed service based on its responsibility, data ownership, and integration needs. Record the reason in `decisions.md`.

### 3. Review and approve the handoff

Codex marks the packet `READY FOR REVIEW`. The user reviews it. After explicit approval, set the implementation plan to `READY FOR CLAUDE` and start Claude Code with `handoff-template.md`, replacing `<module-path>` with the packet path.

### 4. Implement with Claude Code

Claude Code reads `CLAUDE.md` and the identified packet, checks repository conventions, then handles one small task at a time. It reports commands and actual check results. If implementation requires a change in behavior or scope, pause and update the packet with Codex/user before continuing.

### 5. Review and close the loop in Codex

Review the diff against the approved spec and acceptance criteria. Resolve correctness and security findings, update docs, and record design changes. Mark the packet `DONE` only when acceptance criteria and agreed checks are satisfied and review findings are resolved.

## Status vocabulary

- `DISCOVERY` — functionality has not been agreed.
- `DRAFT` — packet is being written; decisions may be open.
- `READY FOR REVIEW` — Codex believes the packet is complete; user review is next.
- `READY FOR CLAUDE` — user approved the packet; implementation may begin.
- `IN IMPLEMENTATION` — Claude Code is working through approved tasks.
- `IN REVIEW` — implementation is ready for Codex/user review.
- `DONE` — acceptance criteria and agreed checks are satisfied, and review findings are resolved.

## Tooling principle

Do not select CI/CD, cloud, database, framework, MCP servers, or paid security platforms just to complete this workflow. First inspect what exists and what the module needs. Add tools only when a concrete workflow requires them. Keep application architecture independent of Codex and Claude Code.
