"""Tests of tools/export_public.py on a private repository of the test's own, in a temporary
folder: two commits with a private folder data/, and a public repository cloned from an empty
bare one, so that a push would show there. A copy of a private file outside the folder is
planted where a test needs it: the privacy check refuses it."""
import json
import pathlib
import random
import string
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import export_public as mpc  # noqa: E402
import privacy_check  # noqa: E402

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test", "-c", "init.defaultBranch=main"]
SECRET = "Application to the firm, with the owner's address.\n"


def git(root, *args):
    return subprocess.run([*GIT, *args], cwd=root, check=True, capture_output=True, text=True).stdout


def put(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def private(tmp_path, monkeypatch):
    """The private repository: the folder data/ in both commits, and public files outside it."""
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "test")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "test@example.invalid")
    root = tmp_path / "private"
    put(root, "tools/project_paths.py", 'PRIVATE = "data"\n')
    put(root, ".copier-answers.yml", "default_branch: main\nprivate_folder: data\n")
    put(root, "README.md", "# The method\n")
    put(root, "data/work/apply/JOB_apply.md", "# Job\n")
    put(root, "data/applications/letter.md", SECRET)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    put(root, "data/records/STATE.md", "# State\n")
    put(root, "notes/plan.md", "# Plan\n")
    put(root, "tools/run.sh", "#!/bin/sh\necho run\n")
    (root / "tools/run.sh").chmod(0o755)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "second")
    return root


@pytest.fixture
def public(tmp_path):
    """A clone of an empty bare repository: the public repository's working copy."""
    bare = tmp_path / "public.git"
    git(tmp_path, "init", "-q", "--bare", str(bare))
    git(tmp_path, "clone", "-q", str(bare), str(tmp_path / "public"))
    return tmp_path / "public"


def copy(private, public, *args):
    return mpc.main([str(public), "--root", str(private), *args])


def files_of(repo, rev="HEAD"):
    return set(git(repo, "ls-tree", "-r", "--name-only", rev).split())


def history(repo):
    return set(git(repo, "rev-list", "--all").split())


def test_the_copy_holds_no_private_file_and_no_private_commit(private, public, capsys):
    code = copy(private, public)
    out = capsys.readouterr().out
    assert code == 0, out
    published = files_of(public)
    assert not [p for p in published if p.startswith("data/")], "a file of the private folder is published"
    assert {"README.md", "tools/project_paths.py", ".copier-answers.yml", "tools/run.sh"} <= published
    assert not history(public) & history(private), "a commit of the private history is in the public one"
    assert git(public, "rev-list", "--count", "HEAD").strip() == "1"
    assert git(public, "log", "-1", "--format=%s").strip() == f"Public copy of {git(private, 'rev-parse', 'HEAD')[:12]}"
    assert (public / "tools/run.sh").stat().st_mode & 0o111, "the mode is lost"
    assert f"git -C {public.resolve()} push origin main" in out
    assert git(public.parent / "public.git", "for-each-ref").strip() == "", "the tool pushed"


def commit_all(root, message):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


def test_a_private_line_copied_outside_the_folder_is_refused(private, public, capsys):
    """The privacy check runs on the files to publish before anything is written."""
    put(private, "notes/letter_copy.md", SECRET)
    commit_all(private, "a copy")
    code = copy(private, public)
    out = capsys.readouterr().out
    assert code == 1, out
    assert "PL notes/letter_copy.md:1 repeats a line of data/applications/letter.md:1: " in out
    assert SECRET.strip() not in out, "the refusal printed the private line in full"
    assert "Refused, nothing written: the privacy check (tools/privacy_check.py) found 1 finding" in out
    assert [p.name for p in public.iterdir()] == [".git"], "the tool wrote before it refused"


