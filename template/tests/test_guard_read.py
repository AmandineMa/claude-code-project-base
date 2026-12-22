"""Tests of .claude/hooks/guard_read.py: inside a reader agent, a Read of another report, another
brief, a job record, the owner's remarks list or a source of its document is refused, unless its
brief names it; any other agent and the main session pass. A transcript or a brief it cannot
read lets the read go, a skip said and read back from the hooks' log. The agent's transcript is
laid out as Claude Code keeps it (not documented): the session's transcript, and beside it
<session>/subagents/agent-<id>.jsonl. The input is the page's (tests/hook_input.py)."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402
import list_owner_remarks  # noqa: E402

W = "work"  # the public layout, which tests/conftest.py pins for every test (the hook's work folder)
PLAN = {"agents": [
    {"brief": f"{W}/t/briefs/BRIEF_write.md", "role": "writer", "made_from": [f"{W}/t/long.md"]},
    {"brief": f"{W}/t/briefs/BRIEF_check.md", "role": "verifier"},
    {"brief": f"{W}/t/briefs/BRIEF_read.md", "role": "reader"}]}


def project(tmp_path, plan=True, title="# Brief: the reader review of the summary"):
    p = tmp_path / "proj"
    (p / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / ".claude/hooks/guard_read.py", p / ".claude/hooks/guard_read.py")
    (p / "tools").mkdir()
    for name in ("project_paths.py", "job_record.py", "transcript.py", "list_owner_remarks.py", "hook_log.py"):
        shutil.copy(ROOT / "tools" / name, p / "tools" / name)
    files = {f"{W}/t/briefs/BRIEF_read.md": f"{title}\n\nRead `{W}/t/summary.md`. Write `{W}/t/reports/READ_summary.md`.\n",
             f"{W}/t/briefs/BRIEF_check.md": "# Brief: the check\n\nRead everything.\n",
             f"{W}/t/briefs/BRIEF_write.md": "# Brief: the writer\n",
             f"{W}/t/summary.md": "# Summary\n", f"{W}/t/long.md": "# The long report\n",
             f"{W}/t/JOB_t.md": "# Job\n", f"{W}/t/reports/VERIFY_summary.md": "# Check\n",
             f"{W}/t/reports/READ_summary.md": "# Read\n", "remarks.md": list_owner_remarks.FIRST_LINE + "\n\nItems.\n",
             "README.md": "# Readme\n"}
    if plan:
        files[f"{W}/t/PLAN_t.json"] = json.dumps(PLAN)
    for rel, text in files.items():
        (p / rel).parent.mkdir(parents=True, exist_ok=True)
        (p / rel).write_text(text, encoding="utf-8")
    return p


def launched(tmp_path, brief, agent="a1"):
    session = tmp_path / "transcripts" / "sess.jsonl"
    (session.parent / "sess" / "subagents").mkdir(parents=True, exist_ok=True)
    session.write_text("", encoding="utf-8")
    row = {"type": "user", "message": {"role": "user", "content": f"Carry out the brief `{brief}`."}}
    (session.parent / "sess" / "subagents" / f"agent-{agent}.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    return session


def read(p, rel, transcript, agent="a1"):
    data = hook_input.pre_tool_use("Read", {"file_path": str(p / rel)}, transcript=transcript, cwd=p)
    if agent:
        data.update(agent_id=agent, agent_type="opus-high")
    r = subprocess.run([sys.executable, str(p / ".claude/hooks/guard_read.py")], input=json.dumps(data),
                       capture_output=True, text=True)
    return r.returncode, r.stderr


@pytest.mark.parametrize("rel, kind", [(f"{W}/t/reports/VERIFY_summary.md", "a report other than your own"),
                                       (f"{W}/t/briefs/BRIEF_write.md", "another agent's brief"),
                                       (f"{W}/t/JOB_t.md", "a job record"),
                                       (f"{W}/t/long.md", "a source the document was made from"),
                                       ("remarks.md", "the owner's remarks list")])
def test_a_reader_is_refused_what_its_brief_does_not_give(tmp_path, rel, kind):
    p = project(tmp_path)
    code, err = read(p, rel, launched(tmp_path, f"{W}/t/briefs/BRIEF_read.md"))
    assert code == 2 and kind in err and "the skill verification, section 5" in err
    assert (p / ".claude/state/hook_log.jsonl").is_file()


@pytest.mark.parametrize("rel", [f"{W}/t/summary.md", f"{W}/t/reports/READ_summary.md", f"{W}/t/briefs/BRIEF_read.md",
                                 "README.md"])
def test_a_reader_reads_what_its_brief_gives_and_any_other_file(tmp_path, rel):
    p = project(tmp_path)
    assert read(p, rel, launched(tmp_path, f"{W}/t/briefs/BRIEF_read.md")) == (0, "")


def log_rows(p):
    path = p / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def test_another_agent_and_the_main_session_pass(tmp_path):
    p = project(tmp_path)
    job = f"{W}/t/JOB_t.md"
    assert read(p, job, launched(tmp_path, f"{W}/t/briefs/BRIEF_check.md")) == (0, "")
    assert read(p, job, launched(tmp_path, f"{W}/t/briefs/BRIEF_read.md"), agent=None) == (0, "")
    assert log_rows(p) == []


def test_a_transcript_or_a_brief_it_cannot_read_is_a_logged_skip(tmp_path):
    p = project(tmp_path)
    job = f"{W}/t/JOB_t.md"
    code, err = read(p, job, tmp_path / "nowhere.jsonl")
    assert code == 0 and "guard_read: skipped its check: the agent's launch message could not be read from" in err
    (p / f"{W}/t/briefs/BRIEF_read.md").unlink()
    code, err = read(p, job, launched(tmp_path, f"{W}/t/briefs/BRIEF_read.md"))
    assert code == 0 and f"guard_read: skipped its check: the agent's brief {W}/t/briefs/BRIEF_read.md could not " \
                         "be read (FileNotFoundError), so the read is not checked." in err
    assert [(r["hook"], r["result"], r["session"]) for r in log_rows(p)] == \
        [("guard_read", "skipped", hook_input.SESSION)] * 2


def test_its_own_error_refuses_the_read_and_is_logged(tmp_path):
    """A planted error in the helper it loads first, job_record.py: the read is refused (PreToolUse's code 2),
    the error said and a "fault" line logged."""
    p = project(tmp_path)
    (p / "tools/job_record.py").write_text("raise RuntimeError('planted')\n", encoding="utf-8")
    code, err = read(p, "README.md", launched(tmp_path, f"{W}/t/briefs/BRIEF_read.md"))
    assert code == 2 and "guard_read: the hook itself failed (RuntimeError: planted)" in err
    assert [(r["result"], r["check"]) for r in log_rows(p)] == [("fault", "RuntimeError: planted")]


@pytest.mark.parametrize("raw, event", hook_input.not_objects("PreToolUse", "Read"))
def test_an_input_that_is_not_an_object_is_a_fault(tmp_path, raw, event):
    """The build verifier's finding 1: such an input went by in silence. It is the hook's own fault: said, a
    "fault" row where the input names its session, and PreToolUse's code, 2, which is also its code when the
    input names no event."""
    p = project(tmp_path)
    r = subprocess.run([sys.executable, str(p / ".claude/hooks/guard_read.py")], input=raw, capture_output=True,
                       text=True)
    assert "guard_read: the hook itself failed (ValueError: the hook's input is not a JSON object)" in r.stderr
    assert (r.returncode, r.stdout) == (2, "")
    assert [(x["hook"], x["result"], x["session"]) for x in log_rows(p)] == \
        ([("guard_read", "fault", hook_input.SESSION)] if event else [])


def test_without_a_plan_the_brief_s_title_says_reader(tmp_path):
    p = project(tmp_path, plan=False)
    assert read(p, f"{W}/t/JOB_t.md", launched(tmp_path, f"{W}/t/briefs/BRIEF_read.md"))[0] == 2
    p2 = project(tmp_path / "b", plan=False, title="# Brief: the summary's check")
    assert read(p2, f"{W}/t/JOB_t.md", launched(tmp_path / "b", f"{W}/t/briefs/BRIEF_read.md")) == (0, "")


def test_a_reader_reads_its_own_report_under_its_work_in_progress_name(tmp_path):
    """The standing block has an agent write its report as <name>.part first (tools/project_paths.py)."""
    p = project(tmp_path)
    transcript = launched(tmp_path, f"{W}/t/briefs/BRIEF_read.md")
    assert read(p, f"{W}/t/reports/READ_summary.md.part", transcript) == (0, "")
    code, err = read(p, f"{W}/t/reports/VERIFY_summary.md.part", transcript)
    assert code == 2 and "a report other than your own" in err
