#!/usr/bin/env python3
"""UserPromptSubmit hook: notes on each message typed to the coordinator.

It reads the message with tools/owner_notes.py, the module that also reads a card's answers
for the hook after a card. When the message holds words of leaving or of being lost, or asks
what a word means, the hook adds that module's note; its docstring lists the words, and what
each note gives (the plan's printout, a glossary entry). The event fires on more than the
owner's typing, so each note says the words may be an agent's.

It also prints, once, the notes the hook on an agent's return queued (tools/job_record.py):
that hook's event cannot talk to the coordinator, and this event also fires when a
background agent reports back. A repeated note stays quiet (tools/hook_log.py, note()).

What it reads (Claude Code's hooks page, "UserPromptSubmit input"): session_id and prompt.
Plain text on stdout with exit 0 is added to Claude's context. It never blocks. When it
fails, the message still goes on to Claude, Claude Code shows a notice of the failure, and a
fault line is logged (tools/hook_log.py, fault()). Its input must be a JSON object
whose prompt is text; any other input is such a failure.
"""
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))


def main():
    data = json.load(sys.stdin)   # not JSON: a fault, said by the handler below
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}")
    import hook_log
    import job_record
    import owner_notes  # the words of leaving, of being lost and of a word asked about, and their notes
    session = data.get("session_id") if isinstance(data.get("session_id"), str) else "unknown"
    prompt = data.get("prompt")
    if not isinstance(prompt, str):
        raise ValueError(f"input not as documented: prompt is {type(prompt).__name__}, not text")
    said = owner_notes.notes(prompt, session, ROOT, owner_notes.MESSAGE) + job_record.take_notes(session, ROOT)
    text = hook_log.note(session, "\n\n".join(said), ROOT) if said else ""
    if text:
        print(text)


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
            code = hook_log.fault("owner_message", RAW, error, default=1)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"owner_message: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 1
    sys.exit(code)
