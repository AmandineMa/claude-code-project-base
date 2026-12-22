"""Tests of .claude/hooks/after_write.py: the notes after the coordinator writes a new job record,
a brief (with the brief's file check), a file of the owner's rules (with the change), a document
or a pipeline file, the state file, and an earlier record entry rewritten; with a file tool, or
with a Bash command, whose files tools/changed_files.py reads. A skip and a fault are read back
from the hooks' log; the shell's inputs are the page's (tests/hook_input.py)."""
import datetime
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "init.defaultBranch=main",
       "-c", "commit.gpgsign=false"]


def git(cwd, *args):
    subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def proj(tmp_path):
    p = tmp_path / "proj"
    (p / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / ".claude/hooks/after_write.py", p / ".claude/hooks/after_write.py")
    (p / "tools").mkdir()
    for name in ("project_paths.py", "hook_log.py", "job_record.py", "changed_files.py"):
        shutil.copy(ROOT / "tools" / name, p / "tools" / name)
    (p / "tools/closeout.py").write_text(
        "def findings_naming(rel, root):\n    return [f'SF {rel}:3 tools/gone.py does not exist'] if 'BRIEF_bad' in rel else []\n",
        encoding="utf-8")
    for rel, text in (("records/RULES.md", "# Rules\n\n1. One rule.\n"), ("records/STATE.md", "# State\n\nNext.\n"),
                      ("work/t/JOB_t.md", "# Job t\n\n### Day 1\n\nFirst.\n"),
                      ("records/sessions/SESSION_2026-01-01.md", "# Session\n\nFirst entry.\n")):
        (p / rel).parent.mkdir(parents=True, exist_ok=True)
        (p / rel).write_text(text, encoding="utf-8")
    git(p, "init", "-q")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "start")
    return p


def wrote(proj, rel, text=None, tool="Write", old=None, new=None, agent=None, session="s1"):
    path = proj / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if text is not None:
        path.write_text(text, encoding="utf-8")
    ti = {"file_path": str(path)}
    if tool == "Edit":
        ti.update(old_string=old, new_string=new)
    data = {"session_id": session, "hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": ti}
    if agent:
        data["agent_id"] = agent
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_write.py")], input=json.dumps(data),
                       capture_output=True, text=True)
    assert r.returncode == 0 and r.stderr == ""
    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout else ""


def test_a_new_job_record_asks_for_the_planning_checklist(proj):
    assert "A new job record: run the planning checklist" in wrote(proj, "work/u/JOB_u.md", "# Job u\n")
    assert "planning checklist" not in wrote(proj, "work/t/JOB_t.md", "# Job t\n\n### Day 1\n\nFirst.\n\nMore.\n")


def test_a_brief_asks_for_the_fact_check_and_runs_its_file_check(proj):
    note = wrote(proj, "work/t/briefs/BRIEF_bad.md", "# Brief\n\nCheck size: full\n")
    assert "check each path (ls), count and quotation (grep -F)" in note and "take the snapshot" in note
    assert "SF work/t/briefs/BRIEF_bad.md:3 tools/gone.py does not exist" in note
    note = wrote(proj, "work/t/briefs/BRIEF_good.md", "# Brief\n\nChange records/RULES.md, section 3.\n")
    assert "snapshot" not in note and "nothing found." in note
    assert "each change it orders carries the owner's words or a ruling, quoted" in note


def test_the_owner_s_rules_show_the_change(proj):
    note = wrote(proj, "records/RULES.md", "# Rules\n\n1. One rule, changed.\n")
    assert "write it only on their yes" in note and "-1. One rule." in note and "+1. One rule, changed." in note
    note = wrote(proj, "records/RULES.md", tool="Edit", old="One rule, changed.", new="One rule again.")
    assert "Before:\nOne rule, changed.\nAfter:\nOne rule again." in note


