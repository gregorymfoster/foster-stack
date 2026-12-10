# The review, the ledger and the rules file

Contents:

- Where the files live
- `review.md`: the template, the rules for proposals, a filled-in proposal
- `ledger.md`: rules we hold, house rulings, proposals and their status, the scoreboard
- `rules.txt`: the rules the scanner checks, and how to check them

Three files live in the project under `docs/foster/arch/` (or the project's existing architecture docs folder, if it has one):

```
docs/foster/arch/
  ledger.md             the standing record: rules, proposals and their status, scoreboard over time
  rules.txt             the rules the scanner checks (only once the user has accepted one)
  2026-12-04/
    review.md           this run's review
    scan.json           this run's numbers, the next run's baseline
```

## review.md

The reader skims. Lead with the answer, keep to the word limits, and explain each point so that someone who has read neither book follows it. Say what hurts and what gets easier; the principle is a tag at the end, not the argument.

```markdown
# Architecture review: <project>, <date>

**Verdict.** One sentence: improving, holding or slipping, and the main reason.
**Do first.** The single most valuable move, in one line.
**Since last time.** What moved on the scoreboard, which proposals landed, any rule now broken.
(First run: "First review. This sets the baseline.")
**Assumed.** What you took to be coming next, and which part or copy you reviewed, when nobody said. Two lines at most.

## Scorecard

| Lens | Rating | Evidence |
|---|---|---|
| 1. Structure follows change | Slipping (was Sound) | 31% of changes touched 3+ components, up from 18% |
| ... one row per lens, evidence in 15 words or fewer |

## Proposals

### 1. <Title that starts with a verb> · S · low risk

**Hurts today.** What a developer runs into, with the evidence: paths, numbers, a real commit. 50 words at most.
**Proposal.** The new shape, 40 words at most, then a sketch of 12 lines or fewer: a before and after tree, or the new interface.
**Buys.** The named changes that get cheaper. 25 words.
**Instead of.** The other design you weighed and why it lost. 25 words.
**First step.** One commit that is safe on its own.
**Wrong if.** The fact that would make this a bad idea.
*Principle: information hiding (PoSD 5).*

### 2. ...

## Keep

Two or three things the code does well, so nobody "fixes" them.

## Leave alone

Things that look wrong and aren't worth fixing now, each with the reason: rarely touched, about to be deleted, costs more than it pays.

## Also considered

One line each for ideas that didn't make the cut.

## Questions for you

At most three, and only decisions that belong to the user: where the product is going, which decides what the architecture should bend toward.
```

Rules for the proposals:

- Three to seven, best first. Ranked by payoff over cost, where payoff is how often the affected code changes times how much simpler those changes get.
- Sizes: **S** is one commit, about an hour. **M** is about a day. **L** is several days, and must be staged so the first step is safe alone.
- At least one S that could ship today.
- Every "Hurts today" cites something checkable. "This violates the dependency rule" is not a hurt. "Changing the price format meant editing `api/routes.py` and `web/form.js` together in 5 of the last 6 changes to either" is.
- No proposal for code that hasn't changed in the window unless a named upcoming change will touch it.

### A filled-in proposal

```markdown
### 2. Give the deck format one owner · M · low risk

**Hurts today.** `render_deck.py` and `assets/components/deck.js` changed together in 5 of 10 commits and neither imports the other. Both know the slide JSON fields, so a new field means two edits and nothing warns you about the second.
**Proposal.** The renderer hands the page finished values instead of raw slide data, so only Python knows the format.

    before:  deck.json -> render_deck.py -> <script>DATA</script> -> deck.js reads slide.kind, slide.visual...
    after:   deck.json -> render_deck.py -> data-* attributes on each slide -> deck.js reads only data-*

**Buys.** New slide kinds and fields become one-file changes.
**Instead of.** A shared schema file both sides load. Keeps two readers of one format; cheaper today, same problem later.
**First step.** Move one field (`kind`) to a data attribute and delete its read in `deck.js`.
**Wrong if.** The page needs the raw data for something the renderer can't precompute.
*Principle: information leakage (PoSD 5); gather what changes together (CA 13).*
```

## ledger.md

Create it on the first run and update it every run. It is how the bar holds: the next review starts here.

```markdown
# Architecture ledger: <project>

## Rules we hold

| Rule | Since | Checked by |
|---|---|---|
| Nothing in `src/core/` imports from `src/ui/` or `src/db/` | 2026-12-04 | `docs/foster/arch/rules.txt` |
| One name for a reader's saved book: "copy" | 2026-12-04 | review (not automatic) |

## House rulings

Judgments the user has made on principle. They come before the rulings in the skill's two-books.md.

| Ruling | Since | In their words |
|---|---|---|
| Wrap every vendor SDK, even a stable one | 2026-12-04 | "We have swapped providers twice. Always wrap." |

## Proposals

| # | Proposal | Raised | Status | Note |
|---|---|---|---|---|
| 1 | Give the deck format one owner | 2026-12-04 | done | a1b2c3d |
| 2 | Wrap the storage SDK in one module | 2026-12-04 | accepted | first step landed |
| 3 | Split `sync.ts` by reason to change | 2026-12-04 | declined | "Rewrite planned in Q1" |

## Scoreboard

| Date | Cycles (components / files) | Wrong-way deps | Hidden couplings | Changes touching 3+ | Exposure | Largest file |
|---|---|---|---|---|---|---|
| 2026-12-04 | 1 / 3 | 2 | 4 | 31% | 62% | 906 |
```

Status is one of: **proposed**, **accepted**, **done** (with the commit), **declined** (with the user's reason, in their words), **dropped** (no longer applies, and why). Never delete a row. Don't raise a declined idea again unless the evidence changed, and then say what changed.

## rules.txt

A rule is a sentence the project has agreed is always true. Add one only after the user accepts the proposal behind it. One per line; `#` starts a comment.

```
# The core knows nothing of the edges.
src/core/** !-> src/ui/**
src/core/** !-> src/db/**
# Only the storage module touches the SDK wrapper's internals.
src/** !-> src/storage/internal/**
no-cycles
```

- `A !-> B`: no file matching `A` may import a file matching `B`. `**` crosses folders, `*` stays inside one, and a trailing `/` means everything below.
- `no-cycles`: no dependency cycles between components. `no-file-cycles`: none between files.

Check them with `python3 <skill-folder>/scripts/arch_scan.py <project> --rules docs/foster/arch/rules.txt --check`, which prints only the broken rules and exits 1 when there are any. Where the language can enforce a rule itself (private or internal visibility, separate packages or targets, a lint rule such as `no-restricted-imports`), prefer that: the compiler never forgets (CA 34). Rules the scanner can't check (naming, "errors are handled in one place") stay in the ledger marked "review" and get checked by reading.
