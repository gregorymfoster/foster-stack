# The lenses

Eight questions to put to the codebase. Each has what the books say, where to look, the smells, the moves that fix them, and how the idea goes wrong when pushed too far. **CA** is *Clean Architecture* and **PoSD** is *A Philosophy of Software Design*; the number is the chapter. Scan section names are in quotes. For tradeoffs between lenses, see [two-books.md](two-books.md).

Rate each lens **Strong**, **Sound**, **Slipping** or **Weak**, with one line of evidence. Say "not examined" where you didn't look.

Contents:

1. Does the structure follow the way the system changes?
2. Which way do the dependencies point?
3. Are the modules deep?
4. Does every layer and boundary earn its keep?
5. Does the code say what the system is?
6. Can errors and special cases be designed away?
7. Are the tests part of the design?
8. Is the investment going where the work is?

## 1. Does the structure follow the way the system changes?

**Books.** Gather what changes for the same reason and at the same time; separate what changes for different reasons (CA 7 and 13: single responsibility by actor, common closure). The first symptom of complexity is change amplification (PoSD 2). Structure that mirrors the order things run in (read, then process, then write) spreads one piece of knowledge across the steps (PoSD 5, temporal decomposition).

**Look at.** "How far a change spreads", the cross-component and "config" pairs in "Files that change together", the commits you replayed. Folders named for technical roles (controllers, models, services, hooks, utils) against folders named for what the product does.

**Smells.** One feature means edits in five folders. Two files that always change together live far apart. One module edited by different people for unrelated reasons. Pipeline stages that each re-parse the same format.

**Moves.** Move code so each decision lives in one place. Package by component or feature, with one front door (CA 34). Split a module along who asks for its changes. Merge stages that share knowledge of a format.

**Too far.** Merging things that only look alike. Two screens with similar code that change for different reasons are accidental duplicates, and unifying them couples them (CA 16).

## 2. Which way do the dependencies point?

**Books.** Source dependencies point from details toward policy: from UI, database, framework and devices toward the business rules, never back (CA 22, the Dependency Rule; CA 11). A rule's level is its distance from input and output (CA 19). No cycles; depend in the direction of stability (CA 14). Underneath all of it: don't depend on volatile things (CA 28).

**Look at.** "Dependency cycles", "Dependencies pointing at less stable code", "Depended on and still changing", "Outside packages by reach". The imports at the top of the core files. Where the clock, network, file system and environment variables are read.

**Smells.** Rule code imports the ORM, the HTTP client, the UI kit or framework types. A cycle between two components. A `shared/` or `common/` that imports from features. I/O in the middle of a calculation. A module everything imports that changes every week.

**Moves.** Invert one edge: the policy side declares the small interface it needs and the detail implements it. Move the shared piece down to break a cycle. Compute decisions as plain data and do I/O at the edge (CA 23, humble object). Wire the concrete details together in one place at startup (CA 26).

**Too far.** An interface in front of something that doesn't change. Depending on the concrete and stable (the standard library, a settled format, a database you will never swap) is fine.

## 3. Are the modules deep?

**Books.** The best modules give a lot of function behind a small interface; the interface is what the module costs everyone else (PoSD 4). Each design decision should be hidden in one module; when two modules know it, it has leaked (PoSD 5). A simple interface matters more than a simple implementation, so pull complexity down (PoSD 8). Somewhat general-purpose interfaces are deeper; keep special-purpose code out of general mechanisms (PoSD 6, 9). Don't make callers depend on what they don't use (CA 10, 13). A package whose every file can be imported is a folder, not a module (CA 34).

**Look at.** The exposure column in "Components", "Widest interfaces", "Thin files", hidden pairs. What a caller must do before and after each call. How many options and config values a caller must supply.

**Smells.** A wrapper whose interface is as complicated as its body. Callers repeating the same three-step ritual. Getters and setters that expose the representation. The common case needing knowledge of rare features. Config knobs that push a decision onto every caller. A file format, schema or protocol known in several places. One caller's special case living inside a general mechanism. A `utils` grab bag.

**Moves.** Merge a shallow module into its only user or its only dependency. Fold the ritual into one call with good defaults. Replace representation access with operations that say what, not how. Handle the hard part once inside instead of in every caller. Give leaked knowledge one owner. Split the general mechanism from the special use and push the special part up. Make internals private and leave one front door.

**Too far.** One giant module. Hiding what callers really need (PoSD 5, 8). Building general features nobody asked for: general-purpose is about the interface.

## 4. Does every layer and boundary earn its keep?

**Books.** Adjacent layers should offer different abstractions; pass-through methods, pass-through variables and look-alike layers add interface without adding function (PoSD 7). Boundaries belong between things that change at different rates. Full ones are expensive, so start partial and build the real one when ignoring it costs more than building it (CA 17, 24, 25). Services are not boundaries by themselves: coupling through shared data survives the network hop (CA 27).

