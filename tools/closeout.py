#!/usr/bin/env python3
"""The close-out gate: every enabled check over the project, run once before a close.

Usage, from anywhere:
    python3 tools/closeout.py [--verbose] [--file-checks] [--root DIR] [--config FILE] [--session ID]

It prints one line per finding, "<CODE> <file>:<line> <message>", then "GATE: CLEAN"
(exit 0) or "GATE: <n> FINDINGS" (exit 1). Line 0 means the file as a whole. Exit 2 on a
usage or settings error. With --verbose it also prints, before the last line, what each
check read ("# SF: ...", a line or more), so a clean run shows that each check tested
something. Where it read the tracking files or other worktrees (below), lines "# Read: ..."
say so, verbose or not. It writes nothing in the project; a copy of the default branch, when
it needs one, goes to a temporary folder that it removes. --root runs it on another project
folder (the tests use copies); the settings default to tools/closeout.json under that folder.
--session names the session whose agents the check AR reads (by default CLAUDE_CODE_SESSION_ID).
A check that cannot read what it checks (AR) says so in one line on stderr, "closeout: <CODE>
not read: <why>", and that is no finding.

Where it reads, with the full tracking, in git (tools/start.py gives the default branch, its
worktree and the tracking mode; a copy of the gate without it reads the folder alone). The
tracking files (GLOSSARY.md, "Tracking files"; in code, is_tracking() of
.claude/hooks/guard_git.py, their one home) are kept on the default branch
(records/RULES.md, section 8). On a wip/ branch, or with no branch checked out (a detached
HEAD, as in a clone checked out at a commit; a rebase under way counts as on the branch it
replays), the checks of the tracking files
(TRACKING_CHECKS: FL, SZ, SC, BL, CE) and SF's reading of them, as files that name others and as
files named, read the default branch's copies: in its worktree, else in a copy of the branch
(or of origin/<branch>) that git archive makes; each of their findings starts with
"[<branch>]". With neither, they read this folder's copies and the line says these may be
stale. On the default branch, the file checks but SC also run on the worktree of each local
wip/ branch, with that worktree's settings where it has them; each finding starts with
"[wip/<name>]", its file named from that worktree, and a wip/ branch with no worktree gets a
line saying it was not read. Why: the close checks the work it commits on both branches, and
a branch's stale copies of the tracking files are not the records.

When it runs. In full at a close (the skill close). With --file-checks it runs only the
enabled checks that read the records and the names of the work folder (FILE_CHECKS: SF,
SC, VN, TN, OW, JS, IX, BR), and its last line ends with "(file checks only)":
tools/file_report.py runs them when it files a report, and they can be run at a
milestone merge. Once the project has task folders, its tests run the checks that an
agent's commit can break whatever the state of the records (EVERY_COMMIT: RS, VR, CM,
SK, VN, TN, OW; tests/test_closeout.py).

The settings file, tools/closeout.json, names the checks that run (`enabled_checks`) and
holds each check's settings under its code. A check is dropped by removing its code from
`enabled_checks`; its code here and its settings stay, and one line restores it. Every
file exempted from a check is listed with its reason; an entry without a reason is a
settings error.

The checks:
  SF  named files exist. Each path written in code marks (`tools/backlog.py`, or a path
      inside a command, `python3 tools/backlog.py check`) in the files of SF's `files`
      names a file that exists: from the project folder, from the citing file's folder,
      or, for a bare file name, anywhere in the project. In git, a file exists when git
      tracks it (staged files count) and it is on disk: a file on disk that git does not
      track is a finding that says so, since a clean copy of the project lacks it (the
      owner's decision: "Check what git tracks"). Not in git, the disk is read. Not read: fenced code blocks;
      text outside code marks; a pattern (a path holding < > * ? [ ] { } or an ellipsis);
      a web address; a path outside the project; a file still to be written; a file
      deleted, removed, renamed or moved; a path listed in `removed`, each with its reason
      (a file deleted on purpose that older records still name). Only file names with a
      known extension (EXTENSIONS below) are read. In git, a missing path that git's ignore
      rules match (git check-ignore, e.g., a file under a folder that .gitignore excludes)
      is skipped and counted as "ignored": it cannot be in the repository by design (the
      owner's decision: "Skip ignored paths").
      Reports and briefs (`kept`, patterns) are records kept as they were written: in
      them, a name missing from the project is read only when it is written from the
      project folder, that is, it holds a "/" and its first folder exists there or under
      a folder of `also_from`. A bare name, a scratch path or a path in a render is not
      read there; a path such as `tools/x.py` is. `elsewhere` lists names that are not
      files of this repository (a file of an option the project does not set, a script of
      a scratch folder), each with its reason; they are skipped in every file. `plans`
      (patterns of the saved plans, work/<task>/PLAN_<task>.json) name in each agent's
      `writes` the files it writes, a file or a folder and all below it: a missing one is
      still to be written. `also_from` lists folders a path may also be written from (in
      the base, its template). A file whose name holds Jinja is found under its rendered
      name too (rendered() below): a name kept under a condition reads as that name, a
      value in double braces as nothing, and a final .jinja is dropped.
      Other branches. A name missing from the checked-out tree is present when a branch
      of `branches` holds it (patterns of branch names: the default branch and the task
      branches, wip/*), as a local branch or as origin/<name>, read by git ls-tree; the
      branch checked out and its twin on origin are not read: the tree is their newest state.
      Why: a record kept on the default branch (the tracking files) names files that
      unchecked work holds on its task branch, and the other way round. With
      --verbose, each such name is listed with its branch. A limit: a file deleted on the
      checked-out branch is not found missing while another branch still holds it; the
      gate finds it there once the deletion is merged. With no git, no branch is read.
      A file still to be written is told by the words around its path, on its line:
      before it, a verb of making with its place ("write to", "save in", "goes into",
      "output at", "lands under" ...), a verb of making with the file as its object
      ("produces", "creates", "makes", "drafts", "generates", "writes"), or "will be".
      These last two count only when no preposition of reading (from, of,
      against) stands right before the path: "the writer writes from `x`" reads `x`, so
      `x` must exist. After the path: "once written", "when written", "to be written"
      and the like. A file
      deleted, removed, renamed or moved is told by that word right next to its path:
      right before it ("deleted `x`", "git rm `x`", "removed the old `x`", or a list
      "moved `x`, `y` and `z`"), or right after it ("`x` was deleted", "`x`, which was
      removed"). The word elsewhere on the line skips nothing: in "the owner moved the
      meeting; see `x`", `x` is read. So a coordinator writes a file still to come, or one
      gone, with one of these phrasings. Why the words and not the job's state: a path
      under an open task folder is still read, so a record that drifts while its job is
      open is caught at the close, whatever the tracking mode.
  FL  the first line. The first line under the title of the tracking file (`file`: the
      state file, or TODO.md in the light tracking) matches `pattern`; `form` says the
      expected form in words. "The first line under the title" is the line the start
      hook prints: the hook's own first_line() reads it (.claude/hooks/session_start.py).
  SZ  the state file's size: at most `words_max` words (whitespace-separated tokens).
  SC  the state file's last change (`file`, the state file; `history`, the history file),
      with the full tracking. It compares the state file with its text before its last
      change, read by git: the last commit's text while the file differs from it, else the
      text before the last commit that changed it. Two findings. (1) The first line under
      the title changed while the rest of the file did not: the body may still describe
      the state before (the skill close, section 3, item 1). (2) A line taken out of the state
      file whose text is not in the history file: older lines move there. A line is read
      without its spaces at either end, a list mark ("- ") at its start, and runs of
      spaces inside it; headings and blank lines are not read. With no git, no commit or
      no earlier text, it reads nothing and says so. A limit: it reads the last change
      only, so a line taken out two commits back is no longer read.
  BL  the to-do table passes the faults() of tools/backlog_core.py, the one home of its rules.
  CE  the closing entry of each closed session record. In the sessions folder (`folder`),
      each record whose name gives a date of `from` (a date, e.g.,
      2026-12-06) or later holds the heading "## Closing entry", and in it a bullet whose
      bold label starts "Test failures" (e.g., "**Test failures this session, each with its
      cause:**") with its list after the label, on the same line or as indented bullets
      below it: each failure with its cause or the to-do row of its analysis; "none" is a
      list. Every record but the newest, by the date and the number in its name, is closed;
      the newest is the open session's while it has no level-2 heading whose first word
      starts "Clos" (CLOSING_HEADING: "## Close", "## Closing entry" ...), and is read
      like the others once it has one. A record without "## Closing entry" is flagged with
      the heading of its close, where it has one. A limit: the check reads that heading's
      first word and level only. A newest record closed under another heading, e.g., "## End
      of session" or "### Closing entry", is still taken for the open session's; an open
      session's record with a level-2 heading such as "## Close-out gate", even inside a
      fenced block, is flagged. A record dated before `from` is not read:
      a record is not edited to suit a later rule. The check is a tracking check
      (TRACKING_CHECKS): on a wip/ branch it reads the default branch's records. It runs
      where the settings enable it, with the date from which the project's records carry
      the list. Why: a record closed under another heading went unseen until the whole
      suite ran; the newest such record passed the gate at its own close, taken for the
      open session's.
  RS  the rules file has fewer than `lines_under` lines.
  VR  a change raises the version. Each file of `files` (the rules file, and the register
      of principles where the project keeps one) that differs from its copy on the default
      branch (`branch`, else origin/<branch>, read by git show) carries a higher number in
      the "(version N)" of its line 1. Not read: a file that branch does not hold (a new
      one); every file while `answers` (.copier-answers.yml) also differs from that
      branch, since a base update or a new private folder renders the rules again; a
      project with no git or no such branch, as what the check read then says.
  CM  CLAUDE.md has fewer than `lines_under` lines.
  SK  each skill's main file (`files`, a pattern) has fewer than `lines_under` lines.
  JS  the current job record of each task folder (`folders`) holds at most `bytes_max`
      bytes. In folder work/<task>/, the records are JOB_<task>.md, then JOB_<task>_2.md
      and so on; only the highest number is current, since a full record is closed and
      the next round opens a new one. A JOB_ file of another name is read as current.
  OW  a job record opens with the owner's words. In each task folder of `folders`, the
      first section (`## `) of JOB_<task>.md, and of a JOB_ file of another name, is "The
      owner's words" (records/RULES.md, section 8), its heading read as
      tools/list_owner_remarks.py reads it. A continuation, JOB_<task>_2.md and on, opens
      with a pointer to the record before it and is not read.
  ST  the style script, tools/check_style.py, on each file its `files` patterns find
      (none by default: list the documents others will use), one finding per flag. A
      pattern that finds no file is a finding.
  VN  no file name carries a version or a copy mark (records/RULES.md, section 8: git keeps
      the versions). It reads each part of each file's path, folders included: the files git
      tracks, with the new files it does not ignore, or every file when the project is not
      in git; never the folders of `excluded_folders` (.git, caches, node_modules ...).
      A mark is a version (`_v2`, `-v1.2`, `v0_3`, `-rev3`, `_version2`, set off by a
      separator or the name's start), a copy word set off by a separator (`_final`, `_old`,
      `_copy`, ` copy`, `_bak`, `.bak`, `_backup`, `.orig`, with or without a number after
      it), a number in brackets (`(1)`) or a final `~`, each only where it ends the name's
      stem: the name, or the name without its extensions (up to two, each a dot and a word
      that starts with a letter: `.md`, `.tar.gz`); and "copy of " at the start. Not a
      mark: v and digits inside a longer word (`env2`, `dev3`), a date
      (`SESSION_2026-01-01.md`), a word that starts the name (`final_report.md`) or sits
      inside it (`semi_final_results.md`, `notes_v2_draft.md`). A name is reported once, at
      its own path: a folder's mark once for the folder, not for each file below it. A
      name that must stay goes under `exempt`, with its reason: a `file`, or a `folder`
      whose own name is then not read, nor that name where a file below it carries it
      (JOB_<task>.md), while the rest of the names below it are (a task named for a
      release, work/release-v2/, is one entry).
  TN  task folders and record names (records/RULES.md, section 8). In the work folder
      (`folder`): no task folder named by a date (2026-01 or 2026-01-31 in its name); each
      file of a task's briefs/ is BRIEF_<name>.md, of its reports/ <TYPE>_<name>.md (TYPE
      in capitals), of its cards/ CARD_<name>.json (RECORD_FORMS below, which
      tools/file_report.py also reads); no two records (these, the job records and the
      plans) share a name. Not read: README.md, the files of scripts/, names that start
      with a dot, a report under its work-in-progress name (the check WP's), and the other
      files of a task folder (the documents tools/doc_index.py indexes, which carry no
      prefix).
      `exempt` lists files with their reasons.
  BR  a brief names the part of each record it names. In each brief of `files`, a record
      named by its path: a job record (JOB_<task>.md), a report (a file of a task's
      reports/ folder), a session record (SESSION_<date>.md) or a plan (PLAN_<task>.json).
      Not read: fenced code blocks, quoted blocks (lines that start with ">"), and a
      record the brief's agent writes or one gone: under a heading "Your report", "The
      report" or "What you write", after "Your report:", or told by the words SF reads
      ("write it to `x`", "`x` (to be written)", "deleted `x`"). Read: the record's clause
      (its sentence, from the record named before it to the one named after it; records
      listed with "," or "and" share one) and the later sentences of its paragraph or list
      item that name no file. It passes when they say not to read it ("quoted here, not to
      be read"), name the part to read (a section, a heading, an entry, a field, a row, a
      table, a paragraph, "the findings of"; lines, an item, a step, a finding or a
      session by its number; an entry by its id, T-12; a heading in quotes, "## Checks";
      or a locator, `x.md:12` or `x.md#checks`), or say to read it whole. Three findings:
      a record named with none of these; a record named as the source of what the brief
      quotes ("word for word", "verbatim", "quoted from", "cited") with no word of reading
      and without "not to be read", whatever part it names; and a record whose part is
      named, then "read it whole" said (a later sentence, or "it whole" in its own clause,
      with a word of reading). A brief written before the check is listed under `exempt`,
      with its reason. The launch hook, .claude/hooks/guard_launch.py, refuses an agent's
      launch on a brief with a finding (brief_findings()). Why: an agent reads whole what
      its brief names whole, and a record holds far more than one agent needs.
  WP  no report left under its work-in-progress name. In the work folder (`folder`), each
      file of a task's reports/ whose name ends with the suffix tools/project_paths.py
      gives (IN_PROGRESS, ".part") is a finding. An agent writes its report under that
      name, which git ignores, and renames it as its last act (the standing block, item
      10): a name left behind is a report whose agent did not finish or did not rename
      it. Not among the file checks: while an agent runs, its report has that name, and
      the filing of another agent's report must not fail on it.
  AR  every agent this session launched on a brief has finished. It reads the session's
      agent transcripts as tools/relaunch.py reads them, with its reading of finished,
      paused and running (its docstring; state()): the session is CLAUDE_CODE_SESSION_ID's,
      or the one --session names, its transcript the one file
      ~/.claude/projects/*/<session id>.jsonl (tools/transcript.py, session_transcript()).
      Read: each agent whose launch message names a brief of this project, a
      work/<task>/briefs/BRIEF_<name>.md that exists under the project folder; not the
      two read-only agents built into Claude Code (tools/check_agent_types.py,
      READ_ONLY_BUILT_INS), which write no report. An agent still running, or stopped by a restart (the two look alike),
      or paused (a turn ended with text, not its report) is a finding on its brief. Where no
      session id is known, no transcript of the session is found, or an agent transcript
      cannot be read, the gate says so in one line on stderr and the check does not fail:
      the gate also runs where no session is open (a terminal, CI). An agent that no longer
      counts is left out and named in the check's note (tools/relaunch.py, settled()): a later
      agent of its brief, launched after its transcript was last written, has finished; or the
      owner's stop is recorded, with the whole of their message or card answer that stops it, by the command
      stopped of tools/relaunch.py. Not among the file
      checks (another agent's report is filed while agents run) nor EVERY_COMMIT (the tests
      run those, also inside a running agent). Why: a close or a switch that commits while an
      agent works leaves its report unfiled.
  SU  no run of the suite is in progress, in any worktree of the repository. A marker that
      the runner, tools/run_suite.py, keeps in .claude/state/ while it runs is a finding (read
      by markers() of tools/suite_record.py): a live run's, with its start and its log; a
      stale one's, whose process no longer runs, with how to clear it. Not counted: the run
      the gate itself runs inside, whose process id the runner gives its commands
      (RUN_SUITE_PID), e.g., a test of the suite that runs the gate. Every worktree is read
      because a session may run the suite in the task branch's folder and close in the default
      branch's. Not among the file checks: a report may be filed while the suite runs. Why: a
      close that commits during a run commits content that the run has not finished testing.
  IX  the table of current documents in work/README.md (`file`) is current: what
      tools/doc_index.py would write between its two marker lines is what the file holds.
      The rules of the table (what counts as a current document, how its version is read)
      are in that script's docstring, their one home. Missing markers are a finding.
  SRC the source of the base. `file` (.copier-answers.yml) names in `_src_path` where the
      project was made from. A local folder there (not "gh:", "gl:", "git+", "git@",
      "ssh://", "https://" or "http://") is a finding: a later `copier update` on another
      machine cannot find it. No file, or no `_src_path`, is no finding.
  X   a check that crashed. Always a finding: a check never skips in silence.

Paths of the work folder and of the tracking files. A settings value may name them by a
placeholder that tools/project_paths.py fills, so the settings hold no copy of them:
{work}, {work_index}, {todo}, {records}, {state}, {state_history}, {backlog} and
{sessions} (e.g., "{work}/*/JOB_*.md"). With no private folder, {work} is work and
{state} is records/STATE.md; with one, both lie under it. In this docstring, work/<task>/
and work/README.md stand for those paths.

The size limits' figures (SZ, RS, CM, SK, JS) live in the settings file; the rules file
states them as rules, and other texts name a limit without its figure.
tests/test_claude_md.py reads them through run(). Limits: SF reads paths only (no quotes,
no section numbers), and a placeholder written without brackets (e.g., `JOB_T.md`) is
read as a real path.
"""
import argparse
import fnmatch
import glob
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.dont_write_bytecode = True  # the gate writes nothing, not even a cache of the tools it loads
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402  fills the settings' placeholders: {work}, {state} ...

