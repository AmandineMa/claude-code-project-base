"""Tests of tools/closeout.py, the close-out gate. Each check gets a failing and a passing
case on a small project in a temporary folder; the gate's code is this project's, its data
the temporary folder's. Then the exit codes, the output's form, that the gate writes
nothing, and that this project, as rendered, passes the gate clean (once it has task
folders, the checks an agent's commit can break). AR reads a session's agent transcripts
under a home folder of the test's own; SU, the markers of suite runs in the worktrees (BR has
its own file, tests/test_brief_records.py). Last, where it reads with the full tracking: SF reads what git tracks; on a wip/ branch the tracking files are the default
branch's; on the default branch the file checks also read each wip/ worktree."""
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "closeout.py"
sys.path.insert(0, str(ROOT / "tools"))

import closeout  # noqa: E402

STATE = "# State\n\nRecord state: 2026-01-01 - Next, first: review the plan. No fresh session needed.\n"
SETTINGS = {
    "SF": {"files": ["records/*.md", "work/*/JOB_*.md"], "exempt": [], "removed": []},
    "FL": {"file": "records/STATE.md", "pattern": r"Record state: \d{4}-\d{2}-\d{2} - \S", "form": "Record state: <date> - ..."},
    "SZ": {"file": "records/STATE.md", "words_max": 20},
    "SC": {"file": "records/STATE.md", "history": "records/STATE_HISTORY.md"},
    "BL": {"file": "records/BACKLOG.json"},
    "RS": {"file": "records/RULES.md", "lines_under": 5},
    "CM": {"file": "CLAUDE.md", "lines_under": 5},
    "SK": {"files": ".claude/skills/*/SKILL.md", "lines_under": 5},
    "JS": {"folders": "work/*", "bytes_max": 100},
    "ST": {"files": [], "exempt": []},
    "VN": {"excluded_folders": [".git", "__pycache__", "node_modules", ".venv"], "exempt": []},
    "IX": {"file": "work/README.md"},
    "SRC": {"file": ".copier-answers.yml"},
    "OW": {"folders": "work/*"},
    "TN": {"folder": "work", "exempt": []},
    "WP": {"folder": "work"},
    "VR": {"files": ["records/RULES.md"], "branch": "main", "answers": ".copier-answers.yml"},
    "AR": {},
    "BR": {"files": ["work/*/briefs/*.md"], "exempt": []},
    "SU": {},
    "CE": {"folder": "records/sessions", "from": "2026-12-06"},
}


def project(tmp_path, files=None, enabled=None, **settings):
    """A small project that passes every check, with the given files added or replaced."""
    base = {
        "CLAUDE.md": "# Start\n\nRead `records/RULES.md`.\n",
        "records/RULES.md": "# Rules\n\n1. One rule.\n",
        "records/STATE.md": STATE,
        ".claude/skills/demo/SKILL.md": "---\nname: demo\n---\nText.\n",
        "work/task/JOB_task.md": "# Job\n\nThe brief: `work/task/JOB_task.md`.\n",
    }
    base.update(files or {})
    for rel, text in base.items():
        if text is None:
            continue
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    cfg = {k: dict(v) for k, v in SETTINGS.items()}
    for code, extra in settings.items():
        cfg[code].update(extra)
    cfg["enabled_checks"] = enabled if enabled is not None else ["SF", "FL", "SZ", "RS", "CM", "SK", "JS", "ST"]
    (tmp_path / "tools").mkdir(exist_ok=True)
    (tmp_path / "tools" / "closeout.json").write_text(json.dumps(cfg), encoding="utf-8")
    return tmp_path


def found(root, only=None):
    return [f[:3] for f in closeout.run(root, only=only)[0]]


def cli(*args):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def test_a_clean_project_passes(tmp_path):
    assert found(project(tmp_path)) == []


# --- SF: named files exist ------------------------------------------------------------------------

def test_sf_reports_a_named_file_that_does_not_exist(tmp_path):
    root = project(tmp_path, {"work/task/JOB_task.md": "# Job\n\nRead `tools/gone.py`.\n"})
    assert found(root, ["SF"]) == [("SF", "work/task/JOB_task.md", 3)]


def test_sf_reads_a_path_inside_a_command(tmp_path):
    root = project(tmp_path, {"records/NOTE.md": "Run `python3 tools/gone.py check` first.\n"})
    assert found(root, ["SF"]) == [("SF", "records/NOTE.md", 1)]


def test_sf_resolves_from_the_root_the_citing_folder_or_a_bare_name(tmp_path):
    root = project(tmp_path, {
        "work/task/briefs/BRIEF_a.md": "x\n",
        "work/task/JOB_task.md": "`work/task/briefs/BRIEF_a.md`, `briefs/BRIEF_a.md`, `BRIEF_a.md`, `./CLAUDE.md:3`\n",
    })
    assert found(root, ["SF"]) == []


def test_sf_passes_over_patterns_code_blocks_urls_and_files_to_write(tmp_path):
    text = ("Patterns: `work/<task>/JOB_<task>.md`, `records/*.md`, `SESSION_<date>.md`.\n"
            "A link: `https://example.com/a.md`.\n"
            "```\ncat tools/gone.py\n`tools/gone.py`\n```\n"
            "Write your report to `work/task/reports/VERIFY_a.md`.\n")
    root = project(tmp_path, {"records/NOTE.md": text})
    assert found(root, ["SF"]) == []


def test_sf_passes_over_a_deleted_file_and_a_listed_removal(tmp_path):
    text = "Deleted `tools/old.py` with git rm.\nThe old script `tools/older.py` stays named.\n"
    root = project(tmp_path, {"records/NOTE.md": text})
    assert found(root, ["SF"]) == [("SF", "records/NOTE.md", 2)]
    root = project(tmp_path, SF={"removed": [{"path": "tools/older.py", "reason": "replaced by a test"}]})
    assert found(root, ["SF"]) == []


@pytest.mark.parametrize("line", [
    "The writer's draft will be `work/report/draft_short.md`, once written.",
    "The verifier's report goes into `work/report/reports/VERIFY_short.md`",
    "Next the writer produces `work/report/summary.md`",
    "The list `work/report/OWNER_REMARKS.md`, still to be written, comes first.",
    "Save it in `work/report/notes.md` when it is done.",
    "The writer writes `work/report/new.md`.",
    "The script produces the list in `work/report/list_out.md`.",
])
def test_sf_passes_over_a_file_still_to_be_written(tmp_path, line):
    root = project(tmp_path, {"work/report/JOB_report.md": f"# Job\n\n{line}\n"})
    assert found(root, ["SF"]) == []


@pytest.mark.parametrize("line", [
    "The owner moved the meeting; see `work/report/notes.md`.",
    "Deleted `tools/old.py`; the plan is in `work/report/notes.md`.",
    "`work/report/notes.md` holds what was removed from the summary.",
    "Renamed `tools/old.py` to `work/report/notes.md`.",
    "Read `work/report/notes.md` before the next draft is written.",
    "The writer wrote `work/report/notes.md` yesterday; it makes sense.",
    "The writer writes from `work/report/notes.md`.",
    "The writer makes a summary of `work/report/notes.md`.",
    "The draft will be checked against `work/report/notes.md`.",
])
def test_sf_reads_a_missing_file_that_is_neither_to_write_nor_gone(tmp_path, line):
    root = project(tmp_path, {"work/report/JOB_report.md": f"# Job\n\n{line}\n"})
    assert found(root, ["SF"]) == [("SF", "work/report/JOB_report.md", 3)], line


@pytest.mark.parametrize("line", [
    "Removed the old `tools/old.py` and `tools/older.py`.",
    "Moved `tools/old.py`, `tools/older.py` and `tools/oldest.py` out.",
    "`tools/old.py` was deleted.",
    "`tools/old.py`, which was removed, is replaced by a test.",
    "Ran `git rm tools/old.py` on the branch.",
])
def test_sf_passes_over_the_path_a_gone_word_is_about(tmp_path, line):
    root = project(tmp_path, {"records/NOTE.md": line + "\n"})
    assert found(root, ["SF"]) == []


def test_sf_exempt_file_needs_its_reason(tmp_path):
    root = project(tmp_path, {"records/OLD.md": "`tools/gone.py`\n"},
                   SF={"exempt": [{"file": "records/OLD.md", "reason": "history"}]})
    assert found(root, ["SF"]) == []
    root = project(tmp_path, SF={"exempt": [{"file": "records/OLD.md"}]})
    with pytest.raises(closeout.SettingsError):
        closeout.run(root)


# A report written the way agents write them: its filing line, a scratch path, a bare name, a file of a
# render, a file it "goes into", and a real path of the project that is missing (line 9).
REPORT = ("Filed by tools/file_report.py on 2026-01-01: agent type verifier, agent agent-1, brief "
          "work/task/briefs/BRIEF_check.md, report 1 of 1.\n\n"
          "verifier, Opus. Commit read: 1a2b3c4. Brief: `work/task/briefs/BRIEF_check.md`.\n\n"
          "## Findings\n\n"
          "- My counts are in `/tmp/claude-0/s/1/scratchpad/counts.txt`, made by `scratch/count.py` and `count.py`.\n"
          "- The render's copy, `render/tools/closeout.py:12`, differs. Its fix goes into `work/task/reports/VERIFY_next.md`.\n"
          "- `tools/gone.py:3` is cited by `CLAUDE.md`.\n")


