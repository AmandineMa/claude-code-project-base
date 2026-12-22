#!/usr/bin/env python3
"""Bring the live files to their new places, with the project's content, after `copier update`
changed the answer private_folder.

    python3 tools/move_live_files.py [--base-old DIR] [--from COMMIT] [--root DIR]

Run it right after the update that changes the private folder (the skill base-update), before
anything is committed. Alone, the update loses the project's content at the new places: it
deletes each live file the base writes at its old place and writes a blank starting copy at the
new one, and it leaves the files the project wrote itself (the job folders, the session records)
where they were. Copier updates only a clean tree, so the last commit (--from, HEAD by default)
still holds every live file as the project left it. For each live file of that commit:

  - a file the update left in place is the project's own: the tool moves it to its new place;
  - a file the update deleted and wrote anew gets the project's copy from the last commit, in
    place of the blank one;
  - a file the update deleted and did not write anew stays deleted: its option was switched
    off in the same update (PIPELINE.md, section 4.6), and Git keeps its history.

Of the files the base writes there, two belong to the pipeline, and an update may change them:
the README.md of the work folder and the one of the sessions folder. When the base's new copy of
one differs from the project's, the tool merges the three versions with git merge-file: the
project's, the base's new one, and the base's old one, which it reads in the folder --base-old
names (the base's old version rendered with the old answers, as the skill base-update renders
it before the update). A conflict leaves copier's markers ("<<<<<<< before updating" and
">>>>>>> after updating"), and the tool does not stage that file. The base's other files there
are starting copies that an update never rewrites (copier.yml, _skip_if_exists), so the tool
keeps the project's copy as it is.

The live files, as places inside the private folder, or from the root when there is none:
  - the work folder, whole;
  - the records folder, but for the rules file records/RULES.md, a file of the base that never
    moves;
  - the light tracking's TODO.md, only where the base wrote it: a TODO.md that the update left
    in place belongs to the project and stays;
  - in a private folder, its own allow list, code_allow.txt.
From one folder to another, the whole folder moves, the project's other data in it included.
When the folder is given up, the live files move to the root and the folder's other files stay,
listed on the output: with no private folder, nothing keeps them out of a public copy. The words
of the folder's allow list that tools/code_allow.txt lacks go to the end of that file, which is
then the code detector's only list.

The names come from tools/project_paths.py. The old folder is its PRIVATE at the last commit
(none, when the file is missing there); the new one is its PRIVATE in the working tree; the
work folder, the records folder and the to-do file are the places its functions give.

Then the tool stages each move with git add, so that `git status` shows a rename wherever the
content allows one, and removes the old folders it left empty. A file that Git does not track
and that stays at an old place is listed.

It refuses, before it writes anything (exit 1), when:
  - a new place already holds a file at the last commit, e.g., a TODO.md of the project's own at
    the root when the folder is given up, or, for a file the update left in place, already holds
    one in the working tree: the tool overwrites nothing;
  - Git ignores a new place, so the live files would leave Git;
  - the base's new copy of a file of the pipeline differs from the project's, and --base-old is
    missing or holds no old copy of it;
  - a live path holds a submodule.
A second run finds its moves staged and leaves them as they are.

Exit 0: every live file is in its new place, or nothing had to move. Exit 1: it refused, and wrote
nothing. Exit 2: a usage error: --root is no git repository, the commit --from names does not
exist, or a private folder is not one plain folder name. Exit 3: it moved the files, and a merge
left conflict markers to settle by hand (the skill base-update).

Limits. A path written inside a moved file, e.g., a job record that names another record, still
names the old place: the tool rewrites no path inside a file. The close-out gate's check SF
reports such a name in the files it reads, e.g., the state file's line on its history file,
which the base wrote with the old place, once no branch it reads holds the old place; until
then, only the gate's --verbose lists the name. When a folder is set, the words the project had added
to tools/code_allow.txt stay there, since nothing tells them from the base's own. Files that Git
does not track are not moved: the last commit does not hold them.

tools/export_public.py reads the private folder of a commit with private_at() below, and
reads the commit's files with the same helpers.
"""
import argparse
import ast
import dataclasses
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the one home of the live places and of a folder name's form

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATHS_FILE = "tools/project_paths.py"
RULES = "records/RULES.md"     # the rules file: a file of the base, outside any private folder
OURS, BASE, THEIRS = "before updating", "the base's old copy", "after updating"   # copier's labels
MARKERS = (f"<<<<<<< {OURS}", f">>>>>>> {THEIRS}")
SHOWN = 20


class Usage(Exception):
    """Exit 2."""


class Refused(Exception):
    """Exit 1: a reason, nothing written."""


# --- git, shared with tools/export_public.py ---------------------------------------------------

