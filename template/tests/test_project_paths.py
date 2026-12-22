"""Tests of tools/project_paths.py, the one home of the fixed paths: the layout with no private
folder, the layout with one, a bad folder name, and that no tool or hook keeps its own copy of
a path the module gives."""
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import project_paths as paths  # noqa: E402


def test_with_no_private_folder_the_paths_are_the_usual_ones():
    assert paths.private() == ""
    assert (paths.work(), paths.work_index(), paths.todo()) == ("work", "work/README.md", "TODO.md")
    assert (paths.state(), paths.state_history(), paths.backlog(), paths.sessions()) == (
        "records/STATE.md", "records/STATE_HISTORY.md", "records/BACKLOG.json", "records/sessions")
    assert paths.code_allow() == ["tools/code_allow.txt"]


def test_with_a_private_folder_every_live_path_lies_under_it(monkeypatch):
    monkeypatch.setenv(paths.ENV, "data")
    assert paths.private() == "data"
    assert (paths.work(), paths.work_index(), paths.todo()) == ("data/work", "data/work/README.md", "data/TODO.md")
    assert (paths.state(), paths.backlog(), paths.sessions()) == (
        "data/records/STATE.md", "data/records/BACKLOG.json", "data/records/sessions")
    assert paths.code_allow() == ["tools/code_allow.txt", "data/code_allow.txt"]


def test_in_work_gives_the_parts_below_the_work_folder_only(monkeypatch):
    assert paths.in_work("work/t/reports/X.md") == ("t", "reports", "X.md")
    assert paths.in_work("data/work/t/reports/X.md") is None
    monkeypatch.setenv(paths.ENV, "data")
    assert paths.in_work("data/work/t/reports/X.md") == ("t", "reports", "X.md")
    assert paths.in_work("work/t/reports/X.md") is None
    assert paths.in_work("data/workshop/t.md") is None


@pytest.mark.parametrize("bad", ["../up", "a/b", ".hidden", "a b"])
def test_a_private_folder_that_is_not_a_plain_name_is_refused(monkeypatch, bad):
    monkeypatch.setenv(paths.ENV, bad)
    with pytest.raises(ValueError):
        paths.work()


def test_names_hold_every_path_the_gate_settings_use():
    assert set(paths.names()) == {"work", "work_index", "todo", "records", "state", "state_history", "backlog",
                                  "sessions"}


# The paths the module gives, as code that would hold its own copy of one: a string literal
# that is exactly the path, or starts with it and a "/".
OWN_COPY = re.compile(r"""(?<![\w/{])["'](?:work|TODO\.md|records/(?:STATE|STATE_HISTORY)\.md|records/BACKLOG\.json|"""
                      r"""records/sessions)(?:/[^"']*)?["']""")


# A copy kept on purpose, each with its reason. The stop hook fails open: when the module is
# missing it still knows the usual work folder.
FALLBACKS = {(".claude/hooks/stop_guard.py", '"work"'): "the stop hook's fallback when tools/project_paths.py is absent"}


def code_files():
    for folder in ("tools", ".claude/hooks"):
        for f in sorted((ROOT / folder).glob("*.py")):
            if f.name != "project_paths.py":
                yield f


def string_lines(text):
    """The lines of a file's code, its docstrings and comments left out: a docstring may name a path."""
    text = re.sub(r'"""(?:.|\n)*?"""', lambda m: "\n" * m.group(0).count("\n"), text)
    return [re.sub(r"#.*$", "", line) for line in text.splitlines()]


def test_no_tool_or_hook_keeps_its_own_copy_of_a_path():
    found = []
    for f in code_files():
        for n, line in enumerate(string_lines(f.read_text(encoding="utf-8")), 1):
            m = OWN_COPY.search(line)
            if m and (f.relative_to(ROOT).as_posix(), m.group(0)) not in FALLBACKS:
                found.append(f"{f.relative_to(ROOT)}:{n}: {m.group(0)}")
    assert found == [], "read these paths through tools/project_paths.py:\n" + "\n".join(found)


def test_the_copy_check_finds_a_copy(tmp_path):
    lines = string_lines('X = 1\nINDEX = "work/README.md"\n"""A docstring may say "work/README.md"."""\n')
    assert [n for n, line in enumerate(lines, 1) if OWN_COPY.search(line)] == [2]


def test_the_tracking_mode_is_the_answer_or_else_the_to_do_script(tmp_path):
    answers = tmp_path / ".copier-answers.yml"
    answers.write_text("_src_path: gh:example/base\ntracking: full\n", encoding="utf-8")
    assert paths.tracking_full(tmp_path) is True
    answers.write_text("tracking: 'light'\n", encoding="utf-8")
    assert paths.tracking_full(tmp_path) is False
    answers.write_text("_src_path: gh:example/base\n", encoding="utf-8")
    assert paths.tracking_full(tmp_path) is False, "no answer and no tools/backlog.py"
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "backlog.py").write_text("", encoding="utf-8")
    assert paths.tracking_full(tmp_path) is True, "no answer: the full tracking's to-do script decides"
    answers.unlink()
    assert paths.tracking_full(tmp_path) is True


def test_the_work_in_progress_name_adds_its_suffix():
    assert paths.IN_PROGRESS == ".part"
    assert paths.in_progress("work/t/reports/BUILD_x.md") == "work/t/reports/BUILD_x.md.part"
    assert paths.final_name("work/t/reports/BUILD_x.md.part") == "work/t/reports/BUILD_x.md"
    assert paths.final_name("work/t/reports/BUILD_x.md") is None and paths.final_name(".part") is None
    rules = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert f"*.md{paths.IN_PROGRESS}" in rules, "git ignores the name"
