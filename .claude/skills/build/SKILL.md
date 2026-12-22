---
name: build
description: "The fixed core of a builder's work: read inputs as the brief names them, at the named commit, edit by scripts that assert their counts, run each planned check with a fault planted once, run the project's tests and lint, list what the change makes wrong elsewhere, what a build is not asked to do, and the report. Use when a brief asks you to build, that is, to make or change files (code, scripts, configuration or text) by a planned step."
---

# build

Use this skill when your brief asks you to build. Your brief names the files you make or change, your inputs at a commit, and the scripted checks of the job's plan. Where your brief is more specific than this page, follow the brief and say so in your report.

## 1. The fixed core

1. **Read each input as your brief names it,** at the commit your brief names: whole where the brief says whole, else the part it names. Do not read a record the brief marks "not to be read". Do not work from a summary of an input, or from memory.
2. **Edit by script.** Make every edit by a script that asserts the count of its changes: it states how many replacements it expects, and stops without writing if it finds another number. Keep the script with the job (`work/<task>/scripts/`; a private folder, when the project sets one, holds the work folder). Name it without a version or copy mark, e.g., `_v2` or `_final`. A file whose result would be the same is not rewritten. For a project's own product code, the skill `programming`, [section 2](../programming/SKILL.md#2-how-product-code-is-edited), says how edits are made and checked.
3. **Check the diff.** After each edit, read the diff and the region around it again. An edit that landed is not yet a checked file.
4. **Run the plan's checks, each with a planted fault.** Run each scripted check the plan names. Once per check, plant a fault it should catch, show that the check fails on it, then remove the fault and show that it passes. A check that cannot fail proves nothing.
5. **Run the project's tests and lint** on what changed: `python3 -m pytest tests/` for tools and hooks, `python3 tools/lint_skills.py` for skills, agents, settings and the files the base renders (template syntax left in them), and any other check the project's `CLAUDE.md` names. Paste each result line.
6. **List what the change makes wrong elsewhere, and what no document says yet.** Search the repository for the terms, names and paths the change touches. In your report's section headed `Documentation to update`, list each passage of a document that no longer matches what the code does, with `file:line` and a quote, and each new behaviour that no document describes yet, with the document where it belongs. Make each one list item, starting `Wrong:` or `New:`, with the file and the point on its first line; write `None.` when there is none. When the coordinator files your report, `tools/file_report.py` makes each item a to-do item for the documentation. Do not fix files your brief does not assign; the coordinator decides.
7. **Text people read.** Where your build writes text a person reads (documentation, comments, messages, a test page), read the skill `plain-writing` before your first edit.
8. **Shared code.** Code that two scripts share lives in a file of its own, which both call. Never keep a copy of it inside each script.
9. **A tool's exit code on its own fault.** A tool of the pipeline exits 2 on a fault of its own. Such a fault is an input it cannot read, a wrong command line, or a command it needs that cannot answer. Its error goes to its error output. Exit 1 stays for the failure the tool exists to report.

   A hook's own error takes the code of its event, which its docstring gives.

## 2. Not asked

A build does not do these, unless the brief asks:

- a runner that rebuilds every file from the starting commit;
- a closing count where the plan's checks already count;
- fresh planted faults in a tool whose code and environment have not changed since its faults were last planted; a new check of this build still gets its planted fault;
- the verifier's re-run of the build;
- changes to files the brief does not assign, however small.

## 3. Your report

1. The opening the standing block gives (its item 10).
2. A short section in plain words for the owner: what you built, what the checks showed, and what waits on them.
3. Then your brief's sections, in its order. They include at least:
   - each file written or changed, with the edit script and its asserted counts;
   - each check run, its planted fault, and its fail and pass outputs, pasted;
   - the test and lint results, pasted;
   - the section `Documentation to update` (section 1, item 6), under that heading;
   - each departure from the brief, with its reason;
   - what you could not do, and why.

Paste outputs; do not describe them. A clean build, parse or compile is not a check of the content: the job's check level still runs its checks (`records/RULES.md`, section 4.6).
