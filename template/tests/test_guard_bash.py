"""Tests of .claude/hooks/guard_bash.py, the guard on copier, on a fetch with a browser's
User-Agent and on a run of the whole suite by hand: a curl or wget call with a browser's User-Agent
runs only after the robots check allows its address; copier update runs off the default branch, and
only after the files of a new tracking are committed; an update with --trust asks the owner, and a
copy with it goes ahead; a command of the suite's list, run by hand in the project, is refused and
the refusal names the runner, while a narrowed run, the runner and a run in a clone go ahead.
The commands the skills web-research and base-update give pass. A fault of the guard refuses the
call, and says how to repair it. The helpers here build a small project in a scratch folder, and
tests/test_guard_git.py uses them too.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test", "-c", "init.defaultBranch=main",
       "-c", "commit.gpgsign=false"]
FULL = ("records/STATE.md", "records/STATE_HISTORY.md", "records/BACKLOG.json", "records/sessions/README.md")
# A stand-in for tools/robots_check.py: it logs each address (its last word; the hook passes "--seconds S"
# first), and refuses those that hold "blocked".
ROBOTS = ("import sys\n"
          "open(__file__ + '.log', 'a').write(sys.argv[-1] + '\\n')\n"
          "if 'blocked' in sys.argv[-1]:\n"
          "    print('DISALLOWED for * - do not retry, go to step 3')\n"
          "    sys.exit(1)\n"
          "print('ALLOWED - robots.txt permits this path')\n")
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36"


def git(cwd, *args):
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def make_project(base, tracking="full", private=""):
    """A project with the two hooks, tools/project_paths.py, the hooks' log (tools/hook_log.py), a stand-in
    robots check, an answers file, and a git repository on main whose tracking files are committed."""
    proj = base / "proj"
    (proj / ".claude" / "hooks").mkdir(parents=True)
    for name in ("guard_git.py", "guard_bash.py"):
        shutil.copy(ROOT / ".claude" / "hooks" / name, proj / ".claude" / "hooks" / name)
    (proj / "tools").mkdir()
    for name in ("project_paths.py", "hook_log.py"):
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    (proj / "tools" / "robots_check.py").write_text(ROBOTS, encoding="utf-8")
    (proj / ".copier-answers.yml").write_text(
        f"_src_path: gh:example/base\ndefault_branch: main\ntracking: {tracking}\nprivate_folder: '{private}'\n",
        encoding="utf-8")
    live = f"{private}/" if private else ""
    for rel in [live + f for f in (FULL if tracking == "full" else ("TODO.md",))] + [f"{live}work/README.md"]:
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        (proj / rel).write_text("start\n", encoding="utf-8")
    git(proj, "init", "-q")
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "start")
    git(proj, "remote", "add", "origin", "https://example.invalid/proj.git")
    return proj


def run_hook(proj, hook, command, cwd=None, agent=None, session=None, env=None, **given):
    """(exit code, stdout, stderr) of a hook of `proj` on one Bash command; `given` adds fields to tool_input."""
    data = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command, **given},
            "cwd": str(cwd or proj)}
    if agent:
        data.update(agent_id=agent, agent_type="opus-xhigh")
    if session:
        data["session_id"] = session
    r = subprocess.run([sys.executable, str(proj / ".claude" / "hooks" / hook)], input=json.dumps(data),
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout, r.stderr


def log_rows(proj):
    """The rows of the hooks' log of `proj`."""
    log = proj / ".claude/state/hook_log.jsonl"
    return [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


def plant(proj, hook, old, new):
    """Change the copy of a hook in `proj`, once: a constant made small for a test, or a planted fault."""
    path = proj / ".claude" / "hooks" / hook
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def slow_git(folder, seconds):
    """A folder holding a stand-in git that waits `seconds`, then runs the real one; PATH starts with it."""
    folder.mkdir(parents=True, exist_ok=True)
    stand_in = folder / "git"
    stand_in.write_text(f"#!/bin/sh\nsleep {seconds}\nexec {shutil.which('git')} \"$@\"\n", encoding="utf-8")
    stand_in.chmod(0o755)
    return {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


def run(proj, command, cwd=None):
    return run_hook(proj, "guard_bash.py", command, cwd)


def checked(proj):
    log = proj / "tools" / "robots_check.py.log"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@pytest.fixture
def proj(tmp_path):
    return make_project(tmp_path)


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    """One project for the tests that change nothing in it, with the robots check's log emptied."""
    return make_project(tmp_path_factory.mktemp("shared"))


@pytest.fixture
def unchanged(shared):
    (shared / "tools" / "robots_check.py.log").unlink(missing_ok=True)
    return shared


# --- the retry with browser headers -------------------------------------------------------------

# The skill web-research's retry, section 3.2; retry() fills in the scratch folder and the address.
RETRY = ("cd \"{scratch}\" && curl -sSL --max-time 45 -o page.html -w \"HTTP %{http_code} size=%{size_download}\\n\" \\\n"
         " -H 'User-Agent: " + BROWSER + "' \\\n"
         " -H 'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8' \\\n"
         " -H 'Accept-Language: en-GB,en;q=0.9' \\\n"
         " -H 'Accept-Encoding: gzip, deflate, br' --compressed \\\n"
         " -H 'Sec-Fetch-Dest: document' -H 'Sec-Fetch-Mode: navigate' -H 'Sec-Fetch-Site: none' \\\n"
         " -H 'Upgrade-Insecure-Requests: 1' \\\n"
         " '{url}'")


def retry(scratch, url):
    return RETRY.replace("{scratch}", str(scratch)).replace("{url}", url)


def test_the_skills_retry_runs_after_the_robots_check_allows_it(proj, tmp_path):
    code, out, err = run(proj, retry(tmp_path, "https://example.org/page"))
    assert (code, out, err) == (0, "", "")
    assert checked(proj) == ["https://example.org/page"]


REFUSED_FETCHES = {
    "the skill's retry": retry("/tmp/s", "https://example.org/blocked"),
    "curl -A": f"curl -sS -A '{BROWSER}' https://example.org/blocked -o page.html",
    "curl --user-agent": "curl --user-agent 'Mozilla/5.0 (X11)' --url https://example.org/blocked",
    "curl -sSLA cluster": "curl -sSLA 'Mozilla/5.0' https://example.org/blocked",
    "wget --user-agent=": "wget --user-agent='Mozilla/5.0 (X11)' https://example.org/blocked",
    "wget --header": "wget --header 'User-Agent: Mozilla/5.0' -O page.html https://example.org/blocked",
    "after cd, in bash -c": "cd /tmp && bash -c \"curl -A 'Mozilla/5.0' https://example.org/blocked\"",
}


@pytest.mark.parametrize("command", REFUSED_FETCHES.values(), ids=REFUSED_FETCHES.keys())
def test_a_disallowed_address_is_refused(unchanged, command):
    code, out, err = run(unchanged, command)
    assert code == 2 and "DISALLOWED" in err and "web-research" in err
    assert checked(unchanged) == ["https://example.org/blocked"]


def test_an_address_the_hook_cannot_read_is_refused(proj):
    for command in ("curl -sSL -H 'User-Agent: Mozilla/5.0' \"$URL\"", "curl -A 'Mozilla/5.0' example.org/page",
                    "curl -A \"$UA\" \"https://$HOST/page\""):
        code, out, err = run(proj, command)
        assert code == 2 and "address in full" in err, command
    assert checked(proj) == []


def test_a_missing_robots_check_refuses(proj):
    (proj / "tools" / "robots_check.py").unlink()
    code, out, err = run(proj, f"curl -A '{BROWSER}' https://example.org/page")
    assert code == 2 and "robots_check.py is missing" in err


PASSING_FETCHES = (
    "curl -sS https://example.org/blocked",
    "curl -sS -A 'Claude-User' https://example.org/blocked",
    "wget -A '*.pdf' https://example.org/blocked",
    "python3 tools/robots_check.py 'https://example.org/blocked'",
    "grep -n 'curl -A Mozilla/5.0 https://example.org/blocked' notes.txt",
    "curl -sS -d \"$DATA\" https://example.org/blocked",
)


@pytest.mark.parametrize("command", PASSING_FETCHES)
def test_a_fetch_without_a_browser_user_agent_goes_ahead_unchecked(unchanged, command):
    assert run(unchanged, command) == (0, "", "")
    assert checked(unchanged) == []


# --- copier update ---------------------------------------------------------------------------

UPDATE = "copier update --skip-answered --defaults --conflict inline"


def test_an_update_on_the_default_branch_is_refused(proj, tmp_path):
    for command, cwd in ((UPDATE, proj), (f"cd {proj} && {UPDATE}", tmp_path), (f"{UPDATE} {proj}", tmp_path),
                         (f"cd {proj}/work && {UPDATE} ..", tmp_path)):
        code, out, err = run(proj, command, cwd=cwd)
        assert code == 2 and "wip/base-update" in err and "default branch" in err, command


def test_without_an_answer_the_default_branch_is_main_or_master(tmp_path):
    proj = make_project(tmp_path)
    answers = proj / ".copier-answers.yml"
    answers.write_text(answers.read_text(encoding="utf-8").replace("default_branch: main\n", ""), encoding="utf-8")
    assert run(proj, UPDATE)[0] == 2
    git(proj, "branch", "-m", "master")
    assert run(proj, UPDATE)[0] == 2
    git(proj, "branch", "-m", "trunk")
    assert run(proj, UPDATE) == (0, "", "")


def test_an_update_on_its_own_branch_or_pretended_goes_ahead(proj):
    assert run(proj, UPDATE + " --pretend") == (0, "", "")
    assert run(proj, "copier update -n --defaults") == (0, "", "")
    git(proj, "switch", "-qc", "wip/base-update")
    assert run(proj, UPDATE + " --vcs-ref v0.3 --data use_principles=true") == (0, "", "")


def test_an_update_in_a_folder_the_hook_cannot_read_is_refused(proj):
    code, out, err = run(proj, f'cd "$P" && {UPDATE}')
    assert code == 2 and "literal path" in err


@pytest.mark.parametrize("flags", ["-d tracking=light", "--data tracking=light", "--data=tracking=light",
                                   "-dtracking=light"])
def test_a_tracking_change_needs_the_new_file_committed(proj, flags):
    git(proj, "switch", "-qc", "wip/base-update")
    code, out, err = run(proj, f"copier update --defaults {flags}")
    assert code == 2 and "switch_tracking.py --to light" in err and "TODO.md" in err
    (proj / "TODO.md").write_text("# To-do\n", encoding="utf-8")
    assert run(proj, f"copier update --defaults {flags}")[0] == 2, "written but not committed"
    git(proj, "add", "TODO.md")
    git(proj, "commit", "-qm", "carry the tracking over to light")
    assert run(proj, f"copier update --defaults {flags}") == (0, "", "")


def test_a_tracking_change_from_a_data_file_and_under_the_private_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    proj = make_project(tmp_path, tracking="light", private="data")
    git(proj, "switch", "-qc", "wip/base-update")
    (tmp_path / "answers.yml").write_text("tracking: full\n", encoding="utf-8")
    code, out, err = run(proj, f"copier update --defaults --data-file {tmp_path}/answers.yml")
    assert code == 2 and "data/records/STATE.md" in err
    assert run(proj, "copier update --defaults -d tracking=light") == (0, "", ""), "the mode it already has"


# --- --trust --------------------------------------------------------------------------------

def test_trust_at_an_update_asks_the_owner(proj):
    git(proj, "switch", "-qc", "wip/base-update")
    for command in (UPDATE + " --trust", "copier update --UNSAFE --defaults", "copier recopy --trust --defaults",
                    UPDATE + " --pretend --trust"):
        code, out, err = run(proj, command)
        decision = json.loads(out)["hookSpecificOutput"]
        assert (code, err) == (0, "") and decision["permissionDecision"] == "ask", command
        assert decision["hookEventName"] == "PreToolUse" and "owner" in decision["permissionDecisionReason"]


def test_trust_at_a_copy_goes_ahead(proj, tmp_path):
    """A copier copy renders the base into a folder of its own, as a brief's render into a scratch folder does."""
    for command in (f"copier copy --trust --defaults gh:example/base {tmp_path}/out",
                    f"copier copy --UNSAFE gh:example/base {tmp_path}/out",
                    f"cd {tmp_path} && copier copy --trust --defaults --vcs-ref HEAD {proj} render"):
        assert run(proj, command) == (0, "", ""), command


def test_a_refusal_outranks_the_question(proj):
    code, out, err = run(proj, UPDATE + " --trust")
    assert code == 2 and out == "" and "default branch" in err


# --- the commands the skills give -----------------------------------------------------------

SKILL_COMMANDS = (
    "git branch --show-current",
    "git rev-parse HEAD",
    "git worktree add ../base-update -b wip/base-update",
    "git show HEAD:.copier-answers.yml > {scratch}/answers-old.yml",
    "copier copy --quiet --defaults --vcs-ref abc1234 --data-file {scratch}/answers-old.yml gh:example/base "
    "{scratch}/base-old",
    UPDATE,
    UPDATE + " --vcs-ref HEAD --data use_principles=true",
    "git status --short",
    "diff {scratch}/base-old/CLAUDE.md {scratch}/base-new/CLAUDE.md",
    "git diff --name-only --diff-filter=U",
    "python3 tools/lint_skills.py",
    "python3 tools/security_guards.py",
    "python3 -m pytest -q",
    "git checkout abc1234 -- CLAUDE.md",
    "python3 tools/switch_tracking.py --to light",
    "python3 tools/robots_check.py 'https://example.org/page'",
    retry("{scratch}", "https://example.org/page"),
    "cd \"{scratch}\" && python3 -I -c \"\nimport re, html\nh = open('page.html', encoding='utf-8', "
    "errors='replace').read()\nprint(h[:6000])\n\"",
)


def test_the_skills_commands_go_ahead(proj, tmp_path):
    """The commands of the skills base-update (on wip/base-update) and web-research."""
    git(proj, "switch", "-qc", "wip/base-update")
    for command in SKILL_COMMANDS:
        assert run(proj, command.replace("{scratch}", str(tmp_path))) == (0, "", ""), command


def hook_input(proj, given):
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/guard_bash.py")], input=given,
                       capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def test_other_tools_go_ahead_and_every_bash_command_is_read(proj):
    data = {"tool_name": "Write", "tool_input": {"file_path": "x", "content": UPDATE}, "cwd": str(proj)}
    assert hook_input(proj, json.dumps(data)) == (0, "", "")
    code, out, err = run(proj, "echo 'unclosed")
    assert code == 2 and "cannot parse this command (unclosed quote)" in err, "no raw text lets a command go unread"


@pytest.mark.parametrize("command", [f"cu''rl -sS -A '{BROWSER}' https://example.org/blocked",
                                     f"$'curl' -sS -A '{BROWSER}' https://example.org/blocked",
                                     f"c\\url -sS -A '{BROWSER}' https://example.org/blocked",
                                     f"\"cu\"rl -sS -A $'Mozilla/5.0' https://example.org/blocked"])
def test_a_program_name_written_with_quotes_is_read(unchanged, command):
    """The shell joins cu''rl into curl; a look at the raw text before the reader missed it (VERIFY_audit_hooks.md,
    finding 3)."""
    code, out, err = run(unchanged, command)
    assert code == 2 and "DISALLOWED" in err, command
    assert checked(unchanged) == ["https://example.org/blocked"]


def test_an_update_whose_program_name_is_written_with_quotes_is_read(proj):
    code, out, err = run(proj, "co''pier update --defaults")
    assert code == 2 and "default branch" in err


def test_shells_nested_deeper_than_the_reader_reads_are_refused(unchanged):
    command = f"curl -A '{BROWSER}' https://example.org/blocked"
    for depth in range(1, 5):
        command = "bash -c " + json.dumps(command)
        code, out, err = run(unchanged, command)
        if depth <= 3:
            assert code == 2 and "DISALLOWED" in err, depth
        else:
            assert code == 2 and "shells nested deeper than 3" in err, depth


@pytest.mark.parametrize("given", ["not json", "[]", '{"cwd": "/tmp"}', '{"tool_name": "Bash", "tool_input": "x"}',
                                   '{"tool_name": "Bash", "tool_input": {"description": "no command"}}'])
def test_a_broken_input_is_refused(proj, given):
    code, out, err = hook_input(proj, given)
    assert code == 2 and out == "" and "Refused by the Bash guard, .claude/hooks/guard_bash.py" in err
    assert "its input is broken" in err and "Edit and Write" in err


def test_a_command_it_cannot_parse_is_refused(proj):
    """The shell refuses only the line that holds an unclosed quote, and runs the lines before it."""
    for command in ("copier update 'unclosed", f"{UPDATE} --pretend\necho \"unclosed"):
        code, out, err = run(proj, command)
        assert code == 2 and out == "" and "cannot parse this command (unclosed" in err, command


def test_an_error_inside_its_checks_refuses_the_call(proj):
    hook = proj / ".claude/hooks/guard_bash.py"
    text = hook.read_text(encoding="utf-8")
    planted = text.replace("def copier_parts(args):\n", "def copier_parts(args):\n    raise RuntimeError('planted fault')\n", 1)
    assert planted != text
    hook.write_text(planted, encoding="utf-8")
    code, out, err = run(proj, UPDATE + " --pretend")
    assert code == 2 and out == "" and "Refused by the Bash guard" in err and "(RuntimeError: planted fault)" in err
    assert "Edit and Write" in err
    assert run(proj, "ls -la") == (0, "", ""), "a call that does not reach the failing check still goes ahead"


def test_registered_on_bash():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    found = [h for e in hooks if e.get("matcher") == "Bash" for h in e["hooks"] if "guard_bash.py" in h["command"]]
    budget = int(re.search(r"^ROBOTS_BUDGET = (\d+)", (ROOT / ".claude/hooks/guard_bash.py").read_text(
        encoding="utf-8"), re.M).group(1))
    assert found and found[0]["timeout"] >= budget + 5, "the robots checks of one call end inside the hook's time"
    assert found[0].get("onFailure") == "block", "a failure of the hook, a timeout included, refuses the call"


def test_the_robots_checks_of_one_call_share_one_budget(proj):
    """Each check is given the time left (--seconds); an address left without enough time is refused, with the
    advice to fetch one address per call (report 2, finding 9). Here the budget is made 4 seconds and the
    stand-in check takes 2."""
    plant(proj, "guard_bash.py", "ROBOTS_BUDGET = 50", "ROBOTS_BUDGET = 4")
    plant(proj, "guard_bash.py", "ROBOTS_LEAST = 5", "ROBOTS_LEAST = 2")
    (proj / "tools" / "robots_check.py").write_text(
        "import sys, time\nopen(__file__ + '.log', 'a').write(' '.join(sys.argv[1:]) + '\\n')\ntime.sleep(2)\n"
        "print('ALLOWED - robots.txt permits this path')\n", encoding="utf-8")
    start = time.monotonic()
    code, out, err = run(proj, f"curl -A '{BROWSER}' https://example.org/one https://example.org/two")
    assert time.monotonic() - start < 4 + 2, "the hook ends near its budget"
    assert code == 2 and "Fetch one address per call" in err and "https://example.org/two" in err
    first = checked(proj)
    assert len(first) == 1 and first[0].startswith("--seconds ") and first[0].endswith("https://example.org/one")
    assert 1 <= int(first[0].split()[1]) <= 4, "the check is given at most the time left"
    (proj / "tools" / "robots_check.py.log").unlink()
    assert run(proj, f"curl -A '{BROWSER}' https://example.org/one") == (0, "", ""), "one address: it fits"


def test_a_check_that_runs_out_of_its_time_is_refused_with_the_same_advice(proj):
    """A check that answers exit 3 ran out of the seconds it was given (tools/robots_check.py)."""
    (proj / "tools" / "robots_check.py").write_text(
        "import sys\nprint('UNCONFIRMED (no time left within 3 seconds) - check it in a call of its own')\n"
        "sys.exit(3)\n", encoding="utf-8")
    code, out, err = run(proj, f"curl -A '{BROWSER}' https://example.org/one")
    assert code == 2 and "Fetch one address per call" in err and "no time left within 3 seconds" in err


def test_git_without_an_answer_refuses_the_update_and_logs_a_fault(proj, tmp_path):
    """git slower than the reader waits, or missing: no folder is read as outside every repository (report 2,
    finding 3). The reader's wait is made 1 second here, and the stand-in git takes 3."""
    plant(proj, "guard_bash.py", "GIT_SECONDS = 10", "GIT_SECONDS = 1")
    code, out, err = run_hook(proj, "guard_bash.py", UPDATE, session="s1", env=slow_git(tmp_path / "bin", 3))
    assert code == 2 and "git gave it no answer" in err and "within 1 seconds" in err
    assert [(r["hook"], r["result"], r["check"].split(":")[0]) for r in log_rows(proj)] == [
        ("guard_bash", "fault", "GitUnavailable")]
    code, out, err = run_hook(proj, "guard_bash.py", UPDATE, env={**os.environ, "PATH": str(tmp_path / "empty")})
    assert code == 2 and "git gave it no answer" in err and "could not run" in err, "git missing"


@pytest.mark.parametrize("flags", ["--data-file {tmp}/missing.yml", "--data-file \"$ANSWERS\"", "-d \"tracking=$MODE\""])
def test_a_tracking_value_it_cannot_read_is_refused(proj, tmp_path, flags):
    git(proj, "switch", "-qc", "wip/base-update")
    code, out, err = run(proj, "copier update --defaults " + flags.replace("{tmp}", str(tmp_path)))
    assert code == 2 and "cannot read whether this copier update changes the tracking" in err


def test_a_log_that_cannot_be_written_is_said_and_the_refusal_stands(proj):
    """Report 2, finding 6: the failed write of the hooks' log is said on the error output."""
    (proj / ".claude" / "state").write_text("a file where the folder should be", encoding="utf-8")
    code, out, err = run_hook(proj, "guard_bash.py", UPDATE, session="s1")
    assert code == 2 and "default branch" in err and "The hooks' log could not be written" in err


def test_a_refusal_is_logged_and_its_retry_on_its_branch_passes(proj):
    """The guard writes its refusal to the hooks' log (tools/hook_log.py), and the pass of the same act after it."""
    shutil.copy(ROOT / "tools" / "hook_log.py", proj / "tools" / "hook_log.py")

    def go(command):
        data = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                "tool_input": {"command": command}, "cwd": str(proj)}
        return subprocess.run([sys.executable, str(proj / ".claude/hooks/guard_bash.py")], input=json.dumps(data),
                              capture_output=True, text=True).returncode

    assert go(f"cd {proj} && echo start && {UPDATE}") == 2
    git(proj, "switch", "-qc", "wip/base-update")
    assert go(UPDATE) == 0
    rows = log_rows(proj)
    top = os.path.realpath(proj)
    assert [(r["hook"], r["act"], r.get("repo"), r["result"]) for r in rows] == [
        ("guard_bash", "Bash copier update", top, "refused"), ("guard_bash", "Bash copier update", top, "passed")], \
        "the act is the refused call's, not the command's first words (report 2, finding 4)"
    assert go(f"curl -A '{BROWSER}' https://example.org/blocked") == 2
    assert [(r["act"], r.get("repo"), r["result"]) for r in log_rows(proj)][-1] == ("Bash curl", None, "refused")


# --- item 4: a run of the whole suite by hand -------------------------------------------------------

SUITE = "python3 -m pytest -q"


def listed_project(base, commands=(SUITE,)):
    """A project as make_project() builds it, with the record's tool, the runner, a list of the suite's commands,
    `commands` (None: no list file), and a tests folder that holds one test file and one folder."""
    proj = make_project(base)
    for name in ("suite_record.py", "run_suite.py"):
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    if commands is not None:
        (proj / "tools/suite.json").write_text(json.dumps({"commands": list(commands)}) + "\n", encoding="utf-8")
    (proj / "tests/hooks").mkdir(parents=True)
    (proj / "tests/test_x.py").write_text("def test_one():\n    pass\n", encoding="utf-8")
    (proj / "tests/hooks/test_y.py").write_text("def test_two():\n    pass\n", encoding="utf-8")
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "the suite's tools and tests")
    return proj


