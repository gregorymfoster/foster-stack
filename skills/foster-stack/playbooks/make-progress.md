# Make progress

The root loop. Run it until the stretch of work the user asked for is done, the plan is empty, or a step needs the user.

1. **Orient.** Read `docs/foster/` (mission, plan, handoff, rulings). If a handoff is fresh, start where it says.
2. **Pick.** Take the top item under **Now** in the plan, or the user's request. Restate it as the smallest change that moves the mission, with the check that will prove it.
3. **Shape.** Name the data and the interface first. If the change crosses a module boundary, sketch the caller's side before the inside. If it is large, split it into units that each end in a check, and add them to the plan.
4. **Build.** Do the smallest unit. Delegate independent units to agents in parallel only when they can't touch the same files. Each agent's brief opens with the worker line from SKILL.md.
5. **Verify.** Run **foster-verify** on the unit. A failure goes back to step 4 with its evidence. Two fixes that fail for the same reason mean the premise is wrong: write the premise down and test it directly.
6. **Cut.** Run **foster-debloat** on the diff. Remove what the change doesn't need before it lands.
7. **Land.** Commit with a message that says why. Open or update the pull request (title, why, what changed, how it was verified).
8. **Record.** Move the item in `plan.md`. Add a row to `decisions.md` for any decision that changes future work.
9. **Loop or stop.** Go back to step 2, or stop when the stretch is done or the next step needs the user. On stopping, run the **pause-safely** playbook.
