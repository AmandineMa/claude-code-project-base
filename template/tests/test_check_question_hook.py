"""Tests of .claude/hooks/check_question_hook.py: before the owner sees a question, its texts are read
for internal codes by the stop hook's own check, and its lean for its reason by tools/lean_check.py;
an approval card is refused without the plan's whole printout, word for word (as plain text, in quote marks
or a code block), in the reply that ended an earlier turn, as the stop hook recorded it; or without its line
"Can start now:"; or with a fingerprint no plan has.

The hook runs as Claude Code runs it, its JSON on stdin, in a temporary copy of the files it loads. Its input
has the fields of Claude Code's hooks page, "PreToolUse input" for AskUserQuestion; the questions are made up.
Each refusal is logged, and so is the pass of a card refused earlier in the session (tools/hook_log.py)."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ".claude/hooks/check_question_hook.py"
PARTS = (HOOK, ".claude/hooks/stop_guard.py", "tools/detect_codes.py", "tools/code_allow.txt",
         "tools/project_paths.py", "tools/lean_check.py", "tools/hook_log.py")
FAILED = "the hook itself failed, or its input is broken"

GOOD = {
    "question": "Shall we publish the guide on Monday or wait a week for the review?",
    "header": "Release day",
    "multiSelect": False,
    "options": [
        {"label": "Monday (Recommended)", "description": "The guide is checked and ready, a week sooner than waiting."},
        {"label": "Next week", "description": "Wait for the second reader's review."},
    ],
}


@pytest.fixture
def project(tmp_path):
    for rel in PARTS:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    return tmp_path


def question(**changes):
    q = json.loads(json.dumps(GOOD))
    q.update(changes)
    return q


def ask(project, *questions, raw=None, tool="AskUserQuestion"):
    payload = raw if raw is not None else json.dumps({
        "session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": tool,
        "tool_input": {"questions": list(questions or [GOOD])}})
    r = subprocess.run([sys.executable, str(project / HOOK)], input=payload, capture_output=True, text=True)
    assert r.stdout == ""
    return r.returncode, r.stderr


def with_option(n, **changes):
    q = question()
    q["options"][n].update(changes)
    return q


def test_a_plain_question_with_its_lean_passes(project):
    assert ask(project) == (0, "")
    assert ask(project, GOOD, question(header="Second one")) == (0, "")


def logged(project):
    log = project / ".claude/state/hook_log.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    return [(x["session"], x["hook"], x["act"], x["result"], x["check"]) for x in rows]


def test_a_refusal_and_the_pass_after_it_are_both_logged(project):
    """The close reads each refusal followed by a passing retry of the same act (tools/hook_log.py, counts)."""
    assert ask(project, question(header="T-001"))[0] == 2
    assert ask(project) == (0, "")
    assert ask(project) == (0, ""), "a pass with no refusal before it is not logged"
    assert logged(project) == [("s1", "check_question_hook", "card", "refused", "internal codes."),
                               ("s1", "check_question_hook", "card", "passed", "")]


def test_a_log_that_cannot_be_loaded_is_said(project):
    (project / "tools" / "hook_log.py").write_text("raise RuntimeError('planted fault')\n", encoding="utf-8")
    assert ask(project) == (0, "check_question_hook: the hooks' log could not be loaded (RuntimeError: planted fault), "
                               "so this pass is not logged.\n")


FIELDS = {
    "question": (question(question="Shall we close T-001 on Monday or wait a week?"), "question 1, its question"),
    "header": (question(header="T-001"), "question 1, its header"),
    "label": (with_option(1, label="Next week, after T-001"), "question 1, option 2's label"),
    "description": (with_option(1, description="Wait for the review of T-001."), "question 1, option 2's description"),
}


@pytest.mark.parametrize("field", FIELDS)
def test_a_code_in_any_field_is_refused(project, field):
    q, where = FIELDS[field]
    code, err = ask(project, q)
    assert code == 2 and where in err and '"T-001" (a code or an abbreviation)' in err
    assert "Refused by the question check" in err and "owner has not seen these questions" in err


def test_a_code_in_the_second_question_names_it(project):
    code, err = ask(project, GOOD, question(header="KPI"))
    assert code == 2 and "question 2, its header" in err and "question 1" not in err


def test_a_code_with_its_meaning_beside_it_is_still_refused(project):
    code, err = ask(project, question(header="T-001, the release row"))
    assert code == 2 and '"T-001"' in err


def test_what_the_stop_hook_sets_aside_passes(project):
    """Code marks, fenced code, quoted lines and web addresses, as for a final reply."""
    q = question(question="Shall we close `T-001` on Monday or wait a week?", header="`T-001`")
    q["options"][1]["label"] = "Next week, after `T-001`"
    q["options"][1]["description"] = ("Wait for the review at https://example.org/T-001.\n> T-001 is quoted here.\n"
                                      "```\nT-001\n```")
    assert ask(project, q) == (0, "")


def test_a_lean_without_its_reason_is_refused(project):
    code, err = ask(project, with_option(0, description="The guide is checked and ready."))
    assert code == 2 and "question 1, option 1's description (Monday)" in err and "no reason" in err


def test_two_leans_are_refused(project):
    code, err = ask(project, with_option(1, label="Next week (recommended)",
                                         description="Next week rather than Monday: the review is done."))
    assert code == 2 and "more than one option" in err


def test_a_question_with_no_lean_says_so(project):
    plain = question(question="Which day suits you for the review?",
                     options=[{"label": "Monday", "description": "The start of the week."},
                              {"label": "Friday", "description": "The end of the week."}])
    code, err = ask(project, plain)
    assert code == 2 and "question 1, its options" in err and '"(no recommendation)"' in err
    assert ask(project, dict(plain, question="Which day suits you for the review? (No recommendation)")) == (0, "")
    both = with_option(0)
    both["question"] += " (no recommendation)"
    code, err = ask(project, both)
    assert code == 2 and "keep the one that holds" in err


def test_other_tools_pass(project):
    assert ask(project, tool="Bash") == (0, "")


BROKEN = ["", "not json", "[]", '{"hook_event_name": "PreToolUse"}', '{"tool_name": "AskUserQuestion"}',
          '{"tool_name": "AskUserQuestion", "tool_input": {"questions": []}}',
          '{"tool_name": "AskUserQuestion", "tool_input": {"questions": "Ship it?"}}',
          '{"tool_name": "AskUserQuestion", "tool_input": {"questions": ["Ship it?"]}}',
          '{"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "Ship it?", "options": ["Yes"]}]}}',
          '{"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "Ship it?", "options": '
          '[{"label": 3, "description": "x"}]}]}}']


@pytest.mark.parametrize("raw", BROKEN)
def test_a_broken_input_is_refused(project, raw):
    code, err = ask(project, raw=raw)
    assert code == 2 and FAILED in err and "check_question_hook.py" in err


@pytest.mark.parametrize("part", [".claude/hooks/stop_guard.py", "tools/lean_check.py", "tools/detect_codes.py"])
def test_a_missing_part_refuses(project, part):
    (project / part).unlink()
    code, err = ask(project)
    assert code == 2 and FAILED in err and "Bash or the edit tools" in err


def test_the_codes_check_is_the_stop_hooks_own(project):
    """The hook calls the stop hook's code_flags(): a change there changes what the hook refuses."""
    stop = project / ".claude/hooks/stop_guard.py"
    text = stop.read_text(encoding="utf-8")
    planted = text.replace("def code_flags(data):\n", "def code_flags(data):\n    return [('a planted flag', ['X'])]\n"
                           "\n\ndef unused(data):\n", 1)
    assert planted != text
    stop.write_text(planted, encoding="utf-8")
    code, err = ask(project)
    assert code == 2 and "a planted flag" in err


