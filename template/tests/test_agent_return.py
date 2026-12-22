"""Tests of .claude/hooks/agent_return.py. Before an agent's hand-back (PreToolUse on
SubagentHandback, auto mode), a report that is missing, still under its work-in-progress name, or
flagged by the style check or the file checks denies the hand-back once per agent, brief and report.
At the agent's stop, outside auto mode, the hook writes a note into the job record instead and sends
nothing back; in any mode it queues a note for the coordinator by the agent's state. Each skip and
each fault is read back from the hooks' log. At a finished return, in a git repository on a wip/ branch, it
commits the agent's files that changed, by name, after the git guard's check; and where the list of the
suite's commands names one, the note asks for the runner. The inputs are the page's (tests/hook_input.py)."""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402
from test_after_agent import BRIEF, JOB, project  # noqa: E402  the shared project

REPORT = "work/t/reports/BUILD_parser.md"
HOOKS = ("agent_return.py", "check_relaunch_hook.py", "guard_git.py", "guard_bash.py")
TOOLS = ("job_record.py", "project_paths.py", "hook_log.py", "check_agent_types.py", "relaunch.py", "transcript.py",
         "suite_record.py", "file_report.py")
LAUNCH = (f"Carry out the brief {BRIEF}.\nCommit: 1234abc\nAgent type: opus-high\nScratch folder: /tmp/s/agent1\n"
          f"Files you write: the parser `src/parser.py`, its tests, and your report `{REPORT}`.")
ACT = "SubagentHandback of agent a1b2"


def setup(tmp_path):
    return project(tmp_path, hooks=HOOKS, tools=TOOLS)


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def said(text, mid="m9"):
    return {"type": "assistant", "message": {"id": mid, "role": "assistant", "stop_reason": "end_turn",
                                             "content": [{"type": "text", "text": text}]}}


def handed_back(report="The report."):
    """A hand-back call and its successful result."""
    return [{"type": "assistant", "message": {"id": "m5", "role": "assistant", "stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "toolu_h1", "name": "SubagentHandback", "input": {"message": report}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_h1", "content": "Delivered."}]}}]


def transcripts(tmp_path, rows, agent="a1b2"):
    """(the session's transcript, the agent's own beside it, holding `rows`)."""
    session = tmp_path / "session.jsonl"
    own = tmp_path / "session" / "subagents" / f"agent-{agent}.jsonl"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return session, own


def run(proj, data, env=None):
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/agent_return.py")], input=json.dumps(data),
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout, r.stderr


def hand_back(proj, tmp_path, rows=None, agent="a1b2", kind="opus-high", env=None):
    """The hook before the agent's hand-back, on the page's PreToolUse input, inside the agent."""
    session, _ = transcripts(tmp_path, rows if rows is not None else [user(LAUNCH)], agent)
    data = hook_input.pre_tool_use("SubagentHandback", transcript=session, cwd=proj, mode="auto")
    return run(proj, {**data, "agent_id": agent, "agent_type": kind}, env)


def stop(proj, tmp_path, rows, mode="default", agent="a1b2", kind="opus-high"):
    """The hook at the agent's stop, on the page's SubagentStop input."""
    session, own = transcripts(tmp_path, rows, agent)
    return run(proj, hook_input.subagent_stop(agent_id=agent, agent_type=kind, agent_transcript=own,
                                              transcript=session, cwd=proj, mode=mode))


def log_rows(proj):
    path = proj / ".claude/state/hook_log.jsonl"
    rows = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [json.loads(x) for x in rows]


def denial(out):
    answer = json.loads(out)["hookSpecificOutput"]
    assert (answer["hookEventName"], answer["permissionDecision"]) == ("PreToolUse", "deny")
    return answer["permissionDecisionReason"]


def checks(proj, style="", gate=""):
    """Stand-ins for the style check and the gate: each prints its text and exits 1 when it has one."""
    for name, text in (("check_style.py", style), ("closeout.py", gate)):
        (proj / "tools" / name).write_text(f"import sys\nprint({text!r})\nsys.exit(1 if {text!r} else 0)\n",
                                           encoding="utf-8")


def write(proj, rel, text="# Report\n"):
    (proj / rel).parent.mkdir(parents=True, exist_ok=True)
    (proj / rel).write_text(text, encoding="utf-8")


def notes(proj):
    path = proj / f".claude/state/notes_{hook_input.SESSION}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


# Before the hand-back.

def test_a_missing_report_denies_the_hand_back_once(tmp_path):
    proj = setup(tmp_path)
    code, out, err = hand_back(proj, tmp_path)
    assert code == 0 and err == ""
    assert f"Your report, {REPORT}, does not exist" in denial(out)
    assert [(r["hook"], r["result"], r["act"]) for r in log_rows(proj)] == [("agent_return", "refused", ACT)]
    code, out, err = hand_back(proj, tmp_path)
    assert (code, out) == (0, ""), "once only: the next hand-back goes ahead"
    assert f"agent_return: skipped its check: the report {REPORT} still fails its checks after one denied hand-back" \
        in err
    assert [r["result"] for r in log_rows(proj)] == ["refused", "skipped"], \
        "no pass row: the report still fails (the build verifier's observation 1)"
    assert log_rows(proj)[1]["check"].startswith(f"the report {REPORT} still fails its checks")


