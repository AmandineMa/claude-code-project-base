---
name: close
description: "How the coordinator closes a milestone (a day's end, a delivery, a session switch) or a session: answering filed checks, spot-checking quotations, process disclosures, bringing the state file, the to-do table and the session record up to date, the index of current documents, running the close-out gate, committing, pushing and merging the checked work at each milestone, and delivering a project that has no remote. Use at a milestone, at a session's end, before any commit or push, when a push is refused, or when the context has degraded and a fresh session should take over."
---

# close

Use this skill in these cases:

- at a milestone: a day's end, a delivery or a session switch;
- at a session's end;
- whenever you commit or push, or a push is refused.

## 1. When a close runs

1. A close runs at each milestone and at a session's end. It answers what was filed, brings the tracking up to date, commits and pushes.
2. The coordinator goes on past summaries of its context. When it switches to a fresh session is ruled in `records/RULES.md`, section 5.5. A degraded context shows when the coordinator forgets rulings, repeats work, or loses the thread. A context summarised several times before a long job is a reason to switch too.

   Once the context passes 250,000 tokens, the coordinator says so before multi-step work. Its first line gives the measured figures and offers to switch. While an agent of the session is still at work, the switch waits for it (section 5, item 1). Every reply ends with the closing line of `records/RULES.md`, section 2.2. Before a switch, it closes.
3. A fresh session resumes from `records/STATE.md`, the to-do table and the job records alone.

## 2. Before the close

1. **Answer each check filed since the last close.** Repair the findings graded certain: apply the checker's exact replacement text by script. Decide the findings that rest on judgement, and record the reasons in the job record (`work/<task>/JOB_<task>.md`). A finding not acted on gets a disposition (`records/RULES.md`, section 5.6).
2. **Spot-check the quotations.** For each report filed, check a sample of its quoted witnesses against their source with `grep -F`. Record the hit rate in the job record. A miss reopens the report.
3. **The owner's words.** Read the conversation itself, not a memory of it, for each ruling, instruction or rule of the owner not yet in a file. Record each one word for word, in quotation marks or block quotes, in the section `## The owner's words` of the job record it concerns (`records/RULES.md`, section 8). A rule that may hold beyond its case goes to the coordinator's procedure for a new rule (the skill `coordinator`).
4. **Process disclosures.** Record each step skipped or shortened for speed (e.g., a check not run, an approval taken from a decision's own wording rather than given on its own) as a process disclosure in the job record and in the session record's closing entry.

## 3. Bring the tracking up to date

1. **The state file, `records/STATE.md`.** It holds the current state only, within about 800 words. Its first line says what the next session does first, and whether a fresh session should take over, and why. Write that line under the title:

   ```
   Record state: <date> - <what the next session does first>. <Whether a fresh session should take over, and why.>
   ```

   Move each older line to `records/STATE_HISTORY.md`. The owner's words never live in the state file; they live in the job records.
2. **The to-do table, `records/BACKLOG.json`** (its rule: `records/RULES.md`, section 8.2). Change it only through `tools/backlog.py`:
   - add a row for each new open item, with the version it is for or `later:` and its event (`python3 tools/backlog.py add --help` gives its fields);
   - close each finished row the same day: `python3 tools/backlog.py close ID --by EVIDENCE`. The evidence names the file of the check, verdict or ruling that closed it, never a claim alone. The closed row moves to `records/STATE_HISTORY.md`;
   - when a row's source or its place moves (a section renamed, the state file rewritten), point the row at it again: `python3 tools/backlog.py edit ID --source PATH --at WHERE` (`--title` changes its title);
   - then run `python3 tools/backlog.py check`, and fix what it reports (`python3 tools/backlog.py edit ID --for F` sets what a row is for).
3. **The session record, `records/sessions/SESSION_<date>.md`.** Each session has its record, with its closing entry; a later session of the same date adds a number. Write its closing entry:
   - what the session did, with the job records that hold it;
   - what it left open, by the to-do rows that hold it;
   - the process disclosures;
   - the gate's clean run (item 5);
   - the hooks' refusals (item 6);
   - the session's test failures, where `tools/suite.json` names a command of the suite. Under the bullet `**Test failures this session, each with its cause:**`, give each failure and its cause (or the to-do row that analyses it). A gap in the pipeline adds the proposal put to the owner. Write "none" when every run passed. `python3 tools/closeout.py` checks this list where that check is on (item 5);
   - the commit pushed, by its short hash.
4. **The index of current documents.** Run `python3 tools/doc_index.py`. It writes the table of the current documents into `work/README.md`, between its two marker lines. The script's docstring says which files count as current documents, and when one shows as not checked. A merge conflict in the table is settled by running the script again, never by hand.
5. **The gate.** Before a delivery or a session close, run the close-out gate once, after the last edit and before the commit: `python3 tools/closeout.py`. It writes nothing in the project.
   - A run of the suite still in progress holds the gate: wait until it ends, and read its result with `python3 tools/suite_record.py`. A killed run leaves its marker `.claude/state/suite_running.json` behind; remove it, or start a new run.
   - Among its checks, `IX` fails while the index of item 4 is stale, and `JS` reports a current job record past its size limit. Close such a record, and open the next one, `JOB_<task>_2.md` (`records/RULES.md`, section 8).
   - An agent this session launched holds the close until it has finished. It may still run, or a restart may have stopped it. One whose turn ended without its report has paused, and holds it too. Wait for its report and file it; or resume it, or launch its brief again (the skill `coordinator`, section 7, item 5).
   - An agent no longer holds the close once a later agent of its brief has finished. An agent the owner stopped, whose brief is not to be run again, holds it until the stop is recorded. The record quotes the whole of the owner's message or card answer that stops it: `python3 tools/relaunch.py stopped <agent id> --words "<the whole of their message or card answer>"`.
   - Fix each finding, then run the gate again, until it prints `GATE: CLEAN`. A file deleted on purpose that older records still name goes into the gate's settings, `tools/closeout.json`, under `SF`, `removed`, with its reason. A name in a record that is not a file of this repository (a scratch script, a file of an option the project does not set) goes under `SF`, `elsewhere`, with its reason. A task folder named for a release goes under `VN`, `exempt`, as one `folder` entry with its reason. A filed report or brief is never edited to suit the gate.
   - A path that git ignores needs no entry under `SF`: the check skips it and counts it as ignored.
   - A file a record names counts only once git tracks it: stage a new file (`git add <file>`) before the gate runs. An untracked file on disk is a finding of its own.
   - Name the clean run in the session record's closing entry. Writing that one line needs no second run.
   - Keep the first line in the form of item 1: the gate checks it.
   - Drop a check only by removing its code from `enabled_checks` in the settings. Keep its code and its settings, so that one line restores it. Every exemption carries its reason.
   - List under `ST`, `files` the documents other people will use, so that the gate runs the style script on them.
   - A file name with a version or a copy mark (`_v2`, `_final`, `(1)`) is a `VN` finding: rename the file, since git keeps the versions, or list it under `VN`, `exempt`, with its reason.
   - Run `python3 tools/closeout.py --file-checks` at a milestone merge, and the whole gate by hand at each close.
6. **The hooks' refusals.** Run `python3 tools/hook_log.py counts --session <this session's id>`, and write its counts in the session record's closing entry. Its counts also list each hook's faults and skips; name each as a process disclosure.

   For each refusal followed by a passing retry, check that the retry met the guard's goal and did not get round it (the skill `coordinator`, section 2.1, item 7); name each one that got round it as a process disclosure.

