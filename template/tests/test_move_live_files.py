"""Tests of tools/move_live_files.py on projects of the test's own, in a temporary folder.

Each test commits a small project, then plays the part of `copier update` with a new answer
private_folder (update() below): the new folder in tools/project_paths.py, each live file the
base writes deleted at its old place and written blank at its new one, the project's own files
left where they were. The tool then runs as the skill base-update runs it."""
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import move_live_files as mlf  # noqa: E402
import project_paths  # noqa: E402

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test", "-c", "init.defaultBranch=main"]
LOST = "- A line the project added to its state file.\n"
ROW = "| x | the project's job x |\n"
README = "# The work folder\n\n| Task | What it is |\n|---|---|\n"
BLANK = {
    "records/STATE.md": "# State of record\n\nRecord state: 2026-01-01 - New project.\n",
    "records/BACKLOG.json": '{"rows": []}\n',
    "records/sessions/README.md": "# Session records\n",
    "work/README.md": README,
}


def git(root, *args):
    return subprocess.run([*GIT, *args], cwd=root, check=True, capture_output=True, text=True).stdout


def put(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def at(folder, rel):
    return f"{folder}/{rel}" if folder else rel


def project(root, private, extra=None, blank=None):
    """A committed project with the private folder `private`: the base's files, the live files the
    base writes (with the project's line in the state file and its row in the work index), and the
    project's own job record and session record. `extra` adds files by their path from the root."""
    blank = dict(BLANK if blank is None else blank)
    put(root, "tools/project_paths.py", f'PRIVATE = "{private}"\n')
    put(root, "tools/code_allow.txt", "# The base's list.\nOK  a plain word\n")
    put(root, "records/RULES.md", "# The rules\n")
    put(root, "README.md", "# The public project\n")
    for rel, text in blank.items():
        put(root, at(private, rel), text)
    if "records/STATE.md" in blank:
        put(root, at(private, "records/STATE.md"), blank["records/STATE.md"] + LOST)
    if "work/README.md" in blank:
        put(root, at(private, "work/README.md"), blank["work/README.md"] + ROW)
    put(root, at(private, "work/x/JOB_x.md"), "# Job x\n\n## The owner's words\n\nDo x.\n")
    put(root, at(private, "records/sessions/SESSION_2026-01-01.md"), "# Session\n")
    for rel, text in (extra or {}).items():
        put(root, rel, text)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "the project")
    return root


def update(root, old, new, rendered=None, dropped=(), changed=None):
    """What `copier update -d private_folder=<new>` does: the new answer, each file the base writes
    (`rendered`, by its place inside the folder) deleted at the old place and written blank at the
    new one (`changed` gives a new copy that differs), and the files of an option switched off
    (`dropped`) deleted with no new copy."""
    put(root, "tools/project_paths.py", f'PRIVATE = "{new}"\n')
    for rel, text in dict(BLANK if rendered is None else rendered).items():
        (root / at(old, rel)).unlink()
        put(root, at(new, rel), (changed or {}).get(rel, text))
    for rel in dropped:
        (root / at(old, rel)).unlink()


def base_old(tmp_path, old, files=None):
    """The base's old version rendered with the old answers: the blank copies at the old places."""
    folder = tmp_path / "base-old"
    for rel, text in dict(BLANK if files is None else files).items():
        put(folder, at(old, rel), text)
    return folder


def move(root, *args):
    return mlf.main(["--root", str(root), *args])


def status(root):
    return git(root, "status", "--porcelain").splitlines()


