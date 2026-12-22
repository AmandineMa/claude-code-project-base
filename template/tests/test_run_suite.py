"""Tests of tools/run_suite.py, the runner of the project's whole suite: a pass records; a failure
writes no passing record and prints the failure note; commands that change their own copy record
no pass; an empty list, or none, says the checks are off and exits 0; a missing command is a
failure with its error; and each exit code. Each run tests the last commit in a copy of its own,
gone after a pass, a failure, an error of the runner and a signal; a file written in the folder
during a run changes neither its result nor its record; a folder that holds changes no commit
holds is refused and records nothing, the tracking files left out; a copy an earlier run left is
removed at the next start. The record of every run, with its result, its duration and each
command's exit code; the marker of a run in progress, gone after a pass, a failure, an error of
the runner and a signal; a second start refused while a run is live; a stale marker said and
replaced; a start in the background that returns at once. Each runs the runner in a throwaway git
project that holds a copy of it, of tools/suite_record.py and of what the digest reads, with a
temporary folder of the test's own as the system's, where the runner makes its copies."""
import importlib.util
import json
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false"]
PY = shlex.quote(sys.executable)
RECORD = pathlib.Path(".claude/state/suite_passed.json")
LAST = pathlib.Path(".claude/state/suite_last_run.json")
MARKER = pathlib.Path(".claude/state/suite_running.json")


def git(cwd, *args):
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def project(tmp_path, commands=None):
    """A git project with the runner, the record and its list, `commands` (None: no list file)."""
    p = tmp_path / "proj"
    (p / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / ".claude/hooks/guard_git.py", p / ".claude/hooks/guard_git.py")
    (p / "tools").mkdir()
    for name in ("run_suite.py", "suite_record.py", "project_paths.py"):
        shutil.copy(ROOT / "tools" / name, p / "tools" / name)
    if commands is not None:
        (p / "tools/suite.json").write_text(json.dumps({"commands": commands}) + "\n", encoding="utf-8")
    (p / ".gitignore").write_text(".claude/state/\n__pycache__/\n", encoding="utf-8")
    (p / "a.md").write_text("a\n", encoding="utf-8")
    git(p, "init", "-q", "-b", "main")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "start")
    return p.resolve()   # as git gives the top of the repository


def temp_of(p):
    """The system's temporary folder as the runner of `p` is given it in a test: the folder of its copies."""
    folder = p.parent / "tmp"
    folder.mkdir(exist_ok=True)
    return folder


def run(p, *args):
    r = subprocess.run([sys.executable, str(p / "tools/run_suite.py"), *args], cwd=p, capture_output=True, text=True,
                       timeout=120, env=dict(os.environ, TMPDIR=str(temp_of(p))))
    return r.returncode, r.stdout, r.stderr


def copies(p):
    """The names of the copies of `p`'s runs that exist now."""
    return sorted(x.name for x in temp_of(p).glob("run_suite_copy_*"))


def worktrees(p):
    return [line.split(" ", 1)[1] for line in git(p, "worktree", "list", "--porcelain").splitlines()
            if line.startswith("worktree ")]


def head(p):
    return git(p, "rev-parse", "HEAD").strip()


def commit_all(p):
    git(p, "add", "-A")
    git(p, "commit", "-qm", "change")


def digest(p):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'tools'); import suite_record; "
                        "print(suite_record.content_digest())"], cwd=p, capture_output=True, text=True, check=True)
    return r.stdout.strip()


def record(p):
    path = p / RECORD
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def test_a_pass_records_the_content_it_ran_on(tmp_path):
    commands = [f"{PY} -c 'print(\"first ran\")'", f"{PY} -c 'print(\"second ran\")'"]
    p = project(tmp_path, commands)
    code, out, err = run(p)
    assert code == 0 and err == "", err
    assert "first ran" in out and "second ran" in out and "run_suite: passed. Recorded for the content" in out
    found = record(p)
    assert found["digest"] == digest(p) and found["commands"] == commands and found["time"]


def test_a_failure_writes_no_passing_record_and_prints_the_note(tmp_path):
    """Every command runs, the one that fails too; the note of tools/suite_record.py follows, once."""
    p = project(tmp_path, [f"{PY} -c 'raise SystemExit(3)'", f"{PY} -c 'print(\"still ran\")'"])
    code, out, err = run(p)
    assert code == 1 and "still ran" in out
    assert "run_suite: failed: " in out and "(exit 3). The passing record is not written." in out
    assert out.count("For the coordinator:") == 1
    assert ("1 of 2 suite commands failed. For the coordinator: list each failure, with its cause, where the skill "
            "close keeps the session's test failures, and where a cause is a gap in the pipeline, propose a hook, a "
            "skill step or a rule to the owner now, on a card. An agent gives each cause in its report.") in out
    assert record(p) is None


