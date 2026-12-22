"""Tests of tools/job_record.py: which job record a brief, a card or a session gives, entries
added at the end without changing the earlier ones, the queued notes, given once and never lost,
and the latest launch or resume message of an agent that names a brief."""
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def module(tmp_path):
    (tmp_path / "tools").mkdir()
    for name in ("job_record.py", "project_paths.py"):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    sys.path.insert(0, str(tmp_path / "tools"))
    try:
        import job_record
    finally:
        sys.path.pop(0)
    for task in ("a", "b"):
        (tmp_path / "work" / task).mkdir(parents=True)
        (tmp_path / "work" / task / f"JOB_{task}.md").write_text(f"# Job {task}\n\nFirst entry.\n", encoding="utf-8")
    return job_record


def test_the_brief_and_its_task(tmp_path):
    jr = module(tmp_path)
    assert jr.brief_of("Carry out the brief work/a/briefs/BRIEF_x.md.") == ("work/a/briefs/BRIEF_x.md", "a")
    assert jr.brief_of("No brief here.") == (None, None)
    assert jr.record_of_task("a", tmp_path) == tmp_path / "work/a/JOB_a.md"
    (tmp_path / "work/a/JOB_a_2.md").write_text("# Job a, continued\n", encoding="utf-8")
    assert jr.record_of_task("a", tmp_path) == tmp_path / "work/a/JOB_a_2.md", "the last continuation"
    (tmp_path / "work/a/JOB_a_2.md").unlink()
    assert jr.record_of_task("missing", tmp_path) is None
    assert jr.reports_named("due at work/a/reports/VERIFY_x.md and work/a/reports/VERIFY_x.md") == \
        ["work/a/reports/VERIFY_x.md"]


def test_a_report_s_full_path_keeps_its_first_slash(tmp_path):
    jr = module(tmp_path)
    for path in ("/srv/p/work/a/reports/BUILD_x.md", "~/p/work/a/reports/BUILD_x.md"):
        assert jr.reports_named(f"Files you write: {path}") == [path]
        assert jr.reports_named(f"the report `{path}`.") == [path]
    assert jr.reports_named("<clone>/work/a/reports/BUILD_x.md") == ["work/a/reports/BUILD_x.md"]


def test_an_entry_is_added_at_the_end_and_remembered(tmp_path):
    jr = module(tmp_path)
    path = tmp_path / "work/a/JOB_a.md"
    assert jr.append(path, "Agent launched", ["- one", "- two"], "s1", tmp_path)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Job a\n\nFirst entry.\n\n### ") and text.endswith("Agent launched, written by a hook\n\n- one\n- two\n")
    os.utime(tmp_path / "work/b/JOB_b.md", None)
    assert jr.current("s1", tmp_path) == path, "the record this session wrote last"
    assert jr.current("s2", tmp_path) is None, "two tasks with records, and nothing says which: no guess"
    assert not jr.append(None, "x", ["y"])


def test_a_closed_record_changed_last_is_never_chosen(tmp_path):
    """A failure the base met: the hook wrote into closed records, chosen by their file times."""
    jr = module(tmp_path)
    shutil.rmtree(tmp_path / "work/b")
    closed, opened = tmp_path / "work/a/JOB_a.md", tmp_path / "work/a/JOB_a_2.md"
    opened.write_text("# Job a, continued\n", encoding="utf-8")
    os.utime(closed, (2_000_000_000, 2_000_000_000))       # the closed record changed last
    assert jr.choose("s1", tmp_path) == (opened, "the open record of a, the one task with a job record")
    jr.remember("s1", closed, tmp_path)
    record, why = jr.choose("s1", tmp_path)
    assert record == opened and "whose closed record JOB_a.md this session wrote in last" in why
    assert jr.append(closed, "Agent launched", ["- one"], "s1", tmp_path) == opened, "written into the open record"
    assert closed.read_text(encoding="utf-8") == "# Job a\n\nFirst entry.\n"
    assert opened.read_text(encoding="utf-8").endswith("Agent launched, written by a hook\n\n- one\n")


def test_with_several_tasks_the_branch_names_the_task_or_nothing_is_chosen(tmp_path):
    jr = module(tmp_path)
    record, why = jr.choose("s1", tmp_path)
    assert record is None and "2 tasks have one (a, b): the hook does not guess" in why
    subprocess.run(["git", "init", "-q", "-b", "wip/b", str(tmp_path)], check=True)
    assert jr.choose("s1", tmp_path) == (tmp_path / "work/b/JOB_b.md",
                                         "the open record of the task the branch wip/b names")
    subprocess.run(["git", "-C", str(tmp_path), "symbolic-ref", "HEAD", "refs/heads/wip/c"], check=True)
    assert jr.choose("s1", tmp_path) == (None, "the branch wip/c names the task c, which has no job record")


