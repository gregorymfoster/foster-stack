# Beat down bloat

A pass to make the project smaller and easier to change: code, docs, agent instructions and process alike.

1. Pick the scope: what the user names, or else the areas that changed most in recent history.
2. Run **foster-debloat** on the scope. It returns ranked cuts, each with evidence that nothing depends on what goes.
3. Take the cuts that are safe one at a time, each its own commit, with **foster-verify** after each.
4. For cuts that change behavior or a public interface, list them for the user instead of making them.
5. Look at the agent instruction files and `docs/foster/` too. Delete prose the code or a test already enforces. A rule agents keep breaking becomes a test.
6. Report lines removed, lines added, and what each cut cost to verify.