def test_the_denial_of_a_missing_report_names_the_refused_names_and_the_brief_s_path(tmp_path):
    """An agent saved a draft as report.md in its scratch folder; Claude Code refused that file, and the agent took
    the refusal for one of its report and never wrote the path its brief names (the owner's ruling, item 4)."""
    proj = setup(tmp_path)
    reason = denial(hand_back(proj, tmp_path)[1])
    assert ("Claude Code refuses an agent's write of a Markdown file whose name begins with report, summary, findings "
            "or analysis, in any letter case") in reason
    assert f"the name BUILD_parser.md begins with none of them. Write your report with the Write tool to {REPORT}, " \
           "the path your brief names." in reason


@pytest.mark.parametrize("name", ["report.md", "Summary_parser.md", "FINDINGS.md", "analysis_v1.md"])
def test_a_report_named_as_claude_code_refuses_is_said_so(tmp_path, name):
    hook = load_hook(setup(tmp_path))
    said = hook.refused_names(f"work/t/reports/{name}")
    assert f"The name {name} begins with one of them" in said and "give your report in your hand-back" in said


def test_a_report_written_after_its_denial_passes(tmp_path):
    proj = setup(tmp_path)
    assert "does not exist" in denial(hand_back(proj, tmp_path)[1])
    write(proj, REPORT)
    assert hand_back(proj, tmp_path) == (0, "", "")
    assert [r["result"] for r in log_rows(proj)] == ["refused", "passed"]


def test_the_style_and_file_checks_deny_the_hand_back_once(tmp_path):
    proj = setup(tmp_path)
    write(proj, REPORT)
    checks(proj, style=f"{REPORT}:3: S a sentence of 31 words", gate=f"SF {REPORT}:4 a path that does not exist")
    reason = denial(hand_back(proj, tmp_path)[1])
    assert f"{REPORT}:3: S a sentence of 31 words" in reason and f"SF {REPORT}:4" in reason
    assert "Fix each, or give its reason in your report" in reason
    assert hand_back(proj, tmp_path)[1] == ""


def test_a_finding_that_names_another_file_does_not_deny(tmp_path):
    proj = setup(tmp_path)
    write(proj, REPORT)
    checks(proj, gate="SF other/file.md:1 x")
    assert hand_back(proj, tmp_path) == (0, "", "")
    assert log_rows(proj) == []


def test_a_report_left_under_its_work_in_progress_name_is_denied(tmp_path):
    proj = setup(tmp_path)
    write(proj, REPORT + ".part")
    reason = denial(hand_back(proj, tmp_path)[1])
    assert f"still under its work-in-progress name, {REPORT}.part" in reason
    assert f"rename it to {REPORT} as your last act" in reason


def test_every_report_on_the_files_line_is_checked_and_nothing_else(tmp_path):
    """A verifier writes two reports; a path outside a folder reports/ is not a report; a path by "~/" or
    absolute is read from the root."""
    proj = setup(tmp_path)
    env = {**os.environ, "HOME": str(tmp_path)}
    second = "work/t/reports/VERIFY_parser_2.md"
    message = (f"Carry out the brief {BRIEF}. Commit: 1234abc. Agent type: opus-high.\nScratch folder: /tmp/s/v1\n"
               f"Files you write: `~/proj/{REPORT}`, {proj / second}; src/parser.py.")
    reason = denial(hand_back(proj, tmp_path, rows=[user(message)], env=env)[1])
    assert f"Your report, {REPORT}, does not exist" in reason and f"Your report, {second}, does not exist" in reason
    assert "src/parser.py" not in reason


def test_a_resume_that_names_another_brief_is_checked_afresh(tmp_path):
    proj = setup(tmp_path)
    assert "does not exist" in denial(hand_back(proj, tmp_path)[1])
    second = "work/t/reports/BUILD_parser_r2.md"
    resume = (f"Correction round: carry out the brief work/t/briefs/BRIEF_build_r2.md.\n"
              f"Files you write: {second}")
    reason = denial(hand_back(proj, tmp_path, rows=[user(LAUNCH), said("Done."), user(resume)])[1])
    assert f"Your report, {second}, does not exist" in reason and REPORT + "," not in reason


def test_a_launch_without_the_files_line_or_a_report_on_it_is_a_logged_skip(tmp_path):
    proj = setup(tmp_path)
    code, out, err = hand_back(proj, tmp_path, rows=[user(f"Carry out the brief {BRIEF}.")])
    assert (code, out) == (0, "")
    assert f"agent_return: skipped its check: no message sent to the agent {BRIEF} has a line \"Files you " \
           "write:\"" in err
    code, out, err = hand_back(proj, tmp_path, rows=[user(f"Carry out the brief {BRIEF}.\nFiles you write: a/b.py")])
    assert (code, out) == (0, "") and "of the messages sent to the agent" in err and \
        "names a file in a folder reports/" in err
    assert [r["result"] for r in log_rows(proj)] == ["skipped", "skipped"]


