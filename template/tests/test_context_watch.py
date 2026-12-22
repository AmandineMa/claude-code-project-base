"""Tests of .claude/hooks/context_watch.py: the line on the context at each owner message, and
the warning that the context has grown large.

It gives Claude the line to quote at each owner message, below the threshold too, with the
tokens and the compactions so far; it warns past the threshold, ignores subagent replies,
and after a summary shows the owner a notice without repeating session_start.py's line to
Claude. When it cannot measure, it says so: a fault of its own, or of its input, is logged
with its error, and a transcript with replies but no size is a skip, told to Claude.

The hook's input has the fields of Claude Code's hooks page, "UserPromptSubmit input" and
"SessionStart input". The transcript rows are made up, in the shape tools/transcript.py reads
(its docstring says where each field comes from).
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import hook_input

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "context_watch.py"
LOG = pathlib.Path(".claude/state/hook_log.jsonl")
BRIEF = pathlib.Path("work/task/briefs/BRIEF_x.md")   # the brief of the agents of agents_project()


def reply(tokens, sidechain=False):
    return {"type": "assistant", "isSidechain": sidechain, "message": {"usage": {
        "input_tokens": 10, "cache_read_input_tokens": tokens - 10, "cache_creation_input_tokens": 0}}}


def run(payload, env=None):
    environ = {k: v for k, v in os.environ.items() if k not in ("CONTEXT_WARN_TOKENS", "CLAUDE_CODE_AUTO_COMPACT_WINDOW")}
    proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                          capture_output=True, env={**environ, **(env or {})})
    assert proc.returncode == 0
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def summary(session=None):
    row = {"type": "system", "subtype": "compact_boundary", "compactMetadata": {"trigger": "auto", "preTokens": 1}}
    return {**row, "sessionId": session} if session else row


def prompt(tmp_path, entries, env=None, session=None):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
    payload = {"hook_event_name": "UserPromptSubmit", "transcript_path": str(transcript)}
    return run({**payload, "session_id": session} if session else payload, env)


def line(out):
    return out["hookSpecificOutput"]["additionalContext"].split("\n")[0]


def test_warns_past_threshold(tmp_path):
    out = prompt(tmp_path, [reply(300_000)])
    assert "300k" in out["systemMessage"]
    assert out["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    assert line(out) == "Context: 300,000 tokens, 75% of the window; never compacted so far."
    assert "fresh session" in out["hookSpecificOutput"]["additionalContext"]
    assert ("While the owner is away, records/RULES.md, section 5, item 5, says who opens the fresh session, "
            "and on which model and effort level") in out["hookSpecificOutput"]["additionalContext"]


def test_warns_at_threshold(tmp_path):
    assert prompt(tmp_path, [reply(250_000)]) is not None


def test_below_threshold_the_line_alone(tmp_path):
    """Below the threshold: the line to quote for Claude, and nothing for the owner."""
    out = prompt(tmp_path, [reply(249_000)])
    assert "systemMessage" not in out
    assert out["hookSpecificOutput"] == {"hookEventName": "UserPromptSubmit",
                                         "additionalContext": "Context: 249,000 tokens, 62% of the window; "
                                                              "never compacted so far."}


def test_uses_the_last_main_thread_reply(tmp_path):
    out = prompt(tmp_path, [reply(900_000), reply(30_000), reply(700_000, sidechain=True)])
    assert "systemMessage" not in out and line(out).startswith("Context: 30,000 tokens, 8% of the window;")


def test_the_line_counts_this_sessions_compactions(tmp_path):
    out = prompt(tmp_path, [reply(300_000), summary("s1"), reply(100_000), summary("s1"), summary("old"),
                            reply(164_236)], session="s1")
    assert line(out) == "Context: 164,236 tokens, 41% of the window; compacted twice so far."
    assert "systemMessage" not in out


def test_a_compaction_after_the_last_reply_is_said(tmp_path):
    out = prompt(tmp_path, [reply(390_000), summary()])
    assert line(out) == "Context: 390,000 tokens before the last compaction, 98% of the window; compacted once so far."


def test_no_reply_yet_is_silent(tmp_path):
    assert prompt(tmp_path, [{"type": "user", "message": {"content": "hello"}}]) is None


def test_threshold_override(tmp_path):
    assert prompt(tmp_path, [reply(150_000)], {"CONTEXT_WARN_TOKENS": "100000"}) is not None


def test_bad_override_falls_back(tmp_path):
    assert "systemMessage" not in prompt(tmp_path, [reply(150_000)], {"CONTEXT_WARN_TOKENS": "lots"})


def test_a_transcript_not_written_yet_is_silent():
    """Before the first reply, the file may not exist yet: the hooks page says the transcript is written
    asynchronously ("Common input fields", transcript_path)."""
    assert run({"hook_event_name": "UserPromptSubmit", "transcript_path": "nope.jsonl"}) is None


def copy_hook(tmp_path, tools=("hook_log.py", "measure_context.py", "transcript.py")):
    """The hook in a throwaway project, with the given tools; returns its path."""
    hook = tmp_path / ".claude" / "hooks" / "context_watch.py"
    hook.parent.mkdir(parents=True)
    shutil.copy(HOOK, hook)
    (tmp_path / "tools").mkdir()
    for name in tools:
        shutil.copy(ROOT / "tools" / name, tmp_path / "tools" / name)
    return hook


def run_raw(hook, text):
    """(exit code, output or None, error output, the hooks' log rows) of one run on the given text."""
    r = subprocess.run([sys.executable, str(hook)], input=text, text=True, capture_output=True)
    log = hook.parents[2] / LOG
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    return r.returncode, json.loads(r.stdout) if r.stdout.strip() else None, r.stderr, rows


def test_replies_with_no_size_are_said_and_logged_as_a_skip(tmp_path):
    """Replies of the main session whose rows give no usage: the hook cannot measure, and says so."""
    hook = copy_hook(tmp_path)
    transcript = tmp_path / "t.jsonl"
    rows = [{"type": "user", "message": {"content": "hello"}},
            {"type": "assistant", "isSidechain": False, "message": {"content": [{"type": "text", "text": "Hi."}]}}]
    transcript.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=transcript)))
    assert code == 0 and "context_watch: skipped its check" in err
    assert out == {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": (
        "The context watch could not measure the context: the transcript holds replies of the main session (1 read), "
        "and none gives its size. Run python3 tools/measure_context.py and quote its last line; if it cannot measure "
        "either, tell the owner that the context is not measured, and why.")}}
    assert [(r["session"], r["hook"], r["result"]) for r in logged] == [(hook_input.SESSION, "context_watch", "skipped")]
    assert logged[0]["check"].startswith("the transcript holds replies of the main session (1 read)")