def test_commands_that_change_their_own_copy_record_no_pass(tmp_path):
    """A command that writes a file into the folder it runs in writes it into the run's copy: no pass is recorded,
    and the project's folder stays as it was."""
    p = project(tmp_path, [f"{PY} -c 'open(\"new.md\", \"w\").write(\"n\")'"])
    code, out, err = run(p)
    assert code == 1 and "the commands changed the files of their own copy" in out and record(p) is None
    assert "For the coordinator" not in out, "no command failed"
    assert last(p)["result"] == "content changed" and not (p / "new.md").exists() and copies(p) == []


def test_an_empty_list_or_none_says_the_checks_are_off_and_exits_0(tmp_path):
    p = project(tmp_path, [])
    code, out, err = run(p)
    assert code == 0 and "the suite's checks are off" in out and record(p) is None
    (p / "tools/suite.json").unlink()
    code, out, err = run(p)
    assert code == 0 and "is empty or missing: the suite's checks are off" in out and record(p) is None


def test_a_missing_command_is_a_failure_with_its_error(tmp_path):
    p = project(tmp_path, ["no-such-program-of-the-suite --x", "python3 -c 'unclosed"])
    code, out, err = run(p)
    assert code == 1 and record(p) is None
    assert "no-such-program-of-the-suite --x: could not start (FileNotFoundError" in out
    assert "could not start (ValueError: No closing quotation)" in out
    assert "2 of 2 suite commands failed. For the coordinator" in out


def test_each_exit_code(tmp_path):
    """0: a pass, or the checks off (above). 1: a failure (above). 2: its own fault: a list it cannot read, no
    git repository for the digest, or a wrong command line. 3 and 4: the refusals (below)."""
    p = project(tmp_path, [f"{PY} -c 'pass'"])
    code, out, err = run(p)
    assert code == 0
    (p / "tools/suite.json").write_text('{"commands": "python3 -m pytest -q"}\n', encoding="utf-8")
    code, out, err = run(p)
    assert code == 2 and 'tools/suite.json holds no list "commands" of command lines' in err and record(p)["digest"]
    (p / "tools/suite.json").write_text("not json\n", encoding="utf-8")
    code, out, err = run(p)
    assert code == 2 and "tools/suite.json is not JSON" in err
    (p / "tools/suite.json").write_text(json.dumps({"commands": [f"{PY} -c 'pass'"]}), encoding="utf-8")
    shutil.rmtree(p / ".git")
    code, out, err = run(p)
    assert code == 2 and "the content's digest cannot be taken" in err
    code, out, err = run(p, "--no-such-option")
    assert code == 2 and "unrecognized arguments" in err


def last(p):
    path = p / LAST
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def until(done, what, seconds=60):
    """Waits until done() holds; fails the test, naming `what`, after `seconds`."""
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, f"still waiting for {what} after {seconds} s"
        time.sleep(0.05)


def gone(p):
    return lambda: not (p / MARKER).exists()


def dead_pid():
    """The process id of a process that has ended and been waited for."""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


def test_every_run_is_recorded_with_its_result_duration_and_exit_codes(tmp_path):
    p = project(tmp_path, [f"{PY} -c 'import time; time.sleep(0.3)'"])
    code, out, err = run(p)
    found = last(p)
    assert code == 0 and found["result"] == "passed" and found["commands"][0]["exit"] == 0
    assert found["duration_seconds"] >= 0.3 and found["start"] <= found["end"] and found["digest"] == digest(p)
    assert found["digest_end"] == found["digest"] and found["log"] is None and found["commit"] == head(p)
    assert f"its record: {p / LAST}" in out
    (p / "tools/suite.json").write_text(json.dumps({"commands": [f"{PY} -c 'raise SystemExit(4)'", "no-such-program-x"]}),
                                        encoding="utf-8")
    commit_all(p)
    code, out, err = run(p)
    found = last(p)
    assert code == 1 and found["result"] == "failed"
    assert [c["exit"] for c in found["commands"]] == [4, None], "a command that could not start has no exit code"
    code, out, err = run(p)
    assert re.search(r"The last run took \d+ s \(failed, started ", out), "the next start gives the last run's duration"
    (p / "tools/suite.json").write_text(json.dumps({"commands": [f"{PY} -c 'open(\"n.md\", \"w\")'"]}),
                                        encoding="utf-8")
    commit_all(p)
    code, out, err = run(p)
    assert code == 1 and last(p)["result"] == "content changed"
    assert "changed the files of their own copy" in last(p)["why"]
    (p / "tools/suite.json").write_text("not json\n", encoding="utf-8")
    code, out, err = run(p)
    assert code == 2 and last(p)["result"] == "could not start" and "is not JSON" in last(p)["why"]


