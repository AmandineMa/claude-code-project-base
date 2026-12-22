#!/usr/bin/env python3
"""The context watch: at each owner message, one line on the context for Claude to quote,
and a warning to the owner when the context has grown large.

Claude cannot see how full its context is. Claude Code summarises (compacts) the context
silently when the window fills, and each summary loses detail. This hook measures by
itself, so no brief has to carry a reminder.

Two events, one script:
- UserPromptSubmit: gives Claude one line ready to quote ("additionalContext"), with
  the tokens of the last main-thread reply, the part of the window they fill, and how
  many times this session's context was compacted. tools/measure_context.py writes the
  line (context_now()); its docstring gives an example, and what it reads. At or above
  the threshold, the hook also shows the owner a warning ("systemMessage") and gives
  Claude the advice below, after the line. The offer of a fresh session waits for the
  session's agents: past the threshold, the hook reads them as the close-out gate's check AR
  reads them (tools/closeout.py, session_agents(), and tools/relaunch.py's reading of
  finished, paused and running). While an agent launched on a brief of this project has not
  finished and still counts (relaunch.py, settled()), Claude gets the figure and WAIT in
  place of the offer: say the figure, say that a switch waits for those agents, whose
  reports only this session receives, and keep this session's own work short until each
  report is filed. The owner's warning says that the switch waits for them. A reading of the
  agents that fails gives the usual advice, and the log keeps a skip. An agent transcript that
  cannot be read, or that has no rows yet, also fails the reading, since the hook cannot tell
  whether that agent is at work; where another agent already holds the offer, the hook waits
  for that one and logs nothing. Before the session's first reply, and while
  the transcript does not exist yet, it prints nothing. When the transcript holds replies
  of the main session and none gives its size, the hook tells Claude so, with the command
  that measures, and the log keeps a skip (tools/hook_log.py, skipped()).
- SessionStart with source "compact": the context was just summarised. This hook
  shows the owner a notice only ("systemMessage"). The line Claude reads after a
  summary comes from session_start.py, so it is not repeated here.

In an agent's session (its input holds the field agent_id; Claude Code's hooks page lists it
among the common input fields), e.g., after the agent's own context is summarised, it prints
nothing: the notice and the line are for the owner's session.

Threshold: WARN_TOKENS, overridable with the CONTEXT_WARN_TOKENS environment variable.
The transcript is read by tools/transcript.py, the module that tools/measure_context.py
and tools/relaunch.py also use; that module says what it reads and where each fact comes
from. The hook loads it through tools/measure_context.py. The stop hook's third check
(.claude/hooks/stop_guard.py) sends back, with this line to quote, a reply that gives the
tokens without the compactions, and one whose last line lacks this line's figures or the
verdict on a switch, or gives figures far from it. The hook never blocks. If it
breaks, the owner's message or the summary goes on without its line, and the error is shown
and written to the log (tools/hook_log.py, fault()). An input of another shape than Claude
Code's hooks page documents ("UserPromptSubmit input") is such a fault.
"""
import importlib.util
import io
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]

WARN_TOKENS = 250_000  # below the settings' autoCompactWindow; an idle local session, or a model whose window is smaller, can be summarised first


def threshold():
    try:
        return int(os.environ.get("CONTEXT_WARN_TOKENS", WARN_TOKENS))
    except ValueError:
        return WARN_TOKENS


def load_measure_module():
    """tools/measure_context.py, which reads the transcript through tools/transcript.py."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("measure_context", ROOT / "tools" / "measure_context.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def context_now(transcript_path, session_id=None):
    """measure_context.context_now() on the transcript: the tokens, the compactions, the main session's replies
    read and the line to quote; None when the transcript does not exist yet. The module is loaded first, so that
    its fault is said even then; any error of the measure is the hook's fault."""
    module = load_measure_module()
    if not pathlib.Path(transcript_path).expanduser().exists():
        return None
    return module.context_now(transcript_path, session_id, ROOT)


NOT_MEASURED = ("The context watch could not measure the context: the transcript holds replies of the main session "
                "({n} read), and none gives its size. Run python3 tools/measure_context.py and quote its last line; "
                "if it cannot measure either, tell the owner that the context is not measured, and why.")


def advice(tokens, limit):
    return (
        f"The context is at about {tokens // 1000}k tokens, over the {limit // 1000}k warning "
        "threshold, and a summary of it may come soon. Before multi-step work, the coordinator "
        "tells the owner so in its first line, quoting this figure (or a fresh one from "
        "`python3 tools/measure_context.py`), and offers to switch to a fresh session: it "
        "closes this one with the skill `close` (records brought up to date, committed and "
        "pushed), and the fresh session resumes from the records. While the owner is away, "
        "records/RULES.md, section 5, item 5, says who opens the fresh session, and on which "
        "model and effort level. A short question or a "
        "one-step change may still be done here."
    )


