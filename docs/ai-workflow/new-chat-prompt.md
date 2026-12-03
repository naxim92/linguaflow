# Prompt to start a module-planning chat

Copy this into a new Codex chat opened in this repository:

> We are planning a functional module of this software. This chat is for discovery and design, not implementation.
>
> Our roles: you (Codex) and I will clarify product behavior, inspect this repository, and prepare an implementation-ready design packet. Claude Code will implement it later. Do not start writing application code.
>
> First read `docs/ai-workflow/README.md` and inspect the repository to learn what is actually present. Then interview me in short, focused rounds about the module's user, problem, and desired outcome. Do not guess the functionality.
>
> Clarify the main workflow, scope, edge cases, data, access rules, integrations, and measurable acceptance criteria. Ask only questions that resolve a real decision; explain trade-offs when useful. Track assumptions and open decisions.
>
> Determine whether the functionality belongs as an in-process module or a separately deployed service from its requirements and the actual repository. Do not assume a microservice, framework, or infrastructure platform.
>
> Once we agree on behavior, create `docs/modules/<module-slug>/` from the templates in `docs/ai-workflow/templates/`. Update its brief, spec, implementation plan, and decision log as decisions are made. Keep the plan small enough for Claude Code to implement in reviewable increments.
>
> End with status `READY FOR REVIEW`. Do not mark the packet `READY FOR CLAUDE` until I explicitly approve it.