def test_an_unreadable_launch_message_is_a_logged_skip(tmp_path):
    proj = setup(tmp_path)
    data = hook_input.pre_tool_use("SubagentHandback", transcript=tmp_path / "none.jsonl", cwd=proj, mode="auto")
    code, out, err = run(proj, {**data, "agent_id": "a1b2", "agent_type": "opus-high"})
    assert (code, out) == (0, "")
    assert "agent_return: skipped its check: the agent's launch message could not be read from" in err
    assert [(r["result"], r["act"]) for r in log_rows(proj)] == [("skipped", "SubagentHandback")]


def test_an_agent_with_no_brief_a_read_only_agent_and_other_tools_are_not_read(tmp_path):
    proj = setup(tmp_path)
    assert hand_back(proj, tmp_path, rows=[user("Look around.")]) == (0, "", "")
    for kind in ("web-fetch", "claude-code-guide"):
        assert hand_back(proj, tmp_path, kind=kind) == (0, "", ""), "no report is asked of it"
    data = hook_input.pre_tool_use("Bash", cwd=proj, mode="auto")
    assert run(proj, {**data, "agent_id": "a1b2", "agent_type": "opus-high"}) == (0, "", "")
    assert log_rows(proj) == []
    assert "does not exist" in denial(hand_back(proj, tmp_path, kind="Explore")[1])


def test_a_check_past_its_time_and_a_mark_it_cannot_write_are_logged_skips(tmp_path, capsys):
    """Each is a place where the hand-back goes ahead without the hook's check."""
    proj = setup(tmp_path)
    write(proj, REPORT)
    (proj / "tools/check_style.py").write_text("import time\ntime.sleep(5)\n", encoding="utf-8")
    spec = importlib.util.spec_from_file_location("agent_return_t", proj / ".claude/hooks/agent_return.py")
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    data = {**hook_input.pre_tool_use("SubagentHandback", cwd=proj, mode="auto"), "agent_id": "a1b2"}
    hook.CHECKS_BUDGET, hook.CHECK_LEAST = 0.5, 0.1
    assert hook.check(data, REPORT) == (None, [])
    assert f"agent_return: skipped its check: a check of the report {REPORT} did not run: python3 " \
           "tools/check_style.py" in capsys.readouterr().err
    (proj / "tools/check_style.py").unlink()
    (proj / REPORT).unlink()
    (tmp_path / "blocker").write_text("", encoding="utf-8")
    hook.STATE = tmp_path / "blocker" / "state"
    session, _ = transcripts(tmp_path, [user(LAUNCH)])
    sys.path.insert(0, str(proj / "tools"))
    try:
        import job_record
        import transcript
        assert hook.before_hand_back({**data, "transcript_path": str(session)}, job_record, transcript) == 0
    finally:
        sys.path.pop(0)
    assert "the mark of its one denial could not be written" in capsys.readouterr().err
    assert [r["result"] for r in log_rows(proj)] == ["skipped", "skipped"]


def load_hook(proj, name="agent_return_t"):
    spec = importlib.util.spec_from_file_location(name, proj / ".claude/hooks/agent_return.py")
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    return hook


def test_the_checks_of_one_call_share_one_budget_under_the_hooks_timeout(tmp_path, capsys):
    """The build verifier's observation 2: each check had 50 seconds, two per report, against the 120 of the hook's
    settings entry; past those, Claude Code cancels the hook and the hand-back goes with no row (the hooks page,
    "Timeouts"). One budget for every check of the call, under that timeout; a check left without time is a
    skip; the file checks run once for all reports."""
    proj = setup(tmp_path)
    hook = load_hook(proj)
    settings = json.loads((pathlib.Path(__file__).resolve().parents[1] / ".claude/settings.json").read_text(
        encoding="utf-8"))
    timeouts = [h.get("timeout") for groups in settings["hooks"].values() for g in groups for h in g["hooks"]
                if "agent_return.py" in h["command"]]
    assert len(timeouts) == 2 and all(hook.CHECKS_BUDGET + 10 <= t for t in timeouts), timeouts
    second = "work/t/reports/VERIFY_parser.md"
    write(proj, REPORT)
    write(proj, second)
    (proj / "tools/check_style.py").write_text("import time\ntime.sleep(5)\n", encoding="utf-8")
    (proj / "tools/closeout.py").write_text("with open('runs.txt', 'a') as f:\n    f.write('x')\n", encoding="utf-8")
    data = {**hook_input.pre_tool_use("SubagentHandback", cwd=proj, mode="auto"), "agent_id": "a1b2"}
    hook.CHECKS_BUDGET, hook.CHECK_LEAST, hook.STARTED = 1.5, 0.1, time.monotonic()
    assert hook.check(data, REPORT) == (None, [])
    err = capsys.readouterr().err
    assert f"a check of the report {REPORT} did not run: python3 tools/check_style.py {REPORT} ran past the " in err
    assert "seconds left of the 1.5 this call's checks share" in err
    assert "python3 tools/closeout.py --file-checks did not start: the 1.5 seconds this call's checks share are " \
           "spent" in err, "the style check spent the time the file checks would have had"
    assert hook.check(data, second) == (None, [])
    assert f"python3 tools/check_style.py {second} did not start" in capsys.readouterr().err
    assert [r["result"] for r in log_rows(proj)] == ["skipped"] * 4, "two checks of each report did not run"
    assert not (proj / "runs.txt").exists()
    (proj / "tools/check_style.py").unlink()
    hook.CHECKS_BUDGET, hook.STARTED = 100, time.monotonic()
    hook.FILE_CHECKS.clear()
    assert hook.check(data, REPORT) == hook.check(data, second) == (None, [])
    assert (proj / "runs.txt").read_text(encoding="utf-8") == "x", "the file checks ran once for both reports"