def test_a_start_after_a_run_near_the_time_limit_advises_the_detached_start(tmp_path):
    """The suite runs as a tracked background task of the session, which stops at 2 hours; a start whose last run
    took 90 percent of that or more says to start it detached (--background)."""
    p = project(tmp_path, [f"{PY} -c 'pass'"])
    advice = ("A tracked background task of the session stops at its time limit, 2 hours, and this run may pass it: "
              "start it detached instead, python3 tools/run_suite.py --background.")
    for took, said in ((6480, True), (7300, True), (6400, False), (60, False)):
        (p / LAST).parent.mkdir(parents=True, exist_ok=True)
        (p / LAST).write_text(json.dumps({"result": "passed", "start": "2026-01-02T03:04:05", "duration_seconds": took}),
                              encoding="utf-8")
        code, out, err = run(p)
        assert code == 0 and (advice in out) == said, (took, out)


def test_the_marker_names_the_run_while_it_runs_and_goes_after_it_even_after_a_failure(tmp_path):
    """The command copies the marker it finds in the project's folder, then fails."""
    seen_at, marker_at = tmp_path / "seen.json", tmp_path.resolve() / "proj" / MARKER
    p = project(tmp_path, [f"{PY} -c 'import shutil; shutil.copy(\"{marker_at}\", \"{seen_at}\"); "
                           "raise SystemExit(1)'"])
    code, out, err = run(p)
    seen = json.loads(seen_at.read_text(encoding="utf-8"))
    assert code == 1 and last(p)["result"] == "failed"
    assert seen["pid"] == last(p)["pid"] and seen["start"] and seen["background"] is False and seen["log"] is None
    assert not (p / MARKER).exists(), "the marker goes after a failing run"
    assert copies(p) == [] and worktrees(p) == [str(p)], "the copy goes after a failing run"


