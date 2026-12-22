#!/usr/bin/env python3
"""PreToolUse hook on AskUserQuestion: each question is checked for plain words and for its
lean's reason before the owner sees it, and an approval card against the plan's printout. It
runs in every project. It checks the questions as the call puts them; for an approval card it
also reads the saved plan and the stop hook's record of the last turn's final reply (item 4).

The call's input (Claude Code's hooks page, "PreToolUse input", AskUserQuestion) holds
"questions": one to four questions, "each with a `question` string, short `header`,
`options` array, and optional `multiSelect` flag"; each option has a "label" and a
"description". For each question:

1. No internal code. Its question, its header, and each option's label and description go
   through the stop hook's own check for codes: code_flags() of
   .claude/hooks/stop_guard.py, which runs tools/detect_codes.py. So a question and a final
   reply get the same check, by the same code. That function sets aside code marks, fenced
   code, quoted lines and web addresses, and passes no code for a gloss beside it
   (records/RULES.md, section 2).
2. Its lean. tools/lean_check.py reads the question as shown (its shown_question()): the
   option whose label holds "(recommended)", in any letter case, must say why it beats
   another option of the question. A question with no such option passes only when its
   question text holds "(no recommendation)", as when Claude only needs a fact the owner
   knows; that module's docstring gives the test and its limit.
3. Not asked before. A question whose words, spaces and letter case set aside, are those of a
   question the owner already answered in the same task is refused, with that answer. The
   answered questions are those the hook after a card wrote into the job records of the
   current task (tools/job_record.py: current() gives the open job record of the session's
   task, answered_questions() reads its task's records). A question reworded passes: the
   check reads words, not sense. With no job record, nothing is compared.
4. An approval card, with saved work orders (tools/check_plan.py present): a question that
   carries a plan's fingerprint ("fingerprint" and 8 hexadecimal digits, FINGERPRINT of
   .claude/hooks/after_card.py, the hook that records the approval) and an option whose label
   begins with "Approve". It is refused:
   - when no saved plan has that fingerprint now (check_plan.py, plan_of());
   - when the reply that ended the session's last turn does not hold the plan's whole
     printout, word for word: the output of check_plan.py --plain on that plan now, its path
     given from the project's folder (check_plan.py, plain()). That reply is the one the stop
     hook recorded last (stop_guard.py, last_reply(); its docstring, "The record of the last
     reply"). The comparison is the stop hook's (stop_guard.py, printout_span(); its docstring,
     "The plan's printout", says what it sets aside and where the printout may stand), so what
     stands around the printout is not read; any word changed, added inside or left out refuses
     the card. A refusal says whether the printout's last line (PRINTED of stop_guard.py) was
     there, so that a printout cut short or summed up is told from one not pasted. The stop hook
     lets a printout pasted as plain text, as the skill coordinator asks, through its checks of
     prose and records it; a reply it sends back is not recorded;
   - when no reply is recorded, when the reply recorded is of the card's own turn, which then
     went on, or when the card's turn has no prompt id (stop_guard.py, turn_prompt()): the
     hook fails closed;
   - when the question does not quote the printout's line "Can start now:", the words after
     its colon, spaces and letter case set aside (check_plan.py, start_line()).
   The refusal gives the command that prints the plan, and says to end a turn with its output,
   pasted as plain text, and to put the card in the next turn. Why the reply that ended an
   earlier turn, and no text
   of the card's own turn: the question tool's description, as Claude Code (v2.1.348) gives it
   to Claude, says that the owner "may see only the question dialog: tool results and text you
   wrote earlier in this turn may not be on their screen while it is open". In cloud sessions,
   text written between tool calls has reached the owner cut to a short summary, or only after
   the card, and after a restart it was at times missing from the transcript too, which may lag
   behind the turn when a hook fires (the hooks page; stop_guard.py quotes it in its fourth
   check). The last message of a turn has reached the owner whole, and the stop hook receives
   it as last_assistant_message. So this check reads no text from the transcript, and no
   second check after the card (after_card.py) is needed.

Exit 0: the questions go on to the owner. Exit 2: they are refused, and the reason on
stderr, which names each field and what it holds, goes back to Claude. Each refusal is
written to the hooks' log, tools/hook_log.py.

The hook fails closed. A broken input (no JSON object, or no tool name; no list of
questions; a question or an option of another shape), stop_guard.py or lean_check.py missing
or failing to load, or an error of its own exits 2, and the reason names this hook and the
error. The settings give it "onFailure": "block" (from Claude Code v2.1.295), so the
questions are refused as well when the hook does not start or runs past its 30 seconds. It
stops no other tool, so Bash or the edit tools repair its files.

With saved cards on, the card hook beside it (check_card_hook.py) runs on the same call.
Each makes its own check: the card hook finds the saved card that holds the questions and
runs the card check on that file; this hook reads the questions themselves. Both must pass.

Limits. A pattern reads the words, not their sense: a code of a shape the detector does not
know passes, and a reason that names another option passes however weak it is. It does not
check a question's facts. An approval card is read by its fingerprint and its option "Approve":
one put without them is not read as one, and the hook after the card records no approval from
it either. It sees only the AskUserQuestion tool: a question asked in a plain
reply is read by the stop hook instead.
"""
import importlib.util
import io
import json
import pathlib
import re
import sys

