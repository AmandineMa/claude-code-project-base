#!/usr/bin/env python3
"""Stop hook with eleven checks of the coordinator's final reply, and the record of the reply that ended
the last turn, which the question check reads.

First check: every URL cited in the final reply was opened in this session.
Every http(s) URL in the final reply must have been opened in this session, by the
main session or one of its subagents, by a tool call whose result was neither an
error, nor a redirect notice, nor a page's refusal. A refused page is no error: Claude
Code gives as the fetch's result a text that starts "The server returned HTTP" and a code
from 400 up (REFUSED_PAGE; seen in use for 401, 403, 404 and 429), and that result opens
nothing. A call opens a URL in one of three ways:
- WebFetch, or a browser tool whose name ends in "__navigate" or "__preview_start",
  fetches it;
- the Agent tool launches one of Claude Code's two read-only agents ("web-fetch",
  "claude-code-guide"; READ_ONLY_BUILT_INS in tools/check_agent_types.py, none where
  that file is missing; a file that fails to load is a fault of this check) with a
  launch message that holds the URL;
- a Bash command downloads it with curl or wget: the URL stands after the word curl
  or wget, the first word of its part of the command. The parts are split at ";",
  "&&", "||", "|" and line ends; a line that ends in a backslash goes on.
A search result is a lead, not a source. A URL only named elsewhere, e.g., in an echo
command or in another agent's launch message, was not opened.
Limits of these three: curl without -f exits 0 on an error page, so that page counts;
a failed download counts when a later part of its command succeeds and ends it, e.g.,
"curl -f URL || true" or "curl URL; echo done"; any URL in a curl or wget part counts,
one in a header option too;
a read-only agent launched in the background counts once its launch returned; and an
agent that could not read the page but returned with no error counts.
Exempt:
- URLs the user wrote in this session: the main session's messages of type "user"; an
  agent's launch message, the first row of its own transcript, is not the user's;
- URLs written in the files of EXEMPT_FILES (edit the list below);
- local links (localhost, 127.0.0.1) and claude.ai links;
- any line that contains the word "unverified".

Second check: the reply names no item by an internal code. The owner reads plain
words; a reply that says "T-001", "AFK-3", "row 3" or "3.2" in place of what the item
is makes them look it up. The detector is tools/detect_codes.py, shared with the card
check; its docstring gives each shape it flags and its allow list. Its function
code_flags() also serves check_question_hook.py, which loads it to read each question
before it is shown. Set aside before it
reads the reply: fenced code blocks, code in backticks, quoted lines (a line that
begins with ">"), web addresses and a plan's whole printout (below, "The plan's
printout"). A code with its meaning beside it still counts:
the reply names the thing by what it is. This check sends the reply back every time it
holds a code, whatever "stop_hook_active" says, since Claude can always rewrite in plain
words. Claude Code bounds the loop. Its hooks reference
(https://code.claude.com/docs/en/hooks.md, "Stop input") says: "Claude Code applies an
8-consecutive-continuation cap: after stop hooks have continued the turn eight times in a
row, Claude Code overrides the next block and ends the turn. The count of consecutive
continuations resets each time Claude calls a tool."

Third check: a claim about the context carries its measured figure. Claude cannot see
how full its context is, so it measures before it says anything about it
(tools/measure_context.py). A sentence that says the context is long, full, large or
degrading, or that it (or the conversation, or the session) was summarised or compacted,
or that a fresh session should take over, or that the coordinator will switch to one,
needs a figure in the same paragraph: a number of tokens ("312k", "312,000 tokens") or a
percentage ("78%"); or the reply holds measure_context.py's last line anywhere. A sentence
that says no fresh session is needed passes: "A fresh session should take over: no",
"No fresh session needed". Set aside before it reads the reply, as for the second check:
fenced code blocks, code in backticks, quoted lines and a plan's whole printout. The check sees that a figure is
there, not that it was measured. It sends the reply back each time, like the second check.
Its second part, a check of wording (below, "Substance and wording"), reminds of a reply that
gives the context's tokens without the times the context was compacted. A paragraph gives them when one of its sentences holds a number of
tokens (TOKENS: "120,000 tokens", "312k") and either a claim above, a word on a switch to a
fresh session (SWITCH_CLAIMS, NO_SWITCH) or one of the words "context", "session" and
"window" (CONTEXT_WORD). Such a paragraph also needs a count of the compactions (COMPACTED): "compacted" or
"summarised" with once, twice, thrice, never or a number of times ("compacted 3
times"); "never compacted", "not compacted"; or a number, in figures or "one" to
"three", "no" or "zero" before "compaction(s)" or "summary/summaries". The reason gives the line to
quote, which tools/measure_context.py writes from the transcript (context_now()), the line
the context watch (.claude/hooks/context_watch.py) gives at each owner message. A reply
that holds measure_context.py's last line passes both parts. The second part leaves out the
reply's last paragraph when the third part reads it. Its limits: a number of tokens beside one
of those words in another sense, e.g., "the brief's context section is 2k tokens" or "the
session record is 2k tokens", is sent back too; a number of tokens with none of them, e.g.,
"the run used 164k tokens", is not.
Its third part reads the closing line (records/RULES.md, section 2.2): the last paragraph of
the reply, code and quoted lines set aside, which gives the verdict on a switch to a fresh
session. That paragraph gives four things:
  - the tokens in use (TOKENS);
  - their share of the window, a percentage (SHARE), unless the context's measure finds no
    window;
  - the times the context was compacted (COMPACTED);
  - a verdict on the switch (NO_SWITCH or SWITCH_CLAIMS, e.g., "A fresh session should take
    over: no") and its reason: a word of REASON ("because", "since", "as", "given", "so") in
    the verdict's sentence, or at least VERDICT_WORDS words after the verdict, in its sentence
    or in a later sentence of the paragraph that gives no figure.
Where tools/measure_context.py reads the transcript, the figures are read against the
context's measure, the one the context watch gives (context_now()): at the turn's start, from
the rows before it, and now. The tokens lie between 90% of the smaller figure and 110% of the
larger; the share lies within the same bounds as a part of the window, give or take a point;
the count of compactions is one of the two counts. The reason names each part that is missing
or differs, and gives the line to quote, measured now. The third part reads the reply at the
first stop of its turn. At a later stop ("stop_hook_active" true) it reads the last paragraph
again only when that paragraph gives a number of tokens, so a message of corrections need not
give the closing line again. It needs the turn, found as for the fourth check, and reads the
main session only: an input with "agent_id" is not read. Its limits: it reads words, not
reasons, so four words after "no" pass whatever they say; a closing line followed by another
paragraph is reminded of; a message of corrections that leaves the closing line out passes. The
third part is a check of wording (below, "Substance and wording").

Fourth check: a file made for the owner is sent to them as a file card. When the reply
names a file that this turn wrote or edited under the project's documents, and no call of
the tool that sends a file to the user (SEND_TOOL, "SendUserFile") happened in this turn,
the reply is sent back. The project's documents are: the work folder (from
tools/project_paths.py, "work" when that file is absent), docs/, and
the patterns that the gate settings list for the documents others will use
(tools/closeout.json, "ST", "files"; a placeholder such as "{work}" is filled from
tools/project_paths.py, as the gate does). Not counted: the files that are not made for the
owner to read (NOT_FOR_OWNER: job records, saved plans, briefs and scripts). The reply names a file
when it holds its path from the project's root, its full path, or its last two parts
("reports/VERIFY_x.md"); code in backticks counts here, since paths are written so. The
check applies only when the session has the tool: the transcript shows it offered (the
tool list Claude Code records at the start, or a list of deferred tools that adds it) or
used. What the hook can read about the turn: Claude Code's hooks reference ("Stop input",
"Common input fields") gives the Stop hook "prompt_id", "transcript_path",
"last_assistant_message" and "stop_hook_active", and no list of the turn's tool calls or
of the session's tools. So the check reads the transcript: the turn is the rows from the
first one that carries the turn's "promptId" ("prompt_id" in the input, else the last
user row's), with the agents' rows written since that row's time; a file is written or
edited by a call of Write, Edit, MultiEdit or NotebookEdit. A file changed by a Bash
command is not seen. These row shapes are Claude Code's, not documented. The same
reference warns that the transcript "may not yet include the current turn's most recent
messages": a file-sending call made just before the reply may be missed, and the reply is
then sent back once more. It sends the reply back each time, like the second check. It
fails open: no transcript, no prompt, no tool, or a fault of its own lets the stop go
ahead; a fault shows the owner a warning.

Fifth check: the reply names no model by its identifier. The owner reads models by
family ("Opus"), never by identifier, unless they ask for it (the skill coordinator,
section 11, item 4). An identifier is "claude-" with a family word (opus, sonnet,
haiku) and a number, in either order (MODEL_ID). Set aside before it reads the reply, as
for the second check: fenced code blocks, code in backticks, quoted lines, web
addresses and a plan's whole printout; so an identifier the owner needs can always be given in code marks. It passes
when the owner's message of this turn asks for an identifier: it holds one, or one of the
words of ASKED ("identifier", "model id", "model name", "exact model", "which model",
"what model"). That message is read from the transcript, the turn found as for the
fourth check; with no transcript the check reads no message, and an identifier is always
reminded of. It is a check of wording (below, "Substance and wording").

Sixth check: a proposal of a rule, a principle or a preference names its kind, its home,
and why each earlier home was ruled out (the skill coordinator, section 10: "The proposal
names the home"). It reads the reply as the second check does, code and quoted lines set
aside, sentence by sentence.
  - A proposal: a sentence that holds both a mark of a proposal (PROPOSAL: "I propose",
    "I suggest", "I recommend", "I lean", "my lean", "Lean:", "Proposal:", "shall I",
    "should I", "do you want me to", "I would add" and the like, "(recommended)") and a
    change of a rule (RULE_CHANGE: a verb such as add, write, record, adopt, change or
    narrow, or build, followed within six words by "rule", "principle", "preference",
    "hook", "skill", "script", RULES.md or PRINCIPLES.md; or "new rule", "new hook" and the
    like). A reply that only mentions a rule, or reports one written, holds no such
    sentence and is not read. It reads the reply and, after it, the question and each
    option of the cards put in this turn (AskUserQuestion; the turn found as for the
    fourth check), so a proposal put only in a card's options is read too.
  - Its kind: the reply names "rule", "principle" or "preference".
  - Its home: the reply names one: a hook, a script or a test, a skill, the rules file
    (RULES.md), PRINCIPLES.md or the principles register, or the standing preferences
    (CLAUDE.md).
  - For a rule, each earlier home ruled out; a proposal that names no kind but a home of
    the order is read as one. The home chosen is the latest row of the order that the
    proposal's sentences name (else the reply). For a skill, a sentence
    names a hook, a script or a test together with a word that rules it out (RULED_OUT:
    "no", "not", "cannot", "ruled out", "misfire", "because", "since" and the like); for
    the rules file, a sentence does so for a skill too. A principle and a preference
    have one home each, and no earlier one.
It sends the reply back once per turn: when "stop_hook_active" is true it does not read
the reply, so a proposal it misreads is not sent back again. Misfires, each sent back
once: a proposal that points to an analysis given earlier ("as set out above") without
the words; an analysis in words the patterns do not hold ("a hook would see only the
command"); "rule" or "preference" in another sense next to a proposal ("I suggest we
change the matcher's rule"; a lint, ignore or permission rule is set aside). Misses: a
proposal in other words ("add a step to the skill"); one put only in a file; and parts named in words whose reasons are wrong, since the check
reads words, not reasons. A fault of its own shows the owner a warning.
Its second part, the home reminder, reads the reply and the questions and options of this
turn's cards, code and quoted lines set aside. When they hold one of five words, "rule",
"hook", "skill", "script" or "principle" (FIVE_WORDS, plurals too), the coordinator is
reminded, once per turn, to weigh, by the skill coordinator, section 10, whether anything here
adds a rule, principle or preference, or changes one. It passes when the reply
says that nothing does (NONE_CHANGED: "nothing here adds or changes a rule", "this changes
no rule"), or when the reply and the cards name a kind, the word "home" and, for a home
after the order's first row, why each earlier home was ruled out, read as for a proposal
above. It does not read a reply that the first part sends back. Its cost: a reply that names
one of the five words in passing ("the stop hook ran") gets the reminder once per turn. It is a
check of wording (below, "Substance and wording"); the first part is one of substance.

Seventh check: what the reply puts to the owner. Its first part: a decision for the owner goes
on a card, and a question of fact stays in the chat (the skill coordinator, section 11, item 10).
A sentence of the reply, read as the second check reads it, is read as one that may put
something to the owner when it holds:
  - a question mark;
  - a word of TRIGGER: "decision", "question", "confirm", "whether I", "whether we", "waiting
    on you", "waits on you", "waiting for you", "needs your", "your call", "your word";
  - or an asking phrase (ASKS: "let me know", "tell me", "say which", "please choose", "please
    confirm", "waits on your", "from you" and the like) with a word of choosing (CHOICE:
    "should", "choose", "decide", "approve", "go ahead", "option", "up to you" and the like).
A sentence that says nothing waits on the owner is left to the second part. When one such
sentence is found and no question card (AskUserQuestion) was put in this turn, the reply is
sent back once, with up to three of them: a choice goes on a card with its lean, a question of
fact stays in the chat, and a reply that asks nothing says so in one line. A reply that holds a
plan's whole printout (below, "The plan's printout") passes this part, whatever else it says:
its approval card comes in the next turn, since the question check refuses it in the printout's
own turn, and the eleventh check sees that it does. The turn is found as for the fourth check;
with no transcript or no turn, nothing is read. Misses: a choice put
with none of these marks ("Merge the branch now, or wait."). Its cost, which the owner
accepted: every question of fact ("What is the project for?") and a sentence that only names
a decision ("The decision is recorded.") are sent back once per turn.
Its second part: a sentence that says nothing waits on the owner (NOTHING_WAITS: "nothing new
is waiting on you", "nothing waits on you", "waiting on you: none", "no decision is open",
"nothing to decide") is read against the current job's plan, work/<task>/PLAN_<task>.json
in the folder of the current job record, as tools/job_record.py's current() finds it. Its decisions
with no "ruled" answer wait on the owner, and so does its approval while no recorded approval
holds its fingerprint now (tools/check_plan.py, approval_reasons()). With full tracking, so
do the to-do rows whose owner is "owner" and whose status is "open" (tools/backlog_core.py),
unless each such sentence says "new": a row that waited before is not new. When anything
waits, the reply is sent back once per turn, with what waits. Without a plan, only the to-do
rows are read. Its limit: a claim in other words ("you are free until tomorrow") is not read.

Eighth check: a recommendation gives its reason (records/RULES.md, section 1.6). Each
paragraph of the reply that recommends (RECOMMENDS: "I recommend", "I lean", "I suggest",
"I propose", "my lean", "Lean:", "(recommended)" and the like) must compare it with another
option: a comparison word of tools/lean_check.py (compares(): "than", "instead of",
"over" ...), or the words "the strongest other", "other option" or "alternative". Else the
coordinator is reminded, once per turn. Its limit is lean_check's: a comparison word in another
sense passes. It is a check of wording (below, "Substance and wording").

Ninth check: a ruling reaches the plan (the skill coordinator, section 9). When this turn wrote a
ruling into a job record, by an edit of a JOB_*.md whose new text holds a word of a ruling
(RULING: "ruled", "ruling", "the owner:", "the owner's answer", "approved", "decided" ...),
or by a question card answered other than a plan's approval card, which carries the plan's
fingerprint (the hook after a card writes the answers into the job record), and the saved plan of that task, work/<task>/PLAN_<task>.json, did not change its
"decisions" in the turn, the reply is sent back once: add the ruling to the plan's
decisions, or say why it changes none. "Did not change": the plan's file is older than the
turn's first row, or its decisions are those of the last commit. A project without saved
plans is not read.

Tenth check: a file sent to the owner keeps its version honest. The hook after a
file is sent (.claude/hooks/after_send.py) records each file sent; its changed_unversioned()
lists those whose content changed since while their version did not. While one does, the
reply is sent back once per turn: raise its version, or put the change back
(records/RULES.md, section 8).

Eleventh check: the approval card follows the plan's printout. When the hook lets a stop end
the turn, and the reply holds a plan's whole printout (below), it writes the note
.claude/state/approval_due_<session id>.json (due_note()): the session's id, the turn's prompt
id, and the plan's fingerprint and path. At the first stop of a later turn the approval card is
due (approval_due()): when no approval card that carries that fingerprint was put in the turn,
the reply is sent back, to put the card now. An approval card is a call of the question tool
(AskUserQuestion) whose question carries the fingerprint and one of whose options has a label
that begins with "Approve" (FINGERPRINT and APPROVE of after_card.py, which writes the owner's
answer into the plan); a call whose result is an error, e.g., one the question check refused, is not one. A
call whose result the transcript does not hold yet counts. While this check sends the reply
back, the hook keeps its record of the last reply, so that the card put next passes the
question check. The note ends:
  - when an approval card that carries its fingerprint was put in the turn;
  - when the plan of that fingerprint was changed or removed since (plan_of() of check_plan.py
    finds none), since the question check refuses a card that carries it;
  - at a later stop of the turn ("stop_hook_active" true), after the one send-back, e.g., when
    the owner's message in that turn asked to hold or change the plan and the reply says so;
  - whenever the hook removes the record of the last reply (forget_reply()), since the card
    needs that record.
So the check sends back at most one reply in a turn, and the turn's next stop ends the note. A
turn the owner interrupts after that reply has no next stop, since Claude Code runs no Stop hook
on a user's interrupt (the hooks page, "Stop"): the note then sends back the first reply of the
turn after too. It reads the main session only, and needs the turn, found as for the fourth
check: with no transcript or no turn, nothing is read, and the stop removes the note with the
record of the last reply (forget_reply()). In the printout's own turn it reads nothing. A note
that cannot be read is removed.

The plan's printout. A reply holds a plan's whole printout when it holds, word for word, the
output of tools/check_plan.py --plain on a saved plan that has the fingerprint the printout's
last line gives ("The plan's fingerprint: " and 8 hexadecimal digits, PRINTED), the plan's path
given from the project's folder (printout_in()). The comparison is printout_span(), which the
question check, check_question_hook.py, shares (its item 4): spaces, line breaks and a quote's
">" at a line's start are set aside on both sides, and the printout is looked for inside the
reply. So the printout may stand as plain text, in quote marks, in a code block or in a quote.
The checks that read the reply as the second check does (the second, third, fifth, sixth,
seventh and eighth) set the printout aside, as they set a quoted line aside, so that the plan's
own words are not read as the coordinator's; the first and fourth checks read it. Without
tools/check_plan.py, no printout is read. A fault in reading it shows the owner a warning, and
the checks then read the printout as the coordinator's words.

The record of the last reply. Item 4 of the question check, check_question_hook.py in this
folder, lets an approval card go to the owner only when the plan's whole printout stands in
the reply that ended an earlier turn. This hook keeps that reply for it, in the file
.claude/state/last_reply_<session id>.json (reply_record()). At each stop of the main
session, the hook removes that file, and the eleventh check's note with it (forget_reply()),
unless the eleventh check sends the reply back. It writes the file again only when it
lets the stop go ahead with no reply sent back and no queued notes, since both keep the turn
going (record_reply()). The file holds the session's id, the turn's prompt id and the reply.
The turn's prompt id is "prompt_id", else the "promptId" of the transcript's last user row
(turn_prompt(), which also finds the fourth check's turn). The reply is
last_assistant_message, never a text read from the transcript: the hooks page ("Stop
input") says that "the transcript file isn't guaranteed to include the final message at Stop
time on all versions". When another hook keeps the turn going, the turn's later stop writes
the file again. No file is written for an agent's stop (an input with agent_id), nor for an
input with no session id, no prompt id or no last_assistant_message. A failure to remove or
write the file is a fault, as a check's fault below: a warning to the owner, a fault line in
the hooks' log, and exit 1. Limits. A stop whose input cannot be read leaves the last file
in place. A file lost, e.g., at a restart of the container, refuses the next approval card
until a later turn ends with the printout. A file written by hand passes the question check,
as any record of the hooks would.

The notes queued by the hooks (tools/job_record.py: an agent's return asks to file its
report) are shown at the end of a reply when no hook showed them before: in the reason when
the reply is sent back, else as "additionalContext", which the hooks page gives Stop for
feedback that continues the conversation. Each reply sent back is written to the hooks' log
(tools/hook_log.py), and a reply that passes after one is too.

Substance and wording. A reply sent back costs a turn that reads the whole context again, as
the base met it in use, about once a reply; so the checks are of two kinds.
  - Substance, sent back: the first check (a web address never opened); the second (a code
    in place of plain words, and its own fault); the third's first part (a claim on the
    context with no measured figure); the fourth (a file made for the owner and not sent);
    the sixth's first part (a proposal of a rule without its kind and home); the seventh (a
    decision with no card, and "nothing waits on you" while something waits); the ninth (a
    ruling missing from the plan); the tenth (a file sent, then changed under the same
    version); and the eleventh (no approval card after the plan's printout). Each concerns
    what the owner is told, decides or receives.
  - Wording, WORDING_CHECKS: the third check's second part (the tokens without the
    compactions) and third part (the closing line); the fifth (a model named by its
    identifier); the sixth's second part (the home reminder); and the eighth (a lean's
    reason). Each asks for words only.
A point of wording costs no turn of its own. When a point of substance sends the reply back,
the points of wording come in the same reason; when notes the hooks queued keep the turn
going, they come with those notes. Else the reply ends its turn, and the points are queued as
one reminder that starts with the reply's first words (queue_reminder(); tools/job_record.py,
add_note(reminder=True)). The hook on the owner's next message, .claude/hooks/owner_message.py,
shows it with that message, as it shows the other notes, and this hook leaves it queued
(tools/job_record.py, take_notes()). Where the closing line lacks the context's
figures or gives others, or the tokens come without the compactions, the hook also shows the
owner the line measured now ("systemMessage"; measured_for_owner()), so that the owner has the
figures at once. Where no reminder can be queued (an agent's stop, no session id, no
tools/job_record.py, or a fault, which shows a warning), the points are sent back as before, so
that none is lost.

When a check of substance finds something, or a point of wording cannot wait, the hook blocks
the stop: it prints {"decision": "block", "reason": ...} on stdout and exits 0, and Claude Code
gives the reason back to Claude. One stop gives one reason, which lists the points of every check that
found something, so a reply is sent back once for all of them. The reply is already shown, so
the checks' points end with one sentence that every check shares (ONLY_CORRECTIONS), which
only the notes the hooks queued may follow: Claude's next message gives only the corrected or added sentences, each whole, and names the message they
fix; it does not give the whole message again (the owner's rule after a send-back). Those
sentences open the page, remove the citation or mark the line "unverified", put each code in
plain words, give the measured figure or withdraw the claim, give the closing line, name each
model by its family, and put a proposal again with its kind, its home and the earlier homes
ruled out.

Faults. A fault of the second check (the detector missing, failing to load or failing on
the reply, or a failure in this check's own code) sends the reply back too, with a
reason that asks Claude to tell the owner the check failed and why, and shows the owner a
warning ("systemMessage", "Warning message shown to the user" in the same reference). When
"stop_hook_active" is true, a fault shows the warning only and lets the stop through, so a
fault Claude cannot repair sends it back once, not in a loop. A fault of the second check
leaves the first check working. A fault of any other check, the queued notes included,
shows the owner a warning and lets the other checks work. Each check's fault also writes a
"fault" line to the hooks' log and its error to the error output (tools/hook_log.py,
fault()), and the hook then ends with exit 1, Stop's code for a hook's own error: its JSON
still decides, as the hooks page says of a JSON object printed with an exit code other than
0 and 2. On any other failure of its own the hook lets the stop go ahead; the error is said,
and the log gets a fault line. An input that is not as the hooks page documents it ("Stop
input": a JSON object, last_assistant_message a text) is such a failure. A log that cannot
be loaded is said on the error output. A broken guard must never trap a session.

Input fields read: session_id, agent_id, transcript_path, last_assistant_message,
stop_hook_active, prompt_id. Each may be absent: the checks then work from what is there, as
each paragraph above says.
"""
import datetime
import fnmatch
import glob
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Files whose URLs may be cited without being opened in the session.
EXEMPT_FILES = ("CLAUDE.md",)