def test_the_register_of_principles_is_read_in_the_private_folder(proj, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    assert "write it only on their yes" in wrote(proj, "data/records/PRINCIPLES.md", "# Principles\n")
    assert "write it only on their yes" not in wrote(proj, "records/PRINCIPLES.md", "# Principles\n")


@pytest.mark.parametrize("rel", ["work/t/summary.md", "tools/new_tool.py", ".claude/skills/close/SKILL.md",
                                 "GLOSSARY.md"])
def test_a_document_or_pipeline_file_is_an_agent_s(proj, rel):
    assert "An agent writes documents and pipeline files, on a brief" in wrote(proj, rel, "x\n")


@pytest.mark.parametrize("rel", ["work/t/reports/VERIFY_x.md", "work/t/PLAN_t.json", "work/t/scripts/fix.py"])
def test_the_coordinator_s_own_files_get_no_such_note(proj, rel):
    assert "An agent writes documents" not in wrote(proj, rel, "x\n")


def test_the_state_file_asks_for_the_close(proj):
    assert "A close: before the commit, run the skill close, sections 2 and 3" in \
        wrote(proj, "records/STATE.md", "# State\n\nDone.\n")


def test_an_earlier_record_entry_rewritten(proj):
    rel = "records/sessions/SESSION_2026-01-01.md"
    assert "Records are added to" in wrote(proj, rel, "# Session\n\nFirst entry, changed.\n")
    assert wrote(proj, rel, "# Session\n\nFirst entry.\n\nAn added entry.\n") == ""
    today = f"records/sessions/SESSION_{datetime.date.today().isoformat()}.md"
    assert wrote(proj, today, "# Session\n\nRewritten freely today.\n") == ""
    (proj / "work/t/JOB_t_2.md").write_text("# Job t, second file\n", encoding="utf-8")
    note = wrote(proj, "work/t/JOB_t.md", "# Job t\n\n### Day 1\n\nChanged.\n", tool="Edit", old="First.",
                 new="Changed.")
    assert "Records are added to" in note
    added = wrote(proj, "work/t/JOB_t.md", "# Job t\n\n### Day 1\n\nChanged.\n\nAdded.\n", tool="Edit",
                  old="Changed.\n", new="Changed.\n\nAdded.\n")
    assert "Records are added to" not in added


def test_an_agent_s_write_and_a_repeated_note_are_quiet(proj):
    assert wrote(proj, "tools/x.py", "x\n", agent="a1") == ""
    assert wrote(proj, "tools/x.py", "x\n") != ""
    assert wrote(proj, "tools/x.py", "x\n") == "", "the same note as the last one"


# --- the files a main-session command wrote -----------------------------------------------------

def command(proj, change, record=True):
    """A Bash command of the main session: the state before it recorded, as the skill guard records it
    (tools/changed_files.py, before()), the files `change` writes, then the hook after it: (code, note, stderr)."""
    data = hook_input.post_tool_use("Bash", {"command": "python3 make.py"}, cwd=proj,
                                    response={"stdout": "", "stderr": "", "interrupted": False})
    if record:
        r = subprocess.run([sys.executable, "-c", "import json, sys; sys.path.insert(0, sys.argv[1] + '/tools'); "
                            "import changed_files; changed_files.before(json.loads(sys.argv[2]), sys.argv[1])",
                            str(proj), json.dumps(data)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    change()
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_write.py")], input=json.dumps(data),
                       capture_output=True, text=True)
    note = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout else ""
    return r.returncode, note, r.stderr


def put(proj, files):
    for rel, text in files.items():
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        (proj / rel).write_text(text, encoding="utf-8")


def log_rows(proj):
    path = proj / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def test_the_files_a_command_wrote_get_their_notes(proj):
    code, note, err = command(proj, lambda: put(proj, {
        "work/t/briefs/BRIEF_bad.md": "# Brief\n", "records/RULES.md": "# Rules\n\n1. One rule, by the shell.\n",
        "work/t/a.md": "x\n", "work/t/b.md": "y\n", "work/t/reports/VERIFY_x.md": "z\n"}))
    assert (code, err) == (0, "")
    assert "The command wrote work/t/briefs/BRIEF_bad.md. Before you launch this brief: check each path" in note
    assert "SF work/t/briefs/BRIEF_bad.md:3 tools/gone.py does not exist" in note
    assert "The command wrote records/RULES.md. A file of the owner's rules or preferences" in note
    assert "+1. One rule, by the shell." in note
    assert "The command wrote work/t/a.md, work/t/b.md. An agent writes documents" in note, "one note, its files"
    assert "VERIFY_x.md" not in note


def test_a_file_changed_before_the_command_and_not_by_it_gets_no_note(proj):
    put(proj, {"records/STATE.md": "# State\n\nChanged before.\n"})
    assert command(proj, lambda: None) == (0, "", "")
    code, note, err = command(proj, lambda: put(proj, {"records/STATE.md": "# State\n\nChanged by the command.\n"}))
    assert "The command wrote records/STATE.md. A close" in note


def test_a_command_with_no_record_before_it_is_a_logged_skip(proj):
    code, note, err = command(proj, lambda: put(proj, {"work/t/a.md": "x\n"}), record=False)
    assert (code, note) == (0, "")
    assert "after_write: skipped its check: no record of the repository's state before this command, so the " \
           "files it wrote get no notes." in err
    assert [(r["hook"], r["result"], r["act"]) for r in log_rows(proj)] == [("after_write", "skipped", "Bash python3 make.py")]


def test_its_own_error_is_a_fault_after_the_write(proj):
    """A planted error in the helper it loads first, job_record.py: PostToolUse's code 2, so that Claude reads the
    error, and a "fault" line in the hooks' log."""
    (proj / "tools/job_record.py").write_text("raise RuntimeError('planted')\n", encoding="utf-8")
    data = hook_input.post_tool_use("Write", {"file_path": str(proj / "work/t/a.md"), "content": "x"}, cwd=proj)
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_write.py")], input=json.dumps(data),
                       capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (2, "") and "after_write: the hook itself failed (RuntimeError: planted)" in r.stderr
    assert [(x["result"], x["check"]) for x in log_rows(proj)] == [("fault", "RuntimeError: planted")]


@pytest.mark.parametrize("raw, event", hook_input.not_objects("PostToolUse", "Write"))
def test_an_input_that_is_not_an_object_is_a_fault(proj, raw, event):
    """The build verifier's finding 1: such an input went by in silence. It is the hook's own fault: said, a
    "fault" row where the input names its session, and PostToolUse's code, 2, which is also its code when the
    input names no event."""
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_write.py")], input=raw, capture_output=True,
                       text=True)
    assert "after_write: the hook itself failed (ValueError: the hook's input is not a JSON object)" in r.stderr
    assert (r.returncode, r.stdout) == (2, "")
    assert [(x["hook"], x["result"], x["session"]) for x in log_rows(proj)] == \
        ([("after_write", "fault", hook_input.SESSION)] if event else [])
