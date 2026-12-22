#!/usr/bin/env python3
"""PostToolUse hook on Bash: what the coordinator's git commit, merge and push just did.

It reads the git calls of a Bash command that succeeded in the main session, with the git
hook's reader (.claude/hooks/guard_git.py and .claude/hooks/guard_bash.py), in this project's
repository and its worktrees only; a scratch clone is not read. It skips no command on its
raw text, so g''it is read as git too.

1. The paths staged. Each git add, stage, rm or mv names its paths; the hook keeps them in
   .claude/state/staged_<session>.json, under the top folder of their repository, until the
   next commit there. A commit in one worktree leaves the list of another as it is. A file
   it cannot read is set aside as staged_<session>.json.damaged.
2. A commit. After a git commit, it lists each file of the new commit (git show
   --name-status) that neither the commit's own words nor a git add, stage, rm or mv since
   the last commit named: a file staged by another call or by an agent, such as a rename, a
   deletion or the report of an agent that has not returned. The note asks the coordinator
   to check each one before the push, and to amend the commit when one is not its own
   (the skill close, section 4). A commit whose paths the hook cannot read (a shell
   variable) gets a line saying so.
3. A merge into the default branch. After a git merge or git pull on the default branch
   that brought commits (ORIG_HEAD..HEAD), it lists them, the newest first, with a line asking
   the coordinator to check that each is checked work (a check filed on it passed). Then it
   rebuilds the index of current documents itself (python3 tools/doc_index.py) and says
   whether the index changed, to commit. A merge stopped on a conflict lands at the commit
   that ends it: after a git commit on the default branch whose new HEAD has two parents, the
   hook gives the same note for HEAD^1..HEAD.
4. A push of the default branch. After a git push that moved the default branch on its
   remote (the "old..new" line git prints), it prints the commit pushed and the branches
   whose last commit the push brought (local branches and those of the remote), for the
   coordinator's message to the owner (the skill close, section 4). The message stays the
   coordinator's.

What it reads (Claude Code's hooks page, "PostToolUse input"): session_id, agent_id, cwd,
tool_input.command, tool_response (stdout and stderr). A failed command fires
PostToolUseFailure instead, which this hook does not read. It also reads whether
tool_input.run_in_background is true. Its output goes back as
"hookSpecificOutput.additionalContext", quiet when it repeats (tools/hook_log.py, note()). It
never blocks. Its own error goes to Claude beside the command's output and into the hooks' log
(tools/hook_log.py, fault()). So is a git read that fails or stays silent for 10 seconds:
no answer never counts as nothing to report.

Skips. Where the hook cannot read a call, it gives no note, and tools/hook_log.py's
skipped() writes a "skipped" row:
- a command it cannot parse;
- a git call in a folder it cannot name;
- a commit, merge, pull or push of a Bash call run in the background, whose result may not
  exist yet when the hook runs;
- a list of staged paths set aside, whose paths the commit note then lacks.
"""
import io
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
SHOWN = 20
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
PUSHED = re.compile(r"^\s*[+ *]?\s*([0-9a-f]{7,40})\.\.\.?([0-9a-f]{7,40})\s+(\S+)\s+->\s+(\S+)", re.M)


def staged_file(session):
    return ROOT / ".claude" / "state" / f"staged_{session}.json"


def load_staged(session, skips):
    """{the repository's top folder: [the paths staged there since its last commit]}. A list that cannot be
    read is set aside, beside it with ".damaged" added, and a sentence goes into `skips`: the paths it held
    are lost."""
    path = staged_file(session)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and all(isinstance(v, list) and all(isinstance(x, str) for x in v)
                                          for v in data.values()):
            return data
        why = "it is not a list per repository"
    except (OSError, ValueError) as e:
        why = f"{type(e).__name__}: {e}"
    aside = path.with_name(path.name + ".damaged")
    path.replace(aside)
    skips.append(f"the list of staged paths, {path}, could not be read ({why}); it is set aside as {aside.name}, "
                 "and the paths staged before this call are not known to the commit note")
    return {}


