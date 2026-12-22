---
name: project-setup
description: The first-session interview that fills the project-specific parts of CLAUDE.md (what this project is, the project's own rows of "Where information lives", the owner's standing preferences) and seeds records/PRINCIPLES.md where it exists (also when principles are switched on in a running project), then checks the agent types, the lint and the tests. Use in a new project's first session, when CLAUDE.md still says "None recorded yet", or when the owner asks to redo one part of the setup.
---

# Project setup: the first-session interview

The setup asks the owner what the project is and how they want it run, and writes their answers into `CLAUDE.md`. It records the owner's words. It never guesses.

## 1. Rules for the whole interview

1. **One question at a time**, each with a lean where one exists (`records/RULES.md`, section 1.6). Wait for the answer before the next question. If the project uses saved cards, the skill `cards`, section 1, item 1, says which questions go on a card.
2. **Record the owner's words, never an interpretation** (`records/RULES.md`, section 7, item 3). Quote them where the exact wording matters.
3. **Never infer a preference from circumstances** (`records/RULES.md`, section 1.4).
4. **Show each edited section before and after**, and write it only on the owner's yes.
5. **Change information by the one procedure** of `records/RULES.md`, section 7 (changing information).
6. **Commit on `wip/project-setup`** and push as you go ([section 5](#5-commit-and-checks)).

Write every question and entry by the skill `plain-writing`.

## 2. Before the first question

1. Check the branch: `git branch --show-current`. Create `wip/project-setup` from the default branch. If another session may share this folder, use a git worktree instead of switching its branch (the skill `close`, section 4, item 1).
2. Check where the project would publish, before anything is written. Run `git remote get-url origin`; if it fails, there is no remote, so go on. If the origin is on GitHub and `gh` is available, run `gh repo view <owner/repo> --json visibility,isFork`. If the repository is public, or its visibility cannot be found, warn the owner that the answers go into tracked files that anyone can read once pushed, and wait for their go-ahead.
   - For a project with a private folder, also name the tool that publishes a copy without that folder to a separate repository: `python3 tools/export_public.py <public working copy>`. It never pushes, and its docstring says what the copy still holds.
3. Read `CLAUDE.md` whole, `records/RULES.md`, and `records/PRINCIPLES.md` if it exists (a private folder, when the project sets one, holds it). Note which sections still hold "None recorded yet; the skill `project-setup` fills this." A section that already holds content is updated by the one procedure, never overwritten.
4. Ask the owner whether material already describes the project (a README, a brief, a plan, notes). If they point at some, read it and propose entries from it in [section 3](#3-the-interview). Each proposed entry is shown with its source, for the owner's yes; nothing in it is recorded as a preference unless the owner states it.

If the owner asks to redo one part only (e.g., "setup, preferences"), run that part alone, then [section 5](#5-commit-and-checks).

## 3. The interview

### 3.1 What this project is

Ask, one at a time:

1. What is the project for, in one or two sentences?
2. Who uses what it produces?
3. What does finished look like?
4. What is out of scope?

Write the answers under `## What this project is`, replacing the "None recorded yet" line.

### 3.2 Where information lives

The base rows of the table are already in `CLAUDE.md`. Ask what kinds of information this project will keep that no base row covers (e.g., requirements, data sources, decisions on the design, reference material). For each kind:

1. Propose one home: one file, or one folder with one entry per thing. Recommend an existing home where one fits.
2. On the owner's yes, add the row to the table under `## Where information lives`.

Each kind gets exactly one home. If two kinds would share a file, say so and ask. Create a home's file only when the owner agrees, with a one-line header that says what it holds.

### 3.3 The owner's standing preferences

Ask about each topic below, one question at a time. Record only what the owner states; a topic they leave open stays unrecorded.

1. The language of the project's texts, and the spelling variety (e.g., British or American English).
2. How they want to be asked: how much detail on a question, and when to ask before acting.
3. What may run while they are away, and what must wait for them.
5. Anything the coordinator must never do in this project.
6. Any other preference they want every session to follow.

Write each answer as one entry under `## The owner's standing preferences`, replacing the "None recorded yet" line. One preference, one entry.

### 3.4 Abbreviations the owner reads

The code detector, `tools/detect_codes.py`, flags abbreviations in messages to the owner, except the words of its allow list, `tools/code_allow.txt`.

1. Ask, as one plain chat question, which abbreviations the owner reads without a gloss. Show the shipped list from `tools/code_allow.txt`, each word with its reason.
2. Edit `tools/code_allow.txt` to match the answer: add each word they name, as `WORD  the owner reads it`; remove each shipped word they do not read. When the project sets a private folder, a word that must not be published goes into `code_allow.txt` in that folder instead.

### 3.5 Principles (only if `records/PRINCIPLES.md` exists)

Ask whether the owner holds standing principles that every proposal must respect (e.g., "prefer an existing standard over a new term"). Seed `records/PRINCIPLES.md` with each one they state, numbered from 1, in their words, and set its version to 1. Add none they did not state. A principle that is also a preference is recorded in one of the two files only; the other points to it.

When principles are switched on in a project that already runs (the skill `base-update`), nothing moves by itself:

1. Read the owner's standing preferences in `CLAUDE.md`. Pick each one that is a principle, by its definition in the skill `coordinator`, section 10.
2. For each one, offer to move it into the register, one question at a time, with your lean.
3. On the owner's yes, write it in the register in their words, raise the register's version, and delete it from the preferences. The map of `CLAUDE.md` already points to the register, so the principle lives in one home.

## 4. Show and write

For each section edited in [section 3](#3-the-interview):

1. Show the section as it is now and as it would be, in full.
2. Write it on the owner's yes; on a change, show it again.
3. Run every other step of the procedure of `records/RULES.md`, section 7, for each change.

## 5. Commit and checks

1. Check the branch, then commit each written section to `wip/project-setup` with a message that names it, and push the branch.
2. Check the agent types: run `python3 tools/check_agent_types.py`, or read its result in the start hook's output. On a finding, tell the owner. Agent definitions load at session start, so a fix shows only in a new session.
3. Show the owner the list of the suite's commands, `tools/suite.json` (`{"commands": ["python3 -m pytest -q"]}` as copier writes it), and ask them to confirm or change it. With an empty list, the suite's checks are off.

   Commit a change of the list on `wip/project-setup` first, since the runner refuses a folder with changes not yet committed (the skill `close`, section 4). Then run the lint and the suite, and show their results:

   ```bash
   python3 tools/lint_skills.py
   python3 tools/run_suite.py
   ```

   A failure is fixed on `wip/project-setup` if the setup caused it, or reported to the owner if it did not.
4. Bring the tracking files up to date, by sections 3 and 4 of the skill `close`. A private folder, when the project sets one, holds them:
   - with `records/STATE.md`: rewrite its first line and its "Next" list, and add a to-do row with `python3 tools/backlog.py add` for each part of the setup that remains. Write them in a worktree of the default branch (the skill `close`, section 4, item 3). Each row's `--for` is the owner's name for the first version the project will tag (e.g., `v0.1.0`) or `"later: <the event>"` for a part the owner defers;
   - with `TODO.md`: delete row T1, add a row for each part that remains, and write the next first line.
5. Tell the owner what was recorded, what was left open and why, and the check results. Merge `wip/project-setup` into the default branch only on their yes.
