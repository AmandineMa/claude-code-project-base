#!/usr/bin/env python3
"""detect_codes.py: finds internal codes in a text meant for the owner.

The owner reads plain words. A message or a question card that names an item by its
code ("T-001", "AFK-3"), by its number ("row 3", "log 5", "decision 2") or by a dotted
number ("3.2") makes them look it up, or lose the thread. This file only finds such
codes; it knows nothing of cards or messages. Three scripts call it:
  - tools/check_card.py, on a saved card or a draft message;
  - .claude/hooks/stop_guard.py, on the coordinator's final reply;
  - .claude/hooks/check_question_hook.py, through the stop hook's code_flags(), on each
    question before it is shown.

Usage: python3 tools/detect_codes.py FILE      (FILE "-" reads standard input)
  Prints one line per flag, "<kind> <token>: <sentence>".
  Exit 0: nothing flagged. Exit 1: a flag. Exit 2: a usage error or an unreadable file.

What it flags, by the shape of each word, not by a list of known codes:
  NAME  a span in single backticks that is not a file path. A path holds a "/" or ends
        in one of PATH_EXTENSIONS.
  CODE  a word that holds both a capital letter and a digit (T-001, AFK-3, R24, B3);
        a word of two or more letters that are all capitals (KPI, SLA). The words of
        allow list pass, and so does a word that is part of a file name (CLAUDE.md).
  REF   a dotted number such as 3.2, 1.4a or 3.2.1 used as a reference: right after a
        word of LEAD_WORDS or of REF_WORDS ("see 3.2", "item 3.2"), or alone at the start
        of a list item or a heading ("- 3.2 ...", "1) 3.2 ...", "## 3.2 ..."; after "1." the
        sentence is cut, so "1. 3.2" is read as a bare number). Anywhere
        else it is a measurement, a score or an amount and passes ("scores 4.5", "a 3.2
        GHz core"). Even after a lead word it passes when a word of NUMBER_PREFIXES stands
        right before it ("see section 3.2", "version 1.4"), a word of AMOUNT_WORDS after it
        ("see 2.5 hours"), a currency sign before it, or it is a version (below); the
        section sign (§ 4);
        a line by "l." or "line" and its number; a word of REF_WORDS followed by a
        number ("row 3", "log 5", "decision 2", "rows 3 and 4").
Web addresses (http:// or https://) are set aside before the words are read.

A dotted number is a version, not a reference, when the words right before it are a name
of VERSION_NAMES, matched with their capitals ("Python 3.12", "Node 20.11"), or when it
has two dots or more and the word right before it starts with a capital letter and is not
the first word of its sentence ("Claude Code 2.1.288"). So "item 3.2" and "See 3.2" are
still flagged; a bare "3.2" inside a sentence passes.

The allow list is data, not code: tools/code_allow.txt, one word per line, then its reason.
The skill project-setup fills it with the owner. When the project sets a private folder, the
detector also reads code_allow.txt in it, for words that must not be published; the list
of files comes from tools/project_paths.py. A missing file allows no word.

Limits. A code of a shape not listed here passes. A dotted number used as a reference with
no lead word before it ("as in 3.2 above") passes. A word in capitals that is no
abbreviation (a heading word in capitals) is flagged as one. A version after a name not in
VERSION_NAMES is flagged when it has one dot ("Deno 1.4"), or when that name begins its
sentence ("Terraform 1.6.2 is installed"). A reference after a capitalised word inside a
sentence, with two dots or more ("in Step 3.2.1"), passes. The detector cannot tell whether a code
carries its meaning in its sentence. No check lets such a code through: the card check
flags it as the stop hook and the question hook do.

As a module: sentences(text) cuts a text into sentences, at ".", "!" or "?" followed by
white space and at each line break; codes(sentence) gives the flags of one sentence,
[(kind, token)], in the order NAME, CODE, dotted REF, other REF; scan(text) gives
[(kind, token, sentence)] for a whole text.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the allow lists: tools/code_allow.txt, and the private folder's

# ---- Editable lists: adapt them to the project's own vocabulary. ----

# Words the owner reads without a gloss, each with its reason: tools/code_allow.txt (read below).

# Names after which a dotted number is a version ("Python 3.12"). Matched with their capitals.
VERSION_NAMES = ["Python", "Node", "Node.js", "Claude Code", "Git", "Copier", "pytest", "Ubuntu", "Windows", "macOS"]

# Words that, followed by a number, make a reference the owner cannot follow
# ("row 12", "items 3 and 4"). Write each in lower case; plurals and capitals match too.
REF_WORDS = ["card", "question", "log", "item", "row", "decision", "input"]

# Words that, right before a dotted number, make it a reference ("see 3.2"), with REF_WORDS.
# Write each in lower case.
LEAD_WORDS = ["see"]

# File extensions that make a word or a backticked span part of a file name.
PATH_EXTENSIONS = ["md", "py", "json", "jsonl", "txt", "html", "sh", "ps1", "yml", "yaml", "toml", "csv", "jinja"]

# Words before a dotted number that make it a version or a named section, not a code.
NUMBER_PREFIXES = ["version", "section", "v"]

# Words after a number that make it an amount, not a code (regular expressions).
AMOUNT_WORDS = ["million", "thousand", "%", "seconds?", "minutes?", "hours?", "days?", "weeks?", "months?",
                "years?", "(?:kilo|mega|giga)?bytes?", r"[kmgt]b\b"]

# ---- End of the editable lists. ----

ROOT = pathlib.Path(__file__).resolve().parents[1]
ALLOW_FILES = [ROOT / rel for rel in paths.code_allow()]
ALLOW_FILE = ALLOW_FILES[0]


def read_allow(path=ALLOW_FILE):
    """{word: reason} from the allow file: the first word of each line, then its reason; # starts a comment.
    A missing file allows no word, so the detector flags more, never less."""
    try:
        lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    allow = {}
    for line in lines:
        if line.strip() and not line.lstrip().startswith("#"):
            word, _, reason = line.strip().partition(" ")
            allow[word] = reason.strip()
    return allow


def read_allows(files=None):
    """{word: reason} from every allow file, in order (the base's, then the private folder's)."""
    allow = {}
    for path in ALLOW_FILES if files is None else files:
        allow.update(read_allow(path))
    return allow


ALLOW = read_allows()

KINDS = {"NAME": "an internal name in backticks", "CODE": "a code or an abbreviation", "REF": "a reference by number"}
_EXT = "|".join(re.escape(e) for e in PATH_EXTENSIONS)
TOKEN = re.compile(r"(?<![\w/.`-])([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*)(?![\w`-])")
FILE_END = re.compile(r"\.(?:" + _EXT + r")\b")
PATH_END = re.compile(r"\.(?:" + _EXT + r")$")
DOTTED = re.compile(r"(?<![\w.$€£])(\d+(?:\.\d+)+[a-z]?)(?!\w|\.\d)")
_REF_ALT = "|".join(f"[{w[0].upper()}{w[0]}]{re.escape(w[1:])}s?" for w in REF_WORDS)
SECTION = re.compile(r"§\s*\S+|\bl\.\s?\d+|\b[Ll]ines? \d+(?:\s?(?:to|-|–)\s?\d+)?"
                     + (rf"|\b(?:{_REF_ALT}) \d+[a-z]?(?:(?:,| and| or| to) \d+[a-z]?)*" if REF_WORDS else ""))
BACKTICK = re.compile(r"`([^`\n]+)`")
URL = re.compile(r"https?://\S+")
_LEAD = "|".join([re.escape(w) for w in LEAD_WORDS] + [re.escape(w) + "s?" for w in REF_WORDS])
LEAD = re.compile(r"\b(?:" + _LEAD + r")\s*$")
LIST_START = re.compile(r"^\s*(?:[-*+]|\d+\)|#{1,6})\s+$")
BEFORE_NUMBER = re.compile(r"\b(?:" + "|".join(re.escape(w) + "s?" for w in NUMBER_PREFIXES) + r")\s*$")
VERSION_NAME = re.compile(r"(?<![\w.-])(?:" + "|".join(re.escape(w) for w in VERSION_NAMES) + r")\s+$")
CAPITAL_WORD = re.compile(r"(?<![\w.-])[A-Z][\w.-]*\s+$")
FIRST_WORD = re.compile(r"^\W*[A-Za-z][\w.-]*\s+$")
AFTER_NUMBER = re.compile(r"\s*(?:(?:to|-|–)\s*\d+(?:\.\d+)?\s*)?(?:" + "|".join(AMOUNT_WORDS) + r")")


def is_code(tok):
    if tok in ALLOW:
        return False
    if any(c.isdigit() for c in tok) and any(c.isupper() for c in tok):   # T-001, AFK-3, R24, B3
        return True
    letters = re.sub(r"[^A-Za-z]", "", tok)
    return len(letters) >= 2 and letters.isupper()                         # KPI, SLA


def is_version(before, number):
    """True when the dotted number follows a name of VERSION_NAMES, or has two dots or more and follows a
    capitalised word that is not the first word of its sentence. `before` is the sentence up to the number."""
    if VERSION_NAMES and VERSION_NAME.search(before):
        return True
    return number.count(".") >= 2 and bool(CAPITAL_WORD.search(before)) and not FIRST_WORD.match(before)


def is_path(span):
    return "/" in span or PATH_END.search(span) is not None


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])(?<!\bl\.)\s+|\n+", text) if s.strip()]


def codes(sentence):
    """The flags of one sentence: [(kind, token)], kind NAME, CODE or REF."""
    found = []
    for m in BACKTICK.finditer(sentence):
        if not is_path(m.group(1)):
            found.append(("NAME", m.group(1)))
    prose = URL.sub(" ", BACKTICK.sub(" ", sentence))
    for m in TOKEN.finditer(prose):
        if is_code(m.group(1)) and not FILE_END.match(prose, m.end()):
            found.append(("CODE", m.group(1)))
    for m in DOTTED.finditer(prose):
        before = prose[:m.start()]
        if not (LEAD.search(before.lower()) or LIST_START.match(before)):
            continue   # no lead word and not a list item's first word: a measurement or a score
        if (BEFORE_NUMBER.search(before.lower()) or AFTER_NUMBER.match(prose[m.end():].lower())
                or is_version(before, m.group(1))):
            continue   # a version, a named section, or an amount: not a code
        found.append(("REF", m.group(1)))
    for m in SECTION.finditer(prose):
        found.append(("REF", m.group(0)))
    return found


def scan(text):
    """[(kind, token, sentence)] for each flag of the text, in its order."""
    return [(kind, tok, sent) for sent in sentences(text) for kind, tok in codes(sent)]


def main(argv):
    if len(argv) != 1:
        print("usage: python3 tools/detect_codes.py FILE   (FILE '-' reads standard input)", file=sys.stderr)
        return 2
    try:
        if argv[0] == "-":
            text = sys.stdin.read()
        else:
            with open(argv[0], encoding="utf-8") as fh:
                text = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"detect_codes.py: cannot read {argv[0]} ({e})", file=sys.stderr)
        return 2
    flags = scan(text)
    for kind, tok, sent in flags:
        print(f"{kind} {tok}: {' '.join(sent.split())[:200]}")
    return 1 if flags else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
