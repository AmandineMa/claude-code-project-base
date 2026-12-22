#!/usr/bin/env python3
"""Carry the open work over to the other tracking mode, before `copier update` switches it.

    python3 tools/switch_tracking.py --to full|light [--root DIR]

Run it first, commit what it writes, then run the update:
    copier update --defaults -d tracking=<mode>     (the skill base-update)

The update deletes the old mode's files: TODO.md, or records/STATE.md, records/BACKLOG.json
and records/STATE_HISTORY.md. It keeps the new mode's files that already exist (copier.yml,
_skip_if_exists). So this script writes the new mode's files from the old ones:

  light -> full   each TODO.md row becomes a row of records/BACKLOG.json, written by the
                  table's own code (tools/backlog_core.py): T3 becomes T-003; O is the
                  owner, C the coordinator; a status "waiting on T2" waits on T-002; its
                  next step, done-when and branch go in its title. TODO.md's first line
                  becomes the state file's first line "Record state: <date> - ...".
                  TODO.md names no version, so no row says what it is for: the script
                  says to give each one (tools/backlog.py edit ID --for), and
                  tools/backlog.py check reports each row until then. On a branch
                  other than the default one (wip/base-update, where the skill
                  base-update runs it), it says to give them in the worktree of the
                  default branch once the branch is merged: tools/backlog.py writes
                  the table there only (backlog_core.stale_copy()).
  full -> light   each row of the to-do table becomes a TODO.md row (the reverse mapping);
                  the state file's first line becomes TODO.md's first line, and each item of
                  its "Next" list a row. What a row is for has no column in TODO.md: the
                  archive's copy of the table keeps it, and the check of the table before
                  the switch does not read it.

Whatever has no place in the new mode goes to records/TRACKING_ARCHIVE.md, a file the update
never touches, as it stood: the whole TODO.md; or the whole state file, state history and
to-do table. Each switch adds a dated section there. It prints what it carried and where.

It reads the current mode in .copier-answers.yml and never writes that file. It refuses when
the project is already in the target mode, when the old files are missing or when a target
file exists. It never touches the session records or the work folder.

It writes the tracking files in the folder it runs in, on any branch: the skill base-update
runs it on wip/base-update and commits what it writes there: the skill close, section 4, item 3,
allows tracking files on that wip/ branch alone. So, unlike tools/backlog.py, it does
not refuse a branch other than the default one.

The paths above are those of a project with no private folder. With one, every tracking
file, the archive included, lies under it (tools/project_paths.py, read at each run).

Exit 0 once the new mode's files are written. Exit 1 on a refusal above, its reason on standard
output. Exit 2 on a fault of the switch itself: a wrong command line, a file it cannot read or
write (a missing .copier-answers.yml, a to-do table that is not JSON), or an error in its code.
The error then goes to standard error."""
import argparse
import datetime
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import backlog_core as core  # noqa: E402  the table's code, shared with tools/backlog.py
import project_paths as paths  # noqa: E402  the one home of the tracking files' paths

ROOT = pathlib.Path(__file__).resolve().parents[1]


def set_layout():
    """The tracking files' paths, from tools/project_paths.py; main() reads them again at each run."""
    global TODO, STATE, TABLE, HISTORY, ARCHIVE
    TODO, STATE, TABLE, HISTORY = paths.todo(), paths.state(), paths.backlog(), paths.state_history()
    ARCHIVE = f"{paths.records()}/TRACKING_ARCHIVE.md"


set_layout()
TODO_HEAD = "| ID | Item | Owner | Status | Branch | Next step | Done when |"
EXTRA_RE = re.compile(r"^(.*?) \[next: (.*?); done when: (.*?); branch: (.*)\]$", re.S)
NONE_LINE = "- None outside the to-do table."


class Refused(Exception):
    pass


def mode(root):
    m = re.search(r"^tracking:\s*['\"]?(\w+)", (root / ".copier-answers.yml").read_text(encoding="utf-8"), re.M)
    if not m:
        raise Refused(".copier-answers.yml names no tracking")
    return m.group(1)


