# How the pipeline of claude-code-project-base works

The [pipeline](GLOSSARY.md#pipeline) is the way this project runs its work, from a request to the close. This guide is for [the owner](GLOSSARY.md#owner) and for the Claude sessions of this project. It says:

- how a [job](GLOSSARY.md#job) runs ([section 2](#2-how-a-job-runs));
- what it costs ([section 3](#3-what-it-costs));
- what each option does ([section 4](#4-the-options)).

The steps of each kind of work are in its [skill](GLOSSARY.md#skill), under `.claude/skills/`. The [rules](GLOSSARY.md#rule) in force are in `records/RULES.md`. [The glossary](GLOSSARY.md) defines each word of the pipeline, e.g., a [lean](GLOSSARY.md#lean).

[Copier](GLOSSARY.md#copier), the tool that made this project from its [base](GLOSSARY.md#base), recorded these answers:

| Option | This project | Its Copier question | What it gives and costs |
|---|---|---|---|
| [Tracking](GLOSSARY.md#tracking) | full | `tracking` | [section 4.1](#41-tracking-full-or-light) |
| [Check level](GLOSSARY.md#check-level) | full | `check_level` | [section 2.2](#22-agents-and-their-checks) |
| [Saved work orders](GLOSSARY.md#saved-work-order) | on | `use_work_orders` | [section 4.2](#42-saved-work-orders) |
| [Question check](GLOSSARY.md#question-check) | light | `question_check` | [section 4.3](#43-the-question-check-light-or-full) |
| [The principles register](GLOSSARY.md#principle) | off | `use_principles` | [section 4.4](#44-the-principles-register) |
| [A private folder](GLOSSARY.md#private-folder) | none | `private_folder` | [section 4.5](#45-the-private-folder) |
| The frontend part | off | `use_frontend` | one more file of [the skill `programming`](.claude/skills/programming/SKILL.md), with its rules and examples for a frontend in TypeScript with React |

## 1. The pipeline at a glance

The diagram follows a job from the session start to the close, in this project's setup. Each row of a box says who acts in that step, and the row *[records](GLOSSARY.md#records)* names the files the step reads or writes:

- *owner*: the owner, who decides what [section 2.3](#23-where-the-owner-decides) lists;
- *[hooks](GLOSSARY.md#hook)*: scripts in `.claude/hooks/` that Claude Code runs by itself at set moments, e.g., before each agent launch;
- *[coordinator](GLOSSARY.md#coordinator)*: the main Claude session, which runs each job ([section 2](#2-how-a-job-runs));
- *agents*: [fresh agents](GLOSSARY.md#fresh-agent), each with its [brief](GLOSSARY.md#brief);
- *records*: files in the repository, from which a fresh session picks up the work.

Three boxes recur whenever their event comes up, at any point of a job:

- box 3, at each question;
- box 5, at each command and each edit;
- box 6, at each reply.

```text
+--------------------------------------------------------------------------+
| 1. Session start                                                         |
| owner       Opens a session.                                             |
| hooks       session_start.py runs tools/start.py and prints its lines:   |
|             the branch, brought up to date; the pipeline the session     |
|             loaded (the rules version, and the branch of its hooks and   |
|             skills), with a notice when another branch holds other ones; |
|             a newer base, if there is one; the start's checks, among     |
|             them tools/check_agent_types.py, which checks the            |
|             definitions of the agent types, and whether a passing run of |
|             the suite tested this content; the first line of             |
|             records/STATE.md: what to do first. It starts the session's  |
|             record in records/sessions/. After a restart of the session, |
|             it lists the agents and the runs of the suite that the       |
|             restart stopped. After a restart or a summary, it warns      |
|             Claude and the owner that long text between two questions    |
|             may not reach the owner whole.                               |
| coordinator Loads CLAUDE.md and records/RULES.md. Reads only what its    |
|             first step needs. Without the script's lines, the hooks did  |
|             not run: it runs tools/check_hooks.py and tools/start.py by  |
|             hand. Moves the project folder to main when the session      |
|             started on another branch. When that move would leave hooks  |
|             it loaded missing, moves it to the wip/<task> branch the     |
|             notice names instead. Relaunches each agent a restart        |
|             stopped, then tells the owner where things stand.            |
| records     records/STATE.md; the to-do table, records/BACKLOG.json,     |
|             through tools/backlog.py; the last record in                 |
|             records/sessions/; the owner's words and the latest entries  |
|             of the record of the job that the first line of              |
|             records/STATE.md names.                                      |
+--------------------------------------------------------------------------+
                                      |
                                      v
+--------------------------------------------------------------------------+
| 2. A request becomes a job                                               |
| owner       Gives a task. Approves the plan and its cost, saved as a     |
|             work order, on the question form, in a question that carries |
|             the plan's fingerprint. Approves first the outline of a      |
|             document whose parts they have not yet seen.                 |
| hooks       context_watch.py gives, at each message of the owner, the    |
|             size of the session's context, the text the model holds for  |
|             the session, and warns when it grows large; while an agent   |
|             of the session is at work, its offer of a fresh session      |
|             waits. owner_message.py adds a note when the owner says they |
|             are leaving or lost, or asks what a word means.              |
|             after_card.py writes the approval into the saved plan.       |
| coordinator Writes the plan in the job record: the inputs, who does      |
|             what, each check and its size, the cost. Saves it as a work  |
|             order, runs tools/check_plan.py on it, and ends a turn with  |
|             its printout, the plan in plain words. A wait run in the     |
|             background opens the next turn, whose first act is the       |
|             question that asks for approval.                             |
| records     work/<task>/JOB_<task>.md, work/<task>/PLAN_<task>.json      |
+--------------------------------------------------------------------------+
                                      |
                                      v
+--------------------------------------------------------------------------+
| 3. A question to the owner                                               |
| owner       Answers. An answer that names or clearly accepts an option   |
|             decides: a ruling.                                           |
| hooks       check_question_hook.py refuses a question that holds an      |
|             internal code or a lean without its reason, a question the   |
|             owner already answered in the task, and an approval of a     |
|             plan whose whole printout did not end the turn before.       |
|             answer_not_option.py adds a note when an answer names no     |
|             option. after_card.py writes each question and its answer    |
|             into the job record, word for word.                          |
| coordinator Puts one decision per question, with its lean: the option it |
|             recommends.                                                  |
| records     each question, its answer and the ruling, in                 |
|             work/<task>/JOB_<task>.md, the same day.                     |
+--------------------------------------------------------------------------+
                                      |
                                      v
+--------------------------------------------------------------------------+
| 4. A job's agents                                                        |
| owner       Rules on any change that a check proposes to the parts of a  |
|             document.                                                    |
| hooks       guard_launch.py and check_plan_hook.py refuse a launch that  |
|             sets a model or names no agent type, and one that names a    |
|             type neither the project's nor one of Claude Code's two      |
|             read-only agents, unless the approved plan gives it.         |
|             guard_launch.py also refuses a launch on a brief that names  |
|             a record without the part of it that the agent reads, and    |
|             the session's first launch before its record exists.         |
|             check_plan_hook.py also refuses a launch that the approved   |
|             plan does not name, or whose plan changed since its          |
|             approval. check_relaunch_hook.py lets an agent stopped by a  |
|             restart of the session go on from its notes. It refuses a    |
|             brief that is not in the commit the launch names, and, once, |
|             a brief launched again after its agent returned.             |
|             after_agent.py writes each launch into the job record.       |
|             guard_read.py keeps a reader to what its brief gives it.     |
|             guard_checker_writes.py keeps a verifier to its report.      |
|             agent_return.py refuses an agent's hand-back once when its   |
|             report is missing or fails its checks; outside Claude Code's |
|             auto mode it notes such a report in the job record. When the |
|             agent has finished, it commits the files the agent writes on |
|             a wip/<task> branch. It also leaves the coordinator a note   |
|             to file the report.                                          |
| coordinator Writes one brief per agent and launches the agent by its     |
|             type, with no model named. Launches Claude Code's two        |
|             read-only agents, web-fetch for a web page and               |
|             claude-code-guide for a question on Claude Code, with no     |
|             brief. Files each report: checks it by script and records it |
|             in the job record. After each return, runs the suite in the  |
|             background with tools/run_suite.py.                          |
| agents      Check level full: a writer or a builder makes the work. A    |
|             verifier checks it against its sources. A reader reads a     |
|             document as its reader would. One correction round may       |
|             follow, then a delta check, with a new reader for a          |
|             document.                                                    |
| records     work/<task>/briefs/BRIEF_<name>.md, work/<task>/reports/     |
+--------------------------------------------------------------------------+
                                      |
                                      v
+--------------------------------------------------------------------------+
| 5. Each command and each edit                                            |
| hooks       guard_git.py refuses a forced push; a commit or a push by an |
|             agent, and an agent's stash, restore, hard reset or clean; a |
|             sweeping commit or staging; a commit, merge, pull or push    |
|             whose result a pipe or a chain hides, or that runs in the    |
|             background; a push, merge or pull of a branch, or a commit   |
|             on a branch, other than main, wip/<task> or                  |
|             hold/<date>-<short-hash>; a commit that changes the rules    |
|             file before the coordinator's own text shows each changed    |
|             line before and after; a merge into main, or a push of it,   |
|             whose content no passing run of the suite tested; and the    |
|             session's first commit before its record exists. It asks the |
|             owner before a merge of the base-update or the setup branch. |
|             after_bash.py lists each file of a new commit that no        |
|             command named. guard_commit_message.py refuses a session     |
|             link in a commit message. guard_bash.py keeps copier update  |
|             off main, refuses a download sent with a browser's headers   |
|             unless the site's robots.txt allows it, and refuses a run of |
|             the whole suite by hand: the suite runs through              |
|             tools/run_suite.py. guard_files.py refuses a hand edit of    |
|             .copier-answers.yml or of the to-do table. guard_skill.py    |
|             refuses once the first act of a kind in a session, e.g., a   |
|             merge, while the skill for it is not opened. after_write.py  |
|             adds a note after a write, e.g., after a brief: check its    |
|             facts before the launch. guard_skill.py and after_write.py   |
|             read the files a shell command wrote through                 |
|             tools/changed_files.py. That tool compares git's status      |
|             before and after the command. web_search_notice.py marks     |
|             each search result as a lead to check, not a source.         |
|             after_fetch.py runs the robots check when a page refuses a   |
|             fetch.                                                       |
+--------------------------------------------------------------------------+
                                      |
                                      v
+--------------------------------------------------------------------------+
| 6. Each reply                                                            |
| owner       Reads the reply.                                             |
| hooks       stop_guard.py reads the reply for eleven kinds of fault,     |
|             e.g., a link never opened, a to-do row named by its number,  |
|             or a choice for the owner put outside the question form. It  |
|             sends the reply back to the coordinator on a fault of        |
|             substance; a fault of wording alone waits, as a reminder,    |
|             for the owner's next message. after_send.py records each     |
|             file sent to the owner, and adds a note when that file was   |
|             not checked in its version.                                  |
| coordinator Writes the reply again, with the fault fixed.                |
+--------------------------------------------------------------------------+
                                      |
                                      v
+--------------------------------------------------------------------------+
| 7. The close, at each milestone                                          |
| owner       Is told what was merged.                                     |
| hooks       guard_session_effort.py refuses the call that opens a fresh  |
|             session when it sets no effort level. It refuses a model or  |
|             level other than the closing session's, unless               |
|             tools/next_session.py recorded it from words of the owner    |
|             that name it. A recorded model or level is then the only one |
|             that passes.                                                 |
| coordinator Acts on the findings of each check filed since the last      |
|             close, brings the tracking files up to date, checks each     |
|             retry that passed after a hook's refusal, and each hook's    |
|             fault and skip, from tools/hook_log.py, runs                 |
|             tools/closeout.py until it prints GATE: CLEAN, then commits, |
|             pushes and merges the checked work into main once a passing  |
|             run of the suite tested it. With no remote, it gives the     |
|             owner zip files instead.                                     |
| records     records/STATE.md, records/STATE_HISTORY.md,                  |
|             records/BACKLOG.json and the session record, on main; the    |
|             index of current documents, work/README.md.                  |
+--------------------------------------------------------------------------+
```

`tests/test_pipeline_diagram.py` checks that the diagram matches this project's answers and draws its boxes whole.

## 2. How a job runs

Work starts in the project's first session. There the owner runs the skill `project-setup` (`/project-setup`). It interviews them, and writes into `CLAUDE.md` what the project is for and how the owner wants it run.

Each session starts the same way. The start hook runs `tools/start.py`, and the coordinator reads what it prints. The script brings the project folder's branch up to date. On a branch other than `main` or a `wip/` one, it merges nothing: it says to move the folder to `main`. It also says whether a newer version of the base exists.

Its line "Pipeline:" names the rules version and the branch whose hooks and skills the session loaded.

A session may start on a branch of its own, e.g., a cloud session's, neither `main` nor a `wip/` branch. For such a session, the script may find that a move to `main` would leave hooks that the session loaded missing. It then warns, and names a `wip/` branch that holds the pipeline the session loaded, if there is one.

The coordinator then moves the folder to that branch instead, and keeps `main` in a worktree. Or a fresh session takes over, opened in a folder on `main`.

The script then runs the start's checks, e.g., `tools/check_hooks.py`. It says whether the suite passed on the folder's content. It prints the first line of `records/STATE.md`. It starts the session's record in `records/sessions/`. Until that record exists, the hooks refuse the first agent's launch and the first commit ([the skill `close`, section 3](.claude/skills/close/SKILL.md#3-bring-the-tracking-up-to-date)).

Where the hooks do not run, the coordinator runs the script by hand, as its first act.

After a [restart](GLOSSARY.md#restart) of the session, the start hook lists each agent that still reads as running. It lists each agent paused on its own background task too, since the restart ended that task. It also lists each run of the suite that the restart stopped. The coordinator relaunches each stopped agent, and starts the suite again.

### 2.1 From a request to a job

The coordinator chooses how to handle a request, among three ways:

- a mechanical change, e.g., a rename, is a script that the coordinator runs;
- a change to a record or a skill, [the pipeline's own text](GLOSSARY.md#pipelines-text), gets no checking agent;
- anything made for others or the owner to use is a job. One or more agents make it, and fresh agents check it as the job's check level sets.

Two rules bound that choice. A mechanical change is never given to an agent ([the skill `coordinator`, section 12](.claude/skills/coordinator/SKILL.md#12-workflow-patterns)). The pipeline's text gets no checking agent ([`records/RULES.md`, section 4, item 1](records/RULES.md#4-checks)). Checks are for what others will use; no one outside the pipeline reads the pipeline's text. No tool checks the choice, or asks the coordinator for its reason.

Each job has a short name, its [task](GLOSSARY.md#task). Its folder is `work/<task>/`, and its [record](GLOSSARY.md#job-record), `work/<task>/JOB_<task>.md`, opens with the owner's words on the job, quoted exactly. Before the first agent runs, the coordinator writes the plan in that record:

- the whole set of inputs, with the command that lists them, so that none is missed;
- who does what, with the files each agent writes;
- each check, with its size and why;
- the cost.

The owner says yes to the plan in the chat, on Claude Code's question form ([section 4.2](#42-saved-work-orders)). When the owner has not yet seen a document's shape, an outline of its parts comes first, for their approval. The plan is also saved as a work order ([section 4.2](#42-saved-work-orders)).

### 2.2 Agents and their checks

The coordinator writes one brief per agent. It launches the agent by its [agent type](GLOSSARY.md#agent-type) ([section 3](#3-what-it-costs)), with no model named. The agent writes its report to a file under `work/<task>/reports/` and returns a short summary. Until its last act, the report's name ends in `.part`. At the check level `full`, a job's agents come in this order:

1. A [maker](GLOSSARY.md#maker) does the work: a writer or a builder, as the glossary's entry sorts them. The plan names each part's maker, for the owner's approval. A builder's mistake costs a round of fixes, so a builder gets the agent type that thinks longest. So does a maker whose work no fresh agent checks ([the skill `coordinator`, section 3](.claude/skills/coordinator/SKILL.md#3-choosing-the-agent-type)).
2. A [verifier](GLOSSARY.md#verifier), a fresh agent that cannot edit, checks the work against its sources.
3. For a [document that people outside the pipeline read](GLOSSARY.md#document-read-outside-the-pipeline), a [reader](GLOSSARY.md#reader) reads it as its real reader would, with no sources.
4. One correction round may follow. The maker, resumed, corrects its own work, by [the rule on who corrects](.claude/skills/coordinator/SKILL.md#4-fresh-agents-and-resumed-agents). A new writer takes its place only when the owner asks for fresh eyes, or when the maker cannot be resumed.
5. Then the verifier, resumed, checks the corrected lines in a [delta check](GLOSSARY.md#delta-check). For a document that people outside the pipeline read, a new reader also reads it whole again.

The check level sets which of these agents a job runs. The Copier question `check_level` set this project's level: `full`.

- `full` runs them all, except the reader for work that no one outside the pipeline reads.
- `verifier` runs the maker and the verifier. One correction round may follow, with no delta check.
- `reader` runs the maker and, for a document read outside the pipeline, the reader; work that no one outside reads gets no fresh check. One correction round may follow, and no fresh agent checks the corrections.
- `maker` runs the maker alone. No fresh agent checks the work. The coordinator runs only the mechanical checks on it: the tests and the lint, then the close-out gate. It keeps their output in the job record, with no reading of the work itself.

A lighter level runs fewer agents and costs fewer tokens. In return, less of the work is checked by an agent that did not make it.

Only the owner's word for a job lets it use another level. The owner asks for it, or the coordinator puts it to them as a decision while it plans the job. The job record then holds the owner's word.

The plan's field `check_level` names the level, and the plan quotes that word. The [plan check](GLOSSARY.md#plan-check), `tools/check_plan.py`, then fails a plan that names an agent the level does not run. While the plan fails, the hook `check_plan_hook.py` refuses its launches. [`records/RULES.md`, section 4](records/RULES.md#4-checks), holds the rule.

The [check budget](GLOSSARY.md#check-budget), fixed when the job starts, allows one correction round. Only a finding of the kinds named in [the skill `coordinator`, section 2](.claude/skills/coordinator/SKILL.md#2-planning-a-job) opens a further round. One such kind is a finding that changes a check's overall result, its [verdict](GLOSSARY.md#verdict).

A full re-check needs the owner's [ruling](GLOSSARY.md#ruling) ([section 2.3](#23-where-the-owner-decides)). Each check has a [size](GLOSSARY.md#check-size), set in the plan:

- no agent, for the pipeline's own text or a change that scripts settle;
- small, for a few changed lines, read with the sentences around them;
- full, for the whole verification standard of the skill `verification`.

The check level says which agents check a job; the size says how much each check reads. The coordinator sets each size by the four questions of [the skill `coordinator`, section 2](.claude/skills/coordinator/SKILL.md#2-planning-a-job), e.g., who reads the changed file. The owner approves the sizes with the plan, and a change of size goes back to them.

For a document read outside the pipeline, the writer's brief and each check's brief also carry the owner's earlier remarks. `tools/list_owner_remarks.py` makes that list from the job records. The reader's brief leaves it out, since the real reader has no such list.

Claude Code also has agent types of its own. Its two read-only agents need no brief: `web-fetch` fetches a page from the web, and `claude-code-guide` answers questions about Claude Code. Their answers are not filed.

Any other type of Claude Code's own runs only when the owner names it for the task, in their own words. The plan quotes those words.

When an agent has finished, a hook commits the files the agent writes on a `wip/` branch. Scripts check its report before the coordinator files it.

`tools/check_only_report_changed.py` confirms that a [checker](GLOSSARY.md#checker) changed nothing but its report. It sets aside what was only appended to the job record of the report's task, since hooks and the coordinator write there meanwhile. It names the entries added.

`tools/file_report.py` checks the report and the records when the coordinator files it. The comment at the top of its file lists each check. For a build report, it also copies each entry of the section "Documentation to update" into the [to-do table](GLOSSARY.md#to-do-table) once, for the next documentation round.

The coordinator then records a decision on each finding in the job record, e.g., set aside until a named event reopens it. It also starts the project's suite after each return ([section 2.4](#24-each-reply-and-the-close)).

### 2.3 Where the owner decides

The coordinator asks the owner:

- to approve each new job's plan and its cost, and any change to that plan, e.g., another check level;
- to describe who reads each document that a reader reviews at the job's check level, and what they do with it;
- to approve an outline before a document whose parts they have not yet seen is written;
- to answer each question, which carries one decision and the coordinator's lean;
- to rule on any change that a check proposes to the parts of a document, e.g., merging two parts;
- to rule on a narrowing of what they asked for, and on a full re-check, with its cost;
- to agree before a new rule is written, and before a principle or a [preference](GLOSSARY.md#preference) is recorded;
- to agree before a base update or the project's setup is merged;
- to name another agent type built into Claude Code for a task ([section 2.2](#22-agents-and-their-checks)).

The coordinator puts each decision in Claude Code's question form, with its options. One use of the form holds one to four questions: the limit is the form's own. Past four decisions, it uses the form more than once; no rule says how it splits or orders them. The owner picks an option, or types an answer of their own.

An answer that decides names or clearly accepts an option ([ruling](GLOSSARY.md#ruling)). Any other answer is read as a question or a new instruction. The hook `answer_not_option.py` adds a [note](GLOSSARY.md#note) for the coordinator, not for the owner, beside each answer that names no option. The coordinator then answers a question, and puts the decision again.

The hook `owner_message.py` reads each message of the owner, and `after_card.py` each note the owner types beside an option. They leave the coordinator a note in three cases:

- the owner says they are leaving: put the plan's open points to them before they go, with the plan's printout;
- they say they are lost: sum up where things stand in five plain lines;
- they ask what a word means: give the glossary's entry. Then add the word, or correct its entry.

The hook looks for set words, and misses the same thing said in other words.

The close at each milestone needs no word of the owner ([section 2.4](#24-each-reply-and-the-close)).

Work may also run while the owner is [away](GLOSSARY.md#away): unable to answer questions or make decisions. Which work may run then is one of their standing preferences; the skill `project-setup` asks them about it. No tool marks the owner away: they tell the coordinator when they go and when they are back.

Before they go, the owner reads the plan of that work and answers its open questions. Then the coordinator takes the decisions it needs to keep moving, and logs each one with how to reverse it.

Each time it launches an agent in the background, the coordinator schedules a check-in 30 minutes on. While the agent runs, it schedules the next ([the skill `coordinator`, section 11](.claude/skills/coordinator/SKILL.md#11-messages-to-the-owner)). While a question to the owner waits, a fresh session takes over only once the question is written in `records/STATE.md` ([the skill `close`, section 5](.claude/skills/close/SKILL.md#5-a-session-switch)).

A decision beyond what it may take alone waits for the owner, and stops only the work that depends on it ([`records/RULES.md`, section 6](records/RULES.md#6-when-the-owner-is-away)). On their return, a to-do row asks the owner to review each decision.

### 2.4 Each reply, and the close

The stop hook, `.claude/hooks/stop_guard.py`, reads the coordinator's last reply of each turn. It looks for these eleven kinds of fault:

- a web address cited but never opened in the session;
- an item named by an [internal code](GLOSSARY.md#internal-code), e.g., a to-do row number, instead of plain words;
- a fault in what the reply says about the session's context:
  - a claim about the context with no measured figure, or a count of its tokens without the times it was summarised;
  - a last paragraph that lacks the context's figures, or a verdict, with its reason, on whether to switch to a fresh session. So each reply to the owner ends with them ([`records/RULES.md`, section 2.2](records/RULES.md#2-messages-to-the-owner));
- a file made for the owner and named, but not sent with Claude Code's tool that sends files, where the session has it;
- a model named by its identifier instead of its family;
- a fault in what the reply puts to the owner:
  - in a turn with no question on the question form, a sentence that may ask the owner something, e.g., one with a question mark. The reply goes back once, so that a choice moves to the form. A question of fact may then stay in the chat;
  - a claim that nothing waits on the owner when the plan still needs their decision or approval, or a to-do row waits on them;
- a recommendation that is not compared with another option;
- a ruling written into a job record, in a turn that left the saved plan's decisions as they were;
- in the turn after one that ended with a plan's whole printout, no approval card that carries the plan's [fingerprint](GLOSSARY.md#fingerprint). The reply goes back once. The printout's own turn is not sent back for what it puts to the owner, since its card comes next;
- a file sent to the owner whose content changed since, while its version stayed the same;
- a rule proposal that leaves out its [kind](GLOSSARY.md#kind) or its [home](GLOSSARY.md#home), or the reason no earlier home was chosen. The kind says what the owner stated, e.g., a rule. The home is the one file or tool that will hold it ([the skill `coordinator`, section 10](.claude/skills/coordinator/SKILL.md#10-a-new-rule-the-owner-states)). The check also reads the options of the questions put in the turn.

On a fault of substance, the hook sends the reply back to the coordinator. The owner has already seen the reply with its fault; the coordinator then writes it again, with the fault fixed.

Four of these faults are of wording alone:

- a count of tokens without the times the context was summarised;
- a last paragraph that lacks the context's figures or the verdict;
- a model named by its identifier;
- a recommendation not compared with another option.

The stop hook adds a point of wording when a reply, or a question put on the form with it, holds one of five words. Each names a kind or a home, e.g., "hook"; the comment at the top of `stop_guard.py` lists them. The point reminds the coordinator to weigh the rule's [home](GLOSSARY.md#home), or to say that no rule changes.

A reply with only these points ends its turn. The hook queues them as one reminder, which the coordinator gets with the owner's next message. Where the context's figures are missing, the hook also shows the owner the figures measured now. With a fault of substance, the points of wording come back in the same send-back.

Work in progress sits on its own branch `wip/<task>` and is pushed as it goes.

The main session pushes and merges two kinds of branch: `main` and `wip/<task>`. It also pushes a third kind, `hold/<date>-<short hash>`, which takes the commits that a conflict holds back. The main session commits only on these three kinds. The hook `guard_git.py` refuses the rest, e.g., a push of a cloud session's own branch.

The main session stages each file by name. It runs each commit and each push as a command of its own, and each merge and pull too ([the skill `close`, section 4](.claude/skills/close/SKILL.md#4-commit-and-push)). Each runs in the foreground.

Before any merge into `main`, the project's whole [suite](GLOSSARY.md#suite) passes on the content that would land. `tools/suite.json` lists its commands; in a new project, the list holds one command, `python3 -m pytest -q`, which runs the project's tests.

`python3 tools/run_suite.py` runs the commands on the last commit, which it checks out in a folder of its own. It records each passing run. By default, it runs them as a background task of the session, with a limit of 2 hours.

So a file written in the project folder during a run changes nothing of what the run tests. Before it starts, the runner checks that every change in the folder is committed. Changes to the tracking files alone do not count. Where another change is not committed, it refuses: a run of the last commit would not test that change.

The hook `guard_bash.py` refuses a run of the suite's commands by hand in the project folder and its worktrees. A run narrowed to some tests, e.g., one test file, goes ahead.

The hook `guard_git.py` refuses a merge into `main` whose content no passing run tested, and a push of it too. The tracking files do not count. Its refusal also starts that run, detached, in the worktree where that branch is checked out. The same merge goes ahead after the run passes. An empty list in `tools/suite.json` switches these checks off.

The skill `close` closes each milestone, and each session at its end. It also brings the [index of current documents](GLOSSARY.md#index-of-current-documents), `work/README.md`, up to date with `tools/doc_index.py`.

Its last check is the [close-out gate](GLOSSARY.md#close-out-gate), `python3 tools/closeout.py`, which must print `GATE: CLEAN`. The comment at the top of `tools/closeout.py` lists what the gate checks.

On a `wip/` branch or a detached `HEAD`, the gate reads the tracking files of `main`; its lines `# Read:` say where. During a rebase, the gate takes the branch being replayed as the one checked out.

The gate also holds the close while an agent of the session still runs. So does a run of the suite still going, or a report that keeps its unfinished name.

Before that gate, the close runs `python3 tools/hook_log.py counts` on the [hooks' log](GLOSSARY.md#hooks-log). The log holds:

- each refusal, among them an agent's refused [hand-back](GLOSSARY.md#hand-back);
- each reply sent back, and each retry that then passed;
- each fault of a hook, and each act a hook let go without its check (a skip).

Its counts list the faults and the skips per hook beside the refusals. The coordinator checks by hand that each retry that passed met the hook's goal, rather than getting round it ([the skill `close`, section 3](.claude/skills/close/SKILL.md#3-bring-the-tracking-up-to-date)).

A [milestone](GLOSSARY.md#milestone), e.g., a day's end, needs no word of the owner: the coordinator runs the close by itself. It merges checked work into `main` and pushes the result. Then it tells the owner what was merged. A switch to a fresh session comes at the owner's word, or when the coordinator's [context](GLOSSARY.md#context) degrades.

These pushes and merges need no question: [`records/RULES.md`, section 9](records/RULES.md#9-git) gives them the owner's [standing leave](GLOSSARY.md#standing-leave). The owner can withdraw the leave: they ask the coordinator for a change of that section.

When the owner is away and a fresh session should take over, the coordinator opens it itself. It keeps the closing session's model and its effort level, or takes others that the owner named. The coordinator never picks others ([`records/RULES.md`, section 5](records/RULES.md#5-how-the-coordinator-works)).

The hook `guard_session_effort.py` checks the call by which the coordinator opens a fresh session, e.g., in a cloud session. The project's settings name no model and no effort level, so those of a session that the owner opens are theirs to choose.

A project with no remote gets its work at the close as zip files, in place of a push. `tools/make_delivery.py` writes them into a folder outside the repository, and the coordinator gives the owner each file. When one session ends and a fresh one takes over, no handover document is written: the fresh session starts from the records.

### 2.5 What the owner can change

The owner can change these parts of the pipeline, each described where the list points:

- an answer to a Copier question ([section 4.6](#46-changing-an-answer));
- the check level of one job ([section 2.2](#22-agents-and-their-checks));
- a rule, which the coordinator writes on the owner's yes ([the skill `coordinator`, section 10](.claude/skills/coordinator/SKILL.md#10-a-new-rule-the-owner-states));
- a principle or a preference, in the same way;
- an agent type of the project's own ([section 3](#3-what-it-costs));
- the abbreviations they know, which the code detector then lets through ([allowed words](GLOSSARY.md#allowed-words));
- quick mode, for a small job ([section 4.2](#42-saved-work-orders));
- the work that may run while they are away ([section 2.3](#23-where-the-owner-decides));
- the standing leave of the close ([section 2.4](#24-each-reply-and-the-close));
- the commands of the suite, in `tools/suite.json`; an update of the base keeps the file as it is;
- the gate's checks, and each file exempted from one, in `tools/closeout.json`;
- the project's own permissions and hooks, each listed with its reason in `tools/security_allow.json`.

## 3. What it costs

The figures assume about 4 characters per token. The session figures come from the size of the files that a new project's session loads. The agents' figures are a range, not an average: the lowest and highest counts of the agents that built the base.

- **About 5,100 to 5,400 tokens at each session start.** `CLAUDE.md` and the rules file it imports take about 3,900 to 4,100 of them, by the options. The short descriptions of the skills and the agent types take about 1,200 to 1,350.
- **What the first start step reads comes on top.** It reads the [tracking file](GLOSSARY.md#tracking-files) and parts of one job record, which grow with the job. The state file stays within about 800 words, about 1,200 tokens.
- **Each skill only when its kind of work comes up.** A skill then loads in full: from about 1,100 tokens (`build`) to about 11,000 (`coordinator`).
- **The agents cost the most.** A fresh agent reads the [standing block](GLOSSARY.md#standing-block) of about 1,200 tokens before its brief and its inputs. Each agent of the base's own jobs used about 80,000 to 350,000 tokens. A reader used about 100,000 to 150,000; a verifier used about 80,000 to 320,000.
- **A job's cost is in its plan.** The agents a job runs depend on its check level ([section 2.2](#22-agents-and-their-checks)):
  - at `full`: the maker and the verifier, with a reader for a document that others read;
  - at `verifier`: the maker and the verifier;
  - at `reader`: the maker, with a reader for a document that others read;
  - at `maker`: the maker alone, on the agent type that thinks longest, since no fresh agent checks its work ([section 2.2](#22-agents-and-their-checks)).

  A correction round resumes the maker. At `full` it resumes the verifier, and a document that others read gets a new reader. A resumed agent's tokens are counted with its first round's, and the ranges above hold such counts. So a correction round has no figure of its own.

  At these figures, the three agents of a document job at `full` come to about 260,000 to 820,000 tokens. A correction round's new reader is a fourth agent, on top of that sum. The base has not measured the coordinator's own tokens.
- **The owner's earlier remarks** go into the briefs of the writer and its checks. The list grows with each job record. `tools/list_owner_remarks.py` prints its size in tokens.
- **Hooks and scripts run outside the model.** They cost tokens only when they send text back into the session, as the start notice and the hooks' notes do. Each hook is also a Python process, started at each call it watches, e.g., `after_bash.py` at each shell command.

Three choices change the cost:

1. **Each check's size, and the check level** ([section 2.2](#22-agents-and-their-checks)).
2. **The agent type.** The four types all run on Opus, the base's choice for its performance at its price. `opus-xhigh` and `verifier` think longest, at extra-high effort; `opus-high` runs at high effort and `opus-medium` at medium. The type `verifier` has no edit tool. [The skill `coordinator`, section 3](.claude/skills/coordinator/SKILL.md#3-choosing-the-agent-type), gives the type for each role.
3. **The options** ([section 4](#4-the-options)).

A project can add an agent type of its own, e.g., one on Sonnet. A lighter model such as Sonnet uses less of the owner's Claude plan. The coordinator proposes the type, and writes it on the owner's yes.

The type takes a definition file, `.claude/agents/<name>.md`. It also takes a row in `CLAUDE.md`, in its section "Where information lives", which gives the row's form.

The start hook's check then finds the type, and the launch [guard](GLOSSARY.md#guard) accepts it. Definitions load at session start, so the type works from the next session. Its role goes into the table of [the skill `coordinator`, section 3](.claude/skills/coordinator/SKILL.md#3-choosing-the-agent-type). A change to that table is put to the owner.

## 4. The options

Each answer can change later ([section 4.6](#46-changing-an-answer)).

### 4.1 Tracking: full or light

**Full tracking** keeps:

- the state file, `records/STATE.md`, which holds the current state only, within a size limit; its first line names the next session's first task;
- the older lines of the state file, in `records/STATE_HISTORY.md`;
- the [to-do table](GLOSSARY.md#to-do-table), `records/BACKLOG.json`, changed only through `tools/backlog.py`; a finished row leaves it the same day;
- one record per session, in `records/sessions/`.

From these files, a later session can see what each session did and how the state changed. So can the owner.

**Light tracking** keeps one table, `TODO.md`: one row per open item, deleted the day the item is done. Its first line names what comes first. It reads about 100 tokens less at each start. It keeps no session records and no history of the state.

So full tracking gains a history of each session, for the owner and for later sessions, at about 100 tokens more at each start. Light tracking gives that history up.

### 4.2 Saved work orders

With this option on, before the first agent of a job runs, its plan is saved as a file, `work/<task>/PLAN_<task>.json`. The [plan check](GLOSSARY.md#plan-check), `tools/check_plan.py`, checks it. The owner reads the plan in plain words in the chat. Whenever the coordinator asks their approval, it pastes what `tools/check_plan.py --plain` prints from the saved file.

The coordinator ends a turn with that printout, pasted as plain text. Before it ends that turn, it starts a wait in the background. The wait's end opens the next turn by itself, with no message from the owner. That turn starts with the approval question, which the owner then answers on the form.

The hook `check_question_hook.py` refuses the approval unless the turn before ended with that printout, word for word.

The printout counts the agents that have finished and the decisions ruled. It then shows:

- each other agent in full, in the order they run;
- a mark on each agent that changed or was added since the owner's last approval;
- a line "Can start now:", naming the agents whose waits are all done;
- the decisions still open.

The plan's cost and goal may have grown since the owner's last approval, by words added at their end. The printout then shows only those words, marked as added. Either changed inside its text is shown whole, marked as changed. The printout's last line is the plan's fingerprint: 8 characters worked out from the parts that the owner approves.

The owner approves on Claude Code's question form, in a question that carries that fingerprint and the words of the line "Can start now:". The hook `after_card.py` then writes their answer into the plan.

When a part of the plan changes after that, the plan check fails again and names each part that changed. No approval is written by the coordinator itself: when the owner types one in the chat, it is put to them again on the form.

For each agent, the plan gives:

- its brief, with the agent's role and type;
- the files it writes (`writes`);
- the agents it waits for (`after`), wherever they stand in the plan; a circle of waits fails the plan check;
- the parts of its work (`items`), and why they share one agent (`bundled_because`).

The hook `check_plan_hook.py` then refuses any launch that the approved plan does not name. It also refuses a launch with another agent type than the plan gives that brief. The comment at the top of `tools/check_plan.py` lists every field of a plan, and each rule it checks.

The two read-only agents of Claude Code have no plan, so the hook checks only their model and their type.

While the option is on, every job needs a saved plan. A small job can run in [quick mode](GLOSSARY.md#quick-mode), with the owner's word, when no reader outside the pipeline uses what it makes. Its plan sets `"mode": "quick"`.

Such a plan leaves out the files each agent writes. Since no outside reader uses the work, it has no outline and no reader. The hook still refuses any launch that the plan does not name.

The option gains a check that no agent runs outside a plan the owner approved; Claude Code's two read-only agents run without one. The cost is the coordinator's time to write and check the plan. Without saved work orders, the job record alone holds the plan. No tool then checks a launch against it.

### 4.3 The question check: light or full

With either answer, the question check reads each question before the owner sees it. The hook `check_question_hook.py` refuses any question with an internal code. It also refuses a recommended option that gives no reason, and a question that repeats one the owner has answered in this task. With the question check `light`, the default, that hook is the whole check.

With the question check `full`, each decision put to the owner is also saved first as a [saved card](GLOSSARY.md#saved-card), `work/<task>/cards/CARD_<name>.json`. A card adds:

- the saved file, which `tools/check_card.py` checks;
- its answers to the [proposal checklist](GLOSSARY.md#proposal-checklist);
- one check of its facts by a fresh agent.

The hook `check_card_hook.py` lets a question through only when a saved, checked card holds exactly that question. Both hooks must pass.

The cost is one agent per card, which checks the card's facts; the base has not measured its size. The question waits until that check is done. So `full` gains a fresh check of each question's facts before the owner answers, and `light` saves that agent and that wait.

The skill `cards` (about 1,950 tokens) also loads once a session. It loads at the first question or delivery to the owner, and again whenever the context has been summarised.

The question hooks read only the questions of Claude Code's question form. A question asked directly in a reply, not on the form, goes past them. When it asks the owner to choose, the stop hook sends the reply back once, for the decision to go on the form. Its other checks of the reply still apply ([section 2.4](#24-each-reply-and-the-close)).

### 4.4 The principles register

With this option on, `records/PRINCIPLES.md` holds the owner's standing principles, in their own words: the stances that every proposal is weighed against. Each new principle raises the register's version. Leans and designs are read against it too. The skill `project-setup` fills it with the owner. Without it, the owner's principles stay among the standing preferences in `CLAUDE.md`.

The register gains a versioned list of the owner's stances, in their own words, kept apart from the preferences. Each entry gives the date and the job record where the owner stated it. The close-out gate checks that each change raises the version.

The register suits an owner whose stances should weigh on every proposal, and who wants a dated, versioned record of them. The register is read with each proposal and each lean. That is its cost, and it grows with each principle.

### 4.5 The private folder

A private folder is one folder, e.g., `data/`, that would hold the project's [live files](GLOSSARY.md#live-files):

- the work folder, with the job records;
- the tracking files;
- the principles register;
- the words that the [code detector](GLOSSARY.md#code-detector) lets through for this project ([allowed words](GLOSSARY.md#allowed-words)), in the folder's `code_allow.txt`.

With a private folder, the paths of those files in this guide start with it. The rules file and the other files of the base stay outside it. Without a private folder, the project adds its allowed words to `tools/code_allow.txt`. `tools/project_paths.py` gives the paths to the tools and hooks.

A private folder keeps a project's own records apart. It suits a project with something private, e.g., a job search, whose method can be shared while the applications and personal data stay private.

It also suits a project that could be public as a whole but keeps private how it was built. Its jobs then stay private, with the owner's exchanges and decisions with the agents.

Git cannot hide one folder of a repository. So such a project works in a private repository, which keeps everything, the private folder included. The cost is that publishing takes steps of its own. In return, the public copy leaves the project's own records out.

To make public the part of the private repository outside the private folder, the owner takes these steps:

1. On the host, e.g., GitHub, make a new, empty public repository. It will receive the public copy. `tools/export_public.py` makes no repository on a host, so the owner makes it.
2. Choose a folder outside the project folder. It will be the public working copy: the folder from which the public repository is pushed. Either clone the new public repository into it, or leave it empty; the tool then starts a repository there.
3. In the project folder, run `python3 tools/export_public.py <public working copy>`, with that folder's path. The tool takes the files of one commit of the private repository: by default, the head of `main`. It leaves out the private folder.

   Before it writes anything, the tool runs the privacy check below, which stops it while the check finds something. It then writes the files into the public working copy and commits them there. The public history holds only these commits.
4. Read what goes public: each file outside the private folder, as that commit holds it.
5. Push, with the commands the tool prints. For a folder that was empty, they first link it to the public repository. The tool never pushes: the push is the owner's act.

The privacy check, `tools/privacy_check.py`, reads the files the tool would publish. It reports each file that:

- repeats a line of the private folder word for word;
- holds an email address, or what looks like a key;
- holds a scratch-folder path or a home path;
- holds a phone-like number;
- holds the id of one of the project's commits.

A finding that the project wants to publish passes only with its reason, in a settings file that the project may add, `tools/privacy_check.json`. That file can also name more paths to leave out. The comment at the top of `tools/privacy_check.py` gives what the check finds and lets through. It also lists each field of the settings file.

The project's suite runs the same check, in `tests/test_privacy_check.py`. The check finds the id of a commit only where the clone it reads holds that commit. The project's GitHub Actions workflow checks out the last commit alone, so there the check misses the ids of older commits.

The check reads words, not meaning. A private fact written in other words still goes public with its file, and so does a name on its own. In a project just made from the base, these files outside the private folder hold private facts:

- `CLAUDE.md`, which names the project and its owner and gives the owner's standing preferences;
- `.copier-answers.yml`, with every answer to Copier's questions, the private folder's name included;
- the files that carry the project's name, e.g., `PIPELINE.md`, which also names the owner;
- `records/RULES.md`, with the owner's own rules;
- the allow lists, with the words and exemptions the project adds;
- `.claude/settings.json` and the skills, where the project edits them.

The comment at the top of `tools/export_public.py` gives the same list. The list does not follow what the project adds later.

A project with nothing private needs no folder, and its one repository can be public.

### 4.6 Changing an answer

Any answer can change after the project is made. The owner names the new answer, and the skill `base-update` makes the change. It runs `copier update` with that answer on a branch of its own, e.g., `--data question_check=full`. It reports each changed file, and merges only on the owner's yes. For `private_folder`, an empty answer means no folder.

**What each change does, and the steps it takes.** The update alone makes a change unless a step is named here.

- Switching an option on, or setting the question check to `full`, adds its files, hooks included.
- Another check level is written into `records/RULES.md` and into the plan check. Each job then runs the new level's checks.
- Switching an option off deletes its files, edited or not, e.g., the principles register. Git keeps their earlier versions. Saved cards and plans stay, since the project wrote them itself.
- Switching the principles register off moves none of its principles into `CLAUDE.md`. Until they are written among the standing preferences, proposals are no longer read against them.
- A switch of tracking first runs `python3 tools/switch_tracking.py --to <mode>`. It moves the open rows and the first line to the files of the new tracking; what has no place there goes to `records/TRACKING_ARCHIVE.md`.
- A change of the private folder takes two steps:
  1. The update deletes the base's live files at their old places, and writes blank copies at the new ones.
  2. Right after the update, before anything is committed, the skill runs `tools/move_live_files.py`. The tool puts each file's content in its new place, from the last commit, which still holds every live file. It also moves the files the project wrote itself, e.g., the job folders ([the skill `base-update`, step 11](.claude/skills/base-update/SKILL.md#2-steps)).

## 5. What the checks do not see

The comment at the top of each hook's and each tool's file gives its limits. The table `.claude/skills/coordinator/rule_holders.md` names the hooks and tools that hold each rule and each checklist item of the skills; "Text only" marks an item that only its text holds. These limits matter in daily use:

- A session opened in a subfolder of the project, or outside it, runs no hook. The coordinator then runs `tools/start.py` by hand. Its step `tools/check_hooks.py` says that the hooks did not run, and names the checks that the coordinator then runs by hand.
- A cloud session with several repositories runs none of the project's hooks either. Nor does a cloud thread of Claude Code's [Projects](https://code.claude.com/docs/en/claude-projects.md), in which one conversation starts a cloud session for each task ([the settings page](https://code.claude.com/docs/en/settings.md)). Projects has an item of its own in the sidebar at claude.ai/code. There too, the coordinator runs the start by hand.
- The stop hook's check that a file was sent skips files the owner is not meant to get, e.g., job records. It does not see a file that a shell command wrote.
- When a file goes to the owner just before the reply, the hook can miss it and send the reply back once more.
- The code detector, `tools/detect_codes.py`, which the stop hook runs, passes a section number written with no word before it, e.g., "as in 3.2 above".
- The close-out gate checks the form of the records. Whether what they say is right is left to the checks of the job.
