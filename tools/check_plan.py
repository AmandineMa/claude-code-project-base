#!/usr/bin/env python3
"""check_plan.py: checks a job's saved plan, its work order, before any agent of the job is launched.

A work order is the plan of one job, saved as a file: it names each agent the job will
launch, with its brief and its agent type, and holds the owner's words of approval. The
launch hook .claude/hooks/check_plan_hook.py runs this check at every launch of the Agent
tool and refuses a launch that an approved plan does not name. This file is the one home
of the plan's rules: the hook calls check() below and keeps no copy of them.

The plan. The file work/<task>/PLAN_<task>.json, a JSON object with these fields. Other
fields (e.g., "goal", "done_when", "budget") are allowed and not read.
  task         the task's name: the name of the folder work/<task>/ that holds the plan.
  approved     the owner's words of approval: their answer on the approval card, which the hook
               after the card writes here (rule 16), after any words already quoted, e.g.,
               their word for another check level; "" (empty) until the owner approves.
  cost         the job's expected cost in words, e.g., "about 400,000 tokens, two hours".
  agents       a list, not empty, of the agents the job launches, in the order of the job.
  decisions    optional: the decisions the plan puts to the owner, each with its lean, the
               strongest other option and the reason the lean beats it; each numbered
               narrowing of the owner's scope words is one of them. The form and its
               check live in tools/lean_check.py, a module the card check and the question
               hook load as well; its docstring gives them (rule 8). An entry may also
               hold "ruled", the owner's answer to it, quoted ("In plain words", below).
  mode         optional: "full" (the default) or "quick" (see "The quick mode" below).
  check_level  optional: the job's check level, "full", "verifier", "reader" or "maker"
               (records/RULES.md, section 4.6, says which agents each runs). Absent, the
               plan takes the project's level, its answer to the Copier question
               check_level (PROJECT_LEVEL below). A plan that names another level quotes
               the owner's word for it in "approved". The level "full" is not the mode
               "full": they share the word only.

Each agent is a JSON object. Every agent has:
  role         what the agent does. Fixed roles: the checks "verifier", "small check" and
               "delta check"; "reader"; "correction". Any other role ("writer", "builder",
               "analyst" ...) is a maker. Letter case and outer spaces aside. The list of
               roles stays open, since the coordinator skill sends a role missing from its
               table to the nearest one; so every role outside the fixed ones is a maker and
               carries a maker's fields and rules. A writer named by another word, e.g.,
               "author", escapes nothing.
  agent_type   the agent type it is launched as: one of the project's types, the "name" in
               the frontmatter of a file .claude/agents/*.md (opus-xhigh, opus-high,
               opus-medium and verifier, as the project ships); or, with type_approved
               (below), a type built into Claude Code. The type "verifier", which
               cannot edit, takes a check's role. A reader and a correction run on "opus-high".
  summary      one line for the owner, in plain words, saying what the agent does, e.g.,
               "checks the parser against its tests and the log files". The printout shows
               it in place of the brief's title (rule 14).
  brief        its brief's path from the repository's root,
               work/<task>/briefs/BRIEF_<name>.md, in this plan's task folder. A brief is
               named by one agent only, so that its agent type is known.
  writes       a list, not empty, of the files or folders the agent writes, from the
               repository's root, e.g., ["tools/x.py", "tests/test_x.py"]; a folder covers
               every file inside it. A check or a reader lists the one report it writes.
               Not ".", not absolute, not above the root.
An agent may also have:
  type_approved  required when agent_type is not one of the project's types, and allowed only
               then: the owner's words, quoted, that name this built-in type (e.g., "Explore")
               for this agent's task. Not empty. Claude Code's two read-only agents need
               no plan, so a plan names neither (their one list is READ_ONLY_BUILT_INS in
               tools/check_agent_types.py).
  after        a list of the agents it waits for, each another agent of the plan, earlier or
               later in the list, named by its position (1 for the first) or by its brief's
               path. An agent waits for what it lists and for what those wait for. No agent
               waits for itself that way: a cycle of waits fails (rule 9). Two agents with
               no such link between them run at the same time.
  items        the parts of its work, each an object with its own "writes" (other fields,
               e.g., "what", are not read). Each item's paths lie inside the agent's
               "writes". The items show which parts could run in parallel (rule 10).
  bundled_because  why the agent does parts that could run in parallel: a text, not empty.
A check also has:
  size         "small" or "full"; a "small check" is "small";
  size_reason  why that size, in words.
A maker also has (only a maker has these):
  outside_reader  who reads its document outside the pipeline, in words, e.g., "the owner"
               or "new members of the team"; or "none" for text only the pipeline reads.
               Required on every maker, so that the choice is always made.
  outline      required when outside_reader is not "none": the owner's words approving the
               document's outline, quoted; or "shape ruled: <where the owner ruled it>" for
               a document whose shape the owner already approved. Not empty.
  made_from    required when outside_reader is not "none", and allowed on any maker: a list
               of the paths, from the repository's root, of the texts the document is made
               from (e.g., the long report a summary shortens); [] when it is made from no
               other text. A missing field fails, so the choice is always made.
  output       required when made_from is not empty: the path of the document the maker
               writes.
A correction also has:
  structural   true when the correction merges, cuts, adds or reorders parts of the
               document; false otherwise. Required, so that the choice is always made.
  structure_approved  required when structural is true: the owner's words approving the
               new structure, quoted. Not empty.
A reader also has (only a reader has these), at the levels that run a reader (rule 13):
  persona      who the reader is and what they do with the document, in words, e.g., "a
               hiring manager deciding whom to interview" or "a junior engineer carrying
               out the steps". The coordinator puts it to the owner as a question while
               planning, with the maker's outside_reader as the default (the coordinator
               skill, section 2), and the reader's brief names it (the verification skill,
               section 5).
  persona_approved  the owner's answer to that question, quoted. Not empty.

Which document an agent serves. A maker owns the checks, readers and corrections listed
after it, up to the next maker. So list each writer, then its checks, its readers and its
corrections, before the next writer.

The rules. Each failure names the agent and what is missing.
  1. Every maker declares outside_reader (above), and, when it is not "none", made_from.
  2. One reader per check. A maker whose outside_reader is not "none" owns at least as many
     readers as checks, and at least one: each check of the document, a delta check
     included, has its own reader review. At the levels "full" and "reader" only: the
     others run no reader (rule 12).
  3. The reader gets no sources. A reader's brief names none of: a made_from path of the
     maker it is listed after (another document's sources are not its business: a reader
     of one document may name it, though a later writer makes another from it); another
     brief (BRIEF_*.md), its own maker's included; a report (a path in a folder reports/,
     or a file VERIFY_*, REVIEW_* or BUILD_*) other than its own, the one path its
     "writes" lists, which its brief names (the coordinator skill, section 5.1, item 13);
     a job record (JOB_*.md); or OWNER_REMARKS.md.
  4. Made from a source. With a made_from that is not empty, the maker's brief and the
     brief of each "verifier" and "small check" it owns name each made_from path; and no
     made_from path is an earlier version of the output: neither the output's path nor a
     file of the output's name.
  5. The owner's remarks. For a maker whose outside_reader is not "none", its brief and the
     brief of each check it owns name OWNER_REMARKS.md, the list made by
     tools/list_owner_remarks.py. A reader's brief does not (rule 3).
  6. Outline first: outline, as above.
  7. A structural correction goes to the owner: structural and structure_approved, as above.
  8. A lean gives its reason. Each entry of "decisions" has the fields decision, lean,
     strongest_other and reason, and its reason names strongest_other (or a clear part of
     it) or compares with it. The script checks that the sentence is there, not that the
     reason holds; a checker reads that (tools/lean_check.py).
  9. No overlap. Two agents that run at the same time (see "after") never write the same
     file, nor a file inside a folder the other writes. A failure names both agents and
     the file. A correction writes its writer's files, so it lists the writer in "after".
     No agent waits for itself through "after": a cycle fails, and the failure names the
     agents in it.
 10. No unexplained bundling. The items of one agent fall into groups: two items are in
     the same group when they write a common file, or one writes a folder the other
     writes inside, directly or through other items. Items of different groups write
     nothing in common, so separate agents could run them at the same time. An agent
     whose items form two groups or more is split, one agent per group, or carries
     "bundled_because". Its limit: the script sees the split only through "items". An
     agent without "items" passes this rule, however many unrelated files its "writes"
     lists; the coordinator lists the items when an agent does several things.
 11. A check's brief states its size. The brief of each check holds a line "Check size:
     small" or "Check size: full" (the coordinator skill, section 5.3, item 3), with the
     size of its plan entry. A bullet ("-" or "*"), a quote mark, bold or code marks around the words, and the
     reason after the size, are allowed: "- **Check size:** full, because ...".
 12. The check level. The plan runs only the agents of its check level (check_level,
     above): the level "verifier" runs no reader and no delta check; the level "reader"
     no check ("verifier", "small check", "delta check"); the level "maker" no check and
     no reader; the level "full" all of them. A correction runs at every level: where no
     check runs, it carries the coordinator's own findings. The failure names the agent
     and the plan's level: take the agent out, or, with the owner's word for this job,
     name a level that runs it.
 13. The reader's persona. At the levels "full" and "reader", each reader has its persona
     and persona_approved (above).
 14. The owner's line. Every agent has "summary" (above): a text, not empty, on one line.
 15. No internal code in what the owner approves. The goal, the cost, each decision's
     decision, lean, strongest_other and reason, and each agent's summary hold no code that
     the code detector, tools/detect_codes.py, flags (e.g., "T-001", "row 3"): the owner
     reads them in the printout. A brief, a role and the other fields may keep the codes
     the agents use. Each flag names the field and the code.
 16. The approval's fingerprint (with --approved, and so at each launch). The fingerprint is
     8 hexadecimal digits of a SHA-256 digest of the fields the owner approves: the plan's
     task, goal, done_when, cost, mode and check_level, each agent but for the owner's
     answers in it (outline, persona_approved, structure_approved, type_approved), and each decision's
     decision, lean, strongest_other and reason. Left out: approved, approvals, and each
     decision's ruled, which record answers. The printout ends with it; the approval card
     carries it in its question; the hook after the card, .claude/hooks/after_card.py,
     calls record_approval() when the owner picks the approval option, an option whose
     label begins with "Approve". record_approval() appends {fingerprint, parts, cost_length,
     goal_length, answer, time} to the plan's field "approvals" (cost_length and goal_length: the
     lengths of the cost's and the goal's texts, so that the printout can tell a text lengthened at
     its end from one edited inside, by the fingerprint of the text cut at that length; the length
     rather than the approved text keeps the plan file small, and the fingerprint already proves
     the text) and writes the answer in "approved", after the
     words already there (e.g., the owner's word for another check level). The rule
     fails when no entry of "approvals" holds the plan's fingerprint now, and names the
     parts that changed since the last approval (e.g., "cost", "agent 3"). So the
     coordinator writes no approval itself: an approval typed in the chat is put again on
     a card.
A brief "names" a path when a path in its text, once normalised ("./" and "x/../"
folded, leading "../" set aside), is that path, ends with it (an absolute path), or is a
shorter path of two parts or more that it ends with ("parser/long.md"). Rule 3 also
catches the file name alone ("long_report.md") when it is distinctive: its stem, the part
before the first dot, has at least 4 characters and is not a common file name (README,
index, notes, summary, report ... COMMON_NAMES below). Its limit: a reader's brief that
names a source by a common name alone, by a name without its extension, or in words ("the
long report") is not caught. The rules that read briefs (3, 4, 5, 11)
read each brief that exists; a brief not written yet is skipped here and read by the
launch hook when its agent is launched, since a launched brief must exist.

Usage:
  python3 tools/check_plan.py work/<task>/PLAN_<task>.json              the plan's form
  python3 tools/check_plan.py work/<task>/PLAN_<task>.json --approved   also the approval
  python3 tools/check_plan.py work/<task>/PLAN_<task>.json --plain      the plan in plain words

The quick mode. A plan with "mode": "quick" is for a small job whose output no outside
reader uses. It keeps: the fields task, approved (the owner's word for the quick plan,
quoted, e.g., "quick"; empty fails with --approved, as for a full plan), cost, agents,
decisions, check_level and approvals; each agent's role, agent_type, brief and summary, with
their rules (the
project's types or type_approved, the "verifier" type on a check, a reader's and a correction's type, a
check's size, each brief named once and written); a reader's persona and persona_approved;
and rules 8 and 11 to 16. It drops: the maker's and the correction's
fields and rules 1 to 7 (outside_reader, made_from, output, outline, readers per check,
the reader's brief, the owner's remarks, structural), and the fields writes, after, items
and bundled_because with rules 9 and 10; those fields are then not read. The launch hook
treats a quick plan as any other: it refuses a launch whose brief no approved plan names,
another agent type than the plan's, a "model" parameter, and two briefs in one launch.

Without --approved: the file's name and folder match "task"; every field above present and
of its allowed values; every brief named once and written (the file exists); rules 1 to 15;
"approved" a text, possibly empty. With --approved, "approved" also holds words, and rule 16
holds.

Output: a line per agent; then "VERDICT: PASS" (exit 0), or "VERDICT: FAIL" and each
reason on a line that starts "- " (exit 1). Exit 2: wrong arguments, a plan that cannot be
read, is not JSON, repeats a key inside one object, or is not a JSON object, or a fault of
this script, which never lets a plan pass.

In plain words. With --plain, the script prints the plan for the owner, in Markdown, and
writes no file (not even a bytecode cache). It prints only what is left to do, the owner's
"only what is left"; what is done is counted in one line and stays in the plan's file. Of
what is left, it prints each agent not finished in full, and of the other parts only what
changed since the owner's last approval, the last entry of "approvals", so that every session
pastes the same form. A part of the plan (approved_parts()) whose digest is the one that entry
recorded in "parts" (part_changes()) is unchanged: a goal, done_when, cost, check level, mode
or decision unchanged is marked "unchanged since your last approval", and an agent changed
since is marked "(changed since your last approval)", one added since "(added since your last
approval)". A goal or a cost changed whose text begins with the one approved (part_added():
the fingerprint of the text cut at the approval's goal_length or cost_length is the approved
one; for an approval that recorded no length, the cut whose fingerprint it is, searched
character by character) gives only the part added, marked as added; one edited inside is given
whole, marked as changed. With no
approval yet, or one that recorded no parts, it prints the plan whole, with no marks. The
printout holds:
  - its title, which names the task; then one line that says the plan is printed whole, or that
    nothing changed since the last approval, or names the parts taken out since it; a plan that
    changed since, with nothing taken out, gets no such line;
  - the job: its goal and done_when when they are texts, its cost, its check level and
    whose it is (the project's, or named for this job), and its mode when quick; an
    unchanged part gives its label alone, and a changed goal or cost as said above (part_line());
  - one line that counts what is done: "<n> agents finished, <m> decisions ruled and <k>
    approvals are in <the plan's path>." An agent is finished when its report, the first of
    its writes in a folder reports/, is a file of the project (finished()); a decision is
    ruled when its field "ruled" holds words; the approvals are the entries of "approvals";
  - the line "Can start now:", naming each agent not finished whose waits (after, direct
    or through others) are all finished (can_start_line()). The approval card quotes it;
    .claude/hooks/check_question_hook.py refuses one that does not;
  - each agent not finished, each after the agents it waits for and otherwise in the plan's
    order, the agents of a cycle last (order()): its role and agent type, a check's size, what it does
    (its summary; without one, its brief's first heading, a line "# ...", with a leading
    "Brief:" set aside), the agents it
    waits for (after; in quick mode, only where given) and its brief's path; a maker's
    outside_reader and the owner's answer on its outline; a reader's persona and
    persona_approved; a structural correction's structure_approved; the owner's words naming
    a type built into Claude Code (type_approved). An agent changed or added since the last
    approval says so after its agent type and a check's size; an unchanged one is printed in
    full as well, with no mark;
  - each entry of decisions with no ruled answer: its decision, lean, strongest_other and
    reason ("ruled" is read for this alone; no rule reads it). An unchanged one gives its
    decision alone;
  - whether the plan check passes (without --approved);
  - last, the plan's fingerprint (rule 16), which covers the whole plan but the answers recorded
    in it, its finished agents and ruled decisions included, and which the approval card carries.
File paths stand in code marks, and no other word does. So the script's own words hold no
code for the code detector, tools/detect_codes.py: the stop hook runs it on the
coordinator's reply, where this output is pasted. The script runs that detector on what it
prints, and names each flag on standard error as "a code in the plain words". Such a code
comes from the plan's own text (a brief's heading, a role, a decision): reword it there.
Exit 0: printed, the plan check passes and nothing is flagged. Exit 1: printed, and the
plan check fails or a word is flagged. Exit 2: wrong arguments (--plain goes with no other
option), or a plan that cannot be read; nothing is printed on standard output. The
coordinator skill, section 2.1, item 3, says when the coordinator pastes this output in the
chat.

The launch hook calls check() with the briefs a launch names as `launching`: a brief of
another agent of the plan may then be not written yet, since a brief can depend on an
earlier agent's report; a launched brief must exist, and rules 3 to 5 and 11 read it.

Limits. It checks the plan's form and what the briefs name, not whether the roles, types
and sizes are the right ones, beyond the types of a verifier, a reader and a correction:
the owner judges that when approving. Rule 12 knows the fixed roles only: a check under a
maker's word (e.g., "reviewer") is a maker, and runs at every level. It reads "writes" as
declared: it does not check that
an agent writes only those files, nor that "after" holds every wait the work needs (e.g.,
a brief that reads an earlier agent's output), nor that a "bundled_because" reason holds.
It cannot tell whether a quoted approval is the
owner's (a level's approval and a persona's answer included), whether a reader's brief
names its persona, whether it gives the reader only what the outside reader has in words it
does not recognise as a path (rule 3's limit, above), nor whether a correction marked "structural": false is
structural. It tells whether the plan changed after the owner approved it by the
fingerprint (rule 16), which leaves out the owner's own answers. The brief paths are read with the pattern of tools/relaunch.py, so that the
launch hook finds in a launch message every brief a plan can name.
"""
import hashlib
import importlib.util
import json
import pathlib
import posixpath
import re
import sys

