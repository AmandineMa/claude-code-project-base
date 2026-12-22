#!/usr/bin/env python3
"""Check Markdown files for the plain-writing rules that a pattern can test.

Usage, from the project root:
    python3 tools/check_style.py FILE.md [FILE.md ...] [--summary]

Every writer runs it on a Markdown text before handing it over, and the verifier runs it
again (the skill `plain-writing`, section 8). Each flag is fixed, or kept with its reason
in the writer's report: a flag is a prompt for judgement, and some flags are false alarms.

Flags:
  S   a sentence of more than 25 words (plain-writing 3.1).
  L   an in-line series of three or more members (plain-writing 4.2), in two forms:
      a sentence with two commas before an "and" or "or" ("A, B, and C", "A, B, C and D");
      or a series written with one comma, "A, B and C" (detail "one comma:"). The
      one-comma form passes over a comma that closes an opening phrase or follows
      "e.g.", and a member that opens with a joining word or a preposition; see series_one.
      A skill's steps are exempt: in a skill's own file, .claude/skills/<name>/SKILL.md (or
      SKILL.md.jinja, its template), a numbered list item is not read for L. Its paragraphs
      and bullet items are, and so are the numbered items of every other file, the
      coordinator's standing block included.
  P   a paragraph or list item of more than 60 words (plain-writing 4.1).
  SR  a reference to a section ("section 2.3", "sections 2 and 3", "§2.3") that is not a
      link (plain-writing 7.2).
  EG  "for example" where the rule asks for "e.g.," inside a sentence (plain-writing 5.5).
  LK  a Markdown link to a file or a heading that does not resolve (plain-writing 7.2).
  TB  a table row whose cell count differs from its table's header.
  DS  a sentence of 12 or more words found word for word twice in the file
      (plain-writing 7.1, one home per fact).
  AX  an abbreviation of 2 to 5 capitals not spelled out at its first use, as
      "Full Name (ABC)" or "ABC (Full Name)", and not listed in tools/style_allow.txt
      (plain-writing 5.2).
  ED  an em dash character in the text (plain-writing 4.7).
  BW  a word or phrase of the banned list BANNED_WORDS below: the figurative verbs and the
      overused chat-model words of plain-writing 5.7 and 5.8, and the stock opener and
      transitions of 5.9 ("important to note", "moreover", "furthermore"). A word inside
      double quotation marks is a mention, not a use, and is passed over. A phrase broken
      over two lines is not caught.
  EH  a heading with nothing under it: followed, past blank lines, by a heading of its
      level or a higher one, or by the file's end (plain-writing 4.8).

What each flag reads:
  - Fenced code blocks (``` or ~~~), <pre> blocks and a YAML front matter at the top of
    the file are left out of every flag; for EH, a code block under a heading is content.
  - Headings and table rows are left out of S, L, P, SR, EG, DS, AX and BW. LK and ED
    read every line, headings and table rows included. TB reads table rows only.
  - EH reads the headings written with 1 to 6 '#' after at most 3 spaces. Any other line
    that is not blank is content under the heading before it: text, a table, a quote, a
    code block or an import line. A heading underlined with '=' or '-' is not read.
  - S, L and P read the paragraphs and list items of prose, their wrapped lines joined;
    a block quote is left out of them. DS and AX read the same units and block quotes.
    SR, EG and BW read each line of prose or quote.
  - Inline code spans are left out of every flag but TB; a link counts as its text.

Output: one line per flag, "FILE:LINE: CODE detail". With --summary, one line per file
with its count per flag instead. Exit 0 when no file has a flag, 1 when any has, 2 on a
usage error (no file given, an unknown option, a file that cannot be read).
"""

import re
import sys
import urllib.parse
from pathlib import Path

MAX_SENTENCE, MAX_PARAGRAPH, DUPLICATE_WORDS = 25, 60, 12
FLAGS = ["S", "L", "P", "SR", "EG", "LK", "TB", "DS", "AX", "ED", "BW", "EH"]
ALLOW_FILE = Path(__file__).resolve().parent / "style_allow.txt"

