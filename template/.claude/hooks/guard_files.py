#!/usr/bin/env python3
"""PreToolUse hook on Write, Edit and NotebookEdit: two files of the project are never
edited by hand, and the close-out gate's settings take no exemption without its reason.

- .copier-answers.yml, anywhere in the project: copier writes it, at "copier copy" and
  "copier update", and a hand edit breaks the next update (the skill base-update, section
  1). An answer changes by an update: the skill base-update.
- The to-do table, records/BACKLOG.json, with full tracking only: it changes only through
  tools/backlog.py (records/RULES.md, section 8, item 2). Its path comes from
  tools/project_paths.py, so with a private folder it is <private>/records/BACKLOG.json.
  Full tracking is read from the project's files: tools/backlog.py exists.
- The close-out gate's settings, tools/closeout.json: a write whose result holds an
  exemption without its reason (an entry of a check's exempt, removed or elsewhere list
  with no "reason" text; tools/closeout.py, reasonless()). The reason says why the
  finding is not a fault, or names the to-do row of its cause. The result is the Write's
  content, or the file with the Edit's old text replaced by its new text; a result that is
  no JSON passes here, and the gate stops on it (exit 2).
Every caller is refused: the main session and every agent. Any other file, and any file
outside the project's folder (e.g., a copy in a scratch folder), passes. Each refusal is
written to the hooks' log, tools/hook_log.py.

What it reads (Claude Code's hooks page, "PreToolUse input"): "tool_name";
"tool_input.file_path" of Write and Edit, an absolute path; "tool_input.notebook_path" of
NotebookEdit, when present (the page gives no input fields for that tool); "cwd", against
which a relative path is read. A path is resolved, so a link or "../" does not hide the file.

Exit 0: the call goes on. Exit 2: refused, the reason on stderr, which Claude Code gives
back to Claude. On a fault the hook fails closed, and the reason names the file guard and the
fault. A broken input is refused: one that is no JSON object or names no tool, a file tool's
input that is not an object, or a Write or Edit whose path is not a text. So is a fault
inside its checks, e.g., a missing tools/project_paths.py. Such a fault can refuse every
edit in the project until it is repaired. Bash is not its matcher, so a shell command
restores its file, e.g., git restore .claude/hooks/guard_files.py. With "onFailure": "block"
in its settings entry, Claude Code (v2.1.295 or later) also refuses the edit when this hook
times out after 30 seconds or cannot start.

Limits. A shell command that writes either file is not seen: copier and tools/backlog.py
write them that way, as they must. By hand where no hook runs: open neither file in an
editor tool; change an answer with copier update, and a to-do row with tools/backlog.py.
"""
import io
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
TOOLS = {"Write": "file_path", "Edit": "file_path", "NotebookEdit": "notebook_path"}
ANSWERS = ".copier-answers.yml"
FAULT = ("Refused by the file guard, .claude/hooks/guard_files.py: it failed inside its own checks, or its input "
         "is broken ({error}). It refuses each edit it cannot check. The guard does not stop the Bash tool: if it "
         "refuses every edit, repair .claude/hooks/guard_files.py, or the tools/project_paths.py it reads, with a "
         "Bash command (e.g., git restore <file>), and tell the owner what failed.")


def target(data):
    """The path the call writes, from the project's root; None when it lies outside the project, or when a
    NotebookEdit call names no path. Raises ValueError on a broken input."""
    tool_input, key = data.get("tool_input"), TOOLS[data["tool_name"]]
    if not isinstance(tool_input, dict):
        raise ValueError(f"the {data['tool_name']} call's input is not a JSON object")
    path = tool_input.get(key)
    if path is None and data["tool_name"] == "NotebookEdit":
        return None   # the hooks page gives no input fields for NotebookEdit
    if not isinstance(path, str) or not path.strip():
        raise ValueError(f"the {data['tool_name']} call's {key} is not a path")
    p = pathlib.Path(os.path.expanduser(path))
    if not p.is_absolute():
        p = pathlib.Path(data.get("cwd") or ROOT) / p
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return None


def backlog():
    """The to-do table's path, from tools/project_paths.py: under the private folder when one is set."""
    import project_paths  # the one home of the live files' paths, loaded inside the guard's try
    return project_paths.backlog()


def written(data, path):
    """The file's text once the call is applied: a Write's content, or an Edit applied to the file."""
    ti = data["tool_input"]
    if data["tool_name"] == "Write":
        return ti.get("content") if isinstance(ti.get("content"), str) else None
    old, new = ti.get("old_string"), ti.get("new_string")
    if data["tool_name"] != "Edit" or not isinstance(old, str) or not isinstance(new, str) or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    return text.replace(old, new) if ti.get("replace_all") else text.replace(old, new, 1)


def reasonless(data, rel):
    """The exemptions without a reason that the call's result holds, from tools/closeout.py."""
    if not (ROOT / "tools" / "closeout.py").is_file():
        return []
    text = written(data, ROOT / rel)
    try:
        cfg = json.loads(text) if text is not None else None
    except ValueError:
        return []
    import closeout  # the one home of the settings' rules, loaded inside the guard's try
    return closeout.reasonless(cfg)


def log(data, reason):
    """The refusal in the hooks' log (tools/hook_log.py). A log that cannot be loaded is said on the error
    output, as record() says a failed write; the refusal stays."""
    try:
        import hook_log
    except Exception as error:   # said, never swallowed
        print(f"guard_files: the hooks' log could not be loaded ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    hook_log.record("guard_files", data, reason, ROOT)


def verdict(data):
    """None when the call goes on, else the reason it is refused. A fault of its own raises."""
    if data.get("tool_name") not in TOOLS:
        return None
    rel = target(data)
    if rel is None:
        return None
    if pathlib.PurePosixPath(rel).name == ANSWERS:
        return (f"Refused by the file guard: {rel} is written by copier only, at copier copy and copier update; "
                "a hand edit breaks the next update (the skill base-update, section 1). Change an answer by an "
                "update, as the skill base-update says.")
    if (ROOT / "tools" / "backlog.py").is_file() and rel == backlog():
        return (f"Refused by the file guard: the to-do table, {rel}, changes only through tools/backlog.py "
                "(records/RULES.md, section 8, item 2): add, edit, close, status and waits; python3 tools/backlog.py "
                "--help gives each.")
    if rel == "tools/closeout.json":
        missing = reasonless(data, rel)
        if missing:
            return ("Refused by the file guard: each exemption of the close-out gate's settings gives its reason, "
                    "why the finding is not a fault or the to-do row of its cause (tools/closeout.py, reasonless()). "
                    "Without one: " + "; ".join(missing[:5]))
    return None


def main():
    data = json.loads(sys.stdin.read())
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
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
            code = hook_log.fault("guard_files", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_files: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
