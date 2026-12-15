# The rubric: what each pillar means and how to grade it

Five pillars, each scored 1 to 5. A script measures part of each. Three pillars need the agent to read the code and grade the rest, because no script can tell whether a name is clear or a test would catch a mistake. Every threshold the script uses is printed by `python3 <skill-folder>/scripts/measure.py --rubric`, so this file does not repeat them.

Contents:

- How a score is made
- Simplicity and Redundancy (measured)
- Legibility (measured, then graded)
- Modularity (measured, then graded)
- Safety net (measured, then graded)
- Grading rules that keep two runs alike
- The quality bar sets the target
- Using the project's own tools
- Where the pillars come from

## How a score is made

- A measured metric is laid on its anchors (the value that earns 5, 4, 3, 2 or 1) and interpolated between them. A pillar's measured part is the mean of its metrics.
- A graded part is a number from 1 to 5 that the agent gives from the level descriptions below, with evidence.
- Pillar score: the mean of the measured part and the graded part. Simplicity and Redundancy have no graded part. The other three get no score until graded, so a measured slice is never saved as if it were the whole answer.
- Overall: the plain mean of the pillars. It exists to draw a trend line. The weakest pillar matters more than the mean.
- The target for each pillar comes from the quality bar (below). Report the gap to target, not the number alone.

## Simplicity and Redundancy

Fully measured. The agent's job is to check that the numbers point at real problems.

**Simplicity** is how much of the code sits in functions that are complex (cyclomatic complexity over 10, and over 20), long (over 60 lines) or deeply nested (over 4 levels). The two complexity bands are the SIG model's moderate and high risk bands. Complexity that is the nature of the problem (a parser, a state machine, a radix tree) is still counted: say so in the report and leave it alone, and don't exclude it.

**Redundancy** is how much code is repeated (exact repeats of 6 or more lines, the SIG definition) and how much function code nothing else mentions. Check before believing:

- Repeated blocks: read both sides. Copies that always change together are one piece of knowledge written twice. Copies that answer to different reasons (forwarding methods, test setup) are fine.
- Dead-code candidates: the name appears nowhere else in the repository, not in a test, a doc or a string. Read ten. Framework hooks, plugin entry points and calls built from strings are the usual false alarms; if a whole class of them shows up, add `--exclude` or `--library` and run again. A candidate is confirmed only when the agent has searched for the name and for anything that builds it (`getattr`, reflection, a config file, a registry).

## Legibility

*Can a newcomer find things and trust the names?* Covers naming, navigability, layout and the docs that point the way.

Measured: code in generically named files or folders (utils, helpers, common, misc, manager), code in files over 600 lines, files in folders with more than 25 source files.

Grade three checks, each 1 to 5, and give each one in `judged.json` (keys `names`, `map`, `why`). The script takes the mean.

