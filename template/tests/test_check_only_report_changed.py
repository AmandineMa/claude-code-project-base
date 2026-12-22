"""Tests of tools/check_only_report_changed.py: after a checker returns, only its report changed.

Each test makes a git repository with the script, takes the snapshot, acts as the checker
would, and runs the check. The coordinator's use is tested too: commits by another hand
during the check, by allowed paths or named with --allow-commit, and each option given
more than once; and the task's job record, added to at its end by the hook after the launch
and by the coordinator, set aside.
"""
import datetime
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPORT = "work/demo/reports/VERIFY_parser.md"
SNAP = ".claude/state/snap_parser.json"
GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]


def repo(tmp_path):
    proj = tmp_path / "proj"
    (proj / "tools").mkdir(parents=True)
    shutil.copy(ROOT / "tools" / "check_only_report_changed.py", proj / "tools")
    shutil.copy(ROOT / "tools" / "project_paths.py", proj / "tools")
    (proj / ".gitignore").write_text(".claude/state/\n", encoding="utf-8")
    (proj / "work" / "demo").mkdir(parents=True)
    (proj / "work" / "demo" / "parser.md").write_text("# Parser\n", encoding="utf-8")
    (proj / "work" / "demo" / "JOB_demo.md").write_text("# Job\n", encoding="utf-8")
    subprocess.run([*GIT, "init", "-q"], cwd=proj, check=True)
    subprocess.run([*GIT, "add", "-A"], cwd=proj, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "start"], cwd=proj, check=True)
    (proj / "work" / "demo" / "JOB_demo.md").write_text("# Job\n\nLaunched the checker.\n", encoding="utf-8")
    return proj


