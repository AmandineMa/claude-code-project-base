"""Tests of .claude/hooks/guard_skill.py: before the session's first act of each kind in its
table, the act is refused once while its skill is unopened; the Skill tool, a Read of the
skill's file and a typed command record a skill opened; an agent's act is not checked. A file
of the table that a main-session command writes is named after the command; a missing record
is rebuilt from the session's transcript. Each skip and fault is read back from the hooks' log.
The inputs carry the page's common fields (tests/hook_input.py); the project is a git
repository, as the shell part needs."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t"]


def project(tmp_path, git=True):
    (tmp_path / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / ".claude/hooks/guard_skill.py", tmp_path / ".claude/hooks/guard_skill.py")
    (tmp_path / "tools").mkdir()
    for name in ("hook_log.py", "check_agent_types.py", "changed_files.py", "transcript.py", "project_paths.py"):
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    if git:
        (tmp_path / ".gitignore").write_text(".claude/state/\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
            subprocess.run([*GIT, *args], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


def call_full(p, tool, tool_input, event="PreToolUse", session="s1", transcript=None, **extra):
    data = {**hook_input.common(event, session=session, transcript=transcript or p / "none.jsonl", cwd=p),
            "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_01ABC123", **extra}
    r = subprocess.run([sys.executable, str(p / ".claude/hooks/guard_skill.py")], input=json.dumps(data),
                       capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def call(p, tool, tool_input, event="PreToolUse", session="s1", **extra):
    code, out, err = call_full(p, tool, tool_input, event, session, **extra)
    return code, err


def log_rows(p):
    path = p / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


@pytest.mark.parametrize("tool, tool_input, skill", [
    ("Write", {"file_path": "/p/work/t/briefs/BRIEF_x.md", "content": "x"}, "coordinator"),
    ("Edit", {"file_path": "/p/work/t/PLAN_t.json"}, "coordinator"),
    ("Edit", {"file_path": "/p/records/RULES.md"}, "coordinator"),
    ("Agent", {"prompt": "x"}, "coordinator"),
    ("AskUserQuestion", {"questions": []}, "coordinator"),
    ("Bash", {"command": "python3 tools/file_report.py work/t/reports/VERIFY_x.md"}, "coordinator"),
    ("Bash", {"command": "git -C /p merge --ff-only wip/t"}, "close"),
    ("Bash", {"command": "git push origin main"}, "close"),
    ("WebFetch", {"url": "https://example.org"}, "web-research")])
def test_the_first_act_of_each_kind_is_refused_once_until_its_skill_is_opened(tmp_path, tool, tool_input, skill):
    p = project(tmp_path)
    tool_input = {k: v.replace("/p/", f"{p}/", 1) if isinstance(v, str) else v for k, v in tool_input.items()}
    code, err = call(p, tool, tool_input)
    assert code == 2 and f"open the skill {skill}" in err
    assert call(p, tool, tool_input) == (0, ""), "refused once"
    rows = [json.loads(x) for x in (p / ".claude/state/hook_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["result"] for r in rows] == ["refused", "passed"]


def test_a_brief_outside_the_project_s_work_folder_is_not_an_act(tmp_path, monkeypatch):
    """The build verifier's observation 3: the pattern matched a brief anywhere, e.g., a copy in a scratch folder.
    A brief is <task>/briefs/BRIEF_<name>.md just below the work folder that tools/project_paths.py gives."""
    p = project(tmp_path / "p", git=False)
    for path in (tmp_path / "scratch/work/t/briefs/BRIEF_x.md", p / "docs/briefs/BRIEF_x.md",
                 p / "work/briefs/BRIEF_x.md", p / "work/t/old/briefs/BRIEF_x.md"):
        assert call(p, "Write", {"file_path": str(path), "content": "x"}) == (0, ""), path
    assert log_rows(p) == []
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    assert call(p, "Write", {"file_path": str(p / "work/t/briefs/BRIEF_x.md"), "content": "x"}) == (0, "")
    code, err = call(p, "Write", {"file_path": str(p / "data/work/t/briefs/BRIEF_x.md"), "content": "x"})
    assert code == 2 and "(writing a brief)" in err and "open the skill coordinator" in err


def test_a_card_takes_the_skill_cards_where_the_project_has_it(tmp_path):
    p = project(tmp_path)
    (p / ".claude/skills/cards").mkdir(parents=True)
    (p / ".claude/skills/cards/SKILL.md").write_text("# cards\n", encoding="utf-8")
    call(p, "Skill", {"skill": "coordinator"}, event="PostToolUse")
    code, err = call(p, "AskUserQuestion", {"questions": []})
    assert code == 2 and "open the skill cards" in err
    assert call(p, "Agent", {"prompt": "x"}) == (0, "")


@pytest.mark.parametrize("opened", [
    ("PostToolUse", "Skill", {"skill": "coordinator"}, {}),
    ("PostToolUse", "Read", {"file_path": "/p/.claude/skills/coordinator/SKILL.md"}, {}),
    ("UserPromptExpansion", None, None, {"command_name": "coordinator", "expansion_type": "slash_command"})])
def test_a_skill_opened_lets_its_acts_through(tmp_path, opened):
    p = project(tmp_path)
    event, tool, tool_input, extra = opened
    assert call(p, tool, tool_input, event=event, **extra) == (0, "")
    assert call(p, "Agent", {"prompt": "x"}) == (0, "")
    assert call(p, "WebSearch", {"query": "x"})[0] == 2, "another skill's act"


def test_a_commit_an_agent_s_act_and_another_session(tmp_path):
    p = project(tmp_path)
    assert call(p, "Bash", {"command": "git commit -m x"}) == (0, "")
    assert call(p, "Agent", {"prompt": "x"}, agent_id="a1") == (0, "")
    assert call(p, "Agent", {"prompt": "x"})[0] == 2
    assert call(p, "Agent", {"prompt": "x"}, session="s2")[0] == 2


@pytest.mark.parametrize("kind", ["web-fetch", "claude-code-guide"])
def test_a_read_only_agent_s_launch_is_a_fetch(tmp_path, kind):
    p = project(tmp_path)
    code, err = call(p, "Agent", {"prompt": "Read https://example.org", "subagent_type": kind})
    assert code == 2 and "(a web search or fetch)" in err and "open the skill web-research" in err
    assert call(p, "WebFetch", {"url": "https://example.org"}) == (0, ""), "the same act, refused once"
    code, err = call(p, "Agent", {"prompt": "x", "subagent_type": "opus-high"})
    assert code == 2 and "open the skill coordinator" in err


# --- a missing record, rebuilt from the session's transcript --------------------------------------

def skill_call(call_id, skill, error=False):
    """A Skill call and its result, as rows of the session's transcript (Claude Code's, not documented)."""
    return [{"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": call_id, "name": "Skill", "input": {"skill": skill}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": call_id, "content": f"Launching skill: {skill}",
                 **({"is_error": True} if error else {})}]}}]


def test_a_missing_record_is_rebuilt_from_the_transcript_since_its_last_summary(tmp_path):
    p = project(tmp_path)
    transcript = tmp_path / "sess.jsonl"
    summary = {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted"}
    sidechain = [dict(r, isSidechain=True) for r in skill_call("t4", "web-research")]
    rows = [*skill_call("t1", "close"), summary, *skill_call("t2", "coordinator"), *skill_call("t3", "cards", error=True),
            *sidechain]
    transcript.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    code, err = call(p, "Agent", {"prompt": "x"}, transcript=transcript)
    assert code == 0 and "guard_skill: skipped its check: its record of the skills opened in the session was missing, " \
                         "and was rebuilt from the session's transcript: coordinator;" in err
    record = json.loads((p / ".claude/state/skills_s1.json").read_text(encoding="utf-8"))
    assert record == {"opened": ["coordinator"], "refused": []}
    assert call(p, "Bash", {"command": "git push origin main"}, transcript=transcript)[0] == 2, \
        "close was opened before the summary"
    assert call(p, "WebFetch", {"url": "https://example.org"}, transcript=transcript)[0] == 2, "an agent's call"
    assert [r["result"] for r in log_rows(p)] == ["skipped", "refused", "refused"]


def test_a_rebuild_that_finds_nothing_is_not_logged_and_a_transcript_it_cannot_read_is(tmp_path):
    p = project(tmp_path)
    assert call(p, "Skill", {"skill": "close"}, event="PostToolUse") == (0, ""), "no transcript yet: a new session"
    assert log_rows(p) == []
    (p / ".claude/state/skills_s1.json").unlink()
    (p / "tools/transcript.py").write_text("raise OSError('planted')\n", encoding="utf-8")
    (tmp_path / "sess.jsonl").write_text("", encoding="utf-8")
    code, err = call(p, "Agent", {"prompt": "x"}, transcript=tmp_path / "sess.jsonl")
    assert code == 2, "the guard goes on with an empty record"
    assert "guard_skill: skipped its check: its record of the skills opened is missing, and the transcript " \
           f"{tmp_path / 'sess.jsonl'} could not be read to rebuild it (OSError: planted)." in err
    assert [r["result"] for r in log_rows(p)] == ["skipped", "refused"]


def test_a_record_it_cannot_save_lets_the_act_go_with_a_logged_skip(tmp_path):
    """A refusal it could not record would come back at each try: the act goes ahead."""
    p = project(tmp_path)
    (p / ".claude/state/skills_s1.json").mkdir(parents=True)
    code, err = call(p, "Agent", {"prompt": "x"})
    assert code == 0 and err.count("guard_skill: skipped its check: its record skills_s1.json could not be saved "
                                   "(IsADirectoryError") == 2
    assert [r["result"] for r in log_rows(p)] == ["skipped", "skipped"]


# --- a file of the table that a main-session command writes ---------------------------------------

def test_a_brief_a_command_writes_is_named_after_the_fact_once(tmp_path):
    p = project(tmp_path)
    command = {"command": "cat > work/t/briefs/BRIEF_x.md <<'EOF'"}
    assert call_full(p, "Bash", command) == (0, "", "")
    assert len(list((p / ".claude/state").glob("shell_*.json"))) == 1, "the state before, recorded"
    (p / "work/t/briefs").mkdir(parents=True)
    (p / "work/t/briefs/BRIEF_x.md").write_text("# Brief\n", encoding="utf-8")
    code, out, err = call_full(p, "Bash", command, event="PostToolUse", tool_response={"stdout": "", "stderr": ""})
    answer = json.loads(out)
    assert (code, err, answer["decision"]) == (0, "", "block")
    assert answer["reason"].startswith("Refused once by the skill guard, after the fact: this command wrote "
                                       "work/t/briefs/BRIEF_x.md, the session's first act of its kind (writing a "
                                       "brief), and the skill coordinator is not open.")
    assert call(p, "Write", {"file_path": str(p / "work/t/briefs/BRIEF_y.md"), "content": "x"}) == (0, ""), \
        "the same kind of act, refused once whichever tool makes it"
    assert [(r["result"], r["act"]) for r in log_rows(p)] == [("refused", "writing a brief"),
                                                              ("passed", "writing a brief")]


def test_a_command_that_writes_no_file_of_the_table_says_nothing(tmp_path):
    p = project(tmp_path)
    assert call_full(p, "Bash", {"command": "ls"}) == (0, "", "")
    (p / "notes.md").write_text("x", encoding="utf-8")
    assert call_full(p, "Bash", {"command": "ls"}, event="PostToolUse") == (0, "", "")
    assert log_rows(p) == []


def test_the_shell_part_s_skips_are_logged(tmp_path):
    """No record of the state before a command; a state it cannot record (its reader missing); no repository at
    the project's root. Each command goes ahead."""
    p = project(tmp_path)
    code, out, err = call_full(p, "Bash", {"command": "ls"}, event="PostToolUse")
    assert (code, out) == (0, "") and "guard_skill: skipped its check: no record of the repository's state before " \
                                      "this command, so the files it wrote are not checked." in err
    (p / "tools/changed_files.py").unlink()
    code, out, err = call_full(p, "Bash", {"command": "ls"})
    assert (code, out) == (0, "") and "guard_skill: skipped its check: the repository's state before this command " \
                                      "could not be recorded (ModuleNotFoundError" in err
    q = project(tmp_path / "q", git=False)
    code, out, err = call_full(q, "Bash", {"command": "ls"})
    assert (code, out) == (0, "") and "guard_skill: skipped its check: git cannot read a repository at the " \
                                      "project's root" in err
    assert call_full(q, "Bash", {"command": "ls"}, event="PostToolUse") == (0, "", ""), "said before the command"
    assert [r["result"] for r in log_rows(p) + log_rows(q)] == ["skipped"] * 3


