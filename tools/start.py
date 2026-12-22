#!/usr/bin/env python3
"""start.py: the mechanical steps of a session's start, in one run.

It runs when a session starts: .claude/hooks/session_start.py calls it and puts its lines in
the coordinator's context; where the hooks are off, the coordinator runs it by hand
as its first act (CLAUDE.md, "At the start of a session"). It runs each git command alone and
reads that command's own exit status, and prints one line per step:

1. The branch. On the default branch, it fetches origin and fast-forwards the branch
   (git merge --ff-only origin/<default>). On a wip/ branch, it fetches and fast-forwards the
   worktree of the default branch, where the tracking files are read; with no such worktree it
   prints the command that makes one. On any other branch it fetches, merges nothing and prints
   the branch notice of records/RULES.md, section 9.7: move the project folder to the default
   branch. With no remote named origin, it fetches nothing. A clone of one branch fetches that
   branch alone: when origin/<default> is still missing after git fetch origin, it fetches the
   default branch by name (git fetch origin +refs/heads/<default>:refs/remotes/origin/<default>).
   Then the pipeline this session loaded: "Pipeline: rules version <n> and the hooks and
   skills of the branch <branch>.", the version read from the first line of
   records/RULES.md, "(version <n>)". A session runs the hooks, skills and rules of its
   folder's branch, so it prints a pipeline notice for each wip/ branch, local or only on
   origin (read after the fetch), whose .claude folder or rules file differs from this
   commit's and that is not merged into it (a merged branch holds this pipeline's past). On
   a branch that is neither the default branch nor a wip/ branch, when the default branch's
   pipeline differs, its notice says what a move of this folder to the default branch would
   do: the hooks loaded at this start would run the default branch's files, and a hook
   missing there would make each call it hooks print an error; it names those hooks, and a
   wip/ branch that holds this same pipeline, if one does. When neither the default branch
   nor origin/<default> is there after the fetch, or git cannot compare them, its notice says
   that it could not compare the pipelines and what to do before a move.
2. A newer base. In a project made from the base, it lists the version tags of the base
   (_src_path in .copier-answers.yml) with one git ls-remote, and prints a notice when a tag is
   newer than the version the project was made or last updated from (_commit). Offline, or with
   no version to compare, it prints nothing for this step.
3. The checks: tools/backlog.py check (full tracking), tools/check_agent_types.py and
   tools/check_hooks.py, each with its result; with full tracking, the open rows that wait on
   the owner too (tools/backlog.py view --owner owner --status open). Both to-do commands are
   given the table and its history in the folder of the default branch (--table, --history): on a
   wip/ branch, the copy beside the script is stale. Then the suite: whether a
   passing run of the whole suite, recorded by tools/run_suite.py in any worktree, tested this
   folder's content (tools/suite_record.py); where none did, it says that the merge check of
   the git guard starts that run when it refuses a merge into the default branch for want of
   it. Nothing when the suite's list, tools/suite.json, is empty or missing.
4. The records: the state file's first line (the to-do file's, with light tracking), and the
   closing entry of the last session record.
5. This session's record (full tracking): it starts
   records/sessions/SESSION_<date>.md, or SESSION_<date>_<n>.md when that name is taken, in
   the folder of the default branch, with its title and a section "## Seating" that holds the
   lines above.

It writes .claude/state/start_<session id>.json, which names the session's record. The
record-first guard reads it through record_missing(): the git hook refuses a commit, and the
launch hook an agent's launch, until the session's record exists (full tracking only). A
record the coordinator started by hand counts when it was written after the session started.

Usage: python3 tools/start.py [--session ID] [--record-only]
  --session ID   this session's id (default: the variable CLAUDE_CODE_SESSION_ID)
  --record-only  starts the session's record and prints its path, nothing else
Exit 0: the steps ran; a step that failed says so in its own line. Exit 2: the command line is
wrong.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402

STATE = pathlib.Path(".claude") / "state"
ANSWERS = ".copier-answers.yml"
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
NET_SECONDS = 20
MAX_CLOSING = 1500
VERSION = re.compile(r"^v?(\d+(?:\.\d+)*)$")
RULES = "records/RULES.md"
PIPELINE = (".claude", RULES)   # what a session loads from its folder: hooks, skills, settings, and the rules
RULES_VERSION = re.compile(r"\(version ([\d.]+)\)")


def git(folder, *args, timeout=10):
    """(exit code, output) of one git command; (None, the error) when it could not run."""
    try:
        r = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return None, type(e).__name__
    return r.returncode, (r.stdout + r.stderr).strip()


def answers(root):
    try:
        text = (pathlib.Path(root) / ANSWERS).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    return {m.group(1): m.group(2).strip().strip("'\"") for m in re.finditer(r"^(\w+):[ \t]*(.*)$", text, re.M)}


def tracking_full(root):
    """True with full tracking, as tools/project_paths.py reads it (tracking_full())."""
    return paths.tracking_full(root)


def worktree_of(root, branch):
    """The folder of a worktree checked out on `branch`, or None."""
    code, out = git(root, "worktree", "list", "--porcelain")
    if code != 0:
        return None
    folder = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            folder = line[len("worktree "):]
        elif line == f"branch refs/heads/{branch}" and folder:
            return pathlib.Path(folder)
    return None


def said(step, code, out):
    if code == 0:
        return f"{step}: done."
    return f"{step}: FAILED ({'exit ' + str(code) if code is not None else out}): {out.splitlines()[-1] if out else ''}"


def branch_step(root, default):
    """(lines, the folder of the default branch or None)."""
    code, branch = git(root, "symbolic-ref", "--short", "HEAD")
    branch = branch if code == 0 else None
    remote = git(root, "remote")[1].split() if git(root, "remote")[0] == 0 else []
    lines = [f"Branch: {branch or 'none (a detached HEAD)'}; the default branch is {default}."]
    if branch == default:
        folder = pathlib.Path(root)
    elif branch and branch.startswith("wip/"):
        folder = worktree_of(root, default)
        if folder is None:
            lines.append(f"No worktree of {default}: make one (git worktree add ../{pathlib.Path(root).name}-{default} "
                         f"{default}), read the tracking files there, then run python3 tools/start.py again.")
    else:
        folder = None
        lines.append(f"Branch notice: this session started on {branch or 'a detached HEAD'}, which is neither {default} "
                     f"nor a wip/ branch, so nothing was merged. Before any work, move to {default}: git switch {default} in a "
                     f"folder no other session shares, else a worktree (records/RULES.md, section 9.7; the skill close, "
                     f"section 4, item 1). Push "
                     f"nothing to this branch.")
    if "origin" not in remote:
        lines.append("Remote: none named origin, so nothing was fetched.")
        return lines, folder
    code, out = git(root, "fetch", "origin", timeout=NET_SECONDS)
    lines.append(said("git fetch origin", code, out))
    if code == 0 and not has_commit(root, f"refs/remotes/origin/{default}"):   # a clone of one branch
        code, out = git(root, "fetch", "origin", f"+refs/heads/{default}:refs/remotes/origin/{default}",
                        timeout=NET_SECONDS)
        lines.append(said(f"git fetch origin {default}", code, out))
    if code == 0 and folder is not None:
        code, out = git(folder, "merge", "--ff-only", f"origin/{default}")
        lines.append(said(f"git merge --ff-only origin/{default} (in {folder})", code, out))
    return lines, folder


def has_commit(root, ref):
    """True when `ref` names a commit in the repository of `root`."""
    return git(root, "rev-parse", "-q", "--verify", f"{ref}^" + "{commit}")[0] == 0


def rules_version(text):
    """The "(version N)" of the rules file's first line, or "unknown"."""
    m = RULES_VERSION.search(text.splitlines()[0] if text else "")
    return m.group(1) if m else "unknown"


