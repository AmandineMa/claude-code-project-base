"""Each closed session record lists the session's test failures (row T-042).

The root CLAUDE.md, the owner's preference on tests: each time a test fails, its root cause is
analysed and recorded. A failure of the coordinator's own suite run is no checker's finding, so no
filing step asks for its analysis; this test asks at the record. The closing entry of a session
record (its section "## Closing entry") holds a bullet whose bold label starts "Test failures",
e.g. "**Test failures this session, each with its cause:**", and after it the list: each failure
with its cause or the to-do row that holds its analysis, on the same line or as indented bullets
below it. "none" is a list. The test checks that the list is there and not empty, not that an
analysis is sound: that stays the coordinator's. The reading is the close-out gate's, check CE
(tools/closeout.py, missing_lists()); this test runs it on the default branch's records.

Read: records/sessions/SESSION_<date>.md and SESSION_<date>_<n>.md. Every record but the newest,
by the date and the number in its name (none is 1), is closed, and must hold the heading "##
Closing entry" with the bullet and its list; the newest is the open session's while it has no
heading of a close, a level-2 heading whose first word starts "Clos", e.g., "## Close" or
"## Closing entry" (tools/closeout.py, closing_heading()), and is read like the others once it
has one. Left out: the records of sessions
that started before FROM, by the date in their name. The owner ruled the check on 2026-12-06, in a
session that had started the day before (the job record, entry "Session 4: the owner on test
failures left without analysis"); the records closed before then carry no such list, and a record
is not edited to suit a later rule. A date rather than a list of names: the cut stays right as
records are added, with nothing to keep. Where: the session records live on the default branch
(DEFAULT), so on it the test reads the folder, and off it (a task branch, or no branch) it reads
that branch's records by git ls-tree and git show, else those of origin/<branch>, else the
folder's stale copies, and says which it read. The owner's ruling "Strict test, two additions"
(the job record, AFK-13): the two records that slipped, sessions 9 and 10, got the heading in an
addition at their end.
"""
import importlib.util
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
SESSIONS = "records/sessions"
DEFAULT = "main"
FROM = "2026-12-06"

_SPEC = importlib.util.spec_from_file_location("closeout_for_records", ROOT / "tools/closeout.py")
GATE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(GATE)
RECORD = GATE.SESSION_RECORD


def git(root, *args):
    """git's output in root, or None when it fails or cannot run."""
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def folder_records(folder):
    """{name: text} of the session records in a folder."""
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(pathlib.Path(folder).glob("SESSION_*.md"))}


def records_read(root=ROOT, default=DEFAULT):
    """({name: text} of the session records, where they were read): the folder on the default branch or
    outside git; off it, the default branch's records by git, else those of origin/<default>, else the folder."""
    branch = git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if git(root, "rev-parse", "--git-dir") is None or (branch or "").strip() == default:
        return folder_records(pathlib.Path(root) / SESSIONS), "the folder"
    for ref in (default, f"origin/{default}"):
        if git(root, "rev-parse", "--verify", "--quiet", f"{ref}^" + "{commit}") is None:
            continue
        names = (git(root, "ls-tree", "--name-only", f"{ref}:{SESSIONS}") or "").split()
        texts = {n: git(root, "show", f"{ref}:{SESSIONS}/{n}") for n in names if RECORD.fullmatch(n)}
        return {n: t for n, t in texts.items() if t is not None}, ref
    return folder_records(pathlib.Path(root) / SESSIONS), f"the folder (no {default} or origin/{default})"


def missing_lists(records, since=FROM):
    """The gate's reading (tools/closeout.py, check CE), its one home."""
    return GATE.missing_lists(records, since)


def test_each_closed_session_record_lists_its_test_failures():
    records, where = records_read()
    missing = missing_lists(records)
    assert missing == [], (f"These session records ({where}) close without the heading \"## Closing entry\" or "
                           "without the list of the session's test failures, each with its cause or the row of its "
                           "analysis (\"none\" is a list): " + ", ".join(missing))


CLOSED = "# Session\n\n## What it did\n\n- Work.\n\n## Closing entry\n\n- **Done:** the work.\n{line}- **Next:** more.\n"


def test_the_check_finds_a_closing_entry_without_the_list(tmp_path):
    records = {
        "SESSION_2026-12-07.md": CLOSED.format(line="- **Test failures this session, each with its cause:** "
                                                    "`tests/test_x.py` (a stale fixture; T-050).\n"),
        "SESSION_2026-12-07_2.md": CLOSED.format(line="- **Test failures this session:** none.\n"),
        "SESSION_2026-12-07_3.md": CLOSED.format(line="- **Test failures this session:**\n"
                                                      "  - `tests/test_y.py`: its analysis is row T-051.\n"),
        "SESSION_2026-12-08.md": CLOSED.format(line=""),                                     # the list missing
        "SESSION_2026-12-08_2.md": CLOSED.format(line="- **Test failures this session:**\n"),  # an empty list
        "SESSION_2026-12-08_10.md": "# Session\n\nClosing entry: done. Test failures: none.\n",  # no heading
        "SESSION_2026-12-05.md": CLOSED.format(line=""),           # closed before the rule: left out
        "SESSION_2026-12-09.md": "# Session\n\n## What it did\n\n- Open.\n",               # the open session
        "README.md": "# Sessions\n",
    }
    for name, text in records.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert missing_lists(folder_records(tmp_path)) == [
        "SESSION_2026-12-08.md", "SESSION_2026-12-08_2.md", "SESSION_2026-12-08_10.md"]
    assert missing_lists(folder_records(tmp_path), since="2026-12-01") == [
        "SESSION_2026-12-05.md", "SESSION_2026-12-08.md", "SESSION_2026-12-08_2.md", "SESSION_2026-12-08_10.md"]
    (tmp_path / "SESSION_2026-12-09.md").unlink()
    assert missing_lists(folder_records(tmp_path)) == ["SESSION_2026-12-08.md", "SESSION_2026-12-08_2.md"], \
        "now the newest, by its number (10 after 2), the record without the heading is the open session's"


