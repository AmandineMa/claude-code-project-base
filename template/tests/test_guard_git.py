"""Tests of .claude/hooks/guard_git.py, the guard on git commits and pushes: a forced push is
refused; an agent's commit or push in the project's repository is refused; tracking files are
committed only on the default branch, in commits of their own; a commit on wip/base-update
leaves no conflict marker and no .rej file; the main session commits, as it pushes, only on the
default branch, a wip/ branch or a hold/ branch; a commit that changes the rules file waits until
the coordinator's text in the session shows each changed line before and after. The commands the skill close and the coordinator
skill give pass. A fault of the guard refuses the call, and says how to repair it. Each test
builds a small project in a scratch folder (tests/test_guard_bash.py).
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_guard_bash import ROOT, git, log_rows, make_project, plant, run_hook, slow_git  # noqa: E402  the shared helpers

AGENT = "a1b2c3"
BEFORE, AFTER = "<" * 7 + " before updating", ">" * 7 + " after updating"


def run(proj, command, cwd=None, agent=None):
    code, out, err = run_hook(proj, "guard_git.py", command, cwd, agent)
    assert out == ""
    return code, err


def change(proj, *rels, stage=True):
    for rel in rels:
        path = proj / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text((path.read_text(encoding="utf-8") if path.exists() else "") + "more\n", encoding="utf-8")
    if stage:
        git(proj, "add", *rels)


@pytest.fixture
def proj(tmp_path):
    return make_project(tmp_path)


@pytest.fixture(scope="module")
def unchanged(tmp_path_factory):
    """One project for the tests that change nothing in it."""
    return make_project(tmp_path_factory.mktemp("shared"))


def scratch_repo(tmp_path, name="scratch"):
    """A repository of an agent's own, in a scratch folder outside the project."""
    path = tmp_path / name
    path.mkdir()
    git(path, "init", "-q")
    (path / "f.txt").write_text("x\n", encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "x")
    return path


# --- 1. a forced push ------------------------------------------------------------------------

FORCED = ("git push --force origin main", "git push -f", "git push -uf origin wip/task",
          "git push --force-with-lease origin main", "git push --force-with-lease=main:abc123 origin main",
          "git push --force-if-includes origin main", "git push --mirror origin", "git push origin +main",
          "git push origin +HEAD:refs/heads/wip/task", "git push --repo=origin +main", "git -C . push -f",
          "timeout 60 git push -f origin main", "bash -c 'git push --force origin main'",
          "bash --login -c 'git push --force origin main'",
          "echo \"$(git push -f origin main)\"", "cd work && git add -A && git push --force")


@pytest.mark.parametrize("command", FORCED)
def test_a_forced_push_is_refused(unchanged, command):
    code, err = run(unchanged, command)
    assert code == 2 and "forced push" in err and "(the skill close, section 4)" in err


def test_a_forced_push_to_the_project_from_a_copy_is_refused(proj, tmp_path):
    copy = tmp_path / "copy"
    git(tmp_path, "clone", "-q", str(proj), str(copy))
    assert run(proj, "git push -f origin main", cwd=copy)[0] == 2


def test_a_forced_push_to_a_test_repository_outside_the_project_goes_ahead(proj, tmp_path):
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(bare))
    scratch = scratch_repo(tmp_path)
    git(scratch, "remote", "add", "test", str(bare))
    assert run(proj, f"git push -f {bare} main", cwd=scratch) == (0, "")
    assert run(proj, "git push --force test main", cwd=scratch) == (0, "")
    assert run(proj, f"git push -f file://{bare} main", cwd=scratch) == (0, "")


PUSHES = ("git push origin main", "git push -u origin wip/task", "git push --dry-run -f origin main",
          "git push -nf origin main", "git push origin HEAD:refs/heads/hold/2026-12-05-abc1234",
          "git log --grep force", "echo 'git push --force' >> notes.txt", "git push --no-force-with-lease origin wip/x")


@pytest.mark.parametrize("command", PUSHES)
def test_a_plain_push_goes_ahead(unchanged, command):
    assert run(unchanged, command) == (0, "")


# --- 2. an agent commits nothing and pushes nothing --------------------------------------------

def test_an_agents_commit_or_push_in_the_project_is_refused(proj, tmp_path):
    change(proj, "work/README.md")
    git(proj, "worktree", "add", "-q", str(tmp_path / "wt"), "-b", "wip/other")
    for command, cwd in (("git commit -m 'Step done'", proj), (f"git -C {proj} commit -am x", tmp_path),
                         (f"cd {proj}/work && git commit -m x", tmp_path), ("git commit -m x", tmp_path / "wt"),
                         ("git merge wip/other", proj), ("git rebase main", proj), ("git pull", proj),
                         ("git cherry-pick abc123", proj)):
        code, err = run(proj, command, cwd=cwd, agent=AGENT)
        assert code == 2 and "an agent makes no commit" in err and "standing block" in err, command
    for command in ("git push origin wip/task", "git push", f"git -C {proj} push origin HEAD"):
        code, err = run(proj, command, agent=AGENT)
        assert code == 2 and "an agent pushes nothing" in err, command


def test_an_agents_commit_in_a_folder_the_hook_cannot_read_is_refused(proj):
    for command in ('cd "$D" && git commit -m x', "git --git-dir=/x/.git commit -m x", "GIT_DIR=/x git commit"):
        code, err = run(proj, command, agent=AGENT)
        assert code == 2 and "literal path" in err, command


def test_an_agents_own_scratch_repository_goes_ahead(proj, tmp_path):
    scratch = scratch_repo(tmp_path)
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(bare))
    git(scratch, "remote", "add", "origin", str(bare))
    change(scratch, "f.txt")
    for command, cwd in ((f"cd {scratch} && git commit -m x", proj), (f"git -C {scratch} commit -am x", proj),
                         ("git commit -m x --dry-run", proj), ("git push origin main", scratch),
                         ("git push", scratch)):
        assert run(proj, command, cwd=cwd, agent=AGENT) == (0, ""), command


def test_a_push_from_an_agents_copy_of_the_project_is_refused(proj, tmp_path):
    copy = tmp_path / "copy"
    git(tmp_path, "clone", "-q", str(proj), str(copy))
    assert run(proj, "git push origin main", cwd=copy, agent=AGENT)[0] == 2


AGENT_READS = ("git status", "git log --oneline -3", "git diff", "git show 1234abc:records/STATE.md",
               "git ls-files | wc -l", "git rev-parse HEAD", "git branch --show-current", "git merge-base main HEAD",
               "git add work/README.md", "git diff --stat HEAD~1")


@pytest.mark.parametrize("command", AGENT_READS)
def test_an_agents_reading_git_commands_go_ahead(unchanged, command):
    assert run(unchanged, command, agent=AGENT) == (0, "")


