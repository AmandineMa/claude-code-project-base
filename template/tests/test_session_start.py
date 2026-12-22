"""Tests of .claude/hooks/session_start.py: the start notice on startup and after a summary, the notice on long
text between two cards after a restart or a summary, for Claude and shown to the owner, the
agent-type check on startup and resume, at a resume what a restart stopped (an agent of the session
still reading as running, a run of the suite whose marker is stale), and the leave to push in a cloud session. Its own error
is a fault (exit 1, the session starts), and a part of the start it cannot do is a skip; each is
read back from the hooks' log (tools/hook_log.py).

The tests run the hook with CLAUDE_CODE_REMOTE removed from its environment, unless a test sets it:
the suite may itself run in a cloud session."""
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
HOOK = ROOT / ".claude" / "hooks" / "session_start.py"
LONG_TEXT = ("After a restart or a summary, long text you write between two cards may not reach the owner whole: it "
             "has reached them cut to a short summary, or after the card. End a turn with what the owner needs before "
             "a card, as its last message, and put the card in the next turn (the skill coordinator, section 2.2, "
             "entry 1).")


def project(tmp_path, files=None):
    """A copy of the hook in a project of its own, with the given files."""
    dest = tmp_path / ".claude" / "hooks" / "session_start.py"
    dest.parent.mkdir(parents=True)
    shutil.copy(HOOK, dest)
    (tmp_path / "tools").mkdir()
    for name in ("project_paths.py", "hook_log.py"):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    for rel, text in (files or {}).items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return dest


def run_full(hook, payload, remote=None, shown=None):
    """(exit code, the lines for Claude, the error output). On a resume and after a summary the hook prints one JSON
    object: its lines are its additionalContext, with the notice on long text (LONG_TEXT) left out, and the
    notice shown to the owner is put in the list `shown`, when given."""
    data = payload if isinstance(payload, str) else json.dumps(payload)
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_REMOTE"}
    if remote is not None:
        env["CLAUDE_CODE_REMOTE"] = remote
    r = subprocess.run([sys.executable, str(hook)], input=data, capture_output=True, text=True, env=env)
    out = r.stdout.strip()
    if out.startswith("{"):
        whole = json.loads(out)
        assert set(whole) == {"systemMessage", "hookSpecificOutput"}, whole
        assert whole["hookSpecificOutput"]["hookEventName"] == "SessionStart"
        context = whole["hookSpecificOutput"]["additionalContext"].splitlines()
        assert context.count(LONG_TEXT) == 1, context
        out = "\n".join(x for x in context if x != LONG_TEXT)
        if shown is not None:
            shown.append(whole["systemMessage"])
    return r.returncode, out, r.stderr


def run(hook, payload, remote=None):
    return run_full(hook, payload, remote)[:2]


def log_rows(root):
    path = root / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


STATE = "# State of record\n\nRecord state: 2026-01-01 - Next, first: review the plan.\n\nMore.\n"
TODO = "# To do\n\nNext session: finish the import.\n\n| Item | State |\n"


def test_compact_prints_one_line(tmp_path):
    code, out = run(project(tmp_path), {"hook_event_name": "SessionStart", "source": "compact"})
    assert code == 0
    assert len(out.splitlines()) == 1
    assert "summarised" in out and "records" in out and "owner" in out


def test_startup_prints_the_state_line(tmp_path):
    hook = project(tmp_path, {"records/STATE.md": STATE, "TODO.md": TODO})
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "startup"})
    assert code == 0
    assert out == "State: Record state: 2026-01-01 - Next, first: review the plan."


def test_startup_falls_back_to_todo(tmp_path):
    hook = project(tmp_path, {"TODO.md": TODO})
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "startup"})
    assert (code, out) == (0, "State: Next session: finish the import.")


def test_startup_without_records_is_silent(tmp_path):
    assert run(project(tmp_path), {"hook_event_name": "SessionStart", "source": "startup"}) == (0, "")


