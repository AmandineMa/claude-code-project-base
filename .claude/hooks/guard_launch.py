#!/usr/bin/env python3
"""PreToolUse hook on the Agent tool: an agent is launched as one of the project's agent
types, as one of Claude Code's two read-only agents, or as another type built into Claude
Code that the owner named for the task, and with no model.

The rule is the skill coordinator's: its section 3 gives three kinds of agent type, and its
section 7, item 7, a launch with the type only. A launch of the Agent tool goes through
only when all of these hold:
  - its input sets no "model": an agent of the project runs on the model and effort of
    its type, set in .claude/agents/;
  - it names an agent type ("subagent_type"); without one, Claude Code would run its
    built-in general-purpose agent;
  - that type is one of the project's: the four base types and each type CLAUDE.md's
    map lists, as tools/check_agent_types.py reads them (its project_types()); or one of
    Claude Code's two read-only agents, "web-fetch" and "claude-code-guide", whose one
    home is that tool's READ_ONLY_BUILT_INS. Another type built into Claude Code, e.g.,
    "Explore" or "general-purpose", passes only on the owner's words (below).
With full tracking, the main session's first launch also waits for the session's record: the
record-first guard, whose rule and limits tools/start.py holds (record_missing()); the git
hook holds the same guard at the first commit. A launch inside an agent is not checked.
A launch of a read-only agent passes the record-first guard too: it needs no plan, no brief,
no commit and no scratch folder, and only the model is checked.
Where the close-out gate's file exists (tools/closeout.py), the launch also waits on each
brief its message names (as tools/relaunch.py reads them, named_briefs()) that is a file of
the repository: a brief that the gate's check BR flags is refused, with each record it names
without the part to read and what to add. The check is the gate's (brief_findings()), so the
gate's settings decide: a brief that BR does not read, or that its `exempt` lists with a
reason, goes through, and so does every brief while BR is not enabled. A settings error
refuses the launch, with the error.
Any other tool goes through. Each refusal is written to the hooks' log, tools/hook_log.py.

It is wired whatever the options. With saved work orders, the plan hook
(check_plan_hook.py, beside this file) checks the rest of a launch: its one brief, the
brief's approved plan, and that the type is the one the plan gives the brief. It also
makes the first two checks above, in its own words, and the third through the plan check,
which reads each agent's type; so where its file exists, this hook leaves all three to it.
Each check is then made once, in one wording. Where its file exists, this hook also leaves to it a type
built into Claude Code other than the two read-only agents: the plan hook lets it through
only when the approved plan gives the brief that type and quotes the owner naming it
(tools/check_plan.py, the field type_approved).

Without saved work orders, the job record holds the plan, which the owner approves in the
chat. There this hook lets a type that is neither the project's nor a read-only agent
through only when the launch message quotes the owner's words naming it for the task, on a
line of this form (LABEL and OWNER_LINE below):
  Owner's words naming this type: "<the owner's words>"
Only spaces or tabs may stand before the line's first word or after its closing quote.
The words lie between its first and its last double quote, and hold at least one letter
or digit. The coordinator records the same words in the job record. Where the plan hook's
file exists, the line changes nothing.

Reads the hook's JSON on stdin: "tool_name" and "tool_input", whose Agent fields are
"prompt", "description", "subagent_type" and "model" (Claude Code's hooks page, the Agent
tool's input; it lists no effort field). Exit 0: the launch goes through. Exit 2: it is
refused, the reason on stderr, which Claude Code gives back to Claude (the hooks page, "Exit
code 2": "a `PreToolUse` hook blocks the tool call", and "The message that comes with the
block is your hook's stderr").

It fails closed: a broken input or a fault in this code exits 2 and refuses the launch.
Its entry in .claude/settings.json sets "onFailure": "block", so a hook that cannot start
or times out also refuses the launch.

Limits. It checks the model the launch asks for, not the model the agent runs on. Where
the plan hook's file exists but the hook is not wired, a model, a missing type or a type
built into Claude Code passes. Without saved work orders, it cannot tell that the quoted
words are the owner's, nor read the job record to find them there. The words need not
hold the type's name, since the owner may name it in other words, e.g., "the planning
agent". Nor can it tell a type built into Claude Code from another type that is not the
project's, e.g., a misspelt name: with the line, such a type passes here too. A
listed type whose definition file is missing passes here; tools/check_agent_types.py,
which the start hook runs, reports it. When CLAUDE.md cannot be read, only the base types
pass. It sees only launches by the Agent tool: a message to an agent already running (a
resume) is not a launch, and an agent that another feature starts is not seen. A session
started outside the project's folder loads no project hook. By hand where no hook runs:
launch each agent as a type that python3 tools/check_agent_types.py accepts, with the
type only; another type built into Claude Code only on the owner's words, quoted in the
launch message as above.
"""
import importlib.util
import io
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
TYPES = ROOT / "tools" / "check_agent_types.py"
PLAN_HOOK = pathlib.Path(__file__).resolve().parent / "check_plan_hook.py"   # with saved work orders only
# Without saved work orders: the launch message's line that quotes the owner's words naming a type built into
# Claude Code (see the docstring). LABEL starts the line; OWNER_LINE reads the words between the double quotes.
LABEL = "Owner's words naming this type:"
OWNER_LINE = re.compile(r'[ \t]*' + re.escape(LABEL) + r'[ \t]*"(.*)"[ \t]*')
FORM = f'{LABEL} "<the owner\'s words>"'


