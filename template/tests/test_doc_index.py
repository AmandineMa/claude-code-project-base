"""Tests of tools/doc_index.py, the table of current documents in work/README.md, and of the
gate's check IX that runs it. Each rule gets a failing and a passing case on a small project
in a temporary folder; the code is this project's, the data the temporary folder's."""
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "doc_index.py"
sys.path.insert(0, str(ROOT / "tools"))

import closeout  # noqa: E402
import doc_index  # noqa: E402

README = ("# Work\n\nText before.\n\n<!-- doc-index:start -->\n| Document | Version | What it is | Last check |\n"
          "|---|---|---|---|\n<!-- doc-index:end -->\n\nText after.\n")
GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]


def project(tmp_path, files=None, readme=README):
    if readme is not None:
        (tmp_path / "work").mkdir(parents=True, exist_ok=True)
        (tmp_path / "work" / "README.md").write_text(readme, encoding="utf-8")
    for rel, text in (files or {}).items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
    return tmp_path


def cli(root, *args):
    r = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def rows(root):
    return doc_index.table(root)[len(doc_index.HEADER):]


def set_time(root, rel, t):
    os.utime(root / rel, (t, t))


# --- a fresh project --------------------------------------------------------------------------------

def test_a_fresh_project_has_an_empty_table_and_passes(tmp_path):
    root = project(tmp_path)
    assert doc_index.table(root) == doc_index.HEADER
    assert cli(root, "--check")[0] == 0
    assert doc_index.problems(root) == ([], 0)


def test_this_projects_index_is_current(monkeypatch):
    monkeypatch.delenv("PROJECT_PATHS_PRIVATE")   # this project's own layout, private folder included
    if any(p.is_dir() for p in (ROOT / doc_index.paths.work()).glob("*")):
        pytest.skip("the project has task folders: the gate's check IX reads its index when a report is filed "
                    "(tools/file_report.py) and at a close")
    assert doc_index.problems(ROOT)[0] == []


def test_the_index_is_read_at_each_filing():
    """What the skip above relies on: IX is one of the file checks tools/file_report.py runs."""
    assert "IX" in closeout.FILE_CHECKS


@pytest.mark.parametrize("readme", [
    "# Work\n\nNo markers.\n",
    "<!-- doc-index:end -->\n<!-- doc-index:start -->\n",
    "<!-- doc-index:start -->\n<!-- doc-index:start -->\n<!-- doc-index:end -->\n",
])
def test_missing_or_misplaced_markers_are_an_error(tmp_path, readme):
    root = project(tmp_path, readme=readme)
    code, _, err = cli(root, "--check")
    assert code == 2 and "doc-index:start" in err
    assert cli(root)[0] == 2
    assert len(doc_index.problems(root)[0]) == 1


def test_a_missing_index_is_an_error(tmp_path):
    root = project(tmp_path, readme=None)
    assert cli(root, "--check")[0] == 2
    assert doc_index.problems(root)[0] == [(0, "the index file is missing")]


# --- what counts as a current document ------------------------------------------------------------

def test_records_and_workings_are_not_documents(tmp_path):
    root = project(tmp_path, {
        "work/t/JOB_t.md": "# Job\n", "work/t/JOB_t_2.md": "# Job 2\n", "work/t/PLAN_t.json": "{}",
        "work/t/briefs/BRIEF_a.md": "# Brief\n", "work/t/reports/VERIFY_a.md": "# Report\n",
        "work/t/cards/CARD_a.json": "{}", "work/t/scripts/edit.py": "print(1)\n",
        "work/t/.hidden.md": "# Hidden\n", "work/t/__pycache__/x.pyc": b"\0",
        "work/loose.md": "# In no task\n",
    })
    assert rows(root) == []


