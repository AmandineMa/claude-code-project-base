#!/usr/bin/env python3
"""relaunch.py: reads a session's earlier agents, for the relaunch rule.

A restart of the container stops every running agent, but its files survive: the
agent's transcript and the notes in its scratch folder. So a brief that an earlier agent
of the session ran without returning its report is launched again only with a launch
message that names that agent's transcript and its notes folder, each by its full path,
so that the new agent continues from them. An earlier agent still running counts too: a
second launch of its brief is a duplicate, and the coordinator waits for its report.

These scripts load this module:
  - the launch hook .claude/hooks/check_relaunch_hook.py, and where no hook runs,
    tools/check_relaunch.py: the relaunch rule;
  - .claude/hooks/agent_return.py, at an agent's return: whether it finished (state(),
    has_handback());
  - tools/file_report.py, which files an agent's report (rounds() below);
  - tools/closeout.py, for its check AR, and through it .claude/hooks/session_start.py at a
    resume and .claude/hooks/context_watch.py past its threshold: the agents that have not
    finished, and those that no longer count (read_agent(), describe(), settled(),
    read_stops());
  - .claude/hooks/guard_launch.py and, with saved work orders,
    .claude/hooks/check_plan_hook.py and tools/check_plan.py: the briefs a launch names
    (named_briefs(), BRIEF);
  - tools/next_session.py, and through it .claude/hooks/guard_session_effort.py: the check of
    the owner's words (owner_said()), the session's transcript (session_of()) and the writing
    of a record (save_record()).
It reads the transcripts through tools/transcript.py, the one module that reads a
session's transcript.

What it reads (Claude Code's files; the hooks page documents only the paths):
  - the session's transcript, the hook input's "transcript_path";
  - beside it, the agents' transcripts: <transcript without .jsonl>/subagents/
    agent-<id>.jsonl, one JSON object a line;
  - an agent's launch message: the text of the first row whose "type" is "user"; its
    "message" "content" is a text, or a list of blocks whose "text" blocks are read;
  - finished, paused or running (state(); "returned" is "finished"). The agent has finished
    when its last row of type "user" or "assistant" ends a round with its report: the
    successful result (a "tool_result" block, not "is_error": true) of its SubagentHandback
    call; or, for an agent without that tool, an "assistant" row whose
    "stop_reason" is "end_turn", with no background task of its own still open. Claude Code
    provides SubagentHandback in auto mode, and only a hand-back delivers an agent's report
    there (the hooks page, the tools' input, "SubagentHandback"). An agent has the tool when
    it called it, when a row of the harness ("isMeta": true) names it, or when the caller
    knows the session is in auto mode (a hook's input, "permission_mode"). A round that ends
    with text otherwise is a pause: the agent has the tool, or a background task it started
    is still open. A task starts with a tool result that begins "Command running in
    background with ID: <id>". It ends with Claude Code's notice, a text that begins
    "<task-notification>" and holds "<task-id><id></task-id>" and a "<status>" other than
    "running": a row of type "user" when the agent is idle, or a row of type "attachment"
    whose "attachment" is a "queued_command" with that text as its "prompt" while the agent
    works. A text that ends a round right after a successful hand-back, with no message sent
    to the agent between them, is its closing text, which the hooks page names (SubagentStop,
    "last_assistant_message"): the agent has finished. Any other last row: the agent is running,
    or a restart stopped it. A resumed agent whose transcript goes on has not finished the
    round it is in;
  - the report of each round it returned: the "message" input of that SubagentHandback
    call, or the text of that "assistant" message. Claude Code writes one row per block
    of a message, the rows sharing the message's "id"; the texts of those rows are
    joined by a newline, as text_of() joins the text blocks of one row;
  - its agent type: "agentType" in its metadata file agent-<id>.meta.json;
  - its notes folder: the path, absolute or under "~/", that follows the first
    "Scratch folder:" (or "Notes folder:", in any case) in its launch message. A launch
    message that names none gives no notes folder, and only the transcript is then
    asked for;
  - in its metadata file, the "finished" mark, which is shown, not used: a running agent's file
    has no such key, and what the mark says at a pause is not known.
A line that is not JSON is skipped (a running agent's last line may be half written).
An agent transcript with no rows yet is skipped. One with rows but no launch message
raises Unreadable.

The rule. An agent "of a brief" is one whose launch message names the brief's path
(work/<task>/briefs/BRIEF_<name>.md, absolute or from the repository's root; any folders
may stand before work/, so a work folder under the private folder is read too). For each
brief a new launch names, its agents are put in launch order. Each agent without a
report, launched after the last one that returned a report, is owed: the new launch
message must name its transcript and its notes folder. A path in a message ends at a
space, a quote mark or a bracket; a trailing "/" and closing punctuation are set aside.

An agent that no longer counts (settled()). An agent that has not finished stops counting
for the gate's check AR, the start hook and the context hook in two cases:
  - a later agent of the session, launched on the same brief, has finished, and was launched
    after this agent's transcript was last written (its launch row's "timestamp" against the
    file's time): the relaunch shows that the work was done, and the stopped agent no longer
    writes;
  - the owner stopped it, and the stop is recorded (the command below), and its transcript was
    not written after the record.
A running agent, or one a restart stopped and nobody launched again, still counts: a
transcript written after the later launch, or after the record, reads as a running agent.

The owner's words (owner_said(), their one check, which tools/next_session.py and through it
.claude/hooks/guard_session_effort.py use too). Words count as the owner's only when they are
the whole of one text the owner sent in the session, spaces squeezed and case set aside
(owner_texts()):
  - a row of type "user" that sent() accepts;
  - a "queued_command" attachment that is not a notice of a task's end (a message typed while
    Claude works);
  - one answer of the owner to a card (the result of an AskUserQuestion call).
A part of such a text does not count, so words the owner wrote in another sense, or with a
"not" before them, are not taken for theirs. A card's question is the coordinator's text: of a
card's result, only the answers count (answers()). Where the result gives the form
"<question>"="<answer>", each answer is the text after its question, up to the last quote mark
before the next question or the end; a result without that form counts whole, as one answer. A
text equal to one of the card's questions, as the call's input gives them, never counts. Its
limits: a message that reaches the session as a row of type "user" from elsewhere reads as the
owner's too; the text of a card's result in the transcript is not documented, and the form
above is the one the tests model; a quote mark in the text after the last answer makes that
answer run on to it, and its words then match nothing.

The record of a stop: .claude/state/agents_stopped.json, {session id: {agent id: {"words",
"recorded", "briefs"}}}, which git ignores, so a record changes no content a run of the suite
tested. The command writes it only when the words are the owner's (owner_said()).

Usage: python3 tools/relaunch.py stopped AGENT_ID --words "THE OWNER'S WORDS" [--session ID]
  AGENT_ID      the agent's id, "agent-<id>" or "<id>", as the gate's check AR names it
  --words       the whole of the owner's message, or of their answer to a card, that stops it,
                as they wrote it, e.g., "Stop that agent, we drop the brief."
  --session ID  the session (default: the variable CLAUDE_CODE_SESSION_ID)
Exit 0: the stop is recorded. Exit 1: refused: no such agent in the session, it has finished,
or the words are not the whole of a message or a card's answer of the owner. Exit 2: its own
fault: no session id, no transcript of the session, a file it cannot read or write, or a wrong
command line.

Limits. Only the agents of the session whose transcript is given are read: a relaunch in
a later session is not seen. A running agent and a stopped one look alike, so the
refusal tells the coordinator to wait for a running one. The form of the transcripts is
Claude Code's, not documented: if it changes, earlier agents may be missed, or every
agent may look as if it never returned.
"""
import argparse
import datetime
import importlib.util
import json
import os
import pathlib
import re
import sys

