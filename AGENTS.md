# Working in this repository

Foster Stack is a set of agent skills for running large software engineering projects. Read [docs/architecture.md](docs/architecture.md) before adding or changing a skill.

## Changes go through pull requests

1. Branch from `main`. Never push to `main` directly or force-push it.
2. Run the tests locally and check the exit status (there is no CI):

   ```sh
   (for d in scripts skills/*/scripts; do python3 -m unittest discover -s "$d" -p 'test_*.py' || exit 1; done)
   ```

3. After editing `plugin.json`, run `python3 scripts/sync_plugin.py`. Bump its `version` in any pull request that changes a skill, so plugin installs pick up the change.
4. Open a pull request using the template: why, what changed, and the test output.

## Bar for skills

- Agent Skills format: the folder name is the skill name, prefixed `foster-`; a third-person description of at most 450 characters that says what it does first and then "Use when" (every installed skill's description is loaded into every session, under a shared budget); `license` and `compatibility` set; SKILL.md under 500 lines.
- Write for any user, any codebase and any agent: say "the user", name no agent's own tools, and keep personal preferences out of the skills (they belong under Standing rules in a project's `docs/foster/decisions.md`).
- Each skill stands alone: it names other skills, and links only to files in its own folder.
- The router names every base skill, and only ones that exist. Each file in `docs/foster/` has its format in exactly one skill. The tests enforce both.
- When the same instruction would be written twice, make it a test or a script instead.
