# Principles

The longer form of the rules in SKILL.md. Read one when it is in doubt, not all of them up front.

## Smallest verifiable unit

Big changes fail in ways nobody can trace. Cut the work into steps that each end in a check that can fail: a test, a command, a screenshot compared with the last one. Order them so each one proves the ground the next stands on. If a step can't be checked, it is too big or not yet understood.

## Prove it works

Verify against the real artifact. A passing build proves it builds. Run the feature the way a user would, look at the output, and keep the evidence (the command and what it printed, a screenshot). When a number matters, explain what limits it before trusting it.

## Subtract before you add

Every layer, option, file and instruction is something the next reader must learn. Before adding one, look for dead code, unused options or duplicate paths to remove. Prefer the smallest diff that solves the problem. A refactor that deletes more than it adds is the default shape.

## Don't block on the user for what can be undone

The user is often away. A thread that waits is a stalled thread. Make reversible choices yourself, state them plainly, and let the user correct course. Ask before anything that can't be undone.

## Write decisions down

An agent next week won't know why the code looks the way it does unless a decision says so. One row per decision in `docs/foster/decisions.md`: what, why, and the evidence. Not every choice is a decision. Record the ones that should change what a later agent does.

## Encode lessons in structure

When the same correction comes up twice, turn it into a test, a lint, a script or a type, so it can't come up a third time. Prose is the last resort, because nothing fails when an agent skips it.