def test_sf_reads_only_the_names_a_kept_record_writes_from_the_root(tmp_path):
    files = {"work/task/briefs/BRIEF_check.md": "x\n", "work/task/reports/VERIFY_check.md": REPORT}
    sf = {"files": ["work/*/reports/*.md"], "kept": ["work/*/reports/*.md", "work/*/briefs/*.md"]}
    assert found(project(tmp_path, files, SF=sf), ["SF"]) == [("SF", "work/task/reports/VERIFY_check.md", 9)]
    root = project(tmp_path, files, SF=dict(sf, kept=[]))   # the fault: the report read as a record of this project
    assert found(root, ["SF"]) == [("SF", "work/task/reports/VERIFY_check.md", 7)] * 2 + \
        [("SF", "work/task/reports/VERIFY_check.md", 8), ("SF", "work/task/reports/VERIFY_check.md", 9)]


def test_sf_skips_a_name_listed_elsewhere_with_its_reason(tmp_path):
    files = {"work/task/JOB_task.md": "# Job\n\nRead `records/PRINCIPLES.md` and `scripts/cross_a.py`.\n"}
    assert found(project(tmp_path, files), ["SF"]) == [("SF", "work/task/JOB_task.md", 3)] * 2
    others = [{"path": "records/PRINCIPLES.md", "reason": "a file of an option this project does not set"},
              {"path": "scripts/cross_*.py", "reason": "the scripts of a scratch folder"}]
    assert found(project(tmp_path, files, SF={"elsewhere": others}), ["SF"]) == []
    root = project(tmp_path, files, SF={"elsewhere": [{"path": "records/PRINCIPLES.md"}]})
    with pytest.raises(closeout.SettingsError):
        closeout.run(root, only=["SF"])


def test_sf_takes_a_file_a_saved_plan_writes_as_still_to_be_written(tmp_path):
    files = {"work/task/JOB_task.md": "# Job\n\nBuilder A: `tools/new_tool.py`, `docs/guide.md`, `BUILD_a.md`.\n"}
    plan = {"agents": [{"brief": "work/task/briefs/BRIEF_a.md",
                        "writes": ["tools/new_tool.py", "docs", "work/task/reports/BUILD_a.md"]}]}
    files["work/task/PLAN_task.json"] = json.dumps(plan)
    assert found(project(tmp_path, files, SF={"plans": ["work/*/PLAN_*.json"]}), ["SF"]) == []
    assert found(project(tmp_path, files), ["SF"]) == [("SF", "work/task/JOB_task.md", 3)] * 3
    files["work/task/PLAN_task.json"] = "{"
    assert ("SF", "work/task/PLAN_task.json", 1) in found(project(tmp_path, files, SF={"plans": ["work/*/PLAN_*.json"]}),
                                                          ["SF"])


def test_sf_finds_a_template_file_from_its_folder_and_under_its_rendered_name(tmp_path):
    when = lambda name: "{%" + " if x %}" + name + "{%" + " endif %}"   # Jinja, written so that no render reads it
    files = {"template/tools/" + when("check.py"): "x\n", "template/records/" + when("HISTORY.md") + ".jinja": "x\n",
             "work/task/JOB_task.md": "# Job\n\n`tools/check.py`, `records/HISTORY.md:3`, `check.py`.\n"}
    assert found(project(tmp_path, files, SF={"also_from": ["template"]}), ["SF"]) == []
    assert found(project(tmp_path, files), ["SF"]) == [("SF", "work/task/JOB_task.md", 3)] * 2


def test_the_gate_meets_a_filed_report_with_this_projects_settings(tmp_path):
    """Test 1 (b): a report as agents write it, read with this project's own settings, gives no finding
    for its names but the real missing path; a file of an option the project does not set is one."""
    cfg = json.loads((ROOT / "tools" / "closeout.json").read_text(encoding="utf-8"))
    answers = ROOT / ".copier-answers.yml"
    principles = answers.is_file() and re.search(r"^use_principles: true$", answers.read_text(encoding="utf-8"), re.M)
    others = [e["path"] for e in closeout.expand(cfg["SF"]).get("elsewhere", [])]
    assert principles or "records/PRINCIPLES.md" in others
    report = REPORT + "".join(f"- `{p}:3` is named too.\n" for p in others)
    root = project(tmp_path, {"work/task/briefs/BRIEF_check.md": "x\n", "work/task/reports/VERIFY_check.md": report})
    findings = closeout.run(root, config=ROOT / "tools" / "closeout.json", only=["SF"])[0]
    assert [f[:3] for f in findings] == [("SF", "work/task/reports/VERIFY_check.md", 9)], findings


def test_sf_reads_a_scratch_name_written_from_a_folder_the_project_also_has(tmp_path):
    """A filed report names a file of its scratch folder from that folder, `scripts/plant.py`: the project
    has a scripts/ folder, so the name reads as the project's and is a finding, on a line that names the
    report, as --file-checks prints it. The same file named by its full path is no finding."""
    sf = {"files": ["work/*/reports/*.md"], "kept": ["work/*/reports/*.md"]}
    report = REPORT.split("## Findings")[0] + "## Findings\n\n- The plant: `scripts/plant.py`.\n"
    files = {"scripts/sync.py": "x\n", "work/task/briefs/BRIEF_check.md": "x\n", "work/task/reports/VERIFY_check.md": report}
    root = project(tmp_path, files, SF=sf)
    assert found(root, ["SF"]) == [("SF", "work/task/reports/VERIFY_check.md", 7)]
    code, out, _ = cli("--root", str(root), "--file-checks")
    assert (code, out.splitlines()[0]) == (1, "SF work/task/reports/VERIFY_check.md:7 named file does not exist: "
                                              "`scripts/plant.py`"), out
    files["work/task/reports/VERIFY_check.md"] = report.replace("`scripts/", "`/tmp/claude-0/s/1/scratchpad/scripts/")
    assert found(project(tmp_path, files, SF=sf), ["SF"]) == []


# A name another branch holds (T-049): the tracking files live on the default branch and unchecked work on
# its task branch, so a record on one names files the other holds.
NAMES = "# Notes\n\n`records/sessions/SESSION_2.md`, `SESSION_2.md`, `work/task/briefs/BRIEF_a.md`, `tools/none.py`.\n"


def branched(tmp_path, branches=("main", "wip/*")):
    """A project in git whose default branch, main, holds a session record that the task branch wip/t lacks,
    and wip/t a brief that main lacks; wip/t is checked out, and records/NOTES.md, not committed, names both."""
    root = project(tmp_path, SF={"branches": list(branches)})
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    (root / "records/sessions").mkdir()
    (root / "records/sessions/SESSION_2.md").write_text("# Session 2\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "a session record, on the default branch")
    git(root, "checkout", "-q", "-b", "wip/t", "HEAD~1")
    (root / "work/task/briefs").mkdir()
    (root / "work/task/briefs/BRIEF_a.md").write_text("# Brief\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "a brief, on the task branch")
    (root / "records/NOTES.md").write_text(NAMES, encoding="utf-8")
    return root


def test_sf_finds_a_name_on_the_default_branch_or_a_task_branch(tmp_path):
    root = branched(tmp_path)
    missing = ("SF", "records/NOTES.md", 3, "named file does not exist: `tools/none.py`")
    assert closeout.run(root, only=["SF"])[0] == [missing]          # on wip/t: the session record is on main
    code, out, _ = cli("--root", str(root), "--file-checks", "--verbose")
    assert "# SF: `records/sessions/SESSION_2.md` (records/NOTES.md:3) is on the branch main\n" in out, out
    git(root, "checkout", "-q", "main")
    assert closeout.run(root, only=["SF"])[0] == [missing]          # on main: the brief is on wip/t
    assert "is on the branch wip/t" in closeout.run(root, only=["SF"])[1]["SF"]


def test_sf_without_the_branches_reads_a_name_of_another_branch_as_missing(tmp_path):
    root = branched(tmp_path, branches=())
    assert found(root, ["SF"]) == [("SF", "records/NOTES.md", 3)] * 3
    other = branched(tmp_path / "other", branches=("hold/*",))   # a pattern no branch here matches
    assert found(other, ["SF"]) == [("SF", "records/NOTES.md", 3)] * 3
    with pytest.raises(closeout.SettingsError):
        closeout.run(project(tmp_path, SF={"branches": "main"}), only=["SF"])


def test_sf_reads_a_branch_of_origin_but_not_the_branch_checked_out(tmp_path):
    root = branched(tmp_path / "a")
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "-b", "main", str(root), str(clone)], check=True, capture_output=True)
    (clone / "records/NOTES.md").write_text(NAMES, encoding="utf-8")
    sf = closeout.run(clone, only=["SF"])
    assert [f[:3] for f in sf[0]] == [("SF", "records/NOTES.md", 3)] and "is on the branch origin/wip/t" in sf[1]["SF"]
    (root / "work/task/briefs/BRIEF_a.md").unlink()   # deleted in the tree of wip/t, which still holds it
    assert found(root, ["SF"]) == [("SF", "records/NOTES.md", 3)] * 2


# --- FL: the first line under the title -----------------------------------------------------------

def test_fl_passes_the_state_form_and_fails_another(tmp_path):
    assert found(project(tmp_path), ["FL"]) == []
    root = project(tmp_path, {"records/STATE.md": "# State\n\nWe did things today.\n"})
    assert found(root, ["FL"]) == [("FL", "records/STATE.md", 3)]


def test_fl_reads_the_todo_form_in_the_light_tracking(tmp_path):
    light = {"file": "TODO.md", "pattern": r"Next, first: \S", "form": "Next, first: <step>."}
    root = project(tmp_path, {"TODO.md": "# To-do\n\nNext, first: run the skill `project-setup`.\n"}, FL=light)
    assert found(root, ["FL"]) == []
    root = project(tmp_path, {"TODO.md": "# To-do\n\n| ID | Item |\n"}, FL=light)
    assert found(root, ["FL"]) == [("FL", "TODO.md", 3)]


