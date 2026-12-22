#!/usr/bin/env python3
"""PostToolUse hook on AskUserQuestion: the owner's answers written into the job record, and
the approval of a saved plan recorded.

1. The answers. After the owner answers a question card, the hook writes each question and
   the owner's answer, word for word, with the notes they typed beside an option, into the
   job record as an entry of its own. It then tells the coordinator to run the ruling
   checklist (the skill coordinator, section 9) on each answer that rules something. Which
   job record: the record of the plan a card approves; else tools/job_record.py's choose():
   the open record of the task this session wrote in last, else of the task its branch
   wip/<task> names, else of the one task with job records. It never writes into a closed
   record, and no file time decides. When nothing says which task the session works on, no
   record is written: the hook's message gives the reason, and the coordinator records the
   answers by hand.
2. The plan's approval, with saved work orders. When a question carries a plan's
   fingerprint ("fingerprint" and then 8 hexadecimal digits, as the plan's printout gives
   it), and the owner's answer picks the option whose label begins with "Approve", the hook
   finds the plan of the work folder whose fingerprint that is (check_plan.py, plan_of(), which
   the question hook also uses), and records the approval
   with tools/check_plan.py's record_approval() (its rule 16), which also keeps what the
   plan's printout needs to give only the part of a cost or a goal added since this approval. The launch hook then lets the
   plan's agents through. A fingerprint that no plan has now is said to the coordinator:
   the plan changed after its printout, so the printout and the card are put again.
3. The owner's own words. Each answer, with the notes typed beside it, goes through
   tools/owner_notes.py, the module the hook on a typed message uses. When an answer says the
   owner is leaving or lost, or puts a question on a word's meaning, that module gives its
   note; the note says the answer is the owner's, as a card's answer always is.

What it reads (Claude Code's hooks page): session_id; tool_input.questions, each with its
question and options; the answers, read as .claude/hooks/answer_not_option.py reads them
(tool_response.answers, then tool_input.answers, and tool_response.annotations for the
notes), whose judge() also tells whether an answer picks the approval option. Its output
goes back as "hookSpecificOutput.additionalContext". It never blocks. If reading the answer
fails, Claude is told why, and the log counts a fault (tools/hook_log.py, fault()). A fault
before the answers are written says that they are not written, so that Claude writes them by
hand. Input of another shape than the hooks page documents is such a fault (answer_not_option's
card()); a question with no text answer is one too, said after the other answers are written. A
fault in the notes on the owner's words is said and logged; the card's other notes still come.
A failed call has no answer (its tool_response is the error text), and the hook says nothing.
"""
import datetime
import io
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
FINGERPRINT = re.compile(r"fingerprint\b[^0-9a-f\n]{0,40}\b([0-9a-f]{8})\b", re.I)
APPROVE = re.compile(r"^\s*approve", re.I)


def answered(data):
    """([(question, labels, answer, notes)] for each question answered with text, [each other question]), read
    by answer_not_option.card(), which raises ValueError on input of another shape."""
    import answer_not_option as aon
    questions, answers, response = aon.card(data)
    out, missing = [], []
    for question, labels, multi in questions:
        if isinstance(answers.get(question), str):
            out.append((question, labels, answers[question], aon.notes_of(response, question)))
        else:
            missing.append(question)
    return out, missing


def approves(answer, labels):
    """True when the answer picks the option whose label begins with "Approve", and no other."""
    import answer_not_option as aon
    mine = [x for x in labels if APPROVE.match(x)]
    others = [x for x in labels if not APPROVE.match(x)]
    return bool(mine) and aon.judge(answer, mine) == "pick" and aon.judge(answer, others) in ("other", None)


def record_approvals(items, said):
    """Records each approval a card gives; returns the job record of the plan approved, or None."""
    script = ROOT / "tools" / "check_plan.py"
    record = None
    for question, labels, answer, notes in items:
        m = FINGERPRINT.search(question)
        if not m or not approves(answer, labels) or not script.is_file():
            continue
        import check_plan
        found = check_plan.plan_of(m.group(1), ROOT)
        if found is None:
            said.append(f"The card approved the fingerprint {m.group(1)}, which no saved plan has now: the plan changed "
                        "after its printout. Print the plan again (--plain), end a turn with it as plain text, and "
                        "put its approval again in a later turn (the skill coordinator, section 2.1, item 3).")
            continue
        words = answer + (f" (notes: {notes})" if notes.strip() else "")
        check_plan.record_approval(found, words, datetime.datetime.now().isoformat(timespec="seconds"))
        said.append(f"The owner's approval of {found.relative_to(ROOT)} (fingerprint {m.group(1)}) is recorded in "
                    "the plan; its agents can be launched.")
        import job_record
        record = job_record.record_of_task(found.parent.name, ROOT) or record
    return record


BY_HAND = ("The owner's answers to this card are not written in the job record: write them word for word by hand in "
           "the job record today, and run the ruling checklist (the skill coordinator, section 9) on each answer that "
           "rules something.")


def main():
    data = json.load(sys.stdin)   # not JSON: a fault, said by the handler below with BY_HAND
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}")
    if data.get("tool_name") != "AskUserQuestion" or isinstance(data.get("tool_response"), str):
        return   # another tool, or a failed call: its tool_response is its error text, and it has no answer
    try:
        import job_record
        items, missing = answered(data)
        said = []
        session = data.get("session_id")
        record = record_approvals(items, said) if items else None
        why = ""
        if items and record is None:
            record, why = job_record.choose(session, ROOT)
        lines = []
        for question, labels, answer, notes in items:
            lines += [job_record.QUESTION_HEAD, ""] + job_record.quoted(question) + ["", job_record.ANSWER_HEAD, ""]
            lines += job_record.quoted(answer) + [""]
            if notes.strip():
                lines += ["Their notes beside it:", ""] + job_record.quoted(notes) + [""]
        written = bool(items) and job_record.append(record, "The owner's answers to a card", lines, session, ROOT)
    except Exception:  # the answers are not written: said with the fault, so that Claude writes them by hand
        print(f"after_card: {BY_HAND}", file=sys.stderr)
        raise
    if written:
        said.append(f"The owner's answers are written word for word in {written.relative_to(ROOT)} (by the hook after "
                    "the card). Run the ruling checklist (the skill coordinator, section 9) on each answer that rules "
                    "something, today.")
    elif items:
        said.append(f"No job record was found for the owner's answers{f' ({why})' if why else ''}: record them word "
                    "for word in the open job record of the task they concern, today, and run the ruling checklist "
                    "(the skill coordinator, section 9).")
    faults = []
    try:
        import owner_notes
        for question, labels, answer, notes in items:
            typed = "\n".join(x for x in (answer, notes) if x.strip())
            said += [n for n in owner_notes.notes(typed, session, ROOT, owner_notes.CARD) if n not in said]
    except Exception as error:  # a fault in the notes on the owner's words: said and logged; the other notes stay
        faults.append(error)
    if missing:
        said.append("The owner's answer to " + ", ".join(f"«{q}»" for q in missing) + " is not in the hook's input as "
                    "text, so it is not written in the job record: write it word for word by hand today, and run the "
                    "ruling checklist (the skill coordinator, section 9).")
        import answer_not_option as aon
        faults.append(aon.unanswered(missing))
    if said:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n".join(said)}}))
    if faults:
        import hook_log
        sys.stdout.flush()
        sys.exit(max(hook_log.fault("after_card", data, error, ROOT, default=2) for error in faults))


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        main()
        code = 0
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("after_card", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"after_card: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
