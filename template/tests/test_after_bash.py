"""Tests of .claude/hooks/after_bash.py: after the coordinator's git commit, the files no command
of theirs named, with the paths staged kept per repository; after a merge into the default branch,
or the commit that ends one stopped on a conflict, its commits and the index rebuilt; after a push
of the default branch, the commit and the branches it brought. What it cannot read is a "skipped"
line in the hooks' log, and a failed git read is a fault. Real git repositories in a temporary
folder; the hook's input as Claude Code's hooks page gives it."""
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false"]
INDEX = "# Work\n\n<!-- doc-index:start -->\n<!-- doc-index:end -->\n"


def git(cwd, *args):
    r = subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True)
    return r.stdout + r.stderr


def project(tmp_path):
    p = tmp_path / "proj"
    (p / ".claude" / "hooks").mkdir(parents=True)
    for name in ("after_bash.py", "guard_bash.py", "guard_git.py"):
        shutil.copy(ROOT / ".claude/hooks" / name, p / ".claude/hooks" / name)
    (p / "tools").mkdir()
    for name in ("project_paths.py", "hook_log.py", "doc_index.py", "closeout.py"):
        shutil.copy(ROOT / "tools" / name, p / "tools" / name)
    (p / ".copier-answers.yml").write_text("default_branch: main\n", encoding="utf-8")
    work = p / (subprocess.run([sys.executable, "-c", "import project_paths; print(project_paths.work_index())"],
                               cwd=p / "tools", capture_output=True, text=True).stdout.strip())
    work.parent.mkdir(parents=True, exist_ok=True)
    work.write_text(INDEX, encoding="utf-8")
    subprocess.run([sys.executable, "tools/doc_index.py"], cwd=p, check=True, capture_output=True)
    (p / ".gitignore").write_text(".claude/state/\n", encoding="utf-8")
    git(p, "init", "-q", "-b", "main")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "start")
    return p


def hook(proj, command, output="", agent=None, session="s1", cwd=None, env=None, raw=None, **given):
    """(exit code, the note or "", stderr) of the hook after one Bash command; `given` adds fields to tool_input."""
    data = {"session_id": session, "cwd": str(cwd or proj), "hook_event_name": "PostToolUse", "tool_name": "Bash",
            "tool_input": {"command": command, **given},
            "tool_response": {"stdout": output, "stderr": "", "interrupted": False}}
    if agent:
        data["agent_id"] = agent
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_bash.py")],
                       input=raw if raw is not None else json.dumps(data), capture_output=True, text=True, env=env)
    note = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout else ""
    return r.returncode, note, r.stderr


def ran(proj, command, output="", agent=None, session="s1", cwd=None):
    code, note, err = hook(proj, command, output, agent, session, cwd)
    assert code == 0 and err == ""
    return note


def log_rows(proj):
    log = proj / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


def write(proj, rel, text="x\n"):
    (proj / rel).parent.mkdir(parents=True, exist_ok=True)
    (proj / rel).write_text(text, encoding="utf-8")


def test_a_commit_lists_the_files_no_command_named(tmp_path):
    p = project(tmp_path)
    write(p, "a.md")
    write(p, "work/t/reports/BUILD_x.md")
    git(p, "add", "a.md")
    assert ran(p, "git add a.md") == ""
    git(p, "add", "work/t/reports/BUILD_x.md")   # staged by another call: an agent's report
    git(p, "commit", "-qm", "one")
    note = ran(p, "git commit -m one")
    assert "no command of yours named" in note and "- A work/t/reports/BUILD_x.md" in note and "a.md\n" not in note
    write(p, "b.md")
    git(p, "add", "b.md")
    git(p, "commit", "-qm", "two")
    assert ran(p, "git add b.md") == "" and ran(p, "git commit -m two") == "", "the staged names were kept, then cleared"
    write(p, "c.md")
    git(p, "add", "c.md")
    git(p, "commit", "-qm", "three", "--", "c.md")
    assert ran(p, "git commit -m three -- c.md") == ""


def test_a_rename_staged_elsewhere_is_listed(tmp_path):
    p = project(tmp_path)
    write(p, "old.md")
    git(p, "add", "old.md")
    git(p, "commit", "-qm", "one")
    git(p, "mv", "old.md", "new.md")
    git(p, "commit", "-qm", "rename")
    assert "- R old.md -> new.md" in ran(p, "git commit -m rename")


