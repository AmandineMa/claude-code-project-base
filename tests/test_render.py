"""Render the template with every combination of options and run each generated
project's own checks: skills lint, settings guards and its pytest suite.

Each check level but the default, "full", renders once more (LEVEL_COMBOS) and has the same checks.
One more render answers yes to use_frontend, the frontend part of the skill programming, and has
the same checks; every other render takes the default, no.

Also, in the renders: a private-folder project writes each live path where it lies (test 5 of
work/base-v0.2/reports/VERIFY_testgaps.md); the start step's command runs from where the step says
its reader is (test 6); and the snapshot of the template commits in a repository of its own, also
from a git worktree (test 2 (a)).

Run from the template repo root:  python3 -m pytest -q tests/test_render.py
Needs copier (pip install copier) and pytest. Uncommitted template changes are
included (--vcs-ref HEAD). It renders without --trust: the template runs no tasks,
migrations or extensions, so a user never has to trust it.
"""
import io
import itertools
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile

import pytest

from test_tool_contracts import TEMPLATE, docstring, exit_codes_named, label, message_strings

ROOT = pathlib.Path(__file__).resolve().parents[1]
# Every combination of the four switches with no private folder, then two cases with one (light and
# full tracking, the other switches all on or all off), so that a new question adds cases, not a
# doubling of the matrix.
COMBOS = [(*c, "") for c in itertools.product(["full", "light"], [True, False], [True, False], [True, False])]
COMBOS += [("full", True, True, True, "data"), ("light", False, False, False, "data")]
# The check levels but the default, "full", which COMBOS render: each once, with other options than
# the defaults for two of them. The plan check's tests run at each level the plan check takes.
LEVEL_COMBOS = [("verifier", "full", False, False, True, ""), ("reader", "light", True, True, True, ""),
                ("maker", "full", False, False, True, "data")]

def render(dest, tracking, cards, principles, work_orders, private="", level="full", frontend=False):
    subprocess.run(
        [
            "copier", "copy", "--vcs-ref", "HEAD", "--defaults", "--quiet",
            "-d", "project_name=demo",
            "-d", f"tracking={tracking}",
            "-d", f"question_check={'full' if cards else 'light'}",
            "-d", f"use_principles={str(principles).lower()}",
            "-d", f"use_work_orders={str(work_orders).lower()}",
            "-d", f"private_folder={private}",
            "-d", f"check_level={level}",
            *(["-d", "use_frontend=true"] if frontend else []),   # a no is the default
            str(ROOT), str(dest),
        ],
        check=True,
    )


@pytest.fixture(scope="session")
def pristine(tmp_path_factory):
    """Each combination rendered once and left as rendered; a test that changes files works on a
    copy. Tests 5 and 6 read the same renders, so they add no render."""
    made = {}

    def get(combo):
        if combo not in made:
            made[combo] = tmp_path_factory.mktemp("render") / "proj"
            render(made[combo], *combo)
        return made[combo]
    return get


def gate(dest):
    """The close-out gate's findings, one line each, without its last line."""
    r = subprocess.run([sys.executable, "tools/closeout.py"], cwd=dest, capture_output=True, text=True)
    lines = r.stdout.splitlines()
    assert lines and lines[-1].startswith("GATE:"), r.stdout + r.stderr
    return lines[:-1]


def from_an_address(dest):
    """A test renders from a local folder, which the gate's check SRC reports; a project made
    from the base's address does not have that finding."""
    answers = dest / ".copier-answers.yml"
    text = answers.read_text(encoding="utf-8")
    assert re.search(r"^_src_path: ", text, re.M), text
    answers.write_text(re.sub(r"^_src_path: .*$", "_src_path: gh:example/base", text, flags=re.M), encoding="utf-8")