BRIEF = re.compile(r"(?<![\w.~/-])((?:/|~/)?(?:[\w.-]+/)*work/[\w.-]+/briefs/BRIEF_[\w.-]+?\.md)(?![\w/-]|\.\w)")
HANDBACK = "SubagentHandback"
STARTED = re.compile(r"\s*Command running in background with ID: ([\w-]+)")
NOTICE = "<task-notification>"
ENDED = re.compile(r"<task-id>([\w-]+)</task-id>.*?<status>([\w-]+)</status>", re.S)
NOTES = re.compile(r"(?:scratch|notes) folder:[ \t]*`?((?:/|~/)[^\s`'\"<>()\[\]{}]+)", re.I)
NAMED_PATH = re.compile(r"(?<![\w.-])((?:/|~/)[^\s`'\"<>()\[\]{}]+)")
TRAILING = ".,;:!?"
ROOT = pathlib.Path(__file__).resolve().parents[1]
STOPS = pathlib.Path(".claude") / "state" / "agents_stopped.json"
CARD = "AskUserQuestion"
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
ANSWER = re.compile(r'"[^"\n]*"="')   # a question and the start of its answer, in a card's result


def _load_transcript():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("transcript", pathlib.Path(__file__).resolve().parent / "transcript.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


transcript_module = _load_transcript()
default_transcript = transcript_module.default_transcript
subagents_folder = transcript_module.subagents_folder


class Unreadable(Exception):
    """An agent transcript of the session that cannot be read."""


def resolve(path, root):
    p = pathlib.Path(os.path.expanduser(path))
    return (p if p.is_absolute() else pathlib.Path(root) / p).resolve()


def named_briefs(prompt, root):
    """The briefs a launch message names, resolved from the repository's root, in order, once each."""
    seen = []
    for m in BRIEF.finditer(prompt):
        p = resolve(m.group(1), root)
        if p not in seen:
            seen.append(p)
    return seen


def clean(path):
    """A path as written, made comparable: "~/" expanded, closing punctuation and a trailing "/" set aside."""
    path = path.rstrip(TRAILING).rstrip("/") or "/"
    return os.path.normpath(os.path.expanduser(path))


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b["text"] for b in content
                         if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    return ""


def blocks_of(row):
    content = (row.get("message") or {}).get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def rounds(rows):
    """Each round the agent ended with its report, in order: a list of dicts with "row" (the
    index of the row that ends the round), "report" (its text; None for a hand-back call
    whose "message" is not a text) and "handback" (True when the round ended with a hand-back)."""
    calls, out = {}, []
    for i, r in enumerate(rows):
        kind = r.get("type")
        if kind == "assistant":
            msg = r.get("message") or {}
            blocks = blocks_of(r)
            for b in blocks:
                if b.get("type") == "tool_use" and b.get("name") == HANDBACK:
                    given = b.get("input") if isinstance(b.get("input"), dict) else {}
                    calls[b.get("id")] = given.get("message") if isinstance(given.get("message"), str) else None
            if msg.get("stop_reason") == "end_turn" and not any(b.get("type") == "tool_use" for b in blocks):
                text, mid = text_of(msg.get("content")), msg.get("id")
                if out and mid is not None and out[-1].get("message") == mid:
                    earlier = out[-1]["report"] or ""
                    out[-1] = {"row": i, "report": "\n".join(t for t in (earlier, text) if t), "message": mid}
                else:
                    out.append({"row": i, "report": text, "message": mid})
        elif kind == "user":
            results = [b for b in blocks_of(r) if b.get("type") == "tool_result" and b.get("tool_use_id") in calls]
            if results and all(b.get("is_error") is not True for b in results):
                out.append({"row": i, "report": calls[results[-1].get("tool_use_id")], "message": None,
                            "handback": True})
    return out


def texts_of(row):
    """Every text a row holds: its message's text, or a tool result's content, as one string."""
    content = (row.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    out = []
    for b in content if isinstance(content, list) else []:
        if isinstance(b, dict):
            inner = b.get("text") if b.get("type") == "text" else b.get("content")
            out += [inner] if isinstance(inner, str) else [text_of(inner)]
    return "\n".join(out)


def notice_of(row):
    """The text of Claude Code's notice of a task's end that a row holds, or ""."""
    if row.get("type") == "user":
        text = text_of((row.get("message") or {}).get("content"))
    elif row.get("type") == "attachment" and isinstance(row.get("attachment"), dict) \
            and row["attachment"].get("type") == "queued_command":
        text = row["attachment"].get("prompt")
    else:
        return ""
    return text if isinstance(text, str) and text.lstrip().startswith(NOTICE) else ""


def background_open(rows):
    """The ids of the background tasks the agent started that no later notice of its transcript ends."""
    started = {}
    for r in rows:
        if r.get("type") == "user":
            for b in blocks_of(r):
                if b.get("type") == "tool_result":
                    m = STARTED.match(texts_of({"message": {"content": [b]}}))
                    if m:
                        started[m.group(1)] = True
        for task, status in ENDED.findall(notice_of(r)):
            if status != "running" and task in started:
                started[task] = False
    return [task for task, running in started.items() if running]


def has_handback(rows):
    """True when the agent works with the tool SubagentHandback: it called it, or a row of the harness names it."""
    for r in rows:
        if r.get("type") == "assistant" and any(b.get("type") == "tool_use" and b.get("name") == HANDBACK
                                                for b in blocks_of(r)):
            return True
        if r.get("type") == "user" and r.get("isMeta") is True and HANDBACK in texts_of(r):
            return True
    return False


def sent(row):
    """True for a message sent to the agent: a row of type "user" with a text, not the harness's
    ("isMeta"), not a summary of the context ("isCompactSummary") and not a notice of a task's end."""
    if row.get("type") != "user" or row.get("isMeta") is True or row.get("isCompactSummary") is True:
        return False
    text = text_of((row.get("message") or {}).get("content"))
    return bool(text.strip()) and not text.lstrip().startswith(NOTICE)


def state(rows, auto=None):
    """"finished", "paused" or "running" (or stopped by a restart), as the module's docstring reads them.
    `auto`: True or False when the caller knows whether the session is in auto mode; None reads it from
    the transcript (has_handback())."""
    last = max((i for i, r in enumerate(rows) if r.get("type") in ("user", "assistant")), default=-1)
    found = rounds(rows)
    if not found or found[-1]["row"] != last:
        return "running"
    if found[-1].get("handback"):   # a hand-back: its successful result ends the work in any mode
        return "finished"
    if len(found) > 1 and found[-2].get("handback") and \
            not any(sent(r) for r in rows[found[-2]["row"] + 1:found[-1]["row"]]):
        return "finished"   # its closing text after the hand-back
    if (has_handback(rows) if auto is None else auto) or background_open(rows):
        return "paused"
    return "finished"


def has_returned(rows, auto=None):
    """True when the agent has finished, its last round ended with its report (state())."""
    return state(rows, auto) == "finished"


def read_rows(path):
    """The rows of an agent transcript, each a dict; a line that is not JSON is skipped."""
    try:
        return transcript_module.read_rows(path)
    except OSError as e:
        raise Unreadable(f"the agent transcript {path} cannot be read ({getattr(e, 'strerror', None) or e})")


def read_agent(path, root, auto=None):
    """One earlier agent from its transcript, as a dict; None when the transcript has no rows yet."""
    rows = read_rows(path)
    if not rows:
        return None
    first = next((r for r in rows if r.get("type") == "user"), None)
    launch = text_of((first.get("message") or {}).get("content")) if first else ""
    if not launch.strip():
        raise Unreadable(f"the agent transcript {path} holds no launch message (no row of type \"user\" with a text)")
    m = NOTES.search(launch)
    meta = path.with_name(path.name[:-len(".jsonl")] + ".meta.json")
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
        finished = data.get("finished") is True
        kind = data.get("agentType") if isinstance(data.get("agentType"), str) else None
    except (OSError, ValueError, AttributeError):
        finished, kind = False, None
    stamp = first.get("timestamp") if isinstance(first.get("timestamp"), str) else ""
    return {"id": path.name[:-len(".jsonl")], "transcript": str(path), "launch": launch,
            "briefs": named_briefs(launch, root), "notes": clean(m.group(1)) if m else None,
            "returned": has_returned(rows, auto), "state": state(rows, auto), "launched": stamp,
            "written": path.stat().st_mtime, "open": background_open(rows),
            "finished": finished, "type": kind, "reports": [x["report"] for x in rounds(rows)]}


def earlier_agents(transcript, root, auto=None):
    """Every earlier agent of the session whose transcript is `transcript`, oldest first. `auto` as in state()."""
    folder = subagents_folder(transcript)
    if not folder.is_dir():
        return []
    agents = [read_agent(p, root, auto) for p in sorted(folder.glob("agent-*.jsonl")) if p.is_file()]
    return sorted((a for a in agents if a), key=lambda a: (a["launched"], a["written"], a["id"]))


def owed(brief, agents):
    """The agents of the brief whose two paths a new launch must name: those without a report,
    launched after the last agent of the brief that returned one."""
    mine = [a for a in agents if brief in a["briefs"]]
    last = max((i for i, a in enumerate(mine) if a["returned"]), default=-1)
    return [a for a in mine[last + 1:] if not a["returned"]]


def named_paths(prompt):
    """The paths a launch message names, absolute or under "~/", made comparable."""
    return {clean(m.group(1)) for m in NAMED_PATH.finditer(prompt)}


def unmet(prompt, briefs, agents):
    """[(brief, agent, [what the message does not name])] for each owed agent not fully named."""
    paths, out = named_paths(prompt), []
    for b in briefs:
        for a in owed(b, agents):
            missing = []
            if clean(a["transcript"]) not in paths:
                missing.append("its transcript")
            if a["notes"] and a["notes"] not in paths:
                missing.append("its notes folder")
            if missing:
                out.append((b, a, missing))
    return out


def describe(agent):
    """An agent in words: its id, when it was launched and last written, its two paths."""
    written = datetime.datetime.fromtimestamp(agent["written"], datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    notes = agent["notes"] or "none named in its launch message"
    return (f"{agent['id']} ({agent.get('state', 'running')}; launched {agent['launched'] or 'at an unknown time'}; "
            f"transcript last written "
            f"{written}; {'marked finished' if agent['finished'] else 'not marked finished'} in its metadata file): "
            f"its transcript {agent['transcript']}, its notes folder {notes}")


def instant(stamp):
    """A transcript's time, e.g., "2026-12-20T01:25:00.123Z", in seconds since the epoch; None when it is none."""
    try:
        moment = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=datetime.timezone.utc)).timestamp()


def read_stops(root, sid):
    """The stops recorded for session `sid` in the project at `root`: {agent id: {"words", "recorded", ...}};
    {} when there is none, or the record cannot be read."""
    try:
        data = json.loads((pathlib.Path(root) / STOPS).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return {}
    found = data.get(sid) if isinstance(data, dict) else None
    return {k: v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}


def settled(agent, brief, agents, stops):
    """Why an agent that has not finished no longer counts, in words; None when it still counts (the module's
    docstring). `agents`: [(agent, its brief)] of the session; `stops`: read_stops()."""
    if agent["state"] == "finished":
        return None
    stop = stops.get(agent["id"])
    recorded = instant(stop.get("recorded")) if stop else None
    if recorded is not None and agent["written"] <= recorded:
        return f"stopped on the owner's word, recorded {stop['recorded']}: \"{stop.get('words', '')}\""
    for other, other_brief in agents:
        launched = instant(other["launched"])
        if other is not agent and other_brief == brief and other["state"] == "finished" and launched is not None \
                and launched >= agent["written"]:
            return (f"a later agent of its brief, {other['id']}, launched {other['launched']} after this agent's "
                    "transcript was last written, has finished")
    return None


def squeezed(text):
    return " ".join(text.split()).casefold()


def questions_of(block):
    """The questions' texts of an AskUserQuestion call, as its input gives them ("questions", each with its
    "question"); [] when it gives none."""
    given = block.get("input") if isinstance(block.get("input"), dict) else {}
    asked = given.get("questions") if isinstance(given.get("questions"), list) else []
    return [q["question"] for q in asked if isinstance(q, dict) and isinstance(q.get("question"), str)]


def answers(text, questions):
    """The owner's answers in the text of a card's result (the module's docstring, "The owner's words"):
    each answer of the form "<question>"="<answer>", else the whole text. A text equal to one of the card's
    `questions` is left out, and so is an empty one."""
    starts = sorted({m.start(): m.end() for q in questions for m in re.finditer(re.escape(f'"{q}"="'), text)}.items())
    starts = starts or [(m.start(), m.end()) for m in ANSWER.finditer(text)]
    found = [text] if not starts else []
    for i, (_, end) in enumerate(starts):
        part = text[end:starts[i + 1][0] if i + 1 < len(starts) else len(text)]
        found.append(part[:part.rfind('"')] if '"' in part else part)
    asked = {squeezed(q) for q in questions}
    return [a for a in found if squeezed(a) and squeezed(a) not in asked]


def owner_texts(rows):
    """The texts the owner sent in the session, each whole (the module's docstring, "The owner's words")."""
    cards = {b.get("id"): questions_of(b) for r in rows if r.get("type") == "assistant" for b in blocks_of(r)
             if b.get("type") == "tool_use" and b.get("name") == CARD}
    out = []
    for r in rows:
        if r.get("isSidechain") is True:
            continue
        if sent(r):
            out.append(text_of(r["message"]["content"]))
        elif r.get("type") == "attachment" and isinstance(r.get("attachment"), dict) \
                and r["attachment"].get("type") == "queued_command" and isinstance(r["attachment"].get("prompt"), str) \
                and not r["attachment"]["prompt"].lstrip().startswith(NOTICE):
            out.append(r["attachment"]["prompt"])
        elif r.get("type") == "user":
            for b in blocks_of(r):
                if b.get("type") == "tool_result" and b.get("tool_use_id") in cards:
                    out += answers(texts_of({"message": {"content": [b]}}), cards[b["tool_use_id"]])
    return out


def owner_said(rows, words):
    """The text the owner sent in the session that the words are, whole, spaces squeezed and case set aside
    (owner_texts()); None when there is none. The one check of the owner's words (the module's docstring)."""
    wanted = squeezed(words) if isinstance(words, str) else ""
    if not wanted:
        return None
    return next((t for t in owner_texts(rows) if squeezed(t) == wanted), None)


def session_of(sid):
    """(the transcript of session `sid`, None), or (None, why there is none): `sid` is a session id of the right
    form, and the one file ~/.claude/projects/*/<sid>.jsonl is its transcript (tools/transcript.py)."""
    if not isinstance(sid, str) or not SESSION_ID.fullmatch(sid):
        return None, "no session id: CLAUDE_CODE_SESSION_ID is not set and no --session is given"
    transcript, why = transcript_module.session_transcript(sid)
    return (transcript, None) if transcript is not None else (None, f"no transcript of session {sid}: {why}")


def now_stamp():
    """The time now, in the form a transcript writes it, to the second, e.g., "2026-12-20T01:25:00Z"."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def save_record(path, sid, entry, key=None):
    """Writes `entry` into the record `path`, a JSON object {session id: ...} of .claude/state/, whole and at once:
    under `sid`, or under `sid` and `key`. The record's other entries stay. Returns the record's object. Raises
    OSError, UnicodeDecodeError or ValueError when the record cannot be read or written."""
    path = pathlib.Path(path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = data if isinstance(data, dict) else {}
    if key is None:
        data[sid] = entry
    else:
        data[sid] = {**(data[sid] if isinstance(data.get(sid), dict) else {}), key: entry}
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    os.replace(part, path)
    return data


def record_stop(args):
    """The command "stopped": its exit code (the module's docstring)."""
    transcript, why = session_of(args.session)
    if transcript is None:
        print(f"relaunch: {why}.", file=sys.stderr)
        return 2
    sid = args.session
    name = args.agent if args.agent.startswith("agent-") else f"agent-{args.agent}"
    path = subagents_folder(transcript) / f"{name}.jsonl"
    if not path.is_file():
        print(f"relaunch: refused: session {sid} has no agent {name} ({path} does not exist).", file=sys.stderr)
        return 1
    try:
        agent = read_agent(path, ROOT)
        said = owner_said(read_rows(pathlib.Path(transcript)), args.words)
    except Unreadable as e:
        print(f"relaunch: {e}.", file=sys.stderr)
        return 2
    if agent is None or agent["state"] == "finished":
        print(f"relaunch: refused: {name} has {'no rows yet' if agent is None else 'finished'}, so there is no stop "
              "to record.", file=sys.stderr)
        return 1
    if said is None:
        print(f"relaunch: refused: the words \"{args.words}\" are not the whole of any message the owner sent in "
              f"session {sid}, nor of any answer of theirs to a card. Quote the whole message or answer that stops "
              "the agent, as the owner wrote it: a part of one, or a card's question, does not count.",
              file=sys.stderr)
        return 1
    record = ROOT / STOPS
    try:
        data = save_record(record, sid, {"words": " ".join(args.words.split()), "recorded": now_stamp(),
                                         "briefs": [str(b) for b in agent["briefs"]]}, name)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"relaunch: the record {record} cannot be read or written ({type(e).__name__}: {e}).", file=sys.stderr)
        return 2
    print(f"relaunch: recorded in {record}: the owner stopped {name} ({describe(agent)}), in their words "
          f"\"{data[sid][name]['words']}\". The gate's check AR no longer counts it, unless its transcript is "
          "written again.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Records an agent of this session that the owner stopped.")
    sub = ap.add_subparsers(dest="command", required=True)
    stop = sub.add_parser("stopped", help="record that the owner stopped an agent and its brief is not run again")
    stop.add_argument("agent", help='the agent\'s id, "agent-<id>" or "<id>"')
    stop.add_argument("--words", required=True,
                      help="the whole of the owner's message, or of their answer to a card, that stops it")
    stop.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    return record_stop(ap.parse_args(argv))


def reason(found, rel):
    """The refusal's text for unmet(...)'s result; `rel` writes a brief's path."""
    parts = [f"an earlier agent of this session ran the brief {rel(b)} and returned no report, and this launch "
             f"message does not name {' or '.join(missing)}: {describe(a)}" for b, a, missing in found]
    return ("; ".join(parts) + ". If that agent is still running, this launch is a duplicate: wait for its report, "
            "or resume it, and do not launch the brief again. If a restart stopped it, launch the brief again with "
            "a message that names its transcript and its notes folder, each by its full path, so that the new agent "
            "reads them and continues. Where no hook runs, python3 tools/check_relaunch.py prints these paths and "
            "makes the same check.")


if __name__ == "__main__":
    sys.exit(main())