def test_a_session_started_with_agent_is_not_an_agent(proj):
    """claude --agent gives the main session an "agent_type" but no "agent_id" (the hooks page)."""
    data = {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": str(proj),
            "agent_type": "coordinator"}
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/guard_git.py")], input=json.dumps(data),
                       capture_output=True, text=True)
    assert (r.returncode, r.stderr) == (0, "")


def test_the_main_session_commits_and_pushes(proj):
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "work/README.md")
    assert run(proj, "git commit -m 'Step done'") == (0, "")
    assert run(proj, "git push -u origin wip/task") == (0, "")


# --- 3. tracking files on the default branch only, in commits of their own ----------------------

def test_tracking_files_on_a_wip_branch_are_refused(proj):
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "work/README.md", "records/STATE.md")
    code, err = run(proj, "git commit -m x")
    assert code == 2 and "records/STATE.md" in err and "only on main" in err and "(the skill close, section 4, item 3)" in err
    git(proj, "restore", "--staged", "records/STATE.md")
    assert run(proj, "git commit -m x") == (0, ""), "only the work file is staged"
    change(proj, "records/BACKLOG.json", stage=False)
    assert run(proj, "git commit -am x")[0] == 2, "-a takes the changed tracking file"
    assert run(proj, "git commit -m x -- records/BACKLOG.json")[0] == 2, "a path names it"
    assert run(proj, "git commit -i work/README.md -m x") == (0, ""), "-i adds a path to the staged ones"
    change(proj, "records/sessions/SESSION_2026-12-05.md")
    assert run(proj, "git commit -m x")[0] == 2, "a session record"


def test_the_sessions_readme_is_a_file_of_the_pipeline(proj):
    """The base writes records/sessions/README.md, so a task branch commits it; a session record beside it
    is still a tracking file."""
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "records/sessions/README.md")
    assert run(proj, "git commit -m x") == (0, "")
    change(proj, "records/sessions/SESSION_2026-12-05.md")
    code, err = run(proj, "git commit -m x")
    assert code == 2 and "records/sessions/SESSION_2026-12-05.md" in err and "README" not in err


def test_a_git_add_in_the_same_command_counts(proj):
    """The hook runs before the command: it counts what git add, rm or mv will stage before the commit."""
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "records/STATE.md", "work/README.md", stage=False)
    for command in ("git add records/STATE.md && git commit -m x", "git add -A && git commit -m x",
                    "git add . && git commit -m x", "cd records && git add STATE.md; git commit -m x",
                    "git rm -q records/BACKLOG.json && git commit -m x", "git add -u\ngit commit -m x",
                    "git mv records/STATE.md work/STATE.md && git commit -m x"):
        code, err = run(proj, command)
        assert code == 2 and "tracking files" in err, command
    assert run(proj, "git add work/README.md && git commit -m x") == (0, "")
    (proj / "records/sessions/new.md").write_text("a session\n", encoding="utf-8")
    code, err = run(proj, "git add records/sessions/new.md && git commit -m x records/sessions/new.md")
    assert code == 2 and "records/sessions/new.md" in err
    assert run(proj, "git add records/sessions/new.md && git commit -m x work/README.md") == (0, "")
    code, err = run(proj, 'git add "$F" && git commit -m x')
    assert code == 2 and "paths in full" in err


def test_an_amend_holds_the_files_of_the_commit_it_replaces(proj):
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "records/STATE_HISTORY.md")
    git(proj, "commit", "-qm", "made before the hook")
    change(proj, "work/README.md")
    assert run(proj, "git commit --amend --no-edit")[0] == 2


def test_tracking_files_on_the_base_update_branch_go_ahead(proj):
    git(proj, "switch", "-qc", "wip/base-update")
    change(proj, "records/STATE.md", "work/README.md")
    assert run(proj, "git commit -m 'Base update to v0.3'") == (0, "")


def test_on_the_default_branch_tracking_files_go_in_commits_of_their_own(proj):
    change(proj, "records/STATE.md", "records/BACKLOG.json")
    assert run(proj, "git commit -m 'Close: the state and the to-do table'") == (0, "")
    change(proj, "work/README.md")
    code, err = run(proj, "git commit -m x")
    assert code == 2 and "together with other files" in err and "work/README.md" in err
    git(proj, "restore", "--staged", "records/STATE.md", "records/BACKLOG.json")
    assert run(proj, "git commit -m 'The index of current documents'") == (0, "")


def test_a_merge_that_ends_on_the_default_branch_goes_ahead(proj):
    change(proj, "records/STATE.md", "work/README.md")
    (proj / ".git" / "MERGE_HEAD").write_text(git(proj, "rev-parse", "HEAD"), encoding="utf-8")
    assert run(proj, "git commit --no-edit") == (0, "")


def test_a_commit_that_ends_a_merge_of_the_default_branch_on_a_wip_branch_takes_its_tracking_files(proj, tmp_path):
    """Suggestion 2: the close merges main into the work branch when main holds more than tracking files. A
    merge that stops on a conflict ends with git commit, which holds main's tracking files as main holds them:
    it goes ahead. A tracking file changed while the merge is resolved is still refused."""
    git(proj, "switch", "-qc", "wip/task")
    (proj / "work/README.md").write_text("the task's text\n", encoding="utf-8")
    git(proj, "commit", "-qam", "the work")
    main = tmp_path / "main"
    git(proj, "worktree", "add", "-q", str(main), "main")
    (main / "work/README.md").write_text("main's text\n", encoding="utf-8")
    (main / "records/STATE.md").write_text("Next: the merge.\n", encoding="utf-8")
    git(main, "commit", "-qam", "main moves on")
    assert subprocess.run(["git", "-C", str(proj), "merge", "-q", "--no-edit", "main"], capture_output=True,
                          text=True).returncode == 1, "a conflict on work/README.md"
    (proj / "work/README.md").write_text("both texts\n", encoding="utf-8")
    git(proj, "add", "work/README.md")
    assert run(proj, "git commit --no-edit") == (0, ""), "main's tracking file, as main holds it"
    (proj / "records/STATE.md").write_text("changed while the merge is resolved\n", encoding="utf-8")
    git(proj, "add", "records/STATE.md")
    code, err = run(proj, "git commit --no-edit")
    assert code == 2 and "records/STATE.md" in err
    git(proj, "merge", "--abort")
    change(proj, "records/STATE.md")
    assert run(proj, "git commit -m x")[0] == 2, "no merge: refused as before"


def test_is_tracking_names_the_to_do_file_with_light_tracking_only(tmp_path):
    """Suggestion 1: the to-do file is a tracking file with light tracking (GLOSSARY.md, "Tracking files"); with
    full tracking it is not, and the to-do table is."""
    for tracking, expected in (("light", True), ("full", False)):
        proj = make_project(tmp_path / tracking, tracking=tracking)
        code = ("import sys, importlib.util; sys.path.insert(0, 'tools'); import project_paths as p; "
                "s = importlib.util.spec_from_file_location('g', '.claude/hooks/guard_git.py'); "
                "g = importlib.util.module_from_spec(s); s.loader.exec_module(g); "
                "print([g.is_tracking(f, p) for f in ('TODO.md', 'records/BACKLOG.json', 'work/README.md')])")
        out = subprocess.run([sys.executable, "-c", code], cwd=proj, capture_output=True, text=True, check=True)
        assert out.stdout.strip() == str([expected, True, False]), tracking


