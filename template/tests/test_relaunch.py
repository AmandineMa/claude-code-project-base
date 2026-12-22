"""Tests of the relaunch rule: .claude/hooks/check_relaunch_hook.py, tools/check_relaunch.py
and the module they share, tools/relaunch.py; and of the hook's check that every launch
message names a commit, the line "Scratch folder: <full path>", the agent type and the line
"Files you write: <paths>". Each place where the hook lets a launch go without one of its
checks is read back from the hooks' log (tools/hook_log.py, skipped()).

Each test builds a fake session in Claude Code's layout: the session's transcript
<id>.jsonl, and beside it <id>/subagents/agent-<id>.jsonl, one per earlier agent, whose
first row of type "user" is its launch message.
"""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
BRIEF = "work/demo/briefs/BRIEF_build_parser.md"
OTHER = "work/demo/briefs/BRIEF_check_parser.md"
COMMIT = "a1b2c3d"   # the fake project is no git repository: a word of hexadecimal digits is enough
FILES = "Files you write: work/demo/reports/BUILD_parser.md"


def launch_row(text, stamp):
    return {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": text}}


def tool_call(call_id, name, stop="tool_use"):
    return {"type": "assistant", "message": {"stop_reason": stop, "content": [
        {"type": "tool_use", "id": call_id, "name": name, "input": {"message": "report"}}]}}


def tool_result(call_id, is_error=False):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": call_id, "content": "ok", "is_error": is_error}]}}


def final_text():
    return {"type": "assistant", "message": {"stop_reason": "end_turn", "content": [
        {"type": "text", "text": "Report: all done."}]}}


# The rows of an agent in auto mode and of its background tasks, in the forms this session's own transcripts hold:
# a row of the harness that names the hand-back tool; the harness's result of a Bash call run in the background;
# the notice of the task's end, as a "user" row when the agent is idle, as an "attachment" row while it works.
HARNESS = {"type": "user", "isMeta": True, "message": {"role": "user", "content": (
    "<system-reminder> Your final report is delivered through SubagentHandback: when your work is complete, "
    "call SubagentHandback({message: <your full report>}). </system-reminder>")}}


def started(task):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"bg-{task}", "content": (
        f"Command running in background with ID: {task}. Output is being written to: /tmp/tasks/{task}.output. "
        "You will be notified when it completes."), "is_error": False}]}}


def notice(task, status="completed", idle=True):
    text = (f"<task-notification>\n<task-id>{task}</task-id>\n<tool-use-id>bg-{task}</tool-use-id>\n"
            f"<status>{status}</status>\n<summary>Background command \"suite\" {status}</summary>\n</task-notification>")
    if idle:
        return {"type": "user", "message": {"role": "user", "content": text}}
    return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text}}


