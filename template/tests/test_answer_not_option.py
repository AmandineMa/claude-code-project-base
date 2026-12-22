"""Tests of .claude/hooks/answer_not_option.py: an answer that is not one of a question's options
is a question or an instruction, and the hook tells Claude so; an answer that picks an option
passes in silence. It never blocks; a fault of its own is said on its error output.

The input follows Claude Code's hooks page: "tool_input.questions" (each with "question" and
"options" with "label") and the answers, a map from question to answer. The map sits in
"tool_response", as a card answered in use stored its result (Claude Code 2.1.345, an object
with "questions" and "answers"), or in "tool_input", where the page documents it. The questions,
the answers and a failed call's error text are made up; a fault's input breaks one documented part
at a time.
"""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

import hook_input

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "answer_not_option.py"
Q = "Keep the two old reports?"
QUESTIONS = [{"question": Q, "header": "Reports", "multiSelect": False,
              "options": [{"label": "Keep them (recommended)", "description": "a"},
                          {"label": "Drop them", "description": "b"}]}]


def run(answer=None, where="response", payload=None, questions=QUESTIONS, extra=None):
    data = payload if payload is not None else {
        "hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion",
        "tool_input": {"questions": questions}, "tool_response": {"questions": questions}}
    if answer is not None:
        target = data["tool_response"] if where == "response" else data["tool_input"]
        target["answers"] = {Q: answer}
    if extra:
        data["tool_response"].update(extra)
    raw = data if isinstance(data, str) else json.dumps(data)
    r = subprocess.run([sys.executable, str(HOOK)], input=raw, capture_output=True, text=True)
    assert r.returncode == 0 and r.stderr == ""
    if not r.stdout.strip():
        return None
    out = json.loads(r.stdout)
    assert "decision" not in out, "the hook never blocks"
    assert out["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    return out["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("answer", ["Keep them (recommended)", "keep them", "Drop them.",
                                    "keep them, but only the first one", "Yes: Drop them",
                                    "Keep them rather than drop them", "Drop them, not keep them"])
def test_an_answer_that_picks_an_option_is_silent(answer):
    assert run(answer) is None


@pytest.mark.parametrize("answer", ["why not keep only some of them?", "Ask me again tomorrow", "keep", "Dropped"])
def test_an_answer_that_is_not_an_option_gets_the_context(answer):
    ctx = run(answer)
    assert ctx == (f"The owner's answer to «{Q}» is not one of its options: treat it as a question or a new "
                   "instruction; answer it, and put the decision again if one is still needed.")


@pytest.mark.parametrize("answer", ["keep them, but why not X?", "Drop them - how would we restore them later"])
def test_a_mixed_answer_gets_the_context_too(answer):
    ctx = run(answer)
    assert ctx and "asks a question" in ctx and Q in ctx


def test_whole_words_only():
    qs = [{"question": Q, "options": [{"label": "No"}, {"label": "Yes"}]}]
    assert run("Not now", questions=qs) is not None
    assert run("No.", questions=qs) is None


def test_several_choices_joined_by_commas_pick():
    qs = [{"question": Q, "multiSelect": True, "options": [{"label": "Keep them"}, {"label": "Drop them"},
                                                          {"label": "Archive"}]}]
    assert run("Keep them, Archive", questions=qs) is None
    assert run("Archive, and what about the third?", questions=qs) is not None


def test_answers_in_the_tool_input_are_read_too():
    assert run("why not?", where="input") is not None


def test_a_note_with_a_question_beside_an_option_gets_the_context():
    ctx = run("Keep them (recommended)", extra={"annotations": {Q: {"notes": "why are there two?"}}})
    assert ctx and "asks a question" in ctx


def test_nothing_to_say_is_silent():
    assert run("") is None
    assert run("anything", questions=[{"question": Q, "options": []}]) is None
    assert run(payload={"tool_name": "Bash", "tool_input": {}, "tool_response": {}}) is None
    failed = hook_input.post_tool_use("AskUserQuestion", response="Error: the question was not shown")
    assert run(payload=failed) is None, "a failed call: its tool_response is its error text (\"PostToolUse input\")"


def faulty(tmp_path, data):
    """(exit code, the note or None, error output, the hooks' log rows) of the hook in a throwaway project."""
    hook = tmp_path / ".claude" / "hooks" / "answer_not_option.py"
    hook.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(HOOK, hook)
    (tmp_path / "tools").mkdir(exist_ok=True)
    shutil.copy(ROOT / "tools" / "hook_log.py", tmp_path / "tools" / "hook_log.py")
    log = tmp_path / ".claude/state/hook_log.jsonl"
    if log.exists():
        log.unlink()
    r = subprocess.run([sys.executable, str(hook)], input=data if isinstance(data, str) else json.dumps(data),
                       capture_output=True, text=True)
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    note = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else None
    return r.returncode, note, r.stderr, rows


def card_input(questions=QUESTIONS, answers=None, **fields):
    data = hook_input.post_tool_use("AskUserQuestion", given={"questions": questions},
                                    response={"questions": questions, "answers": answers or {}})
    return dict(data, **fields)


@pytest.mark.parametrize("data, said", [
    (card_input(tool_input=5), "tool_input is int, not an object"),
    (card_input(tool_response={"questions": QUESTIONS}), "no map of answers in tool_response or tool_input"),
    (card_input(tool_input={"questions": "bad"}), "tool_input.questions is str, not a list"),
    (card_input(questions=[{"options": []}]), "a question is not an object with its text"),
    (card_input(answers={Q: 5}), "no text answer to «Keep the two old reports?»"),
    (card_input(answers={"another question": "Keep them"}), "no text answer to «Keep the two old reports?»"),
], ids=["tool_input-a-number", "no-answers", "questions-a-text", "a-question-without-text", "an-answer-a-number",
        "no-answer-to-the-question"])
def test_input_not_as_documented_is_a_logged_fault(tmp_path, data, said):
    code, note, err, rows = faulty(tmp_path, data)
    assert (code, note) == (2, None), "its own error after a tool: PostToolUse's code"
    assert f"answer_not_option: the hook itself failed (ValueError: input not as documented: {said})" in err
    assert [(x["session"], x["hook"], x["result"], x["check"]) for x in rows] == [
        (hook_input.SESSION, "answer_not_option", "fault", f"ValueError: input not as documented: {said}")]


def test_input_not_json_is_a_fault(tmp_path):
    code, note, err, rows = faulty(tmp_path, "not json")
    assert (code, note, rows) == (2, None, []) and "answer_not_option: the hook itself failed (JSONDecodeError" in err


def test_the_other_answers_get_their_notes_before_the_fault(tmp_path):
    other = "Which day?"
    questions = QUESTIONS + [{"question": other, "options": [{"label": "Monday"}, {"label": "Friday"}]}]
    code, note, err, rows = faulty(tmp_path, card_input(questions=questions, answers={Q: "Ask me again tomorrow"}))
    assert code == 2 and "is not one of its options" in note and Q in note
    assert "no text answer to «Which day?»" in err and [x["result"] for x in rows] == ["fault"]


def test_registered_after_every_question():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    groups = [g for g in hooks["PostToolUse"] if any("answer_not_option.py" in h["command"] for h in g["hooks"])]
    assert len(groups) == 1 and groups[0]["matcher"] == "AskUserQuestion"


# --- round 4, F10: a label the answer rejects, and two labels in an answer to a single choice -----

FIX = "Fix the three warnings?"
FIX_QS = [{"question": FIX, "options": [{"label": "Fix them (Recommended)"}, {"label": "Leave them"}]}]


def fix(answer, multi=False):
    qs = [dict(FIX_QS[0], multiSelect=multi)]
    data = {"tool_name": "AskUserQuestion", "tool_input": {"questions": qs},
            "tool_response": {"answers": {FIX: answer}}}
    return run(payload=data)


@pytest.fixture(scope="module")
def hook_module():
    """The hook's module, loaded once, for the cases that need no run of the hook."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("answer_not_option_module", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LABELS = ["Fix them (Recommended)", "Leave them"]


def test_an_answer_that_rejects_the_label_is_not_an_option():
    assert "is not one of its options" in fix("Do not fix them")


@pytest.mark.parametrize("answer", ["don't want to fix them", "Never fix them.", "I would rather not fix them",
                                    "Don\u2019t fix them"])
def test_each_rejection_reads_as_no_option(hook_module, answer):
    assert hook_module.judge(answer, LABELS) == "other"


def test_two_labels_in_an_answer_to_a_single_choice():
    ctx = fix("Fix them or leave them")
    assert ctx and "more than one of its options" in ctx and FIX in ctx


def test_two_labels_read_as_several_for_one_choice_and_as_a_pick_for_several(hook_module):
    assert hook_module.judge("fix them; leave them for now", LABELS) == "several"
    assert hook_module.judge("Fix them, Leave them", LABELS, multi=True) == "pick"
    assert hook_module.judge("1", ["1", "2"]) == "pick", "a label of digits never matches inside another's mark"


# --- test 12 of the test-gaps report: inputs with and without each optional part ------------------

FULL = {"question": Q, "header": "Reports", "multiSelect": False,
        "options": [{"label": "Keep them (recommended)", "description": "a"}, {"label": "Drop them", "description": "b"}]}


@pytest.mark.parametrize("drop", [None, "header", "multiSelect", "description"])
@pytest.mark.parametrize("where", ["response", "input"])
def test_each_optional_part_of_a_question_may_be_absent(drop, where):
    q = {k: v for k, v in FULL.items() if k != drop}
    if drop == "description":
        q["options"] = [{"label": o["label"]} for o in FULL["options"]]
    assert run("keep them", where=where, questions=[q]) is None
    assert "is not one of its options" in run("Ask me again tomorrow", where=where, questions=[q])


def test_no_tool_response_reads_the_answers_in_the_input():
    data = {"tool_name": "AskUserQuestion", "tool_input": {"questions": QUESTIONS, "answers": {Q: "Not sure yet"}}}
    assert "is not one of its options" in run(payload=data)


@pytest.mark.parametrize("notes,said", [(None, False), ("", False), ("keep the newer one first", False),
                                        ("which one is newer?", True)])
def test_notes_beside_an_option_with_and_without_a_question(notes, said):
    extra = {"annotations": {Q: {"notes": notes}}} if notes is not None else {"annotations": {}}
    ctx = run("Keep them (recommended)", extra=extra)
    assert (ctx is not None and "asks a question" in ctx) is said