def write_agent(tmp_path, name, state):
    """The transcript of the agent `name` in the session of agents_project(), with its metadata file: the rows of
    an agent in `state` (tests/test_closeout.py, agent_rows()) launched on the project's brief; none when `state`
    is None."""
    from test_closeout import agent_rows
    rows = agent_rows(state, str(tmp_path / BRIEF)) if state else []
    folder = tmp_path / "t" / "subagents"
    (folder / f"agent-{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (folder / f"agent-{name}.meta.json").write_text('{"agentType": "opus-high"}', encoding="utf-8")


def agents_project(tmp_path, states):
    """The hook with the gate in a throwaway project that holds a brief, and a session past the threshold whose
    agents ({id: state}, as tests/test_closeout.py writes them) launched on that brief."""
    hook = copy_hook(tmp_path, tools=("hook_log.py", "measure_context.py", "transcript.py", "closeout.py",
                                      "relaunch.py", "check_agent_types.py", "project_paths.py"))
    brief = tmp_path / BRIEF
    brief.parent.mkdir(parents=True)
    brief.write_text("# Brief\n", encoding="utf-8")
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(json.dumps(reply(300_000)) + "\n", encoding="utf-8")
    (tmp_path / "t" / "subagents").mkdir(parents=True)
    for name, state in states.items():
        write_agent(tmp_path, name, state)
    return hook, transcript


def test_past_the_threshold_the_offer_of_a_fresh_session_waits_for_the_session_s_agents(tmp_path):
    """Item 7: an agent's report comes to this session only, so while one has not finished the hook gives the
    figure and the wait, not the offer; once none is at work, the offer comes."""
    hook, transcript = agents_project(tmp_path, {"a1": "running", "a2": "finished"})
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=transcript)))
    assert code == 0 and out["systemMessage"] == (
        "Context is at about 300k tokens (warning from 250k). A fresh session waits until this session's agents "
        "still at work (1) have finished and their reports are filed.")
    context = out["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("Context: 300,000 tokens") and context.split("\n\n")[1].startswith(
        "The context is at about 300k tokens, over the 250k warning threshold, and a summary of it may come soon.")
    assert ("Agents of this session that have not finished: agent-a1 (running; brief work/task/briefs/BRIEF_x.md). "
            "Their reports come to this session only") in context
    assert "offers to switch" not in context and "agent-a2" not in context and logged == []
    write_agent(tmp_path, "a1", "finished")
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=transcript)))
    assert "Consider a fresh session" in out["systemMessage"]
    assert "offers to switch to a fresh session" in out["hookSpecificOutput"]["additionalContext"]


def test_an_agents_reading_that_fails_gives_the_usual_offer_and_a_logged_skip(tmp_path):
    hook, transcript = agents_project(tmp_path, {"a1": "running"})
    (tmp_path / "tools" / "relaunch.py").write_text("raise ImportError('broken on purpose')\n", encoding="utf-8")
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=transcript)))
    assert code == 0 and "Consider a fresh session" in out["systemMessage"]
    assert [(r["hook"], r["result"]) for r in logged] == [("context_watch", "skipped")]
    assert logged[0]["check"].startswith("the session's agents could not be read (ImportError: broken on purpose)")


