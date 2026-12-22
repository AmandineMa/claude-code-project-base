"""Tests of tools/next_session.py: the record of the model and the effort level that the owner named for the next
fresh session, written only on the whole of one message the owner sent, or of one answer of theirs to a card,
and only when those words name each model and level recorded. The guard on a fresh session reads the record
(tests/test_guard_session_effort.py).

Each test builds a project with the tool, tools/relaunch.py and tools/transcript.py, and a session s9, as
tests/test_relaunch.py builds them (session_home()).
"""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_relaunch import card, in_session, said, session_home  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORDS = "Open the next session on Sonnet, effort max."
QUESTION = "Which effort level for the next session?"


CARD = card(QUESTION, "xhigh")


def session(tmp_path, *rows):
    """A project with the tool, and the transcript of session s9 holding `rows`."""
    return session_home(tmp_path, ("next_session.py", "relaunch.py", "transcript.py"), rows)[0]


def run(proj, *args):
    """(exit code, output) of python3 tools/next_session.py ARGS, in session s9."""
    return in_session(proj, str(proj / "tools/next_session.py"), *args)


def saved(proj):
    return json.loads((proj / ".claude/state/next_session.json").read_text(encoding="utf-8"))


def test_the_owner_s_whole_message_is_recorded_with_the_model_and_level_it_names(tmp_path):
    proj = session(tmp_path, said("Go on."), said(WORDS), *CARD)
    code, out = run(proj, "--model", "sonnet", "--effort", "max", "--words", "open the next session on   sonnet, "
                                                                              "EFFORT max.")
    assert code == 0 and 'the owner named the model "sonnet" and the effort level "max" for the next session' in out
    entry = saved(proj)["s9"]
    assert entry["model"] == "sonnet" and entry["effort"] == "max" and entry["recorded"].endswith("Z")
    assert entry["words"] == "open the next session on sonnet, EFFORT max."
    assert run(proj, "--effort", "xhigh", "--words", "xhigh")[0] == 0, "a card's answer"
    assert saved(proj) == {"s9": {**saved(proj)["s9"], "model": None, "effort": "xhigh", "words": "xhigh"}}, \
        "a new record of the session replaces the earlier one"


@pytest.mark.parametrize("args, why", [
    (("--effort", "max", "--words", "effort max."), "are not the whole of any message the owner sent in this session"),
    (("--effort", "xhigh", "--words", QUESTION), "are not the whole of any message the owner sent in this session"),
    (("--effort", "high", "--words", WORDS), 'the owner\'s words do not name the effort level "high"'),
    (("--model", "opus", "--effort", "max", "--words", WORDS), 'the owner\'s words do not name the model "opus"'),
    (("--model", "claude-sonnet-4-5", "--words", WORDS), 'do not name the model "claude-sonnet-4-5"'),
    (("--effort", "high", "--words", "xhigh"), 'do not name the effort level "high"'),
])
def test_a_fragment_a_card_s_question_or_words_that_do_not_name_the_choice_are_refused(tmp_path, args, why):
    proj = session(tmp_path, said(WORDS), *CARD)
    code, out = run(proj, *args)
    assert code == 1 and f"next_session: refused: {'the words ' if 'whole' in why else ''}" in out and why in out
    assert "Quote the whole of the owner's message, or of their answer to a card" in out
    assert not (proj / ".claude/state/next_session.json").exists()


def test_its_own_faults_and_a_wrong_command_line_exit_2(tmp_path):
    proj = session(tmp_path, said(WORDS))
    assert run(proj, "--words", WORDS)[0] == 2, "neither --model nor --effort"
    assert run(proj, "--effort", "ultra", "--words", WORDS)[0] == 2, "no level"
    assert run(proj, "--model", "son net", "--words", WORDS)[0] == 2, "no model's name"
    assert run(proj, "--effort", "max")[0] == 2, "no --words"
    code, out = run(proj, "--effort", "max", "--words", WORDS, "--session", "")
    assert code == 2 and "next_session: no session id" in out
    code, out = run(proj, "--effort", "max", "--words", WORDS, "--session", "s8")
    assert code == 2 and "next_session: no transcript of session s8" in out
    (proj / ".claude/state/next_session.json").mkdir(parents=True)
    code, out = run(proj, "--effort", "max", "--words", WORDS)
    assert code == 2 and "cannot be read or written (IsADirectoryError" in out


def test_the_record_is_read_by_session_and_checked_against_the_rows():
    import importlib.util
    spec = importlib.util.spec_from_file_location("next_session_t", ROOT / "tools/next_session.py")
    ns = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ns)
    rows = [said(WORDS)]
    assert ns.problem({"model": "sonnet", "effort": "max", "words": WORDS}, rows) is None
    assert ns.problem({"model": None, "effort": None, "words": WORDS}, rows) == \
        "it names neither a model nor an effort level"
    assert ns.problem("x", rows) == "its entry is not a JSON object"
    assert ns.problem({"model": "a b", "words": WORDS}, rows) == 'the model "a b" is no model\'s name'
    assert ns.names("effort xhigh.", "xhigh") and not ns.names("effort xhigh.", "high")
    assert not ns.names("maximum", "max") and ns.names("on MAX", "max")