def run_git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
                   check=True, capture_output=True)


def test_off_the_default_branch_the_default_branch_s_records_are_read(tmp_path):
    root = tmp_path / "repo"
    (root / SESSIONS).mkdir(parents=True)
    (root / SESSIONS / "SESSION_2026-12-07.md").write_text(CLOSED.format(line="- **Test failures:** none.\n"),
                                                          encoding="utf-8")
    run_git(root, "init", "-q", "-b", "main")
    run_git(root, "add", "-A")
    run_git(root, "commit", "-q", "-m", "start")
    run_git(root, "switch", "-q", "-c", "wip/task")
    run_git(tmp_path, "clone", "-q", "-b", "wip/task", str(root), str(tmp_path / "clone"))
    run_git(root, "switch", "-q", "main")
    (root / SESSIONS / "SESSION_2026-12-08.md").write_text(CLOSED.format(line=""), encoding="utf-8")
    (root / SESSIONS / "SESSION_2026-12-09.md").write_text("# Session\n\nOpen.\n", encoding="utf-8")
    run_git(root, "add", "-A")
    run_git(root, "commit", "-q", "-m", "two records, on main only")
    run_git(root, "switch", "-q", "wip/task")
    records, where = records_read(root)
    assert where == "main" and missing_lists(records) == ["SESSION_2026-12-08.md"], "held only on main"
    run_git(root, "switch", "-q", "--detach")
    assert records_read(root)[1] == "main", "no branch is off the default branch too"
    clone = tmp_path / "clone"
    run_git(clone, "fetch", "-q", "origin", "main:refs/remotes/origin/main")
    records, where = records_read(clone)
    assert where == "origin/main" and missing_lists(records) == ["SESSION_2026-12-08.md"]
    run_git(clone, "update-ref", "-d", "refs/remotes/origin/main")
    assert records_read(clone)[1] == "the folder (no main or origin/main)"
    run_git(root, "switch", "-q", "main")
    (root / SESSIONS / "SESSION_2026-12-09.md").write_text("# Session\n\nOpen, written now.\n", encoding="utf-8")
    records, where = records_read(root)
    assert where == "the folder" and "written now" in records["SESSION_2026-12-09.md"], "on main: the folder"


# --- the note at the end of a failed run of the whole suite (tests/conftest.py) -------------------------

def suite(tmp_path, body):
    """A copy of the base's suite settings (pytest.ini, tests/conftest.py, tools/suite_record.py), with one test."""
    folder = tmp_path / "base"
    (folder / "tests").mkdir(parents=True)
    (folder / "tools").mkdir()
    for rel in ("pytest.ini", "tests/conftest.py", "tools/suite_record.py"):
        (folder / rel).write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    (folder / "tests" / "test_one.py").write_text(body, encoding="utf-8")
    return folder


def pytest_run(folder, *args):
    import sys
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=folder,
                       capture_output=True, text=True, timeout=300)
    return r.stdout + r.stderr


def test_a_failed_run_of_the_whole_suite_asks_for_each_cause_and_its_proposal(tmp_path):
    """The owner's ruling "Note at the run's end" (the job record, AFK-10). An error (test_d's missing fixture)
    counts as a failure."""
    folder = suite(tmp_path, "def test_a():\n    assert False\n\n\ndef test_b():\n    assert 1 / 0\n\n\n"
                             "def test_c():\n    pass\n\n\ndef test_d(no_such_fixture):\n    pass\n")
    out = pytest_run(folder, "tests")
    assert ("3 failed. For the coordinator: list each failure, with its cause, where the skill close keeps the "
            "session's test failures, and where a cause is a gap in the pipeline, propose a hook, a skill step or a "
            "rule to the owner now, on a card. An agent gives each cause in its report.") in out, out
    assert "3 failed. For the coordinator" in pytest_run(folder), "no path: the suite's testpaths, the whole suite"
    assert "For the coordinator" not in pytest_run(folder, "tests", "-k", "test_a"), "a part of the suite"
    assert "For the coordinator" not in pytest_run(folder, "tests/test_one.py"), "a file of the suite"
    passing = suite(tmp_path / "passing", "def test_c():\n    pass\n")
    assert "For the coordinator" not in pytest_run(passing, "tests")
