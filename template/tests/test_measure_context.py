"""Tests of tools/measure_context.py and of the module that reads transcripts, tools/transcript.py.

Each test writes a fake transcript in Claude Code's form: replies of the main session with
their "usage", and summary rows {"type": "system", "subtype": "compact_boundary"}.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SID = "1111aaaa-2222-3333-4444-555566667777"


def reply(tokens, stamp="2026-01-01T10:00:00.000Z", sidechain=False, session=SID):
    return {"type": "assistant", "isSidechain": sidechain, "sessionId": session, "timestamp": stamp,
            "message": {"usage": {"input_tokens": 2, "cache_read_input_tokens": tokens - 2,
                                  "cache_creation_input_tokens": 0}}}


def summary(pre, stamp="2026-01-01T11:00:00.000Z", session=SID, trigger="auto"):
    return {"type": "system", "subtype": "compact_boundary", "sessionId": session, "timestamp": stamp,
            "compactMetadata": {"trigger": trigger, "preTokens": pre}}


def project(tmp_path, rows, settings=None):
    """A project with the two tools and a transcript <SID>.jsonl; returns (project, transcript)."""
    proj = tmp_path / "proj"
    (proj / "tools").mkdir(parents=True)
    for name in ("measure_context.py", "transcript.py"):
        shutil.copy(ROOT / "tools" / name, proj / "tools" / name)
    if settings is not None:
        (proj / ".claude").mkdir()
        (proj / ".claude" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    t = tmp_path / "projects" / "-elsewhere" / f"{SID}.jsonl"
    t.parent.mkdir(parents=True)
    t.write_text("\n".join(json.dumps(r) if isinstance(r, dict) else r for r in rows) + "\n", encoding="utf-8")
    return proj, t


def run(proj, *args, env=None, cwd=None):
    environ = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_AUTO_COMPACT_WINDOW")}
    r = subprocess.run([sys.executable, str(proj / "tools" / "measure_context.py"), *args], capture_output=True,
                       text=True, env={**environ, **(env or {})}, cwd=cwd or proj)
    return r.returncode, r.stdout, r.stderr


def last(out):
    return out.strip().splitlines()[-1]


def test_tokens_window_share_and_summaries(tmp_path):
    proj, t = project(tmp_path, [reply(300_000), summary(390_000), reply(100_000, "2026-01-01T12:00:00.000Z")],
                      {"autoCompactWindow": 400_000})
    code, out, _ = run(proj, "--transcript", str(t))
    assert code == 0
    assert last(out) == ("measure_context.py: 100,000 tokens in use (25% of a 400,000-token window); "
                         "1 summary so far in this session.")
    assert "autoCompactWindow in .claude/settings.json" in out and "auto, 390,000 tokens before it" in out


def test_a_summary_after_the_last_reply_makes_the_figure_stale(tmp_path):
    proj, t = project(tmp_path, [reply(390_000), summary(390_000)])
    code, out, _ = run(proj, "--transcript", str(t), "--window", "400k")
    assert "before the last summary" in last(out) and "the next reply gives the new figure" in out


def test_summaries_of_another_session_are_counted_apart(tmp_path):
    proj, t = project(tmp_path, [summary(300_000, session="old-session"), reply(50_000)])
    code, out, _ = run(proj, "--transcript", str(t))
    assert "0 summaries so far in this session" in last(out)
    assert "from another session (not counted above): 1" in out


def test_quoted_summary_rows_are_not_summaries(tmp_path):
    """A tool's output that quotes a summary row is text, not a row of type system."""
    quoted = {"type": "user", "message": {"content": [{"type": "tool_result", "content": json.dumps(summary(1))}]}}
    proj, t = project(tmp_path, [quoted, reply(10_000), '{"type": "system", "subtype": "compact_boundary"'])
    assert "0 summaries" in last(run(proj, "--transcript", str(t))[1])