@pytest.mark.parametrize("tracking,cards,principles,work_orders,private", COMBOS)
def test_render_and_checks(tmp_path, pristine, tracking, cards, principles, work_orders, private):
    dest = tmp_path / "proj"
    shutil.copytree(pristine((tracking, cards, principles, work_orders, private)), dest)
    checks_of_a_render(dest, tracking, cards, principles, work_orders, private, "full")


@pytest.mark.parametrize("level,tracking,cards,principles,work_orders,private", LEVEL_COMBOS)
def test_each_check_level_renders_and_its_checks_pass(tmp_path, level, tracking, cards, principles, work_orders, private):
    dest = tmp_path / "proj"
    render(dest, tracking, cards, principles, work_orders, private, level)
    checks_of_a_render(dest, tracking, cards, principles, work_orders, private, level)


def test_a_yes_to_the_frontend_part_renders_it_and_its_checks_pass(tmp_path):
    """use_frontend answered yes: the skill programming holds its frontend part and the line of its SKILL.md
    that names it, and the render's other checks pass with them. Every other render takes the default, no,
    and holds neither (checks_of_a_render)."""
    dest = tmp_path / "proj"
    render(dest, "full", False, False, True, frontend=True)
    checks_of_a_render(dest, "full", False, False, True, "", "full", frontend=True)


