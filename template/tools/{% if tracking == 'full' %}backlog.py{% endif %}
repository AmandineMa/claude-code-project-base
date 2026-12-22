#!/usr/bin/env python3
"""The project's to-do table, records/BACKLOG.json, kept only through this script.

  backlog.py view [--owner owner|coordinator] [--status open|waiting|"in progress"] [--for F]
        print the table as Markdown; nothing is written. --for keeps the rows for one
        version, or with "later" every row that waits for a later version
  backlog.py check
        check the table's rules; exit 1 on a fault
  backlog.py add --title T --owner O --source PATH --at WHERE --for F [--waits T-001,T-002]
        a new row with the next free identifier: the number after every open row's and
        every closed row's in the history (--history), so that a closed row's number is
        never given again (on an empty table and history: T-001); status "waiting" when it
        waits, else "open"; refused when the history file is missing. A row whose owner is
        "owner" waits on the owner: the script then says to put it to them on a question card
        in the turn it is added, with its lean (the skill coordinator, section 11).
        Refused on a fault the new row brings; a fault the table had before does not refuse it
  backlog.py close ID --by EVIDENCE [--date YYYY-MM-DD]
        the row leaves the table for records/STATE_HISTORY.md, section "Closed to-do rows",
        with its date and the check, verdict or ruling that closed it (never a claim alone:
        the evidence must name a file by its path); a row another row waits on is refused
        until that row's wait is changed (backlog.py waits)
  backlog.py status ID STATUS
        set "open" or "in progress" (a waiting row changes by its waits)
  backlog.py waits ID [--on T-002,T-003]
        set what a row waits on: "waiting" while it waits on a row, "open" when it waits on none
  backlog.py edit ID [--title T] [--source PATH] [--at WHERE] [--for F]
        change a row's title, its source, its place or what it is for, at least one; refused
        when the change brings a fault the table did not have, e.g., a source that does not
        exist or a section it does not hold (backlog_core.faults). A fault already there,
        such as the row's own lost source that the change repairs, does not refuse it

What a row is for, its field "for" (--for F): the version it is for, one word, e.g., v1.2.0;
or "later:" and the event that reopens it, e.g., "later: the owner's review after the tag
v1.2.0". check reports a row without it, or with "later" and no event (backlog_core.for_fault).
In a table written before the field existed, each row gets it by edit (--for).

Options --table and --history point at other files (the tests use copies). A row's source is
checked against the top of the git repository that holds the table. --root names that folder
only for a table outside any repository (default: this project's folder). A --root that names
another folder than that top is refused; view, which reads no source, does not look at it.

The table and its history belong to the default branch alone (the skill close, section 4,
item 3). In a folder checked out on another branch, or on a detached HEAD, add, close, status,
waits and edit are refused (backlog_core.stale_copy()). The refusal gives the same command with
--table and --history in the worktree of the default branch, after the command that makes that
worktree when there is none. view and check run on any branch. A file outside any git
repository, or in one that has no default branch, is not refused. backlog_core.default_of()
says which branch is the default one.

Exit 0 when done, 1 on a refusal or a fault that check reports, 2 when the script itself fails
or git cannot answer, with the error on standard error."""
import argparse, datetime, pathlib, shlex, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from backlog_core import (  # noqa: E402  the table's code, shared with tools/switch_tracking.py
    CLOSED_HEAD, CLOSED_ROW_RE, EVIDENCE_RE, HISTORY, ID_RE, ROOT, TABLE, GitFailed,
    add_row, checkout_of, closed_ids, edit_row, faults, load, next_id, save, set_waits, stale_copy, view)
import project_paths as paths  # noqa: E402  the table's path, named in the history


WRITES = ("add", "close", "status", "waits", "edit")   # the commands that write the table or its history
WITH_HISTORY = ("add", "close")                        # those of them that read or write the history too


