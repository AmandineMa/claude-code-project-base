"""Tests of tools/check_style.py: each flag fires on a failing sample and stays quiet on a
passing one; code, headings and tables are read as the docstring says; the exit codes;
the allow list; and the script's permission in the settings and in the guards' allowlist."""
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "check_style.py"
PERMISSION = "Bash(python3 tools/check_style.py:*)"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


style = load(SCRIPT, "check_style")

LONG = "The writer reads the whole draft once more before the handover and then sends the draft to the reviewer for a careful check early this morning."
SHORT = "The writer reads the draft once more."
PARAGRAPH = " ".join(["The team checks the draft."] * 11)  # 55 words in sentences of 5

# (flag, failing text, passing text)
CASES = [
    ("S", LONG + "\n", SHORT + "\n"),
    ("L", "The writer reads the plan, the code, and the tests.\n", "The writer reads the plan and the code.\n"),
    ("L", "The writer reads the plan, the code and the tests.\n", "The writer reads:\n\n- the plan;\n- the code;\n- the tests.\n"),
    ("P", PARAGRAPH + " The team then checks the draft again.\n", PARAGRAPH + "\n"),
    ("SR", "The rule is in section 2.3 of the guide.\n", "The rule is in [section 2](#rules).\n\n## Rules\n"),
    ("SR", "The rule is in §2.3 of the guide.\n", "The rule is in the guide.\n"),
    ("EG", "Name a file, for example a guide.\n", "Name a file, e.g., a guide.\n"),
    ("LK", "Read [the guide](missing.md).\n", "Read [the guide](other.md).\n"),
    ("LK", "Read [the rules](other.md#nowhere).\n", "Read [the rules](other.md#the-rules-in-force).\n"),
    ("LK", "Read [the rules](#nowhere).\n\n## Rules\n", "Read [the rules](#rules).\n\n## Rules\n"),
    ("TB", "| A | B |\n|---|---|\n| 1 | 2 | 3 |\n", "| A | B |\n|---|---|\n| 1 | 2 |\n"),
    ("DS", "The writer checks every link of the draft before the handover today.\n\n"
           "The writer checks every link of the draft before the handover today.\n",
           "The writer checks every link of the draft before the handover today.\n\n"
           "The reviewer checks every link of the draft after the handover today.\n"),
    ("AX", "The team keeps the SRS in the folder.\n", "The team keeps the software requirements specification (SRS) in the folder.\n"),
    ("AX", "The team keeps the SRS in the folder.\n", "The team keeps the SRS (software requirements specification) in the folder.\n"),
    ("AX", "The team keeps the SRS in the folder.\n", "The team reads the API of the tool.\n"),
    ("ED", "The team checks the draft \u2014 then sends it.\n", "The team checks the draft, then sends it.\n"),
    ("BW", "The review will surface the gaps.\n", "The review will show the gaps.\n"),
    ("BW", "This step is crucial.\n", "This step must not be skipped.\n"),
    ("BW", "It is important to note that the plan changed.\n", "The plan changed.\n"),
    ("BW", "Moreover, the tests pass.\n", "The tests pass too.\n"),
    ("BW", "The tests, furthermore, pass.\n", "The tests pass as well.\n"),
    ("EH", "# Guide\n\n## Setup\n\n## Use\n\nRun it.\n", "# Guide\n\n## Setup\n\nInstall it.\n\n## Use\n\nRun it.\n"),
    ("EH", "# Guide\n\nRun it.\n\n## Notes\n", "# Guide\n\nRun it.\n\n## Notes\n\n```\nrun\n```\n"),
]


def flags_of(tmp_path, text, name="doc.md"):
    (tmp_path / "other.md").write_text("# The rules in force\n\nText.\n", encoding="utf-8")
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return [code for _, code, _ in style.check(path)]


