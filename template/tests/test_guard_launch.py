"""Tests of .claude/hooks/guard_launch.py: an agent is launched as one of the project's agent
types, with no model; where the plan hook exists, the model and a missing type are left to it.
Without it, another type built into Claude Code passes on the owner's words, quoted on a line
of the launch message. Where the close-out gate's file exists, a brief its check BR flags is
refused, naming each record and what to add; an exempted brief passes.

Each test copies the hook, tools/check_agent_types.py and the hooks' log, tools/hook_log.py, into
a fake project with a CLAUDE.md whose map lists one type of the project's own, and feeds the hook
the JSON Claude Code sends: the page's PreToolUse input (tests/hook_input.py). A fault is read back
from the hooks' log.
"""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ".claude/hooks/guard_launch.py"
MAP = ("# demo\n\n| What | Where |\n|---|---|\n"
       "| Agent type `scorer`: scores one item; reads the standing block: no | `.claude/agents/scorer.md` |\n")


def project(tmp_path, claude_md=MAP, plan_hook=False):
    root = tmp_path / "proj"
    for rel in (HOOK, "tools/check_agent_types.py", "tools/hook_log.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    if claude_md is not None:
        (root / "CLAUDE.md").write_text(claude_md, encoding="utf-8")
    if plan_hook:
        (root / ".claude/hooks/check_plan_hook.py").write_text("# the plan hook's file\n", encoding="utf-8")
    return root


def launch(root, kind="opus-high", tool="Agent", raw=None, **extra):
    ti = {"prompt": "Carry out the brief work/t/briefs/BRIEF_x.md.", "description": "x", **extra}
    if kind is not None:
        ti["subagent_type"] = kind
    payload = raw if raw is not None else json.dumps(hook_input.pre_tool_use(tool, ti, session="s1", cwd=root))
    r = subprocess.run([sys.executable, str(root / HOOK)], input=payload, capture_output=True, text=True)
    assert r.stdout == ""
    return r.returncode, r.stderr


@pytest.mark.parametrize("kind", ["opus-xhigh", "opus-high", "opus-medium", "verifier", "scorer"])
def test_a_project_type_with_no_model_passes(tmp_path, kind):
    assert launch(project(tmp_path), kind) == (0, "")


@pytest.mark.parametrize("kind", ["Explore", "general-purpose", "Opus-high", "scorer2"])
def test_a_type_that_is_not_the_project_s_is_refused(tmp_path, kind):
    code, err = launch(project(tmp_path), kind)
    assert code == 2 and f'the agent type "{kind}" is not one of this project\'s' in err and "scorer" in err


def test_a_model_is_refused(tmp_path):
    code, err = launch(project(tmp_path), model="sonnet")
    assert code == 2 and 'sets the model "sonnet"' in err and "Refused by the launch guard" in err


@pytest.mark.parametrize("kind", [None, ""])
def test_a_launch_with_no_type_is_refused(tmp_path, kind):
    code, err = launch(project(tmp_path), kind)
    assert code == 2 and "names no agent type" in err and "opus-high" in err


def test_where_the_plan_hook_exists_it_keeps_the_model_and_the_missing_type(tmp_path):
    root = project(tmp_path, plan_hook=True)
    assert launch(root, model="sonnet") == (0, "")
    assert launch(root, None) == (0, "")
    assert launch(root, "Explore", model="sonnet") == (0, ""), "a built-in type is the plan hook's to check"


def test_without_claude_md_only_the_base_types_pass(tmp_path):
    root = project(tmp_path, claude_md=None)
    assert launch(root, "verifier")[0] == 0
    assert launch(root, "scorer")[0] == 2


def test_other_tools_pass(tmp_path):
    assert launch(project(tmp_path), tool="Bash") == (0, "")


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"tool_name": "Agent"}',
                                 '{"tool_name": "Agent", "tool_input": {"subagent_type": 3}}'])
def test_a_broken_input_is_refused(tmp_path, raw):
    code, err = launch(project(tmp_path), raw=raw)
    assert code == 2 and "the hook itself failed, or its input is broken" in err


def log_rows(root):
    path = root / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def test_its_own_error_is_a_logged_fault(tmp_path):
    """A broken input that still gives its session id, and a planted error in tools/check_agent_types.py."""
    root = project(tmp_path)
    code, err = launch(root, raw='{"session_id": "s1", "hook_event_name": "PreToolUse", "tool_na')
    assert code == 2 and "guard_launch: the hook itself failed (JSONDecodeError" in err
    (root / "tools/check_agent_types.py").write_text("raise RuntimeError('planted')\n", encoding="utf-8")
    code, err = launch(root)
    assert code == 2 and "guard_launch: the hook itself failed (RuntimeError: planted)" in err
    assert [(r["result"], r["session"]) for r in log_rows(root)] == [("fault", "s1")] * 2


