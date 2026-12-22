"""One home per fact or rule: no new run of eight words shared by two texts.

Test 8 of work/base-v0.2/reports/VERIFY_testgaps.md, a ratchet. It reads the template's Markdown
texts, README.md, docs/HOW_IT_WAS_BUILT.md and the docstrings of the template's tools and hooks.
In each it drops code spans, code blocks, comments, links' addresses and Jinja, and joins wrapped
lines; then it takes every run of eight words that two or more files share. The runs of one set of
files form a group.

BASELINE holds today's groups, each with its count of runs and a reason a reader can check. The
test fails when a group outside BASELINE appears, or when a group holds more runs than BASELINE
gives it; the failure names the files and one run. A copy that the duplicates check found wrong
(work/base-v0.2/reports/VERIFY_duplicates.md) is not on BASELINE: it fails until its fix lands,
and FOUND_WRONG names its finding in the failure. A group that touches README.md or PIPELINE.md is
read in a test of its own: those two documents are phase 2's.

A drift that changes one copy takes a shared run away and adds none, so the test does not see
it; nor does it see a rule reworded. A group whose runs fall keeps its count in BASELINE until
someone lowers it, so the room it leaves stays open until then. A new pointer whose gloss repeats eight words of its target
fails until its gloss is cut or its group is added to BASELINE, with its reason.
"""
import collections
import re

import pytest

from test_tool_contracts import ROOT, TEMPLATE, code_files, docstring, label

RUN = 8
PHASE_2 = {"README.md", "PIPELINE.md"}


def texts():
    """{label: text}: the template's Markdown texts, README.md, docs/HOW_IT_WAS_BUILT.md, and each
    tool's and hook's docstring under the tool's own label."""
    found = {label(p): p.read_text(encoding="utf-8") for p in sorted(TEMPLATE.rglob("*"))
             if p.is_file() and not label(p).startswith("tests/") and (label(p).endswith(".md") or label(p) == "TODO.md")}
    for rel in ("README.md", "docs/HOW_IT_WAS_BUILT.md"):
        found[rel] = (ROOT / rel).read_text(encoding="utf-8")
    found.update({rel: docstring(path) for rel, path in code_files()})
    return found


