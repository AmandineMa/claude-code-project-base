"""Tests of tools/check_hooks.py: it finds the marker the start hook writes for this session,
and without it lists the checks to run by hand, each only where its script exists. Its line on
Claude Code's version reads a stand-in `claude` on the PATH, CLAUDE_PID removed unless a test
sets it, so that the tests do not hang on the Claude Code that runs them."""
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SID = "abcd-1234"


def project(tmp_path, hooks=()):
    (tmp_path / "tools").mkdir(parents=True)
    shutil.copy(ROOT / "tools" / "check_hooks.py", tmp_path / "tools" / "check_hooks.py")
    shutil.copy(ROOT / "tools" / "project_paths.py", tmp_path / "tools" / "project_paths.py")
    (tmp_path / ".claude" / "hooks").mkdir(parents=True)
    for name in hooks:
        shutil.copy(ROOT / ".claude" / "hooks" / name, tmp_path / ".claude" / "hooks" / name)
    return tmp_path


def run(proj, *args, sid=SID, version="2.1.300 (Claude Code)", pid=None):
    """Run the script; `version` is what the stand-in `claude --version` prints (None: no claude on the PATH)."""
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_PID")}
    if sid is not None:
        env["CLAUDE_CODE_SESSION_ID"] = sid
    if pid is not None:
        env["CLAUDE_PID"] = str(pid)
    bin_dir = proj.parent / "bin"
    shutil.rmtree(bin_dir, ignore_errors=True)
    bin_dir.mkdir()
    if version is not None:
        (bin_dir / "claude").write_text(f"#!/bin/sh\necho '{version}'\n", encoding="utf-8")
        (bin_dir / "claude").chmod(0o755)
    env["PATH"] = str(bin_dir)
    r = subprocess.run([sys.executable, str(proj / "tools" / "check_hooks.py"), *args], capture_output=True,
                       text=True, env=env, cwd=elsewhere(proj))
    return r.returncode, r.stdout + r.stderr


def elsewhere(proj):
    """Run from another folder: the script finds the project by its own place."""
    other = proj.parent / "elsewhere"
    other.mkdir(exist_ok=True)
    return other


def test_marker_from_the_start_hook_means_on(tmp_path):
    proj = project(tmp_path / "p", ["session_start.py"])
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/session_start.py")], text=True, capture_output=True,
                       input=json.dumps({"hook_event_name": "SessionStart", "source": "startup", "session_id": SID}))
    assert r.stdout.startswith("Hooks: on.")
    code, out = run(proj)
    assert code == 0 and out.startswith("Hooks: on")


def test_no_marker_means_off_with_the_checks_by_hand(tmp_path):
    proj = project(tmp_path / "p", ["session_start.py", "stop_guard.py", "context_watch.py"])
    code, out = run(proj)
    assert code == 1 and "Hooks: OFF" in out and "Tell the owner" in out
    assert "tools/measure_context.py" in out and "tools/detect_codes.py" in out
    assert "check_card.py" not in out, "a check whose hook this project does not have is not listed"


def test_another_sessions_marker_does_not_count(tmp_path):
    proj = project(tmp_path / "p")
    (proj / ".claude" / "state").mkdir()
    (proj / ".claude" / "state" / "hooks_on_other-session").touch()
    assert run(proj)[0] == 1
    assert run(proj, "--session", "other-session")[0] == 0


def test_no_session_id_exits_2(tmp_path):
    proj = project(tmp_path / "p")
    code, out = run(proj, sid=None)
    assert code == 2 and "no session id" in out
    assert run(proj, sid="../x")[0] == 2


def test_every_hook_in_the_settings_has_its_step_by_hand():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    files = {h["command"].split("/.claude/hooks/")[1].rstrip('"') for g in hooks.values() for e in g for h in e["hooks"]}
    source = (ROOT / "tools" / "check_hooks.py").read_text(encoding="utf-8")
    for name in files:
        assert f".claude/hooks/{name}" in source, name



