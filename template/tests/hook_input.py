"""Hook input as Claude Code's hooks page documents it (https://code.claude.com/docs/en/hooks.md), for
the tests. Each builder names its passage of the page: the event's input section and its JSON example.

The fields every event receives are the page's "Common input fields" table: session_id,
transcript_path, cwd, permission_mode and hook_event_name ("Not all events receive this field", the
page says of permission_mode; each event's example shows whether it does). A tool's input is the
table of that tool under "PreToolUse input" (TOOL_INPUTS below); the same tool_input reaches
PostToolUse and PostToolUseFailure ("PostToolUseFailure hooks receive the same tool_name and
tool_input fields as PostToolUse"). The values are the page's example values, but the session id,
which is the tests' own (SESSION), so that a line of the hooks' log can be told apart, and the
paths, which a test gives.

not_objects() gives the inputs the page never sends: JSON that is not an object. A hook takes one for its
own fault (VERIFY_r3_hooks.md, finding 1, the base's check of its hooks).
"""
import json

SESSION = "hooktest-0001"

# One input per tool, from the tables under "PreToolUse input" ("##### Bash", "##### Write" ...). Three tools
# this project's hooks watch have no table on the page: their fields are the ones the hook reads (its docstring).
TOOL_INPUTS = {
    "Bash": {"command": "npm test", "description": "Run test suite", "timeout": 120000, "run_in_background": False},
    "Write": {"file_path": "/path/to/file.txt", "content": "file content"},
    "Edit": {"file_path": "/path/to/file.txt", "old_string": "original text", "new_string": "replacement text",
             "replace_all": False},
    "Read": {"file_path": "/path/to/file.txt", "offset": 10, "limit": 50},
    "WebFetch": {"url": "https://example.com/api", "prompt": "Extract the API endpoints"},
    "WebSearch": {"query": "react hooks best practices"},
    "Agent": {"prompt": "Find all API endpoints", "description": "Find API endpoints", "subagent_type": "Explore"},
    "AskUserQuestion": {"questions": [{"question": "Which framework?", "header": "Framework", "options": [
        {"label": "React", "description": "Component library"},
        {"label": "Vue", "description": "Progressive framework"}], "multiSelect": False}]},
    # Not on the page: the SubagentStop section says the hand-back's report is "tool_input.message".
    "SubagentHandback": {"message": "The report."},
    # Not on the page: "skill" is the field of the Skill tool's own schema (.claude/hooks/guard_skill.py).
    "Skill": {"skill": "close"},
    # Not on the page: the fields .claude/hooks/after_send.py reads.
    "SendUserFile": {"file_path": "/path/to/file.txt"},
    # Not on the page: NotebookEdit's notebook_path, as .claude/hooks/guard_skill.py reads it.
    "NotebookEdit": {"notebook_path": "/path/to/notebook.ipynb", "new_source": "print(1)"},
}


def common(event, session=SESSION, transcript="/tmp/hooktest/transcript.jsonl", cwd="/tmp/hooktest", mode="default"):
    """The common input fields ("Common input fields"); `mode` None leaves out permission_mode."""
    data = {"session_id": session, "transcript_path": str(transcript), "cwd": str(cwd), "hook_event_name": event}
    if mode is not None:
        data["permission_mode"] = mode
    return data


def tool_input(tool):
    """A copy of the page's example input of `tool` (TOOL_INPUTS)."""
    return dict(TOOL_INPUTS[tool])


def pre_tool_use(tool, given=None, **kw):
    """PreToolUse: the example under "Common input fields" (a PreToolUse hook for a Bash command), and
    "PreToolUse input": tool_name, tool_input, tool_use_id."""
    return {**common("PreToolUse", **kw), "tool_name": tool, "tool_input": given if given is not None else tool_input(tool),
            "tool_use_id": "toolu_01ABC123"}


