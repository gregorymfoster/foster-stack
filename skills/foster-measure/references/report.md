# The report and the records

Write for a reader who skims and may never open the numbers. The script prints the numbers. The report says what they mean.

## Where things go

```
docs/foster/measure/
  history.md          one row per run, newest last
  2026-12-15/
    report.md         the write-up below
    measure.json      what the script saved (--json), for the next run's --baseline
    probes.json       only when probes ran
```

`judged.json` and the probe copies are working files. Keep them out of the project unless the user wants the grades kept. The grades and their evidence are in `measure.json` and the report.

## history.md

Create it with one line of explanation and the table header the script prints under "History row". Then append the row it prints for each run. Fill the Probes column with the "History cell" that `probes.py score` prints, or leave `-`.

```
| Date | Commit | Rubric | Simplicity | Redundancy | Legibility | Modularity | Safety net | Overall | Lines | Probes |
| 2026-12-15 | c1659b9 | 1 | 4.1 | 4.3 | 3.0 | 3.2 | 2.8 | 3.5 | 41200 | found 4/10, first 5/10 |
```

A row made with `--at` has no grades, so Legibility, Modularity, Safety net and Overall read `-`. Under the table, add a one-line note each time comparability breaks (a rubric change, a new exclude list, a different analyzer), so a reader of the table knows where the line restarts.

## report.md

Keep to the limits. Cut to the point.

```markdown
# Code quality: <project>, <date>

**Verdict.** One sentence, 25 words at most: where the code stands against the <bar> bar, and which way it moved.
**Weakest pillar.** <Pillar> at <score> (target <n>): one line on what drags it down.

## Scorecard
<The table from the script: Pillar, Now, Last, Moved, Target, Status. Overall under it.>

## Where it is worst
At most five files or folders. For each: the numbers, and one line in plain words on what makes it hard to work in.

## What moved and why
Only moves of 0.3 or more, and any grade that changed. For each, the commits or files behind it. Say when a rise came from deleting or excluding code.

## Ideas
Three to five, numbered. Each: what to do, the numbers that raised it, where it goes (foster-improve-arch, foster-devx, foster-decisions, or plan milestone), and what it should move.

## Probes
Only if run: the mode, found and first-file counts with intervals, and the pattern in the wrong turns.

## What to trust
What was not graded and why, anything not comparable, the false alarms checked by hand, and the weak spots from the script's Caveats that matter here.

## Settings
Bar, window, excludes, library or not, analyzer, scope, the architecture scan used if any. Copy the script's settings line.

## Questions
At most two, only if the user must decide. Delete the section if there are none.
```

The first screen carries the verdict, the weakest pillar and the scorecard. A reader who stops there has the answer.

Word limits: about 500 words for the whole report, not counting tables. A report that is longer is a report nobody reads on the second run.

### Writing the verdict

- Name the bar, not just the score. "Product bar, four of five pillars at target, Safety net below" says more than "3.4".
- Say the direction and whether it is evidence: "Simplicity up 0.5 since June: three large functions were split in March" or "flat".
- With no baseline, say it is the first measurement and that a single run is a position, not a trend.

### Writing the ideas

An idea is a change in the code or the habits, not a principle. "Split `scan` (complexity 140) along its four phases" is an idea. "Reduce complexity" is not. Each one must name its numbers. Prefer deleting and merging to adding. Ideas that are design changes go to **foster-improve-arch**, to be judged against the whole design. This skill does not decide whether they are right.

## Noise and fairness

- **Flat means flat.** Moves under 0.3 are shown as flat. Do not explain them.
- **Grades move on evidence.** A pillar's checks are listed with their grades, so a one-level change shows. Give each its reason.
- **A rise with no matching change in the code is a suspect.** Check exclusions, deleted files and the settings line before reporting good news.
- **Size.** If the code grew or shrank by more than half since the baseline, the script notes it. Shares and averages shift when the denominator does: say so.
- **Not comparable** means the settings differ. Do not print an arrow. To bridge a change, run the old commit again with `--at <old commit>` and the new settings, and compare that row with the new one.
- **One run is a position.** A trend needs at least three points. On a first run, backfill two earlier points with `--at`.

## Measuring a refactor

To show what a refactor did, measure at the commit before it (`--at`) and at the one after, with the same settings. Keep the grading evidence from the first, so the second grades the same items. If probes are part of the case, use question probes (see the probes reference), which hold the questions fixed.

## Saving

Follow the project's rules about committing. The records are small text. If the project cannot be written to, give the report in the conversation and say nothing was saved.
