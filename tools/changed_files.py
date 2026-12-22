#!/usr/bin/env python3
"""changed_files.py: the files of the repository that one Bash command changed, read by git.

A command run in the shell writes files that no hook on the file tools sees. Three hooks read
them through this module, which compares the repository before a command with the repository
after it:
  - the checker's write guard (.claude/hooks/guard_checker_writes.py), on a verifier's commands:
    changes() gives each file that appeared, went or changed, and a move of the commit;
  - the skill guard (.claude/hooks/guard_skill.py) and the write hook (.claude/hooks/after_write.py),
    on the main session's commands: the skill guard records the state before each command it lets
    go, and after the command each of the two reads written(), the files the command created or
    changed, for the skill guard's acts on files and for the write hook's notes.

What it records (state()): the commit git has checked out and, for each file that `git status`
lists (changed, staged, untracked: --porcelain=v1 -z -uall --no-renames), its two-letter status,
its size and its time of change. It runs git without the optional locks, so that it never holds
the index while another command needs it. Each git run may take GIT_SECONDS: the two runs of one
state fit in a hook's 30 seconds. Where git reads no repository whose top is the project's root
(there is none, or the root lies inside another repository), the state is {"repository": false},
and nothing is compared.

The record of the state before a command is .claude/state/shell_<tool_use_id>.json (that folder
is gitignored). Claude Code's hooks page gives a tool call's PreToolUse and PostToolUse inputs
the same "tool_use_id". After a main-session command the skill guard and the write hook read the
record side by side (the page: the hooks an event matches run in parallel), so neither removes
it; each new record removes the records older than KEEP_SECONDS instead. The checker's write
guard, alone on a verifier's command, removes its record after reading it.

Limits. Git lists no ignored file: what a command writes there goes unread. A process the command leaves
running writes after the comparison. A file another agent or session changes while the command
runs counts as the command's. A file the command wrote and also committed is clean after it, so
written() leaves it out; changes() still names its move of the commit. The skill guard and the
write hook run after a command that succeeded (PostToolUse), not after one that failed, so what
a failed command wrote is not read. A record older than KEEP_SECONDS is removed by the next new
record, so a command that runs longer is not compared, and the hooks after it log a skip.

It has no command line: the three hooks import it from tools/.
"""
import json
import os
import pathlib
import re
import subprocess
import time

GIT_SECONDS = 12
KEEP_SECONDS = 3600
STATE = pathlib.Path(".claude") / "state"
CALL_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def run(root, *args):
    """git's run in `root`: (its exit code, its output). Raises OSError when git cannot start, and
    subprocess.TimeoutExpired past GIT_SECONDS."""
    r = subprocess.run(["git", "--no-optional-locks", "-C", str(root), *args], capture_output=True,
                       timeout=GIT_SECONDS)
    return r.returncode, r.stdout


def git(root, *args):
    """git's output in `root`, or None when it fails. Raises as run() does."""
    code, out = run(root, *args)
    return out if code == 0 else None


def state(root):
    """{"repository": True, "head": the commit or "none", "files": {path: [status, size or -1, time of
    change in ns or -1]}}; {"repository": False} where git reads no repository whose top is `root`."""
    code, out = run(root, "rev-parse", "--show-toplevel", "--verify", "-q", "HEAD")
    lines = out.decode("utf-8", "surrogateescape").splitlines()
    if not lines or pathlib.Path(lines[0]).resolve() != pathlib.Path(root).resolve():
        return {"repository": False}
    head = lines[1].strip() if code == 0 and len(lines) > 1 and lines[1].strip() else "none"
    listing = git(root, "status", "--porcelain=v1", "-z", "-uall", "--no-renames")
    if listing is None:
        return {"repository": False}
    files = {}
    for entry in listing.decode("utf-8", "surrogateescape").split("\0"):
        if len(entry) < 4:
            continue
        rel = entry[3:]
        try:
            st = os.lstat(pathlib.Path(root) / rel)
            files[rel] = [entry[:2], st.st_size, st.st_mtime_ns]
        except OSError:
            files[rel] = [entry[:2], -1, -1]
    return {"repository": True, "head": head, "files": files}


def record_file(data, root):
    """The record of the command of `data`, by its "tool_use_id"; None when the input has no usable id."""
    call = data.get("tool_use_id") if isinstance(data, dict) else None
    if not isinstance(call, str) or not CALL_ID.fullmatch(call):
        return None
    return pathlib.Path(root) / STATE / f"shell_{call}.json"


def sweep(folder, now=None):
    """Removes the records older than KEEP_SECONDS; one that goes while it is read is left to its remover."""
    now = time.time() if now is None else now
    for old in folder.glob("shell_*.json"):
        try:
            if old.stat().st_mtime < now - KEEP_SECONDS:
                old.unlink()
        except FileNotFoundError:
            continue


def before(data, root):
    """Records the state before the command of `data`, and returns it. Raises ValueError for an input
    without a usable "tool_use_id", and git's or the file system's error."""
    record = record_file(data, root)
    if record is None:
        raise ValueError("the Bash call carries no usable tool_use_id")
    found = state(root)
    record.parent.mkdir(parents=True, exist_ok=True)
    sweep(record.parent)
    record.write_text(json.dumps(found), encoding="utf-8")
    return found


def recorded(data, root, remove=False):
    """The state recorded before the command of `data`, or None when there is no record; with `remove`,
    the record is removed. Raises ValueError for an input without a usable "tool_use_id"."""
    record = record_file(data, root)
    if record is None:
        raise ValueError("the Bash call carries no usable tool_use_id")
    if not record.is_file():
        return None
    try:
        return json.loads(record.read_text(encoding="utf-8"))
    finally:
        if remove:
            record.unlink(missing_ok=True)


def changes(earlier, later, root, skip=None):
    """[(path, "new" | "removed" | "changed")] between two states, the files under .claude/state/ and
    those `skip` holds set aside; then the commit's move, if any, as (its words, "moved")."""
    out = []
    for rel in sorted(set(earlier["files"]) | set(later["files"])):
        if rel.startswith(".claude/state/") or (skip is not None and skip(rel)):
            continue
        was, now = earlier["files"].get(rel), later["files"].get(rel)
        if was == now:
            continue
        if was is None:
            out.append((rel, "removed" if now[1] == -1 else "new" if now[0] in ("??", "A ") else "changed"))
        elif now is None:
            out.append((rel, "removed" if not (pathlib.Path(root) / rel).exists() else "changed"))
        else:
            out.append((rel, "removed" if now[1] == -1 and was[1] != -1 else "changed"))
    if earlier["head"] != later["head"]:
        out.append((f"the commit checked out ({earlier['head'][:12]} to {later['head'][:12]})", "moved"))
    return out


def written(earlier, later):
    """The files the command created or changed, sorted: each that differs from the last commit after it,
    exists, and whose size or time of change is not the one recorded before it. A file under
    .claude/state/ is left out."""
    out = []
    for rel, now in later["files"].items():
        if rel.startswith(".claude/state/") or now[1] == -1:
            continue
        was = earlier["files"].get(rel)
        if was is None or was[1:] != now[1:]:
            out.append(rel)
    return sorted(out)