def test_other_sources_are_silent(tmp_path):
    hook = project(tmp_path, {"records/STATE.md": STATE})
    for source in ("resume", "clear", "fork"):
        assert run(hook, {"hook_event_name": "SessionStart", "source": source}) == (0, "")


@pytest.mark.parametrize("source", ["resume", "compact"])
def test_after_a_restart_or_a_summary_the_notice_on_long_text_goes_to_claude_and_to_the_owner(tmp_path, source):
    """The owner's ruling: the start hook says, after a restart or a summary, that long text between two cards may
    not reach them whole, and shows it to them directly ("systemMessage", Claude Code's hooks page)."""
    shown = []
    code, out, err = run_full(project(tmp_path), {"hook_event_name": "SessionStart", "source": source,
                                                  "session_id": "s1"}, remote="true", shown=shown)
    assert code == 0 and err == "" and out.startswith("Hooks: on.") and "standing leave to push" in out
    assert len(shown) == 1 and "long text Claude writes between two question cards may not reach you whole" in \
        shown[0] and "ask Claude to give it again" in shown[0]


@pytest.mark.parametrize("source", ["startup", "clear", "fork"])
def test_other_starts_give_no_notice_on_long_text(tmp_path, source):
    code, out, err = run_full(project(tmp_path), {"hook_event_name": "SessionStart", "source": source,
                                                  "session_id": "s1"})
    assert code == 0 and not out.startswith("{") and "long text" not in out


def test_a_broken_input_is_a_fault_and_the_session_starts(tmp_path):
    """Its own error at the start: exit 1 (the session starts, with a notice), the error said, and a "fault"
    line where the cut input still gives its session id (report 3, finding 8)."""
    hook = project(tmp_path)
    code, out, err = run_full(hook, '{"session_id": "s1", "hook_event_name": "SessionStart", "sour')
    assert (code, out) == (1, "") and "session_start: the hook itself failed (JSONDecodeError" in err
    code, out, err = run_full(hook, "[1, 2]")
    assert (code, out) == (1, "") and "session_start: the hook itself failed (ValueError: the hook's input is not a " \
                                      "JSON object)" in err
    assert [(r["hook"], r["result"], r["session"]) for r in log_rows(tmp_path)] == [("session_start", "fault", "s1")]


def test_a_marker_or_a_record_it_cannot_write_is_a_logged_skip(tmp_path):
    hook = project(tmp_path)
    state = tmp_path / ".claude" / "state"
    state.mkdir(parents=True)
    (state / f"hooks_on_{hook_input.SESSION}").symlink_to(tmp_path / "missing" / "marker")
    (state / f"skills_{hook_input.SESSION}.json").mkdir()
    code, out, err = run_full(hook, hook_input.session_start(source="compact", cwd=tmp_path))
    assert code == 0 and not out.startswith("Hooks: on.") and "summarised" in out
    assert f"session_start: skipped its check: the marker .claude/state/hooks_on_{hook_input.SESSION} could not be " \
           "written (FileNotFoundError" in err
    assert "session_start: skipped its check: the skill guard's record could not be emptied after the summary " \
           "(IsADirectoryError" in err
    assert [(r["hook"], r["result"]) for r in log_rows(tmp_path)] == [("session_start", "skipped")] * 2


def test_registered_for_every_start():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    groups = [g for g in hooks["SessionStart"] if any("session_start.py" in h["command"] for h in g["hooks"])]
    assert len(groups) == 1 and groups[0].get("matcher", "") in ("", "*")


SID = "0a1b2c3d-4e5f-6789-abcd-ef0123456789"


def test_every_source_writes_the_marker_and_says_hooks_on(tmp_path):
    hook = project(tmp_path, {"records/STATE.md": STATE})
    for source in ("startup", "resume", "clear", "compact", "fork"):
        sid = f"{SID}-{source}"
        code, out = run(hook, {"hook_event_name": "SessionStart", "source": source, "session_id": sid})
        assert code == 0 and out.splitlines()[0].startswith("Hooks: on.")
        assert (tmp_path / ".claude" / "state" / f"hooks_on_{sid}").is_file(), source


