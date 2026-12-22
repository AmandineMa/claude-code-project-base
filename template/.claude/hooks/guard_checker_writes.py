#!/usr/bin/env python3
"""Hooks on a verifier's tool calls: a verifier writes its report, and nothing else.

A checker writes its report to the one file its brief names, in work/<task>/reports/,
and replies with a short summary. This hook guards that at the act, for agents of the
type "verifier" (.claude/agents/verifier.md). Every other caller passes: the main session,
and agents of other types.

On the file tools (PreToolUse on Write, Edit and NotebookEdit):
- Edit and NotebookEdit: refused;
- Write: refused unless its "file_path" lies in work/<task>/reports/ of this project; the
  report's work-in-progress name (tools/project_paths.py, IN_PROGRESS) lies there too.

On the shell (PreToolUse, PostToolUse and PostToolUseFailure on Bash). Before each Bash
command of a verifier, the hook records the repository's state, and after it compares, by
tools/changed_files.py, which holds the record and its limits; it removes the record after
the command. Each file that appeared, disappeared or changed outside work/<task>/reports/,
and a new commit, is named to the verifier next to the command's result ("decision": "block"
after a command that succeeded, "additionalContext" after one that failed; the command has
already run, so nothing is undone). The verifier is told to change nothing more in the
repository, to name each file in its report, and to leave the undoing to the
coordinator: a file it did not make may be another agent's work.

Why at each command, and not once at the verifier's stop against a snapshot taken at its
launch. A check of the whole run names every file that changed while the checker ran,
whoever changed it: the coordinator's commits and other agents' files too, so it fails
on files the checker never wrote. The window of one command is its run: seconds for most, minutes for a test suite. The verifier hears of it at the command that wrote,
while it can still say so in its report. And a stop hook cannot tell which launch, and
so which report, its agent belongs to: the stop's input gives the agent's id, and the
launch's input gives the prompt, never both. The coordinator's own check after the
return, tools/check_only_report_changed.py, stays: it covers what this hook misses.

What it reads (Claude Code's hooks page): "hook_event_name"; "tool_name"; "agent_type",
which the input carries when the hook fires inside a subagent, and which is the "name"
in a custom agent's frontmatter ("Common input fields" and "SubagentStart"); the Write
tool's "tool_input.file_path", an absolute path ("PreToolUse input", Write); "cwd",
against which a relative path is read; "tool_use_id", which a tool call's PreToolUse and
PostToolUse inputs share. The page gives no input fields for NotebookEdit; it is refused
for a verifier whatever its input.

Limits. Those of the shared reader, tools/changed_files.py. Among them, a file that the
coordinator or another agent changes while the verifier's command runs is named too: so the
verifier is told not to undo anything. Agents of other types, e.g., a reader on opus-high,
are not guarded here; the coordinator's after-check covers them.

Skips. Two places let a verifier's command go uncompared; the hook says each and logs it
(skipped() in tools/hook_log.py): git cannot read a
repository at the project's root before the command; or after it, no record of the state
before it exists (the hook before the command did not run, or ran past its time).

Exit 0: the call goes on. Exit 2: a file tool's call is refused, the reason on stderr,
which Claude Code gives back to the agent; or a fault, below. Each refusal, and each
command's changes named to the verifier, is written to the hooks' log, tools/hook_log.py,
whose counts the close prints.

Faults. Where it cannot check a verifier's call, the hook exits 2, and its reason names
this guard, the error and the repair. Before a call, that refuses it; after a command,
which has already run, Claude Code shows the reason to the verifier (the hooks page, "Exit
code 2 behavior per event"). These are faults:
- a broken input, whoever the caller: not a JSON object, or without a tool name;
- a verifier's Bash call with no usable "tool_use_id", or a Write whose input is not an
  object;
- an error inside its checks, e.g., git that cannot start or runs past its 12 seconds
  (tools/changed_files.py, GIT_SECONDS: the two git runs of one state fit in the hook's 30),
  git unable to read the repository after a command when it could before, a record it
  cannot write or read, or tools/project_paths.py or tools/changed_files.py missing.
For any other caller it reads only the input's "agent_type" and "tool_name" before letting
the call go, so a fault in the rest of its code stops no one else: the main session then
repairs the hook. Its settings entries leave "onFailure" unset, on purpose. With "block",
a hook that cannot start would refuse each Bash and file tool call, the main session's
too, and leave Claude no tool to repair it with. Unset, such a failure lets the call go
ahead.
"""
import io
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
GUARDED = {"verifier"}
TOOLS = {"Write", "Edit", "NotebookEdit"}
SHELL = {"Bash"}
FAULT = ("Refused by the checker's write guard, .claude/hooks/guard_checker_writes.py: it failed inside its own "
         "checks, or its input is broken ({error}). It refuses each call of a verifier it cannot check; after a "
         "command, which has already run, this message stands in place of the comparison of the repository with "
         "its state before. A verifier: stop, and give this message in your reply. The main session, which the guard does not stop, repairs "
         ".claude/hooks/guard_checker_writes.py or the tools it reads (tools/project_paths.py, tools/changed_files.py), "
         "and tells the owner what failed.")