def checks_of_a_render(dest, tracking, cards, principles, work_orders, private, level, frontend=False):
    """One render's checks: its files and settings, no template syntax left, the gate, and the
    project's own lint, guards and suite."""
    files = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    live = f"{private}/" if private else ""
    assert (f"{live}records/STATE.md" in files) == (tracking == "full")
    assert (f"{live}records/BACKLOG.json" in files) == (tracking == "full")
    assert (f"{live}records/sessions/README.md" in files) == (tracking == "full")
    assert ("tools/backlog.py" in files) == (tracking == "full")
    assert (f"{live}TODO.md" in files) == (tracking == "light")
    assert f"{live}work/README.md" in files and "tools/project_paths.py" in files
    if private:
        assert f"{private}/code_allow.txt" in files
        assert not {"TODO.md", "records/STATE.md", "work/README.md"} & files, "the live files lie in the private folder"
    paths = (dest / "tools/project_paths.py").read_text(encoding="utf-8")
    assert f'PRIVATE = "{private}"' in paths
    answers = (dest / ".copier-answers.yml").read_text(encoding="utf-8")
    assert "private_prefix" not in answers, "the computed prefix is not an answer"
    assert re.search(rf"^check_level: {level}$", answers, re.M), answers
    assert f"This project's level is `{level}`" in (dest / "records/RULES.md").read_text(encoding="utf-8")
    if work_orders:
        assert f'PROJECT_LEVEL = "{level}"' in (dest / "tools/check_plan.py").read_text(encoding="utf-8")
    assert (".claude/skills/cards/SKILL.md" in files) == cards
    assert (".claude/hooks/check_card_hook.py" in files) == cards
    assert re.search(rf"^question_check: {'full' if cards else 'light'}$", answers, re.M), answers
    # The frontend part of the skill programming, and the one line of its SKILL.md that names it: there on a yes
    # to use_frontend only. On a no, SKILL.md names no missing file: each file it links to is there.
    skill = dest / ".claude/skills/programming"
    skill_md = (skill / "SKILL.md").read_text(encoding="utf-8")
    assert re.search(rf"^use_frontend: {str(frontend).lower()}$", answers, re.M), answers
    assert (".claude/skills/programming/frontend.md" in files) == frontend
    assert ("\n[frontend.md](frontend.md) is the frontend part: " in skill_md) == frontend
    assert ("frontend.md" in skill_md) == frontend
    linked = sorted({m.group(1) for m in re.finditer(r"\]\(([^)#\s]+)", skill_md)})
    assert "python.md" in linked and all((skill / name).is_file() for name in linked), linked
    assert (f"{live}records/PRINCIPLES.md" in files) == principles
    assert ("tools/check_plan.py" in files) == work_orders
    assert (".claude/hooks/check_plan_hook.py" in files) == work_orders
    assert ("tests/test_check_plan.py" in files) == work_orders
    assert "tools/list_owner_remarks.py" in files and "tests/test_list_owner_remarks.py" in files
    assert "tools/file_report.py" in files and "tests/test_file_report.py" in files
    for tool in ("check_hooks", "check_only_report_changed", "measure_context", "privacy_check", "export_public"):
        assert f"tools/{tool}.py" in files and f"tests/test_{tool}.py" in files, tool
    for hook in ("guard_checker_writes", "answer_not_option", "guard_commit_message", "guard_launch", "guard_files",
                 "guard_git", "guard_bash", "check_question_hook"):
        assert f".claude/hooks/{hook}.py" in files and f"tests/test_{hook}.py" in files, hook
    assert "tools/transcript.py" in files
    for tool in ("doc_index", "make_delivery"):
        assert f"tools/{tool}.py" in files and f"tests/test_{tool}.py" in files, tool
    assert "tools/lean_check.py" in files and "tests/test_lean_check.py" in files
    settings = (dest / ".claude/settings.json").read_text(encoding="utf-8")
    assert ("check_plan_hook.py" in settings) == work_orders
    assert ("tools/check_plan.py" in settings) == work_orders
    assert "Bash(python3 tools/file_report.py:*)" in settings
    # Every project: the runner, the record and the list of the suite's commands, with their tests; the test
    # guard is retired; the record's tool runs without a prompt, the runner, which runs what the list names, not.
    for rel in ("tools/run_suite.py", "tools/suite_record.py", "tools/suite.json", "tests/test_run_suite.py",
                "tests/test_suite_record.py", "tests/test_merge_check.py"):
        assert rel in files, rel
    assert ".claude/hooks/guard_suite.py" not in files and "guard_suite.py" not in settings
    assert "Bash(python3 tools/suite_record.py:*)" in settings and "run_suite.py" not in settings
    # No unrendered template syntax.
    for rel in files:
        if rel.startswith(".git/"):
            continue
        text = (dest / rel).read_text(encoding="utf-8", errors="ignore")
        assert "{%" not in rel and "{{" not in rel, rel
        assert not re.search(r"\{\{ ?\w|\{% ?(if|endif|raw|for)\b", text), f"unrendered Jinja in {rel}"

    findings = gate(dest)
    assert [f.split(" ")[0] for f in findings] == ["SRC"], findings   # rendered from a local folder
    from_an_address(dest)
    assert gate(dest) == []

    for cmd in (
        [sys.executable, "tools/lint_skills.py"],
        [sys.executable, "tools/security_guards.py"],
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
    ):
        r = subprocess.run(cmd, cwd=dest, capture_output=True, text=True)
        assert r.returncode == 0, f"{' '.join(cmd[1:])} failed:\n{r.stdout}\n{r.stderr}"


# --- switching the tracking mode mid-project: tools/switch_tracking.py, then copier update ---------

GIT = ["git", "-c", "user.email=test@example.invalid", "-c", "user.name=test"]


def git(cwd, *args):
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def snapshot_of(source, dest):
    """The folder `source` as it stands, uncommitted changes included, committed at `dest` in a
    repository of its own: an update needs the commit of the first render to exist in the
    template's history. The copy leaves `.git` out: in a git worktree `.git` is a file that links
    to the real repository, so a commit in a copy that kept it landed on the real branch (F45 of
    work/base-v0.2/reports/VERIFY_testgaps.md)."""
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "--allow-empty", "-m", "snapshot")
    return dest


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    """The template as it stands, committed in a repository of its own (snapshot_of)."""
    return snapshot_of(ROOT, tmp_path_factory.mktemp("tpl") / "base")


