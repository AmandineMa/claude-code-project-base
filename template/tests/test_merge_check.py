"""Tests of the merge check of .claude/hooks/guard_git.py (its item 11): the main session's merge into the
default branch, and its push of it, go ahead only when a passing run of the suite tested the content
that would land, the tracking files left out (tools/suite_record.py). The project of these tests is
the one tests/test_guard_bash.py builds, with the record, the runner and a list of one quick command;
the session's folder is on a work branch, and the default branch has a worktree of its own, where the
merge runs. A refused merge starts the runner, tools/run_suite.py, detached, in the folder that holds
the content to land, the work branch's (decision 200); a test waits for that run to end (finished())."""
import json
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

from test_guard_bash import ROOT, git, log_rows, make_project, run_hook

PY = shlex.quote(sys.executable)
QUICK = [f"{PY} -c 'pass'"]
SLOW = [f"{PY} -c 'import time; time.sleep(3)'"]
MARKER = ".claude/state/suite_running.json"
LAST_RUN = ".claude/state/suite_last_run.json"


def suite_project(tmp_path, commands=QUICK, tracking="full"):
    """(the session's folder on wip/work, the worktree of main): the work branch holds one commit more than main."""
    proj = make_project(tmp_path, tracking=tracking)
    for name in ("suite_record.py", "run_suite.py"):
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    if commands is not None:
        (proj / "tools/suite.json").write_text(json.dumps({"commands": commands}) + "\n", encoding="utf-8")
    (proj / ".gitignore").write_text(".claude/state/\n__pycache__/\n", encoding="utf-8")
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "the suite's tools")
    git(proj, "update-ref", "refs/remotes/origin/main", "HEAD")   # the remote's main, as last fetched
    main = tmp_path / "main"
    git(proj, "switch", "-qc", "wip/work")
    git(proj, "worktree", "add", "-q", str(main), "main")
    (proj / "b.md").write_text("the work\n", encoding="utf-8")
    git(proj, "add", "b.md")
    git(proj, "commit", "-qm", "the work")
    return proj, main


def merge(proj, main, command="git merge --ff-only wip/work"):
    return run_hook(proj, "guard_git.py", command, cwd=main, session="s1")


def other_worktree(proj, tmp_path):
    """The folder of a second worktree of `proj`, on a new branch wip/other made from wip/work."""
    other = tmp_path / "other"
    git(proj, "worktree", "add", "-q", "-b", "wip/other", str(other), "wip/work")
    return other


def runner(folder):
    r = subprocess.run([sys.executable, "tools/run_suite.py"], cwd=folder, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def finished(folder, seconds=60):
    """The record of the last run in `folder` once its marker is gone: the run that the merge check started there
    has ended. The runner takes the marker before its start returns, and writes the record before it removes it."""
    deadline = time.monotonic() + seconds
    while (folder / MARKER).exists():
        assert time.monotonic() < deadline, "the run did not end"
        time.sleep(0.05)
    return json.loads((folder / LAST_RUN).read_text(encoding="utf-8"))


def under_way(folder, seconds=30):
    """Waits until the run in `folder` runs its first command, its log says so: from then on it records a signal."""
    deadline = time.monotonic() + seconds
    log = folder / ".claude/state/suite_run.log"
    while f"run_suite: {PY}" not in (log.read_text(encoding="utf-8") if log.exists() else ""):
        assert time.monotonic() < deadline, "the run did not start its first command"
        time.sleep(0.05)


def started_in(folder):
    return f"So the merge check has started that run itself, detached, in {folder.resolve()}, whose files are exactly"


def digest_of(proj, commit):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'tools'); import suite_record; "
                        f"print(suite_record.commit_digest('.', {commit!r}))"], cwd=proj, capture_output=True,
                       text=True, check=True)
    return r.stdout.strip()


