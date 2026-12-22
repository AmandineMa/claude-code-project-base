#!/usr/bin/env python3
"""privacy_check.py: the files a public copy would publish hold no line of the private records,
no email address, nothing that looks like a key, no scratch-folder path, no home path, no
phone-like number and no id of a commit of the project.

    python3 tools/privacy_check.py [--commit REV] [--exclude PATH ...] [--settings FILE] [--root DIR]

Its goal: what the project keeps private stays out of its public copy (tools/export_public.py),
and no file that goes public holds a person's email address, phone number or home folder, a
secret, or a trace of the machines and the history the project was made on. The rules file,
records/RULES.md, section 8, forbids third parties' contact details in a tracked file; this check
holds that rule for the files that go public.

What it reads. One tree of the project: by default the files of the working tree that Git tracks or
would track (a new file not yet added included, an ignored one not); with --commit, the files of that
commit, as Git stores them. The tree's files are of two
kinds:
  - the private records: the files a public copy leaves out. They are the private folder (PRIVATE
    of tools/project_paths.py in that tree) and each path that --exclude or the settings' "exclude"
    names (a file, or a folder with everything in it);
  - the public files: every other file of the tree.
A file that holds a NUL byte, or that is not UTF-8, is not text: it is not read.

It fails on a public file that:
  - repeats a line of a private record (PL). A line of a private record is compared when it holds
    at least MIN_CHARS characters and MIN_WORDS words that hold a letter, once its spaces are
    folded. The comparison reads the line's words alone: letter case, punctuation, quote marks and
    Markdown marks are set aside, and the private line's words must stand in a public line in the
    same order, with nothing between them. A public line that holds more around them, e.g., a
    test's string inside its code, still counts. In a Markdown record, headings, a table's head row
    and fenced code are not compared; in a JSON record, each text value is read, line by line, and its keys are not.
  - holds an email address (EM) that the allow list does not hold: a name, "@" and a domain of at least two
    parts, the last of letters alone (EMAIL).
  - holds what looks like a key or a token (KY): a known form (KEY_FORMS, e.g., a private key's
    first line, an access key of a cloud, a token of a code host), or a long random-looking string
    (random_looking(): at least 32 characters of letters, digits and "+/_-", with capitals, small
    letters and digits, not hexadecimal alone, whose characters vary as random ones do).
  - holds a scratch-folder path (SP): a path under a temporary folder, e.g., /tmp, /var/tmp,
    /dev/shm, macOS's /var/folders or Windows' Temp folders, with a part that carries an id of a
    session or a machine. Such an id (SCRATCH_ID) is a run of 8 digits or more, a UUID, a run of 12
    hexadecimal digits or more with a digit and a letter, or a name that Python's tempfile gives
    ("tmp" and 8 characters). Every path under /var/folders carries one, since macOS names those
    folders by ids.
  - holds a home path (HM): /home/<user>, /Users/<user> or C:\\Users\\<user>, where <user> is a
    user's name. A folder that the system shares there names no user (SYSTEM_HOMES, e.g.,
    C:\\Users\\Public).
  - holds a phone-like number (PH), as phone_like() reads it. Such a number is "+" and 8 to 15
    digits, or 3 to 6 groups of 2 to 4 digits, 8 to 11 digits in all. One kind of separator splits
    its groups (a space, "-" or "."), and its first group may stand in parentheses. When spaces
    split it, its first group starts with 0 or stands in parentheses, or its groups have 3, 3 and
    4 digits. A date is not phone-like: a year from 1900 to 2099, a month and a day, in three
    groups side by side. Nor are four groups split by "." of at most 255 each (an internet
    address), or groups of thousands.
  - holds the id of a commit (CI) of the repository checked: 7 to 40 hexadecimal digits, in small
    letters, that name a commit there (git cat-file -e <id>^{commit}). A hexadecimal string that
    names no commit there is not one. A project made from the base holds none of the base's
    commits, so the base's ids in its files are not found.
  None of these four is found when the allow list holds it.

What it lets through. It reads words, not meaning:
  - a private line shorter than MIN_CHARS characters or MIN_WORDS words, e.g., a one-line answer;
  - part of a private line, e.g., a few words quoted from a longer line, and a line written again
    in other words, across other line breaks, or translated;
  - a key shorter than 32 characters with no known form, a key in hexadecimal digits alone, and a
    key split over two lines; a key without capitals, small letters and digits all three, e.g., one
    of small letters and digits alone; a key whose characters vary less than most random ones do, as
    a few in a hundred random keys of 32 characters do; a string that is words for half its length
    or more, joined by "/", "_" or "-"; and a string that starts "sha256-", "sha384-" or "sha512-",
    as a file's digest in a lock file does;
  - an email address written without its "@", e.g., "jo at mailbox.fr", or with it encoded, e.g.,
    "%40" or "&#64;";
  - a path under a temporary folder whose parts carry no id, e.g., /tmp/s/1/, even where a part
    names a user, e.g., pytest-of-<user>; a home folder written with a placeholder ("/home/<user>",
    "$HOME", "~"), or as "~<user>", or under another folder, e.g., /var/home/<user>; and /root;
  - a phone number of digits alone, with no "+" and no separator, e.g., 0612345678; one split by
    "/" or by two kinds of separator; one whose groups break the rules above;
  - a commit id in capitals, shorter than 7 digits, or of another repository; and the id of a commit
    that the clone checked does not hold, e.g., an older commit in a clone of the last commit alone;
  - the scratch-folder paths, home paths, phone-like numbers and commit ids the allow list holds,
    ALLOWED_HOMES among them: the invented home folders of the base's own tests;
  - the private files the settings set aside, and the ones below (NOT_PRIVATE), each with its reason:
    the base's own files in the private records, the jobs' scripts and the agents' reports;
  - the base's own lines in the files it puts in the private folder that its public files repeat
    (BASE_LINES), each with its reason.
It flags wrongly a private record that quotes a public file line for line, e.g., a document drafted
in the work folder before it is published; test data that looks like a key; a long path or link
with an id and a capital letter in it, e.g., "github.com/<owner>/<repo>/blob/<id>/README.md", which
it takes for a key, also where the allow list holds it as a scratch-folder path; a list of numbers
in the shape of a phone number, e.g., five numbers of two digits split by "-"; and a word of 7
letters from a to f, e.g., "defaced", that happens to begin the id of a commit.

The settings. A JSON object, in the file --settings names (from the project's folder), else in
tools/privacy_check.json when that file exists; it is read in the tree checked. Its fields, each
optional, each reason a text that says why; a field of another name is refused, so that a name
mistyped cannot leave a private path in the copy:
  "about"        a text: what the file is for;
  "exclude"      a list of more paths to leave out, as --exclude does;
  "not_private"  {path: reason}: private files whose text is not private, set aside from the
                 comparison; a path ending in "/" is a folder with everything in it, and "*" stands for
                 one part of a path, e.g., "work/*/drafts/";
  "allow"        {"lines": {digest: reason}, "emails": {address: reason}, "keys": {digest: reason},
                 "scratch_paths": {path: reason}, "home_paths": {path: reason},
                 "phones": {number: reason}, "commits": {id: reason}}:
                 the findings the project means to publish. A line or a key is named by its digest,
                 which the finding gives, so that the settings never repeat a private word. An email
                 entry is an address, "@domain" for a domain and its subdomains, or "user@" for a
                 user at any domain. The four others are named by their value, as the file writes
                 it. A path allows itself and every path below it, e.g., a home folder
                 "/home/<user>" allows each path in it. A number allows each number of the same
                 digits, whatever their separators. An id of 7 to 40 hexadecimal digits allows the
                 ids of its commit, shorter or longer.
ALLOWED_EMAILS and ALLOWED_HOMES below hold the addresses and the home folders every project may
publish, each with its reason.

It prints each finding on a line, "<CODE> <public file>:<line> <what>", with how to allow it,
then each allowance it used and each set-aside, with its reason, then "PRIVACY: CLEAN" or
"PRIVACY: <n> FINDINGS". A finding never prints a private line in full, since the output may be
read where the copy is published, e.g., in the log of a public repository's checks: it names the
public file and its line, the private file and its line, and gives at most SHOWN_CHARS characters
of the line's start. An email address is shown with its user's first letter, a key by its kind and
its first 4 characters, a scratch-folder or home path by the folder that names its kind alone,
e.g., "/home/...", and a phone-like number and a commit id by their count of digits alone.

tools/export_public.py runs the same check, by run_check(), on the files it would publish, and
refuses to publish while a finding stands. The test tests/test_privacy_check.py runs it on the
project's own working tree, so it runs with the suite.

Exit 0: no finding (the allowances are listed). Exit 1: findings. Exit 2: the check cannot run:
--root is not the top folder of a git repository, the commit does not exist, a path given to
leave out is no plain path in the project's folder, the settings file is missing, not JSON, or
not of the form above, or git cannot say which strings name a commit.
"""
import argparse
import collections
import hashlib
import json
import math
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import move_live_files as shared  # noqa: E402  git helpers, private_at(), private_in() and RULES
import project_paths as paths  # noqa: E402  the places of the work folder and of the base's files in it

