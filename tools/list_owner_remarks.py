#!/usr/bin/env python3
"""list_owner_remarks.py: the owner's recorded words from every job record, in one list.

A brief for a document the owner, or another reader outside the pipeline, will read gives
this list to its writer and its checker, so that what the owner objected to once is not
repeated elsewhere. The script selects nothing and rewords nothing: it copies each item
whole, with its file and its lines.

Usage, from the project's root:
  python3 tools/list_owner_remarks.py OUT [--preferences] [--whole PATH ...] [--records GLOB]

  OUT            the list to write, a Markdown file (.md). Never inside a folder .claude/.
                 An existing OUT is replaced only when this script wrote it (its first line
                 is this script's opening line, or the opening line of its earlier form);
                 any other file is refused.
  --records GLOB the job records to read; default work/*/JOB_*.md under the project's root
                 (the work folder of tools/project_paths.py: work/, or under the private folder).
                 May be given more than once. Quote the pattern so the shell keeps it.
  --preferences  adds the section "## The owner's standing preferences" of the project's
                 CLAUDE.md.
  --whole PATH   adds a file whole, e.g., records/PRINCIPLES.md. Takes one or more paths;
                 may be given more than once.

What it takes from each job record:
  - the section under the heading "## The owner's words", whole, up to the next heading
    of level 1 or 2 ("# " or "## "); its blank first and last lines are left out;
  - each block quote elsewhere in the record: a run of lines whose first character, after
    spaces, is ">". A line that continues a quote without its ">" is not taken. Such a
    quote may quote another source (a document, a web page, an agent's report), not the
    owner: its item's heading says so.
Lines inside a fenced code block (``` or ~~~) are neither a heading nor a quote.

Order: the records by task folder, in each folder JOB_<task>.md, then JOB_<task>_2.md,
JOB_<task>_3.md and so on, then any other JOB_ file by name; in each record, its items
by line. Then the preferences section, then each --whole file in the order given.

The list opens with one line: only words inside quotation marks or block quotes can be
the owner's; a block quote from outside a record's section "The owner's words" may quote
another source; the text around them is the coordinator's. Each item has a heading with
its file and lines, and its text between code fences, as in its file.

Output: a line for each record without the section "## The owner's words" (a record
that should have one), then the count of items and of tokens (characters divided by 4),
so the coordinator sees what the list costs each agent that reads it.

Exit 0: the list is written. Exit 2: a usage error, or an input that cannot be read
(a --whole file, CLAUDE.md or its preferences section missing); nothing is written.
Standard library only.
"""
import argparse
import glob
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the work folder: work/, or under the private folder

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIRST_LINE = ("Only words inside quotation marks or block quotes can be the owner's; a block quote from outside "
              "a record's section \"The owner's words\" may quote another source; the text around them is the "
              "coordinator's.")
# The opening lines of the script's earlier forms: a list they wrote may still be replaced.
EARLIER_FIRST_LINES = ("Only words inside quotation marks or block quotes are the owner's; "
                       "the text around them is the coordinator's.",)
OTHER_QUOTE = "a block quote outside the section \"The owner's words\", which may quote another source"
WORDS = "The owner's words"
PREFERENCES = "The owner's standing preferences"
FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})")
HEADING = re.compile(r"(#{1,2})[ \t]+(.*?)[ \t#]*$")
QUOTE = re.compile(r"[ \t]*>")


class Refused(Exception):
    """A usage error or an input that cannot be read: exit 2, nothing written."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused(message)


def same_heading(text, wanted):
    """A heading's text matches `wanted`, letter case and the apostrophe's form aside."""
    norm = lambda s: s.replace("’", "'").strip().lower()
    return norm(text) == norm(wanted)


def scan(lines):
    """Each line's role: (index, is_heading_text_or_None, is_quote). Fenced lines are plain."""
    fence = None
    for i, line in enumerate(lines):
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            yield i, None, False
            continue
        if m:
            fence = m.group(1)
            yield i, None, False
            continue
        h = HEADING.fullmatch(line)
        yield i, (h.group(2) if h else None), bool(QUOTE.match(line))


def trimmed(lines, start, end):
    """Lines start..end-1 without blank lines at either end: (first, last) 0-based, or None."""
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return (start, end - 1) if start < end else None


def sections(lines, wanted):
    """The body of each section headed `wanted`: a list of (first, last) 0-based, and the
    heading's line numbers whose body is empty."""
    found, empty, opened = [], [], None
    roles = list(scan(lines))
    for i, head, _ in roles + [(len(lines), "", False)]:
        if head is None:
            continue
        if opened is not None:
            span = trimmed(lines, opened + 1, i)
            (found.append(span) if span else empty.append(opened + 1))
            opened = None
        if i < len(lines) and same_heading(head, wanted):
            opened = i
    return found, empty


def record_items(lines):
    """A record's items, in line order: (first, last, kind), 0-based and inclusive."""
    spans, empty = sections(lines, WORDS)
    inside = {n for a, b in spans for n in range(a, b + 1)}
    items = [(a, b, f'the section "{WORDS}"') for a, b in spans]
    run = None
    for i, _, is_quote in list(scan(lines)) + [(len(lines), None, False)]:
        if is_quote and i not in inside:
            run = i if run is None else run
            continue
        if run is not None:
            items.append((run, i - 1, OTHER_QUOTE))
            run = None
    return sorted(items), bool(spans or empty), empty