def project_name(root):
    m = re.search(r"^project_name:\s*(.+)$", (root / ".copier-answers.yml").read_text(encoding="utf-8"), re.M)
    return m.group(1).strip().strip("'\"") if m else root.name


def fenced(text):
    """The text in a fence longer than any run of backticks inside it, so it is kept as it stood."""
    run = max([len(r) for r in re.findall(r"`+", text)] + [2])
    fence = "`" * (run + 1)
    return f"{fence}\n{text.rstrip(chr(10))}\n{fence}\n"


def archive(root, title, parts, today):
    """Append a dated section to the archive: each part, (heading, text), kept whole."""
    path = root / ARCHIVE
    path.parent.mkdir(parents=True, exist_ok=True)   # the records folder, under the private folder when set
    text = path.read_text(encoding="utf-8") if path.is_file() else (
        "# Tracking archive\n\n"
        "What a switch of the tracking mode carried over, as it stood before the switch, so that\n"
        "nothing is dropped. The update of the base never touches this file. Nothing here is\n"
        "current: the open work is in the tracking files.\n")
    text = text.rstrip("\n") + f"\n\n## {today}: {title}\n"
    for heading, body in parts:
        text += f"\n### {heading}\n\n" + fenced(body)
    path.write_text(text, encoding="utf-8")


def cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def cell(text):
    return (text or "-").replace("|", "\\|").replace("\n", " ")


# --- light -> full ----------------------------------------------------------------------------

def todo_rows(text):
    """The rows of TODO.md's table, as dicts of its columns."""
    rows, head = [], None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            head = None if rows else head
            continue
        c = cells(line)
        if head is None:
            head = [h.lower() for h in c]
            continue
        if all(set(x) <= set("-: ") for x in c):
            continue
        rows.append(dict(zip(head, c + [""] * (len(head) - len(c)))))
    return rows


def first_line(text):
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            return line.strip()
    return ""


def owner_of(text, notes, rid):
    words = set(re.findall(r"[a-z]+", text.lower()))
    o, c = bool(words & {"o", "owner"}), bool(words & {"c", "claude", "coordinator"})
    if c and not o:
        return "coordinator"
    if not (o and not c):
        notes.append(f"{rid}: owner {text!r} kept as the owner")
    return "owner"