def save_staged(session, staged):
    path = staged_file(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({top: sorted(set(names)) for top, names in staged.items() if names}, sort_keys=True),
                    encoding="utf-8")


def from_top(r, folder, word):
    """A path word of a git call, from the repository's top; None when it lies outside it."""
    p = pathlib.Path(folder, str(word)).resolve() if not pathlib.Path(str(word)).is_absolute() else \
        pathlib.Path(str(word)).resolve()
    try:
        return p.relative_to(pathlib.Path(r.top).resolve()).as_posix()
    except ValueError:
        return None


def named(path, names):
    return any(n in (".", "") or path == n or path.startswith(n.rstrip("/") + "/") for n in names)


def commit_note(gg, reader, gc, r, names):
    parts = gg.commit_parts(gc.args)
    if parts["paths"] is None:
        return "The commit's paths are written with a shell variable: the hook cannot list the files it did not name."
    own = [x for x in (from_top(r, gc.folder, p) for p in parts["paths"]) if x is not None]
    out = reader.git_read(r.top, "show", "--name-status", "--format=", "HEAD")[1]
    odd = []
    for line in out.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2 and not all(named(p, own + names) for p in fields[1:]):
            odd.append(f"{fields[0][:1]} {' -> '.join(fields[1:])}")
    if not odd:
        return None
    shown = "\n".join(f"- {x}" for x in odd[:SHOWN]) + (f"\n- (and {len(odd) - SHOWN} more)" if len(odd) > SHOWN else "")
    return ("The commit just made holds files that no command of yours named, neither the commit nor a git add, rm or "
            f"mv since the last commit:\n{shown}\nSuch a file was staged by another call or by an agent (a rename, a "
            "deletion, the report of an agent that has not returned). Check each one before the push, and amend the "
            "commit when one is not yours (the skill close, section 4).")


def merge_note(reader, r, default, span="ORIG_HEAD..HEAD"):
    """The note on the commits a merge brought into the default branch, `span` apart: after git merge or pull,
    ORIG_HEAD..HEAD; after the commit that ends a merge stopped on a conflict, HEAD^1..HEAD. None when it brought
    none, or when ORIG_HEAD does not exist."""
    if span.startswith("ORIG_HEAD") and reader.git_read(r.top, "rev-parse", "-q", "--verify", "ORIG_HEAD",
                                                         ok=(0, 1))[0] == 1:
        return None
    commits = reader.git_read(r.top, "log", "--format=%h %s", span)[1].splitlines()
    if not commits:
        return None
    shown = "\n".join(f"- {x}" for x in commits[:SHOWN]) + \
        (f"\n- (and {len(commits) - SHOWN} more)" if len(commits) > SHOWN else "")
    lines = [f"The merge into {default} brought {len(commits)} commit(s), the newest first:\n{shown}\n"
             "Check that each one is checked work, a check filed on it that passed, before the push (the skill close, "
             "section 4)."]
    script = pathlib.Path(r.top) / "tools" / "doc_index.py"
    if script.is_file():
        index = pathlib.Path(r.top) / project_index()
        before = index.read_text(encoding="utf-8") if index.is_file() else None
        try:
            run = subprocess.run([sys.executable, str(script)], cwd=r.top, capture_output=True, text=True, timeout=30)
            result = run.returncode
        except (OSError, subprocess.SubprocessError):
            result = None
        after = index.read_text(encoding="utf-8") if index.is_file() else None
        if result == 0:
            lines.append("The hook rebuilt the index of current documents (python3 tools/doc_index.py): " +
                         (f"{project_index()} changed; commit it." if before != after else "it was already current."))
        else:
            lines.append("The hook could not rebuild the index of current documents (python3 tools/doc_index.py, exit "
                         f"{result}): run it, and fix what it says.")
    return "\n".join(lines)


def project_index():
    import project_paths
    return project_paths.work_index()