WAIT = ("The context is at about {k}k tokens, over the {limit}k warning threshold, and a summary of it may come "
        "soon. Agents of this session that have not finished: {agents}. Their reports come to this session only, so "
        "a fresh session waits until each report is filed (the skill close, section 5): the coordinator tells the "
        "owner the figure in its first line, says that the switch waits for these agents, and keeps its own work "
        "here short meanwhile. Once none is at work, this hook offers the switch.")
OWNER_WAIT = ("Context is at about {k}k tokens (warning from {limit}k). A fresh session waits until this session's "
              "agents still at work ({n}) have finished and their reports are filed.")


def waiting_agents(data, transcript):
    """The agents of the session whose reports a switch waits for, each as "<id> (<state>; brief <brief>)";
    [] when none, or without the gate. Raises on a reading that fails, and on agent transcripts it could not
    read, or that have no rows yet, when no agent it read waits."""
    path = ROOT / "tools" / "closeout.py"
    if not path.is_file():
        return []
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("closeout_for_context", path)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    try:
        agents, unread, _ = gate.session_agents(ROOT, data.get("session_id"), transcript)
    except gate.NotRead:
        return []
    found = [f"{a['id']} ({a['state']}; brief {gate.rel(ROOT, b)})" for a, b in agents
             if a["state"] != "finished" and not a.get("settled")]
    if unread and not found:
        raise gate.NotRead("; ".join(unread))
    return found


def waiting(data, transcript):
    """waiting_agents(); [] with a skip in the hooks' log when the reading fails."""
    try:
        return waiting_agents(data, transcript)
    except Exception as error:   # the usual advice then comes, and the log says why it did not wait
        sys.path.insert(0, str(ROOT / "tools"))
        import hook_log
        hook_log.skipped("context_watch", data, f"the session's agents could not be read ({type(error).__name__}: "
                         f"{error}), so the offer of a fresh session did not wait for them", ROOT)
        return []


def output(event, user_message=None, claude_context=None):
    result = {"systemMessage": user_message} if user_message else {}
    if claude_context:
        result["hookSpecificOutput"] = {"hookEventName": event, "additionalContext": claude_context}
    return result


def main():
    data = json.load(sys.stdin)   # not JSON: a fault, said by the handler below
    if not isinstance(data, dict):
        raise ValueError(f"input not as documented: a JSON object was expected, not {type(data).__name__}")
    event = data.get("hook_event_name")
    if data.get("agent_id"):  # an agent's own summary or prompt: not the owner's session
        return
    if event == "SessionStart" and data.get("source") == "compact":
        result = output(
            event,
            "This session's context was just summarised: older detail is now a summary. "
            "The coordinator goes on from the records; ask for a fresh session when you want one.",
        )
    elif event == "UserPromptSubmit":
        session = data.get("session_id") if isinstance(data.get("session_id"), str) else None
        path = data.get("transcript_path")
        if not isinstance(path, str) or not path:
            raise ValueError("input not as documented: transcript_path is not a path")
        now = context_now(path, session)
        if now is None or (now["line"] is None and not now["replies"]):
            return   # before the session's first reply
        tokens, limit = now["tokens"], threshold()
        if now["line"] is None:
            sys.path.insert(0, str(ROOT / "tools"))
            import hook_log
            hook_log.skipped("context_watch", data, f"the transcript holds replies of the main session "
                             f"({now['replies']} read) and none gives its size, so no line on the context was given",
                             ROOT)
            result = output(event, None, NOT_MEASURED.format(n=now["replies"]))
        elif tokens < limit:
            result = output(event, None, now["line"])
        elif agents := waiting(data, path):
            result = output(
                event,
                OWNER_WAIT.format(k=tokens // 1000, limit=limit // 1000, n=len(agents)),
                now["line"] + "\n\n" + WAIT.format(k=tokens // 1000, limit=limit // 1000, agents="; ".join(agents)),
            )
        else:
            result = output(
                event,
                f"Context is at about {tokens // 1000}k tokens (warning from {limit // 1000}k). "
                "Consider a fresh session for the next multi-step task.",
                now["line"] + "\n\n" + advice(tokens, limit),
            )
    else:
        return
    print(json.dumps(result))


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
            code = hook_log.fault("context_watch", RAW, error, default=1)
        except Exception as again:  # the log's module failed too: both errors are said, never swallowed
            print(f"context_watch: the hook itself failed ({type(error).__name__}: {error}), and so did the hooks' "
                  f"log ({type(again).__name__}: {again}).", file=sys.stderr)
            code = 1
    sys.exit(code)
