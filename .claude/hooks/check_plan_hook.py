#!/usr/bin/env python3
"""PreToolUse hook on the Agent and Workflow tools: an agent is launched only on a saved
work order that the owner approved, and only as the agent type that work order gives its brief.

A launch of the Agent tool goes through only when all of these hold:
  - its input sets no "model" (an agent of the project runs on its type's own model and
    effort, set in .claude/agents/);
  - it names an agent type ("subagent_type"; without one, Claude Code would run its
    built-in general-purpose agent);
  - its prompt names exactly one brief, work/<task>/briefs/BRIEF_<name>.md, by its path
    from the repository's root or by its absolute path: a launch carries out one brief,
    so a launch message that names two briefs is refused;
  - the brief's task folder holds the plan work/<task>/PLAN_<task>.json; the plan passes
    python3 tools/check_plan.py with --approved (the brief launched must exist; another
    agent's brief may be not written yet); an agent of the plan names the brief; and the
    launch's agent type is exactly that agent's "agent_type". A type built into Claude Code
    passes only so: the plan check accepts it as an agent's "agent_type" only when the plan
    quotes the owner naming it for that task (the field "type_approved").
A launch of one of Claude Code's two read-only agents, "web-fetch" and "claude-code-guide"
(their one list: READ_ONLY_BUILT_INS in tools/check_agent_types.py), is checked for the model
and the type only: it runs with no plan and no brief.
The plan's rules that read briefs (rules 3, 4, 5 and 11 of tools/check_plan.py)
run inside that check on every brief written so far. So a brief written after the plan
check ran, e.g., a reader's brief that waited on the writer's document, is read here, at
its launch. The rules live in tools/check_plan.py alone; this hook calls its check().

Every call of the Workflow tool is refused: a workflow starts its agents from a script,
and this hook cannot see them. Claude Code's hooks page lists Workflow among the tools
PreToolUse matches, and gives no table of its input. The project launches its agents one
by one with the Agent tool. Any other tool goes through.

Reads the hook's JSON on stdin: "tool_name" and "tool_input", whose Agent fields are
"prompt", "description", "subagent_type" and "model" (Claude Code's hooks page, the Agent
tool's input). Exit 0: the launch goes through. Exit 2: it is refused, the reason on
stderr, which Claude Code gives back to Claude. Each refusal is written to the hooks' log, tools/hook_log.py, whose counts the close prints.

This hook fails closed: a broken input or a fault in this code exits 2 and refuses the
launch. Its entry in .claude/settings.json sets "onFailure": "block", so a hook that
cannot start or times out also refuses the launch.

The launch guard, guard_launch.py, is wired whatever the options and refuses a launch as
a type that is not the project's. Where this hook exists, the guard leaves the first two
checks above, the model and a missing agent type, to it, so that each is made once, in
one wording; and it leaves to it the built-in types other than the two read-only
agents: such a type passes here on an approved plan only.

Limits. It reads the launch's prompt and, through the plan check, the text of the briefs;
it does not open the files a brief refers to. It checks the model the launch asks for, not
the model the agent runs on. It sees only launches by the Agent tool: an agent that
another feature starts, e.g., a teammate of an agent team, is not checked, and a message
to an agent already running (a resume) is not a launch. A session started outside the
project's folder loads no project hook. The relaunch rule (an agent stopped by a restart)
is the other launch hook's, check_relaunch_hook.py. tools/check_plan.py checks the plan,
and tools/relaunch.py reads the briefs a prompt names.
"""
import importlib.util
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
HOW = ("Save the job's plan as {work}/<task>/PLAN_<task>.json, naming this brief with its agent type (the form is "
       "in the docstring of tools/check_plan.py), get the owner's approval in the chat and quote it in the "
       "field 'approved', then run python3 tools/check_plan.py {work}/<task>/PLAN_<task>.json --approved until it "
       "says VERDICT: PASS.")


class Refused(Exception):
    pass


def how():
    """What to do, with the work folder of tools/project_paths.py in its paths."""
    return HOW.format(work=load("project_paths").work())


def load(name):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rel(p):
    try:
        return str(pathlib.Path(p).relative_to(ROOT))
    except ValueError:
        return str(p)


