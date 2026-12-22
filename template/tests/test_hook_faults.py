"""The test over every hook: a hook's own error is a "fault" line in the hooks' log, its error said on
its error output, and its event's code (the owner's ruling, "Code by event"): 2 before a tool and after
one (PreToolUse, PostToolUse, PostToolUseFailure); 1 on the owner's messages (UserPromptSubmit,
UserPromptExpansion), the stop (Stop, SubagentStop) and the session's start (SessionStart). One
exception, the owner's ruling "Let it through": the return hook exits 1 before a hand-back (EXCEPTIONS).

It runs on a throwaway copy of this project's .claude/ and tools/, never on the project's own files.
The hooks are found two ways, so that a hook added later is caught: every file of .claude/hooks/ has
its row in PLANTS, and every hook the settings name has its file. Each entry of the settings is a
case, on its event's input as Claude Code's hooks page documents it (tests/hook_input.py); where the
matcher names no tool of tests/hook_input.py, a pattern of MCP tools' names, on the tool and input of
the hook's row in PLANTS. Two
planted faults per case: the input with a byte that is not UTF-8, which breaks a hook as it reads;
and, where the hook reaches one on the page's input, a helper of tools/ replaced by a module that
raises, or one field of the input of the wrong type, which breaks it inside its work (PLANTS). One
more test removes a hook file that a settings entry names.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import hook_input  # noqa: E402

CODES = {"PreToolUse": 2, "PostToolUse": 2, "PostToolUseFailure": 2, "UserPromptSubmit": 1, "UserPromptExpansion": 1,
         "Stop": 1, "SubagentStop": 1, "SessionStart": 1}
# The owner's exceptions, (hook file, event): code. The return hook's own fault before a hand-back lets it go, so
# that the agent's report is delivered; the hook file missing too.
EXCEPTIONS = {("agent_return.py", "PreToolUse"): 1}
TOOL_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")
HOOK = re.compile(r"\$CLAUDE_PROJECT_DIR/\.claude/hooks/([\w.-]+\.py)")
LOG = pathlib.Path(".claude") / "state" / "hook_log.jsonl"
PLANTED = 'raise RuntimeError("planted fault")\n'

# Each hook's fault planted inside its work, by event, where the page's input reaches one:
#   ("helper", <module of tools/>, <tool>, <tool_input or None for the page's>): that module raises;
#   ("field", <tool>, <field>, <value>): the page's input with that field of a wrong type.
# A hook with no entry for an event gets the byte plant alone: on the page's input it reaches no helper
# (its helpers sit behind its own early returns, the inner paths of the builders after this test) and
# no field of a wrong type breaks it.
PLANTS = {
    "after_agent.py": {"PostToolUse": ("helper", "job_record", "Agent", None)},
    "after_bash.py": {},
    "after_card.py": {"PostToolUse": ("helper", "job_record", "AskUserQuestion", None)},
    "after_fetch.py": {},
    "after_send.py": {"PostToolUse": ("helper", "doc_index", "SendUserFile", None)},
    "after_write.py": {"PostToolUse": ("helper", "job_record", "Write", None)},
    "agent_return.py": {"SubagentStop": ("helper", "job_record", None, None),
                        "PreToolUse": ("helper", "transcript", "SubagentHandback", None)},   # the hand-back's path
    "answer_not_option.py": {"PostToolUse": ("field", "AskUserQuestion", "tool_input", 5)},
    "check_card_hook.py": {"PreToolUse": ("helper", "project_paths", "AskUserQuestion", None)},
    "check_plan_hook.py": {"PreToolUse": ("helper", "check_plan", "Agent", None)},
    "check_question_hook.py": {"PreToolUse": ("helper", "detect_codes", "AskUserQuestion", None)},
    "check_relaunch_hook.py": {"PreToolUse": ("helper", "relaunch", "Agent", None)},
    "context_watch.py": {"UserPromptSubmit": ("helper", "measure_context", None, None)},
    "guard_bash.py": {"PreToolUse": ("field", "Bash", "tool_name", 5)},
    "guard_checker_writes.py": {event: ("field", "Bash", "tool_name", 5) for event in TOOL_EVENTS},
    "guard_commit_message.py": {"PreToolUse": ("field", "Bash", "tool_name", 5)},
    "guard_files.py": {"PreToolUse": ("helper", "closeout", "Write",
                                      {"file_path": "{root}/tools/closeout.json", "content": "{}"})},
    "guard_git.py": {"PreToolUse": ("field", "Bash", "tool_name", 5)},
    "guard_launch.py": {"PreToolUse": ("helper", "check_agent_types", "Agent", None)},
    "guard_read.py": {"PreToolUse": ("helper", "job_record", "Read", None)},
    "guard_session_effort.py": {"PreToolUse": ("helper", "transcript", "mcp__claude-code-remote__create_session",
                                               {"prompt": "Resume from the records.", "effort": "high"})},
    "guard_skill.py": {"PreToolUse": ("helper", "check_agent_types", "Agent", {"prompt": "x", "subagent_type": "web-fetch"})},
    "owner_message.py": {"UserPromptSubmit": ("helper", "owner_notes", None, None)},
    "session_start.py": {},
    "stop_guard.py": {"Stop": ("field", None, "last_assistant_message", 5)},
    "web_search_notice.py": {},
}


def settings_entries(root=ROOT):
    """(event, matcher, hook file) of each hook the settings name, in order."""
    data = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))
    out = []
    for event, groups in data.get("hooks", {}).items():
        for group in groups:
            for hook in group.get("hooks", []):
                m = HOOK.search(hook.get("command", ""))
                out.append((event, group.get("matcher"), m.group(1) if m else hook.get("command")))
    return out


def page_input(event, matcher, tool=None, given=None, hook=None):
    """The page's input of the event: for a tool event, of the tool the plant names or the matcher's first.
    A matcher whose first name is no tool of tests/hook_input.py (a pattern, as of MCP tools' names) takes the
    tool and the input of the hook's helper plant in PLANTS."""
    if event in TOOL_EVENTS:
        if tool is None and matcher.split("|")[0] not in hook_input.TOOL_INPUTS:
            _, _, tool, given = PLANTS[hook][event]
        return hook_input.for_event(event, tool or matcher.split("|")[0], given=given)
    if event == "SessionStart":
        return hook_input.session_start(source=matcher or "startup")
    return hook_input.for_event(event)


def cases():
    out = []
    for event, matcher, hook in settings_entries():
        if hook not in PLANTS:
            continue
        out.append(pytest.param(event, matcher, hook, "byte", id=f"{hook}-{event}-{matcher}-byte"))
        if event in PLANTS[hook]:
            out.append(pytest.param(event, matcher, hook, PLANTS[hook][event][0], id=f"{hook}-{event}-{matcher}-inner"))
    return out


@pytest.fixture(scope="module")
def copy(tmp_path_factory):
    """A throwaway copy of the hooks, the settings and the tools."""
    dest = tmp_path_factory.mktemp("hooks") / "project"
    for part in (".claude", "tools"):
        shutil.copytree(ROOT / part, dest / part, ignore=shutil.ignore_patterns("__pycache__", "state"))
    return dest


def run(copy, hook, raw, command=None):
    """(exit code, error output, the "fault" rows of the hook) of one run of the hook in the copy."""
    log = copy / LOG
    if log.exists():
        log.unlink()
    args = ["sh", "-c", command] if command else [sys.executable, str(copy / ".claude" / "hooks" / hook)]
    r = subprocess.run(args, input=raw, capture_output=True, cwd=copy, timeout=120,
                       env={**os.environ, "CLAUDE_PROJECT_DIR": str(copy)})
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return r.returncode, r.stderr.decode("utf-8", "replace"), [x for x in rows if x.get("result") == "fault"]


def test_every_hook_file_has_its_row_and_every_hook_the_settings_name_its_file():
    files = sorted(p.name for p in (ROOT / ".claude" / "hooks").glob("*.py"))
    assert [f for f in files if f not in PLANTS] == [], "a hook file with no row in PLANTS"
    assert [h for _, _, h in settings_entries() if not (ROOT / ".claude" / "hooks" / h).is_file()] == [], \
        "a settings entry whose hook file is missing"
    named = {h for _, _, h in settings_entries()}
    assert [f for f in files if f not in named] == [], "a hook file the settings do not run"


@pytest.mark.parametrize("event, matcher, hook, plant", cases())
def test_a_hooks_own_error_is_a_logged_fault_said_with_its_events_code(copy, event, matcher, hook, plant):
    spec = PLANTS[hook].get(event) if plant != "byte" else None
    planted = None
    if plant == "byte":
        data = page_input(event, matcher, hook=hook)
        raw = json.dumps(data).encode("utf-8").replace(b'"cwd": "', b'"cwd": "\xff', 1)
        error = "UnicodeDecodeError"
    elif spec[0] == "helper":
        _, module, tool, given = spec
        given = json.loads(json.dumps(given).replace("{root}", str(copy))) if given else None
        raw = json.dumps(page_input(event, matcher, tool, given)).encode("utf-8")
        planted = copy / "tools" / f"{module}.py"
        error = "RuntimeError: planted fault"
    else:
        _, tool, field, value = spec
        raw = json.dumps(dict(page_input(event, matcher, tool), **{field: value})).encode("utf-8")
        error = ""
    kept = planted.read_bytes() if planted else None
    try:
        if planted:
            planted.write_text(PLANTED, encoding="utf-8")
        code, err, faults = run(copy, hook, raw)
    finally:
        if planted:
            planted.write_bytes(kept)
    assert [(f["hook"], f["session"]) for f in faults] == [(hook[:-3], hook_input.SESSION)], err
    assert faults[0]["check"].startswith(error), faults[0]["check"]
    assert err.strip(), "its error output says the fault"
    assert code == EXCEPTIONS.get((hook, event), CODES[event]), err


def missing_cases():
    """For each event of the settings, its first hook, and each entry of EXCEPTIONS: the file removed (item 4)."""
    out, seen = [], set()
    for event, matcher, hook in settings_entries():
        if (event in seen and (hook, event) not in EXCEPTIONS) or not (ROOT / ".claude" / "hooks" / hook).is_file():
            continue
        seen.add(event)
        out.append(pytest.param(event, matcher, hook, id=f"{event}-{hook}"))
    return out


@pytest.mark.parametrize("event, matcher, hook", missing_cases())
def test_a_hook_file_the_settings_name_but_the_folder_lacks(copy, event, matcher, hook):
    data = json.loads((copy / ".claude" / "settings.json").read_text(encoding="utf-8"))
    command = next(h["command"] for g in data["hooks"][event] for h in g["hooks"] if HOOK.search(h["command"]).group(1) == hook)
    path = copy / ".claude" / "hooks" / hook
    aside = path.with_name(hook + ".aside")
    path.rename(aside)
    try:
        code, err, _ = run(copy, hook, json.dumps(page_input(event, matcher, hook=hook)).encode("utf-8"),
                           command=command)
    finally:
        aside.rename(path)
    assert len(err.strip().splitlines()) == 1 and hook in err, err
    assert code == EXCEPTIONS.get((hook, event), CODES[event]), err
