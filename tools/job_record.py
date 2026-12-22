#!/usr/bin/env python3
"""job_record.py: the entries the hooks write into a job record themselves, and their notes.

The hooks after a launch (.claude/hooks/after_agent.py) and after a question card
(.claude/hooks/after_card.py) write what they saw into the task's open job record,
work/<task>/JOB_<task>.md or its last continuation, JOB_<task>_<n>.md (record_of_task()) (in
the private folder, if the project has one: tools/project_paths.py), as an entry of its own at
the end of the file: a heading "### <date> - <what>, written by a hook", then its lines. The
hook at an agent's return (.claude/hooks/agent_return.py) writes there only outside auto
mode, a note on a report that fails its checks. A record is added to; no earlier entry is
changed (records/RULES.md, section 8). A hook writes no entry when the job record does not
exist, and none into a closed record, one whose task has a later JOB_<task>_<n>.md: append()
writes such an entry into the task's open record.

Which job record:
  - of a brief: the task folder that holds the brief, work/<task>/briefs/BRIEF_<name>.md;
  - of a card: the job record of the plan whose fingerprint the card carries; else choose():
      - the open record of the task whose record this session wrote in last, which remember()
        keeps in .claude/state/job_<session id>: that record, or its task's later one when it
        has closed since;
      - else, on a branch wip/<task> (records/RULES.md, section 9), that task's open record,
        and none when that task has no job record;
      - else the open record of the one task that has job records;
      - else none, with the reason: several tasks have job records, and nothing says which
        one the session works on. The hook after a card then writes nothing and tells the
        coordinator why, so that the coordinator writes the answers by hand where they belong.
    No choice rests on a file's times, which a fresh clone does not keep.

The notes. A hook that sees a return queues a note with add_note(); take_notes() gives the
queued notes once, to the next hook that can show them to the coordinator (after a launch,
on the owner's message, at the end of a reply). A reminder on a reply's wording, queued by the
stop hook with add_note(..., reminder=True), waits for a hook that shows it without a turn of
its own: the stop hook takes the notes with reminders=False, which leaves the reminders queued,
so that a reminder alone never keeps a reply going. A notes file that cannot be read is never
replaced nor deleted: it is set aside under its name with ".damaged" added, and the error
output says so.

The launch message. launch_message() gives the latest message sent to an agent that names a
brief: its launch, or a later resume that sends it a correction round's brief, so that the hook
at its return checks the round it is in. Claude Code's transcript rows are not documented. Read
as messages: the rows of type "user" that hold text, set aside a tool's result, a row of the
harness ("isMeta": true, e.g., a reminder of the tools), the summary of a compaction
("isCompactSummary": true, which quotes the launch message) and a task's notice of its end
("<task-notification>").

The session's record. note_in_session() adds a line to this session's record,
records/sessions/SESSION_<date>.md as tools/start.py finds it, under the heading READ_HEADING,
added once where the record's last heading is another: the hook after a launch notes there
each launch of one of Claude Code's two read-only agents, which no job record holds. With
light tracking, without tools/start.py, or before the record exists, nothing is written.

The questions answered. answered_questions() reads back the questions and answers the hook
after a card wrote, in every job record of a task; the question check
(.claude/hooks/check_question_hook.py) refuses a question asked again word for word.

The module has no command line; the hooks load it by its path.
"""
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_paths as paths  # noqa: E402

STATE = pathlib.Path(".claude") / "state"
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
BRIEF = re.compile(r"(?:^|[\s`'\"(])((?:/|~/)?(?:[\w.-]+/)*work/([\w.-]+)/briefs/BRIEF_[\w.-]+?\.md)")
REPORT = re.compile(r"((?:(?<![\w~>})\]/])(?:/|~/))?(?:[\w.-]+/)*work/[\w.-]+/reports/[\w.-]+\.md)")
TASK_BRANCH = re.compile(r"wip/([\w.-]+)")     # a task's branch (records/RULES.md, section 9)


def _state(root, name, session):
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session):
        return None
    return pathlib.Path(root) / STATE / f"{name}_{session}.json"


def brief_of(text):
    """(the first brief a text names, its task), or (None, None)."""
    m = BRIEF.search(text or "")
    return (m.group(1), m.group(2)) if m else (None, None)


def messages(path):
    """The texts of the messages sent to an agent, in order, from its transcript at `path` ("~/"
    expanded): its launch, then each resume, as the module's docstring reads them. [] when the
    file cannot be read."""
    out = []
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict) or row.get("type") != "user":
                    continue
                if row.get("isMeta") is True or row.get("isCompactSummary") is True:
                    continue
                content = (row.get("message") or {}).get("content") if isinstance(row.get("message"), dict) else None
                if isinstance(content, list):
                    content = "\n".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text"
                                        and isinstance(b.get("text"), str))
                if isinstance(content, str) and content.strip() and \
                        not content.lstrip().startswith("<task-notification>"):
                    out.append(content)
    except (OSError, TypeError, UnicodeDecodeError):
        return []
    return out


