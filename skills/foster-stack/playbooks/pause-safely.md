# Pause safely

Stopping in a state the next session can pick up without asking anyone.

1. Finish or back out the unit in flight. Never leave a half-applied change uncommitted.
2. Commit and push the branch. Note any pull request that is waiting on review or checks.
3. Run **foster-handoff** in write mode: what's done and verified, what's in flight, the next step, and anything waiting on the user.
4. Update `plan.md` so **Now** matches reality.
5. Report to the user in a few lines: where things stand and what, if anything, they need to do.
