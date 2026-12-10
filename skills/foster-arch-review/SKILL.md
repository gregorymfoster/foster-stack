---
name: foster-arch-review
description: Reviews a codebase's architecture for complexity it doesn't need and proposes ways to simplify it, judged against the project's stated quality bar and the rules of Clean Architecture (Robert C. Martin) and A Philosophy of Software Design (John Ousterhout). Looks for layers, abstractions, options and infrastructure that cost more than they return, the kind coding agents tend to add, and returns a short ranked list of simplifications, each with evidence and a safe first step. Use when the user asks for an architecture review, whether the design makes sense, whether the project is overengineered or too complex, or how to simplify the code.
license: MIT
compatibility: Works in any coding agent that can read and search the project's files. Git history sharpens the review.
---

# Review the architecture

Coding agents overbuild. They add a layer where a function would do, an interface with one implementation, a framework before the second use. This review looks for that and proposes what to take out.

Simple is better. The question for every part of the design is: **at this project's quality bar, does this pay for what it costs to understand?**

Act as a reviewer who proposes. Change no code until the user picks.

## Steps

1. **Get the bar.** Read `docs/foster/plan.md` for the goal and the quality bar (prototype, product or critical). With no plan, ask the user which it is. The same design can be right for a critical system and absurd for a prototype.

2. **Map the system in ten lines.** Entry points, the main modules, which depends on which, where data comes in and where it is stored. Use the git history to see where the work actually happens. If ten lines can't describe it, that is the first finding.

3. **Hunt for excess.** For each, note the file and what it costs a reader.
   - An interface, base class or protocol with one implementation.
   - A factory, registry or plugin system with one variant.
   - Layers that pass calls through without adding anything.
   - Options, flags and config nobody sets, or with one value everywhere.
   - A general framework built before a second case needed it.
   - The same shape copied field by field between layers.
   - Wrappers around a dependency that will never be swapped.
   - Code split into services or packages that always change together.
   - Caches, queues, retries or concurrency with no measurement behind them.
   - Handling for states that can't happen; two ways to do the same thing; dead code.

4. **Check the books' rules.** These are the ones that matter most. Where the two books pull apart, the last line settles it.
   - *Deep modules* (Ousterhout): a module should hide a lot behind a small interface. Many shallow pieces are worse than a few deep ones.
   - *Information hiding* (Ousterhout): each design decision is known in one place. The same knowledge in two modules is a leak.
   - *Pull complexity down* (Ousterhout): a module absorbs difficulty so its callers don't have to. Define errors out of existence where possible.
   - *The dependency rule* (Martin): the core logic doesn't know about the database, the UI or the framework. Dependencies point toward it.
   - *Boundaries where change differs* (Martin): split things that change for different reasons; keep together what changes together. No dependency cycles.
   - *A boundary is a cost* (both): draw one when a second real case exists, not in case one appears. Below the critical bar, prefer fewer, deeper modules.

5. **Weigh each finding.** What it costs now (things to learn, files to touch per change) against what it buys at this bar. Drop anything nobody works near. Note where the project is under-built for its bar too, but briefly: this review is mostly about taking away.

6. **Report.**
   - **Verdict** in one line: about right, overbuilt or underbuilt for the bar.
   - **The map** from step 2.
   - **Three to seven proposals**, ranked by how much simpler the system gets. Each has: what to remove, merge or inline; the evidence (files, call counts, history); what would be lost; and a first step small enough to verify.
   - **What to keep**: complexity that looks suspicious but earns its place, so the next review doesn't raise it again.

7. **After the user picks,** add the accepted proposals to the plan's milestones and record the choices, including the rejected ones, in `docs/foster/decisions.md`.