def relaunch_module():
    spec = importlib.util.spec_from_file_location("relaunch_under_test", ROOT / "tools" / "relaunch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Session:
    """A fake project (with the hook and the tools copied in) and a fake session."""

    def __init__(self, tmp_path):
        self.proj = tmp_path / "proj"
        for rel in (".claude/hooks/check_relaunch_hook.py", "tools/relaunch.py", "tools/transcript.py",
                    "tools/check_relaunch.py", "tools/project_paths.py", "tools/check_agent_types.py",
                    "tools/hook_log.py"):
            (self.proj / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, self.proj / rel)
        folder = tmp_path / "projects" / "-proj"
        folder.mkdir(parents=True)
        self.transcript = folder / "sess.jsonl"
        self.transcript.write_text(json.dumps({"type": "user", "message": {"content": "hello"}}) + "\n",
                                   encoding="utf-8")
        self.subagents = folder / "sess" / "subagents"
        self.scratch = tmp_path / "scratch"

    def agent(self, name, brief, rows, stamp="2026-01-01T10:00:00.000Z", prose=""):
        """An earlier agent of `brief`, launched with a scratch folder of its own; returns its two paths."""
        notes = self.scratch / name
        notes.mkdir(parents=True)
        text = f"Carry out the brief {brief}. {prose}\nScratch folder: {notes}/\nKeep your notes there from the start."
        self.subagents.mkdir(parents=True, exist_ok=True)
        path = self.subagents / f"agent-{name}.jsonl"
        lines = [json.dumps(launch_row(text, stamp))] + [json.dumps(r) for r in rows]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(path), str(notes)

    def parts(self, kind="opus-high"):
        """The four things every launch message names, for a new agent."""
        return f"\nCommit: {COMMIT}. Agent type: {kind}.\nScratch folder: {self.scratch}/new/\n{FILES}\n"

    def hook(self, prompt, transcript=None, raw=None, parts=True, kind="opus-high"):
        ti = {"prompt": prompt + (self.parts(kind) if parts else ""), "description": "x"}
        if kind is not None:
            ti["subagent_type"] = kind
        payload = raw if raw is not None else json.dumps({
            "hook_event_name": "PreToolUse", "tool_name": "Agent",
            "transcript_path": str(transcript or self.transcript), "tool_input": ti})
        r = subprocess.run([sys.executable, str(self.proj / ".claude/hooks/check_relaunch_hook.py")],
                           input=payload, capture_output=True, text=True)
        return r.returncode, r.stderr

    def page(self, prompt, mode="default", transcript=None, kind="opus-high"):
        """The hook on the page's PreToolUse input of the Agent tool (tests/hook_input.py): (code, stderr)."""
        data = hook_input.pre_tool_use("Agent", {"prompt": prompt, "description": "x", "subagent_type": kind},
                                       transcript=transcript or self.transcript, cwd=self.proj, mode=mode)
        return self.hook("", raw=json.dumps(data))

    def log(self):
        path = self.proj / ".claude/state/hook_log.jsonl"
        rows = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        return [json.loads(x) for x in rows]

    def script(self, *args, message=None):
        r = subprocess.run([sys.executable, str(self.proj / "tools/check_relaunch.py"),
                            "--transcript", str(self.transcript), *args],
                           input=message, capture_output=True, text=True, cwd=self.proj)
        return r.returncode, r.stdout + r.stderr


def stopped(s, name="a1"):
    """An agent of BRIEF that a restart stopped in the middle of a tool call."""
    return s.agent(name, BRIEF, [tool_call("c1", "Bash"), tool_result("c1"), tool_call("c2", "Edit")])


def test_relaunch_naming_both_paths_passes(tmp_path):
    s = Session(tmp_path)
    transcript, notes = stopped(s)
    prompt = (f"Carry out the brief {BRIEF}. A restart stopped the agent before you: read its transcript "
              f"{transcript} and its notes in {notes}/ first.")
    assert s.hook(prompt) == (0, "")
    code, out = s.script(BRIEF, "--message", "-", message=prompt)
    assert code == 0 and "VERDICT: PASS" in out


def test_relaunch_naming_neither_path_is_refused(tmp_path):
    s = Session(tmp_path)
    transcript, notes = stopped(s)
    code, err = s.hook(f"Carry out the brief {BRIEF}.")
    assert code == 2
    assert transcript in err and notes in err and "its transcript or its notes folder" in err
    code, out = s.script(BRIEF)
    assert code == 1 and "VERDICT: FAIL" in out and transcript in out and notes in out


def test_relaunch_naming_only_the_transcript_is_refused(tmp_path):
    s = Session(tmp_path)
    transcript, notes = stopped(s)
    code, err = s.hook(f"Carry out the brief {BRIEF}. Read {transcript} first.")
    assert code == 2 and "does not name its notes folder" in err


def test_agent_that_handed_back_its_report_passes(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", BRIEF, [tool_call("c1", "Bash"), tool_result("c1"), tool_call("h1", "SubagentHandback"),
                          tool_result("h1")])
    assert s.hook(f"Carry out the brief {BRIEF} again.") == (0, "")
    code, out = s.script(BRIEF)
    assert code == 0 and "returned its report" in out