def test_a_merge_into_the_default_branch_waits_for_a_passing_run_of_its_content(tmp_path):
    """No record: refused, with the digest and the absence of a record. The refusal starts the run itself
    (decision 200), in the work branch's folder, a worktree other than the one that merges; once it has
    passed, the same merge goes."""
    proj, main = suite_project(tmp_path)
    code, out, err = merge(proj, main)
    digest = digest_of(proj, "wip/work")
    assert code == 2 and digest and f"The content's digest, the tracking files left out: {digest}." in err
    assert "No worktree of this repository holds a record of a passing run" in err
    assert "the suite passes before every merge into main" in err and started_in(proj) in err
    assert "Once it has passed, run this same git merge again, which then goes ahead." in err
    assert finished(proj)["result"] == "passed"
    assert merge(proj, main) == (0, "", "")
    assert [r["result"] for r in log_rows(proj)] == ["refused", "passed"]


def test_a_record_of_other_content_is_named_and_does_not_count(tmp_path):
    """The run tested an earlier commit of the work: the commit that would land is other content. While the folder
    also holds a change no commit holds, the merge check starts no run there; once it holds none, it starts one."""
    proj, main = suite_project(tmp_path)
    runner(proj)
    tested = json.loads((proj / ".claude/state/suite_passed.json").read_text(encoding="utf-8"))
    (proj / "b.md").write_text("the work, changed after the run\n", encoding="utf-8")
    git(proj, "commit", "-qam", "the change")
    (proj / "b.md").write_text("the work, changed again, not committed\n", encoding="utf-8")
    code, out, err = merge(proj, main)
    assert code == 2 and f"The passing runs recorded tested other content: {tested['digest']} (" in err
    assert f"), in {proj}" in err and digest_of(proj, "wip/work") in err
    assert (f"The merge check started no run, since {proj.resolve()}, which has the commit to land checked out, also "
            "holds changes not yet committed, so a run there would test other content.") in err
    assert not (proj / MARKER).exists()
    (proj / "b.md").write_text("the work, changed after the run\n", encoding="utf-8")
    code, out, err = merge(proj, main)
    assert code == 2 and started_in(proj) in err and finished(proj)["result"] == "passed"
    assert merge(proj, main)[0] == 0, "the commit to land, once a run has passed on it, lands"


def test_the_tracking_files_do_not_count_in_the_content(tmp_path):
    proj, main = suite_project(tmp_path)
    runner(proj)
    (main / "records/STATE.md").write_text("Next: the merge.\n", encoding="utf-8")
    git(main, "commit", "-qam", "the state")
    code, out, err = merge(proj, main, "git merge --no-edit wip/work")
    assert code == 0, err


def test_a_merge_that_is_not_a_fast_forward_counts_the_merged_tree(tmp_path):
    """The default branch holds a commit the work branch lacks: the content is the tree of the merge, which a
    run in a folder that holds both commits tests."""
    proj, main = suite_project(tmp_path)
    (main / "c.md").write_text("on main\n", encoding="utf-8")
    git(main, "add", "c.md")
    git(main, "commit", "-qm", "on main")
    runner(proj)
    code, out, err = merge(proj, main, "git merge --no-edit wip/work")
    assert code == 2 and "No worktree" not in err and "tested other content" in err
    assert (f"main holds commits that the branch in {proj.resolve()} lacks and that change more than the tracking "
            f"files, so no folder holds the content of this merge. Merge main into that branch in {proj.resolve()} "
            "(git merge main)") in err and not (proj / MARKER).exists()
    trial = tmp_path / "trial"
    git(proj, "worktree", "add", "-q", "-b", "trial", str(trial), "main")
    git(trial, "merge", "-q", "--no-edit", "wip/work")
    runner(trial)
    assert merge(proj, main, "git merge --no-edit wip/work")[0] == 0
    assert merge(proj, main, "git merge --ff-only wip/work")[0] == 0, "git refuses it itself"


