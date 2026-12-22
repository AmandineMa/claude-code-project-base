#!/usr/bin/env python3
"""check_only_report_changed.py: a checker changed nothing but its report.

A checker (the glossary, GLOSSARY.md, says who is one) writes its report to one file its brief
names, in work/<task>/reports/, and replies with a short summary. This script checks that
it wrote nothing else: it compares the repository as git sees it (the working tree and the
untracked files, plus the commit checked out) before the launch and after the return.

Usage, from the project's root:
  python3 tools/check_only_report_changed.py --snapshot FILE
      at the launch: records the state in FILE. Keep FILE out of the way of the check:
      .claude/state/ (gitignored) is the place, e.g., .claude/state/snap_<name>.json.
  python3 tools/check_only_report_changed.py --check FILE --report PATH [--allow PATH ...]
          [--allow-commit REV ...]
      after the return: compares with FILE.
      --report PATH       the report the brief names, work/<task>/reports/<file>
      --allow PATH        a file, or a folder and all below it, that another agent or the
                          coordinator may change at the same moment
      --allow-commit REV  a commit the coordinator made during the check, by its hash or
                          any name git reads, e.g., HEAD~1
      Each of the two takes one value or more, and may be given again: every value counts.

What counts as a change: a file whose content, or git's status of it, differs from the
snapshot; a file that appears or disappears from git's list of changed and untracked files;
another branch checked out; the snapshot's commit no longer in the branch's history (a
reset or a rewrite); and each commit made since the snapshot, with the files it changes.
Each such file and commit is named.

The job record of the report's task. The hook after a launch adds the launch to the task's
job record (.claude/hooks/after_agent.py), after the snapshot the coordinator took before
the launch; the coordinator adds why it launched the agent, and other hooks add
their entries while the checker runs (the owner's answers to a card). So a job record of the
report's task, work/<task>/JOB_<task>.md or JOB_<task>_<n>.md, to which text was only added
at its end since the snapshot is set aside, and the output names it with the headings of the
entries added, so that the coordinator sees each. The snapshot holds each job record's length
and digest for this (job_records()). A job record changed elsewhere than at its end, one that
is new, and the job record of another task count as changes; so does any job record with a
snapshot taken before this rule, which holds no lengths.

Commits made during the check. The coordinator may commit while a checker runs, e.g., the
job record or another agent's report. A commit made since the snapshot, on the same
branch, passes in either of two forms:
  - every file it changes is the report or an allowed path (--allow);
  - it is named with --allow-commit. Every file it changes is then allowed, in the commit
    and in the working tree while the file stays as committed. The output names each file
    of a named commit, so the coordinator sees what it vouched for.
Any other commit fails, named with its files. The commits are read along the branch's
first parents: a merge counts as one commit, with the files it changes against its first
parent. On a pass, the output names each commit made during the check.

Exit 0: only the report (and allowed paths and commits) changed, and the report exists, in
the working tree or in a commit made during the check. Exit 1: another file changed, a
commit changed another file, or the checkout moved to another branch or lost a commit; each
is named. Exit 3: nothing else changed, but the report was not written: file the agent's
reply with tools/file_report.py instead; or the report is still under its work-in-progress
name, PATH.part (tools/project_paths.py), which the output then names: the agent did not
rename it as its last act. That name counts as the report, so a project whose .gitignore
lacks its rule does not fail on it. Exit 2: a usage error, no git repository, a
snapshot that cannot be read, or an --allow-commit that names no commit made since the
snapshot.

Limits. Git does not list ignored files, so a change to one is not seen. The script tells
what changed, not who changed it: a file another agent changed at the same moment fails
the check unless it is allowed. A file changed and then restored before the return is not
seen. A named commit vouches for every file it holds: a file the checker changed and the
coordinator then committed with its own (e.g., by git add -A) passes with it. Staging files
by name and allowing paths rather than commits keep that case visible.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the work folder: work/, or under the private folder

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Refused(Exception):
    pass


def git(*args):
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise Refused(f"git could not run ({e})")
    if r.returncode != 0:
        raise Refused(f"git {' '.join(args)} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def git_ok(*args):
    """True when git exits 0: a yes-or-no question, e.g., merge-base --is-ancestor."""
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError) as e:
        raise Refused(f"git could not run ({e})")


def commits_since(snap_head, head):
    """The commits after snap_head up to head along the first parents, oldest first, as
    (hash, subject, files it changes against its first parent)."""
    span = head if snap_head == "none" else f"{snap_head}..{head}"
    out = []
    for c in git("rev-list", "--first-parent", "--reverse", span).decode().split():
        parents = git("rev-list", "--parents", "-n", "1", c).decode().split()[1:]
        trees = [parents[0], c] if parents else ["--root", c]
        names = git("diff-tree", "-r", "--no-commit-id", "--name-only", "--no-renames", "-z", *trees)
        subject = git("log", "-1", "--format=%s", c).decode("utf-8", "replace").strip()
        out.append((c, subject, sorted({p for p in names.decode("utf-8", "surrogateescape").split("\0") if p})))
    return out


def digest(path):
    p = ROOT / path
    if p.is_symlink():
        return "link:" + str(p.readlink())
    if p.is_dir():
        return "folder"
    if not p.exists():
        return "absent"
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def kept(text):
    """A job record's text as the snapshot measures it: its trailing line ends set aside, since a hook that adds an
    entry rewrites them (tools/job_record.py, append())."""
    return text.rstrip(b"\r\n")


def job_records():
    """{path: [length, digest]} of each job record of the work folder, work/<task>/JOB_<task>.md or
    JOB_<task>_<n>.md, measured by kept()."""
    folder = ROOT / paths.work()
    out = {}
    for p in sorted(folder.glob("*/JOB_*.md")) if folder.is_dir() else []:
        if p.is_file() and re.fullmatch(rf"JOB_{re.escape(p.parent.name)}(?:_\d+)?\.md", p.name):
            text = kept(p.read_bytes())
            out[p.relative_to(ROOT).as_posix()] = [len(text), hashlib.sha256(text).hexdigest()]
    return out


def added_to_records(snap, report, changed):
    """{path: [the headings of the entries added]} of the job records of the report's task, among `changed`, to
    which text was only added at their end since the snapshot (the module's docstring)."""
    task = (paths.in_work(report) or [None])[0]
    out = {}
    for path, measure in (snap.get("records") or {}).items():
        if path not in changed or (paths.in_work(path) or [None])[0] != task or not (ROOT / path).is_file():
            continue
        try:
            size, digest = measure
            text = (ROOT / path).read_bytes()
        except (OSError, TypeError, ValueError):
            continue
        if not isinstance(size, int) or len(text) < size or hashlib.sha256(text[:size]).hexdigest() != digest:
            continue
        added = text[size:].decode("utf-8", "replace")
        out[path] = [x.strip() for x in added.splitlines() if x.startswith("#")]
    return out


def state(exclude=()):
    """{"head": ..., "branch": ..., "files": {path: [status, digest]}, "records": job_records()}, the files being
    every changed or untracked file."""
    git("rev-parse", "--git-dir")
    try:
        head = git("rev-parse", "--verify", "-q", "HEAD").decode().strip()
    except Refused:
        head = "none"
    try:
        branch = git("symbolic-ref", "-q", "--short", "HEAD").decode().strip()
    except Refused:
        branch = "detached"
    out = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    files = {}
    for entry in out.decode("utf-8", "surrogateescape").split("\0"):
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if path in exclude:
            continue
        files[path] = [status, digest(path)]
    return {"head": head, "branch": branch, "files": files, "records": job_records()}


def rel(path):
    p = pathlib.Path(path).expanduser()
    p = (p if p.is_absolute() else pathlib.Path.cwd() / p).resolve()
    try:
        return p.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return None


def allowed(path, allows):
    return any(path == a or path.startswith(a.rstrip("/") + "/") for a in allows)


def new_commits(snap, now):
    """(the commits made since the snapshot, or None, and the reason the checkout moved, or None)."""
    if snap["branch"] != now["branch"]:
        return None, (f"the checkout moved from {snap['branch']} at {snap['head'][:12]} to {now['branch']} "
                      f"at {now['head'][:12]}")
    if snap["head"] == now["head"]:
        return [], None
    if now["head"] == "none" or (snap["head"] != "none" and not git_ok("merge-base", "--is-ancestor",
                                                                       snap["head"], now["head"])):
        where = "the detached checkout" if now["branch"] == "detached" else now["branch"]
        return None, (f"{where} lost the snapshot's commit {snap['head'][:12]}: it is at {now['head'][:12]}, "
                      "after a reset or a rewrite of its history")
    return commits_since(snap["head"], now["head"]), None


def check(snap, now, report, allows, commits=(), named=()):
    """(changed files other than the report, allowed paths and the job records added to, the failed commits and
    moves, the report written, the lines of the commits accepted, the lines of the job records added to).
    `commits` are those made since the snapshot (new_commits); `named`, the hashes given with --allow-commit."""
    before, after = snap["files"], now["files"]
    failed, accepted, vouched, in_commits = [], [], set(), set()
    for c, subject, files in commits:
        in_commits.update(files)
        if c in named:
            vouched.update(files)
            accepted.append(f"- {c[:12]} \"{subject}\", named with --allow-commit: {', '.join(files) or 'no file'}")
            continue
        outside = [p for p in files if p != report and not allowed(p, allows)]
        if outside:
            failed.append(f"the commit {c[:12]} \"{subject}\", made during the check, changes "
                          f"{', '.join(outside)}, outside the report and the allowed paths")
        else:
            accepted.append(f"- {c[:12]} \"{subject}\": {', '.join(files) or 'no file'}")
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    records = added_to_records(snap, report, [p for p in changed if p not in in_commits])
    added = [f"- {path}: " + ("; ".join(f"\"{h}\"" for h in heads) if heads else "text with no heading")
             for path, heads in records.items()]
    others = [p for p in changed if p not in (report, paths.in_progress(report)) and not allowed(p, allows)
              and p not in records
              and not (p in vouched and p not in after)]   # a named commit's file, still as committed
    written = (report in changed or report in in_commits) and (ROOT / report).is_file()
    return others, failed, written, accepted, added


def main():
    ap = argparse.ArgumentParser(description="A checker changed nothing but its report.")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot", metavar="FILE")
    mode.add_argument("--check", metavar="FILE")
    ap.add_argument("--report")
    ap.add_argument("--allow", nargs="+", action="extend", default=[])
    ap.add_argument("--allow-commit", nargs="+", action="extend", default=[])
    a = ap.parse_args()
    name = "check_only_report_changed.py"
    try:
        snap_file = pathlib.Path(a.snapshot or a.check).expanduser()
        snap_rel = rel(snap_file)
        exclude = {snap_rel} if snap_rel else set()
        if a.snapshot:
            if a.report or a.allow or a.allow_commit:
                raise Refused("--report, --allow and --allow-commit go with --check, not --snapshot")
            s = state(exclude)
            snap_file.parent.mkdir(parents=True, exist_ok=True)
            snap_file.write_text(json.dumps(s, indent=1, sort_keys=True), encoding="utf-8")
            print(f"{name}: snapshot of {len(s['files'])} changed or untracked file(s) at {s['branch']} "
                  f"{s['head'][:12]} written to {snap_file}")
            return 0
        if not a.report:
            raise Refused("--check needs --report PATH")
        report = rel(a.report)
        below = paths.in_work(report) if report else None
        if not below or len(below) < 3 or below[1] != "reports":
            raise Refused(f"--report {a.report} is not in {paths.work()}/<task>/reports/ of this project")
        allows = []
        for x in a.allow:
            r = rel(x)
            if r is None:
                raise Refused(f"--allow {x} is not inside this project")
            allows.append(r)
        try:
            snap = json.loads(snap_file.read_text(encoding="utf-8"))
            snap["files"], snap["head"], snap["branch"]
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise Refused(f"the snapshot {snap_file} cannot be read ({e})")
        named = set()
        for x in a.allow_commit:
            try:   # not an f-string: its doubled braces would read as template syntax
                named.add(git("rev-parse", "--verify", "-q", x + "^{commit}").decode().strip())
            except Refused:
                raise Refused(f"--allow-commit {x} names no commit of this repository")
        now = state(exclude)
        commits, moved = new_commits(snap, now)
        if commits is not None:
            made = {c for c, _, _ in commits}
            stray = sorted(x[:12] for x in named - made)
            if stray:
                raise Refused(f"--allow-commit {', '.join(stray)}: not a commit made since the snapshot "
                              f"({snap['head'][:12]} on {snap['branch']})")
        others, failed, written, accepted, added = check(snap, now, report, allows, commits or [], named)
        if moved:
            failed.append(moved)
    except Refused as e:
        print(f"{name}: {e}", file=sys.stderr)
        return 2
    shown = ("The task's job record was only added to at its end since the snapshot, and is set aside. Read that "
             "each entry added is a hook's or yours:\n" + "\n".join(added)) if added else ""
    if others or failed:
        print(f"{name}: FAIL. Besides the report {report}, the checker changed:")
        for p in others + failed:
            print(f"- {p}")
        print("Undo these changes (git shows each), tell the owner, and do not file the report until it is checked.")
        if shown:
            print(shown)
        return 1
    if not written:
        if (ROOT / paths.in_progress(report)).is_file():
            print(f"{name}: the report is still under its work-in-progress name, {paths.in_progress(report)}, and "
                  f"nothing else changed: its agent did not rename it to {report} as its last act. Read it; rename "
                  "it if it is whole, else relaunch the agent.")
        else:
            print(f"{name}: the report {report} was not written, and nothing else changed. File the agent's reply "
                  "with python3 tools/file_report.py instead.")
        if shown:
            print(shown)
        return 3
    print(f"{name}: PASS. Only the report {report} changed" + (f" (besides allowed paths: {', '.join(allows)})"
                                                                if allows else "") + ".")
    if accepted:
        print("Commits made during the check, each accepted:")
        print("\n".join(accepted))
    if shown:
        print(shown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