def test_every_other_file_of_a_task_is_a_document(tmp_path):
    root = project(tmp_path, {
        "work/t/summary.md": "# Summary\n", "work/t/data/table.csv": "a,b\n",
        "work/t/drafts/reports/plan.md": "# A plan in a folder named reports, deeper down\n",
    })
    assert [r.split("|")[1].strip() for r in rows(root)] == [
        "`work/t/data/table.csv`", "`work/t/drafts/reports/plan.md`", "`work/t/summary.md`"]


def test_files_git_ignores_are_not_documents(tmp_path):
    root = project(tmp_path, {"work/t/summary.md": "# Summary\n", "work/t/scratch.md": "# Scratch\n",
                              ".gitignore": "scratch.md\n"})
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    assert [r.split("|")[1].strip() for r in rows(root)] == ["`work/t/summary.md`"]


# --- the version, read from the file --------------------------------------------------------------

@pytest.mark.parametrize("text,want", [
    ("---\nversion: 0.2\ntitle: A plan\n---\n# Plan\n", "0.2"),
    ("---\nversion: \"1.4\"\n---\n# Plan\n", "1.4"),
    ("# Rules in force (version 9, 2026-01-01)\n", "9"),
    ("# Proposal\n\nVersion 0.3, 2026-12-05.\n", "0.3"),
    ("# Proposal\n\n**Version:** 1.2\n", "1.2"),
    ("% Version 2\n\\title{A paper}\n", "2"),
    ("# Proposal\n\nThe API, version 2, is used.\n", "no version"),
    ("# Proposal\n" + "text\n" * 45 + "Version 4\n", "no version"),
    ("# Proposal\n\nVersion: draft\n", "no version"),
    ("# Proposal\n\nNo number here.\n", "no version"),
])
def test_the_version_is_read_from_the_file(tmp_path, text, want):
    root = project(tmp_path, {"work/t/doc.md": text})
    assert rows(root)[0].split(" | ")[1] == want


def test_a_binary_file_has_no_version_and_no_heading(tmp_path):
    root = project(tmp_path, {"work/t/figure.pdf": b"%PDF-1.4\n\xff\xfe\x00binary"})
    assert rows(root)[0].split(" | ")[1:3] == ["no version", "no heading"]


@pytest.mark.parametrize("text,want", [
    ("---\ndescription: What the plan is for\ntitle: Plan\n---\n# Heading\n", "What the plan is for"),
    ("---\ntitle: The plan\n---\nText\n", "The plan"),
    ("```\n# not a heading\n```\n## The real heading ##\n", "The real heading"),
    ("\\documentclass{article}\n\\title{A paper}\n", "A paper"),
    ("<html><title>A page</title></html>\n", "A page"),
    ("# A | B\n", "A \\| B"),
    ("Just text.\n", "no heading"),
])
def test_what_it_is_comes_from_front_matter_or_the_first_heading(tmp_path, text, want):
    root = project(tmp_path, {"work/t/doc.md": text})
    assert rows(root)[0].split(" | ")[2] == want


# --- the last check ---------------------------------------------------------------------------------

def test_a_report_naming_the_document_and_not_older_is_its_last_check(tmp_path):
    root = project(tmp_path, {"work/t/summary.md": "# Summary\n",
                              "work/t/reports/VERIFY_summary.md": "Checked `summary.md`.\n",
                              "work/t/reports/BUILD_summary.md": "Built `summary.md`.\n",
                              "work/t/reports/VERIFY_other.md": "Checked `old_summary.md`.\n"})
    set_time(root, "work/t/summary.md", 1000)
    set_time(root, "work/t/reports/BUILD_summary.md", 3000)
    set_time(root, "work/t/reports/VERIFY_other.md", 3000)
    set_time(root, "work/t/reports/VERIFY_summary.md", 2000)
    assert rows(root)[0].endswith("| `work/t/reports/VERIFY_summary.md` |")
    set_time(root, "work/t/summary.md", 2500)  # changed after its check
    assert rows(root)[0].endswith("| not checked since its last change |")


