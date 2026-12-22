"""Tests of tools/start.py, the start's mechanical steps: the branch (fetch and fast-forward on
the default branch, the worktree of the default branch from a wip/ branch, the branch notice on
any other branch), the pipeline the session loaded and the branches whose pipeline differs, a
newer version of the base, the checks, the suite's line, the records, and this session's
record, which the record-first guard reads (tests/test_guard_git.py, item 9)."""
import datetime
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "init.defaultBranch=main",
       "-c", "commit.gpgsign=false"]
TODAY = datetime.date.today().isoformat()
LAST = "# Session 2026-12-01\n\n## Seating\n\n- x\n\n## Closing entry\n\n- Next: the plan's phase 2.\n"


def git(cwd, *args):
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def project(tmp_path, answers="default_branch: main\ntracking: full\n"):
    proj = tmp_path / "proj"
    (proj / "tools").mkdir(parents=True)
    for name in ("start.py", "project_paths.py"):
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    (proj / ".copier-answers.yml").write_text(answers, encoding="utf-8")
    (proj / "records" / "sessions").mkdir(parents=True)
    (proj / "records" / "STATE.md").write_text("# State\n\nNext, first: review the plan.\n", encoding="utf-8")
    (proj / "records" / "sessions" / "SESSION_2026-12-01.md").write_text(LAST, encoding="utf-8")
    (proj / ".gitignore").write_text(".claude/state/\n", encoding="utf-8")
    git(tmp_path, "init", "-q", str(proj))
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "start")
    return proj


def remote_ahead(tmp_path, proj):
    """A bare origin with one commit more than the project's main."""
    bare = tmp_path / "origin.git"
    git(tmp_path, "clone", "-q", "--bare", str(proj), str(bare))
    git(proj, "remote", "add", "origin", str(bare))
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(bare), str(other))
    (other / "new.txt").write_text("new\n", encoding="utf-8")
    git(other, "add", "new.txt")
    git(other, "commit", "-qm", "new")
    git(other, "push", "-q", "origin", "main")
    return git(other, "rev-parse", "HEAD")


def run(proj, *args):
    r = subprocess.run([sys.executable, str(proj / "tools" / "start.py"), *args], cwd=proj, capture_output=True,
                       text=True)
    return r.returncode, r.stdout + r.stderr


def test_on_the_default_branch_it_fetches_fast_forwards_and_starts_the_record(tmp_path):
    proj = project(tmp_path)
    head = remote_ahead(tmp_path, proj)
    code, out = run(proj, "--session", "s1")
    assert code == 0
    assert "git fetch origin: done." in out and "git merge --ff-only origin/main" in out
    assert git(proj, "rev-parse", "HEAD") == head
    assert "State (records/STATE.md): Next, first: review the plan." in out
    assert "SESSION_2026-12-01.md, closing entry:\n- Next: the plan's phase 2." in out
    record = proj / "records" / "sessions" / f"SESSION_{TODAY}.md"
    text = record.read_text(encoding="utf-8")
    assert text.startswith(f"# Session {TODAY}\n\n## Seating\n\n- Session id: s1.\n") and "Branch: main" in text
    assert json.loads((proj / ".claude/state/start_s1.json").read_text(encoding="utf-8"))["record"] == str(record)


def test_a_second_session_of_the_day_gets_the_next_number(tmp_path):
    proj = project(tmp_path)
    run(proj, "--session", "s1")
    code, out = run(proj, "--session", "s2")
    record = proj / "records" / "sessions" / f"SESSION_{TODAY}_2.md"
    assert code == 0 and record.read_text(encoding="utf-8").startswith(f"# Session {TODAY} (2)\n")


def test_with_no_remote_nothing_is_fetched(tmp_path):
    code, out = run(project(tmp_path))
    assert code == 0 and "Remote: none named origin, so nothing was fetched." in out and "git fetch" not in out


def test_on_a_wip_branch_it_updates_the_worktree_of_the_default_branch(tmp_path):
    proj = project(tmp_path)
    head = remote_ahead(tmp_path, proj)
    main = tmp_path / "main-wt"
    git(proj, "switch", "-qc", "wip/task")
    git(proj, "worktree", "add", "-q", str(main), "main")
    code, out = run(proj, "--session", "s1")
    assert code == 0 and git(main, "rev-parse", "HEAD") == head
    assert (main / "records" / "sessions" / f"SESSION_{TODAY}.md").is_file()
    assert not (proj / "records" / "sessions" / f"SESSION_{TODAY}.md").exists()