CODE_ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = pathlib.Path("tools") / "closeout.json"
ORDER = ["SF", "FL", "SZ", "SC", "BL", "CE", "RS", "VR", "CM", "SK", "JS", "OW", "ST", "VN", "TN", "BR", "WP", "AR", "SU", "IX",
         "SRC"]
# The checks that read the records and the names of the work folder: run when a report is
# filed (tools/file_report.py) and by --file-checks.
FILE_CHECKS = ("SF", "SC", "VN", "TN", "OW", "JS", "IX", "BR")
# The checks of the tracking files: on a wip/ branch with full tracking they read the default branch's copies.
TRACKING_CHECKS = ("FL", "SZ", "SC", "BL", "CE")
WHERE = "where"   # the key of run()'s notes on where it read, which the gate prints always
# The checks an agent's commit can break whatever the state of the records: the project's
# tests run them once task folders exist. SRC is left out: only copier changes its file.
EVERY_COMMIT = ("RS", "VR", "CM", "SK", "VN", "TN", "OW")
PLACEHOLDER = re.compile(r"\{(%s)\}" % "|".join(paths.names()))
REMOTE_SOURCE = ("gh:", "gl:", "git+", "git@", "ssh://", "https://", "http://")
# The start of a check's note when it could not read what it checks (AR): said on stderr, never a finding.
NOT_READ = "not read: "
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")   # a session's id, as tools/start.py reads it
SRC_PATH = re.compile(r"^_src_path:[ \t]*(.*?)[ \t]*$", re.M)

EXTENSIONS = ("md|py|json|jsonl|txt|yml|yaml|toml|sh|cfg|ini|csv|tsv|html|css|js|ts|pdf|tex|"
              "sql|xml|svg|png|jpg|jpeg|docx|xlsx|pptx|ipynb")