def run(root, *args, data=None, env=None):
    """git in `root`, as a finished process with its output in bytes."""
    base = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    return subprocess.run(["git", "-C", str(root), *args], input=data, capture_output=True,
                          env={**base, **(env or {})})


def git(root, *args, data=None, env=None):
    """git's output in bytes; a failure is a usage error, with git's own words."""
    r = run(root, *args, data=data, env=env)
    if r.returncode != 0:
        raise Usage(f"git {args[0]} failed in {root}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def top_of(root):
    """The top folder of the repository at `root`; a usage error when `root` is not one."""
    r = run(root, "rev-parse", "--show-toplevel")
    if r.returncode != 0 or pathlib.Path(r.stdout.decode().strip()).resolve() != pathlib.Path(root).resolve():
        raise Usage(f"{root} is not the top folder of a git repository")
    return pathlib.Path(root).resolve()


def commit_of(root, rev):
    """The full id of the commit `rev` names; a usage error when it names none."""
    r = run(root, "rev-parse", "--verify", "--quiet", rev + "^" + "{commit}")
    if r.returncode != 0:
        raise Usage(f"no commit {rev!r} in {root}")
    return r.stdout.decode().strip()


def tree(root, commit):
    """{path: (mode, id)} of each file the commit holds, submodules included (mode 160000)."""
    found = {}
    for item in git(root, "ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        if item:
            meta, path = item.split(b"\t", 1)
            mode, _kind, oid = meta.decode().split()
            found[os.fsdecode(path)] = (mode, oid)
    return found


def blobs(root, ids):
    """{id: bytes} of each blob, read in one git call."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return {}
    out = git(root, "cat-file", "--batch", data="".join(f"{i}\n" for i in ids).encode())
    found, at = {}, 0
    for oid in ids:
        end = out.index(b"\n", at)
        head = out[at:end].split()
        if len(head) != 3:
            raise Usage(f"git cat-file could not read {oid}: {out[at:end].decode(errors='replace')}")
        size = int(head[2])
        found[oid] = out[end + 1:end + 1 + size]
        at = end + 1 + size + 1
    return found


def write(path, mode, data):
    """Write a file of a commit at `path`, with its mode: a link, a script or a plain file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.exists():
        path.unlink()
    if mode == "120000":
        os.symlink(os.fsdecode(data), path)
    else:
        path.write_bytes(data)
        os.chmod(path, 0o755 if mode == "100755" else 0o644)


def private_in(text, where):
    """The PRIVATE that a text of tools/project_paths.py sets, "" when it sets none."""
    value = ""
    try:
        for node in ast.parse(text).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PRIVATE"
                                                    for t in node.targets):
                value = ast.literal_eval(node.value)
    except (SyntaxError, ValueError) as e:
        raise Usage(f"{where}: PRIVATE cannot be read ({e})")
    value = str(value).strip().strip("/")
    if value and not paths.NAME.fullmatch(value):
        raise Usage(f"{where}: the private folder {value!r} is not one plain folder name")
    return value


def private_at(root, commit):
    """The private folder of the project at `commit`, "" when it has none or no tools/project_paths.py."""
    r = run(root, "show", f"{commit}:{PATHS_FILE}")
    return private_in(r.stdout.decode("utf-8"), f"{PATHS_FILE} at {commit[:12]}") if r.returncode == 0 else ""


def under(path, folder):
    """True when `path` is `folder` or lies below it."""
    return path == folder or path.startswith(folder + "/")


def stage(root, names, *options):
    """git add -A of exactly these paths: no glob, no pathspec magic."""
    if names:
        git(root, "add", "-A", *options, "--pathspec-from-file=-", "--pathspec-file-nul",
            data=b"\0".join(os.fsencode(n) for n in names), env={"GIT_LITERAL_PATHSPECS": "1"})


# --- the live places -------------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class Places:
    """The live places inside a private folder, or from the root when there is none."""
    work: str           # the work folder
    records: str        # the records folder
    todo: str           # the to-do file of the light tracking
    pipeline: frozenset  # the two files of the pipeline: the READMEs of the work and sessions folders
    allow: str          # the name of the folder's own allow list
    base_allow: str     # the base's allow list, from the root


def places():
    """The live places as tools/project_paths.py gives them, read inside the private folder."""
    folder = paths.private()

    def inside(path):
        return path[len(folder) + 1:] if folder else path
    # The folder's own allow list has the name of the base's list (project_paths.code_allow()).
    return Places(work=inside(paths.work()), records=inside(paths.records()), todo=inside(paths.todo()),
                  pipeline=frozenset({inside(paths.work_index()), f"{inside(paths.sessions())}/README.md"}),
                  allow=pathlib.PurePosixPath(paths.code_allow()[0]).name, base_allow=paths.code_allow()[0])


@dataclasses.dataclass
class Move:
    old: str
    new: str
    mode: str
    oid: str
    kind: str          # "move", "restore", "merge", "dropped", "done"


def plan(root, old, new, files, index, where):
    """The moves, the folder's allow list (or None), the files that stay, and the reasons to refuse."""
    whole = bool(old and new)
    moves, left, kept, refusals, allow = [], [], [], [], None
    for path, (mode, oid) in sorted(files.items()):
        inner = path if not old else path[len(old) + 1:] if path.startswith(old + "/") else None
        if inner is None:
            continue
        only_rendered = False
        if whole:
            pass
        elif under(inner, where.work) or (under(inner, where.records) and not (not old and inner == RULES)):
            pass
        elif inner == where.todo:
            only_rendered = True
        elif old and inner == where.allow:
            allow = (path, oid)
            continue
        else:
            if old:
                left.append(path)
            continue
        target = f"{new}/{inner}" if new else inner
        here, there = root / path, root / target
        present, rendered = here.exists() or here.is_symlink(), there.exists() or there.is_symlink()
        if mode == "160000":
            refusals.append(f"{path} is a submodule: move it by hand, then run the tool again")
            continue
        if target in index and target not in files:
            moves.append(Move(path, target, mode, oid, "done"))
            continue
        if present:
            if only_rendered:
                kept.append(path)
                continue
            kind = "move"
            if rendered:
                refusals.append(f"{target} already exists in the working tree; {path} would overwrite it")
        elif rendered:
            kind = "merge" if inner in where.pipeline else "restore"
        else:
            kind = "dropped"
        if kind != "dropped" and target in files:
            refusals.append(f"{target} is already a file of the last commit; {path} would overwrite it")
        moves.append(Move(path, target, mode, oid, kind))
    return moves, allow, left, kept, refusals


def ignored(root, names):
    """The paths among `names` that Git ignores."""
    if not names:
        return []
    r = run(root, "check-ignore", "-z", "--stdin", "--no-index", data=b"\0".join(os.fsencode(n) for n in names))
    if r.returncode not in (0, 1):
        raise Usage(f"git check-ignore failed: {r.stderr.decode(errors='replace').strip()}")
    return [os.fsdecode(p) for p in r.stdout.split(b"\0") if p]


def merge3(ours, base, theirs):
    """git merge-file of the three versions, with copier's labels: (the merged bytes, conflicts)."""
    with tempfile.TemporaryDirectory() as tmp:
        names = []
        for name, data in (("ours", ours), ("base", base), ("theirs", theirs)):
            pathlib.Path(tmp, name).write_bytes(data)
            names.append(str(pathlib.Path(tmp, name)))
        r = subprocess.run(["git", "merge-file", "-p", "-L", OURS, "-L", BASE, "-L", THEIRS, *names],
                           capture_output=True)
    if not 0 <= r.returncode <= 127:
        raise Usage(f"git merge-file failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout, r.returncode


def has_markers(data):
    return any(line.startswith(MARKERS) for line in data.decode("utf-8", errors="replace").splitlines())


def words_of(text):
    """{word: line} of an allow list: one word per line, its reason after two spaces or more."""
    found = {}
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            found.setdefault(line.split("  ", 1)[0].strip(), line)
    return found


def shown(names):
    names = list(names)
    more = f"; and {len(names) - SHOWN} more" if len(names) > SHOWN else ""
    return ", ".join(names[:SHOWN]) + more


def described(folder):
    return f"the private folder {folder}/" if folder else "the root (no private folder)"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bring the live files to their new places after copier update "
                                             "changed the private folder.")
    ap.add_argument("--base-old", help="the base's old version rendered with the old answers, for the merge of "
                                       "a file of the pipeline that both the base and the project changed")
    ap.add_argument("--from", dest="start", default="HEAD", help="the commit before the update (default: HEAD)")
    ap.add_argument("--root", help="the project folder (default: this tool's project)")
    args = ap.parse_args(argv)
    try:
        return move(args)
    except Refused as e:
        print(f"Refused, nothing written:\n{e}")
        return 1
    except Usage as e:
        print(f"Usage error: {e}", file=sys.stderr)
        return 2


def move(args):
    root = top_of(pathlib.Path(args.root) if args.root else ROOT)
    start = commit_of(root, args.start)
    if not (root / PATHS_FILE).is_file():
        raise Usage(f"{root / PATHS_FILE} is missing: this is not a project made from the base")
    old = private_at(root, start)
    new = private_in((root / PATHS_FILE).read_text(encoding="utf-8"), PATHS_FILE)
    if old == new:
        print(f"The private folder is the same at {args.start} and in the working tree ({described(old)}): "
              "nothing to move. If the update is already committed, name the commit before it with --from.")
        return 0
    base_old = pathlib.Path(args.base_old) if args.base_old else None
    if base_old is not None and not base_old.is_dir():
        raise Usage(f"--base-old {base_old}: no such folder")
    files = tree(root, start)
    index = {os.fsdecode(p) for p in git(root, "ls-files", "-z", "--cached").split(b"\0") if p}
    where = places()
    moves, allow, left, kept, refusals = plan(root, old, new, files, index, where)
    content = blobs(root, [m.oid for m in moves if m.kind in ("restore", "merge")] + ([allow[1]] if allow else []))
    conflicted = []
    for m in moves:
        if m.kind != "merge":
            continue
        theirs = (root / m.new).read_bytes()
        if theirs == content[m.oid]:
            m.kind = "restore"
        elif has_markers(theirs):
            m.kind = "conflict"
            conflicted.append(m.new)
        elif base_old is None or not (base_old / m.old).is_file():
            missing = "no --base-old was given" if base_old is None else f"{base_old / m.old} does not exist"
            refusals.append(f"{m.new}: the base's new copy differs from the project's {m.old}, and {missing}; "
                            "give --base-old the base's old version rendered with the old answers")
    targets = [m.new for m in moves if m.kind in ("move", "restore", "merge")]
    refusals += [f"Git ignores {t}: the live file would leave Git; change the ignore rule first"
                 for t in ignored(root, targets)]
    if refusals:
        raise Refused("\n".join(f"  - {r}" for r in refusals))

    for m in moves:
        here, there = root / m.old, root / m.new
        if m.kind == "move":
            there.parent.mkdir(parents=True, exist_ok=True)
            os.replace(here, there)
        elif m.kind == "restore":
            write(there, m.mode, content[m.oid])
        elif m.kind == "merge":
            merged, conflicts = merge3(content[m.oid], (base_old / m.old).read_bytes(), there.read_bytes())
            write(there, m.mode, merged)
            if conflicts:
                m.kind = "conflict"
                conflicted.append(m.new)
    added = []
    if allow:
        base_list = root / where.base_allow
        have = words_of(base_list.read_text(encoding="utf-8")) if base_list.is_file() else {}
        theirs = words_of(content[allow[1]].decode("utf-8"))
        added = [line for word, line in theirs.items() if word not in have]
        if added:
            text = base_list.read_text(encoding="utf-8") if base_list.is_file() else ""
            base_list.write_text(text + ("" if not text or text.endswith("\n") else "\n") + "\n".join(added) + "\n",
                                 encoding="utf-8")
        (root / allow[0]).unlink(missing_ok=True)

    gone = [m.old for m in moves if m.kind in ("move", "restore", "merge", "conflict")] + ([allow[0]] if allow else [])
    for old_path in gone:
        folder = (root / old_path).parent
        while folder != root and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    stage(root, [p for p in gone if p in index] + [t for t in targets if t not in conflicted])

    old_places = [f"{old}/{p}" if old else p for p in (where.work, where.records)]
    stray = sorted(p.relative_to(root).as_posix() for folder in old_places if (root / folder).is_dir()
                   for p in (root / folder).rglob("*") if (p.is_file() or p.is_symlink())
                   and p.relative_to(root).as_posix() not in index)
    report(old, new, moves, added, allow, left, kept, stray, conflicted)
    return 3 if conflicted else 0


def report(old, new, moves, added, allow, left, kept, stray, conflicted):
    moved = [m for m in moves if m.kind in ("move", "restore", "merge", "conflict")]
    if moved:
        print(f"Moved {len(moved)} live files from {described(old)} to {described(new)}, staged so that "
              "`git status` shows each rename:")
    for m in moved:
        how = {"move": "", "restore": " (the project's copy, in place of the blank one)",
               "merge": " (merged with the base's new copy)", "conflict": " (merged, with conflicts)"}[m.kind]
        print(f"  {m.old} -> {m.new}{how}")
    done = [m.new for m in moves if m.kind == "done"]
    if done:
        print(f"Already in place from an earlier run: {shown(done)}")
    dropped = [m.old for m in moves if m.kind == "dropped"]
    if dropped:
        print(f"Not moved, since the update deleted them and wrote no new copy (their option is off; Git keeps "
              f"them): {shown(dropped)}")
    if allow:
        print(f"Added to the end of tools/code_allow.txt, from now on the code detector's only list, the words "
              f"of {allow[0]} that it lacked: {len(added)}.")
    if kept:
        print(f"Stays where it is, a file of the project's own that the update left in place: {shown(kept)}")
    if left:
        print(f"Stays in {old}/, files that are not live and that no tool reads: {shown(left)}. With no private "
              f"folder, a public copy publishes them unless tools/export_public.py is given --exclude {old}.")
    if stray:
        print(f"Left at an old place, files that Git does not track: {shown(stray)}")
    if conflicted:
        print(f"Conflict markers to settle by hand, then git add each file: {shown(conflicted)}")


if __name__ == "__main__":
    sys.exit(main())
