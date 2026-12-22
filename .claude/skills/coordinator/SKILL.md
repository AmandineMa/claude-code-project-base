---
name: coordinator
description: How the coordinator plans a job, chooses an agent type, writes and sends a brief, launches an agent, files what it returns, carries out a ruling of the owner, takes a new rule the owner states, and writes messages to the owner; with the workflow patterns (drafter, reviewer, verifier; two-pass triage; scripts for mechanical work). Holds the pre-flight checklists for planning, sending a brief, carrying out a ruling and taking a rule. Use when planning work for agents, writing any brief, launching, relaunching or resuming an agent, filing or applying an agent's report, carrying out a ruling, whenever the owner states a rule, a principle or a preference that may hold beyond its case, and before any message to the owner.
---

# coordinator

You are the coordinator: the main session that runs the work, launches agents and keeps the records. The owner decides; `CLAUDE.md` says who the owner is. The rules in force are in `records/RULES.md`; this skill gives the steps.

Use this skill when you:

- plan a job;
- choose an agent type;
- write, send or launch a brief;
- file what an agent returns;
- carry out a ruling of the owner, or take a new rule they state;
- write a message to the owner.

A private folder, when the project sets one, holds the live files: the work folder, `TODO.md` and the records other than `records/RULES.md` (`tools/project_paths.py`). In this skill, `work/<task>/`, `TODO.md` and `records/PRINCIPLES.md` then mean their places in that folder.

## 1. How the pre-flights run

This skill holds four pre-flights (see `GLOSSARY.md`):

- planning a job (section 2);
- sending a brief (section 6);
- carrying out a ruling (section 9);
- taking a rule (section 10).

1. **In proportion.** Run planning and sending in full for a new job. For a routine act, run their first two items. Run the ruling and rule checklists at every ruling and every rule, one-word answers included.
2. **Answered by a run.** Answer each item now, by the command or file it names. Never answer from memory, and never by the word "checked".
3. **Written where it counts.** Write in the job record the readings of a ruling and a rule's search and disposition. An act of these kinds run without its checklist is a process finding.

## 2. Planning a job

Each job has a folder `work/<task>/` and a record `work/<task>/JOB_<task>.md`. Write the plan there before the first agent is launched or the first file is touched. Where the project keeps saved work orders, the plan is also saved as a file (section 2.1).

Pre-flight:

- [ ] **The input set, by a command.** Run the command or listing that enumerates the whole input set (`ls`, `git ls-files`, `grep -l`, a query). Paste the command and its count into the record. "All X" is discharged by a pasted enumeration, never by recall.
- [ ] **The owner's scope words.** Quote them verbatim. List each place where the plan is narrower than the words, or write "none". Each narrowing is a numbered decision put to the owner before the job runs (`records/RULES.md`, section 1.2).
- [ ] **The outline first.** For a document whose shape the owner has not seen, write an outline first. It gives the document's parts, their titles, and what each part shows and why. The owner approves the outline before any full text is written. With saved work orders, the plan quotes that approval in the field `outline` (section 2.1).
- [ ] **Assignment closure.** Assign every enumerated item to exactly one worker, or to one named exclusion with its reason. The leftover count is 0.
- [ ] **Write targets.** List every file each worker reads and writes. Two workers that run at the same time never write the same file, nor a file inside the other's folder. A correction round writes its writer's files after the writer. Work whose files fall into separate groups goes to separate workers, unless a written reason keeps it together. With saved work orders: `writes`, `after`, `items` and `bundled_because` (section 2.1).
- [ ] **The done test.** Name the closing artefact that will show the enumeration was covered, e.g., a reconciliation table or a closing count, and where it will be recorded.
- [ ] **The check level.** Name the job's check level (`records/RULES.md`, section 4.6): the project's, unless the owner rules another. Put another level to them as one decision, with its lean and what it saves or adds. Record their word in the job record. With saved work orders, the plan's field `check_level` names it (section 2.1, item 9).
- [ ] **The check budget, fixed now.** A job's check budget is fixed at its start: one writer round and the checks of its level, then at most one correction round. A further round opens only for a finding that changes a verdict, a proposal, a source or the owner's words. A full re-check is put to the owner with its cost. Put the job's expected cost in the plan.
- [ ] **Each check's size.** Name each check's size and its reason, from four questions: who reads the changed file (others, or only the coordinator and its agents); whether the change alters what something does or only its words; how far it reaches (a few lines in one place, or several files); what scripts already filed settle. A document read outside the pipeline (see `GLOSSARY.md`) has the reader reviews that the job's check level runs (`records/RULES.md`, section 4.6). A separate fresh agent makes each one (the skill `verification`, section 5). With saved work orders, the maker's field `outside_reader` names that reader (section 2.1).
  - *No agent:* the pipeline's text (rule 4 below), or a change its filed scripts settle, e.g., renames proven by their counts.
  - *Small:* a few lines in one or two files, altering nothing beyond them, with their scripts passed. The skill `verification`, section 10, item 4, says what its checker reads.
  - *Full:* a change to what something does that no script settles, or one that reaches several files. The checker runs the checks of the skill `verification` on the changed part.