def test_wired_in_every_project_and_blocks_on_failure():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entries = [h for g in settings["hooks"]["PreToolUse"] if g.get("matcher") == "AskUserQuestion"
               for h in g["hooks"] if "check_question_hook.py" in h["command"]]
    assert len(entries) == 1 and entries[0].get("onFailure") == "block"


def test_a_question_already_answered_word_for_word_is_refused(project):
    for rel in ("tools/job_record.py", "tools/hook_log.py"):
        shutil.copy(ROOT / rel, project / rel)
    sys.path.insert(0, str(project / "tools"))
    try:
        import project_paths
        work = project_paths.work()
    finally:
        sys.path.remove(str(project / "tools"))
    record = project / work / "t" / "JOB_t.md"
    record.parent.mkdir(parents=True)
    record.write_text("# Job t\n\n### 2026-01-01 - The owner's answers to a card, written by a hook\n\nThe question:\n\n"
                      "> Shall we publish the guide on Monday or wait a week\n> for the review?\n\n"
                      "The owner's answer, word for word:\n\n> Monday\n", encoding="utf-8")
    code, err = ask(project)
    assert code == 2 and "already answered, word for word" in err and f"answered in {work}/t/JOB_t.md: \"Monday\"" in err
    assert (project / ".claude/state/hook_log.jsonl").is_file()
    assert ask(project, question(question="Shall we publish the guide on Monday, now that the review is in?")) == (0, "")