def test_the_marker_goes_after_an_error_of_the_runner(tmp_path, monkeypatch):
    p = project(tmp_path, [f"{PY} -c 'pass'"])
    monkeypatch.setattr(tempfile, "tempdir", str(temp_of(p)))
    monkeypatch.syspath_prepend(str(p / "tools"))
    spec = importlib.util.spec_from_file_location("run_suite_t", p / "tools/run_suite.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)

    def broken(*args, **kwargs):
        raise RuntimeError("a planted error")
    monkeypatch.setattr(runner.suite_record, "write_record", broken)
    assert runner.main([]) == 2
    found = last(p)
    assert found["result"] == "interrupted" and found["why"] == "an error of the runner: RuntimeError: a planted error"
    assert not (p / MARKER).exists() and copies(p) == []


@pytest.mark.skipif(os.name == "nt", reason="the signal and the session are those of a POSIX system")
def test_a_background_start_returns_at_once_and_its_run_is_recorded(tmp_path):
    p = project(tmp_path, [f"{PY} -c 'import time; time.sleep(3); print(\"slow command done\")'"])
    clock = time.monotonic()
    code, out, err = run(p, "--background")
    took = time.monotonic() - clock
    assert code == 0 and took < 2.5, f"the start returned after {took:.1f} s"
    marker = json.loads((p / MARKER).read_text(encoding="utf-8"))
    assert marker["background"] is True and marker["log"] == str(p / ".claude/state/suite_run.log")
    assert f"started in the background, process {marker['pid']}, started " in out and f"{p / LAST}" in out
    assert f"It tests the last commit, {head(p)[:12]}, in a copy of its own, {temp_of(p)}" in out
    assert last(p) is None, "the run has not ended yet"
    until(gone(p), "the end of the background run")
    found = last(p)
    assert found["result"] == "passed" and found["duration_seconds"] >= 3 and found["pid"] == marker["pid"]
    assert "slow command done" in (p / ".claude/state/suite_run.log").read_text(encoding="utf-8")
    assert record(p)["digest"] == digest(p) and found["commit"] == head(p) and copies(p) == []


@pytest.mark.skipif(os.name == "nt", reason="the signal and the session are those of a POSIX system")
def test_a_second_start_is_refused_while_a_run_is_live(tmp_path):
    p = project(tmp_path, [f"{PY} -c 'import time; time.sleep(4)'"])
    code, out, err = run(p, "--background")
    pid = json.loads((p / MARKER).read_text(encoding="utf-8"))["pid"]
    for args in ((), ("--background",)):
        code, out, err = run(p, *args)
        assert code == 3 and f"run_suite: refused: a run of the suite is in progress, process {pid}, started " in err
        assert json.loads((p / MARKER).read_text(encoding="utf-8"))["pid"] == pid, "the live run's marker stays"
    until(gone(p), "the end of the background run")
    assert last(p)["result"] == "passed"


def test_a_stale_marker_is_said_and_replaced(tmp_path):
    p = project(tmp_path, [f"{PY} -c 'pass'"])
    (p / MARKER).parent.mkdir(parents=True, exist_ok=True)
    stale = {"pid": dead_pid(), "start": "2026-01-02T03:04:05", "log": None, "background": False}
    (p / MARKER).write_text(json.dumps(stale), encoding="utf-8")
    code, out, err = run(p)
    assert code == 0 and f"run_suite: a stale marker, {p / MARKER}: its run (process {stale['pid']}, started " \
                          "2026-01-02T03:04:05" in out and "replaced." in out
    assert not (p / MARKER).exists() and last(p)["result"] == "passed"


@pytest.mark.skipif(os.name == "nt", reason="the signal and the session are those of a POSIX system")
def test_a_signal_ends_the_run_as_interrupted_and_removes_its_marker(tmp_path):
    p = project(tmp_path, [f"{PY} -c 'import time; print(\"waiting\", flush=True); time.sleep(60)'"])
    code, out, err = run(p, "--background")
    pid = json.loads((p / MARKER).read_text(encoding="utf-8"))["pid"]
    log = p / ".claude/state/suite_run.log"
    until(lambda: "waiting" in log.read_text(encoding="utf-8"), "the command's start")
    os.kill(pid, signal.SIGTERM)
    until(gone(p), "the end of the stopped run")
    found = last(p)
    assert found["result"] == "interrupted" and found["why"].startswith("stopped by SIGTERM during ")
    assert record(p) is None and copies(p) == [] and worktrees(p) == [str(p)]


def test_a_run_tests_the_last_commit_in_a_copy_of_its_own_removed_after_it(tmp_path):
    """The commands run from the top of a detached worktree of the last commit, in the system's temporary folder,
    with PWD set to it; after the run neither the folder nor its entry among the worktrees is left."""
    p = project(tmp_path, [f"{PY} -c 'import os; print(\"cwd=\" + os.getcwd()); print(\"pwd=\" + os.environ[\"PWD\"]); "
                           "print(\"a.md=\" + open(\"a.md\").read().strip())'"])
    code, out, err = run(p)
    assert code == 0 and err == "", err
    cwd = pathlib.Path(re.search(r"^cwd=(.*)$", out, re.M).group(1))
    assert f"pwd={cwd}" in out and "a.md=a" in out and f"the commit {head(p)[:12]}, in " in out
    assert cwd.parent == temp_of(p) and cwd.name.startswith("run_suite_copy_")
    assert last(p)["commit"] == head(p) and record(p)["digest"] == digest(p)
    assert copies(p) == [] and worktrees(p) == [str(p)], "the copy and its worktree's entry go after the run"


def test_a_file_written_in_the_folder_during_a_run_changes_neither_its_result_nor_its_record(tmp_path):
    """The run tests its copy, so the files the session writes in the folder while it runs, as a card's answer does,
    change nothing it tests or records. In the foreground the command itself writes into the folder; in the
    background the test writes there while the command waits."""
    target = tmp_path.resolve() / "proj"
    p = project(tmp_path, [f"{PY} -c 'open(\"{target / 'a.md'}\", \"w\").write(\"changed\"); "
                           f"open(\"{target / 'answer.md'}\", \"w\").write(\"an answer\")'"])
    before = digest(p)
    code, out, err = run(p)
    assert code == 0 and last(p)["result"] == "passed" and record(p)["digest"] == before == last(p)["digest_end"]
    assert (p / "a.md").read_text(encoding="utf-8") == "changed" and (p / "answer.md").is_file() and copies(p) == []
    code, out, err = run(p)
    assert code == 4 and record(p)["digest"] == before, "the next start refuses the changes no commit holds"
    flag = tmp_path / "go"
    q = project(tmp_path / "background", [
        f"{PY} -c 'import os, time; print(\"waiting\", flush=True); "
        f"[time.sleep(0.05) for _ in range(1200) if not os.path.exists(\"{flag}\")]; "
        "print(\"a.md in the copy: \" + open(\"a.md\").read().strip())'"])
    before = digest(q)
    code, out, err = run(q, "--background")
    log = q / ".claude/state/suite_run.log"
    until(lambda: "waiting" in log.read_text(encoding="utf-8"), "the command's start")
    (q / "a.md").write_text("changed during the run\n", encoding="utf-8")
    (q / "answer.md").write_text("an answer\n", encoding="utf-8")
    flag.write_text("", encoding="utf-8")
    until(gone(q), "the end of the background run")
    assert last(q)["result"] == "passed" and record(q)["digest"] == before != digest(q)
    assert "a.md in the copy: a" in log.read_text(encoding="utf-8") and copies(q) == []


def tracking_file(p):
    """The state file, a tracking file in every project: its path from the top."""
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'tools'); import project_paths; "
                        "print(project_paths.state())"], cwd=p, capture_output=True, text=True, check=True)
    return r.stdout.strip()


