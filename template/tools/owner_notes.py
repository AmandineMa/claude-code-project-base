#!/usr/bin/env python3
"""owner_notes.py: the words that say the owner is leaving, is lost or asks what a word
means, and the note the coordinator gets for each. Shared, never copied.

Two hooks load this module: .claude/hooks/owner_message.py on each message typed to the
coordinator, and .claude/hooks/after_card.py on each answer to a question card, with the
notes typed beside an option. So both read the same words, kept here alone.

What it finds, in any letter case, a curly apostrophe read as a straight one:
1. Leaving (LEAVING): "I'll be away", "I'm away", "going away", afk, overnight, "while
   I'm gone", "I'll be back", "back tomorrow", "back later", "back in" with a time ("back
   in two hours"), "I need to leave", "I have to go", "I need to go", "I must go". Its note
   gives the rule of records/RULES.md, section 6: show them the plan and ask its open
   points now. With saved work orders it adds the printout of the current job's plan,
   python3 tools/check_plan.py <plan> --plain; the current job is the one whose record this
   session wrote last (tools/job_record.py). A printout longer than MAX_PLAN characters is
   cut in its middle: a line says how much is left out and gives the command that prints
   the whole, and the printout's last lines stay, with the plan check's verdict and the
   plan's fingerprint. The note names the plan check's exit code when it is not 0, and says
   when the plan check could not run, did not end within PLAN_SECONDS or printed nothing.
2. Lost (LOST): "I'm lost", "lost track", confused, "I don't understand", "I didn't
   understand", "what is going on", "I don't follow", "not following", "I lack context".
   Its note gives the rule of the skill coordinator, section 11, item 3: stop, and say in
   five plain lines where things stand.
3. A word asked about (WORD): "what does X mean", "what does it mean X", "what do you mean
   by X", "what is a X", "what is the X", "what's a X", "X = ..., right?". The note adds the
   entry of X in GLOSSARY.md, a heading "## X" in any letter case, a plural "s" set aside, or
   a line saying the glossary has none. It gives the rule of the skill coordinator, section
   11, item 8: answer, then add the word to the glossary or correct its entry.

Whose words. The event of a typed message also fires on a background agent's report and on
a message from another session (Claude Code's hooks page, UserPromptSubmit). So the note on
a message says the words are the owner's or an agent's, and gives the rule for the case
where they are the owner's. An answer to a card is the owner's own, and its note says so.
Each note states facts and the rule's place; it gives no order.

Limits. The patterns read words, not sense. The owner may say the same thing in other words,
which pass. "what is the plan?" is read as a word asked about. A word after "go" or "leave"
from NOT_LEAVING marks another sense ("I have to go through the list", "I need to leave a
note"), and such a sentence is no leaving; a word of another sense not on that list is read as
leaving. Single loose words ("leave", "lost", "mean") are not read: answers to cards often hold
"Leave them out".

As a module: notes(text, session, root, source) gives the notes on one text, source MESSAGE
or CARD, in the order above; glossary_entry() and plan_printout() serve it.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MESSAGE, CARD = "message", "card"

# Words after "go" or "leave" that make it no leaving: "I have to go through the list", "I need to leave a note".
NOT_LEAVING = (r"(?!\s+(?:through|over|back|on|ahead|with|into|for|to|via|and|further|deeper|beyond|up|down|in|"
               r"a|an|the|it|them|this|that|these|those|some|out|room|space|my|your|our|his|her|their|\w+ing)\b)")
LEAVING = re.compile(r"\b((?:i'?ll be|i will be|i'?m|i am|be|going) away|afk|overnight|while i'?m gone|while i am gone|"
                     r"i'?ll be back|i will be back|back tomorrow|back later|"
                     r"i (?:need|have|must|'?ve got|got) to (?:leave|go)" + NOT_LEAVING + r"|i must (?:leave|go)"
                     + NOT_LEAVING + r"|back in (?:about |around )?(?:an?|one|two|three|four|five|six|ten|a few|half an|"
                     r"\d+(?:[.,]\d+)?) ?(?:h|hrs?|hours?|min(?:ute)?s?|days?|weeks?))\b", re.I)
LOST = re.compile(r"\b((?:i'?m|i am|feel|getting) lost|lost track|confused|"
                  r"i (?:don'?t|do not|didn'?t|did not) (?:understand|follow)|(?:i'?m |i am )?not following|"
                  r"i lack (?:the )?context|what(?:'s| is) going on)\b", re.I)
_Q = "[\"'`“”]?"
WORD = re.compile(r"what does it mean,?\s+" + _Q + r"(\w[\w' -]{0,60}?)" + _Q + r"\s*(?:[?.!]|$)"
                  r"|what does (?!it\b)(?:the word |the term )?" + _Q + r"(\w[\w' -]{0,40}?)" + _Q + r" mean\b"
                  r"|what do you mean by " + _Q + r"(\w[\w' -]{0,40}?)" + _Q + r"(?:[?.!,]|$)"
                  r"|what(?:'s| is) (?:an?|the) " + _Q + r"(\w[\w'-]{0,30}(?: [\w'-]{1,30}){0,2})" + _Q
                  + r"(?:[?.!,]|$)"
                  r"|(?:^|[.!?]\s+)" + _Q + r"(\w[\w' -]{0,40}?)" + _Q + r"\s*=\s*[^=?\n]{1,200}?,?\s*right\s*\?",
                  re.I | re.M)
MAX_ENTRY = 1500
# The plan's printout in a note: Claude Code moves a hook's text over 10,000 characters to a file that Claude is not
# asked to read (its hooks page), so the printout keeps MAX_PLAN characters, its last TAIL_PLAN ones among them.
MAX_PLAN = 6000
TAIL_PLAN = 1200
PLAN_SECONDS = 20   # under the 30 seconds the settings give the hook after a card, which reads the same notes

WHOSE = {MESSAGE: "It is the owner's, or an agent's report: the hook cannot tell them apart.",
         CARD: "An answer to a card is the owner's own."}
RULE = {
    "leaving": "If the owner is leaving, the rule is to show them the plan and ask its open points now "
               "(records/RULES.md, section 6).",
    "lost": "If the owner is lost, the rule is to stop and say where things stand in five lines, in plain words "
            "(the skill coordinator, section 11, item 3).",
    "word": "If the owner asks, the rule is to answer, then add the word to GLOSSARY.md or correct its entry "
            "(the skill coordinator, section 11, item 8).",
}


def glossary_entry(word, root=ROOT):
    """The glossary's entry of `word` (its heading and text), or None."""
    try:
        text = (pathlib.Path(root) / "GLOSSARY.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    want = {word.casefold().strip(), word.casefold().strip().rstrip("s")}
    for m in re.finditer(r"^## (.+?)\s*$(.*?)(?=^## |\Z)", text, re.M | re.S):
        name = m.group(1).casefold()
        if name in want or name.rstrip("s") in want:
            body = f"## {m.group(1)}\n{m.group(2).strip()}"
            return body[:MAX_ENTRY] + (" ..." if len(body) > MAX_ENTRY else "")
    return None


def cut(printout, command):
    """The printout within MAX_PLAN characters: its head, a line on the cut, then its last lines, whole."""
    if len(printout) <= MAX_PLAN:
        return printout
    tail = printout[-TAIL_PLAN:]
    tail = tail.split("\n", 1)[1] if "\n" in tail else tail
    head = printout[:MAX_PLAN - len(tail)].rsplit("\n", 1)[0]
    left = len(printout) - len(head) - len(tail)
    return (f"{head}\n\n[The hook cut the printout here: {left:,} of its {len(printout):,} characters are left out. "
            f"The whole printout: {command}]\n\n{tail}")


def plan_printout(session, root=ROOT):
    """The paragraph of a note on the current job's plan: its printout (cut()), or what kept the hook from
    printing it; None when the session has no current job with a plan."""
    sys.path.insert(0, str(pathlib.Path(root) / "tools"))
    import job_record
    script = pathlib.Path(root) / "tools" / "check_plan.py"
    record = job_record.current(session, root)
    if record is None or not script.is_file():
        return None
    plan = record.parent / f"PLAN_{record.parent.name}.json"
    if not plan.is_file():
        return None
    command = f"python3 tools/check_plan.py {plan.relative_to(root)} --plain"
    failed = f"The hook could not print the current job's plan: the plan check ({command})"
    then = "Run it yourself, and show the owner the plan."
    try:
        r = subprocess.run([sys.executable, str(script), str(plan.relative_to(root)), "--plain"], capture_output=True,
                           text=True, timeout=PLAN_SECONDS, cwd=root)
    except subprocess.TimeoutExpired:
        return f"{failed} did not end within {PLAN_SECONDS} seconds. {then}"
    except (OSError, subprocess.SubprocessError) as error:
        return f"{failed} could not run ({type(error).__name__}: {error}). {then}"
    printout = r.stdout.strip()
    if not printout:
        said = " ".join(r.stderr.split())[-300:]
        return f"{failed} ended with exit {r.returncode} and printed nothing{f' ({said})' if said else ''}. {then}"
    code = f"; the plan check ended with exit {r.returncode}" if r.returncode else ""
    return f"The current job's plan, printed by the hook ({command}{code}):\n{cut(printout, command)}"


def head(source, what):
    """The note's first sentences: what the text holds, and whose it is."""
    if source == CARD:
        return f"The owner's answer to the card {what}. {WHOSE[CARD]}"
    return f"This message {what}. {WHOSE[MESSAGE]}"


def notes(text, session, root=ROOT, source=MESSAGE):
    """The notes on one text: a typed message (MESSAGE) or a card's answer with its typed notes (CARD)."""
    text = text.replace("’", "'")
    out = []
    if LEAVING.search(text):
        out.append(f"{head(source, 'holds words of leaving')} {RULE['leaving']}")
        printout = plan_printout(session, root)
        if printout:
            out.append(printout)
    if LOST.search(text):
        out.append(f"{head(source, 'holds words of being lost')} {RULE['lost']}")
    m = WORD.search(text)
    if m:
        word = next(g for g in m.groups() if g).strip()
        entry = glossary_entry(word, root)
        asked = f"asks what \"{word}\" means"
        out.append(f"{head(source, asked)} {RULE['word']} " +
                   (f"Its entry now:\n{entry}" if entry else f"GLOSSARY.md has no entry \"{word}\"."))
    return out