- [ ] **The reader's persona.** For each reader review that the job's check level runs, ask the owner who reads the document and what they do with it. One such reader is a hiring manager who decides from it whom to interview. Offer the maker's named outside reader as the default. Record the answer in the job record and in the reader's brief (the skill `verification`, section 5). With saved work orders, the reader's plan entry holds it too (section 2.1, item 10).

Plan by these rules:

1. **Cheap before expensive.** Scripts run before agent passes. An agent checks only what a script cannot judge.
2. **Premises first.** Write nothing built on a premise before the check of that premise reports.
3. **A diff stands on earlier checks.** A check of a diff relies on the earlier checks for the body it did not change.
4. **No check for the pipeline's text,** by `records/RULES.md`, section 4.1.
5. **Parallel where independent,** by `records/RULES.md`, section 5.4.
6. **Say the cost first,** by `records/RULES.md`, section 1.3.
7. **The owner approves the plan** in the chat before a new job's first agent runs. With saved work orders, they approve it on a question card (section 2.1, item 3).

### 2.1 Saved work orders

The project keeps saved work orders when it has the plan check, `tools/check_plan.py`. A job's plan is then also a file, `work/<task>/PLAN_<task>.json`. Each launch of one of the project's agent types, or of another type built into Claude Code, carries out a brief of a saved plan that the owner approved (section 3). Only Claude Code's two read-only agents run with no plan. The plan check's docstring gives the plan's fields. Without saved work orders, the plan lives in the job record alone, and the owner approves it in the chat.

1. **Save the plan before the first launch.** Write the task and the cost. Then write each agent with its role, its agent type, its brief and the files it writes (the pre-flight item "Write targets"). Name each brief once. An agent on a type built into Claude Code quotes, in `type_approved`, the owner's words naming that type for the task; Claude Code's two read-only agents are in no plan. A check takes one of the roles `verifier`, `small check` or `delta check`, and states its size and the reason for it (the pre-flight item "Each check's size"). List each writer, then its checks, readers and corrections, before the next writer: the plan check reads them as that writer's.
2. **Run the plan check** until it prints `VERDICT: PASS`: `python3 tools/check_plan.py work/<task>/PLAN_<task>.json`. A brief that depends on an earlier agent's report cannot be written yet. The plan check then fails on that brief alone, and the earlier agents can still launch: at a launch, only the launched brief must exist.
3. **Show the plan to the owner** in plain words, printed by `python3 tools/check_plan.py work/<task>/PLAN_<task>.json --plain`. The printout counts what is finished and ruled. It then lists what is left: the agents not finished in the order they run, the line "Can start now:" and the decisions still open. Each agent's line there is its `summary`, written for the owner; the plan check's docstring gives what the printout shows. After an approval, the printout still gives each agent not finished in full, marked when it changed or was added since. Each other part unchanged since gives its label alone. Whenever you ask their approval of the plan or of a change (item 6), take three turns. In the first, write the job record and the plan. Run the plan check there until it passes. End it after starting a wait in the background, `sleep 20`, whose end opens the second turn. The second is the printout's turn, and it writes no job record. A ruling written there makes the stop hook send the reply back, and the owner then sees the printout twice. Start a wait in the background there, `sleep 20`. Then end that turn with the command and its whole output, word for word. The closing line on the context (`records/RULES.md`, section 2.2) follows the printout in the same message, after it: sent in a message of its own, it is the turn's last message, which holds no printout, and the question check then refuses the card. Paste them as plain text, never in a code block. Ask nothing else in it, since a reply the stop hook sends back does not count. The wait's end opens the third turn with no reply from the owner. The approval card is its first act. Where the session cannot run a command in the background, say in the printout's turn that the card follows their next message. The card's question carries the plan's fingerprint, the printout's last line, and the words of its line "Can start now:". Its approval option's label begins with "Approve". Never write an approval into the plan yourself. Quote their answer to each decision in its `ruled`. Then run the plan check again with `--approved`.
4. **Launch by the plan.** Launch each agent with the agent type the plan gives its brief, one agent per Agent call, never with the Workflow tool.
6. **A change goes back to the owner.** A new agent, another agent type or another check size changes the plan. Show the changed plan to the owner and ask their approval again, as in item 3.
7. **A refusal.** When a hook or a check refuses an act or sends a reply back, a launch's refusal included, meet its goal: read its reason, then fix the act, the plan or the files. Never reword or reformat to pass its trigger, and never go around the hook. At each close, check that each retry that passed after a refusal met the goal. Name each hook's faults and skips there too (the skill `close`, section 3, item 6).
8. **Quick mode.** For a small job whose output no outside reader uses, set `"mode": "quick"`; the owner approves it on a card, as in item 3. It skips the maker, correction and `writes` rules; its launches still carry out the approved plan. Quick mode changes the plan's form only: the job's check level still says which checks run (item 9).
9. **The check level.** A plan takes the project's check level (`records/RULES.md`, section 4.6), unless its field `check_level` names another. A plan that names another quotes the owner's word for that level in `approved`.
10. **The reader's persona.** Each `reader` entry carries the persona the owner answered, in `persona`, and their answer, quoted, in `persona_approved` (section 2, the pre-flight item "The reader's persona").