1. **Names.** Take the first three top-level functions or classes of each of the five most-changed source files (the script's worst-places list; fewer files for a small project). For each, cover the body and ask: could a newcomer guess what it does from the name? Also note whether one concept has one name, or two or three.
   - 5: nearly all clear (at least 9 in 10), one name per concept.
   - 3: about 7 in 10 clear, or a concept that goes by several names.
   - 1: half or fewer clear, or names that mislead (the name says one thing, the code does another) in two or more places.
2. **The map.** Take the subjects of the last five commits that changed code. From the folder tree and the README alone, without opening a file, say which folder each edit goes in.
   - 5: all five right, and nothing in the tree misleads.
   - 3: three right.
   - 1: one or none.
3. **The why.** Read the README, the agent instruction file and the comments in the five most-changed files. Run the commands they give for build, test and run.
   - 5: the commands work as written, and what the code cannot show (a rule that is not obvious, a trap, why a choice was made) is written down.
   - 3: they exist but are partly stale, or say only what the code already says.
   - 1: missing, or the commands fail.
   Do not reward length. Research on repository context files found that overviews did not help coding agents and that the files helped mainly with practices the code cannot show.

Grade 2 or 4 when the evidence sits between two descriptions. When torn, take the lower grade and say why.

**Probes** are the behavioural check on this pillar. They never enter the score (see probes.md), but when probes fail where the grade was high, re-read the grade.

## Modularity

*Can one place change without surprising another?* Covers hidden coupling and spooky action at a distance, shared mutable state, messy modules and dependency cycles.

Measured: shared mutable state per 1,000 lines (module-level values that other code really changes, `global` statements, mutable statics). When the project has a saved **foster-improve-arch** scan, pass its `scan.json` with `--arch-scan` and three more numbers join: cycles between components, files that change together with no import between them, and the share of changes touching three or more components. Without the scan, grade the third check by reading imports and say so.

Grade three checks, each 1 to 5, and give each one in `judged.json` (keys `replay`, `trace`, `modules`). The script takes the mean. Name each finding with the connascence vocabulary: the kind (name, type, meaning, position, algorithm; execution, timing, value, identity), its strength, how far apart the two sides are, and how many places share it. Stronger, farther and wider is worse.

1. **Replay.** Take the last five changes that touched code, with `git show --stat`. For each, list every file that had to change and mark any that nothing in the other changed files points to (no import, no shared name, a different folder). Those are surprises.
   - 5: one surprise or none across the five.
   - 3: two or three.
   - 1: four or more, or a change that touched many unrelated folders for one decision.
2. **Trace.** Follow two use cases from the entry point to storage and back. At each hop look for knowledge shared without being named: a call that must come after another, a value that must be set first, state changed by a distant caller, a callback or event wired by a string, config read in several places, patching or reflection.
   - 5: none found.
   - 3: a few, and each stays within a file or folder.
   - 1: order, timing or shared-state dependencies across modules in both traces.
3. **Modules.** Take the three largest files and the three most-imported ones. State in one sentence what each is for. Check the import lines of the biggest components for cycles.
   - 5: each fits one sentence without "and", and no cycles.
   - 3: one needs "and", or one cycle between small parts.
   - 1: most need "and", or a cycle among core components.

## Safety net

*Would a mistake be caught before it ships?* Covers brittleness: whether changes get noticed when they break something, and whether a small change breaks many things.

Measured: the share of changes landing in files that no test mentions, and how many of four automatic checks exist (tests, CI, a linter, static types).

Grade three checks, each 1 to 5, and give each one in `judged.json` (keys `runs`, `sabotage`, `tests`). The script takes the mean.

1. **The check runs.** Find the project's one command for checking a change. Run it on a clean tree, twice.
   - 5: green both times and fast enough to run before every commit (the project's own bar decides what that is).
   - 3: green, but slow enough that people skip it, or it failed once for no reason.
   - 1: red on a clean tree, or there is no single command.
2. **Sabotage.** Copy the project to a scratch folder, never the user's working tree. Choose three of the most-changed functions that have branches. In each, break one thing: flip a condition, return early, drop a call. Run the tests that could cover it (the whole suite when it is quick). Count how many breaks a test catches. Delete the scratch copy.
   - 5: all three caught.
   - 3: two caught.
   - 1: none or one caught, or the suite cannot run.
   Skip this check, and say so, when the suite takes more than ten minutes and no smaller set covers the functions. Then grade the pillar from the other two checks.
3. **What the tests say.** Read five tests near the most-changed files. Do they assert behaviour that a user would notice, or only that a mock was called?
   - 5: behaviour, through the module's front door.
   - 3: a mix.
   - 1: mostly mocks of internals, or asserts that pass whatever the code does.

## Grading rules that keep two runs alike

- **Evidence or no grade.** Every grade carries what was seen, as paths, commits and counts someone could re-check. "Names are clear" is not evidence; "11 of 15 sampled names clear; `process_data` in `sync.py:40` does three things" is.
- **Start from last time.** If an earlier run graded the pillar, begin with its evidence. Re-check each item. Keep the grade where the item still holds, and change it only for a reason you can cite. Grading from scratch each time makes the trend measure the grader.
- **Draw samples by rule, not by taste.** The rules above name them (most-changed files, last five commits). They move with the code, so a fixed rule gives fair samples at any size.
- **Take the lower grade when torn.**
- **Say what was not graded.** Leave a grade out and say why before guessing. A pillar left ungraded shows no score, and the report says so.
- **Grades move on evidence.** A grade that moves with no new evidence is noise. The report lists every check's grade, so a one-level change shows even when the pillar score reads flat. Give each change its reason.

## The quality bar sets the target

`docs/foster/plan.md` names the bar. The script takes it with `--bar` and prints each pillar against its target.

| Pillar | Prototype | Product | Critical |
| --- | --- | --- | --- |
| Simplicity | 2 | 3 | 4 |
| Redundancy | 2 | 3 | 4 |
| Legibility | 2 | 3 | 4 |
| Modularity | 2 | 3 | 4 |
| Safety net | 1 | 3 | 4 |

A prototype is not scolded for a thin safety net, because its bar says checks by hand are fine. A critical system is held to the top of the scale. If parts of the project sit at different bars, measure each folder on its own with its own `--bar`. The user's words in `docs/foster/decisions.md` can change a target: follow them and say so.

## Using the project's own tools

The script is the source of the scores, so that every run is measured the same way. The project's tools add evidence and catch the script's mistakes.

- **Cross-check.** Where the project already runs a complexity tool (lizard, radon, a linter's complexity rule, SonarQube), a clone detector (jscpd, PMD CPD) or a dead-code tool (vulture, knip, ts-prune, deadcode), compare its top findings with the script's. Where they disagree, read the code and say which was right.
- **Languages the script does not read.** Pass the output of `lizard --csv` with `--functions` and the simplicity numbers come from it. Record that the analyzer changed: the report says the runs are not comparable if it does. Do not switch tools between runs.
- **Never mix a tool's number into a score by hand.** Put it in the report as evidence.

## Where the pillars come from

The five pillars map onto the maintainability characteristics of ISO/IEC 25010: analysability (Simplicity, Legibility), modularity (Modularity), modifiability and reusability (Redundancy), testability (Safety net). The structure of risk bands and thresholds follows the SIG maintainability model (Heitlager, Kuipers and Visser, 2007), which rates the share of code in risky units rather than an average, so one very bad function cannot hide in a mean. It rejects the single Maintainability Index for that reason. The 10 and 20 complexity limits and the 6-line repeat are theirs. Every other threshold is a judgment checked against open-source projects, and none is calibrated on a corpus. Scores compare one project with itself over time, not with other projects.