def test_on_a_wip_branch_without_a_worktree_it_says_how_to_make_one(tmp_path):
    proj = project(tmp_path)
    git(proj, "switch", "-qc", "wip/task")
    code, out = run(proj, "--session", "s1")
    assert code == 0 and "No worktree of main: make one (git worktree add" in out
    assert "is not started" in out and not (proj / "records" / "sessions" / f"SESSION_{TODAY}.md").exists()


def test_on_another_branch_it_fetches_merges_nothing_and_gives_the_branch_notice(tmp_path):
    proj = project(tmp_path)
    ahead = remote_ahead(tmp_path, proj)
    git(proj, "switch", "-qc", "claude/own-branch")
    before = git(proj, "rev-parse", "HEAD")
    code, out = run(proj, "--session", "s1")
    assert code == 0 and "Branch notice: this session started on claude/own-branch" in out
    assert "section 9.7; the skill close, section 4, item 1" in out and "git fetch origin: done." in out
    assert git(proj, "rev-parse", "HEAD") == before and git(proj, "rev-parse", "origin/main") == ahead
    assert "git merge --ff-only" not in out and "git fetch origin main" not in out, "origin/main came with the fetch"


def commit_files(proj, files, message="x"):
    for rel, text in files.items():
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        (proj / rel).write_text(text, encoding="utf-8")
    git(proj, "add", *files)
    git(proj, "commit", "-qm", message)


def rules(version):
    return f"# Rules in force - demo (version {version})\n\n## 1. Reports\n"


def piped(tmp_path):
    """A project whose main holds a rules file, version 6, and one hook."""
    proj = project(tmp_path)
    commit_files(proj, {"records/RULES.md": rules(6), ".claude/hooks/a.py": "print('a')\n"})
    return proj


def test_the_pipeline_line_names_the_rules_version_and_the_branch(tmp_path):
    proj = piped(tmp_path)
    for branch in ("main", "wip/task", "claude/own"):
        if branch != "main":
            git(proj, "switch", "-qc", branch)
        code, out = run(proj, "--session", "s1")
        lines = out.splitlines()
        assert code == 0 and lines[1].startswith("Branch: ") and \
            lines[2] == f"Pipeline: rules version 6 and the hooks and skills of the branch {branch}.", branch
    assert "- Pipeline: rules version 6" in (proj / "records" / "sessions" / f"SESSION_{TODAY}.md").read_text(
        encoding="utf-8"), "the record's seating holds it"
    git(proj, "switch", "-q", "--detach", "main")
    (proj / "records" / "RULES.md").unlink()
    code, out = run(proj)
    assert "Pipeline: rules version unknown and the hooks and skills of a detached HEAD (commit " in out


def test_a_wip_branch_with_another_pipeline_gets_a_notice(tmp_path):
    proj = piped(tmp_path)
    for branch, files in (("wip/hooks", {".claude/hooks/a.py": "print('b')\n"}),
                          ("wip/rules", {"records/RULES.md": rules(7)}),
                          ("wip/work", {"work/notes.md": "notes\n"})):
        git(proj, "switch", "-qc", branch, "main")
        commit_files(proj, files)
    git(proj, "switch", "-q", "main")
    git(proj, "branch", "wip/same", "main")
    code, out = run(proj, "--session", "s1")
    assert code == 0
    assert ("Pipeline notice: the branch wip/hooks holds other hooks, skills or rules (rules version 6). This "
            "session runs this folder's. Say so in your opening message; to run that branch's pipeline, start the "
            "session in a folder on it.") in out
    assert "the branch wip/rules holds other hooks, skills or rules (rules version 7)" in out
    assert "wip/work holds" not in out and "wip/same holds" not in out, "the same pipeline: no notice"
    git(proj, "switch", "-q", "wip/hooks")
    code, out = run(proj, "--session", "s2")
    step = out.split("Remote:")[0]   # the branch step's lines, before those of the records
    assert "the branch wip/hooks holds" not in step and "the branch wip/rules holds" in step, "from a wip/ branch"
    assert "the branch wip/same holds" not in step, "a branch merged into this commit holds its pipeline's past"
    assert "Pipeline notice: main holds" not in step, "on a wip/ branch, main's other pipeline is the work's own"