def test_a_hand_back_let_go_after_a_check_that_did_not_run_writes_no_pass(tmp_path):
    """Observation 1's rule for a check that did not run: its skip row, and no "passed" row, which would claim a
    check that did not run; with the check run, the pass row comes."""
    proj = setup(tmp_path)
    assert "does not exist" in denial(hand_back(proj, tmp_path)[1])
    write(proj, REPORT)
    (proj / "tools/check_style.py").write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    hook = load_hook(proj)
    hook.CHECKS_BUDGET = 0
    session, _ = transcripts(tmp_path, [user(LAUNCH)])
    data = {**hook_input.pre_tool_use("SubagentHandback", transcript=session, cwd=proj, mode="auto"),
            "agent_id": "a1b2", "agent_type": "opus-high"}
    sys.path.insert(0, str(proj / "tools"))
    try:
        import job_record
        import transcript
        assert hook.before_hand_back(data, job_record, transcript) == 0
    finally:
        sys.path.pop(0)
    assert [r["result"] for r in log_rows(proj)] == ["refused", "skipped"]
    assert hand_back(proj, tmp_path)[:2] == (0, "")
    assert [r["result"] for r in log_rows(proj)] == ["refused", "skipped", "passed"]


# At the stop.

def test_outside_auto_mode_a_failing_report_is_noted_in_the_job_record_and_nothing_is_sent_back(tmp_path):
    proj = setup(tmp_path)
    assert stop(proj, tmp_path, [user(LAUNCH), said("Done: the report is written.")]) == (0, "", "")
    text = (proj / JOB).read_text(encoding="utf-8")
    assert text.startswith("# Job t\n"), "added to, not rewritten"
    assert "Agent a1b2 stopped with a report that fails its checks, written by a hook" in text
    assert f"- `{REPORT}`: it does not exist" in text
    assert "returned, written by a hook" not in text, "no return entry"
    assert notes(proj) == [f"Agent a1b2 returned ({BRIEF}). File its report {REPORT} (python3 tools/file_report.py), "
                           "and record each finding's fate in the job record (the skill coordinator, section 8)."]


def test_outside_auto_mode_a_clean_report_writes_no_entry(tmp_path):
    proj = setup(tmp_path)
    write(proj, REPORT)
    before = (proj / JOB).read_text(encoding="utf-8")
    assert stop(proj, tmp_path, [user(LAUNCH), said("Done.")]) == (0, "", "")
    assert (proj / JOB).read_text(encoding="utf-8") == before
    assert len(notes(proj)) == 1 and notes(proj)[0].startswith("Agent a1b2 returned")


def test_in_auto_mode_the_stop_checks_nothing(tmp_path):
    """The hand-back was the check: a missing report then writes no entry, at the page's "auto" mode or, with
    another mode, when the transcript shows the hand-back tool."""
    proj = setup(tmp_path)
    before = (proj / JOB).read_text(encoding="utf-8")
    rows = [user(LAUNCH), *handed_back(), said("Handed back.")]
    assert stop(proj, tmp_path, rows, mode="auto") == (0, "", "")
    assert stop(proj, tmp_path, rows, mode="default") == (0, "", "")
    assert (proj / JOB).read_text(encoding="utf-8") == before
    assert [n.split(" (")[0] for n in notes(proj)] == ["Agent a1b2 returned"] * 2


def test_the_note_follows_the_agent_s_state(tmp_path):
    """Paused (auto mode, a round that ended with text and no hand-back): no note. Running, or stopped, as
    the transcript reads: a note that does not say it returned."""
    proj = setup(tmp_path)
    write(proj, REPORT)
    assert stop(proj, tmp_path, [user(LAUNCH), said("Waiting on the build.")], mode="auto") == (0, "", "")
    assert notes(proj) == []
    assert stop(proj, tmp_path, [user(LAUNCH)], mode="auto") == (0, "", "")
    assert notes(proj) == [f"Agent a1b2 stopped ({BRIEF}), and its transcript does not show that it finished: read "
                           f"its last message, then file its report {REPORT} (python3 tools/file_report.py), or resume "
                           "it."]


def test_a_read_only_or_internal_agent_is_not_read_at_its_stop(tmp_path):
    proj = setup(tmp_path)
    for kind in ("web-fetch", "claude-code-guide", ""):
        assert stop(proj, tmp_path, [user(LAUNCH), said("Done.")], kind=kind) == (0, "", "")
    assert notes(proj) == [] and log_rows(proj) == []