ROOT = pathlib.Path(__file__).resolve().parents[1]
SETTINGS = "tools/privacy_check.json"   # read when it exists and --settings names no other file
MIN_CHARS = 40      # a private line shorter than this is not compared
MIN_WORDS = 6       # nor one with fewer words that hold a letter
INDEX_WORDS = 4     # the private lines are found by their first words
SHOWN_CHARS = 24    # at most this many characters of a private line are printed
ALLOW = ("lines", "emails", "keys", "scratch_paths", "home_paths", "phones", "commits")   # the fields of "allow"
CHUNK = 500         # blobs read per git call
Usage = shared.Usage

# The addresses every project may publish; a project adds its own in the settings ("allow", "emails").
ALLOWED_EMAILS = {
    "noreply@anthropic.com": "Claude's address in the commit trailer Co-Authored-By, which Claude Code writes "
                             "and the pipeline's texts name",
    "@example.com": "a domain kept for examples (RFC 2606), which reaches no one",
    "@example.org": "a domain kept for examples (RFC 2606), which reaches no one",
    "@example.net": "a domain kept for examples (RFC 2606), which reaches no one",
    "@example": "a top-level domain kept for examples (RFC 2606), which reaches no one",
    "@invalid": "a top-level domain kept as never valid (RFC 2606), which reaches no one",
    "@test": "a top-level domain kept for tests (RFC 2606), which reaches no one",
    "git@": "the user of a code host's address for git over SSH, e.g., git@github.com:owner/repo, which "
            "reaches no person",
}