FETCH_TOOLS = ("WebFetch",)
LAUNCH_TOOLS = ("Agent", "Task")
AGENT_TYPES = ROOT / "tools" / "check_agent_types.py"   # the one list of Claude Code's two read-only agents
DOWNLOADER = re.compile(r"\s*\(?\s*(?:[\w./-]*/)?(?:curl|wget)(?=\s)")   # the part's first word
COMMAND_PARTS = re.compile(r"&&|\|\||[;|\n]")
BROWSER_SUFFIXES = ("__navigate", "__preview_start")
LOCAL_HOSTS = ("localhost", "127.0.0.1", "claude.ai")
URL_RE = re.compile(r"https?://[^\s<>\"'`\]\)]+")
# A page that refused the fetch: Claude Code's result text, seen in use for 401, 403, 404 and 429, e.g., "The server
# returned HTTP 403 Forbidden." (no error flag), on Claude Code 2.1.345.
REFUSED_PAGE = re.compile(r"The server returned HTTP [45]\d\d\b")

DETECTOR = ROOT / "tools" / "detect_codes.py"
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
BACKTICKS = re.compile(r"`+")
BLANK_LINE = re.compile(r"\n[ \t]*\n")
QUOTE_LINE = re.compile(r"^[ \t]*>")

# The third check: claims about the context, and the figures that may back them.
_SPAN = r"[^.!?\n]{0,40}?"
CONTEXT_CLAIMS = [
    re.compile(r"(?:\b(?:my|the|this|our|its|session'?s)\s+|^\W*)context(?:\s+window)?\b(?!\s+(?:of|for|in|section|file|note)\b)"
               + _SPAN + r"\b(?:long|longer|full|fuller|large|larger|big|heavy|bloated|degrad\w*|fill(?:s|ed|ing)?\s+up|"
               r"running\s+(?:low|out)|near(?:ly)?\s+(?:full|the\s+limit)|summari[sz]ed|compacted)\b", re.I),
    re.compile(r"\b(?:conversation|session|context)\b" + _SPAN + r"\b(?:been|was|were|got|is|being)\s+(?:just\s+)?"
               r"(?:summari[sz]ed|compacted)\b", re.I),
    re.compile(r"\bauto-?compact\w*|\bcontext\s+summar(?:y|ies)\b", re.I),
    re.compile(r"\b(?:running\s+(?:low|out)|low)\s+(?:on|of)\s+context\b", re.I),
]
SWITCH_CLAIMS = [
    re.compile(r"\b(?:fresh|new)\s+session\b" + _SPAN + r"\btak(?:e|es|ing)\s+over\b", re.I),
    re.compile(r"\b(?:switch|switching|move|moving|hand(?:ing)?\s+(?:over|off))\b[^.!?\n]{0,20}?\bto\s+a\s+"
               r"(?:fresh|new)\s+session\b", re.I),
]
NO_SWITCH = re.compile(r"tak(?:e|es|ing)\s+over\b[^.!?\n]{0,10}?[:\-\u2013\u2014]\s*no\b|\bno\s+(?:fresh|new)\s+session\b|"
                       r"\b(?:not|n't)\s+(?:need\s+)?(?:a\s+)?(?:fresh|new)\s+session\b|"
                       r"\bno\s+need\s+(?:for|of)\s+a\s+(?:fresh|new)\s+session\b|"
                       r"\b(?:fresh|new)\s+session\s+(?:is\s+not|isn't)\s+(?:yet\s+)?needed\b", re.I)