def test_a_reminder_waits_for_a_hook_that_takes_reminders(tmp_path):
    jr = module(tmp_path)
    jr.add_note("s1", "end with the line on the context", tmp_path, reminder=True)
    jr.add_note("s1", "end with the line on the context", tmp_path, reminder=True)
    jr.add_note("s1", "a report came back", tmp_path)
    assert jr.take_notes("s1", tmp_path, reminders=False) == ["a report came back"]
    assert jr.take_notes("s1", tmp_path, reminders=False) == []
    assert jr.take_notes("s1", tmp_path) == ["end with the line on the context"], "queued once, given once"
    assert jr.take_notes("s1", tmp_path) == []


def test_notes_are_given_once(tmp_path):
    jr = module(tmp_path)
    jr.add_note("s1", "one", tmp_path)
    jr.add_note("s1", "two", tmp_path)
    assert jr.take_notes("s1", tmp_path) == ["one", "two"]
    assert jr.take_notes("s1", tmp_path) == []
    assert jr.quoted("a\n\nb") == ["> a", ">", "> b"]


def test_a_notes_file_that_cannot_be_read_is_set_aside_never_replaced(tmp_path, capsys):
    """Report 1, finding 12: a damaged notes file is kept under another name, and the error output says so."""
    jr = module(tmp_path)
    state = tmp_path / ".claude/state/notes_s1.json"
    state.parent.mkdir(parents=True)
    state.write_text('["one", "tw', encoding="utf-8")
    assert jr.take_notes("s1", tmp_path) == []
    aside = tmp_path / ".claude/state/notes_s1.json.damaged"
    assert aside.read_text(encoding="utf-8") == '["one", "tw' and not state.exists()
    err = capsys.readouterr().err
    assert f"job_record: the queued notes {state} could not be read (JSONDecodeError" in err
    state.write_text('{"not": "a list"}', encoding="utf-8")
    jr.add_note("s1", "three", tmp_path)
    assert (tmp_path / ".claude/state/notes_s1.json.damaged2").read_text(encoding="utf-8") == '{"not": "a list"}'
    assert jr.take_notes("s1", tmp_path) == ["three"]
    assert "set aside as notes_s1.json.damaged2" in capsys.readouterr().err


def agent_transcript(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def user(text, **extra):
    return {"type": "user", "message": {"role": "user", "content": text}, **extra}


def test_the_launch_message_is_the_latest_that_names_a_brief(tmp_path):
    """Report 3, finding 1: a resumed agent is checked against its latest brief and report. A row of the harness,
    a compaction's summary that quotes the launch, a task's notice and a tool's result are not messages."""
    jr = module(tmp_path)
    launch = "Carry out the brief work/a/briefs/BRIEF_build.md. Files you write: work/a/reports/BUILD_x.md."
    resume = "Carry out the brief work/a/briefs/BRIEF_correct.md. Files you write: work/a/reports/BUILD_xfix.md."
    rows = [user(launch), user("<system-reminder> Report through SubagentHandback. </system-reminder>", isMeta=True),
            {"type": "assistant", "message": {"stop_reason": "end_turn", "content": [{"type": "text", "text": "Done."}]}},
            user([{"type": "text", "text": resume}]),
            user("<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>"),
            user([{"type": "tool_result", "tool_use_id": "c1", "content": "see work/b/briefs/BRIEF_other.md"}]),
            user(f"This session is being continued. {launch}", isCompactSummary=True)]
    path = agent_transcript(tmp_path / "agent-a1.jsonl", rows)
    assert jr.launch_message(path) == resume
    assert jr.messages(path)[0] == launch and len(jr.messages(path)) == 2
    assert jr.launch_message(agent_transcript(tmp_path / "agent-a2.jsonl", [user("Search the web."), user("Go on.")])) \
        == "Search the web.", "no message names a brief: the launch"
    assert jr.launch_message(tmp_path / "missing.jsonl") == ""


def test_a_launch_message_path_under_the_home_folder_is_read(tmp_path, monkeypatch):
    """Report 3, finding 11: the hooks page gives "agent_transcript_path" as "~/.claude/projects/..."."""
    jr = module(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    agent_transcript(tmp_path / "agent-a1.jsonl", [user("Carry out the brief work/a/briefs/BRIEF_build.md.")])
    assert jr.brief_of(jr.launch_message("~/agent-a1.jsonl")) == ("work/a/briefs/BRIEF_build.md", "a")