def test_the_last_check_follows_git_commits(tmp_path):
    root = project(tmp_path, {"work/t/summary.md": "# Summary\n",
                              "work/t/reports/VERIFY_summary.md": "Checked `summary.md`.\n"})
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run([*GIT, "-C", str(root), "add", "-A"], check=True)
    subprocess.run([*GIT, "-C", str(root), "commit", "-q", "-m", "one"], check=True)
    set_time(root, "work/t/summary.md", 1)  # a commit, not a file's time, dates a committed file
    assert rows(root)[0].endswith("| `work/t/reports/VERIFY_summary.md` |")
    (root / "work/t/summary.md").write_text("# Summary, changed\n", encoding="utf-8")
    assert rows(root)[0].endswith("| not checked since its last change |")


# --- writing and checking ---------------------------------------------------------------------------

def test_write_then_check_and_only_the_table_changes(tmp_path):
    root = project(tmp_path, {"work/t/summary.md": "# Summary\n\nVersion 1.0\n"})
    code, out, _ = cli(root, "--check")
    assert code == 1 and "+| `work/t/summary.md` | 1.0 | Summary |" in out
    assert (root / "work/README.md").read_text(encoding="utf-8") == README, "--check writes nothing"
    assert cli(root)[0] == 0
    text = (root / "work/README.md").read_text(encoding="utf-8")
    assert text.startswith("# Work\n\nText before.\n\n<!-- doc-index:start -->\n")
    assert text.endswith("<!-- doc-index:end -->\n\nText after.\n")
    assert "| `work/t/summary.md` | 1.0 | Summary | not checked since its last change |" in text
    assert cli(root, "--check")[0] == 0
    stamp = (root / "work/README.md").stat().st_mtime_ns
    assert cli(root)[0] == 0 and (root / "work/README.md").stat().st_mtime_ns == stamp, "a current table is not rewritten"


def test_the_gate_check_ix(tmp_path):
    root = project(tmp_path, {"tools/closeout.json": '{"enabled_checks": ["IX"], "IX": {"file": "work/README.md"}}'})
    assert closeout.run(root)[0] == []
    (root / "work/t").mkdir()
    (root / "work/t/summary.md").write_text("# Summary\n", encoding="utf-8")
    assert [f[:3] for f in closeout.run(root)[0]] == [("IX", "work/README.md", 5)]
    assert cli(root)[0] == 0
    assert closeout.run(root)[0] == []
    (root / "work/README.md").write_text("# Work\n", encoding="utf-8")
    assert [f[:3] for f in closeout.run(root)[0]] == [("IX", "work/README.md", 0)]


def test_with_a_private_folder_the_index_lists_its_work_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    root = project(tmp_path, {"work/t/public.md": "# Public\n", "data/work/t/summary.md": "# Summary\n",
                              "data/work/t/JOB_t.md": "# Job\n", "data/work/README.md": README})
    assert [r.split("|")[1].strip() for r in rows(root)] == ["`data/work/t/summary.md`"]
    assert doc_index.problems(root)[0] != []                 # the private index lacks the summary's row
    assert cli(root)[0] == 0 and "`data/work/t/summary.md`" in (root / "data/work/README.md").read_text(encoding="utf-8")
    assert "summary.md" not in (root / "work/README.md").read_text(encoding="utf-8")
    assert cli(root, "--check")[0] == 0


def test_a_report_under_its_work_in_progress_name_is_no_check(tmp_path):
    root = project(tmp_path, {"work/t/summary.md": "# Summary\n",
                              "work/t/reports/VERIFY_summary.md.part": "Checking `summary.md`.\n"})
    set_time(root, "work/t/summary.md", 1000)
    set_time(root, "work/t/reports/VERIFY_summary.md.part", 2000)
    assert rows(root)[0].endswith("| not checked since its last change |")
    (root / "work/t/reports/VERIFY_summary.md.part").rename(root / "work/t/reports/VERIFY_summary.md")
    assert rows(root)[0].endswith("| `work/t/reports/VERIFY_summary.md` |")