def test_startup_with_a_session_prints_the_marker_line_then_the_state(tmp_path):
    hook = project(tmp_path, {"records/STATE.md": STATE})
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "startup", "session_id": SID})
    assert out.splitlines()[1] == "State: Record state: 2026-01-01 - Next, first: review the plan."


def test_a_session_id_that_is_not_plain_gets_no_marker(tmp_path):
    hook = project(tmp_path)
    for sid in ("../../escape", "a/b", "", 42):
        code, out = run(hook, {"hook_event_name": "SessionStart", "source": "resume", "session_id": sid})
        assert (code, out) == (0, "")
    assert not (tmp_path / ".claude" / "state").exists() or not any((tmp_path / ".claude" / "state").iterdir())


def test_old_markers_are_removed(tmp_path):
    hook = project(tmp_path)
    folder = tmp_path / ".claude" / "state"
    folder.mkdir(parents=True)
    old, recent = folder / "hooks_on_old", folder / "hooks_on_recent"
    old.touch()
    recent.touch()
    os.utime(old, (1, 1))
    run(hook, {"hook_event_name": "SessionStart", "source": "startup", "session_id": SID})
    assert not old.exists() and recent.exists() and (folder / f"hooks_on_{SID}").exists()


def test_the_marker_folder_is_gitignored():
    assert ".claude/state/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_startup_on_a_wip_branch_warns_the_line_may_be_stale(tmp_path):
    hook = project(tmp_path, {"records/STATE.md": STATE})
    git = ["git", "-C", str(tmp_path)]
    subprocess.run(git + ["init", "-q", "-b", "wip/demo"], check=True)
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "startup"})
    assert code == 0
    assert out.startswith("State (read on branch wip/demo, may be stale")
    assert out.endswith("Record state: 2026-01-01 - Next, first: review the plan.")


def test_with_a_private_folder_startup_reads_its_state_files_only(tmp_path, monkeypatch):
    """The private folder's to-do file is read; the root's TODO.md is the public project's own."""
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    hook = project(tmp_path, {"TODO.md": TODO})
    assert run(hook, {"hook_event_name": "SessionStart", "source": "startup"}) == (0, "")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "TODO.md").write_text("# To do\n\nNext, first: the private work.\n", encoding="utf-8")
    assert run(hook, {"hook_event_name": "SessionStart", "source": "startup"}) == (0, "State: Next, first: the private work.")
    (tmp_path / "data" / "records").mkdir()
    (tmp_path / "data" / "records" / "STATE.md").write_text(STATE, encoding="utf-8")
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "startup"})
    assert out == "State: Record state: 2026-01-01 - Next, first: review the plan."


# --- the leave to push, in a cloud session -----------------------------------------------------------

ANSWERS = "# Written by Copier; do not edit by hand.\n_src_path: gh:example/base\ndefault_branch: trunk\n"


def test_a_cloud_session_is_told_the_leave_to_push_at_every_start(tmp_path):
    hook = project(tmp_path, {".copier-answers.yml": ANSWERS})
    for source in ("startup", "resume", "clear", "compact"):
        code, out = run(hook, {"hook_event_name": "SessionStart", "source": source}, remote="true")
        line = out.splitlines()[-1]
        assert code == 0 and line.startswith("Cloud session: this project's rules give standing leave to push")
        assert "merge checked work into trunk" in line and "section 9, item 1" in line and "another branch" in line


def test_the_leave_names_the_default_branch_in_general_words_without_the_answer(tmp_path):
    out = run(project(tmp_path), {"hook_event_name": "SessionStart", "source": "startup"}, remote="true")[1]
    assert "merge checked work into the default branch" in out


@pytest.mark.parametrize("remote", [None, "false", ""])
def test_no_leave_line_outside_a_cloud_session(tmp_path, remote):
    hook = project(tmp_path, {".copier-answers.yml": ANSWERS})
    assert run(hook, {"hook_event_name": "SessionStart", "source": "startup"}, remote=remote) == (0, "")


