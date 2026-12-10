---
name: foster-progress
description: Makes steady progress on a software project by working through its plan in small verified steps. Picks up from the last session's status, takes the next item, builds the smallest change that meets the project's quality bar, proves it works, lands it, records where things stand and carries on. Asks the user when the next step is unclear, and before any growth in scope or complexity. Use when the user asks to make progress, keep going, continue the work, pick the project back up or work through the plan, or when an agent is started on a project with a plan and no other task.
license: MIT
compatibility: Works in any coding agent that can read and write the project's files, run its commands and use git.
---

# Make progress

Wake up, find where things stand, and keep moving the plan forward one proven step at a time.

## The loop

1. **Orient.** Read `docs/foster/plan.md`, `status.md` and `decisions.md` (standing rules first). Check the status against reality: the branch, the open pull requests, the last commits. Re-run the last check it claims passed.

2. **Pick the next step.** The step in the status file if one is in flight, otherwise the top item under **Now** in the plan. If there is no plan, run **foster-plan** first. If the plan doesn't say what is next, ask the user. Don't invent work.

3. **Size it.** State the smallest change that finishes the item at the plan's quality bar, and the check that will prove it. If it's big, split it into steps that each end in a check.

4. **Build** one step.

5. **Prove it.** Exercise the real behavior: run the feature, call the endpoint, look at the screen. A passing build is evidence, not proof. If two fixes fail for the same reason, stop and test the assumption they share.

6. **Trim.** Before landing, remove anything the change added that the item didn't need: an unused option, a wrapper, a speculative case.

7. **Land.** Commit with a message that says why. Follow the project's own rules for branches and pull requests.

8. **Record.** Tick the item in `plan.md`. Update `status.md`. A choice that changes future work goes under **Decided** in `decisions.md`.

9. **Close the milestone.** When the last item of a milestone lands and the project has a user interface, run **foster-fuzz** over what the milestone changed before calling it done. Skip this at the prototype bar.

10. **Carry on** from step 2. Keep going until **Now** is empty, everything left waits on the user, or the stretch the user asked for is done.

## Ask before growing

Stop and ask the user before any of these. The plan's scope and quality bar are theirs.

- Work that isn't in the plan, however useful it looks.
- A new dependency, service, layer, abstraction or config option the item doesn't strictly need.
- Building above the quality bar: hardening, generality or polish a prototype doesn't call for.
- A rewrite where a fix would do.

Ask with the choice and a recommendation, the simplest option first. Use the agent's own question tool when it has one; otherwise ask in the conversation.

## When the user is away

Don't sit and wait. Write the question under **Open** in `docs/foster/decisions.md`, then take the simplest path that can be undone, or move to the next item that isn't blocked. Never take the bigger option while waiting. Still wait for the user before anything that can't be undone: a deploy, deleting data, a force-push to a shared branch, a message to someone outside the project.

## Handing work to other agents

Split work across agents only when the pieces can't touch the same files. Give each one the goal, the quality bar and the check its work must pass. When the foster-stack router is installed, start each brief with the worker line it gives ([worker rules](../foster-stack/worker.md)).

## On stopping

Finish or back out the step in flight; never leave a half-made change uncommitted. Push the branch. Rewrite `docs/foster/status.md` so the next session needs nothing else, then tell the user in a few lines where things stand and what they need to do, if anything.

## Format of `docs/foster/status.md`

Overwritten each session. A few lines under each heading.

```markdown
# Status

Updated: 2026-01-15
Last check-in: 2026-01-12

## Done and verified
- What was finished, and how each was proven.

## In flight
- Branch, pull request, and its exact state.

## Next step
The one thing to do first, concrete enough to start cold.

## Waiting on the user
- Decisions or access only they can give.

## Gotchas
- What cost time and would cost it again.
```