def test_a_wip_branch_only_on_origin_is_compared_after_the_fetch(tmp_path):
    proj = piped(tmp_path)
    remote_ahead(tmp_path, proj)
    other = tmp_path / "other"
    git(other, "switch", "-qc", "wip/remote")
    commit_files(other, {"records/RULES.md": rules(8)})
    git(other, "push", "-q", "origin", "wip/remote")
    code, out = run(proj, "--session", "s1")
    assert code == 0 and "the branch origin/wip/remote holds other hooks, skills or rules (rules version 8)" in out


def test_on_another_branch_it_warns_what_a_move_to_the_default_branch_would_load(tmp_path):
    """The live case: a session started on the cloud session's own branch, which held the work branch's hooks,
    moved to main, where two of the hooks it had loaded did not exist, and each command then printed an error."""
    proj = piped(tmp_path)
    git(proj, "switch", "-qc", "wip/work")
    commit_files(proj, {".claude/hooks/after_bash.py": "x\n", ".claude/hooks/guard_other.py": "x\n",
                        "records/RULES.md": rules(7)})
    git(proj, "switch", "-qc", "claude/own")
    code, out = run(proj, "--session", "s1")
    assert code == 0 and "Branch notice: this session started on claude/own" in out
    assert ("Pipeline notice: main holds other hooks, skills or rules (rules version 6) than this branch, whose "
            "pipeline this session loaded. Moved to main, this folder would run main's files for the hooks loaded "
            "at this start, and these are missing there, so each call they hook would print an error: after_bash.py, "
            "guard_other.py. Move instead to wip/work, which holds this same pipeline, with main in a worktree; else "
            "start a fresh session in a folder on main, which loads main's pipeline.") in out
    assert "the branch wip/work holds" not in out
    work = git(proj, "rev-parse", "wip/work")
    git(proj, "branch", "-q", "-D", "wip/work")
    git(proj, "update-ref", "refs/remotes/origin/wip/work", work)
    code, out = run(proj, "--session", "s1b")
    assert "Move instead to wip/work, which holds" in out, "a branch only on origin, named as git switch takes it"
    git(proj, "branch", "-q", "wip/work", work)
    git(proj, "update-ref", "-d", "refs/remotes/origin/wip/work")
    git(proj, "switch", "-qc", "claude/other", "main")
    code, out = run(proj, "--session", "s2")
    assert "Pipeline notice: main holds" not in out, "the same pipeline as main"
    git(proj, "branch", "-q", "-D", "main")
    git(proj, "switch", "-q", "claude/own")
    git(proj, "branch", "-q", "-D", "wip/work")
    git(proj, "update-ref", "refs/remotes/origin/main", "claude/other")
    code, out = run(proj, "--session", "s3")
    assert "Pipeline notice: origin/main holds other hooks" in out and "Move instead" not in out, "main only on origin"


def test_in_a_clone_of_its_own_branch_alone_it_fetches_the_default_branch_to_compare(tmp_path):
    """records/pipeline_failures.md, entry 9: a cloud session's clone held its own branch alone, so the start had
    no main to compare the pipeline it loaded with, and gave no notice. It now fetches main by name; with
    nothing to compare, its notice says so and what to do."""
    proj = piped(tmp_path)
    git(proj, "switch", "-qc", "claude/own")
    commit_files(proj, {".claude/hooks/after_bash.py": "x\n"})
    bare = tmp_path / "origin.git"
    git(tmp_path, "clone", "-q", "--bare", str(proj), str(bare))
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", "--single-branch", "--branch", "claude/own", str(bare), str(clone))
    code, out = run(clone, "--session", "s1")
    assert code == 0 and "git fetch origin: done." in out and "git fetch origin main: done." in out
    assert ("Pipeline notice: origin/main holds other hooks, skills or rules (rules version 6) than this branch, "
            "whose pipeline this session loaded.") in out and "would print an error: after_bash.py." in out
    assert "Start a fresh session in a folder on main instead, which loads main's pipeline." in out
    git(clone, "update-ref", "-d", "refs/remotes/origin/main")
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    code, out = run(clone, "--session", "s2")
    assert code == 0 and "git fetch origin: FAILED" in out
    notice = ("Pipeline notice: this branch's pipeline could not be compared with main's: neither main nor origin/main "
              "is in this clone. So the start cannot say whether a move to main keeps the hooks loaded at this start. "
              "Before any move, fetch it (git fetch origin +refs/heads/main:refs/remotes/origin/main) and run python3 "
              "tools/start.py again; else start a fresh session in a folder on main, which loads main's pipeline.")
    assert notice in out
    git(clone, "remote", "remove", "origin")
    code, out = run(clone, "--session", "s3")
    assert "Remote: none named origin, so nothing was fetched." in out and notice in out


