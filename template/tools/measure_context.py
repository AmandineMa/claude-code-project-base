#!/usr/bin/env python3
"""measure_context.py: how much of the context this session uses, and how many times it was summarised.

Measure before any claim about the context. Run it before saying that the context is
long, full or was summarised, or before proposing a switch to a fresh session, and quote
its last line. It works from any folder: it finds the session's transcript by the
session's id, not by the folder the session started in.

Usage:
  python3 tools/measure_context.py [--transcript FILE] [--window TOKENS]

  --transcript FILE  the session's transcript; by default the one file
                     ~/.claude/projects/*/<CLAUDE_CODE_SESSION_ID>.jsonl
  --window TOKENS    the auto-compact window, in tokens ("400000", "400k" or "1m"). By
                     default: the CLAUDE_CODE_AUTO_COMPACT_WINDOW environment variable, else
                     "autoCompactWindow" in this project's .claude/settings.local.json, else
                     in its .claude/settings.json; else the window is not known.

What it prints:
  - the transcript read, and the session;
  - the tokens in use: the prompt size of the main session's last reply. When a summary
    came after that reply, the figure is from before the summary, and it says so;
  - the window and where it came from, and the share of it in use;
  - each summary of this session (when, manual or automatic, tokens before it); summaries
    in the same file from another session (one this session was resumed from) are
    counted apart;
  - a last line to quote, which starts "measure_context.py:".
The transcript is read by tools/transcript.py; that module says what it reads and where
each fact comes from.

A line to quote. context_now() gives, in one line, the tokens in use, their share of the
window and the times the context was compacted, e.g., "Context: 164,236 tokens, 41% of the
window; compacted once so far." (context_line()). It reads the last reply in the last
TAIL_BYTES bytes of the transcript, the compactions in the whole file (transcript.py,
compactions()) and the window as this script finds it. .claude/hooks/context_watch.py
gives Claude that line at each owner message; .claude/hooks/stop_guard.py gives it back
with a reply that states the tokens without the compactions, and with one whose last line
leaves out a figure or the verdict on a switch, or whose figures lie far from the measure.

Limits. The window is the one this script can see. A window set with /autocompact, the
--autocompact flag, in user or managed settings, or per model, is not seen: give it with
--window; a share over 100% says that the window found is not the session's. The figure
is the size of the last reply's prompt, not of the next one.

Exit 0: measured (the tokens may still be "not known": before the first reply, or when no
reply read gives its size). Exit 2: no transcript found, or it cannot be read.
"""
import argparse
import datetime
import importlib.util
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE = pathlib.Path(__file__).resolve().parent / "transcript.py"
SIZE = re.compile(r"\s*(\d+(?:\.\d+)?)\s*([kKmM]?)\s*")
TAIL_BYTES = 4_000_000  # the last reply's usage is near the end; the line to quote never reads the whole file for it


