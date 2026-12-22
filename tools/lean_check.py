"""lean_check.py: checks that a lean gives its reason, where a script can see one.

A lean is the option recommended for a decision, with at least one sentence on why it
beats the strongest other option (records/RULES.md, section 1.6). This module is the one
home of that check. Three scripts call it and keep no copy of it: the question hook
.claude/hooks/check_question_hook.py, in every project, before each question is shown;
the card check tools/check_card.py (with saved cards); and the plan check
tools/check_plan.py (with saved work orders).

The test (gives_reason). A reason passes when it does one of these:
  - it names the other option: its whole label, or a clear part of it. A clear part is a
    word of the label of at least 4 letters that is not a common word (STOP below) and
    is not also a word of the lean's own label, as a whole word, in any letter case
    ("tool's" holds the word "tool"; "formats" does not hold "format");
  - it compares against another option: one of the words or phrases of COMPARISON below
    ("than", "instead of", "over", "unlike", "whereas", "compared with", "compared to",
    "versus", "vs"), as whole words, in any letter case.

In a question. A question marks its recommended option by "(recommended)" in the
option's label, in any letter case, e.g., "Keep them (recommended)". For each question:
  - the description of each option so marked must pass the test against the other
    options of the question. The question does not say which other option is the
    strongest, so naming any one of them passes;
  - more than one option so marked is flagged: a question has one lean;
  - a question with no option so marked is flagged, unless it asks no lean. It says so in
    its question text by "(no recommendation)", in any letter case (NO_RECOMMENDATION),
    e.g., a question of fact for the owner. A question that says so and also marks an
    option is flagged.
  shown_question() returns the flags of a question as the question tool shows it, which
  the question hook reads. card_question() returns those of a card's question, which the
  card check prints as LEAN: there a question that asks no lean says so twice, by the
  mark in its text and by "no lean" in each of the five fields of its "pf5" entry, as the
  card format allows.

In a plan. A saved plan may have the field "decisions": a list of the decisions the plan
puts to the owner, each a JSON object with these fields, each a text that is not empty:
  decision         the decision, in words;
  lean             the recommended option;
  strongest_other  the strongest other option;
  reason           why the lean beats strongest_other; it must pass the test against
                   strongest_other (a comparison word also passes).
  Other fields are allowed and not read. lean and strongest_other must differ.
  A narrowing of the owner's scope words is such a decision (the skill coordinator,
  section 2): enter each numbered narrowing as one entry. The plan records narrowings
  nowhere else, so the script cannot count them against the entries; the owner sees the
  list when approving the plan. plan_decisions() returns the reasons for failure.

Limit. The script checks that the sentence is there, not that the reason holds. A reason
that names the other option or uses "than" passes however weak it is, and a comparison
word used in another sense ("over the weekend") passes too. A checker reads whether the
reason holds.
"""
import re

MARK = re.compile(r"\(\s*recommended\s*\)", re.I)
NO_RECOMMENDATION = re.compile(r"\(\s*no recommendation\s*\)", re.I)
COMPARISON = re.compile(r"(?<![\w-])(?:than|instead of|over|unlike|whereas|compared (?:with|to)|versus|vs)(?![\w-])",
                        re.I)
WORD = re.compile(r"[^\W_]+")   # a word: letters and digits; "tool's" gives "tool"
MIN_LETTERS = 4
NO_LEAN = "no lean"
PF5_KEYS = ("prior_art", "goal", "single", "narrowing", "reversal")
DECISION_KEYS = ("decision", "lean", "strongest_other", "reason")
# Common words that never make a clear part of a label on their own.
STOP = frozenset((
    "about", "after", "again", "also", "before", "both", "each", "every", "first", "from", "have", "into", "just",
    "keep", "last", "later", "less", "more", "most", "much", "only", "other", "same", "some", "such", "that",
    "their", "them", "then", "there", "these", "they", "this", "those", "until", "very", "what", "when", "which",
    "while", "will", "with", "without", "would", "your", "option", "options", "recommended", "none", "nothing",
    "make", "made", "take", "give", "next", "now", "yes"))


def words(text):
    return {w.lower() for w in WORD.findall(text or "")}


def bare(label):
    """A label without its "(recommended)" mark, its spaces collapsed."""
    return " ".join(MARK.sub(" ", label or "").split())


