#!/usr/bin/env python3
"""The skill guard: the skill for an act is opened before the first act of its kind in a session.

Each skill's description tells a session when to open it; the guard makes sure it was opened
once. The acts and their skills are the table ACTS below, the guard's own settings:
  - writing a brief, <task>/briefs/BRIEF_*.md in the work folder (tools/project_paths.py,
    work()), not a copy elsewhere: the skill coordinator;
  - writing a saved plan (work/<task>/PLAN_*.json): coordinator;
  - writing the rules file (records/RULES.md) or CLAUDE.md: coordinator;
  - launching an agent (the Agent tool): coordinator; but for Claude Code's two read-only
    agents, "web-fetch" and "claude-code-guide" (READ_ONLY_BUILT_INS in
    tools/check_agent_types.py), whose launch is a fetch, the last act below;
  - putting a question card (AskUserQuestion): coordinator, or the skill cards where the
    project has it (.claude/skills/cards/SKILL.md), since that skill holds the card's steps;
  - filing an agent's report (python3 tools/file_report.py): coordinator;
  - a git merge or a git push: close;
  - a web search or a fetch (WebSearch, WebFetch, or a launch of one of the two read-only
    agents): web-research.
A commit is not among them: the git guard checks the branch at each commit
(.claude/hooks/guard_git.py), and a one-line commit of a record would load the skill close
for nothing.

Three events, one file:
- PreToolUse (Write, Edit, NotebookEdit, Agent, AskUserQuestion, Bash, WebSearch, WebFetch):
  before an act of the table in the main session, when its skill is not in the session's
  record, the guard refuses the act once, naming the skill to open. The same act's next try
  goes ahead even when the skill is still unopened: one refusal per kind of act and
  session. An agent's acts are not checked: its brief names the skills it reads. Before each
  Bash command of the main session that it lets go, it also records the repository's state,
  for the hooks after the command (tools/changed_files.py, before()).
- PostToolUse on Skill and Read: the skill opened (the Skill tool's "skill"; a Read of
  .claude/skills/<name>/SKILL.md) is added to the record.
- PostToolUse on Bash: a file the main session's command created or changed
  (tools/changed_files.py, written()) that is an act of the table, e.g., a brief written with
  `cat >`, is checked as the file tools are, after the fact: when its skill is not open and
  the act was not refused yet, the guard names the skill to open now and to check the file
  against, next to the command's result ("decision": "block"; the file stays written).
- UserPromptExpansion: a skill the owner types as a command ("command_name") is added too,
  since it passes no tool hook.

The record is .claude/state/skills_<session>.json: {"opened": [...], "refused": [...]}. The
start hook empties it after a compaction (.claude/hooks/session_start.py): a summary keeps
at most the first 5,000 tokens of each invoked skill, within 25,000 for all (Claude Code's
skills page, "Skill content lifecycle"), so a long skill, e.g., coordinator, is cut. A record
that is missing or unreadable, e.g., in a new container where the conversation goes on, is
rebuilt from the session's transcript ("transcript_path"): the Skill calls that succeeded,
and the Reads of a skill's SKILL.md, since the transcript's last summary (a row of subtype
"compact_boundary", tools/transcript.py). The rows are Claude Code's, not documented; a skill
typed as a command leaves no such call and is not found. A rebuild that finds a skill is
written to the hooks' log as a skip (tools/hook_log.py, skipped()), as the refusals given
before it are lost: an act may be refused once more.

Skips, which the guard says and logs (skipped()): a transcript it cannot read for
the rebuild; a record it cannot save, so that a refusal is not given (a refusal it could not
record would come back at each try) or a skill opened is not kept; before a Bash command, a
state of the repository it cannot record, or no repository that git can read at the project's
root; after one, no record of that state, so the files the command wrote are not checked.

What it reads (Claude Code's hooks page): session_id, agent_id, hook_event_name,
transcript_path, tool_name, tool_input (file_path; command; skill), tool_use_id,
command_name. The Skill tool's input is not on the hooks page; "skill" is the name of the
field in the tool's own schema. Exit 2 refuses an act, the reason on stderr; each refusal is
written to the hooks' log, tools/hook_log.py, under the act's kind, so that a refusal and
its retry pair up whichever tool makes the act. If the guard itself breaks, a tool's act is
refused, while a typed command goes ahead; either way its error is shown, and the log lists
the fault (tools/hook_log.py, fault()).
"""
import importlib.util
import io
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
WRITES = ("Write", "Edit", "NotebookEdit")
# The guard's settings: (the act, its skill, how it is told: a tool, a file written, a file written in the work
# folder, by its path below that folder, or a command).
ACTS = [
    ("writing a brief", "coordinator", "work file", r"[^/]+/briefs/BRIEF_[^/]+\.md"),
    ("writing a saved plan", "coordinator", "file", r"(?:^|/)PLAN_[^/]+\.json$"),
    ("writing the rules file or CLAUDE.md", "coordinator", "file", r"(?:^|/)(?:records/RULES\.md|CLAUDE\.md)$"),
    ("launching an agent", "coordinator", "tool", r"Agent|Task"),
    ("putting a question card", "coordinator", "tool", r"AskUserQuestion"),
    ("filing an agent's report", "coordinator", "command", r"\btools/file_report\.py\b"),
    ("a git merge or push", "close", "command", r"\bgit\b(?:\s+-[cC]\s+\S+)*\s+(?:merge|push)(?![\w-])"),
    ("a web search or fetch", "web-research", "tool", r"WebSearch|WebFetch"),
]
SKILL_FILE = re.compile(r"(?:^|/)\.claude/skills/([^/]+)/SKILL\.md$")
HOOK = "guard_skill"


