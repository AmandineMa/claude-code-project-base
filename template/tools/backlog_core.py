#!/usr/bin/env python3
"""The rules and the row operations of the to-do table, records/BACKLOG.json, shared by
tools/backlog.py (its command line), tools/switch_tracking.py and the close-out gate.
It ships in both trackings, so that a switch from the light tracking can write the
table with this code before tools/backlog.py exists. It has no command line.

It also says where the table and its history are written: on the default branch only (the
skill close, section 4, item 3). stale_copy() finds a copy of them on another branch and names
the default branch's worktree, with the git helpers of tools/start.py (git(), answers(),
worktree_of()). tools/backlog.py refuses to write such a copy; tools/switch_tracking.py names
that worktree in its advice.

The to-do items for the documentation. A build report has a section headed DOC_HEADING (the
skill build, section 1, item 6, which says what each entry gives). doc_entries() reads its entries, and add_doc_items(),
which tools/file_report.py runs when it files a build report, makes one to-do item of each,
its title DOC_MARK and the entry's first line: under full tracking a row of the table, added
as add_row() adds one, for the coordinator and for DOC_FOR; under light tracking a row of the
to-do file, tools/project_paths.py's todo(). Both are written on the default branch, as above:
in its worktree when the project is checked out on another branch, and nowhere when it has
none, the reason then given. An item whose title the table, its history or the to-do file
already holds is not added again, so that a report filed twice adds each item once."""
import json, pathlib, re, shlex, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the one home of the table's and the history's paths

