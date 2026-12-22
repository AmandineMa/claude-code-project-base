# Glossary

This file is the only place that defines the words the pipeline uses in a sense of its own: other files point here. The owner and the agents read the same entries, so that everyone uses the same word for the same thing. The project's writing rules, in [the skill plain-writing](.claude/skills/plain-writing/SKILL.md), ask every writer to use these words.

A word joins this file in one of two ways:

- The owner asks about a word of the pipeline. The coordinator answers them and adds the word here; when the word has an entry already, it corrects that entry ([the skill coordinator, section 11](.claude/skills/coordinator/SKILL.md#11-messages-to-the-owner)).
- A writer needs a new word for a thing of the pipeline. The writer defines it here, never in its own text ([the skill plain-writing, section 5](.claude/skills/plain-writing/SKILL.md#5-words)).

The guide, `PIPELINE.md`, says how these things work together. The entries are in alphabetical order.

## Agent text

*Agent text* is what the coordinator and its agents write for one another:

- the briefs;
- the reports;
- the records.

Documents and owner text are the two other kinds of text that the skill plain-writing names.

## Agent type

An *agent type* is a file in `.claude/agents/` that sets an agent's model and its reasoning effort; it sets the agent's tools too. The coordinator launches each agent by its type and names no model; the base gives four types, and a project may add its own. Claude Code has types of its own ([the guide, section 2.2](PIPELINE.md#22-agents-and-their-checks)).

## Allowed words

The *allowed words* are abbreviations that the owner knows, e.g., a common one of their field. The code detector does not flag them as codes. They are listed in `tools/code_allow.txt`.

## Auto mode

*Auto mode* is a permission mode of Claude Code, one that sets which actions Claude takes without asking the owner first. In it, a classifier model reviews actions in place of the owner ([Anthropic's page on permission modes](https://code.claude.com/docs/en/permission-modes.md)). An agent's [hand-back](#hand-back) works only in auto mode.

## Away

The owner is *away* when they cannot be present to answer questions or to take decisions. Meanwhile the coordinator decides what it must to keep the work going, and logs each decision ([`records/RULES.md`, section 6](records/RULES.md#6-when-the-owner-is-away)).

## Base

The *base* is the Copier template from which this project was made, and from which it takes later improvements. The skill base-update brings them in on a branch of its own.

## Brief

A *brief* is the file that holds the whole instruction of one agent. The coordinator writes it in the job's folder, `work/<task>/briefs/`, before it launches that agent.

## Browser headers

A download with *browser headers* presents itself to a site as a web browser. The skill web-research allows it only as a retry after the site refused Claude's own fetch, and only when the site's `robots.txt` lets Claude in.

## Check budget

The *check budget* is the number of rounds of checks a job may run, fixed when the job starts. It counts rounds of work, not tokens; [the skill coordinator, section 2](.claude/skills/coordinator/SKILL.md#2-planning-a-job) sets it.

## Check level

The *check level* says which fresh agents check a job's work. At the level `maker`, none does: the coordinator runs the project's mechanical checks alone, e.g., its tests. The Copier question `check_level` sets the project's level, and a job can use another with the owner's approval ([the guide, section 2.2](PIPELINE.md#22-agents-and-their-checks)).

## Check size

The *check size* says how much a check reads, from no agent at all to the whole standard of the skill verification. The plan gives each check one of three sizes; [the guide, section 2.2](PIPELINE.md#22-agents-and-their-checks), lists them.

## Checker

A *checker* is an agent that checks work and does not make it, so its only file is its report. Each of these is a checker:

- a verifier;
- a [small check](#check-size) or a [delta check](#delta-check);
- a reviewer;
- a reader.

## Close-out gate

The *close-out gate* is the script `tools/closeout.py`, which runs every check of the records and files once before a close and changes nothing. Its last line `GATE: CLEAN` means it found nothing to fix.

## Code detector

The *code detector* is the script `tools/detect_codes.py`, which looks for internal codes in each text that goes to the owner. The stop hook runs it on each final reply, and the question check on each question.

## Context

The *context* of a session is everything the model holds for that session as it works, counted in tokens. `tools/measure_context.py` measures it. A hook gives its size at each message of the owner, and warns when it grows large.

## Coordinator

The *coordinator* is the main Claude session of the project. It plans the jobs and launches the agents on their briefs; it also puts each decision to the owner.

## Copier

*Copier* is the public tool that made this project from the base, and that brings later changes of the base into it with `copier update`. It keeps the project's answers to its questions in `.copier-answers.yml`.

## Copier question

A *Copier question* is one of the questions that Copier asks when it makes a project from the base, e.g., `check_level`. Its answer sets one of the project's options, or a detail such as its name.

The base keeps every question in its *questions file*, `copier.yml`. That file also holds each question's help text and default, and names the folder of the base that holds the template. It lives in the base, not in a project: a project keeps its own answers in `.copier-answers.yml`, which `copier update` reads.

## Delivery

A *delivery* hands finished work to the owner. When the project has no remote, the close gives the owner zip files, which `tools/make_delivery.py` writes.

## Delta check

A *delta check* checks only what a correction round changed, against the findings that the round answers. It runs at the check level `full` only. There, a fresh reader also reads a corrected document whole when it is read outside the pipeline.

## Derived text

A *derived text* is a text made from another one, its source. A summary or a short version of a document is one.

## Disposition

A *disposition* is what becomes of a finding or a doubt: it is acted on or ruled out, or parked when neither can happen yet. A parked item names who holds it and the event that brings it back.

## Document

A *document* is what the project's own readers use:

- its deliverables;
- its guides;
- its templates.

Some rules of the skill plain-writing hold firm in documents only.

## Document read outside the pipeline

A *document read outside the pipeline* is a text made for the owner or other people to use, e.g., a guide. Messages to the owner are not documents. Its checks include a reader review at the check levels `full` and `reader`.

## Filing

*Filing* is the coordinator's step when an agent returns: `tools/file_report.py` checks the agent's report and the records. Then the coordinator records the report in the job record.

## Fingerprint

A plan's *fingerprint* is a code of 8 characters, worked out from the parts of a [saved work order](#saved-work-order) that the owner approves. Only a project with the option `use_work_orders` has one.

The plan's printout ends with the fingerprint, and the question that asks for the owner's approval carries it. When one of those parts changes, so does the fingerprint. No agent of the plan is then launched until the owner approves it again ([the guide, section 4.2](PIPELINE.md#42-saved-work-orders)).

## Fresh agent

A *fresh agent* starts with no history of the work. It knows its brief and the files that the brief names, and nothing of the coordinator's reasoning.

## Guard

A *guard* is a hook that stops an act and gives its reason. It refuses a call, e.g., a commit. It may instead send a reply back, or refuse an agent's [hand-back](#hand-back). `.claude/hooks/guard_git.py` is one.

## Hand-back

A *hand-back* is an agent's delivery of its report to the coordinator at its end, through Claude Code's tool for it. Claude Code gives that tool only in [auto mode](#auto-mode).

The return hook `.claude/hooks/agent_return.py` refuses it once when the report is missing or fails its checks.

## Hold branch

A *hold branch*, `hold/<date>-<short hash>`, takes the coordinator's commits when a conflict with the owner's commits stops their push. The coordinator pushes it and stops. It tells the owner which branch holds them, and which files conflict ([the skill close, section 4](.claude/skills/close/SKILL.md#4-commit-and-push)).

## Home

The *home* of a fact or a rule is the one place that holds it, and every other place points there. The map in `CLAUDE.md` gives the home of each kind of information.

## Hook

A *hook* is a script in `.claude/hooks/` that Claude Code runs on its own at a set moment, e.g., before a command runs. `.claude/settings.json` says when each hook runs. A hook is of one or more of three kinds:

- a [guard](#guard);
- a hook that adds [notes](#note);
- a [hook that does the step itself](#hook-that-does-the-step-itself).

## Hook that does the step itself

A *hook that does the step itself* carries out a mechanical step in the coordinator's place. One is `.claude/hooks/after_agent.py`, which writes each agent's launch into the job record.

## Hooks' log

The *hooks' log*, `.claude/state/hook_log.jsonl`, is the file where each hook writes what it did, e.g., each refusal. `python3 tools/hook_log.py counts` sums it up at the close; [the guide, section 2.4](PIPELINE.md#24-each-reply-and-the-close) lists what the log holds.

## Index of current documents

The *index of current documents* is a table in `work/README.md`. It gives each current document of the project with its version and its last check; `tools/doc_index.py` writes it.

## Internal code

An *internal code* is a label that only the work knows, e.g., the number of a to-do row. A text for the owner names the thing in plain words instead.

## Job

A *job* is a piece of work that the owner or other people will use. One or more agents make it. Fresh agents that did not make it check it, as its [check level](#check-level) sets.

## Job record

The *job record*, `work/<task>/JOB_<task>.md`, tells the story of one job, in this order:

- the owner's words on the job, quoted;
- the plan;
- each agent's launch and return;
- each ruling, on the day it is given.

## Kind

The *kind* of a statement of the owner is the group it belongs to, out of three:

- a rule;
- a principle;
- a preference.

Each kind has its own home ([the skill coordinator, section 10](.claude/skills/coordinator/SKILL.md#10-a-new-rule-the-owner-states)).

## Lead

A *lead* points to where a fact may be found, e.g., a search result. A fact taken from the web rests on the page that holds it; the writer opens and reads that page (the skill web-research).

## Lean

A *lean* is the option that the coordinator or an agent recommends for a decision. It comes with why it is better than the next best option; [`records/RULES.md`, section 1.6](records/RULES.md#1-the-owner-decides) gives the rule a lean follows wherever it is written.

## Live files

The *live files* are the files that the project writes as it runs:

- the job folders under `work/`;
- the tracking files and the principles register;
- the allowed words in a private folder.

`tools/project_paths.py` gives their places.

## Maker

A *maker* is the agent that does a job's work. A writer makes documents, templates or code that a verifier checks; a builder makes scripts, checks, hooks and generated files.

## Milestone

A *milestone* is a point where the work is closed:

- a day's end;
- a delivery;
- a switch to a fresh session.

At each one the coordinator closes, and the checked work goes into the default branch.

## Note

A *note* is a line that a hook adds for the coordinator to read, about the step that goes with its act; it refuses nothing. E.g., `.claude/hooks/after_write.py` adds one after a brief is written: check its facts before the launch.

## Owner

The *owner* is the person who decides, named in `CLAUDE.md`. Claude proposes and does the work; each decision is theirs.

## Owner text

*Owner text* is what the owner reads: chat messages, and the pages and analyses written for them. [`records/RULES.md`, section 2](records/RULES.md#2-messages-to-the-owner) gives its rules.

## Pipeline

The *pipeline* is the whole set of parts by which this project turns a request into checked work, from the rules to the records.

## Pipeline's text

*The pipeline's text* is what only the coordinator and its agents read:

- the records;
- the briefs and the reports;
- the rules and the skills.

A change to it gets no checking agent ([`records/RULES.md`, section 4.1](records/RULES.md#4-checks)).

## Plan check

The *plan check* is the script `tools/check_plan.py`, which checks a [saved work order](#saved-work-order) before any agent of its job is launched. With `--plain`, it prints the plan in plain words for the owner. The hook `.claude/hooks/check_plan_hook.py` runs it at each launch of an agent, but not for Claude Code's two read-only agents.

Only a project with the option `use_work_orders` has a plan check.

## Pre-flight

A *pre-flight* is a short checklist that the coordinator answers before an act, e.g., before it sends a brief. The skill coordinator holds four of them.

## Preference

A *preference* of the owner says how Claude works with them. Preferences are written in `CLAUDE.md`, in its section on the owner's standing preferences.

## Principle

A *principle* is a stance of the owner that every proposal is read against, with every lean and every design. Without a principles register, principles are written among the standing preferences of `CLAUDE.md`.

## Private folder

The *private folder* is one folder, named by the Copier question `private_folder`, that holds the live files. A project can then publish a public copy of itself without that folder.

## Product code

*Product code* is the code that a project is there to make, and its tests. The pipeline's own code, e.g., its hooks, is not product code. [The skill programming](.claude/skills/programming/SKILL.md) holds the rules for product code; the skill build holds the steps of every build, product code or not.

## Proposal checklist

The *proposal checklist* is what the coordinator answers before a proposal or a lean goes to the owner, e.g., which earlier rulings cover its ground. It comes with saved cards: the skill `cards` holds it, and each card carries its answers.

## Public copy

A *public copy* holds the project's files at one commit, without the private folder. It is committed in a separate public repository with a history of its own; `tools/export_public.py` makes it, and the owner pushes it.

The tool first looks for private facts in the copy's files, e.g., an email address. It commits nothing while it finds one ([the guide, section 4.5](PIPELINE.md#45-the-private-folder)).

## Question card

A *question card* is a question put to the owner in Claude Code's question form, with fixed options and a lean. Every project uses it; the [question check](#question-check) reads it before it is shown. With the question check `full`, each one first has its [saved card](#saved-card).

## Question check

The *question check* is the hook `.claude/hooks/check_question_hook.py`, which reads each question to the owner before it is shown; every project has it. [The guide, section 4.3](PIPELINE.md#43-the-question-check-light-or-full), lists the questions it refuses.

The [Copier question](#copier-question) `question_check` has two answers: with `light`, the hook is the whole check; `full` adds a [saved card](#saved-card) for each question.

## Quick mode

*Quick mode* is a shorter saved work order, for a small job whose output no reader outside the pipeline uses, run with the owner's word. Its plan does not list the files each agent writes, and has no outline and no reader, since no outside reader uses the work.

## Reader

A *reader* is a fresh agent that reads a document in the place of the people it is written for, without the sources. Its brief names whose place it takes, e.g., a new team member's. [The skill verification, section 5](.claude/skills/verification/SKILL.md#5-the-reader-review), says what it reports.

## Records

The *records* are the files that the pipeline writes to remember the work:

- the tracking files;
- the job records and the session records;
- the plans and the briefs;
- the agents' reports.

The chat itself is no record; a job record quotes the owner's words from it. The job records and the session records are only added to: an earlier entry is never rewritten. The tracking files change as the work moves ([`records/RULES.md`, section 8](records/RULES.md#8-records-and-files)).

## Relaunch

A *relaunch* is the coordinator's act of launching again the brief of a stopped agent. The new agent reads the stopped agent's transcript and notes first and goes on from them. A relaunch follows a restart; the restart is the cause, the relaunch the remedy.

## Restart

A *restart* is a restart of the session's own process, done by the environment and not chosen by the coordinator. It ends everything the session was running: its agents (each becomes a stopped agent) and its commands, such as a run of the suite. The conversation and the files survive. The session goes on with a resume.

## Rule

A *rule* is a step or a limit of how work is done. Its home is the first of these that can hold it:

- a hook or a script;
- a skill;
- the rules file, `records/RULES.md`.

In this project, "rule" names that general idea, whatever holds it. Claude Code's documentation uses the word for two other things, which this project names in full.

*Rule files* are Markdown files in a `.claude/rules/` folder. Claude Code loads them like `CLAUDE.md`, or when it works with the files they name ([memory](https://code.claude.com/docs/en/memory.md)). *Permission rules* are the settings' entries that decide whether a tool may run. Claude Code enforces them, not the model ([permissions](https://code.claude.com/docs/en/permissions.md)).

## Ruling

A *ruling* is the owner's decision on what was put to them. An answer decides only when it names an option or clearly accepts one; [`records/RULES.md`, section 1.1](records/RULES.md#1-the-owner-decides), says how any other answer is read.

## Saved card

A *saved card* is a question to the owner saved as a file, `work/<task>/cards/CARD_<name>.json`, with its answers to the [proposal checklist](#proposal-checklist). The question check `full` adds the saved cards. A fresh agent checks its facts once, before the question is shown.

## Saved work order

A *saved work order* is a job's plan saved as a file, `work/<task>/PLAN_<task>.json`. It holds the owner's approval: their answer on Claude Code's question form, which a hook writes in. A changed plan needs a new approval before its next launch. With the option `use_work_orders`, a hook refuses to launch any agent whose brief is missing from the approved plan.

## Send-back

A *send-back* is a hook's refusal to let Claude stop, with its reason, so that Claude goes on working on that reason. Claude Code allows it to a hook that runs when an agent stops or when the coordinator ends a reply.

The stop hook, `.claude/hooks/stop_guard.py`, sends the coordinator's reply back when the reply breaks a rule of substance that the hook checks. A fault of wording alone waits, as a reminder, for the owner's next message.

The hook at an agent's stop sends nothing back. In [auto mode](#auto-mode), the return hook (`.claude/hooks/agent_return.py`) instead refuses once the agent's [hand-back](#hand-back) of a failing report: a guard's refusal.

## Session switch

A *session switch* hands the work over to a fresh coordinator session. The old session closes, and the new one picks up from the records alone.

## Skill

A *skill* is the file of steps for one kind of work, `.claude/skills/<name>/SKILL.md`. Its short description is always loaded; the whole file loads only when that kind of work comes up.

## Standing block

The *standing block*, `.claude/skills/coordinator/standing_block.md`, holds the working rules of every agent, which each agent reads first. Each brief points to it in place of a copy.

## Standing leave

A *standing leave* is a permission given once that covers each later time, e.g., the merges of checked work at each milestone. In this project, the rules file gives it to the pushes and merges of [`records/RULES.md`, section 9.1](records/RULES.md#9-git), until the owner changes that rule.

## Stopped agent

A *stopped agent* neither handed back its report nor ended its turn with text, e.g., because a restart of the session cut it off. Its brief is launched again, and the new agent goes on from its notes. When the owner stopped it for good, `python3 tools/relaunch.py stopped` records their whole message or card answer. The gate then stops counting it.

## Suite

The *suite* is the project's whole set of tests: the commands that `tools/suite.json` lists. `python3 tools/run_suite.py` runs them on the last commit, in its own copy. It records each passing run, which a merge into the default branch needs.

The runner does not start while a change other than to the [tracking files](#tracking-files) is uncommitted ([the guide, section 2.4](PIPELINE.md#24-each-reply-and-the-close)).

## Task

A *task* is the short name of a job. The job's folder is `work/<task>/`, and its branch is `wip/<task>`; the job record's name carries the task too.

## Template test

A *template test* is a test written in the base's template, under `template/tests/`, so that every project made from the base gets it in its own `tests/` folder and runs it with its other tests. In the base, it runs on a fresh copy of a project made from the template. E.g., the test that fails on a hook that hides its own error is a template test: every project's hooks are checked by it.

## To-do table

The *to-do table* holds one row for each open item. With full tracking it is `records/BACKLOG.json`, changed only through `tools/backlog.py`; with light tracking it is `TODO.md`.

## Tracking

*Tracking* is the way the project keeps its open work and where it stands between sessions. It is *full* or *light*; *light* tracking keeps one table, `TODO.md`.

## Tracking files

The *tracking files* say where things stand and what is open; they are kept on the default branch. With light tracking they are one table, `TODO.md`; with full tracking they are, under `records/`:

- the state file and its history;
- the to-do table;
- the session records.

## Verdict

A *verdict* is the overall result of a check, on the last line of its report, e.g., fit with corrections. A finding that would change it may open a further round of checks ([the skill coordinator, section 2](.claude/skills/coordinator/SKILL.md#2-planning-a-job)).

## Verifier

A *verifier* is a fresh agent that checks work against its sources and cannot edit it. Its agent type is `verifier`.