def test_fl_reports_a_missing_file(tmp_path):
    root = project(tmp_path, {"records/STATE.md": None})
    assert found(root, ["FL"]) == [("FL", "records/STATE.md", 0)]


# --- SZ, RS, CM, SK, JS: sizes --------------------------------------------------------------------

def test_sz_counts_the_state_words(tmp_path):
    assert found(project(tmp_path), ["SZ"]) == []
    root = project(tmp_path, {"records/STATE.md": STATE + "\n" + "word " * 10 + "\n"})
    assert found(root, ["SZ"]) == [("SZ", "records/STATE.md", 5)]


@pytest.mark.parametrize("code,rel", [("RS", "records/RULES.md"), ("CM", "CLAUDE.md"),
                                      ("SK", ".claude/skills/demo/SKILL.md")])
def test_line_limits_hold_under_and_fail_at_the_limit(tmp_path, code, rel):
    root = project(tmp_path, {rel: "line\n" * 4})
    assert found(root, [code]) == []
    root = project(tmp_path, {rel: "line\n" * 5})
    assert found(root, [code]) == [(code, rel, 5)]


def test_sk_with_no_skill_is_a_finding(tmp_path):
    root = project(tmp_path, SK={"files": ".claude/none/*/SKILL.md"})
    assert found(root, ["SK"]) == [("SK", ".claude/none/*/SKILL.md", 0)]


def test_js_reads_only_the_current_record_of_a_task(tmp_path):
    big = "x" * 101
    root = project(tmp_path, {"work/task/JOB_task.md": big})
    assert found(root, ["JS"]) == [("JS", "work/task/JOB_task.md", 0)]
    root = project(tmp_path, {"work/task/JOB_task.md": big, "work/task/JOB_task_2.md": "# Job, round 2\n"})
    assert found(root, ["JS"]) == []
    root = project(tmp_path, {"work/task/JOB_task.md": big, "work/task/JOB_task_2.md": big})
    assert found(root, ["JS"]) == [("JS", "work/task/JOB_task_2.md", 0)]


def test_js_reports_a_record_of_183000_bytes_under_this_projects_limit(tmp_path):
    limit = closeout.load_settings(ROOT)["JS"]["bytes_max"]
    assert limit == 150000
    root = project(tmp_path, {"work/task/JOB_task.md": "# Job\n" + "x" * 183000}, JS={"bytes_max": limit})
    assert found(root, ["JS"]) == [("JS", "work/task/JOB_task.md", 0)]
    root = project(tmp_path, {"work/task/JOB_task.md": "# Job\n" + "x" * 140000}, JS={"bytes_max": limit})
    assert found(root, ["JS"]) == []


# --- BL: the to-do table --------------------------------------------------------------------------

@pytest.mark.skipif(not (ROOT / "tools" / "backlog.py").is_file(), reason="the light tracking has no to-do table")
def test_bl_reports_the_faults_of_the_backlog_script(tmp_path):
    row = {"id": "T-001", "title": "a row", "owner": "owner", "status": "open", "waits_on": [],
           "source": "records/RULES.md", "at": "section 1", "for": "v1.0.0"}
    table = {"statuses": ["open", "in progress", "waiting"], "owners": ["owner", "coordinator"], "rows": [row]}
    root = project(tmp_path, {"records/BACKLOG.json": json.dumps(table, indent=1)})
    assert found(root, ["BL"]) == []
    row["status"] = "done"
    text = json.dumps(table, indent=1)
    root = project(tmp_path, {"records/BACKLOG.json": text})
    at = [n for n, line in enumerate(text.splitlines(), 1) if '"T-001"' in line]
    assert found(root, ["BL"]) == [("BL", "records/BACKLOG.json", at[0])]
    row["status"] = "open"
    del row["for"]
    root = project(tmp_path, {"records/BACKLOG.json": json.dumps(table, indent=1)})
    assert found(root, ["BL"]) == [("BL", "records/BACKLOG.json", at[0])], "a row that says not what it is for"
    root = project(tmp_path, {"records/BACKLOG.json": "{not json"})
    assert [f[0] for f in found(root, ["BL"])] == ["BL"]


# --- ST: the style script -------------------------------------------------------------------------

def test_st_runs_the_style_script_on_the_listed_files(tmp_path):
    root = project(tmp_path, {"docs/guide.md": "# Guide\n\nThis is short.\n"}, ST={"files": ["docs/*.md"]})
    assert found(root, ["ST"]) == []
    root = project(tmp_path, {"docs/guide.md": "# Guide\n\nWe delve into it.\n"}, ST={"files": ["docs/*.md"]})
    assert found(root, ["ST"]) == [("ST", "docs/guide.md", 3)]
    root = project(tmp_path, ST={"files": ["nothing/*.md"]})
    assert found(root, ["ST"]) == [("ST", "nothing/*.md", 0)]


# --- VN: no version or copy mark in a file name ------------------------------------------------------

@pytest.mark.parametrize("rel", [
    "docs/notes_v2.md", "docs/plan-v1.2.md", "docs/v0_3.md", "docs/plan-rev3.md", "docs/report_final.md",
    "docs/report_old.md", "docs/report_copy.md", "docs/report (1).md", "docs/report copy.md",
    "docs/Copy of report.md", "docs/report_bak.md", "docs/report.md.bak", "docs/report.md~",
    "docs/report_backup.md", "docs/report.md.orig", "docs/report_final2.md",
    "docs/archive_v3.tar.gz", "docs/report_old.md.bak"])
def test_vn_reports_each_version_or_copy_mark(tmp_path, rel):
    root = project(tmp_path, {rel: "text\n"})
    assert found(root, ["VN"]) == [("VN", rel, 0)]


@pytest.mark.parametrize("rel", [
    "tools/env2.py", "tools/dev3.py", "docs/ipv6.md", "records/sessions/SESSION_2026-01-01.md",
    "records/sessions/SESSION_2026-01-01_2.md", "docs/final_report.md", "tools/copy_files.py",
    ".python-version", "docs/cold_start.md", "docs/older_notes.md", "docs/the_original.md",
    "docs/copyright.md", "docs/2026-01-01_plan.md", "docs/semi_final_results.md", "docs/notes_v2_draft.md",
    "docs/old_copy_rules.md"])
def test_vn_passes_the_look_alikes(tmp_path, rel):
    root = project(tmp_path, {rel: "text\n"})
    assert found(root, ["VN"]) == []


def test_vn_skips_the_folders_that_are_not_the_projects_own(tmp_path):
    root = project(tmp_path, {"node_modules/lib_v2.js": "x\n", ".git/ORIG_HEAD~": "x\n",
                              "tools/__pycache__/a_old.pyc": "x\n"})
    assert found(root, ["VN"]) == []


def test_vn_reads_the_files_git_tracks_and_not_those_it_ignores(tmp_path):
    root = project(tmp_path, {"docs/kept_v2.md": "x\n", "docs/scratch_v3.md": "x\n", ".gitignore": "scratch_*\n"})
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    assert found(root, ["VN"]) == [("VN", "docs/kept_v2.md", 0)]


def test_vn_exempt_file_needs_its_reason(tmp_path):
    files = {"docs/spec_v2.md": "text\n"}
    root = project(tmp_path, files, VN={"exempt": [{"file": "docs/spec_v2.md", "reason": "an outside standard's name"}]})
    assert found(root, ["VN"]) == []
    root = project(tmp_path, files, VN={"exempt": [{"file": "docs/spec_v2.md"}]})
    with pytest.raises(closeout.SettingsError):
        closeout.run(root, only=["VN"])


def test_vn_reports_a_marked_folder_once_and_a_folder_entry_exempts_its_own_name(tmp_path):
    files = {"drafts_v2/report.md": "x\n", "drafts_v2/notes.md": "x\n", "work/release-v2/JOB_release-v2.md": "x\n",
             "work/release-v2/notes_v3.md": "x\n"}
    root = project(tmp_path, files)
    assert found(root, ["VN"]) == [("VN", "drafts_v2", 0), ("VN", "work/release-v2", 0)]   # the folder, once
    entry = {"folder": "work/release-v2", "reason": "the task is named for the release it makes"}
    root = project(tmp_path, files, VN={"exempt": [entry]})
    assert found(root, ["VN"]) == [("VN", "drafts_v2", 0), ("VN", "work/release-v2/notes_v3.md", 0)]
    for bad in ({"folder": "work/release-v2"}, dict(entry, file="drafts_v2/report.md")):
        root = project(tmp_path, files, VN={"exempt": [bad]})
        with pytest.raises(closeout.SettingsError):
            closeout.run(root, only=["VN"])


# --- OW: a job record opens with the owner's words ---------------------------------------------------

@pytest.mark.parametrize("text, line", [
    ("# Job\n\n## The owner's words\n\n> \"Do it.\"\n\n## Plan\n", None),
    ("# Job\n\n## The owner’s words\n\n> \"Do it.\"\n", None),
    ("# Job\n\n```\n## Plan\n```\n\n## The owner's words\n", None),
    ("# Job\n\n## Plan\n\n## The owner's words\n", 3),
    ("# Job\n\nNo section.\n", 0),
])
def test_ow_reads_the_first_section_of_a_job_record(tmp_path, text, line):
    root = project(tmp_path, {"work/task/JOB_task.md": text})
    assert found(root, ["OW"]) == ([] if line is None else [("OW", "work/task/JOB_task.md", line)])


def test_ow_passes_over_a_continuation_and_reads_a_record_of_another_name(tmp_path):
    words = "# Job\n\n## The owner's words\n"
    root = project(tmp_path, {"work/task/JOB_task.md": words, "work/task/JOB_task_2.md": "# Job, 2\n\nAfter JOB_task.md.\n",
                              "work/task/JOB_side.md": "# Side\n\n## Plan\n"})
    assert found(root, ["OW"]) == [("OW", "work/task/JOB_side.md", 3)]


