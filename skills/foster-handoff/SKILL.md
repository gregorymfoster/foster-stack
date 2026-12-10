---
name: foster-handoff
description: Writes and reads the handoff that lets work continue across sessions, threads and agents without anyone re-asking. Write mode records what's done and verified, what's in flight, the next step and what waits on the user in docs/foster/handoff.md; read mode checks a handoff against the branch, pull requests and commits and reports what no longer matches. Use when stopping or pausing work, when the context window is filling up, when another agent will continue, or when picking up work someone else started.
license: MIT
compatibility: Works in any coding agent that can read and write the project's files and run git.
---

# Hand off work

The next agent starts from `docs/foster/handoff.md`, not from this conversation. Write it so they need nothing else.

## Write mode

Overwrite `docs/foster/handoff.md` with these headings, a few lines each:

- **Goal**: the stretch of work in one sentence.
- **Done and verified**: each item with how it was verified.
- **In flight**: branch, pull request, and the exact state (committed, pushed, checks running).
- **Next step**: the one thing to do first, concrete enough to start without reading anything else.
- **Waiting on the user**: decisions or access only they can give.
- **Gotchas**: what cost time and would cost it again.

Date it at the top. Commit it with the work.

## Read mode

1. Read the handoff and note its date.
2. Check each claim against reality: the branch exists and matches, the pull request is in the stated state, the named commits are there.
3. Report what matches, what has moved on since, and the next step as the handoff states it, corrected if reality differs.
