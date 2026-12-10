---
name: foster-stack
description: Routes work on a large software engineering project to the right base skill and keeps the project's shared state current. Reads the project's docs/foster/ folder (plan, decisions, status), restates the goal, and hands off to planning, architecture review, check-in, developer experience review, decisions, making progress, fuzz testing or stress-testing a plan. Use when the user invokes foster-stack, asks what to do next on a project or which of these skills fits, or when a coordinator starts an agent on a project that has a docs/foster/ folder.
license: MIT
compatibility: Works in any coding agent that can read and write the project's files and run its commands. Subagents and threads are optional.
---

# Foster Stack

The entry point for a software project worked on by one agent or many. It does three things: picks the base skill that fits the request, holds the rules that apply to all of them, and makes sure every agent started on the project gets those rules.

Base skills are sibling folders, at `../<name>/SKILL.md` from this file. Each also works on its own.

## On start

1. Read the project's state folder, `docs/foster/` at the repository root: `plan.md`, `decisions.md` and `status.md` ([references/state.md](references/state.md) says what each holds). If there is no plan, start with **foster-plan**.
2. Restate the user's goal in one sentence.
3. Pick the base skill from the table and follow it. If two fit, do the one that settles more first: a plan before progress, a decision before a review.
4. Starting any agent, subagent or thread: the first line of its brief is `Read <path>/worker.md before anything else.`, with `<path>` the absolute path of this folder. Then the goal, the task, and the bar it must meet. [worker.md](worker.md) carries the rules to agents that never loaded this skill.

## Base skills

| The user wants | Skill |
| --- | --- |
| To set or revisit the goal, success, scope or quality bar; to check the work against the plan | **foster-plan** |
| To know whether the design makes sense, or to simplify it | **foster-improve-arch** |
| A concise report on where the project stands | **foster-checkin** |
| To find what slows the engineering work down | **foster-devx** |
| To answer the questions the project most needs answered | **foster-decisions** |
| The work to move forward | **foster-progress** |
| To find what breaks when the app is used like real people use it | **foster-fuzz** |
| A plan or idea stress-tested, one hard question at a time | **foster-grill** |

A project usually starts with a plan, then runs progress most of the time, with a check-in and decisions whenever the user drops by, a fuzz pass when a milestone with a user interface closes, and an architecture or developer experience review every few weeks. Planning and decisions put their questions to the user the foster-grill way.

A one-line fix needs none of this. Do it and prove it.

## Rules everywhere

- **Simple is better.** Build for the quality bar the plan sets, not above it. A prototype gets prototype engineering.
- **Ask before growing.** Any step up in scope or complexity (work outside the plan, a new dependency, layer or abstraction) is the user's call. Offer the simplest option first.
- **Small proven steps.** Break work into steps that each end in a check that can fail. A passing build is evidence, not proof: exercise the behavior.
- **Decide what can be undone.** Don't wait on the user for a choice that is easy to reverse and stays in scope: make it, and say what was chosen and why. Always wait before a deploy, deleting data, a force-push to a shared branch, or a message to someone outside the project.
- **Write it down.** Decisions go in `docs/foster/decisions.md` and the state of the work in `docs/foster/status.md`, in the same change as the work.
- **Say what was checked.** Every claim in a report carries its evidence or is labeled a guess.