HOOKS = pathlib.Path(__file__).resolve().parent
ROOT = HOOKS.parents[1]
STOP_HOOK = HOOKS / "stop_guard.py"
LEAN_CHECK = ROOT / "tools" / "lean_check.py"
JOB_RECORD = ROOT / "tools" / "job_record.py"
AFTER_CARD = HOOKS / "after_card.py"   # FINGERPRINT and APPROVE: what makes a card an approval card
PLAN_CHECK = ROOT / "tools" / "check_plan.py"
NAME = "Refused by the question check, .claude/hooks/check_question_hook.py"


class Broken(ValueError):
    pass


def load(name, path):
    """A module of this project, loaded from its file, with no bytecode written beside it."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def text(value, what, required=False):
    """A field's text; "" for an absent field that may be absent. Broken on any other value."""
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise Broken(f"{what} is not a text")
    return value


def fields(questions):
    """[(where, its text)] for each text the owner sees, in order. Broken on another shape."""
    if not isinstance(questions, list) or not questions:
        raise Broken("the call's input holds no list of questions")
    found = []
    for i, q in enumerate(questions, 1):
        if not isinstance(q, dict) or not isinstance(q.get("options"), list):
            raise Broken(f"question {i} is not an object with a list of options")
        found.append((f"question {i}, its question", text(q.get("question"), f"question {i}'s text", True)))
        found.append((f"question {i}, its header", text(q.get("header"), f"question {i}'s header")))
        for j, o in enumerate(q["options"], 1):
            if not isinstance(o, dict):
                raise Broken(f"question {i}, option {j} is not an object")
            where = f"question {i}, option {j}'s"
            found.append((f"{where} label", text(o.get("label"), f"{where} label", True)))
            found.append((f"{where} description", text(o.get("description"), f"{where} description")))
    return found


def lean_field(field):
    """lean_check's name of a field in words: "options", "question" or "option<n>.description"."""
    m = re.fullmatch(r"option(\d+)\.(\w+)", field)
    return f"option {m.group(1)}'s {m.group(2)}" if m else f"its {field}"


def problems(questions, stop, lean):
    """(the code lines, the lean lines) of the refusal; both empty when the questions pass."""
    codes = []
    for where, value in fields(questions):
        for sentence, flags in stop.code_flags({"last_assistant_message": value}):
            codes.append(f"- {where}: {', '.join(flags)}, in: \"{sentence}\"")
    leans = []
    for i, q in enumerate(questions, 1):
        for field, token, why in lean.shown_question(q):
            leans.append(f"- question {i}, {lean_field(field)} ({token}): {why}")
    return codes, leans


def words(value):
    return " ".join(str(value).split()).casefold()


def asked_before(questions, session):
    """The lines of the refusal for each question the owner already answered in the current task."""
    if not JOB_RECORD.is_file():
        return []
    job = load("job_record", JOB_RECORD)
    answered = job.answered_questions(job.current(session, ROOT))
    out = []
    for i, q in enumerate(questions, 1):
        for asked, answer, path in answered:
            if words(asked) == words(q.get("question", "")):
                out.append(f"- question {i}, answered in {path.relative_to(ROOT)}: \"{answer[:300]}\"")
                break
    return out