ROOT = pathlib.Path(__file__).resolve().parents[1]
TABLE = ROOT / paths.backlog()
HISTORY = ROOT / paths.state_history()
ID_RE = re.compile(r"^T-\d{3,}$")
CLOSED_HEAD = "## Closed to-do rows"
CLOSED_ROW_RE = re.compile(r"^- [^,\n]+, (T-\d{3,}) \(", re.M)   # a closed row's line, as close writes it
EVIDENCE_RE = re.compile(r"[A-Za-z0-9_\-]+/[A-Za-z0-9_./\-]+\.[A-Za-z0-9]+")
# What a row is for, its field "for": the version, one word (e.g., v1.2.0), or "later:" and the
# event that reopens the row (for_fault()).
LATER_RE = re.compile(r"^\s*later\b", re.I)
LATER_EVENT_RE = re.compile(r"^\s*later\s*:\s*\S", re.I)
FOR_FORM = "the version it is for, one word (e.g., v1.2.0), or later: <the event that reopens it>"
# A place that names a section or an entry: section 'NAME' or entry "NAME", the name
# ending at its closing quote before a comma, a parenthesis or the end. A name may hold
# an apostrophe: section 'The owner's words', on the starter.
PLACE_RE = re.compile(r"""^\s*(section|entry)\s+(['"])(.+?)\2(?=\s*(?:,|\(|$))""", re.I)
HEADING_RE = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)[ \t#]*$")
FENCE_RE = re.compile(r"^ {0,3}(```|~~~)")


def load(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def save(path, table):
    pathlib.Path(path).write_text(json.dumps(table, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def plain(text):
    """A name made comparable: letter case, runs of spaces and curly apostrophes aside."""
    return " ".join(text.replace("\u2019", "'").split()).casefold()


def headings(path):
    """The text of each heading of a Markdown file: a line of 1 to 6 '#', outside fenced code."""
    out, fence = [], None
    for line in pathlib.Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        m = FENCE_RE.match(line)
        if m:
            fence = None if fence == m.group(1) else (fence or m.group(1))
            continue
        h = None if fence else HEADING_RE.match(line)
        if h:
            out.append(plain(h.group(1)))
    return out


def place_fault(src, at, root=ROOT):
    """The fault of a place that names a section or an entry no heading of the source holds, or None."""
    m = PLACE_RE.match(at) if isinstance(at, str) else None
    path = pathlib.Path(root) / src
    if not m or path.suffix.lower() != ".md" or not path.is_file():
        return None
    kind, name = m.group(1).lower(), m.group(3)
    if any(plain(name) in h for h in headings(path)):
        return None
    return f"the {kind} {name!r} is not a heading of {src}: point the row at the place again (backlog.py edit)"


def is_later(value):
    """True when a row's "for" says that the row waits for a later version."""
    return isinstance(value, str) and bool(LATER_RE.match(value))


def for_fault(row):
    """The fault of a row's "for", or None. The field names the version the row is for, one
    word with no space, e.g., v1.2.0. Or it holds "later:" and the event that reopens the row,
    e.g., "later: the owner's review after the tag v1.2.0". "later" with no event is a fault."""
    if "for" not in row:
        return f"field for missing: give {FOR_FORM} (backlog.py edit ID --for ...)"
    value = row["for"]
    if not isinstance(value, str) or not value.strip():
        return f"field for is empty: give {FOR_FORM}"
    if is_later(value):
        return None if LATER_EVENT_RE.match(value) else \
            f"for {value!r} names no event that reopens the row: write later: <the event>"
    if len(value.split()) != 1:
        return f"for {value!r} is neither one version's name nor later: <the event that reopens it>"
    return None


def faults(table, root=ROOT, versions=True):
    """Every fault of the table, as (row id or '-', message).

    A row's source is a file that exists. When its place ("at") begins with section 'NAME'
    or entry 'NAME' (single or double quotes) and the source is a Markdown file (.md), the
    name is within one of the file's headings (a line of 1 to 6 '#', outside fenced code),
    letter case, runs of spaces and curly apostrophes aside. Within, so that an entry's date
    and a note such as "(draft)" in its heading do not matter. Its limits: the rest of the
    place (an item's number, "round 4 verifier, major") is not resolved; nor is a place
    written another way (section 3, row 4), nor one in a file that is not Markdown; and a
    short name passes when it lies within another heading than the one meant.

    A row says what it is for (its field "for", for_fault()): the version, or "later:" and the
    event that reopens it. With versions=False the field is not read, as for a table carried
    over to the light tracking, whose to-do file has no such column."""
    out = []
    if not isinstance(table, dict):
        return [("-", "the table is not a JSON object")]
    statuses = table.get("statuses") or []
    owners = table.get("owners") or []
    rows = table.get("rows")
    if not isinstance(rows, list):
        return [("-", "no list of rows")]
    seen = {}
    for r in rows:
        rid = r.get("id", "")
        if not ID_RE.match(str(rid)):
            out.append((str(rid) or "-", "identifier not of the form T-NNN"))
        if rid in seen:
            out.append((rid, "identifier repeated"))
        seen[rid] = r
    ids = set(seen)
    for r in rows:
        rid = r.get("id", "-")
        for key in ("title", "owner", "status", "waits_on", "source", "at"):
            if key not in r:
                out.append((rid, f"field {key} missing"))
        if r.get("status") not in statuses:
            out.append((rid, f"unknown status {r.get('status')!r}"))
        if r.get("owner") not in owners:
            out.append((rid, f"unknown owner {r.get('owner')!r}"))
        waits = r.get("waits_on") or []
        for w in waits:
            if w == rid:
                out.append((rid, "waits on itself"))
            elif w not in ids:
                out.append((rid, f"waits on {w}, which is not in the table"))
        if (r.get("status") == "waiting") != bool(waits):
            out.append((rid, "status 'waiting' and a non-empty waits_on go together"))
        src = r.get("source", "")
        if not src or not (pathlib.Path(root) / src).exists():
            out.append((rid, f"source file does not exist: {src!r}"))
        elif (place := place_fault(src, r.get("at"), root)):
            out.append((rid, place))
        if versions and (wrong := for_fault(r)):
            out.append((rid, wrong))
    return out


def same_for(value, wanted):
    """True when a row's "for" is the one wanted; "later" alone takes every row for a later version."""
    if wanted.strip().casefold() == "later":
        return is_later(value)
    return isinstance(value, str) and value.strip() == wanted.strip()


def view(table, owner=None, status=None, for_=None):
    lines = ["| Row | Title | Owner | Status | For | Waits on | Source |", "|---|---|---|---|---|---|---|"]
    for r in table["rows"]:
        if owner and r["owner"] != owner:
            continue
        if status and r["status"] != status:
            continue
        if for_ and not same_for(r.get("for"), for_):
            continue
        lines.append(f"| {r['id']} | {r['title']} | {r['owner']} | {r['status']} | {r.get('for') or '—'} | "
                     f"{', '.join(r['waits_on']) or '—'} | `{r['source']}`, {r['at']} |")
    return "\n".join(lines)


def closed_ids(history):
    """The identifiers of the rows closed in the history file: the lines of the form close
    writes, read after the heading CLOSED_HEAD, to the file's end, where close appends them."""
    text = pathlib.Path(history).read_text(encoding="utf-8")
    if CLOSED_HEAD not in text:
        return []
    return CLOSED_ROW_RE.findall(text.split(CLOSED_HEAD, 1)[1])


def next_id(table, history=None):
    """The number after every open row's and, when the history file is given, every closed row's."""
    ids = [r["id"] for r in table["rows"]] + (closed_ids(history) if history else [])
    n = max([int(i[2:]) for i in ids if ID_RE.match(i)] + [0])
    return f"T-{n + 1:03d}"


def add_row(table, title, owner, source, at, waits=(), history=None, root=ROOT, rid=None, for_=None):
    """Append a new row and return (row, faults). The identifier is `rid` when given, else the
    next free one (next_id). Status "waiting" when it waits, else "open". What it is for is
    `for_`. Without one the row gets no field "for", which the check then reports: so does
    tools/switch_tracking.py with the rows of a to-do file that names no version. The faults
    are those the new row brings; a fault the table had before does not refuse it. On such a
    fault the row is taken out again, so the table is left as it was."""
    waits = [w for w in waits if w]
    r = {"id": rid or next_id(table, history), "title": title, "owner": owner,
         "status": "waiting" if waits else "open", "waits_on": waits, "source": source, "at": at}
    if for_ is not None:
        r["for"] = for_
    before = set(faults(table, root))
    table["rows"].append(r)
    unset = (r["id"], for_fault(r)) if for_ is None else None
    f = [x for x in faults(table, root) if x not in before and x != unset]
    if f:
        table["rows"].remove(r)
    return r, f


def set_waits(table, rid, waits, root=ROOT):
    """Set what row `rid` waits on and return the faults the change brings: "waiting" while it
    waits on a row, "open" when it waits on none. A fault the table had before does not refuse
    it. On a fault the row is put back as it was."""
    r = next(x for x in table["rows"] if x["id"] == rid)
    before = dict(r, waits_on=list(r["waits_on"]))
    had = set(faults(table, root))
    r["waits_on"] = [x for x in waits if x]
    if r["waits_on"]:
        r["status"] = "waiting"
    elif r["status"] == "waiting":
        r["status"] = "open"
    f = [x for x in faults(table, root) if x not in had]
    if f:
        r.clear(); r.update(before)
    return f


def edit_row(table, rid, title=None, source=None, at=None, root=ROOT, for_=None):
    """Change row `rid`'s title, source, place ("at") or what it is for ("for"), each when given,
    and return the faults the change brings: those of the table after it that it did not have
    before. On such a fault, or an empty value, the row is put back as it was. A fault the
    table had before (e.g., this row's own lost source, which the change repairs) does not
    refuse it."""
    r = next(x for x in table["rows"] if x["id"] == rid)
    given = {k: v for k, v in (("title", title), ("source", source), ("at", at), ("for", for_))
             if v is not None}
    empty = [(rid, f"the {k} given is empty") for k, v in given.items() if not v.strip()]
    if empty:
        return empty
    old, before = dict(r), set(faults(table, root))
    r.update(given)
    f = [x for x in faults(table, root) if x not in before]
    if f:
        r.clear(); r.update(old)
    return f


# --- where the table is written: on the default branch only -----------------------------------

class GitFailed(Exception):
    """git could not run, or failed in the repository it found: the branch of a folder is unknown."""


def checkout_of(path):
    """(top, branch) of the git checkout that holds the folder of `path`: the checkout's top folder,
    and the branch checked out there (None on a detached HEAD). None when that folder lies in no
    git repository. GitFailed when git cannot answer."""
    import start  # tools/start.py: git() runs one git command
    folder = pathlib.Path(path).resolve().parent
    while not folder.is_dir() and folder != folder.parent:   # a folder not made yet
        folder = folder.parent
    code, out = start.git(folder, "rev-parse", "--show-toplevel")
    if code != 0:
        if code is not None and "not a git repository" in out:
            return None
        raise GitFailed(f"git rev-parse --show-toplevel in {folder}: {out or 'no output'}")
    top = pathlib.Path(out.splitlines()[0])
    code, out = start.git(top, "symbolic-ref", "--quiet", "--short", "HEAD")
    if code not in (0, 1):
        raise GitFailed(f"git symbolic-ref HEAD in {top}: {out or 'no output'}")
    return top, (out.splitlines()[0] if code == 0 and out else None)


def default_of(top):
    """(the default branch, the folder of its worktree or None) of the repository checked out at
    `top`. The default branch is the answer default_branch in top's .copier-answers.yml, else
    main, as tools/start.py and the close-out gate read it."""
    import start  # tools/start.py: answers() and worktree_of()
    default = start.answers(top).get("default_branch") or "main"
    return default, start.worktree_of(top, default)


def stale_copy(path):
    """Where the to-do table or the history at `path` is written instead, when its folder holds a
    stale copy of it; else None. Both files are written on the default branch only (the skill
    close, section 4, item 3), so a checkout on another branch, or on a detached HEAD, holds a
    stale copy. None when the folder lies in no git repository, is on the default branch, or
    belongs to a repository that has no default branch, local or on origin: its copy is then the
    only one. Else a dict: "top" and "branch" of the checkout, "default", the default branch,
    "folder", the folder of its worktree, "make", the command that makes that worktree when
    there is none (folder is then where it makes it), else None, and "rel", the path of `path`
    below top. GitFailed when git cannot answer."""
    import start  # tools/start.py: git()
    place = checkout_of(path)
    if place is None:
        return None
    top, branch = place
    default, folder = default_of(top)
    if branch == default:
        return None
    make = None
    if folder is None:
        found = [start.git(top, "rev-parse", "--verify", "--quiet", ref)[0]
                 for ref in (f"refs/heads/{default}", f"refs/remotes/origin/{default}")]
        if None in found:
            raise GitFailed(f"git rev-parse --verify in {top} could not run")
        if 0 not in found:
            return None
        folder = top.parent / f"{top.name}-{default}"
        make = shlex.join(["git", "-C", str(top), "worktree", "add", str(folder), default])
    rel = pathlib.Path(path).resolve().relative_to(top.resolve())
    return {"top": top, "branch": branch, "default": default, "folder": folder, "make": make, "rel": rel}


# --- the to-do items for the documentation ----------------------------------------------------------

DOC_HEADING = "Documentation to update"      # a build report's section (the skill build, section 3)
DOC_MARK = "Documentation:"                    # the start of the title of each to-do item it gives
DOC_FOR = "later: the next documentation round"
TITLE_CHARS = 240                              # an entry's first line is cut to this length in a title
TODO_HEAD = "| ID | Item | Owner | Status | Branch | Next step | Done when |"
TODO_ROW_RE = re.compile(r"^\|\s*T(\d+)\s*\|\s*(.*?)\s*(?<!\\)\|")
ENTRY_RE = re.compile(r"^[-*][ \t]+(.*\S)")
QUOTED_RE = re.compile(r"`([^`]+)`")
PATH_RE = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)*[\w.-]+\.[A-Za-z]{1,6})(?::(\d+))?")


def doc_entries(text):
    """The entries of the report's section DOC_HEADING (its heading may carry a number, e.g., "## 7. Documentation to
    update"): the first line of each list item at the section's left margin, to the next heading of its level or
    higher. None when the report has no such section; [] when the section lists nothing."""
    found, level, fence = None, 0, None
    for line in text.splitlines():
        m = FENCE_RE.match(line)
        if m:
            fence = None if fence == m.group(1) else (fence or m.group(1))
            continue
        if fence:
            continue
        h = HEADING_RE.match(line)
        if h:
            depth = len(line.lstrip()) - len(line.lstrip().lstrip("#"))
            if found is not None and depth <= level:
                break
            if found is None and plain(re.sub(r"^\d+[.)]?\s+", "", h.group(1))) == plain(DOC_HEADING):
                found, level = [], depth
            continue
        e = ENTRY_RE.match(line)
        if found is not None and e:
            found.append(" ".join(e.group(1).split()))
    return found


def doc_place(entry, root):
    """(the first file the entry names that exists under `root`, the line it gives or None); (None, None) when it
    names none. A path in code marks is read first, e.g., `template/PIPELINE.md.jinja:438`."""
    spans = QUOTED_RE.findall(entry) + [entry]
    for span in spans:
        whole = re.fullmatch(r"(.+?)(?::(\d+)(?:-\d+)?)?", span.strip())
        tries = [(whole.group(1), whole.group(2))] if span is not entry else []
        tries += [(m.group(1), m.group(2)) for m in PATH_RE.finditer(span)]
        for path, line in tries:
            if path and (pathlib.Path(root) / path).is_file():
                return path, (int(line) if line else None)
    return None, None


def doc_title(entry):
    text = entry if len(entry) <= TITLE_CHARS else entry[:TITLE_CHARS].rsplit(" ", 1)[0] + " ..."
    return f"{DOC_MARK} {text}"


def doc_target(path, root=ROOT):
    """(the file to write, the top of its repository, against which a row's source is checked, the reason it cannot
    be written or None) for the table or the to-do file at `path`: off the default branch, its worktree's copy.
    GitFailed when git cannot answer."""
    s = stale_copy(path)
    if s is None:
        place = checkout_of(path)
        return pathlib.Path(path), (place[0] if place else pathlib.Path(root)), None
    if s["make"]:
        return None, None, (f"the to-do items are written on {s['default']} only, which has no worktree: make it "
                            f"({s['make']}), then file the report again with --written")
    return pathlib.Path(s["folder"]) / s["rel"], pathlib.Path(s["folder"]), None


def add_doc_items(entries, report, full, root=ROOT):
    """Adds one to-do item for each entry of a build report's documentation section (doc_entries()); `report` is the
    report's path from the project's root. Returns (lines to print, the entries not added, each with its reason)."""
    if not entries:
        return [], []
    local = pathlib.Path(root) / (paths.backlog() if full else paths.todo())
    target, top, why = doc_target(local, root)
    if target is None:
        return [], [(entry, why) for entry in entries]
    if not target.is_file():
        return [], [(entry, f"{target} does not exist") for entry in entries]
    done, failed, history, closed = [], [], None, ""
    if full:
        history = top / paths.state_history()
        table = load(target)
        titles = {plain(r.get("title", "")) for r in table.get("rows", []) if isinstance(r, dict)}
        closed = plain(history.read_text(encoding="utf-8")) if history.is_file() else ""
    else:
        text = target.read_text(encoding="utf-8")
        titles = {plain(m.group(2).replace("\\|", "|")) for m in map(TODO_ROW_RE.match, text.splitlines()) if m}
    for i, entry in enumerate(entries, 1):
        title = doc_title(entry)
        if plain(title) in titles or (closed and f": {plain(title)}. source:" in closed):
            done.append(f"already there: {title}")
            continue
        source, line = doc_place(entry, top)
        at = f"{f'line {line}; ' if line else ''}from {report}, entry {i} of its section {DOC_HEADING!r}"
        if full:
            if source is None:
                source = report if (top / report).is_file() else None
            if source is None:
                failed.append((entry, f"it names no file that {top} holds, and the report is not there yet"))
                continue
            row, f = add_row(table, title, "coordinator", source, at, (), history if history.is_file() else None,
                             top, for_=DOC_FOR)
            if f:
                failed.append((entry, "; ".join(m for _, m in f)))
                continue
            done.append(f"added {row['id']}: {title}")
        else:
            numbers = [int(m.group(1)) for m in map(TODO_ROW_RE.match, text.splitlines()) if m]
            rid = f"T{max(numbers + [0]) + 1}"
            row = "| " + " | ".join(c.replace("|", "\\|") for c in (
                rid, title, "C", "open", "-", f"the next documentation round: {source or 'the document it names'}",
                f"the document says it ({at})")) + " |"
            text = insert_todo_row(text, row)
            done.append(f"added {rid}: {title}")
        titles.add(plain(title))
    if any(x.startswith("added") for x in done):
        if full:
            save(target, table)
        else:
            target.write_text(text, encoding="utf-8")
    where = f" in {target}" if target.resolve() != local.resolve() else ""
    return [f"{x}{where}" if x.startswith("added") else x for x in done], failed


def insert_todo_row(text, row):
    """The to-do file with `row` after the last row of its table; the table's head first when it has none."""
    lines = text.rstrip("\n").split("\n")
    rows = [i for i, x in enumerate(lines) if x.lstrip().startswith("|")]
    if not rows:
        lines += ["", TODO_HEAD, "|" + "|".join("-" * (len(c) + 2) for c in TODO_HEAD.strip("|").split("|")) + "|"]
        rows = [len(lines) - 1]
    lines.insert(rows[-1] + 1, row)
    return "\n".join(lines) + "\n"
