#!/usr/bin/env python3
"""Publish the project without its private folder: the files of one commit, committed in the
working copy of a separate public repository, which keeps a history of its own.

    python3 tools/export_public.py PUBLIC [--commit REV] [--exclude PATH ...] [--settings FILE] [--message TEXT]
                                          [--root DIR]

The project works in a private repository that keeps everything, its private folder included.
Every commit of that history holds the folder, so the history itself never goes public. This
tool takes the files of one commit, leaves out the private folder and each path that --exclude
names, and writes the rest into PUBLIC. There it replaces the whole tree and commits once, on
the branch checked out: each run adds one commit to the public history, and the first run
starts it. It never pushes. Publishing is the owner's act, so the tool prints the command that
pushes the new commit.

  PUBLIC     the working copy of the public repository: a clone of it, or a new or empty
             folder, where the tool starts a repository (git init) on a branch named like the
             default branch. It lies outside the project folder.
  --commit   the commit to publish; by default the head of the default branch: the branch that
             .copier-answers.yml names as default_branch, or main when it names none, read as a
             local branch, else as origin/<branch>.
  --exclude  one more file or folder to leave out, by its path from the project's root; give it
             once per path, e.g., --exclude records --exclude work for a project whose records
             lie outside a private folder. A path that names nothing at the commit is refused,
             so that a typing error cannot publish what it was meant to keep.
  --settings the settings file of the privacy check, tools/privacy_check.py, by its path from the
             project's root, read at the commit; by default tools/privacy_check.json when the commit
             holds it. Its "exclude" names more paths to leave out: named there once, they are left
             out by this tool and by the check the suite runs (tests/test_privacy_check.py) both.
  --message  the message of the public commit; by default "Public copy of <the commit's short id>".
  --root     the project folder; by default this tool's project.

The private folder is the PRIVATE of tools/project_paths.py at that commit, read by
private_at() of tools/move_live_files.py, whose git helpers this tool shares.

Before it writes anything, it runs the privacy check, run_check() of tools/privacy_check.py, on
the files it would publish, against the files it leaves out, and prints what the check allowed,
each with its reason. A file that repeats a line of a left-out file word for word, or holds an
email address, what looks like a key, a scratch-folder path, a home path, a phone-like number or
the id of a commit of the project, is refused with the check's findings. A finding the
project means to publish is allowed only in the settings file at the commit, with its reason:
the tool has no option to go past a finding when it runs, so that each allowance stays in the
history with its reason.

The tool reads the commit's files as Git stores them, never the working tree: a change not yet
committed, or a file Git ignores, is not published. It writes only into PUBLIC. There it
deletes the files the public repository tracks, writes the commit's files with their modes,
stages exactly those files, even where the copy's own .gitignore matches them, and commits. A
file that only the public repository held goes with the new commit: the public repository holds
nothing of its own.

It refuses (exit 1), with its reason and before it writes anything, when:
  - the project has no private folder at that commit and no --exclude is given, so the copy
    would hold everything, the records included;
  - an --exclude, or a path of the settings' "exclude", names nothing at that commit;
  - the privacy check finds a file to publish that repeats a line of a left-out file, or holds
    an email address, a key, a scratch-folder path, a home path, a phone-like number or a commit
    id of the project that its settings do not allow;
  - the repository of PUBLIC holds a commit of the private history, e.g., a clone of the private
    repository: its next push would publish that history;
  - PUBLIC holds changes not yet committed;
  - a file to publish is a submodule.

What it does not do:
  - It publishes every file outside the left-out paths as the commit holds it, so a private
    fact written there goes public with the file unless the privacy check finds it. A fresh
    render holds such places:
      - CLAUDE.md, with the project's name and description, the owner's name, and later the
        owner's standing preferences and the project's own homes (the skill project-setup);
      - .copier-answers.yml, with every answer, the private folder's name and the base's
        address included;
      - records/RULES.md, PIPELINE.md, AGENTS.md, .github/workflows/ci.yml and the agent types
        in .claude/agents/, with the project's name; PIPELINE.md also names the owner, and the
        rules file holds the rules the owner sets;
      - the allow lists tools/code_allow.txt and tools/style_allow.txt, tools/security_allow.json
        and tools/closeout.json, with the words, permissions and exemptions the project adds,
        each with its reason;
      - .claude/settings.json and the skills, wherever the project edits them.
  - It searches the published files only as the privacy check does: for a line of a left-out
    file repeated word for word, an email address, what looks like a key, a scratch-folder path,
    a home path, a phone-like number and the id of a commit of the project. A private fact
    written in other words, in a line too short to compare, or as a name or a sum alone, goes
    public with its file; the owner still reads what goes public before the push.
  - It rewrites no path: a published file that names a file of the private folder still names it.
  - It pushes nothing, and it creates no repository on a host.

Exit 0: the copy is committed, or the public copy already held those files and no commit was
needed. Exit 1: a refusal; nothing is written. Exit 2: the command cannot run (--root is not a
repository, the commit does not exist, PUBLIC and the project folder lie one inside the other,
PUBLIC is not the top folder of a repository, a path to leave out is not a plain path inside the
project, the settings file is missing at the commit or not of its form, git could not say which
strings name a commit, or git could not make the commit: the files are then written and staged in
PUBLIC).
"""
import argparse
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import move_live_files as shared  # noqa: E402  git helpers and private_at(), one home for both tools
import privacy_check as privacy  # noqa: E402  the check of the files to publish, and plain()