# --- item 4: an approval card, against the printout in the reply that ended the last turn -------------

PLAN_TOOLS = (".claude/hooks/after_card.py", "tools/check_plan.py", "tools/relaunch.py", "tools/transcript.py",
              "tools/check_agent_types.py")
LIVE = ("Do you approve the plan with fingerprint {fp}: two code builders side by side (each with a check, a "
        "correction and a final check), then the weighing, then one text round on the rules file and the skills "
        "after your rulings on the weighing, then the documents round; about 3.0 to 3.8 million tokens, seven to "
        "ten hours before the documents round?")
STOP_HOOK = ".claude/hooks/stop_guard.py"
RECORD = ".claude/state/last_reply_s1.json"


def in_tools(project, code, *args):
    return subprocess.run([sys.executable, "-c", code, *args], cwd=project / "tools", capture_output=True, text=True,
                          check=True).stdout.strip()


@pytest.fixture
def planned(project):
    """The project with a saved plan of two agents; (project, its fingerprint, its line "Can start now:")."""
    if not (ROOT / "tools" / "check_plan.py").is_file():
        pytest.skip("without saved work orders there is no approval card")
    for rel in PLAN_TOOLS:
        shutil.copy(ROOT / rel, project / rel)
    work = project / in_tools(project, "import project_paths; print(project_paths.work())") / "t"
    work.mkdir(parents=True)
    plan = {"task": "t", "goal": "Fix the parser.", "cost": "an hour", "approved": "", "agents": [
        {"role": "builder", "agent_type": "opus-high", "brief": "work/t/briefs/BRIEF_a.md", "outside_reader": "none",
         "writes": ["work/t/reports/BUILD_a.md", "tools/a.py"]},
        {"role": "verifier", "agent_type": "verifier", "brief": "work/t/briefs/BRIEF_b.md", "after": [1],
         "writes": ["work/t/reports/VERIFY_a.md"]}]}
    path = work / "PLAN_t.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    fp = in_tools(project, "import check_plan, sys; print(check_plan.fingerprint(check_plan.read_plan(sys.argv[1])))",
                  str(path))
    line = in_tools(project, "import check_plan, sys; print(check_plan.start_line(sys.argv[1]))", str(path))
    return project, fp, line


def approval(question_text):
    return question(question=question_text, header="Approval", options=[
        {"label": "Approve (Recommended)", "description": "The work starts today, a week sooner than a change."},
        {"label": "Change it", "description": "Say what to change first."}])


