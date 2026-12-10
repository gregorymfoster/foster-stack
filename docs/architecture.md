# How Foster Stack is built

## Layers

1. **Router** (`skills/foster-stack`). The one entry point. It reads the project's state, picks a base skill, and holds the rules that apply to all of them. It stays short.
2. **Base skills** (`skills/foster-*`). One job each: plan, architecture review, check-in, developer experience review, decisions, progress, fuzz and grill. Each works on its own, so a user can call it without the router.
3. **Worker rules** (`skills/foster-stack/worker.md`). Every agent the router or a coordinator starts reads this first, which carries the rules to agents that never loaded the router.
4. **Project state** (`docs/foster/` in each project the stack runs on): `plan.md`, `decisions.md` and `status.md`. Each file's format lives in exactly one skill; [the overview](../skills/foster-stack/references/state.md) lives with the router.

## How the skills fit together

- **foster-plan** sets the goal and the quality bar. Every other skill judges against that bar.
- **foster-progress** works the plan, and parks questions it can't answer in `decisions.md`.
- **foster-decisions** drains those questions when the user has a moment.
- **foster-checkin** reports on all three files plus the history.
- **foster-improve-arch** and **foster-devx** propose changes; accepted ones become milestones in the plan.
- **foster-grill** is how questions get put to the user. foster-plan and foster-decisions both ask its way.
- **foster-fuzz** is the check before a milestone with a user interface is called done. What it finds goes back into the plan.

## Adding to the stack

- Add a base skill only when a kind of work keeps going wrong without one. List it in the router's table.
- A skill names another skill in bold. The tests fail on a name that doesn't exist.
- New rule: prefer a test in `scripts/` over more prose.
- Simple is better here too. Before adding a file, a layer or a step, look for one to remove.

## Packaging

The repository root is one plugin. `plugin.json` is the source of truth; `scripts/sync_plugin.py` writes the marketplace files for Claude Code, Codex, Cursor and Grok Build. Skills reach each other by relative path (`../<name>/SKILL.md`), so they ship in the same plugin.