FIGURE = re.compile(r"\b\d[\d,.]*\s*(?:k|thousand|m|million)?\s*tokens?\b|\b\d+(?:\.\d+)?\s*k\b|"
                    r"\b\d+(?:\.\d+)?\s*(?:%|percent\b|per\s+cent\b)", re.I)
MEASURED_LINE = "measure_context.py:"
TOKENS = re.compile(r"\b\d[\d,.]*\s*(?:k|thousand|m|million)?\s*tokens?\b|\b\d+(?:\.\d+)?\s*k\b", re.I)
CONTEXT_WORD = re.compile(r"\b(?:context|session|window)\b", re.I)
COMPACTED = re.compile(r"\b(?:compacted|summari[sz]ed)\s+(?:once|twice|thrice|never|\d+\s+times?)\b|"
                       r"\b(?:never|not)\s+(?:yet\s+)?(?:been\s+)?(?:compacted|summari[sz]ed)\b|"
                       r"\b(?:\d+|no|zero|one|two|three)\s+(?:compactions?|summar(?:y|ies))\b", re.I)
MEASURE = ROOT / "tools" / "measure_context.py"   # writes the line to quote (context_now())
# The third part: the closing line's share of the window, the reason of its verdict, and its counts.
SHARE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:%|percent\b|per\s+cent\b)", re.I)
REASON = re.compile(r"\b(?:because|since|as|given|so)\b(?!\s+far\b)", re.I)
VERDICT_WORDS = 4   # words after a verdict that can give its reason
WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")
COUNT_WORDS = {"never": 0, "not": 0, "no": 0, "zero": 0, "once": 1, "twice": 2, "thrice": 3, "one": 1, "two": 2,
               "three": 3}
# A sentence about the state file's handover clause ("whether a fresh session should take over") is no claim.
CLAUSE = re.compile(r"\bwhether\b|\bSTATE\.md\b|\bstate\s+file\b|\bfirst\s+line\b|\bhandover\s+clause\b", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

# The fourth check: a file made for the owner is sent as a file card.
PATHS = ROOT / "tools" / "project_paths.py"   # gives the work folder; "work" when the file is absent
DOC_FOLDERS = ("docs",)
LISTED = ("tools/closeout.json", "ST", "files")   # the gate settings' list of documents others will use
NOT_FOR_OWNER = ("JOB_*.md", "PLAN_*.json", "*/briefs/*", "*/scripts/*")
SEND_TOOL = "SendUserFile"
EDIT_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}

# The plan's printout (the docstring, "The plan's printout"), and the approval card of the eleventh check.
PRINTED = "The plan's fingerprint: "   # the printout's last line (check_plan.py --plain), then 8 hexadecimal digits
PRINTED_FP = re.compile(re.escape(PRINTED) + r"([0-9a-f]{8})\b")
QUOTE_START = re.compile(r"^\s*(?:>\s?)+")   # a quote's marks at a line's start, set aside in the comparison
PLAN_CHECK = pathlib.Path("tools") / "check_plan.py"
AFTER_CARD = pathlib.Path(".claude") / "hooks" / "after_card.py"   # FINGERPRINT, APPROVE: what an approval card is

# The fifth check: a model named by its identifier, and the words of an owner who asks for one.
MODEL_ID = re.compile(r"\bclaude-(?:\d[\d.-]*-(?:opus|sonnet|haiku)|(?:opus|sonnet|haiku)-\d)[\w.@:-]*", re.I)
# The sixth check: a proposal of a rule, a principle or a preference, and the parts it names.
_NOUN = r"(?<!lint )(?<!ignore )(?<!permission )(?:rules?|principles?|preferences?)(?![\w-])"
PROPOSAL = re.compile(r"\b(?:I\s+(?:would\s+|'d\s+|now\s+)?(?:propose|suggest|recommend|lean)|my\s+lean|"
                      r"(?:lean|proposal)\s*:|shall\s+I|should\s+I|(?:do|would)\s+you\s+(?:want|like)\s+me\s+to|"
                      r"I\s+(?:would|'d|could)\s+(?:add|write|record|make|turn|put|adopt|change|narrow|create))\b"
                      r"|\(recommended\)", re.I)
_CHANGED = r"(?<!lint )(?<!ignore )(?<!permission )(?:rules?|principles?|preferences?|hooks?|skills?|scripts?)(?![\w-])"
RULE_CHANGE = re.compile(r"\b(?:build|building|add|adding|write|writing|record|recording|make|making|turn|turning|put|putting|adopt|"
                         r"adopting|change|changing|narrow|narrowing|widen|widening|amend|amending|extend|extending|"
                         r"create|creating|introduce|introducing|codify|codifying)\b(?:\W+[\w.`'-]+){0,6}?\W+"
                         r"(?:" + _CHANGED + r"|RULES\.md|PRINCIPLES\.md)|\bnew\s+" + _CHANGED, re.I)
KIND = re.compile(r"\b" + _NOUN + r"(?!\.md)", re.I)
HOME_ROWS = [   # the order of homes for a rule (the skill coordinator, section 10): row 1, 2, 3
    (1, re.compile(r"\b(?:hooks?|scripts?|tests?|CI)\b|\.claude/hooks/|\btools/\w", re.I)),
    (2, re.compile(r"\bskills?\b", re.I)),
    (3, re.compile(r"\bRULES\.md\b|\brules\s+file\b", re.I)),
]
OTHER_HOMES = re.compile(r"\bPRINCIPLES\.md\b|\bprinciples\s+register\b|\bstanding\s+preferences\b|\bCLAUDE\.md\b",
                         re.I)
RULED_OUT = re.compile(r"\b(?:no|not|cannot|could\s+not|ruled?\s+out|rules\s+out|misfires?|neither|nor|none|instead|"
                       r"rather\s+than|because|since|unable)\b|n['\u2019]t\b", re.I)
# The sixth check's second part: the five words that send a reply back for the home's evaluation, and the
# line that says nothing adds or changes a rule.
FIVE_WORDS = re.compile(r"\b(?:rules?|hooks?|skills?|scripts?|principles?)\b", re.I)
HOME_WORD = re.compile(r"\bhomes?\b", re.I)
_RULE_KINDS = r"(?:rules?|principles?|preferences?)"
NONE_CHANGED = re.compile(r"\b(?:nothing|none)\b[^.!?\n]{0,60}?\b(?:adds?|changes?|added|changed)\b[^.!?\n]{0,40}?\b"
                          + _RULE_KINDS + r"\b|\b(?:adds?|changes?)\s+no\s+(?:new\s+)?" + _RULE_KINDS + r"\b|\bno\s+"
                          r"(?:new\s+|changed\s+)?" + _RULE_KINDS + r"\b[^.!?\n]{0,40}?\b(?:added|changed|changes)\b", re.I)

ASKED = re.compile(r"\b(?:identifiers?|model[\s-]+ids?|model\s+names?|exact\s+models?|(?:which|what)\s+models?)\b",
                   re.I)


def norm(url):
    url = url.rstrip(".,;:!?*_")
    url = url.split("#", 1)[0]
    url = re.sub(r"^https?://", "", url, flags=re.I)
    host, _, path = url.partition("/")
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    return (host + "/" + path).rstrip("/")


def read_jsonl(path):
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict):
                    yield entry
    except OSError:
        return


def result_text(block):
    content = block.get("content")
    if isinstance(content, list):
        return " ".join(c.get("text", "") for c in content if isinstance(c, dict))
    return content if isinstance(content, str) else ""


def read_only_types():
    """Claude Code's two read-only agents, from tools/check_agent_types.py; none when the file is missing. A file
    that fails to load raises: a fault of the first check."""
    if not AGENT_TYPES.is_file():
        return ()
    return tuple(load_tool("check_agent_types", AGENT_TYPES).READ_ONLY_BUILT_INS)