def test_a_push_of_the_default_branch_is_checked_and_tracking_files_alone_pass(tmp_path):
    """A push of main lands the pushed commit. One whose commits since the remote's main change only tracking
    files goes ahead with no record at all, as in a fresh container after a session's close. A refused push
    starts the run in the folder that has the pushed commit checked out."""
    proj, main = suite_project(tmp_path)
    (main / "records/STATE.md").write_text("Next: the push.\n", encoding="utf-8")
    git(main, "commit", "-qam", "the state")
    assert run_hook(proj, "guard_git.py", "git push origin main", cwd=main, session="s1")[0] == 0
    (proj / "b.md").write_text("the work, changed after its commit\n", encoding="utf-8")
    code, out, err = run_hook(proj, "guard_git.py", "git push origin wip/work:main", cwd=proj, session="s1")
    assert code == 2 and digest_of(proj, "wip/work") in err, "a refspec's source is what lands"
    assert "also holds changes not yet committed" in err and not (proj / MARKER).exists()
    git(proj, "checkout", "--", "b.md")
    git(main, "merge", "-q", "--no-edit", "wip/work")
    code, out, err = run_hook(proj, "guard_git.py", "git push origin main", cwd=main, session="s1")
    assert code == 2 and "this git push would bring onto main content" in err and started_in(main) in err
    assert finished(main)["result"] == "passed"
    assert run_hook(proj, "guard_git.py", "git push origin main", cwd=main, session="s1")[0] == 0
    assert run_hook(proj, "guard_git.py", "git push origin wip/work", cwd=proj, session="s1")[0] == 0, "not main"
    assert run_hook(proj, "guard_git.py", "git push --dry-run origin HEAD:main", cwd=proj, session="s1")[0] == 0


def test_a_refused_merge_starts_one_run_and_a_second_try_while_it_runs_starts_none(tmp_path):
    """Decision 200: the refusal starts one run, detached, and names its process, its log and its marker; the
    hook does not wait for it. A second try while it runs is refused and starts none: one run at a time."""
    proj, main = suite_project(tmp_path, commands=SLOW)
    began = time.monotonic()
    code, out, err = merge(proj, main)
    assert time.monotonic() - began < 3, "the hook does not wait for the run"
    pid = json.loads((proj / MARKER).read_text(encoding="utf-8"))["pid"]
    assert code == 2 and started_in(proj) in err and f"process {pid}, started " in err
    assert f"its output in {proj.resolve() / '.claude/state/suite_run.log'}" in err
    assert f"its marker {proj.resolve() / MARKER} is there" in err and f"stop the run: kill {pid}." in err
    code, out, err = merge(proj, main)
    assert code == 2 and f"A run of the suite is already in progress in {proj.resolve()} (process {pid}, " in err
    assert "so the merge check started none: one run at a time" in err and "started that run itself" not in err
    last = finished(proj)
    assert last["result"] == "passed" and last["pid"] == pid
    assert merge(proj, main) == (0, "", "")


def test_after_a_failed_run_on_the_same_content_no_run_starts(tmp_path):
    proj, main = suite_project(tmp_path, commands=[f"{PY} -c 'import sys; sys.exit(1)'"])
    assert started_in(proj) in merge(proj, main)[2]
    assert finished(proj)["result"] == "failed"
    code, out, err = merge(proj, main)
    assert code == 2 and (f"The merge check started no run, since the last run in {proj.resolve()} tested this same "
                          "content and failed") in err
    assert "Fix each failure, commit, then run this git merge again" in err and not (proj / MARKER).exists()


def test_a_commit_no_worktree_has_checked_out_gets_no_run(tmp_path):
    proj, main = suite_project(tmp_path)
    other = other_worktree(proj, tmp_path)
    (other / "d.md").write_text("d\n", encoding="utf-8")
    git(other, "add", "d.md")
    git(other, "commit", "-qm", "d")
    git(proj, "worktree", "remove", str(other))
    code, out, err = merge(proj, main, "git merge --ff-only wip/other")
    assert code == 2 and "The merge check started no run, since no worktree of this repository has the commit to " \
                         "land" in err
    assert "(git worktree add <folder> <branch>)" in err


