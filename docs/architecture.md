# How Foster Stack is built

## Layers

1. **Router** (`skills/foster-stack`). The one entry point. It reads the project's state, picks a base skill, and holds the rules that apply to all of them. It stays short.
2. **Base skills** (`skills/foster-*`). One job each: plan, architecture review, quality measurement, check-in, developer experience review, decisions, progress, fuzz and grill. Each works on its own, so a user can call it without the router.
3. **The project's agent instruction file** (`AGENTS.md`, `CLAUDE.md` or the like, in each project the stack runs on). foster-plan adds a short block to it that points at the state folder and states the rules. Every agent that opens the project reads that file whatever started it, so the rules reach agents a coordinator spawns without anyone passing them along.
4. **Project state** (`docs/foster/` in each project the stack runs on): `plan.md`, `decisions.md` and `status.md`. Each file's format lives in exactly one skill; [the overview](../skills/foster-stack/references/state.md) lives with the router.

## How the skills fit together

- **foster-plan** sets the goal and the quality bar. Every other skill judges against that bar.
- **foster-progress** works the plan, and parks questions it can't answer in `decisions.md`.
- **foster-decisions** drains those questions when the user has a moment.
- **foster-checkin** reports on all three files plus the history.
- **foster-improve-arch** and **foster-devx** propose changes; accepted ones become milestones in the plan.
- **foster-measure** is the gauge, not the review: it scores the code on five pillars and keeps the trend. It reads foster-improve-arch's scan when there is one, and sends the ideas it raises to foster-improve-arch, foster-devx or foster-decisions.
- **foster-grill** is how questions get put to the user. foster-plan and foster-decisions both ask its way.
- **foster-fuzz** is the check before a milestone with a user interface is called done. What it finds goes back into the plan.

## Adding to the stack

- Add a base skill only when a kind of work keeps going wrong without one. List it in the router's table.
- A skill names another skill in bold. The tests fail on a name that doesn't exist, and on a link that leaves the skill's own folder.
- Keep descriptions short, with what the skill does first and "Use when" after. Agents load every description of every installed skill into each session, under a shared budget, and cut from the end.
- New rule: prefer a test in `scripts/` over more prose.
- Simple is better here too. Before adding a file, a layer or a step, look for one to remove.

## Packaging

The repository root is one plugin. `plugin.json` is the source of truth; `scripts/sync_plugin.py` writes the marketplace files for Claude Code, Codex, Cursor and Grok Build. Skills refer to each other by name and never link into another skill's folder, so each one still works when copied or uploaded alone.