## 4. Commit and push

`records/RULES.md`, section 9, holds the git rules of every session: work in progress on its `wip/<task>` branch, merged at each milestone, and the branches the main session pushes, merges and pulls. Every commit, merge, pull and push also follows these rules:

- **Fast-forward only.** Never a force-push of `main`, never a rewrite of pushed history. On a conflict with the owner's commits, your commits go to a `hold/<date>-<short hash>` branch, and you stop for their word (item 6).
- **Staged by name, one command each.** Files are staged by name, never by a sweep (`git add -A`, `git add .`, a folder, `git commit -a`). Each commit, merge, pull and push runs as a command of its own, whose own exit status is read. It never runs through a pipe or a chain, nor in the background. A push carries one branch. After a commit, check each file in it that no command named. Amend the commit when one is not yours.
- **No session line.** Commit messages carry no `Claude-Session:` line; keep `Co-Authored-By`.
- **The whole suite first.** Where the list of the suite's commands, `tools/suite.json`, names one, the whole suite passes before the content is merged into `main`. The tracking files are left out. A merge into `main`, and a push of it, waits for a passing run of the content that would land. An empty list switches these checks off.

  The merge check starts that run (`.claude/hooks/guard_git.py`, item 11). Its refusal of a merge, or of a push, starts the run detached, in the folder that has the branch to land checked out. The refusal gives the run's process and log. Once the run has passed, run the same command again.

  After an agent's return, the hook `.claude/hooks/agent_return.py` asks for a run of the suite on the content it returned. The merge check starts the run that a merge needs. Where the hooks are off, run `python3 tools/run_suite.py` before the merge, as a background task of the session (`--background` detaches it). To stop a run that a mistaken command started, `kill <process>`, with the id the refusal gives.

  Run the whole suite only through `python3 tools/run_suite.py`, so that each run tests a commit and leaves the record that the merge check reads. While the hooks are on, `.claude/hooks/guard_bash.py` refuses a command of `tools/suite.json` typed by hand (its item 4). A single test file, or a run narrowed to some tests, stays free to run by hand.

  The runner tests the last commit, in a copy of its own. So a file written in the folder while the run goes, a card's answer included, changes neither what it tests nor its record. While the folder holds a change that no commit holds, the tracking files aside, the runner refuses to start: commit first.