def paths():
    """tools/project_paths.py, the home of the work folder's path, loaded inside the guard's try."""
    import project_paths
    return project_paths


def in_reports(path, cwd):
    """True when `path` lies in <work folder>/<task>/reports/ of this project (any depth below it)."""
    p = pathlib.Path(os.path.expanduser(path))
    if not p.is_absolute():
        p = pathlib.Path(cwd or ROOT) / p
    try:
        rel = p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return False
    return report_path(rel)


def report_path(rel):
    """True when the path from the root lies in <work folder>/<task>/reports/."""
    below = paths().in_work(rel)
    return below is not None and len(below) >= 3 and below[1] == "reports"


def verdict(data):
    """None when a file tool's call goes on, else the reason it is refused."""
    tool = data.get("tool_name")
    if data.get("agent_type") not in GUARDED or tool not in TOOLS:
        return None
    if tool != "Write":
        return (f"Refused by the checker's write guard: an agent of the type \"{data['agent_type']}\" never edits "
                f"files ({tool}). Write your report to the one file your brief names, in {paths().work()}/<task>/reports/, "
                "and give each change as an exact replacement text in it.")
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise ValueError("the Write call's input is not a JSON object")
    path = ti.get("file_path")
    if isinstance(path, str) and path.strip() and in_reports(path, data.get("cwd")):
        return None
    return (f"Refused by the checker's write guard: an agent of the type \"{data['agent_type']}\" writes only its "
            f"report, in {paths().work()}/<task>/reports/ of this project; not {path!r}. Keep notes in your scratch folder "
            "with Bash, and write the report to the file your brief names.")


# --- the shell: the repository's state before and after a verifier's command ---------------------

def changed_files():
    """tools/changed_files.py, the shared reader of the files a command changed, loaded inside the guard's try."""
    import changed_files as module
    return module


def skip(data, reason):
    """A verifier's command let go without its comparison: said and logged (tools/hook_log.py, skipped())."""
    import hook_log
    hook_log.skipped("guard_checker_writes", data, reason, ROOT)


def shell(data):
    """Record the state before a verifier's command, or compare after it; the output to print, or None."""
    if data.get("agent_type") not in GUARDED or data.get("tool_name") not in SHELL:
        return None
    reader, event = changed_files(), data.get("hook_event_name")
    if reader.record_file(data, ROOT) is None:
        raise ValueError("the verifier's Bash call carries no usable tool_use_id")
    if event == "PreToolUse":
        if not reader.before(data, ROOT)["repository"]:
            skip(data, "git cannot read a repository at the project's root, so this command's changes are not "
                       "compared")
        return None
    if event not in ("PostToolUse", "PostToolUseFailure"):
        return None
    before = reader.recorded(data, ROOT, remove=True)
    if before is None:
        skip(data, "no record of the repository's state before this command (the hook before it did not run, or "
                   "ran past its time), so its changes are not compared")
        return None
    if not before.get("repository"):
        return None   # said before the command
    after = reader.state(ROOT)
    if not after["repository"]:
        raise RuntimeError("git could not read the repository after the command, so nothing was compared")
    found = reader.changes(before, after, ROOT, skip=report_path)
    if not found:
        return None
    listed = "; ".join(f"{p} ({how})" for p, how in found)
    reason = (f"The checker's write guard: while this command ran, the repository changed outside "
              f"{paths().work()}/<task>/reports/: {listed}. An agent of the type \"{data['agent_type']}\" changes no "
              "file but its report. Change nothing more in the repository: run commands that write in a copy in "
              "your scratch folder. Do not remove or restore these files yourself, since another agent may have "
              "made them; name each one in your report, under what could not be done, and the coordinator undoes "
              "what is yours.")
    if event == "PostToolUse":
        return {"decision": "block", "reason": reason}
    return {"hookSpecificOutput": {"hookEventName": "PostToolUseFailure", "additionalContext": reason}}


def log(data, reason):
    """Write the refusal, or a pass after one, to the hooks' log (tools/hook_log.py). A log that cannot be
    loaded is said on the error output, as record() says a failed write; the guard's answer stays."""
    try:
        import hook_log
    except Exception as error:   # said, never swallowed
        print(f"guard_checker_writes: the hooks' log could not be loaded ({type(error).__name__}: {error}).",
              file=sys.stderr)
        return
    hook_log.record("guard_checker_writes", data, reason, ROOT)


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
    if data["tool_name"] in SHELL:
        out = shell(data)
        if out:
            log(data, out.get("reason") or out.get("hookSpecificOutput", {}).get("additionalContext"))
            print(json.dumps(out, ensure_ascii=False))
        return 0
    reason = verdict(data)
    if reason:
        log(data, reason)
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        print(FAULT.format(error=f"{type(error).__name__}: {error}"), file=sys.stderr)
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("guard_checker_writes", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_checker_writes: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