# --- TN: task folders and record names ---------------------------------------------------------------

def test_tn_passes_the_forms_of_the_rules(tmp_path):
    root = project(tmp_path, {"work/task/briefs/BRIEF_a.md": "x\n", "work/task/reports/CHECK_a.md": "x\n",
                              "work/task/cards/CARD_a.json": "{}\n", "work/task/scripts/count.py": "x\n",
                              "work/task/reports/README.md": "x\n", "work/task/analysis.md": "x\n",
                              "work/task/PLAN_task.json": "{}\n", "work/task/.notes": "x\n"})
    assert found(root, ["TN"]) == []


def test_tn_reports_a_date_a_name_without_its_prefix_and_a_name_used_twice(tmp_path):
    root = project(tmp_path, {"work/2026-01-31/JOB_2026-01-31.md": "x\n", "work/task/briefs/notes.md": "x\n",
                              "work/task/reports/verify_a.md": "x\n", "work/task/cards/a.json": "{}\n",
                              "work/task/briefs/BRIEF_a.md": "x\n", "work/other/briefs/BRIEF_a.md": "x\n"})
    assert found(root, ["TN"]) == [("TN", "work/2026-01-31", 0), ("TN", "work/task/briefs/BRIEF_a.md", 0),
                                   ("TN", "work/task/briefs/notes.md", 0), ("TN", "work/task/cards/a.json", 0),
                                   ("TN", "work/task/reports/verify_a.md", 0)]
    root = project(tmp_path, TN={"exempt": [{"file": "work/task/briefs/notes.md", "reason": "kept by the owner"},
                                            {"file": "work/task/reports/verify_a.md", "reason": "an outside name"},
                                            {"file": "work/task/cards/a.json", "reason": "an outside name"},
                                            {"file": "work/task/briefs/BRIEF_a.md", "reason": "a twin, on purpose"}]})
    assert found(root, ["TN"]) == [("TN", "work/2026-01-31", 0)]


# --- VR: a change of the rules raises their version ----------------------------------------------------

def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
                   check=True, capture_output=True)


def committed(tmp_path):
    root = project(tmp_path, {"records/RULES.md": "# Rules (version 1)\n\n1. One rule.\n",
                              ".copier-answers.yml": "_commit: v1\n"})
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    return root


def test_vr_reports_a_change_that_keeps_the_version(tmp_path):
    root = committed(tmp_path)
    assert found(root, ["VR"]) == []
    (root / "records/RULES.md").write_text("# Rules (version 1)\n\n1. Another rule.\n", encoding="utf-8")
    assert found(root, ["VR"]) == [("VR", "records/RULES.md", 1)]
    (root / "records/RULES.md").write_text("# Rules (version 2)\n\n1. Another rule.\n", encoding="utf-8")
    assert found(root, ["VR"]) == []


def test_vr_reads_nothing_after_a_base_update_or_without_the_branch(tmp_path):
    root = committed(tmp_path)
    (root / "records/RULES.md").write_text("# Rules (version 1)\n\n1. Another rule.\n", encoding="utf-8")
    (root / ".copier-answers.yml").write_text("_commit: v2\n", encoding="utf-8")
    assert closeout.run(root, only=["VR"]) == ([], {"VR": ".copier-answers.yml differs from main (a base update or "
                                                         "a new private folder renders the rules again): nothing compared"})
    git(root, "branch", "-m", "main", "work-branch")
    assert closeout.run(root, only=["VR"])[0] == []


# --- the engine -----------------------------------------------------------------------------------

def test_a_crashed_check_is_a_finding(tmp_path):
    root = project(tmp_path, SZ={"words_max": "many"})
    assert found(root, ["SZ"]) == [("X", "tools/closeout.py", 0)]


def test_exit_codes_and_output(tmp_path):
    root = project(tmp_path)
    code, out, _ = cli("--root", str(root))
    assert (code, out) == (0, "GATE: CLEAN\n")
    (root / "records" / "STATE.md").write_text("# State\n\nNothing.\n", encoding="utf-8")
    code, out, _ = cli("--root", str(root))
    assert code == 1
    assert out.splitlines() == [out.splitlines()[0], "GATE: 1 FINDINGS"]
    assert out.startswith("FL records/STATE.md:3 ")


def test_file_checks_run_only_the_checks_of_the_records(tmp_path):
    root = project(tmp_path, {"records/RULES.md": "1\n2\n3\n4\n5\n6\n", "docs/plan_v2.md": "x\n"},
                   enabled=["SF", "RS", "VN"])
    assert closeout.file_checks(root) == ["SF", "VN"]
    code, out, _ = cli("--root", str(root), "--file-checks")
    assert (code, out.splitlines()) == (1, [out.splitlines()[0], "GATE: 1 FINDINGS (file checks only)"])
    assert out.startswith("VN docs/plan_v2.md:0 ")
    assert {"SF", "SC", "VN", "TN", "OW", "JS", "IX", "BR"} == set(closeout.FILE_CHECKS) and set(closeout.EVERY_COMMIT) <= set(closeout.ORDER)


@pytest.mark.parametrize("cfg", [{"enabled_checks": ["NOPE"]}, {"enabled_checks": ["SZ"]}, {"enabled_checks": "SF"}, "{"])
def test_a_settings_error_exits_2(tmp_path, cfg):
    root = project(tmp_path)
    text = cfg if isinstance(cfg, str) else json.dumps(cfg)
    (root / "tools" / "closeout.json").write_text(text, encoding="utf-8")
    code, out, err = cli("--root", str(root))
    assert code == 2 and out == "" and err.startswith("closeout: ")


def test_a_usage_error_exits_2():
    assert cli("--no-such-option")[0] == 2


def test_the_gate_writes_nothing(tmp_path):
    root = project(tmp_path, {"docs/guide.md": "# Guide\n\nShort.\n"}, ST={"files": ["docs/*.md"]},
                   enabled=["SF", "FL", "SZ", "RS", "CM", "SK", "JS", "ST"])
    before = sorted(p for p in root.rglob("*")) + sorted((ROOT / "tools").rglob("*"))
    cli("--root", str(root), "--verbose")
    assert sorted(p for p in root.rglob("*")) + sorted((ROOT / "tools").rglob("*")) == before


# --- BR's message on a record named as the source of the brief's quotes -------------------------------------

SOURCE = "The job record `work/t/JOB_t.md`, which this brief quotes from"


def test_the_br_message_on_a_source_advises_a_form_that_passes():
    """A brief written as the message advises passes; one written as its earlier advice, "name the part its
    agent must read besides", stays a finding (the check of the runner's fix, finding 3)."""
    message = closeout.BR_FIXES["source"]
    advised = re.search(r"name the part to read with a word of reading \(e\.g\., ([^)]+)\)", message)
    assert advised, message
    verdict = [v for _, _, _, v in closeout.named_records(f"{SOURCE}; {advised.group(1)}.\n")]
    assert verdict == ["pass"]
    for earlier in ("; section 4 besides.", ", and its section 4."):
        assert [v for _, _, _, v in closeout.named_records(SOURCE + earlier + "\n")] == ["source"]


# --- CE: the closing entry of each closed session record --------------------------------------------------

CLOSED = "# Session\n\n## What it did\n\n- Work.\n\n## Closing entry\n\n- **Done:** the work.\n{line}- **Next:** more.\n"
CE_RECORDS = {
    "SESSION_2026-12-07.md": CLOSED.format(line="- **Test failures this session, each with its cause:** "
                                                "`tests/test_x.py` (a stale fixture; T-050).\n"),
    "SESSION_2026-12-07_2.md": CLOSED.format(line="- **Test failures this session:** none.\n"),
    "SESSION_2026-12-07_3.md": CLOSED.format(line="- **Test failures this session:**\n"
                                                  "  - `tests/test_y.py`: its analysis is row T-051.\n"),
    "SESSION_2026-12-08.md": CLOSED.format(line=""),                                       # the list missing
    "SESSION_2026-12-08_2.md": CLOSED.format(line="- **Test failures this session:**\n"),  # an empty list
    "SESSION_2026-12-08_10.md": "# Session\n\nClosing entry: done. Test failures: none.\n",  # no heading
    "SESSION_2026-12-05.md": CLOSED.format(line=""),             # closed before the date: left out
    "SESSION_2026-12-09.md": "# Session\n\n## What it did\n\n- Open.\n",                 # the open session
    "README.md": "# Sessions\n",
}


def ce_project(tmp_path, records=CE_RECORDS, **ce):
    return project(tmp_path, {f"records/sessions/{n}": t for n, t in records.items()}, enabled=["CE"], CE=ce)


def test_ce_reports_each_closed_record_without_its_list(tmp_path):
    root = ce_project(tmp_path)
    assert found(root) == [("CE", "records/sessions/SESSION_2026-12-08.md", 0),
                           ("CE", "records/sessions/SESSION_2026-12-08_10.md", 0),
                           ("CE", "records/sessions/SESSION_2026-12-08_2.md", 0)]
    messages = {f[1]: f[3] for f in closeout.run(root)[0]}
    assert messages["records/sessions/SESSION_2026-12-08_10.md"].startswith(
        "a closed session record without the heading \"## Closing entry\": ")
    assert messages["records/sessions/SESSION_2026-12-08.md"].startswith(
        "its closing entry lacks the list of the session's test failures: ")
    assert closeout.run(root)[1]["CE"] == "7 session records dated 2026-12-06 or later, in records/sessions"


