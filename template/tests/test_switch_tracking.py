"""Tests of tools/switch_tracking.py on projects of the test's own, in a temporary folder.
The update's part (the answer changes, the old mode's files go) is played by switch()."""
import contextlib
import io
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import backlog_core  # noqa: E402
import switch_tracking as st  # noqa: E402

TODO = """# To-do

Next, first: finish the parser, then ask the owner about the release.

The open work, in one place.

| ID | Item | Owner | Status | Branch | Next step | Done when |
|----|------|-------|--------|--------|-----------|-----------|
| T1 | Write the parser | C | in progress | wip/parser | the error cases | its tests pass |
| T2 | Choose the release date | O | open | - | - | - |
| T4 | Publish the notes \\| the page | C | waiting on T1, T2 | - | draft | published |
| T7 | Sign the licence | O + C | waiting on the owner | - | - | - |
"""

STATE = """# State of record - demo

Record state: 2026-05-01 - Parser half done. Next, first: finish the parser. No fresh session needed.

## In progress

- The parser, on wip/parser.

## Next

1. Ask the owner about the release.
2. Write the parser

## Waiting on the owner

- None.
"""

HISTORY = """# State history

## Older state lines

- 2026-04-01: the project started.

## Closed to-do rows

- 2026-04-20, T-003 (coordinator): set up the build. Source: `records/RULES.md`, section 1. Closed by: work/build/reports/VERIFY_build.md
"""


def run(root, to):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = st.main(["--to", to, "--root", str(root), "--date", "2026-06-01"])
    return code, buf.getvalue()


def run_with_errors(root, to):
    """(exit code, standard output, standard error) of one switch."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = st.main(["--to", to, "--root", str(root), "--date", "2026-06-01"])
    return code, out.getvalue(), err.getvalue()


def answers(root, mode):
    (root / ".copier-answers.yml").write_text(f"_commit: v1\nproject_name: demo\ntracking: {mode}\n", encoding="utf-8")


def switch(root, to):
    """What `copier update -d tracking=<to>` does after the script: the answer, and the old files gone."""
    answers(root, to)
    old = [st.TODO] if to == "full" else [st.STATE, st.TABLE, st.HISTORY]
    for f in old:
        (root / f).unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def no_outer_repository(tmp_path, monkeypatch):
    """git looks for a repository no higher than the test's own folder, so a project there lies in no
    git repository unless the test makes one."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


@pytest.fixture
def light(tmp_path):
    root = tmp_path / "light"
    (root / "records").mkdir(parents=True)
    (root / "records" / "RULES.md").write_text("rules\n", encoding="utf-8")
    (root / "TODO.md").write_text(TODO, encoding="utf-8")
    answers(root, "light")
    return root


@pytest.fixture
def full(tmp_path):
    root = tmp_path / "full"
    rec = root / "records"
    (rec / "sessions").mkdir(parents=True)
    (rec / "RULES.md").write_text("rules\n", encoding="utf-8")
    (rec / "sessions" / "SESSION_2026-05-01.md").write_text("a session\n", encoding="utf-8")
    (rec / "STATE.md").write_text(STATE, encoding="utf-8")
    (rec / "STATE_HISTORY.md").write_text(HISTORY, encoding="utf-8")
    table = {"_about": "t", "statuses": ["open", "in progress", "waiting"], "owners": ["owner", "coordinator"], "rows": [
        {"id": "T-001", "title": "Write the parser", "owner": "coordinator", "status": "in progress",
         "waits_on": [], "source": "records/RULES.md", "at": "section 1"},
        {"id": "T-002", "title": "Choose the release date", "owner": "owner", "status": "open",
         "waits_on": [], "source": "records/RULES.md", "at": "section 2"},
        {"id": "T-005", "title": "Publish the notes", "owner": "coordinator", "status": "waiting",
         "waits_on": ["T-001", "T-002"], "source": "records/RULES.md", "at": "section 3"}]}
    backlog_core.save(rec / "BACKLOG.json", table)
    answers(root, "full")
    return root


