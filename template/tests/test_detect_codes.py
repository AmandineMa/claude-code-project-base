"""Tests of tools/detect_codes.py: each kind of code, a failing and a passing sample, versions after a
name, and the allow list read from tools/code_allow.txt."""
import importlib.util
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "detect_codes.py"
ALLOW_FILE = ROOT / "tools" / "code_allow.txt"
_spec = importlib.util.spec_from_file_location("detect_codes", SCRIPT)
detect = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(detect)


def flags(text):
    return [(kind, tok) for kind, tok, _ in detect.scan(text)]


@pytest.mark.parametrize("text,expected", [
    ("Row T-001 is done.", ("CODE", "T-001")),                       # a to-do row
    ("The away decision AFK-3 stands.", ("CODE", "AFK-3")),          # an away decision
    ("Under R24 we wait.", ("CODE", "R24")),                         # capital and digit
    ("The KPI moved.", ("CODE", "KPI")),                             # capitals only
    ("See log 5 first.", ("REF", "log 5")),
    ("Row 3 is open.", ("REF", "Row 3")),
    ("We keep decision 2.", ("REF", "decision 2")),
    ("Rows 3 and 4 wait.", ("REF", "Rows 3 and 4")),
    ("As in item 3.2 above.", ("REF", "3.2")),                       # a section number after a reference word
    ("See line 12.", ("REF", "line 12")),
    ("See § 4.", ("REF", "§ 4.")),
    ("We keep `release_flag` on.", ("NAME", "release_flag")),        # an internal name in backticks
])
def test_each_kind_is_flagged(text, expected):
    assert expected in flags(text)


@pytest.mark.parametrize("text", [
    "The guide is ready and checked.",
    "See section 3.2 of the guide.",                     # a named section
    "Version 1.4 is out; v 2.0 follows.",               # versions
    "It took 2.5 hours and 1.6 megabytes, 3.5% more.",  # amounts
    "It costs $1.50.",                                   # money
    "Edit `docs/guide.md` and `run.py` now.",            # paths in backticks
    "Read CLAUDE.md and BACKLOG.json first.",            # file names
    "The page https://example.org/T-001/3.2 is open.",   # a web address
    "The row is done; decision made.",                   # reference words without a number
])
def test_plain_text_passes(text):
    assert flags(text) == []


def test_allow_list_words_pass():
    words = ["PASS", "FAIL", "API", "URL", "JSON", "CLI", "CI", "PDF", "UTC", "OK", "TODO", "UTF-8"]
    for word in words:
        assert word in detect.ALLOW, word
    assert flags("The " + ", ".join(words) + " are fine.") == []


def test_a_word_left_out_of_the_allow_list_is_flagged():
    assert ("CODE", "SLA") in flags("The SLA holds.")


def test_allow_list_is_read_from_its_file_with_a_reason_each():
    assert detect.ALLOW == detect.read_allow(ALLOW_FILE)
    assert len(detect.ALLOW) >= 30
    assert all(reason for reason in detect.ALLOW.values()), detect.ALLOW


def copy_with_allow(tmp_path, allow_text, private_text=None):
    """A project of the test's own: the detector, the paths module and the allow files given."""
    tools = tmp_path / "tools"
    tools.mkdir(exist_ok=True)
    shutil.copy(SCRIPT, tools / "detect_codes.py")
    shutil.copy(ROOT / "tools" / "project_paths.py", tools / "project_paths.py")
    if allow_text is not None:
        (tools / "code_allow.txt").write_text(allow_text, encoding="utf-8")
    if private_text is not None:
        (tmp_path / "data").mkdir(exist_ok=True)
        (tmp_path / "data" / "code_allow.txt").write_text(private_text, encoding="utf-8")
    return tools / "detect_codes.py"


def test_editing_the_allow_file_changes_what_passes(tmp_path):
    script = copy_with_allow(tmp_path, "# comment line\nSLA  the owner reads it\n")
    assert run(["-"], "The SLA holds.\n", script) == (0, "")
    assert run(["-"], "The API holds.\n", script)[0] == 1     # a shipped word, removed from the file


