#!/usr/bin/env python3
"""PostToolUse hook on AskUserQuestion: an answer that is not an option is a question, not a decision.

When the owner answers a question by typing their own text, that text is not a choice
among the options: it is a question or a new instruction. This hook tells Claude so,
right beside the answer, so that it answers and puts the decision again if one is still
needed. It never blocks. Its own error comes to Claude after the question, and the hooks'
log stores it (tools/hook_log.py, fault()).

The rule, for each question asked:
- Picks an option: the answer, compared without case and with spaces made single, equals
  an option's label, starts with it, or holds it word for word (as whole words: the label
  "No" is not in "not now"), e.g., "Keep them (recommended)" or "keep them, but only for
  the first file". A label's words in brackets may be left out: "keep them" picks the
  label "Keep them (recommended)". For a question with several choices, an answer made
  only of labels joined by commas picks them.
- A label the answer rejects does not count: one that a negation stands before, with at
  most two words between them and no punctuation (NEGATION: not, never, nor, neither,
  without, except, cannot, a word ending in "n't", "rather than", "instead of"), e.g.,
  "Do not fix them", "don't want to fix them", "keep them rather than drop them".
- Not an option: no label is in the answer, or each label in it is rejected. Claude is
  told: "The owner's answer to «question» is not one of its options: treat it as a
  question or a new instruction; answer it, and put the decision again if one is still
  needed."
- Several options: a question with one choice, and the answer holds the labels of two or
  more options that it does not reject, e.g., "keep them or drop them". Claude is told
  that the answer does not pick one, and to put the decision again.
- Mixed: a label is in the answer, but the rest of it holds a question: a "?", or one
  of the words why, how, what, which, whether. Claude is told to answer the question
  first, and to put the decision again if the answer may change it.
- An empty answer, or a question with no options, gets nothing. So does a failed call,
  whose "tool_response" is its error text (the hooks page, "PostToolUse input").
- An input of another shape is a fault of the hook, said and logged: "tool_input" not an
  object, no map of answers, "questions" not a list, a question without its text, or a
  question whose answer is missing or is not text. The notes on the other answers come first.

Not taken: reading "but", "rather" or "instead" anywhere in the answer as mixed (round 4's
option). "Keep them, but only the first one" names an option and narrows it; a note there
would be a wrong one. Misses: a rejection with more words or a comma between it and the
label ("I don't think we should keep them"), and one in other words ("keep them is
wrong"). Wrong notes: an answer that rejects one of two options, and so accepts the other
("Don't drop them"), is told it is no option; the note's "if one is still needed" leaves
that call to Claude.

What it reads (Claude Code's hooks page): "tool_name"; "tool_input.questions", each with
"question" and "options", each option with "label" ("PreToolUse input", AskUserQuestion);
the answers, a map from a question's text to the answer, where multiple choices are
labels joined by commas. The page documents that map as "tool_input.answers"; it does not
give the shape of "tool_response" for this tool. The hook reads "tool_response.answers"
first, then "tool_input.answers", and the notes the owner typed beside an option, where
"tool_response.annotations" holds them as {question: {"notes": text}} (not documented:
read only if present). The context goes back as "hookSpecificOutput.additionalContext"
("PostToolUse decision control").
"""
import io
import json
import pathlib
import re
import sys

QUESTION = re.compile(r"\?|\b(why|how|what|which|whether)\b", re.I)
BRACKETS = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
# A negation, then at most two words and no punctuation, then the end of the text before a label.
NEGATION = re.compile(r"(?:\b(?:not|never|nor|neither|without|except|cannot|dont|doesnt|didnt|wont|cant|isnt|"
                      r"rather\s+than|instead\s+of)|\w+n['\u2019]t)(?:\s+[\w'\u2019]+){0,2}\s*$")
MARK = re.compile("\x00([\ue000-\uf8ff])\x01")   # an option's mark: a private-use character, no word character
CLAUSE_END = re.compile(r"[.,;:!?()\-\u2013\u2014]")


def norm(text):
    return " ".join(str(text).split()).casefold()


def rejects(before):
    """True when the text before a label, back to the last punctuation, ends with a negation."""
    return bool(NEGATION.search(CLAUSE_END.split(before)[-1]))


