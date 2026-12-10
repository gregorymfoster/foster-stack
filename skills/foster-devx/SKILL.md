---
name: foster-devx
description: Reviews how a software project's engineering work gets done and finds what slows it down. Times the loop from making a change to knowing it works (setup, build, tests, checks, review, merge), looks at how changes are validated and proven, and proposes the few fixes that would raise velocity most, each with a measured before and an expected after. Use when the user asks about developer experience, why work is slow, whether tests or reviews take too long, how changes are being validated, or how to speed the project up.
license: MIT
compatibility: Works in any coding agent that can run the project's commands and read its git history. Review and CI timings need access to the project's pull request and CI history.
---

# Review the developer experience

Velocity comes from the loop: make a change, find out whether it works, get it landed. This review measures that loop and finds the slowest and least trustworthy parts of it.

Bring numbers, not impressions. Propose; change nothing until the user picks.

## Steps

1. **Time the loop.** Run each of these and record how long it takes. Where one doesn't exist, that is a finding.

   | Stage | Measure |
   | --- | --- |
   | Setup | A fresh checkout to a running project |
   | Build | A clean build, and a rebuild after a one-line change |
   | Tests | The whole suite, the five slowest tests, and one test on its own |
   | Checks | Lint, types, formatting |
   | Run | Starting the project and reaching the thing just changed |
   | CI | Typical duration, and how often it fails for no reason |
   | Review | Time from opening a pull request to first review, and to merge |

2. **Walk the inner loop once.** Make a trivial change and count the steps and minutes until there is proof it works. Count every manual step.

3. **Look at how work is proven.** This is where the worst waste hides.
   - Is there a check that proves the behavior, or only that it compiles?
   - Tests that would still pass if the feature broke: all mocks, or asserting on internals.
   - Slow end-to-end tests doing the job a fast test could.
   - Verification steps done by hand that a script could do.
   - Flaky tests people have learned to re-run.
   - Checks that only run in CI, so failures show up late.
   - Can an agent see its own work: run the app, read the logs, take a screenshot? If a person must check every change by eye, that is the bottleneck.

4. **Look at how work flows.**
   - Size of pull requests, and how long they wait. Small ones get reviewed; big ones sit.
   - Work waiting on the user: reviews, decisions, access.
   - Whether the agent instruction file gives the commands to build, test and run, so no session has to rediscover them.
   - Agents redoing the same discovery, or repeating a mistake a check could catch.

5. **Rank the fixes** by time saved per week against the effort to make them. Weigh them against the plan's quality bar: a prototype doesn't need a CI pipeline, and a critical system shouldn't rely on checks by hand.

6. **Report.**
   - **The loop today**: the table from step 1 with its numbers, and the total time from change to proof.
   - **The bottleneck** in one sentence.
   - **Three to five fixes**, ranked. Each has the measured before, the expected after, the effort, and a first step.
   - **What is working** and should be left alone.

7. **After the user picks,** add the accepted fixes to the plan's milestones and record the choices in `docs/foster/decisions.md`.
