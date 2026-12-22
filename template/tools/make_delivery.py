#!/usr/bin/env python3
"""make_delivery.py: zips the project for an owner who has no remote to pull from.

Usage, from anywhere:
    python3 tools/make_delivery.py OUTDIR [--branch NAME] [--name NAME] [--max-mb MB] [--root DIR]

It writes two deliveries into OUTDIR, from the commits of the repository (never from
changes not yet committed, which it names on its output):
  <name>_repo.zip      the repository with its whole history, checked out on the default
                       branch. git's memory of worktree folders is dropped in the copy: those
                       folders exist only where the work was done, and on the owner's machine
                       they would stop a switch of branches until "git worktree prune".
  <name>_readable.zip  no git: one plain folder per local branch, <name>/<branch>/, each
                       holding that branch's last commit, and <name>/README.md saying what
                       each folder holds and how far each branch is from the default branch.

  OUTDIR       the folder to write into; it is created if missing. It must lie outside the
               repository, and must not already hold a delivery of the same name (remove
               the old one first): a part left over from an earlier run would mislead.
  --branch     the default branch; by default the answer default_branch in
               .copier-answers.yml, else main, else master.
  --name       the name the files and folders carry; by default project_name in
               .copier-answers.yml, else the project folder's name.
  --max-mb     the largest size of any file it writes, in MB of 1,000,000 bytes;
               default 25, the owner's limit.
  --root       the project folder; by default this script's project.

What does not fit in one file of --max-mb is split; the script never refuses for size.
  - The readable copy is split into numbered zips, <name>_readable_1.zip, _2 ..., each
    under the limit and each whole on its own: every part unzips into the same <name>/
    folder and carries the same README, which names the parts and the branch folders each
    holds. Files are placed whole, so a reader can open each part alone. Only a file too
    large for one part is cut, into <file>.part1, <file>.part2 ... placed in turn; the
    README gives, for each such file, the commands that join it.
  - The repository has no clean split by content: a part of a git repository without the
    rest is not a repository. So when <name>_repo.zip is over the limit, its bytes are cut
    into <name>_repo.zip.part1, .part2 ..., each under the limit, with
    <name>_repo_README.md beside them giving the exact join command for macOS or Linux
    (cat) and for Windows (copy /b), and the zip's SHA-256 to compare after joining.
The sizes are measured, not guessed: each file is compressed once to learn its size before
it is placed, and each file written is measured; one over the limit is a fault of this
script (exit 1), never a reason to deliver it.

It writes only into OUTDIR (its scratch folder, OUTDIR/.make_delivery_tmp, is removed at
the end), never into the repository: it reads git with GIT_OPTIONAL_LOCKS=0, so that git
does not even refresh its index.

Exit 0: written. Exit 1: a file came out over the limit (a fault of this script). On exit 1,
or on any failure once writing began, every file of this delivery that the run wrote is
removed, so OUTDIR holds none of them. Exit 2: a usage error (not a git repository, no such
branch, OUTDIR inside the repository or already holding a delivery, a limit too small to
hold a README).
"""
import argparse
import hashlib
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import zipfile
import zlib

CODE_ROOT = pathlib.Path(__file__).resolve().parents[1]
MAX_MB = 25
MB = 1000 * 1000
RESERVE = 64 * 1024        # room kept in every zip for its README and the zip's own directory
ENTRY_OVERHEAD = 128       # a zip entry's headers, beside its name and data (zip64 included)
CHUNK = 1024 * 1024
ANSWERS = ".copier-answers.yml"


class Usage(Exception):
    """Exit 2."""


class OverLimit(Exception):
    """A file came out over the limit: a fault of this script. Exit 1."""


