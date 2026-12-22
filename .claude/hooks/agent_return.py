#!/usr/bin/env python3
"""The return hook: an agent's report checked before its hand-back, and a note for the coordinator at its stop.

Two events run this file (.claude/settings.json):

1. PreToolUse on SubagentHandback, the tool through which an agent delivers its report in auto
   mode (Claude Code's hooks page, "SubagentStop input": a subagent "that runs with the
   SubagentHandback tool" delivers its report through it; "PreToolUse input", the Agent tool:
   Claude Code provides that tool "in auto mode"). Before the hand-back of an agent of this
   project, the hook checks each report the agent is due to write (the checks below). When one
   fails, it
   denies the hand-back with the reason, which Claude Code gives the agent, telling it to
   hand back again (the page, "PreToolUse ask decisions in auto mode": "To stop a
   SubagentHandback call, return "deny""). One denial per agent, brief and report: the file
   .claude/state/sent_back_<key> marks it. The next hand-back goes ahead, and a report that
   still fails then is a skip in the hooks' log.
2. SubagentStop. In auto mode it checks nothing: the hand-back was the check. Outside auto
   mode an agent has no hand-back and ends with text, so the hook checks the reports at the
   stop; it sends nothing back, and when one fails it writes a note into the job record of
   the brief's task (tools/job_record.py). In both modes it queues a note for the
   coordinator (tools/job_record.py, add_note(); that module names the hooks that show it),
   by how tools/relaunch.py reads the agent's transcript (state()):
   - finished: the agent returned; file its report (python3 tools/file_report.py) and record
     each finding's fate (the skill coordinator, section 8);
   - paused (a background task of its own still open; in auto mode, a round that ended with
     text and no hand-back): no note, since the agent goes on;
   - running, or a transcript it cannot read: a note that the agent stopped, which does not
     say that it returned.
   Limit: outside auto mode, a pause with no background task of the agent's own open reads
   as finished, so its report is checked, and the note queued, before the agent ends.

The commit at a finished return (commit_return()). When the stop reads finished, in a git
repository whose project folder is on a wip/ branch, the hook commits the files the agent
writes that changed: the paths inside the project on each line "Files you write:" of the
messages sent to the agent, its launch and each resume, where a saved plan on such a line
(work/<task>/PLAN_*.json) stands for the writes its entry lists for the brief that message
names, or else for the agent's brief (tools/file_report.py, planned_writes()). A folder takes
in each of its files that changed or is new; a file under its work-in-progress name stays out. git status finds them; the
git guard (.claude/hooks/guard_git.py) is run, as the hook it is, on the add and the commit about
to run, with the session's id and transcript; then git add stages them by name and git commit
--only commits those paths alone, whatever else the index holds. The message names the task,
the agent and its brief, and holds no Claude-Session line. Nothing changed: no commit. On
another branch, after the guard's refusal, or when a git command fails, which is not tried
again, nothing more is committed, and the note names the files and the command; a failure is a
skip in the hooks' log. A new file in the folder of its reports that no such line names, e.g., the
report of a round that a resume named in its text alone, is not committed: the note names it. The commit runs first, inside the CHECKS_BUDGET seconds of the checks below. A stop that does not read finished commits nothing, and its note says so. Where
tools/suite.json holds commands of the suite, the note of a finished return also asks
for the runner, python3 tools/run_suite.py, started as the runner's docstring says under "How
to start it": the suite passes on the content before it is merged into the default branch
(the git guard's merge check).

The checks of a report: it exists, and is not still under its work-in-progress name
(tools/project_paths.py, IN_PROGRESS; the agent is told to rename it). A report that does not
exist is refused with the names Claude Code refuses an agent's Markdown file under (REFUSED_STARTS,
refused_names()): an agent that met that refusal on a scratch file once took it for a refusal of
its report, and gave its report as text; python3
tools/check_style.py on it, and python3 tools/closeout.py --file-checks, whose findings count
where they name it, find nothing (the agent fixes each, or gives its reason in the report: the
skill plain-writing, section 8). The checks of one call share CHECKS_BUDGET seconds, under the
120 that its settings entry gives the hook: past those, Claude Code cancels a hook and the act
goes ahead with no row (its hooks page, "Timeouts"). The file checks run once per call, for all
its reports. A check left with less than CHECK_LEAST seconds does not run: a skip.

Which agents, which reports. An agent of this project is one whose message names a brief,
work/<task>/briefs/BRIEF_<name>.md: the latest message sent to it that names one, its launch
or a resume with a correction round's brief (tools/job_record.py, launch_message()). Its
reports are the paths that lie in a folder reports/ of the work folder on the latest line
"Files you write:" that names one, of all the messages sent to it: a resume that gives the
round's report a new name gives it on a line of its own (the skill coordinator, section 7,
item 2). The relaunch hook holds the reading of that line and refuses a launch without it
(.claude/hooks/check_relaunch_hook.py, files_you_write()); no hook checks a resume's message.

Claude Code's two read-only agents, "web-fetch" and "claude-code-guide" (READ_ONLY_BUILT_INS
in tools/check_agent_types.py), write no report: the hook does not read them; nor Claude
Code's internal agents, whose "agent_type" is empty (the page, "SubagentStop input").

Its input (Claude Code's hooks page): "hook_event_name", "session_id"; "agent_id" and
"agent_type", which an input carries inside an agent ("Common input fields"); at the stop,
"agent_transcript_path" and "permission_mode". The page gives that field as the "Current
permission mode", "auto" among its values, and warns: "Not all events receive this field".
At a stop the session is in auto mode when the field is "auto", or when the agent's
transcript shows the hand-back tool (tools/relaunch.py, has_handback()); a hand-back itself
comes only in auto mode. Before a hand-back the hook reads the agent's own transcript beside
the session's, <"transcript_path" without .jsonl>/subagents/agent-<agent_id>.jsonl
(tools/transcript.py, subagents_folder()), or "transcript_path" itself where it names that
file: the page does not say which transcript a hook inside an agent is given. The rows of a
transcript are Claude Code's, not documented.

Its answers: exit 0, with the denial as JSON ("permissionDecision": "deny") before a hand-back.
Each denial is logged (tools/hook_log.py, record()), and so is each place where an agent goes
on without the check (skipped()): a launch message it cannot read, no line "Files you write:"
or no report on one, a check that could not run, a mark it cannot write, a report that still
fails after its denial, no job record for the note. A hand-back that goes ahead after such a
skip of the same call writes no "passed" row, which would claim checks that failed or did not
run; one whose reports now pass does. A fault of its own is logged too
(fault()), said on the error output, and exits 1 on both events: neither the hand-back nor the
stop is held up by it. Before a hand-back that is the owner's exception to the code by event
(tools/hook_log.py, FAULT_EXCEPTIONS): a hand-back denied again and again ends the agent without
delivering its report (the page, "PreToolUse ask decisions in auto mode"), and the gate's file
checks come again when it is filed (tools/file_report.py). Its settings entry exits 1 too when this
file is missing.
"""
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
HOOK = "agent_return"
SHOWN = 10
STARTED = time.monotonic()
CHECKS_BUDGET = 100   # seconds for every check of one call, under the 120 of the hook's settings entry
CHECK_LEAST = 5       # a check left with less time than this does not run: a skip
GUARD_SECONDS = 30    # the git guard's run on the commit at a return, inside CHECKS_BUDGET
STATE = ROOT / ".claude" / "state"
SKIPS = []            # the skips of this call: a hand-back let go after one writes no "passed" row
FILE_CHECKS = {}      # the file checks' (exit code, output) of this call, run once for all its reports


