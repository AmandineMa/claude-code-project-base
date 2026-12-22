#!/usr/bin/env python3
"""project_paths.py: the one home of the fixed paths that the tools and hooks read.

Every tool and hook that reads a fixed path of the project (the work folder, the to-do
file, the state files, the allow lists) asks this module for it, and keeps no copy.

The private folder. The Copier question `private_folder` names a folder where the
project keeps its personal data, so that a public copy can leave it out (PIPELINE.md
gives an example). It is written below as PRIVATE when the project is made or updated. It is
set by that answer only, never guessed from a folder that happens to exist.
  - Empty (the default): the work folder is work/, the to-do file TODO.md, the state
    files records/STATE.md, records/STATE_HISTORY.md, records/BACKLOG.json and each
    session's record, records/sessions/SESSION_<date>.md; the allow list of the code
    detector is tools/code_allow.txt.
  - Set, e.g., "data": the work folder is data/work/, the to-do file data/TODO.md, the
    state files data/records/...; the detector reads data/code_allow.txt as well as
    tools/code_allow.txt. A TODO.md at the root is then the public project's own: no
    tool reads or writes it.
The READMEs of the work folder and of the sessions folder, files of the pipeline, move
with their folders, and the register of principles, records/PRINCIPLES.md, with the
records; records/RULES.md and every other file of the base stay where they are.
tools/move_live_files.py carries the live files to their new places when the answer
changes, and tools/export_public.py leaves the folder out of a public copy of the project.

The work-in-progress name. An agent writes its report under the report's name with
IN_PROGRESS added, e.g., work/t/reports/BUILD_parser.md.part, and renames it to its name as
its last act, as item 10 of .claude/skills/coordinator/standing_block.md tells it.
.gitignore ignores the name, so a report half written is neither committed nor read as
done; the gate's check WP (tools/closeout.py) reports one left behind.

The tracking mode. tracking_full() says whether the project keeps full tracking or light
tracking: the answer "tracking" of .copier-answers.yml or, with no such answer, the presence of
tools/backlog.py (BACKLOG_SCRIPT), the full tracking's to-do script. full_answer() reads the
same from the answers' text, for content that is not the folder's own, e.g., a commit's
(tools/suite_record.py, commit_digest()). The git guard reads the mode in is_tracking()
(.claude/hooks/guard_git.py), since with light tracking only, the to-do file counts among the
tracking files (GLOSSARY.md, "Tracking files").

All paths are POSIX strings relative to the project's root; at(rel, root) makes one a
path under a root. The tests pin a layout with the environment variable
PROJECT_PATHS_PRIVATE (tests/conftest.py sets it empty); a session never sets it.

Interface:
  private()          the private folder, "" when none
  live(rel)          rel under the private folder, or rel itself when there is none
  work()             the work folder: "work" or "<private>/work"
  work_index()       the table of current documents: "<work>/README.md"
  todo()             the to-do file of the light tracking: "TODO.md" or "<private>/TODO.md"
  records()          the folder of the live records: "records" or "<private>/records"
  state(), state_history(), backlog(), sessions()
                     records()/STATE.md, /STATE_HISTORY.md, /BACKLOG.json, /sessions
  code_allow()       the detector's allow lists, in order: ["tools/code_allow.txt"],
                     then "<private>/code_allow.txt" when the folder is set
  in_work(rel)       the parts of rel below the work folder, e.g. ("t", "reports", "X.md")
                     for "<work>/t/reports/X.md"; None when rel is not under it
  names()            {name: path} of the above, for the gate's settings ("{work}/*")
  IN_PROGRESS        ".part", the suffix of a report's work-in-progress name
  in_progress(rel)   rel with that suffix: "<rel>.part"
  final_name(rel)    rel without that suffix; None when rel does not end with it
  at(rel, root)      pathlib.Path(root) / rel
  tracking_full(root)
                     True with full tracking, False with light (above); `root` is this
                     project's folder by default
  full_answer(text, backlog)
                     the same, read from the text of .copier-answers.yml, and `backlog`:
                     whether BACKLOG_SCRIPT is there
  ANSWERS, BACKLOG_SCRIPT
                     ".copier-answers.yml" and "tools/backlog.py"
"""
import os
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
PRIVATE = ""
ENV = "PROJECT_PATHS_PRIVATE"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
IN_PROGRESS = ".part"   # .gitignore holds the rule "*.md.part" for it
ANSWERS = ".copier-answers.yml"
BACKLOG_SCRIPT = "tools/backlog.py"   # the full tracking's to-do script


def private():
    """The private folder: the environment's override when set (tests only), else PRIVATE."""
    value = os.environ.get(ENV, PRIVATE).strip().strip("/")
    if value and not NAME.fullmatch(value):
        raise ValueError(f"project_paths.py: the private folder {value!r} is not a plain folder name")
    return value


def live(rel):
    p = private()
    return f"{p}/{rel}" if p else rel


def work():
    return live("work")


def work_index():
    return f"{work()}/README.md"


def todo():
    return live("TODO.md")


def records():
    return live("records")


def state():
    return f"{records()}/STATE.md"


def state_history():
    return f"{records()}/STATE_HISTORY.md"


def backlog():
    return f"{records()}/BACKLOG.json"


def sessions():
    return f"{records()}/sessions"


def code_allow():
    files = ["tools/code_allow.txt"]
    if private():
        files.append(live("code_allow.txt"))
    return files


def in_work(rel):
    parts = pathlib.PurePosixPath(str(rel).replace("\\", "/")).parts
    head = pathlib.PurePosixPath(work()).parts
    return parts[len(head):] if parts[:len(head)] == head else None


def names():
    return {"work": work(), "work_index": work_index(), "todo": todo(), "records": records(),
            "state": state(), "state_history": state_history(), "backlog": backlog(), "sessions": sessions()}


def in_progress(rel):
    return f"{rel}{IN_PROGRESS}"


def final_name(rel):
    rel = str(rel)
    return rel[:-len(IN_PROGRESS)] if rel.endswith(IN_PROGRESS) and len(rel) > len(IN_PROGRESS) else None


def at(rel, root=ROOT):
    return pathlib.Path(root) / rel


def full_answer(text, backlog):
    """True with full tracking: the last answer "tracking" of the answers' `text` is "full"; with no such answer,
    `backlog`, whether BACKLOG_SCRIPT is there."""
    found = re.findall(r"^tracking:[ \t]*(.*)$", text, re.M)
    value = found[-1].strip().strip("'\"") if found else ""
    return value == "full" if value else bool(backlog)


def tracking_full(root=ROOT):
    """True with full tracking: full_answer() on .copier-answers.yml under `root`, and on BACKLOG_SCRIPT there."""
    try:
        text = (pathlib.Path(root) / ANSWERS).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = ""
    return full_answer(text, (pathlib.Path(root) / BACKLOG_SCRIPT).is_file())