def to_full(root, today, out):
    if not (root / TODO).is_file():
        raise Refused(f"{TODO} is missing")
    todo = (root / TODO).read_text(encoding="utf-8")
    for f in (STATE, TABLE, HISTORY):
        if (root / f).exists():
            raise Refused(f"{f} exists already; move it aside first")
    archive(root, "light to full", [(f"{TODO} as it stood", todo)], today)
    (root / HISTORY).write_text(
        "# State history\n\n"
        f"Older lines of `{STATE}`, newest first, and the rows closed from the to-do table. "
        "Nothing here is current.\n\n## Older state lines\n\n"
        "Each older line of the state file, moved here at a close (the skill `close`, section 3, item 1).\n\n"
        f"- {today}: the tracking switched from light to full; the to-do file as it stood is in "
        f"`{ARCHIVE}`.\n\n{core.CLOSED_HEAD}\n\n"
        f"Each row closed and moved from `{TABLE}`, with its date and what closed it.\n", encoding="utf-8")
    table = {"_about": ("The project's to-do table. One row per open item: its identifier (T-NNN), a plain title, "
                       "its owner (the owner or the coordinator), its status (open, in progress, or waiting on the "
                       "rows it names), what it waits on, its source (a file of the project, and where in it), and what it is for (the version it belongs to, or 'later:' and the event that reopens it). "
                       "Change it only through tools/backlog.py, whose docstring gives its commands. A finished row "
                       f"leaves this file the same day for {HISTORY}, section 'Closed to-do rows', with its date and "
                       "the check, verdict or ruling that closed it. In a title, 'you' means the owner."),
             "statuses": ["open", "in progress", "waiting"], "owners": ["owner", "coordinator"], "rows": []}
    rows, ids, notes, waits = todo_rows(todo), {}, [], {}
    for r in rows:
        old = r.get("id", "")
        m = re.fullmatch(r"T-?0*(\d+)", old)
        new = f"T-{int(m.group(1)):03d}" if m else None
        if new in ids.values():
            new = None
        extras = [r.get(k, "") for k in ("next step", "done when", "branch")]
        title = r.get("item", "") or "(no item text)"
        if any(x and x != "-" for x in extras):
            title += " [next: {}; done when: {}; branch: {}]".format(*[x or "-" for x in extras])
        status = r.get("status", "").lower()
        owner = owner_of(r.get("owner", ""), notes, old)
        row, f = core.add_row(table, title, owner, ARCHIVE, f"row {old or '?'}", (), root / HISTORY, root, new)
        if f:
            raise Refused(f"row {old}: " + "; ".join(f"{i}: {m}" for i, m in f))
        ids[old] = row["id"]
        if "progress" in status:
            row["status"] = "in progress"
        elif status.startswith(("wait", "block")):
            waits[row["id"]] = re.findall(r"\bT-?\d+\b", r.get("status", ""))
            if not waits[row["id"]] and "owner" in status:
                row["owner"] = "owner"
                notes.append(f"{old}: '{r.get('status')}' became a row of the owner, open")
        elif status not in ("open", ""):
            notes.append(f"{old}: status {r.get('status')!r} became open")
    for rid, on in waits.items():
        mapped = [ids.get(w) or ids.get(w.replace("-", "")) for w in on]
        missing = [w for w, m in zip(on, mapped) if not m]
        if missing:
            notes.append(f"{rid}: waits on {', '.join(missing)}, not in the table; left open")
        f = core.set_waits(table, rid, [m for m in mapped if m], root)
        if f:
            raise Refused(f"{rid}: " + "; ".join(f"{i}: {m}" for i, m in f))
    core.save(root / TABLE, table)
    line = first_line(todo) or "Next, first: read the to-do table."
    (root / STATE).write_text(
        f"# State of record - {project_name(root)}\n\n"
        f"Record state: {today} - {line}\n\n"
        "What this file holds, and its size limit: the skill `close`, section 3, item 1. "
        f"Older lines move to `{HISTORY}`.\n\n"
        f"## In progress\n\n{NONE_LINE}\n\n## Next\n\n{NONE_LINE}\n\n## Waiting on the owner\n\n{NONE_LINE}\n",
        encoding="utf-8")
    out.append(f"{len(rows)} rows of {TODO} -> {TABLE}: " + ", ".join(f"{k}->{v}" for k, v in ids.items()))
    out.append(f"the first line of {TODO} -> the first line of {STATE}")
    out.append(f"{TODO} as it stood -> {ARCHIVE}; a line in {HISTORY} says so")
    out += [f"note: {n}" for n in notes]
    out.append(f"each row of {TABLE} needs what it is for, which {TODO} did not say: {where_to_edit(root)}"
               "python3 tools/backlog.py edit T-NNN --for <the version>, or --for \"later: <the event that reopens "
               "it>\"; python3 tools/backlog.py check lists the rows until then")


def where_to_edit(root):
    """Where the rows' versions are given after a switch to the full tracking: "" for this folder;
    else, when this folder holds a copy that tools/backlog.py does not write
    (backlog_core.stale_copy()), the worktree of the default branch once this branch is merged."""
    try:
        s = core.stale_copy(root / TABLE)
    except core.GitFailed as e:
        return f"in the worktree of the default branch (git could not tell this folder's branch: {e}), "
    if s is None:
        return ""
    make = f" (make it first: {s['make']})" if s["make"] else ""
    return f"once this branch is merged into {s['default']}, in its worktree, {s['folder']}{make}, "


# --- full -> light ----------------------------------------------------------------------------

def section(text, name):
    m = re.search(r"^## %s\s*\n(.*?)(?=^## |\Z)" % re.escape(name), text, re.M | re.S)
    return m.group(1) if m else ""