def push_note(reader, r, default, output):
    for m in PUSHED.finditer(output):
        old, new, src, dest = m.groups()
        if dest.removeprefix("refs/heads/") != default:
            continue
        subject = reader.git_read(r.top, "log", "-1", "--format=%h %s", new)[1]
        inside = reader.git_read(r.top, "rev-list", f"{old}..{new}")[1]
        refs = reader.git_read(r.top, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads",
                               "refs/remotes")[1]
        brought = set(inside.split())
        branches = []
        for line in refs.splitlines():
            name, _, sha = line.partition(" ")
            if sha in brought and name.split("/", 1)[-1] not in (default, "HEAD") and name != default:
                branches.append(f"{name} ({sha[:7]})")
        return (f"The push moved {default} on its remote to {subject.strip() or new}. The branches whose "
                f"last commit it brought: {', '.join(branches) or 'none'}. Tell the owner the commit and these branches "
                "(the skill close, section 4).")
    return None


NOTED = ("add", "stage", "rm", "mv", "commit", "merge", "pull", "push")   # the git calls it reads


def two_parents(reader, r):
    """True when HEAD is a merge commit: two parents or more."""
    return len(reader.git_read(r.top, "rev-list", "--parents", "-n", "1", "HEAD")[1].split()) > 2


def notes(data, skips):
    """The notes on the git calls of one Bash command; what the hook could not read goes into `skips`. Every
    command is read: "git" may be written in a form the reader reads and a look at the raw text misses."""
    import guard_bash as reader
    import guard_git as gg
    gg.reader = reader
    ti = data.get("tool_input")
    command = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(command, str):
        raise ValueError("the Bash call's input holds no command text")
    session = data.get("session_id")
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session):
        raise ValueError("the hook's input holds no session_id of letters, digits, - and _")
    response = data.get("tool_response") if isinstance(data.get("tool_response"), dict) else {}
    output = f"{response.get('stdout') or ''}\n{response.get('stderr') or ''}"
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    try:
        found = reader.calls(command, cwd)
    except reader.Unparsable as e:
        skips.append(f"the command could not be parsed ({e}), so its git calls were not read")
        return []
    out, staged = [], None
    for call in found:
        gc = gg.git_call(call)
        if gc is None or gc.sub not in NOTED:
            continue
        if gc.folder is None:
            skips.append(f"the folder of a git {gc.sub} is unknown (a shell variable, \"cd -\", popd, --git-dir or "
                         "GIT_DIR), so the call was not read")
            continue
        r = reader.repo(gc.folder)
        if r is None or not reader.in_project(r):
            continue
        if ti.get("run_in_background") is True and gc.sub not in gg.STAGING:
            skips.append(f"the git {gc.sub} ran in the background (run_in_background): its result may not be there "
                         "yet when the hook runs")
            continue
        if staged is None:
            staged = load_staged(session, skips)
        default = reader.default_branch(str(ROOT), r.top) or "main"
        words = [a for a in gc.args if not str(a).startswith("-")]
        if gc.sub in gg.STAGING:
            staged.setdefault(r.top, []).extend(x for x in (from_top(r, gc.folder, w) for w in words) if x is not None)
            save_staged(session, staged)
        elif gc.sub == "commit" and not any(a in ("--dry-run",) for a in gc.args):
            note = commit_note(gg, reader, gc, r, staged.get(r.top, []))
            staged.pop(r.top, None)
            save_staged(session, staged)
            out += [note] if note else []
            if r.branch == default and two_parents(reader, r):   # the commit that ends a merge stopped on a conflict
                note = merge_note(reader, r, default, "HEAD^1..HEAD")
                out += [note] if note else []
        elif gc.sub in ("merge", "pull") and r.branch == default and \
                not any(a in ("--abort", "--continue", "--quit") for a in gc.args):
            note = merge_note(reader, r, default)
            out += [note] if note else []
        elif gc.sub == "push":
            note = push_note(reader, r, default, output)
            out += [note] if note else []
    return out


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook's input is not a JSON object")
    if data.get("agent_id") or data.get("tool_name") != "Bash":
        return
    skips = []
    said = notes(data, skips)
    import hook_log
    for why in skips:
        hook_log.skipped("after_bash", data, why, ROOT)
    if not said:
        return
    text = hook_log.note(data["session_id"], "\n\n".join(said), ROOT)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))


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
            code = hook_log.fault("after_bash", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"after_bash: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