def todo_table(root):
    return {r["id"]: r for r in st.todo_rows((root / "TODO.md").read_text(encoding="utf-8"))}


def test_light_to_full_carries_every_row(light):
    code, out = run(light, "full")
    assert code == 0, out
    table = backlog_core.load(light / "records/BACKLOG.json")
    assert backlog_core.faults(table, light, versions=False) == []
    missing = backlog_core.faults(table, light)
    assert [i for i, _ in missing] == ["T-001", "T-002", "T-004", "T-007"], "TODO.md names no version"
    assert all(m.startswith("field for missing") for _, m in missing) and "needs what it is for" in out
    rows = {r["id"]: r for r in table["rows"]}
    assert list(rows) == ["T-001", "T-002", "T-004", "T-007"]
    assert rows["T-001"]["status"] == "in progress" and rows["T-001"]["owner"] == "coordinator"
    assert rows["T-001"]["title"] == "Write the parser [next: the error cases; done when: its tests pass; branch: wip/parser]"
    assert rows["T-002"]["owner"] == "owner" and rows["T-002"]["status"] == "open"
    assert rows["T-004"]["status"] == "waiting" and rows["T-004"]["waits_on"] == ["T-001", "T-002"]
    assert rows["T-004"]["title"].startswith("Publish the notes | the page")
    assert rows["T-007"]["owner"] == "owner" and rows["T-007"]["status"] == "open"
    assert all(r["source"] == "records/TRACKING_ARCHIVE.md" for r in rows.values())
    state = (light / "records/STATE.md").read_text(encoding="utf-8")
    assert st.first_line(state) == ("Record state: 2026-06-01 - Next, first: finish the parser, "
                                    "then ask the owner about the release.")
    assert TODO.rstrip("\n") in (light / "records/TRACKING_ARCHIVE.md").read_text(encoding="utf-8")
    assert backlog_core.CLOSED_HEAD in (light / "records/STATE_HISTORY.md").read_text(encoding="utf-8")
    assert "T1->T-001" in out and "TRACKING_ARCHIVE.md" in out and "T7: owner 'O + C'" in out
    assert (light / "TODO.md").is_file(), "the update removes TODO.md, not the script"


def test_full_to_light_carries_every_row(full):
    table = backlog_core.load(full / "records/BACKLOG.json")
    assert backlog_core.faults(table, full), "its rows say not what they are for, which TODO.md has no column for"
    code, out = run(full, "light")
    assert code == 0, out
    rows = todo_table(full)
    assert list(rows) == ["T1", "T2", "T5", "T6"]
    assert rows["T1"]["status"] == "in progress" and rows["T1"]["owner"] == "C"
    assert rows["T2"]["owner"] == "O"
    assert rows["T5"]["status"] == "waiting on T1, T2"
    assert rows["T6"]["item"] == "Ask the owner about the release." and rows["T6"]["status"] == "open"
    todo = (full / "TODO.md").read_text(encoding="utf-8")
    assert st.first_line(todo) == "Next, first: finish the parser. No fresh session needed."
    kept = (full / "records/TRACKING_ARCHIVE.md").read_text(encoding="utf-8")
    for text in (STATE, HISTORY):
        assert text.rstrip("\n") in kept
    assert '"T-005"' in kept
    assert (full / "records/sessions/SESSION_2026-05-01.md").read_text(encoding="utf-8") == "a session\n"
    assert "3 rows of records/BACKLOG.json -> TODO.md" in out and "rows T6" in out


def test_round_trip_keeps_every_open_row(light):
    before = todo_table(light)
    assert run(light, "full")[0] == 0
    switch(light, "full")
    code, out = run(light, "light")
    assert code == 0, out
    after = todo_table(light)
    assert set(after) == set(before)
    for rid, row in before.items():
        for col in ("item", "branch", "next step", "done when"):
            assert after[rid][col] == row[col], (rid, col)
    assert after["T1"]["status"] == "in progress"
    assert after["T4"]["status"] == "waiting on T1, T2"
    assert after["T2"]["owner"] == "O" and after["T1"]["owner"] == "C"
    assert st.first_line((light / "TODO.md").read_text(encoding="utf-8")) == st.first_line(TODO)
    archive = (light / "records/TRACKING_ARCHIVE.md").read_text(encoding="utf-8")
    assert archive.count("## 2026-06-01: ") == 2


