# The project state folder

Every project run with Foster Stack keeps its state in `docs/foster/` at the repository root, committed with the code. Agents start from it, so it must stay short and true. Each file has one job.

| File | Holds | Who changes it |
| --- | --- | --- |
| `mission.md` | What the project is for, who it serves, and how to tell it's working. Under 20 lines. | Only the user, or an agent with the user's say-so. |
| `plan.md` | Three headings: **Now** (being worked on), **Next** (up after that, in order), **Later**. One line per item. | Any agent, as work moves. |
| `decisions.md` | An append-only table: date, decision, why, evidence. Newest last. | Any agent that makes a decision changing future work. |
| `handoff.md` | Where the last session stopped: what's in flight, what's verified, the next step. Overwritten each time. | foster-handoff. |
| `rulings.md` | The user's standing preferences for this project (for example "no new dependencies without asking"). One line each, with the date. | Only from the user's own words. |

Other skills may keep their own files here (an architecture ledger, check-in archives). Each goes in its own subfolder, named after the skill.

Rules:

- Keep each file under about 150 lines. When `decisions.md` grows past that, move the oldest rows to `decisions-archive.md`.
- Don't copy what the code, git history or README already says. Link to it.
- A rule an agent keeps breaking belongs in a test or lint, not in more prose here.