def launch_message(path):
    """The latest message sent to an agent that names a brief (its launch or a resume); without one, its
    first message; "" when there is none or the transcript cannot be read. The rows are Claude Code's,
    not documented; the hooks that read them let the agent go on when they cannot."""
    found = messages(path)
    named = [text for text in found if brief_of(text)[0]]
    return named[-1] if named else (found[0] if found else "")


def reports_named(text):
    return list(dict.fromkeys(REPORT.findall(text or "")))


def open_in(folder, task):
    """The last of JOB_<task>.md, JOB_<task>_2.md, _3 ... in `folder`; None when there is none."""
    folder = pathlib.Path(folder)
    pattern = re.compile(rf"JOB_{re.escape(task)}(?:_(\d+))?\.md")
    found = [(int(m.group(1) or 1), p) for p in (folder.iterdir() if folder.is_dir() else [])
             for m in [pattern.fullmatch(p.name)] if m and p.is_file()]
    return max(found)[1] if found else None


def record_of_task(task, root=ROOT):
    """The task's open job record: the last of JOB_<task>.md, JOB_<task>_2.md, _3 ... (records/RULES.md, section 8)."""
    return open_in(pathlib.Path(root) / paths.work() / task, task)


def task_of(path):
    """The task of a job record's path, .../<task>/JOB_<task>.md or JOB_<task>_<n>.md; None for another path."""
    path = pathlib.Path(path)
    return path.parent.name if re.fullmatch(rf"JOB_{re.escape(path.parent.name)}(?:_\d+)?\.md", path.name) else None


def tasks_with_records(root=ROOT):
    folder = pathlib.Path(root) / paths.work()
    return sorted(p.name for p in (folder.iterdir() if folder.is_dir() else []) if p.is_dir() and open_in(p, p.name))


def branch_of(root):
    """The branch checked out in `root`, or None (no repository, no branch, or git missing). A repository above
    `root` is not read."""
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(pathlib.Path(root).resolve().parent)}
    try:
        r = subprocess.run(["git", "-C", str(root), "symbolic-ref", "--quiet", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def remember(session, path, root=ROOT):
    state = _state(root, "job", session)
    if state is not None and path is not None:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({"record": str(path)}), encoding="utf-8")


def choose(session, root=ROOT):
    """(the open job record of the session's task, or None; the reason, in words), in the order the module's
    docstring gives. No file time is read."""
    root = pathlib.Path(root)
    state = _state(root, "job", session)
    try:
        path = pathlib.Path(json.loads(state.read_text(encoding="utf-8"))["record"]) if state else None
    except (OSError, ValueError, KeyError, TypeError):
        path = None
    task = task_of(path) if path is not None else None
    found = open_in(path.parent, task) if task else None
    if found is not None:
        return found, ("the record this session wrote in last" if found == path else
                       f"the open record of the task {task}, whose closed record {path.name} this session wrote in last")
    branch = branch_of(root)
    m = TASK_BRANCH.fullmatch(branch or "")
    if m:
        found = record_of_task(m.group(1), root)
        return found, (f"the open record of the task the branch {branch} names" if found else
                       f"the branch {branch} names the task {m.group(1)}, which has no job record")
    tasks = tasks_with_records(root)
    if len(tasks) == 1:
        return record_of_task(tasks[0], root), f"the open record of {tasks[0]}, the one task with a job record"
    if not tasks:
        return None, "no task has a job record"
    return None, (f"this session has written in no job record, the branch {branch or '(none)'} is no task's "
                  f"wip/<task>, and {len(tasks)} tasks have one ({', '.join(tasks)}): the hook does not guess")


def current(session, root=ROOT):
    """The open job record of the session's task (choose()); None when none is chosen."""
    return choose(session, root)[0]


def append(path, title, lines, session=None, root=ROOT):
    """Adds an entry at the end of the job record, or of its task's open record when the record has closed (a later
    JOB_<task>_<n>.md exists); returns the record written, or None when there is none."""
    if path is None or not pathlib.Path(path).is_file():
        return None
    task = task_of(path)
    path = (open_in(pathlib.Path(path).parent, task) if task else None) or pathlib.Path(path)
    day = datetime.date.today().isoformat()
    text = pathlib.Path(path).read_text(encoding="utf-8")
    entry = f"\n### {day} - {title}, written by a hook\n\n" + "\n".join(lines).rstrip() + "\n"
    pathlib.Path(path).write_text(text.rstrip("\n") + "\n" + entry, encoding="utf-8")
    remember(session, path, root)
    return path


READ_HEADING = "## Read by Claude Code's read-only agents"


def session_record(session, root=ROOT):
    """This session's record, as tools/start.py finds it, or None (light tracking, no record yet, no start script)."""
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session):
        return None
    if not (pathlib.Path(root) / "tools" / "start.py").is_file():
        return None
    import start
    if not start.tracking_full(root) or start.record_missing(session, root) is not None:
        return None
    marker = start.read_marker(root, session) or {}
    path = pathlib.Path(marker["record"]) if marker.get("record") else None
    return path if path is not None and path.is_file() else None