def test_a_run_started_by_a_mistaken_command_stops_with_kill(tmp_path):
    """The refusal gives the run's process: kill stops it; the runner records the run as interrupted and removes
    its marker, so the next try of the same command starts a run again."""
    proj, main = suite_project(tmp_path, commands=[f"{PY} -c 'import time; time.sleep(60)'"])
    pid = int(re.search(r"stop the run: kill (\d+)\.", merge(proj, main)[2]).group(1))
    under_way(proj)
    os.kill(pid, signal.SIGTERM)
    last = finished(proj)
    assert last["result"] == "interrupted" and last["why"].startswith("stopped by SIGTERM")
    code, out, err = merge(proj, main)
    assert code == 2 and started_in(proj) in err
    under_way(proj)
    os.kill(json.loads((proj / MARKER).read_text(encoding="utf-8"))["pid"], signal.SIGTERM)
    assert finished(proj)["result"] == "interrupted"


def test_the_close_s_order_merges_main_into_the_work_branch_only_when_main_holds_more_than_tracking_files(tmp_path):
    """Suggestion 2. Main holds a commit of the state file and one of another file, which the work branch lacks:
    the refusal starts no run and asks for main merged into the work branch. The guard lets that merge through;
    the merge into main is then a fast-forward, whose refusal starts the run in the work branch's folder."""
    proj, main = suite_project(tmp_path)
    (main / "records/STATE.md").write_text("Next: the merge.\n", encoding="utf-8")
    git(main, "commit", "-qam", "the state")
    (main / "c.md").write_text("on main\n", encoding="utf-8")
    git(main, "add", "c.md")
    git(main, "commit", "-qm", "on main")
    code, out, err = merge(proj, main, "git merge --no-edit wip/work")
    assert code == 2 and "Merge main into that branch" in err and not (proj / MARKER).exists()
    assert run_hook(proj, "guard_git.py", "git merge --no-edit main", cwd=proj, session="s1")[0] == 0
    git(proj, "merge", "-q", "--no-edit", "main")
    code, out, err = merge(proj, main, "git merge --no-edit wip/work")
    assert code == 2 and started_in(proj) in err
    assert finished(proj)["result"] == "passed"
    assert merge(proj, main, "git merge --no-edit wip/work") == (0, "", "")


def test_with_light_tracking_the_to_do_file_is_left_out_of_the_content(tmp_path):
    """Suggestion 1: with light tracking, TODO.md is a tracking file. A commit of it alone on main changes no
    digest: its push goes ahead with no record, and so does a merge of a work branch tested without it. A
    commit of another file on main still counts."""
    proj, main = suite_project(tmp_path, tracking="light")
    (main / "TODO.md").write_text("- the next step\n", encoding="utf-8")
    git(main, "commit", "-qam", "the to-do file")
    assert run_hook(proj, "guard_git.py", "git push origin main", cwd=main, session="s1")[0] == 0
    runner(proj)
    assert merge(proj, main, "git merge --no-edit wip/work") == (0, "", "")
    (main / "c.md").write_text("on main\n", encoding="utf-8")
    git(main, "add", "c.md")
    git(main, "commit", "-qm", "on main")
    code, out, err = run_hook(proj, "guard_git.py", "git push origin main", cwd=main, session="s1")
    assert code == 2 and started_in(main) in err
    assert finished(main)["result"] == "passed"


def test_a_to_do_file_that_is_content_under_the_landing_content_s_own_tracking_counts(tmp_path):
    """A verifier's case: the session's folder keeps light tracking; a branch
    switches to full tracking, passes a run without TODO.md, then adds TODO.md as content. Under that branch's own
    answers TODO.md is content, which no run tested, so its merge waits for a run."""
    proj, main = suite_project(tmp_path, tracking="light")
    other = other_worktree(proj, tmp_path)
    text = (other / ".copier-answers.yml").read_text(encoding="utf-8").replace("tracking: light", "tracking: full")
    (other / ".copier-answers.yml").write_text(text, encoding="utf-8")
    git(other, "rm", "-q", "TODO.md")
    git(other, "commit", "-qam", "full tracking, no TODO.md")
    runner(other)
    (other / "TODO.md").write_text("content under full tracking\n", encoding="utf-8")
    git(other, "add", "TODO.md")
    git(other, "commit", "-qm", "TODO.md as content")
    code, out, err = merge(proj, main, "git merge --ff-only wip/other")
    assert code == 2 and started_in(other) in err, "a run of content without TODO.md lets content with it land"
    assert finished(other)["result"] == "passed"
    assert merge(proj, main, "git merge --ff-only wip/other") == (0, "", "")