def test_a_log_it_cannot_load_is_said_and_the_refusal_stands(tmp_path):
    root = project(tmp_path)
    (root / "tools/hook_log.py").unlink()
    code, err = launch(root, "Explore")
    assert code == 2 and "guard_launch: the hooks' log could not be loaded (FileNotFoundError" in err


def test_wired_on_every_launch_and_blocks_on_failure():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entries = [e for e in settings["hooks"]["PreToolUse"]
               if any("guard_launch.py" in h.get("command", "") for h in e["hooks"])]
    assert len(entries) == 1 and entries[0]["matcher"] == "Agent"
    assert all(h.get("onFailure") == "block" for h in entries[0]["hooks"])


def test_the_first_launch_waits_for_the_session_s_record(tmp_path):
    root = project(tmp_path)
    shutil.copy(ROOT / "tools" / "start.py", root / "tools" / "start.py")
    shutil.copy(ROOT / "tools" / "project_paths.py", root / "tools" / "project_paths.py")
    (root / ".copier-answers.yml").write_text("tracking: full\n", encoding="utf-8")
    (root / "records" / "sessions").mkdir(parents=True)
    state = root / ".claude" / "state" / "start_s1.json"
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"started": 4e9}), encoding="utf-8")
    code, err = launch(root)
    assert code == 2 and "record-first guard" in err and "tools/start.py --record-only" in err
    assert launch(root, raw=json.dumps({"session_id": "s1", "agent_id": "a1", "tool_name": "Agent",
                                        "tool_input": {"subagent_type": "opus-high", "prompt": "x"}})) == (0, "")
    state.write_text(json.dumps({"started": 0}), encoding="utf-8")
    (root / "records" / "sessions" / "SESSION_2026-12-07.md").write_text("# Session\n", encoding="utf-8")
    assert launch(root) == (0, "")


def test_a_refused_launch_is_logged(tmp_path):
    root = project(tmp_path)
    shutil.copy(ROOT / "tools" / "hook_log.py", root / "tools" / "hook_log.py")
    assert launch(root, "Explore")[0] == 2
    row = json.loads((root / ".claude/state/hook_log.jsonl").read_text(encoding="utf-8"))
    assert (row["hook"], row["act"], row["result"], row["session"]) == ("guard_launch", "Agent Explore", "refused", "s1")


READ_ONLY = ["web-fetch", "claude-code-guide"]


@pytest.mark.parametrize("kind", READ_ONLY)
def test_a_read_only_agent_passes_with_no_brief_commit_or_scratch_line(tmp_path, kind):
    root = project(tmp_path)
    payload = json.dumps({"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Agent",
                          "tool_input": {"prompt": "Read https://example.com/page and quote the passage on hooks.",
                                         "description": "read a page", "subagent_type": kind}})
    r = subprocess.run([sys.executable, str(root / HOOK)], input=payload, capture_output=True, text=True)
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


@pytest.mark.parametrize("plan_hook", [False, True])
def test_a_read_only_agent_with_a_model_is_refused_where_this_hook_checks_the_model(tmp_path, plan_hook):
    code, err = launch(project(tmp_path, plan_hook=plan_hook), "web-fetch", model="opus")
    assert (code == 2 and 'sets the model "opus"' in err) if not plan_hook else (code, err) == (0, "")


def test_a_read_only_agent_passes_the_record_first_guard(tmp_path):
    root = project(tmp_path)
    tools = root / "tools"
    (tools / "start.py").write_text("def record_missing(session, root):\n    return 'Refused: no record yet.'\n",
                                    encoding="utf-8")
    code, err = launch(root, "opus-high")
    assert code == 2 and "no record yet" in err
    assert launch(root, "web-fetch") == (0, "")


@pytest.mark.parametrize("kind", ["Explore", "general-purpose", "statusline-setup"])
def test_another_built_in_type_is_refused_without_saved_plans_and_left_to_the_plan_hook_with_them(tmp_path, kind):
    code, err = launch(project(tmp_path), kind)
    assert code == 2 and "is not one of this project's" in err and "web-fetch or claude-code-guide" in err
    assert 'on a line of its own of this form: Owner\'s words naming this type: "<the owner\'s words>"' in err
    assert launch(project(tmp_path / "with", plan_hook=True), kind) == (0, "")