These are the steps.

1. **The branch.** Check the branch before every commit, with `git branch --show-current`. Never switch the checked-out branch of a folder another session may share; use a git worktree (`git worktree add`) for another branch.
2. **Work in progress.** Commit each reached step to `wip/<task>` and push it at once. The message says what was done and which job record holds it. Stage its files and run its git commands by the rules above, and check each file of the commit before the push.
3. **The tracking files** (`records/STATE.md`, `records/STATE_HISTORY.md`, `records/BACKLOG.json` and the session records, `records/sessions/SESSION_<date>.md`) live on `main`, so that a fresh session finds them. Edit and commit them in a worktree of `main`, in commits that hold only them, never on a `wip/` branch, and push. The one exception is `wip/base-update`, when an update changes an answer. There the skill `base-update` commits what `tools/switch_tracking.py` writes for a change of tracking, or what `tools/move_live_files.py` moves for a change of the private folder.
   - The folder's README (`records/sessions/README.md`) is not a tracking file but a file of the pipeline, like the skills and the tools. The README is committed with the other files of the pipeline, on any branch.
4. **Deletions.** Delete a file with `git rm`, and name it in the job record.
5. **Merging at the milestone** (`records/RULES.md`, section 9.1, which also says where work not yet checked goes). At each milestone, merge into `main` each `wip/<task>` branch whose work is checked, and push `main`. Keep this order, so that one run of the suite tests the content that lands:
   1. Make every edit first: sections 2 and 3, the index of current documents included (section 3, item 4). Commit each file on its branch; the tracking files go to `main` (item 3).
   2. Run the gate until it prints `GATE: CLEAN` (section 3, item 5).
   3. Run the merge in a worktree of `main`. Its refusal starts the run (the bullet "The whole suite first" above). Wait for the run's end, with no new commit on the branch to land.
   4. Once the run has passed, run the same merge again, then push `main`.

   If the refusal says that `main` holds commits that change more than the tracking files, merge `main` into the `wip/` branch in its folder (`git merge main`). Then go back to step 3. Commits of the tracking files alone need no such merge, since the run's digest leaves them out.

   A merge of `main` that stops on a conflict ends with `git commit` once each conflict is resolved. The git guard lets that commit hold the tracking files of `main` unchanged.

   After a merge into `main`, check that each commit it brought is checked work. A later fix is a new commit.
6. **A refused push.**
   - On a network error, retry up to four times, waiting 2, 4, 8 and 16 seconds.
   - If `main` moved: commit or stash any uncommitted work, run `git pull --rebase origin main` (it replays only your unpushed commits on top of the owner's), then push.
   - If the rebase stops on a conflict: run `git rebase --abort`, push your commits to a holding branch with `git push origin HEAD:refs/heads/hold/<date>-<short hash>`, then stop. Tell the owner the branch and the files that conflict. Never resolve their lines by guess.
   - Any other refusal (e.g., a protected branch or a 403): do not retry with other flags or to another branch. Tell the owner the error word for word.
7. **Tell the owner,** in one line, which commit was pushed, by its short hash, and which branches were merged.
8. **A project with no remote.** Deliver it as zip files, made from `main` by `python3 tools/make_delivery.py <output folder>`:
   - `<name>_repo.zip` holds the repository with its history; the copy drops git's entries for worktrees, which exist only on this machine;
   - `<name>_readable.zip` holds no git: one plain folder per branch, and a short README that says what each folder holds.

   No file it writes passes 25 megabytes. A larger delivery is split into numbered parts, with a README that says how to join them (the script's docstring gives each case). Give the owner every file it wrote, and say that the repository opens with git.

## 5. A session switch

1. Wait until every agent of the session has finished and its report is filed. Then run sections 2 and 3. Every open item is a row of the to-do table, and every ruling of the owner is in a job record.
2. Write no handover document. The records are the handover.
3. Write the first line of the state file so that it says a fresh session takes over, and why.
4. Commit and push (section 4). Tell the owner that the fresh session can start. While the owner is away, `records/RULES.md`, section 5.5, says who opens it, and on which model and effort level. When the coordinator opens it, with the tool that opens a session (`mcp__<server>__create_session`):
   - where the owner named another model or effort level for the fresh session, the coordinator first records their words: `python3 tools/next_session.py --model <model> --effort <level> --words "<the whole of their message or card answer>"`, with only what they named;
   - the call sets "effort" to the level the owner named, else to this session's level. It sets "model" only to a model the owner named.

   The hook `.claude/hooks/guard_session_effort.py` refuses a call that sets no effort. It also refuses a model or level other than the one a record of `tools/next_session.py` names, else other than this session's.
5. **A question that waits.** While a question put to the owner waits for their answer, do not switch. While the owner is away, switch only once the question is written where the fresh session reads what waits on them: in the state file. Then tell the owner which session to answer it in.
