# The project state folder

Every project run with Foster Stack keeps its state in `docs/foster/` at the repository root, committed with the code. Sessions and agents start from it, so it stays short and true.

| File | Holds | Format kept by |
| --- | --- | --- |
| `plan.md` | The goal, what success looks like, the quality bar, what is out of scope, and milestones under Now, Next and Later. | **foster-plan** |
| `decisions.md` | The user's standing rules, open questions waiting for the user, and the log of what was decided and why. | **foster-decisions** |
| `status.md` | Where the last session stopped: what is done and verified, what is in flight, the next step, what waits on the user. Overwritten each session. | **foster-progress** |

The project's agent instruction file (`AGENTS.md`, `CLAUDE.md` or the like) carries a short Foster Stack block that points every agent here and states the rules. **foster-plan** has its text.

Three skills keep their own records in subfolders here: foster-improve-arch in `docs/foster/arch/` (a ledger, rules and dated reviews), foster-measure in `docs/foster/measure/` (a history table and dated reports) and foster-fuzz in `docs/foster/fuzz/` (dated reports with screenshots, kept out of git).

Rules:

- Any skill may read all three. Any agent may add an open question or tick a milestone. Only the user's own words change the goal, the quality bar or a standing rule.
- Keep each file under about 150 lines.
- Don't copy what the code, the git history or the README already says. Link to it.
- A rule agents keep breaking belongs in a test or a lint, not in more prose here.
