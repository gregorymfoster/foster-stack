---
name: foster-debloat
description: Finds what a diff, a module or a whole project carries that it doesn't need (dead code, one-caller wrappers, unused options, duplicate paths, stale docs and agent instructions) and cuts it safely, with evidence that nothing depends on what goes. Use when reviewing a change before it lands, when code or docs have grown more than they earn, or when the user asks to simplify, slim down, or remove bloat.
license: MIT
compatibility: Works in any coding agent that can read the project's files, search them and run its tests. Git history sharpens the results.
---

# Cut what doesn't earn its place

Every line, layer and instruction is something the next reader must learn. Cutting is as valuable as adding.

## Look for

- Code nothing calls, flags nothing sets, options nobody passes.
- Wrappers and layers with one caller that only pass things through.
- Two ways to do the same thing; keep one.
- Defensive checks for states the types or the boundary already rule out.
- Comments that restate the code; docs that restate the README; agent instructions the code or a test already enforces.
- In a diff: anything the change adds that the claim it makes doesn't need.

## Steps

1. Set the scope: a diff, a path, or the most-changed areas in recent history.
2. List candidates. For each, gather evidence that it's safe to remove: no callers found by search, no references in config, no use in history since a given date.
3. Rank by lines saved and things a reader no longer has to learn, against the risk.
4. Cut the safe ones one at a time, each verified, each its own commit when working on a branch.
5. List the cuts that change behavior or a public interface for the user instead of making them.
6. Report lines removed and added, and what each cut cost to verify.