# --- the agent types, checked on startup and resume ----------------------------------------------------

def typed(tmp_path):
    """A project with the agent-type script, its frontmatter reader, CLAUDE.md and the agent types."""
    hook = project(tmp_path)
    for rel in ("tools/check_agent_types.py", "tools/lint_skills.py", "CLAUDE.md"):
        shutil.copy(ROOT / rel, tmp_path / rel)
    shutil.copytree(ROOT / ".claude" / "agents", tmp_path / ".claude" / "agents")
    return hook


@pytest.mark.parametrize("source", ["startup", "resume"])
def test_startup_and_resume_print_the_agent_type_check(tmp_path, source):
    code, out = run(typed(tmp_path), {"hook_event_name": "SessionStart", "source": source})
    assert code == 0 and out.startswith("Agent types (the start hook ran python3 tools/check_agent_types.py): ")
    assert "OK, every agent type is defined" in out


def test_a_finding_is_printed_with_the_word_to_tell_the_owner(tmp_path):
    hook = typed(tmp_path)
    (tmp_path / ".claude" / "agents" / "verifier.md").unlink()
    out = run(hook, {"hook_event_name": "SessionStart", "source": "startup"})[1]
    assert "agent type `verifier` (a base type) has no definition" in out
    assert out.splitlines()[-1] == "Tell the owner before you launch any agent."


def test_a_script_that_cannot_check_says_so(tmp_path):
    hook = typed(tmp_path)
    (tmp_path / "CLAUDE.md").unlink()
    out = run(hook, {"hook_event_name": "SessionStart", "source": "resume"})[1]
    assert out.startswith("Agent types: tools/check_agent_types.py could not check them:") and "no CLAUDE.md" in out


@pytest.mark.parametrize("source", ["compact", "clear", "fork"])
def test_other_sources_do_not_check_the_agent_types(tmp_path, source):
    code, out = run(typed(tmp_path), {"hook_event_name": "SessionStart", "source": source})
    assert code == 0 and "Agent types" not in out


def test_startup_runs_the_start_script_in_place_of_the_state_line(tmp_path):
    hook = project(tmp_path, {"records/STATE.md": STATE, ".copier-answers.yml": "tracking: full\n"})
    shutil.copy(ROOT / "tools" / "start.py", tmp_path / "tools" / "start.py")
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "startup", "session_id": "s1"})
    assert code == 0 and "Start (python3 tools/start.py):" in out and "Branch: main" in out
    assert "State (records/STATE.md): Record state: 2026-01-01" in out and "\nState: " not in out
    assert (tmp_path / ".claude" / "state" / "start_s1.json").is_file()


def test_a_start_script_that_fails_is_named(tmp_path):
    hook = project(tmp_path, {"tools/start.py": "import sys\nsys.exit(3)\n"})
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "startup"})
    assert code == 0 and "tools/start.py printed nothing (exit 3)" in out


def test_a_summary_empties_the_record_of_the_skills_read(tmp_path):
    """Emptied, not removed: the skill guard rebuilds a missing record from the session's transcript."""
    hook = project(tmp_path)
    record = tmp_path / ".claude" / "state" / "skills_s1.json"
    record.parent.mkdir(parents=True)
    record.write_text('{"opened": ["close"], "refused": []}', encoding="utf-8")
    run(hook, {"hook_event_name": "SessionStart", "source": "resume", "session_id": "s1"})
    assert json.loads(record.read_text(encoding="utf-8"))["opened"] == ["close"]
    run(hook, {"hook_event_name": "SessionStart", "source": "compact", "session_id": "s1"})
    assert json.loads(record.read_text(encoding="utf-8")) == {"opened": [], "refused": []}


# --- at a resume: what a restart stopped --------------------------------------------------------------