def test_its_own_error_refuses_a_tool_s_act_and_is_logged(tmp_path):
    """A planted error in a helper it loads (tools/check_agent_types.py): the act is refused (PreToolUse's code 2),
    the error said, and a "fault" line logged."""
    p = project(tmp_path)
    (p / "tools/check_agent_types.py").write_text("raise RuntimeError('planted')\n", encoding="utf-8")
    code, err = call(p, "Agent", {"prompt": "x", "subagent_type": "web-fetch"})
    assert code == 2 and "guard_skill: the hook itself failed (RuntimeError: planted)" in err
    assert [(r["result"], r["check"]) for r in log_rows(p)] == [("fault", "RuntimeError: planted")]


@pytest.mark.parametrize("raw, event", hook_input.not_objects("PreToolUse", "Agent")
                         + hook_input.not_objects("UserPromptExpansion")[2:])
def test_an_input_that_is_not_an_object_is_a_fault(tmp_path, raw, event):
    """The build verifier's finding 1: such an input went by in silence. It is the guard's own fault: said, a
    "fault" row where the input names its session, and its event's code: 2 before a tool, 1 on a command the
    owner types, and 1, its lowest, when the input names no event."""
    p = project(tmp_path, git=False)
    r = subprocess.run([sys.executable, str(p / ".claude/hooks/guard_skill.py")], input=raw, capture_output=True,
                       text=True)
    assert "guard_skill: the hook itself failed (ValueError: the hook's input is not a JSON object)" in r.stderr
    assert (r.returncode, r.stdout) == ({"PreToolUse": 2, "UserPromptExpansion": 1, None: 1}[event], "")
    assert [(x["hook"], x["result"], x["session"]) for x in log_rows(p)] == \
        ([("guard_skill", "fault", hook_input.SESSION)] if event else [])
