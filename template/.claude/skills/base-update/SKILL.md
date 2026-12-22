---
name: base-update
description: How to pull improvements of the project base into this project with `copier update`, report first - on its own branch, listing each changed file with what the base changed and whether the project had edited it, resolving conflicts in favour of the project's deliberate content, running lint and tests, and merging only on the owner's yes. Use when the owner asks to update from the base, when a new base version is announced, or when a base file here needs a fix that every project should get.
---

# Base update

This project was made from a Copier template, the base. `copier update` merges what changed in the base since the last update into the project. "Applies cleanly" is not "correct": a base change to a file the project rewrote can merge without a conflict and still be wrong for this project, and that silent case is worse than a conflict. So the update runs on its own branch, the coordinator reports what it changed, and the owner decides. Nothing reaches the default branch before their yes.

## 1. Rules

1. Work on the branch `wip/base-update`, never on the default branch.
2. The report stops before acting: nothing is merged, and no conflict is settled against the project, until the owner answers.
3. Never resolve a conflict by dropping the project's own content without the owner's yes.
4. Never edit `.copier-answers.yml` by hand. Copier writes it; `copier update` reads it to know the base version and the answers. To change an answer, run `copier update` with `--data <name>=<value>`.
5. Never pass `--trust` (it lets the base run tasks and extensions) without the owner's yes. Each `copier update` or `copier recopy` with `--trust` is put to the owner in a permission prompt. Their yes in that prompt is the yes this rule asks for. A `copier copy` with `--trust` is not put to them.
6. Where a verdict is unsure, it is `CHECK`, never `TAKE` ([section 3](#3-the-report)).
7. The update never touches the files that the base's `copier.yml` lists under `_skip_if_exists`: copier leaves an existing copy as it is. They include the project's live records and its own allow lists. A base change to one of them shows only in the comparison renders of step 3; it reaches the project only by hand, on the owner's yes.

   Two kinds of change of an answer are the exceptions, both in step 11. An answer that switches one of these files off deletes it, even when the project edited it. The register of principles and the old tracking's files are examples. A new private folder deletes the live files among them and writes blank copies at their new places.
8. If the project uses saved cards, the skill `cards`, section 1, item 1, says which questions go on a card. An answer to a new base question and a `CHECK` item are among them.
9. The base this project came from is updated by this skill. At each start, the start script, `tools/start.py`, says when the base has a newer version; tell the owner in the opening message.

## 2. Steps

1. **Branch.** Check the branch (`git branch --show-current`). From the default branch, create `wip/base-update`; if another session may share this folder, use a git worktree (the skill `close`, section 4, item 1). `copier update` refuses a dirty tree ("Destination repository is dirty"), so commit or stash first. Note the pre-update commit: `git rev-parse HEAD`.
2. **See the new version and its questions.** Read `_src_path` and `_commit` in `.copier-answers.yml`. By default copier takes the newest version tag of the base; `--vcs-ref HEAD` takes its latest commit. Compare the base's `copier.yml` with the answers file. For each new question, ask the owner, one at a time, with the default as the recommended option. The recorded `_commit` must still exist in the base repository: a squash merge or a rewritten history of the base breaks the update. The base therefore releases by tags on its `main` branch and never rewrites `main`; if copier cannot find the commit, stop and tell the owner.
3. **Render both base versions for comparison**, into the session's scratch directory:

   ```bash
   git show HEAD:.copier-answers.yml > <scratch>/answers-old.yml
   copier copy --quiet --defaults --vcs-ref <old _commit> --data-file <scratch>/answers-old.yml <_src_path> <scratch>/base-old
   ```

   After the update, render `<scratch>/base-new` the same way, with the new `_commit` and the new answers file: the working tree's `.copier-answers.yml` after the update.
4. **Run the update**, inline conflict markers being the default. When the update changes `tracking`, first run `python3 tools/switch_tracking.py --to <mode>` and commit what it writes (step 11):

   ```bash
   copier update --skip-answered --defaults --conflict inline [--vcs-ref <ref>] [--data <name>=<value> ...]
   ```

   `--pretend` runs it without changing anything, but prints little; the branch is the real preview. `--defaults` keeps copier from waiting for an answer and gives each new question its default, so pass the owner's answers from step 2 with `--data`. `--conflict rej` writes `.rej` files instead of markers.
5. **List what changed.** `git status --short` shows every file the update touched; `UU` marks a conflict. For each file, write down:
   - what the base changed: `diff <scratch>/base-old/<file> <scratch>/base-new/<file>`;
   - whether the project had edited it: compare `git show HEAD:<file>` with `<scratch>/base-old/<file>`; any difference is a project edit;
   - its verdict ([section 3](#3-the-report)).
6. **Resolve conflicts.** A conflict means the base and the project both changed the same lines; find them with `git diff --name-only --diff-filter=U` and the markers `<<<<<<< before updating` and `>>>>>>> after updating`. Keep the project's content where it was deliberate: a project rule, a preference, a path, a wording the owner chose. Take the base's content where the project had not chosen otherwise. Where the choice is not clear, keep both sides marked and ask. Mark each resolved file with `git add <file>`. No marker and no `.rej` file may remain.
7. **Check.** Stage the update's new files first, by name (`git status --short` marks them `??`). The gate, and a project's test that runs it, count a file a record names only once git tracks it. Then run the lint, the guards, and every other check `.github/workflows/ci.yml` runs but the suite:

   ```bash
   python3 tools/lint_skills.py
   python3 tools/security_guards.py
   ```

   The suite runs after step 8: its runner tests only committed content (the skill `close`, section 4, the bullet "The whole suite first").

8. **Commit and push** to `wip/base-update`, with a message naming the base version. Commit `.copier-answers.yml` exactly as copier wrote it. Where the update changes `records/RULES.md`, first show the owner each entry it changes, before and after (`records/RULES.md`, section 7.5).

   Then run the suite on that commit, `python3 tools/run_suite.py`, started as the skill `close`, section 4, says. Its passing run is what the merge of step 10 needs.
9. **Report to the owner** ([section 3](#3-the-report)), and stop.
10. **On their answer**, revert each file they declined (`git checkout <pre-update commit> -- <file>`), commit, run the checks again, and merge into the default branch only on their yes.
11. **An answer changed.** When the update changes an answer, e.g., `--data use_principles=true` in step 4, add these steps before the merge:
    - principles switched on: run the skill `project-setup`, section 3.5, which offers to move each principle among the preferences into the register;
    - tracking changed: copier deletes the old tracking's files, edited or not. So before step 4, run `python3 tools/switch_tracking.py --to <mode>` and commit what it writes, on `wip/base-update`, the one `wip/` branch where tracking files are committed (the skill `close`, section 4, item 3). The script carries the open rows and the first line into the new tracking's files, which the update keeps, and the rest into `records/TRACKING_ARCHIVE.md`. A private folder holds that file too. Show the owner what it printed;
    - private folder changed: the update removes the base's live files from their old places and puts blank copies at the new ones. So right after step 4, before anything is committed, run `python3 tools/move_live_files.py --base-old <scratch>/base-old`, with the old render of step 3. It brings back each live file's content in its new place and stages the moves; its docstring gives the rest. Its exit 3 sends the conflicts it leaves to step 6. A path written inside a moved file still names the old place: fix each one by hand. Step 8 commits the moves (the skill `close`, section 4, item 3);
    - saved work orders switched on: each job under way needs a saved, approved plan before its next agent launch (the skill `coordinator`, section 2.1).

For more than a handful of changed files, the verdicts may go to a fresh `verifier` agent on a brief: the list of files, the two base renders, the project's history (`git log --stat` on each file), and section 3 of this skill. It edits no file, and returns the report below.

## 3. The report

The owner answers per group, not per file. Give each changed file one verdict:

- **`TAKE`**: fixes a defect or adds a guard in something the project uses, and does not undo a project edit.
- **`CHECK`**: useful, but it touches a file the project edited, or it changes behaviour. Say in one sentence what the owner must decide.
- **`SKIP`**: concerns something the project does not use, or the project already covers it. Say which.

The report holds, in plain words by the skill `plain-writing`:

1. **Groups**: one row per area (e.g., skills, hooks, tools, rules, `CLAUDE.md`), with the counts of `TAKE`, `CHECK` and `SKIP`, and one line on what the group brings.
2. **`CHECK` items**: one line each, the question the owner must answer, with a recommended answer.
3. **Conflicts**: each one, with how it was resolved and why.
4. **`SKIP` reasons**: one line per group.
5. **Check results**: lint, guards and tests.
6. **The grouped diff**, on request or where a `CHECK` item needs it.

Each verdict rests on what was read in the diff and in the project's files.

## 4. A fix that belongs in the base

A project edit to a base file that would benefit every project belongs upstream: make it in the base repository, as its own change on its own branch, and bring it back here with the next update. A project-only edit stays in the project; the next update keeps it and reports a conflict only where the base changes the same lines. A project adds its own permissions, hooks and ignore negations to `tools/security_allow.json`, each with its reason, never to `tools/security_guards.py`. An update leaves that file as it is (rule 7).