def main(argv=None):
    """Runs one command (run()). A fault of the script itself, or of git, goes to standard error
    with exit 2."""
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        return run(argv)
    except GitFailed as e:
        print(f"backlog.py: git cannot tell the branch of the folder that holds the table or its history: {e}",
              file=sys.stderr)
        return 2
    except Exception as e:  # a fault of the script itself, or a file it cannot read
        print(f"backlog.py: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


def command_of(argv):
    """The command and its own options: argv after the options of the script as a whole (--table,
    --history, --root), each given with its value."""
    i = 0
    while i < len(argv) and argv[i].startswith("-"):
        i += 1 if "=" in argv[i] else 2
    return argv[i:]


def elsewhere(path):
    """The path the refusal's command gives for `path`: in the worktree of the default branch when
    `path` lies in a stale copy, else `path` itself, made absolute."""
    s = stale_copy(path)
    return str(s["folder"] / s["rel"]) if s else str(pathlib.Path(path).resolve())


def refusal(args, argv):
    """The refusal of a command that writes the table or its history in a folder that holds a stale
    copy of them (backlog_core.stale_copy()), or None. It gives the same command with --table and
    --history in the worktree of the default branch, and first, when there is none, the command
    that makes it."""
    files = [args.table] + ([args.history] if args.cmd in WITH_HISTORY else [])
    found = next(((f, s) for f in files if (s := stale_copy(f))), None)
    if found is None:
        return None
    path, s = found
    on = f"the branch {s['branch']}" if s["branch"] else "a detached HEAD"
    table = elsewhere(args.table)
    command = shlex.join(["python3", "tools/backlog.py", "--table", table, "--history", elsewhere(args.history),
                          *command_of(argv)])
    lines = [f"refused: {path} is a copy on {on}, in {s['top']}; the to-do table and its history are written "
             f"only on the default branch, {s['default']} (the skill close, section 4, item 3)."]
    if s["make"]:
        lines += [f"{s['default']} has no worktree: make one, then run the command with its files:", f"  {s['make']}"]
    else:
        lines.append(f"Run the command with the files of the worktree of {s['default']}, {s['folder']}:")
    lines.append(f"  {command}")
    if not s["make"] and not pathlib.Path(table).is_file():
        lines.append(f"{table} does not exist yet: first merge into {s['default']} the branch that makes it, "
                     "e.g., wip/base-update after a switch of the tracking.")
    return "\n".join(lines)


def run(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--table", default=str(TABLE))
    ap.add_argument("--history", default=str(HISTORY))
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("view"); v.add_argument("--owner"); v.add_argument("--status")
    v.add_argument("--for", dest="for_", metavar="F")
    sub.add_parser("check")
    a = sub.add_parser("add")
    a.add_argument("--title", required=True); a.add_argument("--owner", required=True)
    a.add_argument("--source", required=True); a.add_argument("--at", required=True)
    a.add_argument("--for", dest="for_", metavar="F", required=True); a.add_argument("--waits", default="")
    c = sub.add_parser("close"); c.add_argument("id"); c.add_argument("--by", required=True)
    c.add_argument("--date", default=datetime.date.today().isoformat())
    s = sub.add_parser("status"); s.add_argument("id"); s.add_argument("status")
    w = sub.add_parser("waits"); w.add_argument("id"); w.add_argument("--on", default="")
    e = sub.add_parser("edit"); e.add_argument("id")
    e.add_argument("--title"); e.add_argument("--source"); e.add_argument("--at")
    e.add_argument("--for", dest="for_", metavar="F")
    args = ap.parse_args(argv)
    if args.cmd in WRITES and (why := refusal(args, argv)):
        print(why); return 1
    root = args.root or ROOT
    if args.cmd != "view":
        place = checkout_of(args.table)
        if place and args.root is not None and pathlib.Path(args.root).resolve() != place[0].resolve():
            print(f"refused: --root {args.root} is not the top of the repository that holds the table, "
                  f"{place[0]}, against which a row's source is checked; leave --root out"); return 1
        root = place[0] if place else root
    table = load(args.table)

    if args.cmd == "view":
        print(view(table, args.owner, args.status, args.for_))
        return 0
    if args.cmd == "check":
        f = faults(table, root)
        for rid, msg in f:
            print(f"{rid}: {msg}")
        rows = table.get("rows") if isinstance(table, dict) else None
        print(f"rows: {len(rows) if isinstance(rows, list) else 0}; faults: {len(f)}")
        return 1 if f else 0
    if args.cmd == "add":
        waits = [w for w in args.waits.split(",") if w]
        if not pathlib.Path(args.history).is_file():
            print(f"refused: the history {args.history} is missing; the closed rows' numbers cannot be read"); return 1
        r, f = add_row(table, args.title, args.owner, args.source, args.at, waits, args.history, root,
                       for_=args.for_)
        if f:
            print("refused:", "; ".join(f"{i}: {m}" for i, m in f)); return 1
        save(args.table, table)
        print(f"added {r['id']}")
        if r["owner"] == "owner":
            print(f"{r['id']} waits on the owner: put it to them on a question card in this turn, with its lean "
                  "(the skill coordinator, section 11).")
        return 0
    rows = {r["id"]: r for r in table["rows"]}
    if args.id not in rows:
        print(f"refused: {args.id} is not in the table"); return 1
    if args.cmd == "status":
        if args.status not in ("open", "in progress"):
            print("refused: set 'open' or 'in progress'; a row waits by its waits"); return 1
        if rows[args.id]["waits_on"]:
            print(f"refused: {args.id} still waits on {', '.join(rows[args.id]['waits_on'])}"); return 1
        rows[args.id]["status"] = args.status
        save(args.table, table)
        print(f"{args.id}: {args.status}")
        return 0
    if args.cmd == "waits":
        r = rows[args.id]
        f = set_waits(table, args.id, args.on.split(","), root)
        if f:
            print("refused:", "; ".join(f"{i}: {m}" for i, m in f)); return 1
        save(args.table, table)
        print(f"{args.id}: waits on {', '.join(r['waits_on']) or 'nothing'}; {r['status']}")
        return 0
    if args.cmd == "edit":
        if args.title is None and args.source is None and args.at is None and args.for_ is None:
            print("refused: give --title, --source, --at or --for"); return 1
        f = edit_row(table, args.id, args.title, args.source, args.at, root, for_=args.for_)
        if f:
            print("refused:", "; ".join(f"{i}: {m}" for i, m in f)); return 1
        save(args.table, table)
        r = rows[args.id]
        print(f"{args.id}: {r['title']}; for {r.get('for', '(none)')}; source `{r['source']}`, {r['at']}")
        return 0
    # close
    waiting = [r["id"] for r in table["rows"] if args.id in r["waits_on"]]
    if waiting:
        print(f"refused: {', '.join(waiting)} wait on {args.id}; change their waits first (backlog.py waits)"); return 1
    if not EVIDENCE_RE.search(args.by):
        print("refused: the evidence names no file (a check, verdict or ruling, by its path)"); return 1
    hist = pathlib.Path(args.history)
    if not hist.is_file():
        print(f"refused: the history {args.history} is missing"); return 1
    r = rows[args.id]
    table["rows"] = [x for x in table["rows"] if x["id"] != args.id]
    text = hist.read_text(encoding="utf-8")
    if CLOSED_HEAD not in text:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + \
            f"{CLOSED_HEAD}\n\nEach row closed and moved from `{paths.backlog()}`, with its date and what closed it.\n"
    text = text.rstrip("\n") + f"\n- {args.date}, {r['id']} ({r['owner']}): {r['title']}. Source: `{r['source']}`, {r['at']}. Closed by: {args.by}\n"
    hist.write_text(text, encoding="utf-8")
    save(args.table, table)
    print(f"closed {args.id}; {len(table['rows'])} rows left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