def test_agent_that_ended_with_its_report_as_text_passes(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", BRIEF, [tool_call("c1", "Bash"), tool_result("c1"), final_text()])
    assert s.hook(f"Carry out the brief {BRIEF} again.") == (0, "")


def test_in_auto_mode_only_a_hand_back_finishes_the_agent():
    """Report 3, finding 5: an agent with the hand-back tool that ends a turn with text has paused."""
    rl = relaunch_module()
    base = [launch_row("Carry out the brief x.", "t"), HARNESS, tool_call("c1", "Bash"), tool_result("c1")]
    assert rl.state(base + [tool_call("h1", "SubagentHandback"), tool_result("h1")]) == "finished"
    assert rl.state(base + [final_text()]) == "paused"
    assert rl.state(base + [tool_call("h1", "SubagentHandback"), tool_result("h1", is_error=True)]) == "running"
    assert rl.state(base + [tool_call("c2", "Edit")]) == "running"
    plain = [launch_row("Carry out the brief x.", "t"), final_text()]
    assert rl.state(plain, auto=True) == "paused", "a hook's input says the session is in auto mode"
    assert rl.has_returned(base + [tool_call("h1", "SubagentHandback"), tool_result("h1")])


def test_a_closing_text_after_the_hand_back_is_finished_and_a_resume_is_not():
    """The hooks page names a closing text after the hand-back (SubagentStop, "last_assistant_message")."""
    rl = relaunch_module()
    handed = [launch_row("Carry out the brief x.", "t"), HARNESS, tool_call("h1", "SubagentHandback"), tool_result("h1")]
    assert rl.state(handed + [final_text()]) == "finished"
    resumed = handed + [{"type": "user", "message": {"role": "user", "content": "Correct finding 2."}}, final_text()]
    assert rl.state(resumed) == "paused", "a resumed round that ends with text, without its hand-back"


def test_outside_auto_mode_a_text_end_finishes_unless_a_background_task_is_open():
    rl = relaunch_module()
    base = [launch_row("Carry out the brief x.", "t"), tool_call("b1", "Bash"), started("t1")]
    assert rl.state(base + [final_text()]) == "paused", "it waits on its suite"
    assert rl.background_open(base) == ["t1"]
    assert rl.state(base + [notice("t1", idle=False), final_text()]) == "finished", "the notice came while it worked"
    assert rl.state(base + [final_text(), notice("t1"), final_text()]) == "finished", "woken by the notice, then done"
    assert rl.state(base + [final_text(), notice("t1")]) == "running", "woken by the notice"
    assert rl.state(base + [notice("t1", status="running", idle=False), final_text()]) == "paused"
    quoted = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "c9",
                                                         "content": notice("t1")["message"]["content"]}]}}
    assert rl.state(base + [tool_call("c9", "Bash"), quoted, final_text()]) == "paused", \
        "a tool's output that quotes a notice ends no task"
    assert rl.state([launch_row("Carry out the brief x.", "t"), final_text()]) == "finished"
    assert rl.state([launch_row("Carry out the brief x.", "t"), final_text()], auto=False) == "finished"


def test_a_paused_agent_is_owed_not_returned(tmp_path):
    s = Session(tmp_path)
    transcript, notes = s.agent("a1", BRIEF, [HARNESS, tool_call("b1", "Bash"), started("t1"), final_text()])
    code, err = s.hook(f"Carry out the brief {BRIEF} again.")
    assert code == 2 and "returned no report" in err and "(paused;" in err and transcript in err
    code, out = s.script(BRIEF)
    assert code == 1 and "returned no report" in out


def test_failed_handback_counts_as_no_report(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", BRIEF, [tool_call("h1", "SubagentHandback"), tool_result("h1", is_error=True)])
    assert s.hook(f"Carry out the brief {BRIEF}.")[0] == 2


def test_agent_resumed_after_its_report_owes_the_new_round(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", BRIEF, [tool_call("h1", "SubagentHandback"), tool_result("h1"),
                          {"type": "user", "message": {"content": "Correct finding 2."}}, tool_call("c3", "Edit")])
    assert s.hook(f"Carry out the brief {BRIEF}.")[0] == 2


def test_stopped_agent_superseded_by_a_later_report_is_not_owed(tmp_path):
    s = Session(tmp_path)
    stopped(s, "a1")
    s.agent("a2", BRIEF, [tool_call("h1", "SubagentHandback"), tool_result("h1")], stamp="2026-01-01T11:00:00.000Z")
    assert s.hook(f"Carry out the brief {BRIEF}.") == (0, "")