sys.dont_write_bytecode = True   # the script writes no file, not even a bytecode cache
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  the work folder: work/, or under the private folder

ROOT = pathlib.Path(__file__).resolve().parents[1]
RELAUNCH = pathlib.Path(__file__).resolve().parent / "relaunch.py"
AGENT_TYPES = pathlib.Path(__file__).resolve().parent / "check_agent_types.py"
TYPE_APPROVED = "type_approved"
LEAN_CHECK = pathlib.Path(__file__).resolve().parent / "lean_check.py"
CHECK_ROLES = ("verifier", "small check", "delta check")
SOURCE_CHECKS = ("verifier", "small check")
READER = "reader"
CORRECTION = "correction"
READER_TYPE = "opus-high"
CORRECTION_TYPE = "opus-high"
NO_READER = "none"
SHAPE_RULED = "shape ruled:"
REMARKS = "OWNER_REMARKS.md"
MAKER_FIELDS = ("outside_reader", "outline", "made_from", "output")
CORRECTION_FIELDS = ("structural", "structure_approved")
SIZES = ("small", "full")
VERIFIER = "verifier"
LEVELS = ("full", "verifier", "reader", "maker")
# The project's check level, its answer to the Copier question check_level (records/RULES.md, section 4.6).
PROJECT_LEVEL = "full"
# Rule 12: the fixed roles each check level does not run.
LEFT_OUT = {"full": (), "verifier": (READER, "delta check"), "reader": CHECK_ROLES, "maker": CHECK_ROLES + (READER,)}
READER_LEVELS = ("full", "reader")
READER_FIELDS = ("persona", "persona_approved")
PLAIN = "--plain"
DETECT_CODES = pathlib.Path(__file__).resolve().parent / "detect_codes.py"
BRIEF_WORD = re.compile(r"^\s*brief\s*[:\u2013\u2014-]\s*", re.I)   # "Brief:" before a brief's title
NAME = re.compile(r"^name:[ \t]*['\"]?([\w.-]+)['\"]?[ \t]*$", re.M)
USAGE = f"usage: python3 tools/check_plan.py {paths.work()}/<task>/PLAN_<task>.json [--approved | --plain]"
# A path written in a text: path characters ending in an extension.
PATH_WORD = re.compile(r"[\w.~/\\-]*[\w-]\.[A-Za-z]\w*")
# File names too common to be read as a source when they stand alone (rule 3).
COMMON_NAMES = frozenset((
    "readme", "index", "notes", "note", "summary", "draft", "report", "main", "todo", "changelog", "license",
    "contributing", "output", "input", "source", "plan", "docs", "document", "guide", "overview", "intro",
    "introduction", "spec", "text", "data", "test", "tests", "config", "settings", "state", "rules", "agents",
    "claude", "skill", "brief", "record", "result", "results"))
