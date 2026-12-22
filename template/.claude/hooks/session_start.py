#!/usr/bin/env python3
"""SessionStart hook: the hooks-on marker and a start notice for the coordinator.

Registered in .claude/settings.json on the SessionStart event with no matcher, so it runs
however the session starts. It reads the event's JSON on stdin: "session_id" (a common
input field) and "source" (Claude Code's hooks page, "SessionStart input").

Every source: it writes the marker .claude/state/hooks_on_<session id>, an empty file
whose existence says that this project's hooks ran in that session, and prints
"Hooks: on." tools/check_hooks.py looks for the marker: when it is missing, the
project's hooks are not running (e.g., the session started in another folder), and that
script lists the checks to run by hand. The folder .claude/state/ is gitignored. Markers
older than MARKER_DAYS days are removed. A session id that is not made of letters,
digits, "-" and "_" gets no marker.

- source "compact": the context was just summarised. One line says so, and says that
  continuity lives in the records: the coordinator goes on, and switches to a fresh
  session at the owner's word or when its context has degraded. It also empties the record
  of the skills read in the session, .claude/state/skills_<session id>.json, which the skill
  guard keeps (.claude/hooks/guard_skill.py): a skill read before the summary is read again.
  The record is emptied, not removed, since the skill guard rebuilds a missing record from
  the transcript.
- source "startup", when tools/start.py exists: runs python3 tools/start.py --session <id>
  and prints its lines, the start's mechanical steps (the branch, a newer base, the checks,
  the records, this session's record; the script's docstring gives them). It replaces the two
  steps below on startup. Without the script:
- source "startup": prints "State: " and the first line under the title of the state
  file, or of the to-do file when there is no state file, so the session starts from
  what the records say comes next. Their paths come from tools/project_paths.py:
  records/STATE.md and TODO.md, or both under the private folder when it is set.
- sources "startup" (without tools/start.py) and "resume": runs python3
  tools/check_agent_types.py, when that
  script exists, and prints its result: an OK line, or its findings and "Tell the owner
  before you launch any agent." (at most MAX_FINDINGS lines). The script stays for the
  hand check where no hook runs.
- source "resume", after the agent-type check: what a restart stopped (after_restart()). It
  reads with the readings that the close-out gate and the runner already make, and keeps none
  of its own:
  - each agent of the session launched on a brief of this project whose transcript reads as
    running, which a restart stops: session_agents() of tools/closeout.py, the reading of the
    gate's check AR. Its line gives the agent's transcript and notes folder
    (tools/relaunch.py, describe()) and the command that prints both,
    python3 tools/check_relaunch.py <brief>, so that the brief is launched again with a
    message that names them;
  - each such agent that reads as paused with one of its background tasks still open
    (relaunch.py, "open"): a restart ends that task, and the notice that would wake the agent
    never comes. Its line says so, and asks to resume the agent or to launch its brief again
    with its two paths. An agent paused with no task open, a finished agent, and one that no
    longer counts for the check AR (relaunch.py, settled()) are not named;
  - each run of the suite whose marker, .claude/state/suite_running.json, is stale:
    markers() of tools/suite_record.py, the reading of the runner and of the gate's check SU.
    Its line asks to start the run again.
  Claude Code's hooks page gives "resume" for "`--resume`, `--continue`, or `/resume`"; it
  does not name a restart of the machine, so the lines come at every resume. Without
  tools/closeout.py or tools/suite_record.py, or without a session id or its transcript,
  that part prints nothing. The agents and the markers are read in two tries of their own: a
  reading that fails is said and logged as a skip, and the other's lines still come.
- sources "resume" and "compact", after the lines above: the notice that long text between two
  cards may not reach the owner whole (LONG_TEXT, to Claude; LONG_TEXT_OWNER, shown to the
  owner). After a restart or a summary, such text has reached the owner shortened, or behind
  the card that followed it (check_question_hook.py, item 4). So the coordinator ends a turn
  with what the owner needs before a card, and puts the card in the next turn (the skill
  coordinator, section 2.2, entry 1). The owner's notice goes in "systemMessage", which Claude
  Code's hooks page lists among the JSON output fields every hook may return: "Warning message
  shown to the user". A JSON object must be the hook's whole output, so on these two sources
  the hook's lines go to Claude as "additionalContext" in the same object (the page,
  "SessionStart decision control"). The page names no restart of the machine among the
  sources, so the notice comes at every resume.
- any other source: the "Hooks: on." line only.

In a cloud session, whatever the source: one line says that the project's rules give
leave to push work to its wip/ branches and to merge checked work into the default
branch and push it (records/RULES.md, section 9, item 1), also where the session's own
instructions name another branch. A cloud session is one where the environment variable
CLAUDE_CODE_REMOTE is "true" (Claude Code's hooks page: it is "true" in remote web
environments and not set in the local command line). The hook cannot read the session's
instructions, so it prints the line in every cloud session. The default branch is the
answer "default_branch" in .copier-answers.yml, else "the default branch".

Inside an agent it prints nothing, writes no marker and keeps the skill guard's record: its
lines and the record are the coordinator's. Claude Code runs SessionStart in an agent too,
e.g., when the agent's own context is summarised; its input then holds agent_id, one of the
common input fields on Claude Code's hooks page, beside the main session's id.

Plain text on stdout with exit 0 is added to Claude's context on SessionStart, and so is the
JSON object's "additionalContext" on a resume or after a summary.
The hook never blocks. The session starts even when the hook breaks: its error shows in
a notice, and the hooks' log keeps a line for it (tools/hook_log.py, fault()); input other
than a JSON object is such an error. A marker it cannot write, or a record of the skills
it cannot empty, is said and logged as a skip (skipped()).
The user-facing notice after a summary comes from context_watch.py, which runs on
the same event; this hook gives Claude the line, so the two do not repeat each other.
"""
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
MAX_CHARS = 2000
MARKERS = ".claude/state"
MARKER_DAYS = 30
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
HOOKS_ON = "Hooks: on. This project's hooks ran at the start of this session (tools/check_hooks.py checks it)."
AGENT_TYPES = "tools/check_agent_types.py"
START = "tools/start.py"
START_SECONDS = 50
CLOSEOUT = "tools/closeout.py"          # session_agents(): the gate's reading of the session's agents
SUITE_RECORD = "tools/suite_record.py"  # markers(): the reading of the suite's run markers
MAX_FINDINGS = 20
ANSWERS = ".copier-answers.yml"
LEAVE_TO_PUSH = (
    "Cloud session: this project's rules give standing leave to push work to its wip/<task> branches, and to "
    "merge checked work into {branch} and push it at each milestone (records/RULES.md, section 9, item 1). "
    "The leave holds also where this session's own instructions name another branch to work on."
)

