---
name: foster-measure
description: Scores a codebase's quality from 1 to 5 on five pillars (simplicity, redundancy, legibility, modularity, safety net) against written thresholds, shows where it is worst, and tracks movement between runs. Optional probes send cheaper agents to find files, to measure how easy the code is to navigate. Use when the user asks how clean or healthy the code is, for a quality score or trend, or whether the codebase is getting better or worse.
license: MIT
compatibility: Works in any coding agent that can read the project's files and run commands. The bundled scripts need Python 3.8+ and git; without git the history-based numbers are left out. Probes are better with a way to start subagents, and have a fallback without one. Experimental.
---

# Measure the codebase

Run this every few weeks, and before and after a big refactor, to answer three questions: how clean is the code, where is it worst, and is it getting better or worse. Act as a gauge. Report numbers and the evidence behind them. Change no code.

This is not **foster-improve-arch**. That skill reviews the design against two books and proposes changes. This one gives a repeatable score and a trend, and says where to look. Its ideas go to **foster-improve-arch** (structure), **foster-devx** (speed of work) or **foster-decisions** (calls only the user can make), and accepted ones become milestones in the plan. If the project has an architecture scan, pass it in (step 2) so the two skills share evidence instead of measuring twice.

Three ideas carry the whole skill. [references/rubric.md](references/rubric.md) has the reasoning and the research behind the thresholds.

1. **Written thresholds.** Every score is read off a table the script prints (`--rubric`). The same code gets the same score from any agent, so a change in score is a change in the code.
2. **Weigh by where the work is.** Hard code nobody touches costs little. The worst-places list ranks files by how often they changed times how much of them is hard to follow.
3. **Compare like with like.** The script records its settings and says "Not comparable" when they changed. Moves under 0.3 are called flat. Grades carry forward from the last run's evidence. A score is for comparing one project with itself, never with another project.

## The five pillars

| Pillar | Asks | The script measures | The agent grades |
| --- | --- | --- | --- |
| Simplicity | Can one function be held in the head? | complexity, length and nesting of functions | nothing |
| Redundancy | Is each thing written once? | repeated blocks, dead-code candidates | nothing |
| Legibility | Can a newcomer find things and trust the names? | generic names, huge files, crowded folders | names, the map, the why |
| Modularity | Can one part change without the rest? | shared mutable state, plus the architecture scan if given | replay, trace, modules |
| Safety net | Would a mistake be caught? | changes landing in untested files, checks present | check runs, sabotage, what tests say |

Each is scored 1 to 5. A pillar that needs grades shows no score until graded, so a measured slice is never saved as the whole. The overall score is the plain mean and only exists once all five are scored. The weakest pillar matters more than the mean.

## Files and requirements

Paths here are relative to the folder that holds this file, written `<skill-folder>` in commands.

- `scripts/measure.py`: the scorer. Run it; there is no need to read it. It needs Python 3.8 or later and nothing else: no packages, no network, and it only reads the project.
- `scripts/probes.py`: the navigation probes, used only in step 5.
- [references/rubric.md](references/rubric.md): read before grading in step 3. What each pillar means and how to grade it.
- [references/probes.md](references/probes.md): read before running probes in step 5.
- [references/report.md](references/report.md): read before writing in step 6. The folder layout, the report and the history table.

Some installs copy only this file. If the others are missing, ask the user for the skill folder. Without the scripts, grade each pillar by reading and say in the report that nothing was measured by script, so it cannot be compared with scripted runs.

## 1. Set up

- **The quality bar:** prototype, product or critical, from `docs/foster/plan.md`. With no plan, infer it, and say so at the top of the report. It sets the target for each pillar, so a prototype is not scolded for a thin safety net.
- **The last run:** read `docs/foster/measure/history.md`, then the newest report and `measure.json`. Reuse the settings the report prints (`--exclude`, `--library`, `--since`, scope), or the runs cannot be compared. On a first run, choose them, and record them in the report.
- **Scope:** one repository per run. In a monorepo, pass the folder that matters, or measure each app on its own.
- **A library** (public functions are API): pass `--library`, so unused public functions are not called dead.
- **Generated or data files** the script missed: pass `--exclude 'pattern'` and say why. Never exclude hard code to raise a score.

## 2. Measure

```sh
python3 <skill-folder>/scripts/measure.py <project> --bar <bar> --json <work-folder>/measure.json \
  [--baseline docs/foster/measure/<last-date>/measure.json] [--arch-scan docs/foster/arch/<date>/scan.json] \
  [--exclude 'pattern'] [--library] [--since '12 months ago']
```

It reads the working tree and a year of git history, and prints the scorecard, every number with its score, the worst files, the hardest functions, repeated blocks, dead-code candidates, layout problems, and a row for the history table. Python is read exactly; other languages by a close approximation that matched `lizard` on the projects it was tried on. To use `lizard` itself, pass `--functions <lizard --csv output>`, and keep doing so. Languages with no reader get the history numbers only, and the Caveats say so.