class Refused(Exception):
    pass


def agent_types():
    """tools/check_agent_types.py, the home of the project's types and of the two read-only agents."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("check_agent_types", TYPES)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def owner_words(prompt):
    """The owner's words quoted on the launch message's line OWNER_LINE, from the first such line whose quotes
    hold a letter or a digit. "" when the message has the line LABEL but no such words; None without it."""
    if not isinstance(prompt, str):
        return None
    found = None
    for line in prompt.splitlines():
        if line.strip().startswith(LABEL):
            found = ""
            m = OWNER_LINE.fullmatch(line)
            if m and re.search(r"[^\W_]", m.group(1)):
                return m.group(1)
    return found


def check(ti):
    """Raises Refused when the Agent tool's input breaks the rule; ValueError when it cannot be read.
    Returns True for a launch of one of Claude Code's two read-only agents, else None."""
    if not isinstance(ti, dict):
        raise ValueError("the hook's input has no tool_input object")
    kind = ti.get("subagent_type")
    plan_hook = PLAN_HOOK.is_file()   # it makes the model and the missing-type checks
    if "model" in ti and not plan_hook:
        raise Refused(f"this launch sets the model {json.dumps(ti['model'])}. An agent of this project runs on "
                      "the model and effort of its agent type (the skill coordinator, section 7, item 7); launch it again "
                      "with the agent type only.")
    module = agent_types()
    types = module.project_types(ROOT)
    listed = ", ".join(types)
    if kind is None or kind == "":
        if plan_hook:
            return
        raise Refused("this launch names no agent type, so Claude Code would run its general-purpose agent. "
                      f"Launch it as one of this project's agent types: {listed}.")
    if not isinstance(kind, str):
        raise ValueError(f"subagent_type is {json.dumps(kind)}, not a text")
    if module.is_read_only(kind):
        return True
    if kind not in types and not plan_hook:
        words = owner_words(ti.get("prompt"))
        if words:
            return None   # a type built into Claude Code, on the owner's words (see the docstring)
        how = ("quote their words in the launch message, on a line of its own of this form: " if words is None else
               f"this launch message's line {json.dumps(LABEL)} is not of this form, with at least one letter or "
               "digit between the double quotes and nothing after them: ")
        raise Refused(f"the agent type {json.dumps(kind)} is not one of this project's: {listed} (the base types "
                      "and the types CLAUDE.md's map lists; python3 tools/check_agent_types.py checks them). "
                      "Launch it as one of them, or as one of Claude Code's two read-only agents, "
                      f"{' or '.join(module.READ_ONLY_BUILT_INS)}. Another type built into Claude Code runs only "
                      f"where the owner named it for the task: {how}{FORM} (the skill coordinator, section 3).")
    return None


def tool(name):
    """A tool of this project's tools/ folder, loaded by its path."""
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location(f"_tool_{name}", ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record_first(data):
    """Raises Refused while the session's record does not exist (full tracking, the main session)."""
    if data.get("agent_id") or not (ROOT / "tools" / "start.py").is_file():
        return
    reason = tool("start").record_missing(data.get("session_id"), ROOT)
    if reason:
        raise Refused(reason.removeprefix("Refused: "))


def briefs_named(ti):
    """Raises Refused when a brief the launch message names has findings of the gate's check BR (see the
    docstring); goes through without the gate's file or a message."""
    prompt = ti.get("prompt")
    if not (ROOT / "tools" / "closeout.py").is_file() or not isinstance(prompt, str):
        return
    gate, root = tool("closeout"), ROOT.resolve()
    found = []
    for brief in tool("relaunch").named_briefs(prompt, ROOT):
        if brief.is_file() and brief.is_relative_to(root):
            try:
                found += gate.brief_findings(brief.relative_to(root).as_posix(), ROOT)
            except gate.SettingsError as e:
                raise Refused(f"the close-out gate's settings cannot be read, so the brief's check BR cannot run: "
                              f"{e}. Fix tools/closeout.json, then launch again.")
    if found:
        raise Refused("the brief names a record without the part its agent reads, so the agent would read it "
                      "whole (the gate's check BR, tools/closeout.py). Write the part into the brief, then launch "
                      "again:\n" + "\n".join(f"  {f}" for f in found))


def log(data, reason):
    """The refusal, or a pass after one, in the hooks' log (tools/hook_log.py). A log that cannot be loaded
    is said on the error output, as record() says a failed write; the guard's answer stays."""
    try:
        module = tool("hook_log")
    except Exception as error:   # said, never swallowed
        print(f"guard_launch: the hooks' log could not be loaded ({type(error).__name__}: {error}).", file=sys.stderr)
        return
    module.record("guard_launch", data, reason, ROOT)


DATA = {}


def main():
    data = json.loads(sys.stdin.read())
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
    DATA.update(data)
    if data["tool_name"] == "Agent":
        if not check(data.get("tool_input")):
            record_first(data)
            briefs_named(data["tool_input"])


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        main()
    except Refused as e:
        log(DATA, str(e))
        print(f"Refused by the launch guard: {e}", file=sys.stderr)
        sys.exit(2)
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        print(f"Refused by the launch guard: the hook itself failed, or its input is broken "
              f"({type(error).__name__}: {error}).", file=sys.stderr)
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("guard_launch", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"guard_launch: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
        sys.exit(code)
    log(DATA, None)
    sys.exit(0)
