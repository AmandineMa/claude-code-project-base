# What holds each rule

One row for each of these:

- each item of the rules file, `records/RULES.md`;
- each item moved out of it into a skill;
- each checklist item of the skills;
- each other place whose rule a hook or a tool holds, in the forms of the section "The other places" below.

A row names the hooks and tools that hold its item: a hook that refuses or sends a reply back, a hook that adds a note or does a step itself, or a tool that checks when it runs.

"Text only" means that only the text holds it. Each hook's or tool's docstring says what it checks, and its limits; a holder often holds a part of its item only.

The test `tests/test_rule_holders.py` fails when:

- an item has no row;
- a row names an item that is not there, e.g., a step its skill does not have;
- two rows name one item;
- a row names a hook or a tool this project does not have.

A moved item's row also fails when the rules file still holds the item, or when its place is not a section or an item of its skill.

## The rules file

| Item | What it says | Held by |
|---|---|---|
| Rules 1.1 | The list of what waits on the owner; one decision per question | `.claude/hooks/check_question_hook.py`, `.claude/hooks/answer_not_option.py`, `.claude/hooks/stop_guard.py` |
| Rules 1.2 | A narrowing is its own decision | text only |
| Rules 1.3 | A costly step said before it runs | text only |
| Rules 1.4 | No preference inferred from circumstances | text only |
| Rules 1.5 | A past ruling is checked too | text only |
| Rules 1.6 | Each lean gives its reason | `.claude/hooks/stop_guard.py`, `.claude/hooks/check_question_hook.py`, `tools/lean_check.py`, `tools/check_plan.py` |
| Rules 1.7 | Read against the standing preferences | text only |
| Rules 2.1 | The point first; no internal code | `.claude/hooks/stop_guard.py`, `tools/detect_codes.py`, `.claude/hooks/check_question_hook.py` |
| Rules 2.2 | Stops told at once; the closing line's figures and the switch | `.claude/hooks/stop_guard.py`, `.claude/hooks/context_watch.py`, `tools/measure_context.py` |
| Rules 3.3 | Agents write what others use | `.claude/hooks/after_write.py` |
| Rules 4.1 | Done only after its checks | `tools/doc_index.py`, `tools/check_plan.py` |
| Rules 4.4 | Where the checks are described | text only |
| Rules 4.6 | The check levels | `tools/check_plan.py` |
| Rules 5.1 | Nothing from memory | `.claude/hooks/stop_guard.py` |
| Rules 5.2 | Look for what exists first | text only |
| Rules 5.3 | Surgical edits | text only |
| Rules 5.4 | A finding for the owner stops its chain | text only |
| Rules 5.5 | Continuity in the records; the context measured; the fresh session opened while the owner is away, on the closing session's model and effort level or on those the owner named | `.claude/hooks/context_watch.py`, `.claude/hooks/guard_session_effort.py`, `.claude/hooks/stop_guard.py`, `tools/measure_context.py`, `tools/next_session.py` |
| Rules 5.6 | Every finding gets a disposition | `.claude/hooks/agent_return.py` |
| Rules 5.7 | No step skipped | `.claude/hooks/guard_skill.py` |
| Rules 5.8 | Claude's memory holds no project fact | text only |
| Rules 6 | Decisions while the owner is away | `.claude/hooks/owner_message.py` |
| Rules 7.1 | The home in the map | text only |
| Rules 7.2 | The whole entry read | text only |
| Rules 7.3 | One coherent entry | text only |
| Rules 7.4 | Other copies become pointers | text only |
| Rules 7.5 | The entry before and after | `.claude/hooks/after_write.py`, `.claude/hooks/guard_git.py` |
| Rules 8.2 | The to-do table | `tools/backlog.py`, `.claude/hooks/guard_files.py` |
| Rules 8.4 | The job record | `tools/closeout.py`, `.claude/hooks/after_agent.py`, `.claude/hooks/agent_return.py`, `.claude/hooks/after_card.py` |
| Rules 8.5 | A new file in its task folder | `tools/closeout.py` |
| Rules 8.6 | No contact details of third parties | `tools/privacy_check.py`, `tools/export_public.py` |
| Rules 8.7 | A document's version | `tools/closeout.py`, `.claude/hooks/stop_guard.py`, `.claude/hooks/after_send.py` |
| Rules 8.8 | Records are added to | `.claude/hooks/after_write.py` |
| Rules 9.1 | Work on its branch; merged at milestones | `.claude/hooks/after_bash.py`, `.claude/hooks/session_start.py` |
| Rules 9.7 | The branches the main session moves | `.claude/hooks/guard_git.py`, `tools/start.py` |

