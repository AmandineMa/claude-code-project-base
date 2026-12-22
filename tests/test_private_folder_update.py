"""A changed answer private_folder, played as the skill base-update plays it: a project made from
the base, two commits, the base's old version rendered with the old answers, `copier update` with
the new answer, then tools/move_live_files.py.

The run of the job record (work/base-v0.2/JOB_base-v0.2_2.md, entry "Session 9: the second
round's plan") found that the update alone deletes the live files at their old places, writes
blank copies at the new ones and leaves the job folders behind: a line the project had added to
its state file was lost from data/records/STATE.md. Here each live file of the last commit must
reach its new place with its content, the old places must be empty, and Git must see renames.

Run from the template repo root:  python3 -m pytest -q tests/test_private_folder_update.py
Needs copier and git. The template is committed as it stands in a repository of its own
(snapshot_of() of tests/test_render.py), since an update needs the first render's commit.
"""
import pathlib
import subprocess
import sys

import pytest
import yaml

from test_render import ROOT, git, snapshot_of
from test_tool_contracts import TEMPLATE, label

LOST = "- A line the project added to its state file."
JOB = "# Job x\n\n## The owner's words\n\nDo x.\n"
CASES = [("", "data"), ("data", ""), ("data", "private")]


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    return snapshot_of(ROOT, tmp_path_factory.mktemp("tpl") / "base")


def at(folder, rel):
    return f"{folder}/{rel}" if folder else rel


def head_files(dest):
    """{path: bytes} of every file of the last commit."""
    names = git(dest, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
    return {n: subprocess.run(["git", "show", f"HEAD:{n}"], cwd=dest, check=True, capture_output=True).stdout
            for n in names}


def live(path, old):
    """True for a live file of the test's project at its old place: the work folder, the records
    folder but the rules file, or anything inside a private folder."""
    if old:
        return path.startswith(f"{old}/")
    return path.startswith("work/") or (path.startswith("records/") and path != "records/RULES.md")


@pytest.mark.parametrize("old,new", CASES)
def test_a_changed_private_folder_keeps_every_live_file(tmp_path, snapshot, old, new):
    dest = tmp_path / "proj"
    subprocess.run(["copier", "copy", "--vcs-ref", "HEAD", "--defaults", "--quiet", "-d", "project_name=demo",
                    "-d", f"private_folder={old}", str(snapshot), str(dest)], check=True)
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", "new project")
    state = dest / at(old, "records/STATE.md")
    state.write_text(state.read_text(encoding="utf-8") + f"\n{LOST}\n", encoding="utf-8")
    for rel, text in (("work/x/JOB_x.md", JOB), ("records/sessions/SESSION_2026-01-01.md", "# Session\n")):
        (dest / at(old, rel)).parent.mkdir(parents=True, exist_ok=True)
        (dest / at(old, rel)).write_text(text, encoding="utf-8")
    if old:
        (dest / old / "applications").mkdir()
        (dest / old / "applications/letter.md").write_text("# A letter\n", encoding="utf-8")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", "work")
    before = {p: data for p, data in head_files(dest).items() if live(p, old)}

    # The skill base-update: the base's old version with the old answers, then the update.
    answers = yaml.safe_load(git(dest, "show", "HEAD:.copier-answers.yml"))
    (tmp_path / "answers-old.yml").write_text(git(dest, "show", "HEAD:.copier-answers.yml"), encoding="utf-8")
    base_old = tmp_path / "base-old"
    subprocess.run(["copier", "copy", "--quiet", "--defaults", "--vcs-ref", str(answers["_commit"]), "--data-file",
                    str(tmp_path / "answers-old.yml"), answers["_src_path"], str(base_old)], check=True)
    subprocess.run(["copier", "update", "--skip-answered", "--defaults", "--conflict", "inline", "--quiet",
                    "--vcs-ref", "HEAD", "--data", f"private_folder={new}"], cwd=dest, check=True)
    assert LOST not in (dest / at(new, "records/STATE.md")).read_text(encoding="utf-8"), (
        "the update alone kept the project's line: the premise of tools/move_live_files.py no longer holds")

    r = subprocess.run([sys.executable, "tools/move_live_files.py", "--base-old", str(base_old)], cwd=dest,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert LOST in (dest / at(new, "records/STATE.md")).read_text(encoding="utf-8"), "the project's line is lost"
    stays = [p for p in before if old and not new and p.startswith(f"{old}/applications/")]
    merged_list = f"{old}/code_allow.txt" if old and not new else None   # its words go to tools/code_allow.txt
    renames = set(git(dest, "status", "--porcelain").splitlines())
    for path, data in before.items():
        if path in stays:
            assert (dest / path).read_bytes() == data, path
            continue
        if path == merged_list:
            assert not (dest / path).exists() and f"D  {path}" in renames, path
            continue
        inner = path[len(old) + 1:] if old else path
        target = at(new, inner)
        assert (dest / target).read_bytes() == data, f"{target} does not hold the project's {path}"
        assert not (dest / path).exists(), f"{path} is left at its old place"
        assert f"R  {path} -> {target}" in renames, (path, sorted(renames))
    if not old:
        assert not (dest / "work").exists() and sorted(p.name for p in (dest / "records").iterdir()) == ["RULES.md"]
    r = subprocess.run([sys.executable, "tools/backlog.py", "check"], cwd=dest, capture_output=True, text=True)
    assert r.returncode == 0, "the to-do table's tool does not find the moved table:\n" + r.stdout + r.stderr


def test_each_live_file_the_base_writes_is_kept_or_merged():
    """The tool keeps the project's copy of a live file the base writes, since copier.yml lists it
    under _skip_if_exists, or merges it with the base's change, as a file of the pipeline
    (move_live_files.places()). A new live file of the base must be one of the two."""
    sys.path.insert(0, str(ROOT / "tools"))   # the root's copy, which scripts/sync_base_pipeline.py renders
    import move_live_files
    config = yaml.safe_load((ROOT / "copier.yml").read_text(encoding="utf-8"))
    skipped = {s.replace("{{ private_prefix }}", "") for s in config["_skip_if_exists"]}
    pipeline = move_live_files.places().pipeline
    prefixed = sorted(label(p) for p in TEMPLATE.rglob("*") if p.is_file() and "{{ private_prefix }}" in
                      p.relative_to(TEMPLATE).as_posix())
    assert prefixed
    neither = [rel for rel in prefixed if rel not in skipped and rel not in pipeline]
    assert neither == [], ("a live file the base writes that tools/move_live_files.py neither keeps (copier.yml, "
                           f"_skip_if_exists) nor merges (places().pipeline): {neither}")