def text(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def test_no_folder_to_data_moves_each_live_file_with_its_content(tmp_path, capsys):
    """The coordinator's run of the job record: a project with no private folder, then data. The
    line the project added to its state file reaches data/records/STATE.md; the job folder and the
    session record move; the root's rules file and its own TODO.md (full tracking) stay."""
    root = project(tmp_path / "proj", "", extra={"TODO.md": "# The public project's to-do\n"})
    update(root, "", "data")
    code = move(root, "--base-old", str(base_old(tmp_path, "")))
    out = capsys.readouterr().out
    assert code == 0, out
    assert LOST in text(root, "data/records/STATE.md"), "the project's line is lost"
    assert ROW in text(root, "data/work/README.md")
    assert text(root, "data/work/x/JOB_x.md").startswith("# Job x")
    assert (root / "data/records/sessions/SESSION_2026-01-01.md").is_file()
    assert not (root / "work").exists(), "the old work folder is left"
    assert sorted(p.name for p in (root / "records").iterdir()) == ["RULES.md"]
    assert text(root, "TODO.md").startswith("# The public project's to-do"), "the project's own TODO.md moved"
    renames = {line for line in status(root) if line.startswith("R  ")}
    for rel in ("records/STATE.md", "records/BACKLOG.json", "records/sessions/README.md",
                "records/sessions/SESSION_2026-01-01.md", "work/README.md", "work/x/JOB_x.md"):
        assert f"R  {rel} -> data/{rel}" in renames, (rel, status(root))
    assert "TODO.md" in out and "Stays where it is" in out


def test_the_update_alone_loses_the_line(tmp_path):
    """The update alone, with no tool: the planted fault of the run, the project's line lost."""
    root = project(tmp_path / "proj", "")
    update(root, "", "data")
    assert LOST not in text(root, "data/records/STATE.md")


def test_data_to_no_folder_moves_the_live_files_out_and_keeps_the_rest(tmp_path, capsys):
    """The folder given up: the live files go to the root; the folder's other data stays, listed;
    the words of its allow list join tools/code_allow.txt."""
    root = project(tmp_path / "proj", "data", extra={
        "data/code_allow.txt": "# Private words.\nOK  a plain word\nACME  the client's name\n",
        "data/applications/letter.md": "# A letter\n"})
    update(root, "data", "", dropped=("code_allow.txt",))   # the base writes no allow list at the root
    code = move(root, "--base-old", str(base_old(tmp_path, "data")))
    out = capsys.readouterr().out
    assert code == 0, out
    assert LOST in text(root, "records/STATE.md") and ROW in text(root, "work/README.md")
    assert (root / "work/x/JOB_x.md").is_file()
    assert (root / "data/applications/letter.md").is_file() and "data/applications/letter.md" in out
    assert not (root / "data/records").exists() and not (root / "data/work").exists()
    allow = text(root, "tools/code_allow.txt")
    assert allow.count("ACME  the client's name") == 1 and allow.count("OK  a plain word") == 1
    assert "D  data/code_allow.txt" in status(root)
    assert "R  data/work/x/JOB_x.md -> work/x/JOB_x.md" in status(root)


def test_one_folder_to_another_moves_the_whole_folder(tmp_path):
    root = project(tmp_path / "proj", "data", extra={"data/applications/letter.md": "# A letter\n"})
    update(root, "data", "private")
    code = move(root, "--base-old", str(base_old(tmp_path, "data")))
    assert code == 0
    assert LOST in text(root, "private/records/STATE.md")
    assert (root / "private/applications/letter.md").is_file() and not (root / "data").exists()
    assert "R  data/applications/letter.md -> private/applications/letter.md" in status(root)


def test_a_file_whose_option_went_off_stays_deleted(tmp_path, capsys):
    """Principles switched off in the same update: the register is not brought back."""
    root = project(tmp_path / "proj", "", extra={"records/PRINCIPLES.md": "# Principles\n"})
    update(root, "", "data", dropped=("records/PRINCIPLES.md",))
    code = move(root, "--base-old", str(base_old(tmp_path, "")))
    assert code == 0
    assert not (root / "data/records/PRINCIPLES.md").exists() and not (root / "records/PRINCIPLES.md").exists()
    assert "records/PRINCIPLES.md" in capsys.readouterr().out


def test_a_file_of_the_pipeline_is_merged_with_the_bases_change(tmp_path):
    """The base changed the work index in the same update: its change and the project's row both stay."""
    root = project(tmp_path / "proj", "")
    new_readme = README.replace("# The work folder", "# The work folder, one folder per task")
    update(root, "", "data", changed={"work/README.md": new_readme})
    code = move(root, "--base-old", str(base_old(tmp_path, "")))
    assert code == 0
    merged = text(root, "data/work/README.md")
    assert "one folder per task" in merged and ROW in merged


def test_a_conflict_leaves_copiers_markers_and_exits_3(tmp_path, capsys):
    root = project(tmp_path / "proj", "")
    update(root, "", "data", changed={"work/README.md": README + "| y | the base's own line |\n"})
    code = move(root, "--base-old", str(base_old(tmp_path, "")))
    assert code == 3, capsys.readouterr().out
    merged = text(root, "data/work/README.md")
    assert "<<<<<<< before updating" in merged and ">>>>>>> after updating" in merged
    assert "?? data/work/README.md" in status(root), "a file with conflicts is not staged"
    assert "D  work/README.md" in status(root)
    assert move(root, "--base-old", str(base_old(tmp_path, ""))) == 3, "a second run left the markers"
    assert text(root, "data/work/README.md") == merged


def test_a_second_run_changes_nothing(tmp_path, capsys):
    root = project(tmp_path / "proj", "")
    update(root, "", "data")
    assert move(root, "--base-old", str(base_old(tmp_path, ""))) == 0
    before = (status(root), text(root, "data/records/STATE.md"))
    capsys.readouterr()
    code = move(root, "--base-old", str(base_old(tmp_path, "")))
    assert code == 0
    assert (status(root), text(root, "data/records/STATE.md")) == before
    assert "Already in place" in capsys.readouterr().out


def test_the_same_folder_moves_nothing(tmp_path, capsys):
    root = project(tmp_path / "proj", "data")
    code = move(root)
    assert code == 0 and "nothing to move" in capsys.readouterr().out
    assert status(root) == []


def unchanged(root, before):
    assert status(root) == before, "the tool wrote something before it refused"


def test_it_refuses_to_overwrite_a_file_of_the_last_commit(tmp_path, capsys):
    """Light tracking, the folder given up: the root already holds the public project's TODO.md."""
    blank = {**BLANK, "TODO.md": "# To-do\n\nNext, first: setup.\n"}
    root = project(tmp_path / "proj", "data", blank=blank, extra={"TODO.md": "# The public project's to-do\n"})
    update(root, "data", "", rendered={k: v for k, v in blank.items() if k != "TODO.md"})
    (root / "data/TODO.md").unlink()             # the base's to-do file at the old place goes
    before = status(root)
    code = move(root, "--base-old", str(base_old(tmp_path, "data", blank)))
    assert code == 1
    assert "TODO.md is already a file of the last commit" in capsys.readouterr().out
    unchanged(root, before)


def test_it_refuses_a_changed_file_of_the_pipeline_without_the_old_render(tmp_path, capsys):
    root = project(tmp_path / "proj", "")
    update(root, "", "data")
    before = status(root)
    code = move(root)
    assert code == 1
    assert "--base-old" in capsys.readouterr().out
    unchanged(root, before)
    assert LOST not in text(root, "data/records/STATE.md")


def test_it_refuses_a_new_place_that_git_ignores(tmp_path, capsys):
    root = project(tmp_path / "proj", "", extra={".gitignore": "data/\n"})
    update(root, "", "data")
    before = status(root)
    code = move(root, "--base-old", str(base_old(tmp_path, "")))
    assert code == 1
    assert "Git ignores data/" in capsys.readouterr().out
    unchanged(root, before)


def test_it_refuses_a_submodule_among_the_live_files(tmp_path, capsys):
    root = project(tmp_path / "proj", "")
    head = git(root, "rev-parse", "HEAD").strip()
    git(root, "update-index", "--add", "--cacheinfo", f"160000,{head},work/vendored")
    git(root, "commit", "-q", "-m", "a submodule")
    update(root, "", "data")
    code = move(root, "--base-old", str(base_old(tmp_path, "")))
    assert code == 1
    assert "work/vendored is a submodule" in capsys.readouterr().out


@pytest.mark.parametrize("case", ["not a repository", "no such commit", "a bad folder name"])
def test_usage_errors(tmp_path, case):
    if case == "not a repository":
        (tmp_path / "plain").mkdir()
        code = move(tmp_path / "plain")
    else:
        root = project(tmp_path / "proj", "")
        if case == "no such commit":
            code = move(root, "--from", "no-such-branch")
        else:
            put(root, "tools/project_paths.py", 'PRIVATE = "two/folders"\n')
            code = move(root)
    assert code == 2


def test_the_places_come_from_project_paths(monkeypatch):
    """The live places are those of tools/project_paths.py, read inside the folder, whatever the
    folder; each path its names() gives lies under one of them."""
    seen = []
    for folder in ("", "data"):
        monkeypatch.setenv("PROJECT_PATHS_PRIVATE", folder)
        where = mlf.places()
        seen.append(where)
        for name, path in project_paths.names().items():
            inner = path[len(folder) + 1:] if folder else path
            assert any(mlf.under(inner, place) for place in (where.work, where.records, where.todo)), (name, path)
    assert seen[0] == seen[1]


def test_private_at_reads_the_folder_of_a_commit(tmp_path):
    root = project(tmp_path / "proj", "data")
    head = git(root, "rev-parse", "HEAD").strip()
    assert mlf.private_at(root, head) == "data"
    os.remove(root / "tools/project_paths.py")
    git(root, "commit", "-q", "-am", "no paths file")
    assert mlf.private_at(root, git(root, "rev-parse", "HEAD").strip()) == ""