## The rules moved into the skills

One row for each item moved out of the rules file into the skill of its act. The rules file leaves the item's number unused, and the line at the end of its section names the skill. A row's item names the skill and its place there, a section or a section and its item, then the rules file's old number.

| Item | What it says | Held by |
|---|---|---|
| coordinator 11: Rules 2.3 | The plan shown before the owner leaves | `.claude/hooks/owner_message.py`, `tools/check_plan.py` |
| coordinator 11.9: Rules 2.4 | A file for the owner is sent | `.claude/hooks/stop_guard.py`, `.claude/hooks/after_send.py` |
| coordinator 3: Rules 3.1 | The project's agent types; Claude Code's two read-only agents; another type the owner names; the type only, in section 7, item 7 | `.claude/hooks/guard_launch.py`, `tools/check_agent_types.py`, `tools/start.py`, `.claude/hooks/check_relaunch_hook.py`, `.claude/hooks/after_agent.py`, `.claude/hooks/check_plan_hook.py`, `tools/check_plan.py` |
| coordinator 12: Rules 3.2 | Mechanical work is a script | text only |
| coordinator 5.1.1: Rules 3.4 | The brief is complete; the standing block | `tools/file_report.py` |
| coordinator 2: Rules 4.2 | The check budget is fixed | text only |
| coordinator 8.5: Rules 4.3 | Corrections go to their verifier | text only |
| close 3.5: Rules 4.5 | The gate runs clean before a close; each exemption with its reason; a run of the suite in progress or an agent not finished holds it, unless a later agent of its brief finished or the owner's stop is recorded | `tools/closeout.py`, `.claude/hooks/after_write.py`, `.claude/hooks/guard_files.py`, `tools/run_suite.py`, `tools/relaunch.py` |
| close 3.1: Rules 8.1 | The state file | `tools/closeout.py`, `.claude/hooks/after_write.py` |
| close 3.3: Rules 8.3 | The session's record; its closing entry lists the session's test failures | `tools/start.py`, `.claude/hooks/guard_git.py`, `.claude/hooks/guard_launch.py`, `tools/closeout.py` |
| close 4.3: Rules 9.2 | The tracking files on the default branch; a change of tracking or of the private folder committed on `wip/base-update` | `.claude/hooks/guard_git.py`, `tools/backlog.py`, `tools/switch_tracking.py`, `tools/move_live_files.py` |
| close 4: Rules 9.3 | Fast-forward only | `.claude/hooks/guard_git.py` |
| close 4.1: Rules 9.4 | A worktree for another branch; the branch at each commit | `.claude/hooks/guard_git.py` |
| base-update 1: Rules 9.5 | The base updated by its skill | `.claude/hooks/guard_bash.py`, `.claude/hooks/guard_files.py`, `tools/start.py` |
| close 4: Rules 9.6 | No session line in a commit message | `.claude/hooks/guard_commit_message.py` |
| close 4: Rules 9.8 | Staged by name; one command each | `.claude/hooks/guard_git.py`, `.claude/hooks/after_bash.py` |
| close 4: Rules 9.9 | The whole suite passes before a merge into the default branch, in a run of its runner on the last commit | `tools/run_suite.py`, `.claude/hooks/guard_git.py` (the merge check), `.claude/hooks/guard_bash.py` (a run by hand), `tools/suite_record.py`, `tools/start.py` |

## The checklists of the skills