def test_an_address_or_a_key_in_a_file_to_publish_is_refused(private, public, capsys):
    address = "@".join(["jo.sample", "mailbox.fr"])
    token = "gh" + "p_" + "".join(random.Random(3).choice(string.ascii_letters + string.digits) for _ in range(36))
    put(private, "CONTACT.md", f"Write to {address}.\n")
    put(private, "deploy.sh", f"TOKEN={token}\n")
    commit_all(private, "contacts")
    code = copy(private, public)
    out = capsys.readouterr().out
    assert code == 1, out
    assert "EM CONTACT.md:1 holds an email address" in out and "KY deploy.sh:1 holds what looks like" in out
    assert address not in out and token not in out


@pytest.mark.parametrize("kind,mark", [("scratch path", "SP"), ("home path", "HM"), ("phone", "PH"), ("commit", "CI")])
def test_a_path_a_number_or_a_commit_id_in_a_file_to_publish_is_refused(private, public, capsys, kind, mark):
    """The four kinds of the check that read a value, not a line: each refuses the copy, as the others do."""
    value = {"scratch path": "/".join(["", "tmp", "claude-0", "s", "1029" + "38475610"]),
             "home path": "/".join(["", "home", "jo.sample"]),
             "phone": " ".join(["+33", "6", "12", "34", "56", "78"]),
             "commit": git(private, "rev-parse", "HEAD")[:7]}[kind]
    put(private, "NOTES.md", f"Made at {value}.\n")
    commit_all(private, "notes")
    code = copy(private, public)
    out = capsys.readouterr().out
    assert code == 1, out
    assert f"{mark} NOTES.md:1 holds " in out and "Refused, nothing written: the privacy check" in out
    assert value not in out
    assert [p.name for p in public.iterdir()] == [".git"], "the tool wrote before it refused"


def test_an_allowed_finding_is_published_with_its_reason(private, public, capsys):
    """The settings at the commit allow it; the tool prints the allowance and its reason."""
    put(private, "notes/letter_copy.md", SECRET)
    commit_all(private, "a copy")
    key = privacy_check.digest(" ".join(privacy_check.words(SECRET)))
    put(private, "tools/privacy_check.json", json.dumps({"allow": {"lines": {key: "a sample letter, published as "
                                                                                 "the method's example"}}}))
    assert copy(private, public) == 1, "an allowance not yet committed counts"
    capsys.readouterr()
    commit_all(private, "the allowance")
    code = copy(private, public)
    out = capsys.readouterr().out
    assert code == 0, out
    assert f"line {key} (notes/letter_copy.md:1): a sample letter, published as the method's example" in out
    assert (public / "notes/letter_copy.md").read_text(encoding="utf-8") == SECRET


def test_the_settings_name_the_paths_to_leave_out_once(private, public, capsys):
    """The paths are named in one file, read by the export and by the privacy check alike."""
    put(private, "notes/letter_copy.md", SECRET)
    put(private, "copy.json", json.dumps({"exclude": ["notes"]}))
    commit_all(private, "a copy, left out")
    code = copy(private, public, "--settings", "copy.json")
    out = capsys.readouterr().out
    assert code == 0, out
    assert not [p for p in files_of(public) if p.startswith("notes/")]
    assert "Left out: data/ (3 files), notes/ (2 files)." in out
    assert privacy_check.main(["--root", str(private), "--settings", "copy.json"]) == 0


def test_each_run_adds_one_commit_on_the_public_history(private, public, capsys):
    assert copy(private, public) == 0
    first = git(public, "rev-parse", "HEAD").strip()
    git(private, "rm", "-q", "notes/plan.md")
    put(private, "data/applications/second.md", "# Another\n")
    put(private, "CHANGES.md", "# Changes\n")
    git(private, "add", "-A")
    git(private, "commit", "-q", "-m", "third")
    assert copy(private, public) == 0
    assert git(public, "rev-parse", "HEAD~1").strip() == first
    published = files_of(public)
    assert "CHANGES.md" in published and "notes/plan.md" not in published
    assert not [p for p in published if p.startswith("data/")]
    assert not history(public) & history(private)
    capsys.readouterr()
    code = copy(private, public)
    assert code == 0 and "no commit was needed" in capsys.readouterr().out
    assert git(public, "rev-list", "--count", "HEAD").strip() == "2"


