# How Foster Stack is built

## Layers

1. **Router** (`skills/foster-stack`). The one entry point. It reads the project's state, picks a playbook, and holds the rules that apply everywhere. It stays short: rules, a playbook table, and a list of base skills.
2. **Playbooks** (`skills/foster-stack/playbooks/*.md`). Ordered steps for one kind of work, copied into the agent's task list. A playbook names base skills and other playbooks in bold as steps. Playbooks are files inside the router, not skills, so they don't crowd an agent's skill list.
3. **Base skills** (`skills/foster-*`). Specialists a playbook calls as a step. Each one works on its own too, so a user can call it without the router.
4. **Worker rules** (`skills/foster-stack/worker.md`). Every agent the router or a coordinator starts reads this first, which carries the rules to agents that never loaded the router.
5. **Project state** (`docs/foster/` in each project the stack runs on). Mission, plan, decisions, handoff and the user's rulings. [The format](../skills/foster-stack/references/state.md) lives with the router.

## Adding to the stack

- New kind of work: add a playbook and a row in the router's table.
- New specialist that a playbook needs: add a base skill and list it in the router. Add one only when a playbook step keeps going wrong without it.
- New rule: prefer a test in `scripts/` over more prose. Prose goes in `references/principles.md` only when nothing can check it.
- Skills from other plugins (for example a check-in or architecture review skill) are called by name in a playbook, with a fallback for when they aren't installed.

## Packaging

The repository root is one plugin. `plugin.json` is the source of truth; `scripts/sync_plugin.py` writes the marketplace files for Claude Code, Codex, Cursor and Grok Build. Base skills reach each other by relative path (`../<name>/SKILL.md`), so they must ship in the same plugin.