@pytest.mark.parametrize("case", ["same mode", "target exists", "old file missing", "faulty table",
                                  "no to-do file"])
def test_refusals_write_nothing(light, full, case):
    root, to = {"same mode": (light, "light"), "no to-do file": (light, "full")}.get(case, (full, "light"))
    if case == "no to-do file":
        (root / "TODO.md").unlink()
    if case == "target exists":
        (root / "TODO.md").write_text("mine\n", encoding="utf-8")
    if case == "old file missing":
        (root / "records/BACKLOG.json").unlink()
    if case == "faulty table":
        t = json.loads((root / "records/BACKLOG.json").read_text(encoding="utf-8"))
        t["rows"][0]["owner"] = "nobody"
        backlog_core.save(root / "records/BACKLOG.json", t)
    code, out, err = run_with_errors(root, to)
    assert code == 1 and out.startswith("refused:") and err == "", (out, err)
    assert not (root / "records/TRACKING_ARCHIVE.md").exists()


@pytest.mark.parametrize("case", ["no answers file", "table not JSON", "a fault in its code"])
def test_its_own_fault_exits_2_with_the_error_on_standard_error(light, full, monkeypatch, case):
    """A fault of the switch itself is no refusal: exit 2, and the error on standard error only."""
    root, to = (light, "full") if case == "no answers file" else (full, "light")
    if case == "no answers file":
        (root / ".copier-answers.yml").unlink()
    if case == "table not JSON":
        (root / "records/BACKLOG.json").write_text("{not json\n", encoding="utf-8")
    if case == "a fault in its code":
        monkeypatch.setattr(st, "to_light", lambda *args: {}["rows"])
    code, out, err = run_with_errors(root, to)
    assert code == 2 and out == "" and err.startswith("switch_tracking.py: "), (code, out, err)
    assert {"no answers file": "FileNotFoundError", "table not JSON": "JSONDecodeError",
            "a fault in its code": "KeyError"}[case] in err


def test_a_wrong_command_line_exits_2(capsys):
    with pytest.raises(SystemExit) as stop:
        st.main(["--to", "sideways"])
    assert stop.value.code == 2 and "invalid choice: 'sideways'" in capsys.readouterr().err


def test_with_a_private_folder_the_tracking_files_lie_under_it(light, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    assert run(light, "full")[0] == 1                       # data/TODO.md is missing: the root's is not read
    (light / "data").mkdir()
    (light / "TODO.md").rename(light / "data" / "TODO.md")
    code, out = run(light, "full")
    assert code == 0, out
    for rel in ("data/records/STATE.md", "data/records/BACKLOG.json", "data/records/STATE_HISTORY.md",
                "data/records/TRACKING_ARCHIVE.md"):
        assert (light / rel).is_file(), rel
    assert not (light / "records" / "STATE.md").exists()
    assert "`data/records/STATE_HISTORY.md`" in (light / "data/records/STATE.md").read_text(encoding="utf-8")


def test_on_a_work_branch_the_switch_runs_and_sends_the_versions_to_the_default_branch(light):
    """The skill base-update runs the switch on wip/base-update and commits what it writes there, so
    the switch is not refused on a work branch. tools/backlog.py writes the table on the default
    branch only, so the advice on the rows' versions names its worktree, for after the merge."""
    git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false",
           "-C", str(light)]
    main = light.resolve().parent / "light-main"
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "light"],
                 ["switch", "-q", "-c", "wip/base-update"], ["worktree", "add", "-q", str(main), "main"]):
        subprocess.run([*git, *args], check=True, capture_output=True)
    code, out = run(light, "full")
    assert code == 0, out
    assert (light / "records/BACKLOG.json").is_file()
    assert (f"which TODO.md did not say: once this branch is merged into main, in its worktree, {main}, "
            "python3 tools/backlog.py edit T-NNN --for <the version>") in out
