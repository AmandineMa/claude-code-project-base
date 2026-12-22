"""Tests of .claude/hooks/after_card.py: the owner's answers to a card are written word for word
into the job record, with the note to run the ruling checklist; with saved work orders, a card
that carries a plan's fingerprint and whose answer picks "Approve ..." records the approval in
the plan (tools/check_plan.py, rule 16); an answer that holds words of leaving or of being lost,
or asks what a word means, gets the note of tools/owner_notes.py, said as the owner's. A fault
says that the answers are not written, so that Claude writes them by hand, and is logged.

The input has the fields of Claude Code's hooks page, "PostToolUse input" (tests/hook_input.py
for the faults); its answers sit in "tool_response", as a card answered in use stored its result
(Claude Code 2.1.345). The questions and a failed call's error text are made up; the answers of
CARD_ANSWERS are the owner's own words."""
import json
import os
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_input  # noqa: E402
from test_after_agent import JOB, ROOT, project, run  # noqa: E402  the shared project

TOOLS = ("job_record.py", "project_paths.py", "hook_log.py", "owner_notes.py")
PLAN_TOOLS = ("check_plan.py", "relaunch.py", "transcript.py", "lean_check.py", "detect_codes.py", "code_allow.txt")
WORK_ORDERS = pytest.mark.skipif(not (ROOT / "tools" / "check_plan.py").is_file(), reason="no saved work orders")


def card(proj, question, options, answer, notes=None):
    response = {"answers": {question: answer}}
    if notes:
        response["annotations"] = {question: {"notes": notes}}
    return run(proj, "after_card.py", {
        "session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion",
        "tool_input": {"questions": [{"question": question, "options": [{"label": x} for x in options]}]},
        "tool_response": response})


def made(tmp_path, plan_tools=False):
    proj = project(tmp_path, hooks=("after_card.py", "answer_not_option.py"),
                   tools=TOOLS + (PLAN_TOOLS if plan_tools else ()))
    return proj


def test_the_answers_are_written_word_for_word(tmp_path):
    proj = made(tmp_path)
    code, out, err = card(proj, "Which formats first?", ["The two in use", "Every format"],
                          "The two in use\nbut keep the old one in mind", notes="ask me again in May")
    assert code == 0 and err == ""
    text = (proj / JOB).read_text(encoding="utf-8")
    assert "The owner's answers to a card, written by a hook" in text
    assert "> Which formats first?" in text
    assert "> The two in use\n> but keep the old one in mind" in text and "> ask me again in May" in text
    note = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "Run the ruling checklist (the skill coordinator, section 9)" in note and "today" in note


def test_without_a_job_record_the_note_says_to_record_them(tmp_path):
    proj = made(tmp_path)
    (proj / JOB).unlink()
    note = json.loads(card(proj, "Go on?", ["Yes", "No"], "Yes")[1])["hookSpecificOutput"]["additionalContext"]
    assert note.startswith("No job record was found for the owner's answers (no task has a job record)")


def test_a_closed_record_changed_last_is_not_written_into(tmp_path):
    """A failure the base met: the answers went into closed records. Here they go into the task's open record,
    JOB_t_2.md, though the closed JOB_t.md changed last, and though this session wrote in the closed one last."""
    proj = made(tmp_path)
    opened = proj / "work/t/JOB_t_2.md"
    opened.write_text("# Job t, continued\n", encoding="utf-8")
    closed = (proj / JOB).read_text(encoding="utf-8")
    os.utime(proj / JOB, (2_000_000_000, 2_000_000_000))
    for answer in ("Yes", "No"):
        code, out, err = card(proj, f"Go on, {answer}?", ["Yes", "No"], answer)
        assert code == 0 and err == ""
        assert "written word for word in work/t/JOB_t_2.md" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
        (proj / ".claude/state").mkdir(parents=True, exist_ok=True)
        (proj / ".claude/state/job_s1.json").write_text(json.dumps({"record": str(proj / JOB)}), encoding="utf-8")
    assert (proj / JOB).read_text(encoding="utf-8") == closed
    assert "> Go on, Yes?" in opened.read_text(encoding="utf-8") and "> Go on, No?" in opened.read_text(encoding="utf-8")