def test_light_tracking_is_not_checked(tmp_path):
    proj = make_project(tmp_path, tracking="light")
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "TODO.md", "records/STATE.md")
    assert run(proj, "git commit -m x") == (0, "")


def test_the_tracking_files_lie_under_the_private_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    proj = make_project(tmp_path, private="data")
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "records/STATE.md")
    assert run(proj, "git commit -m x") == (0, ""), "records/STATE.md at the root is not a tracking file here"
    change(proj, "data/records/STATE.md")
    code, err = run(proj, "git commit -m x")
    assert code == 2 and "data/records/STATE.md" in err


def test_a_commit_the_hook_cannot_read_is_refused(proj):
    git(proj, "switch", "-qc", "wip/task")
    change(proj, "work/README.md")
    code, err = run(proj, 'cd "$WT" && git commit -m x')
    assert code == 2 and "literal path" in err
    code, err = run(proj, 'git commit -m x -- "$F"')
    assert code == 2 and "paths in full" in err


# --- 4. no conflict marker and no .rej file at a commit on wip/base-update ---------------------

def test_conflict_leftovers_on_the_base_update_branch_are_refused(proj):
    git(proj, "switch", "-qc", "wip/base-update")
    (proj / "CLAUDE.md").write_text(f"# Project\n{BEFORE}\nours\n=======\ntheirs\n{AFTER}\n", encoding="utf-8")
    git(proj, "add", "CLAUDE.md")
    code, err = run(proj, "git commit -m 'Base update'")
    assert code == 2 and "CLAUDE.md:2" in err and "CLAUDE.md:6" in err and "base-update" in err
    (proj / "CLAUDE.md").write_text("# Project\nours\n", encoding="utf-8")
    code, err = run(proj, "git commit -am 'Base update'")
    assert code == 2 and "by a sweep" in err and "CLAUDE.md:" not in err, "-a takes the resolved file; a sweep"
    git(proj, "add", "CLAUDE.md")
    assert run(proj, "git commit -m 'Base update'") == (0, "")
    (proj / "CLAUDE.md").write_text(f"{BEFORE}\n", encoding="utf-8")
    code, err = run(proj, "git add CLAUDE.md && git commit -m 'Base update'")
    assert code == 2 and "CLAUDE.md:1" in err, "the file git add stages in the same command"
    git(proj, "checkout", "CLAUDE.md")
    (proj / "tools").joinpath("check_style.py.rej").write_text("@@ hunk\n", encoding="utf-8")
    code, err = run(proj, "git commit -m 'Base update'")
    assert code == 2 and "tools/check_style.py.rej" in err


def test_a_marker_named_inside_a_line_or_on_another_branch_goes_ahead(proj):
    git(proj, "switch", "-qc", "wip/base-update")
    (proj / "NOTES.md").write_text(f"Find the markers `{BEFORE}` and `{AFTER}`.\n", encoding="utf-8")
    git(proj, "add", "NOTES.md")
    assert run(proj, "git commit -m x") == (0, "")
    git(proj, "switch", "-qc", "wip/task")
    (proj / "NOTES.md").write_text(f"{BEFORE}\n", encoding="utf-8")
    git(proj, "add", "NOTES.md")
    assert run(proj, "git commit -m x") == (0, "")


# --- the commands the skills give -----------------------------------------------------------

def test_the_close_skills_commands_go_ahead(proj, tmp_path):
    """The skill close, section 4, run by the main session on wip/task and in a worktree of main."""
    main = tmp_path / "main-wt"
    git(proj, "switch", "-qc", "wip/task")
    git(proj, "worktree", "add", "-q", str(main), "main")
    change(proj, "work/README.md", "work/t/JOB_t.md")
    for command, cwd in (
        ("git branch --show-current", proj),
        (f"git worktree add {tmp_path}/other main", proj),
        ("git add work/README.md work/t/JOB_t.md", proj),
        ("git commit -m 'Step 2 done; the job record work/t/JOB_t.md holds it'", proj),
        ("git push -u origin wip/task", proj),
        ("git rm work/t/old.md", proj),
        ("git pull --rebase origin main", proj),
        ("git rebase --abort", proj),
        ("git push origin HEAD:refs/heads/hold/2026-12-05-abc1234", proj),
        ("python3 tools/make_delivery.py /tmp/delivery", proj),
    ):
        assert run(proj, command, cwd=cwd) == (0, ""), command
    change(main, "records/STATE.md", "records/STATE_HISTORY.md", "records/BACKLOG.json",
           "records/sessions/SESSION_2026-12-05.md")
    for command in (f"cd {main} && git add records/STATE.md records/STATE_HISTORY.md records/BACKLOG.json "
                    "records/sessions/SESSION_2026-12-05.md",
                    f"cd {main} && git commit -m 'Close: state, to-do, session'", f"cd {main} && git push",
                    f"git -C {main} merge --ff-only wip/task", f"git -C {main} push origin main",
                    f"cd {main} && python3 tools/doc_index.py && git add work/README.md",
                    f"cd {main} && git commit -m 'Index'"):
        assert run(proj, command, cwd=proj) == (0, ""), command


COORDINATOR_COMMANDS = (
    "git ls-files | wc -l", "grep -l 'standing block' -r .claude/skills", "grep -F 'quoted words' work/t/JOB_t.md",
    "grep -cF 'locator' work/t/JOB_t.md", "python3 tools/check_plan.py work/t/PLAN_t.json --approved",
    "python3 tools/list_owner_remarks.py /tmp/s/OWNER_REMARKS.md --preferences",
    "python3 tools/check_only_report_changed.py --snapshot /tmp/s/snap.json",
    "python3 tools/check_only_report_changed.py --check /tmp/s/snap.json --report work/t/reports/VERIFY_x.md",
    "python3 tools/check_relaunch.py work/t/briefs/BRIEF_x.md",
    "python3 tools/file_report.py --agent a1 work/t/reports/VERIFY_x.md", "python3 tools/measure_context.py",
    "python3 tools/backlog.py close T-003 --by work/t/reports/VERIFY_x.md", "python3 tools/closeout.py",
)


@pytest.mark.parametrize("command", COORDINATOR_COMMANDS)
def test_the_coordinator_skills_commands_go_ahead(unchanged, command):
    assert run(unchanged, command) == (0, "")