def skip(data, reason):
    """An agent let go without the hook's check: said on the error output and logged."""
    import hook_log
    SKIPS.append(reason)
    hook_log.skipped(HOOK, data, reason, ROOT)


def log(data, reason, act):
    """A denial, or a pass after one, in the hooks' log; a log that cannot be loaded is said."""
    try:
        import hook_log
    except Exception as error:   # said, never swallowed: the hook's answer stays
        print(f"{HOOK}: the hooks' log could not be loaded ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    hook_log.record(HOOK, data, reason, ROOT, act=act)


def read_only(kind):
    """True for one of Claude Code's two read-only agents; False where tools/check_agent_types.py is missing."""
    try:
        import check_agent_types
    except ImportError:
        return False
    return check_agent_types.is_read_only(kind)


def files_you_write(text):
    """The paths of the line "Files you write:", by the relaunch hook's reading of it; None without the line."""
    path = ROOT / ".claude" / "hooks" / "check_relaunch_hook.py"
    spec = importlib.util.spec_from_file_location("check_relaunch_hook", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.files_you_write(text)


def from_root(given):
    """A path as a message writes it, from the root; None when it lies outside the project."""
    p = pathlib.Path(os.path.expanduser(given))
    p = p if p.is_absolute() else ROOT / p
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return None


def named_paths(launch):
    """The paths the message's line "Files you write:" names inside the project, each from the root, once, in
    order; None when the message has no such line."""
    named = files_you_write(launch)
    if named is None:
        return None
    out = []
    for given in named:
        rel = from_root(given)
        if rel is not None and rel not in out:
            out.append(rel)
    return out


def reports_of(launch):
    """The reports the message's line "Files you write:" names, each by its path from the root, in order;
    None when the message has no such line."""
    import project_paths as paths
    named = named_paths(launch)
    if named is None:
        return None
    out = []
    for rel in named:
        below = paths.in_work(rel) or ()
        if len(below) >= 3 and below[1] == "reports" and rel.endswith(".md"):
            out.append(rel)
    return out


def due(data, transcript, job_record):
    """(the brief, its task, the reports due, the messages sent to the agent, its launch and each resume, in
    order) of the agent whose transcript is `transcript`; None for an agent that carries out no brief, and
    None, with a logged skip, where they cannot be read."""
    launch = job_record.launch_message(transcript)
    if not launch:
        skip(data, f"the agent's launch message could not be read from {transcript}, so its report is not checked")
        return None
    brief, task = job_record.brief_of(launch)
    if not brief:
        return None   # no brief: an agent of no plan, which owes no report
    sent = job_record.messages(transcript) or [launch]
    lines = [m for m in sent if files_you_write(m) is not None]
    if not lines:
        skip(data, f"no message sent to the agent {brief} has a line \"Files you write:\", so its report is "
                   "not known and not checked")
        return None
    reports = next((r for r in map(reports_of, reversed(lines)) if r), [])
    if not reports:
        skip(data, f"no line \"Files you write:\" of the messages sent to the agent {brief} names a file in a "
                   "folder reports/, so no report is checked")
        return None
    return brief, task, reports, sent


def run(*args):
    """(exit code, output) of a check, within the time left of this call's CHECKS_BUDGET; (None, why) when it
    had less than CHECK_LEAST seconds left, could not run, or ran past the time left."""
    shown = f"python3 {' '.join(args)}"
    left = CHECKS_BUDGET - (time.monotonic() - STARTED)
    if left < CHECK_LEAST:
        return None, f"{shown} did not start: the {CHECKS_BUDGET} seconds this call's checks share are spent"
    try:
        r = subprocess.run([sys.executable, *args], capture_output=True, text=True, timeout=left, cwd=ROOT)
    except subprocess.TimeoutExpired:
        return None, f"{shown} ran past the {left:.0f} seconds left of the {CHECKS_BUDGET} this call's checks share"
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"{shown} could not run ({type(e).__name__})"
    return r.returncode, r.stdout + r.stderr


def findings(rel):
    """(the style check's flags on the report and the file checks' findings that name it, the checks that
    could not run)."""
    found, failed = [], []
    if (ROOT / "tools" / "check_style.py").is_file():
        code, out = run("tools/check_style.py", rel)
        if code is None:
            failed.append(out)
        elif code:
            found += [x for x in out.splitlines() if x.strip()]
    if (ROOT / "tools" / "closeout.py").is_file():
        if "run" not in FILE_CHECKS:   # the same findings for every report of the call
            FILE_CHECKS["run"] = run("tools/closeout.py", "--file-checks")
        code, out = FILE_CHECKS["run"]
        if code is None:
            failed.append(out)
        elif code:
            found += [x for x in out.splitlines() if rel in x]
    return found, failed


# The names of an agent's Markdown files that Claude Code refuses to write: those that begin with one of these words,
# in any letter case (the standing block, item 7).
REFUSED_STARTS = ("report", "summary", "findings", "analysis")


def refused_names(rel):
    """The refusal's sentences on the names Claude Code refuses: why an earlier write may have failed, and where the
    report goes."""
    name = pathlib.PurePosixPath(rel).name
    said = ("Claude Code refuses an agent's write of a Markdown file whose name begins with report, summary, findings "
            "or analysis, in any letter case, e.g., a draft report.md in a scratch folder.")
    if name.lower().startswith(REFUSED_STARTS):
        return (f"{said} The name {name} begins with one of them, so tell the coordinator, and give your report in "
                "your hand-back.")
    return (f"{said} Such a refusal is of that one file, not of your report: the name {name} begins with none of "
            f"them. Write your report with the Write tool to {rel}, the path your brief names.")


def check(data, rel):
    """(what fails in the report at `rel`, in words for the agent, or None; the lines for the job record)."""
    import project_paths as paths
    if not (ROOT / rel).is_file():
        part = paths.in_progress(rel)
        if (ROOT / part).is_file():
            return (f"Your report is still under its work-in-progress name, {part}. Finish it, then rename it to "
                    f"{rel} as your last act (the standing block, item 10)."), [f"still under its name {part}"]
        return (f"Your report, {rel}, does not exist. Write it before you hand over, as your brief asks; if you "
                "could not finish, write in it what you did and what you could not do. " + refused_names(rel)), \
            ["it does not exist"]
    found, failed = findings(rel)
    for why in failed:
        skip(data, f"a check of the report {rel} did not run: {why}")
    if not found:
        return None, []
    listed = found[:SHOWN] + ([f"(and {len(found) - SHOWN} more)"] if len(found) > SHOWN else [])
    return (f"The style check and the file checks flag your report, {rel}:\n" + "\n".join(listed) + "\nFix each, or "
            "give its reason in your report (the skill plain-writing, section 8), then hand over again."), listed


def mark_of(agent, brief, rel):
    """The file that marks the one denial of this agent's report for this brief."""
    return STATE / f"sent_back_{hashlib.sha256(f'{agent}|{brief}|{rel}'.encode()).hexdigest()[:16]}"


def before_hand_back(data, job_record, transcript_module):
    """Deny the hand-back once per agent and report whose report fails its checks."""
    agent, kind = data.get("agent_id"), data.get("agent_type")
    if not isinstance(agent, str) or not agent or read_only(kind):
        return 0
    transcript = data.get("transcript_path")
    if not isinstance(transcript, str) or not transcript.strip():
        skip(data, "the input gives no transcript_path, so the agent's launch message is not read")
        return 0
    own = pathlib.Path(os.path.expanduser(transcript))
    if own.name != f"agent-{agent}.jsonl":
        own = transcript_module.subagents_folder(transcript) / f"agent-{agent}.jsonl"
    found = due(data, own, job_record)
    if found is None:
        return 0
    brief = found[0]
    act = f"SubagentHandback of agent {agent}"
    failing = []
    for rel in found[2]:
        reason, _ = check(data, rel)
        if reason is None:
            continue
        if mark_of(agent, brief, rel).exists():
            skip(data, f"the report {rel} still fails its checks after one denied hand-back, and this hand-back goes "
                       f"ahead: {reason.splitlines()[0]}")
            continue
        failing.append((rel, reason))
    if not failing:
        if not SKIPS:   # after a skip, "passed" would claim checks that failed or did not run
            log(data, None, act)   # a pass after this agent's denial, listed at the close
        return 0
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        for rel, _ in failing:
            mark_of(agent, brief, rel).touch()
    except OSError as e:   # a denial it cannot mark would come back at every hand-back
        skip(data, f"the mark of its one denial could not be written ({type(e).__name__}: {e}), so the hand-back goes "
                   "ahead unchecked")
        return 0
    reason = "\n\n".join(r for _, r in failing)
    log(data, reason, act)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    return 0


def to_commit(data, sent, brief):
    """The paths the commit at the return takes in, from the root, once each, in order: those of the line "Files
    you write:" of each message sent to the agent (`sent`), as the module's docstring reads them."""
    import job_record
    import project_paths as paths
    out, read = [], set()
    for message in sent:
        given = job_record.brief_of(message)[0] or brief
        for rel in named_paths(message) or []:
            below = paths.in_work(rel) or ()
            writes = [rel]
            if len(below) == 2 and re.fullmatch(r"PLAN_[^/]*\.json", below[1]):
                import file_report
                writes = file_report.planned_writes([from_root(given) or given])
                if writes is None:
                    if (rel, given) not in read:
                        skip(data, f"no entry of the saved plan {rel} names the brief {given}, so the files it stands "
                                   "for on the line \"Files you write:\" are not committed")
                    writes = []
                read.add((rel, given))
            out += [w for w in writes if w and w not in out]
    return out


def listing(names):
    names = list(names)
    return ", ".join(names[:SHOWN]) + (f" and {len(names) - SHOWN} more" if len(names) > SHOWN else "")


def guard(data, command):
    """None when the git guard lets `command` run in the project folder; else why not, in words. A guard that
    gives no answer is a skip."""
    path = ROOT / ".claude" / "hooks" / "guard_git.py"
    given = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(ROOT),
             "tool_input": {"command": command, "description": "the commit at an agent's return"}}
    for key in ("session_id", "transcript_path"):
        if isinstance(data.get(key), str):
            given[key] = data[key]
    seconds = max(CHECK_LEAST, min(GUARD_SECONDS, CHECKS_BUDGET - (time.monotonic() - STARTED)))
    r, failed = None, None
    try:
        if not path.is_file():
            failed = "the git guard, .claude/hooks/guard_git.py, is missing"
        else:
            r = subprocess.run([sys.executable, str(path)], input=json.dumps(given), capture_output=True, text=True,
                               timeout=seconds, cwd=ROOT)
    except subprocess.TimeoutExpired:
        failed = f"the git guard gave no answer within {seconds:.0f} seconds"
    except (OSError, subprocess.SubprocessError) as e:
        failed = f"the git guard could not run ({type(e).__name__}: {e})"
    if failed:
        skip(data, f"the agent's files are not committed: {failed}")
        return f"{failed}, and the hook commits nothing unchecked."
    asked = '"ask"' in r.stdout
    if r.returncode == 0 and not asked:
        return None
    said = " ".join(r.stderr.split()) or " ".join(r.stdout.split()) or f"it exited {r.returncode}"
    return f"the git guard {'asks the owner first' if asked else 'refused it'}: {said}"


def changed(reader, files):
    """[(git status's two letters, path)] of each of the files, or of the files in the folders, that changed or
    is new; a file under its work-in-progress name left out."""
    import project_paths as paths
    out = reader.git_read(str(ROOT), "--literal-pathspecs", "status", "--porcelain", "-z", "--no-renames",
                          "--untracked-files=all", "--", *files)[1]
    found = [(e[:2], e[3:]) for e in out.split("\0") if len(e) > 3]
    return [(xy, p) for xy, p in found if not p.endswith(paths.IN_PROGRESS)]


def unnamed(reports, files):
    """The new files in the folders of the agent's reports that are not among `files`, nor under their
    work-in-progress name: written under a name no line "Files you write:" gives, by the agent or by another.
    [] where git or its reader gives no answer."""
    import project_paths as paths
    try:
        import guard_bash as reader
    except ImportError:
        return []
    folders = list(dict.fromkeys(pathlib.PurePosixPath(r).parent.as_posix() + "/" for r in reports))
    try:
        if not folders or reader.repo(str(ROOT)) is None:
            return []
        out = reader.git_read(str(ROOT), "--literal-pathspecs", "status", "--porcelain", "-z", "--no-renames",
                              "--untracked-files=all", "--", *folders)[1]
    except reader.GitUnavailable:
        return []
    found = [e[3:] for e in out.split("\0") if e.startswith("?? ")]
    return [p for p in found if p not in files and not p.endswith(paths.IN_PROGRESS)]


def commit_return(data, agent, kind, brief, task, sent, reports=()):
    """At a finished return, the agent's files that changed committed on a wip/ branch: the module's docstring.
    The note's sentences on it, or "" in a project that is no git repository."""
    if not (ROOT / ".git").exists():
        return ""
    files = to_commit(data, sent, brief)
    if not files:
        return ""
    said = commit_files(data, agent, kind, brief, task, files)
    stray = unnamed(reports, files)
    if stray:
        said += (f" Not committed, as no line \"Files you write:\" of the messages sent to it names them: "
                 f"{listing(stray)}, new in the folder of its reports. Find who wrote each; a resume names the "
                 "files it has the agent write on a line of its own (the skill coordinator, section 7, item 2).")
    return said.strip()


def commit_files(data, agent, kind, brief, task, files):
    """The commit of the `files` that changed, as the module's docstring says, and the note's sentence on it."""
    try:
        import guard_bash as reader
    except ImportError as error:
        skip(data, f"the agent's files are not committed: the git guard's reader cannot be loaded ({error})")
        return (f"Its files are not committed: .claude/hooks/guard_bash.py cannot be loaded. Its files: "
                f"{listing(files)}.")
    try:
        r = reader.repo(str(ROOT))
        found = changed(reader, files) if r is not None else []
    except reader.GitUnavailable as error:
        skip(data, f"the agent's files are not committed: {error}")
        return f"Its files are not committed: git gave no answer ({error}). Its files: {listing(files)}."
    if not found:
        return "None of the files it writes changed, so nothing is committed." if r is not None else ""
    names = [p for _, p in found]
    if not (r.branch or "").startswith("wip/"):
        return (f"Its files are not committed: the project folder is on {r.branch or 'no branch'}, and the hook "
                f"commits only on a wip/ branch. Changed: {listing(names)}.")
    head = f"{task}: the work of agent {agent} ({kind or 'no type'}), brief {pathlib.PurePosixPath(brief).name}"
    body = (f"Committed at the agent's return by .claude/hooks/agent_return.py: the files on its line \"Files you "
            f"write:\" that changed.\n\nBrief: {from_root(brief) or brief}")
    add = ["--literal-pathspecs", "add", "--", *[p for xy, p in found if xy[1] != " "]]
    commit = ["--literal-pathspecs", "commit", "--only", "-q", "-m", head, "-m", body, "--"]
    steps = ([add] if len(add) > 3 else []) + [commit + names]
    line = " && ".join(shlex.join(["git", *s]) for s in steps)
    refused = guard(data, line)
    if refused:
        return f"Its files are not committed, since {refused} Changed: {listing(names)}. The command: {line}"
    try:
        for step in steps:
            done = shlex.join(["git", *step])
            if step[1] == "commit":   # an added file removed again leaves nothing of its own to commit
                staged = reader.git_read(str(ROOT), "--literal-pathspecs", "diff", "--cached", "--name-only",
                                         "--no-renames", "-z", "HEAD", "--", *names)[1]
                step = commit + [p for p in staged.split("\0") if p]
                if len(step) == len(commit):
                    return "Its changed files hold nothing to commit once staged, so nothing is committed."
                done = shlex.join(["git", *step])
            result = reader.run_git(str(ROOT), *step)
            if result.returncode != 0:
                raise reader.GitUnavailable((result.stderr.strip().splitlines() or [f"exit {result.returncode}"])[-1])
    except reader.GitUnavailable as error:
        skip(data, f"the agent's files are not committed: {done} failed ({error})")
        return (f"Its files are not committed: {done} failed ({error}), and the hook does not try again. Changed: "
                f"{listing(names)}. The command: {line}")
    try:
        sha = reader.git_read(str(ROOT), "rev-parse", "--short", "HEAD")[1].strip()
    except reader.GitUnavailable as error:
        sha = f"its id unread ({error})"
    return f"Its files are committed on {r.branch}, {sha}: {listing(step[len(commit):])}."


def runner_line(data):
    """The note's line that asks for the suite's run on the returned content, or "" when tools/suite.json
    lists no command."""
    try:
        import suite_record
    except ImportError:
        if (ROOT / "tools" / "suite.json").is_file():
            skip(data, "the note does not ask for the suite's run: tools/suite_record.py is missing")
        return ""
    try:
        listed = suite_record.commands(ROOT)
    except ValueError as error:
        return f"The list of the suite's commands cannot be read ({error}): fix it, then run the suite."
    if not listed:
        return ""
    default = "the default branch"   # unnamed where the reader is missing or git gives no answer
    try:
        import guard_bash
        default = guard_bash.default_branch(str(ROOT)) or default
    except ImportError:
        pass
    except guard_bash.GitUnavailable:
        pass
    return (f"Run the suite on this content now, as a tracked background task of the session with a time limit of 2 "
            f"hours: python3 tools/run_suite.py (with --background, detached, for a run past 2 hours or a tool without "
            f"tracked tasks); it passes before a merge into {default}.")


def at_stop(data, job_record):
    """At the stop: outside auto mode, the job record's note on a report that fails; in any mode, the note
    queued for the coordinator."""
    import relaunch
    agent, kind = data.get("agent_id"), data.get("agent_type")
    if kind == "" or read_only(kind):
        return 0
    path = data.get("agent_transcript_path")
    if not isinstance(path, str) or not path.strip():
        skip(data, "the input gives no agent_transcript_path, so the agent's launch message is not read")
        return 0
    found = due(data, path, job_record)
    if found is None:
        return 0
    brief, task, reports, sent = found
    try:
        rows = relaunch.read_rows(pathlib.Path(os.path.expanduser(path)))
    except relaunch.Unreadable:
        rows = None
    auto = data.get("permission_mode") == "auto" or bool(rows and relaunch.has_handback(rows))
    state = relaunch.state(rows, auto=auto) if rows else None
    if state == "paused":
        return 0
    session = data.get("session_id")
    committed = commit_return(data, agent, kind, brief, task, sent, reports) if state == "finished" else ""
    if not auto:
        lines = []
        for rel in reports:
            reason, said = check(data, rel)
            if reason is not None:
                lines.append(f"- `{rel}`: " + "; ".join(said))
        if lines:
            entry = [f"- Agent {agent}, type `{kind or 'unknown'}`, brief `{brief}`. Outside auto mode it hands over "
                     "with text, so the hook checked its report at its stop and sent nothing back:"] + lines
            record = job_record.record_of_task(task, ROOT)
            if not job_record.append(record, f"Agent {agent} stopped with a report that fails its checks", entry,
                                     session, ROOT):
                skip(data, f"no job record of the task {task} exists, so the note that the report fails its checks is "
                           "not written")
    named = ", ".join(reports)
    if state == "finished":
        text = (f"Agent {agent} returned ({brief}). File its report {named} (python3 tools/file_report.py), and "
                "record each finding's fate in the job record (the skill coordinator, section 8).")
        text = " ".join(t for t in (text, committed, runner_line(data)) if t)
    else:
        text = (f"Agent {agent} stopped ({brief}), and its transcript does not show that it finished: read its last "
                f"message, then file its report {named} (python3 tools/file_report.py), or resume it.")
        if (ROOT / ".git").exists():
            text += " Its files are not committed: the hook commits them only at a finished return."
    job_record.add_note(session, text, ROOT)
    return 0


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook's input is not a JSON object")
    import job_record   # before any early return: a fault of the helper is the hook's own
    event = data.get("hook_event_name")
    if event == "PreToolUse" and data.get("tool_name") == "SubagentHandback":
        import transcript
        return before_hand_back(data, job_record, transcript)
    if event == "SubagentStop":
        return at_stop(data, job_record)
    return 0


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, exit 1 on both events
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("agent_return", RAW, error, default=1)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"agent_return: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 1
    sys.exit(code)
