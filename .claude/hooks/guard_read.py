#!/usr/bin/env python3
"""PreToolUse hook on Read: a reader agent reads only what its brief gives it.

A reader review reads a document with what its reader has, and nothing more (the skill
verification, section 5). Inside such an agent, this guard refuses a Read of:
1. a report other than its own (a file of a folder reports/ of the work folder);
2. another brief (a file of a folder briefs/), or a job record (JOB_*.md);
3. the owner's remarks file, the list tools/list_owner_remarks.py writes (its first line);
4. a source its document was made from: a path of the made_from list of the maker it serves
   in the saved plan (tools/check_plan.py: a maker owns the readers listed after it).
A file the brief or the launch message names, by its path or its file name, is given, and
passes; so does such a file under its work-in-progress name, the name with IN_PROGRESS
(".part") added (tools/project_paths.py), as the agent writes its own report first. So does
every other file.

Which agent is a reader. The agent's launch message names its brief,
work/<task>/briefs/BRIEF_<name>.md (tools/job_record.py, brief_of()). The agent is a reader
when the saved plan's entry for that brief has the role "reader"; with no plan entry, when
the brief's first heading holds the word "reader".

What it reads. Claude Code's hooks page gives a tool call inside an agent "agent_id" and
"transcript_path"; the launch message is the latest message sent to the agent that names a
brief (tools/job_record.py, launch_message()), read from the agent's own transcript,
<transcript without .jsonl>/subagents/agent-<agent_id>.jsonl (tools/transcript.py,
subagents_folder()). Claude Code's subagents page gives that place; the rows are not
documented. Where it cannot read the launch message, or the brief it names, the read goes
ahead without the check, and the hook says so and logs a skip (tools/hook_log.py,
skipped()). A message that names no brief is no reader's: its agent
passes in silence. A fault of its own refuses the read, named in the refusal and logged
(fault()). The main session is never checked. Limits: a read through Bash (cat, grep) or the Grep tool is
not seen. Exit 0: the read goes on. Exit 2: refused, the reason on stderr; each refusal is
written to the hooks' log, tools/hook_log.py.
"""
import io
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
CHECK_ROLES = {"verifier", "small check", "delta check", "reader", "correction"}
AGENT_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
HEADING = re.compile(r"^#{1,6}\s+(.+)$", re.M)


def plan_entry(brief, task, root):
    """(the plan's agent entry for the brief, the made_from of the maker it serves), or (None, [])."""
    import project_paths as paths
    try:
        plan = json.loads((pathlib.Path(root) / paths.work() / task / f"PLAN_{task}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, []
    made_from = []
    for a in plan.get("agents") or [] if isinstance(plan, dict) else []:
        if not isinstance(a, dict):
            continue
        if a.get("role") not in CHECK_ROLES:
            made_from = a.get("made_from") if isinstance(a.get("made_from"), list) else []
        if a.get("brief") == brief:
            return a, [m for m in made_from if isinstance(m, str)]
    return None, []


def remarks_file(path):
    import list_owner_remarks as lor
    try:
        with open(path, encoding="utf-8") as f:
            first = f.readline().rstrip("\n")
    except (OSError, UnicodeDecodeError):
        return False
    return first == lor.FIRST_LINE or first in lor.EARLIER_FIRST_LINES


def skip(data, reason):
    """A read let go without the check: said on the error output and logged (tools/hook_log.py, skipped())."""
    import hook_log
    hook_log.skipped("guard_read", data, reason, ROOT)


def verdict(data, root=ROOT):
    import job_record
    import project_paths as paths
    import transcript
    agent = data.get("agent_id")
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    target = ti.get("file_path")
    if not isinstance(agent, str) or not AGENT_ID.fullmatch(agent) or not isinstance(target, str):
        return None
    own = transcript.subagents_folder(data.get("transcript_path") or "") / f"agent-{agent}.jsonl"
    launch = job_record.launch_message(own)
    if not launch:
        skip(data, f"the agent's launch message could not be read from {own}, so the read is not checked")
        return None
    brief, task = job_record.brief_of(launch)
    if not brief:
        return None
    root = pathlib.Path(root)
    try:
        brief_text = (root / brief).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        skip(data, f"the agent's brief {brief} could not be read ({type(e).__name__}), so the read is not checked")
        return None
    entry, made_from = plan_entry(brief, task, root)
    if entry is not None:
        if entry.get("role") != "reader":
            return None
    else:
        title = HEADING.search(brief_text)
        if not title or "reader" not in title.group(1).lower():
            return None
    p = pathlib.Path(os.path.expanduser(target))
    p = p if p.is_absolute() else pathlib.Path(data.get("cwd") or root) / p
    try:
        rel = p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None
    for given in (rel, paths.final_name(rel)):   # the final name of a report under its work-in-progress name too
        if given is not None and (given == brief or given in launch or given in brief_text or re.search(
                rf"(?<![\w./-]){re.escape(pathlib.PurePosixPath(given).name)}(?![\w-])", brief_text + launch)):
            return None
    below = paths.in_work(rel) or ()
    kind = None
    if len(below) >= 3 and below[1] == "reports":
        kind = "a report other than your own"
    elif len(below) >= 3 and below[1] == "briefs":
        kind = "another agent's brief"
    elif len(below) >= 2 and re.fullmatch(r"JOB_.*\.md", below[-1]):
        kind = "a job record"
    elif rel in made_from:
        kind = "a source the document was made from"
    elif p.is_file() and remarks_file(p):
        kind = "the owner's remarks list"
    if kind is None:
        return None
    return (f"Refused: a reader reads only what its brief gives it, the document and what its reader brings (the "
            f"skill verification, section 5). {rel} is {kind}, which your brief does not give you. Read the document as the "
            "brief's reader would, without it; if the brief truly needs it, say so in your report.")


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook's input is not a JSON object")
    if data.get("tool_name") != "Read":
        return 0
    reason = verdict(data)
    if not reason:
        return 0
    try:
        import hook_log
    except Exception as error:   # said, never swallowed: the refusal stays
        print(f"guard_read: the hooks' log could not be loaded ({type(error).__name__}: {error}).", file=sys.stderr)
    else:
        hook_log.record("guard_read", data, reason, ROOT)
    print(reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("guard_read", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_read: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