**Look at.** The use cases you traced, hop by hop. Interfaces with one implementation. Types copied field by field between layers. "Outside packages by reach". "Thin files".

**Smells.** Controller, service, manager, repository, where three of the four only forward the call. Arguments or context threaded through layers that don't use them. An interface with one implementation and no test double. Three types with the same fields. And the opposite, a missing boundary: a vendor SDK or framework type used in dozens of files; rules that can't run without a browser, a database or the network.

**Moves.** Collapse a layer that adds nothing, or give it a real job. Replace threaded arguments with a context object, or move the decision down. Wrap a volatile vendor or framework in one deep module that the rest of the code talks to. Start with the cheapest boundary that removes the friction.

**Too far.** In both directions. Clean Architecture is not four layers and an interface per class. Deep modules is not "no layers": a boundary in front of real volatility pays for itself.

## 5. Does the code say what the system is?

**Books.** The top level should shout the domain, not the framework (CA 21). UI, database and framework are details, decided late and kept at arm's length (CA 15, 30 to 32). A system should be obvious: a reader's quick guess about where something lives should be right (PoSD 2, 18). Consistency lowers cognitive load (PoSD 17). A name that is vague or hard to choose points at a muddled design (PoSD 14).

**Look at.** The top two levels of the tree. Module names. The README's description against the tree. The newcomer test: for each likely next change, can you tell in a minute where the edit goes?

**Smells.** The top level is the framework's template. A domain concept with no home, or three names for one thing. `utils`, `helpers`, `misc`, `common`, `manager`, `data`. The same job done three ways. A decision that spans modules and is written down nowhere.

**Moves.** Regroup by what the product does. Rename to the domain's words, one name per concept. Pick one way and convert the stragglers. Write the missing design note where a reader will meet it (PoSD 13).

**Too far.** Renaming sprees with no structural gain. A folder taxonomy deeper than the code.

## 6. Can errors and special cases be designed away?

**Books.** Exception handling and special cases are among the worst sources of complexity. Define errors out of existence by changing what the operation means; otherwise mask them low down, or handle many in one place high up; crash on what can't be handled (PoSD 10). Design the normal case so it covers the special ones: "no selection" becomes an empty selection.

**Look at.** Search for try, catch, except, throw, Result; for null, undefined and optional checks; for boolean parameters and mode flags. Count the error types. Find where each error is finally handled.

**Smells.** Every caller wraps the same call in the same try. An "is there one?" flag checked everywhere. Boolean arguments that switch behaviour. Errors thrown because the author didn't know what to do. Config exported instead of decided.

**Moves.** Redefine the call so it always succeeds meaningfully (deleting what's absent does nothing; out of range gives empty). Represent "none" as an empty value of the same type. Recover inside the module that knows how. One handler at the top for the rest.

**Too far.** Swallowing failures a caller must know about: lost data, a failed payment (PoSD 10).

## 7. Are the tests part of the design?

**Books.** Tests are the outermost component: they depend on the system and nothing depends on them. Tests tied to structure (a test class per class, rules checked through the GUI) are fragile and make the code rigid; give them an API that hides the structure (CA 28). Put what's hard to test behind a humble object and keep the logic on the testable side (CA 23). Unit tests are what make refactoring safe, and they come after design, not instead of it (PoSD 19).

**Look at.** What a typical test must set up. Tests near the hotspots. Mocks. What breaks when something is renamed or moved.

**Smells.** Rules reachable only through the UI or a live database. Heavy mocking of internals. A test file mirroring each source file's private functions. Refactors that break many tests without changing behaviour. Hotspots with no tests.

**Moves.** Test through the component's front door. Extract decisions into pure functions and test those. A small testing API that puts the system into a state. Fakes at the real boundaries (storage, network, clock) instead of mocks of internal classes.

**Too far.** Abstractions that exist only so something can be mocked.

## 8. Is the investment going where the work is?

**Books.** Complexity is incremental, so you sweat the small stuff (PoSD 2). Working code isn't enough: spend 10 to 20 percent on design, continually, because delay makes every cleanup bigger and less likely (PoSD 3). Architecture is the important thing that is never urgent (CA 2).

**Look at.** "Hotspots" and its fixes column. "Largest files", and whether they grew since the last scan. TODO, HACK and FIXME near hotspots. The scoreboard history in the ledger.

**Smells.** The same few files in every change and every fix. A hotspot that only grows. Workarounds on workarounds. "Temporary" flags older than six months. The scoreboard drifting the wrong way from run to run.

**Moves.** Attach one small design improvement to the next change that touches each hotspot. Split a hotspot along its reasons to change. Delete dead flags and dead code. Turn a lesson that keeps recurring into a rule the scanner checks.

**Too far.** Rewrites. Polishing code nobody touches: "Isolating complexity in a place where it will never be seen is almost as good as eliminating the complexity entirely" (PoSD 2).