def test_the_snapshot_from_a_worktree_commits_in_a_repository_of_its_own(tmp_path):
    """Test 2 (a): a throwaway repository with one commit gets a worktree on a branch, with a change
    not yet committed; its snapshot holds the change, and the branch's head does not move."""
    real, tree = tmp_path / "real", tmp_path / "tree"
    real.mkdir()
    git(real, "init", "-q")
    (real / "a.txt").write_text("a\n", encoding="utf-8")
    git(real, "add", "-A")
    git(real, "commit", "-q", "-m", "one")
    git(real, "worktree", "add", "-q", "-b", "wip/x", str(tree))
    head = git(real, "rev-parse", "wip/x")
    (tree / "b.txt").write_text("not committed\n", encoding="utf-8")
    copy = snapshot_of(tree, tmp_path / "copy")
    assert git(real, "rev-parse", "wip/x") == head, "the snapshot's commit landed on the worktree's branch"
    assert (tree / ".git").is_file() and (copy / ".git").is_dir()
    assert (copy / "b.txt").is_file() and git(copy, "status", "--porcelain") == ""


def switch(dest, to):
    """The documented step: the converter, a commit, then the update with the new answer."""
    r = subprocess.run([sys.executable, "tools/switch_tracking.py", "--to", to], cwd=dest, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", f"carry the tracking over to {to}")
    subprocess.run(["copier", "update", "--defaults", "--quiet", "--vcs-ref", "HEAD", "-d", f"tracking={to}"],
                   cwd=dest, check=True, capture_output=True, text=True)
    return r.stdout


def gate_and_backlog(dest, full):
    """The gate finds nothing but the local source an update from a test needs (check SRC). The update's
    files are staged first: the gate counts a file a record names only once git tracks it, and copier update
    leaves the files it adds untracked."""
    git(dest, "add", "-A")
    findings = gate(dest)
    assert [f.split(" ")[0] for f in findings] == ["SRC"], findings
    if full:
        r = subprocess.run([sys.executable, "tools/backlog.py", "check"], cwd=dest, capture_output=True, text=True)
        assert r.returncode == 0, f"backlog.py check failed:\n{r.stdout}\n{r.stderr}"


def paragraphs(path):
    return path.read_text(encoding="utf-8").split("\n\n")


@pytest.mark.parametrize("start", ["light", "full"])
def test_switch_tracking_keeps_the_open_work(tmp_path, snapshot, start):
    """The converter, a commit and the update carry the open work over. The files the converter
    writes hold the texts of the seeds that a fresh render of the new mode gives: the history file
    but its dated line, the to-do table but its rows, and the headers of the state file and of the
    to-do file (VERIFY_duplicates.md, finding 24)."""
    dest = tmp_path / "proj"
    subprocess.run(["copier", "copy", "--vcs-ref", "HEAD", "--defaults", "--quiet", "-d", "project_name=demo",
                    "-d", f"tracking={start}", str(snapshot), str(dest)], check=True)
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", "new project")
    if start == "light":
        todo = dest / "TODO.md"
        todo.write_text(todo.read_text(encoding="utf-8") +
                        "| T2 | Write the parser | C | waiting on T1 | wip/parser | its tests | they pass |\n", encoding="utf-8")
    else:
        r = subprocess.run([sys.executable, "tools/backlog.py", "add", "--title", "Write the parser", "--owner",
                            "coordinator", "--source", "records/RULES.md", "--at", "section 1", "--for", "v1.0.0"],
                           cwd=dest, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout
        (dest / "records/sessions/SESSION_2026-01-01.md").write_text("# Session\n\nWhat it did.\n", encoding="utf-8")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", "work")
    to = "full" if start == "light" else "light"
    out = switch(dest, to)
    assert "carried over" in out
    answers = (dest / ".copier-answers.yml").read_text(encoding="utf-8")
    assert f"tracking: {to}" in answers
    assert (dest / "records/TRACKING_ARCHIVE.md").is_file()
    fresh = tmp_path / "fresh"
    render(fresh, to, False, False, False)
    if to == "full":
        assert not (dest / "TODO.md").exists()
        table = json.loads((dest / "records/BACKLOG.json").read_text(encoding="utf-8"))
        rows = {r["id"]: r for r in table["rows"]}
        assert rows["T-002"]["title"].startswith("Write the parser") and rows["T-002"]["waits_on"] == ["T-001"]
        assert (dest / "records/STATE.md").read_text(encoding="utf-8").count("Next, first: run the skill `project-setup`") == 1
        seed = json.loads((fresh / "records/BACKLOG.json").read_text(encoding="utf-8"))
        assert {k: v for k, v in table.items() if k != "rows"} == {k: v for k, v in seed.items() if k != "rows"}
        history = (dest / "records/STATE_HISTORY.md").read_text(encoding="utf-8")
        dated = re.compile(r"^- \d{4}-\d{2}-\d{2}: the tracking switched from light to full;.*\n\n", re.M)
        assert len(dated.findall(history)) == 1, history
        assert dated.sub("", history).strip() == (fresh / "records/STATE_HISTORY.md").read_text(encoding="utf-8").strip()
        assert paragraphs(dest / "records/STATE.md")[2] == paragraphs(fresh / "records/STATE.md")[2]
        # TODO.md names no version: the check lists each row until it says what it is for.
        r = subprocess.run([sys.executable, "tools/backlog.py", "check"], cwd=dest, capture_output=True, text=True)
        assert r.returncode == 1 and r.stdout.count("field for missing") == len(rows), r.stdout
        assert "needs what it is for" in out
        for rid in rows:
            subprocess.run([sys.executable, "tools/backlog.py", "edit", rid, "--for", "v1.0.0"], cwd=dest,
                           check=True, capture_output=True)
    else:
        for gone in ("records/STATE.md", "records/BACKLOG.json", "records/STATE_HISTORY.md", "tools/backlog.py"):
            assert not (dest / gone).exists(), gone
        todo = (dest / "TODO.md").read_text(encoding="utf-8")
        assert "| T1 | Write the parser | C | open |" in todo
        assert (dest / "records/sessions/SESSION_2026-01-01.md").is_file(), "the project's own records stay"
        mine, seed = paragraphs(dest / "TODO.md"), paragraphs(fresh / "TODO.md")
        assert mine[2] == seed[2], "the converter's header of the to-do file is the template's"
        assert mine[3].splitlines()[:2] == seed[3].splitlines()[:2], "the converter's table header is the template's"
    gate_and_backlog(dest, to == "full")


# --- an update from a release that asked use_cards: question_check carries its answer ------------

CARDS_RELEASE = "v0.1.0"   # a release that asked use_cards, before question_check took its place
CARD_FILES = (".claude/skills/cards/SKILL.md", ".claude/hooks/check_card_hook.py", "tools/check_card.py",
              "tests/test_check_card.py")


def release_then_now(dest, tag):
    """A template repository of two commits: the release `tag`, tagged, then the template as it
    stands, uncommitted changes included, copied without `.git` as snapshot_of does."""
    found = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                           capture_output=True, text=True)
    if found.returncode != 0:
        pytest.skip(f"the release {tag} is not in this clone: fetch its tag (git fetch --tags)")
    archive = subprocess.run(["git", "-C", str(ROOT), "archive", tag], check=True, capture_output=True).stdout
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(dest, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", tag)
    git(dest, "tag", tag)
    for p in dest.iterdir():
        if p.name != ".git":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"),
                    dirs_exist_ok=True)
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "--allow-empty", "-m", "the template as it stands")
    return dest


