# The two books, and how to rule when they disagree

*Clean Architecture* (Robert C. Martin, 2017), cited as **CA** with a chapter number, and *A Philosophy of Software Design* (John Ousterhout, first edition 2018), cited as **PoSD**. Read this before judging a tradeoff. The lenses in [lenses.md](lenses.md) are the working checklist; this is the reasoning behind them.

## One yardstick

The books agree on what design is for.

- CA 1: "The goal of software architecture is to minimize the human resources required to build and maintain the required system." The sign of a mess is that each release costs more than the last.
- PoSD 2: complexity is "anything related to the structure of a software system that makes it hard to understand and modify the system." It shows up three ways: **change amplification** (a simple change needs edits in many places), **cognitive load** (how much you must know to make a change safely), and **unknown unknowns** (nothing tells you what else must change; the worst of the three). It has two causes: **dependencies** and **obscurity**.

So every finding is stated as a cost of change, and every proposal as a change that gets cheaper. A principle on its own is never the reason.

Three more things both books hold:

- **Weigh by where the work is.** A system's complexity is each part's complexity weighted by the time people spend there (PoSD 2). Complexity nobody touches is nearly free. Git history says where the time goes.
- **Design is continuous.** Complexity arrives in hundreds of small pieces, so the answer is a steady 10 to 20 percent of effort on design and no tolerance for small rot (PoSD 2, 3). Boundaries are not decided once: "You watch... It takes a watchful eye" (CA 25). Architecture is important and never urgent, so it loses unless someone fights for it (CA 2).
- **Every element has to pay for itself.** Each interface, class, layer and argument adds something to learn, and must remove more complexity than it adds (PoSD 7). Full boundaries are expensive, and "over-engineering is often much worse than under-engineering" (CA 25).

## What each book adds

**PoSD works at the scale of a module.** Make modules deep: much function behind a small interface (4). Hide each design decision in one place (5). Prefer somewhat general-purpose interfaces (6). Give each layer a different abstraction (7). Pull complexity down into the module so callers don't carry it (8). Decide together-or-apart by what shares knowledge (9). Define errors and special cases out of existence (10). Design it twice (11). Make the code obvious and consistent, with comments for what the code can't say (12 to 18).

**CA works at the scale of the system.** Source dependencies point from details (UI, database, framework, devices) toward policy (business rules), never back (22). Group what changes together, separate what changes for different reasons (7, 13). No cycles; depend toward stability; make what many depend on abstract (14). Draw boundaries between what matters and what doesn't, as late and as cheaply as possible (15, 17, 24, 25). The top level should say what the system does (21). Tests are part of the system and must not be coupled to its structure (28). Use the language to enforce the shape, or it erodes (34).

## Where they pull apart, and the ruling

These are defaults. A project's own house rulings, recorded in its ledger, come first.

**1. Small pieces or deep ones.** CA's principles split by reason to change (SRP, ISP); PoSD warns that splitting makes shallow modules and "classitis". They agree more than it looks: SRP in CA is "a module should be responsible to one, and only one, actor", which is about who asks for changes, not about size.
*Ruling:* split along reasons to change, never by line count. After a split, each piece must still be deep. If two pieces can only be understood together, the split was wrong.

**2. More boundaries or fewer interfaces.** CA puts interfaces and data structures at every boundary; PoSD counts pass-through layers and one-implementation interfaces as pure cost.
*Ruling:* a boundary is worth it where the two sides change at different rates or for different reasons, or where one side is hard to test. Evidence, not possibility: friction you can point to in the history, or a change that is truly coming. Start partial (a facade, one interface) and finish it when ignoring it costs more than building it. A boundary with nothing varying behind it gets removed.

**3. Remove duplication or tolerate it.** PoSD: repetition means a missing abstraction (9). CA: much duplication is accidental; code that looks alike but changes for different reasons should stay separate (16).
*Ruling:* ask whether a change to one copy would always force the same change to the other. If yes, it is one piece of knowledge: give it one home. If the copies answer to different people or would drift, leave them apart. The history usually answers it.

**4. Plan ahead or wait.** PoSD wants interfaces somewhat general-purpose; CA wants options kept open; both warn against building for futures that don't come.
*Ruling:* generalise the interface, not the implementation. Build what today needs, behind an interface that doesn't name today's caller. Keep an option open when it is cheap; pay for one only when there's a named change behind it.

**5. Layers as rings or layers as abstractions.** CA's rings (entities, use cases, adapters, frameworks) are about dependency direction. PoSD's rule is that adjacent layers must offer different abstractions.
*Ruling:* both tests apply to every layer. It must point the right way and it must do something its neighbour doesn't. The rings are "intended to be schematic" (CA 22): the count is not the point, the direction is.

**6. Hide it or expose it.** Hiding goes too far when callers need what was hidden (PoSD 5.9, 10.10).
*Ruling:* hide what callers don't need, expose what they do, and make the common case need nothing.

## Misreadings to refuse

- "Clean Architecture means four folders and an interface per class." Martin calls full boundaries expensive and devotes a chapter to partial ones.
- "Deep modules means big files are good." Deep means a small interface relative to what it does. A big file with a wide interface is just big.
- "Single responsibility means do one thing." It means one reason to change.
- "Never repeat yourself." See ruling 3.
- "The numbers are the goal." Martin offers his metrics as imperfect signals. A scan number is a place to read code.