def stop_at(project, reply, prompt="p0", session="s1", transcript=None):
    """The stop of a turn whose last message is `reply`: the stop hook run as Claude Code runs it, by default with
    no transcript; (its exit code, its output)."""
    payload = {"session_id": session, "prompt_id": prompt, "hook_event_name": "Stop", "stop_hook_active": False,
               "last_assistant_message": reply}
    if transcript is not None:
        payload["transcript_path"] = str(transcript)
    r = subprocess.run([sys.executable, str(project / STOP_HOOK)], input=json.dumps(payload), capture_output=True,
                       text=True)
    assert r.stderr == "", r.stderr
    return r.returncode, r.stdout


def ended(project, reply, prompt="p0", session="s1"):
    """A turn that ended with `reply`: the stop hook lets the stop go ahead, and so records the reply."""
    assert stop_at(project, reply, prompt, session) == (0, "")


def ask_in(project, *questions, prompt="p1", transcript=None):
    """The card put in the turn `prompt`, by default a later turn than the reply's; with prompt None, the input
    gives no prompt id."""
    payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion",
               "tool_input": {"questions": list(questions)}}
    if prompt is not None:
        payload["prompt_id"] = prompt
    if transcript is not None:
        payload["transcript_path"] = str(transcript)
    return ask(project, raw=json.dumps(payload))


def printout(fp):
    """A text that ends as the printout ends, with its last line, but is not the printout."""
    return f"**The plan of the job \"t\"**\n\nThe plan check passes.\n\n{PRINTED_LINE.format(fp=fp)}"


def printed(project):
    """The plan's whole printout, as the coordinator runs it from the project's folder."""
    return subprocess.run([sys.executable, "tools/check_plan.py", "work/t/PLAN_t.json", "--plain"], cwd=project,
                          capture_output=True, text=True).stdout


PRINTED_LINE = "The plan's fingerprint: {fp}. It covers the whole plan; the approval card carries it in its question."
NO_RECORD = "no message of yours is recorded as the last of a turn of this session"
THEN = ("PLAN_t.json --plain and end your turn with its whole output, unchanged, pasted as plain text, never in a "
        "code block")


def test_an_approval_card_after_a_turn_that_ended_with_its_printout_passes(planned):
    project, fp, line = planned
    assert line == "Can start now: agent 1 (builder)."
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    text = printed(project)
    assert text.rstrip().splitlines()[-1].startswith(f"The plan's fingerprint: {fp}.")
    ended(project, f"The plan, for your approval on a card in my next turn:\n\n{text}\nThe card follows.")
    assert json.loads((project / RECORD).read_text(encoding="utf-8"))["prompt"] == "p0"
    assert ask_in(project, q) == (0, "")


def test_the_printout_in_quote_marks_a_code_block_or_a_quote_passes(planned):
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    text = printed(project).strip()
    quoted = "\n".join("> " + x if x else ">" for x in text.splitlines())
    for shown in (f"The plan:\n\n\u201c{text}\u201d", f"The plan:\n\n```text\n{text}\n```\n\nThe card follows.",
                  f"The plan:\n\n{quoted}", f"\"{text}\""):
        ended(project, shown)
        assert ask_in(project, q) == (0, ""), shown[:80]


def test_a_plain_printout_at_a_turn_s_end_is_recorded_and_its_card_passes_in_the_next_turn(planned):
    """The owner's ruling: the printout is pasted as plain text. With the turn in the transcript, the stop hook sets
    the printout aside and lets it through, its words on decisions and the sentence that names the decision
    included; it records the reply. The next turn's first stop with no card is sent back once, the record kept, and
    the card put then passes."""
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    text = printed(project).strip()
    closing = ("Context: 40,000 tokens, 10% of the window; never compacted. A fresh session should take over: no, "
               "since the next step is short.")
    transcript = project / "session.jsonl"

    def turns(*pids):
        rows = [{"type": "user", "promptId": pid, "timestamp": "2026-12-05T10:00:00.000Z",
                 "message": {"role": "user", "content": "Plan it."}} for pid in pids]
        transcript.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    turns("p0")
    told = "The approval card comes in the next turn; it holds the decision on the plan below."
    assert stop_at(project, f"{told}\n\n{text}\n\n{closing}", "p0", transcript=transcript) == (0, "")
    turns("p0", "p1")
    code, out = stop_at(project, f"The wait ended.\n\n{closing}", "p1", transcript=transcript)
    assert code == 0 and "no approval card that carries its fingerprint" in json.loads(out)["reason"]
    assert ask_in(project, q, prompt="p1") == (0, "")