def git(cwd, *args, binary=False, check=True):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(k, None)
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, env=env)
    if check and r.returncode != 0:
        raise Usage(f"git {' '.join(args)} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout if binary else r.stdout.decode("utf-8", errors="replace")


def answer(root, key):
    path = root / ANSWERS
    if not path.is_file():
        return None
    m = re.search(r"^%s:\s*(.+?)\s*$" % re.escape(key), path.read_text(encoding="utf-8"), re.M)
    return m.group(1).strip("\"'") if m else None


def branches(root):
    return git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()


def default_branch(root, given):
    have = branches(root)
    for b in [given] if given else [answer(root, "default_branch"), "main", "master"]:
        if b and b in have:
            return b
    raise Usage(f"no default branch found ({given or 'tried the answers file, main, master'}); "
                f"the branches are: {', '.join(have) or 'none'}; name one with --branch")


def project_name(root, given):
    name = given or answer(root, "project_name") or root.resolve().name
    return re.sub(r"[^\w.\-]+", "-", name).strip("-.") or "project"


def inside(path, folder):
    path, folder = path.resolve(), folder.resolve()
    return path == folder or folder in path.parents


def measured(path, limit):
    size = path.stat().st_size
    if size > limit:
        raise OverLimit(f"{path.name} came out at {size} bytes, over the limit of {limit}")
    return size


# --- zip entries: a whole file, a symlink, or one piece of a file too large for one part ------------

class Item:
    def __init__(self, path, arc, offset=None, length=None, measure=True):
        self.path, self.arc, self.offset, self.length = path, arc, offset, length
        data = length if length is not None else compressed_size(path) if measure else 0
        self.size = ENTRY_OVERHEAD + 2 * len(arc.encode()) + data


def compressed_size(path):
    """The size of the file's data once deflated as zipfile deflates it."""
    if path.is_symlink():
        return len(os.readlink(path).encode())
    z = zlib.compressobj(zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED, -15)
    n = 0
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            n += len(z.compress(block))
    return n + len(z.flush())


def add(zf, item):
    """One entry: a symlink kept as a link (never followed), a file's mode kept, a piece stored."""
    path = item.path
    info = zipfile.ZipInfo.from_file(path, item.arc, strict_timestamps=False)
    if stat.S_ISLNK(os.lstat(path).st_mode):
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        info.compress_type = zipfile.ZIP_STORED
        zf.writestr(info, os.readlink(path))
        return
    info.compress_type = zipfile.ZIP_DEFLATED if item.offset is None else zipfile.ZIP_STORED
    with open(path, "rb") as src, zf.open(info, "w", force_zip64=True) as dst:
        if item.offset is None:
            shutil.copyfileobj(src, dst, CHUNK)
        else:
            src.seek(item.offset)
            dst.write(src.read(item.length))


def files_under(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for d in list(dirnames):  # a symlink to a folder is an entry, never walked
            if (pathlib.Path(dirpath) / d).is_symlink():
                filenames.append(d)
                dirnames.remove(d)
        out += [pathlib.Path(dirpath) / f for f in sorted(filenames)]
    return out


def write_zip(target, items, readme_arc=None, readme=None):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        if readme_arc:
            zf.writestr(readme_arc, readme)
        for item in items:
            add(zf, item)


def join_commands(parts, whole):
    """The exact join commands for macOS or Linux, and for Windows."""
    return (f"cat {' '.join(parts)} > {whole}", f"copy /b {' + '.join(parts)} {whole}")


# --- the readable copy ----------------------------------------------------------------------------

def export_branches(root, tmp, name, names):
    """Each branch's last commit as plain files under tmp/readable/<i>/; returns
    [(branch, [(path, arcname)])]."""
    out = []
    for i, b in enumerate(names):
        dest = tmp / "readable" / str(i)
        dest.mkdir(parents=True)
        tar_path = tmp / "branch.tar"
        tar_path.write_bytes(git(root, "archive", "--format=tar", f"refs/heads/{b}", binary=True))
        with tarfile.open(tar_path) as t:
            if hasattr(tarfile, "tar_filter"):
                t.extractall(dest, filter="tar")
            else:
                t.extractall(dest)
        tar_path.unlink()
        out.append((b, [(p, f"{name}/{b}/{p.relative_to(dest).as_posix()}") for p in files_under(dest)]))
    return out


def plan_parts(groups, limit):
    """Pack the entries into parts under the limit, in order, whole files whole. A file too
    large for one part is cut into pieces of <file>.part1, .part2 ... Returns (parts, cut):
    parts as [[Item]], cut as {arcname: [piece arcnames]}."""
    room = limit - RESERVE
    items, cut = [], {}
    for _, files in groups:
        for p, arc in files:
            item = Item(p, arc)
            if item.size <= room:
                items.append(item)
                continue
            total = p.stat().st_size
            step = room - ENTRY_OVERHEAD - 2 * len(f"{arc}.part{total}".encode())
            pieces = [Item(p, f"{arc}.part{k}", off, min(step, total - off))
                      for k, off in enumerate(range(0, total, step), 1)]
            cut[arc] = [x.arc for x in pieces]
            items += pieces
    parts, used = [[]], 0
    for item in items:
        if used + item.size > room and parts[-1]:
            parts.append([])
            used = 0
        parts[-1].append(item)
        used += item.size
    return parts, cut


def branch_notes(root, names, default):
    notes = []
    for b in names:
        last = git(root, "log", "-1", "--format=%h, %cs: %s", f"refs/heads/{b}").strip()
        if b == default:
            where = "the default branch: the finished work"
        else:
            ahead = git(root, "rev-list", "--count", f"refs/heads/{default}..refs/heads/{b}").strip()
            behind = git(root, "rev-list", "--count", f"refs/heads/{b}..refs/heads/{default}").strip()
            where = f"{ahead} commits not in {default}" if ahead != "0" else f"all its commits are in {default}"
            where += f"; {behind} commits of {default} are not in it"
        notes.append((b, last, where))
    return notes


def readable_readme(name, notes, part_folders, cut):
    lines = [f"# {name}: a readable copy", "",
             "No git here: one folder per branch of the repository, each holding that branch's last commit.",
             f"The repository with its history is the other delivery, `{name}_repo.zip` "
             f"(or its parts, `{name}_repo.zip.part1` and on, joined as `{name}_repo_README.md` says).", "",
             "| Folder | Last commit | Where it stands |", "|---|---|---|"]
    lines += [f"| `{b}/` | {last.replace('|', '/')} | {where} |" for b, last, where in notes]
    if len(part_folders) > 1:
        lines += ["", f"This copy comes in {len(part_folders)} zips. Unzip them all into the same folder. "
                  "Each holds whole files, except the files cut below.", ""]
        lines += [f"- `{name}_readable_{i}.zip`: {', '.join(f'`{f}`' for f in fs)}"
                  for i, fs in enumerate(part_folders, 1)]
    if cut:
        lines += ["", "Files too large for one zip were cut into parts. To join one, from inside the folder "
                  f"`{name}/`, run the first command on macOS or Linux, the second on Windows, then delete the parts:", ""]
        for arc, pieces in cut.items():
            whole = arc.split("/", 1)[1]
            rels = [p.split("/", 1)[1] for p in pieces]
            unix = join_commands(rels, whole)[0]
            win = join_commands([r.replace("/", "\\") for r in rels], whole.replace("/", "\\"))[1]
            lines += [f"- `{whole}`:", f"  - `{unix}`", f"  - `{win}`"]
    return "\n".join(lines) + "\n"


def write_readable(root, tmp, out, name, names, default, limit):
    groups = export_branches(root, tmp, name, names)
    parts, cut = plan_parts(groups, limit)
    prefixes = [(b, f"{name}/{b}/") for b, _ in groups]
    part_folders = [[f"{b}/" for b, pre in prefixes if any(i.arc.startswith(pre) for i in part)] for part in parts]
    readme = readable_readme(name, branch_notes(root, names, default), part_folders, cut)
    written = []
    for i, part in enumerate(parts, 1):
        target = out / (f"{name}_readable.zip" if len(parts) == 1 else f"{name}_readable_{i}.zip")
        write_zip(target, part, f"{name}/README.md", readme)
        written.append((target, measured(target, limit)))
    return written


# --- the repository --------------------------------------------------------------------------------

def repo_copy(root, tmp, name, branch):
    """A copy of the repository at tmp/repo/<name>, its worktree entries dropped, checked out on branch."""
    common = pathlib.Path(git(root, "rev-parse", "--git-common-dir").strip())
    if not common.is_absolute():
        common = (root / common).resolve()
    dest = tmp / "repo" / name
    dest.mkdir(parents=True)

    def skip(folder, names):
        return [n for n in names if n.endswith(".lock") or (pathlib.Path(folder) == common and n == "worktrees")]

    shutil.copytree(common, dest / ".git", symlinks=True, ignore=skip)
    git(dest, "config", "core.bare", "false")
    git(dest, "config", "--unset", "core.worktree", check=False)
    alternates = dest / ".git" / "objects" / "info" / "alternates"
    if alternates.exists():  # objects borrowed from another folder: take them in, then drop the link
        git(dest, "repack", "-a", "-d", "-q")
        alternates.unlink()
    git(dest, "worktree", "prune")
    git(dest, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
    git(dest, "reset", "-q", "--hard")
    return dest


def repo_readme(name, parts, size, digest):
    whole = f"{name}_repo.zip"
    unix, win = join_commands(parts, whole)
    return "\n".join([
        f"# {name}: the repository, in {len(parts)} parts", "",
        f"The repository with its whole history, `{whole}`, is larger than one file may be, so its bytes "
        f"were cut into {len(parts)} parts: " + ", ".join(f"`{p}`" for p in parts) + ".", "",
        "1. Put every part in one folder, and open a terminal there.",
        "2. Join the parts into the zip:",
        f"   - macOS or Linux: `{unix}`",
        f"   - Windows (Command Prompt): `{win}`",
        f"3. Check it: `{whole}` is {size} bytes, and its SHA-256 is `{digest}` "
        f"(`shasum -a 256 {whole}`, or `certutil -hashfile {whole} SHA256` on Windows).",
        f"4. Unzip `{whole}`: the folder `{name}/` is the repository, on its default branch.", ""])


def write_repo(dest, tmp, out, name, limit):
    built = tmp / f"{name}_repo.zip"
    write_zip(built, [Item(p, f"{name}/{p.relative_to(dest).as_posix()}", measure=False) for p in files_under(dest)])
    size = built.stat().st_size
    if size <= limit:
        target = out / built.name
        shutil.move(built, target)
        return [(target, measured(target, limit))]
    parts = [f"{built.name}.part{k}" for k in range(1, -(-size // limit) + 1)]
    written = []
    with open(built, "rb") as f:
        for p in parts:
            target = out / p
            target.write_bytes(f.read(limit))
            written.append((target, measured(target, limit)))
    digest = hashlib.sha256(built.read_bytes()).hexdigest()
    readme = out / f"{name}_repo_README.md"
    readme.write_text(repo_readme(name, parts, size, digest), encoding="utf-8")
    written.append((readme, measured(readme, limit)))
    return written


# --- main -------------------------------------------------------------------------------------------

DELIVERY = r"%s_(?:repo\.zip(?:\.part\d+)?|repo_README\.md|readable(?:_\d+)?\.zip)"


def deliver(root, out, branch=None, name=None, max_mb=MAX_MB):
    root = pathlib.Path(root).resolve()
    out = pathlib.Path(out)
    limit = int(max_mb * MB)
    if limit <= 2 * RESERVE:
        raise Usage(f"--max-mb {max_mb} is too small: a zip needs more than {2 * RESERVE} bytes")
    if git(root, "rev-parse", "--is-inside-work-tree", check=False).strip() != "true":
        raise Usage(f"{root} is not a git repository")
    top = pathlib.Path(git(root, "rev-parse", "--show-toplevel").strip())
    common = pathlib.Path(git(root, "rev-parse", "--git-common-dir").strip())
    common = common if common.is_absolute() else (root / common).resolve()
    if any(inside(out, f) for f in (root, top, common)):
        raise Usage(f"OUTDIR {out} lies inside the repository; choose a folder outside it")
    branch = default_branch(root, branch)
    name = project_name(root, name)
    if out.is_dir():
        old = sorted(p.name for p in out.iterdir() if re.fullmatch(DELIVERY % re.escape(name), p.name))
        if old:
            raise Usage(f"OUTDIR already holds a delivery of {name}: {', '.join(old)}; remove it, or choose another folder")
    names = [branch] + [b for b in branches(root) if b != branch]
    pending = git(root, "status", "--porcelain").strip()
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / ".make_delivery_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    written = []
    try:
        written += write_repo(repo_copy(root, tmp, name, branch), tmp, out, name, limit)
        written += write_readable(root, tmp, out, name, names, branch, limit)
    except Exception:
        for p in out.iterdir():  # OUTDIR held no delivery of this name before the run (checked above)
            if re.fullmatch(DELIVERY % re.escape(name), p.name):
                p.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return branch, names, written, pending


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("outdir", help="the folder to write into, outside the repository")
    ap.add_argument("--branch", help="the default branch (default: the answers file, else main, else master)")
    ap.add_argument("--name", help="the delivery's name (default: project_name, else the folder's name)")
    ap.add_argument("--max-mb", type=float, default=MAX_MB,
                    help=f"the largest file written, in MB of 1,000,000 bytes (default {MAX_MB})")
    ap.add_argument("--root", default=str(CODE_ROOT), help="the project folder (default: this script's project)")
    args = ap.parse_args(argv)
    try:
        branch, names, written, pending = deliver(args.root, args.outdir, args.branch, args.name, args.max_mb)
    except Usage as e:
        print(f"make_delivery: {e}", file=sys.stderr)
        return 2
    except OverLimit as e:
        print(f"make_delivery: {e}; nothing was delivered", file=sys.stderr)
        return 1
    for p, size in written:
        print(f"{p}  {size} bytes")
    print(f"Delivered from {branch}; branches: {', '.join(names)}.")
    if pending:
        print("Not delivered: changes not yet committed (git status shows them).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