def downloaded(command):
    """The URLs a Bash command downloads: each URL in a part of the command whose first word is curl or wget."""
    found = []
    for part in COMMAND_PARTS.split(command.replace("\\\n", " ")):
        m = DOWNLOADER.match(part)
        if m:
            found += URL_RE.findall(part[m.end():])
    return found


def opened_by(block, readers):
    """The URLs a tool call opens once its result is no error (the first check's three ways), as a list."""
    name = block.get("name", "")
    given = block.get("input") if isinstance(block.get("input"), dict) else {}
    url = given.get("url")
    if url and isinstance(url, str) and (name in FETCH_TOOLS or name.endswith(BROWSER_SUFFIXES)):
        return [norm(url)]
    if name in LAUNCH_TOOLS and given.get("subagent_type") in readers and isinstance(given.get("prompt"), str):
        return [norm(u) for u in URL_RE.findall(given["prompt"])]
    if name == "Bash" and isinstance(given.get("command"), str):
        return [norm(u) for u in downloaded(given["command"])]
    return []


def scan_transcripts(transcript_path):
    """Return (opened URLs, URLs the user wrote, last assistant text of the main session)."""
    paths = [transcript_path]
    session_dir = os.path.splitext(transcript_path)[0]
    paths += glob.glob(os.path.join(session_dir, "subagents", "*.jsonl"))
    calls, opened, user_urls, last_text = {}, set(), set(), ""
    readers = read_only_types()
    for path in paths:
        main = path == transcript_path
        for entry in read_jsonl(path):
            msg = entry.get("message") or {}
            content = msg.get("content") if isinstance(msg, dict) else None
            if entry.get("type") == "user":
                if isinstance(content, str):
                    if main:
                        user_urls.update(norm(u) for u in URL_RE.findall(content))
                    continue
                for block in content or []:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "text" and main:
                        user_urls.update(norm(u) for u in URL_RE.findall(block.get("text", "")))
                    elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                        text = result_text(block)
                        if not block.get("is_error") and not text.startswith("REDIRECT DETECTED") \
                                and not REFUSED_PAGE.match(text.lstrip()):
                            opened.update(calls[block["tool_use_id"]])
            elif entry.get("type") == "assistant" and isinstance(content, list):
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use":
                        urls = opened_by(block, readers)
                        if urls:
                            calls[block.get("id")] = urls
                    elif block.get("type") == "text" and main and block.get("text", "").strip():
                        last_text = block["text"]
    return opened, user_urls, last_text


def exempt_urls(root=ROOT):
    found = set()
    for rel in EXEMPT_FILES:
        try:
            text = (pathlib.Path(root) / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found.update(norm(u) for u in URL_RE.findall(text))
    return found


def unopened_citations(data):
    transcript = data.get("transcript_path") or ""
    opened, user_urls, last_text = scan_transcripts(transcript) if transcript else (set(), set(), "")
    message = data.get("last_assistant_message") or last_text
    allowed = opened | user_urls | exempt_urls()
    missing = []
    for line in message.splitlines():
        if "unverified" in line.lower():
            continue
        for url in URL_RE.findall(line):
            key = norm(url)
            host = key.split("/", 1)[0].split(":", 1)[0]
            if host in LOCAL_HOSTS or host.endswith(".claude.ai"):
                continue
            clean = url.rstrip(".,;:!?*_")
            if key not in allowed and clean not in missing:
                missing.append(clean)
    return missing


def outside_fences(text):
    """The text with each line of its fenced code blocks made empty (an unclosed fence runs to the end)."""
    kept, fence = [], None
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
                kept.append("")
            else:
                kept.append(line)
        else:
            kept.append("")
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end():].strip():
                fence = None
    return "\n".join(kept)


def outside_code(text):
    """The text with its fenced code blocks and its code spans set aside. A code span opens with a run of
    backticks and closes with a run of the same length before a blank line; an unclosed run stays as text."""
    text, out, i = outside_fences(text), [], 0
    while i < len(text):
        m = BACKTICKS.match(text, i)
        if not m:
            out.append(text[i])
            i += 1
            continue
        close, k = None, m.end()
        while True:
            n = BACKTICKS.search(text, k)
            if not n or BLANK_LINE.search(text, m.end(), n.start()):
                break
            if len(n.group()) == len(m.group()):
                close = n
                break
            k = n.end()
        out.append(" " if close else m.group())
        i = close.end() if close else m.end()
    return "".join(out)


def load_detector():
    """The shared detector of codes, loaded from its file, with no bytecode written beside it."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("detect_codes", DETECTOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reply_text(data):
    """The final reply: "last_assistant_message", else the main session's last text in the transcript."""
    message = data.get("last_assistant_message")
    if not isinstance(message, str) or not message.strip():
        transcript = data.get("transcript_path") or ""
        message = scan_transcripts(transcript)[2] if transcript else ""
    return message.replace("\r\n", "\n")


def prose(message):
    """The reply with fenced code blocks, code spans and quoted lines set aside."""
    text = outside_code(message)
    return "\n".join("" if QUOTE_LINE.match(line) else line for line in text.split("\n"))


def words_at(text):
    """The words of a text as the printout's comparison reads them, each with its place: [(word, start, end)]. A
    quote's ">" marks at a line's start are set aside, and so is every run of spaces and line breaks."""
    found, at = [], 0
    for line in text.splitlines(keepends=True):
        m = QUOTE_START.match(line)
        skip = m.end() if m else 0
        found += [(w.group(), at + skip + w.start(), at + skip + w.end()) for w in re.finditer(r"\S+", line[skip:])]
        at += len(line)
    return found


def printout_span(text, printout):
    """(start, end) of the place in `text` that holds `printout` word for word, else None. The one comparison of the
    plan's printout, which the question check shares: both texts are read by words_at(), and the printout's words
    are looked for in a row among the text's, its first word at the end of a word of the text and its last at the
    start of one, so that what stands around the printout, e.g., quote marks, is not read."""
    want, have = [w for w, _, _ in words_at(printout)], words_at(text)
    n = len(want)
    for i in range(len(have) - n + 1 if n else 0):
        first, last = have[i], have[i + n - 1]
        if n == 1:
            k = first[0].find(want[0])
            if k >= 0:
                return first[1] + k, first[1] + k + len(want[0])
        elif first[0].endswith(want[0]) and last[0].startswith(want[-1]) and \
                all(have[i + j][0] == want[j] for j in range(1, n - 1)):
            return first[2] - len(want[0]), last[1] + len(want[-1])
    return None


_PRINTOUTS = {}   # (reply, root): what printout_in() found, so that the checks of one stop read the plan once


def printout_in(data, root=ROOT):
    """The plan's whole printout in the reply (the docstring, "The plan's printout"): (the plan's fingerprint, its
    path from the project's folder, (start, end) of the printout in the reply), or None. It raises on a fault of its
    own; main() turns that into a warning."""
    message = reply_text(data)
    key = (message, str(root))
    if key not in _PRINTOUTS:
        _PRINTOUTS[key] = find_printout(message, root)
    return _PRINTOUTS[key]


def find_printout(message, root=ROOT):
    """printout_in() for a reply's text: each fingerprint its printout's last line gives, read against the saved plan
    that has it now."""
    root = pathlib.Path(root)
    prints = list(dict.fromkeys(PRINTED_FP.findall(message)))
    if not prints or not (root / PLAN_CHECK).is_file():
        return None
    plan = load_tool("check_plan_for_stop", root / PLAN_CHECK)
    for fp in prints:
        path = plan.plan_of(fp, root)
        if path is None:
            continue
        shown = path.resolve().relative_to(root.resolve()).as_posix()
        span = printout_span(message, plan.plain(path, shown)[0])
        if span is not None:
            return fp, shown, span
    return None


def reply_prose(data):
    """The reply as the checks of prose read it: prose(), with the plan's whole printout set aside as a quote is,
    when the reply holds it (printout_in())."""
    message = reply_text(data)
    found = printout_in(data)
    if found:
        start, end = found[2]
        message = message[:start] + re.sub(r"[^\n]", " ", message[start:end]) + message[end:]
    return prose(message)


def uncounted_compactions(data, skip_last=False):
    """The third check's second part: the sentences that give the context's tokens in a paragraph with no count
    of the compactions, [] when none; with skip_last, the reply's last paragraph is left to the third part. It
    raises on a fault of its own; main() turns that into a warning."""
    message = reply_text(data)
    if MEASURED_LINE in message:
        return []
    paras = [p for p in BLANK_LINE.split(reply_prose(data)) if p.strip()]
    found = []
    for para in paras[:-1] if skip_last else paras:
        if not TOKENS.search(para) or COMPACTED.search(para):
            continue
        for line in para.split("\n"):
            for sent in SENTENCE_END.split(line):
                if TOKENS.search(sent) and (CONTEXT_WORD.search(sent) or NO_SWITCH.search(sent) or any(
                        p.search(sent) for p in CONTEXT_CLAIMS + SWITCH_CLAIMS)):
                    found.append(" ".join(sent.split())[:300])
    return found


def tokens_in(text):
    """The first number of tokens the text gives, as an integer ("164,236 tokens", "312k", "1.2m tokens"); None."""
    m = TOKENS.search(text)
    if not m:
        return None
    n = re.match(r"(\d[\d,.]*)\s*(k|thousand|m|million)?", m.group(0), re.I)
    digits, unit = n.group(1).rstrip(",."), (n.group(2) or "").lower()
    if unit:
        return int(float(digits.replace(",", "")) * (1_000 if unit in ("k", "thousand") else 1_000_000))
    if "," in digits or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", digits):
        return int(digits.replace(",", "").replace(".", ""))
    return int(float(digits))


def compactions_in(text):
    """The first count of compactions the text gives ("compacted once", "never compacted", "2 compactions"); None."""
    m = COMPACTED.search(text)
    if not m:
        return None
    for w in m.group(0).lower().split():
        if w.isdigit():
            return int(w)
        if w in COUNT_WORDS:
            return COUNT_WORDS[w]
    return None


def verdict_of(para):
    """(whether the paragraph gives a verdict on a switch, whether it gives its reason), as the docstring reads them."""
    sents = SENTENCE_END.split(para)
    for k, sent in enumerate(sents):
        m = NO_SWITCH.search(sent) or next((x for x in (p.search(sent) for p in SWITCH_CLAIMS) if x), None)
        if not m:
            continue
        if REASON.search(sent):
            return True, True
        words = WORD.findall(sent[m.end():])
        for later in sents[k + 1:]:
            if not (TOKENS.search(later) or SHARE.search(later) or COMPACTED.search(later)):
                words += WORD.findall(later)
        return True, len(words) >= VERDICT_WORDS
    return False, False


def context_measures(data, rows, start):
    """The context's measure at the turn's start and now: {"start", "start_n", "now", "now_n", "window", "line"};
    None without tools/measure_context.py. It raises on a fault."""
    if not MEASURE.is_file():
        return None
    mc = load_tool("measure_context", MEASURE)
    session = data.get("session_id") if isinstance(data.get("session_id"), str) else None
    now = mc.context_now(data.get("transcript_path") or "", session, ROOT)
    before = mc.load().measure(rows[:start], session)
    return {"start": before["tokens"], "start_n": len(before["summaries"]), "now": now["tokens"],
            "now_n": now["compactions"], "window": now["window"], "line": now["line"]}