def test_a_missing_allow_file_allows_no_word(tmp_path):
    script = copy_with_allow(tmp_path, None)
    assert run(["-"], "It is OK.\n", script) == (1, "CODE OK: It is OK.\n")


def test_the_private_folders_allow_file_is_read_when_the_folder_is_set(tmp_path, monkeypatch):
    script = copy_with_allow(tmp_path, "OK  a plain word\n", "ACME  the owner reads it\n")
    assert run(["-"], "ACME is OK.\n", script)[0] == 1          # no private folder: its file is not read
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    assert run(["-"], "ACME is OK.\n", script) == (0, "")       # both files are read
    assert run(["-"], "The SLA is OK.\n", script)[0] == 1        # a word in neither file is still flagged


def test_a_missing_private_allow_file_allows_nothing_more(tmp_path, monkeypatch):
    script = copy_with_allow(tmp_path, "OK  a plain word\n")
    monkeypatch.setenv("PROJECT_PATHS_PRIVATE", "data")
    assert run(["-"], "It is OK.\n", script) == (0, "")
    assert run(["-"], "ACME is OK.\n", script)[0] == 1


@pytest.mark.parametrize("text", [
    "Python 3.12 is installed.",               # a listed name
    "Python 3.12.1 is installed.",
    "Node 20.11 runs.",
    "We use Node.js 20.11 here.",
    "Claude Code 2.1.288 is out.",             # two dots after a capitalised word inside the sentence
    "We run Terraform 1.6.2 now.",
    "See Python 3.12 for the details.",        # a listed name between the lead word and the number
    "Deno 1.4 is out.",                        # a name not listed, with no lead word: no reference
    "the python 3.12 build",
])
def test_a_version_after_a_name_passes(text):
    assert flags(text) == []


@pytest.mark.parametrize("text", [
    "Your report scores 4.5.",                 # a score
    "It runs on a 3.2 GHz core.",              # a measurement
    "We moved to version 2.1 today.",          # a version, by its prefix
    "4.5 is the mean of the scores.",          # a number that starts a sentence is no list item
    "See section 4.1 of the guide.",           # "section" names the section: the existing rule
    "See 2.5 hours of video.",                 # an amount after a lead word
    "As in 3.2 above.",                        # the limit: a reference with no lead word passes
])
def test_a_dotted_number_with_no_lead_word_passes(text):
    assert flags(text) == []


@pytest.mark.parametrize("text,expected", [
    ("See item 3.2.", ("REF", "3.2")),         # a reference word before it
    ("See 3.2.", ("REF", "3.2")),              # a bare number at the end of a sentence
    ("See 3.2.1 now.", ("REF", "3.2.1")),      # two dots, but after the sentence's first word
    ("In item 3.2.1 we say so.", ("REF", "3.2.1")),
    ("Read rows 1.4 and 1.5.", ("REF", "1.4")),  # a plural reference word
    ("- 3.2 is still open.", ("REF", "3.2")),  # alone at the start of a list item
    ("* 3.2.1 waits.", ("REF", "3.2.1")),
    ("1) 4.1 is done.", ("REF", "4.1")),
    ("## 3.2 Scope", ("REF", "3.2")),          # a heading's number
])
def test_a_reference_is_still_flagged(text, expected):
    assert expected in flags(text)


def test_sentences_cut_at_stops_and_line_breaks():
    assert detect.sentences("One. Two!\nThree") == ["One.", "Two!", "Three"]


def run(args, stdin="", script=SCRIPT):
    r = subprocess.run([sys.executable, str(script)] + args, input=stdin, capture_output=True, text=True)
    return r.returncode, r.stdout


def test_command_line_flags_exit_1(tmp_path):
    f = tmp_path / "msg.md"
    f.write_text("Row T-001 is done.\n", encoding="utf-8")
    code, out = run([str(f)])
    assert code == 1 and out == "CODE T-001: Row T-001 is done.\n"


def test_command_line_reads_standard_input():
    assert run(["-"], "All plain words.\n") == (0, "")
    assert run(["-"], "See log 5.\n")[0] == 1


def test_command_line_usage_errors_exit_2(tmp_path):
    assert run([])[0] == 2
    assert run([str(tmp_path / "missing.md")])[0] == 2
