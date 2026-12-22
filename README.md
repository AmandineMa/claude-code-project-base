# claude-code-project-base

This repository is a template for Claude Code projects, called the [base](GLOSSARY.md#base) below. [Copier](https://copier.readthedocs.io/), a tool that makes new projects from a template, makes each project from it.

The base is for any work you do with Claude's agents and want structured and rigorous. That work may be code or documents. In a project made from it, the agents do the work. By default, each piece of work that you or others will use is checked by a second agent, which did not make it.

In such a project, the main Claude session is the [coordinator](GLOSSARY.md#coordinator). For each [job](GLOSSARY.md#job), a piece of work to be used, the coordinator writes a plan:

- the inputs;
- which agent does each part;
- how the work is checked.

You approve the plan. Checked work is merged into the default branch and pushed at each [milestone](GLOSSARY.md#milestone), e.g., a day's end, with no further question ([How a project runs](#how-a-project-runs)).

The coordinator then hands each piece of work to a [fresh agent](GLOSSARY.md#fresh-agent), a subagent with no history of the job. The agent's [brief](GLOSSARY.md#brief), a file that the coordinator writes, holds all that the agent is told about its task. Another fresh agent then checks the work against the inputs the plan names.

Neither agent has seen the coordinator's reasoning, so the check is independent. The coordinator's [context](GLOSSARY.md#context) also fills slowly, since the agents do the work.

Each project's glossary, `GLOSSARY.md`, defines the words its [pipeline](GLOSSARY.md#pipeline) uses. The base's own [glossary](GLOSSARY.md) is one you can read now.

A project created from this template starts with predefined:

- the [rules](GLOSSARY.md#rule) every session follows, and a [skill](GLOSSARY.md#skill) for each kind of work;
- four [agent types](GLOSSARY.md#agent-type), each a fresh agent at a set reasoning effort (how long it thinks);
- [hooks](GLOSSARY.md#hook), scripts that Claude Code runs by itself to enforce the rules, e.g., at each agent launch;
- the files its [records](GLOSSARY.md#records) go in, from which each later session picks up the work. They start empty, but for the first step they name: the skill `project-setup`;
- tests of its tools and hooks, which its GitHub Actions workflow, `.github/workflows/ci.yml`, runs on each push.

Later improvements to the base reach a project through `copier update`.

The base is under the MIT licence, in the file [`LICENSE`](LICENSE).

## Make a new project

`copier copy` asks the questions listed [below](#the-questions-copier-asks). For a first project, give a `project_name` and keep each other default.

You need Claude Code 2.1.295 or later. From that version on, a project's settings can have Claude Code block an act when the act's [guard](GLOSSARY.md#guard), the hook that stops it, cannot run. Claude Code's [hooks page](https://code.claude.com/docs/en/hooks.md) names that setting `onFailure`.

You also need Python 3 where Claude Code runs the project, and where Copier makes it. Each hook and tool of a project is a Python script that Claude Code runs. The project's tests, which must pass before each merge, also need pytest there.

Copier and pytest both install with `pip install copier pytest`. The commands below install Copier alone, for the step that makes the project.

On Windows, you also need Git for Windows. A project's settings turn off Claude Code's PowerShell tool, so that its hooks, which read Bash commands, see every shell command. Without Git Bash, Claude Code has no Bash tool and so no shell tool at all.

For a local session, the place where Claude Code runs the project is your computer. A [cloud session](https://code.claude.com/docs/en/claude-code-on-the-web) runs by default on a machine that Anthropic manages, whose installed tools Anthropic's documentation lists.

```bash
pip install copier
copier copy gh:AmandineMa/claude-code-project-base my-project
cd my-project && git init && git add -A && git commit -m "Project from claude-code-project-base"
```

Claude Code can also make the project for you. Run that way, Copier stops at once, since no one can type its answers. Give it each answer you choose with `--data`. An on-or-off answer takes `true` or `false`, e.g., `--data use_principles=true`. With `--defaults`, Copier takes the default for each other answer:

```bash
pip install copier
copier copy --defaults --data project_name=my-project gh:AmandineMa/claude-code-project-base my-project
cd my-project && git init && git add -A && git commit -m "Project from claude-code-project-base"
```

Then open a Claude Code session in `my-project` itself, not in a subfolder. A session opened elsewhere runs none of the project's hooks. There, run the skill `project-setup` (`/project-setup`). It interviews you, the [owner](GLOSSARY.md#owner) (the person who decides). It then records in `CLAUDE.md` what the project is and your standing [preferences](GLOSSARY.md#preference).

A project's settings set no permission mode, the Claude Code setting that decides which actions Claude takes without asking you. The mode is yours to choose. In the project's pipeline, the mode decides how an agent delivers its report to the coordinator. It also decides what happens to a report that fails its checks.

In [auto mode](GLOSSARY.md#auto-mode), an agent delivers its report by a [hand-back](GLOSSARY.md#hand-back). A hook refuses that hand-back once if the report is absent or fails its checks, and tells the agent why.

In the other modes, an agent has no hand-back. The same hook then checks the report when the agent stops. It sends nothing back to the agent, and writes a note into the job's record when the report fails.

### What a project costs

Every agent type of the base runs on Opus, which the base chose for its performance at its price. Opus uses more of your Claude plan's usage than a lighter model such as Sonnet. A project can add agent types of its own to fit its plan, e.g., one on Sonnet ([the guide, section 3](PIPELINE.md#3-what-it-costs), at its end).

The work of a project costs these tokens, and some of your time:

- **Each session start:** about 5,100 to 5,400 tokens, depending on the options below. The figure is counted from the size of the files a session loads, at about 4 characters a token. Each skill loads on top when its work comes up: the skill `coordinator`, which plans each job, takes about 11,000 tokens.
- **Each fresh agent:** about 80,000 to 350,000 tokens. The range runs from the smallest to the largest count recorded for the agents that built this base, about 85 of them. It is no average, and other work may cost more or less.
- **A job:** the default [check level](GLOSSARY.md#check-level) is `full`, where a job launches a [maker](GLOSSARY.md#maker) and its [verifier](GLOSSARY.md#verifier) at least: about 160,000 to 670,000 tokens. A document read by others adds a [reader](GLOSSARY.md#reader), and the three agents then cost about 260,000 to 820,000 tokens. The lighter levels launch fewer agents.
- **A correction round:** it resumes the maker and the verifier, and a document read by others gets another reader. The base gives the round no figure of its own, since a resumed agent's count holds all its rounds. The new reader is one more fresh agent.
- **The coordinator:** its own tokens come on top; the base gives no figure for them.
- **Your Claude plan:** the base has not measured how these figures compare with the usage a given Claude plan allows. You approve each job's plan, with its estimated cost in tokens, before any of its agents launches.
- **Your time:** each job's plan waits for your approval, and each question for your answer.

Each project has a guide, `PIPELINE.md`. It explains these figures and the choices that lower them; [the base's own guide](PIPELINE.md) can be read now.

## The questions Copier asks

The first four questions are about the project itself. The other seven are the options. Each answer can change later ([Update a project](#update-a-project)).

| Question | Default | What it sets |
|---|---|---|
| `project_name` | none | The project's name, required; written into `CLAUDE.md` and the agent types' descriptions |
| `project_description` | empty | One sentence on what the project is for |
| `owner_name` | `the owner` | How Claude names the person who decides, e.g., "the lead" or a first name |
| `default_branch` | `main` | The branch that holds finished work |
| `tracking` | `full` | How the project keeps its open work between sessions, its [tracking](GLOSSARY.md#tracking): `full` or `light` |
| `check_level` | `full` | Which fresh agents check each job's work, its check level: `full`, `verifier`, `reader` or `maker` |
| `question_check` | `light` | How each question to you is checked before you see it, its [question check](GLOSSARY.md#question-check): `light` or `full` |
| `use_principles` | off | A register of your [principles](GLOSSARY.md#principle), `records/PRINCIPLES.md` |
| `use_work_orders` | on | [Saved work orders](GLOSSARY.md#saved-work-order): each job's plan saved as a file, which each agent launch is checked against |
| `use_frontend` | off | The frontend part of the skill `programming`: its rules and examples for a frontend written in TypeScript with React, in one more file of the skill |
| `private_folder` | empty | A [private folder](GLOSSARY.md#private-folder), e.g., `data`, for the project's own records and private files |

### What each option gives and costs

**Tracking.** The default is `full`.

- `full` keeps these files under `records/`:
  - a state file, whose first line says what to do first;
  - a [to-do table](GLOSSARY.md#to-do-table);
  - one record per session, and the history of the state, which show later what each session did.
- `light` keeps one `TODO.md` table, whose first line says what comes first. Each session start then costs about 100 tokens less, but no session records and no state history are kept.

**Check level.** It sets which fresh agents check the work of each job, once the maker has made it. At each level, one correction round may follow. The maker of the work, resumed, makes the corrections. A new agent makes them only if the maker cannot be resumed, or if you ask for fresh eyes.

- `full` (the default): a verifier checks the work. A document that others read also gets a reader. After a correction round, the verifier checks the changes in a delta check. A new reader rereads such a document.
- `verifier`: only the verifier. Corrections get no second check.
- `reader`: only the reader, for a document that others read. Other work gets no fresh agent's check, and corrections get no second check.
- `maker`: no fresh agent. The coordinator's check is mechanical only. It runs the project's tests and its lint, then the close-out gate. It records what they print in the job's record, and does not read the work through.

A lighter level costs fewer tokens, and less of the work is checked before you see it. A job can use another level than the project's only on your word for that job. You ask for it, or the coordinator proposes it while it plans the job. The job's record keeps your word.

A reader reads a document as its real readers would, e.g., a customer, with none of the sources. While it plans a job, the coordinator asks you who those readers are. It also asks what use they make of the document.

A verifier checks the work against its sources. A check that the parts of a work fit together, e.g., the steps of a data workflow, is also a verifier's.

**Question check.** The default is `light`.

- `light`: a hook reads each question before you see it. It refuses a question with an [internal code](GLOSSARY.md#internal-code) in it, or a recommended option without its reason. It also refuses a question you already answered in the same task.
- `full`: the same hook, and a [saved card](GLOSSARY.md#saved-card) for each question: a file that holds its answers to the [proposal checklist](GLOSSARY.md#proposal-checklist). One fresh agent checks the card's facts before you see the question.

The cost of `full` is one fresh agent for each question, and the wait for its check. The base has not yet measured the agent's size. The skill `cards` adds about 1,950 tokens. It loads once a session, and once more each time the context is summarised ([the guide, section 4.3](PIPELINE.md#43-the-question-check-light-or-full)).

**Principles.** With the option, `records/PRINCIPLES.md` keeps your standing principles in your words, as a versioned list kept apart from your preferences. One principle could be to prefer an existing standard to a new term.

Each principle carries the date and the job record where you stated it. Each change raises the file's version, and the close-out gate checks that it does.

Every proposal is read against the register, and that reading costs more tokens with each principle. The register suits an owner who holds stances that every proposal should be weighed against.

Without the option, your principles are kept among your preferences in `CLAUDE.md`, which proposals are read against too.

**Saved work orders.** With the option on, a hook refuses to launch an agent that your approved plan, saved as a file, does not name. You read that plan in plain words in the chat, printed from the file by a script. Writing and checking that file takes the coordinator's time.

Claude ends a turn with that printout, since text written in the middle of a turn may not reach you whole. About 20 seconds later, Claude Code's question form follows by itself: you need not write anything first. You approve the plan on it. Unless the turn before ended with the printout, a hook refuses the question.

The question names the plan's [fingerprint](GLOSSARY.md#fingerprint), a short code made from the parts you approve. A hook writes your answer into the plan. If the plan changes after that, no agent of it is launched until you approve it again.

Each job then needs such a plan. A small job whose work no outside reader uses can have a shorter one, in [quick mode](GLOSSARY.md#quick-mode), with your word. To stop saving plans, change the answer ([Update a project](#update-a-project)). Without the option, nothing checks a launch against the plan ([the guide, section 4.2](PIPELINE.md#42-saved-work-orders)).

**Frontend part.** With the option, the skill `programming` gets one more file, `frontend.md`, its frontend part. It holds the rules and examples for a frontend written in TypeScript with React. Choose it when the project has such a frontend, or will have one. Without it, the skill holds its main file and its Python part, which every project gets.

**Private folder.** The folder holds the project's own records. Among them are the [tracking files](GLOSSARY.md#tracking-files) and the record of each job, which quotes your words verbatim. It serves a project with a private part, e.g., a job search whose applications stay private.

A project you publish can use the folder too, to keep private the record of how it was built.

The project keeps its personal data there too, e.g., your private input files. The documents its agents write, its deliverables among them, go in each job's folder, inside the private folder. The public copy, below, leaves them out. The project's code stays outside the folder.

A document meant for the public reaches the public copy only from a place outside the private folder. The drafts of such a document, in the job's folder, then repeat its lines. The privacy check below flags each such line until its settings file, `tools/privacy_check.json`, sets those drafts aside, with a reason.

Keep a project with a private folder in a private repository, since a repository is public or private as a whole. To publish, run `tools/export_public.py`. It commits a copy without the folder in a separate public repository; the push is yours.

Before it commits, the tool runs a privacy check on the files of that copy. It refuses to go on while the check finds something, e.g., an email address ([the guide, section 4.5](PIPELINE.md#45-the-private-folder)).

The copy still holds every other file as it is, e.g., the project's code. It also holds `CLAUDE.md` with your standing preferences, so read it before you push. With no folder, a project can be public as a whole, its records included.

## How a project runs

The diagram shows the fullest setup:

- full tracking;
- the check level `full`, and the question check `full`;
- each on-or-off option on.

A dashed box is an option. The defaults leave out two of them: the saved cards of the question check `full`, and the principles register. A private folder would hold the project's [live files](GLOSSARY.md#live-files), e.g., its job folders. With light tracking, one `TODO.md` table takes the place of the tracking files in `records/`.

![The pipeline with every option on](docs/pipeline-full.svg)

A project's own diagram, drawn as text for its answers, is in [section 1 of its guide](PIPELINE.md#1-the-pipeline-at-a-glance), `PIPELINE.md`. The base's own guide is drawn for the default answers.

Step 7 comes at each milestone, and the coordinator runs it by itself. It merges what was checked into the default branch (`main` unless you chose another) and pushes it without asking you. The project's rules grant these merges in advance, as a [standing leave](GLOSSARY.md#standing-leave): you are not asked again for each one.

You can withdraw that leave: ask the coordinator to change the section on git of the project's `records/RULES.md` ([its template](template/records/RULES.md.jinja)).

A hook refuses the merge of step 7, and its push, until the project's tests pass on what it brings. The refusal starts their run itself ([the guide, section 2.4](PIPELINE.md#24-each-reply-and-the-close)).

A project needs no remote. With one, step 7 pushes to it; the skill `project-setup` warns you if that remote is public. With none, the close gives you zip files of the work in place of a push.

## Update a project

Inside the project, run the skill `base-update`. It runs `copier update` on its own branch. It lists each file that changed, and runs the project's checks. It merges only on your yes. `copier copy` makes a project from the base's newest version tag, and the update moves it by default to the newest tag at that time.

The same skill changes an answer, e.g., sets the question check to `full`. Switching an option on adds its files; switching it off deletes them, even edited ones.

A project made from an earlier version of the base, which asked whether to save cards, keeps its answer when it updates. With saved cards on, the old answer becomes `full`; with saved cards off, it becomes `light`.

A change of tracking takes one step first: the skill runs `tools/switch_tracking.py`, which carries the open work into the new tracking's files. A change of the private folder takes one step after the update. The skill then runs `tools/move_live_files.py`, which moves each of the project's own records, with its content, to its new place.

## What else a project lets you change

Beyond the answers above, a project gives you these means:

- **A new rule.** State one, and the coordinator proposes where it goes; nothing is written before your yes. The same holds for a principle or a preference.
- **An agent type of the project's own**, e.g., one on another model ([the guide, section 3](PIPELINE.md#3-what-it-costs), at its end).
- **Abbreviations you know**, e.g., a common one of your field. The [code detector](GLOSSARY.md#code-detector), which flags abbreviations in what is sent to you, then lets them through. The skill `project-setup` asks for them. `tools/code_allow.txt` keeps them, or the private folder's own list when there is one.
- **Quick mode**, a shorter plan for a small job whose work no outside reader uses, run with your word. It is a shorter saved work order, so it needs the option `use_work_orders` ([the guide, section 4.2](PIPELINE.md#42-saved-work-orders)).
- **Work while you are [away](GLOSSARY.md#away).** The coordinator takes the decisions it may and logs each one; you review them on your return ([the guide, section 2.3](PIPELINE.md#23-where-the-owner-decides)).
- **A fresh session at your word**, which picks up the work from the records alone.
- **A word you ask about.** The coordinator answers, and adds the word to the glossary or corrects its entry.
- **The [close-out gate](GLOSSARY.md#close-out-gate)'s checks.** `tools/closeout.json` names the checks that run, and each file exempted from one, with its reason.
- **The project's tests.** `tools/suite.json` lists the commands of the whole suite, which `python3 tools/run_suite.py` runs before a merge. It runs them on the last commit ([the guide, section 2.4](PIPELINE.md#24-each-reply-and-the-close)). An empty list turns the merge's check off. No update of the base rewrites the file.
- **Permissions and hooks of the project's own.** Each is written in `.claude/settings.json` and listed with its reason in `tools/security_allow.json`, which no update of the base rewrites. `tools/security_guards.py` fails on a permission or a hook that neither the base's list nor that file holds. The project's GitHub Actions workflow runs it on each push.

## Known limitations and future improvements

As of version 0.2.0, a project made from the base has the limits below. Later versions plan to lift each one.

**Sessions**

- In a cloud session, Claude makes a new project only from the commands above, which you give it with your answers. A small starter repository will give Claude those commands for you.
- The start does not check that pytest and Copier are installed. The tests need pytest, and an update of the project needs Copier.
- A cloud session that starts on a branch of its own reads that branch's out-of-date tracking files, not the default branch's.
- A hook keeps a fresh session on the model and effort that the closing session used, or on those you named. It checks only the call by which a session opens a fresh one, e.g., in a cloud session. A session that you open yourself is not checked.
- After the session's process [restarts](GLOSSARY.md#restart), nothing tells a [stopped agent](GLOSSARY.md#stopped-agent) from one still running. Nor are the restarts counted.
- While you are away, two steps rest on the skills' text alone. One is a timed check on each agent running in the background. The other keeps a fresh session from taking over while a question to you waits, until the question is written where that session reads it. No hook enforces them yet.
- In a cloud session, the [hooks' log](GLOSSARY.md#hooks-log) and the agents' conversations vanish with the machine. A long message written in the middle of a turn can also be lost before you see it.

**Plans and approvals**

- An approved plan cannot change while you are away, even within limits you would set.
- The script that checks a saved plan lets a plan at the check level `full` leave out the correction round and its delta check. It also lets an agent's report take a name that the job already used, so the agent can read as finished too early.
- Nothing checks that each brief that carries out a decision of yours quotes that decision, so it can be lost. Nothing stops a launch on a plan that the coordinator knows is out of date.
- Before each approval, the coordinator ends a turn with the plan's printout. A wait run in the background then opens the turn of the question. The printout should be pasted as plain text, but the hook that checks the question still accepts one shown as a code block. A printout sent to you as a file does not count.
- The plan's token estimates are not compared with what the agents used.
- The coordinator updates the to-do table and the saved plan by hand, one apart from the other, so either can lag behind a decision.

**Rules and documents**

- A change to the rules file is shown to you before its checks have run, not after them.
- "Rule" names every step or limit of the work, while Claude Code's own documentation gives the word two narrower meanings: rule files and permission rules. A reader of both, Claude included, can take one meaning for the other.
- Changed documents are not checked against wording you rejected before.
- A check's proposal to change the sections of a document waits for your yes, even for a document whose layout you never reviewed. Whether it should is still to be decided.

**Cost**

- The skill `coordinator` loads whole, about 11,000 tokens; a short core with parts read at their act is planned. A checking agent spends a step opening its skills, which could instead load when it starts.
- No short summary of each job exists, so a start reads parts of the job record itself.

**Checks and records**

- A merge needs a passing run of the tests on what it brings. An entry added to a record after that run means the tests must run again before the merge.
- No quick tests run at each commit; the tests run only all together, after each agent's return and before a merge.
- At the close, nothing checks that a session's record lists the session's test failures; only the base checks this for itself.
- No one place gathers the failures: they are spread over the session records and the hooks' log, among other files.
- Only hooks have a checklist that guides their check; other kinds of work have none yet. Each hook also handles its own errors in its own way.
- Some checks of the close-out gate need an exemption for each file. One example is each new file of a task folder whose name holds a version.
- The hook that checks an agent's report can fail when the coordinator commits during that check. The hook that keeps a checking agent to its report misses a file that a shell command writes.
- A switch to full tracking stopped partway leaves files behind, and a second try is refused.
- The script that lists your earlier remarks for the agents reports a false fault on a job record continued in a second file.
- The script that checks a saved plan cannot take a file or folder whose name holds Copier's template syntax. A project's own text that quotes that syntax fails the check that no such syntax is left in its files.

## Working on the base

This repository also runs the pipeline it ships. [The root `CLAUDE.md`](CLAUDE.md#what-this-project-is) says what may be edited here, and how the root stays in step with `template/`.

Run the base's tests with `python3 tools/run_suite.py`, which runs `python3 -m pytest -q` on the last commit and records each passing run. Commit your changes first: the runner will not start while a change outside the tracking files is uncommitted.

The tests render the template with every combination of tracking and the options of two choices, at the check level `full`. They also render it twice with a private folder, and once at each other check level. Each render's own checks then run.

Here, as in every project, a merge into `main` waits for a passing run of the whole suite ([the skill `close`, section 4](.claude/skills/close/SKILL.md)). A run of this repository's suite takes from about 45 minutes to an hour.

A version tag, which projects update from, is made only on the base owner's yes.

[How the base was built](docs/HOW_IT_WAS_BUILT.md) tells where each part of the base came from, and why each choice was made.