def record_path(session, root=ROOT):
    return pathlib.Path(root) / ".claude" / "state" / f"skills_{session}.json"


def skip(data, reason):
    """An act let go without the guard's check: said on the error output and logged (tools/hook_log.py)."""
    import hook_log
    hook_log.skipped(HOOK, data, reason, ROOT)


def transcript_module():
    """tools/transcript.py, the one reader of a session's transcript, loaded by its path."""
    spec = importlib.util.spec_from_file_location("transcript", ROOT / "tools" / "transcript.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def opened_in(rows):
    """The skills the rows show opened, in order: a Skill call or a Read of a SKILL.md whose result is not an
    error, in the main thread (not "isSidechain"), after the last summary."""
    tr = transcript_module()
    last = max((i for i, r in enumerate(rows) if tr.is_compaction(r)), default=-1)
    calls, out = {}, []
    for row in rows[last + 1:]:
        if row.get("isSidechain") is True:
            continue
        content = (row.get("message") or {}).get("content") if isinstance(row.get("message"), dict) else None
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict):
                continue
            if row.get("type") == "assistant" and b.get("type") == "tool_use":
                name = opened_by({"tool_name": b.get("name"), "tool_input": b.get("input")})
                if name:
                    calls[b.get("id")] = name
            elif row.get("type") == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in calls \
                    and b.get("is_error") is not True and calls[b["tool_use_id"]] not in out:
                out.append(calls[b["tool_use_id"]])
    return out


def rebuilt(data):
    """The skills the session's transcript shows opened since its last summary; [] for a transcript that does
    not exist yet. A transcript it cannot read is a logged skip, and gives []."""
    path = data.get("transcript_path")
    if not isinstance(path, str) or not path.strip():
        skip(data, "its record of the skills opened is missing, and the input gives no transcript_path to rebuild "
                   "it from")
        return []
    if not os.path.isfile(os.path.expanduser(path)):
        return []
    try:
        return opened_in(transcript_module().read_rows(path))
    except Exception as e:   # the rebuild only: the guard goes on with an empty record
        skip(data, f"its record of the skills opened is missing, and the transcript {path} could not be read to "
                   f"rebuild it ({type(e).__name__}: {e})")
        return []