@pytest.mark.parametrize("cards", [True, False])
def test_an_update_carries_the_answer_to_use_cards(tmp_path, cards):
    """A project made when the base asked use_cards keeps its answer through copier update, read by
    question_check's default in copier.yml: true becomes "full", the card files kept; false becomes
    "light", without them. The old answer leaves the answers file."""
    template = release_then_now(tmp_path / "base", CARDS_RELEASE)
    dest = tmp_path / "proj"
    subprocess.run(["copier", "copy", "--vcs-ref", CARDS_RELEASE, "--defaults", "--quiet", "-d", "project_name=demo",
                    "-d", f"use_cards={str(cards).lower()}", str(template), str(dest)], check=True)
    assert all((dest / rel).is_file() == cards for rel in CARD_FILES), "the release renders the cards"
    git(dest, "init", "-q")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", "new project")
    subprocess.run(["copier", "update", "--defaults", "--quiet", "--vcs-ref", "HEAD"], cwd=dest, check=True,
                   capture_output=True, text=True)
    answers = (dest / ".copier-answers.yml").read_text(encoding="utf-8")
    assert re.search(rf"^question_check: {'full' if cards else 'light'}$", answers, re.M), answers
    assert not re.search(r"^use_cards:", answers, re.M), answers
    for rel in CARD_FILES:
        assert (dest / rel).is_file() == cards, rel