def approval_problems(questions, data, stop):
    """The lines of the refusal for each approval card (item 4 of the docstring); [] when there is none, or
    without saved work orders."""
    if not PLAN_CHECK.is_file():
        return []
    after = load("after_card", AFTER_CARD)
    cards = []
    for i, q in enumerate(questions, 1):
        m = after.FINGERPRINT.search(q.get("question", ""))
        if m and any(after.APPROVE.match(o.get("label", "")) for o in q["options"]):
            cards.append((i, q, m.group(1)))
    if not cards:
        return []
    plan = load("check_plan", PLAN_CHECK)
    last = stop.last_reply(data.get("session_id"), ROOT)
    prompt = stop.turn_prompt(data)
    out = []
    for i, q, fp in cards:
        path = plan.plan_of(fp, ROOT)
        if path is None:
            out.append(f"- question {i}: no saved plan has the fingerprint {fp} now, so the plan changed after its "
                       "printout. Print it again (python3 tools/check_plan.py <the plan> --plain), end your turn with "
                       "its output, and put the card with the new fingerprint in the next turn.")
            continue
        command = f"python3 tools/check_plan.py {path.relative_to(ROOT).as_posix()} --plain"
        then = (f"Run {command} and end your turn with its whole output, unchanged, pasted as plain text, never in "
                "a code block (the skill coordinator, section 2.1, item 3). The stop hook sets that printout aside in "
                "its checks of your prose, but not in those of web addresses and of files made for the owner. A "
                "message the stop hook sends back is not recorded. Put the card again in the next turn.")
        if last is None:
            out.append(f"- question {i}: no message of yours is recorded as the last of a turn of this session, so "
                       "the hook cannot see that the owner read the plan's printout. The stop hook records the last "
                       "message of each turn it lets end (.claude/hooks/stop_guard.py, last_reply()); a message it "
                       "sent back, or one after which the turn went on, is not recorded, and a record lost or "
                       f"damaged counts as none. {then}")
        elif prompt is None or last[1] == prompt:
            why = ("this turn's prompt id cannot be read" if prompt is None else
                   "your last recorded message is of this card's own turn, which went on after it")
            out.append(f"- question {i}: the printout counts only as the last message of an earlier turn than the "
                       f"card's, and {why}. Text written in a card's own turn can reach the owner cut to a short "
                       f"summary. {then}")
        elif stop.printout_span(last[0], plan.plain(path, path.relative_to(ROOT).as_posix())[0]) is None:
            if stop.PRINTED + fp in last[0]:
                out.append(f"- question {i}: your last message, which ended the turn before this card, holds the last "
                           f"line of the printout of the plan with the fingerprint {fp}, but not the whole printout "
                           f"word for word. The owner approves what they read. {then} If you pasted it whole, the "
                           "printout changed since (an agent finished, say): print it again.")
            else:
                out.append(f"- question {i}: your last message, which ended the turn before this card, does not hold "
                           f"the printout of the plan with the fingerprint {fp} (its last line, \"{stop.PRINTED}{fp}. "
                           "...\"). The owner reads the whole printout as the last message of a turn, before the card. "
                           f"{then}")
        line = plan.start_line(path)
        if words(line.split(":", 1)[1].strip().rstrip(".")) not in words(q.get("question", "")):
            out.append(f"- question {i}: it does not quote the printout's line \"{line}\". Put that line's words, "
                       "after its colon, in the question, so that the card says what the approval starts.")
    return out


def log(data, refusal):
    """The refusal in the hooks' log, or, with no refusal, the pass of a card this hook refused earlier in the session
    (tools/hook_log.py, record(), which says a failed write itself). A log that cannot be loaded is said on the error
    output; it never changes the check's answer."""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import hook_log
    except Exception as error:
        print(f"check_question_hook: the hooks' log could not be loaded ({type(error).__name__}: {error}), so this "
              f"{'refusal' if refusal else 'pass'} is not logged.", file=sys.stderr)
        return
    if refusal is None:
        hook_log.record("check_question_hook", data, None, ROOT)
        return
    kinds = [k for k, mark in (("internal codes", "by internal codes"), ("a lean without its reason", "A lean lacks"),
                               ("a question answered before", "already answered"),
                               ("an approval card against its printout", "An approval card")) if mark in refusal]
    hook_log.record("check_question_hook", data, f"Refused: {', '.join(kinds) or 'the question check'}.", ROOT)


def reason(codes, leans, repeats=(), approvals=()):
    parts = [f"{NAME}: the owner has not seen these questions."]
    if codes:
        parts.append("They name items by internal codes, which the owner cannot read:\n" + "\n".join(codes) + "\n"
                     "Put each in plain words: name the thing by what it is, not by its code, its number or its "
                     "abbreviation. A code with its meaning beside it still counts. Not read: code marks, fenced "
                     "code, quoted lines and web addresses.")
    if leans:
        parts.append("A lean lacks its reason, or a question its lean:\n" + "\n".join(leans))
    if repeats:
        parts.append("It asks again what the owner already answered, word for word:\n" + "\n".join(repeats) +
                     "\nUse that answer. If something changed since, the question is a new one: say in it what "
                     "changed.")
    if approvals:
        parts.append("An approval card goes to the owner only after a turn that ended with the plan's whole printout "
                     "in its last message, and it quotes the printout's line \"Can start now:\" (the skill "
                     "coordinator, section 2.1, item 3):\n" + "\n".join(approvals))
    parts.append("Put the questions again once each is fixed.")
    return "\n".join(parts)


def main():
    data = json.loads(sys.stdin.read())
    if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
        raise Broken("the hook's input is not a JSON object with a tool_name")
    if data["tool_name"] != "AskUserQuestion":
        return 0
    tool_input = data.get("tool_input")
    questions = tool_input.get("questions") if isinstance(tool_input, dict) else None
    stop = load("stop_guard", STOP_HOOK)
    codes, leans = problems(questions, stop, load("lean_check", LEAN_CHECK))
    repeats = asked_before(questions, data.get("session_id"))
    approvals = approval_problems(questions, data, stop)
    if codes or leans or repeats or approvals:
        refusal = reason(codes, leans, repeats, approvals)
        log(data, refusal)
        print(refusal, file=sys.stderr)
        return 2
    log(data, None)
    return 0


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        print(f"{NAME}: the hook itself failed, or its input is broken ({type(error).__name__}: {error}). The "
              "questions are not shown until it works. It does not stop Bash or the edit tools: repair its files with "
              "them, and tell the owner what failed.", file=sys.stderr)
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("check_question_hook", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"check_question_hook: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