STOPPED = ("closeout.py", "relaunch.py", "transcript.py", "check_agent_types.py", "suite_record.py")
BRIEF = "work/task/briefs/BRIEF_x.md"


def resumed(tmp_path, monkeypatch, agents=None):
    """A project with the gate and the tools it reads the session's agents and the suite's markers with, and a
    session s1 whose agents ({id: their state, as test_closeout.agent_rows() writes it}) launched on BRIEF."""
    from test_closeout import agent_rows, session
    hook = project(tmp_path / "p", {BRIEF: "# Brief\n"})
    for name in STOPPED:
        shutil.copy(ROOT / "tools" / name, tmp_path / "p" / "tools" / name)
    brief = str(tmp_path / "p" / BRIEF)
    session(tmp_path, monkeypatch, {a: (agent_rows(state, brief), "opus-high") for a, state in (agents or {}).items()})
    return hook


def resume(hook, source="resume"):
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": source, "session_id": "s1"})
    assert code == 0
    return [line for line in out.splitlines() if line.startswith("At this resume:")]


def test_a_resume_names_each_agent_a_restart_stopped_with_the_relaunch_command(tmp_path, monkeypatch):
    hook = resumed(tmp_path, monkeypatch, {"a1": "running", "a2": "finished", "a3": "paused"})
    lines = resume(hook)
    assert len(lines) == 1, lines
    assert lines[0].startswith(f"At this resume: an agent of the brief {BRIEF} has not finished, and its transcript "
                               "reads as running, so a restart stopped it unless it still runs: agent-a1 (running")
    assert lines[0].endswith(f"python3 tools/check_relaunch.py {BRIEF} prints both.")
    assert resume(hook, "startup") == [] and resume(hook, "compact") == []


def paused_on_its_task(brief):
    """An agent in auto mode that started a background task and ended its turn to wait for the notice."""
    from test_closeout import agent_rows
    return agent_rows("running", brief)[:1] + [
        {"type": "user", "isMeta": True, "message": {"content": "Deliver your report with SubagentHandback."}},
        {"type": "assistant", "message": {"id": "m1", "stop_reason": "tool_use", "content": [
            {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "python3 tools/run_suite.py"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": (
            "Command running in background with ID: b123. Output is being written to: /tmp/b123.output.")}]}},
        {"type": "assistant", "message": {"id": "m2", "stop_reason": "end_turn", "content": [
            {"type": "text", "text": "The suite runs; I wait for its notice."}]}}]


def test_a_resume_names_an_agent_paused_on_its_own_background_task(tmp_path, monkeypatch):
    """Finding 1 of VERIFY_r3_afterfix.md: a restart ends the task, and the notice that would wake the agent never
    comes. An agent paused with no task open is not named."""
    from test_closeout import agent_rows, session
    hook = resumed(tmp_path, monkeypatch)
    brief = str(tmp_path / "p" / BRIEF)
    session(tmp_path / "again", monkeypatch, {"a2": (paused_on_its_task(brief), "opus-high"),
                                              "a3": (agent_rows("paused", brief), "opus-high")})
    lines = resume(hook)
    assert len(lines) == 1, lines
    assert lines[0].startswith(f"At this resume: an agent of the brief {BRIEF} is paused, waiting on a background task "
                               "of its own (b123), which a restart ends without the notice that would wake it: "
                               "agent-a2 (paused;")
    assert lines[0].endswith(f"Resume it (send it a message), or launch the brief again with a message that names its "
                             f"transcript and its notes folder, each by its full path; python3 tools/check_relaunch.py "
                             f"{BRIEF} prints both.")


def test_a_resume_does_not_name_an_agent_whose_brief_a_later_agent_finished(tmp_path, monkeypatch):
    from test_closeout import agent_rows, session
    hook = resumed(tmp_path, monkeypatch)
    brief = str(tmp_path / "p" / BRIEF)
    session(tmp_path / "again", monkeypatch, {"a1": (agent_rows("running", brief), "opus-high"),
                                              "a2": (agent_rows("finished", brief, "2026-01-02T00:00:00Z"), "opus-high")})
    path = tmp_path / "again" / "home" / ".claude" / "projects" / "-p" / "s1" / "subagents" / "agent-a1.jsonl"
    os.utime(path, (1767268800, 1767268800))   # 2026-01-01T12:00:00Z, before a2's launch
    assert resume(hook) == []


