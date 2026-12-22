"""Tests of .claude/hooks/guard_checker_writes.py: an agent of the type "verifier" writes only its
report in work/<task>/reports/; every other caller passes. On the shell, a verifier's command
that changes the repository outside the reports folders is named to it after the command,
by the shared reader tools/changed_files.py. An error inside the guard on a verifier's call,
and a broken input, exit 2 with the repair, and are logged as faults; the main session passes
a broken guard. A command that goes uncompared is a skip, said and logged (tools/hook_log.py).

The inputs follow Claude Code's hooks page: a subagent's tool call carries "agent_id" and
"agent_type"; the Write tool's input has "file_path" (absolute) and "content".
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def project(tmp_path):
    hook = tmp_path / ".claude" / "hooks" / "guard_checker_writes.py"
    hook.parent.mkdir(parents=True)
    shutil.copy(ROOT / ".claude" / "hooks" / "guard_checker_writes.py", hook)
    (tmp_path / "tools").mkdir()
    for name in ("project_paths.py", "changed_files.py", "hook_log.py"):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    return hook


def log_rows(root):
    path = root / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def call(hook, tool, tool_input, agent_type="verifier", raw=None):
    data = {"session_id": "s1", "transcript_path": "/x/s1.jsonl", "cwd": str(hook.parents[2]),
            "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_1"}
    if agent_type is not None:
        data.update(agent_id="agent-a1", agent_type=agent_type)
    r = subprocess.run([sys.executable, str(hook)], input=raw if raw is not None else json.dumps(data),
                       capture_output=True, text=True)
    return r.returncode, r.stderr


def write(root, rel):
    return {"file_path": str(root / rel), "content": "# Verify\n"}


def test_verifier_writes_its_report(tmp_path):
    hook = project(tmp_path)
    assert call(hook, "Write", write(tmp_path, "work/demo/reports/VERIFY_parser.md")) == (0, "")


def test_verifier_writing_elsewhere_is_refused(tmp_path):
    hook = project(tmp_path)
    for rel in ("work/demo/parser.md", "work/demo/reports.md", "work/reports/x.md", "README.md",
                "work/demo/reports/../parser.md", "work/demo/drafts/reports/VERIFY_x.md"):
        code, err = call(hook, "Write", write(tmp_path, rel))
        assert code == 2 and "writes only its report" in err, rel
    code, err = call(hook, "Write", {"file_path": "/tmp/outside.md", "content": "x"})
    assert code == 2


def test_verifier_edit_and_notebook_edit_are_refused(tmp_path):
    hook = project(tmp_path)
    report = str(tmp_path / "work/demo/reports/VERIFY_parser.md")
    code, err = call(hook, "Edit", {"file_path": report, "old_string": "a", "new_string": "b"})
    assert code == 2 and "never edits" in err
    assert call(hook, "NotebookEdit", {"notebook_path": str(tmp_path / "n.ipynb"), "new_source": "x"})[0] == 2


def test_relative_path_is_read_from_cwd(tmp_path):
    hook = project(tmp_path)
    assert call(hook, "Write", {"file_path": "work/demo/reports/VERIFY_x.md", "content": "x"})[0] == 0
    assert call(hook, "Write", {"file_path": "work/demo/x.md", "content": "x"})[0] == 2


def test_main_session_and_other_agent_types_pass(tmp_path):
    hook = project(tmp_path)
    assert call(hook, "Write", write(tmp_path, "work/demo/parser.md"), agent_type=None) == (0, "")
    assert call(hook, "Edit", {"file_path": str(tmp_path / "x.md"), "old_string": "a", "new_string": "b"},
                agent_type=None) == (0, "")
    assert call(hook, "Write", write(tmp_path, "work/demo/parser.md"), agent_type="opus-high") == (0, "")


FAULT = "Refused by the checker's write guard, .claude/hooks/guard_checker_writes.py"


def test_a_broken_input_is_refused_whoever_the_caller(tmp_path):
    hook = project(tmp_path)
    for raw in ("", "not json", "[]", '{"agent_type": "verifier"}', '{"tool_name": 3}'):
        code, err = call(hook, "Write", {}, raw=raw)
        assert code == 2 and FAULT in err and "its input is broken" in err, raw
    code, err = call(hook, "Write", {}, raw='{"agent_type": "verifier", "tool_name": "Write", "tool_input": [1]}')
    assert code == 2 and FAULT in err and "is not a JSON object" in err
    assert call(hook, "Write", {}, raw='{"tool_name": "Write", "tool_input": [1]}') == (0, ""), "not a verifier"


def test_an_error_inside_its_checks_refuses_a_verifier_s_call(tmp_path):
    hook = project(tmp_path)
    text = hook.read_text(encoding="utf-8")
    planted = text.replace("    below = paths().in_work(rel)\n", "    raise RuntimeError('planted fault')\n", 1)
    assert planted != text
    hook.write_text(planted, encoding="utf-8")
    code, err = call(hook, "Write", write(tmp_path, "work/demo/reports/VERIFY_parser.md"))
    assert code == 2 and FAULT in err and "(RuntimeError: planted fault)" in err and "main session" in err
    assert [(r["result"], r["check"]) for r in log_rows(tmp_path)] == [("fault", "RuntimeError: planted fault")]
    assert call(hook, "Write", write(tmp_path, "work/demo/parser.md"), agent_type=None) == (0, "")
    assert call(hook, "Write", write(tmp_path, "work/demo/parser.md"), agent_type="opus-high") == (0, "")


def test_its_paths_module_missing_refuses_a_verifier_only(tmp_path):
    hook = project(tmp_path)
    (tmp_path / "tools" / "project_paths.py").unlink()
    code, err = call(hook, "Write", write(tmp_path, "work/demo/reports/VERIFY_parser.md"))
    assert code == 2 and FAULT in err and "project_paths" in err
    assert call(hook, "Write", write(tmp_path, "work/demo/parser.md"), agent_type=None) == (0, "")
    assert call(hook, "Edit", {"file_path": str(tmp_path / "x.md"), "old_string": "a", "new_string": "b"},
                agent_type=None) == (0, "")
    assert shell(hook, "PreToolUse", agent_type=None) is None, "the main session's command goes on"


def test_registered_on_the_three_file_tools_and_around_each_command():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]

    def matchers(event):
        return sorted(g["matcher"] for g in hooks.get(event, [])
                      if any("guard_checker_writes.py" in h["command"] for h in g["hooks"]))
    assert matchers("PreToolUse") == ["Bash", "Write|Edit|NotebookEdit"]
    assert matchers("PostToolUse") == ["Bash"] and matchers("PostToolUseFailure") == ["Bash"]


def test_the_verifier_may_write_but_not_edit():
    text = (ROOT / ".claude" / "agents" / "verifier.md").read_text(encoding="utf-8")
    line = next(x for x in text.splitlines() if x.startswith("disallowedTools:"))
    tools = {t.strip() for t in line.split(":", 1)[1].split(",")}
    assert "Write" not in tools and {"Edit", "NotebookEdit"} <= tools
    assert next(x for x in text.splitlines() if x.startswith("name:")).split(":", 1)[1].strip() == "verifier"


def test_with_a_private_folder_the_report_goes_in_its_work_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    hook = project(tmp_path)
    assert call(hook, "Write", write(tmp_path, "data/work/demo/reports/VERIFY_parser.md")) == (0, "")
    code, err = call(hook, "Write", write(tmp_path, "work/demo/reports/VERIFY_parser.md"))
    assert code == 2 and "data/work/<task>/reports/" in err


# --- the shell: a verifier's command that changes the repository -------------------------------

GIT = ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t"]


def repo(tmp_path):
    hook = project(tmp_path)
    (tmp_path / ".gitignore").write_text(".claude/state/\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# demo\n", encoding="utf-8")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
        subprocess.run([*GIT, *args], cwd=tmp_path, check=True, capture_output=True)
    return hook


def shell_call(hook, event, call_id="toolu_9", agent_type="verifier"):
    data = {"session_id": "s1", "cwd": str(hook.parents[2]), "hook_event_name": event, "tool_name": "Bash",
            "tool_input": {"command": "python3 x.py"}, "tool_use_id": call_id}
    if event == "PostToolUse":
        data["tool_response"] = {"stdout": "", "stderr": "", "interrupted": False}
    if event == "PostToolUseFailure":
        data["error"] = "Exit code 1"
    if agent_type is not None:
        data.update(agent_id="agent-a1", agent_type=agent_type)
    return subprocess.run([sys.executable, str(hook)], input=json.dumps(data), capture_output=True, text=True)


def shell(hook, event, call_id="toolu_9", agent_type="verifier"):
    r = shell_call(hook, event, call_id, agent_type)
    assert r.returncode == 0 and r.stderr == "", r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else None


def around(hook, change, event="PostToolUse", agent_type="verifier"):
    assert shell(hook, "PreToolUse", agent_type=agent_type) is None
    change()
    return shell(hook, event, agent_type=agent_type)


def test_files_a_verifier_s_command_leaves_at_the_root_are_named(tmp_path):
    hook = repo(tmp_path)
    out = around(hook, lambda: [(tmp_path / n).write_text("x", encoding="utf-8") for n in ("n.txt", "o.txt")])
    assert out["decision"] == "block"
    assert "n.txt (new)" in out["reason"] and "o.txt (new)" in out["reason"] and "name each one in your report" in out["reason"]
    assert not list((tmp_path / ".claude" / "state").glob("shell_*.json")), "the record is removed after the command"


def test_a_change_removal_and_commit_are_named(tmp_path):
    hook = repo(tmp_path)

    def change():
        (tmp_path / "README.md").write_text("# changed\n", encoding="utf-8")
        (tmp_path / ".gitignore").unlink()
    out = around(hook, change)
    assert "README.md (changed)" in out["reason"] and ".gitignore (removed)" in out["reason"]
    hook = repo(tmp_path / "b")
    out = around(hook, lambda: subprocess.run([*GIT, "commit", "-q", "--allow-empty", "-m", "x"],
                                              cwd=tmp_path / "b", check=True))
    assert "the commit checked out" in out["reason"]


def test_a_report_written_by_the_shell_passes(tmp_path):
    hook = repo(tmp_path)

    def change():
        (tmp_path / "work/demo/reports").mkdir(parents=True)
        (tmp_path / "work/demo/reports/VERIFY_x.md").write_text("# Verify\n", encoding="utf-8")
    assert around(hook, change) is None


def test_a_file_already_changed_before_the_command_counts_only_if_the_command_changes_it(tmp_path):
    hook = repo(tmp_path)
    (tmp_path / "README.md").write_text("# the coordinator's edit\n", encoding="utf-8")
    assert around(hook, lambda: None) is None
    out = around(hook, lambda: (tmp_path / "README.md").write_text("# and the checker's, longer\n",
                                                                     encoding="utf-8"))
    assert "README.md (changed)" in out["reason"]


def test_a_failed_command_gets_the_note_as_context(tmp_path):
    hook = repo(tmp_path)
    out = around(hook, lambda: (tmp_path / "n.txt").write_text("x", encoding="utf-8"), event="PostToolUseFailure")
    ctx = out["hookSpecificOutput"]
    assert ctx["hookEventName"] == "PostToolUseFailure" and "n.txt (new)" in ctx["additionalContext"]


def test_other_callers_say_nothing(tmp_path):
    hook = repo(tmp_path)
    for kind in (None, "opus-high"):
        assert around(hook, lambda: (tmp_path / "n.txt").write_text("x", encoding="utf-8"), agent_type=kind) is None
        assert not (tmp_path / ".claude" / "state").exists() or not list((tmp_path / ".claude/state").iterdir())


def test_a_missing_record_is_a_logged_skip(tmp_path):
    """After a command whose state before was not recorded (the hook before did not run, or ran past its
    time), the command goes uncompared: said and logged."""
    hook = repo(tmp_path)
    (tmp_path / "o.txt").write_text("x", encoding="utf-8")
    r = shell_call(hook, "PostToolUse", call_id="toolu_never_recorded")
    assert (r.returncode, r.stdout) == (0, "")
    assert "guard_checker_writes: skipped its check: no record of the repository's state before this command" in r.stderr
    assert [(x["hook"], x["result"], x["act"]) for x in log_rows(tmp_path)] == \
        [("guard_checker_writes", "skipped", "Bash python3 x.py")]


def test_a_fault_on_the_shell_is_told_to_the_verifier(tmp_path):
    """Before a command, the fault refuses it; after one, Claude Code shows the reason (exit 2)."""
    hook = repo(tmp_path)
    assert shell(hook, "PreToolUse") is None
    reader = tmp_path / "tools" / "changed_files.py"
    text = reader.read_text(encoding="utf-8")
    planted = text.replace('    listing = git(root, "status"', '    raise RuntimeError("planted fault")\n    listing = git(root, "status"', 1)
    assert planted != text
    reader.write_text(planted, encoding="utf-8")
    for event in ("PostToolUse", "PreToolUse"):
        r = shell_call(hook, event)
        assert r.returncode == 2 and FAULT in r.stderr and "(RuntimeError: planted fault)" in r.stderr, event
    assert not list((tmp_path / ".claude" / "state").glob("shell_*.json")), "the record is removed after the command"
    assert [x["result"] for x in log_rows(tmp_path)] == ["fault", "fault"]
    assert shell(hook, "PreToolUse", agent_type=None) is None, "the main session's command goes on"


def test_git_past_its_time_is_a_fault(tmp_path, monkeypatch):
    """git that runs past GIT_SECONDS (tools/changed_files.py; 12 in the module, 1 here) refuses the verifier's
    command, with the error said and logged."""
    hook = repo(tmp_path)
    reader = tmp_path / "tools" / "changed_files.py"
    text = reader.read_text(encoding="utf-8")
    assert text.count("GIT_SECONDS = 12\n") == 1
    reader.write_text(text.replace("GIT_SECONDS = 12\n", "GIT_SECONDS = 1\n"), encoding="utf-8")
    slow = tmp_path / "bin"
    slow.mkdir()
    (slow / "git").write_text("#!/bin/sh\nexec sleep 5\n", encoding="utf-8")
    (slow / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{slow}:{os.environ['PATH']}")
    r = shell_call(hook, "PreToolUse")
    assert r.returncode == 2 and FAULT in r.stderr and "TimeoutExpired" in r.stderr
    assert [x["result"] for x in log_rows(tmp_path)] == ["fault"]


def test_a_verifier_s_command_without_its_call_id_is_refused(tmp_path):
    hook = repo(tmp_path)
    for call_id in (None, "", "../x"):
        r = shell_call(hook, "PreToolUse", call_id=call_id)
        assert r.returncode == 2 and FAULT in r.stderr and "tool_use_id" in r.stderr, call_id
    assert shell(hook, "PreToolUse", call_id=None, agent_type=None) is None


def test_git_unable_to_read_the_repository_after_the_command_is_told(tmp_path):
    hook = repo(tmp_path)
    assert shell(hook, "PreToolUse") is None
    (tmp_path / ".git").rename(tmp_path / "git_moved")
    r = shell_call(hook, "PostToolUse")
    assert r.returncode == 2 and FAULT in r.stderr and "git could not read the repository" in r.stderr


def test_outside_a_git_repository_the_command_is_a_logged_skip(tmp_path):
    hook = project(tmp_path)
    r = shell_call(hook, "PreToolUse")
    assert (r.returncode, r.stdout) == (0, "")
    assert "guard_checker_writes: skipped its check: git cannot read a repository at the project's root" in r.stderr
    (tmp_path / "n.txt").write_text("x", encoding="utf-8")
    assert shell(hook, "PostToolUse") is None, "said once, before the command"
    assert [x["result"] for x in log_rows(tmp_path)] == ["skipped"]


def test_a_refusal_is_logged_and_a_call_it_does_not_guard_is_not(tmp_path):
    """The guard writes its refusal to the hooks' log (tools/hook_log.py); a call it lets through without
    a check leaves the log alone, since the guard reads only its type and tool."""
    hook = project(tmp_path)
    assert call(hook, "Write", write(tmp_path, "work/demo/notes.md"), agent_type="opus-high")[0] == 0
    assert not (tmp_path / ".claude/state/hook_log.jsonl").exists()
    assert call(hook, "Write", write(tmp_path, "work/demo/notes.md"))[0] == 2
    rows = [json.loads(x) for x in (tmp_path / ".claude/state/hook_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["hook"], r["result"]) for r in rows] == [("guard_checker_writes", "refused")]
