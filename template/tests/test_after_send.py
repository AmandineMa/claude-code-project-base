"""Tests of .claude/hooks/after_send.py: a file sent to the owner is recorded with its digest and
version; a document not checked since its last change, and an archive's contents, are said to
the coordinator; a file that holds a plan's printout gets the note to end a turn with it; a
sending whose input shows no path gets its own note, and so does a path where no file is; both are
logged as skips. A damaged record is set aside, never written over, and the fault is said and
logged. The tool's input is not documented: these tests give it as {"files": [path]}, as the
stop hook's tests do, and the other fields as Claude Code's hooks page gives "PostToolUse input"."""
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false"]


def git(cwd, *args):
    subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True)


def project(tmp_path):
    p = tmp_path / "proj"
    (p / ".claude" / "hooks").mkdir(parents=True)
    shutil.copy(ROOT / ".claude/hooks/after_send.py", p / ".claude/hooks/after_send.py")
    (p / "tools").mkdir()
    for name in ("project_paths.py", "doc_index.py", "closeout.py", "job_record.py", "hook_log.py"):
        shutil.copy(ROOT / "tools" / name, p / "tools" / name)
    work = p / work_folder(p)
    (work / "t" / "reports").mkdir(parents=True)
    (work / "t" / "summary.md").write_text("# Summary (version 1)\n\nText.\n", encoding="utf-8")
    git(p, "init", "-q", "-b", "main")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "start")
    (work / "t" / "reports" / "VERIFY_summary.md").write_text("# Check\n\nRead summary.md: passes.\n",
                                                               encoding="utf-8")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "checked")
    return p


def work_folder(p):
    return subprocess.run([sys.executable, "-c", "import project_paths; print(project_paths.work())"],
                          cwd=p / "tools", capture_output=True, text=True).stdout.strip()