PATH_TOKEN = re.compile(r"[\w.\-/]*[\w\-]\.(?:%s)" % EXTENSIONS)
CODE_SPAN = re.compile(r"(`+)(.+?)\1")
FENCE = re.compile(r"\s*(`{3,}|~{3,})")
PATTERN_CHARS = set("<>*?[]{}…")
JINJA_IF = re.compile(r"\{%-?\s*if\b.*?%\}(.*?)\{%-?\s*endif\s*-?%\}")
JINJA_VALUE = re.compile(r"\{\{.*?\}\}")
SEP = r"[_\-. ]"
VERSION_MARK = re.compile(r"(?:^|%s)(?:v|rev|version)\d+(?:[._\-]\d+)*" % SEP, re.I)
COPY_MARK = re.compile(r"%s(?:final|old|copy|bak|backup|orig)\d*|\(\d+\)|~" % SEP, re.I)
COPY_START = re.compile(r"^copy of ", re.I)
EXTENSION = re.compile(r"\.[A-Za-z]\w{0,9}$")
GONE = r"(?:deleted|removed|renamed|moved|git rm)"
GONE_BEFORE = re.compile(r"\b%s\b(?:\s+(?:-\w+|the|old|file|folder|script|record))*[\s:(]*$" % GONE, re.I)
GONE_AFTER = re.compile(r"^[\s,;:)(]*(?:(?:which|that)\s+)?(?:(?:was|were|is|are|has|have|had|got)\s+(?:been\s+)?|now\s+)?"
                        r"%s\b" % GONE, re.I)
SPAN_LIST = re.compile(r"(?:(`+)[^`]*\1[\s,;]*(?:(?:and|or)\s+)?)+$")
# A preposition of reading right before a path: the file is read, so it must exist ("writes from `x`").
READ_FROM = r"(?<!\bfrom)(?<!\bof)(?<!\bagainst)"
TO_WRITE_BEFORE = re.compile(
    r"(?:\b(?:write|writes|output|outputs|append|appends|save|saves|land|lands|go|goes|put|puts)\b"
    r"[^`]{0,60}\b(?:to|at|in|under|into)"
    r"|\b(?:produce|produces|create|creates|make|makes|draft|drafts|generate|generates|write|writes)\b%s"
    r"|\bwill\s+(?:be|go|land|sit)\b%s)\s*$" % ((r"(?:[^`.;:]{0,40}[^`.;:\s])?" + READ_FROM,) * 2), re.I)
TO_WRITE_AFTER = re.compile(
    r"^[\s,;(]*(?:(?:once|when|after|until)\s+(?:it\s+is\s+|it's\s+|it\s+has\s+been\s+)?"
    r"|(?:is\s+|are\s+)?(?:still\s+|yet\s+)?to\s+be\s+)"
    r"(?:written|made|saved|created|produced|drafted|generated)\b", re.I)


# The names of a task folder's records, by subfolder (records/RULES.md, section 8).
RECORD_FORMS = {"briefs": re.compile(r"BRIEF_[\w.-]+\.md"),
                "reports": re.compile(r"[A-Z][A-Z0-9]*_[\w.-]+\.md"),
                "cards": re.compile(r"CARD_[\w.-]+\.json")}
# BR: the records a brief may name, by their path from any folder: job records and plans (records/RULES.md,
# section 8), the files of a task's reports/ folder, and session records. Any folders may stand before them, the
# private folder too; the work folder's name is the one tools/project_paths.py gives.
WORK_NAME = re.escape(pathlib.PurePosixPath(paths.work()).name)
RECORD_NAME = re.compile(r"(?<![\w.~/-])((?:/|~/)?(?:[\w.-]+/)*?(?:(?:JOB|SESSION)_[\w.-]*\.md|PLAN_[\w.-]*\.json"
                         rf"|{WORK_NAME}/[\w.-]+/reports/[\w.-]+\.[A-Za-z]\w*))(?![\w/-]|\.\w)")
RECORD_KINDS = (("JOB_", "job record"), ("SESSION_", "session record"), ("PLAN_", "plan"))
OWN_REPORT = re.compile(r"\byour (?:own )?report\W*$", re.I)   # "Your report: `x`": a record its agent writes
WRITE_HEADING = re.compile(r"^#+\s*(?:your (?:own )?report|the report|what you write)\b", re.I)
LOCATOR = re.compile(r":\d+(?:-\d+)?\b|#[\w.-]+")
BR_NOT_READ = re.compile(r"\b(?:not|never|no need to|need not|don't|do not|nor)\s+(?:to\s+)?(?:be\s+)?(?:re-?)?read\b"
                         r"|\bwithout reading\b", re.I)
BR_PART = re.compile(r"§|[\"“`']#{1,6}\s|\b(?:sections?|chapters?|headings?|headed|entry|entries|fields?|rows?|columns?|tables?|"
                     r"paragraphs?|line range|(?:items?|lines?|parts?|steps?|findings?|gaps?|slips?|cards?|cases?|"
                     r"questions?|proposals?|decisions?|scenarios?|probes?|sessions?(?:\s+of)?)\s+\d+|"
                     r"(?:first|last)\s+\d+\s+lines|(?:parts?|findings|verdicts?|conclusions?|summary)\s+"
                     r"(?:of|on|about|that|which|named|listed|headed))\b", re.I)
PART_ID = re.compile(r"\b[A-Z]{1,4}-?\d+\b")   # an entry by its id: T-033, R1, AFK-7
BR_WHOLE = re.compile(r"\b(?:whole|in full|entire(?:ly)?|end to end|cover to cover|all of it)\b", re.I)
BR_IT_WHOLE = re.compile(r"\b(?:(?:it|them|the rest)(?:\s+\w+){0,2}?\s+(?:whole|in full|entirely)"
                         r"|(?:the whole|all) of (?:it|them))\b", re.I)
BR_QUOTED = re.compile(r"\b(?:word for word|verbatim|quoted (?:from|here|below|above)|quotes? (?:from|of)|cited|"
                       r"as (?:its|their|the) source|source of)\b", re.I)