def words(text):
    """The text's words, lower case, without code, Jinja, comments or links' addresses."""
    text = re.sub(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}|<!--.*?-->|```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", " ", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower().replace("’", "'"))


def groups(found=None):
    """{(label, ...): [run, ...]}: each set of two or more files, sorted, with the runs they share."""
    owners = collections.defaultdict(set)
    for name, text in (found if found is not None else texts()).items():
        w = words(text)
        for i in range(len(w) - RUN + 1):
            owners[" ".join(w[i:i + RUN])].add(name)
    shared = collections.defaultdict(list)
    for run, names in owners.items():
        if len(names) > 1:
            shared[tuple(sorted(names))].append(run)
    return {g: sorted(runs) for g, runs in shared.items()}


# Reasons used by several groups.
HOOK_PROTOCOL = ("each hook's docstring describes, in the words the other hooks use, the input it reads (Claude Code's "
                 "hooks page), its answers (exit 0; exit 2 with the reason on stderr) and what a fault of its own "
                 "does; each docstring is the home of its own hook")
FRAME = ("the agent files share one frame, which tells each type to read its brief and the standing block; only the "
         "front matter differs")
HISTORY = ("docs/HOW_IT_WAS_BUILT.md gives 'the sources of the base and the reasons for its choices' (its first "
           "sentence): each entry ends with the rule as it now stands, in the rule's own words ('Now ...')")
PRIVATE_FOLDER = ("the texts that are not rendered say once that a private folder holds the live files, in the one "
                  "sentence of round 5's finding 8 (the owner's ruling 6; BUILD_texts.md, 1.1)")
POINTER = ("a pointer to a rule's home carries a few of the rule's own words as its gloss, so that its reader knows "
           "what lies there")
LEAN = ("the definition of a lean, GLOSSARY.md, given with its pointer where a lean is written or "
        "checked; tools/lean_check.py checks it")
TRANSCRIPT = ("the tools that read a session's transcript load tools/transcript.py, the one reader, and say so, and "
              "what it reads, in the same words")
TRANSCRIPT_OPTION = ("the tools that read a session's transcript take the same --transcript option and describe its "
                     "default in the same words")
PATHS = ("the docstrings name a live file or folder by the same phrase, with its pointer to tools/project_paths.py, "
         "the home of the paths")
EXITS = "each tool's docstring gives its own exit codes, in the form of words the other tools use"
AFK5 = ("the owner's ruling on AFK-5, pointers in round two; work/base-v0.2/reports/BUILD_r2_texts.md, "
        "item 3")
DEFAULT_BRANCH = ("the tools that need the default branch read it the same way, from the answer default_branch, and "
                  "say so in the same words")
LOG = ("each guard says in one sentence that it writes each refusal to the hooks' log, tools/hook_log.py, the "
       "one home of the log and its counts at the close (the third round, line 52)")
QUIET = ("the hooks whose notes stay quiet when they repeat point to tools/hook_log.py, note(), in the same "
         "words")
JOB_ENTRY = ("the hooks that write into a job record point to tools/job_record.py, their one writer, and name its "
             "entries in its words")
LAUNCH = ("both hooks read an agent's launch message from its transcript through tools/job_record.py, "
          "launch_message(), and say where it lies in the same words")

READ_ONLY_AGENTS = ("the hooks and tools that let Claude Code's two read-only agents through name them and point to READ_ONLY_BUILT_INS in tools/check_agent_types.py, their one list; the skill coordinator, section 3, is the rule's home for the coordinator, since the move of the rule out of the rules file (work/base-v0.2/reports/BUILD_r3_readers.md; CUT_r3_rules.md, section 8; work/base-v0.2/reports/BUILD_r3_move.md)")
WIP_NAME = ("the tools that read report names name the work-in-progress name and point to tools/project_paths.py, its one home; the standing block, item 10, gives the name to the agent, which needs it (work/base-v0.2/reports/BUILD_r3_readers.md; CUT_r3_rules.md, section 8)")

BASELINE = {
    (".claude/hooks/check_plan_hook.py", ".claude/hooks/guard_launch.py"):
        (101, ("check_plan_hook.py makes guard_launch.py's first two checks in its place where saved work orders are on, "
              "so both docstrings describe those checks of the same Agent input (guard_launch.py, third paragraph)")),
    (".claude/agents/opus-high.md", ".claude/agents/opus-medium.md", ".claude/agents/opus-xhigh.md"):
        (59, FRAME),
    (".claude/hooks/guard_bash.py", ".claude/hooks/guard_git.py"):
        (26, HOOK_PROTOCOL + "; 29 to 23: both guards' docstrings were reworded in round 2 "
                       "(work/base-v0.2/reports/BUILD_r2_hooks.md, passage 13); 23 to 26: both write each "
                       "refusal to the hooks' log, in the sentence every guard uses (" + "the third round, line 52)"),
    (".claude/skills/coordinator/SKILL.md", "docs/HOW_IT_WAS_BUILT.md"):
        (28, HISTORY),
    (".claude/skills/coordinator/SKILL.md", ".claude/skills/coordinator/standing_block.md"):
        (16, ("the brief's writer and the agent each get two facts at their own act: the types that do not read the "
              "standing block (round 5's F7, verbatim in three places; BUILD_texts.md, 1.4) and the report names "
              "Claude Code refuses (T-022: standing block, item 7; coordinator 5.1, item 13); 20 to 16: the "
              "coordinator's line on the standing block took the moved rule's own words "
              "(work/base-v0.2/reports/BUILD_r3_move.md)")),
    (".claude/skills/verification/SKILL.md", "docs/HOW_IT_WAS_BUILT.md"):
        (19, HISTORY),
    (".claude/skills/close/SKILL.md", "records/RULES.md"):
        (7, ("the skill close carries out at their act rules of records/RULES.md, sections 8 and 9, beside their "
             "pointers; the duplicates check found only its copy of section 5.6 wrong (finding 26), cut by J36; 20 to 8: "
             "its copy of section 9.1's sentence on work not yet checked became a pointer (" + AFK5 + "); 5 to 7: the "
             "rules file's item 5.5 in the owner's wording of 2026-12-21 (\"Use the new wording (Recommended)\") shares "
             "\"where the owner named another model or effort\" with the close skill's step that records that choice")),
    (".claude/hooks/guard_checker_writes.py", "tools/check_only_report_changed.py"):
        (9, ("the hook and the script guard one rule, a checker writes only its report (coordinator 8.1): the hook at "
              "each write, the script after the return; each docstring is the home of its own tool")),
    (".claude/skills/base-update/SKILL.md", ".claude/skills/project-setup/SKILL.md"):
        (17, ("both skills run on a branch of their own and end the same way: the same pointer to the skill close, "
              "section 4, item 1, the same pointer to the cards skill (J41, J42) and a merge only on the owner's yes")),
    (".claude/skills/coordinator/SKILL.md", "records/RULES.md"):
        (0, ("the coordinator gives the stop hook's line at each act it checks, as the rules file gives it for a "
             "lean; finding 26's places got pointers; 18 to 12: section 11's gloss of the rules file's section 2 "
             "became a short pointer (" + AFK5 + "); 12 to 1: the rules the coordinator quoted beside their "
             "pointers moved into it with their items (work/base-v0.2/reports/BUILD_r3_move.md)")),
    (".claude/hooks/session_start.py", "tools/check_hooks.py"):
        (13, ("the start hook writes the marker that tools/check_hooks.py reads; both docstrings name the marker and "
              "what its absence means")),
    (".claude/agents/verifier.md", ".claude/skills/verification/SKILL.md"):
        (12, ("finding 34 of VERIFY_duplicates.md: the verifier's agent file keeps the two sentences, which bind before "
              "any skill loads; the owner's ruling 2 took that lean (BUILD_texts.md, 1.2, row 34)")),
    (".claude/skills/cards/SKILL.md", ".claude/skills/verification/SKILL.md"):
        (12, PRIVATE_FOLDER),
    (".claude/skills/close/SKILL.md", "tools/closeout.py"):
        (10, ("the skill close tells the coordinator at the gate's step where a deleted file or a name outside the "
              "repository goes, and when the tests run the checks: builder G's lines 8 and 9 (BUILD_gate.md)")),
    ("records/RULES.md", "tools/lean_check.py"):
        (1, LEAN),
    (".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_launch.py"):
        (9, HOOK_PROTOCOL),
    (".claude/skills/build/SKILL.md", ".claude/skills/verification/SKILL.md"):
        (9, ("build and verification open their descriptions in the same words and point to the standing block, item 10, "
              "for a report's opening (the owner's ruling 2, point 16; BUILD_texts.md, 1.2)")),
    (".claude/skills/coordinator/SKILL.md", ".claude/skills/verification/SKILL.md"):
        (1, ("the coordinator gives a rule to the one who sends or makes the work and verification gives the same rule as a "
             "check (coordinator 5.1, item 4, and verification 3.13), and both open a step of saved work orders with the "
             "same condition (coordinator 2, verification 5); 12 to 3: verification points to the coordinator for a derived "
             "text and the list of the owner's remarks, the coordinator to verification for a small check (" + AFK5 + ")")),
    (".claude/hooks/stop_guard.py", ".claude/hooks/web_search_notice.py"):
        (2, ("each hook's docstring states the rule of the skill web-research that its check holds, a search "
             "result is a lead and not a source; each docstring is the home of its own hook; the skill verification's "
             "copy became a pointer (" + AFK5 + ")")),
    ("tools/check_plan.py", "tools/lean_check.py"):
        (9, ("tools/check_plan.py runs tools/lean_check.py on the plan's decisions; each docstring describes that one "
              "check and its limit")),
    (".claude/agents/opus-high.md", ".claude/agents/opus-medium.md", ".claude/agents/opus-xhigh.md", ".claude/agents/verifier.md"):
        (8, FRAME),
    (".claude/hooks/check_relaunch_hook.py", "tools/relaunch.py"):
        (8, ("tools/relaunch.py is the module the relaunch hook loads; the hook's docstring and the module's state "
              "the condition they share")),
    ("docs/HOW_IT_WAS_BUILT.md", "records/RULES.md"):
        (1, HISTORY),
    ("tools/check_relaunch.py", "tools/file_report.py", "tools/measure_context.py"):
        (7, TRANSCRIPT_OPTION),
    ("tools/check_relaunch.py", "tools/list_owner_remarks.py"):
        (7, PATHS),
    (".claude/hooks/check_card_hook.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/guard_launch.py"):
        (6, HOOK_PROTOCOL),
    (".claude/hooks/session_start.py", "records/RULES.md"):
        (6, ("the start hook's message after a summary quotes records/RULES.md, section 5.5, which it applies, and "
              "names it")),
    (".claude/skills/cards/SKILL.md", ".claude/skills/coordinator/SKILL.md"):
        (4, ("the cards skill points to two items of the coordinator, each with its gloss (cards, sections 1.2 "
             "and 4); 6 to 4: the coordinator's gloss of the rules file's section 2, which the cards skill's "
             "pointer to that section shared, became a short pointer (" + AFK5 + ")")),
    (".claude/skills/close/SKILL.md", "tools/backlog.py"):
        (6, ("the skill close names backlog.py close with the one condition its evidence meets, at the act of closing "
              "a row; the duplicates check read it and made no finding")),
    (".claude/skills/coordinator/SKILL.md", "tools/check_plan.py"):
        (5, ("the coordinator gives the plan check's rule 9 and its quick mode one line each at the act (J5; the "
              "home audit, rows 28 and 29; BUILD_texts.md, 1.7); 6 to 5: the launch hook's line now gives the "
              "rule it holds, moved from the rules file (work/base-v0.2/reports/BUILD_r3_move.md)")),
    (".claude/hooks/check_relaunch_hook.py", ".claude/skills/coordinator/SKILL.md"):
        (2, ("the coordinator's one line for the relaunch hook, at the launch it guards (coordinator section 10: a "
              "rule a hook enforces still gets one line); finding 30's lean keeps that line")),
    (".claude/hooks/context_watch.py", ".claude/hooks/session_start.py"):
        (0, HOOK_PROTOCOL),
    (".claude/skills/coordinator/standing_block.md", "records/RULES.md", "tools/lean_check.py"):
        (5, LEAN),
    ("tools/closeout.py", "tools/file_report.py"):
        (4, ("tools/file_report.py runs the gate's file checks and describes their output in the gate's words; "
             "5 to 6: the state file check SC joined the file checks in the third round")),
    (".claude/hooks/context_watch.py", ".claude/hooks/session_start.py", ".claude/hooks/web_search_notice.py"):
        (0, HOOK_PROTOCOL),
    (".claude/hooks/context_watch.py", "tools/measure_context.py"):
        (4, TRANSCRIPT),
    (".claude/hooks/guard_git.py", "tools/project_paths.py"):
        (4, ("guard_git.py's docstring names the tracking files it keeps off a wip branch and points to "
              "tools/project_paths.py, whose docstring lists them")),
    (".claude/skills/plain-writing/SKILL.md", "docs/HOW_IT_WAS_BUILT.md"):
        (4, HISTORY),
    ("tools/lint_skills.py", "tools/security_guards.py"):
        (4, EXITS),
    (".claude/hooks/answer_not_option.py", ".claude/skills/coordinator/SKILL.md"):
        (3, ("the hook's docstring quotes the coordinator's section 9, item 4, which it applies; the duplicates "
              "check's R2 kept the hook's messages at the act")),
    (".claude/hooks/check_card_hook.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_checker_writes.py", ".claude/hooks/guard_commit_message.py", ".claude/hooks/guard_files.py", ".claude/hooks/guard_launch.py"):
        (3, HOOK_PROTOCOL),
    (".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py"):
        (0, HOOK_PROTOCOL),
    (".claude/hooks/guard_checker_writes.py", ".claude/skills/coordinator/SKILL.md", "docs/HOW_IT_WAS_BUILT.md"):
        (3, ("one rule, a checker writes its report to the one file its brief names (coordinator 8.1), quoted by the "
              "hook that enforces it and recorded by the history")),
    (".claude/hooks/guard_launch.py", ".claude/skills/coordinator/SKILL.md"):
        (1, ("the launch guard's docstring quotes the rule it enforces, the skill coordinator, section 3, and names "
             "it; the rule moved there from the rules file (work/base-v0.2/reports/BUILD_r3_move.md)")),
    (".claude/skills/build/SKILL.md", ".claude/skills/cards/SKILL.md"):
        (3, ("the same sentence closes a builder's checks (build) and the cards checklist's item 'Checked before "
              "delivered', each at its own act; the duplicates check read it and made no finding")),
    (".claude/skills/build/SKILL.md", "records/RULES.md"):
        (3, ("the build skill gives records/RULES.md, section 5.3, at a builder's edit, with its pointer; the "
              "duplicates check's finding 4 found the build skill's copy agreeing with section 5.3")),
    (".claude/skills/cards/SKILL.md", ".claude/skills/coordinator/standing_block.md"):
        (3, LEAN),
    (".claude/skills/plain-writing/SKILL.md", "records/RULES.md"):
        (3, POINTER),
    ("records/RULES.md", "tools/closeout.py"):
        (3, ("the gate reads a job's records by the rule of records/RULES.md, section 8 (a full record is closed and "
              "the next round opens a new one), and gives the rule as its reason")),
    ("tools/check_plan.py", "tools/check_relaunch.py"):
        (3, EXITS),
    ("tools/check_relaunch.py", "tools/file_report.py", "tools/measure_context.py", "tools/transcript.py"):
        (3, TRANSCRIPT_OPTION),
    (".claude/agents/opus-high.md", ".claude/agents/opus-medium.md", ".claude/agents/opus-xhigh.md", ".claude/skills/coordinator/standing_block.md"):
        (2, FRAME),
    (".claude/hooks/context_watch.py", "tools/measure_context.py", "tools/transcript.py"):
        (2, TRANSCRIPT),
    (".claude/hooks/guard_bash.py", ".claude/hooks/guard_commit_message.py", ".claude/hooks/guard_git.py"):
        (1, HOOK_PROTOCOL),
    (".claude/hooks/guard_checker_writes.py", "docs/HOW_IT_WAS_BUILT.md"):
        (2, HISTORY),
    (".claude/hooks/session_start.py", "tools/make_delivery.py"):
        (2, DEFAULT_BRANCH),
    (".claude/hooks/stop_guard.py", ".claude/skills/coordinator/SKILL.md"):
        (7, ("the stop hook checks three message rules of the coordinator, section 11 (models by family; a claim "
              "about a fresh session; a file sent, item 9, which moved there from the rules file, "
              "work/base-v0.2/reports/BUILD_r3_move.md), and quotes them")),
    (".claude/skills/build/SKILL.md", ".claude/skills/cards/SKILL.md", ".claude/skills/coordinator/SKILL.md", ".claude/skills/project-setup/SKILL.md", ".claude/skills/verification/SKILL.md", "work/README.md"):
        (2, PRIVATE_FOLDER),
    (".claude/skills/build/SKILL.md", ".claude/skills/cards/SKILL.md", ".claude/skills/verification/SKILL.md"):
        (2, PRIVATE_FOLDER),
    (".claude/skills/coordinator/standing_block.md", ".claude/skills/verification/SKILL.md"):
        (2, ("verification, section 9, gives a checker the standing block's item 10 (the report's file and the reply) at "
              "the act; the duplicates check read it and made no finding")),
    ("tools/check_only_report_changed.py", "tools/closeout.py", "tools/file_report.py"):
        (2, ("the tools that take a path in an option describe it in the same words: a file, or a folder and all "
              "below it")),
    (".claude/agents/opus-high.md", ".claude/agents/opus-xhigh.md"):
        (1, FRAME),
    (".claude/hooks/check_card_hook.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_checker_writes.py", ".claude/hooks/guard_files.py", ".claude/hooks/guard_launch.py"):
        (1, HOOK_PROTOCOL),
    (".claude/hooks/check_card_hook.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_commit_message.py", ".claude/hooks/guard_files.py", ".claude/hooks/guard_launch.py"):
        (1, HOOK_PROTOCOL),
    (".claude/hooks/check_card_hook.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_launch.py"):
        (1, HOOK_PROTOCOL),
    (".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_checker_writes.py", ".claude/hooks/guard_launch.py"):
        (1, HOOK_PROTOCOL),
    (".claude/hooks/check_relaunch_hook.py", "tools/transcript.py"):
        (1, HOOK_PROTOCOL),
    (".claude/hooks/context_watch.py", ".claude/hooks/stop_guard.py"):
        (1, ("both hooks exist because Claude cannot see how full its context is, and each docstring gives that "
              "reason")),
    (".claude/hooks/context_watch.py", "tools/transcript.py"):
        (1, TRANSCRIPT),
    (".claude/hooks/guard_checker_writes.py", ".claude/hooks/guard_files.py"):
        (2, HOOK_PROTOCOL),
    (".claude/hooks/guard_checker_writes.py", ".claude/hooks/guard_files.py", ".claude/hooks/guard_git.py"):
        (0, HOOK_PROTOCOL),
    (".claude/hooks/guard_git.py", ".claude/hooks/session_start.py"):
        (1, DEFAULT_BRANCH),
    (".claude/hooks/session_start.py", "CLAUDE.md"):
        (0, ("the start step and the start hook tell the coordinator the same act at the same moment: the hook where "
              "hooks run, the step where they do not")),
    (".claude/hooks/session_start.py", "tools/closeout.py"):
        (1, ("the start hook prints the line that the gate's check FL checks, and the gate's docstring names it as "
              "that line")),
    (".claude/hooks/web_search_notice.py", ".claude/skills/web-research/SKILL.md"):
        (0, ("web-research names its hook with what the hook does, in one line at the act (coordinator section 10)")),
    (".claude/skills/base-update/SKILL.md", ".claude/skills/coordinator/SKILL.md", ".claude/skills/project-setup/SKILL.md"):
        (1, POINTER),
    (".claude/skills/build/SKILL.md", ".claude/skills/cards/SKILL.md", ".claude/skills/coordinator/SKILL.md", ".claude/skills/verification/SKILL.md"):
        (1, PRIVATE_FOLDER),
    (".claude/skills/build/SKILL.md", ".claude/skills/coordinator/SKILL.md"):
        (1, ("the coordinator points to the build skill's section 'What a build is not asked to do' by its title")),
    (".claude/skills/cards/SKILL.md", "records/RULES.md"):
        (1, POINTER),
    (".claude/skills/plain-writing/SKILL.md", ".claude/skills/verification/SKILL.md"):
        (1, ("plain-writing 9.9 says it of a writer's final message, verification section 9 of a checker's report; the "
              "duplicates check read it and made no finding")),
    (".claude/skills/verification/SKILL.md", "records/RULES.md"):
        (1, LEAN),
    ("TODO.md", "records/STATE.md"):
        (1, ("the seed's first line is the same in both tracking modes: the to-do file (light), the state file (full)")),
    ("tools/check_agent_types.py", "tools/check_hooks.py"):
        (1, ("both docstrings name the start hook by its path: it runs tools/check_agent_types.py and writes the "
              "marker tools/check_hooks.py reads")),
    ("tools/check_agent_types.py", "tools/check_plan.py"):
        (1, ("both docstrings name the four base agent types, which tools/check_agent_types.py holds in BASE_TYPES")),
    ("tools/check_card.py", "tools/lean_check.py"):
        (0, ("check_card.py and lean_check.py each describe the card format's no-lean exception, which their own "
              "check applies")),
    ("tools/check_relaunch.py", "tools/relaunch.py"):
        (1, ("both name the brief's path in its one form, which both read")),
    ("tools/closeout.py", "tools/list_owner_remarks.py"):
        (1, ("both read a job's records by their names in records/RULES.md, section 8, and give the names")),
    ("tools/doc_index.py", "tools/project_paths.py"):
        (1, PATHS),
    ("tools/relaunch.py", "tools/transcript.py"):
        (1, TRANSCRIPT),
    ('.claude/hooks/after_agent.py', '.claude/hooks/after_bash.py', '.claude/hooks/after_card.py', '.claude/hooks/after_fetch.py', '.claude/hooks/after_send.py', '.claude/hooks/after_write.py', '.claude/hooks/agent_return.py', '.claude/hooks/context_watch.py', '.claude/hooks/owner_message.py', '.claude/hooks/session_start.py'):
        (0, HOOK_PROTOCOL),
    ('.claude/hooks/after_agent.py', '.claude/hooks/after_bash.py', '.claude/hooks/after_card.py', '.claude/hooks/after_fetch.py', '.claude/hooks/after_send.py', '.claude/hooks/after_write.py', '.claude/hooks/agent_return.py', '.claude/hooks/owner_message.py'):
        (0, HOOK_PROTOCOL),
    ('.claude/hooks/after_agent.py', '.claude/hooks/after_bash.py', '.claude/hooks/after_card.py', '.claude/hooks/after_fetch.py', '.claude/hooks/after_send.py', '.claude/hooks/after_write.py', '.claude/hooks/owner_message.py'):
        (0, HOOK_PROTOCOL),
    ('.claude/hooks/after_agent.py', '.claude/hooks/after_bash.py', '.claude/hooks/after_write.py'):
        (4, HOOK_PROTOCOL),
    ('.claude/hooks/after_agent.py', '.claude/hooks/after_card.py'):
        (3, HOOK_PROTOCOL + "; " + JOB_ENTRY),
    ('.claude/hooks/after_agent.py', '.claude/hooks/after_card.py', '.claude/hooks/after_fetch.py', '.claude/hooks/after_send.py', '.claude/hooks/after_write.py'):
        (3, HOOK_PROTOCOL),
    ('.claude/hooks/after_agent.py', '.claude/hooks/agent_return.py'):
        (0, PATHS),
    ('.claude/hooks/after_agent.py', 'tools/job_record.py'):
        (0, JOB_ENTRY),
    ('.claude/hooks/after_bash.py', '.claude/hooks/after_write.py'):
        (2, HOOK_PROTOCOL),
    ('.claude/hooks/after_card.py', '.claude/hooks/guard_skill.py'):
        (2, HOOK_PROTOCOL),
    ('.claude/hooks/after_fetch.py', '.claude/hooks/owner_message.py'):
        (0, HOOK_PROTOCOL),
    ('.claude/hooks/after_write.py', '.claude/hooks/agent_return.py', '.claude/hooks/check_relaunch_hook.py'):
        (1, PATHS),
    ('.claude/hooks/after_write.py', '.claude/hooks/owner_message.py'):
        (3, HOOK_PROTOCOL + "; " + QUIET),
    ('.claude/hooks/agent_return.py', '.claude/hooks/check_relaunch_hook.py'):
        (2, HOOK_PROTOCOL + "; " + PATHS),
    ('.claude/hooks/agent_return.py', '.claude/hooks/guard_read.py'):
        (6, HOOK_PROTOCOL + "; " + LAUNCH),
    ('.claude/hooks/agent_return.py', '.claude/hooks/guard_skill.py'):
        (0, HOOK_PROTOCOL),
    ('.claude/hooks/check_card_hook.py', '.claude/hooks/check_plan_hook.py'):
        (4, HOOK_PROTOCOL + "; " + LOG),
    ('.claude/hooks/check_card_hook.py', '.claude/hooks/check_plan_hook.py', '.claude/hooks/check_question_hook.py', '.claude/hooks/check_relaunch_hook.py', '.claude/hooks/guard_bash.py', '.claude/hooks/guard_checker_writes.py', '.claude/hooks/guard_commit_message.py', '.claude/hooks/guard_files.py', '.claude/hooks/guard_git.py', '.claude/hooks/guard_launch.py', '.claude/hooks/guard_read.py', '.claude/hooks/guard_skill.py', '.claude/hooks/stop_guard.py'):
        (3, LOG),
    ('.claude/hooks/check_card_hook.py', '.claude/hooks/check_plan_hook.py', '.claude/hooks/check_question_hook.py', '.claude/hooks/check_relaunch_hook.py', '.claude/hooks/guard_bash.py', '.claude/hooks/guard_commit_message.py', '.claude/hooks/guard_files.py', '.claude/hooks/guard_git.py', '.claude/hooks/guard_launch.py', '.claude/hooks/guard_read.py', '.claude/hooks/guard_skill.py'):
        (2, LOG),
    ('.claude/hooks/check_card_hook.py', '.claude/hooks/check_plan_hook.py', '.claude/hooks/guard_bash.py', '.claude/hooks/guard_checker_writes.py', '.claude/hooks/guard_commit_message.py', '.claude/hooks/guard_git.py'):
        (5, HOOK_PROTOCOL + "; " + LOG),
    ('.claude/hooks/check_plan_hook.py', '.claude/hooks/check_question_hook.py'):
        (3, LOG),
    ('.claude/hooks/guard_files.py', '.claude/hooks/guard_read.py'):
        (2, HOOK_PROTOCOL),
    ('.claude/hooks/guard_launch.py', '.claude/hooks/guard_skill.py'):
        (0, LOG),
    ('.claude/hooks/guard_read.py', '.claude/hooks/guard_skill.py'):
        (4, LOG),
    ('.claude/hooks/owner_message.py', '.claude/hooks/session_start.py'):
        (5, HOOK_PROTOCOL),
    (".claude/hooks/after_agent.py", ".claude/hooks/agent_return.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_launch.py", ".claude/hooks/guard_skill.py", ".claude/hooks/stop_guard.py", "tools/file_report.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/agent_return.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_launch.py", ".claude/hooks/guard_skill.py", "tools/file_report.py"):
        (4, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/agent_return.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_skill.py", ".claude/hooks/stop_guard.py", "tools/check_plan.py", "tools/file_report.py"):
        (3, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/agent_return.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_skill.py", ".claude/hooks/stop_guard.py", "tools/file_report.py"):
        (3, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/agent_return.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_skill.py", "tools/file_report.py"):
        (4, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_launch.py", ".claude/hooks/stop_guard.py", ".claude/skills/coordinator/SKILL.md", "tools/file_report.py", "tools/job_record.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", ".claude/hooks/guard_launch.py", ".claude/hooks/stop_guard.py", "tools/file_report.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", "tools/file_report.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", "tools/file_report.py", "tools/job_record.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/after_agent.py", ".claude/hooks/check_plan_hook.py", ".claude/hooks/check_relaunch_hook.py", "tools/job_record.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/agent_return.py", ".claude/hooks/guard_checker_writes.py", "tools/doc_index.py"):
        (3, WIP_NAME),
    (".claude/hooks/agent_return.py", "tools/check_only_report_changed.py"):
        (0, WIP_NAME),
    (".claude/hooks/agent_return.py", "tools/doc_index.py"):
        (3, WIP_NAME),
    (".claude/hooks/check_relaunch_hook.py", "tools/file_report.py"):
        (1, READ_ONLY_AGENTS),
    (".claude/hooks/guard_read.py", ".claude/skills/coordinator/standing_block.md"):
        (1, WIP_NAME),
}

# Copies the duplicates check found wrong (work/base-v0.2/reports/VERIFY_duplicates.md), by their
# finding; each fails until its fix lands.
F30 = ("finding 30, tools described in more than one line of text: its lean keeps the one line that names "
       "the tool and its command")
F31 = "finding 31, PIPELINE.md restates the skills, the rules and the docstrings (phase 2)"
F32 = "finding 32, the README restates PIPELINE and the docstrings (phase 2)"
F3132 = ("findings 31 and 32, PIPELINE.md and the README restate the skills, the rules and the docstrings "
         "(phase 2)")
FOUND_WRONG = {
    (".claude/skills/cards/SKILL.md", "tools/check_card.py"): F30,
    (".claude/skills/web-research/SKILL.md", "tools/robots_check.py"): F30,
    (".claude/skills/cards/SKILL.md", "tools/check_card.py", "tools/detect_codes.py"): F30,
    (".claude/skills/cards/SKILL.md", "tools/detect_codes.py"): F30,
    (".claude/skills/close/SKILL.md", "work/README.md"): F30,
}


def part_of(group):
    return "README.md and PIPELINE.md" if PHASE_2 & set(group) else "the other texts"


@pytest.mark.parametrize("part", ["the other texts", "README.md and PIPELINE.md"])
def test_no_two_texts_share_a_run_outside_the_baseline(part):
    new = []
    for group, runs in sorted(groups().items()):
        if part_of(group) != part:
            continue
        count, _ = BASELINE.get(group, (0, ""))
        if len(runs) > count:
            why = f"; the duplicates check found this copy wrong: {FOUND_WRONG[group]}" if group in FOUND_WRONG else ""
            new.append(f"{' + '.join(group)} share {len(runs)} runs of {RUN} words (baseline {count}), "
                       f"e.g. '{runs[0]}'{why}")
    assert new == [], ("Point to the one home instead of copying, or add the group to BASELINE with its "
                       "reason:\n" + "\n".join(new))


def test_each_baseline_group_has_a_reason_and_is_not_found_wrong():
    short = [" + ".join(g) for g, (_, reason) in BASELINE.items() if len(reason.split()) < 6]
    assert short == [], "a baseline group needs a reason a reader can check:\n" + "\n".join(short)
    both = [" + ".join(g) for g in sorted(set(BASELINE) & set(FOUND_WRONG))]
    assert both == [], "a copy the duplicates check found wrong is not baselined:\n" + "\n".join(both)


def test_the_scan_finds_a_copied_rule():
    rule = "A writer's corrections go back to its own verifier, resumed, and nowhere else."
    found = {"a.md": f"# A\n\n{rule}\n", "b.md": "Some text.\nA writer's corrections go back to its own\nverifier, "
             "resumed, and nowhere else; `code` aside.\n", "c.md": "Nothing shared here at all, in eight words or more."}
    assert list(groups(found)) == [("a.md", "b.md")]
    assert groups(found)[("a.md", "b.md")][0] == "a writer's corrections go back to its own"