def test_an_older_commit_and_a_new_folder(private, tmp_path):
    folder = tmp_path / "new-public"
    first = git(private, "rev-list", "--max-parents=0", "HEAD").strip()
    code = copy(private, folder, "--commit", first, "--message", "First public copy")
    assert code == 0
    assert files_of(folder) == {".copier-answers.yml", "README.md", "tools/project_paths.py"}
    assert git(folder, "branch", "--show-current").strip() == "main"


def test_a_file_the_copys_gitignore_matches_is_still_published(private, public):
    put(private, ".gitignore", "*.log\n")
    put(private, "kept.log", "a log the project tracks on purpose\n")
    git(private, "add", "-f", ".gitignore", "kept.log")
    git(private, "commit", "-q", "-m", "a tracked log")
    assert copy(private, public) == 0
    assert "kept.log" in files_of(public)


def test_it_refuses_with_no_folder_and_nothing_to_leave_out(private, tmp_path, capsys):
    put(private, "tools/project_paths.py", 'PRIVATE = ""\n')
    git(private, "commit", "-q", "-am", "no private folder")
    folder = tmp_path / "never"
    code = copy(private, folder)
    assert code == 1
    assert "no private folder" in capsys.readouterr().out
    assert not folder.exists(), "the tool wrote before it refused"


def test_with_no_folder_the_paths_to_leave_out_are_left_out(private, public):
    """The base's own case at its privacy check: its records and work folders left out."""
    put(private, "tools/project_paths.py", 'PRIVATE = ""\n')
    put(private, "records/STATE.md", "# State\n")
    put(private, "work/t/JOB_t.md", "# Job\n")
    git(private, "add", "-A")
    git(private, "commit", "-q", "-m", "records at the root")
    assert copy(private, public, "--exclude", "records", "--exclude", "work", "--exclude", "data") == 0
    published = files_of(public)
    assert not [p for p in published if p.startswith(("records/", "work/", "data/"))]


def test_it_refuses_a_path_to_leave_out_that_names_nothing(private, public, capsys):
    code = copy(private, public, "--exclude", "record")
    assert code == 1
    assert "--exclude record: nothing" in capsys.readouterr().out
    assert git(public, "status", "--porcelain") == ""


def test_it_refuses_a_public_folder_that_holds_the_private_history(private, tmp_path, capsys):
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(private), str(clone))
    code = copy(private, clone)
    assert code == 1
    assert "of the private history" in capsys.readouterr().out
    assert git(clone, "status", "--porcelain") == ""


def test_it_refuses_a_public_folder_with_changes_not_committed(private, public, capsys):
    put(public, "draft.md", "not committed\n")
    code = copy(private, public)
    assert code == 1
    assert "changes not yet committed" in capsys.readouterr().out
    assert (public / "draft.md").is_file()


@pytest.mark.parametrize("case", ["inside the project", "not a repository", "no such commit", "a path outside",
                                  "no settings file", "settings not JSON"])
def test_usage_errors(private, tmp_path, case):
    if case == "inside the project":
        code = copy(private, private / "public")
    elif case == "not a repository":
        put(tmp_path, "plain/file.txt", "x\n")
        code = copy(private, tmp_path / "plain")
    elif case == "no such commit":
        code = copy(private, tmp_path / "pub", "--commit", "no-such-branch")
    elif case == "no settings file":
        code = copy(private, tmp_path / "pub", "--settings", "tools/privacy_check.json")
    elif case == "settings not JSON":
        put(private, "tools/privacy_check.json", "{not json")
        commit_all(private, "bad settings")
        code = copy(private, tmp_path / "pub")
    else:
        code = copy(private, tmp_path / "pub", "--exclude", "../elsewhere")
    assert code == 2
