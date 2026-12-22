#!/usr/bin/env python3
"""doc_index.py: keeps the table of the current documents in work/README.md.

Here work/ is the work folder: work/, or <private>/work/ when the project sets a private
folder (tools/project_paths.py, the one home of the path).

Usage, from anywhere:
    python3 tools/doc_index.py [--check] [--root DIR]

Without --check it writes the table between the two marker lines of work/README.md,
    <!-- doc-index:start -->
    <!-- doc-index:end -->
and touches nothing else (nothing at all when the table is already current). With
--check it writes nothing and exits 1 when the table is stale, printing the rows that
differ. The close-out gate runs the same check as its check IX (tools/closeout.py).
Exit 0: written, or current. Exit 1: stale (--check). Exit 2: work/README.md is missing,
or its marker lines are missing, repeated or in the wrong order.

The table has one row per current document: its path, its version, one line on what it
is, and its last check. On a project with no task folder it is a header with no row.

What counts as a current document. Every file under a task folder, work/<task>/, at any
depth, except:
  - the job's records and workings: the job record JOB_*.md, the saved plan PLAN_*.json,
    and the folders briefs/, reports/, cards/ and scripts/. They are the history of the
    work, not its result; work/README.md says so.
  - files git ignores, and hidden files and folders (a name that starts with a dot) and
    __pycache__. What git ignores is scratch, not a document.
Why everything else: a task folder holds the job's records and its results, and the
results have no fixed name. A rule that names the results (e.g., only *.md) would hide a
spreadsheet or a drawing the owner needs; a rule that names the records leaves nothing
out by accident. One file is one document, since git keeps its versions (no copies with
_v2 or _final in their names: the gate's check VN). Files directly in work/ belong to no
task and are not listed.

How the version is read. From the file's text, never from its name (git keeps the
versions; a delivered file carries its own). The first of these that is found:
  1. a front-matter field "version:" (a block between "---" lines at the very top);
  2. the first heading holding "(version N", e.g., "# Rules in force (version 9, ...)";
  3. a line, among the first 40, that begins with the word "Version" followed by a number
     (markup before it is allowed): "Version 0.3, 2026-12-05.", "**Version:** 1.2",
     "% Version 2" in a LaTeX file.
With none found, or for a file that is not UTF-8 text (a PDF, a spreadsheet), the cell
says "no version". Why these three: they are the places a writer states a version on
purpose. A version is read only at the head of a file, because a "version" deeper in the
body is usually about something else (a cited standard, a tool), and only when the line
begins with the word, for the same reason.

What it is: a front-matter field "description:", else "title:", else the first Markdown
heading outside code blocks, else a LaTeX \\title{...} or an HTML <title>; with none,
"no heading". Cut to 120 characters.

Last check: the newest report of the same task, work/<task>/reports/<TYPE>_<name>, that
names the document's file name and is not older than the document; a builder's report
(BUILD_) is not a check, nor a report still under its work-in-progress name
(tools/project_paths.py, IN_PROGRESS). Otherwise "not checked since its last change". "Older" compares
the time of the last commit that changed each file, or, for a file with changes git has
not committed (or a project not in git), its modification time. This is how the index
marks what is not yet checked: a document changed after its last check shows as not
checked. It says that a check read the document, not that the check passed: the report
says that.
"""
import argparse
import difflib
import importlib.util
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the work folder and its README: work/, or under the private folder

CODE_ROOT = pathlib.Path(__file__).resolve().parents[1]
START = "<!-- doc-index:start -->"
END = "<!-- doc-index:end -->"
HEADER = ["| Document | Version | What it is | Last check |", "|---|---|---|---|"]
RECORD_FOLDERS = {"briefs", "reports", "cards", "scripts"}
RECORD_NAME = re.compile(r"JOB_.*\.md|PLAN_.*\.json")
NOT_A_CHECK = ("BUILD_",)
HEAD_LINES = 40
WIDTH = 120
NO_VERSION = "no version"
NO_HEADING = "no heading"
NOT_CHECKED = "not checked since its last change"