def test_a_merge_into_main_lists_its_commits_and_rebuilds_the_index(tmp_path):
    p = project(tmp_path)
    git(p, "checkout", "-qb", "wip/t")
    write(p, "work/t/result.md", "# Result\n")
    git(p, "add", "work/t/result.md")
    git(p, "commit", "-qm", "the result")
    git(p, "checkout", "-q", "main")
    git(p, "merge", "-q", "--ff-only", "wip/t")
    note = ran(p, "git merge --ff-only wip/t")
    assert "The merge into main brought 1 commit(s)" in note and "the result" in note
    assert "checked work" in note and "changed; commit it" in note
    assert "work/t/result.md" in (p / "work/README.md").read_text(encoding="utf-8") or \
        "result.md" in subprocess.run(["git", "diff"], cwd=p, capture_output=True, text=True).stdout


def test_a_merge_on_another_branch_or_by_an_agent_gives_no_note(tmp_path):
    p = project(tmp_path)
    git(p, "checkout", "-qb", "wip/t")
    write(p, "x.md")
    git(p, "add", "x.md")
    git(p, "commit", "-qm", "x")
    git(p, "checkout", "-q", "main")
    git(p, "merge", "-q", "--ff-only", "wip/t")
    assert ran(p, "git merge --ff-only wip/t", agent="a1") == ""
    git(p, "checkout", "-qb", "wip/u")
    assert ran(p, "git merge --ff-only main") == ""


def test_a_push_of_main_prints_the_commit_and_the_branches_it_brought(tmp_path):
    p = project(tmp_path)
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(p, "remote", "add", "origin", str(remote))
    git(p, "push", "-q", "origin", "main")
    old = git(p, "rev-parse", "--short", "HEAD").strip()
    git(p, "checkout", "-qb", "wip/t")
    write(p, "y.md")
    git(p, "add", "y.md")
    git(p, "commit", "-qm", "the y file")
    git(p, "checkout", "-q", "main")
    git(p, "merge", "-q", "--ff-only", "wip/t")
    out = git(p, "push", "origin", "main")
    new = git(p, "rev-parse", "--short", "HEAD").strip()
    assert f"{old}..{new}" in out
    note = ran(p, "git push origin main", output=out)
    assert f"The push moved main on its remote to {new} the y file" in note and "wip/t (" in note
    assert "Tell the owner" in note
    assert ran(p, "git push origin main", output="Everything up-to-date\n", session="s2") == ""


def test_the_commit_that_ends_a_conflicted_merge_gives_the_merge_note(tmp_path):
    """Report 2, finding 11: the merge stopped on a conflict fires no PostToolUse; the commit that ends it does."""
    p = project(tmp_path)
    write(p, "a.md", "one\n")
    git(p, "add", "a.md")
    git(p, "commit", "-qm", "a")
    git(p, "checkout", "-qb", "wip/t")
    write(p, "a.md", "theirs\n")
    write(p, "work/t/result.md", "# Result\n")
    git(p, "add", "a.md", "work/t/result.md")
    git(p, "commit", "-qm", "the result")
    git(p, "checkout", "-q", "main")
    write(p, "a.md", "ours\n")
    git(p, "commit", "-qam", "ours")
    assert subprocess.run([*GIT, "merge", "-q", "wip/t"], cwd=p, capture_output=True).returncode == 1
    write(p, "a.md", "both\n")
    git(p, "add", "a.md")
    git(p, "commit", "-qm", "merge wip/t")
    assert ran(p, "git add a.md") == ""
    note = ran(p, "git commit -m 'merge wip/t'")
    assert "The merge into main brought 2 commit(s)" in note and "the result" in note and "changed; commit it" in note
    git(p, "checkout", "-qb", "wip/u")
    write(p, "b.md")
    git(p, "add", "b.md")
    git(p, "commit", "-qm", "b")
    assert "The merge into" not in ran(p, "git commit -m b"), "a commit with one parent"