BR_READ = re.compile(r"\b(?:read|reads|reading|open|opens|study|consult|go through|look at|check|see)\b", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[*_]*[A-Z`])")
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+")
GROUP_JOIN = re.compile(r"[\s`'\",;()]*(?:(?:and|or)\s+)?[\s`'\"(]*")   # between two records of one list
BR_FIXES = {
    "none": "names the {kind} `{token}` without the part its agent reads: name the section (its number or "
            "heading), the entry, the field or the lines to read; or say to read it whole; or, where the brief "
            "quotes what is needed, say it is not to be read; for a record the agent writes, say so (\"to be written\")",
    "source": "names the {kind} `{token}` as the source of what the brief quotes: say it is not to be read (e.g., "
              "\"quoted here, not to be read\"), or, in the same sentence, name the part to read with a word of reading (e.g., read its section 2)",
    "whole": "names a part of the {kind} `{token}`, then says to read it whole: say one of the two",
}
DATE_NAME = re.compile(r"(?<!\d)(?:19|20)\d{2}-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?(?!\d)")
VERSION_NUMBER = re.compile(r"\(version (\d+(?:\.\d+)*)", re.I)
# CE: a session record's name, and the bold label of the bullet on the session's test failures.
SESSION_RECORD = re.compile(r"SESSION_(\d{4}-\d{2}-\d{2})(?:_(\d+))?\.md")
FAILURES_LABEL = re.compile(r"^- \*\*Test failures\b[^*]*\*\*:?\s*(.*)$", re.I)
# A level-2 heading whose first word starts "Clos" ("## Close", "## Closing entry" ...): a session record that
# holds one was closed (check CE).
CLOSING_HEADING = re.compile(r"##[ \t]+clos\w*\b.*$", re.I)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class SettingsError(Exception):
    """A usage or settings error: exit 2."""


def load_module(rel, name):
    """A module of the project's own code (a sibling tool or a hook), loaded by its path."""
    spec = importlib.util.spec_from_file_location(name, CODE_ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expand(value):
    """A settings value with each placeholder ({work}, {state} ...) replaced by its path from
    tools/project_paths.py, in strings, lists and objects at any depth."""
    if isinstance(value, str):
        names = paths.names()
        return PLACEHOLDER.sub(lambda m: names[m.group(1)], value)
    if isinstance(value, list):
        return [expand(v) for v in value]
    if isinstance(value, dict):
        return {k: expand(v) for k, v in value.items()}
    return value


def rel(root, path):
    try:
        return pathlib.Path(path).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path)


def read(path):
    return pathlib.Path(path).read_text(encoding="utf-8", errors="replace")


def exempt_files(root, settings, code):
    """The exempted files of a check, as resolved paths; an entry without a reason is a settings error."""
    out = set()
    for e in settings.get("exempt", []):
        if not isinstance(e, dict) or not str(e.get("file", "")).strip() or not str(e.get("reason", "")).strip():
            raise SettingsError(f"{code}: each exempt entry needs a file and its reason: {e!r}")
        out.add((root / e["file"]).resolve())
    return out


def globbed(root, patterns):
    """The files the patterns find, in order, each once; and the patterns that find none."""
    files, empty = [], []
    for g in patterns:
        hits = [pathlib.Path(f) for f in sorted(glob.glob(str(root / g), recursive=True)) if pathlib.Path(f).is_file()]
        if not hits:
            empty.append(g)
        files += hits
    return list(dict.fromkeys(files)), empty


def settings_entries(settings, key, code, field):
    """The `field` of each entry of a settings list; an entry without it and its reason is a settings error."""
    out = []
    for e in settings.get(key, []):
        if not isinstance(e, dict) or not str(e.get(field, "")).strip() or not str(e.get("reason", "")).strip():
            raise SettingsError(f"{code}: each {key} entry needs a {field} and its reason: {e!r}")
        out.append(e[field].strip())
    return out


def rendered(name):
    """A path of the base's template under the name it takes in a project: Jinja removed."""
    name = JINJA_VALUE.sub("", JINJA_IF.sub(r"\1", name))
    return name[:-len(".jinja")] if name.endswith(".jinja") else name


def project_names(root, tracked=None):
    """The name of each file and folder of the project, and the rendered path of each one whose path
    holds Jinja (the base's template): of the paths git tracks when `tracked` gives them, else of the disk."""
    names, aliases = set(), set()
    if tracked is not None:
        entries = sorted(tracked)
    else:
        entries = [p.relative_to(root).as_posix() for p in root.rglob("*") if ".git" not in p.relative_to(root).parts]
    for r in entries:
        names.add(r.rsplit("/", 1)[-1])
        if "{" in r or r.endswith(".jinja"):
            aliases.add(rendered(r))
            names.add(rendered(r).rsplit("/", 1)[-1])
    return names, aliases


def planned(root, patterns):
    """The files the agents of the saved plans write (each "writes" entry, a file or a folder), in their
    written and rendered names; and a finding for each plan that cannot be read."""
    plans, _ = globbed(root, patterns)
    writes, out = set(), []
    for f in plans:
        try:
            plan = json.loads(read(f))
        except ValueError as e:
            out.append(("SF", rel(root, f), getattr(e, "lineno", 0),
                        f"the saved plan is not valid JSON, so the files it plans are not known: {e}"))
            continue
        agents = plan.get("agents") if isinstance(plan, dict) else None
        for a in agents if isinstance(agents, list) else []:
            entries = a.get("writes") if isinstance(a, dict) else None
            for w in entries if isinstance(entries, list) else []:
                if isinstance(w, str) and w.strip():
                    writes |= {w.strip().rstrip("/"), rendered(w.strip().rstrip("/"))}
    return writes, out


def to_be_written(path, writes):
    """The path is a file a plan writes: an entry, a file below a folder entry, or an entry's bare name."""
    return any(path == w or path.startswith(w + "/") or ("/" not in path and path == w.rsplit("/", 1)[-1])
               for w in writes)


def task_folders(root, pattern):
    return [f for f in sorted(pathlib.Path(p) for p in glob.glob(str(root / pattern))) if f.is_dir()]


def job_series(folder):
    """The names of a task folder's job records, JOB_<task>.md, JOB_<task>_2.md ...; group 1 is the number."""
    return re.compile(r"JOB_%s(?:_(\d+))?\.md" % re.escape(folder.name))


def git(root, *args):
    """git's output for a command run in root, as text; None when git cannot run it or it fails."""
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace").replace("\r\n", "\n") if r.returncode == 0 else None


def ignored(root, rels):
    """The paths of `rels`, each from root, that git's ignore rules match, git check-ignore --no-index; an empty
    set without git, or when git fails."""
    try:
        r = subprocess.run(["git", "-C", str(root), "check-ignore", "--no-index", "--stdin", "-z"],
                           input="\0".join(rels).encode("utf-8") + b"\0", capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(filter(None, r.stdout.decode("utf-8", "replace").split("\0"))) if r.returncode == 0 else set()


def tracked_paths(folder):
    """The paths git tracks in the folder (staged ones included), each from the folder, with every folder above
    them; None when the folder is not the top of a git working tree (the disk is read then)."""
    top = git(folder, "rev-parse", "--show-toplevel")
    if top is None or pathlib.Path(top.strip()).resolve() != pathlib.Path(folder).resolve():
        return None
    listed = git(folder, "ls-files", "-z")
    if listed is None:
        return None
    out = set()
    for p in filter(None, listed.split("\0")):
        parts = p.split("/")
        out.update("/".join(parts[:i]) for i in range(1, len(parts) + 1))
    return out


class Place:
    """Where the tracking files are read: `folder`, named `shown` in the output. A copy of a branch that
    git archive made (`ref` set) is a temporary folder, removed by close(); every file in it is tracked."""

    def __init__(self, folder, shown, ref=None):
        self.folder, self.shown, self.ref = pathlib.Path(folder), shown, ref
        self.tracked = None if ref else tracked_paths(self.folder)

    def close(self):
        if self.ref:
            shutil.rmtree(self.folder, ignore_errors=True)


def archived(root, ref):
    """A temporary folder holding the tree of `ref`, made by git archive."""
    folder = pathlib.Path(tempfile.mkdtemp(prefix="closeout_"))
    try:
        r = subprocess.run(["git", "-C", str(root), "archive", "--format=tar", ref], capture_output=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"git archive {ref}: {r.stderr.decode('utf-8', 'replace').strip()}")
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
            tar.extractall(folder, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder


def tracking_test():
    """The test of a tracking file (a path from the project folder): the git guard's is_tracking(), their one home."""
    guard = load_module(".claude/hooks/guard_git.py", "guard_git_for_gate")
    return lambda path: guard.is_tracking(path, paths)


def rebased(root):
    """The branch that a rebase under way replays, whose HEAD is detached until the rebase ends; None otherwise."""
    for state in ("rebase-merge", "rebase-apply"):
        where = (git(root, "rev-parse", "--git-path", f"{state}/head-name") or "").strip()
        path = pathlib.Path(root) / where if where else None
        name = read(path).strip() if path is not None and path.is_file() else ""
        if name.startswith("refs/heads/"):
            return name[len("refs/heads/"):]
    return None


def layout(root):
    """(the branch checked out, or the one a rebase under way replays, or None; the default branch;
    tools/start.py loaded) for a project in git with the full tracking; None otherwise, and where
    tools/start.py is not beside the gate (a copy of the gate alone)."""
    if not (CODE_ROOT / "tools" / "start.py").is_file():
        return None
    start = load_module("tools/start.py", "start_for_gate")
    if not start.tracking_full(root) or git(root, "rev-parse", "--show-toplevel") is None:
        return None
    branch = (git(root, "symbolic-ref", "--quiet", "--short", "HEAD") or "").strip() or rebased(root)
    return branch, start.answers(root).get("default_branch") or "main", start


def default_place(root, start, default):
    """(the Place of the default branch's tracking files or None, the note of where they were read), for a run on
    a wip/ branch or a detached HEAD: the default branch's worktree, else a copy of the branch (or of
    origin/<branch>) made by git."""
    shown = f"the tracking files (checks {', '.join(TRACKING_CHECKS)}, and SF's)"
    folder = start.worktree_of(root, default)
    if folder is not None and folder.is_dir() and folder.resolve() != root.resolve():
        return Place(folder, default), f"{shown} read in the worktree of {default}, {folder}"
    ref = next((r for r in (default, f"origin/{default}")
                if git(root, "rev-parse", "--verify", "--quiet", f"{r}^" + "{commit}")), None)
    if ref is None:
        return None, (f"{shown} read in this folder, whose copies may be stale: no worktree of {default}, and no "
                      f"branch {default} or origin/{default}")
    return Place(archived(root, ref), ref, ref=ref), f"{shown} read from {ref} by git, with no worktree of {default}"


def wip_worktrees(root):
    """([(branch, folder)] of each worktree of a local wip/ branch, the notes of what was read and not read)."""
    listed = git(root, "worktree", "list", "--porcelain") or ""
    at, held = None, {}
    for line in listed.splitlines():
        if line.startswith("worktree "):
            at = pathlib.Path(line[len("worktree "):])
        elif line.startswith("branch refs/heads/wip/") and at is not None:
            held[line[len("branch refs/heads/"):]] = at
    local = (git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/wip/") or "").split()
    out, notes = [], []
    for branch in sorted(set(local) | set(held)):
        folder = held.get(branch)
        if folder is None or not folder.is_dir():
            notes.append(f"{branch} has no worktree here, so its files were not read (git worktree add <folder> "
                         f"{branch} makes one)")
        elif folder.resolve() != root.resolve():
            out.append((branch, folder))
            notes.append(f"the file checks also read the worktree of {branch}, {folder}; its findings start "
                         f"with [{branch}]")
    return out, notes


def branch_files(root, patterns):
    """The other branches SF reads, {name shown: (paths, file names)}: each local branch and each branch of
    origin (shown as origin/<name>) whose name matches a pattern, but the branch checked out and its twin
    on origin. Paths are from the project folder, with the rendered name of each that holds Jinja.
    None when git cannot list the branches."""
    refs = git(root, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin")
    if refs is None:
        return None
    current = (git(root, "symbolic-ref", "--quiet", "--short", "HEAD") or "").strip()
    out = {}
    for ref in refs.split():
        for prefix, shown in (("refs/heads/", ""), ("refs/remotes/origin/", "origin/")):
            name = ref[len(prefix):] if ref.startswith(prefix) else ""
            if not name or name in ("HEAD", current) or not any(fnmatch.fnmatchcase(name, p) for p in patterns):
                continue
            held = set(filter(None, (git(root, "ls-tree", "-r", "-z", "--name-only", ref) or "").split("\0")))
            held |= {rendered(p) for p in held if "{" in p or p.endswith(".jinja")}
            out[shown + name] = (held, {p.rsplit("/", 1)[-1] for p in held})
    return out


def size_findings(code, root, path, lines_under=None, words_max=None, bytes_max=None):
    """The findings of one file against its size limits; the line given is where the limit is crossed."""
    if not path.is_file():
        return [(code, rel(root, path), 0, "the file is missing")]
    text = read(path)
    out = []
    lines = text.splitlines()
    if lines_under is not None and len(lines) >= lines_under:
        out.append((code, rel(root, path), lines_under, f"{len(lines)} lines; the limit is under {lines_under}"))
    if words_max is not None:
        total = len(text.split())
        if total > words_max:
            seen, at = 0, 0
            for n, line in enumerate(lines, 1):
                seen += len(line.split())
                if seen > words_max:
                    at = n
                    break
            out.append((code, rel(root, path), at, f"{total} words; the limit is about {words_max}"))
    if bytes_max is not None:
        size = path.stat().st_size
        if size > bytes_max:
            out.append((code, rel(root, path), 0, f"{size} bytes; the limit is about {bytes_max}: "
                        "close this record and open the next one"))
    return out


# --- the checks: each takes (root, settings) and returns (findings, what it read) -----------------

def check_sf(root, s):
    files, _ = globbed(root, s.get("files", []))
    skip = exempt_files(root, s, "SF")
    removed = set(settings_entries(s, "removed", "SF", "path"))
    elsewhere = settings_entries(s, "elsewhere", "SF", "path")
    kept = {f.resolve() for f in globbed(root, s.get("kept", []))[0]}
    bases = [root] + [root / b for b in s.get("also_from", [])]
    writes, findings = planned(root, s.get("plans", []))
    patterns = s.get("branches", [])
    if not isinstance(patterns, list) or not all(isinstance(p, str) and p.strip() for p in patterns):
        raise SettingsError(f"SF: branches must be a list of branch names or patterns: {patterns!r}")
    top, names, aliases, branches, on_branch, disk = root.resolve(), None, None, False, [], None
    counts = {"files": 0, "paths": 0, "patterns": 0, "outside": 0, "gone": 0, "to write": 0, "on another branch": 0,
              "elsewhere": 0, "ignored": 0, "not written from the root": 0}
    place, is_tracking = s.get("_place"), None
    if place is not None:
        is_tracking = tracking_test()
    # each file read: (the file, its path from its folder, the folder its relative names start from, prefix)
    sources = [(f, rel(root, f), f.parent, "") for f in files if not (place and is_tracking(rel(root, f)))]
    if place is not None and s.get("_place_citing", True):
        sources += [(f, rel(place.folder, f), (root / rel(place.folder, f)).parent, f"[{place.shown}] ")
                    for f in globbed(place.folder, s.get("files", []))[0] if is_tracking(rel(place.folder, f))]
    tracked = tracked_paths(root)

    def state_of(path):
        """"here" (tracked, where git is, and on disk), "untracked" (on disk only) or None, for a path from root;
        a tracking file in the place it is read from."""
        if path == ".":
            return "here"
        folder, held = root, tracked
        if place is not None and is_tracking(path):
            folder, held = place.folder, place.tracked
        if not (folder / path).exists():
            return None
        return "here" if held is None or path in held else "untracked"

    for f, shown, home, prefix in sources:
        if (root / shown).resolve() in skip:
            continue
        counts["files"] += 1
        in_kept = (root / shown).resolve() in kept
        fence = None
        for n, line in enumerate(read(f).splitlines(), 1):
            m = FENCE.match(line)
            if fence:
                if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                    fence = None
                continue
            if m:
                fence = m.group(1)
                continue
            for span in CODE_SPAN.finditer(line):
                inner = span.group(2)
                for word in re.finditer(r"\S+", inner):
                    token = word.group(0)
                    before = line[:span.start()] + inner[:word.start()]
                    after = inner[word.end():] + line[span.end():]
                    listed = SPAN_LIST.sub("", line[:span.start()]) + inner[:word.start()]
                    token = re.sub(r"(?:::\S*|:\d+(?:-\d+)?)$", "", token.strip("()[],;:'\"").rstrip("."))
                    if any(c in PATTERN_CHARS for c in token) or "..." in token:
                        if PATH_TOKEN.search(token):
                            counts["patterns"] += 1
                        continue
                    if not PATH_TOKEN.fullmatch(token):
                        continue
                    if "://" in token or token.startswith(("/", "~", "$")):
                        counts["outside"] += 1
                        continue
                    path = token[2:] if token.startswith("./") else token
                    if path in removed or GONE_BEFORE.search(listed) or GONE_AFTER.search(after):
                        counts["gone"] += 1
                        continue
                    if TO_WRITE_BEFORE.search(before[-80:]) or TO_WRITE_AFTER.search(after):
                        counts["to write"] += 1
                        continue
                    candidates = [(b / path).resolve() for b in bases] + [(home / path).resolve()]
                    inside = [c for c in candidates if c == top or top in c.parents]
                    if not inside:
                        counts["outside"] += 1
                        continue
                    counts["paths"] += 1
                    states = [state_of(rel(root, c)) for c in inside]
                    if "here" in states:
                        continue
                    if aliases is None:
                        names, aliases = project_names(root, tracked)
                        if place is not None:
                            names |= {p.name for p in (place.folder / paths.records()).rglob("*")
                                      if is_tracking(rel(place.folder, p))
                                      and (place.tracked is None or rel(place.folder, p) in place.tracked)}
                    if any(rel(root, c) in aliases for c in inside) or ("/" not in path and path in names):
                        continue
                    untracked = "untracked" in states
                    if tracked is not None and not untracked:
                        disk = disk or project_names(root)
                        untracked = any(rel(root, c) in disk[1] for c in inside) or \
                            ("/" not in path and path in disk[0])
                    if branches is False:
                        branches = branch_files(root, patterns) if patterns else {}
                    held = next((b for b, (on, bare) in (branches or {}).items()
                                 if any(rel(root, c) in on for c in inside) or ("/" not in path and path in bare)), None)
                    if held:
                        counts["on another branch"] += 1
                        on_branch.append(f"`{token}` ({prefix}{shown}:{n}) is on the branch {held}")
                        continue
                    if to_be_written(path, writes):
                        counts["to write"] += 1
                        continue
                    if any(fnmatch.fnmatchcase(path, e) for e in elsewhere):
                        counts["elsewhere"] += 1
                        continue
                    if tracked is not None and ignored(root, [rel(root, c) for c in inside]):
                        counts["ignored"] += 1
                        continue
                    if in_kept and not ("/" in path and any((b / path.split("/")[0]).is_dir() for b in bases)):
                        counts["not written from the root"] += 1
                        continue
                    if untracked:
                        findings.append(("SF", shown, n, f"{prefix}named file exists on disk, but git does not track "
                                         f"it: `{token}`; a clean copy of the project lacks it (stage it, git add, "
                                         "or name a file git holds)"))
                    else:
                        findings.append(("SF", shown, n, f"{prefix}named file does not exist: `{token}`"))
    read_note = ", ".join(f"{v} {k}" for k, v in counts.items())
    note = f"{read_note} (skipped: patterns, outside the project, deleted, to write, on another branch, elsewhere, " \
        "ignored by git, and names in reports and briefs not written from the root)"
    note += "; a file is present when git tracks it and it is on disk" if tracked is not None else \
        "; not in git: a file is present when it is on disk"
    if place is not None:
        note += f"; the tracking files read in {place.shown}"
    if branches is None:
        note += "; git could not list the branches, so no other branch was read"
    return findings, "\n".join([note] + on_branch)


def check_fl(root, s):
    path = root / s["file"]
    if not path.is_file():
        return [("FL", s["file"], 0, "the file is missing")], "no file"
    hook = load_module(".claude/hooks/session_start.py", "session_start_for_gate")
    line = hook.first_line(path)
    if line is not None and re.match(s["pattern"], line):
        return [], f"{s['file']}: first line read"
    n = 0
    if line is not None:
        n = next(i for i, x in enumerate(read(path).splitlines(), 1) if x.strip() and x.strip()[:len(line)] == line)
    shown = (line or "none")[:80]
    return [("FL", s["file"], n, f"the first line under the title is not of the form \"{s['form']}\": {shown}")], \
        f"{s['file']}: first line read"


def state_before(root, rel_path, ref=None, git_root=None):
    """The state file's text before its last change, and which text that is; (None, why) when git has none.
    With `ref`, root is a copy of that branch (git archive), and git is read in `git_root`."""
    if ref:
        last = (git(git_root, "log", "-1", "--format=%H", ref, "--", rel_path) or "").strip()
        before = git(git_root, "show", f"{last}^:{rel_path}") if last else None
        if before is None:
            return None, f"no text on {ref} before the commit that made it"
        return before, f"the text before {last[:7]}, on {ref}"
    head = git(root, "show", f"HEAD:./{rel_path}")
    if head is None:
        return None, "no committed text"
    if read(root / rel_path) != head:
        return head, "the last commit's text"
    last = (git(root, "log", "-1", "--format=%H", "--", rel_path) or "").strip()
    before = git(root, "show", f"{last}^:./{rel_path}") if last else None
    if before is None:
        return None, "no text before the commit that made it"
    return before, f"the text before {last[:7]}"


def state_lines(text):
    """[(number, line read)] of a state file's text: no heading, no blank line, no list mark, spaces folded."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        s = " ".join(line.split())
        s = s[2:] if s.startswith("- ") else s
        if s and not s.startswith("#"):
            out.append((n, s))
    return out


def check_sc(root, s):
    path = root / s["file"]
    if not path.is_file():
        return [], "no state file"
    before, which = state_before(root, s["file"], s.get("_ref"), s.get("_git"))
    if before is None:
        return [], f"{s['file']}: {which}, nothing read"
    old, new = state_lines(before), state_lines(read(path))
    out = []
    if old and new and old[0][1] != new[0][1] and [x for _, x in old[1:]] == [x for _, x in new[1:]]:
        out.append(("SC", s["file"], new[0][0], "the first line under the title changed while the rest of "
                    "the file did not: bring the body up to date too (the skill close, section 3, item 1)"))
    kept = {x for _, x in new}
    hist = root / s["history"]
    history = " ".join(read(hist).split()) if hist.is_file() else ""
    for _, line in old:
        if line not in kept and line not in history:
            out.append(("SC", s["file"], 0, f"a line taken out is not in {s['history']}, where older lines "
                        f"move (the skill close, section 3, item 1): {line[:80]}"))
    return out, f"{s['file']}: compared with {which}"


def check_sz(root, s):
    return size_findings("SZ", root, root / s["file"], words_max=s["words_max"]), f"{s['file']}"


def check_bl(root, s):
    path = root / s["file"]
    if not path.is_file():
        return [("BL", s["file"], 0, "the to-do table is missing")], "no table"
    text = read(path)
    try:
        table = json.loads(text)
    except ValueError as e:
        return [("BL", s["file"], getattr(e, "lineno", 0), f"not valid JSON: {e}")], "not JSON"
    backlog = load_module("tools/backlog_core.py", "backlog_for_gate")
    out = []
    lines = text.splitlines()
    for rid, msg in backlog.faults(table, root):
        at = next((i for i, x in enumerate(lines, 1) if re.search(r'"id":\s*"%s"' % re.escape(rid), x)), 0)
        out.append(("BL", s["file"], at, f"{rid}: {msg}"))
    rows = table.get("rows") if isinstance(table, dict) else None
    return out, f"{len(rows) if isinstance(rows, list) else 0} rows"


def record_order(name):
    """(date, number) of a session record's name; a record without a number is number 1."""
    m = SESSION_RECORD.fullmatch(name)
    return m.group(1), int(m.group(2) or 1)


def closing_entry(text):
    """The lines of a session record's section "## Closing entry", or None when the record has none."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if re.match(r"##\s+Closing entry\s*$", line)]
    if not starts:
        return None
    body = lines[starts[0] + 1:]
    end = next((i for i, line in enumerate(body) if re.match(r"##?\s", line)), len(body))
    return body[:end]


def closing_heading(text):
    """The first heading of a close in a session record (CLOSING_HEADING), without spaces at its end, or None
    when the record has none: then it may be the open session's."""
    return next((line.rstrip() for line in text.splitlines() if CLOSING_HEADING.match(line)), None)


def lists_its_failures(entry):
    """The closing entry holds the bullet on test failures, with a list after its label."""
    for i, line in enumerate(entry):
        m = FAILURES_LABEL.match(line)
        if m:
            below = [l for l in entry[i + 1:] if l.strip()]
            return bool(m.group(1).strip(" .;:")) or bool(below and re.match(r"\s+[-*] \S", below[0]))
    return False


def missing_lists(records, since):
    """The names of the closed session records ({name: text}) dated `since` or later that lack the heading
    "## Closing entry", or whose closing entry lacks the list. Every record but the newest is closed, and the
    newest too once it has a heading of a close (closing_heading())."""
    names = sorted((n for n in records if SESSION_RECORD.fullmatch(n)), key=record_order)
    out = []
    for name in names:
        if record_order(name)[0] < since:
            continue
        entry = closing_entry(records[name])
        if entry is None and name == names[-1] and closing_heading(records[name]) is None:
            continue   # the open session's record: no heading of a close yet
        if entry is None or not lists_its_failures(entry):
            out.append(name)
    return out


def check_ce(root, s):
    since = s.get("from")
    if not isinstance(since, str) or not DATE.fullmatch(since):
        raise SettingsError(f"CE: from must be a date, YYYY-MM-DD, from which the session records list their test "
                            f"failures: {since!r}")
    folder = root / s["folder"]
    records = {p.name: read(p) for p in sorted(folder.glob("SESSION_*.md")) if p.is_file()} if folder.is_dir() else {}
    out = []
    for name in missing_lists(records, since):
        if closing_entry(records[name]) is None:
            other = closing_heading(records[name])
            why = "a closed session record without the heading \"## Closing entry\"" + (
                f" (it closes under \"{other}\")" if other else "")
        else:
            why = "its closing entry lacks the list of the session's test failures"
        out.append(("CE", f"{s['folder']}/{name}", 0, f"{why}: the closing entry holds a bullet whose bold label starts "
                    "\"Test failures\", then each failure with its cause or the to-do row of its analysis (\"none\" is "
                    "a list), on the same line or as indented bullets below it"))
    dated = sum(1 for n in records if SESSION_RECORD.fullmatch(n) and record_order(n)[0] >= since)
    return out, f"{dated} session records dated {since} or later, in {s['folder']}"


def check_rs(root, s):
    return size_findings("RS", root, root / s["file"], lines_under=s["lines_under"]), s["file"]


def version_of(text):
    """The number in the "(version N)" of a text's line 1, as a tuple; None when there is none."""
    m = VERSION_NUMBER.search(text.split("\n", 1)[0])
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def check_vr(root, s):
    branch = s["branch"]
    ref = next((r for r in (branch, f"origin/{branch}") if git(root, "rev-parse", "--verify", "--quiet", f"{r}^" + "{commit}")),
               None)
    if ref is None:
        return [], f"no git, or no branch {branch} or origin/{branch}: nothing compared"
    answers = s.get("answers")
    if answers and (root / answers).is_file():
        theirs = git(root, "show", f"{ref}:./{answers}")
        if theirs is not None and theirs != read(root / answers):
            return [], (f"{answers} differs from {ref} (a base update or a new private folder renders the rules "
                        "again): nothing compared")
    out, n = [], 0
    shown = lambda v: ".".join(map(str, v)) if v else "none"
    for f in s.get("files", []):
        before = git(root, "show", f"{ref}:./{f}") if (root / f).is_file() else None
        if before is None:
            continue   # not on the branch: a new file
        n += 1
        now = read(root / f)
        if now == before:
            continue
        old, new = version_of(before), version_of(now)
        if new is None or (old is not None and new <= old):
            out.append(("VR", f, 1, f"changed since {ref}, but the version number in line 1 did not rise "
                        f"({shown(old)} on {ref}, {shown(new)} here): a change of this file raises it"))
    return out, f"{n} files compared with {ref}"


def check_cm(root, s):
    return size_findings("CM", root, root / s["file"], lines_under=s["lines_under"]), s["file"]


def check_sk(root, s):
    files, _ = globbed(root, [s["files"]])
    if not files:
        return [("SK", s["files"], 0, "no skill's main file matches: the check would test nothing")], "no file"
    out = []
    for f in files:
        out += size_findings("SK", root, f, lines_under=s["lines_under"])
    return out, f"{len(files)} skills"


def check_js(root, s):
    out, n = [], 0
    for folder in task_folders(root, s["folders"]):
        series = job_series(folder)
        records = sorted(folder.glob("JOB_*.md"))
        numbered = [(int(m.group(1) or 1), r) for r in records for m in [series.fullmatch(r.name)] if m]
        current = [max(numbered)[1]] if numbered else []
        current += [r for r in records if not series.fullmatch(r.name)]
        for r in current:
            n += 1
            out += size_findings("JS", root, r, bytes_max=s["bytes_max"])
    return out, f"{n} current job records"


def check_ow(root, s):
    remarks = load_module("tools/list_owner_remarks.py", "owner_remarks_for_gate")
    out, n = [], 0
    for folder in task_folders(root, s["folders"]):
        series = job_series(folder)
        for r in sorted(folder.glob("JOB_*.md")):
            m = series.fullmatch(r.name)
            if m and int(m.group(1) or 1) > 1:
                continue   # a continuation opens with a pointer to the record before it
            n += 1
            lines = read(r).splitlines()
            first = next(((i, h) for i, h, _ in remarks.scan(lines) if h is not None and lines[i].startswith("##")), None)
            if first is None or not remarks.same_heading(first[1], remarks.WORDS):
                at, shown = (first[0] + 1, f"\"{first[1]}\"") if first else (0, "none")
                out.append(("OW", rel(root, r), at, f"the record's first section is not \"{remarks.WORDS}\" (it is "
                            f"{shown}): a job record opens with the owner's words, verbatim (records/RULES.md, section 8)"))
    return out, f"{n} job records"


def check_st(root, s):
    patterns = s.get("files", [])
    files, empty = globbed(root, patterns)
    out = [("ST", g, 0, "this pattern of the style check finds no file") for g in empty]
    skip = exempt_files(root, s, "ST")
    style = load_module("tools/check_style.py", "check_style_for_gate")
    n = 0
    for f in files:
        if f.resolve() in skip:
            continue
        n += 1
        for line, flag, detail in style.check(f):
            out.append(("ST", rel(root, f), line, f"{flag} {detail}"))
    return out, f"{n} files" if patterns else "no file listed"


def project_files(root, excluded):
    """The project's files, relative to root: those git tracks, with the new files it does not
    ignore; every file when root is not in git. Never a file under a folder of `excluded`."""
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                           capture_output=True, text=True, timeout=60)
        listed = r.stdout.split("\0") if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        listed = None
    if listed is None:
        listed = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    return sorted(f for f in set(listed) if f and not set(pathlib.PurePosixPath(f).parts[:-1]) & set(excluded))


def stem_ends(name):
    """Where a mark may end: the name's end, and the end of the name without up to two extensions."""
    ends, stem = {len(name)}, name
    for _ in range(2):
        m = EXTENSION.search(stem)
        if not m or m.start() == 0:
            break
        stem = stem[:m.start()]
        ends.add(len(stem))
    return ends


def name_mark(name):
    """The version or copy mark that ends a file or folder name's stem, or "copy of" at its start; else None."""
    if COPY_START.search(name):
        return "copy of"
    ends = stem_ends(name)
    for pattern in (VERSION_MARK, COPY_MARK):
        for start in range(len(name)):
            m = pattern.match(name, start)
            if m and m.end() in ends:
                return m.group(0).strip("_-. ") or m.group(0)
    return None


def check_vn(root, s):
    skip, folders = set(), set()
    for e in s.get("exempt", []):
        named = [k for k in ("file", "folder") if isinstance(e, dict) and str(e.get(k, "")).strip()]
        if len(named) != 1 or not str(e.get("reason", "")).strip():
            raise SettingsError(f"VN: each exempt entry needs a file or a folder, and its reason: {e!r}")
        if named[0] == "file":
            skip.add((root / e["file"]).resolve())
        else:
            folders.add(pathlib.PurePosixPath(e["folder"].strip()).as_posix())
    # Below an exempted folder, its name is not read where a file carries it, as JOB_<task>.md does.
    carried = lambda at, part: next((part.replace(pathlib.PurePosixPath(d).name, "x") for d in folders
                                     if at.startswith(d + "/")), part)
    files = project_files(root, s.get("excluded_folders", []))
    out, seen = [], set()
    for f in files:
        if (root / f).resolve() in skip:
            continue
        parts = pathlib.PurePosixPath(f).parts
        for i, part in enumerate(parts):
            at = "/".join(parts[:i + 1])
            if at in folders:
                continue
            mark = name_mark(carried(at, part))
            if mark:
                if at not in seen:
                    seen.add(at)
                    out.append(("VN", at, 0, f"the name {part!r} carries a version or copy mark ({mark!r}): "
                                "git keeps the versions; rename it, or exempt it with its reason"))
                break
    return out, f"{len(files)} file names"


FORM_SHOWN = {"briefs": "BRIEF_<name>.md", "reports": "<TYPE>_<name>.md, with TYPE in capitals (VERIFY_, BUILD_ ...)",
              "cards": "CARD_<name>.json"}


def check_tn(root, s):
    work = root / s["folder"]
    skip = exempt_files(root, s, "TN")
    if not work.is_dir():
        return [], "no work folder"
    out, first, n = [], {}, 0
    for task in sorted(p for p in work.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if DATE_NAME.search(task.name):
            out.append(("TN", rel(root, task), 0, "a task folder is named by its task, never by a date "
                        "(records/RULES.md, section 8)"))
        for p in sorted(task.rglob("*")):
            parts = p.relative_to(task).parts
            if (not p.is_file() or parts[0] == "scripts" or p.name == "README.md" or p.resolve() in skip
                    or paths.final_name(p.name) is not None
                    or any(x.startswith(".") or x == "__pycache__" for x in parts)):
                continue
            if len(parts) == 2 and parts[0] in RECORD_FORMS:
                if not RECORD_FORMS[parts[0]].fullmatch(p.name):
                    out.append(("TN", rel(root, p), 0, f"a file of {parts[0]}/ is named {FORM_SHOWN[parts[0]]} "
                                "(records/RULES.md, section 8)"))
            elif not (len(parts) == 1 and p.name.startswith(("JOB_", "PLAN_"))):
                continue   # a document of the task, or a file deeper down
            n += 1
            if p.name in first:
                out.append(("TN", rel(root, p), 0, f"another record has this name, {first[p.name]}: a record's "
                            "file name carries \"a short name no other record uses\" (records/RULES.md, "
                            "section 8)"))
            else:
                first[p.name] = rel(root, p)
    return out, f"{n} records of task folders"


def check_wp(root, s):
    work = root / s["folder"]
    if not work.is_dir():
        return [], "no work folder"
    out, n = [], 0
    for task in sorted(p for p in work.iterdir() if p.is_dir() and not p.name.startswith(".")):
        reports = task / "reports"
        for p in sorted(reports.iterdir()) if reports.is_dir() else []:
            if not p.is_file():
                continue
            n += 1
            final = paths.final_name(p.name)
            if final is not None:
                out.append(("WP", rel(root, p), 0, f"a report left under its work-in-progress name: its agent "
                            f"renames it to {final} as its last act (the standing block, item 10). Read it: rename "
                            "it if it is whole, else relaunch its agent"))
    return out, f"{n} files of reports/ folders"


def check_ix(root, s):
    index = load_module("tools/doc_index.py", "doc_index_for_gate")
    problems, n = index.problems(root, s["file"])
    return [("IX", s["file"], line, msg) for line, msg in problems], f"{n} current documents"


def check_src(root, s):
    path = root / s["file"]
    if not path.is_file():
        return [], "no answers file"
    m = SRC_PATH.search(read(path))
    if not m:
        return [], "no source named"
    source = m.group(1).strip("'\"")
    if source.startswith(REMOTE_SOURCE):
        return [], f"source {source}"
    line = read(path)[:m.start()].count("\n") + 1
    return [("SRC", s["file"], line, f"the project was made from a local folder, {source}: a later copier update "
             "on another machine cannot find it. Make projects from the base's address (gh:owner/name); the answers file is never "
             "edited by hand (the skill base-update, section 1), so tell the owner")], f"source {source}"


class NotRead(Exception):
    """What a check could not read, in words: said, never a finding."""


def session_agents(root, sid, transcript=None):
    """Check AR's reading, its one home: the agents of session `sid` launched on a brief of the project at
    `root`, as tools/relaunch.py reads them (read_agent(): "state", "id", the two paths ...), Claude Code's two
    read-only agents left out; each with "settled": why it no longer counts, or None (relaunch.settled()).
    Returns ([(agent, the last brief it names, a path)], [why, for each agent transcript that cannot be
    read], the count of agent transcripts). `transcript`: the session's transcript, when the caller has it.
    Raises NotRead without a session id of the right form or without the session's transcript. The start
    hook calls it at a resume (.claude/hooks/session_start.py), the context hook past its threshold
    (.claude/hooks/context_watch.py)."""
    root = pathlib.Path(root)
    if not isinstance(sid, str) or not SESSION_ID.fullmatch(sid):
        raise NotRead("no session id is known: CLAUDE_CODE_SESSION_ID is not set and no --session is given, "
                      "so this session's agents were not read")
    relaunch = load_module("tools/relaunch.py", "relaunch_for_gate")
    if transcript is None:
        transcript, why = relaunch.transcript_module.session_transcript(sid)
    else:
        transcript, why = pathlib.Path(transcript).expanduser(), None
    if transcript is None:
        raise NotRead(f"no transcript of session {sid}: {why}, so its agents were not read")
    read_only = load_module("tools/check_agent_types.py", "agent_types_for_gate").READ_ONLY_BUILT_INS
    folder = relaunch.subagents_folder(transcript)
    files = sorted(p for p in folder.glob("agent-*.jsonl") if p.is_file()) if folder.is_dir() else []
    agents, unread = [], []
    for path in files:
        try:
            agent = relaunch.read_agent(path, root)
        except (relaunch.Unreadable, OSError) as e:
            unread.append(str(e))
            continue
        if agent is None:
            unread.append(f"the agent transcript {path} has no rows yet")
            continue
        briefs = [b for b in agent["briefs"] if b.is_file() and b.is_relative_to(root.resolve())]
        if briefs and agent["type"] not in read_only:
            agents.append((agent, briefs[-1]))
    stops = relaunch.read_stops(root, sid)
    for agent, brief in agents:
        agent["settled"] = relaunch.settled(agent, brief, agents, stops)
    return agents, unread, len(files)


def check_ar(root, s):
    sid = s.get("_session") or os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    try:
        agents, unread, total = session_agents(root, sid)
    except NotRead as e:
        return [], NOT_READ + str(e)
    relaunch = load_module("tools/relaunch.py", "relaunch_for_gate")
    out, n, left = [], len(agents), []
    for agent, brief in agents:
        if agent["settled"]:
            left.append(f"{agent['id']}, {agent['settled']}")
        elif agent["state"] != "finished":
            out.append(("AR", rel(root, brief), 0, f"an agent of this session launched on this brief has not "
                        f"finished: {relaunch.describe(agent)}. Running: wait for its report; if a restart stopped it, "
                        "launch the brief again with a message that names those two paths (the relaunch rule). "
                        "Paused: it ended a turn without its report; resume it, or wait for the work it waits on. "
                        "Stopped by the owner, its brief not to be run again: record the stop with the whole of "
                        "their message or card answer that stops it, python3 tools/relaunch.py stopped "
                        f"{agent['id']} --words \"<the whole of their message or card answer>\". "
                        "File its report before the close; a switch waits for every agent"))
    note = f"{n} agents of this project's briefs among {total} agent transcripts of session {sid}"
    if left:
        note += f"; {len(left)} no longer counted: " + "; ".join(left)
    if unread:
        note = NOT_READ + f"{len(unread)} agent transcripts of session {sid}: {'; '.join(unread)}. Read: {note}"
    return out, note


def brief_units(text):
    """The paragraphs, list items, headings and table rows of a brief, outside fenced code blocks and quoted
    blocks: each a list of (line number, line)."""
    units, unit, fence = [], [], None
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            continue
        bare = line.strip()
        if m or not bare or bare.startswith(">") or bare.startswith(("#", "|")) or LIST_ITEM.match(line):
            if unit:
                units.append(unit)
            unit = []
            if m:
                fence = m.group(1)
                continue
            if not bare or bare.startswith(">"):
                continue
            if bare.startswith(("#", "|")):
                units.append([(n, line)])
                continue
        unit.append((n, line))
    if unit:
        units.append(unit)
    return units


def without_files(text):
    """A clause with every file it names replaced by FILE, so that a name holds no word the check reads."""
    return PATH_TOKEN.sub("FILE", RECORD_NAME.sub("FILE", text))


def named_records(text):
    """Each record a brief's text names, as (line, the record as written, its kind, verdict): "pass", or the
    key of its finding in BR_FIXES ("none", "source", "whole"). The rules: the docstring, check BR."""
    out, writes = [], False
    for unit in brief_units(text):
        if unit[0][1].lstrip().startswith("#"):
            writes = bool(WRITE_HEADING.match(unit[0][1].strip()))
        if writes:
            continue
        joined, starts, at = "", [], 0
        for n, line in unit:
            starts.append((at, n))
            joined += line + " "
            at = len(joined)
        cuts = [0] + [m.end() for m in SENTENCE_END.finditer(joined)] + [len(joined)]
        sentences = [(a, b) for a, b in zip(cuts, cuts[1:]) if joined[a:b].strip()]
        for i, (a, b) in enumerate(sentences):
            kept = []
            for m in RECORD_NAME.finditer(joined, a, b):
                before = re.sub(r"[`'\"(\[]+$", "", joined[a:m.start()])
                rest = joined[m.end():b]
                located = LOCATOR.match(rest)
                after = re.sub(r"^[`'\")\]]+", "", rest[located.end():] if located else rest)
                if (TO_WRITE_BEFORE.search(before[-80:]) or TO_WRITE_AFTER.search(after) or OWN_REPORT.search(before)
                        or GONE_BEFORE.search(before) or GONE_AFTER.search(after)):
                    continue
                kept.append(m)
            groups = []
            for m in kept:
                if groups and GROUP_JOIN.fullmatch(joined[groups[-1][-1].end():m.start()]):
                    groups[-1].append(m)
                else:
                    groups.append([m])
            later = []
            for c, d in sentences[i + 1:]:
                if RECORD_NAME.search(joined, c, d) or PATH_TOKEN.search(joined, c, d):
                    break
                later.append(joined[c:d])
            whole_later = any(BR_IT_WHOLE.search(s) and BR_READ.search(s) for s in later)
            later = " ".join(later)
            for g, group in enumerate(groups):
                start = groups[g - 1][-1].end() if g else a
                end = groups[g + 1][0].start() if g + 1 < len(groups) else b
                clause = without_files(joined[start:end])
                part = (any(LOCATOR.match(joined, m.end()) for m in group) or BR_PART.search(clause)
                        or BR_PART.search(later) or PART_ID.search(clause))
                if BR_NOT_READ.search(clause) or BR_NOT_READ.search(later):
                    verdict = "pass"
                elif part and (BR_IT_WHOLE.search(clause) and BR_READ.search(clause) or whole_later):
                    verdict = "whole"
                elif BR_QUOTED.search(clause) and not BR_READ.search(clause):
                    verdict = "source"
                elif part or BR_WHOLE.search(clause) or BR_WHOLE.search(later):
                    verdict = "pass"
                else:
                    verdict = "none"
                for m in group:
                    line = next(n for s, n in reversed(starts) if s <= m.start())
                    token = m.group(1)
                    name = token.rsplit("/", 1)[-1]
                    kind = next((k for prefix, k in RECORD_KINDS if name.startswith(prefix)), "report")
                    out.append((line, token, kind, verdict))
    return out


def brief_problems(path):
    """BR's findings on one brief, as (line, message)."""
    return [(line, BR_FIXES[verdict].format(kind=kind, token=token))
            for line, token, kind, verdict in named_records(read(path)) if verdict != "pass"]


def check_br(root, s):
    files, _ = globbed(root, s.get("files", []))
    skip = exempt_files(root, s, "BR")
    out, n, named = [], 0, 0
    for f in files:
        if f.resolve() in skip:
            continue
        n += 1
        found = brief_problems(f)
        named += len(named_records(read(f)))
        out += [("BR", rel(root, f), line, msg) for line, msg in found]
    return out, f"{n} briefs, {named} records named in them, {len(skip)} briefs exempted"


def brief_findings(path, root=CODE_ROOT, config=None):
    """BR's findings on one brief (a path from root), as the gate prints them; none where the settings do not
    enable BR, where BR's `files` do not hold the brief, or where they exempt it. The launch guard
    (.claude/hooks/guard_launch.py) refuses a launch on them. Raises SettingsError on a settings error."""
    root = pathlib.Path(root)
    cfg = load_settings(root, config)
    if "BR" not in cfg["enabled_checks"]:
        return []
    s = expand(cfg["BR"])
    brief = (root / path).resolve()
    files, _ = globbed(root, s.get("files", []))
    if brief not in {f.resolve() for f in files} or brief in exempt_files(root, s, "BR"):
        return []
    return [f"BR {path}:{line} {msg}" for line, msg in brief_problems(brief)]


def check_su(root, s):
    record = load_module("tools/suite_record.py", "suite_record_for_gate")
    own = os.environ.get(record.RUN_ENV, "")
    out, n, inside = [], 0, 0
    for folder, found, live in record.markers(root):
        n += 1
        path = folder / record.MARKER
        if own and str(found.get("pid")) == own:
            inside += 1
            continue
        where = "" if folder.resolve() == root.resolve() else f" in the worktree {folder}"
        if live is False:
            out.append(("SU", rel(root, path), 0, f"a stale marker of a suite run{where}: its process no longer runs, "
                        f"so the run ({record.described(found)}) ended without removing it, killed or stopped by a "
                        f"restart. Read its log, then remove the marker ({path}), or start the run again, which "
                        "replaces it"))
        else:
            out.append(("SU", rel(root, path), 0, f"a run of the suite is in progress{where}: "
                        f"{record.described(found)}. Wait until it ends and its marker is gone, and read its result "
                        "(python3 tools/suite_record.py) before the close: a close that commits during a run commits "
                        "content the run has not finished testing"))
    note = f"{n} markers of suite runs in the worktrees"
    if inside:
        note += f", {inside} of the run this gate runs inside ({record.RUN_ENV}), not counted"
    return out, note


CHECKS = {"SF": check_sf, "FL": check_fl, "SZ": check_sz, "SC": check_sc, "BL": check_bl, "CE": check_ce, "RS": check_rs, "VR": check_vr,
          "CM": check_cm, "SK": check_sk, "JS": check_js, "OW": check_ow, "ST": check_st, "VN": check_vn,
          "TN": check_tn, "BR": check_br, "WP": check_wp, "AR": check_ar, "SU": check_su, "IX": check_ix,
          "SRC": check_src}


def load_settings(root, config=None):
    path = pathlib.Path(config) if config else root / CONFIG
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise SettingsError(f"cannot read the settings {path}: {e}")
    except ValueError as e:
        raise SettingsError(f"the settings {path} are not valid JSON: {e}")
    enabled = cfg.get("enabled_checks") if isinstance(cfg, dict) else None
    if not isinstance(enabled, list):
        raise SettingsError(f"{path}: enabled_checks must be a list of codes")
    for code in enabled:
        if code not in CHECKS:
            raise SettingsError(f"{path}: unknown check {code!r}; the codes are {', '.join(ORDER)}")
        if not isinstance(cfg.get(code), dict):
            raise SettingsError(f"{path}: check {code} is enabled but has no settings under its code")
    return cfg


def run_one(code, root, s, prefix=""):
    """(findings, what it read) of one check, each message after `prefix`; a crash is a finding."""
    try:
        found, note = CHECKS[code](root, s)
    except SettingsError:
        raise
    except Exception as e:  # a check never skips in silence
        found, note = [("X", "tools/closeout.py", 0, f"check {code} crashed: {type(e).__name__}: {e}")], "crashed"
    return sorted(((c, f, n, prefix + m) for c, f, n, m in found), key=lambda f: (f[1], f[2])), note


def run(root=CODE_ROOT, config=None, only=None, others=True, session=None):
    """Run the enabled checks (or the codes in `only`, enabled or not) on the project at root.
    `session`: the session whose agents AR reads (by default CLAUDE_CODE_SESSION_ID).

    With the full tracking, in git: on a wip/ branch or a detached HEAD, the tracking files
    are read on the default branch (default_place()), a rebase under way counting as on the
    branch it replays (rebased()); on the default branch, with `others`,
    the file checks also run on the worktree of each local wip/ branch (wip_worktrees()),
    but SC, whose file is the default branch's.

    Returns (findings, read): findings as (code, file, line, message), in the order of ORDER, then
    those of the other worktrees; read as {code: what the check read}, and under WHERE the notes of
    where it read, when it read elsewhere. Raises SettingsError on a settings error."""
    root = pathlib.Path(root)
    cfg = load_settings(root, config)
    codes = [c for c in ORDER if c in (only if only is not None else cfg["enabled_checks"])]
    for code in codes:
        if not isinstance(cfg.get(code), dict):
            raise SettingsError(f"check {code} has no settings under its code")
    findings, seen, notes, place, others_found = [], {}, [], None, []
    try:
        try:
            setting = layout(root)
        except Exception as e:   # never a silent skip: the branches' reading is a finding
            setting = None
            findings.append(("X", "tools/closeout.py", 0, f"the branches could not be read: {type(e).__name__}: {e}"))
        if setting:
            branch, default, _ = setting
            if (branch is None or branch.startswith("wip/")) and any(c in TRACKING_CHECKS + ("SF",) for c in codes):
                try:
                    place, note = default_place(root, setting[2], default)
                except Exception as e:
                    note = f"the tracking files read in this folder, whose copies may be stale: {default} could not be read"
                    findings.append(("X", "tools/closeout.py", 0, f"the default branch's copy could not be read: "
                                     f"{type(e).__name__}: {e}"))
                notes.append(note)
            elif branch == default and others:
                others_found, more = wip_worktrees(root)
                notes += more
        for code in codes:
            s, at, prefix = expand(cfg[code]), root, ""
            if place is not None and code in TRACKING_CHECKS:
                at, prefix = place.folder, f"[{place.shown}] "
                if place.ref:
                    s = dict(s, _ref=place.ref, _git=str(root))
            elif place is not None and code == "SF":
                s = dict(s, _place=place)
            if code == "AR" and session:
                s = dict(s, _session=session)
            found, seen[code] = run_one(code, at, s, prefix)
            findings += found
        for branch, folder in others_found:
            findings += other_worktree(root, folder, branch, setting[1], codes, cfg)
    finally:
        if place is not None:
            place.close()
    if notes:
        seen[WHERE] = "\n".join(notes)
    return findings, seen


def other_worktree(root, folder, branch, default, codes, cfg):
    """The file checks of this run, but SC, on the worktree of a wip/ branch, with its own settings where it
    has them; each message starts with [<branch>]. Its tracking files are this folder's, the default branch's."""
    prefix = f"[{branch}] "
    try:
        wcfg = load_settings(folder) if (folder / CONFIG).is_file() else cfg
    except SettingsError as e:
        return [("X", "tools/closeout.py", 0, f"{prefix}its settings cannot be read, so it was not checked: {e}")]
    out = []
    home = Place(root, default)
    for code in codes:
        if code not in FILE_CHECKS or code in TRACKING_CHECKS or code not in wcfg["enabled_checks"] \
                or not isinstance(wcfg.get(code), dict):
            continue
        s = expand(wcfg[code])
        if code == "SF":
            s = dict(s, _place=home, _place_citing=False)
        out += run_one(code, folder, s, prefix)[0]
    return out


def findings_naming(path, root=CODE_ROOT, config=None):
    """The file checks' findings on one file (a path from root), or that name it, as the gate prints them.
    The hook after a write (.claude/hooks/after_write.py) runs them on a brief when it is written; the
    other worktrees are not read."""
    findings, _ = run(root, config, file_checks(root, config), others=False)
    return [f"{c} {f}:{n} {m}" for c, f, n, m in findings if f == path or path in m]


EXEMPTIONS = ("exempt", "removed", "elsewhere")


def reasonless(cfg):
    """Each entry of a check's exempt, removed or elsewhere list that gives no reason, as "<code> <list>
    <entry>". The file guard (.claude/hooks/guard_files.py) refuses a write of the settings that adds one."""
    out = []
    for code, s in (cfg.items() if isinstance(cfg, dict) else ()):
        for key in EXEMPTIONS if isinstance(s, dict) else ():
            for e in s.get(key) if isinstance(s.get(key), list) else ():
                if not isinstance(e, dict) or not str(e.get("reason", "")).strip():
                    out.append(f"{code} {key} {json.dumps(e)}")
    return out


def file_checks(root=CODE_ROOT, config=None):
    """The file checks (FILE_CHECKS) the settings enable, in order."""
    enabled = load_settings(pathlib.Path(root), config)["enabled_checks"]
    return [c for c in FILE_CHECKS if c in enabled]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(CODE_ROOT), help="the project folder (default: this script's project)")
    ap.add_argument("--config", help="the settings file (default: tools/closeout.json under the root)")
    ap.add_argument("--verbose", action="store_true", help="also print what each check read")
    ap.add_argument("--file-checks", action="store_true",
                    help="run only the enabled checks of the records and the work folder's names (FILE_CHECKS)")
    ap.add_argument("--session", help="the session whose agents the check AR reads (default: CLAUDE_CODE_SESSION_ID)")
    args = ap.parse_args(argv)
    try:
        only = file_checks(args.root, args.config) if args.file_checks else None
        findings, seen = run(args.root, args.config, only, session=args.session)
    except SettingsError as e:
        print(f"closeout: {e}", file=sys.stderr)
        return 2
    for code, f, line, msg in findings:
        print(f"{code} {f}:{line} {msg}")
    for line in seen.pop(WHERE, "").split("\n"):
        if line:
            print(f"# Read: {line}")
    if args.verbose:
        for code, note in seen.items():
            for line in note.split("\n"):
                print(f"# {code}: {line}")
    for code, note in seen.items():
        if note.startswith(NOT_READ):
            print(f"closeout: {code} {note}", file=sys.stderr)
    tail = " (file checks only)" if args.file_checks else ""
    print((f"GATE: {len(findings)} FINDINGS" if findings else "GATE: CLEAN") + tail)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
