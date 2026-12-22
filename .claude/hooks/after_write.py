#!/usr/bin/env python3
"""PostToolUse hook on Write, Edit, NotebookEdit and Bash: notes on what the coordinator just wrote.

It reads the file the main session wrote, by its path from the top of its repository (a
worktree of the project counts), and adds the notes below. After a Bash command of the main
session it reads each file the command created or changed in the project's repository
(tools/changed_files.py, written(), against the state the skill guard recorded before the
command), and gives the same notes, each with the files it concerns. A write inside an agent
gets none: the input then carries "agent_id". A repeated note stays quiet
(tools/hook_log.py, note()).

1. A new job record, work/<task>/JOB_<task>.md that git does not track yet: run the planning
   checklist of the skill coordinator, section 2, and get the owner's approval of the plan
   before any launch.
2. A brief, work/<task>/briefs/BRIEF_<name>.md: check each path, count and quotation in it
   against the live files before the launch (the skill coordinator, section 6); for a
   checker's brief (one that holds a line "Check size:"), take the report check's snapshot
   first (tools/check_only_report_changed.py). The hook runs the brief's file check
   itself, the gate's file checks (tools/closeout.py, findings_naming()), and adds each
   finding that names the brief.
3. A file of the owner's rules or preferences (records/RULES.md, CLAUDE.md, and the
   register of principles, PRINCIPLES.md in the records folder that tools/project_paths.py
   names), or a brief that names one of them or a skill
   (.claude/skills/): write it only on the owner's yes, show them the entry before and after,
   and quote their words or the ruling for each change (records/RULES.md, section 7). For the
   file itself, the hook adds the change: an Edit's old and new text, or a Write's lines that
   differ from the last commit.
4. A document or a pipeline file the coordinator wrote itself: a file under work/<task>/
   other than the job record, the plan, and what lies in briefs/, reports/, cards/ or
   scripts/; or a file under .claude/skills/, .claude/hooks/, .claude/agents/, tools/ or
   tests/, or PIPELINE.md, GLOSSARY.md or AGENTS.md. Such a file goes to an agent on a brief,
   and to the checks of the job's level (records/RULES.md, sections 3 and 4.1).
5. The state file (or TODO.md with light tracking): a close; before the commit, run the skill
   close, sections 2 and 3, and the close-out gate.
6. A record rewritten: an edit of a session record of an earlier day, or of a job record that
   has a second file (JOB_<task>_2.md beside it), that is not only an addition at the end.
   Such an edit goes against records/RULES.md, section 8.
   An Edit adds at the end when its new text starts with its old text and ends the file; a
   Write, when the file's text at the last commit starts the new text.

What it reads (Claude Code's hooks page, "PostToolUse input"): session_id, agent_id,
tool_name, tool_input (file_path or notebook_path; old_string and new_string of an Edit),
tool_use_id. Its output goes back as "hookSpecificOutput.additionalContext". It never
blocks. Its faults reach Claude after the write and are counted at the close
(tools/hook_log.py, fault()). After a command with no record of the state before it, the
files it wrote get no notes, which it says and logs as a skip (skipped()). Limits:
those of tools/changed_files.py; and a command that writes in another repository, e.g., a
worktree, is not read.
"""
import datetime
import difflib
import io
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))

OWNER_FILES = ("records/RULES.md", "CLAUDE.md")   # with the register of principles: owner_files()
PIPELINE_FOLDERS = (".claude/skills/", ".claude/hooks/", ".claude/agents/", "tools/", "tests/")
PIPELINE_FILES = ("PIPELINE.md", "GLOSSARY.md", "AGENTS.md")
WORK_KEPT = ("briefs", "reports", "cards", "scripts")
MAX_CHANGE = 3000
MAX_NAMED = 10
SESSION = re.compile(r"SESSION_(\d{4}-\d{2}-\d{2})(?:_\d+)?\.md$")


def git(folder, *args):
    try:
        r = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def placed(path):
    """(the repository's top, the path from it) of a written file; the top is ROOT when git cannot tell."""
    top = git(path.parent, "rev-parse", "--show-toplevel") if path.parent.is_dir() else None
    top = pathlib.Path(top.strip()) if top else ROOT
    try:
        return top, path.resolve().relative_to(top.resolve()).as_posix()
    except ValueError:
        return top, None


def at_head(top, rel):
    return git(top, "show", f"HEAD:{rel}")


def change_of(ti, top, rel, text):
    """The change a write made, in a few lines, for the owner's files."""
    if isinstance(ti.get("old_string"), str):
        out = f"Before:\n{ti['old_string']}\nAfter:\n{ti.get('new_string', '')}"
    else:
        old = at_head(top, rel) or ""
        out = "\n".join(difflib.unified_diff(old.splitlines(), text.splitlines(), "before", "after", lineterm="", n=1))
    return out[:MAX_CHANGE] + (" ..." if len(out) > MAX_CHANGE else "") or "(no change from the last commit)"


def only_added(ti, top, rel, text):
    if isinstance(ti.get("old_string"), str):
        old, new = ti["old_string"], ti.get("new_string", "")
        return new.startswith(old) and text.rstrip().endswith(new.rstrip())
    old = at_head(top, rel)
    return old is None or text.startswith(old.rstrip("\n"))


def owner_files():
    """The files of the owner's rules and preferences, the register of principles in the records folder."""
    import project_paths as paths
    return OWNER_FILES + (f"{paths.records()}/PRINCIPLES.md",)