def test_stopped_agent_of_another_brief_does_not_bind(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", OTHER, [tool_call("c1", "Bash")])
    assert s.hook(f"Carry out the brief {BRIEF}.") == (0, "")


def test_absolute_and_relative_brief_paths_match(tmp_path):
    s = Session(tmp_path)
    stopped(s)
    assert s.hook(f"Carry out the brief {s.proj / BRIEF}.")[0] == 2


def test_notes_folder_is_the_labelled_line_not_prose(tmp_path):
    s = Session(tmp_path)
    transcript, notes = s.agent("a1", BRIEF, [tool_call("c1", "Bash")],
                                prose="A stopped agent leaves its scratch folder, and its transcript under ~/.claude/projects/.")
    code, err = s.hook(f"Carry out the brief {BRIEF}. Read {transcript} and {notes} first.")
    assert code == 0, err


def test_launch_with_no_brief_passes(tmp_path):
    s = Session(tmp_path)
    stopped(s)
    assert s.hook("Search the web for the release notes of the parser library.") == (0, "")


def test_a_broken_input_is_a_fault_and_a_missing_transcript_passes(tmp_path):
    s = Session(tmp_path)
    stopped(s)
    cut = '{"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Ag'
    code, err = s.hook("", raw=cut)
    assert code == 2 and "check_relaunch_hook: the hook itself failed (JSONDecodeError" in err, \
        "its own error before a tool: PreToolUse's code, said (report 3, findings 4 and 8)"
    assert [(r["hook"], r["result"], r["session"]) for r in s.log()] == [("check_relaunch_hook", "fault", "s1")]
    assert s.hook(f"Carry out the brief {BRIEF}.", transcript=tmp_path / "missing.jsonl") == (0, ""), \
        "a session transcript that does not exist yet has no earlier agents"


def test_an_agent_transcript_it_cannot_read_is_a_logged_skip(tmp_path):
    """An agent transcript with rows but no launch message (tools/relaunch.py, Unreadable): the relaunch rule is
    not checked, the launch goes ahead, and the skip is said and logged; the other checks stand."""
    s = Session(tmp_path)
    stopped(s)
    (s.subagents / "agent-bad.jsonl").write_text(json.dumps({"type": "assistant"}) + "\n", encoding="utf-8")
    code, err = s.page(f"Carry out the brief {BRIEF}." + s.parts())
    assert code == 0
    assert "check_relaunch_hook: skipped its check: the relaunch rule is not checked: the agent transcript" in err
    assert [(r["hook"], r["result"], r["act"]) for r in s.log()] == [("check_relaunch_hook", "skipped", "Agent opus-high")]
    code, err = s.page(f"Carry out the brief {BRIEF}.")
    assert code == 2 and "the commit the agent reads" in err and "skipped its check" in err
    code, out = s.script(BRIEF)
    assert code == 2 and "no launch message" in out


def test_an_input_with_no_transcript_path_is_a_logged_skip_for_a_brief(tmp_path):
    s = Session(tmp_path)
    data = hook_input.pre_tool_use("Agent", {"prompt": f"Carry out the brief {BRIEF}." + s.parts(),
                                             "subagent_type": "opus-high"}, cwd=s.proj)
    del data["transcript_path"]
    code, err = s.hook("", raw=json.dumps(data))
    assert code == 0 and "check_relaunch_hook: skipped its check: the input gives no transcript_path, so the " \
                         "relaunch rule is not checked." in err
    assert [r["result"] for r in s.log()] == ["skipped"]
    data["tool_input"]["prompt"] = "Look around." + s.parts()
    assert s.hook("", raw=json.dumps(data)) == (0, ""), "a launch that names no brief has no rule to check"


def test_an_error_in_the_check_of_the_brief_s_commit_is_a_logged_skip(tmp_path, capsys):
    s = Session(tmp_path)
    spec = importlib.util.spec_from_file_location("relaunch_hook_t", s.proj / ".claude/hooks/check_relaunch_hook.py")
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)

    def broken(*args):
        raise OSError("planted")
    hook.brief_in_commit = broken
    data = hook_input.pre_tool_use("Agent", {"prompt": f"Carry out the brief {BRIEF}." + s.parts(),
                                             "subagent_type": "opus-high"}, transcript=s.transcript, cwd=s.proj)
    import io
    stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(data))
    try:
        assert hook.main() == 0
    finally:
        sys.stdin = stdin
    assert "check_relaunch_hook: skipped its check: the check of the brief's commit failed (OSError: planted), so " \
           "it is not made." in capsys.readouterr().err
    assert [r["result"] for r in s.log()] == ["skipped"]


def test_in_auto_mode_an_agent_that_ended_a_round_with_text_is_owed(tmp_path):
    """The input's "permission_mode" "auto": only a hand-back ends an agent's work, and a text that ends a round
    is a pause. In another mode the same agent returned its report."""
    s = Session(tmp_path)
    transcript, notes = s.agent("a1", BRIEF, [tool_call("c1", "Bash"), tool_result("c1"), final_text()])
    prompt = f"Carry out the brief {BRIEF} again." + s.parts()
    code, err = s.page(prompt, mode="auto")
    assert code == 2 and "(paused;" in err and transcript in err
    code, err = s.page(prompt, mode="default")
    assert code == 2 and "returned its report" in err and "once per brief" in err


def test_other_tools_pass(tmp_path):
    s = Session(tmp_path)
    stopped(s)
    payload = json.dumps({"tool_name": "Bash", "transcript_path": str(s.transcript),
                          "tool_input": {"command": f"cat {BRIEF}"}})
    assert s.hook("", raw=payload) == (0, "")