# --- a private folder: each live path is written where it lies (test 5) -------------------------

PRIVATE_COMBOS = [c for c in COMBOS if c[4]]
CODE_SPAN = re.compile(r"`([^`\n]+)`")
PATH_TOKEN = re.compile(r"[\w.<>{}*-]+(?:/[\w.<>{}*-]*)+|\b(?:TODO\.md|code_allow\.txt)\b")
LIVE_PATH = re.compile(r"(?<![\w/.{-])(?:records/[\w<>.*/-]*|work/[\w<>.*/-]*|TODO\.md|code_allow\.txt)(?![\w])")
# The sentence that a text the template does not render says once, since it cannot carry the
# prefix: round 5's finding 8, in the form the texts writer applied (BUILD_texts.md, 1.1, ruling 6).
CONVENTION = "private folder, when the project sets one"
# A tool's string that names a live path without the prefix on purpose: (file, a part of the
# string) with its reason. tools/project_paths.py, which defines the layout, is left out whole.
# A path in code marks that a text made from a .jinja file writes without the prefix on purpose: (the
# text, by its path in a project with no private folder; the path as the text writes it) with its reason,
# e.g. a text that explains the layout ("without a private folder, the file is `records/STATE.md`").
UNPREFIXED_PATHS = {}
UNPREFIXED_STRINGS = {
    ("tools/relaunch.py", r"(?:[\w.-]+/)*work/"): ("the pattern of a brief's path, which lets any folders "
                                                  "stand before work/, the private folder included"),
    ("tools/job_record.py", r"(?:[\w.-]+/)*work/"): ("the patterns of a brief's and a report's path, which "
                                                    "let any folders stand before work/, the private "
                                                    "folder included"),
}


def lies_only_in_the_private_folder(dest, private, token):
    """True when `token`, a path from the project's root, names a file or a folder that exists only
    under the private folder. A pattern (<task>, *, {...}) is read by its folder."""
    token = token.strip(".,;:()'\"")
    if token.startswith((f"{private}/", "/", "~")) or "://" in token:
        return False
    head = re.split(r"[<*{]", token, maxsplit=1)
    if len(head) > 1:
        folder = head[0].rsplit("/", 1)[0] if "/" in head[0] else ""
        return bool(folder) and (dest / private / folder).is_dir() and not (dest / folder).exists()
    path = token.rstrip("/")
    return bool(path) and (dest / private / path).exists() and not (dest / path).exists()


def made_from_jinja(dest, private):
    """The project's files that the template renders from a .jinja file, by their path in the project."""
    made = {label(p) for p in TEMPLATE.rglob("*.jinja")}
    found = set()
    for p in dest.rglob("*"):
        rel = p.relative_to(dest).as_posix()
        bare = rel[len(private) + 1:] if rel.startswith(f"{private}/") else rel
        if p.is_file() and bare in made:
            found.add(rel)
    return found