def test_ce_reads_from_its_date_and_the_newest_record_only_once_closed(tmp_path):
    root = ce_project(tmp_path, **{"from": "2026-12-01"})
    assert ("CE", "records/sessions/SESSION_2026-12-05.md", 0) in found(root)
    assert ("CE", "records/sessions/SESSION_2026-12-09.md", 0) not in found(root), "the open session's record"
    closed = dict(CE_RECORDS, **{"SESSION_2026-12-09.md": CLOSED.format(line="")})
    root = ce_project(tmp_path / "closed", closed)
    assert ("CE", "records/sessions/SESSION_2026-12-09.md", 0) in found(root)
    assert found(ce_project(tmp_path / "none", {})) == []
    on_the_date = found(ce_project(tmp_path / "on", **{"from": "2026-12-08"}))
    assert ("CE", "records/sessions/SESSION_2026-12-08.md", 0) in on_the_date, "a record dated on the date itself"


def newest(tmp_path, heading):
    """The CE records with the newest, SESSION_2026-12-09.md, closed under `heading` with no "## Closing entry"."""
    text = f"# Session\n\n## Work\n\n- Work.\n\n{heading}\n\n- **Test failures this session:** none.\n"
    root = ce_project(tmp_path, dict(CE_RECORDS, **{"SESSION_2026-12-09.md": text}))
    return {f[1]: f[3] for f in closeout.run(root)[0]}.get("records/sessions/SESSION_2026-12-09.md")


def test_ce_flags_the_newest_record_closed_under_another_heading_with_that_heading(tmp_path):
    """Session 36's record closed under "## Close": it is no open session's record, and the finding names the
    heading it has. A heading whose first word starts "Clos", in any letter case, is a heading of a close."""
    assert newest(tmp_path / "close", "## Close").startswith(
        'a closed session record without the heading "## Closing entry" (it closes under "## Close"): ')
    for n, heading in enumerate(["## Closing", "## closing notes", "##  Closed  ", "## Closing entry (second close)"]):
        assert f'(it closes under "{heading.rstrip()}")' in newest(tmp_path / str(n), heading), heading


@pytest.mark.parametrize("heading", ["### Close", "## After the close", "## Work: the close-out gate", "# Close",
                                     "## Enclosed", "##Close"])
def test_ce_still_takes_the_newest_record_without_a_heading_of_a_close_for_the_open_session_s(tmp_path, heading):
    assert newest(tmp_path, heading) is None
    assert closeout.closing_heading(f"# S\n\n{heading}\n") is None


def test_ce_the_heading_of_a_close_is_the_first_level_2_heading_that_starts_clos():
    assert closeout.closing_heading("# S\n\n## Work\n\n## Close  \n\n## Closing entry\n") == "## Close"
    assert closeout.closing_heading("# S\n\n## Closing entry\n") == "## Closing entry"
    assert closeout.closing_heading("") is None


@pytest.mark.parametrize("since", ["soon", "", None, "2026-12"])
def test_ce_needs_its_date(tmp_path, since):
    root = ce_project(tmp_path, **{"from": since})
    code, out, err = cli("--root", str(root))
    assert code == 2 and out == "" and "CE: from must be a date" in err


def test_ce_is_a_check_of_the_tracking_files_and_of_the_full_gate():
    assert "CE" in closeout.TRACKING_CHECKS and "CE" in closeout.ORDER and "CE" not in closeout.FILE_CHECKS


# --- SRC: the base's source is an address, not a local folder ----------------------------------------

def answers(root, src):
    (root / ".copier-answers.yml").write_text(f"# Changes here will be overwritten by Copier\n_commit: v1\n_src_path: {src}\n",
                                              encoding="utf-8")
    return root


@pytest.mark.parametrize("src", ["/home/someone/base", "../base", ".", "~/base", "file:///tmp/base", "C:\\base"])
def test_src_reports_a_local_source(tmp_path, src):
    root = answers(project(tmp_path, SRC={"file": ".copier-answers.yml"}), src)
    assert found(root, ["SRC"]) == [("SRC", ".copier-answers.yml", 3)]


@pytest.mark.parametrize("src", ["gh:someone/base", "gl:someone/base", "git+https://example.org/base.git",
                                 "https://github.com/someone/base.git", "git@github.com:someone/base.git",
                                 "'gh:someone/base'"])
def test_src_passes_an_address(tmp_path, src):
    root = answers(project(tmp_path, SRC={"file": ".copier-answers.yml"}), src)
    assert found(root, ["SRC"]) == []


def test_src_message_sends_the_case_to_the_owner_and_no_hand_edit(tmp_path):
    root = answers(project(tmp_path, SRC={"file": ".copier-answers.yml"}), "/home/someone/base")
    (message,) = [f[3] for f in closeout.run(root, only=["SRC"])[0]]
    assert message.endswith("Make projects from the base's address (gh:owner/name); the answers file is never edited "
                            "by hand (the skill base-update, section 1), so tell the owner")


def test_src_passes_with_no_answers_file_or_no_source(tmp_path):
    root = project(tmp_path, SRC={"file": ".copier-answers.yml"})
    assert found(root, ["SRC"]) == []
    (root / ".copier-answers.yml").write_text("_commit: v1\n", encoding="utf-8")
    assert found(root, ["SRC"]) == []


# --- the paths of tools/project_paths.py in the settings ---------------------------------------------

PLACEHOLDERS = {"SF": {"files": ["records/*.md", "{records}/*.md", "{work}/*/JOB_*.md"]},
                "FL": {"file": "{state}"}, "SZ": {"file": "{state}"}, "JS": {"folders": "{work}/*"},
                "IX": {"file": "{work_index}"}}


def test_placeholders_name_the_public_layout_with_no_private_folder(tmp_path):
    root = project(tmp_path, {"records/STATE.md": "# State\n\nNot the form.\n"}, **PLACEHOLDERS)
    assert found(root, ["FL"]) == [("FL", "records/STATE.md", 3)]
    assert found(root, ["SF", "SZ", "JS"]) == []


def test_placeholders_follow_the_private_folder(tmp_path, monkeypatch):
    root = project(tmp_path, {"records/STATE.md": "# State\n\nNot the form.\n",
                              "data/records/STATE.md": STATE,
                              "data/work/task/JOB_task.md": "# Job\n\nRead `tools/gone.py`.\n" + "x" * 200},
                   **PLACEHOLDERS)
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    assert found(root, ["FL"]) == []                                   # data/records/STATE.md, not the root's
    assert found(root, ["SF"]) == [("SF", "data/work/task/JOB_task.md", 3)]
    assert found(root, ["JS"]) == [("JS", "data/work/task/JOB_task.md", 0)]
    assert found(root, ["IX"]) == [("IX", "data/work/README.md", 0)]   # the index lies in the private work folder


def test_a_placeholder_is_filled_at_any_depth_and_other_braces_are_kept():
    assert closeout.expand({"a": ["{work}/x", {"b": "{todo}"}], "p": r"\d{4}", "n": 3}) == \
        {"a": ["work/x", {"b": "TODO.md"}], "p": r"\d{4}", "n": 3}


# --- this project ---------------------------------------------------------------------------------

def test_this_projects_settings_are_valid():
    cfg = closeout.load_settings(ROOT)
    assert set(cfg["enabled_checks"]) <= set(closeout.ORDER)


def test_this_project_as_rendered_passes_the_gate(monkeypatch):
    monkeypatch.delenv("PROJECT_PATHS_PRIVATE")   # this project's own layout, private folder included
    if any(p.is_dir() for p in (ROOT / closeout.paths.work()).glob("*")):
        # With task folders, the whole gate runs at a close and its file checks at each filing
        # (tools/file_report.py); here, the checks an agent's commit can break.
        only = [c for c in closeout.EVERY_COMMIT if c in closeout.load_settings(ROOT)["enabled_checks"]]
        findings = closeout.run(ROOT, only=only)[0]
        assert findings == [], "\n".join(f"{c} {f}:{n} {m}" for c, f, n, m in findings)
        return
    code, out, err = cli()
    assert (code, out.splitlines()[-1]) == (0, "GATE: CLEAN"), out + err


# --- SC: the state file's last change, its first line and the lines taken out ------------------------

BODY = "\n## In progress\n\n- The parser is half done.\n- The tests run.\n"
HISTORY = "# State history\n\n- An older line:\n  Record state: 2026-01-01 - Next, first: review the plan. No fresh session needed.\n"
NEXT = "# State\n\nRecord state: 2026-01-02 - Next, first: write the parser. No fresh session needed.\n"


def stated(tmp_path, history=HISTORY):
    """A project in git whose state file and history are committed: STATE and BODY."""
    root = project(tmp_path, {"records/STATE.md": STATE + BODY, "records/STATE_HISTORY.md": history})
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    return root


def test_sc_reports_a_first_line_changed_while_the_body_did_not(tmp_path):
    root = stated(tmp_path)
    assert found(root, ["SC"]) == []
    (root / "records/STATE.md").write_text(NEXT + BODY, encoding="utf-8")
    assert found(root, ["SC"]) == [("SC", "records/STATE.md", 3)]
    git(root, "commit", "-q", "-am", "only the first line")
    assert found(root, ["SC"]) == [("SC", "records/STATE.md", 3)], "read against the text before the last change"
    (root / "records/STATE.md").write_text(NEXT + BODY.replace("half done", "done"), encoding="utf-8")
    (root / "records/STATE_HISTORY.md").write_text(HISTORY + "- The parser is half done.\n", encoding="utf-8")
    assert found(root, ["SC"]) == []


