# Navigation probes: how easily does a newcomer find their way?

The pillars score the code. A probe tests what they stand for: a fresh reader given a work item can find the right files. A cheaper, faster model with no history and no memory of the project plays the newcomer. The weaker the reader, the more the code's own signs (names, layout, docs) have to carry. Run probes only on request, because they cost agent calls and are thin evidence.

Contents:

- What a probe is
- Three modes
- Steps
- Reading the result
- Sample size and noise
- Comparing runs
- Keeping the answer from leaking
- Question probes for before and after a refactor
- What probes cannot tell
- Where this comes from

## What a probe is

A past commit is the answer key. The script picks a commit that changed one to three existing source files and says in words what it did. A probe gets:

- the code as it was just before that commit, as a plain folder with no git history and no measurement records (`docs/foster/measure`, `arch` and `fuzz` are left out, since they may name the answer);
- the commit message as a work item;
- an instruction to name at most five files it would edit, with a confidence from 0 to 1, within 15 tool calls.

The answer key is the existing source files that the commit changed. New files and tests are left out of the key, because no newcomer could name a file that did not exist.

A commit is fair only if it says what it did (at least 25 characters, not "chore" or "bump" or "merge") and its message names none of the files it touched. Unfair work items would test the commit message, not the code. Picks are a seeded sample of the fair commits in the window, so a rerun with the same seed and window picks the same ones.

## Three modes

| Mode | Who answers | Evidence | Use |
| --- | --- | --- | --- |
| `subagent` | A separate cheaper model per probe, fresh context | Best | Whenever subagents can be started |
| `simulated` | The strong agent plays the newcomer | Weaker: it already knows the project | When subagents cannot be started. Never compare with subagent runs |
| `lexical` | A keyword ranker (BM25 over file paths and text), no agent | A floor, free and deterministic | Always worth one run, to see if the words of a work item even match the words in the code |

A probe agent that does better than the ranker is using the structure of the code. One that does no better is finding files by keyword alone.

## Steps

1. **Select.** Ask the user before spending calls: ten probes at 15 calls each is up to 150 calls.