def test_the_context_line_asks_for_a_measure_before_a_claim_or_a_switch(tmp_path):
    proj = project(tmp_path / "p", ["context_watch.py"])
    out = run(proj)[1]
    line = next(x for x in out.splitlines() if "context_watch.py" in x)
    assert "before any claim about the context and before proposing a switch to a fresh session" in line
    assert "milestone" not in line and "section 5, item 5" in line


def test_the_new_hooks_steps_are_listed_where_the_hooks_exist(tmp_path):
    proj = project(tmp_path / "p", ["session_start.py", "guard_launch.py", "guard_files.py", "check_relaunch_hook.py"])
    out = run(proj)[1]
    assert "python3 tools/check_agent_types.py when the session starts" in out
    assert "the leave to push, in a cloud session" in out and "section 9, item 1" in out
    assert "no model parameter" in out and '"Scratch folder: <full path>"' in out
    assert ".copier-answers.yml" in out and "tools/backlog.py" not in out, "light tracking: no to-do table here"
    (proj / "tools" / "backlog.py").write_text("# the to-do table's script\n", encoding="utf-8")
    assert "a to-do row changes by python3 tools/backlog.py" in run(proj)[1]


def test_the_step_on_a_fresh_session_s_effort_is_listed_where_its_hook_exists(tmp_path):
    step = "- the model and effort of a fresh session (.claude/hooks/guard_session_effort.py): in each call of the tool "
    assert step in run(project(tmp_path / "p", ["guard_session_effort.py"]))[1]
    assert step not in run(project(tmp_path / "q"))[1]


def version_line(out):
    return next(x for x in out.splitlines() if x.startswith("Claude Code's version:"))


def test_the_version_line_tells_the_owner_of_a_claude_code_older_than_the_guards_need(tmp_path):
    """The guards' "onFailure" needs v2.1.295 or later (Claude Code's hooks page). The line follows the marker's
    line, on and off, and the exit code stays the marker's."""
    proj = project(tmp_path / "p")
    code, out = run(proj, version="2.1.294 (Claude Code)")
    line = version_line(out)
    assert code == 1 and out.splitlines()[1] == line
    assert line.startswith(f"Claude Code's version: 2.1.294 (from {tmp_path / 'bin' / 'claude'}), older than 2.1.295.")
    assert "Tell the owner, and ask them to update Claude Code." in line
    (proj / ".claude" / "state").mkdir()
    (proj / ".claude" / "state" / f"hooks_on_{SID}").touch()
    code, out = run(proj, version="2.1.295 (Claude Code)")
    assert code == 0 and out.splitlines()[1] == \
        f"Claude Code's version: 2.1.295 (from {tmp_path / 'bin' / 'claude'}), 2.1.295 or later, as the guards' " \
        "\"onFailure\" needs."
    assert "older than" in version_line(run(proj, version="1.9.999 (Claude Code)")[1])
    assert "older than" not in version_line(run(proj, version="3.0.0 (Claude Code)")[1])


def test_a_version_it_cannot_read_is_said(tmp_path):
    proj = project(tmp_path / "p")
    code, out = run(proj, version=None)
    assert code == 1 and version_line(out) == (
        "Claude Code's version: cannot be read (CLAUDE_PID names no running program here, and no command claude is "
        "on the PATH). Check by hand that it is 2.1.295 or later (claude --version): the guards' \"onFailure\" needs "
        "it.")
    assert f"cannot be read (no program gave it: {tmp_path / 'bin' / 'claude'})" in version_line(
        run(proj, version="claude, an unknown build")[1])


def test_the_running_claude_code_is_read_first(tmp_path):
    """CLAUDE_PID's program comes first; one whose output names no Claude Code version is passed over. Here it is
    the test's own Python, which prints its own version."""
    proj = project(tmp_path / "p")
    line = version_line(run(proj, pid=os.getpid())[1])
    assert line.startswith(f"Claude Code's version: 2.1.300 (from {tmp_path / 'bin' / 'claude'})")
    line = version_line(run(proj, pid=os.getpid(), version=None)[1])
    assert f"cannot be read (no program gave it: /proc/{os.getpid()}/exe)" in line