def test_a_missing_job_record_is_a_logged_skip(tmp_path):
    proj = setup(tmp_path)
    (proj / JOB).unlink()
    code, out, err = stop(proj, tmp_path, [user(LAUNCH), said("Done.")])
    assert (code, out) == (0, "")
    assert "agent_return: skipped its check: no job record of the task t exists, so the note that the report fails " \
           "its checks is not written" in err
    assert [(r["hook"], r["result"]) for r in log_rows(proj)] == [("agent_return", "skipped")]


def test_its_own_error_is_a_fault_exiting_1_before_a_hand_back_and_at_a_stop(tmp_path):
    """A planted error in the helper it loads first, job_record.py, and in the one only the hand-back's path
    loads, transcript.py: the error said, a "fault" line, and exit 1 on both events. Before a hand-back that is
    the owner's exception to the code by event (tools/hook_log.py, FAULT_EXCEPTIONS): the hand-back goes ahead
    with a notice, since one denied again and again ends the agent without delivering its report."""
    proj = setup(tmp_path)
    (proj / "tools/transcript.py").write_text("raise RuntimeError('planted in the hand-back path')\n", encoding="utf-8")
    code, out, err = hand_back(proj, tmp_path)
    assert code == 1 and out == ""
    assert "agent_return: the hook itself failed (RuntimeError: planted in the hand-back path). Logged as a fault" in err
    (proj / "tools/job_record.py").write_text("raise RuntimeError('planted')\n", encoding="utf-8")
    code, out, err = hand_back(proj, tmp_path)
    assert (code, out) == (1, "") and "agent_return: the hook itself failed (RuntimeError: planted)" in err
    code, out, err = stop(proj, tmp_path, [user(LAUNCH), said("Done.")])
    assert code == 1 and "agent_return: the hook itself failed (RuntimeError: planted)" in err
    assert [(r["hook"], r["result"], r["check"], r["act"]) for r in log_rows(proj)] == [
        ("agent_return", "fault", "RuntimeError: planted in the hand-back path", "SubagentHandback"),
        ("agent_return", "fault", "RuntimeError: planted", "SubagentHandback"),
        ("agent_return", "fault", "RuntimeError: planted", "agent opus-high")]


# The commit at a finished return, and the runner line.

RETURNED = (f"Agent a1b2 returned ({BRIEF}). File its report {REPORT} (python3 tools/file_report.py), and record each "
            "finding's fate in the job record (the skill coordinator, section 8).")
WITH_FOLDER = LAUNCH.replace("its tests, and", "the folder `docs/`, and")


def git(proj, *args):
    return subprocess.run(["git", *args], cwd=proj, check=True, capture_output=True, text=True).stdout


def git_project(tmp_path, answers=""):
    """The shared project as a git repository on the branch wip/t, everything committed."""
    proj = setup(tmp_path)
    if answers:
        (proj / ".copier-answers.yml").write_text(answers, encoding="utf-8")
    (proj / ".gitignore").write_text(".claude/state/\n__pycache__/\n*.md.part\n", encoding="utf-8")
    write(proj, "src/parser.py", "old\n")
    for args in (("init", "-q", "-b", "wip/t"), ("config", "user.email", "t@example.invalid"),
                 ("config", "user.name", "t"), ("config", "commit.gpgsign", "false"), ("add", "-A"),
                 ("commit", "-qm", "start")):
        git(proj, *args)
    return proj


def last_commit(proj):
    """(its message, the files it changed)."""
    return git(proj, "log", "-1", "--format=%B"), git(proj, "show", "--name-only", "--format=", "HEAD").split()


def test_a_finished_return_commits_the_agent_s_changed_files_by_name_and_only_them(tmp_path):
    """The file and the folder of the line "Files you write:" and the report: a folder takes in its new files, a
    file under its work-in-progress name stays out; a changed file the line does not name, and a file the
    coordinator staged, stay as they were."""
    proj = git_project(tmp_path)
    write(proj, "src/parser.py", "new\n")
    write(proj, "docs/a.md", "a\n")
    write(proj, "docs/table.csv.part", "half\n")
    write(proj, REPORT)
    write(proj, "other.md", "not the agent's\n")
    write(proj, "staged.md", "the coordinator's\n")
    git(proj, "add", "staged.md")
    head = git(proj, "rev-parse", "HEAD")
    assert stop(proj, tmp_path, [user(WITH_FOLDER), said("Done.")]) == (0, "", "")
    message, files = last_commit(proj)
    assert git(proj, "rev-parse", "HEAD~1") == head and sorted(files) == ["docs/a.md", "src/parser.py", REPORT]
    assert message == (f"t: the work of agent a1b2 (opus-high), brief BRIEF_build.md\n\nCommitted at the agent's "
                       "return by .claude/hooks/agent_return.py: the files on its line \"Files you write:\" that "
                       f"changed.\n\nBrief: {BRIEF}\n\n")
    assert "Claude-Session" not in message
    assert git(proj, "status", "--porcelain", "--untracked-files=all").splitlines() == [
        "A  staged.md", "?? docs/table.csv.part", "?? other.md"]
    sha = git(proj, "rev-parse", "--short", "HEAD").strip()
    assert notes(proj) == [f"{RETURNED} Its files are committed on wip/t, {sha}: docs/a.md, src/parser.py, {REPORT}."]
    assert log_rows(proj) == []