def test_with_several_tasks_and_nothing_to_choose_by_nothing_is_written(tmp_path):
    proj = made(tmp_path)
    (proj / "work/u").mkdir()
    (proj / "work/u/JOB_u.md").write_text("# Job u\n", encoding="utf-8")
    before = {p: p.read_text(encoding="utf-8") for p in (proj / "work").glob("*/JOB_*.md")}
    note = json.loads(card(proj, "Go on?", ["Yes", "No"], "Yes")[1])["hookSpecificOutput"]["additionalContext"]
    assert note.startswith("No job record was found for the owner's answers (this session has written in no job "
                           "record, the branch (none) is no task's wip/<task>, and 2 tasks have one (t, u)"), note
    assert {p: p.read_text(encoding="utf-8") for p in before} == before


# The owner's answers to cards, each with its place in the job record (the second audit, gap 4).
CARD_ANSWERS = [
    ("What is a parked branch", "JOB_base-v0.2_4.md:132", 'asks what "parked branch" means'),
    ("I don't understand how this option answers what you asked", "JOB_base-v0.2_4.md:298",
     "holds words of being lost"),
    ("What does it mean one list everyone can see?", "JOB_base-v0.2_4.md:430",
     'asks what "one list everyone can see" means'),
    ("made a new plan from the rulings. -> i don't understand we had a plan already",
     "JOB_base-v0.2_4.md:785", "holds words of being lost"),
]


@pytest.mark.parametrize("answer,place,note", CARD_ANSWERS)
def test_each_recorded_card_answer_gives_its_note(tmp_path, answer, place, note):
    proj = made(tmp_path)
    out = card(proj, "Which way?", ["Keep it (Recommended)", "Change it"], answer)[1]
    said = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert f"The owner's answer to the card {note}. An answer to a card is the owner's own." in said, place
    assert "an agent's report" not in said


def test_the_notes_typed_beside_an_option_are_read_too(tmp_path):
    proj = made(tmp_path)
    out = card(proj, "Which way?", ["Keep it (Recommended)", "Change it"], "Keep it (Recommended)",
               notes="I need to leave")[1]
    said = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "holds words of leaving" in said and "show them the plan and ask its open points now" in said


@pytest.mark.parametrize("answer", ["Leave them out (Recommended)", "Leave it out (Recommended)"])
def test_an_option_that_says_leave_gives_no_note(tmp_path, answer):
    proj = made(tmp_path)
    out = card(proj, "Which way?", [answer, "Keep them"], answer)[1]
    said = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "owner's answer to the card" not in said


BY_HAND = ("after_card: The owner's answers to this card are not written in the job record: write them word for word "
           "by hand in the job record today")


def faults(proj):
    log = proj / ".claude/state/hook_log.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    return [(x["session"], x["hook"], x["result"], x["check"]) for x in rows]


def test_a_failed_call_or_another_tool_says_nothing(tmp_path):
    proj = made(tmp_path)
    failed = hook_input.post_tool_use("AskUserQuestion", response="Error: the question was not shown")
    assert run(proj, "after_card.py", failed) == (0, "", "")
    assert run(proj, "after_card.py", hook_input.post_tool_use("Bash", response="ok")) == (0, "", "")


def test_a_card_with_no_answers_is_a_fault_that_says_to_write_them_by_hand(tmp_path):
    """No map of answers: the page documents one; the owner's answers would go unwritten (exit 2: Claude sees why)."""
    proj = made(tmp_path)
    data = hook_input.post_tool_use("AskUserQuestion", response={"questions": []})
    code, out, err = run(proj, "after_card.py", data)
    assert (code, out) == (2, "") and BY_HAND in err
    said = "ValueError: input not as documented: no map of answers in tool_response or tool_input"
    assert f"after_card: the hook itself failed ({said})" in err
    assert faults(proj) == [(hook_input.SESSION, "after_card", "fault", said)]
    assert "The owner's answers to a card" not in (proj / JOB).read_text(encoding="utf-8")


def test_a_question_with_no_text_answer_is_a_fault_after_the_others_are_written(tmp_path):
    proj = made(tmp_path)
    questions = [{"question": "Go on?", "options": [{"label": "Yes"}, {"label": "No"}]},
                 {"question": "Which day?", "options": [{"label": "Monday"}, {"label": "Friday"}]}]
    data = hook_input.post_tool_use("AskUserQuestion", given={"questions": questions},
                                    response={"questions": questions, "answers": {"Go on?": "Yes", "Which day?": 5}})
    code, out, err = run(proj, "after_card.py", data)
    assert code == 2 and "> Go on?\n" in (proj / JOB).read_text(encoding="utf-8")
    note = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "The owner's answers are written word for word" in note
    assert ("The owner's answer to «Which day?» is not in the hook's input as text, so it is not written in the job "
            "record: write it word for word by hand today") in note
    said = "ValueError: input not as documented: no text answer to «Which day?»"
    assert f"after_card: the hook itself failed ({said})" in err and BY_HAND not in err
    assert faults(proj) == [(hook_input.SESSION, "after_card", "fault", said)]