BARE_MIN = 4
# Rule 11: a check's size, on a line of its own; a bullet or quote mark, bold or code marks allowed around the words; a numbered mark is not.
CHECK_SIZE = re.compile(r"^[\s>*_`#-]*check size[*_`]*\s*:[\s*_`]*(small|full)\b", re.I | re.M)
# What a reader's brief must not name (rule 3), besides its maker's made_from paths.
NOT_FOR_READERS = (
    ("another brief", re.compile(r"(?<![\w-])BRIEF_[\w.-]*?\.md(?![\w-]|\.\w)")),
    ("a report", re.compile(r"(?<![\w.-])(?:[\w.~-]+/)*reports/[\w.-]+|(?<![\w-])(?:VERIFY|REVIEW|BUILD)_[\w.-]*?\.md"
                            r"(?![\w-]|\.\w)")),
    ("a job record", re.compile(r"(?<![\w-])JOB_[\w.-]*?\.md(?![\w-]|\.\w)")),
    ("the owner's remarks list", re.compile(r"(?<![\w-])OWNER_REMARKS\.md(?![\w-]|\.\w)")),
)


class BadInput(Exception):
    """A plan that cannot be read as one JSON object."""


def load_module(name, path):
    """A shared module, loaded from its file, with no bytecode written beside it."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_relaunch():
    return load_module("relaunch", RELAUNCH)


def read_only_types():
    """Claude Code's two read-only agents, from their one list in tools/check_agent_types.py."""
    return load_module("check_agent_types", AGENT_TYPES).READ_ONLY_BUILT_INS


