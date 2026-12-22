#!/usr/bin/env python3
"""next_session.py: the record of the model and the effort level that the owner named for the next fresh session.

records/RULES.md, section 5, item 5, gives the rule on a fresh session's model and effort level. The guard on a
fresh session, .claude/hooks/guard_session_effort.py, lets another model or level than this session's through
only where this record names it. So before the coordinator opens a fresh session on the owner's choice, it
records that choice with this command, quoting the owner's words.

The record: .claude/state/next_session.json, {session id: {"model", "effort", "words", "recorded"}}, which git
ignores. "model" and "effort" are the owner's choice, each null where the owner named none. A new record of the
same session replaces the earlier one. The command writes it only when two things hold (problem()):
  - the words pass the check of the owner's words in tools/relaunch.py, owner_said(), whose docstring gives
    that check and its limits;
  - the words name each model and effort the command is given, as a whole word, case set aside. The words
    "Open the next session on sonnet." name the model "sonnet", and no effort level. A model given as an exact
    ID, e.g., "claude-sonnet-4-5", is named only by that ID.
The guard checks the same again at each call, against the session's transcript, so a record written by hand
counts only where it would pass the command's check.

Usage: python3 tools/next_session.py [--model MODEL] [--effort LEVEL] --words "THE OWNER'S WORDS" [--session ID]
  --model MODEL   the model the owner named: a family name, e.g., sonnet, or an exact model ID
  --effort LEVEL  the effort level the owner named, one of LEVELS
  --words         the owner's message or card answer that names the choice, quoted whole, as they wrote it
  --session ID    the session's id; CLAUDE_CODE_SESSION_ID by default
The command takes --model, --effort or both.
Exit 0: the choice is recorded. Exit 1: refused, since the words fail one of the two checks above. Exit 2: a
fault of its own: the session's id or transcript is missing, a file cannot be read or written, or the command
line is wrong.

Limits. The check reads that the owner's words name the model or the level, not that they choose it for the next
session: a whole message that names it in another sense, e.g., "Not sonnet.", or for something else, e.g., "Use
haiku for the drafting agents.", passes as well, and the guard then lets that model or level through. The words
must name the level as the session tool writes it: "extra high" does not name "xhigh". A record
lets its choice through for every call of its session that opens a fresh session, until a new record replaces it.
The check of the owner's words reads the transcript in a form Claude Code does not document (tools/relaunch.py,
its limits).
"""
import argparse
import importlib.util
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD = pathlib.Path(".claude") / "state" / "next_session.json"
LEVELS = ("low", "medium", "high", "xhigh", "max")   # the session tool's effort levels, lowest first
_LOADED = {}


def relaunch():
    """tools/relaunch.py beside this file, loaded by its path once: the one check of the owner's words."""
    if "relaunch" not in _LOADED:
        spec = importlib.util.spec_from_file_location("relaunch_for_next_session",
                                                      pathlib.Path(__file__).resolve().parent / "relaunch.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _LOADED["relaunch"] = module
    return _LOADED["relaunch"]


def model_name(value):
    """True for a model's name as the session tool takes one: a text with no space in it."""
    return isinstance(value, str) and bool(value) and not any(c.isspace() for c in value)


def names(words, value):
    """True when `value` stands in the words as a whole word, case set aside: "high" is not in "xhigh"."""
    return re.search(rf"(?<![\w-]){re.escape(value)}(?![\w-])", words, re.I) is not None


def problem(entry, rows):
    """Why a record's entry does not hold against the rows of its session's transcript; None when it holds (the
    module's docstring)."""
    if not isinstance(entry, dict):
        return "its entry is not a JSON object"
    words, model, effort = entry.get("words"), entry.get("model"), entry.get("effort")
    if not isinstance(words, str) or not words.strip():
        return "it quotes no words of the owner"
    if model is None and effort is None:
        return "it names neither a model nor an effort level"
    if effort is not None and effort not in LEVELS:
        return f"the effort {json.dumps(effort)} is none of {', '.join(LEVELS)}"
    if model is not None and not model_name(model):
        return f"the model {json.dumps(model)} is no model's name"
    if relaunch().owner_said(rows, words) is None:
        return (f"the words \"{words}\" are not the whole of any message the owner sent in this session, nor of any "
                "answer of theirs to a card")
    missing = [f'the {kind} "{value}"' for kind, value in (("model", model), ("effort level", effort))
               if value is not None and not names(words, value)]
    return f"the owner's words do not name {' or '.join(missing)}" if missing else None


def read(root, sid):
    """(the entry of session `sid` in the record under `root`, None); (None, None) when it has none; (None, why)
    when the record cannot be read."""
    path = pathlib.Path(root) / RECORD
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, None
    except (OSError, UnicodeDecodeError, ValueError) as error:
        return None, f"the record {path} cannot be read ({type(error).__name__}: {error})"
    if not isinstance(data, dict):
        return None, f"the record {path} holds no JSON object"
    entry = data.get(sid) if isinstance(sid, str) else None
    return entry, None


def record(args):
    """The command: its exit code (the module's docstring)."""
    rl = relaunch()
    transcript, why = rl.session_of(args.session)
    if transcript is None:
        print(f"next_session: {why}.", file=sys.stderr)
        return 2
    try:
        rows = rl.transcript_module.read_rows(transcript)
    except OSError as error:
        print(f"next_session: the transcript {transcript} cannot be read ({type(error).__name__}: {error}).",
              file=sys.stderr)
        return 2
    words = " ".join(args.words.split())
    entry = {"model": args.model, "effort": args.effort, "words": words, "recorded": rl.now_stamp()}
    why = problem(entry, rows)
    if why:
        print(f"next_session: refused: {why}. Quote the whole of the owner's message, or of their answer to a card, "
              "as they wrote it, and give only the model and the effort level that it names.", file=sys.stderr)
        return 1
    path = ROOT / RECORD
    try:
        rl.save_record(path, args.session, entry)
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"next_session: the record {path} cannot be read or written ({type(error).__name__}: {error}).",
              file=sys.stderr)
        return 2
    chosen = " and ".join(f'the {kind} "{value}"' for kind, value in (("model", args.model),
                                                                       ("effort level", args.effort)) if value)
    print(f"next_session: recorded in {path}: the owner named {chosen} for the next session, in their words "
          f"\"{words}\". The guard on a fresh session now lets exactly that through in session {args.session}.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Records the model and the effort level that the owner named for the "
                                             "next fresh session.")
    ap.add_argument("--model", help="the model the owner named: a family name or an exact model ID")
    ap.add_argument("--effort", choices=LEVELS, help="the effort level the owner named")
    ap.add_argument("--words", required=True,
                    help="the owner's message or card answer that names the choice, quoted whole")
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    args = ap.parse_args(argv)
    if args.model is None and args.effort is None:
        ap.error("give --model, --effort or both")
    if args.model is not None and not model_name(args.model):
        ap.error(f"--model {json.dumps(args.model)} is no model's name")
    return record(args)


if __name__ == "__main__":
    sys.exit(main())