def test_a_fault_of_the_job_record_says_to_write_the_answers_by_hand(tmp_path):
    proj = made(tmp_path)
    (proj / "tools" / "job_record.py").write_text("raise RuntimeError('planted fault')\n", encoding="utf-8")
    code, out, err = card(proj, "Go on?", ["Yes", "No"], "Yes")
    assert (code, out) == (2, "") and BY_HAND in err
    assert faults(proj) == [("s1", "after_card", "fault", "RuntimeError: planted fault")]


def test_a_fault_in_the_notes_on_the_owner_s_words_is_said_and_logged(tmp_path):
    proj = made(tmp_path)
    (proj / "tools" / "owner_notes.py").write_text("raise RuntimeError('planted fault')\n", encoding="utf-8")
    code, out, err = card(proj, "Go on?", ["Yes", "No"], "Yes, but I need to leave")
    assert code == 2 and "> Yes, but I need to leave" in (proj / JOB).read_text(encoding="utf-8")
    assert "The owner's answers are written word for word" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "after_card: the hook itself failed (RuntimeError: planted fault)" in err and BY_HAND not in err
    assert faults(proj) == [("s1", "after_card", "fault", "RuntimeError: planted fault")]


def plan_project(tmp_path):
    proj = made(tmp_path, plan_tools=True)
    plan = {"task": "t", "approved": "", "cost": "about 100,000 tokens", "agents": [
        {"role": "writer", "agent_type": "opus-high", "brief": "work/t/briefs/BRIEF_build.md", "outside_reader": "none",
         "summary": "builds the parser", "writes": ["tools/parser.py"]}]}
    (proj / "work/t/PLAN_t.json").write_text(json.dumps(plan), encoding="utf-8")
    sys.path.insert(0, str(proj / "tools"))
    try:
        import check_plan
        return proj, check_plan.fingerprint(plan)
    finally:
        sys.path.pop(0)


@WORK_ORDERS
def test_an_approval_on_a_card_with_the_fingerprint_is_recorded(tmp_path):
    proj, fp = plan_project(tmp_path)
    question = f"Do you approve the plan below? Its fingerprint: {fp}."
    out = card(proj, question, ["Approve the plan (Recommended)", "Change it first"], "Approve the plan (Recommended)")[1]
    saved = json.loads((proj / "work/t/PLAN_t.json").read_text(encoding="utf-8"))
    assert saved["approved"] == "Approve the plan (Recommended)"
    assert [a["fingerprint"] for a in saved["approvals"]] == [fp]
    assert f"fingerprint {fp}) is recorded in the plan" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


@WORK_ORDERS
def test_the_approval_records_the_length_of_the_cost(tmp_path):
    """The plan's printout gives only the part of a cost added since this approval: it reads the length."""
    proj, fp = plan_project(tmp_path)
    card(proj, f"Approve the plan? Fingerprint {fp}.", ["Approve the plan", "Change it first"], "Approve the plan")
    saved = json.loads((proj / "work/t/PLAN_t.json").read_text(encoding="utf-8"))
    assert saved["approvals"][0]["cost_length"] == len("about 100,000 tokens")


@WORK_ORDERS
@pytest.mark.parametrize("answer", ["Change it first", "Approve the plan, or change it first", "not now"])
def test_another_answer_records_no_approval(tmp_path, answer):
    proj, fp = plan_project(tmp_path)
    card(proj, f"Approve the plan? Fingerprint {fp}.", ["Approve the plan", "Change it first"], answer)
    assert "approvals" not in json.loads((proj / "work/t/PLAN_t.json").read_text(encoding="utf-8"))


@WORK_ORDERS
def test_a_fingerprint_that_no_plan_has_now_is_said(tmp_path):
    proj, fp = plan_project(tmp_path)
    out = card(proj, "Approve the plan? Fingerprint 0badc0de.", ["Approve it", "No"], "Approve it")[1]
    assert "which no saved plan has now" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