CLOSING = ("Context: 40,000 tokens, 10% of the window; never compacted. A fresh session should take over: no, since "
           "the next step is short.")


def one_turn(project, pid="p0"):
    transcript = project / "session.jsonl"
    transcript.write_text(json.dumps({"type": "user", "promptId": pid, "timestamp": "2026-12-05T10:00:00.000Z",
                                      "message": {"role": "user", "content": "Plan it."}}) + "\n", encoding="utf-8")
    return transcript


def test_the_printout_then_the_closing_line_in_one_message_passes(planned):
    """A failure the base met: the closing line on the context follows the printout in the same message
    (the skill coordinator, section 2.1, item 3). The stop hook lets that message through and records it; the
    question check finds the printout in it, the line after it set aside."""
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    reply = f"{printed(project).strip()}\n\n{CLOSING}"
    assert stop_at(project, reply, "p0", transcript=one_turn(project)) == (0, "")
    assert json.loads((project / RECORD).read_text(encoding="utf-8"))["reply"] == reply
    assert ask_in(project, q) == (0, "")


def test_a_closing_line_in_a_message_of_its_own_leaves_the_card_refused(planned):
    """The case of entry 5: the turn's last message is the closing line alone, so the reply recorded holds no
    printout."""
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    assert stop_at(project, CLOSING, "p0", transcript=one_turn(project)) == (0, "")
    code, err = ask_in(project, q)
    assert code == 2 and f"does not hold the printout of the plan with the fingerprint {fp}" in err


def test_a_transcript_that_lost_the_turn_s_texts_does_not_refuse_the_card(planned):
    """After a restart, texts written between tool calls were missing from the transcript (the known fault): the
    check reads the stop hook's record, and the turn's prompt id from the transcript when the input lacks it."""
    project, fp, line = planned
    ended(project, printed(project))
    rows = [{"type": "user", "promptId": "p0", "message": {"role": "user", "content": "Plan it."}},
            {"type": "user", "promptId": "p1", "message": {"role": "user", "content": "Go on."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "c1",
                                                                                "name": "Bash", "input": {}}]}}]
    transcript = project / "session.jsonl"
    transcript.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    assert ask_in(project, q, prompt=None, transcript=transcript) == (0, "")


def test_a_printout_cut_short_or_changed_is_refused(planned):
    """The owner's ruling: the card is refused unless the whole printout is pasted, word for word."""
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    text = printed(project)
    assert "agents finished" in text
    for shown in (printout(fp), text.replace("agents finished", "agents done", 1),
                  "\n".join(x for x in text.splitlines() if not x.startswith("1. "))):
        ended(project, shown)
        code, err = ask_in(project, q)
        assert code == 2 and "holds the last line of the printout of the plan with the fingerprint " \
            f"{fp}, but not the whole printout word for word" in err, err
        assert THEN in err and "Put the card again in the next turn." in err


def test_the_job_record_s_live_card_without_its_printout_is_refused(planned):
    """Session 18: four approval cards went to the owner with summaries in place of the printout."""
    project, fp, line = planned
    q = approval(LIVE.format(fp=fp) + f" {line}")
    ended(project, "The plan's change, in short: two builders, then the weighing.")
    code, err = ask_in(project, q)
    assert code == 2 and f"does not hold the printout of the plan with the fingerprint {fp}" in err
    assert THEN in err