def test_sc_reports_a_line_taken_out_that_is_not_in_the_history(tmp_path):
    root = stated(tmp_path)
    (root / "records/STATE.md").write_text(NEXT + "\n## In progress\n\n- The tests run.\n", encoding="utf-8")
    findings = closeout.run(root, only=["SC"])[0]
    assert [f[:3] for f in findings] == [("SC", "records/STATE.md", 0)]
    assert "not in records/STATE_HISTORY.md" in findings[0][3] and "The parser is half done." in findings[0][3]
    (root / "records/STATE_HISTORY.md").write_text(HISTORY + "- 2026-01-02: The parser is   half done.\n",
                                                   encoding="utf-8")
    assert found(root, ["SC"]) == []


def test_sc_reads_nothing_without_git_and_is_a_file_check(tmp_path):
    root = project(tmp_path, {"records/STATE_HISTORY.md": HISTORY})
    findings, seen = closeout.run(root, only=["SC"])
    assert findings == [] and "nothing read" in seen["SC"]
    assert "SC" in closeout.FILE_CHECKS and closeout.ORDER.index("SC") == closeout.ORDER.index("SZ") + 1


def test_findings_naming_keeps_the_file_checks_findings_on_one_file(tmp_path):
    root = project(tmp_path, {"work/task/briefs/BRIEF_a.md": "# Brief\n\nRead `tools/gone.py`.\n",
                              "work/task/briefs/BRIEF_b.md": "# Brief\n\nRead `tools/none.py`.\n"},
                   enabled=["SF", "RS"], SF={"files": ["work/*/briefs/*.md"]})
    assert closeout.findings_naming("work/task/briefs/BRIEF_a.md", root) == [
        "SF work/task/briefs/BRIEF_a.md:3 named file does not exist: `tools/gone.py`"]


def test_reasonless_lists_each_exemption_without_its_reason():
    cfg = {"SF": {"exempt": [{"file": "a.md", "reason": "History."}, {"file": "b.md"}],
                  "removed": [{"path": "c.py", "reason": " "}], "elsewhere": ["d.md"]},
           "VN": {"exempt": [{"folder": "work/release-v2", "reason": "A task named for a release."}]},
           "enabled_checks": ["SF"]}
    assert closeout.reasonless(cfg) == ['SF exempt {"file": "b.md"}', 'SF removed {"path": "c.py", "reason": " "}',
                                        'SF elsewhere "d.md"']


# --- WP: no report left under its work-in-progress name -------------------------------------------------

def test_wp_reports_a_report_left_under_its_work_in_progress_name(tmp_path):
    root = project(tmp_path, {"work/task/reports/BUILD_a.md": "x\n", "work/task/reports/VERIFY_a.md.part": "x\n",
                              "work/other/reports/REVIEW_b.md.part": "x\n", "work/task/notes.md.part": "x\n"})
    assert found(root, ["WP"]) == [("WP", "work/other/reports/REVIEW_b.md.part", 0),
                                   ("WP", "work/task/reports/VERIFY_a.md.part", 0)]
    message = closeout.run(root, only=["WP"])[0][1][3]
    assert "renames it to VERIFY_a.md as its last act" in message
    assert found(root, ["TN"]) == [], "TN passes the work-in-progress name over"
    (root / "work/task/reports/VERIFY_a.md.part").rename(root / "work/task/reports/VERIFY_a.md")
    (root / "work/other/reports/REVIEW_b.md.part").unlink()
    assert found(root, ["WP"]) == []


def test_wp_runs_in_the_full_gate_and_not_among_the_file_checks():
    assert "WP" in closeout.ORDER and "WP" not in closeout.FILE_CHECKS and "WP" not in closeout.EVERY_COMMIT
    assert "WP" in closeout.load_settings(ROOT)["enabled_checks"]


# --- SU: no run of the suite in progress ------------------------------------------------------------------

LIVE = {"start": "2026-01-02T03:04:05", "log": "/x/.claude/state/suite_run.log", "background": True}


def marked(root, data, folder=None):
    path = (folder or root) / ".claude/state/suite_running.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def ended_pid():
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


def test_su_finds_a_live_run_and_passes_without_one(tmp_path, monkeypatch):
    monkeypatch.delenv("RUN_SUITE_PID", raising=False)
    root = project(tmp_path, enabled=["SU"])
    assert found(root) == []
    path = marked(root, dict(LIVE, pid=os.getpid()))
    findings = closeout.run(root)[0]
    assert [f[:3] for f in findings] == [("SU", ".claude/state/suite_running.json", 0)]
    assert findings[0][3].startswith(f"a run of the suite is in progress: process {os.getpid()}, started "
                                     "2026-01-02T03:04:05, its output in /x/.claude/state/suite_run.log. Wait until")
    path.unlink()
    assert found(root) == []


@pytest.mark.skipif(os.name == "nt", reason="on Windows a marker is taken as live")
def test_su_finds_a_stale_marker_with_how_to_clear_it(tmp_path, monkeypatch):
    monkeypatch.delenv("RUN_SUITE_PID", raising=False)
    root = project(tmp_path, enabled=["SU"])
    path = marked(root, dict(LIVE, pid=ended_pid()))
    findings = closeout.run(root)[0]
    assert [f[:3] for f in findings] == [("SU", ".claude/state/suite_running.json", 0)]
    assert findings[0][3].startswith("a stale marker of a suite run: its process no longer runs, so the run (process ")
    assert f"remove the marker ({path})" in findings[0][3]


def test_su_does_not_count_the_run_the_gate_runs_inside(tmp_path, monkeypatch):
    root = project(tmp_path, enabled=["SU"])
    marked(root, dict(LIVE, pid=os.getpid()))
    monkeypatch.setenv("RUN_SUITE_PID", str(os.getpid()))
    findings, read = closeout.run(root)
    assert findings == [] and read["SU"].endswith(", 1 of the run this gate runs inside (RUN_SUITE_PID), not counted")
    monkeypatch.setenv("RUN_SUITE_PID", str(os.getpid() + 1))
    assert found(root) == [("SU", ".claude/state/suite_running.json", 0)], "another run's marker counts"


def test_su_reads_the_marker_of_another_worktree(tmp_path, monkeypatch):
    monkeypatch.delenv("RUN_SUITE_PID", raising=False)
    root = project(tmp_path / "p", enabled=["SU"])
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "start")
    other = tmp_path / "other"
    git(root, "worktree", "add", "-q", "-b", "wip/other", str(other))
    marked(root, dict(LIVE, pid=os.getpid()), folder=other)
    findings = closeout.run(root, only=["SU"])[0]
    assert len(findings) == 1 and f"in progress in the worktree {other.resolve()}: process" in findings[0][3]


def test_su_runs_in_the_full_gate_and_not_among_the_file_checks():
    assert "SU" in closeout.ORDER and "SU" not in closeout.FILE_CHECKS and "SU" not in closeout.EVERY_COMMIT
    assert "SU" in closeout.load_settings(ROOT)["enabled_checks"]


# --- AR: every agent this session launched on a brief has finished --------------------------------------

BRIEF = "work/task/briefs/BRIEF_x.md"


def agent_rows(state, brief=BRIEF, launched="2026-01-01T00:00:00Z"):
    """An agent transcript that tools/relaunch.py reads as `state`: "finished" (its hand-back succeeded),
    "paused" (in auto mode, a turn ended with text) or "running" (a tool call without its result)."""
    rows = [{"type": "user", "message": {"role": "user", "content": f"Carry out the brief `{brief}`. "
                                         "Scratch folder: /tmp/notes_x"}, "timestamp": launched}]
    if state == "finished":
        rows += [{"type": "assistant", "message": {"id": "m1", "stop_reason": "tool_use", "content": [
                     {"type": "tool_use", "id": "h1", "name": "SubagentHandback", "input": {"message": "Done."}}]}},
                 {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "h1", "content": "ok"}]}}]
    elif state == "paused":
        rows += [{"type": "user", "isMeta": True, "message": {"content": "Deliver your report with SubagentHandback."}},
                 {"type": "assistant", "message": {"id": "m1", "stop_reason": "end_turn", "content": [
                     {"type": "text", "text": "The suite runs; I wait for it."}]}}]
    else:
        rows += [{"type": "assistant", "message": {"id": "m1", "stop_reason": "tool_use", "content": [
                     {"type": "tool_use", "id": "b1", "name": "Bash", "input": {"command": "ls"}}]}}]
    return rows


def session(tmp_path, monkeypatch, agents, sid="s1"):
    """A session's transcript and its agents' ({id: (rows, agent type)}) under a home folder of the test's own,
    the layout tools/transcript.py reads; CLAUDE_CODE_SESSION_ID names s1."""
    home = tmp_path / "home"
    folder = home / ".claude" / "projects" / "-p" / sid / "subagents"
    folder.mkdir(parents=True)
    (folder.parent.parent / f"{sid}.jsonl").write_text('{"type": "user", "message": {"content": "Hi"}}\n', encoding="utf-8")
    for name, (rows, kind) in agents.items():
        (folder / f"agent-{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        (folder / f"agent-{name}.meta.json").write_text(json.dumps({"agentType": kind}), encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")


def ar_project(tmp_path):
    return project(tmp_path / "p", {BRIEF: "# Brief\n"}, enabled=["AR"])


@pytest.mark.parametrize("state", ["running", "paused"])
def test_ar_fails_while_an_agent_of_a_brief_has_not_finished(tmp_path, monkeypatch, state):
    root = ar_project(tmp_path)
    session(tmp_path, monkeypatch, {"a1": (agent_rows(state), "opus-xhigh")})
    code, out, err = cli("--root", str(root))
    assert code == 1 and out.splitlines()[1:] == ["GATE: 1 FINDINGS"], out + err
    assert out.startswith(f"AR {BRIEF}:0 an agent of this session launched on this brief has not finished: agent-a1 ({state};")


