"""Tests of .claude/hooks/guard_commit_message.py: a git commit whose message holds a
"Claude-Session:" line is refused (exit 2, the reason on stderr), whichever way the message
comes; any other command and a clean message go ahead. A message it cannot read is refused: a
message file the same command writes before the commit, a file that does not exist, a message
held in a shell variable. A command it cannot split into words, a broken input and an error
inside the guard are refused, and the reason says how to repair it."""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "guard_commit_message.py"
SETTINGS = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
LINK = "Claude-Session: https://claude.ai/code/session_x"
COAUTHOR = "Co-Authored-By: Claude <noreply@example.invalid>"


def run(command, cwd=None, tool="Bash", hook=HOOK, session=None, env=None):
    data = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": command},
            "cwd": str(cwd or ROOT)}
    if session:
        data["session_id"] = session
    r = subprocess.run([sys.executable, str(hook)], input=json.dumps(data), capture_output=True, text=True, env=env)
    return r.returncode, r.stderr


def project(tmp_path):
    """A project with the guard, its readers (guard_bash.py and guard_git.py), the hooks' log, and a git
    repository: for the tests that change a hook's copy or read the log."""
    proj = tmp_path / "proj"
    (proj / ".claude" / "hooks").mkdir(parents=True)
    for name in ("guard_commit_message.py", "guard_bash.py", "guard_git.py"):
        shutil.copy(ROOT / ".claude" / "hooks" / name, proj / ".claude" / "hooks" / name)
    (proj / "tools").mkdir()
    for name in ("hook_log.py", "project_paths.py"):
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    subprocess.run(["git", "init", "-q"], cwd=proj, check=True)
    return proj


def log_rows(proj):
    log = proj / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


REFUSED = {
    "-m": f'git commit -m "Fix the index\n\n{COAUTHOR}\n{LINK}"',
    "several -m": f'git commit -m "Fix the index" -m "{COAUTHOR}" -m "{LINK}"',
    "--message=": f"git commit --message='Fix\n\n{LINK}'",
    "heredoc in -m": ("git add -A && git commit -m \"$(cat <<'EOF'\nFix the index, don't lose rows\n\n"
                      f"{COAUTHOR}\n{LINK}\nEOF\n)\""),
    "-F - with heredoc": f"git commit -F - <<EOF\nFix\n\n{LINK}\nEOF",
    "-F - with a here-string": f"git commit -F - <<< $'Fix\\n\\n{LINK}'",
    "the program's name in quotes": f"g''it commit -m 'Fix\n\n{LINK}'",
    "message file written first": f"cat > msg.txt <<'EOF'\nFix\n{LINK}\nEOF\ngit commit -F msg.txt",
    "git options and -am": f"git -C . -c user.name=x commit -am 'Fix\n\nclaude-session: x'",
    "--trailer": f'git commit -m "Fix" --trailer "{LINK}"',
    "after a quoted here-document mark": f'echo "<<EOF"\ngit commit -m "Fix\n\n{LINK}"',
}


@pytest.mark.parametrize("command", REFUSED.values(), ids=REFUSED.keys())
def test_session_line_is_refused(command):
    code, err = run(command)
    assert code == 2 and "Claude-Session:" in err and "Co-Authored-By" in err


def test_message_file_is_read(tmp_path):
    (tmp_path / "msg.txt").write_text(f"Fix\n\n{COAUTHOR}\n{LINK}\n", encoding="utf-8")
    assert run("git commit -F msg.txt", cwd=tmp_path)[0] == 2
    assert run("git commit --file=msg.txt", cwd=tmp_path)[0] == 2
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "m.txt").write_text(f"Fix\n{LINK}\n", encoding="utf-8")
    assert run("git -C sub commit -F m.txt", cwd=tmp_path)[0] == 2
    assert run("g''it commit -F msg.txt", cwd=tmp_path)[0] == 2, "VERIFY_audit_hooks.md, finding 3"
    assert run("git commit -F - < sub/m.txt", cwd=tmp_path)[0] == 2