def test_script_usage_errors(tmp_path):
    s = Session(tmp_path)
    assert s.script()[0] == 2
    r = subprocess.run([sys.executable, str(s.proj / "tools/check_relaunch.py"), "--transcript",
                        str(tmp_path / "missing.jsonl"), BRIEF], capture_output=True, text=True)
    assert r.returncode == 2 and "not a file" in r.stderr


# --- an agent the owner stopped (decision 201) -----------------------------------------------------

def said(text):
    """A message the owner typed."""
    return {"type": "user", "message": {"role": "user", "content": text}}


def card(question, answer):
    """A card put to the owner, with its question in the call's input, and their answer in the form
    "<question>"="<answer>" of the card's result."""
    return [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion",
                                                           "input": {"questions": [{"question": question}]}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "q1", "content": (
                f'User has answered your questions: "{question}"="{answer}".')}]}}]


def session_home(tmp_path, tools, rows):
    """(the project, the folder of its transcripts): a project holding the scripts `tools` of tools/, and the
    transcript of session s9 holding `rows`, under a home folder of the test's own in Claude Code's layout
    (tools/transcript.py, session_transcript())."""
    proj = tmp_path / "proj"
    (proj / "tools").mkdir(parents=True)
    for name in tools:
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    folder = tmp_path / "home" / ".claude" / "projects" / "-proj"
    folder.mkdir(parents=True)
    (folder / "s9.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return proj, folder


def in_session(proj, *command):
    """(exit code, output) of python3 COMMAND, run in the project `proj` as session s9."""
    env = {**os.environ, "HOME": str(proj.parent / "home"), "CLAUDE_CODE_SESSION_ID": "s9"}
    r = subprocess.run([sys.executable, *command], cwd=proj, capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def stop_session(tmp_path, owner_rows):
    """A project with tools/relaunch.py, and a session s9 under a home folder of the test's own whose main
    transcript holds `owner_rows`, with two agents of BRIEF: a1 stopped in a tool call, a2 finished."""
    proj, folder = session_home(tmp_path, ("relaunch.py", "transcript.py"), owner_rows)
    (folder / "s9" / "subagents").mkdir(parents=True)
    launch = launch_row(f"Carry out the brief {BRIEF}.", "2026-01-01T10:00:00Z")
    for name, rows in (("a1", [tool_call("c1", "Bash")]),
                       ("a2", [tool_call("h1", "SubagentHandback"), tool_result("h1")])):
        (folder / "s9" / "subagents" / f"agent-{name}.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in [launch] + rows), encoding="utf-8")
    return proj


def stop(proj, *args):
    """(exit code, output) of python3 tools/relaunch.py stopped ARGS, in session s9."""
    return in_session(proj, str(proj / "tools/relaunch.py"), "stopped", *args)


def test_the_owner_s_stop_of_an_agent_is_recorded_with_their_own_words(tmp_path):
    """The words must be the whole of a message the owner sent in the session: a typed message, one typed while
    Claude worked, or a card's answer; spaces squeezed and case set aside. A row of the harness is not the
    owner's. The gate's check AR reads the record (tests/test_closeout.py)."""
    rows = [{"type": "user", "message": {"role": "user", "content": "Please   STOP that agent, we drop the brief."}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion",
                                                           "input": {}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "q1", "content": (
                'User has answered your questions: "Relaunch it?"="No, leave it stopped".')}]}},
            {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "and no relaunch today"}},
            {"type": "user", "isMeta": True, "message": {"content": "a row of the harness: halt everything"}}]
    proj = stop_session(tmp_path, rows)
    code, out = stop(proj, "a1", "--words", "please stop that   agent, we drop the brief.")
    assert code == 0 and 'the owner stopped agent-a1 (' in out
    assert 'in their words "please stop that agent, we drop the brief."' in out
    record = json.loads((proj / ".claude/state/agents_stopped.json").read_text(encoding="utf-8"))
    assert record["s9"]["agent-a1"]["words"] == "please stop that agent, we drop the brief."
    assert record["s9"]["agent-a1"]["recorded"].endswith("Z")
    assert record["s9"]["agent-a1"]["briefs"] == [str((proj / BRIEF).resolve())]
    assert stop(proj, "agent-a1", "--words", "No, leave it stopped")[0] == 0, "a card's answer"
    assert stop(proj, "a1", "--words", "and no relaunch today")[0] == 0, "typed while Claude worked"
    code, out = stop(proj, "a1", "--words", "a row of the harness: halt everything")
    assert code == 1 and ('the words "a row of the harness: halt everything" are not the whole of any message the '
                          'owner sent in session s9, nor of any answer of theirs to a card') in out
    code, out = stop(proj, "a2", "--words", "and no relaunch today")
    assert code == 1 and "agent-a2 has finished, so there is no stop to record" in out
    code, out = stop(proj, "a9", "--words", "and no relaunch today")
    assert code == 1 and "session s9 has no agent agent-a9" in out
    assert stop(proj, "a1")[0] == 2, "no --words"
    code, out = stop(proj, "a1", "--words", "and no relaunch today", "--session", "")
    assert code == 2 and "no session id" in out
    code, out = stop(proj, "a1", "--words", "and no relaunch today", "--session", "s8")
    assert code == 2 and "no transcript of session s8" in out