def written_at(tmp_path, name, stamp):
    """Sets the time an agent transcript of session s1 was last written, an ISO time."""
    path = tmp_path / "home" / ".claude" / "projects" / "-p" / "s1" / "subagents" / f"agent-{name}.jsonl"
    moment = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    os.utime(path, (moment, moment))


def test_ar_passes_an_agent_whose_brief_a_later_agent_finished_and_fails_one_never_relaunched(tmp_path, monkeypatch):
    """Decision 201: an agent stopped (here by the owner, its transcript last written at noon) no longer counts
    once a later agent of the same brief, launched after that, has finished. One never launched again still
    counts, and so does one whose transcript was written after the later launch: it may still run."""
    root = ar_project(tmp_path)
    session(tmp_path, monkeypatch, {"a1": (agent_rows("running"), "opus-xhigh"),
                                    "a2": (agent_rows("finished", launched="2026-01-02T00:00:00Z"), "opus-xhigh")})
    written_at(tmp_path, "a1", "2026-01-01T12:00:00Z")
    assert cli("--root", str(root)) == (0, "GATE: CLEAN\n", "")
    note = closeout.run(root, only=["AR"])[1]["AR"]
    assert note.endswith("; 1 no longer counted: agent-a1, a later agent of its brief, agent-a2, launched "
                         "2026-01-02T00:00:00Z after this agent's transcript was last written, has finished"), note
    written_at(tmp_path, "a1", "2026-01-02T00:00:01Z")
    code, out, err = cli("--root", str(root))
    assert code == 1 and out.startswith(f"AR {BRIEF}:0 an agent of this session launched on this brief has not "
                                        "finished: agent-a1 (running;"), "written after the later launch"
    root = ar_project(tmp_path / "alone")
    session(tmp_path / "alone", monkeypatch, {"a1": (agent_rows("running"), "opus-xhigh")})
    written_at(tmp_path / "alone", "a1", "2026-01-01T12:00:00Z")
    code, out, err = cli("--root", str(root))
    assert code == 1 and "agent-a1 (running;" in out, "never launched again"
    assert 'python3 tools/relaunch.py stopped agent-a1 --words "<the whole of their message or card answer>"' in out


def test_ar_passes_an_agent_whose_stop_the_owner_s_words_recorded(tmp_path, monkeypatch):
    """Decision 201: an agent the owner stopped and whose brief is not run again no longer counts once the stop
    is recorded with the whole of their message or card answer (python3 tools/relaunch.py stopped,
    tests/test_relaunch.py), unless its transcript was written after the record."""
    root = ar_project(tmp_path)
    session(tmp_path, monkeypatch, {"a1": (agent_rows("running"), "opus-xhigh")})
    written_at(tmp_path, "a1", "2026-01-01T12:00:00Z")
    record = root / ".claude/state/agents_stopped.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"s1": {"agent-a1": {"words": "stop it", "recorded": "2026-01-02T00:00:00Z"}},
                                  "s0": {"agent-a9": {"words": "x", "recorded": "2026-01-02T00:00:00Z"}}}),
                      encoding="utf-8")
    assert cli("--root", str(root)) == (0, "GATE: CLEAN\n", "")
    assert closeout.run(root, only=["AR"])[1]["AR"].endswith(
        '; 1 no longer counted: agent-a1, stopped on the owner\'s word, recorded 2026-01-02T00:00:00Z: "stop it"')
    written_at(tmp_path, "a1", "2026-01-02T00:00:05Z")
    assert cli("--root", str(root))[0] == 1, "written after the record: it still runs"
    record.write_text("{not json", encoding="utf-8")
    written_at(tmp_path, "a1", "2026-01-01T12:00:00Z")
    assert cli("--root", str(root))[0] == 1, "a record that cannot be read records no stop"


def test_ar_passes_a_finished_agent(tmp_path, monkeypatch):
    root = ar_project(tmp_path)
    session(tmp_path, monkeypatch, {"a1": (agent_rows("finished"), "opus-xhigh")})
    assert cli("--root", str(root)) == (0, "GATE: CLEAN\n", "")


def test_ar_passes_a_read_only_agent_still_running(tmp_path, monkeypatch):
    root = ar_project(tmp_path)
    session(tmp_path, monkeypatch, {"a1": (agent_rows("running"), "web-fetch")})
    assert cli("--root", str(root)) == (0, "GATE: CLEAN\n", "")


def test_ar_reads_only_the_agents_of_this_projects_briefs(tmp_path, monkeypatch):
    """A brief this project lacks (an agent of another project, or a gate run in a render) is not read."""
    root = ar_project(tmp_path)
    session(tmp_path, monkeypatch, {"a1": (agent_rows("running", "work/task/briefs/BRIEF_elsewhere.md"), "opus-xhigh"),
                                    "a2": (agent_rows("running", str(tmp_path / "other" / BRIEF)), "opus-xhigh")})
    (tmp_path / "other" / BRIEF).parent.mkdir(parents=True)
    (tmp_path / "other" / BRIEF).write_text("# Brief\n", encoding="utf-8")
    assert cli("--root", str(root)) == (0, "GATE: CLEAN\n", "")


def test_ar_without_a_transcript_says_so_in_one_line_and_does_not_fail(tmp_path, monkeypatch):
    root = ar_project(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    assert cli("--root", str(root)) == (0, "GATE: CLEAN\n", "closeout: AR not read: no transcript of session s1: 0 files "
                                       "~/.claude/projects/*/s1.jsonl are found, not one, so its agents were not read\n")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    code, out, err = cli("--root", str(root))
    assert (code, out, err.count("\n")) == (0, "GATE: CLEAN\n", 1) and "no session id is known" in err
    session(tmp_path, monkeypatch, {"a1": ([{"type": "assistant", "message": {"content": "No launch."}}], "opus-xhigh")})
    code, out, err = cli("--root", str(root))
    assert (code, out, err.count("\n")) == (0, "GATE: CLEAN\n", 1) and "holds no launch message" in err


def test_ar_reads_the_session_the_option_names(tmp_path, monkeypatch):
    root = ar_project(tmp_path)
    session(tmp_path, monkeypatch, {"a1": (agent_rows("running"), "opus-xhigh")}, sid="s2")
    assert cli("--root", str(root))[:2] == (0, "GATE: CLEAN\n")
    code, out, _ = cli("--root", str(root), "--session", "s2")
    assert code == 1 and out.startswith(f"AR {BRIEF}:0 ")


def test_ar_runs_in_the_full_gate_and_not_among_the_file_checks():
    assert "AR" in closeout.ORDER and "AR" not in closeout.FILE_CHECKS and "AR" not in closeout.EVERY_COMMIT
    assert "AR" in closeout.load_settings(ROOT)["enabled_checks"]


# --- SF reads what git tracks; the gate reads the default branch and the wip/ worktrees ---------------

FULL = "_src_path: gh:example/base\ndefault_branch: main\ntracking: full\n"
TRACKED_NAMES = ("# Notes\n\n`docs/a.md`, `docs/b.md`, `docs/c.md`, `docs/d.md`, `e.md`.\n\n"
                 "The next step writes to `docs/f.md`.\n")


def test_sf_reads_what_git_tracks(tmp_path):
    """The owner's decision: "Check what git tracks". A file on disk that git does not track hid a fault in a
    session, and a clean copy of the project failed the next."""
    files = {"records/NOTES.md": TRACKED_NAMES, "docs/a.md": "a\n", "docs/b.md": "b\n", "docs/c.md": "c\n",
             "docs/sub/e.md": "e\n", "docs/f.md": "f\n"}
    root = project(tmp_path / "plain", files)
    assert found(root, ["SF"]) == [("SF", "records/NOTES.md", 3)], "not in git: the disk is read"
    root = project(tmp_path / "git", files)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "CLAUDE.md", "records", ".claude", "work", "tools", "docs/a.md")
    git(root, "commit", "-q", "-m", "start")
    git(root, "add", "docs/c.md")
    findings = closeout.run(root, only=["SF"])[0]
    assert [f[3] for f in findings] == [
        "named file exists on disk, but git does not track it: `docs/b.md`; a clean copy of the project lacks it "
        "(stage it, git add, or name a file git holds)",
        "named file does not exist: `docs/d.md`",
        "named file exists on disk, but git does not track it: `e.md`; a clean copy of the project lacks it "
        "(stage it, git add, or name a file git holds)"], "a staged file counts; one still to be written is skipped"
    assert "a file is present when git tracks it and it is on disk" in closeout.run(root, only=["SF"])[1]["SF"]


def test_sf_skips_a_path_git_ignores_and_counts_it(tmp_path):
    """Decision 197, "Skip ignored paths": a path that git's ignore rules match cannot be in the repository by
    design, on disk or not, so SF skips it and counts it as ignored. Not in git, the disk is read as before."""
    files = {"work/task/JOB_task.md": "# Job\n\nThe sample `data/x.csv`, the record `.claude/state/run.json` and "
                                      "`docs/gone.md`.\n",
             ".gitignore": "data/\n.claude/state/\n", ".claude/state/run.json": "{}\n"}
    root = project(tmp_path / "git", files)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    findings, notes = closeout.run(root, only=["SF"])[:2]
    assert [f[3] for f in findings] == ["named file does not exist: `docs/gone.md`"]
    assert "2 ignored" in notes["SF"] and "elsewhere, ignored by git, and names" in notes["SF"]
    root = project(tmp_path / "plain", files)
    assert [f[3] for f in closeout.run(root, only=["SF"])[0]] == [
        "named file does not exist: `data/x.csv`", "named file does not exist: `docs/gone.md`"]