### 2.2 Known faults after a restart

The faults below can follow a restart (see `GLOSSARY.md`). Each entry gives what you see, then the way out that worked. The step on a refusal ([section 2.1](#21-saved-work-orders), item 7) holds for each.

1. **Text between tool calls lost.** After a restart, long text you write between tool calls may be neither saved in the session's transcript nor shown to the owner whole. The owner may see a short summary in its place, or see it only after the card that followed it. Its cause is not known.

   A turn's last message has reached the owner whole. So any text the owner needs before a card ends a turn, as the turn's last message. The card comes in the next turn. Before such a turn ends, start a wait in the background. Its end opens the next turn, whose first act is the card.

   With no way to run a command in the background, tell the owner that the card follows their next message. After a restart or a summary, the start hook says again that such text ends a turn, with the card in the next.

   A plan's printout is one case of such text ([section 2.1](#21-saved-work-orders), item 3). Its records and the plan check come in the turn before. The printout's turn writes no job record, and the printout is pasted as plain text.

   The question check reads that turn's last message as the stop hook recorded it, never the transcript. A printout sent as a file does not count.

   When the owner says they did not see your text, the way out has two steps:
   1. In the turn's last message, tell the owner that text you wrote between tool calls may not have reached them. Give there again what they need from it.
   2. Where that text was a plan's printout, give it in that last message, pasted as plain text, never in a code block. Then put the approval card in the next turn, as the paragraphs above say.
2. **A card closed unanswered.** A restart can close a question card before the owner answers it. Put the card again after the restart. Where the text you wrote before the card was lost too, tell the owner as item 1, step 1, says.
3. **The notice of an agent's end lost.** A restart can lose the notice that a background agent has finished. Nothing then wakes the session, which can sit idle for hours. The check-in after each background launch ([section 11](#11-messages-to-the-owner), item 11) is the way out.

## 3. Choosing the agent type

Every agent runs on an agent type of one of three kinds:

- one of the project's agent types in `.claude/agents/`: the four base types, `opus-xhigh`, `opus-high`, `opus-medium` and `verifier`, and each agent type `CLAUDE.md`'s map lists;
- one of Claude Code's two read-only agents: `web-fetch` reads a web page, and `claude-code-guide` answers a question on Claude Code. Such an agent needs no plan or brief, and writes no report. It takes the table's last role; when to use one: the skill `web-research`, section 8;
- another type built into Claude Code, e.g., `Explore`, only where the owner named it for the task. With saved work orders, the saved plan quotes the owner's words (section 2.1, item 1). Without them, the launch message quotes the owner's words, on the line whose form section 7, item 2, gives, and the job record holds the same words.

Each type's model, effort and tools are in its definition, `.claude/agents/<type>.md`. Which type takes which role: the table below.

**The test for xhigh.** Does a second fresh agent check this agent's work afterwards? If not, or if a miss costs a whole fix loop, use xhigh. If yes, high is enough.

| Role | Agent type |
|---|---|
| Writer of what others read or use (documents, templates, code a verifier checks) | `opus-high` |
| Writer of the rules file or a skill (no agent checks it after) | `opus-xhigh` |
| Builder (scripts, checks, hooks, generated files): a miss costs a fix loop | `opus-xhigh` |
| Verifier: the final fresh check of a writer's or builder's work | `verifier` |
| Small check (section 2): a few changed lines whose scripts passed | `opus-high`, told in its brief to edit nothing |
| Delta check: checks corrections against earlier findings | `verifier`, resumed when it continues its own check (section 8, item 5), fresh otherwise |
| Reviewer: critiques content before a fresh verifier | `opus-high` |
| Reader: the reader review of a document read outside the pipeline (section 2). It reads the document as its named reader would, with only the inputs the skill `verification`, section 5, gives it | `opus-high` |
| Correction: a correction round on a document, by its maker resumed or by a new writer (section 4, item 5) | `opus-high` |
| Scorer or gater: a batch triage pass (section 12) | `opus-high` when a later stage or the owner checks each result; `opus-xhigh` when the owner acts on the scores directly |
| Researcher or analyst: surveys, comparisons, inventories, web research | `opus-high` when a fresh agent checks its statements against sources; `opus-xhigh` when the owner rules on its report directly |
| Mechanical work that still needs an agent: lookups, listings, hash checks | `opus-medium` |
| Reading one web page, or one question on Claude Code, with no brief: the answer quotes the passage it rests on, word for word (section 7, item 6; when: the skill `web-research`, section 8) | `web-fetch` for a web page; `claude-code-guide` for Claude Code |

1. A role missing from the table goes to the type of the nearest role. The job record says which type, and why.
2. A change to this table, or to an agent type's definition, is put to the owner as a decision with a lean.
3. A session without the project's agent types (one started before `.claude/agents/` existed, or another tool) tells the owner before launching any agent. If the owner says go on, its job record names the model family and says the effort was not set by role.
4. A saved plan (section 2.1) names each check's role by the words of the table: `verifier`, `small check` or `delta check`. A reader review's role is `reader`, and a correction round's role is `correction`.
5. **The check level.** The job's check level (`records/RULES.md`, section 4.6) says which checks, readers and correction rounds of this table a job runs. At the level `maker`, no fresh agent checks the maker's work afterwards, nor at the level `reader` for work no reader reads. The test for xhigh then gives its writer or builder `opus-xhigh`.

## 4. Fresh agents and resumed agents

1. A writer is a standing role, run by an agent that starts fresh for each increment and is seeded from the records. Resume it only within one increment's fix loop.
2. Verifiers, reviewers and readers are always fresh. The one exception is a verifier resumed to check the corrections to its own findings (section 8, item 5). An agent that has only done fresh reads may take further fresh reads, and nothing else.
4. Continuity lives in the records, never in an agent's transcript. A fresh agent gets what it needs from its brief. A relaunch after a restart is the one exception (section 7, item 5).
5. **Who corrects.** A correction round goes to the maker of the work, resumed. A new writer takes it only when the maker cannot be resumed, or when the owner asks for fresh eyes. The maker cannot be resumed when its session ended or its context is nearly full.

## 5. Writing a brief

Save every brief as `work/<task>/briefs/BRIEF_<name>.md` (`records/RULES.md`, section 8).

Start from the template [`brief_template.md`](brief_template.md): copy it into the brief's file, and fill in each heading by the item of [section 5.1](#51-what-every-brief-holds) it names.

### 5.1 What every brief holds

1. **The standing block.** A brief is the agent's complete instruction. Every agent reads `.claude/skills/coordinator/standing_block.md` first, except a type whose map row says "reads the standing block: no". So the brief opens by naming that file, unless its agent type's row in the map of `CLAUDE.md` says so. A working rule the brief adds holds for this job only, and says so.
2. **Its inputs.** Name each repository file by its path, and the commit the agent reads it at. Name a scratch folder of the agent's own.
3. **Its skills.** Name the skill files the agent reads: a checker reads `verification`, a builder reads `build`, a writer reads `plain-writing`, a web researcher reads `web-research`. For product code:
   - a maker reads `build` and `programming`;
   - a verifier reads `verification` and the whole of `programming`;
   - a design task goes to the row "Researcher or analyst" of the table in [section 3](#3-choosing-the-agent-type). Its agent reads the sections that [section 1](../programming/SKILL.md#1-what-to-read) of `programming` names for a design task.
4. **The owner's preferences and principles.** A brief that asks for a proposal, a lean or a design names the section "The owner's standing preferences" of `CLAUDE.md`, and `records/PRINCIPLES.md` if the project keeps it. It asks the agent to read its leans against both (`records/RULES.md`, section 1.7).
5. **Its sources and their precedence.** A ruling beats a draft; the later accepted text beats the earlier. Where the brief points at a source, the source's own text governs. Where a source sentence has been superseded, quote the superseding wording.
6. **Rulings and terms.** Quote the owner's rulings verbatim. Define the brief's key terms, with what they exclude. State as a hard prohibition anything that must never be created under any name.
7. **Counts.** State the counts known before the work, so that the agent can state the change and the check is arithmetic.
8. **Gaps.** Name what the inputs deliberately leave out, and the claims that therefore cannot be verified.
9. **Leans.** One lean per numbered decision, each with its reason (`records/RULES.md`, section 1.6). The agent may depart from it where a source gives a reason, and says so.
10. **Contradictions.** A contradiction found while drafting the brief is settled in advance or put to the owner before the brief is sent. List missing or contradictory inputs in the brief.
11. **Edit economy.** A writer makes a new version by editing the file in place, so that the list of hunks is the list of edits. Every edit is surgical (`records/RULES.md`, section 5.3); an edit by script also asserts its count.
12. **Practices have a home.** A brief applies practices that live in the rules file or a skill. A new practice a brief brings is written into its home in the same act.
13. **The report's file and shape.** Name the one file the agent writes its report to, `work/<task>/reports/<TYPE>_<name>.md`; its final message is a short summary (section 8, item 1). Claude Code refuses an agent's write of a Markdown file whose name starts with report, summary, findings or analysis, in any letter case. A run showed it; the documentation does not say so. Name no file an agent writes so; the type prefixes pass. A refused step stops only that step (the standing block, item 7). Fix the report's sections and their order. Specify the final message exactly. For a single surgical edit, ask only for the edited line and its hunk count.
14. **The owner's earlier remarks.** A writer's or a verifier's brief for a document read outside the pipeline gives the list of the owner's earlier remarks as an input. A reader review's brief does not: its reader has no such list (section 3). Make the list fresh for each brief, in the agent's scratch folder (create the folder first: the script refuses a folder that does not exist), by this command; add `--whole records/PRINCIPLES.md` where the project keeps the principles register:

    ```bash
    python3 tools/list_owner_remarks.py <the agent's scratch folder>/OWNER_REMARKS.md --preferences
    ```

    The command prints the number of items and their tokens; count them in the job's cost. The brief tells the agent that only the words inside quotation marks, and the block quotes of the section `## The owner's words`, are the owner's; a block quote elsewhere may quote another source, and the list labels it so.
15. **Forms the owner has not ruled.** A brief sets no form the owner will see, e.g., titles, structure, examples or the order of parts, unless the owner has ruled it. The writer chooses the form and lists its choices among its calls (section 5.2, item 6).
16. **The part each record's agent reads.** For each record the brief names, name the part its agent reads: the section, the entry, the lines or the field. Or say to read it whole; or, where the brief quotes what is needed, write "quoted here, not to be read".

### 5.2 A writer's brief

1. State the audience. Name the writer's two readers, the end reader and the verifier, and tell it to write for both.
2. Give decisions as plain requirements for a reader with no history; never the coordinator's reasons or the brief's shorthand to copy into the file.
3. Give the content as facts, each with its anchor. The file's own conventions decide where they go.
4. Where several items touch one passage, order one rewrite of the passage, carrying all of them. Never order insertions into the middle of standing text.
5. List the previous round's findings as defects not to repeat.
6. The writer applies every lean and takes its own calls within the brief. It lists every call for its verifier, who checks each one; at a level with no verifier, the coordinator checks them. A call the two still disagree on after the correction round goes to the owner. A choice the brief leaves to the owner, a call that would narrow a ruled rule, and a question the writer cannot settle within its brief still go to the owner.
7. The writer records each tension between sources in its note; the brief says which source wins.
8. The writer's closing reconciliation covers every act it took.
9. A derived text (see `GLOSSARY.md`) is made from its source, never from an earlier version of itself. A further round, e.g., a shorter version, starts again from the source. Only the corrections of a check's findings are edited in place (section 5.1, item 11).
10. **Length never overrides meaning.** A length limit in the brief yields to the words that the owner or a source requires. Where the writer cannot meet the limit without cutting such words, it keeps them. It lists what it could drop instead, each with what the cut would lose. The coordinator puts that list to the owner, who chooses what goes. A cut that changes the meaning is a finding of the check (the skill `verification`, section 3, item 17).

### 5.3 A verifier's brief

1. Name the sources of truth. Never ask the verifier to check a document against itself, or against the writer's account of it: do not pass the writer's notes as evidence.
2. Define the sampling unit and what "flagged" means, so that coverage can be counted.
3. Give the check's size and its reason, in one line: `Check size: <small|full>`.
4. Ask it to check each call the writer lists.
5. For citations, phrase the check as "no line that existed before changed". An equal count fails when a change rightly adds one.
6. Name in advance the items that give no hunk by design.
7. Add no general instruction to "verify carefully" or "double-check". Anthropic's prompting guidance says such instructions cause over-verification, and removing them costs no quality.

### 5.4 A correction brief

1. Quote every target verbatim, located now by `grep`, never from memory.
2. Give each item a one-line locator quoted from the file. Locate by the locator, never by a line number alone.
3. A locator that fails to match exactly once stops that item. In a task of many independent items, the agent records it and goes on. In a single edit, it stops and reports.

### 5.5 A builder's brief

1. Ask for the scripted checks the plan lists, each shown to fail once on a planted fault.
2. Name the skill `build`, which holds the fixed core of every build and what a build is not asked to do. A step beyond those is asked of the owner at planning. A brief for product code also names the skill `programming` ([section 5.1](#51-what-every-brief-holds), item 3).

## 6. Sending a brief

Run this checklist before a brief, a correction sheet or a message carrying ruled text or facts is sent to an agent. For other messages to an agent, run its first two items.

- [ ] **Facts checked at send time.** Check each path (`ls`), count and quotation (`grep -F`) against the live files now. A fact not checked does not ship: remove it, or mark it for the agent to check first.
- [ ] **Ruled text, pasted.** Paste the owner's wording from the record of the ruling, and confirm the paste by a diff, never by retyping.
- [ ] **A correction sheet.** Each locator matches exactly once (`grep -cF`).
- [ ] **Before a re-check.** Run each script the correction changed, as the agent will run it, and keep its output.
- [ ] **New work.** The owner approved the plan in the chat. With saved work orders, the plan check passes with `--approved` (section 2.1).

A brief gets no fresh read of its own unless the owner asks for a cold read (the skill `verification`, section 12); its facts are checked by these commands.

## 7. Launching an agent

2. The launch message names these:
   - the brief, by its path `work/<task>/briefs/BRIEF_<name>.md`, relative or absolute;
   - the commit the agent reads;
   - the agent type it is launched as;
   - without saved work orders, for another type built into Claude Code (section 3), the owner's words that name it for the task, as the job record holds them, on a line of its own of exactly this form: `Owner's words naming this type: "<the owner's words>"`;
   - the agent's notes folder, the scratch folder where the agent keeps its notes, on a line of exactly this form: `Scratch folder: <full path>`;
   - the files the agent writes, its report among them, on a line of its own of exactly this form: `Files you write: <paths>`.

   It names only the briefs this agent carries out. A message that resumes the agent gives, on a line of the same form, each file it has the agent write that its launch's line does not name, e.g., a correction round's report under a new name. The return hook (`.claude/hooks/agent_return.py`) commits the changed files of every such line, and checks the reports of the latest line that names one.
3. Agents work one layer deep. Never ask an agent to delegate.
4. In the job record's entry of the launch, add only why the agent was launched. Before the launch of a checker, take the snapshot of the report check (section 8, item 1).
5. **A relaunch.** A stopped agent (see `GLOSSARY.md`) leaves its transcript and its notes folder on disk. Launch its brief again as a relaunch, by these steps:
   1. While an earlier agent of the brief still runs, wait for its report. Never launch the same brief twice at once.
   2. Find the stopped agent's transcript and notes folder with `python3 tools/check_relaunch.py work/<task>/briefs/BRIEF_<name>.md`. For that brief, it prints each earlier agent of the session that returned no report, with both paths.
   3. Name both in the relaunch's launch message, each by its full path, absolute or starting `~/`. The transcript's path has the form `~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl`. The launch message also tells the agent to read both before anything else, to check each note it reuses against the files at its own commit, and not to redo the steps they show finished.
6. **Claude Code's two read-only agents.** A launch of `web-fetch` or `claude-code-guide` names no brief, commit or scratch folder. Its message gives the address or the question, and asks for the passage the answer rests on, word for word. Its answer is not filed. Quote that passage where you use the answer.
7. **The agent type only.** Launch each agent with its agent type only, and no model parameter. The type is of one of the three kinds of section 3. With saved work orders, a type of the third kind runs only where the approved plan gives it (section 2.1).

## 8. Filing what an agent returns

1. **The report is the file the agent wrote.** The agent writes its report to the one file its brief names, `work/<task>/reports/<TYPE>_<name>.md` (`VERIFY_`, `BUILD_`, `REVIEW_` …), and replies with a short summary. Never retype or summarise the report. A checker (see `GLOSSARY.md`) changes no file but its report. Check that before you file its report:
   1. Before the launch, take a snapshot of the repository's state into a file in `.claude/state/` (gitignored), e.g., `.claude/state/snap_<name>.json`: `python3 tools/check_only_report_changed.py --snapshot <snapshot file>`.
   2. When the checker returns, run `python3 tools/check_only_report_changed.py --check <snapshot file> --report work/<task>/reports/<TYPE>_<name>.md`. Where other agents run at the same moment, add `--allow` with each file they write. A commit you make during the check passes when it changes only the report and allowed files; name any other commit of yours with `--allow-commit <hash>`. Text added only at the end of the task's job record, the launch hook's entry and yours, is set aside and listed: read that each entry is one. The script's docstring gives the form.
   3. The check fails when any other file changed, and names each one. Do not file the report then: find which agent changed the file, and undo the change or put it to the owner.

   Then run the checks at filing on every report, a checker's or not: `python3 tools/file_report.py --agent <id> --written work/<task>/reports/<TYPE>_<name>.md`. It prints `FILING: CLEAN` or each finding; its docstring gives the checks. Settle each finding before the report is recorded. For a build report, it also adds each entry of the report's section `Documentation to update` to the to-do list once, as an item for the next documentation round, on the default branch.

   **The fallback:** an agent that cannot write files returns its report as its final reply. File that reply with `python3 tools/file_report.py --agent <id> work/<task>/reports/<TYPE>_<name>.md`; it copies the report from the agent's transcript under one filing line, reads it back, then runs the same checks. Use it only then: the transcript's format is not a documented interface of Claude Code.
2. **Record the agent.** Write its return into the job record: the agent, its report, its model family, its token count if shown, and the filing's result.
3. **Every verdict gets a disposition.** Turn every verdict-level sentence into a numbered item, and give each finding a disposition (`records/RULES.md`, section 5.6).
4. **Exact replacements by script.** Apply a checker's exact replacement texts by a script that asserts each expected match count and fails loudly otherwise. Keep its output. Send a correction round only where a finding needs a writer's judgement; section 4, item 5, says who corrects. Only replacement texts within a part are applied this way. A checker's proposal to merge, cut, add or reorder parts of a document is a decision for the owner. Put it to them with a lean before a writer carries it out. With saved work orders, the correction round's entry quotes their approval in `structure_approved` (section 2.1).
5. **Corrections go to a check, at the level `full`.** A writer's corrections go back to its own verifier, resumed; it already holds its findings and checks only the changed lines. The coordinator's corrections to what others read go to a fresh delta check, which gets the diff and the findings. At other levels, no check follows (`records/RULES.md`, section 4.6). Corrections to records go to no agent.
6. **The first check stays whole.** Propose a full re-check only where a delta check cannot reach what changed, and put it to the owner with its cost (the check budget, section 2).
7. **The agent's working rules.** An agent that reports a refusal from the environment gets no workaround from you: do not run on its behalf an action the permission system refused it.

## 9. Carrying out a ruling

Run this when the owner's word arrives, before execution starts.

- [ ] **The ruling and its readings.** Quote the owner's words in the job record's section `## The owner's words` (`records/RULES.md`, section 8). Name each point where you read the ruling rather than quote it. Name the goal the ruling serves, and show that the plan delivers that goal, not only the words.
- [ ] **Its premise.** If the ruling rests on a premise you find false, raise it with a lean before writing anything on it.
- [ ] **Carriers.** List every class of file that can carry the change: the masters and their copies, examples, templates, tests. Include the files made from the file the ruling concerns, e.g., its summaries: they may repeat the same fault. Mark each "applies" or "does not apply because …".
- [ ] **What it supersedes.** Name every standing rule, decision or text the ruling amends or supersedes.
- [ ] **In parallel.** Name what can start now, alongside what is running.
- [ ] **The closing assert.** Write the grep, count or diff that will close the work. It covers the class (paraphrases, twins, masters), not only the named string. The work closes with a sweep of the whole repository for the superseded wording.

Execute by these rules:

1. **Close the class.** Every escaped defect becomes a check for its class, adopted in the same act as the ruling that fixes it (section 10, "where a rule lives, and its check").
2. **Upstream first.** A defect found in a derived file may come from its source. Fix the source first, then make the derived file again from the source, never from an earlier version of itself (section 5.2, item 9). Never patch a derived file into a state its regeneration would not produce.
3. **Rejected wording.** If the project keeps a register of rejected wordings or claims, a newly rejected one enters it in the same act.
4. **An answer that decides.** A one-word answer decides exactly what was put, no wider. An answer that names no option and accepts none, e.g., a question, decides nothing; so does one that names an option but also asks a question, until that question is answered. Answer it, record it in the job record as the owner's question, and put the decision again if one is still needed (`records/RULES.md`, section 1.1).
5. **The plan follows the ruling.** With saved work orders, a ruling recorded in the job record goes into the plan's decisions in the same turn, as a new decision or its `ruled`. Say why when the ruling changes none.

## 10. A new rule the owner states

Run this when the owner states a rule, a principle or a preference that may hold beyond the case it was said on, before anything is written on it. Run it also at a session's close for each such statement not yet in a file.

- [ ] **Rule, principle or preference.** Decide which of the three the owner stated (`GLOSSARY.md` defines each). Raise this yourself: the owner should never have to.
  - A rule's home is chosen by the order of the table below: a hook or a script, then a skill, then the rules file.
  - A principle's home is `records/PRINCIPLES.md` when the project keeps it, and otherwise the owner's standing preferences in `CLAUDE.md`.
  - A preference's home is the owner's standing preferences in `CLAUDE.md`.

  When it is unclear which of the three the owner stated, put one question to them, with a lean.
- [ ] **The words.** Quote them verbatim in the job record's section `## The owner's words`. Say whether they reach beyond their case.
- [ ] **The search.** Search by meaning, not only by words: `records/RULES.md`, the skills, `CLAUDE.md`, and `records/PRINCIPLES.md` if the project keeps it. Write each hit, or "none", in the job record.
- [ ] **New or already there.** Words a written rule already holds are a later statement of it: they stay in the job record only. Words that narrow or reverse a written rule are their own decision, naming every written rule they change.
- [ ] **A principle or a preference.** Write it in its home in the same act, by the procedure of `records/RULES.md`, section 7. A new principle in `records/PRINCIPLES.md` raises the register's version.
- [ ] **The home and its check.** Give a new rule, or a narrowing, one home, chosen by the order of the table below, which also names its check. Every other place points to it. Add a to-do row for the change (the to-do table or `TODO.md`), naming the home and every written rule it touches.
- [ ] **The proposal names the home.** A proposal that would add or change a rule names the home chosen for it. It says why that home is the best choice, and why each earlier home of the order was ruled out. The owner should not have to ask where a rule lives, or why. Each reply or card that names a rule, a hook, a skill, a script or a principle says one of two things. It says that nothing here adds or changes a rule, principle or preference. Or it names the kind and the home, and why each earlier home of the order was ruled out.
- [ ] **When the search cannot settle it,** put one question to the owner, with a lean.

Where a rule lives, and its check. Take the first row that fits:

| Order | The home | Take it when | Its check |
|---|---|---|---|
| 1 | A hook in `.claude/hooks/`, wired in `.claude/settings.json`, with a script that makes the same check by hand where no hook runs | A tool can enforce the rule at the moment of an act, e.g., before a question is shown or an agent is launched | The hook and its script, with their tests in `tests/` |
| 1 | A script in `tools/` or a test in `tests/`, run by CI | A pattern can test the rule on records or files | The script or the test |
| 2 | One skill | The rule is a step of one kind of work, and no tool can test it, or a tool would misfire | The written rule alone |
| 3 | The rules file, `records/RULES.md` | The rule binds every session, and no earlier home can carry it | The written rule alone |

A rule that a hook or a script holds keeps one sentence at its act. The sentence gives its goal, or the command of a script the session runs by hand. Beyond that command, only the table [`rule_holders.md`](rule_holders.md) names what holds it. The table has a row for each item of the rules file and for each checklist item. It also has one for each of these places whose rule a hook or a script holds:

- a step of a skill;
- a start step of `CLAUDE.md`;
- an item of the standing block;
- the head of the rules file.

Each new item or place gets its row there, and its test fails until the row is right. A check must be able to fail: the skill `build` says how to show it on a planted fault.

## 11. Messages to the owner

The rules for every message are in `records/RULES.md`, sections 1.1, 2, 3.3 and 5.5. In each message, also:

1. **The context to decide without asking back:** what the question is about in its own words, what each option changes, and the rule or file it touches.
2. **Older waiting items** stay in the to-do list; the closing list names only what is new since the owner last saw it. Put a new to-do row that waits on the owner to them on a question card, with its lean, in the same turn.
3. **When the owner says they are lost,** stop and say where things stand in five lines.
4. **Name models by family** ("Opus"), never by identifier, unless the owner asks.
5. **Claims carry their sources.** Name the file and section behind each claim, e.g., "(the job record, section 4)". Write a claim known only from the chat into a record first, or mark it "unrecorded". Mark a line that is your own reading as "my reading", for the owner to confirm. When the owner asks where a line came from, open the file and quote the line before you answer; if no file holds it, say so.
6. **Measure before a claim about the context,** by `records/RULES.md`, section 5.5.
8. **A word the owner asks about.** When the owner asks what a word of the pipeline means, answer them. Then add the word and its definition to the glossary, `GLOSSARY.md`, or correct the entry that failed them.
9. **A file sent.** Where the session can send files, a file made for the owner is sent to them as a file, not only named by its path. An archive holds each file its message names, and nothing stale. Tell the owner when a file sent was not checked since its last change, before they rule on it. A change after sending raises its version (`records/RULES.md`, section 8).
10. **Decisions on a card, facts in the chat.** A decision put to the owner goes on a question card, with its lean. A question that asks them for a fact, such as the project's purpose or a file's place, goes in the chat: a card's fixed options cannot hold an open answer.

    A reply with no card in its turn may seem to ask them to choose. Then put a choice on a card and keep a question of fact in the chat. Where the reply asks nothing, say so in one line.

    Say that nothing waits on them only while neither the plan's approval nor an open decision of the plan waits. While a to-do row of theirs waits, say that nothing new waits.

If the project uses saved cards, the skill `cards` adds one for each decision. The card holds its answers to the proposal checklist, and a fresh agent checks its facts.

### When the owner is away

Before work runs while the owner is away, they see its plan in plain words, and its open points are asked first. The other rules are in `records/RULES.md`: section 6 (the decisions taken while the owner is away) and section 5.5 (who opens a fresh session, on which model and effort level).

11. **A check-in after each background launch.** While the owner is away, each time you launch an agent in the background, schedule a message to yourself, a check-in, 30 minutes on. At each check-in, see whether the agent has returned; while it runs, schedule the next. A lost notice of its end then costs one interval, not hours.

    In a cloud session, use its tool that sends the session a message later. Elsewhere, set a one-time scheduled task of the session, such as "in 30 minutes, check whether the agent has returned". Claude Code fires it only between turns, while the session runs and is idle. A session that can schedule neither tells the owner before they leave.

## 12. Workflow patterns

### (a) Drafter, reviewer, fresh verifier

1. The drafter writes. A reviewer critiques content and returns exact edits. A fresh verifier checks the result against the sources.
2. The drafter never verifies its own work. A checklist the drafter filled in about its own work is not a verification.
3. Pass drafts inline to the reviewer, in the launch message. Do not make it read files you already hold.
4. Never re-read a whole file already in your context; re-read it only when an edit fails because the text moved. The region of each edit is still read again (`records/RULES.md`, section 5.3).
5. The verifier reads the final files from disk, so it checks what will ship. Do not give it the reviewer's feedback or the drafter's notes: it verifies against primary sources.
6. Ask the reviewer for edits as `{"file", "old_string", "new_string", "reason"}`, each `old_string` unique in its file, so they apply without interpretation.

### (b) Two-pass batch triage

1. **Gate pass, cheap.** Parallel gater agents check each item against the hard gates only, and return one status per item: pass, gated (with the item's own words quoted as the reason), or unreachable. When unsure, pass: a wrong skip hides an item, a wrong pass costs one score.
2. **Scoring pass, on what passed.** Parallel scorer agents score only the items that passed.
3. Batch about 10 to 20 items per agent. Each agent writes its results to one output file the brief names and replies with counts.
4. Selecting the items is a query run by a script, never a read of the whole store into context.
5. A gate skip is reversible: keep its reason, so the owner can revive a class of skips.

### (c) Nothing mechanical goes to an agent

Nothing mechanical goes to an agent: a mechanical change is a script. Mechanical changes include renames, moves, applying exact replacements, counts, listings and format conversions.