def test_a_resume_says_a_stale_marker_when_the_agents_cannot_be_read(tmp_path, monkeypatch):
    """Finding 6 of VERIFY_r3_afterfix.md: the two readings have a try each, so one failing hides not the other."""
    hook = resumed(tmp_path, monkeypatch, {"a1": "running"})
    (tmp_path / "p" / "tools" / "relaunch.py").unlink()
    marker = tmp_path / "p" / ".claude/state/suite_running.json"
    marker.parent.mkdir(parents=True, exist_ok=True)
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    marker.write_text(json.dumps({"pid": ended.pid, "start": "2026-01-02T03:04:05"}), encoding="utf-8")
    code, out = run(hook, {"hook_event_name": "SessionStart", "source": "resume", "session_id": "s1"})
    lines = [line for line in out.splitlines() if line.startswith("At this resume:")]
    assert code == 0 and len(lines) == 1 and "a run of the suite ended without removing its marker" in lines[0]
    rows = [json.loads(x) for x in (tmp_path / "p" / ".claude/state/hook_log.jsonl").read_text(
        encoding="utf-8").splitlines()]
    assert [r["check"].split(" (")[0] for r in rows if r["result"] == "skipped"] == [
        "the agents a restart stopped could not be read"]


def test_a_resume_names_a_stale_marker_of_the_suite_and_not_a_live_one(tmp_path, monkeypatch):
    hook = resumed(tmp_path, monkeypatch)
    marker = tmp_path / "p" / ".claude/state/suite_running.json"
    marker.parent.mkdir(parents=True, exist_ok=True)
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    marker.write_text(json.dumps({"pid": ended.pid, "start": "2026-01-02T03:04:05", "log": "/x/suite_run.log"}),
                      encoding="utf-8")
    lines = resume(hook)
    assert len(lines) == 1 and lines[0].startswith("At this resume: a run of the suite ended without removing its "
                                                   f"marker, {marker}, killed or stopped by a restart (process "
                                                   f"{ended.pid}, started 2026-01-02T03:04:05"), lines
    assert lines[0].endswith("python3 tools/run_suite.py, as a tracked background task of the session.")
    marker.write_text(json.dumps({"pid": os.getpid(), "start": "2026-01-02T03:04:05"}), encoding="utf-8")
    assert resume(hook) == []


def test_a_resume_without_the_session_s_transcript_says_nothing_of_agents(tmp_path, monkeypatch):
    hook = resumed(tmp_path, monkeypatch, {"a1": "running"})
    monkeypatch.setenv("HOME", str(tmp_path / "elsewhere"))
    assert resume(hook) == []


@pytest.mark.parametrize("source", ["compact", "startup", "resume"])
def test_inside_an_agent_it_prints_nothing_and_keeps_the_record_of_the_skills(tmp_path, source):
    """After an agent's own summary the input carries agent_id, with the main session's id: the hook's lines
    and the skill guard's record are the coordinator's."""
    hook = project(tmp_path, {"records/STATE.md": STATE})
    record = tmp_path / ".claude" / "state" / "skills_s1.json"
    record.parent.mkdir(parents=True)
    record.write_text("{}", encoding="utf-8")
    payload = {"hook_event_name": "SessionStart", "source": source, "session_id": "s1", "agent_id": "a1b2"}
    assert run(hook, payload, remote="true") == (0, "")
    assert record.is_file() and not (tmp_path / ".claude" / "state" / "hooks_on_s1").exists()
    del payload["agent_id"]
    code, out = run(hook, payload, remote="true")
    assert code == 0 and out.startswith("Hooks: on.") and "standing leave to push" in out