ROOT = pathlib.Path(__file__).resolve().parents[1]
ANSWERS = ".copier-answers.yml"
CHUNK = 500        # blobs read per git call
Usage, Refused = shared.Usage, shared.Refused


def default_branch(root):
    path = root / ANSWERS
    if path.is_file():
        m = re.search(r"^default_branch:\s*(.+?)\s*$", path.read_text(encoding="utf-8"), re.M)
        if m and m.group(1).strip("'\""):
            return m.group(1).strip("'\"")
    return "main"


def chosen(root, given):
    """(the name, the full id) of the commit to publish."""
    if given:
        return given, shared.commit_of(root, given)
    branch = default_branch(root)
    for rev in (branch, f"origin/{branch}"):
        r = shared.run(root, "rev-parse", "--verify", "--quiet", rev + "^" + "{commit}")
        if r.returncode == 0:
            return rev, r.stdout.decode().strip()
    raise Usage(f"no branch {branch} nor origin/{branch} in {root}; name the commit with --commit")


def inside(path, folder):
    path, folder = path.resolve(), folder.resolve()
    return path == folder or folder in path.parents


def remove_empty(folder, top):
    while folder != top and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def check_public(public, root, start):
    """The public working copy, made when new; a usage error or a refusal when it cannot take the copy."""
    if inside(public, root) or inside(root, public):
        raise Usage(f"{public} and the project folder {root} lie one inside the other; name a folder outside it")
    if public.exists() and not public.is_dir():
        raise Usage(f"{public} is not a folder")
    if not public.exists() or not any(public.iterdir()):
        return None
    top = shared.top_of(public)
    shared_ids = [c for c in shared.git(root, "rev-list", "--max-parents=0", start).decode().split() + [start]
                  if shared.run(top, "cat-file", "-e", c + "^" + "{commit}").returncode == 0]
    if shared_ids:
        raise Refused(f"the repository of {top} holds commit {shared_ids[0][:12]} of the private history; its next "
                      "push would publish that history. Start the public copy in a new folder, or in a clone of "
                      "a public repository that never held the private history")
    if shared.git(top, "status", "--porcelain").strip():
        raise Refused(f"{top} holds changes not yet committed; commit or remove them first, since each copy "
                      "replaces the whole tree")
    return top


def branch_of(public):
    r = shared.run(public, "symbolic-ref", "--quiet", "--short", "HEAD")
    if r.returncode != 0:
        raise Usage(f"{public} is on no branch; check out the branch to publish on")
    return r.stdout.decode().strip()


def push_command(public, branch):
    remote = shared.run(public, "config", f"branch.{branch}.remote").stdout.decode().strip()
    if not remote and "origin" in shared.git(public, "remote").decode().split():
        remote = "origin"
    if remote:
        return [f"git -C {public} push {remote} {branch}"]
    return [f"git -C {public} remote add origin <the address of the public repository>",
            f"git -C {public} push -u origin {branch}"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Publish the files of one commit, without the private folder, "
                                             "as a new commit of a separate public repository.")
    ap.add_argument("public", help="the working copy of the public repository, or a new or empty folder")
    ap.add_argument("--commit", help="the commit to publish (default: the head of the default branch)")
    ap.add_argument("--exclude", action="append", default=[], help="one more path to leave out; once per path")
    ap.add_argument("--settings", help=f"the privacy check's settings file, read at the commit (default: "
                                       f"{privacy.SETTINGS} if the commit holds it)")
    ap.add_argument("--message", help="the public commit's message")
    ap.add_argument("--root", help="the project folder (default: this tool's project)")
    args = ap.parse_args(argv)
    try:
        return publish(args)
    except Refused as e:
        print(f"Refused, nothing written: {e}")
        return 1
    except Usage as e:
        print(f"Usage error: {e}", file=sys.stderr)
        return 2