def to_light(root, today, out):
    for f in (STATE, TABLE):
        if not (root / f).is_file():
            raise Refused(f"{f} is missing")
    if (root / TODO).exists():
        raise Refused(f"{TODO} exists already; move it aside first")
    table = core.load(root / TABLE)
    f = core.faults(table, root, versions=False)
    if f:
        raise Refused("the to-do table has faults; fix them with tools/backlog.py first: "
                      + "; ".join(f"{i}: {m}" for i, m in f))
    state = (root / STATE).read_text(encoding="utf-8")
    hist = (root / HISTORY).read_text(encoding="utf-8") if (root / HISTORY).is_file() else ""
    parts = [(f"{STATE} as it stood", state), (f"{TABLE} as it stood", json.dumps(table, indent=1, ensure_ascii=False))]
    if hist:
        parts.append((f"{HISTORY} as it stood (older state lines, closed rows)", hist))
    archive(root, "full to light", parts, today)

    def short(rid):
        m = re.fullmatch(r"T-0*(\d+)", rid)
        return f"T{m.group(1)}" if m else rid

    lines = []
    for r in table["rows"]:
        m = EXTRA_RE.match(r["title"])
        item, nxt, done, branch = m.groups() if m else (r["title"], "-", "-", "-")
        status = r["status"] if r["status"] != "waiting" else "waiting on " + ", ".join(short(w) for w in r["waits_on"])
        who = "O" if r["owner"] == "owner" else "C"
        lines.append("| " + " | ".join(cell(x) for x in (short(r["id"]), item, who, status, branch, nxt, done)) + " |")
    n = max([int(x) for r in table["rows"] for x in re.findall(r"\d+", r["id"])] + [0])
    titles = {r["title"] for r in table["rows"]}
    nexts = []
    for item in re.findall(r"^\s*(?:\d+\.|[-*])\s+(.+)$", section(state, "Next"), re.M):
        if item.startswith("None") or item in titles:
            continue
        n += 1
        nexts.append(f"T{n}")
        lines.append("| " + " | ".join(cell(x) for x in (f"T{n}", item, "C", "open", "-", "-", "-")) + " |")
    line = first_line(state)
    line = re.sub(r"^Record state:\s*\d{4}-\d{2}-\d{2}\s*-\s*", "", line)
    line = line[line.index("Next, first:"):] if "Next, first:" in line else "Next, first: " + line
    (root / TODO).write_text(
        "# To-do\n\n" + line + "\n\n"
        "What this file holds: `records/RULES.md`, section 8.1. How each row is written, and when it is "
        "deleted: the skill `close`, section 3. Owner: `O` is the owner, `C` is Claude.\n\n"
        f"{TODO_HEAD}\n|----|------|-------|--------|--------|-----------|-----------|\n"
        + "".join(x + "\n" for x in lines), encoding="utf-8")
    out.append(f"{len(table['rows'])} rows of {TABLE} -> {TODO}")
    out.append(f"{len(nexts)} items of the state file's Next list -> {TODO} rows {', '.join(nexts) or '(none)'}")
    out.append(f"the first line of {STATE} -> the first line of {TODO}")
    kept = "the state file, the to-do table" + (" and the state history (older lines, closed rows)" if hist else "")
    out.append(f"{kept}, as they stood -> {ARCHIVE}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--to", required=True, choices=["full", "light"])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    args = ap.parse_args(argv)   # a wrong command line: argparse exits 2, its message on standard error
    root = pathlib.Path(args.root)
    out = []
    set_layout()
    try:
        now = mode(root)
        if now == args.to:
            raise Refused(f"the project is already in the {args.to} tracking")
        (to_full if args.to == "full" else to_light)(root, args.date, out)
    except Refused as e:
        print(f"refused: {e}")
        return 1
    except Exception as e:  # a fault of the switch itself: a file it cannot read or write, or its code
        print(f"switch_tracking.py: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(f"carried over, {now} -> {args.to}:")
    for line in out:
        print(f"  {line}")
    print(f"next: commit these files, then run: copier update --defaults -d tracking={args.to}")
    print("the update removes the old tracking files; their content is above. "
          f"{paths.sessions()}/ and {paths.work()}/ were not touched.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