# A verifier's case: a message that asks for the opposite, and a card whose
# question, written by the coordinator, holds the words.
NOT_A_STOP = [
    {"type": "user", "message": {"role": "user", "content": "Please keep working on the parser, and don't stop the suite."}},
    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion",
                                                   "input": {}}]}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "q1", "content": (
        'User has answered your questions: "Shall I record agent-a1 as stopped for good?"="No, let it run".')}]}},
]


@pytest.mark.parametrize("words, why", [
    ("e", "a single letter of an owner message"),
    ("stop the suite", "words the owner wrote after a \"don't\""),
    ("record agent-a1 as stopped for good", "a part of the card's question"),
    ("Shall I record agent-a1 as stopped for good?", "the card's whole question"),
    ("No, let it", "a part of the card's answer"),
])
def test_a_part_of_an_owner_message_or_a_card_s_question_records_no_stop(tmp_path, words, why):
    proj = stop_session(tmp_path, NOT_A_STOP)
    code, out = stop(proj, "a1", "--words", words)
    assert code == 1 and "are not the whole of any message the owner sent" in out, why
    assert not (proj / ".claude/state/agents_stopped.json").exists()
    assert stop(proj, "a1", "--words", "no, LET it run")[0] == 0, "the card's whole answer"


def test_only_a_card_s_answers_count_in_either_form_of_its_result():
    """A result that gives each question and its answer, the questions named in the call's input or not; and a
    result that gives the answer alone, which counts whole. A text equal to a question of the call never counts."""
    r = relaunch_module()
    call = {"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {"questions": [
        {"question": 'Keep "a"?', "options": []}, {"question": "Relaunch it?", "options": []}]}}

    def texts(result, given=call):
        return r.owner_texts([{"type": "assistant", "message": {"content": [given]}},
                              {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "q1",
                                                                        "content": result}]}}])
    both = 'User has answered your questions: "Keep "a"?"="Yes, keep "a"", "Relaunch it?"="No".'
    assert texts(both) == ['Yes, keep "a"', "No"]
    assert texts(both, {**call, "input": {}}) == ['Yes, keep "a"', "No"], "the questions read from the result"
    assert texts("No, leave it stopped") == ["No, leave it stopped"], "a result with the answer alone"
    assert texts("Relaunch it?") == [], "a result that is one of the call's questions"
    assert texts([{"type": "text", "text": '"Relaunch it?"="Stop it"'}]) == ["Stop it"], "a list of blocks"
    assert r.owner_said([], "Stop it") is None and r.owner_said([], "") is None
    rows = [{"type": "user", "message": {"content": "Stop it."}}]
    assert r.owner_said(rows, " STOP   it. ") == "Stop it." and r.owner_said(rows, "Stop it") is None


def test_settled_reads_a_later_finished_agent_of_the_brief_and_a_recorded_stop():
    r = relaunch_module()
    def agent(name, state, launched, written):
        return {"id": name, "state": state, "launched": launched, "written": r.instant(written)}
    a1 = agent("agent-a1", "running", "2026-01-01T10:00:00Z", "2026-01-01T12:00:00Z")
    a2 = agent("agent-a2", "finished", "2026-01-01T13:00:00Z", "2026-01-01T14:00:00Z")
    a3 = agent("agent-a3", "finished", "2026-01-01T11:00:00Z", "2026-01-01T11:30:00Z")
    assert r.settled(a1, "b", [(a1, "b"), (a2, "b")], {}).startswith("a later agent of its brief, agent-a2")
    assert r.settled(a1, "b", [(a1, "b"), (a2, "other")], {}) is None, "another brief"
    assert r.settled(a1, "b", [(a1, "b"), (a3, "b")], {}) is None, "launched before a1 stopped writing"
    assert r.settled(a2, "b", [(a1, "b"), (a2, "b")], {}) is None, "a finished agent counts as finished"
    stops = {"agent-a1": {"words": "stop it", "recorded": "2026-01-01T12:30:00Z"}}
    assert r.settled(a1, "b", [(a1, "b")], stops).startswith("stopped on the owner's word, recorded 2026-01-01T12:30")
    late = {"agent-a1": {"words": "stop it", "recorded": "2026-01-01T11:00:00Z"}}
    assert r.settled(a1, "b", [(a1, "b")], late) is None, "written after the record"
    assert r.instant("not a time") is None and r.instant(None) is None