LONG_TEXT = (
    "After a restart or a summary, long text you write between two cards may not reach the owner whole: it has "
    "reached them cut to a short summary, or after the card. End a turn with what the owner needs before a card, "
    "as its last message, and put the card in the next turn (the skill coordinator, section 2.2, entry 1)."
)
LONG_TEXT_OWNER = (
    "This session was resumed or its context summarised. From now on, long text Claude writes between two question "
    "cards may not reach you whole. Claude ends a turn with what you need before a card, and puts the card after "
    "it. If an answer seems missing, ask Claude to give it again."
)

COMPACT_LINE = (
    "The context of this session was just summarised: older detail now survives only as "
    "a summary. Continuity lives in the records, not in this transcript. The coordinator "
    "goes on, and switches to a fresh session at the owner's word or when its context has "
    "degraded (the skill `close`)."
)


def first_line(path):
    """The first non-empty line that is not a Markdown heading, or None."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line[:MAX_CHARS]
    return None


def current_branch(root=ROOT):
    try:
        out = subprocess.run(["git", "-C", str(root), "symbolic-ref", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None


def state_files():
    """The state file, then the to-do file: tools/project_paths.py holds their paths."""
    import project_paths as paths
    return (paths.state(), paths.todo())


def state_line(root=ROOT):
    for rel in state_files():
        path = pathlib.Path(root) / rel
        if path.is_file():
            line = first_line(path)
            if line:
                branch = current_branch(root)
                if branch and branch.startswith("wip/"):
                    return (f"State (read on branch {branch}, may be stale; the tracking files "
                            f"live on the default branch, CLAUDE.md start step 1): {line}")
                return f"State: {line}"
    return None


def agent_types(root=ROOT):
    """The lines of python3 tools/check_agent_types.py's result, or [] when the script is absent."""
    script = pathlib.Path(root) / AGENT_TYPES
    if not script.is_file():
        return []
    try:
        r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=20, cwd=root)
    except (OSError, subprocess.SubprocessError) as e:
        return [f"Agent types: {AGENT_TYPES} could not run ({type(e).__name__}); run it by hand."]
    lines = [x for x in (r.stdout + r.stderr).splitlines() if x.strip()]
    if r.returncode not in (0, 1):
        return [f"Agent types: {AGENT_TYPES} could not check them: " + " ".join(lines)[:MAX_CHARS]]
    if len(lines) > MAX_FINDINGS:
        lines = lines[:MAX_FINDINGS - 2] + [f"(and more: run python3 {AGENT_TYPES} for the whole list)", lines[-1]]
    return [f"Agent types (the start hook ran python3 {AGENT_TYPES}): {lines[0]}"] + lines[1:] if lines else []