def check_brief(brief, kind, launching, cp):
    """Raises Refused unless the brief's approved plan passes and gives the brief the agent type `kind`."""
    work = load("project_paths").work()
    task = brief.parent.parent
    if brief.parent.name != "briefs" or task.parent != ROOT / work:
        raise Refused(f"the brief {rel(brief)} is not in a task folder of this repository, "
                      f"{work}/<task>/briefs/, where its plan is saved. " + how())
    plan = task / f"PLAN_{task.name}.json"
    if not plan.is_file():
        raise Refused(f"the task folder {rel(task)} holds no plan {plan.name}, so no work order names the brief "
                      f"{rel(brief)}. " + how())
    try:
        res = cp.check(plan, approved=True, launching=launching)
    except cp.BadInput as e:
        raise Refused(f"the plan {rel(plan)} cannot be read: {e}. " + how())
    if not res.ok:
        raise Refused(f"the plan {rel(plan)} does not pass python3 tools/check_plan.py {rel(plan)} --approved:\n"
                      + "\n".join(f"- {r}" for r in res.reasons[:20]))
    planned = res.types.get(brief)
    if planned is None:
        raise Refused(f"no agent of the plan {rel(plan)} names the brief {rel(brief)}. Add it to the plan, with "
                      "its role and agent type, and show the change to the owner for approval.")
    if kind != planned:
        raise Refused(f"the launch's agent type {json.dumps(kind)} is not the type the plan {rel(plan)} gives the "
                      f"brief {rel(brief)}: {json.dumps(planned)}. Launch it as {json.dumps(planned)}, or change "
                      "the plan and show the change to the owner for approval.")


INPUT = {}


def log(data, reason):
    """Write the refusal, or a pass after one, to the hooks' log (tools/hook_log.py). A log that cannot be
    loaded is said on the error output, as record() says a failed write; the hook's answer stays."""
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    try:
        import hook_log
    except Exception as error:   # said, never swallowed
        print(f"check_plan_hook: the hooks' log could not be loaded ({type(error).__name__}: {error}).",
              file=sys.stderr)
        return
    hook_log.record("check_plan_hook", data, reason, ROOT)


def main():
    data = INPUT["data"] = json.loads(sys.stdin.read())
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise ValueError("the hook's input is not a JSON object with a tool_name")
    tool = data["tool_name"]
    if tool == "Workflow":
        raise Refused("the Workflow tool starts agents from a script, which this hook cannot see. Launch each "
                      "agent with the Agent tool, on a brief that its job's approved plan names.")
    if tool != "Agent":
        return
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise ValueError("the hook's input has no tool_input object")
    kind = ti.get("subagent_type")
    if "model" in ti:
        raise Refused(f"this launch sets the model {json.dumps(ti['model'])}. An agent of this project runs on "
                      "the model and effort of its agent type; launch it again with the agent type only.")
    if kind is None:
        raise Refused("this launch names no agent type, so Claude Code would run its general-purpose agent. "
                      "Launch it as the agent type its plan gives its brief.")
    if not isinstance(kind, str):
        raise ValueError(f"subagent_type is {json.dumps(kind)}, not a text")
    if load("check_agent_types").is_read_only(kind):
        return
    prompt = ti.get("prompt")
    if not isinstance(prompt, str):
        raise ValueError("the launch's prompt is not a text")
    cp = load("check_plan")
    briefs = load("relaunch").named_briefs(prompt, ROOT)
    if not briefs:
        raise Refused(f"the launch message of this {kind} agent names no brief ({load('project_paths').work()}/<task>/briefs/BRIEF_<name>.md). "
                      "Name the brief the agent carries out. " + how())
    if len(briefs) > 1:
        raise Refused(f"the launch message of this {kind} agent names {len(briefs)} briefs: "
                      + ", ".join(rel(b) for b in briefs) + ". A launch carries out one brief: name only the brief "
                      "this agent carries out, and launch each other brief as its own agent.")
    check_brief(briefs[0], kind, set(briefs), cp)


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        main()
        log(INPUT.get("data") or {}, None)
    except Refused as e:
        log(INPUT.get("data") or {}, f"Refused by the plan hook: {e}")
        print(f"Refused by the plan hook: {e}", file=sys.stderr)
        sys.exit(2)
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        print(f"Refused by the plan hook: the hook itself failed, or its input is broken "
              f"({type(error).__name__}: {error}).", file=sys.stderr)
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("check_plan_hook", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"check_plan_hook: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
        sys.exit(code)
    sys.exit(0)