# The home folders every project may publish; a project adds its own in the settings ("allow", "home_paths").
ALLOWED_HOMES = {
    "/home/someone": "an invented home folder in the base's own tests (tests/test_closeout.py), which names no person",
    "/home/me": "an invented home folder in the base's own tests (tests/test_check_plan.py), which names no person",
}

# The base's own lines in the files it puts in the private folder, which its public files repeat: allowed in every
# project, each with its reason. A project adds its own in the settings ("allow", "lines").
BASE_LINES = {
    "Each older line of the state file, moved here at a close (the skill `close`, section 3, item 1).":
        f"the base's own line of {paths.state_history()}, which tools/switch_tracking.py writes when the "
        "tracking switches",
    "# One per line: the word, then, after two spaces or more, why it passes. A line that starts with # is a "
    "comment.":
        "the base's own line of the file of allowed words in the private folder, which tools/code_allow.txt holds "
        "too",
}

# A name, "@" and a domain of at least two parts, the last of letters alone: "actions/checkout@v4", "pkg@1.2.3" and
# "image@sha256:..." are not addresses.
EMAIL = re.compile(r"(?<![^\W_]|[.%+-])([A-Za-z0-9][A-Za-z0-9._%+-]*)@((?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+"
                   r"[A-Za-z]{2,})(?![^\W_]|[@-])")