def note_in_session(session, line, root=ROOT):
    """Adds `line` at the end of this session's record, under READ_HEADING; returns the record, or None."""
    path = session_record(session, root)
    if path is None:
        return None
    text = path.read_text(encoding="utf-8").rstrip("\n")
    heads = [h for h in text.splitlines() if h.startswith("## ")]
    if not heads or heads[-1] != READ_HEADING:
        text += f"\n\n{READ_HEADING}\n"
    path.write_text(text + "\n" + line.rstrip("\n") + "\n", encoding="utf-8")
    return path


def set_aside(state, error, what="the queued notes"):
    """A state file that cannot be read, kept: renamed with ".damaged" added (a free name), and said on the
    error output, named by `what` the file is. The new path, or None when it could not be moved and stays in
    place."""
    aside = next((state.with_name(state.name + (".damaged" if n == 1 else f".damaged{n}")) for n in range(1, 100)
                  if not state.with_name(state.name + (".damaged" if n == 1 else f".damaged{n}")).exists()), None)
    try:
        if aside is not None:
            state.rename(aside)
    except OSError:
        aside = None
    print(f"job_record: {what} {state} could not be read ({type(error).__name__}: {error}); "
          + (f"set aside as {aside.name}." if aside else "left in place."), file=sys.stderr)
    return aside


def read_notes(state):
    """The notes queued in `state`: a list; a file that is not a list of notes raises ValueError."""
    notes = json.loads(state.read_text(encoding="utf-8"))
    if not isinstance(notes, list):
        raise ValueError("not a list of notes")
    return notes


def add_note(session, text, root=ROOT, reminder=False):
    """Queues a note; a reminder (reminder=True) is kept as {"reminder": text}, and one already queued is not added
    again."""
    state = _state(root, "notes", session)
    if state is None:
        return
    try:
        notes = read_notes(state) if state.is_file() else []
    except (OSError, ValueError) as error:
        set_aside(state, error)
        notes = []
    item = {"reminder": text} if reminder else text
    if reminder and item in notes:
        return
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(notes + [item]), encoding="utf-8")


def take_notes(session, root=ROOT, reminders=True):
    """The queued notes, given once; with reminders=False, the reminders stay queued for the next hook."""
    state = _state(root, "notes", session)
    if state is None or not state.is_file():
        return []
    try:
        notes = read_notes(state)
    except (OSError, ValueError) as error:
        set_aside(state, error)
        return []
    kept = [n for n in notes if not reminders and isinstance(n, dict)]
    if kept:
        state.write_text(json.dumps(kept), encoding="utf-8")
    else:
        state.unlink()
    return [n if isinstance(n, str) else n.get("reminder") for n in notes if n not in kept
            and (isinstance(n, str) or isinstance(n, dict) and isinstance(n.get("reminder"), str))]


QUESTION_HEAD = "The question:"
ANSWER_HEAD = "The owner's answer, word for word:"
ANSWERED = re.compile(r"^%s\n\n((?:>.*\n?)+)\n*%s\n\n((?:>.*\n?)+)" % (re.escape(QUESTION_HEAD), re.escape(ANSWER_HEAD)),
                      re.M)


def unquoted(lines):
    return "\n".join(re.sub(r"^> ?", "", x) for x in lines.rstrip("\n").splitlines())


def answered_questions(record):
    """[(question, answer, file)] of the cards answered in a job record and in the other files of its
    task (JOB_<task>.md, JOB_<task>_2.md ...), as the hook after a card wrote them."""
    if record is None:
        return []
    out = []
    for path in sorted(pathlib.Path(record).parent.glob("JOB_*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        out += [(unquoted(m.group(1)), unquoted(m.group(2)), path) for m in ANSWERED.finditer(text)]
    return out


def quoted(text):
    """A text quoted word for word, as the lines of a block quote."""
    return ["> " + line if line.strip() else ">" for line in str(text).splitlines()] or [">"]