def test_a_newer_version_of_the_base_is_noticed(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    git(tmp_path, "init", "-q", str(base))
    (base / "f.txt").write_text("x\n", encoding="utf-8")
    git(base, "add", "f.txt")
    git(base, "commit", "-qm", "x")
    for tag in ("v0.1", "v0.2", "v0.10"):
        git(base, "tag", tag)
    proj = project(tmp_path, f"_commit: v0.2\n_src_path: {base}\ndefault_branch: main\ntracking: full\n")
    code, out = run(proj)
    assert code == 0 and "A newer version of the base: v0.10 (this project is at v0.2)." in out
    for used in ("v0.10", "v0.10-3-gabc1234"):
        (proj / ".copier-answers.yml").write_text(f"_commit: {used}\n_src_path: {base}\ntracking: full\n",
                                                  encoding="utf-8")
        assert "newer version" not in run(proj)[1].split("The last session record")[0], used


def test_an_unreachable_base_prints_nothing(tmp_path):
    proj = project(tmp_path, f"_commit: v0.1\n_src_path: {tmp_path / 'missing'}\ntracking: full\n")
    code, out = run(proj)
    assert code == 0 and "newer version" not in out


def test_light_tracking_reads_the_to_do_file_and_starts_no_record(tmp_path):
    proj = project(tmp_path, "default_branch: main\ntracking: light\n")
    (proj / "TODO.md").write_text("# To do\n\nNext: the import.\n", encoding="utf-8")
    code, out = run(proj, "--session", "s1")
    assert code == 0 and "State (TODO.md): Next: the import." in out
    assert not (proj / "records" / "sessions" / f"SESSION_{TODAY}.md").exists()


def test_the_checks_run_when_their_scripts_exist(tmp_path):
    proj = project(tmp_path)
    for name, text in (("backlog.py", "import sys\nprint('backlog', ' '.join(sys.argv[1:]))"),
                       ("check_agent_types.py", "print('types OK')"),
                       ("check_hooks.py", "import sys\nprint('Hooks: off')\nsys.exit(1)")):
        (proj / "tools" / name).write_text(text + "\n", encoding="utf-8")
    code, out = run(proj, "--session", "s1")
    assert code == 0
    folder = proj.resolve() / "records"
    files = f"--table {folder / 'BACKLOG.json'} --history {folder / 'STATE_HISTORY.md'}"
    assert f"python3 tools/backlog.py {files} check (exit 0): backlog {files} check" in out
    assert (f"python3 tools/backlog.py {files} view --owner owner --status open (exit 0): backlog {files} view "
            "--owner owner --status open") in out, "the rows that wait on the owner"
    assert "python3 tools/check_agent_types.py (exit 0): types OK" in out
    assert "python3 tools/check_hooks.py --session s1 (exit 1): Hooks: off" in out


@pytest.mark.skipif(not (ROOT / "tools" / "backlog.py").is_file(), reason="the light tracking has no to-do table")
def test_on_a_wip_branch_the_checks_read_the_to_do_table_of_the_default_branch(tmp_path):
    """tools/backlog.py reads the table beside itself unless --table names another. On a wip/ branch that
    copy is stale, so the start gives the to-do commands the table of the default branch's worktree."""
    proj = project(tmp_path)
    for name in ("backlog.py", "backlog_core.py"):
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)

    def table(title, owner):
        return json.dumps({"statuses": ["open", "in progress", "waiting"], "owners": ["owner", "coordinator"],
                           "rows": [{"id": "T-001", "title": title, "owner": owner, "status": "open", "waits_on": [],
                                     "source": "records/STATE.md", "at": "line 1", "for": "v1.0"}]})
    commit_files(proj, {"records/BACKLOG.json": table("The row of main", "owner"),
                        "records/STATE_HISTORY.md": "# State history\n"})
    git(proj, "switch", "-qc", "wip/task")
    commit_files(proj, {"records/BACKLOG.json": table("The row of the stale copy", "nobody")})
    main = tmp_path / "main-wt"
    git(proj, "worktree", "add", "-q", str(main), "main")
    code, out = run(proj, "--session", "s1")
    assert code == 0
    assert " check (exit 0): rows: 1; faults: 0" in out, out
    assert "| T-001 | The row of main | owner | open |" in out and "stale copy" not in out, out
    assert f"python3 tools/backlog.py --table {main.resolve() / 'records/BACKLOG.json'} --history " in out