def test_the_paths_staged_are_kept_per_repository(tmp_path):
    """Report 2, finding 12 (its run L10): a git add in a second worktree no longer hides a file staged by another
    call from the first worktree's commit, and that worktree's names stay for its own commit."""
    p = project(tmp_path)
    git(p, "checkout", "-qb", "wip/t")
    second = tmp_path / "main"
    git(p, "worktree", "add", "-q", str(second), "main")
    write(second, "notes.md")
    git(second, "add", "notes.md")
    assert ran(p, "git add notes.md", cwd=second) == ""
    write(p, "notes.md")
    git(p, "add", "notes.md")   # staged by a call the hook never saw
    git(p, "commit", "-qm", "on wip/t")
    assert "- A notes.md" in ran(p, "git commit -m 'on wip/t'")
    staged = json.loads((p / ".claude/state/staged_s1.json").read_text(encoding="utf-8"))
    assert staged == {os.path.realpath(second): ["notes.md"]}, "the other worktree's names are kept"
    git(second, "commit", "-qm", "on main")
    assert ran(p, "git commit -m 'on main'", cwd=second) == ""


def test_a_damaged_list_is_set_aside_and_said(tmp_path):
    p = project(tmp_path)
    state = p / ".claude/state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "staged_s1.json").write_text("[not json", encoding="utf-8")
    write(p, "a.md")
    git(p, "add", "a.md")
    code, note, err = hook(p, "git add a.md")
    assert code == 0 and "after_bash: skipped its check: the list of staged paths" in err and "set aside" in err
    assert (state / "staged_s1.json.damaged").read_text(encoding="utf-8") == "[not json"
    assert json.loads((state / "staged_s1.json").read_text(encoding="utf-8")) == {os.path.realpath(p): ["a.md"]}
    assert [(r["hook"], r["result"]) for r in log_rows(p)] == [("after_bash", "skipped")]


def test_every_command_is_read_and_one_it_cannot_parse_is_a_skip(tmp_path):
    """VERIFY_audit_hooks.md, finding 3: a raw-text look for "git" missed g''it."""
    p = project(tmp_path)
    write(p, "x.md")
    git(p, "add", "x.md")
    git(p, "commit", "-qm", "x")
    assert "- A x.md" in ran(p, "g''it commit -m x")
    code, note, err = hook(p, "echo 'unclosed")
    assert (code, note) == (0, "") and "skipped its check: the command could not be parsed (unclosed quote)" in err
    assert [(r["result"], r["check"][:29]) for r in log_rows(p)] == [("skipped", "the command could not be pars")]


def test_a_commit_run_in_the_background_is_a_skip(tmp_path):
    """Report 2, finding 8: the result of a call run in the background may not be there when the hook runs."""
    p = project(tmp_path)
    code, note, err = hook(p, "git commit -m x", run_in_background=True)
    assert (code, note) == (0, "") and "ran in the background (run_in_background)" in err
    assert [(r["hook"], r["result"]) for r in log_rows(p)] == [("after_bash", "skipped")]


def test_a_git_call_in_a_folder_it_cannot_read_is_a_skip(tmp_path):
    """The ruling "Code by event": a git call whose folder the hook cannot read went by unsaid."""
    p = project(tmp_path)
    code, note, err = hook(p, 'cd "$TOP" && git commit -m x')
    assert (code, note) == (0, "") and "after_bash: skipped its check: the folder of a git commit is unknown" in err
    assert [(r["hook"], r["result"]) for r in log_rows(p)] == [("after_bash", "skipped")]


def test_a_failed_git_read_is_a_fault_and_a_broken_input_too(tmp_path):
    """git show failing gave no note and no word (report 2, the silent path at 86-88); input that is no JSON
    object returned silently (VERIFY_audit_hooks.md, finding 4)."""
    p = project(tmp_path)
    write(p, "x.md")
    git(p, "add", "x.md")
    git(p, "commit", "-qm", "x")
    stand_in = tmp_path / "bin" / "git"
    stand_in.parent.mkdir()
    stand_in.write_text("#!/bin/sh\n[ \"$3\" = show ] && { echo 'fatal: planted failure' >&2; exit 128; }\n"
                        f"exec {shutil.which('git')} \"$@\"\n", encoding="utf-8")
    stand_in.chmod(0o755)
    env = {**os.environ, "PATH": f"{stand_in.parent}{os.pathsep}{os.environ['PATH']}"}
    code, note, err = hook(p, "git commit -m x", env=env)
    assert code == 2 and "after_bash: the hook itself failed (GitUnavailable: git show --name-status failed" in err
    assert "planted failure" in err
    assert [(r["hook"], r["result"]) for r in log_rows(p)] == [("after_bash", "fault")]
    code, note, err = hook(p, "", raw="[]")
    assert code == 2 and "not a JSON object" in err