def test_subagent_replies_and_empty_replies_are_skipped(tmp_path):
    empty = reply(2)
    empty["message"]["usage"] = {"input_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    proj, t = project(tmp_path, [reply(70_000), reply(900_000, sidechain=True), empty])
    assert "70,000 tokens in use" in last(run(proj, "--transcript", str(t))[1])


def test_found_by_session_id_from_any_folder(tmp_path):
    proj, t = project(tmp_path, [reply(12_000)])
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    shutil.copytree(tmp_path / "projects", home / ".claude" / "projects")
    code, out, _ = run(proj, env={"CLAUDE_CODE_SESSION_ID": SID, "HOME": str(home)}, cwd=tmp_path)
    assert code == 0 and "12,000 tokens in use" in last(out)


def test_window_from_the_environment_beats_the_settings(tmp_path):
    proj, t = project(tmp_path, [reply(100_000)], {"autoCompactWindow": 400_000})
    out = run(proj, "--transcript", str(t), env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200k"})[1]
    assert "50% of a 200,000-token window" in last(out) and "CLAUDE_CODE_AUTO_COMPACT_WINDOW" in out


def test_a_share_over_the_window_says_the_window_is_not_the_sessions(tmp_path):
    proj, t = project(tmp_path, [reply(500_000)], {"autoCompactWindow": 400_000})
    out = run(proj, "--transcript", str(t))[1]
    assert "125% of a 400,000-token window" in last(out) and "is not the one found" in out
    proj2, t2 = project(tmp_path / "b", [reply(300_000)], {"autoCompactWindow": 400_000})
    assert "is not the one found" not in run(proj2, "--transcript", str(t2))[1]


def test_replies_with_no_size_are_counted_and_said(tmp_path, monkeypatch):
    """Replies of the main session whose rows give no usage (made up): the line is None and the replies are counted,
    so that the context watch can say it could not measure; the printout says why the figure is not known."""
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    bare = {"type": "assistant", "isSidechain": False, "sessionId": SID, "message": {"content": "Hi."}}
    proj, t = project(tmp_path, [{"type": "user", "message": {"content": "hello"}}, bare, bare,
                                 reply(9_000, sidechain=True)])
    now = module(proj).context_now(t, SID, proj)
    assert (now["line"], now["tokens"], now["replies"]) == (None, None, 2)
    code, out, _ = run(proj, "--transcript", str(t))
    assert code == 0 and ("In use: not known. The transcript holds replies of the main session (2 read), and none "
                          "gives its size (its \"usage\").") in out
    proj2, t2 = project(tmp_path / "b", [reply(12_000), bare])
    assert module(proj2).context_now(t2, SID, proj2)["replies"] == 2


def test_no_window_and_no_reply(tmp_path):
    proj, t = project(tmp_path, [{"type": "user", "message": {"content": "hello"}}])
    code, out, _ = run(proj, "--transcript", str(t))
    assert code == 0 and last(out) == ("measure_context.py: not known (window not known); "
                                       "0 summaries so far in this session.")


def test_no_transcript_exits_2(tmp_path):
    proj, _ = project(tmp_path, [])
    assert run(proj)[0] == 2
    assert run(proj, "--transcript", str(tmp_path / "missing.jsonl"))[0] == 2


def test_the_context_hook_shares_the_module():
    """One reading of the transcript: the context watch and the stop hook load tools/measure_context.py, which
    loads tools/transcript.py, as relaunch.py does; none keeps a copy."""
    hook = (ROOT / ".claude" / "hooks" / "context_watch.py").read_text(encoding="utf-8")
    stop = (ROOT / ".claude" / "hooks" / "stop_guard.py").read_text(encoding="utf-8")
    relaunch = (ROOT / "tools" / "relaunch.py").read_text(encoding="utf-8")
    assert '"measure_context.py"' in hook and '"measure_context.py"' in stop and '"transcript.py"' in relaunch
    assert '"transcript.py"' not in hook
    for source in (hook, stop, relaunch, (ROOT / "tools" / "measure_context.py").read_text(encoding="utf-8")):
        assert "cache_read_input_tokens" not in source and "compact_boundary" not in source.split('"""', 2)[2]


# --- the line to quote (context_now), which the context watch and the stop hook give ------------------------

def module(proj):
    import importlib.util
    spec = importlib.util.spec_from_file_location("measure_context_under_test", proj / "tools" / "measure_context.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_compactions_in_words():
    m = module(ROOT)
    assert [m.compacted_words(n) for n in (0, 1, 2, 3, 12)] == [
        "never compacted", "compacted once", "compacted twice", "compacted 3 times", "compacted 12 times"]


def test_the_line_to_quote(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    proj, t = project(tmp_path, [reply(300_000), summary(390_000), reply(164_236, "2026-01-01T12:00:00.000Z")],
                      {"autoCompactWindow": 400_000})
    now = module(proj).context_now(t, SID, proj)
    assert now["line"] == "Context: 164,236 tokens, 41% of the window; compacted once so far."
    assert (now["tokens"], now["compactions"], now["window"], now["stale"]) == (164_236, 1, 400_000, False)


def test_the_line_with_no_window_and_before_the_first_reply(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    proj, t = project(tmp_path, [reply(12_000)])
    assert module(proj).context_now(t, SID, proj)["line"] == "Context: 12,000 tokens; never compacted so far."
    proj2, t2 = project(tmp_path / "b", [{"type": "user", "message": {"content": "hello"}}])
    assert (module(proj2).context_now(t2, SID, proj2)["line"], module(proj2).context_now(t2, SID, proj2)["replies"]) \
        == (None, 0)


def test_the_compactions_are_counted_in_the_whole_file(tmp_path, monkeypatch):
    """The last reply is read in the file's tail; the compactions in all of it, and only real summary rows."""
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    quoted = {"type": "user", "message": {"content": [{"type": "tool_result", "content": json.dumps(summary(1))}]}}
    filler = {"type": "user", "message": {"content": "x" * 5_000}}
    proj, t = project(tmp_path, [summary(1), summary(2, session="old-session"), quoted, filler, filler, reply(9_000)])
    m = module(proj)
    monkeypatch.setattr(m, "TAIL_BYTES", 3_000)
    assert m.load().read_rows(t, 3_000)[-1]["message"]["usage"]["input_tokens"] == 2  # the tail holds the reply only
    assert m.context_now(t, SID, proj)["line"] == "Context: 9,000 tokens; compacted once so far."