FRONT_KEY = re.compile(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$")
TITLE_VERSION = re.compile(r"\(\s*version\s+v?(\d+(?:[.\-]\d+)*[a-z]?)", re.I)
LINE_VERSION = re.compile(r"^[\W_]*version\b[\s:*_]*v?(\d+(?:[.\-]\d+)*[a-z]?)\b", re.I)
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"\s*(`{3,}|~{3,})")
TEX_TITLE = re.compile(r"\\title\{([^}]*)\}")
HTML_TITLE = re.compile(r"<title>(.*?)</title>", re.I | re.S)


class MarkerError(Exception):
    """The index file or its markers cannot be used: exit 2."""


def _closeout():
    """The gate's module, for its one listing of the project's files (project_files)."""
    spec = importlib.util.spec_from_file_location("closeout_for_index", pathlib.Path(__file__).resolve().parent / "closeout.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(root, *args):
    """A read-only git command at root; None when root is not in git or git fails."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")  # never refresh the index: this script writes nothing else
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=60, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def is_document(rel):
    """rel is a path relative to the project, e.g., work/<task>/summary.md."""
    below = paths.in_work(rel)
    parts = pathlib.PurePosixPath(rel).parts
    if below is None or len(below) < 2:
        return False
    inside = below[1:]
    if any(p.startswith(".") or p == "__pycache__" for p in below):
        return False
    if len(inside) > 1 and inside[0] in RECORD_FOLDERS:
        return False
    return not RECORD_NAME.fullmatch(parts[-1])


def documents(root):
    files = _closeout().project_files(root, [".git", "__pycache__"])
    return [f for f in files if is_document(f) and (root / f).is_file()]


def read_text(path):
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def front_matter(lines):
    """The simple key: value fields of a front-matter block at the very top, else {}."""
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:60]:
        if line.strip() in ("---", "..."):
            return out
        m = FRONT_KEY.match(line)
        if m:
            out[m.group(1).lower()] = m.group(2).strip().strip("\"'")
    return {}


def first_heading(lines):
    fence = None
    for line in lines:
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            continue
        if m:
            fence = m.group(1)
            continue
        h = HEADING.match(line)
        if h:
            return h.group(1)
    return None


def version(text):
    if text is None:
        return NO_VERSION
    lines = text.splitlines()
    fm = front_matter(lines)
    if fm.get("version"):
        return fm["version"]
    heading = first_heading(lines)
    m = TITLE_VERSION.search(heading or "")
    if m:
        return m.group(1)
    for line in lines[:HEAD_LINES]:
        m = LINE_VERSION.match(line.strip())
        if m:
            return m.group(1)
    return NO_VERSION


def what_it_is(text):
    if text is None:
        return NO_HEADING
    lines = text.splitlines()
    fm = front_matter(lines)
    found = fm.get("description") or fm.get("title") or first_heading(lines)
    if not found:
        m = TEX_TITLE.search(text) or HTML_TITLE.search(text)
        found = m.group(1) if m else None
    found = " ".join((found or "").split())
    if not found:
        return NO_HEADING
    return found if len(found) <= WIDTH else found[:WIDTH - 1].rstrip() + "…"


def change_times(root):
    """{path: time} for every file: its last commit's time if git holds no change to it,
    else its modification time (filled on demand by when())."""
    times = {}
    prefix = git(root, "rev-parse", "--show-prefix")  # git names paths from the repository's top
    log = git(root, "log", "--format=@%ct", "--name-only", "--", paths.work())
    if prefix is None or log is None:
        return times, None
    prefix = prefix.strip()
    stamp = None
    for line in log.splitlines():
        if line.startswith("@"):
            stamp = int(line[1:])
        elif line.startswith(prefix) and line.strip():
            times.setdefault(line[len(prefix):], stamp)
    status = git(root, "status", "--porcelain", "-z", "--untracked-files=all", "--", paths.work()) or ""
    changed = {e[3:][len(prefix):] for e in status.split("\0") if len(e) > 3 and e[3:].startswith(prefix)}
    return times, changed


def when(root, rel, times, changed):
    if changed is None or rel in changed or rel not in times:
        return (root / rel).stat().st_mtime
    return times[rel]


def last_check(root, rel, times, changed):
    path = pathlib.PurePosixPath(rel)
    task = pathlib.PurePosixPath(paths.work(), paths.in_work(rel)[0])
    reports = root / task / "reports"
    if not reports.is_dir():
        return NOT_CHECKED
    name = re.compile(r"(?<![\w\-])%s(?![\w\-])" % re.escape(path.name))
    doc_time = when(root, rel, times, changed)
    best = None
    for r in sorted(reports.iterdir()):
        if not r.is_file() or r.name.startswith(NOT_A_CHECK) or paths.final_name(r.name) is not None:
            continue
        text = read_text(r)
        if text is None or not name.search(text):
            continue
        r_rel = (task / "reports" / r.name).as_posix()
        t = when(root, r_rel, times, changed)
        if t >= doc_time and (best is None or t >= best[0]):
            best = (t, r_rel)
    return f"`{best[1]}`" if best else NOT_CHECKED


def cell(text):
    return text.replace("|", "\\|")


def table(root):
    """The table's lines, header first, one row per current document."""
    root = pathlib.Path(root)
    docs = documents(root)
    times, changed = change_times(root) if docs else ({}, None)
    rows = []
    for rel in docs:
        text = read_text(root / rel)
        rows.append(f"| `{rel}` | {cell(version(text))} | {cell(what_it_is(text))} | "
                    f"{last_check(root, rel, times, changed)} |")
    return HEADER + rows


def region(lines, index_rel):
    """(start, end): the line numbers (0-based) of the two markers."""
    starts = [i for i, x in enumerate(lines) if x.strip() == START]
    ends = [i for i, x in enumerate(lines) if x.strip() == END]
    if len(starts) != 1 or len(ends) != 1 or starts[0] > ends[0]:
        raise MarkerError(f"{index_rel}: it needs the line {START} once, then the line {END} once")
    return starts[0], ends[0]


def trimmed(lines):
    lines = list(lines)
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def problems(root, index_rel=None):
    """For the gate: ([(line, message)], number of documents). Raises nothing: a missing
    index or marker is a problem too. The index is the work folder's README by default."""
    root = pathlib.Path(root)
    index_rel = index_rel or paths.work_index()
    path = root / index_rel
    if not path.is_file():
        return [(0, "the index file is missing")], 0
    lines = path.read_text(encoding="utf-8").splitlines()
    try:
        start, end = region(lines, index_rel)
    except MarkerError as e:
        return [(0, str(e))], 0
    want = table(root)
    have = trimmed(lines[start + 1:end])
    if have == want:
        return [], len(want) - len(HEADER)
    return [(start + 1, f"the table of current documents is stale: run python3 tools/doc_index.py "
                        f"({len(want) - len(HEADER)} documents now)")], len(want) - len(HEADER)


def main(argv=None):
    sys.dont_write_bytecode = True
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when the table is stale")
    ap.add_argument("--root", default=str(CODE_ROOT), help="the project folder (default: this script's project)")
    args = ap.parse_args(argv)
    root = pathlib.Path(args.root)
    index = paths.work_index()
    path = root / index
    if not path.is_file():
        print(f"doc_index: {index} is missing", file=sys.stderr)
        return 2
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    try:
        start, end = region(lines, index)
    except MarkerError as e:
        print(f"doc_index: {e}", file=sys.stderr)
        return 2
    want = table(root)
    have = trimmed(lines[start + 1:end])
    n = len(want) - len(HEADER)
    if have == want:
        print(f"{index}: the table of current documents is current ({n} documents)")
        return 0
    if args.check:
        print(f"{index}: the table of current documents is stale; run python3 tools/doc_index.py")
        for line in difflib.unified_diff(have, want, "in the file", "now", lineterm="", n=0):
            print(line)
        return 1
    new = lines[:start + 1] + [""] + want + [""] + lines[end:]
    path.write_text("\n".join(new) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    print(f"{index}: the table of current documents written ({n} documents)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