def sending(proj, tool_input, **fields):
    """(exit code, the note, error output) of one run of the hook."""
    data = {"session_id": "s1", "cwd": str(proj), "hook_event_name": "PostToolUse", "tool_name": "SendUserFile",
            "tool_input": tool_input, **fields}
    r = subprocess.run([sys.executable, str(proj / ".claude/hooks/after_send.py")],
                       input=data if isinstance(data, str) else json.dumps(data), capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout else "", r.stderr


def sent(proj, tool_input):
    code, note, err = sending(proj, tool_input)
    assert code == 0 and err == ""
    return note


def logged(proj):
    log = proj / ".claude/state/hook_log.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    return [(x["hook"], x["result"], x["check"]) for x in rows]


def hook(proj):
    spec = importlib.util.spec_from_file_location("after_send_t", proj / ".claude/hooks/after_send.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_file_sent_is_recorded_and_an_unversioned_change_is_found(tmp_path):
    p = project(tmp_path)
    doc = p / work_folder(p) / "t" / "summary.md"
    rel = doc.relative_to(p).as_posix()
    assert sent(p, {"files": [str(doc)]}) == "", "checked since its last change: nothing to say"
    record = json.loads((p / ".claude/state/sent_files.json").read_text(encoding="utf-8"))
    assert record[rel]["version"] == "1" and len(record[rel]["sha256"]) == 64
    sys.path.insert(0, str(p / "tools"))
    try:
        h = hook(p)
        assert h.changed_unversioned(p) == []
        doc.write_text("# Summary (version 1)\n\nText, changed.\n", encoding="utf-8")
        assert h.changed_unversioned(p) == [(rel, "1")]
        doc.write_text("# Summary (version 2)\n\nText, changed.\n", encoding="utf-8")
        assert h.changed_unversioned(p) == []
    finally:
        sys.path.remove(str(p / "tools"))


def test_a_document_changed_since_its_last_check_is_said(tmp_path):
    p = project(tmp_path)
    doc = p / work_folder(p) / "t" / "summary.md"
    doc.write_text("# Summary (version 2)\n\nNew text.\n", encoding="utf-8")
    note = sent(p, {"file_path": str(doc.relative_to(p))})
    assert "has not been checked since its last change" in note and "tell the owner" in note


def test_an_archive_s_names_are_listed(tmp_path):
    p = project(tmp_path)
    bundle = tmp_path / "bundle.zip"
    with zipfile.ZipFile(bundle, "w") as z:
        z.writestr("summary.md", "x")
        z.writestr("old/notes.md", "y")
    note = sent(p, {"files": [str(bundle)]})
    assert "holds 2 name(s)" in note and "- old/notes.md" in note and "nothing stale" in note


def test_a_plan_s_printout_sent_as_a_file_gets_its_note(tmp_path):
    p = project(tmp_path)
    printout = p / "printout.md"
    printout.write_text("**The plan**\n\nThe plan's fingerprint: a9706f2f. It covers the whole plan.\n",
                        encoding="utf-8")
    note = sent(p, {"files": [str(printout)]})
    assert "holds a plan's printout" in note and ("end your turn with it, pasted as plain text, never in a "
                                                    "code block") in note
    other = p / "other.md"
    other.write_text("# Other\n\nNo printout.\n", encoding="utf-8")
    assert "printout" not in sent(p, {"files": [str(other)]})


def test_a_sending_with_no_path_gets_its_note_and_is_a_logged_skip(tmp_path):
    p = project(tmp_path)
    code, note, err = sending(p, {"message": "here it is"})
    assert code == 0 and "cannot see which file was sent" in note and "after_send: skipped its check" in err
    assert logged(p) == [("after_send", "skipped", "the tool's input shows no path, so no file sent is recorded or "
                                                    "checked")]


def test_a_path_where_no_file_is_gets_its_note_and_is_a_logged_skip(tmp_path):
    p = project(tmp_path)
    code, note, err = sending(p, {"files": [str(p / "gone.md")]})
    assert code == 0 and f"found no file at {p / 'gone.md'}, so it did not record it" in note
    assert logged(p) == [("after_send", "skipped", f"no file at {p / 'gone.md'}, so it is not recorded or checked")]


def test_a_damaged_record_is_set_aside_not_written_over(tmp_path):
    p = project(tmp_path)
    doc = p / work_folder(p) / "t" / "summary.md"
    state = p / ".claude/state"
    state.mkdir(parents=True)
    (state / "sent_files.json").write_text('{"earlier.md": {"sha256": "ab', encoding="utf-8")
    sys.path.insert(0, str(p / "tools"))
    try:
        h = hook(p)
        with pytest.raises(h.Damaged):   # the stop hook's tenth check reads it, and says its fault
            h.changed_unversioned(p)
    finally:
        sys.path.remove(str(p / "tools"))
    code, note, err = sending(p, {"files": [str(doc)]})
    assert code == 2, "its own error after a tool: Claude reads it"
    assert (state / "sent_files.json.damaged").read_text(encoding="utf-8") == '{"earlier.md": {"sha256": "ab'
    assert list(json.loads((state / "sent_files.json").read_text(encoding="utf-8"))) == [doc.relative_to(p).as_posix()]
    assert "set aside as sent_files.json.damaged, and a new record started" in err
    assert f"job_record: the record of files sent {state / 'sent_files.json'} could not be read" in err
    assert "the queued notes" not in err, "named as what it is"
    assert [(h, r) for h, r, _ in logged(p)] == [("after_send", "fault")]
    assert logged(p)[0][2].startswith("Damaged: set aside as sent_files.json.damaged, and a new record started: the "
                                      "record of files sent, .claude/state/sent_files.json, could not be read (")


def test_input_not_as_documented_is_a_logged_fault(tmp_path):
    p = project(tmp_path)
    code, note, err = sending(p, "a text")
    assert (code, note) == (2, "") and "(ValueError: input not as documented: tool_input is str, not an object)" in err
    assert logged(p) == [("after_send", "fault", "ValueError: input not as documented: tool_input is str, not an object")]
    r = subprocess.run([sys.executable, str(p / ".claude/hooks/after_send.py")], input="[1]", capture_output=True,
                       text=True)
    assert r.returncode == 2 and "a JSON object was expected, not list" in r.stderr