# The known forms of keys and tokens, each with its kind. Written so that no pattern matches its own text.
KEY_FORMS = [
    ("a private key", re.compile(r"-{5}BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-{5}")),
    ("an access key of Amazon Web Services", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})")),
    ("a GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("an Anthropic or OpenAI key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("a Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("a Google key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("a Stripe key", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,}")),
    ("a Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("an npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36,}")),
    ("a signed web token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]
TOKEN = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{32,}={0,2}(?![A-Za-z0-9+/=_-])")
DIGEST_MARK = re.compile(r"sha(?:256|384|512)-")   # a file's digest in a lock file, e.g., "sha512-..."
WORD = re.compile(r"[^\W_]+")
LETTER = re.compile(r"[^\W\d_]")
MARKS = re.compile(r"^\s*(?:(?:[-*+>|]|\d+[.)])\s*)*")   # a list's, a quote's or a table's marks at a line's start
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")   # the row under a table's head

# A path's separator, "/" or "\" (doubled in a JSON or a code string), and one part of a path.
SEP = r"(?:\\+|/)"
PART = r"[\w.@%+=~-]+"
# A path under a temporary folder: its root, then its parts. Windows' Temp folder of a user lies in the user's home;
# "file:///tmp/..." is one.
SCRATCH = re.compile(r"(?:(?<=file://)|(?<![\w.~%/\\-]))((?:/private)?/(?:var/)?tmp|/dev/shm|(?:/private)?/var/folders"
                     + r"|[A-Za-z]:" + SEP + r"(?:Windows" + SEP + r"Temp|Users" + SEP + PART + SEP + r"AppData" + SEP
                     + r"Local" + SEP + r"Temp))((?:" + SEP + PART + r")+)", re.I)
# A part of a path that carries an id of a session or a machine: 8 digits or more, a UUID, 12 hexadecimal digits or
# more with a digit and a letter, or a name of Python's tempfile.
SCRATCH_ID = re.compile(r"\d{8,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])"
                        r"[0-9a-f]{12,}|^tmp[a-z0-9_]{8}$", re.I)
# A home folder that names its user, and the path in it; "file:///home/..." is one, and Windows' in letters of any case.
HOME = re.compile(r"(?:(?<=file://)|(?<![\w.~%:/\\-]))(/home|/Users|[A-Za-z]:" + SEP + r"(?i:users))" + SEP
                  + r"([A-Za-z0-9_][\w.-]*)((?:" + SEP + PART + r")*)")
SYSTEM_HOMES = {"public", "default", "shared"}   # the folders the system shares, in letters of any case
# A run of digits that may be a phone number: "+", groups of digits split by " ", "-" or ".", a group in parentheses.
PHONE = re.compile(r"(?:(?<=tel:)|(?<![\w.,/:+#@=\\-]))(?:\+ ?)?(?:\(\d{1,4}\) ?|\d+)"
                   r"(?:(?:[ .-]|(?<=[) ]))(?:\(\d{1,4}\) ?|\d+))*")
PHONE_PART = re.compile(r"\((\d+)\) ?|(\d+)|([ .-])")
PHONE_AFTER = re.compile(r"[\w/:@-]|[.,]\d")   # what, after the run, makes it part of something longer
# A string of 7 to 40 hexadecimal digits in small letters: a commit's id when it names one.
COMMIT = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{7,40}(?![0-9A-Za-z])")


def plain(rel, option="--exclude"):
    """A path given by `option`, as a path from the project's root; a usage error when it is not one. Shared with
    tools/export_public.py."""
    path = rel.replace("\\", "/").strip("/")
    if os.path.isabs(rel) or not path or any(part in ("", ".", "..") for part in path.split("/")):
        raise Usage(f"{option} {rel!r} is not a plain path in the project's folder")
    return path


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def matches(path, pattern):
    """True when `path` is the file `pattern` names, or lies below the folder it names (a pattern ending in "/");
    "*" stands for one part of a path."""
    folder = pattern.endswith("/")
    want = pattern.strip("/").split("/")
    parts = path.split("/")
    if len(parts) < len(want) or (not folder and len(parts) != len(want)):
        return False
    return all(w == "*" or w == p for w, p in zip(want, parts))


def layout(private):
    """{pattern: reason} of the private files whose text is not private, for the private folder `private` ("" for
    none): the files of the base among the private records, the jobs' scripts and the agents' reports."""
    saved = os.environ.get(paths.ENV)
    os.environ[paths.ENV] = private
    try:
        base = [paths.work_index(), f"{paths.sessions()}/README.md", shared.RULES]
        work = paths.work()
    finally:
        if saved is None:
            os.environ.pop(paths.ENV, None)
        else:
            os.environ[paths.ENV] = saved
    reason = ("a file of the base, the rules file or the README of the work or sessions folder: the base's own "
              "text, which public files repeat")
    out = {p: reason for p in base}
    out[f"{work}/*/scripts/"] = ("the scripts of a job, which hold the text they write into public files (the skill "
                                 "build, section 1, item 2)")
    out[f"{work}/*/reports/"] = ("the agents' reports, which quote the public files they check; the private words "
                                 "they quote come from the other records, which are compared")
    return out


NOT_PRIVATE = layout   # the default set-asides, by the private folder


# --- the tree ------------------------------------------------------------------------------------

def tree_files(root, commit=None):
    """{path: bytes} of each file of the tree: the commit's, or the working tree's files that Git tracks or would
    track (not ignored). Links and submodules are left out: they hold no text of their own."""
    if commit:
        found = {p: oid for p, (mode, oid) in shared.tree(root, commit).items() if mode not in ("120000", "160000")}
        names = sorted(found)
        out = {}
        for i in range(0, len(names), CHUNK):
            part = names[i:i + CHUNK]
            content = shared.blobs(root, [found[p] for p in part])
            out.update({p: content[found[p]] for p in part})
        return out
    out = {}
    for name in shared.git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0"):
        rel = os.fsdecode(name)
        path = pathlib.Path(root) / rel
        if rel and path.is_file() and not path.is_symlink():
            out[rel] = path.read_bytes()
    return out


def private_folder(root, files, commit=None):
    """The private folder of the tree: PRIVATE of its tools/project_paths.py; "" when it has none."""
    if commit:
        return shared.private_at(root, commit)
    text = files.get(shared.PATHS_FILE)
    return shared.private_in(text.decode("utf-8", "replace"), shared.PATHS_FILE) if text is not None else ""


def commits_in(root):
    """The commits of the repository at `root`, for run_check(): a function that takes hexadecimal strings and gives
    back those that name a commit there, each asked of git as "<id>^{commit}" in one call; a usage error when git
    cannot answer."""
    def named(ids):
        ids = sorted(ids)
        if not ids:
            return set()
        answers = shared.git(root, "cat-file", "--batch-check",
                             data="".join(i + "^" + "{commit}\n" for i in ids).encode()).decode().splitlines()
        if len(answers) != len(ids):
            raise Usage(f"git cat-file gave {len(answers)} answers to {len(ids)} ids in {root}")
        return {i for i, answer in zip(ids, answers) if not answer.endswith(" missing")}
    return named


def read_settings(files, given=None):
    """The settings, read from the tree's file `given` or, when it exists, SETTINGS; {} with none. A usage error
    when the file is missing, not JSON or not of the form the docstring gives."""
    name = given or SETTINGS
    if name not in files:
        if given:
            raise Usage(f"the settings file {given} is not a file of the tree checked")
        return {}
    try:
        data = json.loads(files[name].decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise Usage(f"the settings file {name} is not JSON ({e})")

    def reasons(value, where):
        if not isinstance(value, dict) or not all(isinstance(k, str) and k and isinstance(v, str) and v.strip()
                                                  for k, v in value.items()):
            raise Usage(f"the settings file {name}: {where} is not an object of names and their reasons, each a text")
        return value
    if not isinstance(data, dict):
        raise Usage(f"the settings file {name} is not a JSON object")
    unknown = sorted(set(data) - {"about", "exclude", "not_private", "allow"})
    if unknown or not isinstance(data.get("about", ""), str):
        raise Usage(f"the settings file {name}: {', '.join(map(repr, unknown)) or 'about'} is not a field it "
                    "can hold (\"about\", a text; \"exclude\", \"not_private\" and \"allow\")")
    exclude = data.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(x, str) for x in exclude):
        raise Usage(f"the settings file {name}: \"exclude\" is not a list of paths")
    allow = data.get("allow", {})
    if not isinstance(allow, dict) or set(allow) - set(ALLOW):
        raise Usage(f"the settings file {name}: \"allow\" is not an object of "
                    + ", ".join(f'"{k}"' for k in ALLOW[:-1]) + f' and "{ALLOW[-1]}"')
    allowed = {k: reasons(allow.get(k, {}), f"\"allow\", \"{k}\"") for k in ALLOW}
    bad = [f"{e!r} is not a commit id of 7 to 40 hexadecimal digits" for e in allowed["commits"]
           if not re.fullmatch(r"[0-9a-fA-F]{7,40}", e)]
    bad += [f"{e!r} is no path below a folder" for k in ("scratch_paths", "home_paths") for e in allowed[k]
            if not tidy(e)]
    if bad:
        raise Usage(f"the settings file {name}: \"allow\": {bad[0]}")
    return {"file": name, "exclude": [plain(x, f"the settings file {name}: \"exclude\"") for x in exclude],
            "not_private": reasons(data.get("not_private", {}), "\"not_private\""), "allow": allowed}


def text_of(data):
    """The file's text, or None when it is not text: a NUL byte, or not UTF-8."""
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


# --- the private lines -----------------------------------------------------------------------------

def words(line):
    return tuple(w.casefold() for w in WORD.findall(line))


def comparable(line):
    """The line's words, when the line is long enough to compare (MIN_CHARS, MIN_WORDS); else None."""
    line = MARKS.sub("", line)
    folded = " ".join(line.split())
    if len(folded) < MIN_CHARS or sum(1 for w in folded.split() if LETTER.search(w)) < MIN_WORDS:
        return None
    found = words(folded)
    return found if len(found) >= INDEX_WORDS else None


def json_texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from json_texts(v)
    elif isinstance(value, list):
        for v in value:
            yield from json_texts(v)


def line_at(text, value):
    """The line of `text` where the JSON text `value` stands, or 0 when it cannot be found."""
    for form in (json.dumps(value, ensure_ascii=False), json.dumps(value)):
        at = text.find(form[1:-1][:60])
        if at >= 0:
            return text.count("\n", 0, at) + 1
    return 0


def private_lines(rel, text):
    """(line number, line) of each line of a private record that is compared: in a Markdown file, headings, a
    table's head row and fenced code left out; in a JSON or JSON Lines file, the lines of each text value."""
    if rel.endswith((".json", ".jsonl")):
        rows = text.splitlines() if rel.endswith(".jsonl") else [text]
        parsed = []
        try:
            parsed = [json.loads(r) for r in rows if r.strip()]
        except ValueError:
            parsed = None
        if parsed is not None:
            for value in (t for row in parsed for t in json_texts(row)):
                n = line_at(text, value)
                for line in value.splitlines():
                    yield n, line
            return
    markdown = rel.endswith((".md", ".md.part"))
    fence = None
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        if markdown:
            m = FENCE.match(line)
            if m:
                fence = None if fence and m.group(1)[0] == fence else (fence or m.group(1)[0])
                continue
            if fence or HEADING.match(line) or (n < len(lines) and TABLE_RULE.match(lines[n])):
                continue
        yield n, line


# --- the findings ------------------------------------------------------------------------------------

def shown(line):
    """At most SHOWN_CHARS characters of the line's start, cut at a word's end."""
    folded = " ".join(MARKS.sub("", line).split())
    if len(folded) <= SHOWN_CHARS:
        return folded
    cut = folded[:SHOWN_CHARS].rsplit(" ", 1)[0]
    return f"{cut}..."


def entropy(s):
    counts = collections.Counter(s)
    return -sum(c / len(s) * math.log2(c / len(s)) for c in counts.values())


def random_looking(s):
    """True for a string whose characters look random, as a key's do: capitals, small letters and digits, not
    hexadecimal alone, not words of a path or a name joined by "/", "_" or "-" for half its length or more, and
    their spread (Shannon's entropy) at least 4.3 bits a character."""
    core = s.rstrip("=")
    if not (re.search(r"[a-z]", core) and re.search(r"[A-Z]", core) and re.search(r"\d", core)):
        return False
    if re.fullmatch(r"[0-9a-fA-F_-]+", core):
        return False
    words = sum(len(w) for w in re.findall(r"[A-Z]?[a-z]{4,}|[A-Z]{4,}", core))
    if words * 2 >= len(core) and re.search(r"[/_-]", core):
        return False
    return entropy(core) >= 4.3


def keys_in(line):
    """(kind, the string) of each key or token the line seems to hold."""
    found, spans = [], []
    for kind, form in KEY_FORMS:
        for m in form.finditer(line):
            found.append((kind, m.group(0)))
            spans.append(m.span())
    for m in TOKEN.finditer(line):
        if any(a < m.end() and m.start() < b for a, b in spans) or DIGEST_MARK.match(m.group(0)):
            continue
        if random_looking(m.group(0)):
            found.append(("a long random-looking string", m.group(0)))
    return found


def email_allowance(local, domain, allowed):
    """(the entry, its reason) of the allow list that holds the address, or None."""
    address, domain, local = f"{local}@{domain}".casefold(), domain.casefold(), local.casefold()
    for entry, reason in allowed.items():
        e = entry.casefold()
        if e == address or (e.startswith("@") and (domain == e[1:] or domain.endswith("." + e[1:]))) \
                or (e.endswith("@") and e[:-1] == local):
            return entry, reason
    return None


def tidy(path):
    """The path with each run of "\\" as one, as a JSON or a code string doubles it, and no separator at its end."""
    return re.sub(r"\\+", r"\\", path).rstrip("/\\")


def kind_of(folder):
    """What a finding shows of a path: the folder that names its kind, with no user's name, e.g., "/home/..."."""
    folder = re.sub(r"(Users[\\/])[^\\/]+", r"\1...", tidy(folder), flags=re.I)
    return folder + ("\\" if "\\" in folder else "/") + "..."


def scratch_paths(line):
    """(the path, what a finding shows of it) of each scratch-folder path the line holds: a path under a temporary
    folder with a part that carries an id (SCRATCH_ID), and every path under /var/folders."""
    found = []
    for m in SCRATCH.finditer(line):
        parts = [p for p in re.split(r"[\\/]+", m.group(2)) if p]
        if (m.group(1).lower().endswith("folders") and len(parts) >= 2) or any(SCRATCH_ID.search(p) for p in parts):
            found.append((m.group(0), kind_of(m.group(1))))
    return found


def home_paths(line):
    """(the path, what a finding shows of it) of each home path the line holds with a user's name."""
    return [(m.group(0), kind_of(m.group(1))) for m in HOME.finditer(line) if m.group(2).casefold() not in SYSTEM_HOMES]


def is_date(groups):
    """True when three groups of digits read as a date: a year from 1900 to 2099, a month and a day, as
    year-month-day, day-month-year or month-day-year."""
    year = [len(g) == 4 and 1900 <= int(g) <= 2099 for g in groups]
    month = [len(g) <= 2 and 1 <= int(g) <= 12 for g in groups]
    day = [len(g) <= 2 and 1 <= int(g) <= 31 for g in groups]
    return (year[0] and month[1] and day[2]) or (day[0] and month[1] and year[2]) or (month[0] and day[1] and year[2])


def phone_like(s):
    """True for a run of digits written as a phone number, by the rules of the docstring (PH)."""
    digits = sum(c.isdigit() for c in s)
    if s.startswith("+"):
        return 8 <= digits <= 15
    groups, seps = [], []
    for m in PHONE_PART.finditer(s):
        if m.group(3):
            seps.append(m.group(3))
        else:
            groups.append(m.group(1) or m.group(2))
    if not (3 <= len(groups) <= 6 and 8 <= digits <= 11 and len(set(seps)) == 1
            and all(2 <= len(g) <= 4 for g in groups)):
        return False
    sep, sizes = seps[0], [len(g) for g in groups]
    if sep == " " and not (s.startswith(("(", "0")) or sizes == [3, 3, 4]):
        return False
    if any(is_date(groups[i:i + 3]) for i in range(len(groups) - 2)):
        return False
    if sep == "." and len(groups) == 4 and all(int(g) <= 255 for g in groups):
        return False
    return not (sep in " ." and sizes[0] <= 3 and set(sizes[1:]) == {3})


def phones(line):
    """Each phone-like number the line holds, as it writes it; a run that goes on in letters, a path or a version
    is no number of its own."""
    return [m.group(0) for m in PHONE.finditer(line) if not PHONE_AFTER.match(line, m.end()) and phone_like(m.group(0))]


def number_of(text):
    """The number's digits, after its "+" when it has one: the form a phone-like number is allowed by."""
    return ("+" if text.lstrip().startswith("+") else "") + re.sub(r"\D", "", text)


def below(path, entry):
    path, entry = tidy(path), tidy(entry)
    return path == entry or path.startswith((entry + "/", entry + "\\"))


def same_number(number, entry):
    return number_of(number) == number_of(entry)


def same_commit(found, entry):
    short, long = sorted((found, entry.casefold()), key=len)
    return long.startswith(short)


def allowance(value, allowed, same):
    """(the entry, its reason) of the allow list whose entry names the value, as `same` compares them; or None."""
    return next(((entry, reason) for entry, reason in allowed.items() if same(value, entry)), None)


def value_findings(line, allowed):
    """(code, kind, the allowance or None, what a finding says) of each scratch-folder path, home path and phone-like
    number the line holds; `allowed` is the allow lists by their field."""
    for path, kind in scratch_paths(line):
        yield ("SP", "scratch path", allowance(path, allowed["scratch_paths"], below),
               f'holds a scratch-folder path, "{kind}" (to allow it: "scratch_paths", the path or a folder it lies in)')
    for path, kind in home_paths(line):
        yield ("HM", "home path", allowance(path, allowed["home_paths"], below),
               f'holds a home path, "{kind}" (to allow it: "home_paths", its home folder or the path)')
    for number in phones(line):
        yield ("PH", "phone", allowance(number, allowed["phones"], same_number),
               f'holds a phone-like number of {sum(c.isdigit() for c in number)} digits (to allow it: "phones", '
               "the number)")


class Result:
    """What the check found: the findings, the allowances used, the set-asides and the counts."""

    def __init__(self):
        self.findings = []               # (code, file, line, what)
        self.allowed = collections.OrderedDict()   # (kind, entry, reason) -> [file:line, ...]
        self.set_aside = collections.OrderedDict()  # (pattern, reason) -> [private file, ...]
        self.public = self.private = self.not_text = 0


def run_check(public, private, folder="", settings=None, *, commits):
    """The check on {path: bytes} of the public files and of the private records; `folder` is the private folder,
    `settings` what read_settings() gave, `commits` the function that tells which hexadecimal strings name a commit
    of the repository (commits_in()). Returns a Result. tools/export_public.py calls it."""
    settings = settings or {}
    res = Result()
    allow = settings.get("allow", {})
    values_allowed = {**{k: allow.get(k, {}) for k in ("scratch_paths", "phones", "commits")},
                      "home_paths": {**ALLOWED_HOMES, **allow.get("home_paths", {})}}
    ids = []   # (file, line, the string) of each string that may be a commit's id
    lines_allowed = {**{digest(" ".join(words(line))): reason for line, reason in BASE_LINES.items()},
                     **allow.get("lines", {})}
    keys_allowed = allow.get("keys", {})
    emails_allowed = {**ALLOWED_EMAILS, **allow.get("emails", {})}
    asides = {**NOT_PRIVATE(folder), **settings.get("not_private", {})}
    index = collections.defaultdict(dict)   # first words -> {words: (file, line)}
    for rel in sorted(private):
        aside = next(((p, r) for p, r in asides.items() if matches(rel, p)), None)
        if aside:
            res.set_aside.setdefault(aside, []).append(rel)
            continue
        text = text_of(private[rel])
        if text is None:
            res.not_text += 1
            continue
        res.private += 1
        for n, line in private_lines(rel, text):
            found = comparable(line)
            if found:
                index[found[:INDEX_WORDS]].setdefault(found, (rel, n))
    for rel in sorted(public):
        text = text_of(public[rel])
        if text is None:
            res.not_text += 1
            continue
        res.public += 1
        for n, line in enumerate(text.splitlines(), 1):
            where = f"{rel}:{n}"
            hit = repeated(words(line), index)
            if hit:
                said, (src, at) = hit
                key = digest(" ".join(said))
                if key in lines_allowed:
                    res.allowed.setdefault(("line", key, lines_allowed[key]), []).append(where)
                else:
                    res.findings.append(("PL", rel, n, f"repeats a line of {src}{f':{at}' if at else ''}: "
                                         f"\"{shown(line_text(said, line))}\" (to allow it: \"lines\", \"{key}\")"))
            for m in EMAIL.finditer(line):
                ok = email_allowance(m.group(1), m.group(2), emails_allowed)
                if ok:
                    res.allowed.setdefault(("email", *ok), []).append(where)
                else:
                    res.findings.append(("EM", rel, n, f"holds an email address, {m.group(1)[0]}...@{m.group(2)} "
                                         "(to allow it: \"emails\", the address or \"@\" and its domain)"))
            for kind, value in keys_in(line):
                key = digest(value)
                if key in keys_allowed:
                    res.allowed.setdefault(("key", key, keys_allowed[key]), []).append(where)
                else:
                    res.findings.append(("KY", rel, n, f"holds what looks like {kind}, \"{value[:4]}...\" (to allow "
                                         f"it: \"keys\", \"{key}\")"))
            for code, kind, ok, what in value_findings(line, values_allowed):
                if ok:
                    res.allowed.setdefault((kind, *ok), []).append(where)
                else:
                    res.findings.append((code, rel, n, what))
            ids.extend((rel, n, s) for s in COMMIT.findall(line))
    named = commits({s for _, _, s in ids})
    for rel, n, s in ids:
        if s not in named:
            continue
        ok = allowance(s, values_allowed["commits"], same_commit)
        if ok:
            res.allowed.setdefault(("commit", *ok), []).append(f"{rel}:{n}")
        else:
            res.findings.append(("CI", rel, n, f"holds the id of a commit of this repository, {len(s)} hexadecimal "
                                 "digits (to allow it: \"commits\", the id)"))
    return res


def repeated(found, index):
    """(the private line's words, its place) of the first private line whose words stand in `found`, in order and
    side by side; None when there is none."""
    for i in range(len(found) - INDEX_WORDS + 1):
        for said, place in index.get(found[i:i + INDEX_WORDS], {}).items():
            if found[i:i + len(said)] == said:
                return said, place
    return None


def line_text(said, line):
    """The public line from the first of the private line's words: what a finding shows the start of."""
    m = re.search(r"\b" + re.escape(said[0]), line, re.I)
    return line[m.start():] if m else line


def report(res, out=print):
    """Prints the findings, the allowances and the set-asides; returns the exit code: 0 clean, 1 findings."""
    for code, rel, n, what in sorted(res.findings, key=lambda f: (f[1], f[2], f[0])):
        out(f"{code} {rel}:{n} {what}")
    if res.allowed:
        out("Allowed, each with its reason:")
        for (kind, entry, reason), where in res.allowed.items():
            places = ", ".join(where[:3]) + (f" and {len(where) - 3} more" if len(where) > 3 else "")
            out(f"  - {kind} {entry} ({places}): {reason}")
    if res.set_aside:
        out("Private files set aside from the comparison, each with its reason:")
        for (pattern, reason), files in res.set_aside.items():
            out(f"  - {pattern} ({len(files)} file{'' if len(files) == 1 else 's'}): {reason}")
    out(f"Read: {res.public} public files and {res.private} private records compared"
        + (f"; {res.not_text} files that are not text" if res.not_text else "") + ".")
    out(f"PRIVACY: {len(res.findings)} FINDINGS" if res.findings else "PRIVACY: CLEAN")
    return 1 if res.findings else 0


def split(files, folder, excludes):
    """(public, private) of the tree's files: the private records are the private folder and the paths left out."""
    left_out = ([folder] if folder else []) + list(excludes)
    private = {p: b for p, b in files.items() if any(shared.under(p, e) for e in left_out)}
    return {p: b for p, b in files.items() if p not in private}, private, left_out


def main(argv=None):
    ap = argparse.ArgumentParser(description="The files a public copy would publish hold no line of the private "
                                             "records, no email address, nothing that looks like a key, no "
                                             "scratch-folder path, no home path, no phone-like number and no id of "
                                             "a commit of the project.")
    ap.add_argument("--commit", help="the commit to read (default: the working tree's tracked files)")
    ap.add_argument("--exclude", action="append", default=[], help="one more path to leave out; once per path")
    ap.add_argument("--settings", help=f"the settings file, from the project's folder (default: {SETTINGS} if it "
                                       "exists)")
    ap.add_argument("--root", help="the project folder (default: this tool's project)")
    args = ap.parse_args(argv)
    try:
        root = shared.top_of(pathlib.Path(args.root) if args.root else ROOT)
        commit = shared.commit_of(root, args.commit) if args.commit else None
        files = tree_files(root, commit)
        settings = read_settings(files, plain(args.settings, "--settings") if args.settings else None)
        folder = private_folder(root, files, commit)
        public, private, left_out = split(files, folder, [plain(e) for e in args.exclude] + settings.get("exclude", []))
        print(f"privacy_check.py: {'the commit ' + commit[:12] if commit else 'the working tree'} of {root}; left "
              "out: " + (", ".join(left_out) or "nothing") + (f"; settings: {settings['file']}" if settings else "")
              + ".")
        found = run_check(public, private, folder, settings, commits=commits_in(root))
    except Usage as e:
        print(f"privacy_check.py: {e}", file=sys.stderr)
        return 2
    return report(found)


if __name__ == "__main__":
    sys.exit(main())