def hook_input(proj, given):
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/guard_git.py")], input=given,
                       capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def test_other_tools_go_ahead_and_every_bash_command_is_read(proj):
    data = {"tool_name": "Write", "tool_input": {"file_path": "x", "content": "git push -f"}, "cwd": str(proj)}
    assert hook_input(proj, json.dumps(data)) == (0, "", "")
    code, err = run(proj, "echo 'unclosed")
    assert code == 2 and "cannot parse this command (unclosed quote)" in err, "no raw text lets a command go unread"


@pytest.mark.parametrize("command", ["g''it push --force origin main", "$'git' push --force origin main",
                                     "\"g\"it push -f", "g\\it push --force origin main",
                                     "/usr/bin/g''it push --force origin main"])
def test_a_program_name_written_with_quotes_is_read(unchanged, command):
    """The shell joins g''it into git; a look at the raw text before the reader let it through
    (VERIFY_audit_hooks.md, finding 3)."""
    code, err = run(unchanged, command)
    assert code == 2 and "forced push" in err, command


QUOTED_MARKS = ('echo "<<EOF"\ngit push --force origin main', "echo '<<EOF'\ngit push --force origin main",
                "echo done # <<EOF\ngit push --force origin main", "x=$((1<<EOF))\ngit push --force origin main",
                "echo 'a\n<<EOF b'\ngit push --force origin main", 'echo "a\n<<EOF b"\ngit push --force origin main')


@pytest.mark.parametrize("command", QUOTED_MARKS)
def test_a_here_document_mark_in_quotes_or_a_comment_hides_no_line(unchanged, command):
    """The build verifier's finding 2 (VERIFY_r3_hooks.md): a "<<" inside quotes was read as a here-document,
    and the line after it as that document's text, so a forced push there went through unread."""
    code, err = run(unchanged, command)
    assert code == 2 and "forced push" in err, command


VALID_MARKS = ("bash -c 'cat <<X\n\"<<EOF\"\nX'\ngit status",
               "python3 -c 'import sys\nmark = \"<<EOF\"\nprint(mark)'\ngit status",
               "git log -1 --format=\"$(cat <<'EOF'\n%s \"<<EOF\"\nEOF\n)\"")


@pytest.mark.parametrize("command", VALID_MARKS)
def test_a_valid_command_with_a_quoted_here_document_mark_goes_ahead(unchanged, command):
    """The other side of finding 2: the reader took the lines after a quoted "<<EOF" for a here-document's text,
    so the quote they close stayed open, and it refused the command as one it cannot parse."""
    assert run(unchanged, command) == (0, ""), command


def test_shells_nested_deeper_than_the_reader_reads_are_refused(unchanged):
    """Report 2, finding 7: at 4 shells the reader stopped and the push went through."""
    command = "git push --force origin main"
    for depth in range(1, 6):
        command = "bash -c " + json.dumps(command)
        code, err = run(unchanged, command)
        assert code == 2, depth
        assert ("forced push" in err) if depth <= 3 else ("shells nested deeper than 3" in err), depth


@pytest.mark.parametrize("given", ["not json", "[]", '{"cwd": "/tmp"}', '{"tool_name": "Bash", "tool_input": "git"}',
                                   '{"tool_name": "Bash", "tool_input": {"description": "no command"}}'])
def test_a_broken_input_is_refused(proj, given):
    code, out, err = hook_input(proj, given)
    assert code == 2 and out == "" and "Refused by the git guard, .claude/hooks/guard_git.py" in err
    assert "its input is broken" in err and "Edit or Write tool" in err


def test_a_command_its_reader_cannot_parse_is_refused(proj):
    """The shell refuses only the line that holds an unclosed quote, and runs the lines before it."""
    for command in ("git push -f 'unclosed", "git push -f origin main\necho 'unclosed"):
        code, err = run(proj, command, agent=AGENT)
        assert code == 2 and "cannot parse this command (unclosed quote)" in err, command


def test_registered_on_bash():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    found = [h for e in hooks if e.get("matcher") == "Bash" for h in e["hooks"] if "guard_git.py" in h["command"]]
    assert len(found) == 1 and found[0].get("onFailure") == "block", "a failure of the hook refuses the call"


def test_the_settings_turn_off_the_powershell_tool_and_the_session_link():
    """The hooks match Bash alone, and a hook that matches only Bash never fires for the PowerShell tool, on by
    default on Windows with Git Bash (the hooks page, "PowerShell"; the tools reference); the owner keeps the
    session's link out of commits (the settings page, "attribution.sessionUrl")."""
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert settings.get("env", {}).get("CLAUDE_CODE_USE_POWERSHELL_TOOL") == "0"
    assert settings.get("attribution", {}).get("sessionUrl") is False


def test_an_error_inside_its_checks_refuses_the_call(proj):
    hook = proj / ".claude/hooks/guard_git.py"
    text = hook.read_text(encoding="utf-8")
    planted = text.replace("def check_force(gc):\n", "def check_force(gc):\n    raise RuntimeError('planted fault')\n", 1)
    assert planted != text
    hook.write_text(planted, encoding="utf-8")
    code, err = run(proj, "git push origin main")
    assert code == 2 and "Refused by the git guard" in err and "(RuntimeError: planted fault)" in err
    assert "Edit or Write tool" in err


def test_its_reader_missing_refuses_each_bash_call_with_the_repair(proj):
    """The reader, guard_bash.py, missing: each Bash call is refused, since each is read, with the tools that still
    repair it."""
    (proj / ".claude/hooks/guard_bash.py").unlink()
    for command in ("git commit -m x", "ls -la"):
        code, out, err = run_hook(proj, "guard_git.py", command)
        assert code == 2 and "guard_bash" in err and "Edit or Write tool" in err, command


def test_a_fault_the_hook_cannot_catch_is_a_failure(proj):
    """A syntax error in its own file stops the hook before its catch, with an exit code other than 0 or 2: the
    hooks page counts that as a failure, which the entry's "onFailure": "block" turns into a refusal."""
    hook = proj / ".claude/hooks/guard_git.py"
    hook.write_text(hook.read_text(encoding="utf-8") + "\ndef broken(:\n", encoding="utf-8")
    code, _, err = run_hook(proj, "guard_git.py", "git commit -m x")
    assert code not in (0, 2) and "SyntaxError" in err


# --- 5. a push, merge or pull on another branch -------------------------------------------------

OTHER_BRANCH = ("git push origin claude/kind-rubin", "git push origin HEAD:refs/heads/feature", "git push --all origin",
                "git push origin :main", "git push --delete origin main", "git push origin wip/a feature")


@pytest.mark.parametrize("command", OTHER_BRANCH)
def test_a_push_to_another_branch_is_refused(unchanged, command):
    code, err = run(unchanged, command)
    assert code == 2 and "section 9.7" in err


