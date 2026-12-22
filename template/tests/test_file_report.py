"""Tests of tools/file_report.py, which files an agent's report word for word from its transcript.

Each test builds a fake session in Claude Code's layout, as tests/test_relaunch.py does:
the session's transcript <id>.jsonl and, beside it, <id>/subagents/agent-<id>.jsonl with
its metadata file agent-<id>.meta.json. Claude Code writes one row per block of a
message, the rows of one message sharing its "id"; the fakes do the same. The fake project
holds the gate and a small settings file, for the checks the script runs at filing.
"""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
BRIEF = "work/demo/briefs/BRIEF_build_parser.md"
OUT = "work/demo/reports/BUILD_parser.md"
# A report with what a careless copy loses: accents, a tab, trailing spaces, a CR LF,
# a quote and no final newline.
# A build report ends with its section on the documentation (the skill build, section 3), here empty.
REPORT = ("Agent type opus-high; model family Opus; commit 1a2b3c4.\n\n## Résumé\n\tdone  \r\nIt said \"ok\".\n- item\n\n"
          "## 7. Documentation to update\n\nNone.")
OPENING = "opus-high, Opus. Read at 1a2b3c4.\n\n"
NO_DOCS = "\n\n## Documentation to update\n\nNone.\n"   # a build report's section, empty
TOOLS = ("relaunch.py", "transcript.py", "file_report.py", "project_paths.py", "closeout.py", "doc_index.py",
         "list_owner_remarks.py", "check_agent_types.py", "backlog_core.py", "start.py")
# The gate's file checks, with the smallest settings that read this fake project.
GATE = {"enabled_checks": ["SF", "VN", "TN", "OW", "JS"], "SF": {"files": ["work/*/reports/*.md"],
        "kept": ["work/*/reports/*.md"]}, "VN": {"excluded_folders": [".git"], "exempt": []},
        "TN": {"folder": "work", "exempt": []}, "OW": {"folders": "work/*"}, "JS": {"folders": "work/*", "bytes_max": 9999}}


def launch(text):
    return {"type": "user", "timestamp": "2026-01-01T10:00:00.000Z", "message": {"role": "user", "content": text}}


def call(call_id, name, given, mid):
    return {"type": "assistant", "message": {"id": mid, "stop_reason": "tool_use", "content": [
        {"type": "tool_use", "id": call_id, "name": name, "input": given}]}}


def result(call_id, is_error=False):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": call_id, "content": "ok", "is_error": is_error}]}}


def handback(call_id, report, mid):
    return [{"type": "assistant", "message": {"id": mid, "stop_reason": "tool_use", "content": [
        {"type": "thinking", "thinking": "hand it back"}]}},
            call(call_id, "SubagentHandback", {"message": report}, mid), result(call_id)]


def final_text(text, mid):
    return [{"type": "assistant", "message": {"id": mid, "stop_reason": "end_turn", "content": [
        {"type": "thinking", "thinking": "done"}]}},
            {"type": "assistant", "message": {"id": mid, "stop_reason": "end_turn", "content": [
                {"type": "text", "text": text}]}}]


