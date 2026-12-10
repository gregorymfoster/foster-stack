---
name: foster-stack
description: Runs a large software engineering project as a series of small, verified steps. Reads the project's state folder, picks the playbook that fits the request, copies its steps into the task list and works through them, calling the base skills as steps. Use when the user invokes foster-stack, asks to make progress on a project, pick up or hand off work, cut bloat, check in, or plan the next stretch of work on a codebase, or when a coordinator starts an agent on a project that has a docs/foster/ folder.
license: MIT
compatibility: Works in any coding agent that can read and write the project's files and run its commands. Subagents, threads and a task list help but are optional.
---

# Foster Stack

The router for a software project worked on by one or many agents. Its job is to pick the right playbook, keep the project's state current, and hold a few rules that hold everywhere.

Paths here are relative to the folder that holds this file. Sibling skills sit next to it, at `../<name>/SKILL.md`.

## On start

1. Read the project's state folder, `docs/foster/` at the repository root ([references/state.md](references/state.md) gives its format). If it is missing, run the **Set up** playbook first.
2. Restate the user's goal in one sentence, and the smallest change that would meet it.
3. Match the request to a playbook below and open it. Copy its steps into the task list before the first step. A step you skip stays on the list with the reason.
4. Starting any agent, subagent or thread: the first line of its brief is `Read <path>/worker.md before anything else.`, with `<path>` the absolute path of this folder. Then the goal, the task, and the bar it must meet. [worker.md](worker.md) carries the rules to agents that never loaded this skill.

## Playbooks

Each lives at `playbooks/<name>.md`.

| Request | Playbook |
| --- | --- |
| No `docs/foster/` yet, or "set this project up" | [set-up](playbooks/set-up.md) |
| "Make progress", "keep going", "what's next", or no other match | [make-progress](playbooks/make-progress.md) |
| Starting a session or thread on work already under way | [pickup](playbooks/pickup.md) |
| Stopping, handing off, or the context window is getting full | [pause-safely](playbooks/pause-safely.md) |
| The code, docs or process have grown more than they earn | [beat-down-bloat](playbooks/beat-down-bloat.md) |
| The user wants a status, a briefing, or decisions to make | [check-in](playbooks/check-in.md) |

A one-line fix needs no playbook. Do it, prove it, and record it if it changes a decision.

## Base skills

Playbooks call these as steps. Each is a sibling folder.

- **foster-verify**: proves a change works against the real thing, not a proxy.
- **foster-debloat**: finds what a change or an area carries that it doesn't need, and cuts it.
- **foster-handoff**: writes and reads the handoff that lets the next session or agent carry on.

## Rules everywhere

- **Smallest verifiable unit.** Break work into steps that each end in a check that passes or fails. Finish and verify one before starting the next.
- **Prove it works.** "It compiles" and "the tests pass" are evidence, not proof. Exercise the behavior the user asked for.
- **Subtract before you add.** Before adding a layer, flag, file or skill step, look for something to remove instead.
- **Don't block on the user for what can be undone.** Make the choice, say what you chose and why, and keep going. Stop and ask only before a deploy, deleting data, a force-push to a shared branch, or a message to someone outside the project.
- **Write decisions down.** A decision that changes future work goes in `docs/foster/decisions.md` in the same change.
- **Say what you checked.** Each claim in a report carries its evidence, or is labeled a guess.

[references/principles.md](references/principles.md) has the longer form of each rule, for when one is in doubt.