def publish(args):
    root = shared.top_of(pathlib.Path(args.root) if args.root else ROOT)
    name, start = chosen(root, args.commit)
    private = shared.private_at(root, start)
    contents = privacy.tree_files(root, start)
    settings = privacy.read_settings(contents, privacy.plain(args.settings, "--settings") if args.settings else None)
    excludes = list(dict.fromkeys([privacy.plain(e) for e in args.exclude] + settings.get("exclude", [])))
    if not private and not excludes:
        raise Refused(f"the project has no private folder at {name} (tools/project_paths.py) and no --exclude "
                      "names a path to leave out, so the copy would publish everything, the records included. "
                      "Name each path to leave out with --exclude")
    files = shared.tree(root, start)
    empty = [e for e in excludes if not any(shared.under(p, e) for p in files)]
    if empty:
        raise Refused(f"--exclude {', '.join(empty)}: nothing at {name} has this path")
    left_out = ([private] if private else []) + excludes
    kept = {p: v for p, v in files.items() if not any(shared.under(p, e) for e in left_out)}
    links = [p for p, (mode, _) in kept.items() if mode == "160000"]
    if links:
        raise Refused(f"{links[0]} is a submodule, which a copy cannot carry; leave it out with --exclude")
    found = privacy.run_check({p: b for p, b in contents.items() if p in kept},
                              {p: b for p, b in contents.items() if p not in kept}, private, settings,
                              commits=privacy.commits_in(root))
    privacy.report(found)
    if found.findings:
        n = len(found.findings)
        raise Refused(f"the privacy check (tools/privacy_check.py) found {n} finding{'' if n == 1 else 's'} in the "
                      "files to publish, listed above. Reword each line, leave its file out, or allow it in the settings "
                      f"file ({settings.get('file', privacy.SETTINGS)}) with its reason; commit, then run again")
    public = pathlib.Path(args.public).expanduser().resolve()
    top = check_public(public, root, start)
    if top is None:
        public.mkdir(parents=True, exist_ok=True)
        shared.git(public, "init", "-q", "-b", default_branch(root))
        top = public
    branch = branch_of(top)

    tracked = [os.fsdecode(p) for p in shared.git(top, "ls-files", "-z").split(b"\0") if p]
    for rel in tracked:
        (top / rel).unlink(missing_ok=True)
        remove_empty((top / rel).parent, top)
    paths = sorted(kept)
    for i in range(0, len(paths), CHUNK):
        part = paths[i:i + CHUNK]
        content = shared.blobs(root, [kept[p][1] for p in part])
        for rel in part:
            shared.write(top / rel, kept[rel][0], content[kept[rel][1]])
    shared.stage(top, sorted(set(paths) | set(tracked)), "-f")

    counts = ", ".join(f"{e}{'' if e in files else '/'} ({sum(shared.under(p, e) for p in files)} files)"
                       for e in left_out)
    if not shared.git(top, "status", "--porcelain").strip():
        print(f"The public copy in {top} already holds the files of {name} ({start[:12]}): no commit was needed. "
              f"Left out: {counts}.")
        return 0
    message = args.message or f"Public copy of {start[:12]}"
    r = shared.run(top, "commit", "-q", "-m", message)
    if r.returncode != 0:
        raise Usage(f"git could not commit in {top}: {r.stderr.decode(errors='replace').strip()}. The files are "
                    f"written and staged there; once git can commit, run: git -C {top} commit -m \"{message}\"")
    made = shared.git(top, "rev-parse", "HEAD").decode().strip()
    count = shared.git(top, "rev-list", "--count", "HEAD").decode().strip()
    print(f"Committed the public copy of {name} ({start[:12]}) in {top}, branch {branch}: commit {made[:12]}. "
          f"The public history now holds {count} commit{'' if count == '1' else 's'}, none of the private "
          "history.")
    print(f"Published {len(kept)} files. Left out: {counts}.")
    print("Nothing is pushed. Read what goes public, then push it yourself:")
    for line in push_command(top, branch):
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
