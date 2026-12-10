---
name: foster-checkin
description: Gives the user a concise report on the state of a software project. Covers whether it is on track against the plan, what progress was made recently, where the work is stuck or blocked, screenshots or recordings of what is new, and the numbers worth knowing. Use when the user asks to check in, for a status, a briefing, a progress report, how the project is looking, or to be caught up.
license: MIT
compatibility: Works in any coding agent that can read the project's files and git history. Screenshots and recordings need a way to run the project and capture its output.
---

# Check in

A report the user can read in two minutes and trust. Short, backed by evidence, and honest about what isn't working.

## Steps

1. **Set the period.** What the user names, or else since the `Last check-in` date in `docs/foster/status.md`, or else the last week.

2. **Gather.** `docs/foster/plan.md`, `status.md` and `decisions.md`; the commits and pull requests in the period (merged, open, stuck); test and build results.

3. **Find things to show.** A picture beats a paragraph. If the project has anything visible (a UI, a CLI, a chart, an output file), run it and capture what changed: a screenshot, a short recording, or a before and after. A recent **foster-fuzz** report already has screenshots and findings: use them. If nothing can be captured here, say so in one line.

4. **Find the numbers.** Only ones that changed or that the plan's success checks name: tests passing, speed, size, usage, cost, error rates. Give each with its earlier value. Measure, don't estimate, and say where each came from.

5. **Write the report** in this order. It fits on one screen.
   - **Headline**: on track, at risk or off track against the plan, and why, in one sentence.
   - **Progress**: three to five lines on what got done, each with its evidence (a pull request, a passing check, a screenshot).
   - **Stuck**: what is blocked or going slowly, and what would unblock it.
   - **Show**: the captures from step 3.
   - **Numbers**: the few from step 4.
   - **Next**: what happens next, from the plan.
   - **Needs the user**: at most three decisions or actions, most valuable first. For more, point to **foster-decisions**.

6. **Note the date** as `Last check-in` in `docs/foster/status.md`.

## Rules

- Don't round up. Work that isn't verified is "not verified", not "done".
- Report drift from the plan and growth in scope even when nobody asked.
- Plain words. No internal names the user hasn't seen.
- Cut every line the user wouldn't miss.