def test_a_folder_with_changes_no_commit_holds_is_refused_and_records_nothing(tmp_path):
    """Both starts refuse, with exit 4, a change to a committed file and a new file git does not ignore: no record,
    no marker, no copy. An ignored file and a tracking file do not count."""
    p = project(tmp_path, [f"{PY} -c 'pass'"])
    said = "run_suite: refused: this folder holds changes to its content that no commit holds"
    for name in ("a.md", "new.md"):
        (p / name).write_text("changed\n", encoding="utf-8")
        for args in ((), ("--background",)):
            code, out, err = run(p, *args)
            assert code == 4 and said in err and f"the last commit's, {head(p)[:12]}, " in err, (name, args, err)
            assert last(p) is None and record(p) is None and not (p / MARKER).exists() and copies(p) == []
        (p / "a.md").write_text("a\n", encoding="utf-8")
        (p / "new.md").unlink(missing_ok=True)
    (p / ".claude/state").mkdir(parents=True, exist_ok=True)
    (p / ".claude/state/note.json").write_text("{}\n", encoding="utf-8")
    state = p / tracking_file(p)
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text("# State\n", encoding="utf-8")
    code, out, err = run(p)
    assert code == 0 and record(p)["digest"] == digest(p), "an ignored file and a tracking file do not count"


def copy_of(p):
    """The folder of the copy of `p`'s runs, as the runner names it."""
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'tools'); import run_suite; "
                        "print(run_suite.copy_folder())"], cwd=p, capture_output=True, text=True, check=True,
                       env=dict(os.environ, TMPDIR=str(temp_of(p))))
    return pathlib.Path(r.stdout.strip())


def test_a_copy_an_earlier_run_left_is_removed_at_the_next_start(tmp_path):
    """A run stopped by a kill it cannot catch leaves its copy; the next start removes it, also one whose folder is
    gone, and runs. A folder of that name that git does not know as a worktree stays, and the start says so."""
    p = project(tmp_path, [f"{PY} -c 'pass'"])
    left = copy_of(p)
    assert left.parent == temp_of(p)
    git(p, "worktree", "add", "--detach", "-q", str(left), "HEAD")
    (left / "junk.md").write_text("left by a stopped run\n", encoding="utf-8")
    code, out, err = run(p)
    assert code == 0 and copies(p) == [] and worktrees(p) == [str(p)], (out, err)
    git(p, "worktree", "add", "--detach", "-q", str(left), "HEAD")
    shutil.rmtree(left)
    code, out, err = run(p)
    assert code == 0 and copies(p) == [] and worktrees(p) == [str(p)], (out, err)
    left.mkdir()
    (left / "junk.md").write_text("not a worktree\n", encoding="utf-8")
    code, out, err = run(p)
    assert code == 2 and last(p)["result"] == "could not start" and f"the copy that an earlier run left, {left}" in err
    assert f"remove it with git worktree remove --force {left}, or with rm -r" in out and (left / "junk.md").is_file()