| Item | What it says | Held by |
|---|---|---|
| coordinator 2: The input set, by a command | The count pasted | text only |
| coordinator 2: The owner's scope words | Each narrowing listed | text only |
| coordinator 2: The outline first | The outline approved first | `tools/check_plan.py` |
| coordinator 2: Assignment closure | No item left over | text only |
| coordinator 2: Write targets | No two workers on one file | `tools/check_plan.py` |
| coordinator 2: The done test | The closing artefact named | text only |
| coordinator 2: The check level | The level named | `tools/check_plan.py` |
| coordinator 2: The check budget, fixed now | The cost in the plan | text only |
| coordinator 2: Each check's size | Each size with its reason | `tools/check_plan.py` |
| coordinator 2: The reader's persona | The owner names the reader | `tools/check_plan.py` |
| coordinator 6: Facts checked at send time | Paths, counts, quotations checked | `.claude/hooks/after_write.py` |
| coordinator 6: Ruled text, pasted | Pasted, not retyped | text only |
| coordinator 6: A correction sheet | Each locator matches once | text only |
| coordinator 6: Before a re-check | The changed scripts run | text only |
| coordinator 6: New work | The plan approved | `.claude/hooks/check_plan_hook.py` |
| coordinator 9: The ruling and its readings | The words quoted | `.claude/hooks/after_card.py`, `.claude/hooks/stop_guard.py` |
| coordinator 9: Its premise | A false premise raised | text only |
| coordinator 9: Carriers | Every class of file listed | text only |
| coordinator 9: What it supersedes | The rules it amends | text only |
| coordinator 9: In parallel | What can start now | text only |
| coordinator 9: The closing assert | The sweep that closes it | text only |
| coordinator 10: Rule, principle or preference | Its kind decided | `.claude/hooks/stop_guard.py` |
| coordinator 10: The words | Quoted verbatim | text only |
| coordinator 10: The search | Searched by meaning | text only |
| coordinator 10: New or already there | A later statement or a change | text only |
| coordinator 10: A principle or a preference | Written in its home | text only |
| coordinator 10: The home and its check | One home, by the order | `.claude/hooks/stop_guard.py` |
| coordinator 10: The proposal names the home | The home and the homes ruled out | `.claude/hooks/stop_guard.py` |
| coordinator 10: When the search cannot settle it | One question with a lean | text only |

## The other places

One row for each place whose rule a hook or a tool holds, where no row above holds it. A row's item names the place in one of these forms:

- a step of a skill: the skill and the step's place there, e.g., `coordinator 7.5`. The place is a section or a subsection, or an item of either;
- a start step of `CLAUDE.md`, in its section "At the start of a session": `CLAUDE.md start` and the step's number, e.g., `CLAUDE.md start 2`;
- an item of the standing block: `standing block` and the item's number, e.g., `standing block 3`;
- the head of the rules file, its text above its first section: `Rules head`.

Two rules at one place share one row: its second column says both, and its third names each holder.

