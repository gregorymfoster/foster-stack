# Foster Stack

A workflow for running large software engineering projects with AI agents. One router skill sends each request to one of nine base skills, and each project keeps a small state folder so work carries across sessions, threads and agents, including a coordinator handing work to many of them.

Its bias: simple is better. Agents overbuild, so every skill judges the work against a quality bar the user sets, and asks before scope or complexity grows.

Inspired by [pstack](https://github.com/cursor/plugins/tree/main/pstack).

## Skills

- `foster-stack`: the router. Reads `docs/foster/`, picks a base skill, and holds the rules that apply everywhere.
- `foster-plan`: sets the goal, what success looks like, the quality bar and the milestones by questioning the user. With a plan in place, checks the work against it for drift and overengineering.
- `foster-improve-arch`: reviews the architecture against *Clean Architecture* and *A Philosophy of Software Design*. A bundled scanner measures the import graph and a year of git history, and the review returns three to seven ranked proposals, simplifications first, each with evidence and a first step. Keeps a ledger so the bar holds between runs.
- `foster-measure`: scores how clean the code is, from 1 to 5 on five pillars (simplicity, redundancy, legibility, modularity, safety net) against written thresholds. A bundled script measures what a script can, the agent grades the rest from the code, and a history table shows the trend. Optional probes send cheaper agents to find files, to test how easy the code is to navigate. Experimental.
- `foster-checkin`: a concise report: on track or not, recent progress, what's stuck, screenshots, numbers.
- `foster-devx`: times the loop from change to proof, and proposes what would speed the work up most.
- `foster-decisions`: finds the few decisions the project most needs from its leader and asks for them, with context and options.
- `foster-progress`: works through the plan in small proven steps, and asks before growing scope.
- `foster-fuzz`: drives the app's real interface like a crowd of users, through every flow and state it can reach, and reports the bugs and rough edges with screenshots and repro steps.
- `foster-grill`: stress-tests a plan one decision at a time. The planning and decisions skills put their questions to the user this way.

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

**Any other agent**: copy or link each folder under `skills/` into `~/.agents/skills/`. Each skill works on its own, and the router needs the others installed to hand off to them.

## Use

In a project, invoke `foster-stack`, or a base skill directly (for example `/foster-plan` or `/foster-progress`). The first plan creates `docs/foster/` and adds a short block to the project's agent instruction file, so every agent that opens the project works by the same rules.

## Contributing

Changes go through pull requests. See [AGENTS.md](AGENTS.md).