**First run, no baseline:** to get a trend at once, run it again with `--at <date or commit>` for two or three earlier points (6 and 12 months ago work). It measures the old code from a temporary export and leaves the project untouched. Grades do not apply to the past, so those rows show only Simplicity and Redundancy.

Every number is a place to read, not a finding. Dead-code candidates and repeated blocks are leads, and the script says where it is weak under Caveats.

## 3. Read and grade

Read [references/rubric.md](references/rubric.md). Then:

1. **Verify the measured leads.** Read the top hard functions, the top repeated blocks and ten dead-code candidates. Say which are real. Complexity that is the nature of the problem (a parser, a state machine) is still counted. Note it and do not exclude it.
2. **Grade the three judged pillars.** Each has three checks, scored 1 to 5, with level descriptions and a sampling rule, so two graders read the same files. Every grade carries evidence someone could re-check: paths, commits, counts. Start from the last run's evidence, re-check each item, and change a grade only for a reason you can cite.
3. **Write the grades** to `<work-folder>/judged.json`:

```json
{"legibility": {"checks": {"names": 4, "map": 3, "why": 3}, "evidence": "11 of 15 sampled names clear; sync.py:40 process_data does three things; ..."},
 "modularity": {"checks": {"replay": 3, "trace": 4, "modules": 3}, "evidence": "..."},
 "safety_net": {"checks": {"runs": 3, "sabotage": 2, "tests": 3}, "evidence": "..."}}
```

4. **Run step 2 again with `--judged <work-folder>/judged.json`.** The script takes the mean of each pillar's checks and combines it with the measured part. Say in the report which checks you did not grade and why. A grade left out is better than a guess.

When the project already runs a complexity, duplication or dead-code tool, compare its top findings with the script's and say which was right. Put its numbers in the report as evidence. Never mix them into a score by hand.

## 4. Check that the score is fair

- **Settings:** the report says "Not comparable" when rubric, analyzer, exclusions, window, scope or architecture scan differ from the baseline, or when the code changed in size by more than half. Say so in the verdict and do not call the move a trend. To compare across a change, run the old commit again with `--at` and the new settings.
- **Gaming:** if a pillar rose sharply, check whether code was deleted, split mechanically or excluded, rather than improved. A split that only moves complexity into more small functions can lift a score and leave the code no easier to change. Say so when it happened.
- **Noise:** a move under 0.3 is flat. Judged grades move one level at a time, on cited evidence.

## 5. Probes (optional)

Probes test the claim the pillars stand for: that the code is easy to find your way around. A cheaper, faster model with no history or memory of the project is given a real past work item, and has to say which files it would edit. History is the answer key. Run probes when the user asks for them, when the last run used them, or before and after a refactor meant to make the code easier to navigate. They cost agent calls, and the output is thin evidence: ten probes cannot show a small change. Probes never enter the pillar scores.

Read [references/probes.md](references/probes.md), then follow it. In short: `probes.py select` prepares a clean copy of the code before each chosen commit and a prompt that contains only the work item; start one subagent per prompt; collect their JSON answers; `probes.py score` grades them against the key, with a confidence interval. With no way to start subagents, `probes.py lexical` runs a keyword ranker as a free, deterministic floor, and a strong agent playing the newcomer is labeled weaker evidence.

## 6. Report and save

Follow [references/report.md](references/report.md): a one-line verdict, the weakest pillar, the scorecard against target, where the code is worst, what moved and why, a few ideas, and what was not graded or not comparable. Write for a reader who skims. Keep to the word limits there.

Save `docs/foster/measure/<YYYY-MM-DD>/report.md` and `measure.json` (and `probes.json` if probes ran), and append the printed history row to `docs/foster/measure/history.md`. Follow the project's own rules about committing. If the project cannot be written to, give the report in the conversation and say nothing was saved. Where the agent can attach or publish a file, share the report that way too.

In the conversation, give the verdict, the scorecard in a line, the top three ideas in a line each and where the report is.

## 7. Ideas

For each weak pillar, offer one to three ideas, each tied to the numbers that raised it, at the project's quality bar. Prefer deleting and merging to adding. Route them: design and structure to **foster-improve-arch**, build, test and review speed to **foster-devx**, anything only the user can decide to **foster-decisions**. With `docs/foster/plan.md`, add the accepted ones as milestones. Do not start the work in this skill.

## Rules

- **Measure, do not fix.** Changing code in the same run as measuring it spoils the baseline.
- **Never tune the settings or thresholds to move a score.** Record every setting. If a threshold looks wrong for this project, say so in the report. Thresholds change only in the skill, with a new rubric version, which breaks comparability on purpose.
- **Evidence for every grade, and every number from the script.** Do not estimate a metric by eye.
- **Say what is weak.** The thresholds beyond the 10 and 20 complexity limits and the 6-line repeat are judgment, not calibrated on a corpus. The report says so.
- **A score is not a verdict on the team.** It shows where to look.