# --- another type built into Claude Code, on the owner's words ----------------------------------------------

BRIEF = "Carry out the brief work/t/briefs/BRIEF_x.md.\nScratch folder: /tmp/x"
WORDS = 'Owner\'s words naming this type: "use the planning agent to map the old parser"'
FORM = 'Owner\'s words naming this type: "<the owner\'s words>"'


def no_record(root):
    """A start tool whose record-first guard refuses: the session's record does not exist yet."""
    (root / "tools" / "start.py").write_text(
        "def record_missing(session, root):\n    return 'Refused: no record yet.'\n", encoding="utf-8")


@pytest.mark.parametrize("kind", ["Explore", "Plan", "general-purpose"])
@pytest.mark.parametrize("line", [
    WORDS,
    '  Owner\'s words naming this type: "Explore, for the map of the parser"  ',
    'Owner\'s words naming this type: "take the "general" one"',
    'Owner\'s words naming this type: "ok"\r',
])
def test_without_saved_plans_a_built_in_type_passes_on_the_owner_s_words(tmp_path, kind, line):
    root = project(tmp_path)
    assert launch(root, kind, prompt=f"{BRIEF}\n{line}\nWrites: its report.") == (0, "")


@pytest.mark.parametrize("line", [
    "",
    "- " + WORDS,
    "The owner said it. " + WORDS,
    WORDS.lower(),
])
def test_without_saved_plans_a_built_in_type_without_the_line_is_refused_and_told_its_form(tmp_path, line):
    code, err = launch(project(tmp_path), "Explore", prompt=f"{BRIEF}\n{line}")
    assert code == 2 and 'the agent type "Explore" is not one of this project\'s' in err
    assert f"on a line of its own of this form: {FORM} (the skill coordinator, section 3)" in err


@pytest.mark.parametrize("quoted", ['""', '"   "', '"..."', '"_"', "use the planning agent", '"',
                                    '"use the planning agent" (the job record)', '\u201cuse the planning agent\u201d'])
def test_without_saved_plans_the_line_not_of_its_form_is_refused(tmp_path, quoted):
    code, err = launch(project(tmp_path), "Explore", prompt=f"{BRIEF}\nOwner's words naming this type: {quoted}")
    assert code == 2 and 'the agent type "Explore" is not one of this project\'s' in err
    assert ('line "Owner\'s words naming this type:" is not of this form, with at least one letter or digit '
            f"between the double quotes and nothing after them: {FORM} (the skill coordinator, section 3)") in err


def test_the_skill_coordinator_gives_the_line_s_form_as_the_guard_reads_it():
    """The skill coordinator, section 7, item 2, tells the coordinator to write the line the guard
    reads; its form there is the guard's, word for word."""
    text = (ROOT / ".claude/skills/coordinator/SKILL.md").read_text(encoding="utf-8")
    assert f"on a line of its own of exactly this form: `{FORM}`" in text


def test_the_owner_s_words_count_only_in_the_launch_message(tmp_path):
    root = project(tmp_path)
    assert launch(root, "Explore", description=WORDS)[0] == 2
    assert launch(root, "Explore", prompt=None)[0] == 2
    assert launch(root, "Explore", prompt=f"{BRIEF}\n{WORDS}") == (0, "")


def test_a_built_in_type_on_the_owner_s_words_keeps_the_model_check_and_the_record_first_guard(tmp_path):
    root = project(tmp_path)
    code, err = launch(root, "Explore", prompt=f"{BRIEF}\n{WORDS}", model="haiku")
    assert code == 2 and 'sets the model "haiku"' in err
    no_record(root)
    code, err = launch(root, "Explore", prompt=f"{BRIEF}\n{WORDS}")
    assert code == 2 and "no record yet" in err


@pytest.mark.parametrize("kind", ["opus-high", "scorer", "web-fetch", "claude-code-guide"])
def test_the_line_changes_nothing_for_a_project_type_or_a_read_only_agent(tmp_path, kind):
    root = project(tmp_path)
    assert launch(root, kind, prompt=f"{BRIEF}\n{WORDS}") == launch(root, kind) == (0, "")
    with_line = launch(root, kind, prompt=f"{BRIEF}\n{WORDS}", model="sonnet")
    assert with_line == launch(root, kind, model="sonnet") and 'sets the model "sonnet"' in with_line[1]
    no_record(root)
    assert launch(root, kind, prompt=f"{BRIEF}\n{WORDS}") == launch(root, kind)