def agent_types(root):
    """The project's agent types: the frontmatter "name" of each .claude/agents/*.md."""
    types = set()
    for path in sorted((root / ".claude" / "agents").glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if text.startswith("---"):
            head = text.split("---", 2)[1] if text.count("---") >= 2 else ""
            m = NAME.search(head)
            if m:
                types.add(m.group(1))
    return types


def no_repeats(pairs):
    keys = [k for k, _ in pairs]
    repeated = sorted({k for k in keys if keys.count(k) > 1})
    if repeated:
        raise BadInput("a key repeated inside one object: " + ", ".join(repeated))
    return dict(pairs)


def read_plan(path):
    """The plan as a dict; raises BadInput when it cannot be read as one JSON object."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh, object_pairs_hook=no_repeats)
    except OSError as e:
        raise BadInput(f"{path} cannot be read ({e.strerror or e})")
    except UnicodeDecodeError as e:
        raise BadInput(f"{path} is not UTF-8 text ({e})")
    except ValueError as e:
        raise BadInput(f"{path} is not JSON ({e})")
    if not isinstance(data, dict):
        raise BadInput(f"{path} is not a JSON object")
    return data


def is_text(v):
    return isinstance(v, str) and v.strip() != ""


def show(v):
    return json.dumps(v, ensure_ascii=False)


def role_of(a):
    role = a.get("role") if isinstance(a, dict) else None
    return role.strip().lower() if isinstance(role, str) else ""


def is_maker(role):
    return bool(role) and role not in CHECK_ROLES + (READER, CORRECTION)


def has_outside_reader(a):
    """The maker's document is read outside the pipeline: outside_reader is a text, not "none"."""
    v = a.get("outside_reader")
    return is_text(v) and v.strip().lower() != NO_READER


def sources(a):
    """The maker's made_from paths, when made_from is a list of texts; else []."""
    v = a.get("made_from")
    if isinstance(v, list) and all(is_text(p) for p in v):
        return [p.strip() for p in v]
    return []


def norm(path):
    """A path made comparable: '\\' read as '/', './' and 'x/../' folded, leading '../' set aside."""
    p = posixpath.normpath(path.strip().replace("\\", "/"))
    while p.startswith("../"):
        p = p[3:]
    return p


def distinctive(name):
    """A file name that, alone, points to one file: its stem has BARE_MIN characters and is not common."""
    stem = name.split(".", 1)[0].lower()
    return len(stem) >= BARE_MIN and stem not in COMMON_NAMES


def refers_to(written, path, bare):
    """A path written in a text refers to `path` (see "names" in the docstring)."""
    w, p = norm(written), norm(path)
    if w == p or w.endswith("/" + p):
        return True
    if "/" in w:
        return p.endswith("/" + w)
    return bare and w == posixpath.basename(p) and distinctive(w)


def names(text, path, bare=False):
    """The text names the path; with `bare`, also by its file name alone when that is distinctive."""
    return any(refers_to(m.group(0), path, bare) for m in PATH_WORD.finditer(text))


class Result:
    """The outcome of a check: its lines, its reasons, and each brief's agent type."""

    def __init__(self):
        self.lines, self.reasons = [], []
        self.types = {}          # resolved brief path -> agent_type, for the agents that pass
        self.briefs = {}         # agent number -> resolved brief path, for a brief of this task folder

    @property
    def ok(self):
        return not self.reasons


def check(path, approved=False, launching=None):
    """Checks the plan at `path`; returns a Result. Raises BadInput when it cannot be read.

    `launching`: None for the full check (every brief written); otherwise the resolved
    briefs a launch names, which alone must be written.
    """
    path = pathlib.Path(path)
    data = read_plan(path)
    res = Result()
    folder = path.resolve().parent
    work = paths.work()
    depth = len(pathlib.PurePosixPath(work).parts)   # the root is this many folders above the task folder's parent
    root = folder.parents[depth] if len(folder.parents) > depth else folder.parent
    relaunch = load_relaunch()
    types = agent_types(root)

    task = data.get("task")
    if not is_text(task):
        res.reasons.append(f"plan: field 'task' is {show(task) if 'task' in data else 'missing'}, not a text")
        task = None
    elif folder.parent != root / work or folder.name != task or path.name != f"PLAN_{task}.json":
        res.reasons.append(f"plan: field 'task' is {show(task)}, but the plan is {path}; it belongs at "
                           f"{work}/{task}/PLAN_{task}.json")
        task = None

    if "approved" not in data:
        res.reasons.append("plan: field 'approved' missing; it holds the owner's words of approval, "
                           "or \"\" until the owner approves")
    elif not isinstance(data["approved"], str):
        res.reasons.append(f"plan: field 'approved' is {show(data['approved'])}, not a text")
    elif approved and not data["approved"].strip():
        res.reasons.append("plan: not approved: field 'approved' is empty. Show the plan to the owner, and once "
                           "they approve it on the approval card, the hook after the card writes their answer in 'approved' "
                           "(rule 16)")

    if not is_text(data.get("cost")):
        res.reasons.append(f"plan: field 'cost' is {show(data['cost']) if 'cost' in data else 'missing'}, "
                           "not a text; state the job's expected cost")

    mode = data.get("mode", "full")
    if mode not in ("full", "quick"):
        res.reasons.append(f"plan: field 'mode' is {show(mode)}, not \"full\" or \"quick\"")
    quick = mode == "quick"
    if quick:
        res.lines.append("mode quick: the maker and correction rules (1 to 7) and the write rules (9, 10) are not run")
    level = level_of(res, data)

    if not types:
        res.reasons.append(f"plan: no agent type found in {root / '.claude' / 'agents'} (no file *.md with a "
                           "frontmatter 'name')")

    agents = data.get("agents")
    if not isinstance(agents, list) or not agents:
        res.reasons.append(f"plan: field 'agents' is {show(agents) if 'agents' in data else 'missing'}, "
                           "not a list of agents that is not empty")
        agents = []
    seen = {}
    for i, a in enumerate(agents, 1):
        check_agent(res, i, a, task, root, types, relaunch, seen, launching, agents, quick, level)
    check_sizes(res, agents)
    if level is not None:
        check_left_out(res, agents, level)
    if not quick:
        check_documents(res, agents, level)
        check_parallel(res, agents)
    check_owner_words(res, data, agents)
    if approved:
        res.reasons += approval_reasons(data)
    if "decisions" in data:
        found = load_module("lean_check", LEAN_CHECK).plan_decisions(data["decisions"])
        n = len(data["decisions"]) if isinstance(data["decisions"], list) else 0
        res.lines.append(f"decisions ({n}): {'FAIL' if found else 'PASS'}")
        res.reasons += found
    return res


# --- the owner's line, the codes, and the approval's fingerprint (rules 14 to 16) -----------------

PLAN_PARTS = ("task", "goal", "done_when", "cost", "mode", "check_level")
DECISION_PARTS = ("decision", "lean", "strongest_other", "reason")
OWNER_ANSWERS = ("outline", "persona_approved", "structure_approved", TYPE_APPROVED)
APPROVE = re.compile(r"^\s*approve", re.I)
COST_LENGTH = "cost_length"   # an approval's length of the cost's text (record_approval(), part_added())
GOAL_LENGTH = "goal_length"   # and of the goal's text


def canon(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def approved_parts(data):
    """{part name: its canonical JSON} of the fields the owner approves (rule 16)."""
    parts = {k: canon(data[k]) for k in PLAN_PARTS if k in data}
    agents = data.get("agents") if isinstance(data.get("agents"), list) else []
    for i, a in enumerate(agents, 1):
        kept = {k: v for k, v in a.items() if k not in OWNER_ANSWERS} if isinstance(a, dict) else a
        parts[f"agent {i}"] = canon(kept)
    decisions = data.get("decisions") if isinstance(data.get("decisions"), list) else []
    for i, d in enumerate(decisions, 1):
        parts[f"decision {i}"] = canon({k: d.get(k) for k in DECISION_PARTS} if isinstance(d, dict) else d)
    return parts


def digest(text, n):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


def fingerprint(data):
    """The plan's fingerprint: 8 hexadecimal digits (rule 16)."""
    return digest(canon(approved_parts(data)), 8)


def part_digests(data):
    return {k: digest(v, 12) for k, v in approved_parts(data).items()}


def part_changes(parts, data):
    """(changed, removed) since an approval whose part digests are `parts` (record_approval()): the
    names of the parts of the plan whose digest differs or is new, and the names of the parts in
    `parts` that the plan has no more."""
    after = part_digests(data)
    return [k for k in after if parts.get(k) != after[k]], [k for k in parts if k not in after]


def check_owner_words(res, data, agents):
    """Rules 14 and 15."""
    for i, a in enumerate(agents, 1):
        if not isinstance(a, dict):
            continue
        s = a.get("summary")
        if not is_text(s) or "\n" in s.strip():
            res.reasons.append(f"{who(i, a)}: field 'summary' is {show(s) if 'summary' in a else 'missing'}: "
                               "one line for the owner, in plain words, saying what the agent does (rule 14)")
    texts = [(k, data[k]) for k in ("goal", "cost") if is_text(data.get(k))]
    for i, d in enumerate(data.get("decisions") if isinstance(data.get("decisions"), list) else [], 1):
        if isinstance(d, dict):
            texts += [(f"decision {i}, {k}", d[k]) for k in DECISION_PARTS if is_text(d.get(k))]
    texts += [(f"{who(i, a)}, summary", a["summary"]) for i, a in enumerate(agents, 1)
              if isinstance(a, dict) and is_text(a.get("summary"))]
    if not texts:
        return
    if not DETECT_CODES.is_file():
        res.reasons.append(f"plan: the code detector {DETECT_CODES.name} is missing, so rule 15 cannot run")
        return
    scan = load_module("detect_codes", DETECT_CODES).scan
    for field, text in texts:
        for kind, token, _ in scan(text):
            res.reasons.append(f"plan: {field}: the code {token} ({kind}) is in what the owner reads; say what it "
                               "is in plain words (rule 15)")


def approval_reasons(data):
    """Rule 16: why the owner's recorded approvals do not cover the plan as it is now; [] when one does."""
    now = fingerprint(data)
    approvals = [x for x in data.get("approvals") or [] if isinstance(x, dict)] \
        if isinstance(data.get("approvals"), list) else []
    if any(x.get("fingerprint") == now for x in approvals):
        return []
    if not approvals:
        return [f"plan: no approval of the owner is recorded for the plan's fingerprint {now} (rule 16). Print the "
                "plan (--plain), end a turn with it as plain text, and in a later turn put its approval to the "
                "owner on a card whose question carries the fingerprint; "
                "the hook after the card records the answer"]
    last = approvals[-1]
    changed, removed = part_changes(last.get("parts") if isinstance(last.get("parts"), dict) else {}, data)
    changed += [f"{k} (removed)" for k in removed]
    return [f"plan: the plan changed after the owner approved it (its fingerprint is {now}; the last approved is "
            f"{last.get('fingerprint')}): changed: {', '.join(changed) or 'the parts cannot be compared'} (rule 16). "
            "Print the plan again (--plain), end a turn with it as plain text, and in a later turn put the change to "
            "the owner on a card that carries the new fingerprint"]


def record_approval(path, answer, when):
    """Appends the owner's approval of the plan at `path`, as it is now, and adds their answer to
    "approved", after the words already there; returns the fingerprint. The hook after the card calls
    it (rule 16)."""
    path = pathlib.Path(path)
    data = read_plan(path)
    entry = {"fingerprint": fingerprint(data), "parts": part_digests(data)}
    for key, length in (("cost", COST_LENGTH), ("goal", GOAL_LENGTH)):
        if isinstance(data.get(key), str):
            entry[length] = len(data[key])   # the printout's part_added() reads it
    entry.update(answer=answer, time=when)
    old = data.get("approvals") if isinstance(data.get("approvals"), list) else []
    data["approvals"] = old + [entry]
    before = data.get("approved").strip() if isinstance(data.get("approved"), str) else ""
    data["approved"] = before if answer in before else f"{before} / {answer}" if before else answer
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return entry["fingerprint"]


def report_of(a):
    """The report an agent writes: the first of its writes in a folder reports/; None when it names none."""
    for p in write_paths(a.get("writes")) if isinstance(a, dict) else []:
        if "/reports/" in f"/{p}":
            return p
    return None


def level_of(res, data):
    """The plan's check level: its field check_level, or the project's; None when it is not a level."""
    named = "check_level" in data
    level = data["check_level"] if named else PROJECT_LEVEL
    if level not in LEVELS:
        if named:
            res.reasons.append(f"plan: field 'check_level' is {show(level)}, not one of "
                               f"{', '.join(map(show, LEVELS))}")
        else:
            res.reasons.append(f"tools/check_plan.py: the project's check level, PROJECT_LEVEL, is {show(level)}, "
                               f"not one of {', '.join(map(show, LEVELS))}: the project's answer to the Copier "
                               "question check_level belongs there")
        return None
    if not named:
        res.lines.append(f"check level {level}: the project's")
    elif level == PROJECT_LEVEL:
        res.lines.append(f"check level {level}: named by the plan; the project's")
    else:
        res.lines.append(f"check level {level}: named by the plan; the project's is {PROJECT_LEVEL}, so "
                         "'approved' quotes the owner's word for this one")
    return level


def check_left_out(res, agents, level):
    """Rule 12: the plan runs only the agents of its check level."""
    found = 0
    for i, a in enumerate(agents, 1):
        if isinstance(a, dict) and role_of(a) in LEFT_OUT[level]:
            found += 1
            res.reasons.append(
                f"{who(i, a)}: the plan's check level is {show(level)}, which runs no {role_of(a)} "
                "(records/RULES.md, section 4.6). Take the agent out of the plan; or, with the owner's word for "
                "this job, set 'check_level' to a level that runs it and quote their word in 'approved'")
    res.lines.append(f"only the agents of the check level {level}: {'FAIL' if found else 'PASS'}")


def plural(n):
    return "" if n == 1 else "s"


def who(i, a):
    return f"agent {i} ({a.get('role')})"


def groups(agents):
    """Each maker with the checks, readers and corrections listed after it, up to the next maker."""
    out = []
    for i, a in enumerate(agents, 1):
        if not isinstance(a, dict):
            continue
        role = role_of(a)
        if is_maker(role):
            out.append({"maker": (i, a), "checks": [], "readers": [], "corrections": []})
        elif out and role in CHECK_ROLES:
            out[-1]["checks"].append((i, a))
        elif out and role == READER:
            out[-1]["readers"].append((i, a))
        elif out and role == CORRECTION:
            out[-1]["corrections"].append((i, a))
    return out


def brief_text(res, i):
    """The text of agent i's brief, or None when the brief is not a valid path or not written yet."""
    p = res.briefs.get(i)
    if p is None or not p.is_file():
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def check_sizes(res, agents):
    """Rule 11: each check's brief, when written, holds the line Check size: with its plan entry's size."""
    for i, a in enumerate(agents, 1):
        if not isinstance(a, dict) or role_of(a) not in CHECK_ROLES:
            continue
        text = brief_text(res, i)
        if text is None:
            continue
        said = sorted({m.group(1).lower() for m in CHECK_SIZE.finditer(text)})
        size = a.get("size")
        if not said:
            res.reasons.append(
                f"{who(i, a)}: the brief {a.get('brief')} has no line \"Check size: small\" or \"Check size: "
                "full\". Give the check's size and its reason in one line (the coordinator skill, section 5.3, "
                "item 3)")
        elif size in SIZES and said != [size]:
            res.reasons.append(
                f"{who(i, a)}: the brief {a.get('brief')} says \"Check size: {' and '.join(said)}\", but the "
                f"plan gives the check the size {show(size)}. Make the two agree")


def check_documents(res, agents, level):
    """Rules 2 to 5: each document's readers (at the levels that run a reader), and what each brief names."""
    makers = {}
    for g in groups(agents):
        for j, _ in g["readers"]:
            makers[j] = g["maker"][1]
        i, a = g["maker"]
        text = brief_text(res, i)
        if has_outside_reader(a):
            checks, readers = len(g["checks"]), len(g["readers"])
            missing = max(1, checks) - readers if level in READER_LEVELS else 0
            if missing > 0:
                listed = ", ".join(f"agent {j}" for j, _ in g["checks"]) or "none"
                res.reasons.append(
                    f"plan: {who(i, a)} writes for an outside reader, {show(a['outside_reader'])}; its document has "
                    f"{checks} check{plural(checks)} ({listed}) but {readers} reader{plural(readers)} listed after it. "
                    f"Add {missing} agent{plural(missing)} with the role \"{READER}\", on \"{READER_TYPE}\", with a "
                    f"brief of {'its' if missing == 1 else 'their'} own, after the writer and before the next writer: "
                    "one reader per check, and at least one")
            for j, b in [(i, a)] + g["checks"]:
                t = text if j == i else brief_text(res, j)
                if t is not None and not re.search(r"(?<![\w-])%s(?![\w-]|\.\w)" % re.escape(REMARKS), t):
                    res.reasons.append(
                        f"{who(j, b)}: the brief {b.get('brief')} does not name {REMARKS}, the "
                        f"list of the owner's earlier remarks (made by tools/list_owner_remarks.py), though "
                        f"{who(i, a)} writes for {show(a['outside_reader'])}. Give it the list as an input")
        for path in sources(a):
            for j, b in [(i, a)] + [c for c in g["checks"] if role_of(c[1]) in SOURCE_CHECKS]:
                t = text if j == i else brief_text(res, j)
                if t is not None and not names(t, path):
                    res.reasons.append(
                        f"{who(j, b)}: the brief {b.get('brief')} does not name {path}, a "
                        f"source in the 'made_from' of {who(i, a)}. Name each source the document is made from")
    for i, a in enumerate(agents, 1):
        if isinstance(a, dict) and role_of(a) == READER:
            text = brief_text(res, i)
            if text is None:
                continue
            own = pathlib.PurePosixPath(a["brief"]).name if is_text(a.get("brief")) else None
            report = write_paths(a.get("writes")) or []   # its own report, which its brief names
            found = [f"a source of the document, {p}" for p in sources(makers.get(i, {})) if names(text, p, bare=True)]
            for what, pattern in NOT_FOR_READERS:
                hits = sorted(h for h in {m.group(0) for m in pattern.finditer(text)} - {own}
                              if not (len(report) == 1 and refers_to(h, report[0], bare=True)))
                found += [f"{what}, {h}" for h in hits]
            if found:
                res.reasons.append(
                    f"{who(i, a)}: the brief {a.get('brief')} names " + "; ".join(found) +
                    ". A reader gets only what its outside reader has: the document and the reader's own task. "
                    "Take these out of its brief")


def check_agent(res, i, a, task, root, types, relaunch, seen, launching, agents=(), quick=False, level=None):
    where = f"agent {i}"
    if not isinstance(a, dict):
        res.reasons.append(f"{where}: {show(a)} is not a JSON object")
        res.lines.append(f"{where}: FAIL")
        return
    before = len(res.reasons)

    def fail(text):
        res.reasons.append(f"{where} ({role.strip() or '?'}): {text}")

    role = a.get("role")
    if not is_text(role):
        role = ""
        fail(f"field 'role' is {show(a.get('role')) if 'role' in a else 'missing'}, not a text")
    low = role.strip().lower()
    is_check = low in CHECK_ROLES
    is_reader = low == READER
    is_correction = low == CORRECTION
    maker = is_maker(low)

    kind = a.get("agent_type")
    if isinstance(kind, str) and kind in types and TYPE_APPROVED in a:
        fail(f"field '{TYPE_APPROVED}' is set, but {show(kind)} is one of the project's agent types; only an agent "
             "on a type built into Claude Code has it")
    if isinstance(kind, str) and kind.strip() and kind not in types and kind in read_only_types():
        fail(f"field 'agent_type' is {show(kind)}, one of Claude Code's two read-only agents, which run with no "
             "plan, no brief and no report: take it out of the plan, and launch it with no brief")
        kind = None
    elif not isinstance(kind, str) or not kind.strip() or (kind not in types and not is_text(a.get(TYPE_APPROVED))):
        fail(f"field 'agent_type' is {show(kind) if 'agent_type' in a else 'missing'}, not one of the "
             f"project's agent types ({', '.join(sorted(types)) or 'none found'})"
             + (f". A type built into Claude Code runs only where the owner named it for this task: quote their "
                f"words in the field '{TYPE_APPROVED}'" if isinstance(kind, str) and kind.strip() else ""))
        kind = None
    elif kind == VERIFIER and role and not is_check:
        fail(f"the agent type \"{VERIFIER}\" cannot edit, so it takes a check's role "
             f"({', '.join(CHECK_ROLES)}), not {show(role)}")
    if is_reader and kind is not None and kind != READER_TYPE:
        fail(f"a reader runs on the agent type \"{READER_TYPE}\", not {show(kind)}")
    if is_correction and kind is not None and kind != CORRECTION_TYPE:
        fail(f"a correction runs on the agent type \"{CORRECTION_TYPE}\" (the writer resumed, or a new writer), "
             f"not {show(kind)}")

    # A reader's persona (rule 13), in both modes.
    if role and not is_reader:
        for key in READER_FIELDS:
            if key in a:
                fail(f"field '{key}' is set, but the role {show(role)} is not \"{READER}\"; only a reader's entry "
                     "has it")
    if is_reader and level in READER_LEVELS:
        if not is_text(a.get("persona")):
            fail(f"field 'persona' is {show(a['persona']) if 'persona' in a else 'missing'}: name who the reader is "
                 "and what they do with the document, e.g., \"a junior engineer carrying out the steps\". Put it to "
                 "the owner as a question while planning, with the writer's outside_reader as the default")
        if not is_text(a.get("persona_approved")):
            fail("field 'persona_approved' is "
                 f"{show(a['persona_approved']) if 'persona_approved' in a else 'missing'}: quote the owner's "
                 "answer to the reader's persona")

    # A maker's fields (rules 1, 4 and 6); not in quick mode.
    if role and not maker and not quick:
        for key in MAKER_FIELDS:
            if key in a:
                fail(f"field '{key}' is set, but the role {show(role)} is a check's, a reader's or a correction's; "
                     "only a writer's or another maker's entry has it")
    if maker and not quick:
        if "outside_reader" not in a:
            fail("field 'outside_reader' missing: name who reads the document outside the pipeline, e.g., "
                 f"\"the owner\", or \"{NO_READER}\" for text only the pipeline reads")
        elif not is_text(a["outside_reader"]):
            fail(f"field 'outside_reader' is {show(a['outside_reader'])}, not a text naming who reads the document, "
                 f"or \"{NO_READER}\"")
        if has_outside_reader(a):
            outline = a.get("outline")
            if not is_text(outline):
                fail(f"field 'outline' is {show(outline) if 'outline' in a else 'missing'}: a document for "
                     f"{show(a['outside_reader'])} has its outline approved first. Quote the owner's words approving "
                     f"the outline, or write \"{SHAPE_RULED} <where the owner ruled it>\"")
            elif outline.strip().lower().startswith(SHAPE_RULED) and not outline.strip()[len(SHAPE_RULED):].strip():
                fail(f"field 'outline' is {show(outline)}: say where the owner ruled the document's shape, after "
                     f"\"{SHAPE_RULED}\"")
        elif "outline" in a and not is_text(a["outline"]):
            fail(f"field 'outline' is {show(a['outline'])}, not a text")
        if has_outside_reader(a) and "made_from" not in a:
            fail(f"field 'made_from' missing: a document for {show(a['outside_reader'])} lists the texts it is made "
                 "from, or [] when it is made from no other text")
        check_sources(a, fail)

    # A correction's fields (rule 7); not in quick mode.
    if role and not is_correction and not quick:
        for key in CORRECTION_FIELDS:
            if key in a:
                fail(f"field '{key}' is set, but the role {show(role)} is not \"{CORRECTION}\"; only a "
                     "correction's entry has it")
    if is_correction and not quick:
        structural = a.get("structural")
        if not isinstance(structural, bool):
            fail(f"field 'structural' is {show(structural) if 'structural' in a else 'missing'}, not true or false: "
                 "true when the correction merges, cuts, adds or reorders parts of the document, false otherwise")
        elif structural and not is_text(a.get("structure_approved")):
            fail(f"field 'structure_approved' is "
                 f"{show(a['structure_approved']) if 'structure_approved' in a else 'missing'}: a structural "
                 "correction goes to the owner first. Quote the owner's words approving the new structure")

    if is_check:
        size = a.get("size")
        if size not in SIZES:
            fail(f"a check states its size: field 'size' is {show(size) if 'size' in a else 'missing'}, "
                 f"not one of {', '.join(show(s) for s in SIZES)}")
        elif low == "small check" and size != "small":
            fail(f"a small check has the size \"small\", not {show(size)}")
        if not is_text(a.get("size_reason")):
            fail("a check states why its size: field 'size_reason' is "
                 f"{show(a['size_reason']) if 'size_reason' in a else 'missing'}, not a text")
    elif role:
        for key in ("size", "size_reason"):
            if key in a:
                fail(f"field '{key}' is set, but the role {show(role)} is not a check's "
                     f"({', '.join(CHECK_ROLES)}); only a check states a size")

    brief = a.get("brief")
    resolved = None
    if not is_text(brief):
        fail(f"field 'brief' is {show(brief) if 'brief' in a else 'missing'}, not a path")
    elif task is not None:
        below = paths.in_work(brief)
        if not (relaunch.BRIEF.fullmatch(brief) and below and len(below) == 3 and below[:2] == (task, "briefs")):
            fail(f"field 'brief' is {show(brief)}, not a brief of this task folder "
                 f"({paths.work()}/{task}/briefs/BRIEF_<name>.md, letters, digits, '.', '_' and '-' only)")
        else:
            resolved = (root / brief).resolve()
            if resolved in seen:
                fail(f"the brief {brief} is already named by {seen[resolved]}; a brief has one agent")
                resolved = None
            else:
                seen[resolved] = where
                res.briefs[i] = resolved
                needed = launching is None or resolved in launching
                if needed and not resolved.is_file():
                    fail(f"the brief {brief} does not exist; write it before its agent is launched")

    if not quick:
        check_writes(a, i, is_check or is_reader, agents, fail)

    ok = len(res.reasons) == before
    if ok and resolved is not None and kind is not None:
        res.types[resolved] = kind
    size = f", size {a.get('size')}" if is_check and a.get("size") in SIZES else ""
    if is_text(a.get("outside_reader")):
        size += f", for {show(a['outside_reader'])}"
    elif is_reader and is_text(a.get("persona")):
        size += f", as {show(a['persona'])}"
    res.lines.append(f"{where} ({role or '?'}, {kind or '?'}{size}, {brief if is_text(brief) else '?'}): "
                     f"{'PASS' if ok else 'FAIL'}")


def write_path(v):
    """A path of 'writes', normalised; None when it is not a path inside the repository."""
    if not is_text(v):
        return None
    p = posixpath.normpath(v.strip().replace("\\", "/"))
    if p == "." or p.startswith("/") or p == ".." or p.startswith("../") or re.match(r"[A-Za-z]:", p):
        return None
    return p


def write_paths(v):
    """The paths of a 'writes' list, normalised; None when it is not a list, not empty, of paths."""
    if not isinstance(v, list) or not v:
        return None
    out = [write_path(p) for p in v]
    return None if None in out else out


def inner(p, q):
    """The file two written paths share: the inner one when one is the other or inside it; else None."""
    if p == q or p.startswith(q + "/"):
        return p
    if q.startswith(p + "/"):
        return q
    return None


def brief_key(v):
    return norm(v) if is_text(v) else None


def waits(i, a, agents):
    """The positions agent i lists in 'after'; None when the field is not a list of other agents of the plan."""
    v = a.get("after", [])
    if not isinstance(v, list):
        return None
    out = []
    for ref in v:
        if isinstance(ref, int) and not isinstance(ref, bool):
            n = ref
        elif is_text(ref):
            found = [j for j, b in enumerate(agents, 1)
                     if isinstance(b, dict) and brief_key(b.get("brief")) == norm(ref)]
            if not found:
                return None
            n = found[0]
        else:
            return None
        if not 1 <= n <= len(agents) or n == i:
            return None
        out.append(n)
    return out


def waits_all(agents):
    """{position: the positions it waits for, directly or through others}; an 'after' that cannot be read counts
    as no wait (check_writes() names it)."""
    direct = {i: set((waits(i, a, agents) or []) if isinstance(a, dict) else []) for i, a in enumerate(agents, 1)}
    out = {}
    for i in direct:
        seen, todo = set(), list(direct[i])
        while todo:
            j = todo.pop()
            if j not in seen:
                seen.add(j)
                todo += direct.get(j, ())
        out[i] = seen
    return out


def cycles(agents):
    """The positions of the agents that wait for themselves through 'after', in order; [] when none (rule 9)."""
    return [i for i, w in waits_all(agents).items() if i in w]


def order(agents, done=()):
    """The positions of the agents not in `done`: each after the agents it waits for, otherwise in the plan's
    order; the agents of a cycle, and those that wait for them, last, in the plan's order."""
    before = waits_all(agents)
    out, rest = [], [i for i in range(1, len(agents) + 1) if i not in done]
    while rest:
        ready = next((i for i in rest if not (before[i] - {i}) & set(rest)), None)
        if ready is None:
            return out + rest
        out.append(ready)
        rest.remove(ready)
    return out


def can_start(agents, done):
    """The positions of the agents not finished whose waits, direct or through others, are all finished."""
    before = waits_all(agents)
    return [i for i in range(1, len(agents) + 1) if i not in done and i not in before[i] and before[i] <= set(done)]


def can_start_line(agents, done):
    """The printout's line "Can start now:", which the approval card quotes."""
    ready = can_start(agents, done)
    if ready:
        named = [f"{n} ({role_words(agents[n - 1])})" for n in ready]
        return f"Can start now: agent{plural(len(ready))} {series(named)}."
    if len(set(done)) >= len(agents):
        return "Can start now: none, since every agent is finished."
    return "Can start now: none, since each agent left waits for another that is not finished."


def item_groups(items):
    """Rule 10: the items' numbers, in groups that write nothing in common (see the docstring)."""
    parent = list(range(len(items)))

    def top(k):
        while parent[k] != k:
            k = parent[k]
        return k
    for k in range(len(items)):
        for m in range(k + 1, len(items)):
            if any(inner(p, q) for p in items[k] for q in items[m]):
                parent[top(m)] = top(k)
    groups = {}
    for k in range(len(items)):
        groups.setdefault(top(k), []).append(k + 1)
    return list(groups.values())


def check_writes(a, i, one_report, agents, fail):
    """The form of 'writes', 'after', 'items' and 'bundled_because' on one agent, and rule 10."""
    if "writes" not in a:
        if one_report:
            fail("field 'writes' is missing: list the one report this agent writes, e.g., "
                 f"[\"{paths.work()}/<task>/reports/VERIFY_<name>.md\"]")
        else:
            fail("field 'writes' is missing: list the files or folders this agent writes, e.g., "
                 "[\"tools/x.py\", \"tests/test_x.py\"]")
        own = None
    else:
        own = write_paths(a["writes"])
        if own is None:
            fail(f"field 'writes' is {show(a['writes'])}, not a list, not empty, of paths from the repository's root "
                 "(not \".\", not absolute, not above the root)")
        elif one_report and len(own) != 1:
            fail(f"field 'writes' lists {len(own)} paths; a check or a reader writes one report, and lists it alone")
    if "after" in a and waits(i, a, agents) is None:
        fail(f"field 'after' is {show(a['after'])}, not a list of the agents it waits for, each another agent of "
             "the plan, named by its position (1 for the first) or by its brief's path")
    if "bundled_because" in a and not is_text(a["bundled_because"]):
        fail(f"field 'bundled_because' is {show(a['bundled_because'])}, not a text giving the reason")
    if "items" not in a:
        return
    items = a["items"]
    parts = [write_paths(it.get("writes")) if isinstance(it, dict) else None
             for it in items] if isinstance(items, list) else []
    if not parts or None in parts:
        fail(f"field 'items' is {show(items)}, not a list, not empty, of objects that each list their own "
             "'writes'")
        return
    if own is not None:
        for k, ps in enumerate(parts, 1):
            for p in ps:
                if not any(inner(p, w) == p for w in own):
                    fail(f"item {k} writes {p}, which is not in the agent's 'writes'; list it there too")
    groups = item_groups(parts)
    if len(groups) > 1 and not is_text(a.get("bundled_because")):
        shown = "; ".join(
            f"item{plural(len(g))} {', '.join(map(str, g))} ("
            + ", ".join(sorted({p for k in g for p in parts[k - 1]})) + ")" for g in groups)
        fail(f"its {len(parts)} items fall into {len(groups)} groups that write nothing in common: {shown}. "
             f"Split it into {len(groups)} agents, one per group, which run at the same time; or give the "
             "reason they stay in one agent in the field 'bundled_because'")


def check_parallel(res, agents):
    """Rule 9: two agents that run at the same time write no common file."""
    entries = {}
    for i, a in enumerate(agents, 1):
        if not isinstance(a, dict):
            continue
        own = write_paths(a.get("writes"))
        if own is not None:
            entries[i] = (a, own)
    before = waits_all(agents)
    looped = cycles(agents)
    if looped:
        res.reasons.append(f"plan: agents {series([str(n) for n in looped])} wait for each other through 'after', a "
                           "cycle, so none of them can start. Take one of those waits out (rule 9)")
    found = 0
    for j in sorted(entries):
        for i in sorted(entries):
            if i >= j or i in before[j] or j in before[i]:
                continue
            (a, mine), (b, theirs) = entries[i], entries[j]
            shared = sorted({f for p in mine for q in theirs for f in [inner(p, q)] if f})
            if not shared:
                continue
            found += 1
            res.reasons.append(
                f"plan: {who(i, a)} and {who(j, b)} run at the same time, and both write "
                + ", ".join(shared) + ". Two agents that run at the same time never write the same file: if "
                f"agent {j} must wait, add {i} to its 'after'; otherwise give each file to one agent")
    res.lines.append(f"no common file between agents that run at the same time: {'FAIL' if found else 'PASS'}")


def check_sources(a, fail):
    """Rule 4's form: made_from is a list of paths, with the output, and no path is an earlier version of it."""
    if "made_from" not in a:
        if "output" in a and not is_text(a["output"]):
            fail(f"field 'output' is {show(a['output'])}, not a path")
        return
    made = a["made_from"]
    if not isinstance(made, list) or not all(is_text(p) for p in made):
        fail(f"field 'made_from' is {show(made)}, not a list of paths ([] when the document is made from no "
             "other text)")
        return
    output = a.get("output")
    if not made:
        if "output" in a and not is_text(output):
            fail(f"field 'output' is {show(output)}, not a path")
        return
    if not is_text(output):
        fail(f"field 'output' is {show(output) if 'output' in a else 'missing'}: with 'made_from', name the path "
             "of the document this agent writes, so that no source is an earlier version of it")
        return
    out = pathlib.PurePosixPath(norm(output))
    for p in made:
        src = pathlib.PurePosixPath(norm(p))
        if src == out:
            fail(f"'made_from' names {p}, the document's own output: a writer makes its document from its sources, "
                 "never from an earlier version of itself")
        elif src.name.lower() == out.name.lower():
            fail(f"'made_from' names {p}, a file of the output's name {out.name}: an earlier version of the "
                 "document is not a source. Name the texts it is made from")


# --- the plan in plain words (--plain) -------------------------------------------------------------

def words(v):
    """A text on one line, its white space folded; None when v is not a text with words."""
    return " ".join(v.split()) if is_text(v) else None


def end(text):
    """The text closed by a full stop, unless it already ends a sentence."""
    return text if text.endswith((".", "?", "!")) else text + "."


def quoted(v, none="none yet"):
    """The owner's words in quotation marks (kept where the plan already quotes them); `none` without words."""
    t = words(v)
    if not t:
        return none
    if len(t) > 1 and t[0] in "\"\u201c" and t[-1] in "\"\u201d":
        return t
    return f"\"{t}\""


def series(items):
    """The items in words: "1", "1 and 2", "1, 2 and 3"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def role_words(a):
    return (words(a.get("role")) if isinstance(a, dict) else None) or "no role"


def title_of(res, i):
    """What agent i does: its brief's first heading, a line "# ...", with a leading "Brief:" set aside."""
    text = brief_text(res, i)
    if text is None:
        return "its brief is not written yet"
    for line in text.splitlines():
        if line.startswith("# "):
            return words(BRIEF_WORD.sub("", line[2:])) or "its brief's title is empty"
    return "its brief has no title, a first line \"# ...\""


def level_words(data):
    """The plan's check level, with whose level it is."""
    named = "check_level" in data
    level = data["check_level"] if named else PROJECT_LEVEL
    if level not in LEVELS:
        return f"{show(level)}, which is not a check level"
    if not named:
        whose = "the project's level"
    elif level == PROJECT_LEVEL:
        whose = "the project's level, named in the plan"
    else:
        whose = f"for this job only; the project's level is {PROJECT_LEVEL}"
    return f"{level}, {whose} (`records/RULES.md`, section 4.6, says which checks each level runs)"


def agent_words(res, i, a, agents, quick, mark=None):
    """One agent of the plan in plain words, in full: one item of a numbered list. With mark, "changed" or
    "added", its head says that it changed, or was added, since the owner's last approval."""
    if not isinstance(a, dict):
        return f"{i}. An entry that is not an agent."
    role = role_of(a)
    head = f"{i}. {role_words(a)}, on {words(a.get('agent_type')) or 'no agent type'}"
    if role in (VERIFIER, "delta check") and a.get("size") in SIZES:
        head += f", a {a['size']} check"
    if mark:
        head += f" ({mark} since your last approval)"
    out = [f"{head}: {end(words(a.get('summary')) or title_of(res, i))}"]
    if TYPE_APPROVED in a:
        out.append(f"It runs on a type built into Claude Code, which you named: {quoted(a.get(TYPE_APPROVED))}.")
    if "after" in a or not quick:
        after = waits(i, a, agents)
        if after is None:
            out.append("What it waits for cannot be read.")
        elif not after:
            out.append("It waits for no other agent.")
        else:
            named = [f"{n} ({role_words(agents[n - 1])})" for n in after]
            out.append(f"It waits for agent{plural(len(after))} {series(named)}.")
    if is_maker(role) and not quick and has_outside_reader(a):
        out.append(f"Its document's reader: {end(words(a['outside_reader']))}")
        outline = words(a.get("outline"))
        if outline and outline.lower().startswith(SHAPE_RULED):
            out.append(f"You ruled its shape already: {end(outline[len(SHAPE_RULED):].strip() or 'where is not said')}")
        else:
            out.append(f"Your answer on its outline: {quoted(outline)}.")
    elif role == READER:
        persona = words(a.get("persona"))
        if persona:
            out.append(f"It reads the document as {end(persona)} "
                       f"Your answer on that: {quoted(a.get('persona_approved'))}.")
        else:
            out.append("Who it reads as: not asked yet.")
    elif role == CORRECTION and not quick and a.get("structural") is True:
        out.append(f"It changes the document's structure. Your answer on that: {quoted(a.get('structure_approved'))}.")
    brief = words(a.get("brief"))
    if brief and "`" not in brief and ("/" in brief or brief.endswith(".md")):
        out.append(f"Brief: `{brief}`.")
    return " ".join(out)


def decision_words(d, unchanged=False):
    """One entry of decisions in plain words: one item of a list. With unchanged, its decision alone,
    marked unchanged since the owner's last approval."""
    if not isinstance(d, dict):
        return "- An entry that is not a decision."
    out = [end(words(d.get("decision")) or "A decision with no words")]
    if unchanged:
        return f"- {out[0]} Lean, strongest other and why: {UNCHANGED}."
    for label, key in (("Lean", "lean"), ("Strongest other", "strongest_other"), ("Why", "reason")):
        out.append(f"{label}: {end(words(d.get(key)) or 'none given')}")
    return "- " + " ".join(out)


def ruled(d):
    """Whether an entry of decisions holds the owner's answer in "ruled"."""
    return isinstance(d, dict) and bool(words(d.get("ruled")))


def finished(path, data):
    """The positions of the agents whose report, the first of their writes in a folder reports/, is a file of the
    project (decision 38: read from their report files)."""
    agents = data.get("agents") if isinstance(data.get("agents"), list) else []
    root = pathlib.Path(path).resolve().parent.parents[len(pathlib.PurePosixPath(paths.work()).parts)]
    return [i for i, a in enumerate(agents, 1) if report_of(a) and (root / report_of(a)).is_file()]


def start_line(path):
    """The line "Can start now:" of the plan at `path`, as its printout gives it. Raises BadInput."""
    data = read_plan(path)
    agents = data.get("agents") if isinstance(data.get("agents"), list) else []
    return can_start_line(agents, finished(path, data))


def plan_of(fp, root=ROOT):
    """The plan of the work folder whose fingerprint is `fp` now, or None (the hooks on an approval card)."""
    for path in sorted((pathlib.Path(root) / paths.work()).glob("*/PLAN_*.json")):
        try:
            if fingerprint(read_plan(path)) == fp:
                return path
        except Exception:
            continue
    return None


UNCHANGED = "unchanged since your last approval"
PART_WORDS = {"task": "the task's name", "goal": "the goal", "done_when": "the line on when the job is done",
              "cost": "the cost", "mode": "the mode", "check_level": "the check level"}


def since_words(last, changed, removed, data):
    """The line under the printout's title: which form follows, and the parts taken out since the
    owner's last approval `last`; "" when the plan changed since and nothing was taken out. `changed` is None
    when the plan is printed whole."""
    if last is None:
        return "No approval of yours is recorded yet, so the plan is printed whole."
    if changed is None:
        return "Your last approval recorded no parts of the plan to compare with, so the plan is printed whole."
    line = ("" if changed or removed else "Nothing changed since your last approval: each agent not finished is "
            "printed in full, and each other part is marked unchanged.")
    gone = [PART_WORDS[k] for k in PLAN_PARTS if k in removed]
    for kind, key in (("agent", "agents"), ("decision", "decisions")):
        n = sum(1 for k in removed if k.startswith(f"{kind} "))
        if n:
            now = len(data[key]) if isinstance(data.get(key), list) else 0
            gone.append(f"{n} {kind}{plural(n)} (the plan had {now + n}, it has {now})")
    return " ".join(x for x in (line, f"Taken out since your last approval: {series(gone)}." if gone else "") if x)


LENGTHS = {"cost": COST_LENGTH, "goal": GOAL_LENGTH}


def part_added(text, last, key):
    """The text added at the end of `text`, the plan's part `key` ("goal" or "cost"), since the approval `last`, when
    the text it approved is the beginning of `text`: the fingerprint of `text` cut at the approval's length of that
    part is the one it recorded for the part. An approval that recorded no length (one made before the length was
    kept) is read by the cut whose fingerprint it is (cut_of()). None otherwise: a text edited inside, or nothing
    but spaces added."""
    if not isinstance(last, dict) or not isinstance(last.get("parts"), dict) or not isinstance(text, str):
        return None
    want = last["parts"].get(key)
    n = last.get(LENGTHS[key])
    if n is None and isinstance(want, str):
        n = cut_of(text, want)
    if type(n) is not int or not 0 < n < len(text) or digest(canon(text[:n]), 12) != want:
        return None
    return text[n:].strip().lstrip(".,;:").strip() or None


def cost_added(cost, last):
    return part_added(cost, last, "cost")


def cut_of(text, want):
    """The length n < len(text) whose cut text[:n] has the fingerprint `want` (digest(canon(text[:n]), 12)), or None.
    The digest is carried on one character at a time, since canon() of a text is its characters escaped one by one
    between quote marks."""
    head = hashlib.sha256(b'"')
    for n, c in enumerate(text[:-1], 1):
        head.update(canon(c)[1:-1].encode("utf-8"))
        cut = head.copy()
        cut.update(b'"')
        if cut.hexdigest()[:12] == want:
            return n
    return None


def part_line(label, key, data, last, changed):
    """The printout's line on the goal or the cost: whole with no approval to compare with (`changed` None); marked
    unchanged; only the part added since the owner's last approval `last`, marked as added (part_added()); else
    whole, marked as changed."""
    whole = end(words(data.get(key)) or "not given")
    if changed is None:
        return f"- {label}: {whole}"
    if key in data and key not in changed:
        return f"- {label}: {UNCHANGED}."
    added = part_added(data.get(key), last, key)
    if added:
        return f"- {label}, the part added since your last approval: {end(words(added))}"
    return f"- {label}, changed since your last approval: {whole}"


def cost_line(data, last, changed):
    return part_line("Cost", "cost", data, last, changed)


def plain(path, shown=None):
    """The plan at `path` in plain words for the owner, and whether the plan check passes. The printout names the
    plan's file as `shown`, by default `path`: the question check, .claude/hooks/check_question_hook.py, passes
    the path from the project's folder, as the command run there gives it.

    Raises BadInput when the plan cannot be read.
    """
    data = read_plan(path)
    res = check(path)
    quick = data.get("mode") == "quick"
    approvals = [x for x in data["approvals"] if isinstance(x, dict)] if isinstance(data.get("approvals"), list) else []
    last = approvals[-1] if approvals else None
    parts = last.get("parts") if last is not None and isinstance(last.get("parts"), dict) else {}
    changed, removed = part_changes(parts, data) if parts else (None, [])
    now = part_digests(data)

    def same(key):
        """Whether part `key` is in the plan and unchanged since the owner's last approval."""
        return changed is not None and key in now and key not in changed

    def mark(key):
        """The mark "changed" or "added" when part `key` changed, or was added, since the owner's last approval;
        else None."""
        if changed is None or key not in changed:
            return None
        return "changed" if key in parts else "added"

    shown = path if shown is None else shown
    since = since_words(last, changed, removed, data)
    lines = [f"**The plan of the job {quoted(data.get('task'), 'with no task name')}** (`{shown}`)", ""] + \
        ([since, ""] if since else [])
    if words(data.get("goal")):
        lines.append(part_line("Goal", "goal", data, last, changed))
    if words(data.get("done_when")):
        lines.append(f"- Done when: {UNCHANGED}." if same("done_when") else f"- Done when: {end(words(data['done_when']))}")
    lines.append(cost_line(data, last, changed))
    lines.append(f"- Check level: {UNCHANGED}." if same("check_level") else f"- Check level: {level_words(data)}.")
    if quick:
        lines.append(f"- Mode: {UNCHANGED}." if same("mode") else
                     "- Mode: quick, for a small job whose output no outside reader uses.")
    agents = data.get("agents") if isinstance(data.get("agents"), list) else []
    done = finished(path, data)
    decisions = data.get("decisions") if isinstance(data.get("decisions"), list) else []
    n_ruled = sum(1 for d in decisions if ruled(d))
    lines += ["", f"{len(done)} agent{plural(len(done))} finished, {n_ruled} decision{plural(n_ruled)} ruled and "
              f"{len(approvals)} approval{plural(len(approvals))} are in `{shown}`."]
    lines += ["", "**The agents not finished yet, in the order they run**", "", can_start_line(agents, done), ""]
    lines += [agent_words(res, i, agents[i - 1], agents, quick, mark(f"agent {i}"))
              for i in order(agents, done)] or ["None."]
    lines += ["", "**The decisions still open**", ""]
    lines += [decision_words(d, same(f"decision {i}")) for i, d in enumerate(decisions, 1) if not ruled(d)] \
        or ["None."]
    lines += ["", "The plan check passes." if res.ok else
              "The plan check fails: run it without the plain mode for its reasons."]
    lines += ["", f"The plan's fingerprint: {fingerprint(data)}. It covers the whole plan but the answers "
              "recorded in it, its finished agents and ruled decisions included; the approval card carries it in its "
              "question."]
    return "\n".join(lines), res.ok


def plain_main(path):
    """--plain: prints the plan in plain words; then, on standard error, each code the detector flags in them."""
    try:
        text, ok = plain(path)
        flags = load_module("detect_codes", DETECT_CODES).scan(text)
    except BadInput as e:
        print(f"check_plan.py --plain: the plan cannot be read: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # a fault of the script prints nothing to paste
        print(f"check_plan.py --plain: the script itself failed on {path} ({type(e).__name__}: {e})",
              file=sys.stderr)
        return 2
    print(text)
    for kind, token, sentence in flags:
        print(f"check_plan.py --plain: a code in the plain words, {kind} {token}, in: {' '.join(sentence.split())} "
              "Reword the plan's text that holds it, then print the plan again.", file=sys.stderr)
    return 0 if ok and not flags else 1


def main(argv):
    args = argv[1:]
    approved = args.count("--approved")
    as_plain = args.count(PLAIN)
    rest = [a for a in args if a not in ("--approved", PLAIN)]
    if approved + as_plain > 1 or len(rest) != 1 or rest[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        return 2
    if as_plain:
        return plain_main(rest[0])
    try:
        res = check(rest[0], approved=bool(approved))
    except BadInput as e:
        print("VERDICT: FAIL")
        print(f"- bad input: {e}")
        return 2
    except Exception as e:  # a fault of the script never lets a plan pass
        print("VERDICT: FAIL")
        print(f"- the script itself failed on {rest[0]} ({type(e).__name__}: {e})")
        return 2
    print(f"check_plan.py: {rest[0]}{' --approved' if approved else ''}")
    for line in res.lines:
        print(line)
    print("VERDICT: PASS" if res.ok else "VERDICT: FAIL")
    for r in res.reasons:
        print(f"- {r}")
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