@pytest.mark.parametrize("flag,failing,passing", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_flag_fires_on_failing_sample_only(tmp_path, flag, failing, passing):
    assert flag in flags_of(tmp_path, failing), failing
    assert flag not in flags_of(tmp_path, passing), passing


def test_every_flag_has_a_case_and_is_documented():
    assert {c[0] for c in CASES} == set(style.FLAGS)
    for flag in style.FLAGS:
        assert f"\n  {flag} " in style.__doc__, flag


def test_code_blocks_and_front_matter_are_left_out(tmp_path):
    text = f"---\ndescription: {LONG}\n---\n\n```\n{LONG}\nSee section 2 and [x](missing.md), for example.\n```\n\n{SHORT}\n"
    assert flags_of(tmp_path, text) == []


def test_headings_and_tables_are_left_out_of_sentence_rules(tmp_path):
    text = f"# {LONG}\n\n| A |\n|---|\n| {LONG} with a, b, and c |\n"
    assert flags_of(tmp_path, text) == []


def test_wrapped_lines_are_one_sentence(tmp_path):
    words = LONG.split()
    path = tmp_path / "doc.md"
    path.write_text(" ".join(words[:12]) + "\n" + " ".join(words[12:]) + "\n", encoding="utf-8")
    assert [(n, code) for n, code, _ in style.check(path)] == [(1, "S")]


def test_series_passes_over_an_opening_phrase_and_e_g(tmp_path):
    assert flags_of(tmp_path, "At this stage, the plan and the code are ready.\n") == []
    assert flags_of(tmp_path, "Name a file (e.g., the plan and the code).\n") == []


def test_em_dash_is_read_in_headings_and_tables_not_in_code(tmp_path):
    text = "# Rules \u2014 all\n\n| A |\n|---|\n| a \u2014 b |\n\nRun `a \u2014 b` now.\n"
    path = tmp_path / "doc.md"
    path.write_text(text, encoding="utf-8")
    assert [(n, code) for n, code, _ in style.check(path)] == [(1, "ED"), (5, "ED")]


def test_banned_word_quoted_or_in_code_is_a_mention(tmp_path):
    text = 'Avoid "leverage" and \u201cdelve\u201d; the flag reads `crucial` as code.\n\n# Drive\n\nText.\n'
    assert flags_of(tmp_path, text) == []
    assert flags_of(tmp_path, 'No "Moreover" and no "It is important to note that".\n') == []
    assert flags_of(tmp_path, "The team leveraged the old tests.\n") == ["BW"]


def run(*args, cwd=ROOT):
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout, r.stderr


def test_exit_codes_and_output_format(tmp_path):
    clean, dirty = tmp_path / "clean.md", tmp_path / "dirty.md"
    clean.write_text(SHORT + "\n", encoding="utf-8")
    dirty.write_text("\n" + LONG + "\n", encoding="utf-8")
    assert run(clean) == (0, "", "")
    code, out, _ = run(clean, dirty)
    assert code == 1
    assert out.splitlines()[0].startswith(f"{dirty}:2: S 26 words:")
    code, out, _ = run("--summary", dirty)
    assert (code, out.strip()) == (1, f"{dirty}: S 1")
    assert run()[0] == 2
    assert run("--bogus", clean)[0] == 2
    assert run(tmp_path / "absent.md")[0] == 2


def test_allow_list_is_read_and_seeded():
    allowed = style.allowed_abbreviations()
    assert {"API", "URL", "JSON", "CLI", "PDF", "CI", "UTC"} <= allowed
    assert not any(a.startswith("#") for a in allowed)


def test_permission_is_in_settings_and_guards():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    guards = load(ROOT / "tools" / "security_guards.py", "security_guards")
    assert PERMISSION in settings["permissions"]["allow"]
    assert PERMISSION in guards.ALLOWED_PERMISSIONS


def test_an_empty_heading_is_read_by_its_level_and_any_content_counts(tmp_path):
    lines = ["---", "name: x", "---", "# Guide", "", "## Parts", "", "### One", "", "Text.", "",
             "## Table", "| A |", "|---|", "| 1 |", "## Quote", "> said", "## Code", "<pre>", "x", "</pre>",
             "## Import", "@records/RULES.md", "## Tag", "#hashtag", "## Empty", "", "", "#### Deeper",
             "## Same", "# Higher", "", "Text.", "## Last", ""]
    path = tmp_path / "doc.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    found = [(n, detail) for n, code, detail in style.check(path) if code == "EH"]
    assert found == [(29, 'nothing under "Deeper"'), (30, 'nothing under "Same"'),
                     (34, 'nothing under "Last"')]


SERIES_STEP = "Read the plan, the code and the tests."


def test_a_skills_numbered_steps_are_exempt_from_the_series_flag(tmp_path):
    """The owner's ruling: plain-writing's rule against an in-line series does not hold for a skill's steps.
    A skill's paragraphs and bullet items, and any other file's numbered items, are still read."""
    def flags(rel, text):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return [code for _, code, _ in style.check(path)]

    skill = ".claude/skills/demo/SKILL.md"
    assert flags(skill, f"# Demo\n\n1. {SERIES_STEP}\n2) Run the tests.\n") == []
    assert flags(skill, f"# Demo\n\n2) {SERIES_STEP}\n") == []
    assert flags(".claude/skills/close/SKILL.md.jinja", f"# Close\n\n1. {SERIES_STEP}\n") == []
    assert flags(skill, f"# Demo\n\n{SERIES_STEP}\n") == ["L"], "a paragraph of the skill"
    assert flags(skill, f"# Demo\n\n- {SERIES_STEP}\n") == ["L"], "a bullet item of the skill"
    assert flags(skill, f"# Demo\n\n1. Run it.\n\n{SERIES_STEP}\n") == ["L"], "a paragraph after the steps"
    assert flags("doc.md", f"# Doc\n\n1. {SERIES_STEP}\n") == ["L"], "a numbered item of another file"
    assert flags(".claude/skills/coordinator/standing_block.md", f"# Block\n\n1. {SERIES_STEP}\n") == ["L"]
    assert flags(skill, f"# Demo\n\n1. {LONG}\n") == ["S"], "the other flags still read a step"


def test_claude_md_import_line_is_not_prose(tmp_path):
    assert flags_of(tmp_path, "# Rules\n\n@records/RULES.md\n") == []
