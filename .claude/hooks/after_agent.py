#!/usr/bin/env python3
"""PostToolUse hook on the Agent tool: the launch written into the job record, and the notes
of agents that returned.

After each launch of the Agent tool whose message names a brief of this project
(work/<task>/briefs/BRIEF_<name>.md), the hook writes the launch into that task's job record
itself, as an entry of its own (tools/job_record.py): the agent's id, its agent type, its
brief, its scratch folder, the commit its message names, and the report it is due to write
(a path in a folder reports/ that the message or the brief names). The coordinator adds only
what the hook cannot know, e.g., why the agent was launched (the skill coordinator, section
7, item 4).

A launch of one of Claude Code's two read-only agents, "web-fetch" and "claude-code-guide"
(READ_ONLY_BUILT_INS in tools/check_agent_types.py), is no plan's agent: no job record gets
it. The hook adds a line to the session's record instead (tools/job_record.py,
note_in_session()): the time, the type, the agent's id, the launch's description and the
addresses its message names. Nothing is written with light tracking, or while the session
has no record yet.

A launch of a brief whose task has no job record is not written anywhere: the hook says so,
and its skip goes into the hooks' log (skipped(), tools/hook_log.py). A launch whose message names no brief
belongs to no plan, and passes in silence.

Then it prints, once, the notes queued for the coordinator by the hook at an agent's stop
(.claude/hooks/agent_return.py): file the report, and record each finding's fate.

What it reads (Claude Code's hooks page, "PostToolUse input"): session_id, tool_name,
tool_input (prompt, subagent_type, description) and tool_response (agentId, status:
"completed" for an agent run in the foreground, "async_launched" for one in the background).
Its output goes back as "hookSpecificOutput.additionalContext". It never blocks. Should the hook
fail, Claude finds the error after the agent's result; the log has it too (tools/hook_log.py,
fault()).
"""
import datetime
import io
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))

NOTES = re.compile(r"(?:scratch|notes) folder:[ \t]*`?((?:/|~/)[^\s`'\"<>()\[\]{}]+)", re.I)
COMMIT = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{7,40}(?![0-9A-Za-z])")
URL = re.compile(r"https?://[^\s<>\"'`)\]]+")


def read_only(kind):
    """True for one of Claude Code's two read-only agents; False where tools/check_agent_types.py is missing."""
    try:
        import check_agent_types
    except ImportError:
        return False
    return check_agent_types.is_read_only(kind)


def read_only_line(prompt, kind, description, response):
    """The line the session's record gets for a launch of a read-only agent."""
    agent = response.get("agentId") if isinstance(response, dict) else None
    urls = list(dict.fromkeys(u.rstrip(".,;:!?") for u in URL.findall(prompt)))
    what = " ".join(description.split()) if isinstance(description, str) and description.strip() else "no description"
    return (f"- {datetime.datetime.now().strftime('%H:%M')}, `{kind}`, agent {agent or 'with no id given'}: {what}; "
            f"{'addresses: ' + ', '.join(urls) if urls else 'no address named'}.")


def launch_lines(prompt, kind, response, brief, root=ROOT):
    import job_record
    agent = response.get("agentId") if isinstance(response, dict) else None
    status = response.get("status") if isinstance(response, dict) else None
    notes = NOTES.search(prompt)
    commits = COMMIT.findall(prompt)
    try:
        brief_text = (pathlib.Path(root) / brief).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        brief_text = ""
    reports = job_record.reports_named(prompt) or job_record.reports_named(brief_text)
    return [f"- Agent {agent or 'with no id given'}, type `{kind or 'none named'}`, "
            f"{'in the background' if status == 'async_launched' else 'in the foreground'}.",
            f"- Brief: `{brief}`; commit: {commits[0] if commits else 'none named'}; scratch folder: "
            f"{'`' + notes.group(1) + '`' if notes else 'none named'}.",
            f"- Report due: {', '.join('`' + r + '`' for r in reports) or 'no path in a folder reports/ is named'}."]


def main():
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook's input is not a JSON object")
    if data.get("tool_name") not in ("Agent", "Task"):
        return
    import job_record
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    prompt = ti.get("prompt") if isinstance(ti.get("prompt"), str) else ""
    session = data.get("session_id")
    said = []
    kind = ti.get("subagent_type")
    brief, task = job_record.brief_of(prompt)
    if read_only(kind):
        if not data.get("agent_id"):
            job_record.note_in_session(session, read_only_line(prompt, kind, ti.get("description"),
                                                               data.get("tool_response")), ROOT)
    elif brief and not data.get("agent_id"):
        record = job_record.record_of_task(task)
        lines = launch_lines(prompt, ti.get("subagent_type"), data.get("tool_response"), brief)
        if job_record.append(record, "Agent launched", lines, session):
            said.append(f"The launch is written in the job record {record.relative_to(ROOT)} (by the hook after a "
                        "launch); add why the agent was launched, if the entry before does not say it.")
        else:
            import hook_log
            hook_log.skipped("after_agent", data, f"the task {task} of the brief {brief} has no job record, so the "
                             "launch is not written", ROOT)
    said += job_record.take_notes(session)
    if said:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": "\n".join(said)}}))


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
            code = hook_log.fault("after_agent", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"after_agent: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
