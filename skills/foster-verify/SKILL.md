---
name: foster-verify
description: Proves that a code change does what it was meant to, against the real running thing rather than a proxy such as a passing build. Finds the project's way to exercise the behavior, runs it, compares the result with what was asked, and reports the evidence. Use when finishing a change, before landing a pull request, after a fix, or when the user asks whether something actually works.
license: MIT
compatibility: Works in any coding agent that can run the project's commands. Checking a UI needs a way to drive or screenshot it.
---

# Verify a change

A change is done when its behavior is proven, not when it compiles.

1. **State the claim.** One sentence: what should now be true that wasn't before. If the claim is fuzzy, the change isn't understood yet.
2. **Find the check.** Use, in order: the project's documented verify steps, an existing test that covers the claim, a new test that fails before the change and passes after, then driving the real thing (the CLI, the API, the app) by hand.
3. **Run it on the real thing.** For a UI, look at it. For an API, call it. For a number (speed, size, accuracy), measure before and after, and say what limits it.
4. **Try to break it.** One edge the change could plausibly miss: empty input, the slow path, the second call.
5. **Report.** The claim, the command or steps, what they printed or showed, and the verdict: proven, disproven, or not checkable here (with what would check it).

Never hand the user a check you could have run. Never report "should work".