def unprefixed_paths(dest, private, rel):
    """Each live path the file names without the prefix: in code marks in Markdown, in any string
    of a JSON file. As (line, path)."""
    text = (dest / rel).read_text(encoding="utf-8")
    if rel.endswith(".json"):
        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                for v in value.values():
                    yield from strings(v)
            elif isinstance(value, list):
                for v in value:
                    yield from strings(v)
        return [(0, m.group(0)) for s in strings(json.loads(text)) for m in LIVE_PATH.finditer(s)
                if lies_only_in_the_private_folder(dest, private, m.group(0))]
    return [(n, token) for n, line in enumerate(text.splitlines(), 1) for span in CODE_SPAN.findall(line)
            for token in PATH_TOKEN.findall(span) if lies_only_in_the_private_folder(dest, private, token)]


@pytest.mark.parametrize("part", ["the rendered texts", "PIPELINE.md"])
@pytest.mark.parametrize("tracking,cards,principles,work_orders,private", PRIVATE_COMBOS)
def test_a_rendered_text_writes_each_live_path_with_its_prefix(pristine, tracking, cards, principles, work_orders,
                                                               private, part):
    """(a) Each path in code marks, in a text made from a .jinja file, that exists only under the
    private folder carries its prefix, unless UNPREFIXED_PATHS lists the text and the path with its
    reason. PIPELINE.md is phase 2's, so it is read on its own."""
    dest = pristine((tracking, cards, principles, work_orders, private))
    texts = sorted(r for r in made_from_jinja(dest, private) if r.endswith(".md") or
                   (r.endswith(".json") and r.startswith(f"{private}/")))
    texts = [r for r in texts if (r == "PIPELINE.md") == (part == "PIPELINE.md")]
    assert texts
    bare = [f"{rel}:{n}: `{path}`" for rel in texts for n, path in unprefixed_paths(dest, private, rel)
            if (rel[len(private) + 1:] if rel.startswith(f"{private}/") else rel,
                path.strip(".,;:()'\"")) not in UNPREFIXED_PATHS]
    assert bare == [], (f"a live path without the prefix {private}/; write the prefix, or list the text and the "
                        "path in UNPREFIXED_PATHS with its reason:\n" + "\n".join(bare))
    made = {label(p) for p in TEMPLATE.rglob("*") if p.is_file()}
    wrong = [k for k, reason in UNPREFIXED_PATHS.items() if k[0] not in made or not k[1] or not reason.strip()]
    assert wrong == [], f"UNPREFIXED_PATHS: an entry needs a text the template makes, a path and a reason: {wrong}"


@pytest.mark.parametrize("tracking,cards,principles,work_orders,private", PRIVATE_COMBOS)
def test_a_message_writes_each_live_path_with_its_prefix(pristine, tracking, cards, principles, work_orders,
                                                         private):
    """(b) Each string of a tool or a hook, outside its docstrings, that holds a live path anywhere
    in it writes that path with the prefix (an f-string's value, e.g. {paths.work()}, counts as
    the prefix)."""
    dest = pristine((tracking, cards, principles, work_orders, private))
    bare = []
    for folder in ("tools", ".claude/hooks"):
        for path in sorted((dest / folder).glob("*.py")):
            rel = path.relative_to(dest).as_posix()
            if rel == "tools/project_paths.py":
                continue
            for line, string in message_strings(path):
                if any(rel == f and part in string for f, part in UNPREFIXED_STRINGS):
                    continue
                bare += [f"{rel}:{line}: `{m.group(0)}` in {string[:80]!r}" for m in LIVE_PATH.finditer(string)
                         if lies_only_in_the_private_folder(dest, private, m.group(0))]
    assert bare == [], (f"a live path without the prefix {private}/; write it through tools/project_paths.py, "
                        "or list the string in UNPREFIXED_STRINGS with its reason:\n" + "\n".join(bare))
    assert all(reason.strip() for reason in UNPREFIXED_STRINGS.values())