def load(session, data, root=ROOT):
    """The session's record; one that is missing or unreadable is rebuilt from the transcript, saved, and,
    when it holds a skill, logged."""
    try:
        found = json.loads(record_path(session, root).read_text(encoding="utf-8"))
        if isinstance(found, dict):
            return {"opened": list(found.get("opened") or []), "refused": list(found.get("refused") or [])}
    except (OSError, ValueError):
        pass   # missing or unreadable: rebuilt below
    record = {"opened": rebuilt(data), "refused": []}
    if record["opened"]:
        skip(data, "its record of the skills opened in the session was missing, and was rebuilt from the session's "
                   f"transcript: {', '.join(record['opened'])}; the refusals given before are not known, so an act "
                   "may be refused once more")
    save(session, record, data, root)
    return record


def save(session, record, data, root=ROOT):
    """Writes the record; True when written, else a logged skip and False."""
    path = record_path(session, root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record), encoding="utf-8")
    except OSError as e:
        skip(data, f"its record {path.name} could not be saved ({type(e).__name__}: {e})")
        return False
    return True


def read_only(kind):
    """True for one of Claude Code's two read-only agents; False where tools/check_agent_types.py is missing."""
    try:
        import check_agent_types
    except ImportError:
        return False
    return check_agent_types.is_read_only(kind)


def below_work(path):
    """The path below the work folder of the file at `path`, absolute as the file tools give it or from the
    root as tools/changed_files.py does; None for a file outside the work folder or the project."""
    import project_paths as paths
    p = pathlib.Path(os.path.expanduser(path))
    if p.is_absolute():
        try:
            p = p.resolve().relative_to(ROOT.resolve())
        except ValueError:
            return None
    below = paths.in_work(p.as_posix())
    return "/".join(below) if below else None


def file_act(path):
    """(the act, its skill) of writing the file at `path`, or None."""
    if not isinstance(path, str):
        return None
    path = path.replace("\\", "/")
    for act, skill, how, pattern in ACTS:
        if how == "file" and re.search(pattern, path):
            return act, skill
        if how == "work file" and re.fullmatch(pattern, below_work(path) or ""):
            return act, skill
    return None


def act_of(data, root=ROOT):
    """(the act, its skill) of a tool call, or None."""
    tool = data.get("tool_name") or ""
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    if tool in ("Agent", "Task") and read_only(ti.get("subagent_type")):
        tool = "WebFetch"   # a read-only agent's launch is a fetch
    if tool in WRITES:
        found = file_act(ti.get("file_path") or ti.get("notebook_path"))
        if found:
            return found
    for act, skill, how, pattern in ACTS:
        if how == "tool" and re.fullmatch(pattern, tool):
            if tool == "AskUserQuestion" and (pathlib.Path(root) / ".claude/skills/cards/SKILL.md").is_file():
                return act, "cards"
            return act, skill
        if how == "command" and tool == "Bash" and isinstance(ti.get("command"), str) and \
                re.search(pattern, ti["command"]):
            return act, skill
    return None


def opened_by(data):
    """The skill a call or a typed command opens, or None."""
    event = data.get("hook_event_name")
    if event == "UserPromptExpansion":
        name = data.get("command_name")
        return name.split(":")[-1] if isinstance(name, str) and name else None
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    if data.get("tool_name") == "Skill" and isinstance(ti.get("skill"), str):
        return ti["skill"].split(":")[-1].lstrip("/")
    if data.get("tool_name") == "Read" and isinstance(ti.get("file_path"), str):
        m = SKILL_FILE.search(ti["file_path"].replace("\\", "/"))
        return m.group(1) if m else None
    return None