def test_a_push_or_merge_on_a_branch_of_its_own_is_refused(proj, tmp_path):
    git(proj, "switch", "-qc", "claude/own")
    for command in ("git push", "git push -u origin HEAD", "git merge --ff-only origin/main", "git pull origin main"):
        code, err = run(proj, command)
        assert code == 2 and "section 9.7" in err and "claude/own" in err, command
    assert run(proj, "git merge --abort") == (0, "")
    assert run(proj, "git push origin --delete claude/own") == (0, ""), "the stray branch may be deleted"
    scratch = scratch_repo(tmp_path)
    assert run(proj, f"git push {scratch} claude/own:wip/x") == (0, ""), "a folder outside the project"


OWN_BRANCHES = ("git push origin main", "git push -u origin wip/task", "git push origin hold/2026-12-07-abc1234",
                "git push origin v1.0", "git push origin refs/tags/v1.0", "git push --tags origin")


@pytest.mark.parametrize("command", OWN_BRANCHES)
def test_a_push_to_main_wip_hold_or_a_tag_goes_ahead(proj, command):
    git(proj, "tag", "v1.0")
    assert run(proj, command) == (0, "")


def test_a_commit_on_a_branch_of_its_own_is_refused(proj):
    """The live case: a session that started on the cloud session's own branch commits there (the skill close,
    section 4, item 1)."""
    git(proj, "switch", "-qc", "claude/own")
    change(proj, "work/README.md")
    for command in ("git commit -m x", "git commit -am x", "cd work && git commit -m x README.md",
                    "git add work/README.md && git commit -m x"):
        code, err = run(proj, command)
        assert code == 2 and "claude/own" in err and "the skill close, section 4, item 1" in err, command
        assert "git branch --show-current" in err and "git worktree add" in err, command
    assert run(proj, "git commit --dry-run -m x")[0] == 0, "a dry run commits nothing"
    assert run(proj, "git status") == (0, "")


@pytest.mark.parametrize("branch", ["main", "wip/task", "hold/2026-12-07-abc1234"])
def test_a_commit_on_main_wip_or_hold_goes_ahead(proj, branch):
    if branch != "main":
        git(proj, "switch", "-qc", branch)
    change(proj, "work/README.md")
    assert run(proj, "git commit -m x") == (0, "")


def test_a_commit_on_a_detached_head_or_outside_the_project_goes_ahead(proj, tmp_path):
    """A rebase under way leaves no branch checked out; a repository outside the project is not checked."""
    git(proj, "switch", "-q", "--detach")
    change(proj, "work/README.md")
    assert run(proj, "git commit -m x") == (0, "")
    scratch = scratch_repo(tmp_path)
    git(scratch, "switch", "-qc", "feature")
    change(scratch, "f.txt")
    assert run(proj, f"cd {scratch} && git commit -m x") == (0, "")
    assert run(proj, f"cd {scratch} && git commit -m x", agent=AGENT) == (0, ""), "an agent's own repository"


def test_an_agents_commit_is_refused_as_before(proj):
    git(proj, "switch", "-qc", "claude/own")
    change(proj, "work/README.md")
    code, err = run(proj, "git commit -m x", agent=AGENT)
    assert code == 2 and "an agent makes no commit" in err and "section 4, item 1" not in err


def test_a_branch_named_by_a_variable_is_refused(unchanged):
    code, err = run(unchanged, 'git push origin "$B"')
    assert code == 2 and "cannot read the branch" in err


# --- the owner asked before a merge of the base-update or setup branch -------------------------

@pytest.mark.parametrize("branch", ["wip/base-update", "wip/project-setup"])
def test_a_merge_of_the_base_update_or_setup_branch_asks_the_owner(unchanged, branch):
    for command in (f"git merge --no-ff {branch}", f"git merge origin/{branch}", f"git pull origin {branch}"):
        code, out, err = run_hook(unchanged, "guard_git.py", command)
        answer = json.loads(out)["hookSpecificOutput"]
        assert code == 0 and err == "" and answer["permissionDecision"] == "ask", command
        assert branch in answer["permissionDecisionReason"] and "owner's yes" in answer["permissionDecisionReason"]
    assert run_hook(unchanged, "guard_git.py", "git merge --ff-only wip/task")[1] == ""


# --- 6. a sweep ---------------------------------------------------------------------------------

SWEEPS = ("git add -A", "git add --all", "git add .", "git add -u", "git add work", "git add work/", "git add '*.md'",
          "git add :/", "git commit -am x", "git commit -a -m x", "git commit --all -m x", "git commit -m x work",
          "cd work && git add .", "git add -A && git commit -m x")


@pytest.mark.parametrize("command", SWEEPS)
def test_a_sweep_is_refused(unchanged, command):
    code, err = run(unchanged, command)
    assert code == 2 and "by a sweep" in err and "(the skill close, section 4)" in err


def test_files_named_one_by_one_go_ahead(proj, tmp_path):
    change(proj, "work/README.md", "work/t/JOB_t.md", stage=False)
    for command in ("git add work/README.md work/t/JOB_t.md", "git add -u work/README.md", "git commit -m x work/README.md",
                    "git add -- work/t/JOB_t.md"):
        assert run(proj, command) == (0, ""), command
    scratch = scratch_repo(tmp_path)
    assert run(proj, f"cd {scratch} && git add -A") == (0, ""), "another repository"
    assert run(proj, "git add -A", agent=AGENT)[0] == 0, "an agent's call: item 2 covers its commits"


# --- 7. a result hidden by a pipe or a chain ------------------------------------------------------

HIDDEN = ("git push origin main | tail -3", "git push origin main 2>&1 | tail", "git commit -m x && git push",
          "git push origin wip/a; git push origin wip/b", "git merge --ff-only wip/a && echo merged",
          "git pull origin main |& cat", "echo $(git commit -m x)", "git push origin main &",
          "bash -c 'git push origin main' | tail", "(git commit -m x) && echo done")


@pytest.mark.parametrize("command", HIDDEN)
def test_a_hidden_result_is_refused(unchanged, command):
    code, err = run(unchanged, command)
    assert code == 2 and "is hidden by" in err and "own exit status" in err


@pytest.mark.parametrize("command", ["git push origin main", "git commit -m x", "git merge --ff-only wip/a",
                                     "git pull origin main"])
def test_a_call_run_in_the_background_is_refused(unchanged, command):
    """Report 2, finding 8: the Bash tool's own run_in_background hides the result as "&" does."""
    code, out, err = run_hook(unchanged, "guard_git.py", command, run_in_background=True)
    assert code == 2 and "in the background (run_in_background)" in err, command
    assert run_hook(unchanged, "guard_git.py", "git push --dry-run origin main", run_in_background=True)[0] == 0
    assert run_hook(unchanged, "guard_git.py", "git log --oneline", run_in_background=True)[0] == 0


def test_a_piped_result_names_the_pipe(unchanged):
    code, err = run(unchanged, "git push origin main 2>&1 | tail -3")
    assert code == 2 and "hidden by a pipe" in err