def test_a_printout_in_the_card_s_own_turn_does_not_count(planned):
    """A reply recorded at a stop of the card's own turn: the turn went on after it, so the owner may have seen it
    cut to a summary."""
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    ended(project, printed(project), prompt="p1")
    code, err = ask_in(project, q, prompt="p1")
    assert code == 2 and "your last recorded message is of this card's own turn" in err and THEN in err


def test_a_later_reply_without_the_printout_takes_its_place(planned):
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    ended(project, printed(project), prompt="p0")
    ended(project, "The parser's tests pass.", prompt="p1")
    code, err = ask_in(project, q, prompt="p2")
    assert code == 2 and "does not hold the printout" in err


def test_a_reply_the_stop_hook_sends_back_does_not_count(planned):
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? {line}")
    ended(project, printed(project), prompt="p0")
    code, out = stop_at(project, printed(project) + "\nThe row T-001 is next.", prompt="p0")
    assert code == 0 and json.loads(out)["decision"] == "block"
    assert not (project / RECORD).exists()
    code, err = ask_in(project, q)
    assert code == 2 and NO_RECORD in err and "a message it sent back" in err


def test_with_no_reply_recorded_an_approval_card_is_refused(planned):
    project, fp, line = planned
    code, err = ask_in(project, approval(f"Do you approve the plan, fingerprint {fp}? {line}"))
    assert code == 2 and NO_RECORD in err and THEN in err


def test_another_session_s_reply_does_not_count(planned):
    project, fp, line = planned
    ended(project, printed(project), session="s2")
    code, err = ask_in(project, approval(f"Do you approve the plan, fingerprint {fp}? {line}"))
    assert code == 2 and NO_RECORD in err


def test_a_record_that_cannot_be_read_or_names_another_session_is_refused(planned):
    project, fp, line = planned
    ended(project, printed(project))
    whole = json.loads((project / RECORD).read_text(encoding="utf-8"))
    for bad in ("not json", json.dumps(dict(whole, session="s2")), json.dumps({"session": "s1", "prompt": "p0"})):
        (project / RECORD).write_text(bad, encoding="utf-8")
        code, err = ask_in(project, approval(f"Do you approve the plan, fingerprint {fp}? {line}"))
        assert code == 2 and NO_RECORD in err, bad[:40]


def test_with_no_prompt_id_an_approval_card_is_refused(planned):
    project, fp, line = planned
    ended(project, printed(project))
    code, err = ask_in(project, approval(f"Do you approve the plan, fingerprint {fp}? {line}"), prompt=None)
    assert code == 2 and "this turn's prompt id cannot be read" in err


def test_a_card_that_names_other_agents_than_the_line_is_refused(planned):
    project, fp, line = planned
    q = approval(f"Do you approve the plan printed above, fingerprint {fp}? Can start now: agent 2 (verifier).")
    ended(project, printed(project))
    code, err = ask_in(project, q)
    assert code == 2 and f"does not quote the printout's line \"{line}\"" in err
    assert "does not hold the printout" not in err and "word for word" not in err


def test_a_fingerprint_no_plan_has_is_refused(planned):
    project, fp, line = planned
    other = "0" * 8 if fp != "0" * 8 else "1" * 8
    q = approval(f"Do you approve the plan printed above, fingerprint {other}? {line}")
    ended(project, printout(other))
    code, err = ask_in(project, q)
    assert code == 2 and f"no saved plan has the fingerprint {other} now" in err and "in the next turn" in err


def test_a_card_without_the_approve_option_or_the_fingerprint_is_not_read(planned):
    project, fp, line = planned
    no_approve = question(question=f"Shall the plan with fingerprint {fp} start on Monday or wait a week?")
    assert ask_in(project, no_approve) == (0, "")
    no_fingerprint = approval("Do you approve the plan as printed?")
    assert ask_in(project, no_fingerprint) == (0, "")
