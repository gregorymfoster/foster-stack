---
name: foster-decisions
description: Finds the few decisions a project most needs from the person leading it and asks for them. Collects open questions, blockers, assumptions made on the user's behalf and earlier decisions that evidence now contradicts, ranks them by how much work each unblocks or redirects, then asks each with context, options and a recommendation, and records the answers. Use when the user has a moment to answer questions, asks what is needed from them or what decisions are pending, wants to unblock the project, or wants to revisit earlier decisions.
license: MIT
compatibility: Works in any coding agent that can read and write the project's files and ask the user questions.
---

# Get decisions

The user leads the project and has a few minutes. Spend them on the questions only they can answer and that change the most.

The record lives at `docs/foster/decisions.md` in the project.

## Steps

1. **Collect candidates.**
   - Questions under **Open** in `docs/foster/decisions.md`.
   - Blockers in `docs/foster/status.md` and in open pull requests.
   - Assumptions made on the user's behalf: guesses about scope, priority or taste found in the status file, pull request descriptions and code comments.
   - Gaps in `docs/foster/plan.md`: an unclear goal, quality bar, scope or order of work.
   - Old decisions the evidence now argues against.
   - Forks coming up in the next milestone that are cheaper to settle now.
   - Context only the user has: who the users are, what was tried before, what matters most.

2. **Rank and cut.** Score each by how much work it unblocks or redirects, and what a wrong guess would cost. Drop anything an agent can decide and undo later: decide it, and note it. Keep three to five unless the user asks for more.

3. **Ask, most valuable first.** One question at a time. Use the agent's own question tool when it has one (the kind that shows the user choices to pick from); otherwise ask in the conversation. Each question has:
   - **Context** in two or three sentences: what is going on and why it matters now. Assume the user hasn't looked at the project this week.
   - **Two to four options**, each with what happens if it is chosen.
   - **A recommendation** and the reason for it.

   Let the user answer in their own words, skip, or say "you decide". Follow an answer with a further question only when it opens a new fork.

4. **Record each answer as it comes**, in the format below. A lasting preference ("never add a dependency without asking") goes under **Standing rules**. Update `docs/foster/plan.md` when an answer changes it.

5. **Close** with what is now unblocked, and what is still open.

## Format of `docs/foster/decisions.md`

```markdown
# Decisions

## Standing rules
The user's lasting preferences for this project. Only from the user's own words.
- 2026-01-15: No new dependencies without asking.

## Open
Questions waiting for the user. Anyone may add one.
- **Question?** Why it matters. Options: A, B. Recommended: A. Blocked: what waits on it.

## Decided
Newest last. Move rows older than a few months to `decisions-archive.md`.

| Date | Decision | Why | Revisit if |
| --- | --- | --- | --- |
| 2026-01-15 | Use SQLite, not Postgres | Prototype bar, single user | More than one writer |
```