ALONE = ("git push origin main", "cd work && git commit -m x", "git log --oneline | head -3",
         "git push --dry-run origin main | cat", "git status && git diff --stat", "(cd work && git push origin main)")


@pytest.mark.parametrize("command", ALONE)
def test_a_command_run_alone_goes_ahead(unchanged, command):
    assert run(unchanged, command) == (0, "")


# --- 8. an agent's change of the shared folder --------------------------------------------------

SHARED = ("git stash", "git stash push -m x", "git stash pop", "git stash drop", "git restore work/README.md",
          "git restore --staged work/README.md", "git checkout -- work/README.md", "git checkout .",
          "git checkout HEAD work/README.md", "git checkout work/README.md", "git checkout -p", "git reset --hard",
          "git reset --hard HEAD~1", "git clean -fd", "git clean -f")


@pytest.mark.parametrize("command", SHARED)
def test_an_agent_s_change_of_the_shared_folder_is_refused(unchanged, command):
    code, err = run(unchanged, command, agent=AGENT)
    assert code == 2 and "folder the coordinator and other agents share" in err and "item 3" in err


def test_an_agent_s_reading_git_calls_and_its_own_copy_go_ahead(unchanged, tmp_path):
    for command in ("git stash list", "git stash show", "git clean -n", "git clean --dry-run -d", "git reset HEAD~0 --soft",
                    "git checkout -b wip/x", "git checkout main"):
        assert run(unchanged, command, agent=AGENT) == (0, ""), command
    scratch = scratch_repo(tmp_path)
    for command in ("git stash", "git checkout -- f.txt", "git reset --hard", "git clean -fd"):
        assert run(unchanged, f"cd {scratch} && {command}", agent=AGENT) == (0, ""), command
    assert run(unchanged, "git restore work/README.md")[0] == 0, "the main session's own call"


# --- 9. the record-first guard ------------------------------------------------------------------

def started(proj, session="s1", record=None):
    """The project with tools/start.py and the marker it writes at a session's start; with `record`, the session's
    record, which must exist for its commits to pass."""
    shutil.copy(ROOT / "tools" / "start.py", proj / "tools" / "start.py")
    marker = proj / ".claude" / "state" / f"start_{session}.json"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"started": time.time() - 5, **({"record": str(record)} if record else {})}),
                      encoding="utf-8")


def recorded(proj, session="s1"):
    """The session started, with its record written: item 9 lets its commits pass."""
    record = proj.parent / f"SESSION_{session}.md"
    record.write_text("# Session\n", encoding="utf-8")
    started(proj, session, record)


def run_session(proj, command, session="s1"):
    data = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
            "cwd": str(proj), "session_id": session}
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/guard_git.py")], input=json.dumps(data),
                       capture_output=True, text=True)
    return r.returncode, r.stderr


def test_the_first_commit_waits_for_the_session_s_record(proj):
    started(proj)
    change(proj, "work/README.md")
    code, err = run_session(proj, "git commit -m x")
    assert code == 2 and "record-first guard" in err and "tools/start.py --record-only" in err
    code, err = run_session(proj, "git commit -m x", session="other")
    assert code == 0 and "guard_git: skipped its check: the record-first check did not run: this session has no " \
        "start marker" in err, "no start in that session: open, and said"
    assert [(r["hook"], r["session"], r["result"]) for r in log_rows(proj)][-1] == ("guard_git", "other", "skipped")
    record = proj / "records" / "sessions" / "SESSION_2026-12-07.md"
    record.write_text("# Session 2026-12-07\n", encoding="utf-8")
    assert run_session(proj, "git commit -m x") == (0, ""), "a record written after the start"


def test_a_record_older_than_the_session_does_not_count(proj):
    record = proj / "records" / "sessions" / "SESSION_2026-12-06.md"
    record.write_text("# Session 2026-12-06\n", encoding="utf-8")
    os.utime(record, (time.time() - 3600, time.time() - 3600))
    started(proj)
    assert run_session(proj, "git commit -m x")[0] == 2


def test_with_no_start_tool_the_record_check_is_a_skip(proj):
    """The ruling "Code by event": with full tracking and no tools/start.py, the commit went by unsaid."""
    change(proj, "work/README.md")
    code, err = run_session(proj, "git commit -m x")
    assert code == 0 and "guard_git: skipped its check: the record-first check did not run: tools/start.py is " \
        "missing" in err
    assert [(r["hook"], r["result"]) for r in log_rows(proj)][-1] == ("guard_git", "skipped")


def test_the_record_first_guard_is_off_with_light_tracking(tmp_path):
    proj = make_project(tmp_path, tracking="light")
    started(proj)
    change(proj, "work/README.md")
    assert run_session(proj, "git commit -m x") == (0, "")


# --- 10. a commit that changes the rules file waits until each change is shown ---------------------

RULES = ("# Rules (version 3)\n\n## 7. The rules file\n\n5. Show the owner the entry before and after.\n"
         "6. Keep each entry short.\n7. Date each change.\n")


def with_rules(proj, text=RULES, rel="records/RULES.md"):
    """The project with tools/transcript.py, the guard's reader of the session, and a committed rules file; the
    session s1 is started and has its record, so that item 9 passes."""
    shutil.copy(ROOT / "tools" / "transcript.py", proj / "tools" / "transcript.py")
    recorded(proj)
    (proj / rel).parent.mkdir(parents=True, exist_ok=True)
    (proj / rel).write_text(text, encoding="utf-8")
    git(proj, "add", "tools/transcript.py", rel)
    git(proj, "commit", "-qm", "the rules")


def edit_rules(proj, old, new, rel="records/RULES.md", stage=True):
    path = proj / rel
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")
    if stage:
        git(proj, "add", rel)


def transcript(folder, *texts, sidechain=False):
    """A transcript in which the main session (or, with `sidechain`, an agent) wrote each text in a reply."""
    rows = [{"type": "user", "message": {"role": "user", "content": "Change entry 6."}}]
    rows += [{"type": "assistant", "isSidechain": sidechain,
              "message": {"role": "assistant", "content": [{"type": "text", "text": x}]}} for x in texts]
    path = folder / f"transcript_{len(list(folder.glob('transcript_*')))}.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def run_shown(proj, command, path):
    data = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
            "cwd": str(proj), "session_id": "s1"}
    if path is not None:
        data["transcript_path"] = str(path)
    code, out, err = hook_input(proj, json.dumps(data))
    assert out == ""
    return code, err


SHOWING = ("Entry 6 of section 7, before:\n\n> 6. Keep each entry short.\n\nand after:\n\n"
           "> 6. Keep each entry   short\n> and plain.\n\nShall I commit it?")