# --- every launch message names a commit, its scratch folder, the agent type and the files it writes -

def test_a_message_with_the_four_parts_passes(tmp_path):
    s = Session(tmp_path)
    assert s.hook(f"Carry out the brief {BRIEF}.") == (0, "")
    assert s.hook(f"Carry out the brief {BRIEF}. Commit {COMMIT}, as a verifier.\nNotes folder: `~/notes/x`\n"
                  "files you write: `work/demo/reports/VERIFY_parser.md`", parts=False, kind="verifier") == (0, "")


def test_a_message_without_the_files_line_is_refused(tmp_path):
    s = Session(tmp_path)
    prompt = (f"Carry out the brief {BRIEF} at {COMMIT}. Agent type: opus-high.\nScratch folder: {s.scratch}/new/\n"
              "You write work/demo/reports/BUILD_parser.md.")
    code, err = s.hook(prompt, parts=False)
    assert code == 2 and err.count("does not name the line \"Files you write: <paths>\"") == 1
    assert "and the files it writes on a line of their own (the skill coordinator, section 7, item 2)" in err


def test_the_files_line_is_read_word_by_word():
    """files_you_write(): the first such line, in any letter case; a path is a word with a "/" or a suffix;
    backticks, quotes, brackets and closing punctuation are set aside; None without the line."""
    spec = importlib.util.spec_from_file_location("relaunch_hook_r", ROOT / ".claude/hooks/check_relaunch_hook.py")
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    text = ("Read the brief.\nFILES YOU WRITE: the parser `src/parser.py`, its tests (tests/test_parser.py); "
            "and your report \"work/t/reports/BUILD_parser.md\".\nFiles you write: other.md\n")
    assert hook.files_you_write(text) == ["src/parser.py", "tests/test_parser.py", "work/t/reports/BUILD_parser.md"]
    assert hook.files_you_write("Files you write:\nnext line") == []
    assert hook.files_you_write("You write src/parser.py.") is None


def test_a_message_with_the_parts_the_skill_listed_but_no_agent_type_is_refused(tmp_path):
    s = Session(tmp_path)   # test 13 of the test-gaps report: the brief, the commit, the scratch line, the files
    prompt = (f"Carry out the brief {BRIEF}, read at commit {COMMIT}.\nScratch folder: {s.scratch}/new/\n"
              "Files you write: tools/parser.py and tests/test_parser.py.")
    code, err = s.hook(prompt, parts=False)
    assert code == 2 and 'the agent type, "opus-high"' in err and "commit" not in err.split("does not name")[1].split(".")[0]


def test_a_message_with_no_commit_or_no_scratch_line_is_refused(tmp_path):
    s = Session(tmp_path)
    code, err = s.hook(f"Carry out the brief {BRIEF} as opus-high.\nScratch folder: {s.scratch}/new/", parts=False)
    assert code == 2 and "the commit the agent reads" in err and "Scratch folder" not in err
    code, err = s.hook(f"Carry out the brief {BRIEF} as opus-high at {COMMIT}; keep notes in {s.scratch}/new/.",
                       parts=False)
    assert code == 2 and 'the line "Scratch folder: <full path>"' in err
    code, err = s.hook("Look around.", parts=False)
    assert code == 2 and err.count("; nor ") == 3


def test_a_launch_with_no_agent_type_asks_for_none_and_no_transcript_still_checks(tmp_path):
    s = Session(tmp_path)
    assert s.hook(f"Carry out the brief {BRIEF}.", kind=None) == (0, "")
    payload = json.dumps({"tool_name": "Agent", "tool_input": {"prompt": "Look around.", "subagent_type": "verifier"}})
    code, err = s.hook("", raw=payload)
    assert code == 2 and "the commit the agent reads" in err


GIT = ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t"]