def closing_line(data):
    """The third check's third part: None when the closing line is not read; else {"missing": [...], "wrong": [...],
    "line": the line to quote or None}, both lists empty when it passes. It raises on a fault of its own; main()
    turns that into a warning."""
    transcript = data.get("transcript_path")
    if data.get("agent_id") or not isinstance(transcript, str) or not transcript:
        return None
    rows = list(read_jsonl(transcript))
    start = turn_start(data, rows)
    if start is None:
        return None
    paras = [" ".join(p.split()) for p in BLANK_LINE.split(reply_prose(data)) if p.strip()]
    para = paras[-1] if paras else ""
    if data.get("stop_hook_active") is True and not TOKENS.search(para):
        return None
    measured = context_measures(data, rows, start)
    tokens, share, count = tokens_in(para), SHARE.search(para), compactions_in(para)
    verdict, reason = verdict_of(para)
    window = measured["window"] if measured else None
    missing = []
    if tokens is None:
        missing.append("the tokens in use, e.g., \"164,236 tokens\"")
    if share is None and (measured is None or window):
        missing.append("their share of the window, e.g., \"41% of the window\"")
    if count is None:
        missing.append("the times the context was compacted, e.g., \"compacted once so far\" or \"never compacted\"")
    if not verdict:
        missing.append("a verdict on a switch, e.g., \"A fresh session should take over: no\"")
    elif not reason:
        missing.append("the verdict's reason, e.g., \"..., since the next step is short\"")
    wrong = []
    known = [x for x in (measured["start"], measured["now"]) if x] if measured else []
    if known:
        lo, hi = min(known), max(known)
        said = f"{hi:,} tokens" if lo == hi else f"between {lo:,} and {hi:,} tokens over this turn"
        if tokens is not None and not 0.9 * lo <= tokens <= 1.1 * hi:
            wrong.append(f"the tokens: {tokens:,} given, where the measure gives {said}")
        if share and window and not 90 * lo / window - 1 <= float(share.group(1)) <= 110 * hi / window + 1:
            wrong.append(f"the share: {share.group(0)} given, where the measure gives {100 * hi / window:.0f}% of the "
                         f"window")
    if measured and count is not None and count not in (measured["start_n"], measured["now_n"]):
        wrong.append(f"the compactions: {count} given, where the measure counts {measured['now_n']}")
    return {"missing": missing, "wrong": wrong, "line": measured["line"] if measured else None}


def line_to_quote(data):
    """The context watch's line, read now from the transcript (tools/measure_context.py); None without that file.
    When it cannot be read, None and a skip: the error's class and message in a "skipped" row of the hooks' log
    and on the error output (tools/hook_log.py, skipped()), since the reply then goes back without the line."""
    if not MEASURE.is_file():
        return None
    try:
        session = data.get("session_id") if isinstance(data.get("session_id"), str) else None
        return load_tool("measure_context", MEASURE).context_now(data.get("transcript_path") or "", session, ROOT)["line"]
    except Exception as error:   # said and logged, never swallowed: the send-back goes on without the line
        why = (f"the context's line to quote could not be read ({type(error).__name__}: {error}), so the reply is "
               "sent back with the step to measure it instead")
        try:
            load_tool("hook_log_for_stop", ROOT / "tools" / "hook_log.py").skipped("stop_guard", data, why, ROOT)
        except Exception as again:  # the log's module failed too: both errors are said
            print(f"stop_guard: skipped its check: {why}; the hooks' log failed too ({type(again).__name__}: "
                  f"{again}).", file=sys.stderr)
        return None


def unmeasured_claims(data):
    """The third check: the sentences that claim something about the context with no figure in their
    paragraph, [] when none. It raises on a fault of its own; main() turns that into a warning."""
    message = reply_text(data)
    if MEASURED_LINE in message:
        return []
    found = []
    for para in BLANK_LINE.split(reply_prose(data)):
        if FIGURE.search(para):
            continue
        for line in para.split("\n"):
            for sent in SENTENCE_END.split(line):
                claim = any(p.search(sent) for p in CONTEXT_CLAIMS) or (
                    any(p.search(sent) for p in SWITCH_CLAIMS) and not NO_SWITCH.search(sent)
                    and not CLAUSE.search(sent))
                if claim:
                    found.append(" ".join(sent.split())[:300])
    return found


def code_flags(data):
    """The second check: [(sentence, [flag, ...])] for the reply's internal codes, [] when none.
    It raises on a fault of its own; main() turns that into a warning."""
    detector = load_detector()
    text = reply_prose(data)
    found = []
    for sent in detector.sentences(text):
        flags = []
        for kind, tok in detector.codes(sent):
            if (tok, kind) not in flags:
                flags.append((tok, kind))
        if flags:
            found.append((" ".join(sent.split())[:300],
                          [f"\"{tok}\" ({detector.KINDS[kind]})" for tok, kind in flags]))
    return found


def offered_tools(row):
    """The tool names a transcript row shows offered or used (Claude Code's row shapes, not documented)."""
    att = row.get("attachment") if isinstance(row.get("attachment"), dict) else {}
    names = []
    if att.get("type") == "prompt_snapshot" and isinstance(att.get("tools"), list):
        names += [t.get("name") for t in att["tools"] if isinstance(t, dict)]
    if att.get("type") == "deferred_tools_delta" and isinstance(att.get("addedNames"), list):
        names += att["addedNames"]
    if row.get("type") == "tools-used" and isinstance(row.get("tools"), list):
        names += row["tools"]
    return [n for n in names if isinstance(n, str)]


def tool_calls(row):
    """The tool_use blocks of an assistant row."""
    msg = row.get("message") if isinstance(row.get("message"), dict) else {}
    content = msg.get("content")
    if row.get("type") != "assistant" or not isinstance(content, list):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]


def documents(root=ROOT):
    """(the folders of the project's documents, the patterns the gate settings list), from the root."""
    work, names = "work", {}
    if (pathlib.Path(root) / "tools" / PATHS.name).is_file():
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("project_paths", pathlib.Path(root) / "tools" / PATHS.name)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        work, names = module.work(), module.names()
    folders = [work.strip("/")] + list(DOC_FOLDERS)
    patterns = []
    try:
        settings = json.loads((pathlib.Path(root) / LISTED[0]).read_text(encoding="utf-8"))
        listed = settings.get(LISTED[1], {}).get(LISTED[2], [])
        patterns = [re.sub(r"\{(\w+)\}", lambda m: names.get(m.group(1), m.group(0)), p)
                    for p in listed if isinstance(p, str)] if isinstance(listed, list) else []
    except (OSError, ValueError, AttributeError):
        pass
    return folders, patterns


def for_the_owner(rel, folders, patterns):
    if any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(pathlib.PurePosixPath(rel).name, p) for p in NOT_FOR_OWNER):
        return False
    return any(rel.startswith(f + "/") for f in folders) or any(fnmatch.fnmatch(rel, p) for p in patterns)


def turn_prompt(data, rows=None):
    """This turn's prompt id: "prompt_id" in the input, else the "promptId" of the last user row of the
    transcript (`rows`, read from transcript_path when not given); None when there is none."""
    prompt = data.get("prompt_id")
    if isinstance(prompt, str) and prompt:
        return prompt
    if rows is None:
        transcript = data.get("transcript_path")
        rows = list(read_jsonl(transcript)) if isinstance(transcript, str) and transcript else []
    return next((r.get("promptId") for r in reversed(rows) if r.get("type") == "user" and r.get("promptId")), None)


def turn_start(data, rows):
    """The index of the row that opens this turn: the first row that carries the turn's "promptId"
    (turn_prompt()); None when there is none."""
    prompt = turn_prompt(data, rows)
    return next((i for i, r in enumerate(rows) if prompt and r.get("promptId") == prompt), None)


def state_file(kind, session, root=ROOT):
    """The file .claude/state/<kind>_<session>.json; None for a session id that is not a name of letters, digits,
    "-" and "_"."""
    if not isinstance(session, str) or not re.fullmatch(r"[\w-]+", session):
        return None
    return pathlib.Path(root) / ".claude" / "state" / f"{kind}_{session}.json"


def reply_record(session, root=ROOT):
    """The file that holds the reply which ended the last turn of the session `session` (the docstring, "The
    record of the last reply"); None for a session id that is not a name of letters, digits, "-" and "_"."""
    return state_file("last_reply", session, root)


def due_note(session, root=ROOT):
    """The note of the approval card due after the plan's printout (the docstring, "Eleventh check"); None for a
    session id that is not a name of letters, digits, "-" and "_"."""
    return state_file("approval_due", session, root)


