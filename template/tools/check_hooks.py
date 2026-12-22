#!/usr/bin/env python3
"""check_hooks.py: did this project's hooks run in this session?

The start hook, .claude/hooks/session_start.py, writes the marker
.claude/state/hooks_on_<session id> each time a session starts, resumes or is summarised.
This script looks for the marker of this session. When it is missing, the project's hooks
are not running: e.g., the session started in another folder, or hooks are turned off.
Claude Code then also loads another folder's agent types and skills.

Usage, from anywhere:
  python3 tools/check_hooks.py [--session ID]

  --session ID  the session's id; by default CLAUDE_CODE_SESSION_ID, which Claude Code sets
                in Bash and hook subprocesses to the same id the hooks receive as
                "session_id" (Claude Code's environment variables page)

Exit 0: the marker is there; it prints "Hooks: on". Exit 1: it is missing; it prints that
the hooks are off and the checks to run by hand, each where its script exists in this
project. Exit 2: no session id is known.

Claude Code's version. After the marker's line it prints a line on the version of Claude
Code, which the exit code does not change. The guards whose settings entries set
"onFailure": "block" refuse an act when they cannot start or run past their time; Claude
Code reads that field from its version 2.1.295 on (Claude Code's hooks page, "onFailure":
"Requires Claude Code v2.1.295 or later"), and the page does not say what an older version
does with the field. The
line says the version is older than MIN_VERSION, so that the owner is told; or that it
meets it; or that it cannot be read. The version is read from `<program> --version` (Claude
Code's CLI reference: "--version, -v | Output the version number"), whose output holds
"<version> (Claude Code)": first the program of the running Claude Code, whose process id
is CLAUDE_PID (Claude Code's environment variables page: "Claude Code sets this to its own
process ID in the subprocesses it spawns", from v2.1.214), read as /proc/<id>/exe where the
system has /proc; else the command claude on the PATH, which may be another install. The
variable CLAUDE_CODE_VERSION is not read: the page documents it for the policy helper only.

Limits. The marker says that the hooks ran when the session started or was last
summarised. A session resumed later from another folder keeps its earlier marker. Claude
Code may give a session continued with --continue its first id, so the marker of the
resumed session may not be found: the script then says the hooks are off, and the
coordinator checks by hand once.
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the state, to-do and work folder's paths

ROOT = pathlib.Path(__file__).resolve().parents[1]
MARKERS = ROOT / ".claude" / "state"
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
MIN_VERSION = (2, 1, 295)   # the hooks' "onFailure" (the docstring)
VERSION = re.compile(r"(?<![\d.])(\d+)\.(\d+)\.(\d+) \(Claude Code\)")
VERSION_SECONDS = 5

# What each hook does, and how to do it by hand: (the hook's file, what it guards, the command or step).
BY_HAND = [
    (".claude/hooks/session_start.py", "the start notice",
     f"read the first line under the title of {paths.state()}, or of {paths.todo()}"),
    (".claude/hooks/session_start.py", "the agent-type check at the start",
     "python3 tools/check_agent_types.py when the session starts or resumes; on a finding, tell the owner before "
     "you launch any agent"),
    (".claude/hooks/session_start.py", "the leave to push, in a cloud session",
     "in a cloud session, read records/RULES.md, section 9, item 1: it gives leave to push work to wip/ branches "
     "and to merge checked work into the default branch, also where the session's instructions name another branch"),
    (".claude/hooks/session_start.py", "the start script",
     "python3 tools/start.py --session <id> when the session starts: the branch, a newer base, the checks, the "
     "records and the session's record (its docstring)"),
    (".claude/hooks/owner_message.py", "the notes on the owner's message",
     "when the owner says they are leaving, show the plan (python3 tools/check_plan.py <plan> --plain) and ask its "
     "open points; when they are lost, say where things stand in five lines; when they ask what a word means, read "
     "GLOSSARY.md, answer, and add or correct its entry"),
    (".claude/hooks/context_watch.py", "the context line at each owner message, and the context warning",
     "python3 tools/measure_context.py before any claim about the context and before proposing a switch to a "
     "fresh session, and quote its last line, which gives the tokens and the summaries so far (records/RULES.md, "
     "section 5, item 5)"),
    (".claude/hooks/after_agent.py", "the launch written into the job record",
     "after each launch, write its agent, type, brief, commit, scratch folder and report due into the job record; "
     "for one of Claude Code's two read-only agents, add a line to the session's record instead"),
    (".claude/hooks/agent_return.py", "an agent's report and its checks at its hand-back or its stop, and the "
     "commit of its files",
     "when an agent returns, check that each report on the line \"Files you write:\" of its launch message exists, "
     "run python3 tools/check_style.py on it and python3 tools/closeout.py --file-checks, send the agent back once "
     "when one fails, then file it (python3 tools/file_report.py); on a wip/ branch, commit the files it writes "
     "that changed, by name (git add <file> ..., then git commit --only -- <file> ...), and run python3 "
     "tools/run_suite.py as a tracked background task of the session"),
    (".claude/hooks/after_card.py", "the owner's answers recorded, and a plan's approval",
     "after each card, write its questions and the owner's answers word for word into the job record, run the "
     "ruling checklist, and record a plan's approval with its fingerprint and the length of its cost "
     "(tools/check_plan.py, "
     "record_approval())"),
    (".claude/hooks/after_write.py", "the notes after a write",
     "after writing a job record, a brief, a file of the owner's rules, a document, the state file or an earlier "
     "record entry, take the step its note gives (its docstring); run python3 tools/closeout.py --file-checks on a "
     "brief"),
    (".claude/hooks/after_bash.py", "the notes after a commit, a merge and a push",
     "after a commit, git show --name-status HEAD and check each file is yours; after a merge into the default "
     "branch, git log ORIG_HEAD..HEAD (after the commit that ends a merge stopped on a conflict, git log "
     "HEAD^1..HEAD) and python3 tools/doc_index.py; after a push of it, tell the owner the commit "
     "and the branches it brought"),
    (".claude/hooks/after_send.py", "the record of a file sent, its last check and an archive's contents",
     "after sending a file, note its version; tell the owner when it was not checked since its last change; list "
     "an archive's contents against your message"),
    (".claude/hooks/after_fetch.py", "the robots check after a refused fetch",
     "after a 403, run python3 tools/robots_check.py '<URL>' before any retry"),
    (".claude/hooks/guard_read.py", "the guard on a reader agent's reads",
     "a reader agent reads only the document and what its brief gives it (the skill verification, section 5)"),
    (".claude/hooks/guard_skill.py", "the skill guard before the first act of each kind",
     "open the skill coordinator before the first brief, plan, write of the rules file or CLAUDE.md, launch, card "
     "or filing of a session, the skill "
     "close before the first merge or push, and the skill web-research before the first search or fetch (a "
     "launch of web-fetch or claude-code-guide included)"),
    (".claude/hooks/stop_guard.py", "the reply check (web addresses opened, no internal codes, context claims "
     "measured, files for the owner sent, no model identifiers, a proposed rule's home, a choice on a card, a "
     "lean's reason, a ruling in the plan, a file sent kept at its version)",
     "python3 tools/detect_codes.py FILE on each message saved to a file before it is sent; open every web "
     "address you cite; quote measure_context.py's figure in any claim about the context, and with its tokens "
     "the times it was compacted; send each file you "
     "made for the owner with the tool that sends a file to the user, in the reply that names it; name models "
     "by family, an identifier only in code marks when the owner asks; in a proposal of a rule, a principle or "
     "a preference, name its kind, its home and why each earlier home was ruled out (the skill coordinator, "
     "section 10); put each decision for the owner on a card, and ask them a fact in the chat; give each "
     "recommendation its reason against the "
     "strongest other option; add each ruling to the plan's decisions; raise the version of a file sent before "
     "you change it"),
    (".claude/hooks/check_question_hook.py", "the question check (no internal codes, each lean with its reason)",
     "before each question, put its question, header, labels and descriptions in plain words, with no code "
     "(python3 tools/detect_codes.py - reads them); give the option marked \"(Recommended)\" its reason against "
     "another option, or write \"(no recommendation)\" in the question; never ask again what the job record shows "
     "answered"),
    (".claude/hooks/check_card_hook.py", "the card check before a question",
     f"python3 tools/check_card.py {paths.work()}/<task>/cards/CARD_<name>.json before each question"),
    (".claude/hooks/check_plan_hook.py", "the plan check before a launch",
     "python3 tools/check_plan.py on the job's plan before each launch"),
    (".claude/hooks/guard_launch.py", "the launch guard (a project agent type, a read-only one, or another built-in one on "
     "the owner's words; no model)",
     "launch each agent with the type only, one that python3 tools/check_agent_types.py accepts (the base types "
     "and the types CLAUDE.md's map lists), or web-fetch or claude-code-guide; another built-in type only where "
     "the owner named it for the task; and no model parameter; write the session's record before the first "
     "launch (python3 tools/start.py --record-only)"),
    (".claude/hooks/guard_session_effort.py", "the model and effort of a fresh session",
     "in each call of the tool that opens a fresh session (mcp__<server>__create_session), set \"effort\" to the "
     "level this session runs on and leave \"model\" out; where the owner named another model or level for "
     "that session, set those instead (records/RULES.md, section 5, item 5)"),
    (".claude/hooks/check_relaunch_hook.py", "the relaunch check",
     f"python3 tools/check_relaunch.py {paths.work()}/<task>/briefs/BRIEF_<name>.md before each launch of a brief"),
    (".claude/hooks/check_relaunch_hook.py", "the launch message check",
     "read each launch message before the launch: it names the commit the agent reads, the line "
     "\"Scratch folder: <full path>\", the agent type and the line \"Files you write: <paths>\"; the brief is in "
     "the commit named, and a brief already run and returned is relaunched only on purpose"),
    (".claude/hooks/guard_checker_writes.py", "the guard on a verifier's writes",
     "python3 tools/check_only_report_changed.py --snapshot at each checker's launch and --check after it returns"),
    (".claude/hooks/guard_files.py", "the guard on files never edited by hand",
     "never change .copier-answers.yml with an editor tool: an answer changes by copier update (the skill "
     "base-update)" + (f"; nor {paths.backlog()}: a to-do row changes by python3 tools/backlog.py"
                       if (ROOT / "tools" / "backlog.py").is_file() else "")),
    (".claude/hooks/guard_files.py", "the reason of each gate exemption",
     "give each exemption of tools/closeout.json its reason"),
    (".claude/hooks/guard_commit_message.py", "the guard on commit messages",
     "read each commit message before you commit: no \"Claude-Session:\" line"),
    (".claude/hooks/guard_git.py", "the guard on git commits and pushes",
     "push without --force, -f, --force-with-lease, --mirror or a refspec that starts with \"+\"; an agent commits and "
     "pushes nothing in the project's repository; commit the tracking files only on the default branch, in commits "
     "that hold only them; before a commit on wip/base-update, run git grep -nE "
     "'^(<<<<<<< before updating|>>>>>>> after updating)' and git ls-files --others '*.rej', and resolve what they find; "
     "push, merge and pull only the default branch, wip/ and hold/ branches, and commit only on them; stage files "
     "by name (no -A, no folder); run each commit, push, merge and pull as its own command, with no pipe and not "
     "in the background; "
     "an agent changes no shared working folder (no stash, restore, checkout of paths, hard reset or clean); write "
     "the session's record before the first commit; before a commit that changes records/RULES.md, show the owner "
     "each changed line, before and after, in your own text; "
     "merge into the default branch, or push it, only content on which python3 tools/run_suite.py passed (python3 "
     "tools/suite_record.py says whether the last passing run tested this content)"),
    (".claude/hooks/guard_bash.py", "the guard on copier, on a fetch with a browser's User-Agent and on a run of "
     "the whole suite by hand",
     "before a curl or wget with a browser's User-Agent, run python3 tools/robots_check.py '<URL>' and retry only on "
     "exit 0; run copier update only on wip/base-update; pass --trust to copier update or recopy only on the "
     "owner's yes; before an update that changes the tracking, run python3 tools/switch_tracking.py --to <mode> "
     "and commit what it writes; run the whole suite only through python3 tools/run_suite.py, never by a "
     "command of tools/suite.json typed by hand (a single test file, or a run narrowed to some tests, may run by "
     "hand)"),
    (".claude/hooks/answer_not_option.py", "the note on an answer that is not an option",
     "read each answer to a question: one that is not an option is a question or an instruction, not a decision"),
    (".claude/hooks/web_search_notice.py", "the web search notice",
     "a search result is a lead, not a source: open the page before citing it"),
]


def claude_version():
    """(the version as three numbers, the program it was read from), or (None, why it cannot be read)."""
    programs = []
    pid = os.environ.get("CLAUDE_PID", "")
    if pid.isdigit() and os.path.exists(f"/proc/{pid}/exe"):
        programs.append(f"/proc/{pid}/exe")
    found = shutil.which("claude")
    if found:
        programs.append(found)
    for program in programs:
        try:
            r = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=VERSION_SECONDS)
        except (OSError, subprocess.SubprocessError):
            continue
        m = VERSION.search(r.stdout or "")
        if r.returncode == 0 and m:
            return tuple(int(x) for x in m.groups()), program
    return None, ("no program gave it: " + ", ".join(programs) if programs else
                  "CLAUDE_PID names no running program here, and no command claude is on the PATH")


def version_line():
    """The line on Claude Code's version, for the docstring's reason."""
    least = ".".join(map(str, MIN_VERSION))
    found, where = claude_version()
    if found is None:
        return (f"Claude Code's version: cannot be read ({where}). Check by hand that it is {least} or later "
                "(claude --version): the guards' \"onFailure\" needs it.")
    version = ".".join(map(str, found))
    if found < MIN_VERSION:
        return (f"Claude Code's version: {version} (from {where}), older than {least}. It may not read the "
                "\"onFailure\": \"block\" of the guards' settings entries, so a guard that cannot start or runs past "
                "its time may let the act go ahead. Tell the owner, and ask them to update Claude Code.")
    return f"Claude Code's version: {version} (from {where}), {least} or later, as the guards' \"onFailure\" needs."


def main():
    ap = argparse.ArgumentParser(description="Did this project's hooks run in this session?")
    ap.add_argument("--session")
    a = ap.parse_args()
    sid = a.session or os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not SESSION_ID.fullmatch(sid or ""):
        print("check_hooks.py: no session id is known (CLAUDE_CODE_SESSION_ID is not set and no --session given); "
              "cannot tell whether the hooks ran", file=sys.stderr)
        return 2
    marker = MARKERS / f"hooks_on_{sid}"
    if marker.is_file():
        print(f"Hooks: on (marker {marker.relative_to(ROOT).as_posix()}).")
        print(version_line())
        return 0
    print(f"Hooks: OFF. No marker .claude/state/hooks_on_{sid}: this project's hooks did not run in this session. "
          "The likely cause: the session started outside the project's folder, or hooks are turned off. Tell the "
          "owner now; a session started in the project's folder runs them. Until then, do by hand what each hook "
          "does:")
    print(version_line())
    for hook, what, step in BY_HAND:
        if (ROOT / hook).is_file():
            print(f"- {what} ({hook}): {step}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