def test_the_suite_line_says_whether_a_passing_run_tested_this_content(tmp_path):
    """The line in the place of the retired test guard: where the list of the suite's commands names one,
    whether a run recorded in any worktree tested this folder's content."""
    proj = project(tmp_path)
    shutil.copy(ROOT / "tools" / "suite_record.py", proj / "tools" / "suite_record.py")
    code, out = run(proj, "--session", "s1")
    assert code == 0 and "The suite" not in out, "no list: the suite's checks are off"
    (proj / "tools" / "suite.json").write_text('{"commands": ["python3 -m pytest -q"]}\n', encoding="utf-8")
    assert ("The suite: the content's digest or the list of worktrees could not be taken (git, tools/project_paths.py "
            "or .claude/hooks/guard_git.py failed), so no passing run is looked for.") in run(proj, "--session", "s1b")[1]
    (proj / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / ".claude" / "hooks" / "guard_git.py", proj / ".claude" / "hooks" / "guard_git.py")
    (proj / ".gitignore").write_text(".claude/state/\n__pycache__/\n", encoding="utf-8")
    git(proj, "add", "tools", ".claude/hooks", ".gitignore")
    git(proj, "commit", "-qm", "the suite's list")
    code, out = run(proj, "--session", "s2")
    assert ("The suite: no passing run of the whole suite has tested this content. It passes before a merge into "
            "main, and the merge check starts it: a merge into main that no passing run allows is refused and starts "
            "the run on the content that would land; once it has passed, the same merge goes ahead "
            "(.claude/hooks/guard_git.py, item 11; the skill close, section 4). Where the hooks are off, run it by "
            "hand before that merge: python3 tools/run_suite.py.") in out
    other = tmp_path / "other"
    git(proj, "worktree", "add", "-q", "-b", "wip/other", str(other))
    sys.path.insert(0, str(proj / "tools"))
    try:
        import suite_record
    finally:
        sys.path.pop(0)
        sys.modules.pop("suite_record", None)
    suite_record.write_record(other, suite_record.content_digest(other), commands=["python3 -m pytest -q"])
    time_of = json.loads((other / ".claude/state/suite_passed.json").read_text(encoding="utf-8"))["time"]
    code, out = run(proj, "--session", "s3")
    assert f"The suite: a passing run tested this content ({time_of}, in {other.resolve()})." in out
    (proj / "new.md").write_text("new\n", encoding="utf-8")
    assert "The suite: no passing run" in run(proj, "--session", "s4")[1]
    (proj / "tools" / "suite.json").write_text("{not json\n", encoding="utf-8")
    code, out = run(proj, "--session", "s5")
    assert code == 0 and "The suite: tools/suite.json is not JSON (" in out
    assert "). Fix it, or empty its list to switch the suite's checks off." in out
    (proj / "tools" / "suite_record.py").unlink()
    assert ("The suite: tools/suite_record.py is missing, so the start cannot say whether a passing run tested "
            "this content.") in run(proj, "--session", "s6")[1]


def test_record_only_starts_the_record_and_the_guard_then_passes(tmp_path):
    proj = project(tmp_path)
    sys.path.insert(0, str(proj / "tools"))
    try:
        import start
    finally:
        sys.path.pop(0)
    (proj / ".claude" / "state").mkdir(parents=True)
    (proj / ".claude" / "state" / "start_s1.json").write_text(json.dumps({"started": 0}), encoding="utf-8")
    assert start.record_missing("s1", proj) is None, "a record written after the start counts"
    (proj / ".claude" / "state" / "start_s1.json").write_text(json.dumps({"started": 4e9}), encoding="utf-8")
    assert "record-first guard" in start.record_missing("s1", proj)
    code, out = run(proj, "--session", "s1", "--record-only")
    assert code == 0 and out.startswith("Session record started:")
    assert start.record_missing("s1", proj) is None
    assert start.record_missing("never-started", proj) is None, "no start in that session: the guard is open"


def test_a_wrong_use_exits_2(tmp_path):
    assert run(project(tmp_path), "--nothing")[0] == 2