def write_json(path, value):
    """`value` written to `path` whole: first to a file beside it, then put in its place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(value), encoding="utf-8")
    os.replace(part, path)


def forget_reply(data, root=ROOT):
    """At each stop of the main session: its record of the last reply removed, and the eleventh check's note with
    it, since the card needs the record; main() keeps both while the eleventh check sends the reply back. It raises
    on a fault of its own; main() turns that into a warning."""
    for path in ([] if data.get("agent_id") else [reply_record(data.get("session_id"), root),
                                                  due_note(data.get("session_id"), root)]):
        if path is not None:
            path.unlink(missing_ok=True)


def record_reply(data, root=ROOT):
    """At a stop this hook lets go ahead: the reply written as the session's last, with the turn's prompt id; and,
    when the reply holds the plan's whole printout (printout_in()), the eleventh check's note. Nothing is written
    for an agent's stop, nor with no session id, prompt id or last_assistant_message. It raises on a fault of its
    own; main() turns that into a warning."""
    path = None if data.get("agent_id") else reply_record(data.get("session_id"), root)
    reply, prompt = data.get("last_assistant_message"), turn_prompt(data)
    if path is None or not isinstance(reply, str) or not reply.strip() or not isinstance(prompt, str):
        return
    write_json(path, {"session": data["session_id"], "prompt": prompt, "reply": reply})
    found = printout_in(data, root)
    if found:
        write_json(due_note(data["session_id"], root), {"session": data["session_id"], "prompt": prompt,
                                                        "fingerprint": found[0], "plan": found[1]})


def approval_card_put(turn, fingerprint, root=ROOT):
    """Whether the turn's rows put an approval card that carries `fingerprint` (the docstring, "Eleventh check")."""
    card = load_tool("after_card_for_stop", pathlib.Path(root) / AFTER_CARD)
    failed = {b.get("tool_use_id") for r in turn if r.get("type") == "user"
              for b in ((r.get("message") or {}).get("content") if isinstance(r.get("message"), dict) else None) or []
              if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error")}
    for call in calls_in(turn, (CARD_TOOL,)):
        if call.get("id") in failed:
            continue
        for q in (call.get("input") or {}).get("questions") or []:
            m = card.FINGERPRINT.search(str(q.get("question", ""))) if isinstance(q, dict) else None
            if m and m.group(1) == fingerprint and any(
                    isinstance(o, dict) and card.APPROVE.match(str(o.get("label", ""))) for o in q.get("options") or []):
                return True
    return False


def approval_due(data, root=ROOT):
    """The eleventh check: (the plan's fingerprint, its path) when the approval card is due in this turn and was not
    put; None otherwise. It removes the note when the note ends (the docstring, "Eleventh check"). It raises on a
    fault of its own; main() turns that into a warning."""
    path = None if data.get("agent_id") else due_note(data.get("session_id"), root)
    if path is None or not path.is_file():
        return None
    try:
        note = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        note = None
    if not isinstance(note, dict) or note.get("session") != data.get("session_id") or \
            not all(isinstance(note.get(key), str) for key in ("prompt", "fingerprint", "plan")):
        path.unlink(missing_ok=True)
        return None
    turn, _ = this_turn(data)
    if turn is None or turn_prompt(data) == note["prompt"]:
        return None
    root = pathlib.Path(root)
    if data.get("stop_hook_active") is True or not (root / PLAN_CHECK).is_file() or \
            approval_card_put(turn, note["fingerprint"], root) or \
            load_tool("check_plan_for_stop", root / PLAN_CHECK).plan_of(note["fingerprint"], root) is None:
        path.unlink(missing_ok=True)
        return None
    return note["fingerprint"], note["plan"]


def last_reply(session, root=ROOT):
    """(the reply, its turn's prompt id) that ended the last turn of the session `session`, as record_reply()
    wrote it; None when there is no such record, or one that cannot be read. The question check reads it."""
    path = reply_record(session, root)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path is not None else None
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("session") != session or \
            not all(isinstance(data.get(key), str) for key in ("prompt", "reply")):
        return None
    return data["reply"], data["prompt"]


def unsent_files(data, root=ROOT):
    """The fourth check: the files for the owner that this turn changed and the reply names, when the
    session has the file-sending tool and this turn did not call it; [] otherwise. It raises on a fault
    of its own; main() turns that into a warning."""
    transcript = data.get("transcript_path")
    if not isinstance(transcript, str) or not transcript:
        return []
    rows = list(read_jsonl(transcript))
    if not any(SEND_TOOL in offered_tools(r) or any(b.get("name") == SEND_TOOL for b in tool_calls(r))
               for r in rows):
        return []
    start = turn_start(data, rows)
    if start is None:
        return []
    turn, since = rows[start:], rows[start].get("timestamp")
    if any(b.get("name") == SEND_TOOL for r in turn for b in tool_calls(r)):
        return []
    if isinstance(since, str) and since:
        for path in glob.glob(os.path.join(os.path.splitext(transcript)[0], "subagents", "*.jsonl")):
            turn += [r for r in read_jsonl(path) if isinstance(r.get("timestamp"), str) and r["timestamp"] >= since]
    base = pathlib.Path(root).resolve()
    folders, patterns = documents(root)
    message = reply_text(data)
    found = []
    for row in turn:
        for block in tool_calls(row):
            key = EDIT_TOOLS.get(block.get("name"))
            value = (block.get("input") or {}).get(key) if key else None
            if not isinstance(value, str) or not value:
                continue
            full = (pathlib.Path(value) if os.path.isabs(value) else base / value).resolve()
            try:
                rel = full.relative_to(base).as_posix()
            except ValueError:
                continue
            if rel in found or not for_the_owner(rel, folders, patterns):
                continue
            tail = "/".join(rel.split("/")[-2:])
            if any(name in message for name in (rel, str(full), tail)):
                found.append(rel)
    return found


def owner_words(data):
    """The owner's message of this turn: the texts of the user rows that carry the turn's "promptId",
    tool results left out; "" when there is no transcript or no such row."""
    transcript = data.get("transcript_path")
    if not isinstance(transcript, str) or not transcript:
        return ""
    rows = list(read_jsonl(transcript))
    start = turn_start(data, rows)
    if start is None:
        return ""
    prompt, texts = rows[start].get("promptId"), []
    for row in rows[start:]:
        if row.get("type") != "user" or row.get("promptId") != prompt:
            continue
        content = (row.get("message") or {}).get("content") if isinstance(row.get("message"), dict) else None
        if isinstance(content, str):
            texts.append(content)
        elif isinstance(content, list):
            texts += [b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text"
                      and isinstance(b.get("text"), str)]
    return "\n".join(texts)


def model_ids(data):
    """The fifth check: the model identifiers the reply holds outside code marks, quoted lines and web
    addresses, once each; [] when none, or when the owner's message of this turn asks for one. It raises
    on a fault of its own; main() turns that into a warning."""
    text = URL_RE.sub(" ", reply_prose(data))
    found = []
    for m in MODEL_ID.finditer(text):
        ident = m.group(0).rstrip(".,;:!?-")
        if ident not in found:
            found.append(ident)
    if found:
        asked = owner_words(data)
        if MODEL_ID.search(asked) or ASKED.search(asked):
            return []
    return found


def sentences_of(text):
    """The sentences of a text, line by line, as the third check splits them."""
    return [s for para in BLANK_LINE.split(text) for line in para.split("\n") for s in SENTENCE_END.split(line)
            if s.strip()]


def unhomed_proposal(data):
    """The sixth check: (the proposal's first sentence, [what it does not name]) for a proposal of a rule, a
    principle or a preference that lacks a part; None otherwise, and when "stop_hook_active" is true. It
    raises on a fault of its own; main() turns that into a warning."""
    if data.get("stop_hook_active") is True:
        return None
    text = reply_prose(data) + card_text(data)
    sentences = sentences_of(text)
    proposals = [s for s in sentences if PROPOSAL.search(s) and RULE_CHANGE.search(s)]
    if not proposals:
        return None
    missing = []
    kinds = {k.lower().rstrip("s") for s in proposals for k in KIND.findall(s)} or \
        {k.lower().rstrip("s") for k in KIND.findall(text)}
    if not kinds:
        missing.append("its kind: a rule, a principle or a preference")
    named = [row for row, pattern in HOME_ROWS if any(pattern.search(s) for s in proposals)] or \
        [row for row, pattern in HOME_ROWS if pattern.search(text)]
    if not named and not OTHER_HOMES.search(text):
        missing.append("its home: a hook or a script, a skill or the rules file for a rule; PRINCIPLES.md or "
                       "the standing preferences in CLAUDE.md for a principle or a preference")
    if named and ("rule" in kinds or not kinds):   # a home of the order, and no other kind named: a rule
        chosen = max(named)
        for row, what in ((1, "a hook or a script"), (2, "a skill")):
            if row < chosen and not any(HOME_ROWS[row - 1][1].search(s) and RULED_OUT.search(s) for s in sentences):
                missing.append(f"why {what}, an earlier home of the order, was ruled out")
    return (" ".join(proposals[0].split())[:300], missing) if missing else None


def unweighed_words(data):
    """The sixth check's second part: the first sentence of the reply or this turn's cards that holds one of the five
    words, when the reply neither weighs a home nor says that nothing changes a rule; None otherwise, and when
    "stop_hook_active" is true. It raises on a fault of its own; main() turns that into a warning."""
    if data.get("stop_hook_active") is True:
        return None
    reply = reply_prose(data)
    text = reply + prose(card_text(data))
    sentences = sentences_of(text)
    named = [s for s in sentences if FIVE_WORDS.search(s)]
    if not named or NONE_CHANGED.search(reply):
        return None
    rows = [row for row, pattern in HOME_ROWS if pattern.search(text)]
    if KIND.search(text) and HOME_WORD.search(text) and (rows or OTHER_HOMES.search(text)):
        chosen = max(rows) if rows else 1
        if all(any(HOME_ROWS[row - 1][1].search(s) and RULED_OUT.search(s) for s in sentences)
               for row in (1, 2) if row < chosen):
            return None
    return " ".join(named[0].split())[:300]


# The seventh to tenth checks, and the notes the hooks queued: the rows of this turn.
CHOICE = re.compile(r"\b(?:should|shall)\b|(?:^|[,;:])\s*(?:can|could|may)\s+(?:I|we)\b|"
                    r"\b(?:do|would)\s+you\s+(?:want|like|prefer|rather|agree|approve|accept|mind)\b|\bwant\s+me\s+to\b|"
                    r"\b(?:choose|choice|choices|pick|prefer|preferred|decide|decisions?|approve|approval|agreed?|"
                    r"go[\s-]ahead|proceed|options?|alternatives?)\b|"
                    r"\b(?:ok(?:ay)?|all\s+right|alright|fine)\s+(?:to|if|with)\b|\bok(?:ay)?\s*\?|"
                    r"\bup\s+to\s+you\b|\byour\s+call\b", re.I)
EITHER = re.compile(r"\w\s+or\s+\w", re.I)
ASKS = re.compile(r"\b(?:let\s+me\s+know|tell\s+me|say\s+(?:which|whether|if)|"
                  r"please\s+(?:choose|pick|decide|approve|confirm|say|tell|let)|"
                  r"(?:needs?|awaits?|waits?\s+(?:on|for)|waiting\s+(?:on|for))\s+your|from\s+you|up\s+to\s+you|"
                  r"your\s+call)\b", re.I)
# The seventh check's triggers (the owner's "decision", "question" and the question mark, with the statement
# forms), and the sentence that says nothing waits on the owner, which its second part reads.
TRIGGER = re.compile(r"\b(?:decisions?|questions?|confirm)\b|\bwhether\s+(?:I|we)\b|"
                     r"\b(?:waiting|waits?)\s+(?:on|for)\s+you\b|\bneeds?\s+your\b|\byour\s+(?:call|word)\b", re.I)
NOTHING_WAITS = re.compile(
    r"\bnothing\s+(?:new\s+|else\s+|more\s+)?(?:is\s+)?(?:waiting|waits|left)\s+(?:on|for)\s+you\b"
    r"|\bwaiting\s+(?:on|for)\s+you\W{0,6}\s*(?:nothing|none)\b"
    r"|\bno\s+(?:open\s+|new\s+|pending\s+)?decisions?\s+(?:is\s+|are\s+)?(?:open|pending|waiting|waits|left)\b"
    r"|\bnothing\s+(?:new\s+)?(?:for\s+you\s+)?to\s+(?:decide|approve|rule\s+on)\b"
    r"|\bnothing\s+(?:new\s+)?(?:is\s+)?(?:open|pending)\s+(?:for|on)\s+you\b", re.I)
NEW_WORD = re.compile(r"\bnew\b", re.I)
RECOMMENDS = re.compile(r"\b(?:I\s+(?:would\s+|'d\s+)?(?:recommend|lean|suggest|propose)|my\s+(?:lean|recommendation)|"
                        r"(?:lean|recommendation)\s*:)|\(recommended\)", re.I)
OTHER_OPTION = re.compile(r"\b(?:strongest\s+other|other\s+options?|alternatives?)\b", re.I)
RULING = re.compile(r"\bruled\b|\brulings?\b|\bthe\s+owner(?:'s)?\s*(?::|answer|chose|said|approved|decided|ruled)|"
                    r"\bapproved\b|\bdecided\b", re.I)
CARD_TOOL = "AskUserQuestion"
# A plan's approval card carries the plan's fingerprint (.claude/hooks/after_card.py), and its answer goes to the plan's approvals.
APPROVAL_CARD = re.compile(r"fingerprint\b[^0-9a-f\n]{0,40}\b[0-9a-f]{8}\b", re.I)
JOB_FILE = re.compile(r"(?:^|/)JOB_[^/]+\.md$")


def load_tool(name, path):
    """A module of this project, loaded from its file, with no bytecode written beside it."""
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def this_turn(data):
    """(the main session's rows of this turn, its start in seconds or None); (None, None) with no turn."""
    transcript = data.get("transcript_path")
    if not isinstance(transcript, str) or not transcript:
        return None, None
    rows = list(read_jsonl(transcript))
    start = turn_start(data, rows)
    if start is None:
        return None, None
    try:
        since = datetime.datetime.fromisoformat(rows[start]["timestamp"].replace("Z", "+00:00")).timestamp()
    except (KeyError, AttributeError, ValueError):
        since = None
    return rows[start:], since


def calls_in(turn, names):
    return [b for r in turn or [] for b in tool_calls(r) if b.get("name") in names]


def card_text(data):
    """The question and each option of the cards put in this turn, a paragraph each; "" when none."""
    turn, _ = this_turn(data)
    parts = []
    for b in calls_in(turn, (CARD_TOOL,)):
        for q in (b.get("input") or {}).get("questions") or []:
            if isinstance(q, dict):
                parts.append(str(q.get("question", "")))
                parts += [f"{o.get('label', '')}: {o.get('description', '')}" for o in q.get("options") or []
                          if isinstance(o, dict)]
    return "".join("\n\n" + p for p in parts)


def asks_a_choice(sentence):
    """Whether a sentence asks the owner to choose, as the docstring's seventh check reads it."""
    if "?" in sentence:
        return bool(CHOICE.search(sentence) or EITHER.search(sentence))
    return bool(ASKS.search(sentence) and CHOICE.search(sentence))


def puts_to_the_owner(sentence):
    """Whether a sentence may put something to the owner, as the docstring's seventh check reads it: a question
    mark, a word of TRIGGER, or a choice asked; a sentence that says nothing waits on them is not."""
    if NOTHING_WAITS.search(sentence):
        return False
    return "?" in sentence or bool(TRIGGER.search(sentence)) or asks_a_choice(sentence)


def unasked_question(data):
    """The seventh check: the sentences that may put something to the owner, when no card was put this turn and the
    reply holds no plan's whole printout (printout_in())."""
    if data.get("stop_hook_active") is True:
        return []
    turn, _ = this_turn(data)
    if turn is None or calls_in(turn, (CARD_TOOL,)) or printout_in(data):
        return []
    return [" ".join(s.split())[:300] for s in sentences_of(reply_prose(data)) if puts_to_the_owner(s)][:3]


def plain_words(v):
    return " ".join(v.split()) if isinstance(v, str) else ""


def open_points(data, root, rows_too):
    """What waits on the owner: the current job's plan's open decisions and its approval, and with rows_too the
    to-do rows that wait on them (full tracking); [] when nothing does."""
    root, out = pathlib.Path(root), []
    job = root / "tools" / "job_record.py"
    record = load_tool("job_record_for_stop", job).current(data.get("session_id"), root) if job.is_file() else None
    plan = pathlib.Path(record).parent / f"PLAN_{pathlib.Path(record).parent.name}.json" if record else None
    if plan is not None and plan.is_file():
        saved = json.loads(plan.read_text(encoding="utf-8"))
        try:
            rel = plan.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = str(plan)
        decisions = saved.get("decisions") if isinstance(saved.get("decisions"), list) else []
        out += [f"a decision of {rel} with no ruled answer: \"{plain_words(d.get('decision'))[:200]}\""
                for d in decisions if isinstance(d, dict) and not plain_words(d.get("ruled"))]
        check = root / "tools" / "check_plan.py"
        if check.is_file():
            module = load_tool("check_plan_for_stop", check)
            if module.approval_reasons(saved):
                out.append(f"the approval of {rel}: no approval the owner gave holds its fingerprint now, "
                           f"{module.fingerprint(saved)}")
    core = root / "tools" / "backlog_core.py"
    if rows_too and core.is_file() and (root / "tools" / "backlog.py").is_file():
        module = load_tool("backlog_core_for_stop", core)
        if pathlib.Path(module.TABLE).is_file():
            out += [f"the to-do row \"{plain_words(r.get('title'))[:200]}\", which waits on the owner"
                    for r in module.load(module.TABLE).get("rows", [])
                    if isinstance(r, dict) and r.get("owner") == "owner" and r.get("status") == "open"]
    return out[:8] + ([f"and {len(out) - 8} more"] if len(out) > 8 else [])


def waiting_claimed(data, root=ROOT):
    """The seventh check's second part: (the sentence that says nothing waits on the owner, [what waits]) when
    something waits; None otherwise, and when "stop_hook_active" is true."""
    if data.get("stop_hook_active") is True:
        return None
    claims = [s for s in sentences_of(reply_prose(data)) if NOTHING_WAITS.search(s)]
    if not claims:
        return None
    waiting = open_points(data, root, rows_too=not all(NEW_WORD.search(s) for s in claims))
    return (" ".join(claims[0].split())[:300], waiting) if waiting else None


def reasonless_leans(data, root=ROOT):
    """The eighth check: the first recommending sentence of each paragraph that compares with no other option."""
    path = pathlib.Path(root) / "tools" / "lean_check.py"
    if data.get("stop_hook_active") is True or not path.is_file():
        return []
    lean = load_tool("lean_check_for_stop", path)
    found = []
    for para in BLANK_LINE.split(reply_prose(data)):
        if RECOMMENDS.search(para) and not lean.compares(para) and not OTHER_OPTION.search(para):
            found += [" ".join(s.split())[:300] for s in sentences_of(para) if RECOMMENDS.search(s)][:1]
    return found


def decisions_changed(plan, since):
    """True when the saved plan's decisions changed in this turn."""
    if since is None or plan.stat().st_mtime < since:
        return False
    try:
        head = subprocess.run(["git", "-C", str(plan.parent), "show", f"HEAD:./{plan.name}"], capture_output=True,
                              text=True, timeout=10)
        before = json.loads(head.stdout).get("decisions") if head.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return True
    if head.returncode != 0:
        return True
    return before != json.loads(plan.read_text(encoding="utf-8")).get("decisions")


def ruling_without_plan(data, root=ROOT):
    """The ninth check: the plans whose decisions stayed while this turn wrote a ruling into their job record."""
    if data.get("stop_hook_active") is True:
        return []
    turn, since = this_turn(data)
    if turn is None:
        return []
    root = pathlib.Path(root)
    records = set()
    for b in calls_in(turn, tuple(EDIT_TOOLS)):
        ti = b.get("input") or {}
        path = str(ti.get("file_path") or "").replace("\\", "/")
        new = " ".join(str(ti.get(k) or "") for k in ("content", "new_string"))
        new += " ".join(str(e.get("new_string") or "") for e in ti.get("edits") or [] if isinstance(e, dict))
        if JOB_FILE.search(path) and RULING.search(new):
            records.add((root / path).resolve())
    job = root / "tools" / "job_record.py"
    rulings = [b for b in calls_in(turn, (CARD_TOOL,)) if not all(
        APPROVAL_CARD.search(str(q.get("question", ""))) for q in (b.get("input") or {}).get("questions") or []
        if isinstance(q, dict))]
    if rulings and job.is_file():
        current = load_tool("job_record_for_stop", job).current(data.get("session_id"), root)
        if current is not None:
            records.add(pathlib.Path(current).resolve())
    found = []
    for record in sorted(records):
        plan = record.parent / f"PLAN_{record.parent.name}.json"
        if plan.is_file() and not decisions_changed(plan, since):
            try:
                found.append(plan.relative_to(root.resolve()).as_posix())
            except ValueError:
                found.append(str(plan))
    return found


def sent_changed(data, root=ROOT):
    """The tenth check: [(file, version)] of the files sent to the owner that changed with the same version."""
    hook = pathlib.Path(root) / ".claude" / "hooks" / "after_send.py"
    if data.get("stop_hook_active") is True or not hook.is_file():
        return []
    return load_tool("after_send_for_stop", hook).changed_unversioned(root)


def queued_notes(data, root=ROOT):
    """The notes the hooks queued for the coordinator and no hook showed yet (tools/job_record.py); the reminders on
    wording stay queued for the owner's next message, unless a note keeps the turn going anyway."""
    job = pathlib.Path(root) / "tools" / "job_record.py"
    if not job.is_file():
        return []
    module = load_tool("job_record_notes", job)
    notes = module.take_notes(data.get("session_id"), root, reminders=False)
    return notes + module.take_notes(data.get("session_id"), root) if notes else notes


REMINDER_HEAD = ("The stop hook's reminder on the wording of your reply that began \"{start}\". It let that reply "
                 "end its turn, since these points ask for wording only (.claude/hooks/stop_guard.py, \"Substance "
                 "and wording\"). Apply them in your next reply:")


def queue_reminder(data, wording, root=ROOT):
    """Queues the points of wording as one reminder, which the hook on the owner's next message shows
    (tools/job_record.py, add_note(reminder=True)). False when it cannot be queued: an agent's stop, no session id,
    or no tools/job_record.py; the points are then sent back as before."""
    job = pathlib.Path(root) / "tools" / "job_record.py"
    session = data.get("session_id")
    if data.get("agent_id") or not job.is_file() or not isinstance(session, str):
        return False
    module = load_tool("job_record_notes", job)
    if not module.SESSION_ID.fullmatch(session):
        return False
    words = " ".join(reply_text(data).split())
    start = words if len(words) <= 60 else words[:60].rsplit(" ", 1)[0] + " ..."
    module.add_note(session, "\n\n".join([REMINDER_HEAD.format(start=start)] + wording), root, reminder=True)
    return True


def measured_for_owner(data, closing, uncounted):
    """The context's measure, shown to the owner when the reply's closing line lacks it or gives other figures, or
    gives the tokens without the compactions: the hook adds the line itself. None without a measure."""
    if not (closing and (closing["missing"] or closing["wrong"])) and not uncounted:
        return None
    line = (closing or {}).get("line") or line_to_quote(data)
    return f"The context, as the stop hook measured it now: {line}" if line else None


def log_reply(data, reason):
    """The reply sent back, or a pass after one, in the hooks' log (tools/hook_log.py, record(), which says a failed
    write itself). A log that cannot be loaded is said on the error output; returns 1 then, Stop's code, else 0."""
    try:
        module = load_tool("hook_log_for_stop", ROOT / "tools" / "hook_log.py")
    except Exception as error:
        print(f"stop_guard: the hooks' log could not be loaded ({type(error).__name__}: {error}), so this reply's "
              "checks are not logged.", file=sys.stderr)
        return 1
    module.record("stop_guard", data, reason, ROOT)
    return 0


def logged(data, error):
    """A fault of one check: its "fault" line in the hooks' log and its line on the error output (tools/hook_log.py,
    fault()); main() keeps the check's warning to the owner. Returns the code the hook ends with: 1, Stop's."""
    try:
        return load_tool("hook_log_for_stop", ROOT / "tools" / "hook_log.py").fault("stop_guard", data, error, ROOT,
                                                                                    default=1)
    except Exception as again:  # the log's module failed too: both errors are said, never swallowed
        print(f"stop_guard: a check failed ({type(error).__name__}: {error}), and so did the hooks' log "
              f"({type(again).__name__}: {again}).", file=sys.stderr)
        return 1


def bullet_list(found):
    return "\n".join(f"- \"{x}\"" if isinstance(x, str) else f"- {x[0]} (version: {x[1]})" for x in found)


# The one sentence that ends every send-back: after a send-back, only the corrections (the owner's rule).
ONLY_CORRECTIONS = ("Your next message gives only the corrected or added sentences, each whole, and names the message "
                    "they fix; it does not give the whole message again.")


def waiting_words(found):
    sentence, waiting = found
    return (f"The reply says that nothing waits on the owner: \"{sentence}\"\nThese wait on them:\n"
            + "\n".join(f"- {w}" for w in waiting) + "\nCorrect that sentence: name what waits, or put it to the owner "
            "now (records/RULES.md, section 2.2). This check sends a reply back once per turn.")


LATER_CHECKS = [
    (unasked_question, "Your reply holds a question or names a decision, and no card was put in this turn:\n{found}\n"
     "If it asks the owner to choose, put it on a question card (AskUserQuestion) with your lean; a question of fact "
     "stays in the chat (the skill coordinator, section 11, item 10). If it asks no choice, say so in one line. This "
     "check sends a reply back once per turn."),
    (waiting_claimed, waiting_words),
    (reasonless_leans, "The reply recommends without saying why it beats the strongest other option:\n{found}\n"
     "Give the recommendation again with that reason, a sentence that names the other option or compares with it "
     "(records/RULES.md, section 1.6)."),
    (ruling_without_plan, "A ruling went into a job record in this turn, and the saved plan's decisions did not "
     "change:\n{found}\nAdd the ruling to the plan's decisions (the skill coordinator, section 9), or say why it "
     "changes none. This check sends a reply back once per turn."),
    (sent_changed, "File(s) sent to the owner changed since they were sent, and their version did not:\n{found}\n"
     "Raise the version in the file (its first heading's \"(version N\", or a line \"Version N\") or put the change "
     "back, then send it again (records/RULES.md, section 8). This check sends a reply back once per turn while "
     "such a file stays."),
]


# The checks of wording (the docstring, "Substance and wording"): their points cost no turn of their own.
WORDING_CHECKS = (uncounted_compactions, closing_line, model_ids, unweighed_words, reasonless_leans)


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))
    return 0


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError as error:
        raise ValueError(f"input not as documented: not JSON ({error})")
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}")
    if data.get("last_assistant_message") is not None and not isinstance(data["last_assistant_message"], str):
        raise ValueError("input not as documented: last_assistant_message is "
                         f"{type(data['last_assistant_message']).__name__}, not text")
    reasons, wording, warning, faults = [], [], None, []   # the points of substance, and those of wording
    try:
        missing = unopened_citations(data)
    except Exception as e:   # a fault of the first check: a warning to the owner only
        missing = []
        faults.append(logged(data, e))
        warning = (f"The stop hook's check that each URL cited was opened could not check the last reply "
                   f"({type(e).__name__}: {e}).")
    if missing:
        reasons.append("The reply cites URLs that were never opened in this session: " + ", ".join(missing)
                       + ". A search result is not a source. Open each page (WebFetch, the browser, Claude Code's "
                       "agent web-fetch, or curl in a shell command) and "
                       "check the statement against it, or remove the citation, or mark that line "
                       "'unverified'. Correct any statement the page does not support.")
    try:
        printout_in(data)   # read once here; each check of prose then reads what it found
    except Exception as e:   # the plan's printout: a warning to the owner only, and the printout read as prose
        _PRINTOUTS[(reply_text(data), str(ROOT))] = None
        faults.append(logged(data, e))
        fault = (f"The stop hook could not read the plan's printout in the last reply, so its checks read the "
                 f"printout as your own words ({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    try:
        due = approval_due(data)
    except Exception as e:   # a fault of the eleventh check: a warning to the owner only
        due = None
        faults.append(logged(data, e))
        fault = (f"The stop hook's check that the approval card follows the plan's printout could not check this "
                 f"turn ({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    if due:
        reasons.append(f"The turn before ended with the whole printout of {due[1]}, and no approval card that "
                       f"carries its fingerprint, {due[0]}, was put in this turn. Put that card now, as the first act "
                       "of your next message (the skill coordinator, section 2.1, item 3); the stop hook kept the "
                       "printout's record for it. If the owner's message in this turn asked to hold or change the "
                       "plan, say so in one line instead. This check sends a reply back once, and its note then ends.")
    else:
        try:
            forget_reply(data)
        except Exception as e:   # the record of the last reply: a warning to the owner only
            faults.append(logged(data, e))
            fault = (f"The stop hook could not remove its record of the last reply, which the question check reads "
                     f"({type(e).__name__}: {e}).")
            warning = f"{warning} {fault}" if warning else fault
    try:
        found = code_flags(data)
    except Exception as e:   # a fault of the second check: sent back with a warning to the owner
        found, fault = [], f"{type(e).__name__}: {e}"
        faults.append(logged(data, e))
        said = ("The stop hook's check for internal codes (.claude/hooks/stop_guard.py) could not check "
                f"the last reply ({fault}).")
        warning = f"{warning} {said}" if warning else said
        if data.get("stop_hook_active") is not True:
            reasons.append(f"The check for internal codes could not check this reply ({fault}). Tell the "
                           "owner, in your next message, that this check failed and why.")
    if found:
        count = sum(len(flags) for _, flags in found)
        listed = "\n".join(f"- {', '.join(flags)}, in: \"{sent}\"" for sent, flags in found)
        reasons.append(f"The reply names {count} item(s) by internal codes, which the owner cannot read:\n"
                       f"{listed}\n"
                       "The reply is already shown. In your next message, give each of these sentences again in "
                       "plain words: name the thing by what it is, not by its code, its number or its "
                       "abbreviation; a code with its meaning beside it still counts. Not read: fenced code "
                       "blocks, code in backticks, quoted lines (starting with \">\") and web addresses. "
                       "This check sends the reply back each time it holds a code.")
    try:
        claims = unmeasured_claims(data)
    except Exception as e:   # a fault of the third check: a warning to the owner only
        claims = []
        faults.append(logged(data, e))
        fault = (f"The stop hook's check of claims about the context could not check the last reply "
                 f"({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    if claims:
        listed = "\n".join(f"- \"{c}\"" for c in claims)
        reasons.append("The reply says something about the context, or about switching to a fresh session, with no "
                       f"measured figure:\n{listed}\n"
                       "Claude cannot see how full its context is. Run python3 tools/measure_context.py and give the "
                       "sentence again with its figure (tokens in use, or the share of the window) in the same "
                       "paragraph, or quote its last line; or withdraw the claim. \"A fresh session should take over: "
                       "no\" needs no "
                       "figure. This check sends the reply back each time it holds such a claim.")
    try:
        closing = closing_line(data)
    except Exception as e:   # a fault of the third check: a warning to the owner only
        closing = None
        faults.append(logged(data, e))
        fault = (f"The stop hook's check of the closing line could not check the last reply "
                 f"({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    try:
        uncounted = uncounted_compactions(data, skip_last=closing is not None)
    except Exception as e:   # a fault of the third check: a warning to the owner only
        uncounted = []
        faults.append(logged(data, e))
        fault = (f"The stop hook's check that the context's size comes with its compactions could not check the last "
                 f"reply ({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    if uncounted:
        listed = "\n".join(f"- \"{c}\"" for c in uncounted)
        line = line_to_quote(data)
        quote = (f"Quote this line, measured now, which holds both: \"{line}\"" if line else
                 "Run python3 tools/measure_context.py and quote its last line, which holds both.")
        wording.append("The reply gives the context's size without the times the context was compacted:\n"
                       f"{listed}\n{quote} The context watch gives the same line at each owner message.")
    if closing and (closing["missing"] or closing["wrong"]):
        parts = []
        if closing["missing"]:
            parts.append("The reply's last paragraph, its closing line, lacks:\n"
                         + "\n".join(f"- {m}" for m in closing["missing"]))
        if closing["wrong"]:
            parts.append("The closing line's figures differ from the context's measure:\n"
                         + "\n".join(f"- {w}" for w in closing["wrong"]))
        quote = (f"Quote this line, measured now: \"{closing['line']}\"; then give the verdict and its reason." if
                 closing["line"] else "Run python3 tools/measure_context.py and give its figures; then the verdict and "
                 "its reason.")
        wording.append("\n".join(parts) + "\nEvery reply ends with a closing line: the tokens in use, their share of "
                       "the window and the times the context was compacted, then whether a fresh session should take "
                       f"over now, and why (records/RULES.md, section 2.2). {quote} This check reads the closing line "
                       "at the first stop of each turn, and at a later stop whose last paragraph gives a number of "
                       "tokens.")
    try:
        unsent = unsent_files(data)
    except Exception as e:   # a fault of the fourth check: a warning to the owner only
        unsent = []
        faults.append(logged(data, e))
        fault = (f"The stop hook's check that files made for the owner are sent to them could not check the "
                 f"last reply ({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    if unsent:
        listed = "\n".join(f"- {p}" for p in unsent)
        reasons.append("The reply names file(s) made or changed in this turn for the owner, and no file was sent "
                       f"to them in this turn:\n{listed}\n"
                       f"Send each of them with {SEND_TOOL} in your next message, so the owner sees it as a file "
                       "card. This check sends the reply back each time it names such a file and none was sent.")
    try:
        idents = model_ids(data)
    except Exception as e:   # a fault of the fifth check: a warning to the owner only
        idents = []
        faults.append(logged(data, e))
        fault = (f"The stop hook's check for model identifiers could not check the last reply "
                 f"({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    if idents:
        listed = ", ".join(f"\"{i}\"" for i in idents)
        wording.append(f"The reply names a model by its identifier: {listed}. Name each model by its family, e.g., "
                       "\"Opus\", as the owner reads them (the skill coordinator, section 11, item 4). If the owner "
                       "asked for the identifier, give it in code marks, which this check does not read.")
    try:
        unhomed = unhomed_proposal(data)
    except Exception as e:   # a fault of the sixth check: a warning to the owner only
        unhomed = None
        faults.append(logged(data, e))
        fault = (f"The stop hook's check that a proposed rule names its home could not check the last reply "
                 f"({type(e).__name__}: {e}).")
        warning = f"{warning} {fault}" if warning else fault
    if unhomed:
        sentence, missing = unhomed
        listed = "\n".join(f"- {m}" for m in missing)
        reasons.append(f"The reply proposes a rule, a principle or a preference: \"{sentence}\"\nIt does not name:\n"
                       f"{listed}\n"
                       "A proposal that would add or change one names its kind, its home and why each earlier home "
                       "of the order was ruled out (the skill coordinator, section 10). Put the proposal again with "
                       "them. This check sends a reply back once per turn.")
    else:
        try:
            unweighed = unweighed_words(data)
        except Exception as e:   # a fault of the sixth check: a warning to the owner only
            unweighed = None
            faults.append(logged(data, e))
            fault = (f"The stop hook's home reminder could not check the last reply ({type(e).__name__}: {e}).")
            warning = f"{warning} {fault}" if warning else fault
        if unweighed:
            wording.append(f"Your reply or card names a rule, a hook, a skill, a script or a principle: \"{unweighed}\"\n"
                           "Run the skill coordinator, section 10: say whether anything here adds or changes a rule, a "
                           "principle or a preference. If so, name its kind, its home by the order, and why each earlier "
                           "home was ruled out. If nothing does, say so in one line.")
    for check, words in LATER_CHECKS:
        try:
            found = check(data)
        except Exception as e:   # a fault of a later check: a warning to the owner only
            found = []
            faults.append(logged(data, e))
            fault = (f"The stop hook's check {check.__name__} could not check the last reply "
                     f"({type(e).__name__}: {e}).")
            warning = f"{warning} {fault}" if warning else fault
        if found:
            (wording if check in WORDING_CHECKS else reasons).append(
                words(found) if callable(words) else words.format(found=bullet_list(found)))
    try:
        notes = queued_notes(data)
    except Exception as e:   # the queued notes count as a check: a warning to the owner only
        notes = []
        faults.append(logged(data, e))
        fault = f"The stop hook could not take the notes the hooks queued ({type(e).__name__}: {e})."
        warning = f"{warning} {fault}" if warning else fault
    deferred = False
    if wording and not reasons and not notes:   # wording alone: no turn of its own (see "Substance and wording")
        try:
            deferred = queue_reminder(data, wording)
        except Exception as e:   # the reminder could not be queued: a warning, and the points sent back as before
            faults.append(logged(data, e))
            fault = (f"The stop hook could not queue its reminders on the reply's wording, so it sent the reply back "
                     f"({type(e).__name__}: {e}).")
            warning = f"{warning} {fault}" if warning else fault
        if deferred:
            shown = measured_for_owner(data, closing, uncounted)
            if shown:
                warning = f"{shown} {warning}" if warning else shown
    if notes and not reasons:
        notes = notes + wording   # the notes keep the turn going anyway: the points of wording join them
    elif not deferred:
        reasons += wording        # sent back with the points of substance, or as before when no reminder was queued
    out = {"decision": "block", "reason": "\n\n".join(reasons + [ONLY_CORRECTIONS])} if reasons else {}
    if notes and reasons:
        out["reason"] += "\n\nNotes the hooks queued for you:\n" + "\n".join(notes)
    elif notes:
        out["hookSpecificOutput"] = {"hookEventName": "Stop", "additionalContext": "\n".join(notes)}
    if not out:   # no reply sent back and no queued notes: the stop ends the turn
        try:
            record_reply(data)
        except Exception as e:   # the record of the last reply: a warning to the owner only
            faults.append(logged(data, e))
            fault = (f"The stop hook could not record this reply for the question check ({type(e).__name__}: {e}). "
                     "An approval card put after it is refused.")
            warning = f"{warning} {fault}" if warning else fault
    faults.append(log_reply(data, out.get("reason")))
    if warning:
        out["systemMessage"] = warning
    if out:
        emit(out)
    return max(faults)   # 0, or 1 after a fault: the JSON printed still decides


if __name__ == "__main__":
    RAW = b""
    try:
        RAW = sys.stdin.buffer.read()
        sys.stdin = io.StringIO(RAW.decode("utf-8"))
        code = main()
    except Exception as error:  # its own error: a "fault" line in the hooks' log, said, its event's code
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
            import hook_log
            code = hook_log.fault("stop_guard", RAW, error, default=1)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"stop_guard: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 1
    sys.exit(code)