def judge(answer, labels, multi=False):
    """"pick", "mixed", "several", "other", or None for nothing to say."""
    text = norm(answer)
    forms = sorted({(v, i) for i, x in enumerate(labels) for v in (norm(x), norm(BRACKETS.sub(" ", str(x)))) if v},
                   key=lambda f: len(f[0]), reverse=True)
    if not text or not forms:
        return None
    rest = text
    for form, i in forms:
        rest = re.sub(rf"(?<!\w){re.escape(form)}(?!\w)", "\x00" + chr(0xE000 + i) + "\x01", rest)
    marks = list(MARK.finditer(rest))
    if not marks:
        return "other"
    before = MARK.split(rest)[0::2]   # the text before each label, back to the label before it
    kept = {m.group(1) for k, m in enumerate(marks) if not rejects(before[k])}
    rest = MARK.sub(" ", rest)
    if not kept:
        return "other"
    if not multi and len(kept) > 1:
        return "several"
    if multi and not rest.strip(" ,"):
        return "pick"
    return "mixed" if QUESTION.search(rest) else "pick"


def notes_of(response, question):
    ann = response.get("annotations") if isinstance(response, dict) else None
    item = ann.get(question) if isinstance(ann, dict) else None
    notes = item.get("notes") if isinstance(item, dict) else None
    return notes if isinstance(notes, str) else ""


def card(data):
    """The card as the hooks page documents it: ([(question, labels, multi)], answers, tool_response), the answers
    read from tool_response, then tool_input. Raises ValueError on input of another shape. The hook after a card
    (.claude/hooks/after_card.py) reads the card through it too."""
    given = data.get("tool_input")
    if not isinstance(given, dict):
        raise ValueError(f"input not as documented: tool_input is {type(given).__name__}, not an object")
    response = data.get("tool_response")
    answers = response.get("answers") if isinstance(response, dict) else None
    if not isinstance(answers, dict):
        answers = given.get("answers")
    if not isinstance(answers, dict):
        raise ValueError("input not as documented: no map of answers in tool_response or tool_input")
    questions = given.get("questions")
    if not isinstance(questions, list):
        raise ValueError(f"input not as documented: tool_input.questions is {type(questions).__name__}, not a list")
    out = []
    for q in questions:
        if not isinstance(q, dict) or not isinstance(q.get("question"), str):
            raise ValueError("input not as documented: a question is not an object with its text")
        labels = [o.get("label", "") for o in q.get("options") or [] if isinstance(o, dict)]
        out.append((q["question"], labels, bool(q.get("multiSelect"))))
    return out, answers, response


def unanswered(missing):
    """The error for the questions with no text answer, or None."""
    return ValueError("input not as documented: no text answer to " + ", ".join(f"«{q}»" for q in missing)) \
        if missing else None


def contexts(data):
    """(the notes on the card's answers, the questions whose answer is missing or is not text)."""
    questions, answers, response = card(data)
    out, missing = [], []
    for question, labels, multi in questions:
        answer = answers.get(question)
        if not isinstance(answer, str):
            missing.append(question)
            continue
        verdict = judge(answer, labels, multi)
        notes = notes_of(response, question)
        if verdict == "pick" and notes.strip() and QUESTION.search(notes):
            verdict = "mixed"
        if verdict == "other":
            out.append(f"The owner's answer to «{question}» is not one of its options: treat it as a question or a "
                       "new instruction; answer it, and put the decision again if one is still needed.")
        elif verdict == "mixed":
            out.append(f"The owner's answer to «{question}» names an option but also asks a question: answer the "
                       "question first, and put the decision again if the answer may change it.")
        elif verdict == "several":
            out.append(f"The owner's answer to «{question}» names more than one of its options, and the question "
                       "takes one: it does not pick one; put the decision again.")
    return out, missing


def main():
    data = json.load(sys.stdin)   # not JSON: a fault, said by the handler below
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}")
    if data.get("tool_name") != "AskUserQuestion" or isinstance(data.get("tool_response"), str):
        return   # another tool, or a failed call: its tool_response is its error text, and it has no answer
    found, missing = contexts(data)
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": " ".join(found)}}, ensure_ascii=False))
    if missing:
        raise unanswered(missing)   # after the notes on the other answers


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
            code = hook_log.fault("answer_not_option", RAW, error, default=2)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"answer_not_option: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 2
    sys.exit(code)
