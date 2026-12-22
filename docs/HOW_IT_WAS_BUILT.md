# How the base was built

This file gives the sources of the base and the reasons for its choices, for a reader who decides whether to trust it. How to use the base is in the [README](../README.md). Each project made from the base has a guide, `PIPELINE.md`. The base's own [`PIPELINE.md`](../PIPELINE.md) is one, drawn for the default answers.

## The sources

The base was extracted from two earlier projects of its owner, called here the first and the second source project. Both are private, so a reader cannot open the files that the table below names. A [coordinator](../GLOSSARY.md#coordinator) session read both projects and never wrote in them.

The first pass ran from 2026-11-08 to 2026-11-19. Two rounds of changes followed, on 2026-11-30 and on 2026-12-05: [The reader and fidelity checks](#the-reader-and-fidelity-checks) and [The second working session](#the-second-working-session) give them.

- **The first source project** runs a coordinator session that launches fresh agents. Its pipeline was read again on 2026-11-11 and on 2026-11-19, and its later changes were taken in.
- **The second source project** is itself a fork of a public template.

Each part of the base comes from these files of the two projects:

| Base part | Drawn from |
|---|---|
| The skill `coordinator`, its standing block | First: the skill `brief` (planning, briefs, agent types by effort, fresh checks, the check budget), `standing_block.md`, the table of the skill `gate-build`, `tooling/agents/README.md`. Second: the drafter, reviewer and verifier pattern of its drafting command, and the two-pass triage of its ranking command |
| The skills `verification`, `build`, `close`, `cards` | First: the skills of the same names. Second: `11-reader-review.md`, `12-verification-checklist.md` |
| The skill `plain-writing` | First: `writing_generic.md`. Second: `03-writing-style.md` (plain words) |
| The skill `web-research`, `robots_check.py`, `web_search_notice.py`, the web-address check of `stop_guard.py` | Second: `09-web-research.md`, its tools and its hooks |
| `check_style.py`, `detect_codes.py`, the message check of `stop_guard.py`, `check_relaunch.py`, `relaunch.py`, `check_relaunch_hook.py` | First: its style script, code detector, message hook and relaunch check, as they stood on 2026-11-10 |
| The skills `project-setup`, `base-update` | Second: `/setup` (the onboarding interview), `/upstream-review` and the upstream-watch workflow (the report-first habit for template updates) |
| `check_plan.py`, `check_plan_hook.py`, `closeout.py` | First: its plan check, its launch hook and the generic checks of its close-out gate |
| `records/RULES.md`, `records/STATE.md`, `backlog.py`, the session and job records, `records/PRINCIPLES.md` | First: its `records/` folder, its backlog script and its principles register |
| The map and the working rules of `CLAUDE.md`, `TODO.md`, `lint_skills.py`, `security_guards.py`, `context_watch.py` | Second |
| The agents | First: the agents at set effort levels. Second: the verifier that never edits |
| `check_only_report_changed.py`, `guard_checker_writes.py`, `answer_not_option.py`, `check_hooks.py`, `measure_context.py`, `transcript.py`, `doc_index.py`, `make_delivery.py` | a proposal from a project made from version 0.1.0 ([The second working session](#the-second-working-session)) |
| `switch_tracking.py`, `backlog_core.py`, `list_owner_remarks.py` | none, because the base wrote them for its own needs (the [tracking choices](#tracking) and the [reader and fidelity checks](#the-reader-and-fidelity-checks)) |
| `project_paths.py`, `check_agent_types.py`, `guard_commit_message.py`, `security_allow.json` | a note from another project of the owner ([Version 0.2](#version-02)) |
| `guard_git.py`, `guard_bash.py`, `guard_files.py`, `guard_launch.py` | none, because the checks of version 0.2 found rules that only text held ([Version 0.2](#version-02)) |
| `guard_session_effort.py`, `next_session.py` | none, because only text held the rule on which model and effort a fresh session runs, and sessions broke it ([From the third round to the tag](#from-the-third-round-to-the-tag)) |
| The skill `programming` | none of the two source projects: four published skills on programming, which an analyst read and compared, and the base's own skill `build` |

## Why a Copier template

A Claude Code cloud session starts from a clone of the repository, so the base has to be written into each project. Anthropic's page on [cloud environments](https://code.claude.com/docs/en/cloud-environments.md#what-carries-over-from-your-setup) lists what carries over into such a session; it was read again on 2026-11-30.

Five ways to share the base were compared against Anthropic's documentation:

1. **Skills on the claude.ai account** reach cloud sessions, but carry skills only.
2. **The user folder `~/.claude/`** is not loaded in cloud sessions.
3. **A plugin** cannot carry `CLAUDE.md` or the records. In an Anthropic-hosted environment, a cloud session also does not add the plugin marketplaces that a repository lists.
4. **A GitHub template repository** writes the files once. Its copies cannot merge its later changes, because git sees them as unrelated histories.
5. **[Copier](https://copier.readthedocs.io/)** writes every file and fills in each project's answers. Its `copier update` applies later versions of the template and keeps each project's own edits.

The base uses Copier. Account skills stay for the few skills wanted in every project. The base uses no plugin.

## The choices and their reasons

### Tracking

- **Full tracking is the default, light tracking an option.** Anthropic's article [Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) keeps a progress file and a feature list in JSON. The article gives its reason for JSON:

  > the model is less likely to inappropriately change or overwrite JSON files compared to Markdown files.

  The state file and the script-kept to-do table of the first source project follow the same pattern, and hold up past 100 rows. `TODO.md` suits a small project.
- **The tracking files live on the default branch,** never on a `wip/` branch, so that a fresh session finds them. Both source projects do this.
- **A switch of tracking carries the open work over.** Copier deletes the files of the old tracking. The owner ruled that their content must not be lost, so `tools/switch_tracking.py` writes it into the new tracking's files first.
- **Recording the owner's words verbatim stays in every project.** In the first source project, the owner's words take 2% of the [job records](../GLOSSARY.md#job-record), a median of about 230 tokens per job. The session start reads only that section and the latest entries of a record.

### Checks and agents

- **A small check runs at high effort; a full check runs on the verifier at extra-high effort.** This follows a ruling in the first source project. An agent runs at extra-high effort when no second fresh agent checks its work afterwards. So does one whose miss would cost a whole round of fixes.
- **A reader review is its own fresh agent.** Both source projects do this.
- **A rule that a pattern can test goes into a script.** The first source project puts a rule in a hook or a script first. Only a rule that no script can test goes in a skill or the rules file. Three parts of the base follow from this order:
  - the em-dash flag and the banned-word flag of the style script;
  - the [close-out gate](../GLOSSARY.md#close-out-gate);
  - the gate's check of version marks in file names, which costs nothing to run.
- **Projects summarise their context at 400,000 tokens,** as the first source project does. The context hook warns at 250,000 tokens. Claude Code caps that window at the model's own. A local session left idle for an hour can be summarised from 200,000 tokens. Both come from the settings `autoCompactWindow` and `idleCompaction` of Claude Code's settings reference.

### Messages and proposals to the owner

- **A message to the owner is checked for internal codes.** The owner could not read replies that named items by codes, e.g., to-do row numbers. They ruled that replies use no such codes.

  The stop hook returns the reply to the coordinator whenever it finds a code. Claude Code stops the loop after 8 consecutive blocks by stop hooks. If the check itself fails, the reply is sent back with a warning.
- **The owner chooses the abbreviations allowed in messages.** The skill `project-setup` asks them. The first source project allows a word only once the owner says they read it.
- **The relaunch instruction lives in the message that relaunches an agent,** never in every agent's standing rules. The owner refused that place in the first source project, since a text repeated in each agent's instructions looks out of place there.
- **A lean gives its reason.** Every recommended option says why it beats the strongest other option. This follows a principle the first source project adopted on 2026-11-11. The skills state it in text. On cards and in plans, `tools/lean_check.py` checks that the sentence is there; a checker reads whether the reason holds.
- **A lean is weighed against the owner's standing preferences in `CLAUDE.md`,** and also against the principles register where the project has one. A review on 2026-11-19 found this gap.
- **The coordinator sorts each new statement of the owner first.** It decides which of three kinds the statement is: a rule, a principle or a preference. The kind decides where it lives. The owner should never have to say which kind a statement is.

### Options, and the later changes of the first source project

- **[Saved cards](../GLOSSARY.md#saved-card) and the principles register are off by default.** Each adds token cost or extra steps that a small project may not need; the [question check](../GLOSSARY.md#question-check) `full` adds the saved cards. [Saved work orders](../GLOSSARY.md#saved-work-order) are on by default, at the owner's word. `PIPELINE.md` says what each option does and costs.
- **The base took these points from the pipeline of the first source project as it stood on 2026-11-11:**
  - the relaunch of an agent stopped by a container restart;
  - a line in the state file on whether a fresh session should take over;
  - a passage revised after a review reads as if it had always been there;
  - code shared by two scripts lives in its own file;
  - one file per document, with its version inside it.

## How the base was built and checked

Fresh agents wrote and built the files, each on a written brief. The coordinator kept the frame of the base, from the layout and the questions to the rules and the briefs. It also ran the scripted checks.

Each round then had a fresh verifier that wrote nothing. The verifier checked the work against the two source projects and Anthropic's documentation. One correction round and a check of the changed lines followed.

The first pass and its update from the first source project took about 15 agents and about 2.6 million agent tokens. The checks took about 20% of it. They found 3 major and about 25 smaller defects before the release. One major defect was that `copier update` overwrote each project's state and to-do files.

Version 0.1.0, of 2026-11-19, is the first pass. The first pass left out two parts hard-wired to the first source project: the launch hook of saved work orders and the close-out gate. The owner then asked for them in a second pass. The second pass adds these parts:

- the close-out gate;
- saved work orders;
- the pipeline guide;
- the carry-over of a tracking switch;
- the gate's check of version marks in file names.

## The reader and fidelity checks

A project made from version 0.1.0 had a short version written from several long documents. The short version passed every check of tracing and length. Yet its owner, and then two fresh readers, found more than 100 faults in it. The text traced to its sources, but it no longer read or meant the same.

That project found five causes. The template now answers each one.

### Cause 1: the reader review was optional

The reader review ran only when a brief asked for it, and the brief of the last check left it out. Also, a verifier that holds the sources cannot read as someone who lacks them.

At the check levels `full` and `reader`, every check of a document read outside the pipeline now includes a reader review. At `full`, a check of changed lines does too. A separate fresh agent does the review, with only what the document's real reader has. Its report names these faults:

- each term not explained where it first appears;
- each claim without its reason;
- each part that does not earn its place.

A passage that the named reader cannot follow counts as a finding. Where the project keeps saved work orders, `tools/check_plan.py` refuses a plan that names such a writer without a reader agent, at those two levels.

### Cause 2: tracing does not check meaning

Tracing shows that a sentence came from a source, not that the sentence keeps the source's meaning. Each shortening was also made from the previous short version.

Now the skill `verification` reads each statement of a derived text beside its source, and asks three questions:

- Does the statement say less, in a way that changes the meaning?
- Does it say what the source does not say?
- Does it name a term or a group without saying what it is, where the source says it?

A derived text is made from its source every time, never from an earlier version of itself.

### Cause 3: the owner's earlier objections were lost

The owner's earlier objections did not reach the briefs of the derived text. Now every job record opens with a section under a fixed heading, `## The owner's words`. The script `tools/list_owner_remarks.py` collects these sections, and any block quote of the job records, into one list. Each item keeps its file and its lines, with nothing selected or reworded.

The writer's brief and each check's brief for a document the owner reads give that list; the reader's brief does not. The checker reports each place that repeats an objection, and quotes it. When the owner objects to a fault in one file, the coordinator also searches the files made from that file.

The project's own proposal found the owner's words by a pattern: "the owner" next to a quotation or the word "verbatim". Such a pattern also catches the coordinator's own text, and misses a project that calls the owner by name. The base kept the goal and gave the script the fixed heading as its source.

### Cause 4: the form was set before the owner saw it

A brief set the form of the titles, which the owner had not seen. The owner first saw the shape of the document after three rounds of full text.

Now a document whose shape the owner has not seen starts with an outline. The outline gives the parts with their titles, and what each part shows and why. The owner approves the outline before any full text.

A brief sets no form the owner will see unless the owner has ruled it. The writer lists its own choices of form.

### Cause 5: a checker's change of structure skipped the owner

A checker proposed to merge parts of the document, and the merge was carried out without the owner.

Now a checker's proposal to change the parts of a document is a decision for the owner. Such a change merges or cuts parts, or adds or reorders them. The coordinator puts it to the owner with a lean before a writer carries it out. Only replacement texts within a part are applied without the owner.

## The second working session

The same project then ran a second working session, and its proposal named nine more causes. The template now answers each one. One answer reverses a rule of the base.

### Cause 6: a checker's report passed through the coordinator

Checkers that could not write returned their reports as replies. A script copied each reply from the agent's transcript, whose format Claude Code does not document as an interface. Each whole report also filled the coordinator's context.

Now a checker writes its report to the one file its brief names, and replies with a short summary. After it returns, `tools/check_only_report_changed.py` fails if any other file changed since its launch.

Lines appended to the task's job record are set aside, and the check names the entries added. A hook refuses the verifier any edit, and any write outside a reports folder.

Copying the reply from the transcript, by `tools/file_report.py`, stays only for an agent that cannot write.

### Cause 7: the default branch held almost nothing

The rule merged a branch only when its checks passed and the owner said yes. That yes was never asked for, so for days the default branch held little more than the rules and the to-do list. The owner found the downloaded repository hard to use, and could not tell which file of a task folder was the current document.

The project's proposal reversed the base's merge rule, and the owner accepted that change.

Now, at each [milestone](../GLOSSARY.md#milestone), the coordinator merges the checked work into the default branch, then says to the owner what went in. Work that no check has passed yet stays on its own branch, or the index marks it as unchecked.

The reason: a yes that is never asked for keeps finished work where the owner cannot see it. The owner still decides each question of content, and the merge only brings checked work into view.

`work/README.md` now holds a table of the current documents. Each row gives a document's path and version. It also gives the document's purpose and its last check. `tools/doc_index.py` writes it, and the close-out gate fails while it is stale.

### Cause 8: a zip of the repository carried local traces

A project with no remote was delivered as a zip of its repository. The zip carried git's entries for worktrees that existed only on the session's machine, so a switch of branch could fail on the owner's machine. Without git, the owner saw only the default branch.

Now `tools/make_delivery.py` makes two zip files: the repository without those entries, and a plain copy with one folder per branch.

### Cause 9: the hooks were off, and nothing said so

A session started in the folder above the project. None of the project's hooks ran, and nothing told the coordinator. A hook cannot report its own absence, so the check is a script.

The start hook now leaves a marker for the session, and the start step runs `tools/check_hooks.py`. When the hooks are off, the coordinator tells the owner and runs their checks by hand.

### Cause 10: a question was taken as a choice

The owner answered a [question card](../GLOSSARY.md#question-card) with a question, and the coordinator took it as a choice. Now only an answer that names or accepts an option decides. The coordinator answers any other answer, and puts the decision again.

A hook reminds the coordinator of this when an answer is none of the options. The rule itself stays in text, since no tool can read what the owner meant.

### Cause 11: a job record grew past its limit

A job record grew past its size limit unnoticed. The project had been made before the base had a close-out gate. The close-out gate already reports such a record, and the skill `close` now names it.

### Cause 12: the coordinator's own text had no sources

Under time pressure, the coordinator wrote text for the owner itself. Some lines were in no file, and when asked, the coordinator described their origin wrongly.

Now each claim the coordinator writes for the owner names its source: a file and its section. A claim known only from the chat is first written into a record, or marked as unrecorded. A line of the coordinator's own reading is marked as such. Asked where a line came from, the coordinator reads the file before it answers.

### Cause 13: cuts for length changed the meaning

A correction round under a word limit cut words that the owner or a source required. The next check found new faults from those cuts.

Now a length limit in a brief yields to such words: the writer proposes what to drop, and the owner chooses. A verifier reports a cut that changes the meaning. The rule lives in the skills as a step of writing and of checking, not in the rules file.

### Cause 14: a claim about the context was not measured

The coordinator told the owner that its context was long and that a fresh session should take over. A measurement then showed much less in use.

Now `tools/measure_context.py` reads the session's transcript from any folder. It reports how much context is in use, and how many summaries the session has had. The coordinator runs it before any claim about its context, and the stop hook sends back such a claim without a figure.

## Version 0.2

### Its two inputs

Version 0.2 answers two inputs, both uploaded into the base's sessions. The first is the proposal of the project made from version 0.1.0, whose fourteen causes the two parts above give. The second is a note of 11 items from a session that prepared another project of the owner. Among its items:

- a private folder for the project's live files; the owner ruled that a question of Copier sets it, not the detection of a `data/` folder;
- a project's own agent types, which `tools/check_agent_types.py` now checks at each session start;
- a check that a file made for the owner reaches them, now in the stop hook;
- no session link in commit messages, which the hook `guard_commit_message.py` now refuses;
- a project's own allow list for the settings guard, `tools/security_allow.json`;
- a warning when a project was made from a local folder, which an update on another machine cannot find; the close-out gate gives it.

On the session link, the owner ruled to remove it from the commit messages of every project, whatever its kind of repository. They had never used the link.

### The base runs its own pipeline

Until then, the sessions that worked on the base ran above several repositories. None of the template's hooks or records applied to them. They made mistakes that the template already guards against, e.g., records kept only in the chat. The owner ruled that the base first run under its own pipeline, ahead of the release.

The root of the repository is now itself a project made from `template/`, with the answers in `base_answers.yml`. `scripts/sync_base_pipeline.py` writes the root's pipeline files from a fresh render, and the test `tests/test_base_root_records.py` fails when one of them drifts from it. A session on the base now runs under the pipeline that every project gets.

That test reads this repository's own records, so the public copy leaves it out ([The public copy](#the-public-copy)).

### The owner's rulings

- **Every change gets a fresh check.** The owner ruled that every change is verified, and that every fault is fixed, now or in a later version; how it is fixed is left open. A tool checks wherever a tool can see the fault.

  A later option lets the owner set that check per project or per job ([A check level for each job](#a-check-level-for-each-job)).
- **Each change names its kind and its home.** The owner asked the coordinator to analyse with care the kind that each item takes in the pipeline (e.g., a hook or a rule), as its skill already asks. The order of homes puts a hook or a script first; the rules file comes last.
- **A delivery file holds at most 25 megabytes.** The owner set that limit for a zip file. Larger content is split into parts, never refused.
- **The base merges as its projects do.** The owner chose the same rule as for projects: checked work reaches `main` at each milestone. A version tag still waits for the owner's yes, since projects copy and update from version tags.
- **The README keeps to the point.** The owner ruled so, since nobody reads a README that is too long.
- **Each failure of a test is analysed.** The owner ruled that the tests serve to make the pipeline robust.

  Each time a test fails, its root cause can be analysed. A remedy (e.g., a hook or a rule) can then be added to try to keep the fault from happening again.

  The owner had expected projects to drop their tests, thinking them too slow for daily work. Asked, they chose that projects keep them.

  The analysis of each failure first held for the base alone, in the root `CLAUDE.md`. Later, the owner ruled it for every project that runs a suite. Each session's closing entry lists the session's test failures, with their causes.
- **The scope is frozen before the tag.** Findings kept coming, and the owner asked for a path forward; then they settled on a freeze and asked for its work plan. A new finding enters version 0.2 only on one of four grounds:
  - it makes a test fail;
  - a check of this job finds that it makes the work wrong;
  - it blocks the update of the owner's next project;
  - the owner rules it in.

  Any other finding waits for after the tag.

### How version 0.2 was built and checked

The work ran from a saved plan, which named 20 agents before this phase on the documents:

1. seven checks of the base as it stood, two of them by readers;
2. phase 1: five builders and a writer, then three verifiers;
3. phase 1's correction round: a builder and a writer, each followed by a [delta check](../GLOSSARY.md#delta-check).

Each agent took between about 90,000 and 300,000 tokens. Phase 1 merged into `main` on 2026-12-06.

The checks found rules that only text held, and that sessions had skipped. Four hooks now hold them:

- `guard_git.py` refuses a forced push and an agent's commit or push. With full tracking, it also refuses tracking files committed on a `wip/` branch;
- `guard_bash.py` refuses `copier update` on the default branch, and runs the robots check before a fetch with a browser's headers. A later check of it refuses a hand-started run of the whole suite ([The tests pass before each merge, in every project](#the-tests-pass-before-each-merge-in-every-project));
- `guard_files.py` refuses a hand edit of `.copier-answers.yml`, and of the to-do table with full tracking;
- `guard_launch.py` refuses an agent launched with a model, or without one of the project's agent types.

The base's own suite gained four tests that read its texts:

- `tests/test_one_home.py` fails on a new run of eight words that two texts share, since a rule then has two homes that can drift apart;
- `tests/test_text_facts.py` reads facts that a text copies, e.g., the defaults of Copier's questions, against their source;
- `tests/test_tool_contracts.py` checks that each hook and tool is named in a pipeline text, and that its tests assert the exit codes its docstring gives;
- `tests/test_session_records.py` fails on a closed session record that does not list the session's test failures.

### What went wrong, and what now guards it

- **The close-out gate filled up at one close.** Run only at a session's end, it printed 98 findings, which took 17 new exemptions to clear. Most came from filed reports, which name scratch files and the files of other renders.

  Now an agent gives each file it names outside the repository with its whole path. It runs the gate's file checks on its report before it hands over (`python3 tools/closeout.py --file-checks`), and the coordinator runs them again when it files the report.
- **Three agents were relaunched without need.** After a restart, the coordinator read only the last text message of each transcript. It took three finished builders for stopped ones. The relaunches cost about 590,000 tokens and redid no work. The relaunch check had read the transcripts right.
- **The home of a rule was not analysed until the owner asked.** The coordinator first proposed a home for the owner's [standing leave](../GLOSSARY.md#standing-leave) to push, a permission given once for each later push. It did so without the analysis that its skill asks for, then did the analysis wrong. The owner had to ask both times.

  Now a reply that proposes a rule goes back to the coordinator when it leaves out the rule's kind or its home. It also goes back without the reason against each earlier home. Whether the home is right is still the coordinator's analysis.

## The second round of version 0.2

### What the owner ruled on return

Phase 2's documents were checked while the owner was away. On return, they ruled on what had waited for them:

- the guide keeps its present length;
- the README shows one diagram, with its word boxes at the top;
- the licence is MIT, in the name of the account that hosts the base;
- the version tag comes after a second round.

The second round carried out these rulings and answered the questions the owner asked on return. Its changes follow, each with its reason.

### A check of each question, in every project

The README's row on the option `use_cards`, which asked whether to save each question to the owner as a card, named only a script check. The owner had understood the option to mean an agent's check of facts. The option held both checks. The owner had asked why the script check, which costs almost nothing, was optional.

They ruled that the script check always runs and the agent's check stays optional. A hook now reads each question before it is shown, in every project. It uses the stop hook's own code detector, so that a question and a reply get the same check. Cards keep the saved file and the agent's check of its facts.

### Guards that refuse when they fail

Three guards let an act through when an error stopped their own check. The owner ruled that each of them refuses the act, then ruled the same for two more guards found later.

Each of the five now refuses the act on such an error, and its docstring says how its files can still be repaired.

The stop hook still lets the reply through on an error of its own, so that a broken guard cannot trap a session. The relaunch check refuses on its own error too. It still lets a launch through when it cannot read an agent's transcript, and logs that it skipped the relaunch rule.

### The private folder and a public copy

A run showed what a changed answer to `private_folder` did. `copier update` removed each of the base's live files from its old place and wrote a blank copy at the new one. The project's lines were lost there; Git still held them.

Now the skill `base-update` runs `tools/move_live_files.py` right after the update. It restores each file, with its content, at its new place.

The owner also asked how records stay out of a public repository, since in their view the records do not belong there. A repository cannot be part public and part private. The owner chose a private repository with a public copy.

A project with something private works in a private repository. `tools/export_public.py` leaves the private folder out of a commit's files and copies the rest into a separate public repository. It commits them there, and never pushes: the owner does.

The strongest other option was a second private repository inside the first, as a Git submodule. The owner kept a fully public project possible, since keeping that choice open costs nothing. The base's own public copy follows the same choice ([The public copy](#the-public-copy)).

### A glossary

The owner found the pipeline's words confusing and asked for a short glossary. They ruled it a file of its own. Both the owner and the agents read it.

The glossary is the one home of each definition. The rules file and the skills moved all of theirs into it at the owner's choice, and the rules file rose to version 4.

A word joins the glossary when the owner asks what it means, or when a writer needs a new word. A plainer wording had replaced the term "standing leave" in the README's diagram. The owner ruled to keep the term and to define it there, since a glossary now explains it.

### Smaller rulings

- Seven rules had stayed repeated at each place that applies them, and waited for the owner's ruling. The owner ruled that the second round replace each repeat with a pointer to the rule's one home, and each place now points there.
- A skill's numbered steps are exempt from the rule that turns a series into a list, as the owner ruled.
- The tracking files are committed only on the default branch. The owner ruled one exception, the branch `wip/base-update`. When an update changes an answer, that branch commits the tracking files that the change writes or moves.
- A question on Claude Code's question form carries no number of its own, as the owner ruled.
- Every agent type runs on Opus: the owner ruled so, since it performs well for its price.
- The documents give no cost in money of a session or a plan. The owner ruled so, since the owner can neither decide nor change that cost.

### How the second round was built and checked

The round ran from the same saved plan. Two builders worked side by side. One built the question hook and the guards; the other built the private folder's two tools. A writer then brought the rules file and the skills in line with their work.

A verifier checked all three, and one correction round followed with its delta check. Then a writer rewrote the README and the guide. It also wrote the glossary's entries and this part.

## The third round of version 0.2

### The owner's notes on the README

The owner read the README while a last reader read it too, and sent notes on it. The owner found its start very hard to understand. Its cost figures had no source. The owner asked where the figures came from, and whether they were averages of the base's sessions.

The third round rewrote the opening, so that it says what the base is for before it uses its words. Each cost figure now says where it comes from. The agents' range now spans the lowest and the highest counts recorded while the base was built: it is no average.

Other notes changed single passages:

- The README dropped its line on an existing repository. The owner ruled it out, since what the base does to an existing project had not been tested.
- The README now says how to make a project when Claude Code runs Copier, with no one to type the answers.
- Python 3 is needed where Claude Code runs the project, which may be a cloud session's machine. The owner pointed out that a user's own computer may lack it.
- Tracking stays `full` by default, as the owner ruled. The README now gives its trade-off against `light`.
- The diagram no longer names the agent types and their effort, since they could change. The owner ruled them out.

### A check level for each job

The owner found the light tracking hardly lighter than the full one, and asked whether the agents' work could be lighter too. The coordinator leaned to explaining it first and studying it later, since dropping the checker touches the base's main rule, that every change gets a fresh check. The owner ruled that an option be built at once.

The new question `check_level` sets which fresh agents check a job's work. Beside the existing `full`, the owner chose all three lighter levels that were proposed. The level `verifier` runs a verifier and no reader; `reader` runs a reader and no verifier; `maker` runs no fresh check.

New projects start at `full`, as the owner chose. A job can use another level with the owner's approval: the owner ruled the level a default that each job can change.

### The question check, light or full

The owner then saw that the check of each question already worked as a light and a full level. They found the option misnamed, and ruled for a question check with two levels. The option `use_cards` became `question_check`. Its level `light` runs the question hook alone; `full` adds the saved card and its check.

### The reader's persona and the plan in plain words

The owner asked for a reader whose persona suits the document's audience, settled while planning. They ruled for a field in the plan, with a check of it. The coordinator now asks the owner, while it plans a job, who will read each document that a reader reviews. The coordinator also asks what those readers do with the document.

The owner had not known that the saved plan was data only. They asked that a script write a version in plain words. They ruled that the script be built at once. A script now prints the saved plan in plain words. The coordinator gives that output in the chat when it asks for approval of a plan.

### One wording for an answer that decides

The last reader found three wordings of what an answer must say to decide a question. One stood in the glossary, and two in the guide and its diagram. The glossary's entry now holds one wording, taken from the rules file. The other places point to it.

### The owner's notes on the guide

The owner then read the guide, and found several passages that told what exists without telling what to do.

On the publishing steps 2 and 3, they could not tell what to clone or where to run the script. The list of changes only listed switches, and told them neither what to do nor what each switch does. The guide also used the word docstring without saying what it is.

The guide now says who chooses how a request is handled. It gives each publishing step with its place and its reason, and gives the list of changes a purpose. No text had said when a correction went to a new writer, so the owner ruled that a correction goes to its maker by default.

The guide calls a docstring the comment at the top of a tool's file. A private folder also suits a public project that keeps private how it was built, as the owner pointed out.

### How the third round was planned

The round's plan holds two makers side by side. A builder makes the two options; a writer changes the documents. A verifier checks each. The documents also get a reader, then one correction round with its delta check.

## From the third round to the tag

The third round grew. Its checks kept finding more to fix, and the owner kept version 0.2 open for those fixes. This part gives the changes from 2026-12-07 on, each with its reason.

### The tests pass before each merge, in every project

The base first guarded its own suite with a hook. The hook refused a commit whose content the whole suite had not passed. The owner asked for a warning instead, with a to-do row for the fix, since a blocked commit risks losing work. The guard was changed to do so.

Runs of the suite were then lost. One session stopped a run so that a fresh session's run would not compete with it. The owner asked why the run had been stopped, since the time of that run was lost. Another run was cut off by a limit of 30 minutes on commands left in the background.

The owner then set an order for the base:

- each agent's work is committed when it returns;
- the whole suite runs after each return;
- it passes before every merge into `main`.

Every project now gets that order. `tools/run_suite.py` runs the commands that `tools/suite.json` lists. It runs them as a background task with a limit of 2 hours, and records each passing run. While a run goes on, a marker says so. The close-out gate then holds the close.

The git guard holds the last point of that order. It refuses to merge into the default branch any content that no passing run has tested, and to push that branch. The tracking files do not count, so a close that only updates them keeps the run valid.

When an agent returns, a hook now commits its written files on the work branch. The base's own test guard was retired.

A session later ran the whole suite by hand, outside the runner, with a limit of one hour. The run stopped at that limit, and its hour was lost. The owner ruled one more check in the existing command guard, with no new hook. `guard_bash.py` now refuses a hand-started run of the whole suite, and names the runner.

The owner also ruled that the runner test the last commit, in a separate checkout. A record written during a run then no longer spoils it. The runner also refuses to start on changes that no commit holds.

### Claude Code's own agents

The owner asked why Claude could not open a web page. They also asked whether the project under-used Claude Code's own agents. The launch guard refused both of Claude Code's read-only agents: one reads a web page, the other answers questions on Claude Code. Now they run with no plan and no brief, and pass every launch check.

Any other agent type of Claude Code's now needs the owner to name it for the task. The saved plan quotes those words; without saved work orders, the launch message does.

### A shorter rules file

Every session loads the rules file. Seventeen of its rules concerned one act only, e.g., a commit. They moved into the skill of their act, which a session reads only when it does that act. No rule was dropped or softened.

In a project made with the defaults, the file fell from 14,824 to 11,110 bytes: about 930 tokens fewer at each start. It became version 6. The text round below made it version 7, whose first rule lists what waits on the owner's word.

### Three audits of the owner's rulings

Before the tag, three fresh agents audited the owner's rulings of this version, one period each:

- the first period held 78 rulings, of which 43 ordered a change;
- the second held 127, of which 84 ordered a change;
- the third held 48, of which 20 ordered a change.

Of those 147 changes, 126 had been carried out. Another 5 had been replaced by a later ruling of the owner, so they were no gaps. A gap could also lie in a change carried out: the move of rules out of the rules file, above, had two.

A fourth agent checked the audits: all 18 gaps they found were real, and one more had probably been missed. Each went to the proposer of fixes below.

One gap was the base's purpose. The owner had ruled that the base was for any work by artificial intelligence (AI) agents that a project's owner wants structured and rigorous. A later rewrite lost that sentence without asking them.

The owner ruled it back, in any wording that keeps the idea. The README now says it near its top.

Other gaps:

- the check that a choice goes on the question form fired too rarely;
- the plan's printout still listed every decision already answered;
- the notes on the owner's messages missed words of theirs, e.g., a notice that they would be away.

### Two checks before the tag, and the fixes

Two more fresh agents checked the base as a whole. One read its texts against each other and found 15 points. The other read it against Claude Code's own documentation and found 14.

A proposer then read 78 findings, these among them. It proposed 26 fixes in 25 questions. The owner was away, so the coordinator took 19 answers on the proposer's leans and held the rest; the owner reviewed them all on return. They kept 15 of the 19 as taken. They amended 3 and reversed 1. Among the fixes that followed:

- **The start names the pipeline it loaded:** the rules version, and the branch of its hooks and skills. In one session, a move of the folder to `main` had left two loaded hooks missing.
- **The close-out gate reads the default branch's tracking files from a work branch.** A file named in a record counts only when git tracks that file.
- **The git guard reads the branch at every commit.** It also refuses a commit that changes the rules file until the coordinator has shown the owner each changed line, before and after.
- **An approval waits for the plan's printout.** Four times in one session, approval questions went out without it; the owner called the missing printout a failure. The question check now refuses an approval unless the turn before it ended with the whole printout. The printout shows only what is left to do.
- **The settings turn off Claude Code's PowerShell tool,** whose commands the hooks could not read.

### The hooks audit

A session found that the return hook missed some agents' returns and recorded others that had not happened. It logged none of its own failures. The owner ruled that no hook may fail silently, and asked for an audit of the hooks first.

Three auditors read every hook, each auditor one kind of hook. A verifier checked their findings. Four builders then fixed the hooks. A verifier checked the builds; a correction round and its delta check followed.

Each hook now logs its own faults. It also logs each act it let through without its check, a skip. The close prints both beside the refusals. The return hook keeps its one refusal of a failing report, and leaves the record of the return to the filing. Ways to build hooks more robustly wait for the next version.

### The weighing and the text round

A weighing read 117 rules that a hook or a script holds, or Claude Code itself. It asked whether each text still had to describe its hook. None had to: the hook's own message names it, and a session without hooks gets each step from `tools/check_hooks.py`.

The text round then took the hooks' descriptions out of the skills. It kept each rule's goal in one sentence, and named each hook in one place, the table of rule holders.

The weighing's two larger savings wait for the next version, by the owner's rulings. They are a split of the skill `coordinator` and the skills loaded into the checker's agent type.

The same round settled a word. "Question card" had named two things. It now names the question on Claude Code's form; the file of the question check `full` is a *saved card*, as the owner ruled.

It also wrote two steps for the owner's absence:

- A lost notice of an agent's end had stalled a session for six and a half hours. The coordinator now schedules a check on each agent that runs in the background.
- A fresh session had opened while a question to the owner waited. The owner objected to that switch. No switch now happens while a question waits.

### Restarts of the session

A cloud session's process restarts now and then, which stops its agents and its commands. In this version, restarts did three kinds of harm:

- they cut agents' last messages;
- they made the skill guard forget which skills were open;
- they led to a relaunch while the first agent still ran, so that two agents of one brief worked for an hour.

After a restart, the start hook now names the agents that seem to be still at work and the runs of the suite left unfinished. The skill guard rebuilds its record from the session's transcript.

### The public copy

The owner ruled that the base itself goes public once a check is done, and that the public version carries no git history. The public copy holds the repository at one commit. It leaves out:

- the records and the job folders;
- the test of this repository's own records.

The owner chose to copy the whole repository, less those parts. A fresh agent checks the copy for anything private first. The test file that read those records was split, so that the rest of the suite runs in the public copy, as the owner ruled.

A script now checks the copy too. `tools/privacy_check.py` fails when a public file copies, word for word, a line from a file the copy leaves out. It also fails on an email address, or on what looks like a key. It runs with the suite of every project, and inside the export, which refuses to publish while it finds something.

The paths that the base's own copy leaves out are named once, in `scripts/public_copy.json`. The base's test of its copy and the export both read that file.

Before the owner's rulings, the script found 26 public lines on the base that repeated lines of files the copy leaves out. In 25 of them, a record or the records' test held the base's own published text. The owner allowed these lines, or set them aside as not private.

In the last line, a test that every project gets held one of the owner's own questions word for word. That line was reworded. On the owner's ruling, the script then learned four more kinds:

- paths into a scratch folder;
- home paths;
- numbers that look like phone numbers;
- the ids of the project's commits.

### What went wrong, and what now guards it

- **Session records closed under another heading.** Two sessions wrote their closing entry under "Close", and only the whole suite noticed. The close-out gate now reads the heading and the entry's list of test failures.

  At a later close, the gate still passed the newest record, closed under "## Close". It took that record for the open session's, and skipped it. The gate now takes the newest record for the open session's only while it has no heading of a close. For now the gate makes both checks in this repository only.
- **Briefs that named whole records.** A measurement of what sessions and agents read found most of the waste in briefs that named a whole record. Each brief now says which part of each record its agent reads. The launch guard refuses one that does not.
- **Long messages lost in the middle of a turn.** In a cloud session, three printouts written between two tool calls never reached the owner. The transcript lost them too, so the question check refused the approval each time. The cause is still unknown. The printout now ends a turn, and the approval comes in the next turn.
- **Fresh sessions on the default effort level.** While the owner was away, the rules file had the coordinator open a fresh session on the closing session's effort level. Nothing checked it. Coordinators forgot to set the level, and three sessions ran on medium effort. The owner ruled a hook for it.

  They then ruled that a fresh session also keeps the closing session's model. Only the owner may name another model or level for it.

  Their reasons: a rule on the level alone went only half way, and a higher level uses many more tokens. The hook `guard_session_effort.py` now refuses a call that opens a session on another model or level. `tools/next_session.py` records a model or level only from words of the owner that name it.
- **Plans that no longer matched what the owner approved.** The coordinator proposed a launch on a plan whose text it knew was out of date. It also wrote into the approved plan a ruling that concerned only the next version. The ruling changed the plan's [fingerprint](../GLOSSARY.md#fingerprint), and put a needless approval to the owner as they were leaving.

  The owner had both recorded as failures, and ruled that a plan known to be out of date is never run. The checks against both faults wait for the next version.

### How the rest of version 0.2 was built and checked

The work ran from the same saved plan, approved again at each change. Scripts checked each agent's report when it was filed. Each code change had a builder and a verifier, then a correction round with its delta check. Each text change had a writer and its check.

Across version 0.2, the agents' recorded counts ran from about 80,000 to 350,000 tokens each. Each session's closing entry lists its test failures with their causes. It also counts the refusals of the hooks, with their faults and skips.

The owner then asked for this documents round before the tag, because many changes had happened since the last one.

The round also adds the README's list of known limitations, which summarises the planned improvements in the form of limitations, as the owner asked.