@pytest.fixture(scope="module")
def listed(tmp_path_factory):
    """One project with a list, for the tests that change nothing in it."""
    return listed_project(tmp_path_factory.mktemp("listed"))


WHOLE_RUNS = {
    "the list's command": SUITE,
    "the tests folder added": SUITE + " tests",
    "words between and after": "python3 -m pytest tests/ -x -q --tb=short",
    "the top folder, the program by its path": "/usr/bin/python3 -m pytest -q .",
    "an option's value": SUITE + " -n 4",
    "in a chain, its output in a pipe": "echo start && " + SUITE + " 2>&1 | tail -5",
    "under a time limit": "timeout 3600 " + SUITE,
    "in bash -c": "bash -c '" + SUITE + "'",
    "from the tests folder": "cd tests && " + SUITE,
}


@pytest.mark.parametrize("command", WHOLE_RUNS.values(), ids=WHOLE_RUNS.keys())
def test_a_run_of_the_whole_suite_by_hand_is_refused_and_names_the_runner(listed, command):
    code, out, err = run(listed, command)
    assert code == 2 and out == "" and "Refused: this command runs the project's whole suite by hand." in err
    assert f"It runs {SUITE}, a command of the suite's list, tools/suite.json, in {os.path.realpath(listed)}." in err
    assert "python3 tools/run_suite.py, as a tracked background task of the session" in err
    assert "given a time limit of 2 hours; or python3 tools/run_suite.py --background, detached" in err
    assert "A run narrowed to named test files, test names or a -k selection goes ahead" in err