def test_a_rules_change_waits_until_its_lines_are_shown(proj, tmp_path):
    with_rules(proj)
    edit_rules(proj, "6. Keep each entry short.\n", "6. Keep each entry short and plain.\n")
    code, err = run_shown(proj, "git commit -m 'Rules: entry 7.6'", transcript(tmp_path, "I will change entry 6."))
    assert code == 2 and "records/RULES.md" in err and "section 7, item 5" in err
    assert 'before: "6. Keep each entry short."' in err and 'after: "6. Keep each entry short and plain."' in err
    assert "then run the commit again" in err
    assert "may lag your latest text: if you showed the lines in this turn, commit in the next turn" in err, \
        "report 2, finding 16"
    code, err = run_shown(proj, "git commit -m x", transcript(tmp_path, "Before: 6. Keep each entry short."))
    assert code == 2 and "after:" in err and "before:" not in err, "the before alone was shown"
    assert run_shown(proj, "git commit -m x", transcript(tmp_path, "Here it is.", SHOWING)) == (0, ""), \
        "shown across replies, quoted and wrapped"


def test_text_the_main_session_did_not_write_does_not_count(proj, tmp_path):
    with_rules(proj)
    edit_rules(proj, "6. Keep each entry short.\n", "6. Keep each entry short and plain.\n")
    assert run_shown(proj, "git commit -m x", transcript(tmp_path, SHOWING, sidechain=True))[0] == 2, "an agent's"
    path = tmp_path / "tool_output.jsonl"
    path.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "content": SHOWING}]}}) + "\n" + json.dumps({"type": "assistant", "message": {
            "role": "assistant", "content": [{"type": "tool_use", "name": "Bash", "input": {"command": SHOWING}}]}})
        + "\n", encoding="utf-8")
    assert run_shown(proj, "git commit -m x", path)[0] == 2, "a tool's output or a command"


def test_the_commit_reads_the_rules_file_as_the_commit_takes_it(proj, tmp_path):
    with_rules(proj)
    edit_rules(proj, "6. Keep each entry short.\n", "6. Keep each entry short and plain.\n", stage=False)
    change(proj, "work/README.md")
    told = transcript(tmp_path, "Nothing shown.")
    assert run_shown(proj, "git commit -m x", told) == (0, ""), "the change is neither staged nor named"
    for command in ("git commit -am x", "git commit -m x records/RULES.md", "git commit -m x -i records",
                    "git add records/RULES.md && git commit -m x", "cd records && git commit -m x RULES.md"):
        code, err = run_shown(proj, command, told)
        assert code == 2 and "this commit changes the rules file (records/RULES.md)" in err, command
    assert run_shown(proj, "git commit --dry-run -m x records/RULES.md", told) == (0, "")


def test_a_version_number_or_spaces_alone_need_not_be_shown(proj, tmp_path):
    with_rules(proj)
    edit_rules(proj, "# Rules (version 3)", "# Rules (version 4)")
    edit_rules(proj, "7. Date each change.", "7.  Date each change. ")
    told = transcript(tmp_path, "The version goes up.")
    assert run_shown(proj, "git commit -m x", told) == (0, "")
    edit_rules(proj, "5. Show the owner", "5. Always show the owner")
    code, err = run_shown(proj, "git commit -m x", told)
    assert code == 2 and "Always show" in err and "(version" not in err and "Date each" not in err


def test_an_amend_reads_the_change_of_the_commit_it_replaces(proj, tmp_path):
    with_rules(proj)
    edit_rules(proj, "7. Date each change.", "7. Date and sign each change.")
    git(proj, "commit", "-qm", "made before the hook")
    change(proj, "work/README.md")
    told = transcript(tmp_path, "Nothing shown.")
    assert run_shown(proj, "git commit -m x", told) == (0, "")
    assert run_shown(proj, "git commit --amend --no-edit", told)[0] == 2
    shown_both = transcript(tmp_path, "Before: 7. Date each change. After: 7. Date and sign each change.")
    assert run_shown(proj, "git commit --amend --no-edit", shown_both) == (0, "")


def test_an_unreadable_transcript_refuses_with_the_reason(proj, tmp_path):
    with_rules(proj)
    edit_rules(proj, "7. Date each change.", "7. Date and sign each change.")
    code, err = run_shown(proj, "git commit -m x", None)
    assert code == 2 and "cannot read this session's transcript" in err and "names no transcript_path" in err
    code, err = run_shown(proj, "git commit -m x", tmp_path / "missing.jsonl")
    assert code == 2 and "cannot read this session's transcript" in err and "No such file" in err
    (proj / "tools" / "transcript.py").unlink()
    code, err = run_shown(proj, "git commit -m x", transcript(tmp_path, "x"))
    assert code == 2 and "tools/transcript.py" in err


def test_a_new_rules_file_or_a_commit_without_it_goes_ahead(proj, tmp_path):
    shutil.copy(ROOT / "tools" / "transcript.py", proj / "tools" / "transcript.py")
    recorded(proj)
    (proj / "records" / "RULES.md").write_text(RULES, encoding="utf-8")
    git(proj, "add", "records/RULES.md")
    assert run_shown(proj, "git commit -m 'The rules'", None) == (0, ""), "a new project's first rules"
    git(proj, "commit", "-qm", "the rules")
    change(proj, "work/README.md")
    assert run_shown(proj, "git commit -m x", None) == (0, ""), "the rules file unchanged: no transcript read"


def test_paths_it_cannot_read_matter_only_when_the_rules_file_changed(tmp_path):
    """With light tracking too: the rules file is the same in every project."""
    proj = make_project(tmp_path, tracking="light")
    with_rules(proj)
    change(proj, "work/README.md", stage=False)
    assert run_shown(proj, 'git add "$F" && git commit -m x', None) == (0, "")
    edit_rules(proj, "7. Date each change.", "7. Date and sign each change.", stage=False)
    code, err = run_shown(proj, 'git add "$F" && git commit -m x', None)
    assert code == 2 and "paths in full" in err


def test_the_base_s_template_counts_its_words_between_jinja_tags(proj, tmp_path):
    """In the base the rules file is template/records/RULES.md.jinja, and records/RULES.md is its render.
    The tags are written in two pieces, so that a render of this file holds no Jinja (tests/test_render.py)."""
    var, tag = "{" + "{ default_branch }" + "}", "{" + "%"
    line = f"1. The main session pushes only `{var}`, `wip/` and `hold/` branches."
    template = ("# Rules (version 3)\n\n## 9. Git\n\n" + line
                + f"\n{tag} if tracking == 'full' %}}\nx\n{tag} endif %}}\n")
    with_rules(proj, template, rel="template/records/RULES.md.jinja")
    with_rules(proj, template.replace(var, "main"))
    new = line.replace("only", "and merges only")
    edit_rules(proj, line, new, rel="template/records/RULES.md.jinja")
    edit_rules(proj, line.replace(var, "main"), new.replace(var, "main"))
    edit_rules(proj, f"{tag} if tracking == 'full' %}}\nx\n", f"{tag} if tracking != 'light' %}}\nxy\n",
               rel="template/records/RULES.md.jinja")
    code, err = run_shown(proj, "git commit -m x", transcript(tmp_path, "Nothing shown."))
    assert code == 2 and "template/records/RULES.md.jinja" in err and "and merges only" in err
    assert "tracking" not in err and '"xy"' not in err, "a line of Jinja tags alone or a short line is not asked"
    rendered = transcript(tmp_path, "Before: " + line.replace(var, "main") + "\nAfter: "
                          + new.replace(var, "main"))
    assert run_shown(proj, "git commit -m x", rendered) == (0, ""), "the rendered lines show the template's"
    as_template = transcript(tmp_path, "Before:\n" + line + "\nAfter:\n" + new)
    assert run_shown(proj, "git commit -m x", as_template) == (0, ""), "the template's lines show the rendered ones"


