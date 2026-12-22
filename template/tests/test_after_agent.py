"""Tests of .claude/hooks/after_agent.py: after a launch, the hook writes the launch into the job
record of the brief's task, and shows the notes queued by the hook at an agent's stop.
project() builds the project these tests and tests/test_agent_return.py use."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
BRIEF = "work/t/briefs/BRIEF_build.md"
JOB = "work/t/JOB_t.md"


def project(tmp_path, hooks=("after_agent.py",),
            tools=("job_record.py", "project_paths.py", "hook_log.py", "check_agent_types.py")):
    """A project with the hooks and tools named, a job record and a brief."""
    proj = tmp_path / "proj"
    for name in hooks:
        (proj / ".claude" / "hooks").mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / ".claude" / "hooks" / name, proj / ".claude" / "hooks" / name)
    for name in tools:
        (proj / "tools").mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    (proj / "work" / "t" / "briefs").mkdir(parents=True)
    (proj / JOB).write_text("# Job t\n\n### 2026-12-01 - Session 1: planned\n\nThe plan.\n", encoding="utf-8")
    (proj / BRIEF).write_text("# Brief: build the parser\n\nYour report: work/t/reports/BUILD_parser.md.\n",
                              encoding="utf-8")
    return proj


def run(proj, hook, data):
    r = subprocess.run([sys.executable, str(proj / ".claude" / "hooks" / hook)], input=json.dumps(data),
                       capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


PROMPT = (f"Carry out the brief {BRIEF}. Commit: 1234abc. Agent type: opus-high.\n"
          "Scratch folder: /tmp/s/agent1\nYour report is work/t/reports/BUILD_parser.md.")


def launch(proj, status="async_launched", prompt=PROMPT, kind="opus-high", **extra):
    return run(proj, "after_agent.py", {
        "session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "Agent",
        "tool_input": {"prompt": prompt, "subagent_type": kind, "description": "build"},
        "tool_response": {"status": status, "agentId": "a1b2"}, **extra})


def test_a_launch_is_written_into_the_job_record(tmp_path):
    proj = project(tmp_path)
    code, out, err = launch(proj)
    assert code == 0 and err == ""
    text = (proj / JOB).read_text(encoding="utf-8")
    assert text.startswith("# Job t\n\n### 2026-12-01 - Session 1: planned\n\nThe plan.\n"), "added to, not rewritten"
    assert "- Agent launched, written by a hook\n" in text
    assert "- Agent a1b2, type `opus-high`, in the background." in text
    assert f"- Brief: `{BRIEF}`; commit: 1234abc; scratch folder: `/tmp/s/agent1`." in text
    assert "- Report due: `work/t/reports/BUILD_parser.md`." in text
    note = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "The launch is written in the job record work/t/JOB_t.md" in note


def test_the_report_due_comes_from_the_brief_when_the_message_names_none(tmp_path):
    proj = project(tmp_path)
    launch(proj, prompt=f"Carry out the brief {BRIEF}.", status="completed")
    text = (proj / JOB).read_text(encoding="utf-8")
    assert "in the foreground" in text and "- Report due: `work/t/reports/BUILD_parser.md`." in text


def test_a_launch_with_no_brief_or_inside_an_agent_writes_nothing(tmp_path):
    proj = project(tmp_path)
    before = (proj / JOB).read_text(encoding="utf-8")
    assert launch(proj, prompt="Look at the parser.") == (0, "", "")
    assert launch(proj, agent_id="x1")[1] == ""
    assert (proj / JOB).read_text(encoding="utf-8") == before


def test_a_brief_whose_task_has_no_job_record_is_a_logged_skip(tmp_path):
    """The launch is written nowhere: the hook says so and logs a skip (tools/hook_log.py, skipped())."""
    proj = project(tmp_path)
    (proj / JOB).unlink()
    code, out, err = launch(proj)
    assert (code, out) == (0, "")
    assert f"after_agent: skipped its check: the task t of the brief {BRIEF} has no job record, so the launch is " \
           "not written." in err
    rows = [json.loads(x) for x in (proj / ".claude/state/hook_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(x["hook"], x["result"], x["act"]) for x in rows] == [("after_agent", "skipped", "Agent opus-high")]


def test_the_notes_of_returned_agents_are_shown_once(tmp_path):
    proj = project(tmp_path)
    sys.path.insert(0, str(proj / "tools"))
    try:
        import job_record
        job_record.add_note("s1", "Agent a0 returned: file its report.", proj)
    finally:
        sys.path.pop(0)
    code, out, err = launch(proj, prompt="Look at the parser.")
    assert "Agent a0 returned: file its report." in json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert launch(proj, prompt="Look at the parser.")[1] == ""


def test_a_broken_input_is_a_fault_logged_and_said(tmp_path):
    """Its own error after a tool: a "fault" line in the hooks' log, its error said, and PostToolUse's code
    (report 3, finding 8). The input is cut short, so that its session id can still be read."""
    proj = project(tmp_path)
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_agent.py")],
                       input='{"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "Ag',
                       capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (2, "")
    assert "after_agent: the hook itself failed (JSONDecodeError" in r.stderr
    rows = [json.loads(x) for x in (proj / ".claude/state/hook_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(x["hook"], x["result"], x["session"]) for x in rows] == [("after_agent", "fault", "s1")]


@pytest.mark.parametrize("raw, event", hook_input.not_objects("PostToolUse", "Agent"))
def test_an_input_that_is_not_an_object_is_a_fault(tmp_path, raw, event):
    """The build verifier's finding 1: such an input went by in silence. It is the hook's own fault: said, a
    "fault" row where the input names its session, and PostToolUse's code, 2, which is also its code when the
    input names no event."""
    proj = project(tmp_path)
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_agent.py")], input=raw, capture_output=True,
                       text=True)
    assert "after_agent: the hook itself failed (ValueError: the hook's input is not a JSON object)" in r.stderr
    assert (r.returncode, r.stdout) == (2, "")
    log = proj / ".claude/state/hook_log.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    assert [(x["hook"], x["result"], x["session"]) for x in rows] == \
        ([("after_agent", "fault", hook_input.SESSION)] if event else [])


def session(proj, tracking="full"):
    """A session's record that the start script found: the marker points at it."""
    shutil.copy(ROOT / "tools" / "start.py", proj / "tools" / "start.py")
    (proj / ".copier-answers.yml").write_text(f"tracking: {tracking}\n", encoding="utf-8")
    record = proj / "records" / "sessions" / "SESSION_2026-12-07.md"
    record.parent.mkdir(parents=True)
    record.write_text("# Session 2026-12-07\n\n## Seating\n\n- Session id: s1.\n", encoding="utf-8")
    state = proj / ".claude" / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "start_s1.json").write_text(json.dumps({"started": 0, "record": str(record)}), encoding="utf-8")
    return record