def test_in_a_git_repository_the_commit_must_be_one_of_its_commits(tmp_path):
    s = Session(tmp_path)
    subprocess.run([*GIT, "init", "-q"], cwd=s.proj, check=True)
    assert s.hook(f"Look around.\nScratch folder: {s.scratch}/new/\n{FILES}", parts=False, kind=None) == (0, ""), \
        "no commit yet: none is asked"
    (s.proj / BRIEF).parent.mkdir(parents=True, exist_ok=True)
    (s.proj / BRIEF).write_text("# Brief\n", encoding="utf-8")   # a brief is in the commit it is read at
    subprocess.run([*GIT, "add", "-A"], cwd=s.proj, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "start"], cwd=s.proj, check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=s.proj, capture_output=True, text=True).stdout.strip()
    code, err = s.hook(f"Carry out the brief {BRIEF}.")
    assert code == 2 and "a commit of this repository" in err, "a hexadecimal word that is no commit"
    prompt = (f"Carry out the brief {BRIEF} at {head[:9]}. Agent type: opus-high.\nScratch folder: {s.scratch}/new/\n"
              f"{FILES}")
    assert s.hook(prompt, parts=False) == (0, "")


def committed_session(tmp_path, brief_text="# Brief\n"):
    """A Session whose project is a git repository; the brief is written, and committed when asked."""
    s = Session(tmp_path)
    (s.proj / BRIEF).parent.mkdir(parents=True, exist_ok=True)
    (s.proj / BRIEF).write_text(brief_text, encoding="utf-8")
    subprocess.run([*GIT, "init", "-q"], cwd=s.proj, check=True)
    subprocess.run([*GIT, "add", "-A"], cwd=s.proj, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "start"], cwd=s.proj, check=True)
    return s, subprocess.run(["git", "rev-parse", "HEAD"], cwd=s.proj, capture_output=True, text=True).stdout[:9]


def test_a_brief_that_is_not_in_the_named_commit_is_refused(tmp_path):
    s, head = committed_session(tmp_path)
    prompt = f"Carry out the brief {OTHER} at {head}. Agent type: opus-high.\nScratch folder: {s.scratch}/new/\n{FILES}"
    (s.proj / OTHER).write_text("# Brief written after the commit\n", encoding="utf-8")
    code, err = s.hook(prompt, parts=False)
    assert code == 2 and f"the brief {OTHER} is not in the commit the message names ({head})" in err
    prompt = prompt.replace(OTHER, BRIEF)
    assert s.hook(prompt, parts=False) == (0, "")


def test_a_brief_that_gives_another_scratch_folder_is_refused(tmp_path):
    s, head = committed_session(tmp_path, f"# Brief\n\nScratch folder: {tmp_path}/elsewhere\n")
    prompt = f"Carry out the brief {BRIEF} at {head}. Agent type: opus-high.\nScratch folder: {s.scratch}/new/\n{FILES}"
    code, err = s.hook(prompt, parts=False)
    assert code == 2 and f"gives the agent the scratch folder {tmp_path}/elsewhere" in err
    same = (f"Carry out the brief {BRIEF} at {head}. Agent type: opus-high.\nScratch folder: {tmp_path}/elsewhere/\n"
            f"{FILES}")
    assert s.hook(same, parts=False) == (0, "")


def test_a_brief_whose_agent_returned_is_refused_once(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", BRIEF, [tool_call("c1", "SubagentHandback"), tool_result("c1")])
    payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Agent", "session_id": "s1",
                          "transcript_path": str(s.transcript),
                          "tool_input": {"prompt": f"Carry out the brief {BRIEF}." + s.parts(), "subagent_type": "opus-high"}})
    code, err = s.hook("", raw=payload)
    assert code == 2 and "returned its report" in err and "once per brief" in err
    assert s.hook("", raw=payload) == (0, ""), "the same launch again goes ahead"
    assert s.hook(f"Carry out the brief {OTHER}.") == (0, ""), "another brief"


@pytest.mark.parametrize("kind", ["web-fetch", "claude-code-guide"])
def test_a_read_only_agent_s_launch_is_not_checked(tmp_path, kind):
    s = Session(tmp_path)
    prompt = "Read https://example.com/docs/hooks and quote the passage on the Stop event."
    assert s.hook(prompt, parts=False, kind=kind) == (0, "")
    code, err = s.hook(prompt, parts=False, kind="Explore")
    assert code == 2 and "the commit the agent reads" in err
    (s.proj / "tools/check_agent_types.py").unlink()
    code, err = s.hook(prompt, parts=False, kind=kind)
    assert code == 2 and "the commit the agent reads" in err, "without the list, every launch is checked"