def test_in_auto_mode_the_commit_comes_at_the_stop_after_the_hand_back_and_not_at_a_pause(tmp_path):
    proj = git_project(tmp_path)
    write(proj, REPORT)
    assert stop(proj, tmp_path, [user(LAUNCH), said("Waiting on the build.")], mode="auto") == (0, "", "")
    assert notes(proj) == [] and git(proj, "status", "--porcelain", "--untracked-files=all") == f"?? {REPORT}\n"
    assert stop(proj, tmp_path, [user(LAUNCH)], mode="auto") == (0, "", "")
    assert notes(proj)[-1].endswith("or resume it. Its files are not committed: the hook commits them only at a "
                                    "finished return.")
    assert git(proj, "status", "--porcelain", "--untracked-files=all") == f"?? {REPORT}\n"
    assert stop(proj, tmp_path, [user(LAUNCH), *handed_back(), said("Handed back.")], mode="auto") == (0, "", "")
    assert last_commit(proj)[1] == [REPORT] and git(proj, "status", "--porcelain") == ""


def test_no_change_no_commit_and_off_a_wip_branch_a_note_names_the_files(tmp_path):
    proj = git_project(tmp_path)
    head = git(proj, "rev-parse", "HEAD")
    assert stop(proj, tmp_path, [user(LAUNCH), said("Done.")]) == (0, "", "")
    assert notes(proj)[-1] == f"{RETURNED} None of the files it writes changed, so nothing is committed."
    git(proj, "switch", "-qc", "main")
    write(proj, "src/parser.py", "new\n")
    assert stop(proj, tmp_path, [user(LAUNCH), said("Done.")]) == (0, "", "")
    assert notes(proj)[-1] == (f"{RETURNED} Its files are not committed: the project folder is on main, and the hook "
                               "commits only on a wip/ branch. Changed: src/parser.py.")
    assert git(proj, "rev-parse", "HEAD") == head


def test_the_git_guard_checks_the_commit_first_and_its_refusal_commits_nothing(tmp_path):
    """The guard's own refusal of tracking files on a wip/ branch; and a stand-in guard that records its input:
    the add and the commit about to run, in the project folder, with the session's id and transcript."""
    proj = git_project(tmp_path, answers="default_branch: main\ntracking: full\n")
    write(proj, "records/STATE.md", "# State\n")
    head = git(proj, "rev-parse", "HEAD")
    launch = LAUNCH.replace("its tests, and", "the state file `records/STATE.md`, and")
    assert stop(proj, tmp_path, [user(launch), said("Done.")]) == (0, "", "")
    note = notes(proj)[-1]
    assert note.startswith(f"{RETURNED} Its files are not committed, since the git guard refused it: Refused: this "
                           "commit on the branch wip/t holds tracking files: records/STATE.md.")
    assert note.endswith(" Changed: records/STATE.md. The command: git --literal-pathspecs add -- records/STATE.md && "
                         "git --literal-pathspecs commit --only -q -m 't: the work of agent a1b2 (opus-high), brief "
                         "BRIEF_build.md' -m 'Committed at the agent'\"'\"'s return by .claude/hooks/agent_return.py: "
                         "the files on its line \"Files you write:\" that changed.\n\nBrief: work/t/briefs/"
                         "BRIEF_build.md' -- records/STATE.md")
    assert git(proj, "rev-parse", "HEAD") == head
    assert [(r["hook"], r["result"]) for r in log_rows(proj)] == [("guard_git", "refused")]
    seen = tmp_path / "guard_input.json"
    (proj / ".claude/hooks/guard_git.py").write_text(
        f"import pathlib, sys\npathlib.Path({str(seen)!r}).write_text(sys.stdin.read())\n"
        "print('Refused: planted.', file=sys.stderr)\nsys.exit(2)\n", encoding="utf-8")
    write(proj, "src/parser.py", "new\n")
    assert stop(proj, tmp_path, [user(LAUNCH), said("Done.")]) == (0, "", "")
    assert "Its files are not committed, since the git guard refused it: Refused: planted. Changed: src/parser.py." \
        in notes(proj)[-1]
    given = json.loads(seen.read_text(encoding="utf-8"))
    assert (given["cwd"], given["session_id"], given["transcript_path"]) == (
        str(proj), hook_input.SESSION, str(tmp_path / "session.jsonl"))
    assert given["tool_input"]["command"].startswith("git --literal-pathspecs add -- src/parser.py && git "
                                                     "--literal-pathspecs commit --only -q -m ")
    (proj / ".claude/hooks/guard_git.py").unlink()
    code, out, err = stop(proj, tmp_path, [user(LAUNCH), said("Done.")])
    assert (code, out, err) == (0, "", "agent_return: skipped its check: the agent's files are not committed: the git "
                                       "guard, .claude/hooks/guard_git.py, is missing.\n")
    assert "Its files are not committed, since the git guard, .claude/hooks/guard_git.py, is missing, and the hook " \
           "commits nothing unchecked." in notes(proj)[-1]
    assert log_rows(proj)[-1]["check"] == ("the agent's files are not committed: the git guard, "
                                           ".claude/hooks/guard_git.py, is missing")
    assert git(proj, "rev-parse", "HEAD") == head