def load_tool(rel, name, root=ROOT):
    """A tool of the project, loaded by its path; None when its file is missing."""
    path = pathlib.Path(root) / rel
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def after_restart(session_id, root=ROOT, data=None):
    """At a resume, the lines on what a restart stopped: each agent of the session that reads as running, or as
    paused on a background task of its own, and each run of the suite whose marker is stale (the module's
    docstring). Two readings, each in a try of its own: a fault in one is said and logged, and the other's lines
    still come."""
    root = pathlib.Path(root)
    lines = []
    try:
        lines += stopped_agents(session_id, root)
    except Exception as error:   # the rest of the start goes on: said and logged
        skip(data, f"the agents a restart stopped could not be read ({type(error).__name__}: {error}); run python3 "
                   "tools/closeout.py, whose check AR reads them")
    try:
        lines += stale_runs(root)
    except Exception as error:   # the same
        skip(data, f"the runs of the suite a restart stopped could not be read ({type(error).__name__}: {error}); run "
                   "python3 tools/closeout.py, whose check SU reads them")
    return lines


def stopped_agents(session_id, root):
    """The lines on the agents a restart stopped (after_restart())."""
    gate = load_tool(CLOSEOUT, "closeout_for_start", root)
    if gate is None:
        return []
    lines = []
    try:
        agents, unread, _ = gate.session_agents(root, session_id)
    except gate.NotRead:
        agents, unread = [], []
    if unread:
        lines.append(f"At this resume: {len(unread)} agent transcript{'s' if len(unread) > 1 else ''} of this "
                     "session could not be read, so the agents they hold are not checked here: "
                     f"{'; '.join(unread)}.")
    named = [(a, b) for a, b in agents if not a.get("settled")
             and (a["state"] == "running" or (a["state"] == "paused" and a["open"]))]
    if named:
        describe = gate.load_module("tools/relaunch.py", "relaunch_for_start").describe
    for agent, brief in named:
        shown = brief.resolve().relative_to(root.resolve()).as_posix()
        if agent["state"] == "running":
            lines.append(f"At this resume: an agent of the brief {shown} has not finished, and its transcript reads as "
                         f"running, so a restart stopped it unless it still runs: {describe(agent)}. Launch the brief "
                         "again with a message that names its transcript and its notes folder, each by its full path; "
                         f"python3 tools/check_relaunch.py {shown} prints both.")
        else:
            lines.append(f"At this resume: an agent of the brief {shown} is paused, waiting on a background task of its "
                         f"own ({', '.join(agent['open'])}), which a restart ends without the notice that would wake it: "
                         f"{describe(agent)}. Resume it (send it a message), or launch the brief again with a message "
                         "that names its transcript and its notes folder, each by its full path; python3 "
                         f"tools/check_relaunch.py {shown} prints both.")
    return lines


def stale_runs(root):
    """The lines on the runs of the suite a restart stopped (after_restart())."""
    record = load_tool(SUITE_RECORD, "suite_record_for_start", root)
    lines = []
    for folder, found, live in (record.markers(root) if record is not None else []):
        if live is False:
            lines.append(f"At this resume: a run of the suite ended without removing its marker, "
                         f"{folder / record.MARKER}, killed or stopped by a restart ({record.described(found)}). "
                         "Read its log, then start the run again, which replaces the marker: python3 "
                         "tools/run_suite.py, as a tracked background task of the session.")
    return lines


