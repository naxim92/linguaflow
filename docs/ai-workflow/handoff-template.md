# Claude Code implementation handoff

Copy this prompt after the user approves the module packet. Replace `<module-path>` with its path, such as `docs/modules/<module-slug>`.

```text
Implement the approved module packet in this repository.

Read CLAUDE.md and docs/ai-workflow/README.md first. Then read all files under <module-path>/.
The approved source of truth is <module-path>/spec.md and <module-path>/implementation-plan.md.

Before editing:
- Inspect the current repository, branch, and working tree. Preserve unrelated and uncommitted changes.
- Confirm <module-path>/implementation-plan.md is marked READY FOR CLAUDE and report any conflict or blocking ambiguity.
- Summarize the first implementation task and the exact checks you will use.

Implement one task at a time from <module-path>/implementation-plan.md. Do not change product behavior, expand scope, or choose a new framework/infrastructure dependency without stopping for a decision.

After each task, run the agreed checks and report the commands and results. At the end, summarize files changed, acceptance criteria covered, checks run, and unresolved items. Do not claim checks passed unless they did.
```
