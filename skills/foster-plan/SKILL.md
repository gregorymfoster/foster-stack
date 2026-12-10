---
name: foster-plan
description: Plans a software project, or checks an existing plan against what is really being built. Reads any plans, the code and recent history, questions the user to fill the gaps, and writes one short plan with the goal, what success looks like, the quality bar, what is out of scope and the next milestones. When a plan already exists, compares the work done and under way with it and reports drift, overengineering and better directions. Use when starting a project, when the user asks to plan, replan or review the plan, when the work seems to have drifted or grown, or when the goal, scope or quality bar is unclear.
license: MIT
compatibility: Works in any coding agent that can read the project's files and git history and ask the user questions.
---

# Plan the project

One short plan that every session and agent works from. It answers four things: what the project is trying to do, how to tell it worked, how good it needs to be, and what comes next.

The plan lives at `docs/foster/plan.md` in the project. Change no code in this skill.

## Steps

1. **Read what exists.** `docs/foster/plan.md`, any other plan, roadmap, spec or issue list, the README, `docs/foster/decisions.md`, the last few weeks of git history and the open pull requests. Don't ask the user anything the repository can answer.

2. **If there is a plan, compare it with reality first.** For each milestone: what was planned, what is done, what is in flight, and what is being built that the plan never mentioned. Then answer plainly:
   - **Are we deviating?** Work that doesn't serve the goal, or a goal the work has quietly replaced.
   - **Are we overengineering?** Anything built to a higher bar than the plan sets: infrastructure, abstraction or polish the goal doesn't need yet. For a measured answer on a large codebase, run **foster-improve-arch**.
   - **Is there a better direction?** A cheaper path to the same success, or evidence the goal itself should change.
   - **Is the bar clear?** Whether the plan says how rigorous this work should be, and whether the work matches.

3. **Question the user.** Ask what reading could not settle, the way **foster-grill** sets out: one decision at a time, each with why it is asked, concrete options and a recommendation, through the agent's own question tool when it has one. Start with the assumption that would change the most work if it were wrong. Cover whatever is still unknown of:
   - The goal: what this is for and who uses it.
   - Success: what the user could look at and say "that's it".
   - The quality bar (below).
   - Scope: what is deliberately left out.
   - Constraints: deadline, stack, budget, things that must not change.
   - The biggest unknown: what could make the plan wrong.

   Stop when the answers stop changing the plan. A user who says "you decide" has answered: choose, and record it as a decision.

4. **Set the quality bar.** Every later judgment about overengineering depends on it, so make the user pick one. Different parts of a project may sit at different levels.

   | Level | The work is for | Good enough means |
   | --- | --- | --- |
   | **Prototype** | Finding out whether the idea works | The main path runs. Checks by hand are fine. Code may be thrown away. |
   | **Product** | Real users relying on it | Main flows tested, errors handled where input arrives, easy to change next month. |
   | **Critical** | Money, data or other people's systems | Full tests, monitoring, safe migrations, security looked at. |

5. **Find the path.** Propose the simplest route from here to success. Milestones each end in something the user can see working. The first milestone is the thinnest slice that runs end to end. Say what was cut to get there, and what should be cut from the work already under way.

6. **Write the plan** in the format below, replacing the old one. Put questions the user didn't settle under **Open** in `docs/foster/decisions.md`, and decisions they made under **Decided**.

7. **Report.** The plan in a few lines, what changed from the old one, each drift or overbuild found with its evidence, and what is still open.

## Format of `docs/foster/plan.md`

Keep it under 60 lines. It is read at the start of every session.

```markdown
# Plan

Updated: 2026-01-15

## Goal
One or two sentences: what this is for and who uses it.

## Success
- Things someone can observe, each checkable.

## Quality bar
Prototype, product or critical, and one line on what that means here.

## Out of scope
- What is deliberately not being built.

## Milestones

### Now
- [ ] One line each, in order. Each ends in something that can be shown working.

### Next
- ...

### Later
- ...
```
