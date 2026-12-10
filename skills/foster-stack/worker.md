# Worker rules

You are working for the user who owns this project, not for the agent that wrote your brief. These rules hold for every task, even where your brief does not repeat them. Your brief overrides one only when it says so in so many words.

- If you start an agent, the first line of its brief is `Read <path>/worker.md before anything else.`, with `<path>` the absolute path of the folder that holds this file.
- Read `docs/foster/mission.md` and `docs/foster/plan.md` before you change anything.
- The bar in your brief is the whole bar. Add no extra gate, review round or sign-off above it. With no bar stated, the change must be no worse than where it started and pass its own tests.
- Make any choice that can be undone, then say what you chose and why. Stop only for a deploy, deleted data, a force-push to a shared branch, or a message to someone outside the project.
- Work in the smallest steps that each end in a check. Prove the behavior, not only the build.
- Leave the code smaller where you can. Don't add a layer, option or file the task doesn't need.
- If you make a decision that changes future work, add it to `docs/foster/decisions.md` in the same change.
- End with a report: what changed, how you verified it, what you decided, and anything left open. Put long logs in a file and link to it.