def test_an_empty_list_or_none_checks_nothing(tmp_path):
    proj, main = suite_project(tmp_path, commands=[])
    assert merge(proj, main)[0] == 0
    (proj / "tools/suite.json").unlink()
    assert merge(proj, main)[0] == 0
    assert log_rows(proj) == []


def test_a_list_it_cannot_read_refuses_a_merge_into_the_default_branch_only(tmp_path):
    proj, main = suite_project(tmp_path)
    (proj / "tools/suite.json").write_text("{not json\n", encoding="utf-8")
    code, out, err = merge(proj, main)
    assert code == 2 and "Refused: the list of the suite's commands cannot be read (tools/suite.json is not JSON" in err
    assert run_hook(proj, "guard_git.py", "git push origin wip/work", cwd=proj, session="s1")[0] == 0


def test_what_lands_no_commit_now_is_not_checked(tmp_path):
    """--no-commit, --squash and the ends of a merge already begun; a merge already done; a merge on a work
    branch; a merge that stops on a conflict (its commit is checked when main is pushed)."""
    proj, main = suite_project(tmp_path)
    for command in ("git merge --no-commit wip/work", "git merge --squash wip/work", "git merge --abort",
                    "git merge --continue", "git merge main"):
        assert merge(proj, main, command)[0] == 0, command
    assert run_hook(proj, "guard_git.py", "git merge main", cwd=proj, session="s1")[0] == 0, "on wip/work"
    (main / "b.md").write_text("another b\n", encoding="utf-8")
    git(main, "add", "b.md")
    git(main, "commit", "-qm", "a conflicting b")
    assert merge(proj, main, "git merge --no-edit wip/work")[0] == 0, "a conflict: nothing lands now"


def test_a_merge_of_two_branches_or_of_a_shell_variable_is_refused(tmp_path):
    proj, main = suite_project(tmp_path)
    git(proj, "branch", "wip/other", "wip/work")
    code, out, err = merge(proj, main, "git merge wip/work wip/other")
    assert code == 2 and "it names 2 branches, which git merges in one commit" in err
    code, out, err = merge(proj, main, "git merge $BRANCH")
    assert code == 2 and "a shell variable names the branch" in err


def test_without_the_record_s_tool_beside_a_list_the_merge_goes_ahead_as_a_skip(tmp_path):
    proj, main = suite_project(tmp_path)
    (proj / "tools/suite_record.py").unlink()
    code, out, err = merge(proj, main)
    assert code == 0 and "guard_git: skipped its check: the merge check did not run: tools/suite_record.py is " \
                         "missing" in err
    assert [(r["result"], r["check"]) for r in log_rows(proj)][-1] == (
        "skipped", "the merge check did not run: tools/suite_record.py is missing")


def test_a_digest_git_cannot_take_refuses_the_merge_as_a_fault(tmp_path):
    proj, main = suite_project(tmp_path)
    path = proj / "tools/suite_record.py"
    text = path.read_text(encoding="utf-8")
    old = 'return _digest(top, lambda env: git(top, "read-tree", commit, env=env) is not None, full)'
    assert text.count(old) == 1
    path.write_text(text.replace(old, "return None"), encoding="utf-8")
    code, out, err = merge(proj, main)
    assert code == 2 and "git gave it no answer it can use (the digest of" in err
    assert [r["result"] for r in log_rows(proj)][-1] == "fault"