def load():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("transcript", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tokens_of(text):
    """A token count from "400000", "400k" or "1m"; None when it is not one."""
    m = SIZE.fullmatch(str(text))
    if not m:
        return None
    n = float(m.group(1)) * {"": 1, "k": 1_000, "m": 1_000_000}[m.group(2).lower()]
    return int(n) if n >= 1 else None


def window(given, root=ROOT):
    """(tokens, where it came from), or (None, why not)."""
    if given is not None:
        n = tokens_of(given)
        return (n, "--window") if n else (None, f"--window {given!r} is not a token count")
    env = os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW")
    if env:
        n = tokens_of(env)
        if n:
            return n, "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
    for rel in (".claude/settings.local.json", ".claude/settings.json"):
        try:
            value = json.loads((pathlib.Path(root) / rel).read_text(encoding="utf-8")).get("autoCompactWindow")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value, f"autoCompactWindow in {rel}"
    return None, "no window found (give one with --window)"


def when(stamp):
    if not isinstance(stamp, str) or not stamp:
        return "at an unknown time"
    try:
        t = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return stamp
    return t.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def compacted_words(n):
    """How many times the context was compacted, in words: "never compacted", "compacted once", ... "compacted 3 times"."""
    return {0: "never compacted", 1: "compacted once", 2: "compacted twice"}.get(n, f"compacted {n} times")


def context_line(tokens, n, win=None, stale=False):
    """The line to quote, e.g., "Context: 164,236 tokens, 41% of the window; compacted once so far." """
    used = f"{tokens:,} tokens" + (" before the last compaction" if stale else "")
    share = f", {100 * tokens / win:.0f}% of the window" if win else ""
    return f"Context: {used}{share}; {compacted_words(n)} so far."


def main_replies(rows):
    """How many replies of the main session the rows hold, with or without their size ("usage")."""
    return sum(1 for row in rows if row.get("type") == "assistant" and not row.get("isSidechain"))


def context_now(transcript, session_id=None, root=ROOT):
    """{"tokens", "compactions", "window", "stale", "line", "replies"} read from the transcript; "line" is None,
    and so are the tokens, before the main session's first reply, and when no reply read gives its size;
    "replies" counts the main session's replies read, in the last TAIL_BYTES bytes. Raises OSError when the
    transcript cannot be read."""
    tr = load()
    rows = tr.read_rows(transcript, TAIL_BYTES)
    m = tr.measure(rows, session_id)
    n = len(tr.compactions(transcript, session_id))
    win, _ = window(None, root)
    line = context_line(m["tokens"], n, win, m["stale"]) if m["tokens"] is not None else None
    return {"tokens": m["tokens"], "compactions": n, "window": win, "stale": m["stale"], "line": line,
            "replies": main_replies(rows)}


def report(path, session, m, win, source, replies=0):
    lines = [f"Transcript: {path}" + (f" (session {session})" if session else "")]
    tokens = m["tokens"]
    if tokens is None and replies:
        lines.append(f"In use: not known. The transcript holds replies of the main session ({replies} read), and "
                     "none gives its size (its \"usage\").")
    elif tokens is None:
        lines.append("In use: not known (no reply of the main session in the transcript yet).")
    else:
        stale = " A summary came after it, so the context is now smaller; the next reply gives the new figure." \
            if m["stale"] else ""
        lines.append(f"In use: {tokens:,} tokens at the main session's last reply ({when(m['at'])}).{stale}")
    lines.append(f"Window: {win:,} tokens ({source})." if win else f"Window: not known; {source}.")
    share = f"{100 * tokens / win:.0f}%" if tokens is not None and win else None
    if share:
        over = (" That is over the whole window, so this session's window is not the one found (e.g., the session "
                "started outside this project, or the window is set elsewhere): give it with --window.") \
            if tokens > win else ""
        lines.append(f"Share in use: {share} of the window.{over}")
    n = len(m["summaries"])
    lines.append(f"Summaries so far in this session: {n}.")
    for i, s in enumerate(m["summaries"], 1):
        pre = f"{s['pre_tokens']:,} tokens before it" if isinstance(s["pre_tokens"], int) else "tokens before it not recorded"
        lines.append(f"  {i}. {when(s['at'])}, {s['trigger'] or 'trigger not recorded'}, {pre}")
    if m["other"]:
        lines.append(f"Summaries in this file from another session (not counted above): {len(m['other'])}.")
    used = "not known" if tokens is None else f"{tokens:,} tokens in use" + (" before the last summary" if m["stale"] else "")
    of = f" ({share} of a {win:,}-token window)" if share else (f" (window {win:,} tokens)" if win else " (window not known)")
    lines.append(f"measure_context.py: {used}{of}; {n} summar{'y' if n == 1 else 'ies'} so far in this session.")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="How much of the context this session uses, and its summaries so far.")
    ap.add_argument("--transcript")
    ap.add_argument("--window")
    a = ap.parse_args()
    tr = load()
    path = a.transcript
    if path is None:
        path, why = tr.default_transcript()
        if why:
            print(f"measure_context.py: {why}; give the transcript with --transcript", file=sys.stderr)
            return 2
    path = os.path.expanduser(path)
    try:
        rows = tr.read_rows(path)
    except OSError as e:
        print(f"measure_context.py: the transcript {path} cannot be read ({e.strerror or e})", file=sys.stderr)
        return 2
    name = pathlib.Path(path).name
    session = name[:-len(".jsonl")] if name.endswith(".jsonl") else None  # Claude Code names it <session id>.jsonl
    win, source = window(a.window)
    print(report(path, session, tr.measure(rows, session), win, source, main_replies(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