def log(data, reason, act):
    """A refusal, or a pass after one, in the hooks' log, keyed by the act's kind; a log that cannot be
    loaded is said on the error output, as record() says a failed write."""
    try:
        import hook_log
    except Exception as error:   # said, never swallowed: the guard's answer stays
        print(f"{HOOK}: the hooks' log could not be loaded ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    hook_log.record(HOOK, data, reason, ROOT, act=act)


def changed_files():
    """tools/changed_files.py, the shared reader of the files a command changed."""
    import changed_files as module
    return module


def record_state(data):
    """Before a main-session command it lets go: the repository's state, for the hooks after the command.
    A state it cannot record is a logged skip, never a refusal."""
    try:
        found = changed_files().before(data, ROOT)
    except Exception as e:   # the command goes on; its files are not checked after it
        skip(data, f"the repository's state before this command could not be recorded ({type(e).__name__}: {e}), "
                   "so the files it writes are not checked after it")
        return
    if not found["repository"]:
        skip(data, "git cannot read a repository at the project's root, so the files this command writes are not "
                   "checked after it")


def written_acts(data, session, record):
    """After a main-session command: the acts of the table among the files it wrote, as the output to print, or
    None."""
    reader = changed_files()
    before = reader.recorded(data, ROOT)
    if before is None:
        skip(data, "no record of the repository's state before this command, so the files it wrote are not "
                   "checked")
        return None
    if not before.get("repository"):
        return None   # no repository at the project's root: said before the command
    after = reader.state(ROOT)
    if not after["repository"]:
        raise RuntimeError("git could not read the repository after the command, when it could before")
    found = []
    for rel in reader.written(before, after):
        hit = file_act(rel)
        if hit and hit[1] not in record["opened"] and hit[0] not in record["refused"] and \
                hit[0] not in [f[0][0] for f in found]:
            found.append((hit, rel))
    if not found:
        return None
    record["refused"] += [act for (act, _), _ in found]
    if not save(session, record, data):
        return None
    lines = []
    for (act, skill), rel in found:
        reason = (f"Refused once by the skill guard, after the fact: this command wrote {rel}, the session's first act "
                  f"of its kind ({act}), and the skill {skill} is not open. The file is written: open the skill {skill} "
                  "with the Skill tool now, follow it, and check the file against it. The next act of this kind goes "
                  "ahead in any case (.claude/hooks/guard_skill.py).")
        log(data, reason, act)
        lines.append(reason)
    return {"decision": "block", "reason": "\n\n".join(lines)}


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook's input is not a JSON object")
    session = data.get("session_id")
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session) or data.get("agent_id"):
        return 0
    event = data.get("hook_event_name")
    if event not in ("PreToolUse", "PostToolUse", "UserPromptExpansion"):
        return 0
    record = load(session, data)
    if event == "PostToolUse" and data.get("tool_name") == "Bash":
        out = written_acts(data, session, record)
        if out:
            print(json.dumps(out))
        return 0
    if event in ("PostToolUse", "UserPromptExpansion"):
        name = opened_by(data)
        if name and name not in record["opened"]:
            record["opened"].append(name)
            save(session, record, data)
        return 0
    found = act_of(data)
    if found and found[0] in record["refused"] and found[1] not in record["opened"]:
        log(data, None, found[0])   # the retry after a refusal, listed at the close
    if not found or found[1] in record["opened"] or found[0] in record["refused"]:
        if data.get("tool_name") == "Bash":
            record_state(data)
        return 0
    act, skill = found
    record["refused"].append(act)
    if not save(session, record, data):
        return 0   # a refusal it cannot record would come back at each try: the act goes ahead, logged
    reason = (f"Refused once by the skill guard: before the session's first act of this kind ({act}), open the skill "
              f"{skill} with the Skill tool and follow it; then do the act again. The next try of this act goes "
              "ahead in any case (.claude/hooks/guard_skill.py).")
    log(data, reason, act)
    print(reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("guard_skill", RAW, error, default=1)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_skill: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 1
    sys.exit(code)