def full_project(tmp_path, files=None, **settings):
    """A project in git with the full tracking, on main: a state file, its history and a session record."""
    base = {".copier-answers.yml": FULL, "records/STATE_HISTORY.md": "# State history\n",
            "records/sessions/SESSION_1.md": "# Session 1\n\nRead `records/RULES.md`.\n"}
    base.update(files or {})
    sf = {"files": ["records/*.md", "records/sessions/*.md", "work/*/JOB_*.md"], "branches": ["main", "wip/*"]}
    sf.update(settings.pop("SF", {}))
    root = project(tmp_path, base, SF=sf, **settings)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    return root


def commit(root, files, message="x"):
    for rel_path, text in files.items():
        (root / rel_path).parent.mkdir(parents=True, exist_ok=True)
        (root / rel_path).write_text(text, encoding="utf-8")
    git(root, "add", *files)
    git(root, "commit", "-q", "-m", message)


BAD_STATE = "# State\n\nNothing here.\n"


def on_wip(tmp_path):
    """The project folder on wip/t, whose copies of the state file and of a session record are stale; main, in the
    worktree main-wt, holds the current ones, and a session record that names a file nowhere."""
    root = full_project(tmp_path / "p", enabled=["SF", "FL", "SZ", "SC", "RS"])
    git(root, "switch", "-q", "-c", "wip/t")
    commit(root, {"records/STATE.md": BAD_STATE, "records/sessions/SESSION_1.md": "# Session 1\n\n`tools/old.py`\n"})
    main = tmp_path / "main-wt"
    git(root, "worktree", "add", "-q", str(main), "main")
    commit(main, {"records/sessions/SESSION_2.md": "# Session 2\n\nRead `tools/none.py`.\n"})
    return root, main


def test_on_a_wip_branch_the_tracking_files_are_read_in_the_default_branch_s_worktree(tmp_path):
    root, main = on_wip(tmp_path)
    code, out, _ = cli("--root", str(root))
    assert out.splitlines() == [
        "SF records/sessions/SESSION_2.md:3 [main] named file does not exist: `tools/none.py`",
        f"# Read: the tracking files (checks FL, SZ, SC, BL, CE, and SF's) read in the worktree of main, {main}",
        "GATE: 1 FINDINGS"], "the stale copies here are not read"
    (main / "records/STATE.md").write_text(BAD_STATE, encoding="utf-8")
    assert ("FL", "records/STATE.md", 3) in found(root)
    assert next(f for f in closeout.run(root)[0] if f[0] == "FL")[3].startswith("[main] the first line under the title")


def test_without_a_worktree_the_default_branch_is_read_by_git(tmp_path, monkeypatch):
    root, main = on_wip(tmp_path)
    git(root, "worktree", "remove", "--force", str(main))
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(closeout.tempfile, "tempdir", str(temp))
    findings, seen = closeout.run(root)
    assert [f[:3] for f in findings] == [("SF", "records/sessions/SESSION_2.md", 3)]
    assert seen["where"] == "the tracking files (checks FL, SZ, SC, BL, CE, and SF's) read from main by git, with no " \
        "worktree of main"
    assert list(temp.iterdir()) == [], "the copy of main is removed"
    git(root, "switch", "-q", "main")   # the state file's last change, on main, changes its first line only
    commit(root, {"records/STATE.md": STATE.replace("2026-01-01", "2026-01-02")}, "only the first line")
    git(root, "switch", "-q", "wip/t")
    sc = [f for f in closeout.run(root)[0] if f[0] == "SC"]
    assert ("SC", "records/STATE.md", 3) in [f[:3] for f in sc] and all(f[3].startswith("[main] ") for f in sc)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "-b", "wip/t", str(root), str(clone)], check=True, capture_output=True)
    assert "read from origin/main by git" in closeout.run(clone)[1]["where"], "main only on origin"
    git(clone, "switch", "-q", "--detach")
    assert "read from origin/main by git" in closeout.run(clone)[1]["where"], "a detached HEAD: a clone at a commit"
    git(clone, "switch", "-q", "wip/t")
    git(clone, "update-ref", "-d", "refs/remotes/origin/main")
    findings, seen = closeout.run(clone)
    assert "read in this folder, whose copies may be stale" in seen["where"] and ("FL", "records/STATE.md", 3) in \
        [f[:3] for f in findings], "no copy of main: this folder's, said to be stale"


def test_a_rebase_under_way_on_the_default_branch_reads_this_folder(tmp_path):
    """A rebase leaves HEAD detached until it ends. On the default branch, the gate still reads this folder, where
    the rebase stopped, not the branch's last commit by git."""
    root = full_project(tmp_path / "p", enabled=["SF", "FL", "SZ", "SC", "RS"])
    git(root, "switch", "-q", "-c", "side")
    commit(root, {"records/STATE.md": STATE.replace("2026-01-01", "2026-01-02")}, "side")
    git(root, "switch", "-q", "main")
    commit(root, {"records/STATE.md": STATE.replace("2026-01-01", "2026-01-03")}, "main")
    stopped = subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org",
                              "rebase", "side"], capture_output=True)
    assert stopped.returncode != 0, "the rebase stops on its conflict"
    (root / "records/STATE.md").write_text(BAD_STATE, encoding="utf-8")   # the conflict resolved, badly
    findings, seen = closeout.run(root)
    assert "where" not in seen and ("FL", "records/STATE.md", 3) in [f[:3] for f in findings]


def test_on_the_default_branch_the_file_checks_also_read_each_wip_worktree(tmp_path):
    root = full_project(tmp_path / "p", enabled=["SF", "FL", "SC", "VN"])
    git(root, "branch", "wip/a")
    git(root, "branch", "wip/b")
    wt = tmp_path / "a-wt"
    git(root, "worktree", "add", "-q", str(wt), "wip/a")
    commit(wt, {"work/task/JOB_task.md": "# Job\n\nRead `tools/none.py` and `records/sessions/SESSION_2.md`.\n",
                "docs/plan_v2.md": "x\n", "records/STATE.md": BAD_STATE})
    commit(root, {"records/sessions/SESSION_2.md": "# Session 2\n"})
    code, out, _ = cli("--root", str(root))
    assert out.splitlines() == [
        "SF work/task/JOB_task.md:3 [wip/a] named file does not exist: `tools/none.py`",
        "VN docs/plan_v2.md:0 [wip/a] " + out.split("VN docs/plan_v2.md:0 [wip/a] ")[1].split("\n")[0],
        f"# Read: the file checks also read the worktree of wip/a, {wt}; its findings start with [wip/a]",
        "# Read: wip/b has no worktree here, so its files were not read (git worktree add <folder> wip/b makes one)",
        "GATE: 2 FINDINGS"], "the session record named is on main; the stale state file there is not read"
    assert closeout.findings_naming("work/task/JOB_task.md", root) == [], "a brief's check reads this folder only"
    (wt / "tools" / "closeout.json").write_text(json.dumps({"enabled_checks": ["SF"], "SF": {"files": []}}),
                                                encoding="utf-8")
    assert found(root) == [], "the worktree's own settings"


BY_GIT = "the tracking files (checks FL, SZ, SC, BL, CE, and SF's) read from main by git, with no worktree of main"


def rebase_stopped(root, onto, *options):
    """git rebase onto `onto`, with the options given, in root: it stops on its conflict."""
    stopped = subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org",
                              "rebase", *options, onto], capture_output=True)
    assert stopped.returncode != 0, "the rebase stops on its conflict"


def test_a_rebase_under_way_on_a_wip_branch_still_reads_the_default_branch_by_git(tmp_path):
    """Mid-rebase on a wip/ branch, the tracking files are read on the default branch, as on the branch itself:
    this folder's stale copies are not read."""
    root = full_project(tmp_path / "p", enabled=["SF", "FL", "SZ", "SC", "RS"])
    git(root, "switch", "-q", "-c", "wip/t")
    commit(root, {"records/NOTES.md": "# Notes\n\nOne.\n"}, "wip")
    git(root, "switch", "-q", "main")
    commit(root, {"records/NOTES.md": "# Notes\n\nTwo.\n"}, "main")
    git(root, "switch", "-q", "wip/t")
    rebase_stopped(root, "main")
    (root / "records/STATE.md").write_text(BAD_STATE, encoding="utf-8")   # this folder's copy, stale
    findings, seen = closeout.run(root)
    assert seen["where"] == BY_GIT and findings == []


def test_a_rebase_by_the_apply_backend_reads_this_folder_and_a_plain_detached_head_the_default_branch(tmp_path):
    """git rebase --apply keeps the branch it replays in rebase-apply/, and is read as the merge backend is. With
    no rebase under way, a detached HEAD still reads the default branch by git."""
    root = full_project(tmp_path / "p", enabled=["SF", "FL", "SZ", "SC", "RS"])
    git(root, "switch", "-q", "-c", "side")
    commit(root, {"records/STATE.md": STATE.replace("2026-01-01", "2026-01-02")}, "side")
    git(root, "switch", "-q", "main")
    commit(root, {"records/STATE.md": STATE.replace("2026-01-01", "2026-01-03")}, "main")
    rebase_stopped(root, "side", "--apply")
    (root / "records/STATE.md").write_text(BAD_STATE, encoding="utf-8")   # the conflict resolved, badly
    findings, seen = closeout.run(root)
    assert "where" not in seen and ("FL", "records/STATE.md", 3) in [f[:3] for f in findings]
    git(root, "rebase", "--abort")
    git(root, "switch", "-q", "--detach")
    (root / "records/STATE.md").write_text(BAD_STATE, encoding="utf-8")   # this folder's copy; main's is read
    findings, seen = closeout.run(root)
    assert seen["where"] == BY_GIT and ("FL", "records/STATE.md", 3) not in [f[:3] for f in findings]
    assert all(f[3].startswith("[main] ") for f in findings), "only main's copies give findings, e.g., its SC"