# BW: the banned words of plain-writing 5.7 (figurative verbs) and 5.8 (overused chat-model
# words), each with the forms it takes, and the stock opener and transitions of 5.9. Edit
# this list when those sections change.
BANNED_WORDS = [
    "unlock", "unlocks", "unlocked", "unlocking",
    "drive", "drives", "drove", "driven", "driving",
    "surface", "surfaces", "surfaced", "surfacing",
    "navigate", "navigates", "navigated", "navigating",
    "unpack", "unpacks", "unpacked", "unpacking",
    "leverage", "leverages", "leveraged", "leveraging",
    "delve", "delves", "delved", "delving",
    "crucial", "crucially",
    "testament",
    "important to note", "moreover", "furthermore",
]
BANNED = re.compile(r"\b(%s)\b" % "|".join(BANNED_WORDS), re.I)
DOUBLE_QUOTED = re.compile(r'"[^"\n]*"|\u201c[^\u201d\n]*\u201d')
EM_DASH = "\u2014"

# L, the two-comma form: two commas, then "and" or "or" and a word.
SERIES = re.compile(r",[^,]*,.*\b(and|or)\b\s+\S", re.S)
# L, the one-comma form: a comma, a member B, "and" or "or", and the first word of a member C.
SERIES_ONE = re.compile(r",\s+(?P<b>[^\s,;:][^,;:]*?)\s+\b(?:and|or)\b\s+(?P<c>[^\s,;:]+)")
QUOTED_NAME = re.compile(r"(?<![\w'])'[^'\n]+?'(?!\w)")  # a name in single quotes counts as one word
SERIES_PREP = (r"of|with|without|in|on|at|by|for|from|to|between|into|through|under|against|within|after|before|over"
               r"|via|per|like|unlike|about|among|across|along|around|beyond|during|inside|outside|towards?|upon|onto"
               r"|below|above|behind|beside|besides|near|since|until")
SERIES_JOIN = (r"and|or|but|nor|so|yet|which|who|whom|whose|that|where|when|while|whereas|as|because|if|unless|though"
               r"|although|such|each|mostly|mainly|chiefly|especially|notably|including|namely|usually|often|typically"
               r"|only|also|even|thus|hence|therefore|both|either|neither|not")
SERIES_OPENING = (r"at|in|where|through|as|when|whenever|if|for|once|after|before|since|until|unless|while|whereas"
                  r"|within|from|on|by|under|here|there|then|thus|so|also|otherwise|instead|however|unlike|like|with"
                  r"|without|during|because|although|though|beyond|below|above|between|inside|outside|among|across"
                  r"|along|upon|over|finally|moreover|similarly|likewise|conversely|meanwhile|indeed")