def test_a_failing_git_command_is_not_tried_again_and_is_a_skip_with_a_note(tmp_path):
    proj = git_project(tmp_path)
    runs = tmp_path / "pre_commit_runs"
    hook = proj / ".git/hooks/pre-commit"
    hook.write_text(f"#!/bin/sh\necho run >> '{runs}'\necho planted >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    write(proj, "src/parser.py", "new\n")
    head = git(proj, "rev-parse", "HEAD")
    code, out, err = stop(proj, tmp_path, [user(LAUNCH), said("Done.")])
    assert (code, out) == (0, "") and "agent_return: skipped its check: the agent's files are not committed: git " \
        "--literal-pathspecs commit --only -q -m" in err
    note = notes(proj)[-1]
    assert "Its files are not committed: git --literal-pathspecs commit --only -q -m " in note
    assert "-- src/parser.py failed (planted), and the hook does not try again. Changed: src/parser.py. The command: " \
           "git --literal-pathspecs add -- src/parser.py && git" in note
    assert runs.read_text(encoding="utf-8") == "run\n" and git(proj, "rev-parse", "HEAD") == head
    assert [r["result"] for r in log_rows(proj)] == ["skipped"]


SECOND = "work/t/reports/BUILD_parser_r2.md"


def resumed(proj, tmp_path, resume):
    """A builder that returned once, committed, then was resumed with `resume` and changed the parser and wrote
    SECOND: (the files of the last commit, git status after its second return)."""
    write(proj, "src/parser.py", "new\n")
    write(proj, REPORT)
    rows = [user(LAUNCH), *handed_back()]
    assert stop(proj, tmp_path, rows, mode="auto") == (0, "", "")
    assert sorted(last_commit(proj)[1]) == ["src/parser.py", REPORT]
    write(proj, "src/parser.py", "newer\n")
    write(proj, SECOND, "# Report of the correction round\n")
    rows += [user(resume), *handed_back("The round's report.")]
    assert stop(proj, tmp_path, rows, mode="auto")[0] == 0
    return sorted(last_commit(proj)[1]), git(proj, "status", "--porcelain", "--untracked-files=all")


def test_a_resumed_builder_s_new_report_on_its_resume_s_files_line_is_committed_and_checked(tmp_path):
    """A fault a project met (the hook committed a resumed builder's files and left its report untracked): the
    resume's line counts with the launch's, and its report is the one due."""
    proj = git_project(tmp_path)
    files, status = resumed(proj, tmp_path, f"Fix finding 2 of the check.\nFiles you write: src/parser.py, {SECOND}")
    assert (files, status) == (["src/parser.py", SECOND], "")
    assert notes(proj)[-1].startswith(f"Agent a1b2 returned ({BRIEF}). File its report {SECOND} (python3 ")
    rows = [user(LAUNCH), *handed_back(), user(f"Again.\nFiles you write: {SECOND}")]
    checks(proj, gate=f"PH {SECOND}: a placeholder")
    reason = denial(hand_back(proj, tmp_path, rows=rows)[1])
    assert SECOND in reason and REPORT not in reason


def test_a_new_report_no_files_line_names_is_left_out_and_named_in_the_note(tmp_path):
    """The resume gives the new name in its text alone: the hook cannot tell it from another agent's file, so it
    commits the files of the launch's line and names the new file in the note."""
    proj = git_project(tmp_path)
    files, status = resumed(proj, tmp_path, f"Fix finding 2; write the round's report as {SECOND}.")
    assert (files, status) == (["src/parser.py"], f"?? {SECOND}\n")
    assert notes(proj)[-1].endswith(f"src/parser.py. Not committed, as no line \"Files you write:\" of the messages "
                                    f"sent to it names them: {SECOND}, new in the folder of its reports. Find who "
                                    "wrote each; a resume names the files it has the agent write on a line of its own "
                                    "(the skill coordinator, section 7, item 2).")


def test_a_resume_that_names_the_brief_without_a_files_line_keeps_the_launch_s_line(tmp_path):
    """Before, the latest message that names the brief was read alone: with no line of its own, nothing was
    committed and no note was queued, only a skip."""
    proj = git_project(tmp_path)
    write(proj, "src/parser.py", "new\n")
    write(proj, REPORT)
    rows = [user(LAUNCH), *handed_back()]
    assert stop(proj, tmp_path, rows, mode="auto") == (0, "", "")
    write(proj, "src/parser.py", "newer\n")
    write(proj, REPORT, "# Report, after the correction round\n")
    rows += [user(f"A correction round of {BRIEF}: fix finding 2, then update your report."), *handed_back()]
    assert stop(proj, tmp_path, rows, mode="auto") == (0, "", "")
    assert sorted(last_commit(proj)[1]) == ["src/parser.py", REPORT] and git(proj, "status", "--porcelain") == ""
    assert notes(proj)[-1].startswith(f"Agent a1b2 returned ({BRIEF}). File its report {REPORT} (python3 ")
    assert log_rows(proj) == []


def test_a_saved_plan_on_the_files_line_stands_for_its_writes_for_the_brief(tmp_path):
    """The plan's entry for the brief lists a folder and the report; the entry of another brief is not read, and
    the plan itself, which the agent does not write, is not committed."""
    proj = git_project(tmp_path)
    plan = {"agents": [{"brief": BRIEF, "writes": ["src/", REPORT]},
                       {"brief": "work/t/briefs/BRIEF_other.md", "writes": ["other.md"]}]}
    write(proj, "work/t/PLAN_t.json", json.dumps(plan))
    git(proj, "add", "work/t/PLAN_t.json")
    git(proj, "commit", "-qm", "the plan")
    launch = LAUNCH.replace("the parser `src/parser.py`, its tests, and", "the files of this agent in "
                            "work/t/PLAN_t.json (field writes), and")
    write(proj, "src/parser.py", "new\n")
    write(proj, "src/lexer.py", "new\n")
    write(proj, "other.md", "another agent's\n")
    write(proj, "work/t/PLAN_t.json", json.dumps(plan, indent=1))
    write(proj, REPORT)
    assert stop(proj, tmp_path, [user(launch), said("Done.")]) == (0, "", "")
    assert sorted(last_commit(proj)[1]) == ["src/lexer.py", "src/parser.py", REPORT]
    assert git(proj, "status", "--porcelain").splitlines() == [" M work/t/PLAN_t.json", "?? other.md"]
    write(proj, "work/t/PLAN_t.json", json.dumps({"agents": []}))
    write(proj, "src/parser.py", "newer\n")
    write(proj, REPORT, "# Report, again\n")
    code, out, err = stop(proj, tmp_path, [user(launch), said("Done.")])
    assert last_commit(proj)[1] == [REPORT], "only the report: the plan names the brief no more"
    assert f"agent_return: skipped its check: no entry of the saved plan work/t/PLAN_t.json names the brief {BRIEF}" \
        in err


def test_the_note_asks_for_the_runner_where_the_list_names_a_command(tmp_path):
    proj = setup(tmp_path)
    write(proj, REPORT)
    rows = [user(LAUNCH), said("Done.")]
    listed = proj / "tools/suite.json"
    listed.write_text(json.dumps({"commands": ["python3 -m pytest -q"]}), encoding="utf-8")
    assert stop(proj, tmp_path, rows) == (0, "", "")
    runner = ("Run the suite on this content now, as a tracked background task of the session with a time limit "
              "of 2 hours: python3 tools/run_suite.py (with --background, detached, for a run past 2 hours or a tool "
              "without tracked tasks); it passes before a merge into {}.")
    assert notes(proj)[-1] == f"{RETURNED} {runner.format('the default branch')}"
    (proj / ".copier-answers.yml").write_text("default_branch: trunk\n", encoding="utf-8")
    assert stop(proj, tmp_path, rows) == (0, "", "")
    assert notes(proj)[-1] == f"{RETURNED} {runner.format('trunk')}"
    listed.write_text("{not json", encoding="utf-8")
    assert stop(proj, tmp_path, rows) == (0, "", "")
    assert notes(proj)[-1].startswith(f"{RETURNED} The list of the suite's commands cannot be read (tools/suite.json "
                                      "is not JSON (")
    listed.write_text(json.dumps({"commands": []}), encoding="utf-8")
    assert stop(proj, tmp_path, rows) == (0, "", "")
    assert notes(proj)[-1] == RETURNED and log_rows(proj) == []
    listed.write_text(json.dumps({"commands": ["python3 -m pytest -q"]}), encoding="utf-8")
    (proj / "tools/suite_record.py").unlink()
    code, out, err = stop(proj, tmp_path, rows)
    assert notes(proj)[-1] == RETURNED
    assert "agent_return: skipped its check: the note does not ask for the suite's run: tools/suite_record.py is " \
           "missing" in err and [r["result"] for r in log_rows(proj)] == ["skipped"]


def test_the_runner_line_follows_the_commit(tmp_path):
    proj = git_project(tmp_path, answers="default_branch: main\n")
    (proj / "tools/suite.json").write_text(json.dumps({"commands": ["python3 -m pytest -q"]}), encoding="utf-8")
    write(proj, "src/parser.py", "new\n")
    assert stop(proj, tmp_path, [user(LAUNCH), said("Done.")]) == (0, "", "")
    sha = git(proj, "rev-parse", "--short", "HEAD").strip()
    assert notes(proj)[-1] == (f"{RETURNED} Its files are committed on wip/t, {sha}: src/parser.py. Run the suite on "
                               "this content now, as a tracked background task of the session with a time limit "
                               "of 2 hours: python3 tools/run_suite.py (with --background, detached, for a run past 2 "
                               "hours or a tool without tracked tasks); it passes before a merge into main.")