def test_a_message_file_after_a_cd_is_read(tmp_path):
    """Report 2, finding 10 (its run L8b): the file is read in the folder the commit runs in."""
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "msg.txt").write_text(f"Fix\n{LINK}\n", encoding="utf-8")
    (tmp_path / "msg.txt").write_text("Fix\n", encoding="utf-8")
    code, err = run("cd sub && git commit -F msg.txt", cwd=tmp_path)
    assert code == 2 and "Claude-Session:" in err
    assert run("cd sub && cd .. && git commit -F msg.txt", cwd=tmp_path) == (0, "")


WRITTEN = {
    "printf >": "printf 'Fix\\n' > m.txt && git commit -F m.txt",
    "echo >>": "echo Fix >> m.txt; git commit -F m.txt",
    "tee": "echo Fix | tee m.txt && git commit -F m.txt",
    "cp": "cp other.txt m.txt && git commit -F m.txt",
    "cat heredoc, no session line": "cat > m.txt <<'EOF'\nFix\nEOF\ngit commit -F m.txt",
    "after a cd": "cd sub && printf x > ../m.txt && cd .. && git commit -F m.txt",
    "in bash -c": "bash -c 'printf x > m.txt; git commit -F m.txt'",
    "to a variable's file": 'printf x > "$F" && git commit -F m.txt',
}


@pytest.mark.parametrize("command", WRITTEN.values(), ids=WRITTEN.keys())
def test_a_message_file_the_same_command_writes_is_refused(tmp_path, command):
    """Report 2, finding 10 (its run L8c): the guard runs before the command, so it cannot read what the
    command writes; it asks for the file in a call of its own."""
    (tmp_path / "sub").mkdir()
    (tmp_path / "m.txt").write_text("Fix\n", encoding="utf-8")
    code, err = run(command, cwd=tmp_path)
    assert code == 2 and "writes the message file" in err and "in a Bash call of its own" in err, command
    assert run("git commit -F m.txt", cwd=tmp_path) == (0, ""), "written in a call of its own: read"


UNREAD = {
    "a file that does not exist": "git commit -F nowhere.txt",
    "a file named by a variable": 'git commit -F "$MSG_FILE"',
    "a message in a variable": 'git commit -m "$MSG"',
    "a message made by a command": 'git commit -m "$(git log -1 --format=%B)"',
    "standard input from a pipe": "printf 'Fix' | git commit -F -",
    "a here-string with a variable": 'git commit -F - <<< "$MSG"',
    "a trailer in a variable": 'git commit -m Fix --trailer "$T"',
    "a file in a folder it cannot read": 'cd "$D" && git commit -F msg.txt',
}


@pytest.mark.parametrize("command", UNREAD.values(), ids=UNREAD.keys())
def test_a_message_it_cannot_read_is_refused(tmp_path, command):
    """A message file it cannot open was read as empty (report 2, the silent path at 159-168)."""
    code, err = run(command, cwd=tmp_path)
    assert code == 2 and "cannot read the message" in err and "Claude-Session:" in err, command


ALLOWED = {
    "clean -m": f'git commit -m "Fix the index\n\n{COAUTHOR}"',
    "clean heredoc": f"git commit -m \"$(cat <<'EOF'\nFix\n\n{COAUTHOR}\nEOF\n)\"",
    "session word mid-line": 'git commit -m "Drop the Claude-Session: line from the template"',
    "not a commit": f"grep -rn '{LINK}' .",
    "git log": "git log --grep 'Claude-Session:'",
    "-F - with a clean here-string": "git commit -F - <<< 'Fix the index'",
    "a comment with an apostrophe": "git commit -m 'Fix the index' # don't push yet",
}


@pytest.mark.parametrize("command", ALLOWED.values(), ids=ALLOWED.keys())
def test_other_commands_go_ahead(command):
    assert run(command) == (0, "")


def test_other_tools_go_ahead():
    assert run(f'git commit -m "{LINK}"', tool="Write") == (0, "")