def version_at(root, ref):
    code, out = git(root, "show", f"{ref}:{RULES}")
    return rules_version(out if code == 0 else "")


def differs(root, ref):
    """True when the pipeline at `ref` differs from this commit's; None when git cannot say."""
    code, _ = git(root, "diff", "--quiet", "HEAD", ref, "--", *PIPELINE)
    return {0: False, 1: True}.get(code)


def wip_refs(root, branch):
    """The wip/ branches to compare: each local one, and each one only on origin, as (name, ref)."""
    code, out = git(root, "for-each-ref", "--format=%(refname)", "refs/heads/wip/", "refs/remotes/origin/wip/")
    refs = out.splitlines() if code == 0 else []
    local = sorted(r[len("refs/heads/"):] for r in refs if r.startswith("refs/heads/"))
    remote = sorted(r[len("refs/remotes/origin/"):] for r in refs if r.startswith("refs/remotes/origin/"))
    return [(b, b) for b in local if b != branch] + [(b, f"origin/{b}") for b in remote
                                                     if b not in local and b != branch]


def pipeline_step(root, default):
    """The line naming the pipeline this session loaded, and the notices of the branches whose pipeline differs."""
    code, branch = git(root, "symbolic-ref", "--short", "HEAD")
    branch = branch if code == 0 else None
    try:
        version = rules_version((pathlib.Path(root) / RULES).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        version = "unknown"
    where = f"the branch {branch}" if branch else \
        f"a detached HEAD (commit {git(root, 'rev-parse', '--short', 'HEAD')[1]})"
    lines = [f"Pipeline: rules version {version} and the hooks and skills of {where}."]
    same = []
    for name, ref in wip_refs(root, branch):
        if differs(root, ref):
            if git(root, "merge-base", "--is-ancestor", ref, "HEAD")[0] == 0:
                continue   # merged into this commit: its pipeline is this one's past, not another
            lines.append(f"Pipeline notice: the branch {ref} holds other hooks, skills or rules (rules version "
                         f"{version_at(root, ref)}). This session runs this folder's. Say so in your opening message; "
                         "to run that branch's pipeline, start the session in a folder on it.")
        elif differs(root, ref) is False:
            same.append(name)
    if branch == default or (branch or "").startswith("wip/"):
        return lines
    ref = next((r for r in (default, f"origin/{default}") if has_commit(root, r)), None)
    compared = differs(root, ref) if ref else None
    if compared is None:
        why = (f"neither {default} nor origin/{default} is in this clone" if ref is None
               else f"git could not compare it with {ref}")
        lines.append(f"Pipeline notice: this branch's pipeline could not be compared with {default}'s: {why}. So the "
                     f"start cannot say whether a move to {default} keeps the hooks loaded at this start. Before any "
                     f"move, fetch it (git fetch origin +refs/heads/{default}:refs/remotes/origin/{default}) and run "
                     f"python3 tools/start.py again; else start a fresh session in a folder on {default}, which loads "
                     f"{default}'s pipeline.")
        return lines
    if not compared:
        return lines
    code, out = git(root, "diff", "--name-only", "--no-renames", "--diff-filter=A", ref, "HEAD", "--", ".claude/hooks")
    missing = [pathlib.PurePosixPath(p).name for p in out.splitlines()] if code == 0 else []
    lines.append(f"Pipeline notice: {ref} holds other hooks, skills or rules (rules version {version_at(root, ref)}) "
                 f"than this branch, whose pipeline this session loaded. Moved to {default}, this folder would run "
                 f"{default}'s files for the hooks loaded at this start"
                 + (f", and these are missing there, so each call they hook would print an error: {', '.join(missing)}"
                    if missing else "")
                 + ". " + (f"Move instead to {same[0]}, which holds this same pipeline, with {default} in a worktree; "
                           f"else start a fresh session in a folder on {default}, which loads {default}'s pipeline."
                           if same else f"Start a fresh session in a folder on {default} instead, which loads "
                           f"{default}'s pipeline."))
    return lines


def version_of(text):
    m = VERSION.match(text.strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def base_url(src):
    if src.startswith("gh:"):
        return f"https://github.com/{src[3:]}"
    if src.startswith("gl:"):
        return f"https://gitlab.com/{src[3:]}"
    return src


def base_step(root):
    """The notice of a newer version tag of the base, or []."""
    data = answers(root)
    src, used = data.get("_src_path"), data.get("_commit", "")
    now = version_of(used.split("-")[0]) if used else None
    if not src or now is None:
        return []
    code, out = git(root, "ls-remote", "--tags", "--refs", base_url(src), timeout=NET_SECONDS)
    if code != 0:
        return []
    tags = [line.rsplit("refs/tags/", 1)[-1] for line in out.splitlines() if "refs/tags/" in line]
    newer = sorted((v, t) for t in tags for v in [version_of(t)] if v and v > now)
    if not newer:
        return []
    return [f"A newer version of the base: {newer[-1][1]} (this project is at {used}). Tell the owner in the opening "
            f"message; update only on their yes (the skill base-update)."]


def run_check(root, rel, *args, cwd=None):
    script = pathlib.Path(root) / rel
    if not script.is_file():
        return []
    try:
        r = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, timeout=20,
                           cwd=str(cwd or root))
    except (OSError, subprocess.SubprocessError) as e:
        return [f"{rel}: could not run ({type(e).__name__}); run it by hand."]
    out = [x for x in (r.stdout + r.stderr).splitlines() if x.strip()]
    head = f"python3 {rel} {' '.join(args)}".strip() + f" (exit {r.returncode})"
    return [f"{head}: {out[0] if out else 'no output'}"] + out[1:12]


def session_records(folder):
    sessions = pathlib.Path(folder) / paths.sessions()
    return sorted(sessions.glob("SESSION_*.md"), key=record_order) if sessions.is_dir() else []


def record_order(path):
    m = re.match(r"SESSION_(\d{4}-\d{2}-\d{2})(?:_(\d+))?\.md$", path.name)
    return (m.group(1), int(m.group(2) or 1)) if m else ("", 0)


def closing_entry(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^## Closing entry\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    body = (m.group(1) if m else text).strip()
    return body[:MAX_CLOSING] + (" ..." if len(body) > MAX_CLOSING else "")


def records_step(folder, full):
    lines = []
    for rel in ((paths.state(),) if full else (paths.todo(),)):
        path = pathlib.Path(folder) / rel
        first = next((x.strip() for x in path.read_text(encoding="utf-8").splitlines()
                      if x.strip() and not x.startswith("#")), None) if path.is_file() else None
        lines.append(f"State ({rel}): {first}" if first else f"State: {rel} has no first line, or is missing.")
    done = session_records(folder) if full else []
    if done:
        lines.append(f"The last session record, {done[-1].name}, closing entry:\n{closing_entry(done[-1])}")
    return lines


def marker_path(root, session):
    return pathlib.Path(root) / STATE / f"start_{session}.json"


def read_marker(root, session):
    try:
        return json.loads(marker_path(root, session).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_marker(root, session, record=None):
    path = marker_path(root, session)
    data = read_marker(root, session) or {"started": time.time()}
    if record:
        data["record"] = str(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def start_record(folder, session, seating):
    sessions = pathlib.Path(folder) / paths.sessions()
    sessions.mkdir(parents=True, exist_ok=True)
    day = datetime.date.today().isoformat()
    n, path = 1, sessions / f"SESSION_{day}.md"
    while path.exists():
        n += 1
        path = sessions / f"SESSION_{day}_{n}.md"
    title = f"# Session {day}" + (f" ({n})" if n > 1 else "")
    body = "\n".join(f"- {line}" if "\n" not in line else f"- {line.splitlines()[0]} (printed at the start)"
                     for line in seating)
    path.write_text(f"{title}\n\n## Seating\n\n- Session id: {session}.\n{body}\n", encoding="utf-8")
    return path


def suite_step(root, default):
    """The suite's line: whether a passing run tested this folder's content; [] when the list names no command."""
    try:
        import suite_record as record
    except ImportError:
        if (pathlib.Path(root) / "tools" / "suite.json").is_file():
            return ["The suite: tools/suite_record.py is missing, so the start cannot say whether a passing run "
                    "tested this content."]
        return []
    try:
        if not record.commands(root):
            return []
    except ValueError as e:
        return [f"The suite: {e}. Fix it, or empty its list to switch the suite's checks off."]
    digest = record.content_digest(root)
    runs = record.records(root) if digest else None
    if runs is None:
        return ["The suite: the content's digest or the list of worktrees could not be taken (git, "
                "tools/project_paths.py or .claude/hooks/guard_git.py failed), so no passing run is looked for."]
    for folder, found in runs:
        if found.get("digest") == digest:
            return [f"The suite: a passing run tested this content ({found.get('time', 'no time')}, in {folder})."]
    return ["The suite: no passing run of the whole suite has tested this content. It passes before a merge into "
            f"{default}, and the merge check starts it: a merge into {default} that no passing run allows is refused "
            "and starts the run on the content that would land; once it has passed, the same merge goes ahead "
            "(.claude/hooks/guard_git.py, item 11; the skill close, section 4). Where the hooks are off, run it by "
            "hand before that merge: python3 tools/run_suite.py."]


def worktree_folders(root):
    code, out = git(root, "worktree", "list", "--porcelain")
    found = [pathlib.Path(root)]
    if code == 0:
        found += [pathlib.Path(x[len("worktree "):]) for x in out.splitlines() if x.startswith("worktree ")]
    return found


def record_missing(session, root=ROOT):
    """The record-first guard's reason, or None: None when the session's record exists, when the start
    script never ran in this session, or with light tracking."""
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session) or not tracking_full(root):
        return None
    marker = read_marker(root, session)
    if marker is None:
        return None
    if marker.get("record") and pathlib.Path(marker["record"]).is_file():
        return None
    started = marker.get("started", 0)
    for folder in worktree_folders(root):
        for path in session_records(folder):
            try:
                if path.stat().st_mtime >= started:
                    write_marker(root, session, path)
                    return None
            except OSError:
                continue
    return ("Refused: this session's record does not exist yet (the record-first guard). Start it before the first "
            "agent launch or commit: python3 tools/start.py --record-only, which writes "
            f"{paths.sessions()}/SESSION_<date>.md in the folder of the default branch (CLAUDE.md, \"At the start of a "
            "session\").")


def main(argv=None):
    ap = argparse.ArgumentParser(description="The mechanical steps of a session's start.")
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    ap.add_argument("--record-only", action="store_true")
    args = ap.parse_args(argv)
    session = args.session if args.session and SESSION_ID.fullmatch(args.session) else None
    root = ROOT
    default = answers(root).get("default_branch") or "main"
    full = tracking_full(root)
    if session:
        write_marker(root, session)
    if args.record_only:
        folder = worktree_of(root, default) or root
        if not full:
            print("No session record with light tracking.")
            return 0
        path = start_record(folder, session or "unknown", ["Started by python3 tools/start.py --record-only."])
        if session:
            write_marker(root, session, path)
        print(f"Session record started: {path}")
        return 0
    lines, folder = branch_step(root, default)
    lines[1:1] = pipeline_step(root, default)
    lines += base_step(root)
    tracking_folder = folder or root
    if full:
        files = ["--table", str(tracking_folder / paths.backlog()),
                 "--history", str(tracking_folder / paths.state_history())]
        lines += run_check(root, "tools/backlog.py", *files, "check", cwd=tracking_folder)
        lines += run_check(root, "tools/backlog.py", *files, "view", "--owner", "owner", "--status", "open",
                           cwd=tracking_folder)
    lines += run_check(root, "tools/check_agent_types.py")
    lines += run_check(root, "tools/check_hooks.py", *(["--session", session] if session else []))
    lines += suite_step(root, default)
    lines += records_step(tracking_folder, full)
    if full and folder is not None:
        path = start_record(folder, session or "unknown", lines)
        if session:
            write_marker(root, session, path)
        lines.append(f"This session's record is started: {path}. Write in it as the session goes.")
    elif full:
        lines.append("This session's record is not started: the branch above has no folder of the default branch. "
                     "Start it there with python3 tools/start.py --record-only.")
    print("Start (python3 tools/start.py):\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
