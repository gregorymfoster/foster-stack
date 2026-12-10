---
name: foster-stack
description: Routes work on a software project run with Foster Stack to the right skill: planning, architecture review, check-in, developer experience, decisions, progress, fuzz testing or grilling. Use when the user invokes foster-stack, asks which of these skills fits or what to do next on the project, or when starting work on a project that has a docs/foster/ folder.
license: MIT
compatibility: Works in any coding agent that can read and write the project's files and run its commands. Subagents and threads are optional.
---

# Foster Stack

The entry point for a software project worked on by one agent or many. It does two things: picks the base skill that fits the request, and holds the rules that apply to all of them.

Each base skill is a skill of its own and also works without this one. Where the agent has no way to load a skill by name, they are sibling folders of this one.

## On start

1. Read the project's state folder, `docs/foster/` at the repository root: `plan.md`, `decisions.md` and `status.md` (the table under Project state says what each holds). If there is no plan, start with **foster-plan**.
2. Restate the user's goal in one sentence.
3. Pick the base skill from the table and follow it. If two fit, do the one that settles more first: a plan before progress, a decision before a review.
4. Starting another agent, subagent or thread: give it the goal, the task and the bar it must meet. The standing rules reach it through the project's agent instruction file, where **foster-plan** puts a short block on the first plan. If that block is missing, add it.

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

## Project state

Every project run with Foster Stack keeps its state in `docs/foster/` at the repository root, committed with the code. Sessions and agents start from it, so it stays short and true.

| File | Holds | Format kept by |
| --- | --- | --- |
| `plan.md` | The goal, what success looks like, the quality bar, what is out of scope, and milestones under Now, Next and Later. | **foster-plan** |
| `decisions.md` | The user's standing rules, open questions waiting for the user, and the log of what was decided and why. | **foster-decisions** |
| `status.md` | Where the last session stopped: what is done and verified, what is in flight, the next step, what waits on the user. Overwritten each session. | **foster-progress** |

- Two skills keep their own records in subfolders: foster-improve-arch in `docs/foster/arch/` and foster-fuzz in `docs/foster/fuzz/` (kept out of git).
- Any agent may add an open question or tick a milestone. Only the user's own words change the goal, the quality bar or a standing rule.
- Keep each file under about 150 lines, and don't copy what the code, the git history or the README already says.

## Rules everywhere

- **Simple is better.** Build for the quality bar the plan sets, not above it. A prototype gets prototype engineering.
- **Ask before growing.** Any step up in scope or complexity (work outside the plan, a new dependency, layer or abstraction) is the user's call. Offer the simplest option first.
- **Small proven steps.** Break work into steps that each end in a check that can fail. A passing build is evidence, not proof: exercise the behavior.
- **Decide what can be undone.** Don't wait on the user for a choice that is easy to reverse and stays in scope: make it, and say what was chosen and why. Always wait before a deploy, deleting data, a force-push to a shared branch, or a message to someone outside the project.
- **Write it down.** Decisions go in `docs/foster/decisions.md` and the state of the work in `docs/foster/status.md`, in the same change as the work.
- **Say what was checked.** Every claim in a report carries its evidence or is labeled a guess.
