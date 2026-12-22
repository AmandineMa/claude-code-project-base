"""Tests of .claude/hooks/guard_files.py: .copier-answers.yml and, with full tracking, the to-do
table records/BACKLOG.json are never edited by hand; every other file passes. A fault of the
guard refuses the edit, says how to repair it, and is logged as a fault (tools/hook_log.py).

The inputs follow Claude Code's hooks page: the common input fields (tests/hook_input.py); Write
and Edit carry "file_path", an absolute path; NotebookEdit's "notebook_path" is read when present.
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


def project(tmp_path, full=True, gate=False):
    hook = tmp_path / ".claude" / "hooks" / "guard_files.py"
    hook.parent.mkdir(parents=True)
    shutil.copy(ROOT / ".claude" / "hooks" / "guard_files.py", hook)
    (tmp_path / "tools").mkdir()
    for name in ("project_paths.py", "hook_log.py"):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    if full:
        (tmp_path / "tools" / "backlog.py").write_text("# the to-do table's script\n", encoding="utf-8")
    if gate:
        shutil.copy(ROOT / "tools" / "closeout.py", tmp_path / "tools" / "closeout.py")
    return hook


def log_rows(root):
    path = root / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def call(hook, tool, path, raw=None, agent_type=None):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    data = hook_input.pre_tool_use(tool, {key: path, "content": "x", "old_string": "a", "new_string": "b"},
                                   session="s1", cwd=hook.parents[2])
    if agent_type:
        data.update(agent_id="agent-a1", agent_type=agent_type)
    r = subprocess.run([sys.executable, str(hook)], input=raw if raw is not None else json.dumps(data),
                       capture_output=True, text=True)
    assert r.stdout == ""
    return r.returncode, r.stderr


@pytest.mark.parametrize("tool", ["Write", "Edit", "NotebookEdit"])
@pytest.mark.parametrize("agent_type", [None, "opus-high"])
def test_the_answers_file_is_refused_to_every_caller(tmp_path, tool, agent_type):
    hook = project(tmp_path)
    code, err = call(hook, tool, str(tmp_path / ".copier-answers.yml"), agent_type=agent_type)
    assert code == 2 and "written by copier only" in err and "the skill base-update, section 1" in err


@pytest.mark.parametrize("tool", ["Write", "Edit", "NotebookEdit"])
def test_the_to_do_table_is_refused_with_full_tracking(tmp_path, tool):
    hook = project(tmp_path)
    code, err = call(hook, tool, str(tmp_path / "records" / "BACKLOG.json"))
    assert code == 2 and "tools/backlog.py" in err and "records/BACKLOG.json" in err


def test_the_to_do_table_passes_with_light_tracking(tmp_path):
    hook = project(tmp_path, full=False)
    assert call(hook, "Write", str(tmp_path / "records" / "BACKLOG.json")) == (0, "")


def test_with_a_private_folder_the_table_is_the_private_one(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    hook = project(tmp_path)
    code, err = call(hook, "Edit", str(tmp_path / "data" / "records" / "BACKLOG.json"))
    assert code == 2 and "data/records/BACKLOG.json" in err
    assert call(hook, "Edit", str(tmp_path / "records" / "BACKLOG.json")) == (0, "")


@pytest.mark.parametrize("path", ["records/../.copier-answers.yml", ".copier-answers.yml", "sub/.copier-answers.yml"])
def test_relative_and_roundabout_paths_are_resolved(tmp_path, path):
    hook = project(tmp_path)
    assert call(hook, "Write", path)[0] == 2


@pytest.mark.parametrize("path", ["records/BACKLOG.md", "records/STATE.md", "copier-answers.yml", "work/t/JOB_t.md",
                                  "records/BACKLOG.json.bak"])
def test_other_files_pass(tmp_path, path):
    hook = project(tmp_path)
    assert call(hook, "Write", str(tmp_path / path)) == (0, "")


def test_a_copy_outside_the_project_passes(tmp_path):
    hook = project(tmp_path / "proj")
    assert call(hook, "Write", str(tmp_path / "scratch" / ".copier-answers.yml")) == (0, "")
    assert call(hook, "Write", str(tmp_path / "scratch" / "records" / "BACKLOG.json")) == (0, "")


FAULT = "Refused by the file guard, .claude/hooks/guard_files.py"


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"tool_input": {}}', '{"tool_name": "Write", "tool_input": [1]}',
                                 '{"tool_name": "Write", "tool_input": {"file_path": 3}}',
                                 '{"tool_name": "Edit", "tool_input": {"old_string": "a"}}'])
def test_a_broken_input_is_refused(tmp_path, raw):
    code, err = call(project(tmp_path), "Write", "", raw=raw)
    assert code == 2 and FAULT in err and "its input is broken" in err and "Bash command" in err


def test_a_notebook_edit_with_no_path_passes(tmp_path):
    """The hooks page gives no input fields for NotebookEdit: a call without notebook_path is not read."""
    raw = json.dumps({"tool_name": "NotebookEdit", "tool_input": {"new_source": "x"}, "cwd": str(tmp_path)})
    assert call(project(tmp_path), "NotebookEdit", "", raw=raw) == (0, "")


def test_an_error_inside_its_checks_refuses_the_edit(tmp_path):
    hook = project(tmp_path)
    text = hook.read_text(encoding="utf-8")
    planted = text.replace("    rel = target(data)\n", "    raise RuntimeError('planted fault')\n", 1)
    assert planted != text
    hook.write_text(planted, encoding="utf-8")
    code, err = call(hook, "Write", str(tmp_path / "work" / "notes.md"))
    assert code == 2 and FAULT in err and "(RuntimeError: planted fault)" in err and "Bash command" in err
    assert [(r["hook"], r["result"], r["check"]) for r in log_rows(tmp_path)] == \
        [("guard_files", "fault", "RuntimeError: planted fault")]


def test_a_broken_input_with_a_session_id_is_a_logged_fault(tmp_path):
    hook = project(tmp_path)
    code, err = call(hook, "Write", "", raw='{"session_id": "s1", "hook_event_name": "PreToolUse", "tool_na')
    assert code == 2 and FAULT in err and "guard_files: the hook itself failed (JSONDecodeError" in err
    assert [(r["result"], r["session"]) for r in log_rows(tmp_path)] == [("fault", "s1")]


def test_a_log_it_cannot_load_is_said_and_the_refusal_stands(tmp_path):
    hook = project(tmp_path / "proj")
    (tmp_path / "proj" / "tools" / "hook_log.py").unlink()
    code, err = call(hook, "Write", str(tmp_path / "proj" / ".copier-answers.yml"))
    assert code == 2 and "guard_files: the hooks' log could not be loaded (ModuleNotFoundError" in err


def test_its_paths_module_missing_refuses_each_edit_in_the_project(tmp_path):
    hook = project(tmp_path / "proj")
    (tmp_path / "proj" / "tools" / "project_paths.py").unlink()
    code, err = call(hook, "Write", str(tmp_path / "proj" / "work" / "notes.md"))
    assert code == 2 and FAULT in err and "project_paths" in err
    assert [r["result"] for r in log_rows(tmp_path / "proj")] == ["fault"]
    assert call(hook, "Write", str(tmp_path / "scratch" / "notes.md")) == (0, ""), "outside the project: not read"


def test_other_tools_pass(tmp_path):
    hook = project(tmp_path)
    raw = json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo x > .copier-answers.yml"}})
    assert call(hook, "Bash", "", raw=raw) == (0, "")


def test_registered_on_the_three_file_tools():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    groups = [g for g in hooks["PreToolUse"] if any("guard_files.py" in h["command"] for h in g["hooks"])]
    assert len(groups) == 1 and set(groups[0]["matcher"].split("|")) == {"Write", "Edit", "NotebookEdit"}
    assert all(h.get("onFailure") == "block" for h in groups[0]["hooks"]), "a failure of the hook refuses the call"


GATE = {"enabled_checks": ["SF"], "SF": {"files": [], "exempt": [{"file": "a.md", "reason": "History."}]}}


def edit(hook, tool_input, tool="Edit"):
    data = {"session_id": "s1", "cwd": str(hook.parents[2]), "hook_event_name": "PreToolUse", "tool_name": tool,
            "tool_input": {"file_path": str(hook.parents[2] / "tools" / "closeout.json"), **tool_input}}
    r = subprocess.run([sys.executable, str(hook)], input=json.dumps(data), capture_output=True, text=True)
    return r.returncode, r.stderr


def test_an_exemption_without_its_reason_is_refused_in_the_gate_settings(tmp_path):
    hook = project(tmp_path, gate=True)
    (tmp_path / "tools" / "closeout.json").write_text(json.dumps(GATE, indent=1), encoding="utf-8")
    bare = dict(GATE, SF={"files": [], "exempt": [{"file": "a.md", "reason": "History."}, {"file": "b.md"}]})
    code, err = edit(hook, {"content": json.dumps(bare)}, tool="Write")
    assert code == 2 and "gives its reason" in err and 'SF exempt {"file": "b.md"}' in err
    code, err = edit(hook, {"old_string": '"reason": "History."', "new_string": '"reason": ""'})
    assert code == 2 and 'SF exempt {"file": "a.md", "reason": ""}' in err
    assert (tmp_path / ".claude/state/hook_log.jsonl").is_file(), "the refusal is logged"
    assert edit(hook, {"old_string": '"reason": "History."', "new_string": '"reason": "Old names."'}) == (0, "")
    assert edit(hook, {"content": json.dumps(GATE)}, tool="Write") == (0, "")
    assert edit(hook, {"content": "{ not json"}, tool="Write") == (0, ""), "the gate stops on it, exit 2"