```sh
python3 <skill-folder>/scripts/probes.py select <project> --out <work-folder>/probes --key <private-folder>/key.json \
  [--n 10] [--since '6 months ago'] [--seed 1] [--max-files 3] [--budget 15]
```

   It refuses a project with no history, reports how many fair commits it found, and stops at a cap of 20 probes (`--allow-more` goes past it, with the user's agreement) and at large copies (`--force` goes on). Keep `--key` outside `--out`. Keep the same `--seed` and `--budget` between runs.

2. **Run the probes.** For each folder `<work-folder>/probes/pNN/`, start one subagent on a cheaper, faster model. Give it the contents of `prompt.md` and nothing else: not the key, not the report, not the rest of the conversation, not the project's history. Start them in parallel where the agent can. Each answers with one JSON object: `files`, `confidence`, `calls`, `reason`. Save the answers as a list, adding each probe's `id`:

```json
[{"id": "p01", "files": ["src/a.py", "src/b.py"], "confidence": 0.7, "calls": 9, "reason": "..."}]
```

   Without subagents, either run the keyword ranker (`probes.py lexical <work-folder>/probes --out answers.json`) or, in a fresh context if there is one, have the strong agent answer each prompt using only that folder, and score with `--mode simulated`. Say which was done.

3. **Score.**

```sh
python3 <skill-folder>/scripts/probes.py score <private-folder>/key.json answers.json --mode <subagent|simulated|lexical> \
  --work <work-folder>/probes --json <work-folder>/probes.json [--baseline docs/foster/measure/<last-date>/probes.json] [--skip p03]
```

   Read each wrong turn before scoring it as the code's fault. If a work item was unfair (the commit was a vague cleanup, or a rename the message hides), pass its id to `--skip` and say why in the report. Do not skip probes because the agent failed.

## Reading the result

- **Found:** every changed file is in the five named. The main number, with a 95% interval (Wilson).
- **Right file first:** the first file named was one of the changed files.
- **Mean recall:** the share of changed files found, averaged.
- **Confidently wrong:** confidence of 0.8 or more with nothing found. These show code that misleads: a name or a folder that says something false.
- **Invented paths:** files named that do not exist. A reader guessing from convention, because the real layout surprised it.
- **Gave up or ran out of calls**, and **median calls**.
- **Chance:** how often naming five files at random would have found every changed file. In a project of a dozen source files or fewer, guessing does well and probes say little, and the report says so.

The numbers say how hard the code is to navigate. The wrong turns say why. Read each one, with the probe's own reason, and look for a pattern: the same concept under two names, a generic folder, logic far from its name, a layer that hides where the work happens. Cite those as evidence for the Legibility grade. Do not turn probe numbers into a pillar score.

## Sample size and noise

Ten probes give a 95% interval of roughly 25 points either side. A move from 5 of 10 to 7 of 10 is inside the noise, and the report prints "not evidence of change" when the intervals overlap. Agent runs also vary from one to the next, even on the same prompt.

- Say "better" or "worse" only when the intervals do not overlap, and still call it one signal.
- More probes narrow the interval slowly. The cap exists so the number does not become a habit of spending.
- A set of probes is a sample of past work, and next time the commits differ, so the difficulty differs. This is the main reason the probe result is read as a rough gauge. For a controlled comparison use question probes.

## Comparing runs

`score --baseline` compares with an earlier `probes.json`, and says "Not comparable" when the mode differs. Also keep the same budget, the same model, and a similar window. Record the model in the report. A model change moves the result more than most code changes do.

Every run must say which mode it was. Simulated and lexical results are never compared with subagent results.

## Keeping the answer from leaking

- The key lives outside the folder the probes can see, and is never put in a probe's prompt.
- The copy has no `.git`, so the probe cannot read the commit that is its answer.
- The measurement records are left out for the same reason.
- A commit-type scope such as `fix(auth):` names the module, so the script drops it from the work item.
- If the project is public and well known, the model may have seen the commit in training. Say so in the report: results on such a project are an upper bound.
- A probe asked to stay inside its folder is on trust. If an agent reports reading outside it, drop that probe.

## Question probes for before and after a refactor

History picks different commits each time, so it cannot show one refactor's effect. For that, write questions that stay fixed.

1. Write five to eight questions a newcomer would really ask, in terms of behaviour: "where is the retry limit for uploads set?", "what has to change to add a new payment provider?". Take them from the user's own examples, the project's issues, or recent work.
2. For each, the strong agent verifies the files at HEAD and writes `{"prompt": "...", "files": ["a.py", "b.py"]}` in a JSON list. Answers must be files that exist.
3. Pass the list with `select --questions questions.json`. These become probes `q01`, `q02` against the current code.
4. Run them before the refactor. After it, keep the prompts word for word, re-verify the files, and run again.

The same questions on the same kind of reader remove the difference in difficulty. They still carry the noise of agent runs, so read a change with the intervals.

## What probes cannot tell

- A finding that a human would also have trouble. Models and people navigate differently.
- Anything about correctness, speed or design. A tangled module with a clear name scores well.
- Code that was never in a recent commit.
- The cause of a wrong turn. The wrong turn is a lead to read.

## Where this comes from

Evidence on how structure affects coding agents is thin, and most of it is on Python repositories, small samples or vendor-affiliated, so probes are treated as a gauge and not a proof.

- Changed files as the answer, and an agent working on a bare checkout of the commit before, are the setup of "Exploration Structure in LLM Agents for Multi-File Change Localization" (arXiv 2606.11976). There a plain small model scored far below agent loops, and models missed new files and invented paths. That is why new files are left out of the key and invented paths are counted. Agentless (arXiv 2407.01489) likewise treats finding the files as a phase of its own that can be measured.
- Navigation by agents is stochastic and varies a lot from run to run (arXiv 2606.26979), which is why the report gives intervals and never a single bare percentage.
- A context file such as `AGENTS.md` did not generally improve success in one study (arXiv 2602.11988). Probes keep whatever is in the repository, since a real newcomer would see it too.