def names_option(reason, other, lean=""):
    """The reason names the option `other`: its whole label, or a clear part of it."""
    other = bare(other)
    if not other:
        return False
    if re.search(r"(?<![\w-])" + re.escape(other) + r"(?![\w-])", " ".join(reason.split()), re.I):
        return True
    clear = {w for w in words(other) if len(w) >= MIN_LETTERS and w not in STOP} - words(bare(lean))
    return bool(clear & words(reason))


def compares(reason):
    return bool(COMPARISON.search(reason or ""))


def gives_reason(reason, lean, others):
    """True when `reason` names one of `others` or compares against another option."""
    reason = reason or ""
    return compares(reason) or any(names_option(reason, o, lean) for o in others)


def is_marked(label):
    return bool(MARK.search(label or ""))


def asks_no_lean(pf5_entry):
    """The question's pre-flight answers give "no lean" in each field."""
    if not isinstance(pf5_entry, dict):
        return False
    return all(str(pf5_entry.get(k, "")).strip().rstrip(".").strip().lower() == NO_LEAN for k in PF5_KEYS)


def asks_no_recommendation(question):
    """The question's text holds "(no recommendation)", in any letter case: it asks no lean."""
    return bool(NO_RECOMMENDATION.search(str(question.get("question", ""))))


def lean_flags(question, no_lean, how):
    """The lean flags of one question: a list of (field, token, explanation). `no_lean` is True when the
    question asks no lean; `how` says, in a flag, how a question says so."""
    options = [o for o in question.get("options", []) if isinstance(o, dict)]
    labels = [str(o.get("label", "")) for o in options]
    marked = [j for j, label in enumerate(labels) if is_marked(label)]
    if not marked:
        if no_lean:
            return []
        return [("options", "(recommended)", "no option's label is marked \"(recommended)\". Mark the lean, or, for "
                 f"a question that asks no lean, {how}")]
    flags = []
    if asks_no_recommendation(question):
        flags.append(("question", "(no recommendation)", "the question says \"(no recommendation)\" and also marks "
                      "an option \"(recommended)\": keep the one that holds"))
    if len(marked) > 1:
        flags.append(("options", "(recommended)", "more than one option is marked \"(recommended)\": a question has one lean"))
    for j in marked:
        others = [labels[k] for k in range(len(labels)) if k != j]
        if not gives_reason(str(options[j].get("description", "")), labels[j], others):
            flags.append((f"option{j + 1}.description", bare(labels[j]),
                          "the recommended option's description gives no reason against another option: name the "
                          "strongest other option, or compare with it (e.g., \"than\", \"instead of\")"))
    return flags


def shown_question(question):
    """The lean flags of one question as the question tool shows it, with no card."""
    return lean_flags(question, asks_no_recommendation(question),
                      "write \"(no recommendation)\" in its question text")


def card_question(question, pf5_entry):
    """The lean flags of one card question. A question that asks no lean says so by the mark in its text, which
    the question hook reads, and by "no lean" in each field of its pf5 entry."""
    return lean_flags(question, asks_no_recommendation(question) and asks_no_lean(pf5_entry),
                      "write \"(no recommendation)\" in its question text and \"no lean\" in each field of its pf5 "
                      "entry")


def plan_decisions(decisions):
    """The reasons why a plan's "decisions" fail; [] when they pass. `decisions` is the field's value."""
    if not isinstance(decisions, list):
        return ["plan: field 'decisions' is not a list of decisions"]
    out = []
    for i, d in enumerate(decisions, 1):
        where = f"plan: decision {i}"
        if not isinstance(d, dict):
            out.append(f"{where} is not a JSON object with the fields {', '.join(DECISION_KEYS)}")
            continue
        missing = [k for k in DECISION_KEYS if not (isinstance(d.get(k), str) and d[k].strip())]
        if missing:
            out.append(f"{where}: field{'s' if len(missing) > 1 else ''} {', '.join(missing)} missing or empty; "
                       "a decision gives the decision, its lean, the strongest other option and the reason")
            continue
        if bare(d["lean"]).lower() == bare(d["strongest_other"]).lower():
            out.append(f"{where}: 'lean' and 'strongest_other' are the same option, {d['lean']!r}")
        elif not gives_reason(d["reason"], d["lean"], [d["strongest_other"]]):
            out.append(f"{where}: the reason does not say why the lean beats the strongest other option: it neither "
                       f"names {d['strongest_other']!r} nor compares with it (e.g., \"than\", \"instead of\")")
    return out