class Session:
    def __init__(self, tmp_path):
        self.proj = tmp_path / "proj"
        (self.proj / "tools").mkdir(parents=True)
        for name in TOOLS:
            shutil.copy(ROOT / "tools" / name, self.proj / "tools" / name)
        (self.proj / "tools" / "closeout.json").write_text(json.dumps(GATE), encoding="utf-8")
        folder = tmp_path / "projects" / "-proj"
        folder.mkdir(parents=True)
        self.transcript = folder / "sess.jsonl"
        self.transcript.write_text(json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n", encoding="utf-8")
        self.subagents = folder / "sess" / "subagents"
        self.subagents.mkdir(parents=True)

    def agent(self, name, rows, brief=BRIEF, kind="opus-high"):
        lines = [launch(f"Carry out the brief {brief}.\nScratch folder: /tmp/notes/{name}/")] + rows
        (self.subagents / f"agent-{name}.jsonl").write_text(
            "\n".join(json.dumps(r) for r in lines) + "\n", encoding="utf-8")
        meta = {"agentType": kind} if kind else {}
        (self.subagents / f"agent-{name}.meta.json").write_text(json.dumps(meta), encoding="utf-8")

    def file(self, *args):
        r = subprocess.run([sys.executable, str(self.proj / "tools/file_report.py"),
                            "--transcript", str(self.transcript), *args], capture_output=True, text=True, cwd=self.proj)
        return r.returncode, r.stdout + r.stderr

    def filed(self, rel=OUT):
        return (self.proj / rel).read_bytes()


def split(data):
    """The filing line, and the bytes after it and its empty line."""
    line, rest = data.split(b"\n", 1)
    assert rest.startswith(b"\n")
    return line.decode("utf-8"), rest[1:]


def test_the_handback_is_filed_byte_for_byte(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", [call("c1", "Bash", {"command": "ls"}, "m1"), result("c1")] + handback("h1", REPORT, "m2"))
    code, out = s.file("--agent", "a1", OUT)
    assert code == 0, out
    line, body = split(s.filed())
    assert body == REPORT.encode("utf-8")
    assert line.startswith("Filed by tools/file_report.py on ")
    assert "agent type opus-high, agent agent-a1, brief work/demo/briefs/BRIEF_build_parser.md, report 1 of 1." in line
    assert f"filed {OUT}" in out and "sha256 " in out and "read back byte for byte" in out
    assert "Résumé" not in out and "item" not in out, "the report is never printed"


def test_the_final_text_of_an_agent_without_the_handback_tool(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", [call("c1", "Bash", {"command": "ls"}, "m1"), result("c1")] + final_text(REPORT, "m2"))
    code, out = s.file("--brief", BRIEF, OUT)
    assert code == 0, out
    assert split(s.filed())[1] == REPORT.encode("utf-8")


def test_nth_picks_an_earlier_report_of_a_resumed_agent(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", handback("h1", OPENING + "First report." + NO_DOCS, "m1")
            + [{"type": "user", "message": {"content": "Correct finding 2."}}, call("c2", "Edit", {}, "m2"),
               result("c2")] + handback("h2", OPENING + "Second report." + NO_DOCS, "m3"))
    assert s.file("--agent", "agent-a1", OUT)[0] == 0
    line, body = split(s.filed())
    assert body == (OPENING + "Second report." + NO_DOCS).encode() and "report 2 of 2." in line
    assert s.file("--agent", "a1", "--nth", "1", OUT)[0] == 0
    line, body = split(s.filed())
    assert body == (OPENING + "First report." + NO_DOCS).encode() and "report 1 of 2." in line
    code, out = s.file("--agent", "a1", "--nth", "3", OUT)
    assert code == 2 and "returned 2 report(s)" in out


def test_a_failed_handback_is_not_a_report(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", [call("h1", "SubagentHandback", {"message": REPORT}, "m1"), result("h1", is_error=True)])
    code, out = s.file("--agent", "a1", OUT)
    assert code == 2 and "returned no report" in out
    assert not (s.proj / OUT).exists()


def test_it_refuses_to_overwrite_a_file_it_did_not_write(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", handback("h1", REPORT, "m1"))
    target = s.proj / OUT
    target.parent.mkdir(parents=True)
    target.write_text("# A report the coordinator typed\n", encoding="utf-8")
    code, out = s.file("--agent", "a1", OUT)
    assert code == 1 and "did not write it" in out
    assert target.read_text(encoding="utf-8") == "# A report the coordinator typed\n"
    target.unlink()
    assert s.file("--agent", "a1", OUT)[0] == 0
    assert s.file("--agent", "a1", OUT)[0] == 0, "a file it wrote may be filed again"


def test_usage_errors_exit_2(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", handback("h1", REPORT, "m1"))
    assert s.file(OUT)[0] == 2                                                  # neither --agent nor --brief
    assert s.file("--agent", "a1", "--brief", BRIEF, OUT)[0] == 2              # both
    for bad in ("work/demo/BUILD_parser.md", "work/demo/reports/build_parser.md", "work/demo/reports/BUILD_x.txt",
                str(tmp_path / "elsewhere" / OUT)):
        code, out = s.file("--agent", "a1", bad)
        assert code == 2 and "OUT" in out, bad
    code, out = s.file("--agent", "zz", OUT)
    assert code == 2 and "no agent agent-zz" in out
    code, out = s.file("--brief", "work/demo/briefs/BRIEF_other.md", OUT)
    assert code == 2 and "no agent of this session names the brief" in out
    s.agent("a2", handback("h2", "Again.", "m2"))
    code, out = s.file("--brief", BRIEF, OUT)
    assert code == 2 and "name one with --agent" in out
    r = subprocess.run([sys.executable, str(s.proj / "tools/file_report.py"), "--transcript",
                        str(tmp_path / "missing.jsonl"), "--agent", "a1", OUT], capture_output=True, text=True)
    assert r.returncode == 2 and "not a file" in r.stderr


# --- the checks at filing: exit 3 when the report is filed with findings --------------------------------

MODEL_ID = "claude-" + "opus-9-9"   # built here, so that no text of the project holds one


@pytest.mark.parametrize("opening, kind, flagged", [
    ("opus-high, Opus. Commit read: 1a2b3c4.", "opus-high", []),
    ("verifier, Sonnet, at 1a2b3c4d5e6f.", None, []),                       # no recorded type: a type of the project
    ("opus-xhigh, Opus. Commit read: 1a2b3c4.", "opus-high", ["no agent type"]),
    ("opus-high. Commit read: 1a2b3c4.", "opus-high", ["no model family"]),
    ("opus-high, Opus. Files: `a.py` (sha256 1a2b3c4d).", "opus-high", ["no commit"]),
    (f"opus-high, Opus ({MODEL_ID}). Commit read: 1a2b3c4.", "opus-high", ["a model identifier"]),
])
def test_the_opening_names_type_family_and_commit_and_no_identifier(tmp_path, opening, kind, flagged):
    s = Session(tmp_path)
    s.agent("a1", handback("h1", opening + "\n\n## Findings\n\nNone. Opus 1a2b3c4 opus-high.\n" + NO_DOCS, "m1"),
            kind=kind)
    code, out = s.file("--agent", "a1", OUT)
    assert code == (3 if flagged else 0), out
    assert [x for x in out.splitlines() if x.startswith("OP ")] == \
        [x for x in out.splitlines() if x.startswith(f"OP {OUT}:3 ") and any(f in x for f in flagged)]
    assert len([x for x in out.splitlines() if x.startswith("OP ")]) == len(flagged)
    assert (s.proj / OUT).is_file(), "a report with findings is filed all the same"


def edits(proj):
    """A Write of the settings, a failed Write of CLAUDE.md, an Edit of a tool; then a report; then one
    more Write of a hook in the agent's second round."""
    return ([call("w1", "Write", {"file_path": str(proj / ".claude/settings.json")}, "m1"), result("w1"),
             call("w2", "Write", {"file_path": str(proj / "CLAUDE.md")}, "m2"), result("w2", is_error=True),
             call("e1", "Edit", {"file_path": str(proj / "tools/x.py")}, "m3"), result("e1")]
            + handback("h1", REPORT, "m4") + [{"type": "user", "message": {"content": "Go on."}},
                                              call("w3", "Write", {"file_path": str(proj / ".claude/hooks/h.py")}, "m5"),
                                              result("w3")] + handback("h2", REPORT, "m6"))


def plan(s, writes):
    (s.proj / "work/demo").mkdir(parents=True, exist_ok=True)
    (s.proj / "work/demo/PLAN_demo.json").write_text(json.dumps({"agents": [{"brief": BRIEF, "writes": writes}]}),
                                                     encoding="utf-8")


def test_an_edit_of_the_pipeline_is_read_against_the_plan_entry(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", edits(s.proj))
    code, out = s.file("--agent", "a1", "--nth", "1", OUT)
    assert code == 0 and "# ED: no saved plan names the brief" in out, out
    plan(s, [".claude/skills", "tools/x.py"])
    code, out = s.file("--agent", "a1", "--nth", "1", OUT)
    assert code == 3 and [x.split(" ", 2)[:2] for x in out.splitlines() if x.startswith("ED ")] == \
        [["ED", ".claude/settings.json:0"]], out
    code, out = s.file("--agent", "a1", OUT)        # the second round's hook counts once that round is filed
    assert [x.split(" ", 2)[1] for x in out.splitlines() if x.startswith("ED ")] == \
        [".claude/settings.json:0", ".claude/hooks/h.py:0"], out
    plan(s, [".claude/"])
    assert s.file("--agent", "a1", OUT)[0] == 0


def test_the_gates_file_checks_run_at_filing(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", handback("h1", REPORT, "m1"))
    (s.proj / "docs").mkdir()
    (s.proj / "docs/plan_v2.md").write_text("x\n", encoding="utf-8")
    code, out = s.file("--agent", "a1", OUT)
    assert code == 3 and "VN docs/plan_v2.md:0 " in out and out.rstrip().endswith("FILING: 1 FINDINGS"), out
    (s.proj / "tools/closeout.json").unlink()
    code, out = s.file("--agent", "a1", OUT)
    assert code == 3 and "X tools/closeout.py:0 the gate's file checks could not run" in out, out


def test_written_reads_the_report_the_agent_wrote_and_writes_nothing(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", handback("h1", "Written to the file the brief names.", "m1"))
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert code == 2 and "is not a file" in out
    target = s.proj / OUT
    target.parent.mkdir(parents=True)
    target.write_bytes(REPORT.encode("utf-8"))
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert (code, out.splitlines()[-1]) == (0, "FILING: CLEAN"), out
    assert target.read_bytes() == REPORT.encode("utf-8")
    target.write_text("# Report\n\nNo opening.\n", encoding="utf-8")
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert code == 3 and f"OP {OUT}:1 the opening names no model family" in out, out


def test_a_stopped_agent_has_no_report(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", [call("c1", "Bash", {"command": "ls"}, "m1"), result("c1"), call("c2", "Edit", {}, "m2")])
    code, out = s.file("--agent", "a1", OUT)
    assert code == 2 and "returned no report" in out


@pytest.mark.parametrize("kind", ["web-fetch", "claude-code-guide"])
def test_a_read_only_agent_s_answer_is_not_filed(tmp_path, kind):
    s = Session(tmp_path)
    s.agent("a1", final_text("The page says: hooks run in order.", "m1"), kind=kind)
    code, out = s.file("--agent", "a1", OUT)
    assert code == 2 and f"is Claude Code's read-only agent {kind}: its answer is not filed" in out
    assert not (s.proj / OUT).exists()


def test_written_names_a_report_left_under_its_work_in_progress_name(tmp_path):
    s = Session(tmp_path)
    s.agent("a1", final_text("Done.", "m1"))
    (s.proj / (OUT + ".part")).parent.mkdir(parents=True, exist_ok=True)
    (s.proj / (OUT + ".part")).write_text(OPENING + "Report.\n", encoding="utf-8")
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert code == 2 and f"still under its work-in-progress name, {OUT}.part" in out


# --- the to-do items for the documentation (DO) ---------------------------------------------------------

DOCS = ("# Build report\n\nopus-high, Opus. Read at 1a2b3c4.\n\n## 1. For the owner\n\nDone.\n\n"
        "## 7. Documentation to update\n\n"
        "- Wrong: `docs/guide.md:3` says \"The tool does not search the files\"; it now does. Replace with: \"The tool "
        "searches the files.\"\n  A second line of the same entry.\n"
        "- New: the export's option --settings; it belongs in `docs/guide.md`.\n\n## 8. What I could not do\n\n"
        "- Nothing.\n")
TODO = ("# To-do\n\nNext, first: the parser.\n\n| ID | Item | Owner | Status | Branch | Next step | Done when |\n"
        "|----|------|-------|--------|--------|-----------|-----------|\n| T1 | The parser | C | open | - | build | tests "
        "pass |\n")


def documented(tmp_path, tracking):
    s = Session(tmp_path)
    s.agent("a1", handback("h1", "Written to the file the brief names.", "m1"))
    (s.proj / ".copier-answers.yml").write_text(f"tracking: {tracking}\n", encoding="utf-8")
    (s.proj / "docs").mkdir()
    (s.proj / "docs/guide.md").write_text("# Guide\n\nThe tool does not search the files.\n", encoding="utf-8")
    if tracking == "full":
        (s.proj / "records").mkdir()
        (s.proj / "records/BACKLOG.json").write_text(json.dumps({"statuses": ["open", "in progress", "waiting"],
                                                                 "owners": ["owner", "coordinator"], "rows": []}),
                                                     encoding="utf-8")
        (s.proj / "records/STATE_HISTORY.md").write_text("# State history\n", encoding="utf-8")
    else:
        (s.proj / "TODO.md").write_text(TODO, encoding="utf-8")
    (s.proj / OUT).parent.mkdir(parents=True)
    (s.proj / OUT).write_text(DOCS, encoding="utf-8")
    return s


def test_a_build_reports_documentation_section_adds_each_item_once_full(tmp_path):
    """A report filed twice: each entry is a row of the to-do table once, for the coordinator and the next round."""
    s = documented(tmp_path, "full")
    outs = []
    for _ in range(2):
        code, out = s.file("--agent", "a1", "--written", OUT)
        assert code == 0 and out.rstrip().endswith("FILING: CLEAN"), out
        outs.append(out)
    assert "# DOC: added T-001: Documentation: Wrong:" in outs[0] and "# DOC: added T-002: Documentation: New:" \
        in outs[0], outs[0]
    assert outs[1].count("# DOC: already there: Documentation:") == 2, outs[1]
    rows = json.loads((s.proj / "records/BACKLOG.json").read_text(encoding="utf-8"))["rows"]
    assert [r["id"] for r in rows] == ["T-001", "T-002"], rows
    assert rows[0]["title"].startswith("Documentation: Wrong: `docs/guide.md:3` says") and "second line" not in \
        rows[0]["title"]
    assert (rows[0]["source"], rows[0]["at"]) == ("docs/guide.md", f"line 3; from {OUT}, entry 1 of its section "
                                                                    "'Documentation to update'")
    assert {r["owner"] for r in rows} == {"coordinator"} and {r["for"] for r in rows} == {"later: the next "
                                                                                         "documentation round"}


def test_a_build_reports_documentation_section_adds_each_item_once_light(tmp_path):
    s = documented(tmp_path, "light")
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert code == 0 and "# DOC: added T2: Documentation: Wrong:" in out and "# DOC: added T3: Documentation: New:" \
        in out, out
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert code == 0 and out.count("# DOC: already there:") == 2, out
    lines = (s.proj / "TODO.md").read_text(encoding="utf-8").splitlines()
    assert [x.split("|")[1].strip() for x in lines if x.startswith("| T")] == ["T1", "T2", "T3"]
    assert lines[-1].startswith("| T3 | Documentation: New: the export's option --settings; it belongs in "
                                "`docs/guide.md`. | C | open | - | the next documentation round: docs/guide.md |")


def test_a_build_report_without_the_section_is_a_finding(tmp_path):
    s = documented(tmp_path, "light")
    (s.proj / OUT).write_text(DOCS.split("## 7.")[0], encoding="utf-8")
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert code == 3 and f"DO {OUT}:0 the build report has no section headed \"Documentation to update\"" in out, out
    other = "work/demo/reports/VERIFY_parser.md"
    (s.proj / other).write_text(DOCS.split("## 7.")[0], encoding="utf-8")
    assert s.file("--agent", "a1", "--written", other)[0] == 0, "another kind of report has no such section"


def test_off_the_default_branch_the_items_go_to_its_worktree(tmp_path):
    """The to-do table lives on the default branch alone (the skill close, section 4, item 3)."""
    s = documented(tmp_path, "full")
    git = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test", "-C", str(s.proj)]
    subprocess.run(git + ["init", "-q", "-b", "main"], check=True)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "start"], check=True)
    subprocess.run(git + ["checkout", "-q", "-b", "wip/demo"], check=True)
    code, out = s.file("--agent", "a1", "--written", OUT)
    assert code == 3 and "not added to the to-do items: Documentation: Wrong:" in out and "worktree add" in out, out
    main = tmp_path / "main"
    subprocess.run(git + ["worktree", "add", "-q", str(main), "main"], check=True)
    code, out = s.file("--agent", "a1", "--written", OUT)   # the gate's checks need hooks this fake has not: not read
    assert "# DOC: added T-001: Documentation: Wrong:" in out and f" in {main}" in out and "\nDO " not in out, out
    assert json.loads((s.proj / "records/BACKLOG.json").read_text(encoding="utf-8"))["rows"] == []
    assert len(json.loads((main / "records/BACKLOG.json").read_text(encoding="utf-8"))["rows"]) == 2