| Item | What it says | Held by |
|---|---|---|
| CLAUDE.md start 1 | The start script at each start | `.claude/hooks/session_start.py`, `tools/start.py` |
| CLAUDE.md start 2 | The hooks checked; each check by hand when they are off | `tools/check_hooks.py` |
| CLAUDE.md start 3 | Off a branch not the project's, unless the move would leave loaded hooks missing | `tools/start.py`, `.claude/hooks/guard_git.py` |
| standing block 3 | No commit or push, and no change of the shared folder through git; edits only to the agent's writes | `.claude/hooks/guard_git.py`, `tools/file_report.py` |
| standing block 4 | No agent launched by an agent; Claude Code holds it, as the agent types leave out the Agent tool | text only |
| standing block 7 | A report name that Claude Code refuses; Claude Code holds it | text only |
| standing block 10 | The report written, renamed and its checks run before the hand-back; a checker writes no other file | `.claude/hooks/agent_return.py`, `tools/closeout.py`, `.claude/hooks/guard_checker_writes.py`, `tools/check_only_report_changed.py` |
| Rules head | A change raises the version number | `tools/closeout.py` |
| coordinator 2 | The planning checklist when a job record is written | `.claude/hooks/after_write.py` |
| coordinator 2.1.2 | The plan check passes; a brief not yet written stops only its own launch | `tools/check_plan.py`, `.claude/hooks/check_plan_hook.py` |
| coordinator 2.1.3 | The records and the plan check before the printout's turn; that turn writes no job record and ends with the whole printout as plain text; the approval card, which quotes its line "Can start now:", first in the next turn; after an approval, the changes marked; the approval recorded in the plan | `.claude/hooks/check_question_hook.py`, `.claude/hooks/stop_guard.py`, `.claude/hooks/after_card.py`, `tools/check_plan.py` |
| coordinator 2.1.4 | One agent per Agent call; no Workflow tool | `.claude/hooks/check_plan_hook.py` |
| coordinator 2.1.7 | Each retry after a refusal checked at the close | `tools/hook_log.py` |
| coordinator 2.1.8 | Quick mode's launches carry out the approved plan | `.claude/hooks/check_plan_hook.py`, `tools/check_plan.py` |
| coordinator 2.2.1 | What the owner must read before a card closes a turn, as its last message; the card waits for the turn after; the notice after a restart or a summary | `.claude/hooks/session_start.py` |
| coordinator 5.1.16 | The part each record's agent reads | `tools/closeout.py`, `.claude/hooks/guard_launch.py` |
| coordinator 7.2 | The launch message names the commit, the scratch folder, the agent type and the files the agent writes | `.claude/hooks/check_relaunch_hook.py` |
| coordinator 7.3 | Agents work one layer deep; Claude Code holds it, as the agent types leave out the Agent tool | text only |
| coordinator 7.5 | A relaunch names the stopped agent's transcript and notes | `.claude/hooks/check_relaunch_hook.py`, `tools/check_relaunch.py` |
| coordinator 8.1 | A checker changes no file but its report | `.claude/hooks/guard_checker_writes.py`, `tools/check_only_report_changed.py` |
| coordinator 9.5 | A ruling goes into the plan's decisions | `.claude/hooks/stop_guard.py` |
| coordinator 11.2 | A card for each new row of theirs in the to-do list | `tools/backlog.py` |
| coordinator 11.4 | Models named by family | `.claude/hooks/stop_guard.py` |
| coordinator 11.10 | A decision goes on a card and a fact is asked in the chat; nothing said to wait when something does | `.claude/hooks/stop_guard.py` |
| coordinator 11.11 | While the owner is away, a message scheduled to the session after each background launch | text only |
| close 3.4 | The index of current documents | `tools/doc_index.py` |
| close 3.6 | The hooks' refusals, faults and skips counted | `tools/hook_log.py` |
| close 4.8 | A project with no remote delivered as zip files | `tools/make_delivery.py` |
| close 5.1 | Every agent of the session finished before a switch | `.claude/hooks/context_watch.py` |
| close 5.5 | No switch while a question to the owner waits | text only |
| base-update 1.5 | `--trust` only on the owner's yes, given in a permission prompt | `.claude/hooks/guard_bash.py` |
| base-update 2.4 | A change of tracking switched first | `.claude/hooks/guard_bash.py`, `tools/switch_tracking.py` |
| base-update 2.6 | No conflict marker or `.rej` file left | `.claude/hooks/guard_git.py` |
| base-update 2.7 | New files staged before the checks | `tools/closeout.py` |
| base-update 2.10 | Merged only on the owner's yes | `.claude/hooks/guard_git.py` |
| base-update 2.11 | A change of the private folder moved | `tools/move_live_files.py` |
| base-update 4 | A project's own permissions and hooks in the allow file | `tools/security_guards.py` |
| verification 3.14 | The style script on a Markdown document | `tools/check_style.py` |
| verification 5 | A reader reads only what its brief gives, and its brief gives only what the reader has | `.claude/hooks/guard_read.py`, `tools/check_plan.py` |
| web-research 3.1 | The robots check before a browser-header retry, and after a refused fetch | `tools/robots_check.py`, `.claude/hooks/guard_bash.py`, `.claude/hooks/after_fetch.py` |
| web-research 7 | Nothing in a search result verified; a URL cited only once opened | `.claude/hooks/web_search_notice.py`, `.claude/hooks/stop_guard.py` |
| project-setup 2.2 | The tool that publishes a copy without the private folder | `tools/export_public.py` |
| project-setup 3.4 | The code detector's allow list | `tools/detect_codes.py` |
| project-setup 5.2 | The agent types checked | `tools/check_agent_types.py`, `.claude/hooks/session_start.py` |
| project-setup 5.4 | A to-do row for each part of the setup left | `tools/backlog.py` |
| project-setup 5.5 | Merged only on the owner's yes | `.claude/hooks/guard_git.py` |
| plain-writing 8 | The style script on each Markdown text, with its exception for a skill's own file | `tools/check_style.py` |
| build 1.5 | The tests and the lint run | `tools/lint_skills.py` |
| build 1.9 | A tool exits 2 on its own fault | text only |
