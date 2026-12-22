"""Tests of tools/make_delivery.py on a scratch git repository with two branches and a
worktree: the repository zip, once unpacked, switches branches with no worktree error; the
readable zip holds one folder per branch and a README; nothing is written into the
repository; over the size limit, both deliveries are split and the parts join back into a
working repository and whole files; a file that comes out over the limit exits 1 and leaves
no file of the delivery; a megabyte is 1,000,000 bytes."""
import hashlib
import importlib.util
import pathlib
import random
import re
import subprocess
import sys
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "make_delivery.py"
GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]
BIG = random.Random(1).randbytes(1_500_000)  # does not compress: 1.5 MB in any zip


def load_script():
    spec = importlib.util.spec_from_file_location("make_delivery", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(cwd, *args, check=True):
    return subprocess.run([*GIT, "-C", str(cwd), *args], capture_output=True, text=True, check=check)


def write(root, rel, data):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    (p.write_bytes if isinstance(data, bytes) else p.write_text)(data)


@pytest.fixture
def repo(tmp_path):
    """main with one commit; wip/feature with one more, checked out in a worktree beside it."""
    root = tmp_path / "proj"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    write(root, ".copier-answers.yml", "project_name: demo\ndefault_branch: main\n")
    write(root, "README.md", "# Demo\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    git(root, "switch", "-q", "-c", "wip/feature")
    write(root, "work/t/summary.md", "# Summary\n")
    write(root, "data/big.bin", BIG)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "feature")
    git(root, "switch", "-q", "main")
    git(root, "worktree", "add", "-q", str(tmp_path / "wt"), "wip/feature")
    return root


def run(root, out, *args):
    r = subprocess.run([sys.executable, str(SCRIPT), str(out), "--root", str(root), *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def snapshot(*folders):
    return {p: (p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
            for f in folders for p in sorted(f.rglob("*")) if p.is_file() and not p.is_symlink()}


def unzip(zips, dest):
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            zf.extractall(dest)
    return dest


def check_repository(folder):
    """The unpacked repository works: no worktree entry, a branch switch, the history."""
    assert git(folder, "worktree", "list").stdout.count("\n") == 1
    assert git(folder, "status", "--porcelain").stdout == ""
    switched = git(folder, "switch", "wip/feature", check=False)
    assert switched.returncode == 0, switched.stderr
    assert git(folder, "log", "--format=%s").stdout.split("\n")[:2] == ["feature", "first"]
    assert (folder / "data/big.bin").read_bytes() == BIG
    assert git(folder, "switch", "main").returncode == 0


def test_the_repository_zip_switches_branches_with_no_worktree_error(repo, tmp_path):
    code, out, err = run(repo, tmp_path / "out")
    assert code == 0, err
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["demo_readable.zip", "demo_repo.zip"]
    folder = unzip([tmp_path / "out/demo_repo.zip"], tmp_path / "unpacked") / "demo"
    assert git(folder, "branch", "--show-current").stdout.strip() == "main"
    check_repository(folder)


def test_the_readable_zip_holds_one_folder_per_branch_and_a_readme(repo, tmp_path):
    assert run(repo, tmp_path / "out")[0] == 0
    with zipfile.ZipFile(tmp_path / "out/demo_readable.zip") as zf:
        names = set(zf.namelist())
        readme = zf.read("demo/README.md").decode()
    assert {"demo/README.md", "demo/main/README.md", "demo/wip/feature/README.md",
            "demo/wip/feature/work/t/summary.md"} <= names
    assert not any("/.git/" in n for n in names)
    assert "demo/main/work/t/summary.md" not in names
    assert "| `main/` |" in readme and "| `wip/feature/` |" in readme
    assert "1 commits not in main" in readme


def test_it_writes_nothing_into_the_repository(repo, tmp_path):
    before = snapshot(repo, tmp_path / "wt")
    assert run(repo, tmp_path / "out")[0] == 0
    assert snapshot(repo, tmp_path / "wt") == before
    assert not (tmp_path / "out/.make_delivery_tmp").exists()


@pytest.mark.parametrize("where", ["inside", "taken", "nogit", "nobranch"])
def test_usage_errors_exit_2(repo, tmp_path, where):
    out, args, root = tmp_path / "out", [], repo
    if where == "inside":
        out = repo / "deliveries"
    elif where == "taken":
        write(out, "demo_readable_2.zip", b"old")
    elif where == "nogit":
        root = tmp_path / "plain"
        root.mkdir()
    else:
        args = ["--branch", "nope"]
    code, _, err = run(root, out, *args)
    assert code == 2 and err.startswith("make_delivery: ")
    assert not (repo / "deliveries").exists()


def test_over_the_limit_both_deliveries_split_and_join_back(repo, tmp_path):
    limit = 1000 * 1000
    out = tmp_path / "out"
    code, _, err = run(repo, out, "--max-mb", "1")
    assert code == 0, err
    written = sorted(p.name for p in out.iterdir())
    assert all((out / n).stat().st_size <= limit for n in written)
    assert [n for n in written if n.startswith("demo_repo")] == [
        "demo_repo.zip.part1", "demo_repo.zip.part2", "demo_repo_README.md"]
    readable = [n for n in written if n.startswith("demo_readable")]
    assert len(readable) >= 2 and readable == [f"demo_readable_{i}.zip" for i in range(1, len(readable) + 1)]

    # the repository: the README's own join command, then its checksum, then a working repository
    readme = (out / "demo_repo_README.md").read_text(encoding="utf-8")
    join = re.search(r"macOS or Linux: `(cat [^`]+)`", readme).group(1)
    assert "copy /b demo_repo.zip.part1 + demo_repo.zip.part2 demo_repo.zip" in readme
    subprocess.run(join, shell=True, cwd=out, check=True)
    digest = re.search(r"SHA-256 is `([0-9a-f]{64})`", readme).group(1)
    assert hashlib.sha256((out / "demo_repo.zip").read_bytes()).hexdigest() == digest
    check_repository(unzip([out / "demo_repo.zip"], tmp_path / "joined") / "demo")

    # the readable copy: each part a zip on its own; the large file cut, joined by the README's command
    for n in readable:
        with zipfile.ZipFile(out / n) as zf:
            assert zf.testzip() is None and "demo/README.md" in zf.namelist()
    folder = unzip([out / n for n in readable], tmp_path / "readable") / "demo"
    text = (folder / "README.md").read_text(encoding="utf-8")
    assert f"This copy comes in {len(readable)} zips" in text
    join = re.search(r"`(cat wip/feature/data/big\.bin\.part1 [^`]+)`", text).group(1)
    assert "copy /b wip\\feature\\data\\big.bin.part1 + " in text
    subprocess.run(join, shell=True, cwd=folder, check=True)
    assert (folder / "wip/feature/data/big.bin").read_bytes() == BIG
    assert (folder / "wip/feature/work/t/summary.md").is_file() and (folder / "main/README.md").is_file()


def test_the_limit_is_a_setting_with_the_owners_default():
    make_delivery = load_script()
    assert make_delivery.MAX_MB == 25 and make_delivery.MB == 1_000_000
    assert "--max-mb" in subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True).stdout


def test_a_file_over_the_limit_exits_1_and_leaves_no_file_of_the_delivery(repo, tmp_path, monkeypatch, capsys):
    """The measure is made to fail on the second readable zip, after the repository's parts and the
    first readable zip were written: exit 1, and the output folder holds no file of the delivery."""
    make_delivery = load_script()
    real, seen = make_delivery.measured, []

    def second_readable_over(path, limit):
        if "_readable" in path.name:
            seen.append(path.name)
            if len(seen) == 2:
                raise make_delivery.OverLimit(f"{path.name} came out over the limit (planted)")
        return real(path, limit)

    monkeypatch.setattr(make_delivery, "measured", second_readable_over)
    out = tmp_path / "out"
    assert make_delivery.main([str(out), "--root", str(repo), "--max-mb", "1"]) == 1
    assert "(planted); nothing was delivered" in capsys.readouterr().err
    assert seen == ["demo_readable_1.zip", "demo_readable_2.zip"]
    assert list(out.iterdir()) == []
