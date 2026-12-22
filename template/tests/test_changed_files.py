"""Tests of tools/changed_files.py, the shared reader of the files one Bash command changed: the
state of the repository by git, its record by the call's "tool_use_id", the sweep of old records,
and the two readings, changes() for the checker's write guard and written() for the skill guard
and the write hook."""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", "-c", "commit.gpgsign=false"]


def reader():
    spec = importlib.util.spec_from_file_location("changed_files_t", ROOT / "tools" / "changed_files.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def repo(path, commit=True):
    path.mkdir(parents=True, exist_ok=True)
    (path / ".gitignore").write_text(".claude/state/\n", encoding="utf-8")
    (path / "README.md").write_text("# demo\n", encoding="utf-8")
    subprocess.run([*GIT, "init", "-q"], cwd=path, check=True)
    if commit:
        subprocess.run([*GIT, "add", "-A"], cwd=path, check=True)
        subprocess.run([*GIT, "commit", "-q", "-m", "start"], cwd=path, check=True)
    return path


def test_the_state_lists_each_file_git_status_lists_with_its_size_and_time(tmp_path):
    cf, root = reader(), repo(tmp_path / "r")
    (root / "README.md").write_text("# changed\n", encoding="utf-8")
    (root / "new dir").mkdir()
    (root / "new dir" / "n.txt").write_text("xyz", encoding="utf-8")
    found = cf.state(root)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    assert found["repository"] is True and found["head"] == head
    assert found["files"]["README.md"][0] == " M" and found["files"]["README.md"][1] == len("# changed\n")
    assert found["files"]["new dir/n.txt"][:2] == ["??", 3], "untracked, every file of a new folder"
    assert ".gitignore" not in found["files"], "a clean file is not listed"


def test_no_repository_at_the_root_is_no_state(tmp_path):
    cf = reader()
    (tmp_path / "plain").mkdir()
    assert cf.state(tmp_path / "plain") == {"repository": False}
    outer = repo(tmp_path / "outer")
    (outer / "inner").mkdir()
    assert cf.state(outer / "inner") == {"repository": False}, "the root inside another repository"
    assert cf.state(repo(tmp_path / "empty", commit=False))["head"] == "none", "a repository with no commit yet"


def test_git_runs_without_the_optional_locks_and_two_runs_fit_in_a_hook_s_time(tmp_path, monkeypatch):
    cf, root = reader(), repo(tmp_path / "r")
    assert cf.GIT_SECONDS == 12 and 2 * cf.GIT_SECONDS < 30
    calls = tmp_path / "calls.txt"
    wrapper = tmp_path / "bin" / "git"
    wrapper.parent.mkdir()
    wrapper.write_text(f'#!/bin/sh\necho "$@" >> {calls}\nexec {shutil.which("git")} "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", f"{wrapper.parent}:{os.environ['PATH']}")
    assert cf.state(root)["repository"] is True
    lines = calls.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and all(x.startswith("--no-optional-locks ") for x in lines)


def test_git_past_its_time_raises(tmp_path, monkeypatch):
    cf, root = reader(), repo(tmp_path / "r")
    slow = tmp_path / "bin" / "git"
    slow.parent.mkdir()
    slow.write_text("#!/bin/sh\nexec sleep 5\n", encoding="utf-8")
    slow.chmod(0o755)
    monkeypatch.setenv("PATH", f"{slow.parent}:{os.environ['PATH']}")
    cf.GIT_SECONDS = 0.5
    with pytest.raises(subprocess.TimeoutExpired):
        cf.state(root)


def test_the_record_is_kept_by_the_call_s_id_and_removed_on_request(tmp_path):
    cf, root = reader(), repo(tmp_path / "r")
    data = {"tool_use_id": "toolu_01ABC123"}
    found = cf.before(data, root)
    record = root / ".claude" / "state" / "shell_toolu_01ABC123.json"
    assert json.loads(record.read_text(encoding="utf-8")) == found
    assert cf.recorded(data, root) == found and record.is_file(), "read side by side: not removed"
    assert cf.recorded(data, root, remove=True) == found and not record.exists()
    assert cf.recorded(data, root) is None
    for bad in ({}, {"tool_use_id": ""}, {"tool_use_id": "../x"}, {"tool_use_id": 5}):
        with pytest.raises(ValueError):
            cf.before(bad, root)
        with pytest.raises(ValueError):
            cf.recorded(bad, root)
    assert cf.before({"tool_use_id": "toolu_2"}, tmp_path / "plain") == {"repository": False}, \
        "no repository: the record says so, for the hook after the command"


def test_a_new_record_sweeps_the_records_older_than_an_hour(tmp_path):
    cf, root = reader(), repo(tmp_path / "r")
    folder = root / ".claude" / "state"
    folder.mkdir(parents=True)
    old, recent, other = folder / "shell_old.json", folder / "shell_recent.json", folder / "hook_log.jsonl"
    for p in (old, recent, other):
        p.write_text("{}", encoding="utf-8")
    long_ago = time.time() - cf.KEEP_SECONDS - 60
    os.utime(old, (long_ago, long_ago))
    os.utime(other, (long_ago, long_ago))
    cf.before({"tool_use_id": "toolu_3"}, root)
    assert not old.exists() and recent.exists() and other.exists()


def test_changes_names_each_file_that_came_went_or_changed_and_a_move_of_the_commit(tmp_path):
    cf, root = reader(), repo(tmp_path / "r")
    (root / "kept.md").write_text("dirty before\n", encoding="utf-8")
    earlier = cf.state(root)
    (root / "README.md").unlink()
    (root / "n.txt").write_text("x", encoding="utf-8")
    (root / "kept.md").write_text("dirty before, and changed by the command\n", encoding="utf-8")
    (root / "work/t/reports").mkdir(parents=True)
    (root / "work/t/reports/VERIFY_x.md").write_text("x", encoding="utf-8")
    (root / ".claude/state").mkdir(parents=True)
    (root / ".claude/state/x.json").write_text("x", encoding="utf-8")
    subprocess.run([*GIT, "commit", "-q", "--allow-empty", "-m", "x"], cwd=root, check=True)
    found = cf.changes(earlier, cf.state(root), root, skip=lambda rel: rel.startswith("work/t/reports/"))
    assert found[:3] == [("README.md", "removed"), ("kept.md", "changed"), ("n.txt", "new")]
    assert len(found) == 4 and found[3][1] == "moved" and found[3][0].startswith("the commit checked out (")


def test_written_gives_the_files_the_command_created_or_changed(tmp_path):
    cf, root = reader(), repo(tmp_path / "r")
    (root / "dirty.md").write_text("before\n", encoding="utf-8")
    earlier = cf.state(root)
    (root / "README.md").write_text("# changed by the command\n", encoding="utf-8")
    (root / "a").mkdir()
    (root / "a" / "new.md").write_text("new\n", encoding="utf-8")
    (root / "gone.md").write_text("x", encoding="utf-8")
    (root / "gone.md").unlink()
    assert cf.written(earlier, cf.state(root)) == ["README.md", "a/new.md"], \
        "a file dirty before and untouched is not the command's"
    (root / "dirty.md").write_text("before, and after\n", encoding="utf-8")
    assert "dirty.md" in cf.written(earlier, cf.state(root))


def test_a_file_written_and_committed_by_the_command_is_clean_after_it(tmp_path):
    """The docstring's limit: written() leaves it out; changes() still names the commit's move."""
    cf, root = reader(), repo(tmp_path / "r")
    earlier = cf.state(root)
    (root / "c.md").write_text("x", encoding="utf-8")
    subprocess.run([*GIT, "add", "c.md"], cwd=root, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "c"], cwd=root, check=True)
    later = cf.state(root)
    assert cf.written(earlier, later) == []
    assert [how for _, how in cf.changes(earlier, later, root)] == ["moved"]