def series_key(path):
    """JOB_<task>.md, then JOB_<task>_2.md, _3 ... by number, then other JOB_ files by name."""
    m = re.fullmatch(r"JOB_%s(?:_(\d+))?\.md" % re.escape(path.parent.name), path.name)
    return (str(path.parent), 0, int(m.group(1) or 1), "") if m else (str(path.parent), 1, 0, path.name)


def shown(path):
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def read(path, what):
    try:
        return path.read_text(encoding="utf-8")
    except OSError as e:
        raise Refused(f"{what} {path} cannot be read ({e.strerror or e})")
    except UnicodeDecodeError as e:
        raise Refused(f"{what} {path} is not UTF-8 text ({e})")


def fenced(text):
    longest = max((len(r) for r in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def where(first, last):
    return f"line {first + 1}" if first == last else f"lines {first + 1} to {last + 1}"


def check_out(out, inputs):
    path = pathlib.Path(out)
    resolved = path.resolve()
    if ".claude" in resolved.parts:
        raise Refused(f"the list {out} would be written inside a folder .claude/; write it elsewhere, "
                      "e.g., in the task's folder")
    if path.suffix != ".md":
        raise Refused(f"the list {out} is not a Markdown file (.md)")
    if not resolved.parent.is_dir():
        raise Refused(f"the folder of {out} does not exist")
    if resolved in inputs:
        raise Refused(f"the list {out} is one of the files it reads")
    if resolved.exists():
        try:
            first = resolved.read_text(encoding="utf-8").split("\n", 1)[0]
        except (OSError, UnicodeDecodeError):
            first = None
        if first != FIRST_LINE and first not in EARLIER_FIRST_LINES:
            raise Refused(f"{out} exists and was not written by this script; choose another path")
    return resolved


def build(args):
    """The list's text, its item count, and the lines to print before the count."""
    notes, blocks = [], []
    patterns = args.records or [str(ROOT / paths.work() / "*" / "JOB_*.md")]
    records = sorted({pathlib.Path(p).resolve() for g in patterns for p in glob.glob(g, recursive=True)
                      if pathlib.Path(p).is_file()}, key=series_key)
    if args.records and not records:
        notes.append("- no job record matches " + ", ".join(args.records))
    inputs = set(records)

    for path in records:
        lines = read(path, "the job record").split("\n")
        items, has_section, empty = record_items(lines)
        if not has_section:
            notes.append(f'- {shown(path)}: no section "## {WORDS}"')
        for n in empty:
            notes.append(f'- {shown(path)}:{n}: the section "## {WORDS}" is empty')
        for a, b, kind in items:
            blocks.append((f"{shown(path)}, {where(a, b)}: {kind}", "\n".join(lines[a:b + 1])))

    if args.preferences:
        path = (ROOT / "CLAUDE.md").resolve()
        lines = read(path, "the file").split("\n")
        spans, _ = sections(lines, PREFERENCES)
        if not spans:
            raise Refused(f'{shown(path)} holds no section "## {PREFERENCES}" with text')
        inputs.add(path)
        for a, b in spans:
            blocks.append((f'{shown(path)}, {where(a, b)}: the section "{PREFERENCES}"',
                           "\n".join(lines[a:b + 1])))

    for name in args.whole or []:
        path = pathlib.Path(name).resolve()
        text = read(path, "the file").rstrip("\n")
        inputs.add(path)
        blocks.append((f"{shown(path)}, whole", text))

    head = [FIRST_LINE, "", "# The owner's remarks, as recorded", "",
            f"Made by tools/list_owner_remarks.py from {len(records)} job record{'' if len(records) == 1 else 's'}"
            f"{' and the files named' if args.preferences or args.whole else ''}: in each record, the section "
            f'"{WORDS}" and each block quote elsewhere, which may quote another source; then each file or section '
            "named. Each item keeps its file and lines, and its text stands between code fences as in its file. "
            "Nothing is selected or reworded.", ""]
    body = []
    for n, (title, text) in enumerate(blocks, 1):
        body += [f"## {n}. {title}", "", fenced(text), ""]
    if not blocks:
        body = ["No item found.", ""]
    return "\n".join(head + body), len(blocks), notes, inputs


def main(argv):
    parser = Parser(prog="list_owner_remarks.py", add_help=True,
                    usage="python3 tools/list_owner_remarks.py OUT [--preferences] [--whole PATH ...] "
                          "[--records GLOB]")
    parser.add_argument("out", metavar="OUT")
    parser.add_argument("--records", action="append", metavar="GLOB")
    parser.add_argument("--preferences", action="store_true")
    parser.add_argument("--whole", action="extend", nargs="+", metavar="PATH")
    try:
        args = parser.parse_args(argv)
        if args.out.startswith("-"):
            raise Refused(f"OUT is {args.out}, an option, not a path")
        text, count, notes, inputs = build(args)
        out = check_out(args.out, inputs)
    except Refused as e:
        print(f"list_owner_remarks.py: refused: {e}", file=sys.stderr)
        print(parser.usage, file=sys.stderr)
        return 2
    out.write_text(text, encoding="utf-8")
    for note in notes:
        print(note)
    chars = len(text)
    print(f"list_owner_remarks.py: {count} items, about {(chars + 3) // 4:,} tokens ({chars:,} characters / 4), "
          f"written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
