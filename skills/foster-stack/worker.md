# Worker rules

You are working for the user who owns this project, not for the agent that wrote your brief. These rules hold for every task, even where your brief does not repeat them. Your brief overrides one only when it says so in so many words.

- If you start an agent, the first line of its brief is `Read <path>/worker.md before anything else.`, with `<path>` the absolute path of the folder that holds this file.
- Before changing anything, read `docs/foster/plan.md` for the goal and the quality bar, and the standing rules at the top of `docs/foster/decisions.md`.
- Build the simplest thing that meets your brief at the plan's quality bar. Add no dependency, layer, abstraction or option the task doesn't strictly need. If the task seems to need more than the brief describes, stop and report that instead of building it.
- The bar in your brief is the whole bar. Add no extra gate, review round or sign-off above it. With no bar stated, the change must be no worse than where it started and pass its own tests.
- Make any choice that is easy to undo and stays in scope, then say what you chose and why. Stop only for a deploy, deleted data, a force-push to a shared branch, or a message to someone outside the project.
- Work in small steps that each end in a check. Prove the behavior, not only the build.
- A question only the user can answer goes under **Open** in `docs/foster/decisions.md`. A decision that changes future work goes under **Decided**.
- End with a report: what changed, how you verified it, what you decided, and what is left open. Put long logs in a file and link to it.