@pytest.mark.parametrize("kind", ["Explore", "general-purpose", "opus-high", "web-fetch", None])
@pytest.mark.parametrize("extra", [{}, {"model": "sonnet"}])
def test_with_saved_plans_the_line_changes_nothing(tmp_path, kind, extra):
    root = project(tmp_path, plan_hook=True)
    assert launch(root, kind, prompt=f"{BRIEF}\n{WORDS}", **extra) == launch(root, kind, **extra)
    no_record(root)
    with_line = launch(root, kind, prompt=f"{BRIEF}\n{WORDS}", **extra)
    assert with_line == launch(root, kind, **extra)
    assert with_line == ((0, "") if kind == "web-fetch" else (2, "Refused by the launch guard: no record yet.\n"))


def test_in_this_render_the_line_lets_a_built_in_type_through_only_without_saved_plans(tmp_path):
    plan_hook = (ROOT / ".claude/hooks/check_plan_hook.py").is_file()
    root = project(tmp_path, plan_hook=plan_hook)
    with_line, without = launch(root, "Explore", prompt=f"{BRIEF}\n{WORDS}"), launch(root, "Explore")
    if plan_hook:
        assert with_line == without == (0, ""), "with saved work orders, the plan hook checks a built-in type"
    else:
        assert with_line == (0, "") and without[0] == 2 and FORM in without[1]


# --- the brief's records: the gate's check BR ------------------------------------------------------------

GATE = ("tools/closeout.py", "tools/project_paths.py", "tools/relaunch.py", "tools/transcript.py")
FLAGGED = "# Brief\n\nRead `work/t/JOB_t.md`.\n\nVerbatim from `work/t/reports/VERIFY_a.md`:\n"
FIXED = "# Brief\n\nRead `work/t/JOB_t.md`, section 2.\n\nVerbatim from `work/t/reports/VERIFY_a.md` (not to be read):\n"


def gated(tmp_path, brief=FLAGGED, exempt=(), enabled=("BR",)):
    """A project with the gate's code and settings, and the brief work/t/briefs/BRIEF_x.md."""
    root = project(tmp_path)
    for rel in GATE:
        shutil.copy(ROOT / rel, root / rel)
    cfg = {"enabled_checks": list(enabled), "BR": {"files": ["work/*/briefs/*.md"], "exempt": list(exempt)}}
    (root / "tools/closeout.json").write_text(json.dumps(cfg), encoding="utf-8")
    (root / "work/t/briefs").mkdir(parents=True)
    (root / "work/t/briefs/BRIEF_x.md").write_text(brief, encoding="utf-8")
    return root


def test_a_brief_the_gate_flags_is_refused_naming_each_record_and_what_to_add(tmp_path):
    code, err = launch(gated(tmp_path))
    assert code == 2 and err.startswith("Refused by the launch guard: the brief names a record without the part")
    assert ("  BR work/t/briefs/BRIEF_x.md:3 names the job record `work/t/JOB_t.md` without the part its agent "
            "reads: name the section (its number or heading)") in err
    assert ("  BR work/t/briefs/BRIEF_x.md:5 names the report `work/t/reports/VERIFY_a.md` as the source of what the "
            "brief quotes: say it is not to be read") in err


def test_a_brief_with_its_parts_an_exempted_brief_or_no_check_passes(tmp_path):
    assert launch(gated(tmp_path / "a", FIXED)) == (0, "")
    reason = [{"file": "work/t/briefs/BRIEF_x.md", "reason": "Launched before the check."}]
    assert launch(gated(tmp_path / "b", exempt=reason)) == (0, ""), "an exempted brief"
    assert launch(gated(tmp_path / "c", enabled=())) == (0, ""), "BR not enabled"
    assert launch(gated(tmp_path / "d"), prompt="Carry out the brief work/t/briefs/BRIEF_none.md.") == (0, ""), \
        "a brief that is no file is the plan hook's and the relaunch hook's to check"
    assert launch(project(tmp_path / "e")) == (0, ""), "without the gate's file"


def test_a_read_only_agent_is_not_held_by_the_brief_check(tmp_path):
    assert launch(gated(tmp_path), "claude-code-guide") == (0, "")


def test_a_gate_settings_error_refuses_the_launch(tmp_path):
    code, err = launch(gated(tmp_path, exempt=[{"file": "work/t/briefs/BRIEF_x.md"}]))
    assert code == 2 and "the close-out gate's settings cannot be read, so the brief's check BR cannot run" in err
    assert "each exempt entry needs a file and its reason" in err