def test_an_agent_transcript_with_no_rows_yet_is_a_reading_that_fails_unless_another_agent_holds_the_offer(tmp_path):
    """A verifier's case: one agent has finished, the transcript of another has no
    rows yet. The usual offer comes, and the log keeps the skip. Beside an agent still at work, the hook waits."""
    hook, transcript = agents_project(tmp_path, {"a1": "finished"})
    write_agent(tmp_path, "a9", None)
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=transcript)))
    assert code == 0 and "Consider a fresh session" in out["systemMessage"]
    assert [(r["hook"], r["result"]) for r in logged] == [("context_watch", "skipped")]
    assert logged[0]["check"].startswith("the session's agents could not be read (NotRead: the agent transcript ")
    assert (f"context_watch: skipped its check: the session's agents could not be read (NotRead: the agent transcript "
            f"{tmp_path / 't' / 'subagents' / 'agent-a9.jsonl'} has no rows yet), so the offer of a fresh session did "
            "not wait for them.") in err
    write_agent(tmp_path, "a1", "running")
    (tmp_path / LOG).unlink()
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=transcript)))
    assert "agent-a1 (running;" in out["hookSpecificOutput"]["additionalContext"] and logged == []


def test_after_summary_tells_the_owner_only():
    out = run({"hook_event_name": "SessionStart", "source": "compact"})
    assert "summarised" in out["systemMessage"]
    assert "hookSpecificOutput" not in out
    assert run({"hook_event_name": "SessionStart", "source": "startup"}) is None


def test_inside_an_agent_it_prints_nothing(tmp_path):
    """An agent's own summary, or a prompt read inside an agent: not the owner's session."""
    assert run({"hook_event_name": "SessionStart", "source": "compact", "agent_id": "a1b2"}) is None
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(json.dumps(reply(300_000)) + "\n", encoding="utf-8")
    payload = {"hook_event_name": "UserPromptSubmit", "transcript_path": str(transcript)}
    assert run({**payload, "agent_id": "a1b2"}) is None
    assert "300k" in run(payload)["systemMessage"]


def test_without_the_measuring_tool_it_is_a_logged_fault(tmp_path):
    """The hook reads the transcript through tools/measure_context.py; without it, the owner's message goes on
    without the line, and the error is said and logged (exit 1 on an owner's message)."""
    hook = copy_hook(tmp_path, tools=("hook_log.py",))
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(json.dumps(reply(300_000)) + "\n", encoding="utf-8")
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=transcript)))
    assert (code, out) == (1, None) and "context_watch: the hook itself failed (FileNotFoundError" in err
    assert [(r["session"], r["hook"], r["result"]) for r in logged] == [(hook_input.SESSION, "context_watch", "fault")]
    assert logged[0]["check"].startswith("FileNotFoundError")


def test_a_transcript_that_cannot_be_read_is_a_logged_fault(tmp_path):
    hook = copy_hook(tmp_path)
    (tmp_path / "folder.jsonl").mkdir()
    code, out, err, logged = run_raw(hook, json.dumps(hook_input.user_prompt_submit(transcript=tmp_path / "folder.jsonl")))
    assert (code, out) == (1, None) and "context_watch: the hook itself failed (IsADirectoryError" in err
    assert [(r["hook"], r["result"]) for r in logged] == [("context_watch", "fault")]


def test_bad_input_is_a_logged_fault(tmp_path):
    """Input that is not a JSON object, or whose transcript_path is not a path, is not the hooks page's."""
    hook = copy_hook(tmp_path)
    for text in ("not json", "[1]"):
        code, out, err, logged = run_raw(hook, text)
        assert (code, out, logged) == (1, None, []) and "context_watch: the hook itself failed" in err, text
    code, out, err, logged = run_raw(hook, json.dumps(dict(hook_input.user_prompt_submit(), transcript_path=5)))
    assert (code, out) == (1, None)
    assert "(ValueError: input not as documented: transcript_path is not a path)" in err
    assert [(r["hook"], r["result"], r["check"]) for r in logged] == [
        ("context_watch", "fault", "ValueError: input not as documented: transcript_path is not a path")]


def test_registered_in_project_settings():
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    for event, matcher in (("UserPromptSubmit", None), ("SessionStart", "compact")):
        groups = [g for g in hooks.get(event, []) if g.get("matcher") == matcher]
        commands = [h["command"] for g in groups for h in g["hooks"]]
        assert any("context_watch.py" in c for c in commands), event


def test_warning_comes_before_the_summary():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    window = settings["autoCompactWindow"]
    assert isinstance(window, int) and 100_000 <= window <= 1_000_000  # the documented range
    source = HOOK.read_text(encoding="utf-8")
    warn = int(source.split("WARN_TOKENS = ", 1)[1].split()[0].replace("_", ""))
    assert warn < window
