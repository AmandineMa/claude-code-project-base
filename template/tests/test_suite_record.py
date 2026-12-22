"""The record of a passing run of the project's whole suite, bound to the content it tested
(tools/suite_record.py): the content's digest, which leaves out the files git ignores and the
tracking files, and the tool's answer on the last passing run. The runner, tools/run_suite.py,
writes the record (tests/test_run_suite.py); the git guard reads it before a merge into the
default branch (tests/test_merge_check.py). The marker of a run in progress: taken once, removed
only by its run, live or stale, read in every worktree; the record of the last run; and the
tool's lines on both."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false"]
RULES = "# Rules\n\n## 9. Git\n\n9. The suite.\n"
HISTORY = "# State history\n\n## Closed to-do rows\n\nEach row closed.\n"


def git(cwd, *args):
    subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True)


def row(rid, version):
    return {"id": rid, "title": f"row {rid}", "owner": "coordinator", "status": "open", "waits_on": [],
            "source": "records/RULES.md", "at": "section 1", "for": version}


def project(tmp_path, rows=(row("T-001", "v1.0.0"),)):
    p = tmp_path / "proj"
    (p / ".claude" / "hooks").mkdir(parents=True)
    for name in ("guard_git.py",):
        shutil.copy(ROOT / ".claude/hooks" / name, p / ".claude/hooks" / name)
    (p / "tools").mkdir()
    for name in ("suite_record.py", "project_paths.py"):
        shutil.copy(ROOT / "tools" / name, p / "tools" / name)
    (p / ".gitignore").write_text(".claude/state/\n__pycache__/\n", encoding="utf-8")
    (p / "records").mkdir()
    (p / "records/STATE.md").write_text("# State\n", encoding="utf-8")
    (p / "records/STATE_HISTORY.md").write_text(HISTORY, encoding="utf-8")
    (p / "records/RULES.md").write_text(RULES, encoding="utf-8")
    table = {"_about": "t", "statuses": ["open", "in progress", "waiting"], "owners": ["owner", "coordinator"],
             "rows": list(rows)}
    (p / "records/BACKLOG.json").write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8")
    (p / "a.md").write_text("a\n", encoding="utf-8")
    git(p, "init", "-q", "-b", "main")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "start")
    return p


def set_tracking(p, tracking):
    """The answers file of the project `p`, naming the tracking mode `tracking`."""
    (p / ".copier-answers.yml").write_text(f"default_branch: main\ntracking: {tracking}\n", encoding="utf-8")


def with_to_do(p, tracking, message):
    """The project `p` with its answers naming `tracking` and a to-do file, both committed with `message`."""
    set_tracking(p, tracking)
    (p / "TODO.md").write_text("# To do\n", encoding="utf-8")
    git(p, "add", "-A")
    git(p, "commit", "-qm", message)


def tool(p):
    sys.path.insert(0, str(p / "tools"))
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("suite_record_t", p / "tools/suite_record.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(p / "tools"))


def test_the_digest_follows_the_content_and_not_the_ignored_files(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    first = t.content_digest(p)
    assert first and t.content_digest(p) == first
    (p / "a.md").write_text("b\n", encoding="utf-8")
    assert t.content_digest(p) != first
    (p / "a.md").write_text("a\n", encoding="utf-8")
    assert t.content_digest(p) == first
    (p / ".claude/state").mkdir(parents=True)
    (p / ".claude/state/x.json").write_text("{}", encoding="utf-8")
    assert t.content_digest(p) == first
    (p / "new.md").write_text("n\n", encoding="utf-8")
    assert t.content_digest(p) != first
    assert subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=p).returncode == 0, "the real index is untouched"


def test_an_edit_of_the_same_size_in_the_index_s_second_changes_the_digest(tmp_path):
    """Git reads a file again when it was written in the index's own second; the index's copy keeps that time."""
    p = project(tmp_path)
    t = tool(p)
    git(p, "config", "core.trustctime", "false")
    second = (int(time.time()) - 100) * 10**9
    os.utime(p / "a.md", ns=(second, second))
    git(p, "add", "-A")
    os.utime(p / ".git/index", ns=(second + 10**8, second + 10**8))
    first = t.content_digest(p)
    (p / "a.md").write_text("b\n", encoding="utf-8")
    os.utime(p / "a.md", ns=(second + 2 * 10**8, second + 2 * 10**8))
    assert t.content_digest(p) != first


def test_the_digest_leaves_out_the_tracking_files_and_only_them(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    first = t.content_digest(p)
    (p / "records/STATE.md").write_text("# State\n\nNext.\n", encoding="utf-8")
    (p / "records/STATE_HISTORY.md").write_text(HISTORY + "One more line.\n", encoding="utf-8")
    (p / "records/BACKLOG.json").write_text("{}\n", encoding="utf-8")
    (p / "records/sessions").mkdir()
    (p / "records/sessions/SESSION_2026-12-07.md").write_text("# Session\n", encoding="utf-8")
    assert t.content_digest(p) == first, "the state file, its history, the to-do table and a session record"
    (p / "records/sessions/README.md").write_text("# Sessions\n", encoding="utf-8")
    assert t.content_digest(p) != first, "the sessions folder's README.md is a file of the pipeline"
    (p / "records/sessions/README.md").unlink()
    (p / "records/RULES.md").write_text(RULES + "10. Another rule.\n", encoding="utf-8")
    loaded = list(sys.path), sys.dont_write_bytecode
    assert t.content_digest(p) != first, "the rules file is not a tracking file"
    assert (list(sys.path), sys.dont_write_bytecode) == loaded, "the test run's sys.path is left as it was"
    assert subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=p).returncode == 0, "the real index is untouched"


@pytest.mark.parametrize("tracking", ["light", "full"])
def test_the_to_do_file_is_a_tracking_file_with_light_tracking_only(tmp_path, tracking):
    """Suggestion 1: with light tracking, TODO.md is a tracking file (GLOSSARY.md, "Tracking files"): a commit of
    it alone leaves the digest as it was, and a commit of any other file changes it. With full tracking it
    counts as before, and the state file is still left out."""
    p = project(tmp_path)
    with_to_do(p, tracking, "the answers and the to-do file")
    t = tool(p)
    before = t.commit_digest(p, "HEAD")
    (p / "TODO.md").write_text("# To do\n\n- the next step\n", encoding="utf-8")
    git(p, "commit", "-qam", "the to-do file alone")
    assert (t.commit_digest(p, "HEAD") == before) is (tracking == "light")
    assert t.content_digest(p) == t.commit_digest(p, "HEAD")
    (p / "a.md").write_text("b\n", encoding="utf-8")
    git(p, "commit", "-qam", "another file")
    assert t.commit_digest(p, "HEAD") != t.commit_digest(p, "HEAD~1")
    (p / "records/STATE.md").write_text("# State\n\nNext.\n", encoding="utf-8")
    assert t.content_digest(p) == t.commit_digest(p, "HEAD"), "the state file is left out under either tracking"


def test_only_the_whole_suite_counts_as_a_full_run(tmp_path):
    t = tool(project(tmp_path))
    tests = tmp_path / "tests"
    assert t.full_run(["tests"], "", "", tests, tmp_path) and t.full_run([], "", "", tests, tmp_path)
    assert not t.full_run(["tests/test_render.py"], "", "", tests, tmp_path)
    assert not t.full_run(["tests"], "render", "", tests, tmp_path)


def test_the_tool_says_whether_the_last_passing_run_tested_this_content(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    assert t.main(["--root", str(p)]) == 1
    t.write_record(p, t.content_digest(p), 10)
    assert t.main(["--root", str(p)]) == 0
    (p / "a.md").write_text("changed\n", encoding="utf-8")
    assert t.main(["--root", str(p)]) == 1
    assert t.main(["--root", str(tmp_path / "nowhere")]) == 2


def test_each_content_is_counted_in_its_own_tracking_mode(tmp_path):
    """A commit's digest reads the tracking mode from the answers that commit holds, and the working folder's from
    its own answers: TODO.md is left out under light tracking only, whichever mode the other content has."""
    p = project(tmp_path)
    with_to_do(p, "light", "light tracking")
    t = tool(p)
    light = t.commit_digest(p, "HEAD")
    set_tracking(p, "full")
    git(p, "commit", "-qam", "full tracking")
    full = t.commit_digest(p, "HEAD")
    (p / "TODO.md").write_text("# To do\n\n- content now\n", encoding="utf-8")
    git(p, "commit", "-qam", "the to-do file, content under full tracking")
    assert t.commit_digest(p, "HEAD") != full, "the commit's own answers say full: TODO.md counts"
    assert t.content_digest(p) == t.commit_digest(p, "HEAD"), "the folder's own answers say full too"
    assert t.commit_digest(p, "HEAD~2") == light, "the oldest commit is still read under its light answers"
    set_tracking(p, "light")
    before = t.content_digest(p)
    (p / "TODO.md").write_text("# To do\n\n- changed in the folder\n", encoding="utf-8")
    assert t.content_digest(p) == before, "the folder's answers, not committed, say light: TODO.md is left out"
    (p / ".copier-answers.yml").unlink()
    (p / "tools/backlog.py").write_text("# the to-do table's script\n", encoding="utf-8")
    first = t.content_digest(p)
    (p / "TODO.md").write_text("# To do\n\n- changed again\n", encoding="utf-8")
    assert t.content_digest(p) != first, "no answer: the to-do script makes the tracking full, and TODO.md counts"


def test_a_commit_s_digest_counts_as_the_folder_s(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    assert t.commit_digest(p, "HEAD") == t.content_digest(p)
    (p / "records/STATE.md").write_text("# State\n\nNext.\n", encoding="utf-8")
    git(p, "commit", "-qam", "the state")
    assert t.commit_digest(p, "HEAD") == t.commit_digest(p, "HEAD~1"), "a tracking file's change is left out"
    (p / "a.md").write_text("b\n", encoding="utf-8")
    assert t.commit_digest(p, "HEAD") != t.content_digest(p), "a change not committed is not the commit's"
    assert t.commit_digest(p, "no-such-commit") is None and t.commit_digest(tmp_path / "nowhere", "HEAD") is None
    assert subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=p).returncode == 0, "the real index is untouched"


def test_the_records_of_every_worktree_are_read(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    other = tmp_path / "other"
    git(p, "worktree", "add", "-q", "-b", "wip/other", str(other))
    assert t.records(p) == []
    t.write_record(other, t.content_digest(other), commands=["true"])
    found = t.records(p)
    assert [f.resolve() for f, _ in found] == [other.resolve()] and found[0][1]["commands"] == ["true"]
    t.write_record(p, t.content_digest(p), 3)
    assert [f.resolve() for f, _ in t.records(other)] == [p.resolve(), other.resolve()], "the main worktree first"
    assert t.records(tmp_path / "nowhere") is None


def test_the_list_of_commands_is_read_or_refused(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    assert t.commands(p) == [], "no list: the suite's checks are off"
    listed = p / "tools/suite.json"
    for text, found in (('{"commands": []}', []), ('{"commands": [" python3 -m pytest -q "]}', ["python3 -m pytest -q"])):
        listed.write_text(text, encoding="utf-8")
        assert t.commands(p) == found
    for text, error in (("{not json", "tools/suite.json is not JSON"), ('{"commands": "pytest"}', "holds no list"),
                        ('{"commands": ["pytest", " "]}', "holds no list"), ('["pytest"]', "holds no list")):
        listed.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match=error):
            t.commands(p)


def test_the_marker_is_taken_once_and_removed_only_by_its_run(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    assert t.marker(p) is None
    assert t.claim(p, {"pid": 11, "start": "s"}) is True
    assert t.claim(p, {"pid": 12, "start": "s"}) is False, "a second start does not take it"
    assert t.marker(p) == {"pid": 11, "start": "s"}
    assert [f.name for f in (p / ".claude/state").iterdir()] == ["suite_running.json"], "no temporary file is left"
    t.release(p, 12)
    assert t.marker(p) == {"pid": 11, "start": "s"}, "another run's marker stays"
    t.clear(p, {"pid": 10})
    assert t.marker(p) == {"pid": 11, "start": "s"}, "a stale marker read earlier and replaced since stays"
    t.release(p, 11)
    assert t.marker(p) is None


@pytest.mark.skipif(os.name == "nt", reason="os.kill with signal 0 would end the process on Windows")
def test_a_marker_is_live_while_its_process_runs(tmp_path):
    t = tool(project(tmp_path))
    me = os.getpid()
    assert t.alive({"pid": me, "mark": t.process_mark(me)}) is True and t.alive({"pid": me}) is True
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    assert t.alive({"pid": child.pid}) is False, "its process has ended"
    for bad in ({}, {"pid": "12"}, {"pid": True}, {"pid": 0}, None):
        assert t.alive(bad) is False, bad
    if t.process_mark(me) is not None:   # Linux: the process id taken again by another process
        assert t.alive({"pid": me, "mark": "1"}) is False


def test_the_markers_of_every_worktree_are_read(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    other = tmp_path / "other"
    git(p, "worktree", "add", "-q", "-b", "wip/other", str(other))
    assert t.markers(p) == []
    t.claim(other, {"pid": os.getpid()})
    found = t.markers(p)
    assert [(f.resolve(), m["pid"]) for f, m, _ in found] == [(other.resolve(), os.getpid())]
    assert found[0][2] is (None if os.name == "nt" else True)
    assert (other / ".claude/state/suite_running.json").is_file() and not (p / ".claude/state").exists()


def test_the_last_run_and_its_duration_in_words(tmp_path):
    p = project(tmp_path)
    t = tool(p)
    assert t.last_run(p) is None
    t.write_last_run(p, {"result": "failed", "duration_seconds": 75})
    assert t.last_run(p) == {"result": "failed", "duration_seconds": 75}
    assert [t.duration_text(s) for s in (0.4, 59.6, 192, 3840)] == ["0 s", "1 min 0 s", "3 min 12 s", "1 h 4 min"]
    (p / ".claude/state/suite_last_run.json").write_text("not json", encoding="utf-8")
    assert t.last_run(p) is None


def test_the_tool_prints_the_run_in_progress_and_the_last_run(tmp_path, capsys):
    p = project(tmp_path)
    t = tool(p)
    t.write_last_run(p, {"result": "passed", "start": "2026-01-02T03:04:05", "duration_seconds": 192,
                         "log": "/x/suite_run.log"})
    t.claim(p, {"pid": os.getpid(), "start": "2026-01-02T04:00:00", "log": None})
    assert t.main(["--root", str(p)]) == 1
    out = capsys.readouterr().out
    assert f"a run in progress: process {os.getpid()}, started 2026-01-02T04:00:00" in out or os.name == "nt"
    assert "last run: passed, started 2026-01-02T03:04:05, took 3 min 12 s, its output in /x/suite_run.log" in out
    t.release(p, os.getpid())
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    t.claim(p, {"pid": child.pid, "start": "s"})
    t.main(["--root", str(p)])
    out = capsys.readouterr().out
    assert "a stale marker, whose process no longer runs: process" in out or os.name == "nt"