FAULT = "Refused by the commit message guard, .claude/hooks/guard_commit_message.py"


def test_a_command_it_cannot_split_is_refused():
    """A shell runs the lines before a broken one. Every Bash command is read: no look at its raw text lets one
    go unread."""
    for command in (f'git commit -m "{LINK}', "echo 'unclosed"):
        code, err = run(command)
        assert code == 2 and "cannot split this command into words" in err, command


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"tool_input": {}}', '{"tool_name": "Bash", "tool_input": [1]}',
                                 '{"tool_name": "Bash", "tool_input": {"command": 3}}'])
def test_a_broken_input_is_refused(raw):
    r = subprocess.run([sys.executable, str(HOOK)], input=raw, capture_output=True, text=True)
    assert r.returncode == 2 and FAULT in r.stderr and "its input is broken" in r.stderr
    assert "Edit or Write" in r.stderr


def test_an_error_inside_its_checks_refuses_the_call(tmp_path):
    proj = project(tmp_path)
    hook = proj / ".claude/hooks/guard_commit_message.py"
    text = hook.read_text(encoding="utf-8")
    old = "def check_commit(gc, call, earlier, bodies):\n"
    assert text.count(old) == 1
    hook.write_text(text.replace(old, old + "    raise RuntimeError('planted fault')\n"), encoding="utf-8")
    code, err = run('git commit -m "Fix"', cwd=proj, hook=hook, session="s1")
    assert code == 2 and FAULT in err and "(RuntimeError: planted fault)" in err and "Edit or Write" in err
    assert [(r["hook"], r["result"]) for r in log_rows(proj)] == [("guard_commit_message", "fault")]
    assert run("ls -la", cwd=proj, hook=hook) == (0, ""), "a call with no commit does not reach the check"


def test_a_refusal_and_its_retry_are_logged_with_the_commit_s_repository(tmp_path):
    """Report 2, finding 4: the act is the refused git commit and its repository, not the first words."""
    proj = project(tmp_path)
    hook = proj / ".claude/hooks/guard_commit_message.py"
    (proj / "sub").mkdir()
    (proj / "sub" / "msg.txt").write_text(f"Fix\n{LINK}\n", encoding="utf-8")
    assert run("cd sub && git commit -F msg.txt", cwd=proj, hook=hook, session="s1")[0] == 2
    (proj / "sub" / "msg.txt").write_text("Fix\n", encoding="utf-8")
    assert run(f"git -C {proj}/sub commit -F msg.txt", cwd=tmp_path, hook=hook, session="s1") == (0, "")
    top = os.path.realpath(proj)
    assert [(r["act"], r.get("repo"), r["result"]) for r in log_rows(proj)] == [
        ("Bash git commit", top, "refused"), ("Bash git commit", top, "passed")]


def test_git_without_an_answer_refuses_the_commit_and_logs_a_fault(tmp_path):
    """Report 2, finding 3: the reader's wait is made 1 second, and the stand-in git takes 3."""
    proj = project(tmp_path)
    reader = proj / ".claude/hooks/guard_bash.py"
    reader.write_text(reader.read_text(encoding="utf-8").replace("GIT_SECONDS = 10", "GIT_SECONDS = 1"),
                      encoding="utf-8")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "git").write_text(f"#!/bin/sh\nsleep 3\nexec {shutil.which('git')} \"$@\"\n", encoding="utf-8")
    (bin_ / "git").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}"}
    code, err = run('git commit -m "Fix"', cwd=proj, hook=proj / ".claude/hooks/guard_commit_message.py",
                    session="s1", env=env)
    assert code == 2 and "git gave it no answer it can use" in err and "within 1 seconds" in err
    assert [(r["result"], r["check"].split(":")[0]) for r in log_rows(proj)] == [("fault", "GitUnavailable")]


def test_registered_on_bash():
    entries = SETTINGS["hooks"]["PreToolUse"]
    assert any(e.get("matcher") == "Bash" and any("guard_commit_message.py" in h["command"] for h in e["hooks"])
               for e in entries)