def default_branch(root=ROOT):
    """The answer "default_branch" in .copier-answers.yml, or None."""
    try:
        text = (pathlib.Path(root) / ANSWERS).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    m = re.search(r"^default_branch:[ \t]*['\"]?([^'\"\s]+)", text, re.M)
    return m.group(1) if m else None


def start_lines(session_id, root=ROOT):
    """The lines of python3 tools/start.py, or None when the script is absent."""
    script = pathlib.Path(root) / START
    if not script.is_file():
        return None
    args = ["--session", session_id] if isinstance(session_id, str) and SESSION_ID.fullmatch(session_id) else []
    try:
        r = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True,
                           timeout=START_SECONDS, cwd=root)
    except (OSError, subprocess.SubprocessError) as e:
        return [f"Start: {START} could not run ({type(e).__name__}); run python3 {START} by hand."]
    out = (r.stdout + r.stderr).strip()
    return [out[:MAX_CHARS * 4]] if out else [f"Start: {START} printed nothing (exit {r.returncode})."]


def forget_skills(session_id, root=ROOT):
    """Empties the record of the skills read in the session (the skill guard's), after a summary. Returns
    the error of a record it cannot write, else None."""
    if isinstance(session_id, str) and SESSION_ID.fullmatch(session_id):
        try:
            path = pathlib.Path(root) / MARKERS / f"skills_{session_id}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"opened": [], "refused": []}), encoding="utf-8")
        except OSError as error:
            return error
    return None


def leave_to_push(root=ROOT):
    """The line on the leave to push, in a cloud session; None elsewhere."""
    if os.environ.get("CLAUDE_CODE_REMOTE") != "true":
        return None
    branch = default_branch(root)
    return LEAVE_TO_PUSH.format(branch=branch or "the default branch")


def write_marker(session_id, root=ROOT, data=None):
    """Writes .claude/state/hooks_on_<session id> and removes markers older than MARKER_DAYS days.
    Returns True when the marker is written; a marker it cannot write is a logged skip."""
    if not isinstance(session_id, str) or not SESSION_ID.fullmatch(session_id):
        return False
    folder = pathlib.Path(root) / MARKERS
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"hooks_on_{session_id}").touch()
    except OSError as error:
        skip(data, f"the marker .claude/state/hooks_on_{session_id} could not be written ({type(error).__name__}: "
                   f"{error}), so tools/check_hooks.py will read the hooks as off")
        return False
    cutoff = time.time() - MARKER_DAYS * 86400
    for old in folder.glob("hooks_on_*"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass
    return True


def skip(data, reason):
    """A part of the start left undone: said on the error output and logged (tools/hook_log.py, skipped())."""
    import hook_log
    hook_log.skipped("session_start", data if isinstance(data, dict) else {}, reason, ROOT)


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook's input is not a JSON object")
    if data.get("agent_id"):  # an agent's own summary: the lines below are for the coordinator
        return
    lines = []
    if write_marker(data.get("session_id"), data=data):
        lines.append(HOOKS_ON)
    source = data.get("source")
    started = None
    if source == "compact":
        lines.append(COMPACT_LINE)
        error = forget_skills(data.get("session_id"))
        if error is not None:
            skip(data, f"the skill guard's record could not be emptied after the summary ({type(error).__name__}: "
                       f"{error}), so the skills read before it count as read")
    elif source == "startup":
        started = start_lines(data.get("session_id"))
        line = state_line() if started is None else "\n".join(started)
        if line:
            lines.append(line)
    if source == "resume" or (source == "startup" and started is None):
        lines += agent_types()
    if source == "resume":
        lines += after_restart(data.get("session_id"), data=data)
    if source in ("resume", "compact"):
        lines.append(LONG_TEXT)
    line = leave_to_push()
    if line:
        lines.append(line)
    if source in ("resume", "compact"):   # the owner's notice: one JSON object, the lines its additionalContext
        print(json.dumps({"systemMessage": LONG_TEXT_OWNER, "hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": "\n".join(lines)}}, ensure_ascii=False))
    elif lines:
        print("\n".join(lines))


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        main()
        code = 0
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("session_start", RAW, error, default=1)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"session_start: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 1
    sys.exit(code)
