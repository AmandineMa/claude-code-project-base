#!/usr/bin/env python3
"""hook_log.py: the hooks' log (refusals, passes, faults and skips), its counts at the close, and quiet notes.

The log. The hooks of .claude/hooks/ add lines to .claude/state/hook_log.jsonl: the time, the
session, the hook, its check, the act and the result. Four results:
  - "refused": a guard refused a call, or sent a reply or an agent back (record()). The check is
    the first sentence of its reason, "Refused:" set aside, cut to 80 characters.
  - "passed": the same hook let through, later in the same session, an act it refused (record()).
  - "fault": the hook's own error (fault()). The check is the error's class and message.
  - "skipped": a place where a hook let an act go without doing its job (skipped()). The check is
    the reason.
The act is keyed coarsely, so that a reworded retry keeps its key. A guard gives it to record():
the program and subcommand of the call it refused, e.g., "Bash git commit", with the repository it
acts in ("repo"), so that a refusal and its passing retry pair up. Without it, act_key() reads it
from the input: the tool with, for a Bash command, its first two words, for a write its file, for a
launch its agent type; "card" for a question, "reply" for the end of a turn. An input without a
session id, as a test's that runs a hook in place, is not logged. A failed write of the log never
changes a hook's answer, and it is never swallowed: record(), fault() and skipped() say it on the
error output, "The hooks' log could not be written (<error>)", and return the error.

A hook's own error. Each hook's outermost handler gives its error to fault(), which writes the
line, writes one line of error output naming the hook and the error, and returns the code the
hook ends with, by its event (FAULT_CODES): 2 before a tool (PreToolUse) and after one
(PostToolUse, PostToolUseFailure), so that a guard refuses and Claude reads the error; 1 on the
owner's messages (UserPromptSubmit, UserPromptExpansion), the stop (Stop, SubagentStop) and the
start (SessionStart), so that the act goes ahead with a notice. One exception, by the owner's
ruling (FAULT_EXCEPTIONS): the return hook exits 1 before a hand-back too, so that its own fault
lets the agent's report be delivered. A hook wired on several events
reads "hook_event_name" from its input; an input whose event cannot be read takes the code the
hook gives as its default. The handler passes the raw bytes of its input, so that an input that
is not JSON, or not UTF-8, still gives its session id and its event where they can be read.

The counts. `python3 tools/hook_log.py counts [--session ID]` prints, for the close (the
skill close, section 3), the refusals per hook and per check, then each refusal followed by
a passing retry of the same act, then the faults and the skips per hook, each with its error or
reason. Each such retry is checked by hand: it met the guard's goal,
or it got round the guard by a rewording (the skill coordinator, section 2.1, item 7). Without
--session it counts every session in the log.

Quiet notes. note(session, text) gives the text of a note that a hook is about to show, or ""
when it is the same text as the last note shown in the session: a note that repeats word for
word adds no fact. A refusal is always given in full.

Exit 0: printed. Exit 2: a wrong use of the command line.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOG = pathlib.Path(".claude") / "state" / "hook_log.jsonl"
STATE = pathlib.Path(".claude") / "state"
# The code a hook ends with on its own error, by its event: a refusal before a tool and the error
# shown to Claude after one; a notice, with the act going ahead, on the owner's messages, the stop
# and the start.
FAULT_CODES = {"PreToolUse": 2, "PostToolUse": 2, "PostToolUseFailure": 2, "UserPromptSubmit": 1,
               "UserPromptExpansion": 1, "Stop": 1, "SubagentStop": 1, "SessionStart": 1}
# The owner's exceptions, (hook, event): code. Before a hand-back, the return hook's own fault lets the
# hand-back go with a notice: Claude Code ends an agent whose hand-back is denied again and again without
# delivering its report (its hooks page, "PreToolUse ask decisions in auto mode"), and the hook guards no
# harm (the owner's ruling "Let it through").
FAULT_EXCEPTIONS = {("agent_return", "PreToolUse"): 1}


def act_key(data):
    """The coarse key of the act a hook input carries."""
    tool = data.get("tool_name") or data.get("hook_event_name") or ""
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    if tool == "Bash":
        words = re.findall(r"[A-Za-z0-9_./-]+", str(ti.get("command", "")))
        words = [w for w in words if not w.startswith("-")]
        return "Bash " + " ".join(words[:2])
    if tool in ("Write", "Edit", "NotebookEdit", "Read"):
        return f"{tool} {ti.get('file_path') or ti.get('notebook_path') or ''}"
    if tool in ("Agent", "Task"):
        return f"Agent {ti.get('subagent_type') or ''}"
    if tool == "AskUserQuestion":
        return "card"
    if tool == "Skill":
        return f"Skill {ti.get('skill') or ''}"
    if data.get("hook_event_name") in ("Stop", "SubagentStop"):
        return "reply" if data.get("hook_event_name") == "Stop" else f"agent {data.get('agent_type') or ''}"
    return tool


def check_of(reason):
    """The check a refusal names: its first sentence, "Refused:" or "Refused by the ...:" set aside."""
    text = re.sub(r"^\s*Refused(?: by [^:]{1,60})?:\s*", "", reason.strip())
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0][:80]


def _session(data):
    value = data.get("session_id") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value else None


def _input(data):
    """The hook's input as a dict, from a dict, a text or the raw bytes of stdin. Where it is not a
    JSON object, the session id, the event and the tool are read from the raw text, if it holds them."""
    if isinstance(data, dict):
        return data
    text = data.decode("utf-8", "replace") if isinstance(data, (bytes, bytearray)) else str(data or "")
    try:
        found = json.loads(text)
    except ValueError:
        found = None
    if isinstance(found, dict):
        return found
    out = {}
    for key in ("session_id", "hook_event_name", "tool_name"):
        m = re.search(r'"' + key + r'"\s*:\s*"([^"\\]+)"', text)
        if m:
            out[key] = m.group(1)
    return out


def _error_text(error):
    """An error as "<class>: <message>", on one line."""
    message = " ".join(str(error).split())
    return f"{type(error).__name__}: {message}"[:300] if message else type(error).__name__


def _act(data):
    try:
        return act_key(data)
    except Exception:  # an input of an odd shape still gets its line, with no act
        return ""


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def exit_code(data, default=1, hook=None):
    """The code a hook ends with on its own error, by the event its input names (FAULT_CODES, or the
    hook's own exception in FAULT_EXCEPTIONS); `default` when the input names none that FAULT_CODES holds."""
    event = _input(data).get("hook_event_name")
    return FAULT_EXCEPTIONS.get((hook, event), FAULT_CODES.get(event, default))


def _append(root, row):
    path = pathlib.Path(root) / LOG
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _refused_file(root, session):
    return pathlib.Path(root) / STATE / f"refused_{hashlib.sha256(session.encode()).hexdigest()[:16]}.json"


def record(hook, data, reason, root=ROOT, act=None, repo=None):
    """Log a refusal (reason given) or, for an act this hook refused earlier in the session, a pass.
    `act` is the act the guard refused, e.g., "Bash git commit", and `repo` the repository it acts
    in; without `act`, act_key() reads it from the input. A pass pairs with a refusal of the same
    hook, act and repository. An input without a session, as a test's or a script's, is not logged:
    Claude Code's carry one. A failed write is said on the error output; the error is returned, else None."""
    try:
        data = data if isinstance(data, dict) else {}
        session, key = _session(data), act or act_key(data)
        if session is None:
            return None
        pair = [hook, f"{key} in {repo}" if repo else key]
        where = {"repo": repo} if repo else {}
        refused = _refused_file(root, session)
        keys = json.loads(refused.read_text(encoding="utf-8")) if refused.is_file() else []
        if reason:
            _append(root, {"time": _now(), "session": session, "hook": hook, "check": check_of(reason),
                           "act": key, **where, "result": "refused"})
            if pair not in keys:
                refused.parent.mkdir(parents=True, exist_ok=True)
                refused.write_text(json.dumps(keys + [pair]), encoding="utf-8")
        elif pair in keys:
            _append(root, {"time": _now(), "session": session, "hook": hook, "check": "", "act": key,
                           **where, "result": "passed"})
            refused.write_text(json.dumps([k for k in keys if k != pair]), encoding="utf-8")
    except Exception as error:  # the log never changes a guard's answer, and its fault is said
        print(f"The hooks' log could not be written ({_error_text(error)}).", file=sys.stderr)
        return error
    return None


def _write(root, row):
    """Append one row; the error of a failed write, or None."""
    try:
        _append(root, row)
    except Exception as error:
        return error
    return None


def fault(hook, data, error, root=ROOT, default=1):
    """A hook's own error: a "fault" line in the log (when the input gives a session id), one line
    of error output, and the code the hook ends with, by its event (exit_code()). `data` is the
    input as read: a dict, or the raw bytes of stdin; `default` is the code for an input that names
    no event, the lowest code among the hook's events."""
    found = _input(data)
    what = _error_text(error)
    said = "Not logged: its input gives no session id."
    session = _session(found)
    if session:
        failed = _write(root, {"time": _now(), "session": session, "hook": hook, "check": what[:200],
                               "act": _act(found), "result": "fault"})
        said = (f"The hooks' log could not be written ({_error_text(failed)})." if failed
                else "Logged as a fault in the hooks' log.")
    print(f"{hook}: the hook itself failed ({what}). {said}", file=sys.stderr)
    return exit_code(found, default, hook)


def skipped(hook, data, reason, root=ROOT):
    """A place where a hook lets an act go without doing its job: a "skipped" line in the log with
    the reason (when the input gives a session id), and one line of error output. The error of a
    failed write is said and returned, else None."""
    found = _input(data)
    why = " ".join(str(reason).split()).rstrip(". ")
    failed = None
    session = _session(found)
    if session:
        failed = _write(root, {"time": _now(), "session": session, "hook": hook, "check": why[:200],
                               "act": _act(found), "result": "skipped"})
    tail = f" The hooks' log could not be written ({_error_text(failed)})." if failed else ""
    print(f"{hook}: skipped its check: {why}.{tail}", file=sys.stderr)
    return failed


def note(session, text, root=ROOT):
    """The note's text, or "" when it repeats the last note shown in this session."""
    try:
        path = pathlib.Path(root) / STATE / f"last_note_{hashlib.sha256(session.encode()).hexdigest()[:16]}"
        digest = hashlib.sha256(text.encode()).hexdigest()
        if path.is_file() and path.read_text(encoding="utf-8") == digest:
            return ""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(digest, encoding="utf-8")
    except OSError:
        pass
    return text


def rows(root=ROOT, session=None):
    path = pathlib.Path(root) / LOG
    out = []
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and (session is None or row.get("session") == session):
            out.append(row)
    return out


def per_hook(title, found):
    """A title with its count, then the count per hook and, under each, per check."""
    per = {}
    for r in found:
        per.setdefault(r.get("hook", "?"), {}).setdefault(r.get("check", ""), 0)
        per[r.get("hook", "?")][r.get("check", "")] += 1
    lines = [f"{title}: {len(found)}."]
    for hook in sorted(per):
        lines.append(f"- {hook}: {sum(per[hook].values())}")
        lines += [f"  - {n} x {check}" for check, n in sorted(per[hook].items(), key=lambda kv: -kv[1])]
    return lines


def counts(root=ROOT, session=None):
    """The lines the close prints: the refusals per hook and check, the refusals followed by a passing
    retry, then the faults and the skips per hook."""
    found = rows(root, session)
    refused, faults, skips = ([r for r in found if r.get("result") == kind] for kind in ("refused", "fault", "skipped"))
    none = "Refusals: none in the log" + (f" for session {session}." if session else ".")
    if not (refused or faults or skips):
        return [none]
    lines = per_hook("Refusals", refused) if refused else [none]
    retried = [r for r in found if r.get("result") == "passed"]
    if retried:
        lines.append("Passing retries to review (did each meet the guard's goal, or reword round it?):")
        lines += [f"- {r.get('time')} {r.get('hook')}: {r.get('act')}"
                  + (f" in {r.get('repo')}" if r.get("repo") else "") for r in retried]
    elif refused:
        lines.append("Passing retries to review: none.")
    lines += per_hook("Faults (a hook's own error)", faults) if faults else ["Faults (a hook's own error): none."]
    lines += per_hook("Skips (an act let go without the hook's check)", skips) if skips else \
        ["Skips (an act let go without the hook's check): none."]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="The counts of the hooks' refusals, for the close.")
    ap.add_argument("command", choices=["counts"])
    ap.add_argument("--session", help="count one session only")
    args = ap.parse_args(argv)
    print("\n".join(counts(ROOT, args.session)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