@pytest.mark.parametrize("kind", ["web-fetch", "claude-code-guide"])
def test_a_read_only_agent_s_launch_is_noted_in_the_session_record_not_the_job_record(tmp_path, kind):
    proj = project(tmp_path)
    record = session(proj)
    job = (proj / JOB).read_text(encoding="utf-8")
    prompt = f"Read https://example.com/docs/hooks. (and {BRIEF}) Quote the passage on the Stop event."
    assert launch(proj, prompt=prompt, kind=kind)[0] == 0
    assert launch(proj, prompt="Read https://example.com/a and https://example.com/b", kind=kind)[0] == 0
    assert (proj / JOB).read_text(encoding="utf-8") == job, "no job record entry"
    text = record.read_text(encoding="utf-8")
    assert text.startswith("# Session 2026-12-07\n\n## Seating\n\n- Session id: s1.\n"), "added to"
    assert text.count("## Read by Claude Code's read-only agents\n") == 1
    lines = [x for x in text.splitlines() if x.startswith("- ") and f"`{kind}`" in x]
    assert len(lines) == 2
    assert lines[0].endswith(f", `{kind}`, agent a1b2: build; addresses: https://example.com/docs/hooks.")
    assert lines[1].endswith("addresses: https://example.com/a, https://example.com/b.")


def test_a_read_only_launch_writes_nothing_with_light_tracking_or_inside_an_agent(tmp_path):
    proj = project(tmp_path)
    record = session(proj, tracking="light")
    before = record.read_text(encoding="utf-8")
    assert launch(proj, prompt="Read https://example.com/x", kind="web-fetch") == (0, "", "")
    assert record.read_text(encoding="utf-8") == before
    (proj / ".copier-answers.yml").write_text("tracking: full\n", encoding="utf-8")
    assert launch(proj, prompt="Read https://example.com/x", kind="web-fetch", agent_id="x1") == (0, "", "")
    assert record.read_text(encoding="utf-8") == before