def notes(data):
    """The notes on the file a file tool wrote."""
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    raw = ti.get("file_path") or ti.get("notebook_path")
    if not isinstance(raw, str):
        return []
    return file_notes(pathlib.Path(raw), ti, data.get("session_id"))


def shell_notes(data):
    """The notes on the files a main-session command wrote, each note once with the files it concerns."""
    import changed_files
    before = changed_files.recorded(data, ROOT)
    if before is None:
        import hook_log
        hook_log.skipped("after_write", data, "no record of the repository's state before this command, so the "
                         "files it wrote get no notes", ROOT)
        return []
    if not before.get("repository"):
        return []   # no repository at the project's root: the skill guard said so before the command
    after = changed_files.state(ROOT)
    if not after["repository"]:
        raise RuntimeError("git could not read the repository after the command, when it could before")
    groups = {}
    for rel in changed_files.written(before, after):
        for note in file_notes(ROOT / rel, {}, data.get("session_id"), (ROOT, rel)):
            groups.setdefault(note, []).append(rel)
    out = []
    for note, files in groups.items():
        named = ", ".join(files[:MAX_NAMED]) + (f" and {len(files) - MAX_NAMED} more" if len(files) > MAX_NAMED else "")
        out.append(f"The command wrote {named}. {note}")
    return out


def file_notes(path, ti, session, where=None):
    """The notes on the written file at `path`; `ti` is the file tool's input, {} after a command, whose
    files come with `where`, (the repository's top, the path from it)."""
    import job_record
    import project_paths as paths
    top, rel = where or placed(path)
    if rel is None:
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = ""
    work = paths.work() + "/"
    parts = rel[len(work):].split("/") if rel.startswith(work) else []
    task = parts[0] if parts else None
    out = []
    if len(parts) == 2 and re.match(rf"JOB_{re.escape(task)}(?:_\d+)?\.md$", parts[1]):
        job_record.remember(session, path, ROOT)
    if len(parts) == 2 and parts[1] == f"JOB_{task}.md" and git(top, "ls-files", "--error-unmatch", rel) is None:
        out.append("A new job record: run the planning checklist of the skill coordinator, section 2 (the scope words, "
                   "the outline, the done test, the cost), and get the owner's approval of the plan before any launch.")
    if len(parts) == 3 and parts[1] == "briefs" and parts[2].startswith("BRIEF_"):
        out.append("Before you launch this brief: check each path (ls), count and quotation (grep -F) in it against the "
                   "live files now (the skill coordinator, section 6).")
        if re.search(r"check size", text, re.I):
            out.append("A checker's brief: take the snapshot before the launch, python3 "
                       "tools/check_only_report_changed.py --snapshot <file>.")
        try:
            import closeout
            found = closeout.findings_naming(rel, top)
        except Exception as e:
            found = [f"(the file check could not run: {type(e).__name__})"]
        out.append("The brief's file check (tools/closeout.py --file-checks): " +
                   ("\n" + "\n".join(found) if found else "nothing found."))
        if any(name in text for name in owner_files() + (".claude/skills/",)):
            out.append("This brief names a file of the owner's rules or preferences, or a skill: each change it orders "
                       "carries the owner's words or a ruling, quoted (records/RULES.md, section 7).")
    if rel in owner_files():
        out.append("A file of the owner's rules or preferences: write it only on their yes, and show them the entry "
                   f"before and after (records/RULES.md, section 7). The change:\n{change_of(ti, top, rel, text)}")
    pipeline = rel.startswith(PIPELINE_FOLDERS) or rel in PIPELINE_FILES
    document = len(parts) >= 2 and parts[1] not in (f"JOB_{task}.md", f"PLAN_{task}.json") and \
        parts[1] not in WORK_KEPT and not re.match(rf"JOB_{re.escape(task)}_\d+\.md$", parts[1])
    if pipeline or document:
        out.append("An agent writes documents and pipeline files, on a brief, checked at the job's check level "
                   "(records/RULES.md, sections 3 and 4.1); the coordinator writes the records, briefs and plans.")
    if rel in (paths.state(), paths.todo()):
        out.append("A close: before the commit, run the skill close, sections 2 and 3, and the close-out gate "
                   "(python3 tools/closeout.py).")
    m = SESSION.search(rel)
    earlier_day = bool(m) and rel.startswith(paths.sessions() + "/") and m.group(1) < datetime.date.today().isoformat()
    split_job = len(parts) == 2 and re.match(rf"JOB_{re.escape(task or '')}(?:_\d+)?\.md$", parts[1]) and \
        (top / work / task / f"JOB_{task}_2.md").is_file()
    if (earlier_day or split_job) and not only_added(ti, top, rel, text):
        out.append(f"This edit changes an earlier entry of the record {rel}. Records are added to; an earlier entry "
                   "is not rewritten (records/RULES.md, section 8): undo the change, and add a new entry that corrects it.")
    return out


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook's input is not a JSON object")
    if data.get("agent_id"):
        return
    import job_record  # noqa: F401  before any early return: a fault of the helper is the hook's own
    if data.get("tool_name") in ("Write", "Edit", "NotebookEdit"):
        said = notes(data)
    elif data.get("tool_name") == "Bash":
        said = shell_notes(data)
    else:
        return
    if not said:
        return
    import hook_log
    session = data.get("session_id") if isinstance(data.get("session_id"), str) else "unknown"
    text = hook_log.note(session, "\n\n".join(said), ROOT)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        main()
        code = 0
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("after_write", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"after_write: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
