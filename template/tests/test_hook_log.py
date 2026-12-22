"""Tests of tools/hook_log.py: the log of the hooks' refusals, passes, faults and skips, its counts at the
close with the passing retries to review, and the quiet repeat of a note."""
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CARD_TESTS = ROOT / "tests" / "test_check_card.py"


def tool(tmp_path):
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "hook_log.py", tmp_path / "tools" / "hook_log.py")
    sys.path.insert(0, str(tmp_path / "tools"))
    try:
        import hook_log
    finally:
        sys.path.pop(0)
    return hook_log


def counts(tmp_path, *args):
    r = subprocess.run([sys.executable, str(tmp_path / "tools" / "hook_log.py"), *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def bash(command, session="s1"):
    return {"session_id": session, "tool_name": "Bash", "tool_input": {"command": command}}


def test_refusals_are_counted_per_hook_and_check_with_the_retries_to_review(tmp_path):
    log = tool(tmp_path)
    log.record("guard_git", bash("git add -A"), "Refused: git add -A stages files by a sweep. Stage them by name.",
               tmp_path)
    log.record("guard_git", bash("git add ."), "Refused: git add -A stages files by a sweep. Stage them by name.",
               tmp_path)
    log.record("guard_git", bash("git add work/a.md"), None, tmp_path)
    log.record("guard_git", bash("git add work/b.md"), None, tmp_path)
    log.record("guard_files", {"session_id": "s2", "tool_name": "Write", "tool_input": {"file_path": "/p/x"}},
               "Refused: x.", tmp_path)
    code, out = counts(tmp_path, "counts")
    assert code == 0
    assert out.splitlines()[:5] == ["Refusals: 3.", "- guard_files: 1", "  - 1 x x.", "- guard_git: 2",
                                    "  - 2 x git add -A stages files by a sweep."]
    assert "Passing retries to review" in out and "guard_git: Bash git add" in out
    assert out.count("Bash git add") == 1, "a pass is listed once, after the refusal"
    code, out = counts(tmp_path, "counts", "--session", "s2")
    assert "Refusals: 1." in out and "Passing retries to review: none." in out


def test_an_empty_log_and_a_wrong_use(tmp_path):
    tool(tmp_path)
    assert counts(tmp_path, "counts") == (0, "Refusals: none in the log.\n")
    assert counts(tmp_path)[0] == 2 and counts(tmp_path, "list")[0] == 2


def test_the_act_keeps_its_key_when_the_retry_is_reworded(tmp_path):
    log = tool(tmp_path)
    assert log.act_key(bash("git commit -m 'x' && git push")) == log.act_key(bash("git commit --amend -m y"))
    assert log.act_key({"tool_name": "Agent", "tool_input": {"subagent_type": "verifier", "prompt": "a"}}) == \
        "Agent verifier"
    assert log.act_key({"hook_event_name": "Stop"}) == "reply"


def test_a_note_is_quiet_when_it_repeats_the_last(tmp_path):
    log = tool(tmp_path)
    assert log.note("s1", "File the report.", tmp_path) == "File the report."
    assert log.note("s1", "File the report.", tmp_path) == ""
    assert log.note("s1", "Another note.", tmp_path) == "Another note."
    assert log.note("s1", "File the report.", tmp_path) == "File the report."


def test_an_input_without_a_session_is_not_logged(tmp_path):
    """A test that runs a hook in place leaves the project's own log alone."""
    log = tool(tmp_path)
    log.record("guard_bash", {"tool_name": "Bash", "tool_input": {"command": "git push"}}, "Refused: no.", tmp_path)
    assert not (tmp_path / ".claude" / "state").exists()


def test_a_failed_write_of_the_log_never_raises_and_is_said(tmp_path, capsys):
    """A failed write never changes a hook's answer, and it is never swallowed: the error output says it."""
    log = tool(tmp_path)
    (tmp_path / ".claude").write_text("a file where the folder should be", encoding="utf-8")
    assert log.record("guard_git", bash("git add -A"), "Refused.", tmp_path) is not None
    assert capsys.readouterr().err.startswith("The hooks' log could not be written (")
    assert log.fault("guard_git", bash("git add -A"), ValueError("x"), tmp_path, 2) == 2
    assert log.skipped("guard_git", bash("git add -A"), "no repository", tmp_path) is not None
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 2 and all("The hooks' log could not be written (" in line for line in err), err
    assert json.dumps(log.counts(tmp_path)) and log.note("s1", "x", tmp_path) == "x"


def log_rows(tmp_path):
    return [json.loads(x) for x in (tmp_path / ".claude" / "state" / "hook_log.jsonl").read_text().splitlines()]


def test_a_fault_and_a_skip_are_written_read_back_and_counted(tmp_path, capsys):
    log = tool(tmp_path)
    data = {**bash("git push"), "hook_event_name": "PreToolUse"}
    assert log.fault("guard_git", data, KeyError("tool_input"), tmp_path, 1) == 2, "PreToolUse refuses"
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "guard_git: the hook itself failed (KeyError: 'tool_input')" in err
    assert log.skipped("after_agent", {"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "Agent",
                                       "tool_input": {"subagent_type": "builder"}}, "no job record.", tmp_path) is None
    err = capsys.readouterr().err
    assert err == "after_agent: skipped its check: no job record.\n"
    rows = log_rows(tmp_path)
    assert [(r["hook"], r["check"], r["act"], r["result"]) for r in rows] == [
        ("guard_git", "KeyError: 'tool_input'", "Bash git push", "fault"),
        ("after_agent", "no job record", "Agent builder", "skipped")]
    assert all(r["session"] == "s1" and r["time"] for r in rows)
    code, out = counts(tmp_path, "counts")
    assert code == 0 and out.splitlines() == [
        "Refusals: none in the log.", "Faults (a hook's own error): 1.", "- guard_git: 1",
        "  - 1 x KeyError: 'tool_input'", "Skips (an act let go without the hook's check): 1.", "- after_agent: 1",
        "  - 1 x no job record"]


def test_the_code_of_a_fault_follows_the_event(tmp_path, capsys):
    log = tool(tmp_path)
    for event, code in (("PreToolUse", 2), ("PostToolUse", 2), ("PostToolUseFailure", 2), ("UserPromptSubmit", 1),
                        ("UserPromptExpansion", 1), ("Stop", 1), ("SubagentStop", 1), ("SessionStart", 1)):
        assert log.fault("h", {"session_id": "s1", "hook_event_name": event}, ValueError(), tmp_path, 9) == code, event
    assert log.fault("h", {"session_id": "s1"}, ValueError(), tmp_path, 1) == 1, "no event: the hook's default"
    raw = b'{"session_id": "s9", "hook_event_name": "Stop", "x": "\xff'
    assert log.fault("stop_guard", raw, UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"), tmp_path, 2) == 1
    assert log_rows(tmp_path)[-1]["session"] == "s9", "the raw input still gives its session id"
    assert log.fault("h", {"hook_event_name": "Stop"}, ValueError("x"), tmp_path, 1) == 1
    assert "Not logged: its input gives no session id." in capsys.readouterr().err
    assert len(log_rows(tmp_path)) == 10


def test_the_return_hook_lets_a_hand_back_go_on_its_own_fault(tmp_path, capsys):
    """The owner's ruling "Let it through" (FAULT_EXCEPTIONS): the return hook's own fault before a hand-back exits
    1, not PreToolUse's 2, and is still a "fault" line; any other hook before a tool exits 2."""
    log = tool(tmp_path)
    before = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "SubagentHandback"}
    code = log.fault("agent_return", before, ValueError("x"), tmp_path, 1)
    assert code == 1, "the return hook before a hand-back: the hand-back goes on"
    code = log.fault("agent_return", dict(before, hook_event_name="SubagentStop"), ValueError("x"), tmp_path, 1)
    assert code == 1
    code = log.fault("guard_launch", before, ValueError("x"), tmp_path, 1)
    assert code == 2, "any other hook before a tool"
    assert [(r["hook"], r["result"]) for r in log_rows(tmp_path)] == \
        [("agent_return", "fault"), ("agent_return", "fault"), ("guard_launch", "fault")]
    assert capsys.readouterr().err.count("the hook itself failed (ValueError: x)") == 3


def test_the_act_a_guard_gives_is_the_key_with_its_repository(tmp_path):
    """A refusal and its passing retry pair up on the act the guard refused, in its repository, not on
    the command's first words (report 2, finding 4)."""
    log = tool(tmp_path)
    log.record("guard_git", bash("cd /r && git commit -m x"), "Refused: an agent's commit.", tmp_path,
               act="Bash git commit", repo="/r")
    log.record("guard_git", bash("cd /r && git status"), None, tmp_path, act="Bash git status", repo="/r")
    log.record("guard_git", bash("git -C /other commit -m x"), None, tmp_path, act="Bash git commit", repo="/other")
    assert [r["result"] for r in log_rows(tmp_path)] == ["refused"], "another act or repository is no retry"
    log.record("guard_git", bash("git -C /r commit -m y"), None, tmp_path, act="Bash git commit", repo="/r")
    rows = log_rows(tmp_path)
    assert [(r["act"], r.get("repo"), r["result"]) for r in rows] == [("Bash git commit", "/r", "refused"),
                                                                      ("Bash git commit", "/r", "passed")]
    out = counts(tmp_path, "counts")[1]
    assert "guard_git: Bash git commit in /r" in out and "Faults (a hook's own error): none." in out


def test_every_hook_that_refuses_writes_to_the_log():
    """A hook that refuses a call (exit 2) or sends a reply or an agent back ("block") writes
    each refusal to the log, so the close counts every guard (the skill close, section 3)."""
    import re
    missing = []
    for path in sorted((ROOT / ".claude" / "hooks").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if re.search(r'exit\(2\)|return 2\b|"block"', text) and "hook_log" not in text:
            missing.append(path.name)
    assert not missing, f"hooks that refuse without writing to the log: {missing}"


def test_a_refusal_of_the_commit_message_guard_is_logged_and_its_retry_passes(tmp_path):
    (tmp_path / ".claude" / "hooks").mkdir(parents=True)
    for name in ("guard_commit_message.py", "guard_bash.py", "guard_git.py"):   # the guard and its readers
        shutil.copy(ROOT / ".claude" / "hooks" / name, tmp_path / ".claude" / "hooks")
    tool(tmp_path)

    def run(command):
        data = {"session_id": "s1", "tool_name": "Bash", "cwd": str(tmp_path), "tool_input": {"command": command}}
        return subprocess.run([sys.executable, str(tmp_path / ".claude" / "hooks" / "guard_commit_message.py")],
                              input=json.dumps(data), capture_output=True, text=True).returncode

    assert run('git commit -m "Fix" -m "Claude-Session: https://example.org/s"') == 2
    assert run('git commit -m "Fix"') == 0
    rows = [json.loads(x) for x in (tmp_path / ".claude" / "state" / "hook_log.jsonl").read_text().splitlines()]
    assert [(r["hook"], r["result"]) for r in rows] == [("guard_commit_message", "refused"),
                                                        ("guard_commit_message", "passed")]


@pytest.mark.skipif(not CARD_TESTS.is_file(), reason="the project has no saved cards (question_check light)")
def test_a_refusal_of_the_card_hook_is_logged_and_the_card_after_it_passes(tmp_path):
    """The card hook writes its refusal to the log, and the pass of a card after it. The project and
    the card come from the card check's own tests, tests/test_check_card.py."""
    spec = importlib.util.spec_from_file_location("card_tests_for_the_log", CARD_TESTS)
    cards = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cards)
    hook = cards.project(tmp_path)
    shutil.copy(ROOT / "tools" / "hook_log.py", tmp_path / "tools" / "hook_log.py")
    cards.write(tmp_path / "work/release/cards/CARD_release_day.json", cards.GOOD)
    other = cards.variant(question=cards.GOOD["questions"][0]["question"] + " Changed after the check.")
    assert cards.hook(hook, {**cards.ask(other), "session_id": "s1"})[0] == 2
    assert cards.hook(hook, {**cards.ask(cards.GOOD), "session_id": "s1"}) == (0, "")
    rows = [json.loads(x) for x in (tmp_path / ".claude/state/hook_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["hook"], r["act"], r["result"]) for r in rows] == [("check_card_hook", "card", "refused"),
                                                                   ("check_card_hook", "card", "passed")]