def test_the_time_limit_and_the_background_flag_change_nothing(listed, tmp_path):
    """The Bash call's own time limit and its run_in_background; and a run started from another folder."""
    for given in ({"timeout": 3600000}, {"run_in_background": True}, {"timeout": 600000, "run_in_background": True}):
        code, out, err = run_hook(listed, "guard_bash.py", SUITE, **given)
        assert code == 2 and "whole suite by hand" in err, given
    code, out, err = run(listed, f"cd {listed} && {SUITE}", cwd=tmp_path)
    assert code == 2 and "whole suite by hand" in err


PART_RUNS = {
    "a test file": SUITE + " tests/test_x.py",
    "a test": SUITE + " tests/test_x.py::test_one",
    "a folder of the tests": SUITE + " tests/hooks",
    "a path that names nothing": SUITE + " tests/test_new",
    "-k": SUITE + " -k render",
    "-k joined": SUITE + " -krender",
    "a second -m": SUITE + " -m slow",
    "--deselect": SUITE + " --deselect tests/test_x.py::test_one",
    "--lf": SUITE + " --lf",
    "--collect-only": SUITE + " --collect-only",
    "a word in a shell variable": SUITE + ' "$FILE"',
    "another folder": "cd work && " + SUITE,
    "written otherwise": "python3 -m pytest tests",
    "the runner": "python3 tools/run_suite.py",
    "the runner, detached": "python3 tools/run_suite.py --background",
}


