---
name: programming
description: "The rules for a project's own code, read beside the skill `build`: look for code to reuse before writing, one home for each piece of logic, imports that point inward, the design patterns and when to leave them out, tests through in-memory stand-ins with each test shown to fail once, new dependencies proposed to the owner, the design note of a design task, and the checklist a verifier of code runs. Use when a brief asks you to write, change, design or verify a project's code."
---

# programming

Use this skill when a brief names it, for a task on a project's code. The skill `build` gives the method of the work, and this skill gives the rules for code. A maker of code reads both.

*Product code* is the code a project exists to make, with its tests. The code of the pipeline itself, e.g., a hook, follows the skill `build`. A brief for such code may name this skill too; its rules then hold, all but [section 2](#2-how-product-code-is-edited).

## 1. What to read

The brief says which kind of task it gives:

| The task | What its agent reads |
|---|---|
| A code task: write or change product code | [Sections 2 to 11 and 13](#2-how-product-code-is-edited), and the language part of each file it touches |
| A design task: propose how product code is laid out | [Sections 3 to 6, 8 and 12](#3-before-writing-look-for-code-that-exists) |
| A check of code: verify product code | The whole skill, and the language part of each file the change touches |

[python.md](python.md) is the Python part: the rules and examples for Python. Every project has this part.

A language part shows how the rules of this file are kept in its language, and adds rules of its own. It sets none of this file's rules aside.

## 2. How product code is edited

1. **The editor.** Write product code with the editor tool. The skill `build`, item 2, has edits made by script; that item holds for the pipeline's files, not for product code.
2. **A change repeated across files.** A change that repeats one edit across files, e.g., a renamed function, is still made by a script that asserts its count.
3. **Tests in place of counts.** Plant a fault in the code that each new test covers, and show that the test fails. Remove the fault, and show that the test passes. This is the method of the skill `build`, item 4, applied to each new test.
4. **The diff.** Read the diff after each edit (the skill `build`, item 3).

## 3. Before writing: look for code that exists

1. **Read first.** Read the code the change touches, and each place that calls it.
2. **Search.** Search the project for code that does the job, or a part of it. Search by the task's names, its domain's words, its literal values and its data's field names.
3. **Reuse or extend.** Call what the search finds. Where it does almost the job, extend it with a parameter or a case, and run its tests. Never write a second version beside it.
4. **Report.** The report lists each search with its command and its hits, and for each hit, whether it was reused or why it does not fit.

## 4. One home for each piece of logic

Each piece of logic lives in one place, which every other place calls. Copies drift apart: a fix lands in one and not in the other.

1. **Copies.** A copy repeats any of these: a function or a block, a constant, a query, a validation rule, a type, or a test's setup. A literal with a meaning, e.g., a limit or an address, counts as a constant.
2. **Near-copies.** Two blocks that differ only in names or values become one function, with the differences as its parameters. Tests that differ only in their values become one test over a table of cases.
3. **The second use moves the code.** When a second place needs code that lives inside another unit, move the code at once to a home that both import. The skill `build`, item 8, gives the same rule for the pipeline's scripts.
4. **Alike by chance.** Code that looks alike but follows two rules, which will change for separate reasons, stays apart. The report names each such pair and its two rules.
5. **Expected values.** A test writes out the values it expects, and does not compute them with the code under test. These values are not copies.
6. **Names.** A shared module is named for its one purpose, e.g., `dates`. Names such as `utils`, `helpers`, `common` or `shared` give no purpose and are not used.

## 5. Boundaries and the direction of imports

The code of a project falls into three layers, which each language part shows as folders:

- **the core**: the business rules and the project's own types;
- **the adapters**: one for each outside system that the code uses, e.g., a database;
- **the entry points**: where a run starts (a command or a page).

The rules:

1. **Imports point inward.** The core imports only the core and the standard library. An adapter imports the core, and an entry point imports both. No two modules import each other, directly or through others.
2. **Ports.** Where the core needs an outside system, it defines the interface it needs, in its own words: a *port*. An adapter implements the port. The tests implement it again as an *in-memory stand-in*, which keeps its data in memory and reaches no outside system.
3. **What the core is given.** The core takes the time, settings and random values as parameters; it reads no clock, environment or file itself. An entry point reads each key from the environment and passes it on. No key is written in code or in a file of the repository.
4. **No business rule outside the core.** An entry point builds the adapters and passes them to the core. An entry point or a component of the user interface reads its input, calls the core and shows the result.
5. **The import rule, tested.** Each project states its import rule in one sentence that names its folders, and a test in the suite checks it. Each language part shows such a sentence and its test.
6. **A small program.** A program of one file keeps the layers' order inside the file: the rules, then input and output, then the entry point. It is split into folders when a second adapter or entry point appears.

## 6. Design patterns

The table gives the patterns this skill expects. An interface earns its place by a second implementation, and the tests' in-memory stand-in counts as one.

| Pattern | Use it when | Leave it out when |
|---|---|---|
| Parameters for what the code needs | the code needs an outside system, the time or a setting | the code needs none of these |
| Port and adapter | the core calls an outside system | no outside system is called |
| Value object: immutable, checked when it is made, compared by its value | a value carries a rule, e.g., a duration is never negative | the value carries no rule |
| Entity: an object known by its identity | the object keeps its identity while its fields change | two objects with equal fields are the same thing |
| Use case: one function of the core for each action | an action combines rules and ports | the action is one call with no rule |
| Translation in the adapter: outside names and shapes become the core's types, and back | an outside system shapes its data in its own way | the data already has the core's types |

Any other pattern, e.g., an event bus, is named in the report with the problem it solves in the project. No pattern is added for a need that the brief does not name.

## 7. Size and shape

1. **One job per function.** A function does one thing. Where it needs comments to mark off its parts, each part becomes a function.
2. **Early return.** Handle the errors and the edge cases first, and return. The main path then needs no nesting.
3. **The project's limits.** Where the project's lint limits the length of code or the depth of nesting, new code stays within the limits, and no change raises them.

## 8. Dependencies

1. **What is there first.** Use the standard library and the project's present dependencies first.
2. **A new package waits.** A new third-party package, for the product or for its development, waits on the owner's word (`records/RULES.md`, section 1.1). Propose it with what it saves, its licence, the date of its last release, and the code it would replace.

## 9. Errors

1. **Catch what you can handle.** Catch the specific error, where you can act on it. Never catch every error to hide it, and never leave a handler empty.
2. **Check input at the edge.** An adapter or an entry point checks what comes from outside, and turns it into the core's types. In the core, a value object checks itself when it is made.
3. **Translate at the adapter.** An adapter turns each failure of its outside system into an error that the core defines, with the original attached.
4. **Say what was wrong.** A message names the value it got and what was expected.

## 10. Tests

1. **Each change has its tests.** The change brings a test for each rule, branch and error case it adds.
2. **The core without outside systems.** The core is tested through its ports, with in-memory stand-ins. Each stand-in has one home among the tests, and every test of its port uses it.
3. **None, one and several.** A function over a collection is tested with no item, one item and several. A fault that needs two items hides from a test with one.
4. **Shown to fail once.** Each new test fails once on a planted fault ([section 2](#2-how-product-code-is-edited), item 3).
5. **Adapters.** An adapter is tested with a stand-in for its outside system: what it sends, how it reads each answer, and how it translates each failure. A test that needs the real system, e.g., a key, is marked so that the suite runs without it. The report says how to run that test.
6. **Asynchronous code.** Each language part says how its tests run asynchronous code.
7. **In the suite.** The tests run in the project's suite, the commands of `tools/suite.json`. A new kind of test adds its command there.

## 11. Types, lint and format

1. **The suite's tools.** The project's type check, lint and formatter run as `tools/suite.json` lists them. New code adds no warning to their output.
2. **A missing tool.** Where the suite has none of these for a language in use, propose one to the owner ([section 8](#8-dependencies)).
3. **Types written out.** In a language with type annotations, each function of a module's public interface carries them.

## 12. A design task: the design note

A design task returns a design note for the owner's ruling, and no code. The note is owner text, written to the rules of the skill `plain-writing`: it opens with a summary in plain words. It then gives:

1. the problem, and what the design must do;
2. the code of the project that the design reuses ([section 3](#3-before-writing-look-for-code-that-exists));
3. the modules, each with its purpose and its layer ([section 5](#5-boundaries-and-the-direction-of-imports));
4. the import rule, in one sentence that a test can check;
5. the ports, each with its operations in the core's words;
6. the patterns chosen, and the options not taken, each with its reason ([section 6](#6-design-patterns));
7. each new dependency it proposes ([section 8](#8-dependencies));
8. the tests that will show that the design works;
9. each choice that waits on the owner, with its lean (`records/RULES.md`, section 1.6).

The code task that follows names the ruled note among its inputs.

## 13. What the report adds

Beside the report of the skill `build`, [section 3](../build/SKILL.md#3-your-report), the maker of code lists:

1. each search for existing code, with its command, its hits and what was reused;
2. each shared home made or used, and each pair of look-alikes kept apart, with its two rules;
3. each pattern used, with its reason;
4. each new test, its planted fault, and its failing and passing output;
5. the test of the import rule, and its output;
6. each dependency proposed to the owner;
7. each test that needs a real outside system, and how to run it.

## 14. The checklist for a verifier of code

A verifier of product code runs this list as the project's checklist (the skill `verification`, [section 4](../verification/SKILL.md#4-the-projects-checklist)). Each item gets one of the results that item 1 of that section names. Paste the output of items 1 and 2. Do items 3 and 4 before you read the maker's lists of searches.

1. **The suite.** Run the suite's tests, type check and lint for the files the change touches. A failure or a new warning is a finding.
2. **Copied lines.** Run the command below, with `base` set to the commit the work started from. Read each line it prints. A copied line of logic is a finding; an import, or the signature of a method that implements a port, is not.
3. **Near-copies.** For each new function, search the project for its distinctive names and literal values, and read each hit ([section 4](#4-one-home-for-each-piece-of-logic), item 2).
4. **Reuse missed.** Search for existing code that does the job of each new function ([section 3](#3-before-writing-look-for-code-that-exists)). A fit that the maker neither used nor explained is a finding.
5. **Names.** A new module whose name breaks [section 4](#4-one-home-for-each-piece-of-logic), item 6, is a finding, and so is a module with two purposes.
6. **Imports.** The test of the import rule runs in the suite and passes. Where the change adds or changes that test, the maker's report shows it failing once on a planted import.
7. **Layers.** A business rule outside the core is a finding. So is an outside system, the clock or a setting that the core reaches by itself ([section 5](#5-boundaries-and-the-direction-of-imports)).
8. **Tests.** Check [section 10](#10-tests), items 1 to 3. For each new test, the maker's report shows a failing run on a planted fault and a passing run.
9. **Errors.** Code that breaks a rule of [section 9](#9-errors) is a finding.
10. **Dependencies.** A dependency added without the owner's word in the job record is a finding.
11. **Patterns.** An interface with one implementation and no stand-in is a finding. So is a pattern outside the table of [section 6](#6-design-patterns) whose reason the report does not give.
12. **Keys.** A key or a password written in code or in a file of the repository is a finding.
13. **The report.** Each list of [section 13](#13-what-the-report-adds) is there, or says "none" with its reason.

The command of item 2 runs in `bash`, from the project's top folder:

```bash
base=main   # the commit the work started from
trim() { sed 's/^[[:space:]]*//; s/[[:space:]]*$//' | awk 'length >= 30'; }
awk 'NR == FNR { new[$0]; next } $0 in new { n[$0]++ } END { for (s in n) if (n[s] > 1) print n[s] "x  " s }' \
  <({ git diff -U0 "$base" -- . | grep -v '^+++ ' | sed -n 's/^+//p'
      git ls-files -z --others --exclude-standard | xargs -0 -r grep -hIs ''; } | trim) \
  <(git ls-files -z --cached --others --exclude-standard | xargs -0 -r grep -hIs '' | trim)
```

It prints each line of 30 characters or more that the change adds and that now stands in 2 or more places. Each line comes after its number of places. Moved code is not printed, since its old place is gone. `git grep -nF '<the line>'` finds the places of a line.
