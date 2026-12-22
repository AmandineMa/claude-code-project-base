#!/usr/bin/env python3
"""transcript.py: reads a Claude Code session's transcript. Shared, never copied.

Four scripts load this module by its path: tools/relaunch.py (the session's earlier
agents), tools/measure_context.py (the context in use and the summaries so far),
.claude/hooks/guard_git.py (the coordinator's own text, at a commit that changes the rules
file) and .claude/hooks/guard_skill.py (a lost record of the skills opened, rebuilt). Three
hooks import it by name from tools/: .claude/hooks/guard_read.py (the folder of an agent's
transcript, for a reader review's launch message), .claude/hooks/agent_return.py (an
agent's own transcript) and .claude/hooks/guard_session_effort.py (this session's model, its
effort level where the hook input gives none, and the rows the owner's words are checked
against). Others use it through them:
  - .claude/hooks/context_watch.py and .claude/hooks/stop_guard.py through
    tools/measure_context.py, for the line to quote;
  - tools/check_relaunch.py, tools/file_report.py, tools/closeout.py (its check AR),
    tools/next_session.py (the check of the owner's words) and the relaunch hook through
    tools/relaunch.py;
  - .claude/hooks/session_start.py and .claude/hooks/context_watch.py through
    tools/closeout.py, session_agents() (the session's agents).

What it reads, and where each fact comes from:
  - the transcript: one JSON object a line. The hook input's "transcript_path" names it
    (Claude Code's hooks page, the common input fields). A line that is not JSON is
    skipped: the file is written as the session runs, and its last line may be half
    written;
  - the session's transcript when none is given: the one file
    ~/.claude/projects/*/<CLAUDE_CODE_SESSION_ID>.jsonl, and a session named by its id the
    same way (session_transcript()). CLAUDE_CODE_SESSION_ID is set in
    Bash and hook subprocesses and matches the hook input's "session_id" (Claude Code's
    environment variables page). The folder layout is Claude Code's, not documented as
    an interface;
  - a summary of the context ("compaction"): a row {"type": "system", "subtype":
    "compact_boundary", "compactMetadata": {"trigger": ..., "preTokens": ...}} (Claude
    Code's subagents page, "Auto-compaction", shows this row in an agent's transcript;
    the main transcript is read the same way);
  - the context in use: the "usage" of the last reply of the main thread, a row of type
    "assistant" that is not "isSidechain"; its "input_tokens",
    "cache_read_input_tokens" and "cache_creation_input_tokens" add up to the prompt the
    model last read. A reply whose three counts add up to 0 (an error notice written by
    Claude Code itself) is skipped. This form is Claude Code's, not documented.
Each row is read as JSON, never searched as text: a tool's output that quotes a
"compact_boundary" row is not a summary. compactions() reads the whole file fast: it reads
as JSON only the lines that hold the word COMPACTION, and keeps those that are summary rows.
"""
import glob
import json
import os
import pathlib

USAGE_KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
COMPACTION = "compact_boundary"   # the "subtype" of a summary row


def read_lines(path, tail_bytes=None):
    """The transcript's lines, or only those of its last `tail_bytes` bytes. Raises OSError."""
    with open(os.path.expanduser(str(path)), "rb") as f:
        if tail_bytes:
            f.seek(0, os.SEEK_END)
            start = max(0, f.tell() - tail_bytes)
            f.seek(start)
            data = f.read()
            if start:
                data = data.split(b"\n", 1)[1] if b"\n" in data else b""
        else:
            data = f.read()
    return data.decode("utf-8", errors="replace").splitlines()


def rows_of(lines):
    """The rows of the given lines, each a dict; a line that is not a JSON object is skipped."""
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def read_rows(path, tail_bytes=None):
    """The rows of a transcript (see read_lines and rows_of). Raises OSError."""
    return rows_of(read_lines(path, tail_bytes))


def session_transcript(sid):
    """The transcript of the session whose id is `sid`: the one file ~/.claude/projects/*/<sid>.jsonl.
    Returns (path, None), or (None, why)."""
    found = sorted(glob.glob(os.path.join(os.path.expanduser("~/.claude/projects"), "*", glob.escape(sid) + ".jsonl")))
    if len(found) != 1:
        return None, f"{len(found)} files ~/.claude/projects/*/{sid}.jsonl are found, not one"
    return found[0], None


def default_transcript():
    """The session's transcript when none is given: the one file
    ~/.claude/projects/*/<CLAUDE_CODE_SESSION_ID>.jsonl. Returns (path, None), or (None, why)."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not sid:
        return None, "no --transcript given, and CLAUDE_CODE_SESSION_ID is not set"
    path, why = session_transcript(sid)
    return (path, None) if path else (None, f"no --transcript given, and {why}")


def subagents_folder(transcript):
    """The folder of the session's agent transcripts, beside the session's own transcript."""
    t = pathlib.Path(os.path.expanduser(str(transcript)))
    return (t.parent / t.name[:-len(".jsonl")] if t.name.endswith(".jsonl") else t) / "subagents"


def is_compaction(row):
    return row.get("type") == "system" and row.get("subtype") == COMPACTION


def compactions(path, session_id=None):
    """The summaries of the whole transcript, as measure() lists them (this session's alone when session_id is
    given). Only the lines that hold COMPACTION are read as JSON. Raises OSError."""
    word, lines = COMPACTION.encode("ascii"), []
    with open(os.path.expanduser(str(path)), "rb") as f:
        for line in f:
            if word in line:
                lines.append(line.decode("utf-8", errors="replace"))
    return measure(rows_of(lines), session_id)["summaries"]


def reply_tokens(row):
    """The prompt size of a main-thread reply, or None for any other row."""
    if row.get("type") != "assistant" or row.get("isSidechain"):
        return None
    usage = (row.get("message") or {}).get("usage") if isinstance(row.get("message"), dict) else None
    if not isinstance(usage, dict):
        return None
    total = 0
    for k in USAGE_KEYS:
        v = usage.get(k)
        total += v if isinstance(v, int) and not isinstance(v, bool) else 0
    return total or None


def last_context_tokens(rows):
    """The prompt size of the last main-thread reply, or None if there is none."""
    for row in reversed(rows):
        tokens = reply_tokens(row)
        if tokens is not None:
            return tokens
    return None


def measure(rows, session_id=None):
    """What the rows say about the context, as a dict:
    tokens       the prompt size of the last main-thread reply, or None;
    at           that reply's "timestamp", or None;
    stale        True when a summary came after that reply: the figure is from before it;
    summaries    the summaries of this session: a list of {"at", "trigger", "pre_tokens"};
    other        the summaries in this file that carry another "sessionId" (a session this one
                 was resumed or forked from); only counted when session_id is given."""
    tokens, at, last_reply, summaries, other = None, None, -1, [], []
    for i, row in enumerate(rows):
        t = reply_tokens(row)
        if t is not None:
            tokens, at, last_reply = t, row.get("timestamp"), i
        elif is_compaction(row):
            meta = row.get("compactMetadata") if isinstance(row.get("compactMetadata"), dict) else {}
            item = {"at": row.get("timestamp"), "trigger": meta.get("trigger"), "pre_tokens": meta.get("preTokens"),
                    "row": i}
            sid = row.get("sessionId")
            (other if session_id and sid and sid != session_id else summaries).append(item)
    stale = any(s["row"] > last_reply for s in summaries) if tokens is not None else False
    return {"tokens": tokens, "at": at, "stale": stale, "summaries": summaries, "other": other}