@pytest.mark.parametrize("command", PART_RUNS.values(), ids=PART_RUNS.keys())
def test_a_narrowed_run_and_the_runner_go_ahead(listed, command):
    assert run(listed, command) == (0, "", "")


def test_a_run_in_a_clone_outside_the_project_goes_ahead_and_one_in_a_worktree_is_refused(tmp_path):
    """The check applies in the project's repository and each of its worktrees; an agent's clone in a scratch folder
    is another repository."""
    proj = listed_project(tmp_path)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(proj), str(clone)], check=True, capture_output=True)
    assert run(proj, SUITE, cwd=clone) == (0, "", "")
    assert run(proj, f"cd {clone} && {SUITE} tests", cwd=proj) == (0, "", "")
    worktree = tmp_path / "worktree"
    git(proj, "worktree", "add", "-q", "--detach", str(worktree))
    code, out, err = run(proj, SUITE, cwd=worktree)
    assert code == 2 and f"in {os.path.realpath(worktree)}." in err


def test_an_empty_missing_or_broken_list_refuses_nothing(tmp_path):
    for commands in ((), None):
        proj = listed_project(tmp_path / str(commands is None), commands)
        assert run(proj, SUITE) == (0, "", ""), commands
    (proj / "tools/suite.json").write_text("{not json\n", encoding="utf-8")
    assert run(proj, SUITE) == (0, "", ""), "the runner and the merge check refuse a broken list"


@pytest.mark.parametrize("missing", ["suite_record.py", "run_suite.py"])
def test_without_the_record_s_tool_or_the_runner_nothing_is_refused(tmp_path, missing):
    proj = listed_project(tmp_path)
    (proj / "tools" / missing).unlink()
    assert run(proj, SUITE) == (0, "", "")


def test_a_list_of_several_commands_refuses_each(tmp_path):
    proj = listed_project(tmp_path, commands=(SUITE, "python3 tools/lint_skills.py"))
    code, out, err = run(proj, "python3 tools/lint_skills.py")
    assert code == 2 and "It runs python3 tools/lint_skills.py, a command of the suite's list" in err
    assert run(proj, "python3 tools/lint_skills.py --help") == (0, "", "")


def test_the_refusal_is_logged_as_a_suite_run_in_its_repository(tmp_path):
    proj = listed_project(tmp_path)
    code, out, err = run_hook(proj, "guard_bash.py", SUITE, session="s1")
    assert code == 2
    assert [(r["hook"], r["act"], r.get("repo"), r["check"], r["result"]) for r in log_rows(proj)] == [
        ("guard_bash", "Bash suite run", os.path.realpath(proj), "this command runs the project's whole suite by hand.",
         "refused")]
