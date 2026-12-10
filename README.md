# Foster Stack

A workflow for running large software engineering projects with AI agents. One router skill picks a playbook for the work at hand, playbooks call a few base skills as steps, and each project keeps a small state folder so work carries across sessions, threads and agents, including a coordinator handing work to many of them.

Inspired by [pstack](https://github.com/cursor/plugins/tree/main/pstack).

## Skills

- `foster-stack`: the router. Reads `docs/foster/`, picks a playbook, and holds the rules that apply everywhere. Playbooks: set up, make progress, pickup, pause safely, beat down bloat, check in.
- `foster-verify`: proves a change works against the real thing.
- `foster-debloat`: finds and safely cuts what code, docs or instructions don't need.
- `foster-handoff`: writes and reads the handoff between sessions and agents.

How the pieces fit: [docs/architecture.md](docs/architecture.md).

## Install

**Claude Code**

```
/plugin marketplace add gregorymfoster/foster-stack
/plugin install foster-stack@foster-stack
```

**Codex**

```bash
codex plugin marketplace add gregorymfoster/foster-stack
codex plugin add foster-stack@foster-stack
```

**Cursor**

```bash
mkdir -p ~/.cursor/plugins/local
ln -s "$(pwd)" ~/.cursor/plugins/local/foster-stack
```

Then run **Developer: Reload Window**.

**Any other agent**: copy or link each folder under `skills/` into `~/.agents/skills/`. Keep them side by side, because the router reaches the base skills by relative path.

## Use

In a project, invoke `foster-stack` (for example `/foster-stack make progress`). The first run sets up `docs/foster/`.

## Contributing

Changes go through pull requests. See [AGENTS.md](AGENTS.md).