SECTION_REF = re.compile(r"\bsections?\s+\d+(?:\.\d+)*|§\s*\d+(?:\.\d+)*", re.I)
LINK = re.compile(r"!?\[([^\]]*)\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
CODE_SPAN = re.compile(r"`[^`]*`")
ABBR = re.compile(r"\b[A-Z][A-Z0-9]{0,3}[A-Z]s?\b(?!-[0-9a-z])")  # "SC-1" or "OM-n" is an identifier, not one
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+")
HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t#]*$")  # EH: a heading and its title
NUMBERED = re.compile(r"\s*\d+[.)]\s+")   # a numbered list item: in a skill's file, a step
SKILL_FILES = (".claude/skills/*/SKILL.md", ".claude/skills/*/SKILL.md.jinja")


def front_matter_end(lines):
    """The number of lines of a YAML front matter at the top of the file; 0 when there is none."""
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() in ("---", "..."):
                return i + 1
    return 0


def prose_lines(lines):
    """Yield (line number, text, kind) for each line outside code, <pre> blocks and front matter.

    kind is 'head', 'table', 'quote', 'text' or 'blank'.
    """
    fence = None
    start = front_matter_end(lines)
    pre = False
    for n, s in enumerate(lines[start:], start + 1):
        stripped = s.strip()
        mark = re.match(r"(`{3,}|~{3,})", stripped)
        if fence:
            if mark and stripped.startswith(fence):
                fence = None
            continue
        if mark:
            fence = mark.group(1)
            continue
        if pre:
            if re.search(r"</pre>", s, re.I):
                pre = False
            continue
        if re.match(r"<pre\b", stripped, re.I):
            pre = not re.search(r"</pre>", s, re.I)
            continue
        if re.fullmatch(r"@\S+", stripped):  # a CLAUDE.md import line, not prose
            continue
        if not stripped:
            kind = "blank"
        elif stripped.startswith("#"):
            kind = "head"
        elif stripped.startswith("|"):
            kind = "table"
        elif stripped.startswith(">"):
            kind = "quote"
        else:
            kind = "text"
        yield n, s, kind


def plain(text):
    """The text as a reader reads it: a code span is one word, a link is its text, no emphasis marks."""
    text = CODE_SPAN.sub("X", text)
    text = LINK.sub(lambda m: m.group(1), text)
    return re.sub(r"\*\*|\*|(?<!\w)_|_(?!\w)", "", text)


def units(lines):
    """Yield (kind, [(line number, plain text)], numbered) for each paragraph, list item or block quote
    paragraph; numbered is True for a list item that opens with a number."""
    unit, unit_kind, numbered = [], None, False
    for n, s, kind in prose_lines(lines):
        item = kind == "text" and LIST_ITEM.match(s)
        if unit and (kind != unit_kind or item):
            yield unit_kind, unit, numbered
            unit, unit_kind, numbered = [], None, False
        if kind not in ("text", "quote"):
            continue
        text = s.strip()
        if kind == "quote":
            text = re.sub(r"^(?:>\s?)+", "", text)
        elif item:
            numbered = bool(NUMBERED.match(s))
            text = LIST_ITEM.sub("", s, count=1)
        unit.append((n, plain(text).strip()))
        unit_kind = kind
    if unit:
        yield unit_kind, unit, numbered


def is_skill(path):
    """True for a skill's own file, .claude/skills/<name>/SKILL.md or its template: its numbered items are steps."""
    full = Path(path).resolve()
    return any(full.match(pattern) for pattern in SKILL_FILES)


def joined(unit):
    """The unit's lines joined with spaces, and a function from an offset in it to its line number."""
    starts, parts, pos = [], [], 0
    for n, t in unit:
        starts.append((pos, n))
        parts.append(t)
        pos += len(t) + 1
    text = " ".join(parts)

    def line_at(offset):
        return [n for p, n in starts if p <= offset][-1]

    return text, line_at


def words(text):
    return len(re.findall(r"\S+", text))


def sentences(text):
    """Yield (offset, sentence) for each sentence of a paragraph."""
    pos = 0
    for part in re.split(r"(?<=[.!?;])\s+(?=[A-Z(*`\"'])", text):
        pos = text.find(part, pos)
        yield pos, part
        pos += len(part)


def series_one(sent):
    """The first series written with one comma, "A, B and C", or None.

    Each comma followed by a member B (no comma, semicolon or colon in it), then "and" or
    "or" and a member C, is read; a name in single quotes counts as one word. The comma is
    passed over where:
      - it follows "e.g." or "i.e.";
      - B closes a bracket that it does not open;
      - B opens with a joining word (SERIES_JOIN: ", which defines", ", such as A or B");
      - B opens with a preposition that C does not repeat (", with its inputs and outputs";
        ", of the start and of the stop" is a series), or with a participle and a
        preposition (", grouped in one or more");
      - it is the sentence's first comma and the sentence opens with a word of
        SERIES_OPENING, so the comma closes an opening phrase ("At this stage, A and B");
      - the phrase before it names "two" or "both" ("two parts, one with A and one without");
      - C is "not" ("human or not").
    """
    s = QUOTED_NAME.sub(lambda m: "'" + "Q" * (len(m.group(0)) - 2) + "'", sent)  # same length: positions hold
    for m in SERIES_ONE.finditer(s):
        b, c, before = m.group("b"), m.group("c"), s[:m.start()]
        first = b.split()[0]
        if (re.search(r"\b(?:e\.g\.|i\.e\.)$", before, re.I) or b.count(")") > b.count("(")
                or re.fullmatch(SERIES_JOIN, first, re.I)
                or (re.fullmatch(SERIES_PREP, first, re.I) and c.lower() != first.lower())
                or re.match(r"\w+ed (?:%s)\b" % SERIES_PREP, b, re.I)
                or ("," not in before and re.match(r"\W*(?:%s)\b" % SERIES_OPENING, before, re.I))
                or re.search(r"\b(?:two|both)\b", re.split(r"[,;:(]", before)[-1], re.I)
                or re.match(r"not\b", c, re.I)):
            continue
        lead = " ".join(before.split(" ")[-4:])  # the last words before the comma
        return sent[m.start() - len(lead):m.end()]
    return None


def empty_headings(lines):
    """EH: (line number, title) of each heading with nothing under it: followed, past blank lines,
    by a heading of its level or a higher one, or by the file's end."""
    kinds = {n: kind for n, _, kind in prose_lines(lines)}
    out, last = [], None   # last: (line number, level, title) of a heading with nothing under it yet
    for n in range(front_matter_end(lines) + 1, len(lines) + 1):
        s = lines[n - 1]
        h = HEADING.match(s) if kinds.get(n) == "head" else None
        if h:
            level = len(h.group(1))
            if last and level <= last[1]:
                out.append((last[0], last[2]))
            last = (n, level, (h.group(2) or "").strip())
        elif s.strip():
            last = None
    if last:
        out.append((last[0], last[2]))
    return out


def heading_anchor(title):
    """The anchor GitHub gives a heading: lower case, punctuation dropped, spaces as hyphens."""
    t = plain(title.strip()).lower()
    t = re.sub(r"[^\w\- ]", "", t)
    return t.replace(" ", "-")


def anchors(path):
    """The anchors of a Markdown file's headings; a repeated heading takes -1, -2 and so on."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    found, counts = set(), {}
    for _, s, kind in prose_lines(lines):
        if kind != "head":
            continue
        a = heading_anchor(re.sub(r"^\s*#+\s*", "", s).rstrip("#").strip())
        found.add(a if a not in counts else f"{a}-{counts[a]}")
        counts[a] = counts.get(a, 0) + 1
    return found


def allowed_abbreviations():
    """The abbreviations of tools/style_allow.txt: the first word of each line; # starts a comment."""
    try:
        lines = ALLOW_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()
    return {line.split()[0] for line in lines if line.strip() and not line.lstrip().startswith("#")}


def check_links(path, n, s, flags):
    for m in LINK.finditer(CODE_SPAN.sub(" ", s)):  # a link inside a code span is an example
        target = m.group(2)
        if re.match(r"[a-zA-Z][\w+.-]*:", target):  # a URL or a mail address: not checked here
            continue
        fpart, _, anchor = target.partition("#")
        fpath = (path.parent / urllib.parse.unquote(fpart)) if fpart else path
        if fpart and not fpath.exists():
            flags.append((n, "LK", f"{target}: no such file"))
        elif anchor and fpath.suffix.lower() == ".md" and fpath.is_file():
            if urllib.parse.unquote(anchor).lower() not in anchors(fpath):
                flags.append((n, "LK", f"{target}: no such heading"))


def check_table_row(n, s, header, flags):
    """Return the header's cell count after reading one table row."""
    cells = s.strip().strip("|").count("|") + 1 - s.count("\\|")
    if header is None:
        return cells
    if not re.match(r"^\s*\|[\s:|-]+\|?\s*$", s) and cells != header:
        flags.append((n, "TB", f"{cells} cells where the header has {header}"))
    return header


def check(path):
    """The flags of one Markdown file, as (line number, code, detail), in line order."""
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    flags = []

    header = None
    for n, s, kind in prose_lines(lines):
        check_links(path, n, s, flags)
        if kind != "blank" and EM_DASH in CODE_SPAN.sub(" ", s):
            flags.append((n, "ED", "em dash"))
        if kind == "table":
            header = check_table_row(n, s, header, flags)
            continue
        header = None
        if kind not in ("text", "quote"):
            continue
        bare = CODE_SPAN.sub(" ", s)
        if re.search(r"\bfor example\b", bare, re.I):
            flags.append((n, "EG", "for example"))
        for m in SECTION_REF.finditer(LINK.sub(" ", bare)):
            flags.append((n, "SR", m.group(0)))
        for m in BANNED.finditer(DOUBLE_QUOTED.sub(" ", bare)):
            flags.append((n, "BW", m.group(0)))

    for n, title in empty_headings(lines):
        flags.append((n, "EH", f"nothing under \"{title[:60]}\""))

    seen, abbr_seen, allow = {}, set(), allowed_abbreviations()
    skill = is_skill(path)
    for kind, unit, numbered in units(lines):
        text, line_at = joined(unit)
        if kind == "text" and words(text) > MAX_PARAGRAPH:
            flags.append((unit[0][0], "P", f"{words(text)} words: {text[:80]}"))
        for at, sent in sentences(text):
            n, w = line_at(at), words(sent)
            if kind == "text":
                if w > MAX_SENTENCE:
                    flags.append((n, "S", f"{w} words: {sent[:80]}"))
                if skill and numbered:
                    pass   # a skill's step: exempt from L (the owner's ruling on plain-writing 4.2)
                elif SERIES.search(sent) and sent.count(",") >= 2:
                    flags.append((n, "L", f"{w} words: {sent[:80]}"))
                elif series_one(sent):
                    flags.append((n, "L", f"{w} words, one comma: {series_one(sent)[:80]}"))
            key = " ".join(re.findall(r"\w+", sent.lower()))
            if len(key.split()) >= DUPLICATE_WORDS:
                if key in seen:
                    flags.append((n, "DS", f"also at line {seen[key]}: {sent[:60]}"))
                else:
                    seen[key] = n
        for m in ABBR.finditer(text):
            a = m.group(0)[:-1] if len(m.group(0)) > 2 and m.group(0).endswith("s") else m.group(0)
            if a in abbr_seen or a in allow:
                continue
            abbr_seen.add(a)
            spelled = re.search(r"\(\s*%s\s*\)" % re.escape(a), text) or re.search(r"\b%ss?\s*\(" % re.escape(a), text)
            if not spelled:
                flags.append((line_at(m.start()), "AX", a))
    return sorted(flags, key=lambda f: (f[0], FLAGS.index(f[1])))


def main(argv):
    args = argv[1:]
    options = [a for a in args if a.startswith("--")]
    files = [a for a in args if not a.startswith("--")]
    if not files or any(o not in ("--summary",) for o in options):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    results = {}
    for f in files:
        try:
            results[f] = check(f)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"check_style: cannot read {f}: {exc}", file=sys.stderr)
            return 2
    for f, flags in results.items():
        if "--summary" in options:
            counts = {c: sum(1 for _, k, _ in flags if k == c) for c in FLAGS}
            listed = ", ".join(f"{c} {counts[c]}" for c in FLAGS if counts[c])
            print(f"{f}: {listed or 'no flags'}")
        else:
            for n, code, detail in flags:
                print(f"{f}:{n}: {code} {detail}")
    return 1 if any(results.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
