"""Tests of tools/lean_check.py, the shared check that a lean gives its reason.

The question hook, the card check and the plan check call it; their own tests cover how each
reads it. These tests cover the test itself: what names another option, what compares, and
look-alikes; and how a question says it asks no lean."""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lean_check", ROOT / "tools" / "lean_check.py")
lean = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lean)


def test_a_reason_that_neither_names_nor_compares_fails():
    assert not lean.gives_reason("It is checked and ready.", "Monday (recommended)", ["Next week"])
    assert not lean.gives_reason("", "Monday", ["Next week"])


def test_naming_the_other_option_passes():
    assert lean.gives_reason("Waiting until next week gains nothing.", "Monday", ["Next week"])
    assert lean.gives_reason("The rename can wait a release.", "Keep them", ["Rename now"])
    assert lean.gives_reason("The old tool's formats are unused.", "Two formats", ["Every format the old tool read"])


def test_comparing_passes():
    for reason in ("Sooner than waiting.", "Ship it rather than hold it.", "Ship it instead of holding it.",
                   "Prefer speed over polish.", "Unlike the other, it is ready.", "It is ready, whereas the other is not.",
                   "Compared with the other, it is ready.", "Speed versus polish: speed wins here."):
        assert lean.gives_reason(reason, "Monday", ["Next week"]), reason


def test_look_alikes_that_do_not_count():
    # a short or common word of the other label is not a clear part of it
    assert not lean.gives_reason("Keep the guide as it is.", "Monday", ["Keep it for now"])
    # a word both labels share does not tell them apart
    assert not lean.gives_reason("The names stay put.", "Keep old names", ["Keep new names"])
    # a comparison word inside another word is not one
    assert not lean.gives_reason("Thank the reviewers; the overview is done.", "Monday", ["Next week"])


def test_the_recommended_mark():
    assert lean.is_marked("Monday (recommended)") and lean.is_marked("Monday ( Recommended )")
    assert not lean.is_marked("Monday, as recommended by the team")
    assert lean.bare("Monday (recommended)") == "Monday"


def test_a_question_has_one_lean():
    q = {"options": [
        {"label": "Monday (recommended)", "description": "Monday rather than Friday: the team is in."},
        {"label": "Friday (recommended)", "description": "Friday rather than Monday: the build is done."},
    ]}
    flags = lean.card_question(q, {})
    assert any("more than one option" in f[2] for f in flags)
    q["options"][1]["label"] = "Friday"
    assert lean.card_question(q, {}) == []


def days(text="Which day suits you for the review?"):
    return {"question": text, "options": [{"label": "Monday", "description": "The start of the week."},
                                          {"label": "Friday", "description": "The end of the week."}]}


def test_a_shown_question_with_no_lean_says_so_in_its_text():
    flags = lean.shown_question(days())
    assert len(flags) == 1 and flags[0][:2] == ("options", "(recommended)") and "(no recommendation)" in flags[0][2]
    assert lean.shown_question(days("Which day suits you? ( No Recommendation )")) == []
    both = days("Which day suits you? (no recommendation)")
    both["options"][0].update(label="Monday (recommended)", description="Monday rather than Friday: the team is in.")
    assert [f[0] for f in lean.shown_question(both)] == ["question"]


def test_a_card_question_with_no_lean_says_so_twice():
    no_lean = {k: "no lean" for k in lean.PF5_KEYS}
    assert lean.card_question(days(), no_lean) != [], "its text does not say it"
    marked = days("Which day suits you? (no recommendation)")
    assert lean.card_question(marked, {}) != [], "its pf5 entry does not say it"
    assert lean.card_question(marked, no_lean) == []