def test_the_base_s_template_shows_a_render_without_its_condition_s_text(proj, tmp_path):
    """A line of the template holding a condition renders without the condition's text when the option is off (the
    base's records/RULES.md, section 7, item 5): the template's lines, shown, count for that render too."""
    tag = "{" + "%"
    cond = f"{tag} if use_principles %}} or the principles{tag} endif %}}"
    line = f"5. Show the entry. After a write of `CLAUDE.md`{cond}, the hook prints the change."
    template = "# Rules (version 3)\n\n## 7. Rules\n\n" + line + "\n"
    with_rules(proj, template, rel="template/records/RULES.md.jinja")
    with_rules(proj, template.replace(cond, ""))
    new = line + " The git guard checks the commit."
    edit_rules(proj, line, new, rel="template/records/RULES.md.jinja")
    edit_rules(proj, line.replace(cond, ""), new.replace(cond, ""))
    shown = transcript(tmp_path, "Before:\n" + line + "\nAfter:\n" + new)
    assert run_shown(proj, "git commit -m x", shown) == (0, ""), "the render with the option off"


# --- the refusal log ----------------------------------------------------------------------------

def test_a_refusal_and_its_passing_retry_are_logged(proj):
    change(proj, "work/README.md")
    assert run_session(proj, "git add -A")[0] == 2
    assert run_session(proj, "git add work/README.md")[0] == 0
    rows = log_rows(proj)
    assert [(r["hook"], r["result"], r["act"], r["session"]) for r in rows] == [
        ("guard_git", "refused", "Bash git add", "s1"), ("guard_git", "passed", "Bash git add", "s1")]


def test_the_log_keys_the_refused_call_and_its_repository(proj, tmp_path):
    """Report 2, finding 4: the act is the refused git call with its repository, not the command's first two
    words; a retry worded another way pairs with it, and a call in another repository does not."""
    change(proj, "work/README.md")
    top = os.path.realpath(proj)
    assert run_session(proj, f"git status --short | head -3; cd {proj} && git add -A")[0] == 2
    scratch = scratch_repo(tmp_path)
    assert run_session(proj, f"git -C {scratch} add f.txt")[0] == 0
    assert run_session(proj, f"git -C {proj} add work/README.md")[0] == 0
    assert [(r["result"], r["act"], r.get("repo")) for r in log_rows(proj)] == [
        ("refused", "Bash git add", top), ("passed", "Bash git add", top)]


def test_a_log_that_cannot_be_written_is_said_and_the_refusal_stands(proj):
    """Report 2, finding 6: the guard's own wrapper no longer swallows the failed write."""
    (proj / ".claude" / "state").write_text("a file where the folder should be", encoding="utf-8")
    code, err = run_session(proj, "git push --force origin main")
    assert code == 2 and "forced push" in err and "The hooks' log could not be written" in err


# --- git that gives no answer, or a failed read (report 2, findings 3 and 15) -------------------------

def test_git_slower_than_the_reader_waits_refuses_the_call_and_logs_a_fault(proj, tmp_path):
    """The reader's wait is made 1 second here, and the stand-in git takes 3: the agent's commit used to pass."""
    plant(proj, "guard_bash.py", "GIT_SECONDS = 10", "GIT_SECONDS = 1")
    code, out, err = run_hook(proj, "guard_git.py", "git commit -m x", agent=AGENT, session="s1",
                              env=slow_git(tmp_path / "bin", 3))
    assert code == 2 and "git gave it no answer it can use" in err and "within 1 seconds" in err
    assert "guard_git: the hook itself failed (GitUnavailable" in err
    assert [(r["hook"], r["result"], r["check"].split(":")[0]) for r in log_rows(proj)] == [
        ("guard_git", "fault", "GitUnavailable")]


def test_git_missing_refuses_each_git_call(proj, tmp_path):
    (tmp_path / "empty").mkdir()
    code, out, err = run_hook(proj, "guard_git.py", "git push origin main",
                              env={**os.environ, "PATH": str(tmp_path / "empty")})
    assert code == 2 and "git gave it no answer it can use" in err and "could not run" in err


def failing_git(folder, word):
    """A stand-in git that fails, as git does on an error (exit 128), when one of its words is `word`."""
    folder.mkdir(parents=True, exist_ok=True)
    stand_in = folder / "git"
    stand_in.write_text("#!/bin/sh\nfor a in \"$@\"; do [ \"$a\" = \"" + word + "\" ] && { echo 'fatal: planted failure' >&2; "
                        "exit 128; }; done\nexec " + shutil.which("git") + " \"$@\"\n", encoding="utf-8")
    stand_in.chmod(0o755)
    return {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


@pytest.mark.parametrize("word, branch, command", [
    ("grep", "wip/base-update", "git commit -m x"),                     # the conflict markers
    ("*.rej", "wip/base-update", "git commit -m x"),                    # the .rej files
    ("ls-files", "main", "git add work/README.md && git commit -m x"),  # the files a git add stages
    ("diff-tree", "main", "git commit --amend -m x"),                   # the files of the commit it replaces
])
def test_a_failed_inner_read_refuses_the_commit(proj, tmp_path, word, branch, command):
    """Each read took a git error for "nothing found", and the commit went ahead."""
    if branch != "main":
        git(proj, "switch", "-qc", branch)
    change(proj, "work/README.md")
    git(proj, "commit", "-qm", "one")   # a commit of its own for --amend to replace
    change(proj, "work/README.md")
    code, out, err = run_hook(proj, "guard_git.py", command, env=failing_git(tmp_path / "bin", word))
    assert code == 2 and "failed in" in err and "planted failure" in err, err
    assert run_hook(proj, "guard_git.py", command)[0] == 0, "the same commit with git working"


def test_a_push_or_merge_of_the_main_session_in_a_folder_it_cannot_read_is_refused(unchanged):
    for command in ('cd "$P" && git push origin feature', 'cd "$P" && git merge wip/x', 'cd - && git add a.md'):
        code, err = run(unchanged, command)
        assert code == 2 and "cannot read the folder" in err, command