@pytest.mark.parametrize("tracking,cards,principles,work_orders,private", PRIVATE_COMBOS)
def test_a_text_that_is_not_rendered_says_where_the_live_files_lie(pristine, tracking, cards, principles,
                                                                   work_orders, private):
    """(c) A text the template does not render cannot carry the prefix. When it names a live path,
    it says once that a private folder holds the live files (CONVENTION)."""
    dest = pristine((tracking, cards, principles, work_orders, private))
    rendered = made_from_jinja(dest, private)
    silent = []
    for p in sorted(dest.rglob("*.md")):
        rel = p.relative_to(dest).as_posix()
        if rel in rendered or rel.startswith(".git/"):
            continue
        named = unprefixed_paths(dest, private, rel)
        if named and CONVENTION not in " ".join(p.read_text(encoding="utf-8").split()).lower():
            silent.append(f"{rel}:{named[0][0]}: `{named[0][1]}`, and no sentence '{CONVENTION}'")
    assert silent == [], "\n".join(silent)


# --- the start step's command, run from where the step says its reader is (test 6) ---------------

def start_step_outside(dest):
    """The start step of CLAUDE.md that speaks of a session started outside the project folder,
    on one line."""
    text = (dest / "CLAUDE.md").read_text(encoding="utf-8")
    section = text.split("## At the start of a session", 1)[1].split("\n## ", 1)[0]
    steps = [s for s in re.split(r"\n(?=\d+\. )", section) if "outside the project folder" in s]
    assert len(steps) == 1, steps
    return " ".join(steps[0].split())


@pytest.mark.parametrize("tracking,cards,principles,work_orders,private", COMBOS)
def test_the_start_steps_command_runs_from_outside_the_project(pristine, tracking, cards, principles, work_orders,
                                                               private):
    """The step's reader is a session started outside the project folder: the test runs each of the
    step's commands from the project's parent folder, by the script's full path when the step says
    so, after a `cd` when the step gives one: in a code span of its own, or before `&&` in the same
    span, whose parts run in turn. Python must find the script, and the exit code must be one the
    script's docstring names. F01 of VERIFY_testgaps.md: the step said to run
    `python3 tools/check_hooks.py`, which cannot be found from there."""
    dest = pristine((tracking, cards, principles, work_orders, private))
    step = start_step_outside(dest)
    spans = [c for c in CODE_SPAN.findall(step) if c.startswith(("python3 ", "cd "))]
    assert spans, step
    commands = [part.strip() for span in spans for part in span.split("&&")]
    assert all(c.split()[:1] in (["cd"], ["python3"]) for c in commands), ("a part of a command the test "
                                                                          "cannot run: " + repr(commands))
    by_full_path = "full path" in step
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
    env.update(CLAUDE_CODE_SESSION_ID="test-session", PYTHONDONTWRITEBYTECODE="1")
    cwd = outside = dest.parent
    for command in commands:
        words = command.split()
        if words[0] == "cd":   # the step sends its reader to the project folder first
            cwd = dest
            continue
        script = words[1]
        argv = [sys.executable, str(dest / script) if by_full_path else script, *words[2:]]
        r = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True)
        assert "can't open file" not in r.stderr, f"`{command}`, run as the step says from {cwd}:\n{r.stderr}"
        assert r.returncode in exit_codes_named(docstring(dest / script)), (command, r.returncode, r.stdout, r.stderr)
        if by_full_path:   # the step's own claim: by its path in the project, from outside, it is not found
            r = subprocess.run([sys.executable, script], cwd=outside, env=env, capture_output=True, text=True)
            assert "can't open file" in r.stderr, (command, r.returncode, r.stdout)