def post_tool_use(tool, given=None, response=None, **kw):
    """PostToolUse: "PostToolUse input" and its example: tool_name, tool_input, tool_response (for a failed
    call, the error text as a string), tool_use_id, duration_ms."""
    return {**common("PostToolUse", **kw), "tool_name": tool, "tool_input": given if given is not None else tool_input(tool),
            "tool_response": response if response is not None else {"filePath": "/path/to/file.txt", "type": "create"},
            "tool_use_id": "toolu_01ABC123", "duration_ms": 12}


def post_tool_use_failure(tool, given=None, error="Exit code 1\nError: Cannot find module 'express'", **kw):
    """PostToolUseFailure: "PostToolUseFailure input" and its example (a failed npm test): tool_name,
    tool_input, tool_use_id, error, is_interrupt, duration_ms."""
    return {**common("PostToolUseFailure", **kw), "tool_name": tool,
            "tool_input": given if given is not None else tool_input(tool), "tool_use_id": "toolu_01ABC123",
            "error": error, "is_interrupt": False, "duration_ms": 4187}


def user_prompt_submit(prompt="Write a function to calculate the factorial of a number", **kw):
    """UserPromptSubmit: its input example: prompt."""
    return {**common("UserPromptSubmit", **kw), "prompt": prompt}


def user_prompt_expansion(command_name="my-plugin:example-skill", command_args="arg1 arg2", **kw):
    """UserPromptExpansion: "UserPromptExpansion input" and its example: expansion_type, command_name,
    command_args, command_source, prompt."""
    return {**common("UserPromptExpansion", **kw), "expansion_type": "slash_command", "command_name": command_name,
            "command_args": command_args, "command_source": "plugin",
            "prompt": f"/{command_name} {command_args}".rstrip()}


def session_start(source="startup", **kw):
    """SessionStart: "SessionStart input" and its example (no permission_mode): source ("startup",
    "resume", "clear", "compact" or "fork"); the optional model is left out ("It can be omitted")."""
    kw.setdefault("mode", None)
    return {**common("SessionStart", **kw), "source": source}


def stop(last="I've completed the refactoring. Here's a summary...", active=False, **kw):
    """Stop: "Stop input" and its example: stop_hook_active, last_assistant_message, background_tasks,
    session_crons."""
    return {**common("Stop", **kw), "stop_hook_active": active, "last_assistant_message": last,
            "background_tasks": [], "session_crons": []}


def subagent_stop(agent_id="def456", agent_type="Explore", agent_transcript="/tmp/hooktest/agent-def456.jsonl",
                  last="Analysis complete. Found 3 potential issues...", **kw):
    """SubagentStop: "SubagentStop input" and its example: stop_hook_active, agent_id, agent_type,
    agent_transcript_path, last_assistant_message, background_tasks, session_crons."""
    return {**common("SubagentStop", **kw), "stop_hook_active": False, "agent_id": agent_id, "agent_type": agent_type,
            "agent_transcript_path": str(agent_transcript), "last_assistant_message": last,
            "background_tasks": [], "session_crons": []}


def for_event(event, tool=None, **kw):
    """The input of `event` (and, for a tool event, of `tool`), by the builders above."""
    if event == "PreToolUse":
        return pre_tool_use(tool, **kw)
    if event == "PostToolUse":
        return post_tool_use(tool, **kw)
    if event == "PostToolUseFailure":
        return post_tool_use_failure(tool, **kw)
    return {"UserPromptSubmit": user_prompt_submit, "UserPromptExpansion": user_prompt_expansion,
            "SessionStart": session_start, "Stop": stop, "SubagentStop": subagent_stop}[event](**kw)


def not_objects(event, tool=None):
    """[(raw text, the event it names or None)] of three inputs that parse as JSON but are not an object: "[1]"
    and "5", which name no session and no event, and the input of `event` inside a list, whose text still names
    them. The hooks' log reads a session id and an event from such a text (tools/hook_log.py, _input())."""
    return [("[1]", None), ("5", None), (json.dumps([for_event(event, tool)]), event)]