def run(proj, *args):
    r = subprocess.run([sys.executable, "tools/check_only_report_changed.py", *args], cwd=proj,
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def write(proj, rel, text="x\n"):
    p = proj / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def launched(tmp_path):
    proj = repo(tmp_path)
    code, out = run(proj, "--snapshot", SNAP)
    assert code == 0, out
    return proj


def check(proj, *extra):
    return run(proj, "--check", SNAP, "--report", REPORT, *extra)


def commit(proj, message, *paths):
    """Commit the paths (all changes when none is named), as the coordinator would; the new hash."""
    subprocess.run([*GIT, "add", "--", *(paths or ["."])], cwd=proj, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", message], cwd=proj, check=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=proj, check=True, capture_output=True,
                          text=True).stdout.strip()


def test_only_the_report_passes(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT, "# Verify\n\nNo findings.\n")
    code, out = check(proj)
    assert code == 0 and "PASS" in out


def test_another_new_file_fails_and_is_named(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    write(proj, "work/demo/notes.md")
    code, out = check(proj)
    assert code == 1 and "- work/demo/notes.md" in out


def test_a_tracked_file_changed_fails(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    write(proj, "work/demo/parser.md", "# Parser, edited\n")
    code, out = check(proj)
    assert code == 1 and "- work/demo/parser.md" in out


def test_a_file_already_changed_at_launch_and_changed_again_fails(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    write(proj, "work/demo/JOB_demo.md", "# Job\n\nRewritten by the checker.\n")
    code, out = check(proj)
    assert code == 1 and "- work/demo/JOB_demo.md" in out


def test_a_change_undone_from_the_launch_state_fails(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    subprocess.run(["git", "checkout", "-q", "--", "work/demo/JOB_demo.md"], cwd=proj, check=True)
    assert check(proj)[0] == 1


def test_a_commit_of_allowed_paths_by_another_hand_passes_and_is_named(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    sha = commit(proj, "Job record: launched", "work/demo/JOB_demo.md")
    code, out = check(proj)
    assert code == 1 and f"the commit {sha[:12]} \"Job record: launched\"" in out
    assert "work/demo/JOB_demo.md, outside the report and the allowed paths" in out
    code, out = check(proj, "--allow", "work/demo/JOB_demo.md")
    assert code == 0, out
    assert f"- {sha[:12]} \"Job record: launched\": work/demo/JOB_demo.md" in out
    commit(proj, "Report", REPORT)   # a report committed during the check counts as written
    code, out = check(proj, "--allow", "work/demo/JOB_demo.md")
    assert code == 0 and "\"Report\": " + REPORT in out, out


def test_a_commit_that_changes_another_file_fails_and_is_named(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    write(proj, "work/demo/parser.md", "# Parser, edited\n")
    sha = commit(proj, "Job record and parser", "work/demo/JOB_demo.md", "work/demo/parser.md")
    code, out = check(proj, "--allow", "work/demo/JOB_demo.md")
    assert code == 1 and f"the commit {sha[:12]}" in out
    assert "changes work/demo/parser.md, outside the report" in out


def test_a_commit_named_with_allow_commit_passes_and_its_files_are_named(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    write(proj, "work/demo/parser.md", "# Parser, edited by the coordinator\n")
    first = commit(proj, "Parser", "work/demo/parser.md")
    second = commit(proj, "Job record", "work/demo/JOB_demo.md")
    code, out = check(proj, "--allow-commit", first[:7], "--allow-commit", "HEAD")
    assert code == 0, out
    assert f"- {first[:12]} \"Parser\", named with --allow-commit: work/demo/parser.md" in out
    assert f"- {second[:12]} \"Job record\", named with --allow-commit: work/demo/JOB_demo.md" in out
    assert check(proj, "--allow-commit", "HEAD")[0] == 1   # the first commit is not named
    write(proj, "work/demo/parser.md", "# Parser, changed again after the commit\n")
    code, out = check(proj, "--allow-commit", first, second)
    assert code == 1 and "- work/demo/parser.md" in out


def test_a_merge_counts_as_one_commit_against_its_first_parent(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    branch = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=proj, check=True,
                            capture_output=True, text=True).stdout.strip()
    subprocess.run([*GIT, "checkout", "-q", "-b", "side"], cwd=proj, check=True)
    write(proj, "work/other/reports/VERIFY_other.md")
    commit(proj, "Side work", "work/other")
    subprocess.run([*GIT, "checkout", "-q", branch], cwd=proj, check=True)
    subprocess.run([*GIT, "merge", "-q", "--no-ff", "-m", "Merge side", "side"], cwd=proj, check=True)
    code, out = check(proj, "--allow", "work/other")
    assert code == 0, out
    assert "\"Merge side\": work/other/reports/VERIFY_other.md" in out and "Side work" not in out


def test_another_branch_or_a_rewritten_history_fails(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    branch = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=proj, check=True,
                            capture_output=True, text=True).stdout.strip()
    subprocess.run([*GIT, "checkout", "-q", "-b", "elsewhere"], cwd=proj, check=True)
    code, out = check(proj)
    assert code == 1 and f"the checkout moved from {branch}" in out
    subprocess.run([*GIT, "checkout", "-q", branch], cwd=proj, check=True)
    subprocess.run([*GIT, "commit", "-q", "--amend", "-m", "start, rewritten"], cwd=proj, check=True)
    code, out = check(proj)
    assert code == 1 and "lost the snapshot's commit" in out


def test_allowed_paths_of_other_agents_pass(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT)
    write(proj, "work/other/reports/VERIFY_other.md")
    write(proj, "work/demo/JOB_demo.md", "# Job\n\nThe coordinator wrote meanwhile.\n")
    assert check(proj)[0] == 1
    code, out = check(proj, "--allow", "work/other", "work/demo/JOB_demo.md")
    assert code == 0, out
    code, out = check(proj, "--allow", "work/other", "--allow", "work/demo/JOB_demo.md")
    assert code == 0, out
    assert check(proj, "--allow", "work/demo/JOB_demo.md")[0] == 1


def test_no_report_and_nothing_else_exits_3(tmp_path):
    proj = launched(tmp_path)
    code, out = check(proj)
    assert code == 3 and "file_report.py" in out


def test_usage_errors_exit_2(tmp_path):
    proj = launched(tmp_path)
    assert run(proj, "--check", SNAP)[0] == 2
    assert run(proj, "--check", SNAP, "--report", "work/demo/parser.md")[0] == 2
    assert run(proj, "--check", ".claude/state/missing.json", "--report", REPORT)[0] == 2
    assert run(proj, "--snapshot", SNAP, "--report", REPORT)[0] == 2
    assert run(proj, "--snapshot", SNAP, "--allow-commit", "HEAD")[0] == 2
    write(proj, REPORT)
    code, out = check(proj, "--allow-commit", "HEAD")
    assert code == 2 and "not a commit made since the snapshot" in out
    code, out = check(proj, "--allow-commit", "no-such-commit")
    assert code == 2 and "names no commit" in out
    plain = tmp_path / "plain"
    (plain / "tools").mkdir(parents=True)
    shutil.copy(ROOT / "tools" / "check_only_report_changed.py", plain / "tools")
    shutil.copy(ROOT / "tools" / "project_paths.py", plain / "tools")
    code, out = run(plain, "--snapshot", "snap.json")
    assert code == 2 and "git" in out


def test_git_status_does_not_list_the_work_in_progress_name(tmp_path):
    proj = repo(tmp_path)
    shutil.copy(ROOT / ".gitignore", proj / ".gitignore")
    write(proj, REPORT + ".part", "# Verify\n\nHalf written.\n")
    listed = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=proj, check=True,
                            capture_output=True, text=True).stdout
    assert ".part" not in listed and "reports" not in listed


def test_a_report_left_under_its_work_in_progress_name_exits_3_and_is_named(tmp_path):
    proj = launched(tmp_path)
    write(proj, REPORT + ".part", "# Verify\n\nNo findings.\n")
    code, out = check(proj)
    assert code == 3 and f"still under its work-in-progress name, {REPORT}.part" in out
    (proj / (REPORT + ".part")).rename(proj / REPORT)
    code, out = check(proj)
    assert code == 0 and "PASS" in out, "the .gitignore without its rule: the name still counts as the report"


def hook_entry(proj, record="work/demo/JOB_demo.md"):
    """The launch written into the job record by the hook after it, after the snapshot (tools/job_record.py,
    append(), as .claude/hooks/after_agent.py calls it)."""
    spec = importlib.util.spec_from_file_location("job_record_for_the_check", ROOT / "tools" / "job_record.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    lines = ["- Agent a1b2, type `verifier`, in the background.", f"- Report due: `{REPORT}`."]
    assert module.append(proj / record, "Agent launched", lines, None, proj) == proj / record
    return f"### {datetime.date.today().isoformat()} - Agent launched, written by a hook"


@pytest.mark.parametrize("committed", [False, True])
def test_the_launch_hook_s_entry_after_the_snapshot_is_set_aside_and_named(tmp_path, committed):
    """A fault a project met: the check named the job record as changed by the checker, when the change was the
    launch hook's own entry, written after the snapshot. The record changed or committed at the snapshot."""
    proj = repo(tmp_path)
    if committed:
        commit(proj, "Job record", "work/demo/JOB_demo.md")
    assert run(proj, "--snapshot", SNAP)[0] == 0
    heading = hook_entry(proj)
    job = proj / "work/demo/JOB_demo.md"
    job.write_text(job.read_text(encoding="utf-8") + "\nLaunched to check the parser.\n", encoding="utf-8")
    write(proj, REPORT, "# Verify\n\nNo findings.\n")
    code, out = check(proj)
    assert code == 0, out
    assert out.splitlines()[-2:] == [
        "The task's job record was only added to at its end since the snapshot, and is set aside. Read that each "
        "entry added is a hook's or yours:", f"- work/demo/JOB_demo.md: \"{heading}\""]
    write(proj, "work/demo/parser.md", "# Parser, edited\n")
    code, out = check(proj)
    assert code == 1 and "- work/demo/parser.md" in out and f"- work/demo/JOB_demo.md: \"{heading}\"" in out
    (proj / REPORT).unlink()
    write(proj, "work/demo/parser.md", "# Parser\n")
    code, out = check(proj)
    assert code == 3 and out.splitlines()[-1] == f"- work/demo/JOB_demo.md: \"{heading}\""


def test_a_job_record_changed_before_its_end_of_another_task_or_with_an_older_snapshot_still_fails(tmp_path):
    proj = repo(tmp_path)
    write(proj, "work/other/JOB_other.md", "# Job other\n")
    commit(proj, "Another task", "work/other/JOB_other.md")
    assert run(proj, "--snapshot", SNAP)[0] == 0
    write(proj, REPORT)
    hook_entry(proj, "work/other/JOB_other.md")
    code, out = check(proj)
    assert code == 1 and "- work/other/JOB_other.md" in out and "set aside" not in out
    subprocess.run(["git", "checkout", "-q", "--", "work/other/JOB_other.md"], cwd=proj, check=True)
    job = proj / "work/demo/JOB_demo.md"
    hook_entry(proj)
    job.write_text(job.read_text(encoding="utf-8").replace("Launched the checker.", "Launched it."), encoding="utf-8")
    code, out = check(proj)
    assert code == 1 and "- work/demo/JOB_demo.md" in out and "set aside" not in out
    job.write_text("# Job\n\nLaunched the checker.\n", encoding="utf-8")
    hook_entry(proj)
    assert check(proj)[0] == 0
    snap = json.loads((proj / SNAP).read_text(encoding="utf-8"))
    del snap["records"]
    (proj / SNAP).write_text(json.dumps(snap), encoding="utf-8")
    code, out = check(proj)
    assert code == 1 and "- work/demo/JOB_demo.md" in out
